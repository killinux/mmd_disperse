"""How the flying pieces land (1.44, 落位动作) and the picture shaking as they click on.

Saint Seiya toy reviews split putting the cloth on into three moves: the breastplate and the belt close round the body,
the rest slides on along the arms and legs, and the shoulder guards and the knee pads click down onto them. Here each
point of the new outfit is marked with the way its piece lands (ATTR_MOVE: 0 closing in from her side for the chest,
belly and hips, 1 sliding on along the limb from beyond its far end for the arms, hands, legs and feet, 2 clicking
down from a tilt for the head and neck), by the body part of the bone that moves it most, and on a limb with the way
to its far end (ATTR_LIMB_WAY, object space at rest: from the limb's joint to the next one, by the point's body part
and side; not the bone's own direction: an MMD model's twist helpers, 手捩1 and the like, point up). The new outfit's node group (Land Moves) takes the pieces along those paths over the last part
of their flight.

The shake: how many points land at each frame (the mask's radius passing over the new outfit's arrival distances)
keyed on the mask (P_SHAKE, 0 .. 1, the busiest frame 1); the compositor moves the picture by up to Lock Shake pixels
by it (compositor.update_shake; 1.50: the big moments shake it too, cues.py).
"""

import bpy
import numpy as np

from . import arrival
from .node_groups import ATTR_ARRIVAL

ATTR_MOVE = "mmdd_move"
ATTR_LIMB_WAY = "mmdd_limb_way"
P_KEY = "mmd_disperse_landing_key"  # on a marked mesh: what its marks were worked out from
P_SHAKE = "mmd_disperse_shake"  # on the mask: how many pieces land now (keyed, 0 .. 1)
MOVES = {"CHEST": 0, "BELLY": 0, "HIPS": 0, "UPPER_ARMS": 1, "FOREARMS": 1, "HANDS": 1, "THIGHS": 1, "SHINS": 1,
         "FEET": 1, "NECK": 2, "HEAD": 2}
BUSIEST = 95  # the busiest frames: this percentile of the frames' counts is 1


def _key(ob, arm):
    return repr((arm.name if arm else "", len(ob.data.vertices), len(ob.vertex_groups)))


def _ways(arm, ob):
    """{(body part, side): unit way along that limb towards its far end, from its joint to the next one, in mesh
    `ob`'s object space at rest}."""
    from . import bones, growth, motion

    to_mesh = ob.matrix_world.inverted() @ arm.matrix_world
    ankles = arrival.LIMB_BONES[2:4]
    pairs = {"UPPER_ARMS": (bones.ARMS, growth.ELBOWS), "FOREARMS": (growth.ELBOWS, motion.WRISTS),
             "HANDS": (motion.WRISTS, motion.FINGERS), "THIGHS": (bones.LEGS, bones.KNEES),
             "SHINS": (bones.KNEES, ankles), "FEET": (ankles, motion.TOES)}

    def head(names):
        name = next((n for n in names if n in arm.data.bones), None)
        return to_mesh @ arm.data.bones[name].head_local if name is not None else None

    out = {}
    for part, (joints, ends) in pairs.items():
        for i, side in enumerate(("L", "R")):
            a, b = head(joints[i]), head(ends[i])
            if a is not None and b is not None and (b - a).length > 1e-9:
                out[(part, side)] = tuple((b - a).normalized())
    return out


def mark(ob):
    """Mark mesh `ob`'s points with the way their piece lands (unless they are marked for its armature already)."""
    arm = ob.find_armature()
    if arm is None or ob.type != "MESH":
        return
    key = _key(ob, arm)
    me = ob.data
    if ob.get(P_KEY) == key and me.attributes.get(ATTR_MOVE) is not None and me.attributes.get(ATTR_LIMB_WAY):
        return
    parts = arrival._bone_parts(arm)
    deform = {b.name for b in arm.data.bones if b.use_deform}
    names = [g.name for g in ob.vertex_groups]
    ways = _ways(arm, ob)
    moves = np.zeros(len(me.vertices), dtype=np.float32)
    limb = np.zeros((len(me.vertices), 3), dtype=np.float32)
    limb[:, 2] = -1.0
    for v in me.vertices:
        best, bone = 0.0, None
        for g in v.groups:
            if g.weight > best and g.group < len(names) and names[g.group] in deform:
                best, bone = g.weight, names[g.group]
        if bone is None:
            continue
        part = parts.get(bone)
        moves[v.index] = MOVES.get(part, 0)
        side = arrival.bone_side(bone) or ("L" if v.co.x > 0.0 else "R")  # (MMD models: her left is +x)
        limb[v.index] = ways.get((part, side), (0.0, 0.0, -1.0))
    for name, kind, values, field in ((ATTR_MOVE, "FLOAT", moves, "value"), (ATTR_LIMB_WAY, "FLOAT_VECTOR", limb,
                                                                               "vector")):
        attr = me.attributes.get(name)
        if attr is not None and (attr.data_type != kind or attr.domain != "POINT"):
            me.attributes.remove(attr)
            attr = None
        if attr is None:
            attr = me.attributes.new(name, kind, "POINT")
        if len(values):
            attr.data.foreach_set(field, values.ravel())
    ob[P_KEY] = key


def clear(ob):
    """Take the landing marks off mesh `ob`."""
    if ob.type != "MESH":
        return
    for name in (ATTR_MOVE, ATTR_LIMB_WAY):
        attr = ob.data.attributes.get(name)
        if attr is not None:
            ob.data.attributes.remove(attr)
    if P_KEY in ob:
        del ob[P_KEY]


def shake_values(mask, meshes, curve, first, last):
    """{frame: 0 .. 1} how many of the meshes' points the mask's radius (`curve`, its scale's F-curve) passes from
    frame to frame between `first` and `last` (the busiest BUSIEST percentile of them 1)."""
    dist = []
    for ob in meshes:
        attr = ob.data.attributes.get(ATTR_ARRIVAL)
        if attr is not None and len(attr.data):
            v = np.zeros(len(attr.data), dtype=np.float32)
            attr.data.foreach_get("value", v)
            dist.append(v.astype(np.float64) * float(ob.matrix_world.to_scale().x))
    if not dist or last <= first:
        return {}
    dist = np.sort(np.concatenate(dist))
    frames = np.arange(int(first), int(last) + 2)
    radii = np.array([curve.evaluate(float(f)) for f in frames])
    passed = np.searchsorted(dist, radii, side="right")
    counts = np.maximum(np.diff(passed), 0).astype(np.float64)
    busy = np.percentile(counts[counts > 0], BUSIEST) if (counts > 0).any() else 0.0
    if busy <= 0.0:
        return {}
    return {int(f): float(min(c / busy, 1.0)) for f, c in zip(frames[1:], counts)}


def key_shake(mask, values):
    """Key the mask's P_SHAKE at every frame of `values` (none: the property and its keys gone). The keys go into the
    action holding the mask's radius keys, also while a time effect has put it into a strip of its own (so they follow
    its time too); an action of their own would take the radius keys' place there."""
    from .timewarp import strip_action

    path = '["%s"]' % P_SHAKE
    action = strip_action(mask)[0]
    if action is not None:
        for fc in [fc for fc in action.fcurves if fc.data_path == path]:
            action.fcurves.remove(fc)
    if not values:
        if P_SHAKE in mask:
            del mask[P_SHAKE]
        return
    mask[P_SHAKE] = 0.0
    mask.update_tag()  # (1.50: a new custom property is not on the evaluated copy of a mask evaluated before)
    if action is None:
        if mask.animation_data is None:
            mask.animation_data_create()
        action = bpy.data.actions.new(mask.name + " Shake")
        mask.animation_data.action = action
    fc = action.fcurves.new(path)
    fc.keyframe_points.add(len(values))
    co = np.array([(f, v) for f, v in sorted(values.items())], dtype=np.float32)
    fc.keyframe_points.foreach_set("co", co.ravel())
    for k in fc.keyframe_points:
        k.interpolation = "LINEAR"
    fc.update()
