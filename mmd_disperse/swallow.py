"""The symbiote swallows her hair (1.34): while the goo coat covers her head, the goo runs up her hair and reels it
into her head (node_groups.build_swallow_group, a modifier on the meshes her hair is on), and a dome of goo rounds off
her head where the model has no skull under its hair; as the goo snaps back (or before it leaves her face) the hair
comes out again.

Her hair: the faces whose material has one of HAIR_WORDS in its name; the old model's when they are locked (they stay
on her: their materials get the goo coat, materials.add_swallow), else the new outfit's (in the goo already)."""
import fnmatch
import hashlib
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import clock, materials, node_groups
from . import model as mdl

P_SWALLOW = "mmd_disperse_swallow"  # on the meshes we put the modifier on, and on the dome: the mask of their effect
P_PART = "mmd_disperse_swallow_part"  # on the dome: "SKULL"
P_KEY = "mmd_disperse_swallow_key"  # on a hair mesh's data: which points node_groups.ATTR_HAIR was written for
P_SKULL = "mmd_disperse_skull_key"  # on the dome: what its mesh was made from
NAME = "MMD Disperse Swallow"  # the modifier
SKULL = "MMD Disperse Skull"  # the dome
HAIR_WORDS = ("hair", "髪", "发", "髮")  # a material with one of these in its name is hair
SKULL_MIDDLE = (0.95, 0.15)  # the middle of her head: this far behind her eyes and up (eye distances) ...
SKULL_HALF = (1.42, 1.62, 1.6)  # ... the dome round it this far across, front to back and up (half sizes) ...
SKULL_INSET = 0.05  # ... kept this far inside her face where she has one (the new outfit's unlocked faces) ...
SKULL_SMOOTH = 8  # ... smoothed this many times with its neighbours ...
SKULL_GRID = (40, 20)  # ... made of this many segments round and rings from top to bottom
INSIDE = 0.45  # the hair is reeled in this near the middle of her head (eye distances)
SOFT = 0.3  # the goo's edge on it this soft ...
GRAB = 0.35  # ... this far out from its roots (eye distances; then as far again as it has gone in: only what is about
# to go in is goo, the rest streams in as it was - all of it turned black at once read as a mass of black wires)
TIMES = (0.0, 0.45, 0.35)  # it starts this many seconds before the goo covers her eyes and takes this many (the hair
# over her face goes in as her eyes open); it comes out again in this many as the goo snaps back (or before the goo
# leaves her eyes)
SLACK = 0.25  # the hair may swing out this much farther than at rest (a share of how far it reaches)


def _ours(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_SWALLOW) == mask]


def skull(mask):
    """The dome of goo of `mask`'s effect, or None."""
    return next((ob for ob in _ours(mask) if ob.type == "MESH" and ob.get(P_PART) == "SKULL"), None)


def hair_meshes(mask):
    """The meshes of `mask`'s effect the goo swallows hair on."""
    return [ob for ob in _ours(mask) if ob.type == "MESH" and ob.get(P_PART) is None]


def _drop_drivers(ob, mod):
    ad = ob.animation_data
    if ad is None:
        return
    prefix = 'modifiers["%s"]' % mod.name
    for fc in [fc for fc in ad.drivers if fc.data_path.startswith(prefix)]:
        ad.drivers.remove(fc)


def clear(meshes):
    """Our modifier, ATTR_HAIR and the goo coat on her hair's materials off `meshes`."""
    for ob in meshes:
        if ob.type != "MESH":
            continue
        mod = ob.modifiers.get(NAME)
        if mod is not None:
            _drop_drivers(ob, mod)
            ob.modifiers.remove(mod)
        attr = ob.data.attributes.get(node_groups.ATTR_HAIR)
        if attr is not None:
            ob.data.attributes.remove(attr)
        if P_KEY in ob.data:
            del ob.data[P_KEY]
        for slot in ob.material_slots:
            if slot.material is not None:
                materials.remove_swallow(slot.material)
        if P_SWALLOW in ob:
            del ob[P_SWALLOW]


def _drop_skull(ob):
    try:
        ob.driver_remove("scale")
    except TypeError:
        pass
    data = ob.data
    bpy.data.objects.remove(ob)
    if data is not None and data.users == 0:
        bpy.data.meshes.remove(data)


def remove(mask, models=()):
    """All of it gone for `mask`'s effect (and off the meshes of `models`)."""
    clear(hair_meshes(mask) + [ob for model in models for ob in model.meshes])
    for ob in [o for o in _ours(mask) if o.get(P_PART) == "SKULL"]:
        _drop_skull(ob)


def _hair_faces(ob, patterns, locked):
    """Per face of mesh `ob`: hair (its material has a HAIR_WORDS word in its name) that is locked (`locked`: the old
    model's, it stays on her) or that is not (the new outfit's, in the goo)."""
    me = ob.data
    keys = [mdl.material_key(s.material) if s.material is not None else "" for s in ob.material_slots]
    hair = np.array([bool(k) and any(w in k for w in HAIR_WORDS) for k in keys] or [False], dtype=bool)
    lock = np.array([any(fnmatch.fnmatchcase(k, p) for p in patterns) for k in keys] or [False], dtype=bool)
    want = hair & (lock if locked else ~lock)
    index = np.zeros(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get("material_index", index)
    return want[np.clip(index, 0, len(want) - 1)]


def _points_of(ob, faces):
    """Per point of `ob`: True when it is a corner of one of `faces` (a bool per face)."""
    me = ob.data
    starts = np.zeros(len(me.polygons), dtype=np.int32)
    totals = np.zeros(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get("loop_start", starts)
    me.polygons.foreach_get("loop_total", totals)
    loops = np.zeros(len(me.loops), dtype=np.int32)
    me.loops.foreach_get("vertex_index", loops)
    order = np.argsort(starts, kind="stable")  # (the loops of each face in the order they come)
    used = np.zeros(len(me.vertices), dtype=bool)
    used[loops[np.repeat(faces[order], totals[order])]] = True
    return used


def _rest(ob, space):
    """The points of mesh `ob` at rest in the space whose matrix (world to it) is `space` (n x 3, float64)."""
    me = ob.data
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    m = np.array(space @ ob.matrix_world, dtype=np.float64)
    return co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def _frame(head, eyes):
    """(the middle of her head, across, ahead, up, her eye distance) in her armature's space, at rest."""
    from .roar import _ahead

    left, right = eyes[0].head_local, eyes[1].head_local
    size = (right - left).length
    ahead = _ahead(head, eyes)
    up = Vector((0.0, 0.0, 1.0))
    side = ahead.cross(up).normalized()  # (across, ahead, up: a right-handed frame)
    middle = (left + right) / 2.0 - ahead * (SKULL_MIDDLE[0] * size) + up * (SKULL_MIDDLE[1] * size)
    return middle, side, ahead, up, size


def _directions():
    """The dome's points as directions from its middle (across, ahead, up), its top first and its bottom last, and
    its faces."""
    segments, rings = SKULL_GRID
    dirs = [(0.0, 0.0, 1.0)]
    for j in range(1, rings):
        theta = math.pi * j / rings
        for i in range(segments):
            phi = 2.0 * math.pi * i / segments
            dirs.append((math.sin(theta) * math.cos(phi), math.sin(theta) * math.sin(phi), math.cos(theta)))
    dirs.append((0.0, 0.0, -1.0))
    bottom = len(dirs) - 1
    faces = []
    for i in range(segments):  # (the top fan, the quads between the rings, the bottom fan)
        faces.append((0, 1 + i, 1 + (i + 1) % segments))
    for j in range(rings - 2):
        a, b = 1 + j * segments, 1 + (j + 1) * segments
        for i in range(segments):
            k = (i + 1) % segments
            faces.append((a + i, b + i, b + k, a + k))
    last = 1 + (rings - 2) * segments
    for i in range(segments):
        faces.append((last + (i + 1) % segments, last + i, bottom))
    return np.array(dirs, dtype=np.float64), faces


def _neighbours():
    """For each of the dome's points (as _directions), the points next to it."""
    segments, rings = SKULL_GRID
    bottom = 1 + (rings - 1) * segments
    out = [list(range(1, 1 + segments))]
    for j in range(rings - 1):
        for i in range(segments):
            k = 1 + j * segments + i
            near = [1 + j * segments + (i + 1) % segments, 1 + j * segments + (i - 1) % segments]
            near.append(0 if j == 0 else k - segments)
            near.append(bottom if j == rings - 2 else k + segments)
            out.append(near)
    out.append(list(range(1 + (rings - 2) * segments, 1 + (rings - 1) * segments)))
    return out


def _skin(shown, patterns, middle, size):
    """A BVH tree of the new outfit's unlocked faces that are not hair round her head (its armature's space, at rest),
    or None."""
    space = shown.armature.matrix_world.inverted()
    verts, polys = [], []
    for ob in shown.meshes:
        me = ob.data
        if ob.type != "MESH" or not len(me.polygons):
            continue
        co = _rest(ob, space)
        near = np.linalg.norm(co - np.array(middle), axis=1) < 4.0 * size
        if not near.any():
            continue
        keys = [mdl.material_key(s.material) if s.material is not None else "" for s in ob.material_slots]
        free = np.array([not any(fnmatch.fnmatchcase(k, p) for p in patterns) and not any(w in k for w in HAIR_WORDS)
                         for k in keys] or [True], dtype=bool)
        index = np.zeros(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("material_index", index)
        starts = np.zeros(len(me.polygons), dtype=np.int32)
        totals = np.zeros(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("loop_start", starts)
        me.polygons.foreach_get("loop_total", totals)
        loops = np.zeros(len(me.loops), dtype=np.int32)
        me.loops.foreach_get("vertex_index", loops)
        first = loops[np.clip(starts, 0, max(len(loops) - 1, 0))]
        chosen = np.nonzero(free[np.clip(index, 0, len(free) - 1)] & near[first])[0]
        if not len(chosen):
            continue
        offset = len(verts)
        verts.extend(map(tuple, co))
        polys.extend([int(v) + offset for v in loops[starts[f]:starts[f] + totals[f]]] for f in chosen)
    return BVHTree.FromPolygons(verts, polys, all_triangles=False) if polys else None


def _radii(shown, patterns):
    """How far the dome reaches from the middle of her head in each of its directions (eye distances): an egg round
    it (SKULL_HALF), but inside her face (SKULL_INSET) wherever the new outfit has one there, smoothed."""
    from .roar import _bones

    head, eyes = _bones(shown.armature)
    dirs, _faces = _directions()
    a, b, c = SKULL_HALF
    egg = 1.0 / np.sqrt((dirs[:, 0] / a) ** 2 + (dirs[:, 1] / b) ** 2 + (dirs[:, 2] / c) ** 2)
    if head is None or any(e is None for e in eyes):
        return egg
    middle, side, ahead, up, size = _frame(head, eyes)
    tree = _skin(shown, patterns, middle, size)
    cap = egg.copy()
    if tree is not None:
        for k, (x, y, z) in enumerate(dirs):
            way = side * x + ahead * y + up * z
            hit = tree.ray_cast(middle, way, float(egg[k]) * size * 1.5)
            if hit[0] is not None:
                cap[k] = min(cap[k], hit[3] / size - SKULL_INSET)
    cap = np.maximum(cap, 0.2)
    r = cap.copy()
    near = _neighbours()
    for _ in range(SKULL_SMOOTH):
        r = np.minimum(np.array([(r[k] + r[n].mean()) / 2.0 for k, n in enumerate(near)]), cap)
    return r


def _skull_mesh(name, radii, size_w):
    """The dome's mesh (in its object's space: across, ahead, up; world units) with the goo's smear coordinates."""
    dirs, faces = _directions()
    verts = dirs * (radii * size_w)[:, None]
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    for poly in me.polygons:
        poly.use_smooth = True
    mean = float(np.mean(radii)) * size_w
    theta = np.arccos(np.clip(dirs[:, 2], -1.0, 1.0))
    phi = np.mod(np.arctan2(dirs[:, 1], dirs[:, 0]), 2.0 * math.pi)
    for attr_name, values in (("mmdd_goo_s", theta * mean), ("mmdd_goo_v", phi / (2.0 * math.pi)),
                              ("mmdd_venom_radius", np.full(len(dirs), mean))):
        attr = me.attributes.new(attr_name, "FLOAT", "POINT")
        attr.data.foreach_set("value", values.astype(np.float32))
    me.update()
    return me


def _write_hair(ob, points):
    """ATTR_HAIR on mesh `ob`: 1 on `points` (a bool per point), written again only when they change."""
    me = ob.data
    key = hashlib.md5(np.packbits(points).tobytes() + str(len(points)).encode()).hexdigest()
    attr = me.attributes.get(node_groups.ATTR_HAIR)
    if attr is not None and me.get(P_KEY) == key and attr.domain == "POINT" and attr.data_type == "FLOAT":
        return
    if attr is not None:
        me.attributes.remove(attr)
    attr = me.attributes.new(node_groups.ATTR_HAIR, "FLOAT", "POINT")
    attr.data.foreach_set("value", points.astype(np.float32))
    me[P_KEY] = key


def _last(ob, mod):
    """Our modifier the last on `ob` (after the effect's own)."""
    mods = list(ob.modifiers)
    at = mods.index(mod)
    if at != len(mods) - 1:
        ob.modifiers.move(at, len(mods) - 1)


def back_frames(when, retract, fps):
    """(frame the hair starts coming out again, frames it takes): as the goo snaps back (`retract`: its first frame,
    frames), else just before the goo leaves her eyes (`when`: frame it covers them, frame it leaves them); never when
    it stays."""
    took = TIMES[2] * fps
    if retract is not None:
        return float(retract[0]), took
    if when[1] < when[0] + 1e5:
        return float(when[1]) - took, took
    return 1e9, took


def sync(settings, mask, models, when, retract):
    """The goo swallowing her hair (Swallows Her Hair) as the face's goo times it: `when` (frame the goo coat covers
    her eyes, frame it leaves them; None: no symbiote face), `retract` (first frame, frames the goo snaps back in over;
    None); all of it taken away when off, without a face, eye bones or hair."""
    from .roar import _bones, _drive_time, _ride

    if mask is None:
        return
    base, shown = (models[0], models[-1]) if len(models) >= 2 else (None, None)
    arm = base.armature if base is not None else None
    head, eyes = _bones(arm) if arm is not None else (None, [None, None])
    if (not getattr(settings, "venom_hair", False) or when is None or head is None or any(e is None for e in eyes)
            or shown.armature is None):
        remove(mask, models)
        return
    patterns = mdl.split_patterns(settings.lock_patterns) if settings.use_lock else []
    hairs = []  # (the old model's locked hair: it stays on her; the new outfit's unlocked hair: in the goo)
    for model, locked in ((base, True), (shown, False)):
        for ob in model.meshes:
            if ob.type == "MESH" and len(ob.data.polygons):
                faces = _hair_faces(ob, patterns, locked)
                if faces.any():
                    hairs.append((ob, faces, locked))
    if not hairs:
        remove(mask, models)
        return
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    own = clock.has_time(mask)
    # --- the dome, riding on her head from the middle of it
    middle, side, ahead, up, size = _frame(head, eyes)
    world = arm.matrix_world
    turn = world.to_3x3()
    size_w = (world @ eyes[1].head_local - world @ eyes[0].head_local).length
    axes = [(turn @ v).normalized() for v in (side, ahead, up)]
    centre = world @ middle
    place = Matrix(((axes[0].x, axes[1].x, axes[2].x, centre.x), (axes[0].y, axes[1].y, axes[2].y, centre.y),
                    (axes[0].z, axes[1].z, axes[2].z, centre.z), (0.0, 0.0, 0.0, 1.0)))
    dome = skull(mask)
    if dome is None:
        dome = bpy.data.objects.new(SKULL, bpy.data.meshes.new(SKULL))
        collection.objects.link(dome)
        dome[P_SWALLOW] = mask
        dome[P_PART] = "SKULL"
        dome.hide_select = True
    key = hashlib.md5(repr((sorted((o.name, len(o.data.vertices), len(o.data.polygons)) for o in shown.meshes
                                   if o.type == "MESH"), patterns, SKULL_MIDDLE, SKULL_HALF, SKULL_INSET, SKULL_SMOOTH,
                            SKULL_GRID, round(size_w, 6))).encode()).hexdigest()
    if dome.get(P_SKULL) != key or not len(dome.data.vertices):
        me = _skull_mesh(SKULL, _radii(shown, patterns), size_w)
        old = dome.data
        dome.data = me
        if old is not None and old.users == 0:
            bpy.data.meshes.remove(old)
        dome[P_SKULL] = key
    goo = materials.ensure_goo_material()
    if len(dome.data.materials) != 1 or dome.data.materials[0] != goo:
        dome.data.materials.clear()
        dome.data.materials.append(goo)
    _ride(dome, place, arm, head)
    start, frames = float(when[0]) - TIMES[0] * fps, TIMES[1] * fps
    back, back_n = back_frames(when, retract, fps)
    # (it grows in her head before the hair is reeled in, and shrinks away once the hair is out again)
    expression = "max(0.001, smoothstep(%.2f, %.2f, frame) * (1 - smoothstep(%.2f, %.2f, frame)))" % (
        start, start + node_groups.SWALLOW_REEL * frames, back + 0.6 * back_n, back + back_n)
    for i in range(3):
        clock.drive(dome, "scale", expression, mask, i)
    # --- the modifier on the meshes her hair is on
    group = node_groups.ensure_swallow_group()
    ids = node_groups.input_identifiers(group)
    done = []
    for ob, faces, locked in hairs:
        points = _points_of(ob, faces)
        _write_hair(ob, points)
        mod = ob.modifiers.get(NAME)
        if mod is None:
            mod = ob.modifiers.new(NAME, "NODES")
        if mod.node_group != group:
            mod.node_group = group
        _last(ob, mod)
        ob[P_SWALLOW] = mask
        s = ob.matrix_world.to_scale()
        scale = max((abs(s.x) + abs(s.y) + abs(s.z)) / 3.0, 1e-9)
        model = base if locked else shown
        m_head, m_eyes = _bones(model.armature)
        m_middle = (model.armature.matrix_world @ _frame(m_head, m_eyes)[0]) if m_head is not None and all(
            e is not None for e in m_eyes) else centre
        far = np.linalg.norm(_rest(ob, Matrix.Identity(4))[points] - np.array(m_middle), axis=1) / size_w
        near = float(np.percentile(far, 2.0)) if len(far) else 1.0
        reach = max(float(far.max()) * (1.0 + SLACK) - INSIDE, 0.0) if len(far) else 0.0
        for name, value in (("Skull", dome), ("Inside", INSIDE * size_w / scale), ("Near", near * size_w / scale),
                            ("Reach", reach * size_w / scale), ("Soft", SOFT * size_w / scale),
                            ("Grab", GRAB * size_w / scale), ("From", start),
                            ("Frames", frames), ("Back From", back), ("Back Frames", back_n), ("Effect Clock", own)):
            if ids.get(name) is not None:
                mod[ids[name]] = value
        _drive_time(ob, mod, ids, own, mask)
        if locked:  # (the old model's hair: its materials get the goo coat)
            used = set(np.unique(_material_indices(ob)[faces]).tolist())
            for k, slot in enumerate(ob.material_slots):
                if k in used and slot.material is not None:
                    materials.add_swallow(slot.material)
                    materials.update_swallow(slot.material, settings.venom_color, settings.venom_metallic)
        ob.update_tag()
        done.append(ob)
    for ob in [o for o in hair_meshes(mask) if o not in done]:
        clear([ob])


def _material_indices(ob):
    me = ob.data
    index = np.zeros(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get("material_index", index)
    return index
