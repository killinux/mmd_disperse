"""The symbiote's roar (咆哮, 1.29): after the grin the jaws part wide (two rows of teeth, the mouth dark red inside:
the goo coat's face, materials._symbiote_face), a long tongue lolls out over her chin and sways, and her head tilts
back; the mask splits only after it (materials.face_beats times all of it).

Our objects: the tongue, a mesh object whose node tree (node_groups.build_tongue_group) makes it every frame, out of
her mouth and back in by the frame; it rides on her head bone (Child Of), placed in her rest pose just behind her
mouth (under her eyes, found by her eye bones), +Y the way she faces. And an empty whose turn (a frame driver) a Copy
Rotation constraint on her neck bone adds after the dance's own (in the bone's local space, After Original), so the
dance is not touched; removing the effect takes the constraint off. Her neck, not her head: her lower face is partly
bound to her neck, and turning the head alone would leave her mouth behind the tongue.

1.31: strands of slime between its jaws (Slime Strands): another mesh object placed and riding as the tongue, its
points the strands' halves (node_groups.build_slime_group makes them every frame): they stretch and thin as the jaws
part (as the face's Mouth Open), on either side of the tongue at the teeth's inner edge on her face, and some snap,
their halves pulling back to the teeth.
"""

import fnmatch
import hashlib
import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import clock, materials, motion, node_groups

P_ROAR = "mmd_disperse_roar"  # on our objects: the mask of their effect
P_BONE = "mmd_disperse_roar_bone"  # on the empty: (armature, bone) its constraint is on
TONGUE = "MMD Disperse Tongue"
TILT = "MMD Disperse Roar Tilt"
CONSTRAINT = "MMD Disperse Roar"
TONGUE_LENGTH = 0.2  # the tongue: this long (a share of her height) ...
TONGUE_WIDTH = 0.42  # ... this wide either side of its middle at the root (eye distances) ...
TONGUE_FLAT = 0.45  # ... and this thick for its width
MOUTH = (1.15, 0.2)  # it comes out this far under her eye bones and this far in front of them (eye distances; 1.33:
# was 0.9: the jaw drops, the middle of the open mouth is lower) ...
LIPS = (0.12, 0.12)  # ... or this far behind her lips (found within this far of that line on her face) ...
DOWN = math.radians(15.0)  # ... heading this far down from the way she faces
OUT = (0.15, 0.3, 0.1)  # it starts out this many seconds into the roar, takes this many, is back in this many before its end
TILT_ANGLE = 0.38  # radians her head tilts back (22 degrees) ...
TILT_TIMES = (0.35, 0.4)  # ... taking this many seconds, and this many to come forward again at the end
SLIME = "MMD Disperse Slime"
P_PART = "mmd_disperse_roar_part"  # (1.31) on the slime: "SLIME" (the tongue and the empty have none)
P_SLIME = "mmd_disperse_slime_key"  # (1.31.1) on the slime: what its mesh holds (made again only when it changes)
SLIME_ACROSS = (0.46, 0.57, 0.68, 0.79, 0.9)  # 1.31, the slime between its jaws: strands this far either side of the
# middle of the grin (eye distances; the tongue takes the middle; 1.33: five a side, was four) ...
SLIME_JITTER = 0.02  # ... give or take this much (they stay apart) ...
SLIME_THICK = (0.016, 0.03)  # ... this thick at the teeth (radius, eye distances; 1.33: thinner, they read as rods) ...
SLIME_ROOT = 0.5  # ... from this far up the teeth (a share of how far they reach into the gap) ...
SLIME_FRONT = -0.015  # ... their roots a little into her face (they grow out of the teeth; 1.32) ...
SLIME_BAND = 0.12  # ... (her face found within this far of where they are, eye distances) ...
SLIME_FIRST = 0.8  # ... the first may snap once the jaws are this far through parting ...
SLIME_SNAP = (0.6, 0.6)  # ... this share of them snap (picked at random), within this share of the rest of the roar
SLIME_PULL = 0.18  # ... and their halves pull back to the teeth in this many seconds
SLIME_POINTS = 8  # points along each half of a strand
SLIME_SAG = (0.08, 0.18)  # (1.50) they sag this share of their length in the world at their middle (from .. to)
SLIME_ATTRS = ("mmdd_w", "mmdd_upper", "mmdd_gap", "mmdd_teeth", "mmdd_snap", "mmdd_seed", "mmdd_thick",
               "mmdd_recede", "mmdd_sag", "mmdd_short")
SPLIT = "MMD Disperse Split Slime"  # 1.33: strands of goo across the mask as it splits open (P_PART "SPLIT")
SPLIT_ACROSS = (0.55, 0.38, -0.5, -0.8, -1.15)  # ... this high on her face (eye distances over the eye line the face
# is drawn on: none across her eyes, seven in a row read as wires over her face) ...
SPLIT_JITTER = 0.06  # ... give or take this much ...
SPLIT_EDGE = 0.83  # ... from the mask's edges, this far either side of the middle when it is wide open (eye
# distances: materials.SPLIT_SHAPE[0] where the goo is half gone) ...
SPLIT_THICK = (1.3, 1.0)  # ... as thick as the jaws' strands times this, up to this much more again ...
SPLIT_SAG = (0.1, 0.08)  # ... sagging this share of their length at their middle (and up to this much more) ...
SPLIT_SNAP = (0.85, 0.8)  # ... this share of them snapping, within this many seconds of the first that may
FANGS = "MMD Disperse Fangs"  # 1.33: the grin's teeth as 3D fangs (P_PART "FANGS"; the drawn ones become gums)
FANG_LONG = (0.75, 0.5, 1.35, 0.6, 0.18)  # a fang as long as the drawn teeth are high, times this + this times a
# random number; the eye teeth this much longer, this far from the middle (eye distances), give or take this
FANG_WIDE = 0.055  # ... this thick at the gums (radius, eye distances; less to the corners) ...
FANG_SINK = -0.015  # ... standing this far into her face (eye distances; less than 0: out of it) ...
FANG_FEWEST = 0.12  # ... none where the grin is narrower than this share of its middle (its corners)


def objects(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_ROAR) == mask]


def tongue(mask):
    """The tongue of the roar of `mask`'s effect, or None."""
    return next((ob for ob in objects(mask) if ob.type == "MESH" and ob.get(P_PART) is None), None)


def slime(mask):
    """(1.31) The strands of slime between its jaws, or None."""
    return next((ob for ob in objects(mask) if ob.type == "MESH" and ob.get(P_PART) == "SLIME"), None)


def fangs(mask):
    """(1.33) The 3D fangs of the grin, or None."""
    return next((ob for ob in objects(mask) if ob.type == "MESH" and ob.get(P_PART) == "FANGS"), None)


def split_slime(mask):
    """(1.33) The strands of goo across the mask as it splits, or None."""
    return next((ob for ob in objects(mask) if ob.type == "MESH" and ob.get(P_PART) == "SPLIT"), None)


def _drop_constraint(empty):
    where = empty.get(P_BONE)
    arm = bpy.data.objects.get(where[0]) if where else None
    pb = arm.pose.bones.get(where[1]) if arm is not None and arm.pose is not None else None
    if pb is not None:
        for con in [c for c in pb.constraints if c.name.startswith(CONSTRAINT)]:
            pb.constraints.remove(con)


def remove(mask, keep=()):
    """Our objects of `mask`'s effect gone (but those whose P_PART is in `keep`), the tilt's constraint too."""
    for ob in objects(mask):
        if ob.get(P_PART) in keep and ob.get(P_PART) is not None:
            continue
        if ob.type == "EMPTY":
            ob.driver_remove("rotation_euler")
            _drop_constraint(ob)
        data = ob.data
        bpy.data.objects.remove(ob)
        if data is not None and data.users == 0:
            bpy.data.meshes.remove(data)


def _bones(arm):
    bones = arm.data.bones if arm is not None else {}
    head = next((bones[n] for n in motion.HEAD if n in bones), None)
    eyes = [next((bones[n] for n in names if n in bones), None) for names in motion.EYES]
    return head, eyes


def _neck(arm, head):
    """The bone her head tilts back on: her neck (motion.NECK), else the head itself."""
    bones = arm.data.bones
    neck = next((bones[n] for n in motion.NECK if n in bones), None)
    return neck if neck is not None else head


def _ahead(head, eyes):
    """The way she faces (armature space, level): her eyes in front of her head bone; else -Y."""
    ahead = (eyes[0].head_local + eyes[1].head_local) / 2.0 - head.head_local
    ahead.z = 0.0
    return ahead.normalized() if ahead.length > 1e-6 else Vector((0.0, -1.0, 0.0))


def _lips(meshes, arm, head, eyes):
    """How far in front of the line under her eyes where the tongue comes out her lips are (along the way she faces,
    armature units, rest pose): the frontmost vertex of `meshes` near that line; None when none is."""
    left, right = eyes[0].head_local, eyes[1].head_local
    size = (right - left).length
    ahead = _ahead(head, eyes)
    side = ahead.cross(Vector((0.0, 0.0, 1.0)))
    line = (left + right) / 2.0 - Vector((0.0, 0.0, MOUTH[0] * size))
    best = None
    for ob in meshes:
        me = ob.data
        if not len(me.vertices):
            continue
        co = np.empty(len(me.vertices) * 3, dtype=np.float64)
        me.vertices.foreach_get("co", co)
        to_arm = np.array(arm.matrix_world.inverted() @ ob.matrix_world, dtype=np.float64)
        d = co.reshape(-1, 3) @ to_arm[:3, :3].T + to_arm[:3, 3] - np.array(line)
        near = (np.abs(d[:, 2]) < LIPS[1] * size) & (np.abs(d @ np.array(side)) < LIPS[1] * size)
        if near.any():
            front = float((d[near] @ np.array(ahead)).max())
            best = front if best is None else max(best, front)
    return best


def _face_front(meshes, arm, head, eyes, across):
    """(1.31) How far in front of the middle of her eyes her face is on the middle line of the symbiote's grin
    (materials._symbiote_face) at each of `across` (eye distances along the line from her left eye to her right, from
    their middle), along the way she faces in eye distances, rest pose: the frontmost vertex of `meshes` there, not
    much in front of her lips (no hair hanging there); None where there is none."""
    from .effect import EYE_SHIFT  # (where the symbiote's face is drawn: round its eyes)

    left, right = eyes[0].head_local, eyes[1].head_local
    size = (right - left).length
    if size < 1e-6:
        return [None] * len(across)
    axis = (right - left).normalized()
    ahead = _ahead(head, eyes)
    up = Vector((0.0, 0.0, 1.0))
    mid = (left + right) / 2.0 + up * ((EYE_SHIFT[1] - materials.TEETH_SHAPE[0]) * size)
    pts = []
    for ob in meshes:
        me = ob.data
        if not len(me.vertices):
            continue
        co = np.empty(len(me.vertices) * 3, dtype=np.float64)
        me.vertices.foreach_get("co", co)
        to_arm = np.array(arm.matrix_world.inverted() @ ob.matrix_world, dtype=np.float64)
        pts.append(co.reshape(-1, 3) @ to_arm[:3, :3].T + to_arm[:3, 3])
    if not pts:
        return [None] * len(across)
    d = np.concatenate(pts) - np.array(mid)
    side, high, front = d @ np.array(axis), d @ np.array(up), d @ np.array(ahead)
    band = np.abs(high) < SLIME_BAND * size
    middle = band & (np.abs(side) < SLIME_BAND * size)
    lips = float(front[middle].max()) if middle.any() else None
    out = []
    for gx in across:
        near = band & (np.abs(side - gx * size) < 0.5 * SLIME_BAND * size)
        if lips is not None:
            near &= front < lips + SLIME_BAND * size
        out.append(float(front[near].max()) / size if near.any() else None)
    return out


def _face_points(meshes, arm, head, eyes, spots, patterns):
    """(1.33) How far in front of the middle of her eyes her face is at each of `spots` ((across, up) in eye distances
    from the middle of the eye line the symbiote's face is drawn on: materials._symbiote_face), along the way she
    faces, in eye distances, rest pose: the frontmost vertex of `meshes` near each, of their faces whose material
    `patterns` do not lock (no hair hanging in front of her face); None where there is none."""
    from .effect import EYE_SHIFT
    from .model import material_key

    left, right = eyes[0].head_local, eyes[1].head_local
    size = (right - left).length
    if size < 1e-6:
        return [None] * len(spots)
    axis = (right - left).normalized()
    ahead = _ahead(head, eyes)
    up = Vector((0.0, 0.0, 1.0))
    mid = (left + right) / 2.0 + up * (EYE_SHIFT[1] * size)
    pts = []
    for ob in meshes:
        me = ob.data
        if not len(me.vertices) or not len(me.polygons):
            continue
        locked = np.array([bool(patterns) and any(fnmatch.fnmatchcase(material_key(s.material), p) for p in patterns)
                           for s in ob.material_slots] or [False], dtype=bool)
        index = np.empty(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("material_index", index)
        starts = np.empty(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("loop_start", starts)
        totals = np.empty(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("loop_total", totals)
        loops = np.empty(len(me.loops), dtype=np.int32)
        me.loops.foreach_get("vertex_index", loops)
        order = np.argsort(starts)  # (the loops of the faces, face by face as they lie)
        free = np.repeat(~locked[np.clip(index, 0, len(locked) - 1)][order], totals[order])
        keep = np.unique(loops[:len(free)][free])
        if not len(keep):
            continue
        co = np.empty(len(me.vertices) * 3, dtype=np.float64)
        me.vertices.foreach_get("co", co)
        to_arm = np.array(arm.matrix_world.inverted() @ ob.matrix_world, dtype=np.float64)
        pts.append(co.reshape(-1, 3)[keep] @ to_arm[:3, :3].T + to_arm[:3, 3])
    if not pts:
        return [None] * len(spots)
    d = np.concatenate(pts) - np.array(mid)
    side, high, front = d @ np.array(axis), d @ np.array(up), d @ np.array(ahead)
    band = 0.5 * SLIME_BAND * size
    out = []
    for gx, gz in spots:
        near = (np.abs(side - gx * size) < band) & (np.abs(high - gz * size) < band)
        out.append(float(front[near].max()) / size if near.any() else None)
    return out


def _fill(ob, key_name, verts, edges, attrs):
    """`ob`'s mesh holding the points `verts` (edges `edges`) with the point attributes `attrs`: a new mesh swapped in
    when what it holds changes, the old one dropped (a sync runs on every setting changed, and clearing and refilling
    the mesh in place while its evaluated copy is about can crash Blender 3.6); what it holds kept as `key_name`."""
    digest = hashlib.md5(np.array(verts, dtype=np.float32).tobytes())
    for name in sorted(attrs):
        digest.update(np.array(attrs[name], dtype=np.float32).tobytes())
    key = digest.hexdigest()
    if ob.get(key_name) == key and len(ob.data.vertices) == len(verts):
        return
    me = bpy.data.meshes.new(ob.name)
    me.from_pydata(verts, edges, [])
    for name, values in attrs.items():
        attr = me.attributes.new(name, "FLOAT", "POINT")
        if values:
            attr.data.foreach_set("value", np.array(values, dtype=np.float32))
    me.update()
    old = ob.data
    ob.data = me
    if old is not None and old.users == 0:
        bpy.data.meshes.remove(old)
    ob[key_name] = key


def _ride(ob, place, arm, head):
    """`ob` put at `place` (world, her rest pose) and riding on her head bone (Child Of, its inverse her head's rest)."""
    ob.parent = None
    for con in list(ob.constraints):
        ob.constraints.remove(con)
    ob.matrix_basis = place
    con = ob.constraints.new("CHILD_OF")
    con.name = CONSTRAINT
    con.target, con.subtarget = arm, head.name
    con.inverse_matrix = (arm.matrix_world @ head.matrix_local).inverted()


def _drive_time(ob, mod, ids, own, mask):
    """(1.30) A driver on the Effect Time input of `ob`'s modifier `mod` when the effect has a time of its own."""
    if ids.get("Effect Time") is not None:
        path = 'modifiers["%s"]["%s"]' % (mod.name, ids["Effect Time"])
        ob.driver_remove(path)
        if own:
            clock.drive(ob, path, "frame", mask)


def _drop(ob):
    data = ob.data
    bpy.data.objects.remove(ob)
    if data is not None and data.users == 0:
        bpy.data.meshes.remove(data)


def _sync_slime(settings, mask, collection, place, arm, head, eyes, shown, span, fps, own):
    """(1.31) The strands of slime between its jaws (Slime Strands) while it roars over `span` (frames): an object at
    `place` riding on her head as the tongue does, its mesh the strands' halves as points along them (their attributes
    SLIME_ATTRS, node_groups.build_slime_group); gone when off."""
    ob = slime(mask)
    if not getattr(settings, "venom_slime", False):
        if ob is not None:
            _drop(ob)
        return
    if ob is None:
        ob = bpy.data.objects.new(SLIME, bpy.data.meshes.new(SLIME))
        collection.objects.link(ob)
        ob[P_ROAR] = mask
        ob[P_PART] = "SLIME"
        ob.hide_select = True
        ob.modifiers.new("MMD Disperse Slime", "NODES").node_group = node_groups.ensure_slime_group()
    mod = next((m for m in ob.modifiers if m.type == "NODES"), None)
    if mod is not None and (mod.node_group is None
                            or mod.node_group.get("mmd_disperse_version") != node_groups.VERSION):
        mod.node_group = node_groups.ensure_slime_group()
    _ride(ob, place, arm, head)
    start, end = span
    rng, slack = random.Random(131), random.Random(150)  # (the sag's own: the rest of a strand stays as it was)
    across = [sign * (a + rng.uniform(-SLIME_JITTER, SLIME_JITTER)) for a in SLIME_ACROSS for sign in (-1.0, 1.0)]
    # (her face where they are: the new outfit's, measured on its own skeleton, as her lips for the tongue)
    s_head, s_eyes = _bones(shown.armature)
    fronts = (_face_front(shown.meshes, shown.armature, s_head, s_eyes, across)
              if s_head is not None and all(e is not None for e in s_eyes) else [None] * len(across))
    from .effect import EYE_SHIFT

    left, right = eyes[0].head_local, eyes[1].head_local
    size = (right - left).length
    axis = (right - left).normalized()
    ahead = _ahead(head, eyes)
    up = Vector((0.0, 0.0, 1.0))
    mid = (left + right) / 2.0 + up * ((EYE_SHIFT[1] - materials.TEETH_SHAPE[0]) * size)
    world = arm.matrix_world
    inv = place.inverted()
    turn = inv.to_3x3() @ world.to_3x3()
    size_w = (world @ right - world @ left).length
    open_f, close_f = materials.ROAR_OPEN[0] * fps, materials.ROAR_OPEN[1] * fps
    first = start + SLIME_FIRST * open_f
    window = max(end - close_f - first, 1.0) * SLIME_SNAP[1]
    verts, edges = [], []
    attrs = {name: [] for name in SLIME_ATTRS}
    order = list(range(len(across)))
    rng.shuffle(order)
    snapping = set(order[:int(round(SLIME_SNAP[0] * len(across)))])
    for i, (gx, front) in enumerate(zip(across, fronts)):
        snap = first + rng.random() * window if i in snapping else 1e9
        seed, thick, sag = rng.random(), rng.uniform(*SLIME_THICK) * size_w, slack.uniform(*SLIME_SAG)
        if front is None:
            continue
        # where the jaws part there (materials._symbiote_face: the grin narrowing to its corners, the teeth's saw)
        taper = max(1.0 - (gx / materials.TEETH_SHAPE[1]) ** 2, 0.0)
        saw = abs((gx * materials.TEETH_SHAPE[3] + 0.5) % 1.0 - 0.5) * 2.0
        gap = materials.MOUTH_GAP * math.sqrt(taper) / 2.0 * size_w
        teeth = SLIME_ROOT * materials.TEETH_SHAPE[2] * taper * (0.45 + 0.55 * saw) * size_w
        if gap - teeth < 2.0 * thick:
            continue  # (the jaws hardly part past the teeth there)
        p = inv @ (world @ (mid + axis * (gx * size) + ahead * ((front + SLIME_FRONT) * size)))
        for upper in (1.0, 0.0):
            base = len(verts)
            for k in range(SLIME_POINTS):
                verts.append(tuple(p))
                for name, value in (("mmdd_w", k / (SLIME_POINTS - 1.0)), ("mmdd_upper", upper), ("mmdd_gap", gap),
                                    ("mmdd_teeth", teeth), ("mmdd_snap", snap), ("mmdd_seed", seed),
                                    ("mmdd_thick", thick), ("mmdd_sag", sag)):
                    attrs[name].append(value)
            edges += [(base + k, base + k + 1) for k in range(SLIME_POINTS - 1)]
    _fill(ob, P_SLIME, verts, edges, attrs)
    if mod is not None:
        ids = node_groups.input_identifiers(mod.node_group)
        for name, value in (("Start", start), ("End", end), ("Open Frames", open_f), ("Close Frames", close_f),
                            ("Pull Frames", SLIME_PULL * fps), ("Up", tuple((turn @ up).normalized())),
                            ("Out", tuple((turn @ ahead).normalized())),
                            ("Material", materials.ensure_slime_material(settings.venom_color,
                                                                         settings.venom_metallic)),
                            ("Effect Clock", own), ("Jaw Drop", 1.0 - 2.0 * materials.MOUTH_UPPER)):
            if ids.get(name) is not None:
                mod[ids[name]] = value
        _drive_time(ob, mod, ids, own, mask)
    ob.update_tag()


def _sync_split(settings, mask, collection, place, arm, head, eyes, shown, split, fps, own):
    """(1.33) Strands of goo across the mask as it splits open (`split`: materials.face_beats' (open at, frames it
    takes, close at or None); with Slime Strands): an object riding on her head as the jaws' strands do, the same node
    tree, its strands across her face (Up: from her right to her left) at SPLIT_ACROSS down the middle, their roots
    on the mask's edges (back on her cheeks: mmdd_recede), stretching as it opens, most of them snapping; gone when
    there is no split."""
    from .effect import EYE_SHIFT
    from .model import split_patterns

    ob = split_slime(mask)
    if split is None:
        if ob is not None:
            _drop(ob)
        return
    if ob is None:
        ob = bpy.data.objects.new(SPLIT, bpy.data.meshes.new(SPLIT))
        collection.objects.link(ob)
        ob[P_ROAR] = mask
        ob[P_PART] = "SPLIT"
        ob.hide_select = True
        ob.modifiers.new("MMD Disperse Slime", "NODES").node_group = node_groups.ensure_slime_group()
    mod = next((m for m in ob.modifiers if m.type == "NODES"), None)
    if mod is not None and (mod.node_group is None
                            or mod.node_group.get("mmd_disperse_version") != node_groups.VERSION):
        mod.node_group = node_groups.ensure_slime_group()
    _ride(ob, place, arm, head)
    open_at, opens, close_at = (float(split[0]), max(float(split[1]), 1.0),
                                float(split[2]) if split[2] is not None else None)
    rng = random.Random(133)
    heights = [gz + rng.uniform(-SPLIT_JITTER, SPLIT_JITTER) for gz in SPLIT_ACROSS]
    s_head, s_eyes = _bones(shown.armature)
    patterns = split_patterns(settings.lock_patterns) if settings.use_lock else []
    spots = [(gx, gz) for gz in heights for gx in (0.0, -SPLIT_EDGE, SPLIT_EDGE)]
    fronts = (_face_points(shown.meshes, shown.armature, s_head, s_eyes, spots, patterns)
              if s_head is not None and all(e is not None for e in s_eyes) else [None] * len(spots))
    left, right = eyes[0].head_local, eyes[1].head_local
    size = (right - left).length
    axis = (right - left).normalized()
    ahead = _ahead(head, eyes)
    up = Vector((0.0, 0.0, 1.0))
    mid = (left + right) / 2.0 + up * (EYE_SHIFT[1] * size)
    world = arm.matrix_world
    inv = place.inverted()
    turn = inv.to_3x3() @ world.to_3x3()
    size_w = (world @ right - world @ left).length
    gap = SPLIT_EDGE * size_w  # (half the way across, wide open)
    first = open_at + SLIME_FIRST * opens
    window = SPLIT_SNAP[1] * fps
    order = list(range(len(heights)))
    rng.shuffle(order)
    snapping = set(order[:int(round(SPLIT_SNAP[0] * len(heights)))])
    verts, edges = [], []
    attrs = {name: [] for name in SLIME_ATTRS}
    for i, gz in enumerate(heights):
        snap = first + rng.random() * window if i in snapping else 1e9
        seed, thick = rng.random(), rng.uniform(*SLIME_THICK) * SPLIT_THICK[0] * size_w
        thick *= 1.0 + SPLIT_THICK[1] * rng.random() ** 2
        sag = SPLIT_SAG[0] + SPLIT_SAG[1] * rng.random()
        middle, sides = fronts[3 * i], [f for f in fronts[3 * i + 1:3 * i + 3] if f is not None]
        if middle is None:
            continue
        # (her face falls back to her cheeks: the roots sit that much further back when the mask is wide open)
        recede = max(middle - sum(sides) / len(sides), 0.0) * size_w / (gap * gap) if sides else 0.0
        p = inv @ (world @ (mid + up * (gz * size) + ahead * ((middle + SLIME_FRONT) * size)))
        for upper in (1.0, 0.0):
            base = len(verts)
            for k in range(SLIME_POINTS):
                verts.append(tuple(p))
                for name, value in (("mmdd_w", k / (SLIME_POINTS - 1.0)), ("mmdd_upper", upper), ("mmdd_gap", gap),
                                    ("mmdd_teeth", 0.0), ("mmdd_snap", snap), ("mmdd_seed", seed),
                                    ("mmdd_thick", thick), ("mmdd_recede", recede), ("mmdd_sag", sag),
                                    ("mmdd_short", 1.0)):
                    attrs[name].append(value)
            edges += [(base + k, base + k + 1) for k in range(SLIME_POINTS - 1)]
    _fill(ob, P_SLIME, verts, edges, attrs)
    if mod is not None:
        ids = node_groups.input_identifiers(mod.node_group)
        for name, value in (("Start", open_at), ("End", close_at + opens if close_at is not None else 1e9),
                            ("Open Frames", opens), ("Close Frames", opens), ("Pull Frames", SLIME_PULL * fps),
                            ("Up", tuple((turn @ axis).normalized())), ("Out", tuple((turn @ ahead).normalized())),
                            ("Material", materials.ensure_slime_material(settings.venom_color,
                                                                         settings.venom_metallic)),
                            ("Effect Clock", own), ("Jaw Drop", 0.0)):
            if ids.get(name) is not None:
                mod[ids[name]] = value
        _drive_time(ob, mod, ids, own, mask)
    ob.update_tag()


def _sync_fangs(settings, mask, collection, place, arm, head, eyes, shown, beats, fps, own):
    """(1.33) The grin's teeth as 3D fangs (3D Fangs, with the grin): an object riding on her head as the tongue does,
    a point for each fang on the grin's middle line (node_groups.build_fangs_group grows them): the upper ones at the
    drawn teeth's points, the lower ones between them (they interlock while the mouth is shut), on her face's front
    (the new outfit's, its unlocked faces), timed as the face's drivers time the grin, the roar and the split; gone
    when off or there is no grin."""
    from .effect import EYE_SHIFT
    from .model import split_patterns

    ob = fangs(mask)
    teeth = beats.get("teeth") if beats else None
    if teeth is None or not beats.get("fangs"):
        if ob is not None:
            _drop(ob)
        return
    if ob is None:
        ob = bpy.data.objects.new(FANGS, bpy.data.meshes.new(FANGS))
        collection.objects.link(ob)
        ob[P_ROAR] = mask
        ob[P_PART] = "FANGS"
        ob.hide_select = True
        ob.modifiers.new("MMD Disperse Fangs", "NODES").node_group = node_groups.ensure_fangs_group()
    mod = next((m for m in ob.modifiers if m.type == "NODES"), None)
    if mod is not None and (mod.node_group is None
                            or mod.node_group.get("mmd_disperse_version") != node_groups.VERSION):
        mod.node_group = node_groups.ensure_fangs_group()
    _ride(ob, place, arm, head)
    shape = materials.TEETH_SHAPE
    spots = []
    for k in range(-6, 7):
        for upper, gx in ((1.0, (k - 0.5) / shape[3]), (0.0, k / shape[3])):
            taper = 1.0 - (gx / shape[1]) ** 2
            if taper >= FANG_FEWEST:
                spots.append((upper, gx, taper))
    s_head, s_eyes = _bones(shown.armature)
    patterns = split_patterns(settings.lock_patterns) if settings.use_lock else []
    fronts = (_face_points(shown.meshes, shown.armature, s_head, s_eyes, [(gx, -shape[0]) for _u, gx, _t in spots],
                           patterns)
              if s_head is not None and all(e is not None for e in s_eyes) else [None] * len(spots))
    left, right = eyes[0].head_local, eyes[1].head_local
    size = (right - left).length
    axis = (right - left).normalized()
    ahead = _ahead(head, eyes)
    up = Vector((0.0, 0.0, 1.0))
    mid = (left + right) / 2.0 + up * (EYE_SHIFT[1] * size)
    world = arm.matrix_world
    inv = place.inverted()
    turn = inv.to_3x3() @ world.to_3x3()
    size_w = (world @ right - world @ left).length
    rng = random.Random(1330)
    verts = []
    attrs = {name: [] for name in ("mmdd_upper", "mmdd_x", "mmdd_taper", "mmdd_len", "mmdd_wide")}
    for (upper, gx, taper), front in zip(spots, fronts):
        rnd = rng.random()
        if front is None:
            continue
        eye_tooth = 1.0 + (FANG_LONG[2] - 1.0) * math.exp(-((abs(gx) - FANG_LONG[3]) / FANG_LONG[4]) ** 2)
        length = 2.0 * shape[2] * math.sqrt(taper) * (FANG_LONG[0] + FANG_LONG[1] * rnd) * eye_tooth * size_w
        p = inv @ (world @ (mid + up * (-shape[0] * size) + axis * (gx * size) + ahead * ((front - FANG_SINK) * size)))
        verts.append(tuple(p))
        for name, value in (("mmdd_upper", upper), ("mmdd_x", gx * size_w), ("mmdd_taper", taper),
                            ("mmdd_len", length), ("mmdd_wide", FANG_WIDE * math.sqrt(taper) * size_w)):
            attrs[name].append(value)
    _fill(ob, P_SLIME, verts, [], attrs)
    if mod is not None:
        roar = beats.get("roar") if getattr(settings, "venom_roar", False) else None
        split = beats.get("split")
        shut = beats.get("shut") or (1e9, 1e9)
        ids = node_groups.input_identifiers(mod.node_group)
        values = [("Grin From", float(teeth[0])), ("Grin To", float(teeth[1])), ("Shut From", float(shut[0])),
                  ("Shut To", float(shut[1])), ("Gap", materials.MOUTH_GAP * size_w),
                  ("Upper", materials.MOUTH_UPPER), ("Up", tuple((turn @ up).normalized())),
                  ("Out", tuple((turn @ ahead).normalized())), ("Material", materials.ensure_fang_material()),
                  ("Effect Clock", own),
                  ("Mouth Start", float(roar[0]) if roar else -1e6), ("Mouth End", float(roar[1]) if roar else -1e6),
                  ("Open Frames", materials.ROAR_OPEN[0] * fps), ("Close Frames", materials.ROAR_OPEN[1] * fps),
                  ("Split At", float(split[0]) if split else 1e9), ("Split Frames", float(split[1]) if split else 5.0),
                  ("Split Close", float(split[2]) if split and split[2] is not None else 1e9),
                  ("Split Width", 0.85 * materials.SPLIT_SHAPE[0] * size_w if split else 0.0)]
        for name, value in values:
            if ids.get(name) is not None:
                mod[ids[name]] = value
        _drive_time(ob, mod, ids, own, mask)
    ob.update_tag()


def _mouth(arm, head, eyes, lips=None):
    """(where the tongue starts, the way it heads out, up, her eye distance) in the world, rest pose: just behind her
    lips (`lips`: _lips) on the line under her eyes, heading a little down."""
    left, right = eyes[0].head_local, eyes[1].head_local
    size = (right - left).length
    ahead = _ahead(head, eyes)
    up = Vector((0.0, 0.0, 1.0))
    deep = (lips - LIPS[0] * size) if lips is not None else MOUTH[1] * size
    point = (left + right) / 2.0 - up * (MOUTH[0] * size) + ahead * deep
    out = (ahead * math.cos(DOWN) - up * math.sin(DOWN)).normalized()
    world = arm.matrix_world
    turn = world.to_3x3()
    return (world @ point, (turn @ out).normalized(), (turn @ up).normalized(),
            (world @ right - world @ left).length)


def _tilt_sign(bone, ahead):
    """+1 or -1: the way round `bone`'s own X axis that turns her face up (its tip back, away from `ahead`, armature
    space)."""
    z_axis = bone.matrix_local.to_3x3().col[2]
    return -1.0 if z_axis.dot(ahead) > 0.0 else 1.0


def sync(settings, mask, models, beats):
    """The roar as the face's `beats` time it (materials.face_beats: its "roar" (start, end) frames, "fps"); taken away
    when there is none (Roar off, no eyes, no room for it) or no head or eye bones. 1.33: and the strands of goo across
    the mask as it splits (its "split", with Slime Strands), roar or not."""
    if mask is None:
        return
    model = next(iter(models), None) if models else None
    arm = model.armature if model is not None else None
    head, eyes = _bones(arm)
    span = beats.get("roar") if beats else None
    split = beats.get("split") if beats and getattr(settings, "venom_slime", False) else None
    roaring = getattr(settings, "venom_roar", False) and span is not None
    fanged = bool(beats and beats.get("teeth") is not None and beats.get("fangs"))
    if head is None or any(e is None for e in eyes) or not (roaring or split is not None or fanged):
        remove(mask)
        return
    scene = settings.id_data
    fps = float(beats.get("fps", scene.render.fps / scene.render.fps_base))
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    own = clock.has_time(mask)  # (1.30: it comes out and sways by the transformation's own time)
    # (her lips on the face that shows: the new outfit's, measured on its own skeleton; our objects ride on her head
    # from just behind them)
    shown = models[-1]
    s_head, s_eyes = _bones(shown.armature)
    lips = (_lips(shown.meshes, shown.armature, s_head, s_eyes)
            if s_head is not None and all(e is not None for e in s_eyes) else None)
    point, out, up, size = _mouth(arm, head, eyes, lips)
    side = out.cross(up).normalized()
    lift = side.cross(out).normalized()
    place = Matrix(((side.x, out.x, lift.x, point.x), (side.y, out.y, lift.y, point.y),
                    (side.z, out.z, lift.z, point.z), (0.0, 0.0, 0.0, 1.0)))
    # --- (1.33) strands across the mask as it splits
    _sync_split(settings, mask, collection, place, arm, head, eyes, shown, split, fps, own)
    # --- (1.33) the grin's 3D fangs
    _sync_fangs(settings, mask, collection, place, arm, head, eyes, shown, beats, fps, own)
    if not roaring:
        remove(mask, keep=("SPLIT", "FANGS"))
        return
    start, end = float(span[0]), float(span[1])
    # --- the tongue
    tongue_ob = tongue(mask)
    if tongue_ob is None:
        tongue_ob = bpy.data.objects.new(TONGUE, bpy.data.meshes.new(TONGUE))
        collection.objects.link(tongue_ob)
        tongue_ob[P_ROAR] = mask
        tongue_ob.hide_select = True
        mod = tongue_ob.modifiers.new("MMD Disperse Tongue", "NODES")
        mod.node_group = node_groups.ensure_tongue_group()
    mod = next((m for m in tongue_ob.modifiers if m.type == "NODES"), None)
    if mod is not None and mod.node_group is not None and mod.node_group.get("mmd_disperse_version") != \
            node_groups.VERSION:
        mod.node_group = node_groups.ensure_tongue_group()
    _ride(tongue_ob, place, arm, head)
    height = max(settings.size_reference, 1e-3)
    if mod is not None:
        ids = node_groups.input_identifiers(mod.node_group)
        for name, value in (("Length", TONGUE_LENGTH * height), ("Width", TONGUE_WIDTH * size),
                            ("Flat", TONGUE_FLAT), ("Start", start + OUT[0] * fps), ("End", end - OUT[2] * fps),
                            ("Out Frames", OUT[1] * fps), ("Material", materials.ensure_tongue_material()),
                            ("Effect Clock", own),
                            ("Drool Material", materials.ensure_drool_material()),
                            ("Drool", bool(getattr(settings, "venom_slime", False)))):
            if ids.get(name) is not None:
                mod[ids[name]] = value
        _drive_time(tongue_ob, mod, ids, own, mask)
    tongue_ob.update_tag()
    # --- (1.31) strands of slime between its jaws
    _sync_slime(settings, mask, collection, place, arm, head, eyes, shown, (start, end), fps, own)
    # --- her head tilting back
    empty = next((ob for ob in objects(mask) if ob.type == "EMPTY"), None)
    if empty is None:
        empty = bpy.data.objects.new(TILT, None)
        collection.objects.link(empty)
        empty[P_ROAR] = mask
        empty.hide_select = True
        empty.empty_display_size = 0.01
    _drop_constraint(empty)
    neck = _neck(arm, head)
    empty[P_BONE] = [arm.name, neck.name]
    empty.rotation_mode = "XYZ"
    angle = TILT_ANGLE * _tilt_sign(neck, _ahead(head, eyes))
    clock.drive(empty, "rotation_euler", "%.5f * smoothstep(%.2f, %.2f, frame) * (1 - smoothstep(%.2f, %.2f, frame))"
                % (angle, start, start + TILT_TIMES[0] * fps, end - TILT_TIMES[1] * fps, end), mask, 0)
    pb = arm.pose.bones[neck.name]
    tilt = pb.constraints.new("COPY_ROTATION")
    tilt.name = CONSTRAINT
    tilt.target = empty
    tilt.use_x, tilt.use_y, tilt.use_z = True, False, False
    tilt.mix_mode = "AFTER"
    tilt.target_space = "WORLD"  # (the empty has no parent; its Local Space reads as no turn at all)
    tilt.owner_space = "LOCAL"
