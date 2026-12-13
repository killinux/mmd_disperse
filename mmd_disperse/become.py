"""Becoming another creature (1.36): the new outfit is a model with a skeleton of its own (it is given the same dance
on its own bones; nothing binds it to the old armature). While the front runs over the two it is sized to the old
model (Fit to Old Model: by the heights of their head bones) and stands where she stands; at the big moment it rises
to its full size (Rises To), throws its head back and lashes its tongue (Roars).

Its size is one empty whose matrix every root bone of its armature is multiplied by (a Copy Transforms constraint in
pose space, Before Original): the whole pose grows about a point on the floor, its feet stay there, the leg IK keeps
planting them. Neither its armature object nor its meshes are scaled: the mask's radius, the arrival distances and
every size of the effect are measured in the meshes' own space, and a mesh that grew under them would see the front
run back over it. The point on the floor is under the old model's hips (a second empty riding the creature's armature,
copying the location of her hips bone), so the two bodies stand in the same place while one turns into the other
whatever way the dance travels. The roar is a turn on its neck bone copied from a third empty and a wave down the
bones of its tongue. All of it constraints and drivers: the dance is not touched, removing the effect takes them off
and puts the bones' rotation modes back."""
import math

import bpy
from mathutils import Vector

from . import clock, motion
from . import model as mdl

P_BECOME = "mmd_disperse_become"  # on the new model's armature and on our empties: the mask of their effect
P_TONGUE = "mmd_disperse_become_tongue"  # on the armature: its tongue's bones we drive, their rotation modes before
P_BONE = "mmd_disperse_become_bone"  # on the tilt empty: (armature, bone) its constraint is on
SIZE = "MMD Disperse Become Size"  # the empty its root bones are multiplied by; the name of their constraint too
WHERE = "MMD Disperse Become Where"  # the empty at the old model's hips, in the creature's armature's space
TILT = "MMD Disperse Become Tilt"  # the empty its neck's turn is copied from; the name of that constraint too
CONSTRAINT = "MMD Disperse Become"  # all our constraints' names start with this
RISE_LEAD = 0.1  # seconds before the big moment it starts to rise
ROAR_AFTER = 0.15  # seconds after the big moment it roars ...
TILT_ANGLE = 0.42  # ... its head tilting back this far (radians) ...
TILT_TIMES = (0.35, 0.5)  # ... in this many seconds, and forward again in this many at the end
TONGUE_WORDS = ("tongue", "舌")  # a bone with one of these in its name belongs to its tongue
TONGUE_WAVE = (math.radians(4.0), 1.5, 1.2, 0.3)  # its tongue lashes: each bone turns up to this (less at the root:
# the last number its share there), this many waves a second, this many waves along it
TONGUE_TIMES = (0.3, 0.5)  # ... swelling in this many seconds, dying away in this many at the end
HIPS = ("下半身", "lower body", "LowerBody", "Hips", "hips", "pelvis", "J_Bip_C_Hips") + motion.HIPS
# 1.42: turning back into her (Turns Back Into Her): in the first BACK_SHRINK of the time it shrinks back to her size
# (and with Swells Out of Her to her shape); from BACK_GONE of it on it is gone from its far ends in while she is back
BACK_SHRINK = 0.4
BACK_GONE = 0.3


def drop_frames(settings, moment, fps):
    """(1.43) (first frame, frames) the new model falls from the sky over (Comes: From the Sky), landing at the big
    moment at frame `moment`; None otherwise."""
    if moment is None or moment < 0 or getattr(settings, "become_from", "HER") != "SKY":
        return None
    frames = max(float(getattr(settings, "drop_time", 0.9)) * fps, 2.0)
    return float(moment) - frames, frames


def own_skeleton(base, target, followers=()):
    """True when the new outfit `target` dances on a skeleton of its own: another creature, neither bound to the old
    model's armature nor copying its pose (`followers`: the armatures' names that do)."""
    arm = target.armature if target else None
    if not base or arm is None or base.armature is None or arm == base.armature or arm.name in followers:
        return False
    return any(mod.type == "ARMATURE" and mod.object == arm for ob in target.meshes for mod in ob.modifiers)


def armatures(mask):
    return [ob for ob in bpy.data.objects if ob.type == "ARMATURE" and ob.get(P_BECOME) == mask]


def empties(mask, name=None):
    """Our empties of the effect of `mask` (those called `name`: SIZE, WHERE, TILT)."""
    return [ob for ob in bpy.data.objects if ob.type == "EMPTY" and ob.get(P_BECOME) == mask
            and (name is None or ob.name.startswith(name))]


def _head_height(model):
    """How high the model's head bone stands over its armature's origin (world, rest pose); the top of its meshes
    without one."""
    arm = model.armature
    head = next((arm.data.bones[n] for n in motion.HEAD if n in arm.data.bones), None) if arm is not None else None
    if head is not None:
        return (arm.matrix_world @ head.head_local).z - arm.matrix_world.translation.z
    lo, hi = mdl.rest_bounds(model.meshes)
    return hi.z - lo.z


def factor(settings, base, target):
    """What the new model `target` is sized by to stand as tall as the old one `base` (Fit to Old Model: its head
    bone as high over the floor as hers); 1.0 when that is off or they cannot be measured."""
    if not getattr(settings, "become_fit", False) or not base or not target:
        return 1.0
    old, new = _head_height(base), _head_height(target)
    return old / new if old > 1e-6 and new > 1e-6 else 1.0


def attach(mask, target):
    """The new model's armature belongs to the effect of `mask`."""
    if target and target.armature is not None:
        target.armature[P_BECOME] = mask


def _drop_tongue(arm):
    record = arm.get(P_TONGUE)
    if record is None:
        return
    for name, mode in record.to_dict().items():
        pb = arm.pose.bones.get(name)
        if pb is None:
            continue
        for index in (0, 2):
            try:
                pb.driver_remove("rotation_euler", index)
            except TypeError:
                pass
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.rotation_mode = mode
    del arm[P_TONGUE]


def _clear(mask):
    """Our constraints off the bones of the new model, our empties gone, its tongue free."""
    for arm in armatures(mask):
        for pb in arm.pose.bones:
            for con in [c for c in pb.constraints if c.name.startswith(CONSTRAINT)]:
                pb.constraints.remove(con)
        _drop_tongue(arm)
    for empty in empties(mask):
        for path in ("rotation_euler", "location", "scale"):
            try:
                empty.driver_remove(path)
            except TypeError:
                pass
        bpy.data.objects.remove(empty)


def remove(mask):
    """All of it off the new model of `mask`'s effect: its size its own, its neck and its tongue free."""
    _clear(mask)
    for arm in armatures(mask):
        del arm[P_BECOME]


def tongue_bones(arm):
    """The bones of the model's tongue, from its root to its tip (by how deep they are in the skeleton)."""
    found = [pb for pb in arm.pose.bones if any(word in pb.name.lower() for word in TONGUE_WORDS)]
    return sorted(found, key=lambda pb: (len(pb.parent_recursive), pb.name))


def roar_frames(settings, moment, fps):
    """(first frame, last frame) of the new model's roar after the big moment at frame `moment`."""
    start = float(moment) + ROAR_AFTER * fps
    return start, start + max(float(getattr(settings, "venom_roar_time", 1.4)), 0.3) * fps


def _empty(name, mask, collection):
    empty = bpy.data.objects.new(name, None)
    collection.objects.link(empty)
    empty[P_BECOME] = mask
    empty.hide_select = True
    empty.empty_display_size = 0.01
    return empty


def back_frames(settings, moment, fps, whole=None):
    """(1.42) (first frame, frames) the new model turns back into her over (Turns Back Into Her, Turns Back After
    seconds after the big moment at frame `moment`, not before frame `whole`: the last of her gone, all of it there);
    None when it does not (or there is no moment)."""
    if moment is None or moment < 0 or not getattr(settings, "become_back", False):
        return None
    start = float(moment) + max(float(getattr(settings, "become_back_after", 3.0)), 0.0) * fps
    if whole is not None:
        start = max(start, float(whole))
    return start, max(float(getattr(settings, "become_back_time", 1.2)) * fps, 2.0)


def size_expression(settings, fit, moment, fps, back=None):
    """The driver expression of the new model's size over the frames: `fit`, rising to Rises To times that from just
    before the big moment at frame `moment` (None: no moment; then, or without a rise, the number alone), and back to
    `fit` as it turns back into her (1.42: `back`, back_frames)."""
    rise = float(getattr(settings, "become_rise", 1.0))
    if moment is None or abs(rise - 1.0) <= 1e-4:
        return "%.6f" % fit
    took = max(float(getattr(settings, "become_rise_time", 0.8)), 0.05) * fps
    start = float(moment) - RISE_LEAD * fps
    grow = "smoothstep(%.2f, %.2f, frame)" % (start, start + took)
    if back is not None:
        grow += " * (1 - smoothstep(%.2f, %.2f, frame))" % (back[0], back[0] + BACK_SHRINK * back[1])
    return "%.6f * (1 + %.5f * %s)" % (fit, rise - 1.0, grow)


def _size(settings, mask, arm, base, fit, moment, fps, collection, back=None, drop=None):
    """The new model's size: an empty whose matrix its root bones are multiplied by (pose space), scaled by the size
    of the moment about the point on the floor under the old model's hips; up in the sky until it falls (`drop`:
    drop_frames, 1.43)."""
    expression = size_expression(settings, fit, moment, fps, back)
    if "frame" not in expression and abs(fit - 1.0) <= 1e-6 and drop is None:
        return None  # (its own size all along: nothing to do)
    size = _empty(SIZE, mask, collection)
    size.scale = (fit, fit, fit)
    if "frame" in expression:
        for index in range(3):
            clock.drive(size, "scale", expression, mask, index)
    if drop is not None:  # (1.43) Drop Height times her height up (pose space), falling faster and faster
        high = (float(getattr(settings, "drop_height", 4.0)) * max(float(settings.size_reference), 1e-3)
                / max(arm.matrix_world.to_scale().x, 1e-6))
        u = "min(max((frame - %.2f) / %.2f, 0), 1)" % (drop[0], drop[1])
        clock.drive(size, "location", "%.5f * (1 - %s * %s)" % (high, u, u), mask, 2)
    # where she stands, in the space of the creature's armature object (its pose space): an empty riding that object,
    # copying the place of her hips bone
    her = base.armature if base else None
    hips = next((n for n in HIPS if her is not None and n in her.pose.bones), None)
    if hips is not None:
        where = _empty(WHERE, mask, collection)
        where.parent = arm
        con = where.constraints.new("COPY_LOCATION")
        con.name = WHERE
        con.target = her
        con.subtarget = hips
        for index, channel in ((0, "LOC_X"), (1, "LOC_Y")):
            driver = clock.drive(size, "location", "(1 - (%s)) * here" % expression, mask, index)
            var = driver.variables.new()
            var.name = "here"
            var.type = "TRANSFORMS"
            var.targets[0].id = where
            var.targets[0].transform_type = channel
            var.targets[0].transform_space = "LOCAL_SPACE"  # (with its constraint, without its parent)
    for pb in arm.pose.bones:
        if pb.parent is None:
            con = pb.constraints.new("COPY_TRANSFORMS")
            con.name = SIZE
            con.target = size
            con.mix_mode = "BEFORE_FULL"  # (the empty's matrix times the bone's own, in the armature's space)
            con.target_space = "WORLD"  # (the empty has no parent: its matrix is that of the size and nothing else)
            con.owner_space = "POSE"
    return size


def sync(settings, mask, models, moment, back=None, drop=None):
    """The new model's size (Fit to Old Model), its rise and its roar from the big moment at frame `moment` (Rises
    To, Roars; None: no moment, neither) as the panel says, back to her size as it turns back into her (`back`:
    back_frames; 1.42), up in the sky until it falls (`drop`: drop_frames; 1.43); all taken off when there is no
    new model with a skeleton of its own."""
    from .roar import _neck, _tilt_sign

    if mask is None:
        return
    _clear(mask)
    arms = armatures(mask)
    arm = arms[0] if arms else None
    if arm is None:
        return
    base = next((m for m in models if m.armature is not None and m.armature != arm), None)
    target = next((m for m in models if m.armature == arm), None)
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    _size(settings, mask, arm, base, factor(settings, base, target), moment, fps, collection, back, drop)
    # --- it roars: its head back, its tongue lashing
    if moment is None or not getattr(settings, "become_roar", False):
        return
    start, end = roar_frames(settings, moment, fps)
    bones = arm.data.bones
    head = next((bones[n] for n in motion.HEAD if n in bones), None)
    if head is not None:
        empty = _empty(TILT, mask, collection)
        neck = _neck(arm, head)
        empty[P_BONE] = [arm.name, neck.name]
        empty.rotation_mode = "XYZ"
        angle = TILT_ANGLE * _tilt_sign(neck, Vector((0.0, -1.0, 0.0)))  # (an MMD model faces -Y)
        clock.drive(empty, "rotation_euler",
                    "%.5f * smoothstep(%.2f, %.2f, frame) * (1 - smoothstep(%.2f, %.2f, frame))" % (
                        angle, start, start + TILT_TIMES[0] * fps, end - TILT_TIMES[1] * fps, end), mask, 0)
        tilt = arm.pose.bones[neck.name].constraints.new("COPY_ROTATION")
        tilt.name = TILT
        tilt.target = empty
        tilt.use_x, tilt.use_y, tilt.use_z = True, False, False
        tilt.mix_mode = "AFTER"
        tilt.target_space = "WORLD"  # (the empty has no parent; its Local Space reads as no turn at all)
        tilt.owner_space = "LOCAL"
    chain = tongue_bones(arm)
    if chain:
        record = {}
        swell = "smoothstep(%.2f, %.2f, frame) * (1 - smoothstep(%.2f, %.2f, frame))" % (
            start, start + TONGUE_TIMES[0] * fps, end - TONGUE_TIMES[1] * fps, end)
        most, rate, waves, root = TONGUE_WAVE
        for k, pb in enumerate(chain):
            along = k / max(len(chain) - 1, 1)
            record[pb.name] = pb.rotation_mode
            pb.rotation_mode = "XYZ"
            turn = most * (root + (1.0 - root) * along)
            for index, shift in ((0, 0.0), (2, 0.25)):  # (up and down, and a quarter of a wave behind it side to side)
                clock.drive(pb, "rotation_euler", "%.5f * %s * sin(6.28319 * (%.4f * frame - %.4f))" % (
                    turn, swell, rate / fps, waves * along + shift), mask, index)
        arm[P_TONGUE] = record
