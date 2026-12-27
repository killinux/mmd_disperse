"""Headless checks: build / rebuild / sync / remove restore everything, both directions, no-base mode.

blender -b "Tifa Gantz 18 V2.blend" --factory-startup --python tests/test_api.py -- \
    --target-blend "Tifa Gantz 18 V1.blend" --target-root "Tifa Gantz 18 V1" --base-root "Tifa Gantz 18 V2"
"""

import argparse
import math
import os
import sys
import tempfile
import traceback
import wave

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.kdtree import KDTree

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "tests"))

import mmd_disperse  # noqa: E402
from mmd_disperse import (arrival, beats, compositor, domain, effect, impact, launch, materials,  # noqa: E402
                          motion, particles, presets, ribbons, rings, toon, trails, venom)
from mmd_disperse import shots as camera_moves  # noqa: E402  (the checks use "shots" for their own lists)
from mmd_disperse.arrival import limb_points  # noqa: E402
from mmd_disperse.model import resolve, rest_points_world  # noqa: E402
from mmd_disperse.node_groups import (ATTR_ARRIVAL, ATTR_CUT, ATTR_EDGE, ATTR_HOLO, ATTR_HUSK,  # noqa: E402
                                      ATTR_LAYER, ATTR_AHEAD, ATTR_FRAME, ATTR_LOCK, ATTR_PAINT, ATTR_SHADOW,
                                      ATTR_VARIANT, BASE_GROUP, GLYPHS, RING_STYLES, TARGET_GROUP, VENOM_ATTRS,
                                      VENOM_ENDS, input_identifiers)
from scene_setup import add_model_args, load_models  # noqa: E402

FAILURES = []


def check(cond, message):
    print(("PASS " if cond else "FAIL ") + message, flush=True)  # (Blender's Python ignores PYTHONUNBUFFERED)
    if not cond:
        FAILURES.append(message)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    add_model_args(p)
    return p.parse_args(argv)


def snapshot(models):
    """Everything build() may touch, to compare after remove()."""
    snap = {}
    for model in models:
        snap[model.root.name] = [[round(v, 5) for v in r] for r in model.root.matrix_world]
        for ob in model.meshes:
            snap[ob.name] = {
                "mods": [(m.type, m.name, getattr(m, "object", None) and m.object.name) for m in ob.modifiers],
                "rest": ob.add_rest_position_attribute,
                "attrs": sorted(a.name for a in ob.data.attributes),
                "props": sorted(k for k in ob.keys()),
                "mats": {s.material.name: len(s.material.node_tree.nodes)
                         for s in ob.material_slots if s.material and s.material.node_tree},
            }
    return snap


class FakeLayout:
    """Stands in for UILayout so panel draw() code runs headless; validates names (and icons) it is given."""

    ICONS = set(bpy.types.UILayout.bl_rna.functions["label"].parameters["icon"].enum_items.keys())

    def __init__(self):
        self.errors = []
        self.labels = []  # (1.30: the texts of the labels drawn)

    def _child(self, **_kw):
        child = FakeLayout()
        child.errors = self.errors
        child.labels = self.labels
        return child

    row = column = box = _child

    def _icon(self, kw):
        if kw.get("icon", "NONE") not in self.ICONS:
            self.errors.append("icon " + kw["icon"])

    def separator(self, **_kw):
        pass

    def label(self, **kw):
        self._icon(kw)
        self.labels.append(kw.get("text", ""))

    def prop(self, data, name, **kw):
        self._icon(kw)
        if name not in data.bl_rna.properties:
            self.errors.append("prop " + name)

    def prop_search(self, data, name, search_data, search_name, **_kw):
        self.prop(data, name)
        if search_name not in search_data.bl_rna.properties:
            self.errors.append("search " + search_name)

    def operator_menu_enum(self, idname, prop, **kw):
        self.operator(idname, **kw)

    def template_list(self, list_type, _list_id, data, name, active_data, active_name, **_kw):
        if not hasattr(bpy.types, list_type):
            self.errors.append("list " + list_type)
        for owner, prop in ((data, name), (active_data, active_name)):
            if prop not in owner.bl_rna.properties:
                self.errors.append("prop " + prop)

    def operator(self, idname, **kw):
        self._icon(kw)
        module, name = idname.split(".")
        try:
            getattr(getattr(bpy.ops, module), name).get_rna_type()
        except (AttributeError, KeyError):
            self.errors.append("operator " + idname)
        return type("OpProps", (), {})()


def draw_panels(context, labels=False):
    """The errors drawing every panel of ours (with `labels`: the texts of the labels drawn instead)."""
    from mmd_disperse import ui

    layout = FakeLayout()
    holder = type("PanelSelf", (), {"layout": layout})()
    for cls in ui.classes:
        if not issubclass(cls, bpy.types.Panel):  # (the lists draw their items themselves)
            continue
        if hasattr(cls, "draw_header"):
            cls.draw_header(holder, context)
        cls.draw(holder, context)
    return layout.labels if labels else layout.errors


def evaluated_counts(ob):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    try:
        return len(me.vertices)
    finally:
        ev.to_mesh_clear()


def evaluated_faces_and_edge(ob, name=ATTR_EDGE):
    """Face count of the evaluated mesh and the largest value of attribute `name` on it (glowing flakes ...)."""
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    try:
        attr = me.attributes.get(name)
        top = 0.0
        if attr is not None and len(attr.data):
            values = np.zeros(len(attr.data), dtype=np.float32)
            attr.data.foreach_get("value", values)
            top = float(values.max())
        return len(me.polygons), top
    finally:
        ev.to_mesh_clear()


def evaluated_values(ob, name):
    """Values of attribute `name` on the evaluated mesh (None when it is missing)."""
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    try:
        attr = me.attributes.get(name)
        if attr is None:
            return None
        values = np.zeros(len(attr.data), dtype=np.float32)
        attr.data.foreach_get("value", values)
        return values
    finally:
        ev.to_mesh_clear()


def flake_positions(ob):
    """Object-space positions of the evaluated vertices and which of them glow (the flakes in the air)."""
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    try:
        glow = np.zeros(len(me.vertices), dtype=np.float32)
        me.attributes[ATTR_EDGE].data.foreach_get("value", glow)
        co = np.zeros(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        return co.reshape(-1, 3), glow > 0.0
    finally:
        ev.to_mesh_clear()


def world_flakes(ob):
    """flake_positions() in world space."""
    co, glow = flake_positions(ob)
    mw = np.array(ob.matrix_world, dtype=np.float64)
    return co @ mw[:3, :3].T + mw[:3, 3], glow


def busiest_frame(ob, frames):
    """The frame of `frames` with the most flakes in the air."""
    counts = []
    for f in frames:
        bpy.context.scene.frame_set(f)
        counts.append(int(flake_positions(ob)[1].sum()))
    return frames[int(np.argmax(counts))]


def evaluated_islands(ob):
    """Per vertex of the evaluated mesh: the lowest vertex index of its connected piece (a chunk once cast off)."""
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    try:
        corner_vertex = np.zeros(len(me.loops), dtype=np.int64)
        me.loops.foreach_get("vertex_index", corner_vertex)
        starts = np.zeros(len(me.polygons), dtype=np.int64)
        me.polygons.foreach_get("loop_start", starts)
        label = np.arange(len(me.vertices))
    finally:
        ev.to_mesh_clear()
    face_of = np.repeat(np.arange(len(starts)), np.diff(np.append(starts, len(corner_vertex))))
    while True:
        lowest = np.minimum.reduceat(label[corner_vertex], starts)
        new = label.copy()
        np.minimum.at(new, corner_vertex, lowest[face_of])
        new = new[new]
        if (new == label).all():
            return label
        label = new


def piece_spread(vectors, label):
    """Per piece: how far its vectors stray from the piece's mean (0 when the piece moved as a whole)."""
    ids, inv = np.unique(label, return_inverse=True)
    mean = np.zeros((len(ids), 3))
    np.add.at(mean, inv, vectors)
    mean /= np.bincount(inv)[:, None]
    spread = np.zeros(len(ids))
    np.maximum.at(spread, inv, np.linalg.norm(vectors - mean[inv], axis=1))
    return spread


def fcurves(ob, path):
    """F-curves of `ob` animating `path` (Blender 5.0+ keeps them per action slot)."""
    ad = ob.animation_data
    action = ad.action if ad is not None else None
    if action is None:
        return []
    curves = getattr(action, "fcurves", None)
    if curves is None:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(action, ad.action_slot)
        curves = bag.fcurves if bag is not None else []
    return [fc for fc in curves if fc.data_path == path]


def white_flash(scene):
    """(node, its drivers) of the compositor's white flash."""
    tree = scene.compositing_node_group if hasattr(scene, "compositing_node_group") else scene.node_tree
    node = tree.nodes.get(compositor.FLASH_NAME) if tree is not None else None
    drivers = tree.animation_data.drivers if tree is not None and tree.animation_data else []
    return node, [d for d in drivers if compositor.FLASH_NAME in d.data_path]


def white_flash_value(scene):
    """How far the white flash blends to white at the current frame (as driven)."""
    node = white_flash(scene)[0]
    sock = node.inputs["Fac"] if "Fac" in node.inputs else next(s for s in node.inputs if s.identifier == "Factor_Float")
    return float(sock.default_value)


def instance_count(ob):
    deps = bpy.context.evaluated_depsgraph_get()
    return sum(1 for inst in deps.object_instances
               if inst.is_instance and inst.parent is not None and inst.parent.original == ob)


def instance_scales(ob):
    """Sizes (length of the scale vector) of the instances `ob` makes."""
    deps = bpy.context.evaluated_depsgraph_get()
    return np.array([inst.matrix_world.to_scale().length for inst in deps.object_instances
                     if inst.is_instance and inst.parent is not None and inst.parent.original == ob])


def instance_positions(ob):
    """World positions of the instances (stars, petals ...) `ob` makes, in their order."""
    deps = bpy.context.evaluated_depsgraph_get()
    return np.array([tuple(inst.matrix_world.translation) for inst in deps.object_instances
                     if inst.is_instance and inst.parent is not None and inst.parent.original == ob]).reshape(-1, 3)


def evaluated_positions(ob):
    """Object-space positions of the evaluated vertices."""
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    try:
        co = np.zeros(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
    finally:
        ev.to_mesh_clear()
    return co.reshape(-1, 3)


def world_vertices(ob, name=ATTR_EDGE):
    """World positions of the evaluated vertices and attribute `name` on them."""
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    try:
        co = np.zeros(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        values = np.zeros(len(me.vertices), dtype=np.float32)
        attr = me.attributes.get(name)
        if attr is not None and attr.domain == "POINT":
            attr.data.foreach_get("value", values)
    finally:
        ev.to_mesh_clear()
    mw = np.array(ob.matrix_world, dtype=np.float64)
    return co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3], values


def chain(mat):
    """Name prefixes of our shader nodes between the material output and the surface, output first."""
    out = next(n for n in mat.node_tree.nodes
               if n.bl_idname == "ShaderNodeOutputMaterial" and n.inputs["Surface"].links)
    names = []
    socket = out.inputs["Surface"]
    while socket.links:
        node = socket.links[0].from_node
        place = materials._place(node)
        if place is None:
            break
        names.append(node.name.rsplit(" ", 1)[0])
        socket = node.inputs[place[1]]
    return names


def material_values(ob, name, attribute):
    """Values of the point attribute `attribute` on the evaluated vertices of the faces drawn with material `name`."""
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    try:
        names = [m.name if m is not None else "" for m in me.materials]
        attr = me.attributes.get(attribute)
        if name not in names or attr is None or attr.domain != "POINT" or not len(me.polygons):
            return np.zeros(0)
        face_material = np.zeros(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("material_index", face_material)
        totals = np.zeros(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("loop_total", totals)
        corner_vertex = np.zeros(len(me.loops), dtype=np.int32)
        me.loops.foreach_get("vertex_index", corner_vertex)
        picked = np.repeat(face_material == names.index(name), totals)
        values = np.zeros(len(attr.data), dtype=np.float32)
        attr.data.foreach_get("value", values)
        return values[np.unique(corner_vertex[picked])]
    finally:
        ev.to_mesh_clear()


def material_points(ob, name, others=False):
    """World positions of the evaluated vertices of the faces drawn with material `name` (with `others`, of the faces
    drawn with any other material)."""
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    try:
        names = [m.name if m is not None else "" for m in me.materials]
        if not len(me.polygons):
            return np.zeros((0, 3))
        face_material = np.zeros(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("material_index", face_material)
        totals = np.zeros(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("loop_total", totals)
        corner_vertex = np.zeros(len(me.loops), dtype=np.int32)
        me.loops.foreach_get("vertex_index", corner_vertex)
        drawn = face_material == (names.index(name) if name in names else -1)
        picked = np.repeat(~drawn if others else drawn, totals)
        co = np.zeros(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)[np.unique(corner_vertex[picked])]
    finally:
        ev.to_mesh_clear()
    mw = np.array(ob.matrix_world, dtype=np.float64)
    return co @ mw[:3, :3].T + mw[:3, 3]


def goo_points(ob):
    """World positions of the evaluated vertices drawn with the symbiote's goo (its tendrils and strands)."""
    return material_points(ob, materials.GOO_MATERIAL)


def surface_distance(points, ob):
    """Distance of world `points` to the skinned surface of mesh `ob` (our modifier off)."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    mw = np.array(ob.matrix_world, dtype=np.float64)
    world = skinned(ob).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
    me = ob.data
    me.calc_loop_triangles()
    tris = np.zeros(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tris)
    bvh = BVHTree.FromPolygons(world.tolist(), tris.reshape(-1, 3).tolist(), all_triangles=True)
    return np.array([bvh.find_nearest(Vector(p))[3] for p in points])


def strand_gaps(skeleton, ob):
    """Per strand of a symbiote skeleton: how far apart its two ends are on the rest pose of `ob`, and its rest length
    (the gap where it was found)."""
    attrs = skeleton.data.attributes
    n = len(skeleton.data.vertices)

    def values(name, size=1, prop="value", dtype=np.float32):
        arr = np.zeros(n * size, dtype=dtype)
        attrs[name].data.foreach_get(prop, arr)
        return arr.reshape(n, size) if size > 1 else arr

    kinds, t, length = values("mmdd_kind"), values("mmdd_t"), values("mmdd_len")
    co = np.zeros(len(ob.data.vertices) * 3, dtype=np.float32)
    ob.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    first = (kinds > 0.5) & (kinds < 1.5) & (t == 0.0)
    ends = []
    for end in VENOM_ENDS:
        index = np.stack([values(name, dtype=np.int32) for name in end[:3]], 1)
        ends.append((co[index] * values(end[3], 3, "vector")[:, :, None]).sum(axis=1))
    return np.linalg.norm(ends[1] - ends[0], axis=1)[first], length[first]


def write_clicks(path, times, seconds, rate=44100, loud=None):
    """A WAV file with a kick-like click at each of `times` (seconds) over quiet noise (each `loud` times as loud)."""
    rng = np.random.default_rng(3)
    data = rng.normal(0.0, 0.004, int(seconds * rate))
    k = np.arange(int(0.08 * rate))
    click = (0.8 * np.sin(2.0 * math.pi * 70.0 * k / rate) * np.exp(-k / (0.015 * rate))
             + rng.normal(0.0, 0.2, len(k)) * np.exp(-k / (0.004 * rate)))
    for j, t in enumerate(times):
        i = int(t * rate)
        n = min(len(k), len(data) - i)
        data[i:i + n] += click[:n] * (loud[j] if loud is not None else 1.0)
    with wave.open(path, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((np.clip(data, -1.0, 1.0) * 32767).astype("<i2").tobytes())


def arrival_values(ob):
    attr = ob.data.attributes.get(ATTR_ARRIVAL)
    if attr is None:
        return None
    values = np.zeros(len(attr.data), dtype=np.float32)
    attr.data.foreach_get("value", values)
    return values


def free_vertices(ob):
    """Per vertex: True when none of its faces is locked (face, hair ...)."""
    me = ob.data
    lock = np.zeros(len(me.polygons), dtype=bool)
    me.attributes[ATTR_LOCK].data.foreach_get("value", lock)
    totals = np.zeros(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_total", totals)
    corner_vertex = np.zeros(len(me.loops), dtype=np.int64)
    me.loops.foreach_get("vertex_index", corner_vertex)
    locked = np.zeros(len(me.vertices), dtype=bool)
    locked[corner_vertex[np.repeat(lock, totals)]] = True
    return ~locked


def locked_faces(ob):
    attr = ob.data.attributes.get(ATTR_LOCK)
    values = np.zeros(len(attr.data), dtype=bool)
    attr.data.foreach_get("value", values)
    return int(values.sum())


def settings_kept(s):
    """(1.50) The panel's values as they are, for settings_back."""
    return {p.identifier: tuple(v) if hasattr(v, "__len__") and not isinstance(v, (str, set)) else v
            for p in s.bl_rna.properties if not p.is_readonly and p.type not in ("POINTER", "COLLECTION")
            and p.identifier not in ("rna_type", "name") for v in (getattr(s, p.identifier),)}


def settings_back(s, kept):
    now = settings_kept(s)
    for name, value in kept.items():
        if now.get(name) != value:
            try:
                setattr(s, name, value)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass


def fresh_preset(s, key):
    """(1.50) Preset `key` on models without an effect (setting its values syncs nothing: much faster)."""
    if s.mask is not None:
        bpy.ops.mmd_disperse.remove()
    return presets.apply(s, key)


def cue_marks(scene):
    """(1.50) {name: [frames]} of the cues marked on the timeline."""
    from mmd_disperse import cues

    out = {}
    for m in cues._ours(scene):
        out.setdefault(m.name, []).append(m.frame)
    return out


def write_beats(scene, first, gap, count):
    """(1.50) Made-up beats: `count` of them every `gap` frames from frame `first`."""
    fps = scene.render.fps / scene.render.fps_base
    return beats.write(scene, [k * gap / fps for k in range(count)], first, "made up")


def stale_drivers(objects):
    """(1.50) The drivers on `objects` that point at a modifier that is not there: ["object: data path"]."""
    out = []
    for ob in objects:
        ad = ob.animation_data
        for fc in (ad.drivers if ad is not None else []):
            if fc.data_path.startswith('modifiers["'):
                name = fc.data_path[len('modifiers["'):].split('"]', 1)[0]
                if ob.modifiers.get(name) is None:
                    out.append("%s: %s" % (ob.name, fc.data_path))
    return out


def our_modifiers(ob):
    return [m for m in ob.modifiers if m.type == "NODES" and m.node_group
            and m.node_group.name in (TARGET_GROUP, BASE_GROUP)]


def skinned(ob):
    """Vertex positions after skinning only (our node modifier switched off)."""
    mods = our_modifiers(ob)
    for m in mods:
        m.show_viewport = False
    try:
        deps = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(deps)
        me = ev.to_mesh()
        co = np.zeros(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        ev.to_mesh_clear()
        return co.reshape(-1, 3)
    finally:
        for m in mods:
            m.show_viewport = True


def arm_swing(base, target):
    """How far the old and the new outfit move when the old armature lifts the left arm."""
    pb = base.armature.pose.bones.get("腕.L") or base.armature.pose.bones.get("左腕")
    meshes = (base.meshes[0], target.meshes[0])
    before = [skinned(ob) for ob in meshes]
    pb.matrix_basis = Matrix.Rotation(math.radians(60.0), 4, "X")
    bpy.context.view_layer.update()
    after = [skinned(ob) for ob in meshes]
    pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    return [float(np.linalg.norm(a - b, axis=1).max()) for a, b in zip(after, before)]


def run():
    args = parse_args()
    mmd_disperse.register()
    scene = bpy.context.scene
    base_root, target_root = load_models(args)
    # Offset the new outfit like a user would after importing it next to the old one.
    target_root.location.x += 12.0
    bpy.context.view_layer.update()
    base, target = resolve(base_root), resolve(target_root)
    before = snapshot([base, target])

    s = scene.mmd_disperse
    errors = draw_panels(bpy.context)
    check(not errors, "panels draw with an empty setup %s" % errors)
    s.base, s.target = base_root, target_root
    s.use_lock = True
    s.lock_patterns = "Face*;Hair*;Eye*;*Brows*;Eyelashes*;Mouth*;*Teeth*;Inners*"
    s.frame_start, s.frame_end = 1, 100

    # --- build
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build finished")
    mask = s.mask
    check(mask is not None and mask.empty_display_type == "SPHERE", "mask empty created")
    check((target_root.matrix_world.translation - base_root.matrix_world.translation).length < 1e-6
          and sum(c.name.startswith(effect.FOLLOW) for c in target_root.constraints) == 1,
          "new outfit snapped onto the old one (and follows it)")
    for ob in target.meshes + base.meshes:
        check(len(our_modifiers(ob)) == 1, "one effect modifier on " + ob.name)
        names = [m.type for m in ob.modifiers]
        check(names.index("NODES") == names.index("ARMATURE") + 1, "modifier right after armature on " + ob.name)
        check(ob.data.attributes.get(ATTR_LOCK) is not None, "lock attribute on " + ob.name)
    old_move, new_move = arm_swing(base, target)
    check(old_move > 0.02 * effect.model_height(base_root) and new_move > 0.5 * old_move,
          "new outfit follows the old armature (arm lifted: old %.2f, new %.2f)" % (old_move, new_move))
    glow = [s_.material for ob in target.meshes for s_ in ob.material_slots
            if s_.material and s_.material.get(materials.P_GLOW)]
    check(len(glow) > 0, "edge glow injected into %d materials" % len(glow))
    check(not any(m.name.lower().startswith(("face", "hair")) for m in glow), "locked materials not glowing")

    errors = draw_panels(bpy.context)
    check(not errors, "panels draw with a built effect %s" % errors)

    # --- reveal progresses over time
    t_counts, b_counts = [], []
    for f in (1, 30, 60, 100):
        scene.frame_set(f)
        t_counts.append(evaluated_counts(target.meshes[0]))
        b_counts.append(evaluated_counts(base.meshes[0]))
    print("target verts", t_counts, "base verts", b_counts)
    check(t_counts[0] == 0, "new outfit hidden at the start")
    check(b_counts[0] == len(base.meshes[0].data.vertices), "old outfit complete at the start")
    check(b_counts[-1] < b_counts[1] < b_counts[0], "old outfit is consumed over time")
    check(t_counts[-1] > 0, "new outfit visible at the end")
    check(evaluated_counts(target.meshes[0]) < len(target.meshes[0].data.vertices), "locked parts removed from new")

    # --- live sync of a parameter
    s.wire_radius = 0.123
    mod = our_modifiers(target.meshes[0])[0]
    key = input_identifiers(mod.node_group)["Wire Radius"]
    check(abs(mod[key] - 0.123) < 1e-6, "panel change synced to modifier")
    s.edge_glow = False
    check(not any(m.get(materials.P_GLOW) for m in glow), "edge glow removed when disabled")
    s.edge_glow = True
    check(all(m.get(materials.P_GLOW) for m in glow), "edge glow re-added when enabled")

    # --- rebuild replaces the old effect
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuild finished")
    masks = [o for o in bpy.data.objects if o.name.startswith(effect.MASK_NAME)]
    check(len(masks) == 1, "single mask after rebuild (%d)" % len(masks))
    check(all(len(our_modifiers(ob)) == 1 for ob in target.meshes + base.meshes), "single modifier after rebuild")
    check(abs(s.wire_radius - 0.123) < 1e-6, "rebuild keeps tuned sizes")

    # --- suit down
    s.direction = "SHRINK"
    bpy.ops.mmd_disperse.build()
    scene.frame_set(1)
    full = evaluated_counts(target.meshes[0])
    scene.frame_set(100)
    check(full > 0 and evaluated_counts(target.meshes[0]) == 0, "suit down: new outfit retracts")
    check(evaluated_counts(base.meshes[0]) == len(base.meshes[0].data.vertices), "suit down: old outfit restored")
    s.direction = "GROW"

    # --- remove restores the scene
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"}, "remove finished")
    after = snapshot([base, target])
    for key_ in before:
        check(before[key_] == after[key_], "restored " + key_)
    check(not any(o.name.startswith(effect.MASK_NAME) for o in bpy.data.objects), "mask deleted")
    check(not any(c.name.startswith(effect.FOLLOW) for pb in target.armature.pose.bones for c in pb.constraints),
          "no pose-copy constraints left on the new armature")

    # --- new outfit only (materialises from nothing)
    s.base = None
    s.use_lock = False
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build without old outfit")
    scene.frame_set(50)
    n50 = evaluated_counts(target.meshes[0])
    check(n50 > 0, "new outfit partially visible mid-way (%d verts)" % n50)
    bpy.ops.mmd_disperse.remove()

    # --- posed space + bloom operator
    s.base = base_root
    s.space = "POSED"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build in posed space")
    check(any(c.type == "COPY_LOCATION" for c in s.mask.constraints), "mask follows the bone when posed")
    check(bpy.ops.mmd_disperse.add_bloom() == {"FINISHED"}, "bloom added")
    check(bpy.ops.mmd_disperse.add_bloom() == {"FINISHED"}, "bloom idempotent")
    bpy.ops.mmd_disperse.remove()
    s.space = "REST"
    height = effect.model_height(base_root)

    # --- along the body, from the chest and both hands and feet at once
    s.path, s.seeds = "SURFACE", "ORIGIN_LIMBS"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build along the body")
    values = {ob.name: arrival_values(ob) for ob in target.meshes + base.meshes}
    check(all(v is not None and np.isfinite(v).all() and v.min() > 0 for v in values.values()),
          "arrival distance on every mesh, finite and positive")
    bv = values[base.meshes[0].name]
    near = np.linalg.norm(rest_points_world(base.meshes[0]) - np.array(limb_points(base.armature)[0]), axis=1)
    near = near < 0.03 * height
    check(near.any() and float(np.median(bv[near])) < 0.15 * float(bv.max()),
          "wave starts at the wrist (%.2f of %.2f)" % (float(np.median(bv[near])), float(bv.max())))
    check(s.mask[effect.P_REACH] > float(bv.max()), "mask grows past the farthest vertex")
    scene.frame_set(1)
    check(evaluated_counts(target.meshes[0]) == 0, "along the body: nothing of the new outfit at frame 1")
    scene.frame_set(100)
    check(evaluated_counts(target.meshes[0]) > 0, "along the body: new outfit there at the end")
    s.seeds = "LIMBS"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build from the hands and feet only")

    # --- sweep up: arrival grows with height
    s.path = "UP"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build sweep up")
    z = rest_points_world(base.meshes[0])[:, 2]
    check(float(np.corrcoef(arrival_values(base.meshes[0]), z)[0, 1]) > 0.999, "sweep up follows the height")
    check(s.mask.empty_display_type == "SINGLE_ARROW", "arrow mask for sweeps")
    s.path = "SPHERE"

    # --- disintegrate into glowing flakes + petals (face, hair ... stay)
    s.use_lock = True
    s.exit_style, s.particles = "FRAGMENTS", "PETAL"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with flakes and petals")
    check(not draw_panels(bpy.context), "panels draw with flakes and petals")
    base_mats = [s_.material for ob in base.meshes for s_ in ob.material_slots if s_.material]
    check(any(m.get(materials.P_GLOW) for m in base_mats), "old outfit materials glow for the flakes")
    scene.frame_set(50)
    faces, glow_top = evaluated_faces_and_edge(base.meshes[0])
    check(glow_top > 0.0, "flakes in the air at frame 50 (glow %.2f)" % glow_top)
    petals = instance_count(base.meshes[0])
    check(petals > 0, "petals released at frame 50 (%d)" % petals)
    # the other shapes: the same flight, each with its material
    for kind, mat_name in (("CUBE", materials.PARTICLE_MATERIAL), ("COIN", materials.COIN_MATERIAL),
                           ("SHARD", materials.ICE_MATERIAL), ("EMBER", materials.PARTICLE_MATERIAL)):
        s.particles = kind
        shape = bpy.data.objects.get(particles.NAMES[kind])
        check(shape is not None and len(shape.data.polygons) > 0 and shape.data.materials[0].name == mat_name
              and instance_count(base.meshes[0]) == petals,
              "%s released like the petals (%d)" % (kind.lower(), instance_count(base.meshes[0])))
    s.particles = "PETAL"
    scene.frame_set(100)
    faces, _ = evaluated_faces_and_edge(base.meshes[0])
    check(faces == locked_faces(base.meshes[0]), "only the shared parts of the old outfit left (%d faces)" % faces)
    check(instance_count(base.meshes[0]) == 0, "every petal gone at the end")

    # --- the wind blows in the world: turning the whole model leaves its direction alone. Without the burst and the
    # swirl the flakes only drift: turned with the model they would land on the old picture turned the same way.
    saved = s.frag_wind_dir[:], s.frag_burst, s.frag_turbulence
    s.frag_wind_dir, s.frag_burst, s.frag_turbulence = (1.0, 0.0, 0.0), 0.0, 0.0
    scene.frame_set(50)
    still, flying = world_flakes(base.meshes[0])
    pivot = np.array(base_root.matrix_world.translation)
    base_root.rotation_euler.z += math.pi / 2
    bpy.context.view_layer.update()
    scene.frame_set(51)
    scene.frame_set(50)
    turned, flying_turned = world_flakes(base.meshes[0])
    base_root.rotation_euler.z -= math.pi / 2
    bpy.context.view_layer.update()
    drift = np.zeros(3)
    if still.shape == turned.shape and flying.any() and (flying == flying_turned).all():
        quarter = np.array(Matrix.Rotation(math.pi / 2, 3, "Z"))
        drift = (turned - ((still - pivot) @ quarter.T + pivot))[flying].mean(axis=0)
    # (I - R) * wind: the wind along +X, turned with the model it would blow along +Y
    check(drift[0] > 0.01 * height and drift[1] < -0.01 * height and abs(drift[0] + drift[1]) < 0.25 * drift[0],
          "the wind keeps its world direction when the model turns (drift off the turned picture %s)"
          % np.round(drift, 3))
    s.frag_wind_dir, s.frag_burst, s.frag_turbulence = saved

    # --- butterflies, then live switch back to shrinking
    s.particles = "BUTTERFLY"
    check(bpy.data.objects.get(particles.BUTTERFLY) is not None, "butterfly shape created")
    scene.frame_set(50)
    check(instance_count(base.meshes[0]) > 0, "butterflies released at frame 50")
    s.particles = "OBJECT"
    s.particle_object = bpy.data.objects.get(particles.PETAL)
    check(not draw_panels(bpy.context), "panels draw with a custom particle object")
    s.exit_style, s.particles = "SHRINK", "NONE"
    check(not any(m.get(materials.P_GLOW) for m in base_mats), "flake glow removed when shrinking again")

    # --- suit down with flakes: the old outfit re-forms from its pieces
    s.exit_style, s.direction = "FRAGMENTS", "SHRINK"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build suit down with flakes")
    scene.frame_set(1)
    check(evaluated_faces_and_edge(base.meshes[0])[0] == locked_faces(base.meshes[0]),
          "suit down: old outfit still in pieces at the start")
    scene.frame_set(100)
    check(evaluated_counts(base.meshes[0]) == len(base.meshes[0].data.vertices), "suit down: old outfit re-formed")
    s.direction = "GROW"

    # --- hologram ahead of the edge, then the glitch
    s.exit_style, s.holo_enable = "SHRINK", True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the hologram")
    target_mats = [s_.material for ob in target.meshes for s_ in ob.material_slots if s_.material]
    check(any(m.get(materials.P_HOLO) for m in target_mats), "hologram added to the new outfit materials")
    scene.frame_set(1)
    check(evaluated_counts(target.meshes[0]) == 0, "hologram: nothing of the new outfit at frame 1")
    scene.frame_set(50)
    check(evaluated_faces_and_edge(target.meshes[0], ATTR_HOLO)[1] > 0.5, "hologram ahead of the edge at frame 50")
    s.holo_enable = False
    check(not any(m.get(materials.P_HOLO) for m in target_mats), "hologram removed when switched off")
    scene.frame_set(50)
    smooth_new, smooth_old = evaluated_counts(target.meshes[0]), evaluated_counts(base.meshes[0])
    scene.frame_set(100)
    end_new, end_old = evaluated_counts(target.meshes[0]), evaluated_counts(base.meshes[0])
    s.glitch_enable = True
    scene.frame_set(1)
    check(evaluated_counts(target.meshes[0]) == 0 and
          evaluated_counts(base.meshes[0]) == len(base.meshes[0].data.vertices), "glitch: untouched at frame 1")
    scene.frame_set(50)
    glitch_new, glitch_old = evaluated_counts(target.meshes[0]), evaluated_counts(base.meshes[0])
    check((glitch_new, glitch_old) != (smooth_new, smooth_old), "glitch slices change frame 50 (%d/%d vs %d/%d)"
          % (glitch_new, glitch_old, smooth_new, smooth_old))
    scene.frame_set(51)
    scene.frame_set(50)
    check((evaluated_counts(target.meshes[0]), evaluated_counts(base.meshes[0])) == (glitch_new, glitch_old),
          "glitch is the same every time frame 50 is shown")
    scene.frame_set(100)
    check((evaluated_counts(target.meshes[0]), evaluated_counts(base.meshes[0])) == (end_new, end_old),
          "glitch: same end state as without it")
    check(bpy.ops.mmd_disperse.add_glitch_fx() == {"FINISHED"}, "RGB split added")
    check(bpy.ops.mmd_disperse.add_glitch_fx() == {"FINISHED"}, "RGB split idempotent")
    tree = scene.compositing_node_group if hasattr(scene, "compositing_node_group") else scene.node_tree
    lens = [n for n in tree.nodes if n.name.startswith(compositor.GLITCH_NAME)]
    drivers = tree.animation_data.drivers if tree.animation_data else []
    check(len(lens) == 1 and len(drivers) == 1 and drivers[0].driver.is_valid, "one lens node driven by the frame")
    check(not draw_panels(bpy.context), "panels draw with hologram and glitch")

    # --- the glitch on the beat: beats found in a click track (two a second from the scene's start); the slices flash
    # most on them and the RGB split spikes on them
    track = os.path.join(tempfile.gettempdir(), "mmdd_beats_test.wav")
    write_clicks(track, [0.5 * i for i in range(10)], 5.5)
    s.beat_audio = track
    check(bpy.ops.mmd_disperse.find_beats() == {"FINISHED"}, "beats found in a click track")
    beat_ob = beats.beat_object()
    fps = scene.render.fps / scene.render.fps_base
    on = [int(round(scene.frame_start + 0.5 * i * fps)) for i in range(10)]
    off = [f + int(round(0.25 * fps)) for f in on]
    check(beat_ob is not None and beat_ob.get(beats.P_BEATS) == 10 and s.beat_sync,
          "ten beats, the glitch follows them (%s)" % (beat_ob.get(beats.P_BEATS) if beat_ob else None))
    pulses = []
    for f_on, f_off in zip(on, off):
        scene.frame_set(f_on)
        a = beat_ob.location.x if beat_ob else 0.0
        scene.frame_set(f_off)
        pulses.append((round(a, 2), round(beat_ob.location.x if beat_ob else 0.0, 2)))
    check(all(a > 0.7 and b_ < 0.2 for a, b_ in pulses), "the beat empty pulses on the beats %s" % pulses)
    mod_ids = input_identifiers(our_modifiers(base.meshes[0])[0].node_group)
    check(our_modifiers(base.meshes[0])[0][mod_ids["Beat Sync"]] and
          our_modifiers(base.meshes[0])[0][mod_ids["Beat Object"]] == beat_ob, "modifiers read the beats")
    # Same frames, the pulse held on and off (its curve muted), so the same slices are in the band either way.
    pulse_curve = next((c for c in beats._fcurves(beat_ob) if c.data_path == "location" and c.array_index == 0), None)
    flashes = {"on": 0, "off": 0}
    if pulse_curve is not None:
        pulse_curve.mute = True
        for f in (30, 40, 50, 60):
            scene.frame_set(f)
            for name, value in (("on", 1.0), ("off", 0.0)):
                beat_ob.location.x = value
                bpy.context.view_layer.update()
                values = evaluated_values(base.meshes[0], ATTR_EDGE)
                flashes[name] += int((values > 0.5).sum()) if values is not None else 0
        pulse_curve.mute = False
    check(flashes["on"] > 3 * max(flashes["off"], 1), "slices flash on the beat %s" % flashes)
    drivers = tree.animation_data.drivers if tree.animation_data else []
    check(len(drivers) == 1 and drivers[0].driver.is_valid and [v.name for v in drivers[0].driver.variables] == ["b"],
          "the RGB split spikes on the beat")
    # The wires flare and the particles pop on the beat (the pulse held on and off at the same frames) ...
    s.particles = "PETAL"
    flare, pop = {"on": 0.0, "off": 0.0}, {"on": 0.0, "off": 0.0}
    if pulse_curve is not None:
        pulse_curve.mute = True
        for f in (40, 50):
            scene.frame_set(f)
            for name, value in (("on", 1.0), ("off", 0.0)):
                beat_ob.location.x = value
                bpy.context.view_layer.update()
                values = evaluated_values(target.meshes[0], ATTR_EDGE)
                flare[name] = max(flare[name], float(values.max()) if values is not None and len(values) else 0.0)
                sizes = instance_scales(base.meshes[0])
                pop[name] += float(sizes.mean()) if len(sizes) else 0.0
        pulse_curve.mute = False
    check(flare["on"] > 1.3 * flare["off"] > 0.0, "the wires flare on the beat %s" % flare)
    check(pop["on"] > 1.3 * pop["off"] > 0.0, "the particles pop on the beat %s" % pop)
    s.particles = "NONE"
    # ... and the finale waits for the next beat: the new outfit lights up first on a beat
    s.finale = True
    finale_mod = our_modifiers(target.meshes[0])[0]
    start = (finale_mod[input_identifiers(finale_mod.node_group)["Finale Start"]]
             * effect._object_scale(target.meshes[0]))
    first = None
    for f in range(1, 101):
        scene.frame_set(f)
        if first is None and s.mask.scale[0] > start * (1.0 + 1e-6):
            first = f
    check(first is not None and first in beats.beat_frames() and start > 0.9 * float(s.mask[effect.P_WAVE]),
          "the finale starts on a beat (frame %s; beats %s)" % (first, beats.beat_frames()))
    s.finale = False
    s.beat_sync = False
    drivers = tree.animation_data.drivers if tree.animation_data else []
    check(not our_modifiers(base.meshes[0])[0][mod_ids["Beat Sync"]] and len(drivers) == 1
          and not drivers[0].driver.variables, "beat sync off: back to the flicker rate")
    s.glitch_enable = False
    scene.frame_set(100)
    grown_faces = evaluated_faces_and_edge(target.meshes[0])[0]

    # --- inner glow: both outfits mark how close each vertex is to the cut, their materials light the back faces
    # there; the dark undersuit: the new outfit first forms dark and takes on its own look behind the edge, so the
    # mask grows that much further
    wave, reach_plain = float(s.mask[effect.P_WAVE]), float(s.mask[effect.P_REACH])
    base_free = [s_.material for ob in base.meshes for s_ in ob.material_slots
                 if s_.material and not s_.material.name.lower().startswith(("face", "hair"))]
    s.inner_glow = True
    check(all(m.get(materials.P_INNER) for m in glow) and any(m.get(materials.P_INNER) for m in base_free),
          "inner glow added to both outfits' materials")
    scene.frame_set(50)
    cut_new, cut_old = evaluated_values(target.meshes[0], ATTR_CUT), evaluated_values(base.meshes[0], ATTR_CUT)
    check(cut_new is not None and cut_old is not None and float(cut_new.max()) > 0.9 and float(cut_old.max()) > 0.9
          and float(cut_new.min()) == 0.0, "inner glow: the cut marked on both outfits at frame 50")
    s.layer_enable = True
    s.holo_enable = True  # every spliced node at once: they run in a fixed order, whatever order they were added in
    order = {tuple(chain(m)) for m in glow}
    check(order == {("MMDD Edge Add", "MMDD Holo Mix", "MMDD Inner Mix", "MMDD Layer Mix")},
          "shader nodes spliced in order (%s)" % order)
    s.holo_enable = False
    check(abs(float(s.mask[effect.P_REACH]) - (wave + s.layer_width)) < 1e-4 * wave,
          "undersuit: the mask grows on by its width (%.3f -> %.3f)" % (reach_plain, float(s.mask[effect.P_REACH])))
    scene.frame_set(50)
    layer = evaluated_values(target.meshes[0], ATTR_LAYER)
    check(layer is not None and (layer > 0.99).any() and (layer < 0.01).any(),
          "undersuit: dark at the edge, the final look behind it at frame 50 (%.0f%% dark)"
          % (100.0 * float((layer > 0.5).mean()) if layer is not None else 0.0))
    scene.frame_set(100)
    layer = evaluated_values(target.meshes[0], ATTR_LAYER)
    check(layer is not None and float(layer.max()) == 0.0, "undersuit: the final look everywhere at the end")
    check(not draw_panels(bpy.context), "panels draw with the undersuit and inner glow")
    s.layer_enable, s.inner_glow = False, False
    check(not any(m.get(materials.P_LAYER) or m.get(materials.P_INNER) for m in glow + base_free)
          and abs(float(s.mask[effect.P_REACH]) - reach_plain) < 1e-4 * reach_plain,
          "undersuit and inner glow removed, the mask back to its length")

    # --- symbiote: black veins on the old outfit ahead of the edge, tendrils and strands of goo bound to its
    # triangles (so they stick to the body when it moves) and the goo undersuit on the new outfit
    old_mesh = base.meshes[0]
    s.venom_enable, s.old_surface = True, "VEINS"
    skeleton = venom.skeleton(old_mesh)
    check(skeleton is not None and venom.skeleton(target.meshes[0]) is None, "symbiote: a skeleton on the old outfit")
    if skeleton is not None:
        sk_attrs = skeleton.data.attributes
        check(all(sk_attrs.get(n) is not None for n in VENOM_ATTRS), "the skeleton carries its bindings and timing")
        n_points = len(skeleton.data.vertices)
        kinds = np.zeros(n_points, dtype=np.float32)
        sk_attrs["mmdd_kind"].data.foreach_get("value", kinds)
        index = np.zeros((6, n_points), dtype=np.int32)
        for i, name in enumerate(VENOM_ENDS[0][:3] + VENOM_ENDS[1][:3]):
            sk_attrs[name].data.foreach_get("value", index[i])
        weights = np.zeros((2, n_points * 3), dtype=np.float32)
        for i, end in enumerate(VENOM_ENDS):
            sk_attrs[end[3]].data.foreach_get("vector", weights[i])
        check(int((kinds < 0.5).sum()) > 100 and int(((kinds > 0.5) & (kinds < 1.5)).sum()) >= 3 * 8,
              "tendrils (%d points) and strands (%d points)" % ((kinds < 0.5).sum(),
                                                              ((kinds > 0.5) & (kinds < 1.5)).sum()))
        check(int((kinds > 1.5).sum()) > 0 and len(skeleton.data.polygons) > 0,
              "webs in the forks of the tendrils (%d points, %d faces)" % ((kinds > 1.5).sum(),
                                                                          len(skeleton.data.polygons)))
        check(index.min() >= 0 and index.max() < len(old_mesh.data.vertices)
              and float(np.abs(weights.reshape(2, -1, 3).sum(axis=2) - 1.0).max()) < 1e-4,
              "every point bound to a triangle of the old outfit")
    veined = set(effect._glow_materials(old_mesh, s))
    check(veined and all(m.get(materials.P_SURFACE) == "VEINS" for m in veined)
          and not any(m.get(materials.P_SURFACE) for m in glow),
          "veins added to the old outfit's materials (%d), not to locked parts or the new outfit" % len(veined))
    scene.frame_set(1)
    check(len(goo_points(old_mesh)) == 0, "symbiote: no goo at frame 1")
    busiest, most = None, 0
    for f in range(10, 100, 5):
        scene.frame_set(f)
        count = len(goo_points(old_mesh))
        if count > most:
            busiest, most = f, count
    check(busiest is not None, "tendrils grow while the edge passes (most at frame %s: %d vertices)" % (busiest, most))
    if busiest is not None:
        scene.frame_set(busiest)
        near = float(np.median(surface_distance(goo_points(old_mesh), old_mesh)))
        pb = base.armature.pose.bones.get("腕.L") or base.armature.pose.bones.get("左腕")
        pb.matrix_basis = Matrix.Rotation(math.radians(60.0), 4, "X")
        bpy.context.view_layer.update()
        lifted = float(np.median(surface_distance(goo_points(old_mesh), old_mesh)))
        pb.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
        check(near < 2.0 * s.venom_thickness and lifted < 2.0 * s.venom_thickness,
              "the goo lies on the body, also with the arm lifted (median distance %.3f / %.3f, radius %.3f)"
              % (near, lifted, s.venom_thickness))
        with_webs = len(goo_points(old_mesh))
        s.venom_webs = False
        without_webs = len(goo_points(old_mesh))
        s.venom_webs = True
        check(with_webs > without_webs, "the webs add goo between the tendrils at frame %d (%d vs %d vertices)"
              % (busiest, with_webs, without_webs))
        vein = evaluated_values(old_mesh, ATTR_AHEAD)
        check(vein is not None and float(vein.max()) > 0.9 and float(vein.min()) == 0.0,
              "veins marked ahead of the edge at frame %d" % busiest)
    scene.frame_set(100)
    check(len(goo_points(old_mesh)) == 0, "every tendril and strand gone at the end")
    s.layer_enable, s.layer_style = True, "GOO"
    styles = [m.node_tree.nodes.get(materials.LAYER + " Style") for m in glow]
    target_mod = our_modifiers(target.meshes[0])[0]
    goo_input = target_mod[input_identifiers(target_mod.node_group)["Goo"]]
    check(all(n is not None and n.outputs[0].default_value == 1.0 for n in styles) and goo_input,
          "goo undersuit: the layer's goo style and the lumpy edge")
    check({tuple(chain(m)) for m in veined} == {("MMDD Surface Mix",)},
          "veins spliced into the old outfit (%s)" % {tuple(chain(m)) for m in veined})
    # liquid metal (T-1000): the goo turns to polished metal everywhere, the tendrils, the goo undersuit and the veins
    s.venom_metallic = 1.0
    goo_bsdfs = [bpy.data.materials[materials.GOO_MATERIAL].node_tree.nodes.get("MMDD Goo BSDF")]
    goo_bsdfs += [m.node_tree.nodes.get(materials.LAYER + " Goo BSDF") for m in glow]
    goo_bsdfs += [m.node_tree.nodes.get(materials.SURFACE + " Goo BSDF") for m in veined]
    check(all(n is not None and n.inputs["Metallic"].default_value == 1.0 for n in goo_bsdfs),
          "liquid metal: every goo shader metallic (%d)" % len(goo_bsdfs))
    s.venom_metallic = 0.0
    skeleton = venom.skeleton(old_mesh)  # (traced again with the webs off and on)
    points = len(skeleton.data.vertices) if skeleton is not None else 0
    s.venom_tendrils += 60
    skeleton = venom.skeleton(old_mesh)
    check(skeleton is not None and len(skeleton.data.vertices) > points,
          "more tendrils: traced again (%d -> %d points)" % (points, len(skeleton.data.vertices) if skeleton else 0))
    s.venom_tendrils -= 60
    # Strands are also looked for in the poses the body takes while it transforms: with the left upper arm coming down
    # against the body and going back, some are bound where surfaces face each other in a pose, farther apart at rest.
    gaps, lengths = strand_gaps(venom.skeleton(old_mesh), old_mesh)
    check(len(gaps) > 0 and float(np.abs(gaps - lengths).max()) < 0.01 * float(lengths.max()),
          "without motion every strand is found on the rest pose (%d)" % len(gaps))
    pb = base.armature.pose.bones.get("腕.L") or base.armature.pose.bones.get("左腕")
    arm_ad = base.armature.animation_data
    arm_action = arm_ad.action if arm_ad is not None else None
    for frame, angle in ((1, 0.0), (50, -40.0), (100, 0.0)):  # (about its X axis: down to the side)
        pb.matrix_basis = Matrix.Rotation(math.radians(angle), 4, "X")
        pb.keyframe_insert("rotation_quaternion" if pb.rotation_mode == "QUATERNION" else "rotation_euler", frame=frame)
    scene.frame_set(100)
    s.venom_strands += 1  # traced again, now with the poses
    gaps, lengths = strand_gaps(venom.skeleton(old_mesh), old_mesh)
    moved = np.abs(gaps - lengths) > 0.25 * lengths
    check(len(gaps) > 0 and int(moved.sum()) >= 2 and scene.frame_current == 100,
          "strands found in the poses: %d of %d bound where the arm comes down (the frame put back)"
          % (int(moved.sum()), len(gaps)))
    if arm_action is None:
        base.armature.animation_data_clear()
    else:
        base.armature.animation_data.action = arm_action
    pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    s.venom_strands -= 1
    check(not draw_panels(bpy.context), "panels draw with the symbiote")
    s.venom_enable = False
    scene.frame_set(busiest or 50)
    check(venom.skeleton(old_mesh) is None and not bpy.data.objects.get(venom.SKELETON)
          and len(goo_points(old_mesh)) == 0, "symbiote off: skeleton and goo gone")
    s.layer_enable, s.layer_style = False, "NANO"

    # --- frost: the old outfit freezes ahead of the edge and ice crystals grow out of it, gone where the edge passed;
    # char: it smoulders instead
    s.old_surface = "FROST"
    check(all(m.get(materials.P_SURFACE) == "FROST" for m in veined)
          and all(m.node_tree.nodes.get(materials.SURFACE + " Ice BSDF") for m in veined)
          and not any(m.node_tree.nodes.get(materials.SURFACE + " Veins") for m in veined),
          "frost replaces the veins in the old outfit's materials")
    crystal_shape = bpy.data.objects.get(particles.CRYSTAL)
    check(crystal_shape is not None and crystal_shape.data.materials[0].name == materials.ICE_MATERIAL,
          "ice crystal shape (ice material)")
    grown = {}
    for f in (1, busiest or 50, 100):
        scene.frame_set(f)
        grown[f] = instance_count(old_mesh)
    check(grown[1] == 0 and grown[busiest or 50] > 0 and grown[100] == 0,
          "ice crystals grow ahead of the edge and are gone where it passed (%s)" % grown)
    # clear ice: between the white frost the light goes through, so EEVEE refracts through those materials; the
    # crystals and shards are clear glass
    clarity = [m.node_tree.nodes.get(materials.SURFACE + " Clarity") for m in veined]
    check(all(n is not None and abs(n.outputs[0].default_value - s.ice_clarity) < 1e-6 for n in clarity)
          and all(materials.P_REFRACT in m for m in veined), "clear ice: refraction on in %d materials" % len(veined))
    ice = bpy.data.materials.get(materials.ICE_MATERIAL)
    ice_bsdf = ice.node_tree.nodes.get("MMDD_BSDF") if ice is not None else None
    transmission = None
    if ice_bsdf is not None:
        transmission = ice_bsdf.inputs.get("Transmission Weight") or ice_bsdf.inputs.get("Transmission")
    check(transmission is not None and transmission.default_value == 1.0
          and (getattr(ice, "use_raytrace_refraction", False) or getattr(ice, "use_screen_refraction", False)),
          "the crystals and shards are clear glass")
    s.ice_clarity = 0.0
    check(not any(materials.P_REFRACT in m for m in veined), "milky ice: the materials' refraction put back")
    s.ice_clarity = 0.5
    # Freeze, then shatter: the old outfit stays whole while the frost covers it and goes all at once when the wave is
    # done (the new outfit forms underneath meanwhile).
    s.exit_timing = "AT_ONCE"
    whole, frozen, drop = None, 0.0, None
    full = len(old_mesh.data.vertices)
    for f in range(5, 101, 5):
        scene.frame_set(f)
        count = evaluated_counts(old_mesh)
        if count == full:
            whole = f
            ahead = evaluated_values(old_mesh, ATTR_AHEAD)
            frozen = float(np.median(ahead)) if ahead is not None else 0.0
        elif drop is None and count < 0.5 * full:
            drop = f
    scene.frame_set(whole or 1)
    crystals_then = instance_count(old_mesh)
    check(whole is not None and whole >= 70 and frozen > 0.9 and crystals_then > 0,
          "frozen over before it goes: whole until frame %s, frost %.2f, %d crystals" % (whole, frozen, crystals_then))
    check(drop is not None and whole is not None and drop - whole <= 15,
          "then it shatters all at once (whole at frame %s, mostly gone at %s)" % (whole, drop))
    scene.frame_set(100)
    check(evaluated_counts(target.meshes[0]) > 0 and instance_count(old_mesh) == 0,
          "the new outfit there at the end, the crystals gone")
    s.exit_timing = "EDGE"
    s.ice_crystals = 0
    scene.frame_set(busiest or 50)
    check(instance_count(old_mesh) == 0, "no crystals with the count at 0")
    s.ice_crystals = 400
    s.old_surface = "CHAR"
    check(all(m.get(materials.P_SURFACE) == "CHAR" and m.node_tree.nodes.get(materials.SURFACE + " Char BSDF")
              for m in veined), "char replaces the frost")
    scene.frame_set(busiest or 50)
    check(instance_count(old_mesh) == 0, "no crystals without frost")
    s.old_surface = "NONE"
    check(not any(m.get(materials.P_SURFACE) for m in base_free)
          and evaluated_values(old_mesh, ATTR_AHEAD) is None, "surface effect off: materials and attribute clean")

    # --- pieces: the new outfit flies in, the old one is cast off in chunks
    s.entrance, s.exit_style = "ASSEMBLE", "CHUNKS"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build fly-in + cast-off")
    check(not draw_panels(bpy.context), "panels draw with fly-in and cast-off")
    scene.frame_set(1)
    check(evaluated_faces_and_edge(target.meshes[0])[0] == 0, "fly-in: no pieces at frame 1")
    check(evaluated_faces_and_edge(base.meshes[0])[0] == len(base.meshes[0].data.polygons),
          "cast-off: old outfit whole at frame 1")
    scene.frame_set(40)
    faces, glow_top = evaluated_faces_and_edge(base.meshes[0])
    check(0 < faces < len(base.meshes[0].data.polygons) and glow_top > 0.0, "cast-off: chunks flying at frame 40")
    scene.frame_set(100)
    check(evaluated_faces_and_edge(target.meshes[0])[0] == grown_faces,
          "fly-in: every piece landed (%d faces)" % grown_faces)
    check(evaluated_faces_and_edge(base.meshes[0])[0] == locked_faces(base.meshes[0]),
          "cast-off: only the shared parts left")

    # --- front and back halves (Kamen Rider Build): printed from the feet up in frames in front of and behind the body,
    # sliding in and clamping shut, when the old outfit goes
    s.entrance, s.exit_style = "CLAMP", "SHRINK"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the clamping halves")
    check(not draw_panels(bpy.context), "panels draw with the clamping halves")
    closing = effect.CLAMP_AT * float(s.mask[effect.P_WAVE])
    moments = {}
    for f in range(1, 101):
        scene.frame_set(f)
        progress = sum(s.mask.matrix_world.to_scale()) / 3.0 / closing
        for name, at in (("printing", 0.15), ("sliding", 0.6), ("closed", 1.12)):
            if name not in moments and progress >= at:
                moments[name] = f
    check(len(moments) == 3, "the halves print, slide and close within the frames (%s)" % moments)
    new_mesh, old_mesh = target.meshes[0], base.meshes[0]
    spans = {}
    for name, f in moments.items():
        scene.frame_set(f)
        suit = material_points(new_mesh, effect.WIRE_MATERIAL, others=True)
        spans[name] = (len(suit), round(float(suit[:, 1].min()), 2) if len(suit) else 0.0,
                       round(float(suit[:, 1].max()), 2) if len(suit) else 0.0,
                       len(material_points(new_mesh, effect.WIRE_MATERIAL)), evaluated_counts(old_mesh))
    scene.frame_set(100)  # long closed: where the halves sit on the body
    rest_y = material_points(new_mesh, effect.WIRE_MATERIAL, others=True)[:, 1]
    gap = s.clamp_distance
    if len(spans) == 3:
        printing, sliding, closed = spans["printing"], spans["sliding"], spans["closed"]
        check(0 < printing[0] < sliding[0] and printing[3] > 0, "printing: part of the halves in their frames %s"
              % (printing,))
        check(sliding[1] < rest_y.min() - 0.3 * gap and sliding[2] > rest_y.max() + 0.3 * gap and sliding[3] > 0,
              "sliding: the halves still apart, in front of and behind the body (%s, body %.2f .. %.2f)"
              % (sliding, rest_y.min(), rest_y.max()))
        check(abs(closed[1] - rest_y.min()) < 0.02 * gap and abs(closed[2] - rest_y.max()) < 0.02 * gap
              and closed[3] == 0, "closed: the halves on the body, the frames gone %s" % (closed,))
        check(printing[4] == len(old_mesh.data.vertices) and sliding[4] == len(old_mesh.data.vertices)
              and closed[4] < sliding[4], "the old outfit stays until the halves close (%s)"
              % [spans[k][4] for k in ("printing", "sliding", "closed")])

    # --- converging ghosts (Kamen Rider Decade): see-through copies stand around the body and converge into it; the
    # outfit is there when they meet, and the old one goes
    s.entrance, s.holo_enable = "GHOSTS", True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with converging ghosts")
    check(not draw_panels(bpy.context), "panels draw with the ghosts")
    closing = effect.CLAMP_AT * float(s.mask[effect.P_WAVE])
    seen = {}
    for f in range(1, 101):
        scene.frame_set(f)
        progress = sum(s.mask.matrix_world.to_scale()) / 3.0 / closing
        for name, at in (("apart", 0.3), ("closer", 0.8), ("met", 1.05)):
            if name not in seen and progress >= at:
                spots = instance_positions(new_mesh)
                spread = float(np.linalg.norm(spots - np.array(new_mesh.matrix_world.translation), axis=1).mean()) \
                    if len(spots) else 0.0
                seen[name] = (len(spots), round(spread, 2), evaluated_counts(new_mesh), evaluated_counts(old_mesh))
    check(len(seen) == 3, "the ghosts gather and meet within the frames (%s)" % seen)
    if len(seen) == 3:
        apart, closer, met = seen["apart"], seen["closer"], seen["met"]
        check(apart[0] == s.ghost_count and closer[0] == s.ghost_count and apart[1] > closer[1] > 0.0,
              "%d ghosts drawing in (%s, %s)" % (s.ghost_count, apart, closer))
        check(apart[2] == 0 and closer[2] == 0 and met[0] == 0 and met[2] > 0,
              "the outfit itself only once they met, the ghosts gone then (%s)" % (met,))
        check(apart[3] == closer[3] == len(old_mesh.data.vertices) and met[3] < closer[3],
              "the old outfit goes when they meet (%s)" % [seen[k][3] for k in ("apart", "closer", "met")])
    s.holo_enable = False
    s.entrance, s.exit_style = "GROW", "SHRINK"

    # --- flipping scales (Mystique): both outfits break into scales that turn over where the edge passes, the old
    # outfit the first half of each turn (flat to edge-on), the new one the second (edge-on to flat), in step; they
    # stand up off the body as they turn
    wire_was, s.wire_enable = s.wire_enable, False
    s.entrance = "SCALES"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with flipping scales")
    check(not draw_panels(bpy.context), "panels draw with the scales")
    scene.frame_set(1)
    check(evaluated_counts(new_mesh) == 0 and evaluated_counts(old_mesh) == len(old_mesh.data.vertices),
          "scales: nothing turned at frame 1")
    standing = {}
    for f in range(10, 95, 5):
        scene.frame_set(f)
        standing[f] = tuple(int((world_vertices(ob)[1] > 0.75).sum()) for ob in (old_mesh, new_mesh))
    busiest = max(standing, key=lambda f: min(standing[f]))
    check(min(standing[busiest]) > 30, "scales standing edge-on in both outfits at frame %d %s"
          % (busiest, standing[busiest]))
    scene.frame_set(busiest)
    old_co, old_glint = world_vertices(old_mesh)
    up_old = old_co[old_glint > 0.75]
    lying = old_co[old_glint == 0.0]
    rise = float(np.median(surface_distance(up_old[::max(1, len(up_old) // 400)], old_mesh))) if len(up_old) else 0.0
    flat = float(np.median(surface_distance(lying[::max(1, len(lying) // 400)], old_mesh))) if len(lying) else 1.0
    check(rise > 0.15 * s.scale_size and flat < 0.01 * s.scale_size,
          "scales stand up off the body as they turn (median %.3f), the rest lies on it (%.4f; scale size %.3f)"
          % (rise, flat, s.scale_size))
    # In step: a scale is timed by its site, the same in both outfits. Where they lie on top of each other on the body,
    # the old one goes as the new one comes, so they never both sit still there: the old one not turned yet while the
    # new one has finished turning.
    old_pose, new_pose = skinned(old_mesh), skinned(new_mesh)
    free_new = np.nonzero(free_vertices(new_mesh))[0]  # (locked parts never turn)
    tree = KDTree(len(free_new))
    for i in free_new:
        tree.insert(Vector(new_pose[i]), int(i))
    tree.balance()
    free_old = free_vertices(old_mesh)
    # (a seam vertex of a locked part sits on the same spot and stays: leave those spots out)
    locked_spots = set(map(tuple, np.round(old_pose[~free_old], 3)))
    picks = np.random.default_rng(5).choice(np.nonzero(free_old)[0], size=min(20000, int(free_old.sum())),
                                            replace=False)
    pairs = [(tuple(np.round(old_pose[i], 3)), tuple(np.round(new_pose[j], 3))) for i in picks
             for (_co, j, dist) in [tree.find(Vector(old_pose[i]))] if dist < 0.05 * s.scale_size]
    pairs = [(a, c) for a, c in pairs if a not in locked_spots]
    both, seen = 0, 0
    for f in range(10, 95, 5):
        scene.frame_set(f)
        still_old = set(map(tuple, np.round(evaluated_positions(old_mesh), 3)))
        still_new = set(map(tuple, np.round(evaluated_positions(new_mesh), 3)))
        for a, c in pairs:
            seen += a in still_old or c in still_new
            both += a in still_old and c in still_new
    check(len(pairs) > 100 and seen > 0 and both <= 0.002 * seen,
          "the old and the new half of every turn in step: where the outfits lie on top of each other (%d spots) they "
          "never both sit still across the edge (%d of %d)" % (len(pairs), both, seen))
    scene.frame_set(100)
    check(evaluated_faces_and_edge(new_mesh)[0] == grown_faces
          and evaluated_faces_and_edge(old_mesh)[0] == locked_faces(old_mesh),
          "scales: the new outfit whole, the old one gone at the end")
    s.entrance, s.wire_enable = "GROW", wire_was

    # --- 1.8: new particle shapes: music notes, playing cards, feathers, bats and ink drops, each with its material;
    # bats flap like the butterflies, notes stand facing the front
    saved = {key_: getattr(s, key_) for key_ in ("path", "seeds", "exit_style", "particles", "wire_enable", "easing")}
    s.wire_enable = False
    s.path, s.exit_style, s.particles = "SPHERE", "FRAGMENTS", "NOTE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with music notes")
    mod = our_modifiers(old_mesh)[0]
    ids = input_identifiers(mod.node_group)
    for kind, mat_name in (("NOTE", materials.PARTICLE_MATERIAL), ("CARD", materials.CARD_MATERIAL),
                           ("FEATHER", materials.PARTICLE_MATERIAL), ("BAT", materials.BAT_MATERIAL),
                           ("INK", materials.INK_MATERIAL), ("GLYPH", materials.PARTICLE_MATERIAL),
                           ("PEBBLE", materials.PEBBLE_MATERIAL)):
        s.particles = kind
        scene.frame_set(51)
        scene.frame_set(50)
        shape = bpy.data.objects.get(particles.NAMES[kind])
        check(instance_count(old_mesh) > 0 and shape is not None and shape.data.materials[0].name == mat_name,
              "%s released at frame 50 (%d), %s" % (kind.lower(), instance_count(old_mesh), mat_name))
        if kind in ("NOTE", "BAT"):
            check(bool(mod[ids["Flap"]]) == (kind == "BAT") and bool(mod[ids["Upright"]]) == (kind == "NOTE"),
                  "bats flap, notes stand facing the front (%s)" % kind.lower())
        if kind == "GLYPH":  # (1.9) twelve glyphs in one shape, one shown at a time, standing facing the front
            variant = shape.data.attributes.get(ATTR_VARIANT)
            kinds = np.zeros(len(shape.data.polygons), dtype=np.int32)
            if variant is not None:
                variant.data.foreach_get("value", kinds)
            check(variant is not None and set(kinds.tolist()) == set(range(GLYPHS)) and mod[ids["Glyphs"]]
                  and mod[ids["Upright"]], "code glyphs: %d glyphs in the shape, picked one at a time, upright"
                  % len(set(kinds.tolist())))
    s.exit_style, s.particles = "SHRINK", "NONE"

    # --- sweeps across the body along the model's own axes, and the spiral (at one height the change goes round the
    # body, a turn per pitch)
    for path, axis in (("LEFT_RIGHT", 0), ("FRONT_BACK", 1)):
        s.path = path
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build " + path.lower())
        coord = rest_points_world(old_mesh)[:, axis]
        check(float(np.corrcoef(arrival_values(old_mesh), coord)[0, 1]) > 0.999
              and s.mask.empty_display_type == "SINGLE_ARROW", "%s follows the model's %s axis"
              % (path.lower(), "XY"[axis]))
    s.path = "SPIRAL"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the spiral")
    pts = rest_points_world(old_mesh)
    turn_of = arrival_values(old_mesh) * effect._object_scale(old_mesh)
    centre_ = (pts.min(axis=0) + pts.max(axis=0)) / 2.0
    band = np.abs(pts[:, 2] - np.median(pts[:, 2])) < 0.01 * height
    angle = np.mod(np.arctan2(pts[band, 0] - centre_[0], -(pts[band, 1] - centre_[1])), 2.0 * math.pi)
    spread = float(turn_of[band].max() - turn_of[band].min())
    # at one height the arrival is a sawtooth of the angle; where it jumps depends on the height, so correlate it with
    # the angle as a circular quantity (circular-linear correlation)
    rc, rs, cs = (float(np.corrcoef(turn_of[band], np.cos(angle))[0, 1]),
                  float(np.corrcoef(turn_of[band], np.sin(angle))[0, 1]),
                  float(np.corrcoef(np.cos(angle), np.sin(angle))[0, 1]))
    circular = math.sqrt(max((rc * rc + rs * rs - 2.0 * rc * rs * cs) / (1.0 - cs * cs), 0.0))
    check(band.sum() > 50 and circular > 0.4 and 0.7 * s.spiral_pitch < spread < 1.3 * s.spiral_pitch,
          "spiral: at one height the change goes round the body (circular correlation %.2f, spread %.2f, pitch %.2f)"
          % (circular, spread, s.spiral_pitch))

    # --- the front's decoration: a magic circle, sparks, a panel, TV static on a sweep, all at the front, gone before
    # and after; a comet circling up the spiral. None for the sphere.
    s.path, s.ring_enable, s.ring_style = "LEFT_RIGHT", True, "MAGIC"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build a sweep with a ring")
    check(not draw_panels(bpy.context), "panels draw with a ring")
    loops = rings.ring_objects(s.mask)
    check(len(loops) == 1, "a ring object for the sweep")
    layout = s.mask[effect.P_LAYOUT].to_dict()
    start, axis_ = np.array(layout["start"]), np.array(layout["axis"])
    for style in RING_STYLES[:4]:
        s.ring_style = style
        drawn = {}
        for f in (1, 50, 100):
            scene.frame_set(f)
            drawn[f] = world_vertices(loops[0])[0]
            if f == 50:
                front = s.mask.scale.x - layout["lead"]
        placed = len(drawn[50]) > 0 and abs(float(np.median((drawn[50] - start) @ axis_)) - front) < 0.02 * height
        check(placed and len(drawn[1]) == 0 and len(drawn[100]) == 0,
              "%s ring at the front at frame 50, gone at frames 1 and 100" % style.lower())
    s.path, s.ring_style = "SPIRAL", "COMET"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the spiral with the comet")
    loops = rings.ring_objects(s.mask)
    heads = []
    for f in (40, 41, 60):
        scene.frame_set(f)
        heads.append(world_vertices(loops[0])[0].mean(axis=0))
    check(np.linalg.norm(heads[1][:2] - heads[0][:2]) > 0.05 and heads[2][2] > heads[0][2] + 0.1 * height,
          "the comet circles the body and climbs (%.2f round, %.2f up)"
          % (np.linalg.norm(heads[1][:2] - heads[0][:2]), heads[2][2] - heads[0][2]))
    s.ring_enable = False
    check(not rings.ring_objects(s.mask), "ring removed when switched off")
    s.ring_enable, s.path = True, "SPHERE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and not rings.ring_objects(s.mask),
          "no ring for the sphere (it needs a sweep or the spiral)")
    s.ring_enable = False

    # --- sucked into the brooch: the flakes gather at the start point on the chest instead of blowing away
    def gathered(exit_style):
        s.exit_style = exit_style
        bpy.ops.mmd_disperse.build()
        brooch = np.array(s.mask[effect.P_BROOCH])
        counts = []
        for f in range(30, 90, 6):
            scene.frame_set(f)
            co, glow = world_vertices(old_mesh)
            counts.append(int(((np.linalg.norm(co - brooch, axis=1) < 0.06 * height) & (glow > 0.3)).sum()))
        return counts

    s.path = "SURFACE"
    blown, sucked = gathered("FRAGMENTS"), gathered("SUCK")
    check(max(sucked) > 100 and max(sucked) > 3 * max(max(blown), 1),
          "sucked in: glowing flakes gather at the brooch (%d, blown away %d)" % (max(sucked), max(blown)))
    s.exit_style, s.path = "SHRINK", "SPHERE"

    # --- the evolution flash: no front; the outfits show in turn, faster and faster, then the new one stays; the old
    # outfit's locked parts glow too
    s.entrance = "EVOLVE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the evolution flash")
    check(not draw_panels(bpy.context), "panels draw with the evolution flash")
    shown = []
    for f in range(1, 101):
        scene.frame_set(f)
        shown.append(evaluated_counts(new_mesh) > 0)
    flips = [i for i, (a, b) in enumerate(zip(shown, shown[1:])) if a != b]
    check(len(flips) >= 8 and not shown[0] and shown[-1] and flips[1] - flips[0] > flips[-1] - flips[-2],
          "evolution: the outfits flash in turn, faster and faster (%d flips), the new one stays" % len(flips))
    check(any(m.get(materials.P_GLOW) for m in effect._glow_materials(old_mesh, s, True)),
          "evolution: the locked parts glow too")

    # --- smoke puff: the new outfit is there at the moment, a puff of smoke around it then
    s.entrance = "POOF"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the smoke puff")
    seen = []
    for f in range(1, 101, 3):
        scene.frame_set(f)
        seen.append((evaluated_counts(new_mesh) > 0, instance_count(new_mesh)))
    swap = next((i for i, (there, _n) in enumerate(seen) if there), None)
    check(swap is not None and not any(there for there, _n in seen[:swap]) and all(there for there, _n in seen[swap:])
          and seen[swap][1] > 20 and seen[0][1] == 0 and seen[-1][1] == 0,
          "smoke puff: the new outfit appears at once inside a puff of smoke (%s)"
          % (seen[swap][1] if swap is not None else None))

    # --- rising from the shadow: the old outfit sinks into its shadow on the floor, the new one stands up out of it;
    # every material can turn black
    s.entrance = "SHADOW"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build rising from the shadow")
    tops = []
    for f in range(1, 101, 3):
        scene.frame_set(f)
        both = np.concatenate([world_vertices(ob)[0] for ob in (old_mesh, new_mesh)])
        tops.append(float(both[:, 2].max() - both[:, 2].min()) if len(both) else 0.0)
    low = min(tops)
    check(tops[0] > 0.9 * height and low < 0.02 * height and tops[-1] > 0.9 * height,
          "shadow: standing, then flat on the floor (%.3f), then standing again" % low)
    check(all(sl.material.get(materials.P_SHADOW) for sl in old_mesh.material_slots if sl.material)
          and evaluated_values(new_mesh, ATTR_SHADOW) is not None, "shadow: every material can turn black")
    s.entrance = "GROW"
    check(not any(sl.material.get(materials.P_SHADOW) for sl in old_mesh.material_slots if sl.material),
          "shadow: the black shadow taken out of the materials again")

    # --- line art and ink wash: the new outfit drawn ahead of the edge (line art), outlined, its colours coming in
    # behind it; the old outfit's ink wash surface
    s.path = "UP"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build a sweep for the drawings")
    scene.frame_set(50)
    plain = evaluated_counts(new_mesh)
    s.paint_style = "LINEART"
    scene.frame_set(51)
    scene.frame_set(50)
    paint = evaluated_values(new_mesh, ATTR_PAINT)
    deps = bpy.context.evaluated_depsgraph_get()
    ev = new_mesh.evaluated_get(deps)
    used = {ev.material_slots[p.material_index].material.name for p in ev.data.polygons
            if p.material_index < len(ev.material_slots) and ev.material_slots[p.material_index].material}
    check(evaluated_counts(new_mesh) > plain and paint is not None and paint.min() < 0.05 and paint.max() > 0.95
          and materials.OUTLINE_MATERIAL in used, "line art: drawn ahead of the edge (%d > %d vertices), outlined"
          % (evaluated_counts(new_mesh), plain))
    painted = list(effect._glow_materials(new_mesh, s))
    check(painted and all(m.get(materials.P_PAINT) for m in painted)
          and all(materials.PAINT + " Mix" in chain(m) for m in painted[:3]),
          "line art: the drawing injected into %d materials"
          % len(painted))
    check(not draw_panels(bpy.context), "panels draw with line art")
    s.paint_style, s.old_surface = "INK", "INK"
    inked = list(effect._glow_materials(old_mesh, s))
    check(all(m.get(materials.P_SURFACE) == "INK" for m in inked), "ink wash: the old outfit turns into ink")
    s.paint_style, s.old_surface = "NONE", "NONE"
    check(not any(m.get(materials.P_PAINT) for m in painted) and not any(m.get(materials.P_SURFACE) for m in inked),
          "drawings taken out of the materials again")

    # --- Mark 50: the reactor (the suit around the start point there first, glowing) and the armour plates rising
    # behind the edge (gone at the end)
    s.path, s.seeds, s.reactor = "SURFACE", "ORIGIN", True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the reactor")
    early = []
    for f in range(2, 16):
        scene.frame_set(f)
        co, glow = world_vertices(new_mesh)
        early.append((len(co), int((glow > 0.9).sum())))
    check(any(0 < n < 0.1 * len(new_mesh.data.vertices) and bright > 0 for n, bright in early),
          "reactor: a small glowing patch of the suit first %s" % early[::3])
    s.reactor = False
    scene.frame_set(50)
    flat_co = evaluated_positions(new_mesh)
    s.plates = True
    scene.frame_set(51)
    scene.frame_set(50)
    raised_co = evaluated_positions(new_mesh)
    tree = KDTree(len(flat_co))
    for i, v in enumerate(flat_co):
        tree.insert(Vector(v), i)
    tree.balance()
    off = np.array([tree.find(Vector(v))[2] for v in raised_co[::max(1, len(raised_co) // 20000)]])
    check(int((off > 0.3 * s.plate_lift).sum()) > 20, "plates rise off the suit behind the edge (%d vertices)"
          % int((off > 0.3 * s.plate_lift).sum()))
    scene.frame_set(100)
    check(evaluated_faces_and_edge(new_mesh)[0] == grown_faces, "plates: settled at the end")
    s.plates = False

    # --- 1.9: lightning: a bolt comes down from high above onto the start point for the first frames (the white flash
    # flashes then), then arcs of electricity crackle along the edge, new ones every frame
    s.path, s.seeds, s.arc_enable, s.arc_strike = "SURFACE", "ORIGIN", True, True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with lightning")
    check(not draw_panels(bpy.context), "panels draw with lightning")
    check(bpy.ops.mmd_disperse.add_white_flash() == {"FINISHED"}, "white flash added for the strike")
    body_top = float(rest_points_world(new_mesh)[:, 2].max())
    bolt = {}
    for f in (1, 2, 4, 14):
        scene.frame_set(f)
        pts = material_points(new_mesh, materials.ARC_MATERIAL)
        bolt[f] = (len(pts), round(float(pts[:, 2].max()), 2) if len(pts) else 0.0, round(white_flash_value(scene), 3))
    check(bolt[1][0] == 0 and bolt[2][0] > 0 and bolt[2][1] > body_top + 0.5 * height and bolt[4][1] > body_top
          and 0 < bolt[14][0] and bolt[14][1] < body_top, "lightning: a bolt from high above for the first frames, "
          "then arcs on the body %s (top of the body %.2f)" % (bolt, body_top))
    check(bolt[1][2] == 0.0 and bolt[2][2] > 0.3 and bolt[14][2] == 0.0,
          "lightning: the picture flashes white as it strikes %s" % [bolt[f][2] for f in (1, 2, 4, 14)])
    mod = our_modifiers(new_mesh)[0]
    reach = (mod[input_identifiers(mod.node_group)["Arc Reach"]] + 0.5 * mod[input_identifiers(mod.node_group)[
        "Arc Length"]] + mod[input_identifiers(mod.node_group)["Noise Amount"]]) * effect._object_scale(new_mesh)
    rest_tree = KDTree(len(new_mesh.data.vertices))
    mw = np.array(new_mesh.matrix_world)
    for i, v in enumerate(skinned(new_mesh) @ mw[:3, :3].T + mw[:3, 3]):
        rest_tree.insert(Vector(v), i)
    rest_tree.balance()
    arrival_new = arrival_values(new_mesh) * effect._object_scale(new_mesh)
    shots = {}
    for f in (50, 51):
        scene.frame_set(f)
        pts = material_points(new_mesh, materials.ARC_MATERIAL)
        off = np.array([abs(arrival_new[rest_tree.find(Vector(p))[1]] - s.mask.scale.x) for p in pts[::7]])
        shots[f] = (pts, float(np.median(off)) if len(off) else np.inf)
    check(len(shots[50][0]) > 200 and shots[50][1] < reach and len(shots[51][0]) > 200 and shots[51][1] < reach,
          "lightning: arcs along the edge (median %.3f from it, %.3f allowed)" % (shots[50][1], reach))
    check(len(shots[50][0]) != len(shots[51][0]) or not np.allclose(shots[50][0], shots[51][0]),
          "lightning: new arcs every frame (%d, %d vertices)" % (len(shots[50][0]), len(shots[51][0])))
    s.arc_enable = False
    scene.frame_set(50)
    check(len(material_points(new_mesh, materials.ARC_MATERIAL)) == 0, "lightning off: no arcs")

    # --- 1.9: the digital rain: code rains down the old outfit ahead of the edge and the new one behind it (both carry
    # the frame for their materials to scroll it)
    s.path, s.old_surface, s.paint_style, s.exit_style = "DOWN", "CODE", "CODE", "FRAGMENTS"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the digital rain")
    check(not draw_panels(bpy.context), "panels draw with the digital rain")
    scene.frame_set(50)
    frames = [evaluated_values(ob, ATTR_FRAME) for ob in (old_mesh, new_mesh)]
    check(all(v is not None and len(v) and abs(float(v.mean()) - 50.0) < 1e-3 for v in frames),
          "digital rain: both outfits carry the frame for their code")
    coded = list(effect._glow_materials(old_mesh, s))
    drawn = list(effect._glow_materials(new_mesh, s))
    check(all(m.get(materials.P_SURFACE) == "CODE" and m.node_tree.nodes.get(materials.SURFACE + " Code Scale")
              for m in coded)
          and all(m.node_tree.nodes.get(materials.PAINT + " Code Scale") is not None
                  and m.node_tree.nodes[materials.PAINT + " Style"].outputs[0].default_value == 2.0 for m in drawn),
          "digital rain: in the old outfit's surface (%d) and the new outfit's drawing (%d)" % (len(coded), len(drawn)))
    s.old_surface, s.paint_style, s.exit_style = "NONE", "NONE", "SHRINK"
    check(not any(m.get(materials.P_PAINT) for m in drawn) and evaluated_values(old_mesh, ATTR_FRAME) is None,
          "digital rain taken out again")

    # --- 1.9: stone, gold and silk over the old outfit; going all at once under them, the new outfit waits for that
    # moment (it would show through as it grows); the silk swells the old outfit out and silk threads wind round it
    s.path, s.exit_timing = "UP", "AT_ONCE"
    for style, node in (("STONE", " Stone BSDF"), ("GOLD", " Gold BSDF"), ("SILK", " Silk BSDF")):
        s.old_surface = style
        check(all(m.get(materials.P_SURFACE) == style and m.node_tree.nodes.get(materials.SURFACE + node)
                  for m in coded), "%s over the old outfit's materials" % style.lower())
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the silk cocoon")
    check(not draw_panels(bpy.context), "panels draw with the silk cocoon")
    full = len(old_mesh.data.vertices)
    timing = []
    for f in range(5, 101, 5):
        scene.frame_set(f)
        timing.append((f, evaluated_counts(old_mesh), evaluated_counts(new_mesh)))
    goes = next((f for f, o, _n in timing if o < full), None)
    comes = next((f for f, _o, n in timing if n > 0), None)
    check(goes is not None and comes is not None and abs(goes - comes) <= 5 and goes >= 60,
          "under the silk the new outfit comes when the old one goes (frames %s, %s)" % (comes, goes))
    scene.frame_set((goes or 60) - 10)
    moved = np.linalg.norm(evaluated_positions(old_mesh) - skinned(old_mesh), axis=1)
    free_old = free_vertices(old_mesh)
    swell = float(np.median(moved[free_old])) * effect._object_scale(old_mesh)
    check(abs(swell - s.silk_swell) < 0.2 * s.silk_swell and float(moved[~free_old].max()) < 1e-5,
          "the silk swells the old outfit out by %.3f (silk swell %.3f), its locked parts stay" % (swell, s.silk_swell))
    threads = ribbons.ribbon_objects(s.mask, ribbons.SILK)
    names = {ob.parent_bone for ob in threads}
    check(len(threads) >= 10 and {"上半身", "下半身"} <= names and not ribbons.ribbon_objects(s.mask, ribbons.LIGHT),
          "silk threads round the arms, legs and body (%d: %s)" % (len(threads), sorted(names)))
    tight = []
    for ob in threads:
        pts = np.concatenate([np.array([tuple(p.co)[:3] for p in sp.points]) for sp in ob.data.splines])
        mw = np.array(ob.matrix_world)
        tight.append(float(np.median(surface_distance(pts[::9] @ mw[:3, :3].T + mw[:3, 3], old_mesh))))
    check(len(tight) and float(np.median(tight)) < s.silk_swell + 0.012 * height,
          "the threads wind tight round the body (median %.3f from its surface)" % float(np.median(tight or [0.0])))
    deps = bpy.context.evaluated_depsgraph_get()
    wound = []
    for f in ((goes or 60) - 10, 100):
        scene.frame_set(f)
        deps = bpy.context.evaluated_depsgraph_get()
        count = 0
        for ob in threads:
            me = ob.evaluated_get(deps).to_mesh()
            count += bool(me is not None and len(me.polygons))
            ob.evaluated_get(deps).to_mesh_clear()
        wound.append(count)
    check(wound[0] == len(threads) and wound[1] == 0, "the threads are wound, then snap with the old outfit %s"
          % wound)
    s.silk_threads = False
    check(not ribbons.ribbon_objects(s.mask), "silk threads removed when switched off")
    s.old_surface, s.exit_timing, s.silk_threads = "NONE", "EDGE", True

    # --- 1.9: the transporter beam: the old outfit shimmers away a few faces at a time and the new one in, inside a
    # column of light with sparkles; the locked parts go with the old outfit and come back
    s.entrance, s.easing = "BEAM", "LINEAR"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the transporter beam")
    check(not draw_panels(bpy.context), "panels draw with the transporter beam")
    old_faces = len(old_mesh.data.polygons)
    beamed = []
    for f in range(1, 101, 3):
        scene.frame_set(f)
        beamed.append((f, evaluated_faces_and_edge(old_mesh)[0],
                       len(material_points(new_mesh, materials.BEAM_MATERIAL, others=True)),
                       len(material_points(new_mesh, materials.BEAM_MATERIAL)), instance_count(new_mesh)))
    locked_old = locked_faces(old_mesh)
    going = [o for _f, o, _n, _c, _i in beamed if 0.1 * old_faces < o < 0.9 * old_faces]
    gone = min(o for _f, o, _n, _c, _i in beamed)
    check(beamed[0][1] == old_faces and going and gone < 0.5 * locked_old and beamed[-1][1] == locked_old,
          "beam: the old outfit shimmers away (%d frames part way), its locked parts too (%d of %d) and they come back"
          % (len(going), gone, locked_old))
    coming = [n for _f, _o, n, _c, _i in beamed if 0 < n < 0.9 * len(new_mesh.data.vertices)]
    check(beamed[0][2] == 0 and coming and evaluated_faces_and_edge(new_mesh)[0] == grown_faces,
          "beam: the new outfit shimmers in (%d frames part way) and is whole at the end" % len(coming))
    column = [(c, i) for _f, _o, _n, c, i in beamed]
    check(column[0] == (0, 0) and column[-1] == (0, 0) and max(c for c, _i in column) > 0
          and max(i for _c, i in column) >= s.beam_sparkles,
          "beam: a column of light with %d sparkles while it beams, gone before and after" % s.beam_sparkles)
    check(any(m.get(materials.P_GLOW) for m in effect._glow_materials(old_mesh, s, True)),
          "beam: the locked parts glow too")
    s.entrance, s.easing = "GROW", "EASE"
    for key_, value in saved.items():
        setattr(s, key_, value)

    # --- 1.10: two fronts from the waist (Danny Phantom): the change sets off at the waist, one front going up the body
    # and one down, a ring of light on each
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "exit_timing", "particles", "wire_enable", "easing", "finale",
        "frame_start", "frame_end", "trigger", "garment_order", "hand_side", "ring_enable", "ring_style")}
    s.wire_enable, s.particles, s.exit_style, s.finale, s.easing = False, "NONE", "SHRINK", False, "EASE"
    s.path = "MIDDLE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build split from the waist")
    check(not draw_panels(bpy.context), "panels draw with the waist split")
    lead = s.wire_outer + 0.005 * height
    outfits = target.meshes + base.meshes
    rest = [rest_points_world(ob) for ob in outfits]
    waist = arrival.waist_level(rest, (0.0, 0.0, 1.0), base.armature)
    off = max(float(np.abs(arrival_values(ob) * effect._object_scale(ob) - lead - np.abs(p[:, 2] - waist)).max())
              for ob, p in zip(outfits, rest))
    check(off < 2e-3 * height, "waist split: the change sets off from the waist (%.2f up) both ways (off by %.4f)"
          % (waist, off))
    s.ring_enable, s.ring_style = True, "HALO"
    halo = rings.ring_objects(s.mask)
    scene.frame_set(40)
    pts = world_vertices(halo[0])[0] if halo else np.zeros((0, 3))
    above, below = (float(pts[:, 2].max()) - waist, waist - float(pts[:, 2].min())) if len(pts) else (0.0, 0.0)
    check(len(halo) == 1 and above > 0.05 * height and abs(above - below) < 0.01 * height,
          "waist split: a ring of light on each front (%.2f above the waist, %.2f below)" % (above, below))
    s.ring_enable = False

    # --- 1.10: garment by garment (an idol anime's coord change): each material of the new outfit in its own turn,
    # swept from its top down (its bottom up), from the top of the body down (the feet up); the old outfit goes with
    # the garment nearest to it
    s.path = "GARMENTS"
    turn_length = 0.6 * height * (1.0 + arrival.GARMENT_GAP)
    for order, sign in (("DOWN", -1.0), ("UP", 1.0)):
        s.garment_order = order
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build garment by garment (%s)" % order.lower())
        got = arrival_values(new_mesh) * effect._object_scale(new_mesh) - lead
        z = rest_points_world(new_mesh)[:, 2]
        free = free_vertices(new_mesh)
        turn = np.floor(got / turn_length + 1e-6).astype(int)
        turns = sorted(set(turn[free].tolist()))
        middle = [float(np.median(z[free & (turn == k)])) for k in turns]
        first = free & (turn == turns[0])
        along = float(np.corrcoef(got[first], z[first])[0, 1]) if first.sum() > 2 else 0.0
        old_got = arrival_values(old_mesh) * effect._object_scale(old_mesh) - lead
        old_turns = set(np.floor(old_got / turn_length + 1e-6).astype(int)[free_vertices(old_mesh)].tolist())
        check(2 <= len(turns) <= arrival.MAX_GARMENTS and sign * (middle[-1] - middle[0]) > 0.0 and sign * along > 0.8
              and old_turns <= set(turns),
              "garments %s: %d garments in turn (middle heights %s), each swept from its %s (%.2f), the old outfit "
              "with them" % (order.lower(), len(turns), [round(m, 1) for m in middle],
                             "top" if order == "DOWN" else "bottom", along))
    check(not draw_panels(bpy.context), "panels draw garment by garment")

    def frame_at(radius):
        """First whole frame at which the mask radius reaches `radius` (the end frame if it never does)."""
        at = effect._frame_at(s.mask, radius)
        return int(math.ceil(at - 1e-6)) if at is not None else s.frame_end

    def wave_and_moment():
        wave_ = float(s.mask[effect.P_WAVE])
        return wave_, effect._moment(s, wave_, s.mask), effect._finale_start(s, wave_, s.mask)

    # --- 1.10: the instant swap: all of the new outfit is there at the moment the old one goes
    s.path, s.entrance = "SPHERE", "SWAP"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the instant swap")
    full = len(old_mesh.data.vertices)
    wave, moment, big = wave_and_moment()
    at_moment = frame_at(moment)
    scene.frame_set(s.frame_end)
    after = (evaluated_counts(old_mesh), evaluated_counts(new_mesh))
    swapped = {}
    for f in range(at_moment - 6, at_moment + 7):
        scene.frame_set(f)
        swapped[f] = (evaluated_counts(old_mesh), evaluated_counts(new_mesh))
    comes = min((f for f, (_o, n) in swapped.items() if n > 0), default=None)
    check(swapped[at_moment - 6] == (full, 0) and swapped[at_moment + 6] == after
          and all(n in (0, after[1]) for _o, n in swapped.values()) and comes is not None
          and abs(comes - at_moment) <= 1,
          "swap: all of the new outfit comes at once at the moment (frame %s, the moment %d) as the old one goes"
          % (comes, at_moment))

    def instance_matrices(ob):
        deps = bpy.context.evaluated_depsgraph_get()
        return [inst.matrix_world.copy() for inst in deps.object_instances
                if inst.is_instance and inst.parent is not None and inst.parent.original == ob]

    # --- 1.10: the lotus (Ne Zha 2): two rings of petals grow up from the floor round the body, close into a bud, the
    # outfits swap inside it at the moment, then it opens out flat and sinks away
    s.entrance, s.easing = "LOTUS", "LINEAR"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the lotus")
    check(not draw_panels(bpy.context), "panels draw with the lotus")
    main = max(target.meshes, key=lambda ob: len(ob.data.vertices))
    pts = rest_points_world(main)
    centre_xy = (pts[:, :2].min(axis=0) + pts[:, :2].max(axis=0)) / 2.0
    wave, moment, big = wave_and_moment()
    leaning = {}
    for p in (0.05, 0.8, 1.4, 1.7):
        f = frame_at(p * moment)
        scene.frame_set(f)
        lean = []
        for m in instance_matrices(main):
            up = np.array(m.col[2][:3])
            out = np.array(m.translation[:2]) - centre_xy
            if np.linalg.norm(up) > 1e-9 and np.linalg.norm(out) > 1e-9:
                lean.append(-float(up[:2] @ out) / (np.linalg.norm(up) * np.linalg.norm(out)))
        leaning[p] = (f, len(instance_matrices(main)), round(float(np.mean(lean)), 2) if lean else 0.0,
                      round(float(np.min(lean)), 2) if lean else 0.0)
    petals = 2 * s.lotus_petals
    check(leaning[0.05][1] == petals and leaning[0.05][2] < -0.8 and leaning[0.8][1] == petals
          and leaning[0.8][3] > 0.0 and leaning[1.4][1] == petals and leaning[1.4][2] < -0.9 and leaning[1.7][1] == 0,
          "lotus: %d petals open, shut round the body, opened out flat, then gone (frame, petals, mean and least lean "
          "in: %s)" % (petals, leaning))

    # --- 1.10: toon flames: a band of fire burning round the edge (a shell just over the surface and tongues of flame
    # turned to the camera), or an aura of fire over the whole body as the change comes to its height
    s.entrance, s.easing, s.path = "GROW", "EASE", "UP"
    s.flame_enable, s.flame_mode = True, "EDGE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with toon flames")
    check(not draw_panels(bpy.context), "panels draw with toon flames")
    scene.frame_set(50)
    shell = material_points(old_mesh, materials.FLAME_MATERIAL)
    mw = np.array(old_mesh.matrix_world)
    posed = skinned(old_mesh) @ mw[:3, :3].T + mw[:3, 3]
    posed_tree = KDTree(len(posed))
    for i, v in enumerate(posed):
        posed_tree.insert(Vector(v), i)
    posed_tree.balance()
    arrival_old = arrival_values(old_mesh) * effect._object_scale(old_mesh)
    radius = s.mask.matrix_world.to_scale().x
    off = np.array([abs(arrival_old[posed_tree.find(Vector(p))[1]] - radius) for p in shell[::5]])
    band = s.flame_width + s.noise_amount + 0.02 * height
    check(len(shell) > 100 and float(np.median(off)) < band and float(np.percentile(off, 95)) < band + 0.05 * height,
          "flames: a shell of fire round the edge (%d vertices, median %.2f from it, %.2f allowed)"
          % (len(shell), float(np.median(off)) if len(off) else -1.0, band))
    cam = scene.camera
    turned = []
    for m in instance_matrices(old_mesh):
        across = np.array(m.col[1][:2])
        to_cam = (np.array(cam.matrix_world.translation[:2]) - np.array(m.translation[:2]) if cam is not None
                  else np.array((0.0, -1.0)))
        turned.append(abs(float(across @ to_cam)) / max(np.linalg.norm(across) * np.linalg.norm(to_cam), 1e-9))
    check(len(turned) > 10 and float(np.mean(np.array(turned) > 0.95)) > 0.95,
          "flames: %d tongues of flame, turned to the camera" % len(turned))
    s.entrance, s.easing, s.flame_mode = "SWAP", "LINEAR", "AURA"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with a flame aura")
    wave, moment, big = wave_and_moment()
    aura = {}
    for name, f in (("before", frame_at(0.02 * big)), ("height", frame_at(0.7 * big)), ("after", s.frame_end)):
        scene.frame_set(f)
        aura[name] = (f, len(material_points(old_mesh, materials.FLAME_MATERIAL)),
                      len(material_points(new_mesh, materials.FLAME_MATERIAL)),
                      instance_count(old_mesh) + instance_count(new_mesh))
    check(aura["before"][1:] == (0, 0, 0) and aura["height"][1] > 0.9 * len(old_mesh.data.vertices)
          and aura["height"][3] > 0 and aura["after"][1:] == (0, 0, 0),
          "flame aura: none at first, all over the body as the change comes to its height, gone after it "
          "(frame, burning vertices old and new, tongues: %s)" % aura)
    s.flame_enable = False

    # --- 1.10: impact frames as the change completes: the picture drained of colour and inverted every other frame for
    # a few frames, speed lines rushing in to the character, a shockwave spreading out on the floor
    made_camera = None
    if scene.camera is None:  # (the speed lines hang in front of the camera)
        made_camera = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(made_camera)
        made_camera.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
        made_camera.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = made_camera
    s.impact_enable, s.speed_lines, s.shockwave, s.impact_frames = True, True, True, 3
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with impact frames")
    check(bpy.ops.mmd_disperse.add_impact() == {"FINISHED"}, "impact frames added to the compositor")
    check(not draw_panels(bpy.context), "panels draw with impact frames")
    tree = compositor._existing_tree(scene)
    grey, stark, invert = (tree.nodes.get(n) if tree is not None else None
                           for n in (compositor.IMPACT_GREY, compositor.IMPACT_CONTRAST, compositor.IMPACT_INVERT))
    sheets = impact.sheets(s.mask)
    wave, moment, big = wave_and_moment()
    first = frame_at(effect._impact_start(s, s.mask, wave))  # (a frame after the new outfit is complete)
    check(first == frame_at(big) + 1, "impact frames a frame after the new outfit is complete (%d, %d)"
          % (first, frame_at(big)))
    shots, shock_glow = [], []
    for f in range(first - 2, first + 5 + impact.LINGER):
        scene.frame_set(f)
        ring = material_points(main, materials.SHOCK_MATERIAL)
        glowing = material_values(main, materials.SHOCK_MATERIAL, ATTR_EDGE)
        shock_glow.append(round(float(glowing.max()), 2) if len(glowing) else 0.0)
        if f == first:
            check(stark is not None and grey is not None and compositor._flash_factor(stark).default_value
                  == compositor._flash_factor(grey).default_value == 1.0,
                  "impact frames: stark black and white as the colour drains (frame %d)" % f)
        shots.append((f, round(compositor._flash_factor(grey).default_value) if grey else -1,
                      round(compositor._flash_factor(invert).default_value) if invert else -1,
                      round(float(sheets[0][impact.SHOWN]), 2) if sheets else -1.0,
                      round(float(np.linalg.norm(ring[:, :2] - centre_xy, axis=1).max()), 2) if len(ring) else 0.0))
    check([g for _f, g, _i, _l, _r in shots[:7]] == [0, 0, 1, 1, 1, 0, 0]
          and [i for _f, _g, i, _l, _r in shots[:7]] == [0, 0, 1, 0, 1, 0, 0],
          "impact frames: three frames drained of colour, the first and the last inverted, from where the change is "
          "complete (frame %d): %s" % (first, [(f, g, i) for f, g, i, _l, _r in shots]))
    driven = [d for d in (tree.animation_data.drivers if tree is not None and tree.animation_data else [])
              if "MMD Disperse Impact" in d.data_path]
    driven += list(sheets[0].animation_data.drivers) if sheets and sheets[0].animation_data else []
    check(len(driven) == 5 and all(d.driver.is_valid and d.driver.is_simple_expression for d in driven),
          "impact frames and speed lines: five drivers, all simple expressions (they run with Python scripts off)")
    lines = [line for _f, _g, _i, line, _r in shots]
    check(len(sheets) == 1 and sheets[0].parent == scene.camera and lines[:2] == [0.0, 0.0] and lines[2:5] == [1.0] * 3
          and 0.0 < lines[5] < 1.0 and lines[-1] == 0.0,
          "speed lines in front of the camera while the impact frames run, fading after (%s)" % lines)
    spread = [r for _f, _g, _i, _l, r in shots]
    check(spread[0] == 0.0 and 0.0 < spread[3] < spread[8],
          "shockwave: a ring on the floor spreading out from the change (%s)" % spread)
    check(shock_glow[0] == 0.0 and min(shock_glow[3:6]) > 0.2 and shock_glow[5] < shock_glow[3],
          "shockwave: the ring glows as it spreads, fading (%s)" % shock_glow)
    shock_mat, dust_mat = (bpy.data.materials.get(n) for n in (materials.SHOCK_MATERIAL, materials.DUST_MATERIAL))
    check(shock_mat is not None and any(n.bl_idname == "ShaderNodeAddShader" for n in shock_mat.node_tree.nodes)
          and dust_mat is not None and any(n.bl_idname == "ShaderNodeLayerWeight" for n in dust_mat.node_tree.nodes),
          "shockwave: its glow added over the floor (no black band where it is faint), the dust thinning out at its "
          "outline")
    s.impact_enable = False
    check(not impact.sheets(s.mask) and (grey is None or compositor._flash_factor(grey).default_value == 0.0),
          "impact frames off: no speed lines, the picture left alone")
    if made_camera is not None:
        scene.camera = None
        bpy.data.objects.remove(made_camera)

    # --- 1.10: soul rings (Soul Land): rings of light rise round the body one after another, each to its own height
    # from the knees up to above the head, and fade after the change
    s.entrance, s.path, s.easing = "GROW", "SURFACE", "EASE"
    s.soul_enable, s.soul_count = True, 7
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with soul rings")
    check(not draw_panels(bpy.context), "panels draw with soul rings")
    wave, moment, big = wave_and_moment()
    risen = {}
    for name, f in (("start", s.frame_start), ("risen", frame_at(0.75 * big)), ("after", s.frame_end)):
        scene.frame_set(f)
        risen[name] = instance_positions(main)
    tall = float(pts[:, 2].max() - pts[:, 2].min())
    levels = np.sort(risen["risen"][:, 2]) if len(risen["risen"]) else np.zeros(1)
    check(len(risen["start"]) == 0 and len(risen["risen"]) == 7 and len(risen["after"]) == 0
          and abs(float(levels[-1] - levels[0]) - 0.76 * tall) < 0.05 * tall,
          "soul rings: none at first, 7 risen from %.2f to %.2f of the body, gone after the change"
          % (float(levels[0] - pts[:, 2].min()) / tall, float(levels[-1] - pts[:, 2].min()) / tall))
    s.soul_enable = False

    # --- 1.10: the husk (Black Myth's 聚形散气): at the moment the whole old model, its locked parts too, is left behind
    # where it stood, holding still while the body moves on, then it crumbles away from the top (or floats up and fades)
    s.entrance, s.exit_style, s.easing, s.path = "SWAP", "HUSK", "LINEAR", "SPHERE"
    arm = base.armature
    centre = arm.pose.bones.get("センター") or next(pb for pb in arm.pose.bones if pb.parent is None)
    arm.animation_data_create()
    kept_action = arm.animation_data.action
    slide = bpy.data.actions.new("MMDD Test Slide")
    arm.animation_data.action = slide
    centre.location = (0.0, 0.0, 0.0)
    centre.keyframe_insert("location", frame=1)
    centre.location = (0.5 * height, 0.0, 0.0)
    centre.keyframe_insert("location", frame=100)
    husk_mats = []
    try:
        for style, away in (("AMBER", "CRUMBLE"), ("GHOST", "FLOAT")):
            s.husk_style, s.husk_away = style, away
            check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the husk (%s, %s)" % (style.lower(),
                                                                                           away.lower()))
            wave, moment, big = wave_and_moment()
            frames = {"before": frame_at(moment) - 2, "left": frame_at(moment) + 1,
                      "held": frame_at(moment + 0.8 * s.husk_hold * wave),
                      "going": frame_at(moment + (s.husk_hold + 0.6 * s.husk_time) * wave), "gone": s.frame_end}
            husk = {}
            for key_, f in frames.items():
                scene.frame_set(f)
                values = evaluated_values(old_mesh, ATTR_HUSK)
                there = values > 0.0 if values is not None else np.zeros(0, dtype=bool)
                husk[key_] = (evaluated_positions(old_mesh)[there] if len(there) else np.zeros((0, 3)),
                              values[there] if values is not None else np.zeros(0))
            still = (len(husk["left"][0]) == len(husk["held"][0]) > 0
                     and float(np.abs(husk["left"][0] - husk["held"][0]).max()) < 1e-4 * height)
            check(len(husk["before"][0]) == 0 and len(husk["left"][0]) == full and still
                  and frames["held"] > frames["left"] + 3 and len(husk["gone"][0]) == 0,
                  "husk (%s): the whole old model (%d of %d vertices) left behind at the moment, holding still while "
                  "the body slides on (frames %d to %d), gone at the end" % (
                      style.lower(), len(husk["left"][0]), full, frames["left"], frames["held"]))
            if away == "FLOAT":
                rise = (float(husk["going"][0][:, 2].mean() - husk["left"][0][:, 2].mean())
                        if len(husk["going"][0]) else 0.0) * effect._object_scale(old_mesh)
                check(rise > 0.1 * effect.HUSK_RISE * height and float(husk["going"][1].max()) < 0.9,
                      "husk floats up (%.2f) and fades" % rise)
            else:
                check(len(husk["going"][0]) not in (0, full) and float(husk["going"][1].min()) == 1.0,
                      "husk crumbles from the top (%d vertices then)" % len(husk["going"][0]))
        husk_mats = [m for m in list(effect._glow_materials(old_mesh, s)) + list(effect._glow_materials(old_mesh, s,
                                                                                                         True))]
        check(husk_mats and all(m.get(materials.P_HUSK) and materials.HUSK + " Mix" in chain(m) for m in husk_mats),
              "husk: all of the old model's materials, its locked parts' too, can turn into the husk (%d)"
              % len(husk_mats))
    finally:
        arm.animation_data.action = kept_action
        bpy.data.actions.remove(slide)
        centre.location = (0.0, 0.0, 0.0)
    s.exit_style, s.entrance = "SHRINK", "GROW"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}
          and not any(m.get(materials.P_HUSK) or materials.HUSK + " Mix" in chain(m) for m in husk_mats),
          "husk taken out of the materials again")

    # --- 1.10: moves of the dance that start it, found in made-up motions (a 20 high model, 30 frames a second)
    def made_up(count, h=20.0):
        """A motion of `count` frames standing facing the front, hands at the sides, out of the rest pose."""
        t = motion.Track(range(count))
        for side_, x in (("L", 1.0), ("R", -1.0)):
            t.wrist[side_][:] = (0.2 * h * x, 0.0, 0.45 * h)
            t.palm[side_][:] = (0.2 * h * x, 0.0, 0.42 * h)
            t.tip[side_][:] = (0.2 * h * x, 0.0, 0.36 * h)
        t.eyes[:] = (0.0, -0.03 * h, 0.93 * h)
        t.up[:] = t.body_up[:] = (0.0, 0.0, 1.0)
        t.front[:] = t.facing[:] = (0.0, -1.0, 0.0)
        t.head_turn[:] = t.body_turn[:] = np.eye(3)
        t.chest[:] = (0.0, 0.0, 0.7 * h)
        t.from_rest[:] = 0.1 * h
        return t

    def hand_at(t, side_, i, spot, h=20.0):
        """The hand's fingers pointing up at `spot` (fingertips just past it) in frame i."""
        spot = np.asarray(spot, dtype=np.float64)
        t.tip[side_][i] = spot + (0.0, 0.0, 0.005 * h)
        t.palm[side_][i] = spot - (0.0, 0.0, 0.05 * h)
        t.wrist[side_][i] = spot - (0.0, 0.0, 0.08 * h)

    H, FPS = 20.0, 30.0
    for start_at_rest in (False, True):
        clap = made_up(70)
        for i in range(70):
            x = 0.2 * H * min(1.0, abs(i - 40) / 6.0) + 0.01 * H
            clap.palm["L"][i], clap.palm["R"][i] = (x, -0.1 * H, 0.75 * H), (-x, -0.1 * H, 0.75 * H)
        if start_at_rest:  # starting in the rest pose and jumping into the dance at frame 20: the clap is too soon
            clap.from_rest[:20] = 0.0
        found = motion.find(clap, "CLAP", H, FPS)
        check(found == (None if start_at_rest else (40, ("L", "R"))),
              "made-up clap found at its frame (%s), not within a second of leaving the rest pose" % (found,))
    slow = made_up(70)
    for i in range(70):
        x = 0.2 * H * max(0.0, 1.0 - i / 50.0) + 0.01 * H
        slow.palm["L"][i], slow.palm["R"][i] = (x, -0.1 * H, 0.75 * H), (-x, -0.1 * H, 0.75 * H)
    check(motion.find(slow, "CLAP", H, FPS) is None, "hands coming together slowly are no clap")
    mouth = clap.mouth(H)[0]
    brow = clap.brow(H)[0]
    for case, expect in (("kiss", (20, ("L",))), ("both hands", None), ("at the eye", None)):
        kiss = made_up(50)
        for i in range(50):
            lift = (0.0, 0.0, 0.08 * H) if case == "at the eye" else (0.0, 0.0, 0.0)  # (the palm at the eyes)
            spot = mouth + lift + (0.0, -0.3 * H * min(1.0, abs(i - 20) / 10.0), 0.0)  # (in from the front, away)
            hand_at(kiss, "L", i, spot)
            if case == "both hands":
                hand_at(kiss, "R", i, spot + (0.02 * H, 0.0, 0.0))
        found = motion.find(kiss, "KISS", H, FPS)
        check(found == expect, "made-up kiss (%s): %s" % (case, found))
    for case, expect in (("salute", (30, ("R",))), ("below the eyes", None), ("both hands", None)):
        salute = made_up(60)
        for i in range(30, 46):
            spot = brow - ((0.0, 0.0, 0.06 * H) if case == "below the eyes" else (0.0, 0.0, 0.0))
            hand_at(salute, "R", i, spot)
            if case == "both hands":
                hand_at(salute, "L", i, spot + (0.03 * H, 0.0, 0.0))
        found = motion.find(salute, "SALUTE", H, FPS)
        check(found == expect, "made-up salute (%s): %s" % (case, found))
    for axis_, expect in (("X", (42, ("HEAD",))), ("Z", None)):
        toss = made_up(60)
        for i in range(60):  # 10, 25, 20 and 5 degrees a frame from frame 41 on: fastest at 42
            angle = math.radians({41: 10.0, 42: 35.0, 43: 55.0}.get(i, 0.0 if i <= 40 else 60.0))
            toss.head_turn[i] = np.array(Matrix.Rotation(angle, 3, axis_))
        found = motion.find(toss, "FLIP", H, FPS)
        check(found == expect, "made-up toss of the head (about %s: %s): %s" % (
            axis_, "a nod" if axis_ == "X" else "turning it, no toss", found))
    spin = made_up(60)
    for i in range(60):
        a = 2.0 * math.pi * min(max((i - 10) / 40.0, 0.0), 1.0)
        spin.facing[i] = (math.sin(a), -math.cos(a), 0.0)
    check(motion.find(spin, "TURN", H, FPS) == (30, ()), "made-up spin: the back to the camera at frame 30")
    check(motion.snap(31.0, [24.0, 33.0], 30.0) == 33.0 and motion.snap(20.0, [33.0], 30.0) == 20.0,
          "moves snap to a beat within 0.3 seconds")

    # The real thing: the model spins round (its root turned) and the swap comes as its back is to the camera; then
    # it nods its head (an arm held out of the rest pose, as in a dance) and the transformation starts there, from
    # the head.
    root_action = base_root.animation_data.action if base_root.animation_data else None
    pose_action = arm.animation_data.action
    nod = bpy.data.actions.new("MMDD Test Nod")
    upper_arm = arm.pose.bones.get("腕.L") or arm.pose.bones.get("左腕")
    head_bone = motion.find_bone(arm, motion.HEAD)
    turned_at = None
    try:
        base_root.rotation_euler.z = 0.0
        base_root.keyframe_insert("rotation_euler", index=2, frame=30)
        base_root.rotation_euler.z = 2.0 * math.pi
        base_root.keyframe_insert("rotation_euler", index=2, frame=70)
        s.frame_start, s.frame_end, s.trigger, s.entrance, s.path = 1, 100, "TURN", "SWAP", "SPHERE"
        scene.frame_set(1)
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build to swap as the back is turned")
        turned_at = s.mask.get(effect.P_TRIGGER)
        wave, moment, big = wave_and_moment()
        scene.frame_set(int(round(turned_at or 0)) - 2)
        before_ = evaluated_counts(new_mesh)
        scene.frame_set(int(round(turned_at or 0)) + 2)
        after_ = evaluated_counts(new_mesh)
        check(turned_at is not None and abs(turned_at - 50.0) <= 1.0 and before_ == 0 and after_ > 0
              and abs(frame_at(moment) - turned_at) <= 1.0,
              "turn: the back to the camera found at frame %s (the root spins round from 30 to 70), the swap then "
              "(frames %d to %d)" % (turned_at, s.frame_start, s.frame_end))
        check(not draw_panels(bpy.context), "panels draw with a move found")
    finally:
        spun = base_root.animation_data.action if base_root.animation_data else None
        if base_root.animation_data is not None:
            base_root.animation_data.action = root_action
        if spun is not None and spun != root_action:
            bpy.data.actions.remove(spun)
        base_root.rotation_euler.z = 0.0
    modes = upper_arm.rotation_mode, head_bone.rotation_mode
    tilt = 0.0
    easing = s.easing
    try:
        arm.animation_data.action = nod
        upper_arm.rotation_mode = head_bone.rotation_mode = "QUATERNION"
        upper_arm.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(-40.0))
        upper_arm.keyframe_insert("rotation_quaternion", frame=1)
        for f, angle in ((60, 0.0), (63, 60.0), (66, 0.0)):
            head_bone.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(angle))
            head_bone.keyframe_insert("rotation_quaternion", frame=f)
        s.frame_start, s.frame_end, s.trigger, s.entrance, s.path = 1, 100, "FLIP", "GROW", "SPHERE"
        s.easing, s.impact_enable, s.impact_frames = "EASE", True, 3
        scene.frame_set(1)
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build to start on a toss of the head")
        head_rest = motion.rest_head(arm, motion.HEAD)
        tilt = s.mask.get(effect.P_TRIGGER)
        bpy.context.view_layer.update()
        check(tilt is not None and 60.0 <= tilt <= 65.0 and s.frame_start == int(round(tilt))
              and s.frame_end == s.frame_start + 99
              and (s.mask.matrix_world.translation - head_rest).length < 1e-3 * height,
              "flip: the toss of the head found at frame %s (it nods from 60 to 66), the transformation starts there "
              "(frames %d to %d), from the head" % (tilt, s.frame_start, s.frame_end))
        # impact frames as the front sets off: three whole frames, though it starts slowly (eased) and speeds up
        tree = compositor._existing_tree(scene)
        grey, invert = (tree.nodes.get(n) if tree is not None else None
                        for n in (compositor.IMPACT_GREY, compositor.IMPACT_INVERT))
        shots = []
        for f in range(s.frame_start - 1, s.frame_start + 6):
            scene.frame_set(f)
            shots.append((round(compositor._flash_factor(grey).default_value) if grey else -1,
                          round(compositor._flash_factor(invert).default_value) if invert else -1))
        check([g for g, _i in shots] == [0, 0, 1, 1, 1, 0, 0] and [i for _g, i in shots] == [0, 0, 1, 0, 1, 0, 0],
              "flip: impact frames as the change sets off from the toss of the head, three frames, the first and the "
              "last inverted, though the front starts slowly (frames %d on: %s)" % (s.frame_start - 1, shots))
    finally:
        arm.animation_data.action = pose_action
        bpy.data.actions.remove(nod)
        upper_arm.rotation_quaternion = head_bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        upper_arm.rotation_mode, head_bone.rotation_mode = modes
        s.easing, s.impact_enable = easing, False
    s.trigger, s.frame_start, s.frame_end = "NONE", 1, 100

    # --- 1.10: where the hands sweep: the left arm comes down from held up to the side; the change comes where the hand
    # passes when it gets there, then over the rest of the body, the front keeping the hand's pace (linear) to the end
    sweep = bpy.data.actions.new("MMDD Test Sweep")
    try:
        arm.animation_data.action = sweep
        upper_arm.rotation_mode = "QUATERNION"
        upper_arm.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(60.0))
        upper_arm.keyframe_insert("rotation_quaternion", frame=1)
        upper_arm.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(-40.0))
        upper_arm.keyframe_insert("rotation_quaternion", frame=40)
        s.path, s.hand_side, s.frame_start, s.frame_end = "HAND", "LEFT", 1, 60
        scene.frame_set(1)
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build where the hands sweep")
        check(not draw_panels(bpy.context), "panels draw with the hand path")
        speed = float(s.mask.get(effect.P_SPEED, 0.0))
        tall = effect.model_height(s.target or s.base)  # (the effect is sized by the new outfit's height)
        check(abs(speed - tall / 59.0) < 1e-4 * tall and s.frame_end == int(math.ceil(
            1 + float(s.mask[effect.P_REACH]) / speed - 1e-6)),
              "hand path: the front at a body height in 59 frames, the end frame where it is done (%d)" % s.frame_end)
        for ob in outfits:
            for m in our_modifiers(ob):
                m.show_viewport = False
        try:
            touches = motion.hand_touches(scene, arm, outfits, range(1, 61), ("L",), s.hand_reach)
            # a modifier after the armature that changes the vertices (a mask without its group leaves none) is off
            # while the hands are traced, and back on after
            masking = outfits[0].modifiers.new("MMDD Test Mask", "MASK")
            try:
                again = motion.hand_touches(scene, arm, outfits, range(1, 61), ("L",), s.hand_reach)
                back_on = masking.show_viewport
            finally:
                outfits[0].modifiers.remove(masking)
        finally:
            for ob in outfits:
                for m in our_modifiers(ob):
                    m.show_viewport = True
        check(back_on and all(np.array_equal(x, y) for x, y in zip(touches, again)),
              "hand path: a mask after the armature is off while the hands are traced, and back on after")
        late = []
        for ob, when in zip(outfits, touches):
            got = arrival_values(ob) * effect._object_scale(ob) - lead
            hit = np.isfinite(when)
            late.append(float((got[hit] - (when[hit] - 1.0) * speed).max()) if hit.any() else -1.0)
        scene.frame_set(1)
        wrist_bone, finger_bone = (motion.find_bone(arm, names) for names in (motion.WRISTS[0], motion.FINGERS[0]))
        wrist = np.array(arm.matrix_world @ wrist_bone.head)
        tip = wrist + 2.0 * (np.array(arm.matrix_world @ finger_bone.head) - wrist)
        firsts = []
        for ob in outfits:
            got = arrival_values(ob)
            mw = np.array(ob.matrix_world)
            firsts.append((float(got.min()) * effect._object_scale(ob),
                           (skinned(ob)[int(np.argmin(got))] @ mw[:3, :3].T + mw[:3, 3])))
        nearest = min(firsts, key=lambda x: x[0])[1]
        u = float(np.clip((nearest - wrist) @ (tip - wrist) / max(float((tip - wrist) @ (tip - wrist)), 1e-12), 0.0,
                          1.0))
        from_hand = float(np.linalg.norm(nearest - (wrist + u * (tip - wrist))))
        passed = int(sum(np.isfinite(w).sum() for w in touches))
        check(passed > 100 and max(late) < 1e-3 * height and from_hand < s.hand_reach + 0.01 * height,
              "hand path: the change comes first where the left hand is at the start (%.2f from it) and nowhere later "
              "than the hand passes (%d spots it passes)" % (from_hand, passed))
    finally:
        arm.animation_data.action = pose_action
        bpy.data.actions.remove(sweep)
        upper_arm.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        upper_arm.rotation_mode = modes[0]
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.10 checks")

    # --- 1.11: more moves of the dance, found in made-up motions (a 20 high model, 30 frames a second)
    def on_floor(t, h=20.0):
        """Standing: both feet on the floor, the hips and the neck at their height."""
        for side_, x in (("L", 0.05 * h), ("R", -0.05 * h)):
            t.ankle[side_][:] = (x, 0.0, 0.04 * h)
            t.toe[side_][:] = (x, -0.05 * h, 0.01 * h)
        t.hips[:] = (0.0, 0.0, 0.55 * h)
        t.neck[:] = (0.0, 0.0, 0.82 * h)
        return t

    squat, shallow = on_floor(made_up(80)), on_floor(made_up(80))
    for i in range(80):
        dip = max(0.0, 1.0 - abs(i - 40) / 10.0)
        squat.hips[i, 2] = (0.55 - 0.15 * dip) * H
        shallow.hips[i, 2] = (0.55 - 0.05 * dip) * H
    found = motion.find(squat, "SQUAT", H, FPS)
    check(found == (40, ("HIPS",)) and motion.find(shallow, "SQUAT", H, FPS) is None,
          "made-up squat found at its bottom (frame 40: %s); a dip of a twentieth of the height is none" % (found,))
    jump = on_floor(made_up(80))
    for i in range(30, 41):  # both feet off the floor from 31 to 39, highest at 35
        up_ = 0.2 * H * (1.0 - abs(i - 35) / 6.0)
        for side_ in "LR":
            jump.ankle[side_][i, 2] += up_
        jump.hips[i, 2] += up_
    found = motion.find(jump, "JUMP", H, FPS), motion.find(jump, "LAND", H, FPS)
    check(found == ((35, ("FEET",)), (40, ("FEET",))),
          "made-up jump: its top at frame 35, back on the floor at 40 (%s)" % (found,))
    step = on_floor(made_up(80))
    step.ankle["L"][20:30, 2] += 0.06 * H  # the left foot lifted from 20 to 29, put down at 30, at rest from 31
    found = motion.find(step, "STEP", H, FPS)
    check(found == (31, ("FOOT_L",)) and motion.find(on_floor(made_up(80)), "STEP", H, FPS) is None,
          "made-up footfall: the left foot comes to rest at 31 (%s); feet standing from the start are no footfall"
          % (found,))
    reach_up = on_floor(made_up(80))
    for i in range(50, 56):
        reach_up.wrist["R"][i] = (-0.1 * H, 0.0, (1.12 + 0.02 * (1.0 - abs(i - 52) / 3.0)) * H)
    found = motion.find(reach_up, "RAISE", H, FPS)
    check(found == (52, ("R",)), "made-up hand thrown up to the sky: highest at frame 52 (%s)" % (found,))

    def heart(frames, index=0.9, middle=0.3, gap=0.01):
        """The right thumb and forefinger tips `gap` apart above the chest in `frames`, the fingers stretched so."""
        t = made_up(80)
        for i in frames:
            t.wrist["R"][i] = (-0.05 * H, -0.1 * H, 0.75 * H)
            t.index["R"][i] = (-0.05 * H, -0.12 * H, 0.82 * H)
            t.thumb["R"][i] = t.index["R"][i] + (gap * H, 0.0, 0.0)
            t.stretch["index"]["R"][i], t.stretch["middle"]["R"][i] = index, middle
        return motion.find(t, "HEART", H, FPS)

    found = [heart(range(40, 50)), heart(range(40, 50), index=0.4), heart(range(40, 50), index=0.5, middle=1.0),
             heart(range(40, 44))]
    check(found == [(40, ("R",)), None, None, None],
          "made-up finger heart found at frame 40; a fist, an OK sign and a heart held too briefly are none (%s)"
          % (found,))
    both = made_up(80)
    for i in range(40, 50):
        for side_, x in (("L", 1.0), ("R", -1.0)):
            both.wrist[side_][i] = (0.06 * H * x, -0.1 * H, 0.75 * H)
            both.index[side_][i] = (0.005 * H * x, -0.12 * H, 0.8 * H)
            both.thumb[side_][i] = (0.005 * H * x, -0.12 * H, 0.74 * H)
    found = motion.find(both, "HEART", H, FPS)
    check(found == (40, ("L", "R")), "made-up heart of both hands at frame 40 (%s)" % (found,))
    winking = made_up(80)
    winking.wink["R"][45:52] = 1.0
    found = motion.find(winking, "WINK", H, FPS)
    check(found == (45, ("EYE_R",)), "made-up wink of the right eye at frame 45 (%s)" % (found,))
    pull = made_up(80)
    pull.neck[:] = (0.0, 0.0, 0.82 * H)
    for i in range(80):  # the left palm on the chest, snatched away to the side from frame 30 to 36
        away = 0.3 * H * min(1.0, max(0.0, (i - 30) / 6.0))
        pull.palm["L"][i] = (0.02 * H + away, -0.03 * H, 0.76 * H)
    found = motion.find(pull, "PULL", H, FPS)
    check(found is not None and found[1] == ("L",) and 20 <= found[0] <= 30,
          "made-up cord pulled with the left hand: at the chest before it snaps away at frame 30 (%s)" % (found,))

    # A wink read off the facial expressions: a wink morph of the right eye (made up here: the model has none), keyed
    # shut from frame 40 to 44, starts the transformation there.
    face = base.meshes[0]
    had_keys = face.data.shape_keys is not None
    keys_action = None
    if had_keys and face.data.shape_keys.animation_data is not None:
        keys_action = face.data.shape_keys.animation_data.action
    if not had_keys:
        face.shape_key_add(name="Basis", from_mix=False)
    morph = face.shape_key_add(name="ウィンク右", from_mix=False)
    keys = face.data.shape_keys
    try:
        for f, value in ((1, 0.0), (40, 0.0), (44, 1.0)):
            morph.value = value
            morph.keyframe_insert("value", frame=f)
        s.trigger, s.entrance, s.path, s.frame_start, s.frame_end = "WINK", "GROW", "SPHERE", 1, 100
        scene.frame_set(1)
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build to start on a wink")
        winked = s.mask.get(effect.P_TRIGGER)
        check(winked is not None and 41.0 <= winked <= 44.0 and s.frame_start == int(round(winked)),
              "wink: the right eye's wink found at frame %s (keyed shut from 40 to 44), the transformation starts "
              "there" % winked)
    finally:
        made = keys.animation_data.action if keys.animation_data is not None else None
        if keys.animation_data is not None:
            keys.animation_data.action = keys_action
        if made is not None and made != keys_action:
            bpy.data.actions.remove(made)
        face.shape_key_remove(morph)
        if not had_keys:
            face.shape_key_clear()
        s.trigger, s.frame_start, s.frame_end = "NONE", 1, 100

    # --- 1.11: the world change, the camera and time, cartoon physics, the split self and the figurine, the dance
    # ribbons, the picture's looks, the veils, the paper cut and the band of toon water
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "particles", "easing", "finale", "frame_start", "frame_end",
        "trigger", "ring_enable", "ring_style", "old_surface", "holo_enable", "husk_style", "husk_away",
        "husk_motion", "wire_enable")}
    made_camera = None
    if scene.camera is None:  # (the world opens out past the camera, the moves ride on it)
        made_camera = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(made_camera)
        made_camera.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
        made_camera.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = made_camera
    user = scene.camera
    s.trigger, s.entrance, s.easing, s.path, s.exit_style, s.particles = "NONE", "SWAP", "LINEAR", "SPHERE", "SHRINK", \
        "NONE"
    s.finale, s.wire_enable, s.domain_enable = False, False, True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the world change")
    check(not draw_panels(bpy.context), "panels draw with the world change")
    wave, moment, big = wave_and_moment()
    at_big = effect._big_frame(s, s.mask, wave)  # (what the camera moves, the time warps and the looks are timed on)
    worlds = domain.world_objects(s.mask)
    scene.frame_set(1)
    shut = evaluated_counts(worlds[0]) if worlds else -1
    scene.frame_set(at_big)
    opened = evaluated_counts(worlds[0]) if worlds else -1
    check(len(worlds) == 1 and shut == 0 and opened > 0,
          "world change: nothing of it at the start, the world there at the big moment (%d, %d vertices)"
          % (shut, opened))
    # the concert's spotlight follows the dancer: an empty of ours on her centre bone (Copy Location, level), only on
    # the stage
    style_was = s.domain_style
    s.domain_style = "STAGE"
    follows = [ob for ob in bpy.data.objects if ob.get(domain.P_FOLLOW) == s.mask]
    arm = base.armature
    hips = next((n for n in toon.CENTER_BONES if arm is not None and n in arm.data.bones), None)
    check(len(follows) == 1 and (hips is None or any(c.type == "COPY_LOCATION" and c.target == arm
                                                     and c.subtarget == hips for c in follows[0].constraints)),
          "concert stage: an empty for the spotlight to follow, on the centre bone (%s)" % hips)
    s.domain_style = "VOID"
    check(not [ob for ob in bpy.data.objects if ob.get(domain.P_FOLLOW) == s.mask],
          "another world: no spotlight to follow")
    s.domain_style = style_was
    s.domain_enable = False
    check(not domain.world_objects(s.mask), "world change switched off: its object gone")
    # (the world staying after the moment stretched the mask's timeline: without it the moment comes later)
    at_big = effect._big_frame(s, s.mask, float(s.mask[effect.P_WAVE]))

    s.shot_enable, s.shot_style = True, "WHIP"
    marks = sorted((m.frame, m.camera.name if m.camera else None) for m in scene.timeline_markers
                   if m.name.startswith(camera_moves.MARKER))
    scene.frame_set(at_big)
    moving = scene.camera
    scene.frame_set(s.frame_end)
    after_ = scene.camera
    check(marks and moving != user and moving.get(camera_moves.P_SHOT) == s.mask and after_ == user,
          "whip pan: markers switch to a camera riding on the scene camera at the moment (frame %d: %s), back to it "
          "after (%s; markers %s)" % (at_big, moving.name if moving else None, after_.name if after_ else None, marks))
    check(not draw_panels(bpy.context), "panels draw with a camera move")
    s.shot_style = "CUTS"
    roles = sorted(ob.get(camera_moves.P_ROLE) for ob in camera_moves.shot_objects(s.mask))
    cut_marks = sorted((m.frame, m.camera.name if m.camera else None) for m in scene.timeline_markers
                       if m.name.startswith(camera_moves.MARKER))
    check(roles == ["EYES", "LOW", "WIDE"] and len(cut_marks) >= 4 and cut_marks[-1][1] == user.name,
          "ultimate cuts: a low angle, the eyes and a wide shot, then back to the scene camera (%s, %s)"
          % (roles, cut_marks))
    # (the low angle follows the hips across the floor only: a squat must not take it under the floor)
    low = next((ob for ob in camera_moves.shot_objects(s.mask) if ob.get(camera_moves.P_ROLE) == "LOW"), None)
    hips_bone = next((arm.pose.bones[n] for n in camera_moves.CENTER_BONES if n in arm.pose.bones), None)
    if low is not None and hips_bone is not None:
        bpy.context.view_layer.update()
        stood = low.matrix_world.translation.copy()
        rest_matrix = hips_bone.matrix.copy()
        shift = Vector((0.3 * height, 0.0, -0.3 * height))  # (in the world: aside and down)
        hips_bone.matrix = arm.matrix_world.inverted() @ Matrix.Translation(shift) @ arm.matrix_world @ rest_matrix
        bpy.context.view_layer.update()
        squat = low.matrix_world.translation.copy()
        hips_bone.matrix = rest_matrix
        bpy.context.view_layer.update()
        check(abs(squat.z - stood.z) < 1e-3 * height and abs(squat.x - stood.x - shift.x) < 0.02 * height,
              "ultimate cuts: the low angle follows the hips across the floor, not down into a squat (moved %s)"
              % (tuple(round(v, 3) for v in squat - stood),))
    s.shot_enable = False
    scene.frame_set(at_big)
    check(not camera_moves.shot_objects(s.mask) and scene.camera is user
          and not any(m.name.startswith(camera_moves.MARKER) for m in scene.timeline_markers),
          "camera move off: our camera and markers gone, the scene camera back")

    swing = bpy.data.actions.new("MMDD Test Swing")
    try:  # the left arm swings down from frame 1 to 100 (a dance)
        arm.animation_data.action = swing
        upper_arm.rotation_mode = "QUATERNION"
        for f, angle in ((1, 60.0), (100, -40.0)):
            upper_arm.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(angle))
            upper_arm.keyframe_insert("rotation_quaternion", frame=f)

        def elbow(f):
            scene.frame_set(f)
            return round((arm.matrix_world @ upper_arm.tail).z, 4)

        s.time_warp, s.warp_length = "FREEZE", 0.6
        frozen = [elbow(f) for f in (at_big - 2, at_big, at_big + 2)]
        ad_ = arm.animation_data
        check(len(set(frozen)) == 1 and not draw_panels(bpy.context),
              "freeze: the dance stands still round the moment (frame %d: %s; action %s, tracks %s)"
              % (at_big, frozen, ad_.action.name if ad_.action else None, [t.name for t in ad_.nla_tracks]))
        s.time_warp = "NONE"
        going = [elbow(f) for f in (at_big - 2, at_big, at_big + 2)]
        check(len(set(going)) == 3 and arm.animation_data.action == swing and not arm.animation_data.nla_tracks,
              "time as it is again: the dance moves on, its action back in place (%s)" % going)

        s.trail_enable, s.trail_style = True, "LIGHT"
        trail = next(iter(trails.objects(s.mask, "TRAIL")), None)
        scene.frame_set(50)
        lit = evaluated_counts(trail) if trail else -1
        scene.frame_set(s.frame_end + 90)
        late = evaluated_counts(trail) if trail else -1
        check(trail is not None and len(trail.data.vertices) > 100 and lit > 0 and late == 0
              and not draw_panels(bpy.context),
              "dance ribbons: the hands' way recorded (%d points), a trail of light at frame 50, gone after the end"
              % (len(trail.data.vertices) if trail else 0))
        s.trail_style = "SASH"
        scene.frame_set(50)
        check(evaluated_counts(trail) > 0 and len(material_points(trail, materials.TRAIL_MATERIAL + " Sash")) > 0,
              "dance ribbons: the red silk sash drawn in its material")
        s.step_flowers = True
        check(len(trails.objects(s.mask, "STEPS")) == 1, "flowers underfoot: the footfalls object there")
        s.trail_enable = s.step_flowers = False
        check(not trails.objects(s.mask), "ribbons and flowers off: gone")
    finally:
        arm.animation_data.action = pose_action
        bpy.data.actions.remove(swing)
        upper_arm.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        upper_arm.rotation_mode = modes[0]
        s.time_warp, s.trail_enable, s.step_flowers = "NONE", False, False

    s.toon_style = "SQUASH"
    landing = effect._big_frame(s, s.mask, float(s.mask[effect.P_WAVE]))
    scene.frame_set(int(math.ceil(effect._frame_at(s.mask, big) - 1e-6)))
    squashed = world_vertices(new_mesh)[0]
    tall_now = float(np.ptp(squashed[:, 2])) if len(squashed) else -1.0
    check(len(toon.anchors(s.mask)) == 1 and 0.0 < tall_now < 0.6 * height and not draw_panels(bpy.context),
          "squash: the body pressed flat at the moment (%.1f of %.1f tall)" % (tall_now, height))
    s.toon_style = "NONE"
    check(not toon.anchors(s.mask), "cartoon physics off: the anchor gone (big frame %s)" % landing)
    rest_z = arm.matrix_world.translation.z
    s.float_up = True
    scene.frame_set(max(2, (s.frame_start + at_big) // 2))
    lifted = arm.matrix_world.translation.z - rest_z
    s.float_up = False
    scene.frame_set(max(2, (s.frame_start + at_big) // 2))
    check(lifted > 0.05 * height and abs(arm.matrix_world.translation.z - rest_z) < 1e-5 * height
          and not (arm.animation_data and arm.animation_data.drivers.find("delta_location", index=2)),
          "float up: the dancer floats up on the way to the moment (%.2f), back down when it is off" % lifted)

    s.exit_style, s.husk_style, s.husk_motion, s.husk_away = "HUSK", "ASIS", "DANCE", "CRUMBLE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the split self")
    at_big = effect._big_frame(s, s.mask, float(s.mask[effect.P_WAVE]))
    scene.frame_set(at_big + 15)
    old_pts, new_pts = world_vertices(old_mesh)[0], world_vertices(new_mesh)[0]
    apart = float(abs(old_pts[:, 0].mean() - new_pts[:, 0].mean())) if len(old_pts) and len(new_pts) else 0.0
    check(apart > 0.2 * height and not draw_panels(bpy.context),
          "split self: the old self dances on beside the new one (%.1f apart)" % apart)
    s.husk_motion, s.husk_style, s.husk_away = "STILL", "PVC", "FIGURINE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the figurine")
    scene.frame_set(at_big + 120)
    figure, husk_ = world_vertices(old_mesh, ATTR_HUSK)
    figure = figure[husk_ > 0.5]  # (the dancer's head and hair are the old mesh's too)
    small = float(np.ptp(figure[:, 2])) if len(figure) else -1.0
    check(0.0 < small < 0.3 * height and bpy.data.materials.get(materials.STAND_MATERIAL) is not None,
          "figurine: the old self a small figure on a stand afterwards (%.2f tall)" % small)
    s.exit_style, s.husk_style, s.husk_away, s.husk_motion = "SHRINK", "AMBER", "CRUMBLE", "STILL"

    s.look_style = "SILHOUETTE"
    at_big = effect._big_frame(s, s.mask, float(s.mask[effect.P_WAVE]))
    tree = compositor._existing_tree(scene)
    look = tree.nodes.get(compositor.LOOK) if tree is not None else None
    looks_driven = [d for d in (tree.animation_data.drivers if tree is not None and tree.animation_data else [])
                    if compositor.LOOK in d.data_path]
    scene.frame_set(1)
    off_ = compositor._flash_factor(look).default_value if look else -1.0
    scene.frame_set(at_big + 1)
    on_ = compositor._flash_factor(look).default_value if look else -1.0
    check(look is not None and len(looks_driven) == 1 and looks_driven[0].driver.is_simple_expression
          and any(n.bl_idname == "CompositorNodeCryptomatteV2" for n in compositor._look_nodes(tree))
          and off_ == 0.0 and on_ == 1.0 and not draw_panels(bpy.context),
          "silhouette: the look spliced into the compositor, on round the moment only (%s at 1, %s at %d; %s)"
          % (off_, on_, at_big + 1, [d.driver.expression for d in looks_driven]))
    s.look_style = "SONG"
    check(sum(n.name == compositor.LOOK for n in tree.nodes) == 1
          and any(n.bl_idname == "CompositorNodeBoxMask" for n in compositor._look_nodes(tree)),
          "old painting: the look rebuilt in its own style")
    s.look_style = "NONE"
    outputs = [n for n in tree.nodes if n.bl_idname in ("CompositorNodeComposite", "NodeGroupOutput")]
    check(not compositor._look_nodes(tree) and outputs and outputs[0].inputs[0].links,
          "look off: taken out of the compositor, the picture joined up again")

    s.holo_enable = True
    for style in ("STARS", "SHADOW", "ICE", "SCAN"):
        s.holo_style = style
        mats = set(effect._glow_materials(new_mesh, s))
        check(mats and all(m.get(materials.P_HOLO) == style for m in mats), "veil: %s on the new outfit" % style)
    s.holo_enable = False
    check(not any(m.get(materials.P_HOLO) for m in effect._glow_materials(new_mesh, s)), "veil off: gone")

    blends = {m.name: getattr(m, "blend_method", None) for m in effect._glow_materials(old_mesh, s)}
    s.old_surface, s.particles = "PAPERCUT", "PAPER_BIRD"
    mats = set(effect._glow_materials(old_mesh, s))
    bird = bpy.data.objects.get(particles.PAPER_BIRD)
    check(mats and all(m.get(materials.P_SURFACE) == "PAPERCUT" for m in mats) and bird is not None
          and bird.data.materials[0].name == materials.PAPER_MATERIAL and not draw_panels(bpy.context),
          "paper cut over the old outfit, red paper birds")
    s.old_surface, s.particles = "NONE", "NONE"
    check(all(getattr(m, "blend_method", None) == blends[m.name] and not m.get(materials.P_SURFACE)
              for m in effect._glow_materials(old_mesh, s)), "paper cut off: the old outfit's materials as they were")

    s.path, s.ring_enable, s.ring_style, s.entrance = "SPIRAL", True, "WATER", "GROW"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the spiral with the band of toon water")
    band = rings.ring_objects(s.mask)
    scene.frame_set(50)
    check(len(band) == 1 and len(material_points(band[0], materials.WATER_RING_MATERIAL)) > 100,
          "toon water: a band of water at the front of the spiral")
    s.ring_enable = False
    if made_camera is not None:
        scene.camera = None
        bpy.data.objects.remove(made_camera)
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.11 checks")

    # --- 1.12: fronts on the picture, the spirit self, the shell, tattoos and glitter, lit / sprayed / moved / sliced,
    # the lights, the finishing poses, eye contact, the toon explosion, rewind and replay, the node groups' cache
    from mmd_disperse import (finish, lights, mist, node_groups, picture, replay, sampling, shell,  # noqa
                              spirit, timewarp)
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "particles", "easing", "finale", "frame_start", "frame_end",
        "trigger", "old_surface", "time_warp", "warp_length", "shell_enable", "smoke_style", "wire_enable",
        "lights_out", "flash_enable", "flash_steps", "streaks", "finish_style", "garment_order")}
    made_camera = None
    if scene.camera is None:  # (the fronts are on its picture, the flash and the finishing poses by it)
        made_camera = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(made_camera)
        made_camera.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
        made_camera.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = made_camera
    s.trigger, s.entrance, s.easing, s.exit_style, s.particles = "NONE", "GROW", "LINEAR", "SHRINK", "NONE"
    s.finale, s.wire_enable, s.old_surface, s.time_warp = False, False, "NONE", "NONE"

    # the fronts on the picture: a sheet by the camera draws each (the smear: its strokes and the paint on the palms);
    # every vertex gets its arrival
    for shape in sampling.SHAPES:
        s.path, s.picture_front = "PICTURE", shape
        s.frame_start, s.frame_end = 1, 60
        built = bpy.ops.mmd_disperse.build() == {"FINISHED"}
        kinds = sorted({o.get(picture.P_KIND) for o in picture.objects(s.mask)})
        values = arrival_values(old_mesh)
        want = ["BLOB_L", "BLOB_R", "SMEAR"] if shape == "SMEAR" else ["SHEET"]
        check(built and kinds == want and values is not None and np.isfinite(values).all()
              and s.mask.get(effect.P_PICTURE) is not None,
              "picture front %s: %s by the camera, an arrival for every vertex" % (shape, kinds))
    check(not draw_panels(bpy.context), "panels draw with a picture front")
    # the time field the sheet draws is the one the change follows: the clock's hand ticks, the taiji is a shape
    tick = sampling.clock_progress(np.array([0.0, 0.5 / 12, 1.0 / 12 + 1e-4, 1.0]))
    check(tick[0] == 0.0 and tick[1] == 0.0 and abs(tick[2] - (1.0 + sampling.CLOCK_BOUNCE) / 12) < 1e-3
          and tick[3] == 1.0, "clock: the hand stands, then jumps a twelfth with a bounce (%s)" % tick)
    inside = sampling.taiji_distance(np.array([0.3, -0.3]), np.array([0.0, 0.0]), sampling.TAIJI_GROW, (0.0, 0.0),
                                     (1.0, 0.0, 0.0, 0.0))
    check(inside[0] < 0.0 < inside[1], "taiji: the white fish on the right, the black one on the left (%s)" % inside)
    bpy.ops.mmd_disperse.remove()
    check(not [o for o in bpy.data.objects if o.get(picture.P_FRONT) is not None]
          and not [m for m in bpy.data.materials if m.name.startswith(materials.PICTURE_MATERIAL)],
          "picture fronts removed with the effect")

    # the spirit self: the Dharma form and three heads and six arms show before the moment, from the new outfit
    s.path = "SPHERE"
    for entrance in ("GIANT", "ARMS"):
        s.entrance = entrance
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the %s entrance" % entrance.lower())
        wave, moment, big = wave_and_moment()
        empties = spirit.objects(s.mask)
        scene.frame_set(max(frame_at(0.6 * moment), 2))
        shown = evaluated_counts(new_mesh)
        scene.frame_set(s.frame_end)
        after_ = evaluated_counts(new_mesh)
        limbs = new_mesh.data.attributes.get(spirit.ATTR_LIMB) is not None
        check(len(empties) == 5 and shown > 0 and after_ > 0 and (entrance == "GIANT" or limbs),
              "%s: its empties (%d), the spirit before the moment (%d vertices), the outfit after (%d)%s"
              % (entrance.lower(), len(empties), shown, after_, ", arms marked" if limbs else ""))
    s.entrance = "GROW"
    bpy.ops.mmd_disperse.build()
    check(not spirit.objects(s.mask) and new_mesh.data.attributes.get(spirit.ATTR_LIMB) is None,
          "spirit gone with another entrance")

    # the shell round the dancer: there while the change runs, gone at the end
    s.shell_enable = True
    for style in node_groups.SHELL_STYLES:
        s.shell_style = style
        obs = [o for o in shell.objects(s.mask) if o.get(shell.P_KIND) == "SHELL"]
        scene.frame_set(max(frame_at(0.5 * float(s.mask[effect.P_WAVE])), 2))
        mid = evaluated_counts(obs[0]) if obs else -1
        scene.frame_set(s.frame_end + 40)
        end = evaluated_counts(obs[0]) if obs else -1
        check(len(obs) == 1 and mid > 0 and end == 0, "shell %s: %d vertices mid-way, %d at the end"
              % (style.lower(), mid, end))
    s.shell_enable = False
    check(not shell.objects(s.mask), "shell off: its objects gone")

    # tattoos ahead of the edge (their light kept apart from the outfit's cut-outs), glitter
    s.old_surface, s.particles = "TATTOO", "GLITTER"
    mats = set(effect._glow_materials(old_mesh, s))
    wired = []
    for m in mats:
        nodes = m.node_tree.nodes
        glow_node = nodes.get(materials.SURFACE + " Tattoo Glow")
        wired.append(glow_node is not None and glow_node.inputs["Color"].links
                     and glow_node.inputs["Color"].links[0].from_node.name == materials.SURFACE + " Tattoo Deep")
    check(mats and all(m.get(materials.P_SURFACE) == "TATTOO" for m in mats) and all(wired)
          and bpy.data.objects.get(particles.GLITTER) is not None, "tattoos on the old outfit (their colour wired), "
                                                                    "glitter")
    s.old_surface, s.particles = "NONE", "NONE"

    # lit, sprayed, moved: the change where the follow spot's light falls (the spot and its beam made from what was
    # found), where the palms spray (the mist), what moves most; lights out dims the scene's own lights and gives
    # them back
    test_light = bpy.data.objects.new("MMDD Test Light", bpy.data.lights.new("MMDD Test Light", "SUN"))
    scene.collection.objects.link(test_light)
    test_light.data.energy = 3.0
    s.lights_out, s.lights_level = True, 0.1
    s.path = "SPOTLIGHT"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build under the spotlight")
    spot, beam = lights.objects(s.mask, "SPOT"), lights.objects(s.mask, "BEAM")
    rec = s.mask.get(effect.P_LIT)
    scene.frame_set(s.frame_start + 10)
    dimmed = test_light.data.energy
    check(len(spot) == 1 and len(beam) == 1 and rec is not None and len(rec["frames"]) > 10
          and abs(dimmed - 0.3) < 0.05, "follow spot and its beam from what was found; lights out: %.2f" % dimmed)
    for path in ("SPRAY", "MOTION", "SLICES"):
        s.path = path
        built = bpy.ops.mmd_disperse.build() == {"FINISHED"}
        values = arrival_values(old_mesh)
        extra = len(mist.objects(s.mask)) if path == "SPRAY" else 1
        check(built and values is not None and np.isfinite(values).all() and extra == 1,
              "%s path: an arrival for every vertex%s" % (path.lower(), ", the mist" if path == "SPRAY" else ""))
    new_values = arrival_values(new_mesh)
    check(new_values.min() > arrival_values(old_mesh).min(), "sliced: the new outfit comes a while after the old goes")
    bpy.ops.mmd_disperse.remove()
    ad = test_light.data.animation_data
    check(abs(test_light.data.energy - 3.0) < 1e-6 and (ad is None or not ad.drivers),
          "lights back up after the effect is removed (%.2f)" % test_light.data.energy)
    s.lights_out = False
    bpy.data.objects.remove(test_light)

    # the camera flash, the change stepping on with it; lens streaks
    s.path = "SPHERE"
    s.flash_enable, s.flash_count, s.flash_steps, s.streaks = True, 3, True, True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the camera flash")
    curve = effect._scale_curves(s.mask)[0]
    steps = [k for k in curve.keyframe_points if k.type == effect.STEP_KEY]
    wave = float(s.mask[effect.P_WAVE])
    radii = [curve.evaluate(f) for f in range(s.frame_start, s.frame_end + 6)]
    jumps = sum(1 for a, b in zip(radii, radii[1:]) if b - a > 0.15 * wave)  # (the last flash may fall on a key of the
    tree = compositor._existing_tree(scene)                                   # mask's own: no step key there)
    streak = tree.nodes.get(compositor.STREAKS_NAME) if tree is not None else None
    check(len(lights.objects(s.mask, "FLASH")) == 1 and len(steps) >= 2 and jumps == 3 and streak is not None,
          "camera flash, the change on in three steps (%d jumps, %d step keys), lens streaks" % (jumps, len(steps)))
    s.flash_steps = False
    curve = effect._scale_curves(s.mask)[0]
    check(not [k for k in curve.keyframe_points if k.type == effect.STEP_KEY]
          and all(k.interpolation == "LINEAR" for k in curve.keyframe_points),
          "steps off: the mask's keys as they were")
    own = [(k.co[0], k.co[1]) for k in curve.keyframe_points]
    effect._step(s.mask, [0.5 * (own[0][0] + own[-1][0]), own[-1][0]])
    effect._unstep(s.mask)
    check([(k.co[0], k.co[1]) for k in curve.keyframe_points] == own,
          "a flash right on the mask's last key: its steps come off and the key stays (%d keys)" % len(own))
    s.flash_enable, s.streaks = False, False

    # eye contact: the face turned away, then into the camera
    track = motion.Track(list(range(40)))
    track.eyes[:] = (0.0, 0.0, 0.9 * height)
    track.camera[:] = (0.0, -3.0 * height, 0.9 * height)
    for i in range(40):
        turn = math.radians(60.0 if 10 <= i < 25 else 5.0)
        track.front[i] = (math.sin(turn), -math.cos(turn), 0.0)
    track.from_rest[:] = height
    found = motion._gaze(track, height, 30.0)
    check(found is not None and found[0] == 25, "eye contact found as the face turns back to the camera (%s)"
          % (found,))

    # the finishing poses: everything holds still (the dance and the transformation), the pieces are there
    s.entrance = "SWAP"
    for style, kinds in (("PHOTO", ["CARD", "RIM", "SHUTTER"]),
                         ("GACHA", ["CARD", "METEOR", "PILLAR", "RAYS", "RING", "TAIL", "TITLE"])):
        s.finish_style = style
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the %s finishing pose" % style.lower())
        wave = float(s.mask[effect.P_WAVE])
        held = finish.hold(s, s.mask, effect._models(s), effect._big_frame(s, s.mask, wave))
        got = sorted(o.get(finish.P_KIND) for o in finish.objects(s.mask))
        radii = []
        for f in (held[0] + 1, held[0] + held[1] - 1):
            scene.frame_set(f)
            radii.append(s.mask.scale[0])
        check(held is not None and got == kinds and len(timewarp._warped(s.mask)) >= 1
              and abs(radii[0] - radii[1]) < 1e-6, "%s: %s, held from frame %d for %d (radius %.3f, %.3f)"
              % (style.lower(), got, held[0], held[1], radii[0], radii[1]))
        if style == "PHOTO":  # (opened up again after sliding away, the frame reached back into the picture)
            card = finish.objects(s.mask, "CARD")[0]
            scene.frame_set(held[0] + 3)
            shown = not card.hide_render
            scene.frame_set(held[0] + held[1] + 10)
            check(shown and card.hide_render and float(card["mmdd_photo"][0]) > 0.99,
                  "photo: the frame there while held, gone once it has slid away")
        if style == "GACHA":  # (Blender 5.x draws no letters with an empty font socket)
            title = finish.objects(s.mask, "TITLE")[0]
            ev = title.evaluated_get(bpy.context.evaluated_depsgraph_get())
            mesh = ev.to_mesh()
            white = mesh.attributes.get("mmdd_white")
            letters = sum(1 for d in white.data if d.value > 0.5) if white is not None else 0
            ev.to_mesh_clear()
            check(letters > 50, "gacha: the name written by the end of the pose (%d points)" % letters)
    s.finish_style = "NONE"
    check(not finish.objects(s.mask) and not timewarp._warped(s.mask), "finishing pose off: its pieces gone, time "
                                                                      "as it was")

    # rewind and replay: the transformation goes back and plays again slowly
    s.time_warp, s.warp_length = "REWIND", 2.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with rewind and replay")
    wave = float(s.mask[effect.P_WAVE])
    fps = scene.render.fps / scene.render.fps_base
    (a, b, c, d), _times = timewarp.rewind_frames(effect._big_frame(s, s.mask, wave), s.frame_start, s.warp_length,
                                                  fps)
    seen = []
    for f in (a, b, (b + c) // 2, d + 2):
        scene.frame_set(f)
        seen.append(s.mask.scale[0])
    check(seen[1] < 0.2 * seen[0] and seen[1] < seen[2] < seen[3] and len(replay.objects(s.mask)) == 1,
          "rewind: the radius goes back (%.2f -> %.2f), plays again (%.2f -> %.2f), the tape look"
          % tuple(seen))
    s.time_warp = "NONE"
    check(not replay.objects(s.mask) and not timewarp._warped(s.mask), "rewind off: the tape gone, time as it was")

    # the toon explosion: its fire and its light at the moment
    s.entrance, s.smoke_style = "POOF", "BOOM"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the toon explosion")
    check(len(lights.objects(s.mask, "BOOM")) == 1
          and bpy.data.materials.get(materials.EXPLOSION_MATERIAL) is not None, "toon explosion: fire and its light")
    s.smoke_style = "WHITE"
    check(not lights.objects(s.mask, "BOOM"), "white smoke: no explosion light")

    # the node groups come from the cache for the next file (building them takes minutes)
    path = node_groups._cache_file()
    check(path is not None and os.path.exists(path), "node groups kept in the cache (%s)" % path)
    check(s.bl_rna.properties["particles"].enum_items["OBJECT"].value == 16, "files keep their custom particles")

    check(not draw_panels(bpy.context), "panels draw with the 1.12 options")
    if made_camera is not None:
        scene.camera = None
        bpy.data.objects.remove(made_camera)
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.12 checks")

    # --- 1.13: covers, pixels, the outfit as a screen, the stage gear, recolouring, many starting points, the music,
    # the rising camera, growing, the outfits worn before the old one
    from mmd_disperse import chain as outfit_chain, cover, grow, origins, pyro, tint  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "particles", "easing", "finale", "frame_start", "frame_end",
        "trigger", "old_surface", "look_style", "cover_style", "stage_flames", "tint_style", "lights_out",
        "shot_enable", "shot_style", "body_grow", "music_pace", "beat_sync", "beat_audio", "edge_glow",
        "garment_order", "chain_pace", "chain_cut", "origins_style", "origins_count")}
    had_beats = beats.beat_object() is not None
    made_camera = None
    if scene.camera is None:  # (the covers are fitted to its picture)
        made_camera = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(made_camera)
        made_camera.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
        made_camera.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = made_camera
    s.trigger, s.entrance, s.easing, s.exit_style, s.particles = "NONE", "SWAP", "LINEAR", "SHRINK", "NONE"
    s.finale, s.path, s.old_surface, s.look_style, s.beat_sync = False, "SPHERE", "NONE", "NONE", False
    s.frame_start, s.frame_end = 20, 80

    # the covers: each has its pieces, fitted to where she is on the picture round the moment, gone with it off
    for style in cover.STYLES[1:]:
        s.cover_style = style
        built = bpy.ops.mmd_disperse.build() == {"FINISHED"}
        kinds = sorted({o.get(cover.P_KIND) for o in cover.objects(s.mask)})
        check(built and kinds and cover.seen_of(s.mask) is not None,
              "cover %s: %s, fitted to where she is on the picture" % (style, kinds))
    check(not draw_panels(bpy.context), "panels draw with a cover")
    s.cover_style = "NONE"
    check(not cover.objects(s.mask), "cover off: its pieces gone")
    # the pixelated look: a Pixelate node in the compositor round the moment
    s.look_style = "PIXEL"
    tree = compositor._existing_tree(scene)
    pixel = [n for n in compositor._look_nodes(tree) if n.bl_idname == "CompositorNodePixelate"] if tree else []
    check(len(pixel) >= 1, "pixelated look: Pixelate nodes in the compositor (%d: the picture and the dancer's matte)"
          % len(pixel))
    s.look_style = "NONE"
    check(not compositor._look_nodes(tree), "pixelated look off")

    # the old outfit as a screen
    s.path, s.entrance = "SURFACE", "GROW"
    for style in ("LED", "EPAPER"):
        s.old_surface = style
        built = bpy.ops.mmd_disperse.build() == {"FINISHED"}
        styles = {sl.material.get(materials.P_SURFACE) for ob in base.meshes for sl in ob.material_slots
                  if sl.material is not None}
        check(built and style in styles, "the old outfit as a screen: %s" % style.lower())
    s.old_surface = "NONE"

    # the stage: flame jets with their light at the moment; the mirror ball's spots find where she changes
    s.path, s.entrance, s.stage_flames = "SPHERE", "SWAP", True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with stage flames")
    jets = [o for o in pyro.objects(s.mask) if str(o.get(pyro.P_KIND, "")).startswith("JET")]
    check(len(jets) == len(pyro.JETS) and len(pyro.objects(s.mask, "LIGHT")) == 1,
          "stage flames: %d jets and their light" % len(jets))
    s.stage_flames = False
    check(not pyro.objects(s.mask), "stage flames off")
    s.path, s.entrance = "MIRROR", "GROW"
    built = bpy.ops.mmd_disperse.build() == {"FINISHED"}
    values = arrival_values(old_mesh)
    spots = lights.objects(s.mask, "MIRROR_SPOT")
    check(built and spots and lights.objects(s.mask, "MIRROR_BALL") and values is not None
          and np.isfinite(values).all(), "mirror ball: %d spots, an arrival for every vertex" % len(spots))
    check("OPEN" in motion.TRIGGERS and "OPEN" in motion.MOMENTS, "arms open is a moment to start on")

    # recolouring: the tint in the old outfit's materials, driven by simple expressions; the copies of every era
    s.path, s.entrance = "SPHERE", "SWAP"
    for style in ("FACE", "TUG", "ERAS"):
        s.tint_style = style
        built = bpy.ops.mmd_disperse.build() == {"FINISHED"}
        tinted = [sl.material for ob in base.meshes for sl in ob.material_slots
                  if sl.material is not None and sl.material.get(materials.P_TINT)]
        drivers = [d for m in tinted[:1] for d in (m.node_tree.animation_data.drivers
                                                    if m.node_tree.animation_data else [])]
        simple = all(d.driver.is_simple_expression and len(d.driver.expression) < 256 for d in drivers)
        copies = tint.objects(s.mask)
        check(built and tinted and simple and bool(copies) == (style == "ERAS") and (style == "ERAS" or drivers),
              "recolour %s: %d materials, %d drivers (simple: %s), %d copies"
              % (style, len(tinted), len(drivers), simple, len(copies)))
        if style == "FACE":  # the colours change on the way to the moment, more and more often
            node = tinted[0].node_tree.nodes[materials.TINT + " A"].outputs[0]
            moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask[effect.P_WAVE]), s.mask))
            seen = []
            for f in np.linspace(moment - s.tint_length * scene.render.fps / scene.render.fps_base + 1, moment - 1, 6):
                scene.frame_set(int(f))
                seen.append(node.default_value)
            check(all(b >= a for a, b in zip(seen, seen[1:])) and seen[-1] >= 3, "face change: %s" % seen)
    s.tint_style = "NONE"
    check(not tint.objects(s.mask) and not any(sl.material.get(materials.P_TINT) for ob in base.meshes
                                               for sl in ob.material_slots if sl.material is not None),
          "recolour off: the tint and the copies gone")

    # many starting points: each lands at its own frame and the change spreads from it
    s.path, s.entrance = "ORIGINS", "GROW"
    for style in origins.STYLES:
        s.origins_style = style
        built = bpy.ops.mmd_disperse.build() == {"FINISHED"}
        rec = origins.record(s.mask) or {}
        lands = [effect._frame_at(s.mask, d) for d in rec.get("delay", [])]
        values = arrival_values(old_mesh)
        check(built and len(lands) == s.origins_count and None not in lands and lands == sorted(lands)
              and origins.objects(s.mask) and values is not None and np.isfinite(values).all(),
              "from many points (%s): %d points landing at %s" % (style, len(lands),
                                                                   [round(f) for f in lands if f is not None]))
    check(not draw_panels(bpy.context), "panels draw with many starting points")

    # the music: its loudness kept with the beats; the change suggested where it surges after a quiet stretch; the
    # front paced to it
    song = os.path.join(tempfile.gettempdir(), "mmdd_song_113.wav")
    times = [0.5 * i for i in range(48)]
    write_clicks(song, times, 24.5, loud=[0.1 if 14.0 <= t < 18.0 else 1.0 for t in times])
    s.beat_audio = song
    check(bpy.ops.mmd_disperse.find_beats() == {"FINISHED"}, "beats and loudness found in a song")
    fps = scene.render.fps / scene.render.fps_base
    found = beats.suggest("MIDDLE")
    check(found is not None and abs(found[0] - (scene.frame_start + 18.0 * fps)) <= 2.0,
          "the change suggested on the first beat after the quiet bars (%s, want %.0f)"
          % (found, scene.frame_start + 18.0 * fps))
    check(bpy.ops.mmd_disperse.suggest_moment(where="START") == {"FINISHED"}, "suggest a moment near the start")
    s.path, s.entrance, s.music_pace = "SPHERE", "GROW", True
    s.frame_start, s.frame_end = 20, 80
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build paced to the music")
    keys = effect._scale_curves(s.mask)[0].keyframe_points
    radii = [k.co[1] for k in keys]
    steps = np.diff(radii)
    check(len(keys) > 10 and keys[0].co[0] == 20 and abs(keys[-1].co[0] - 80) <= 1.0 and steps.min() >= -1e-6
          and steps.max() > 2.0 * max(steps.min(), 1e-9),
          "paced to the music: %d keys from %d to %d, never going back, faster in the loud parts"
          % (len(keys), keys[0].co[0], keys[-1].co[0]))
    s.music_pace = False

    # the rising reveal: the riding camera turns up the body with the change, garment by garment
    s.path, s.garment_order, s.shot_enable, s.shot_style = "GARMENTS", "UP", True, "RISE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build the rising reveal")
    ride = next((o for o in camera_moves.shot_objects(s.mask) if o.get(camera_moves.P_ROLE) == "RIDE"), None)
    turns = [fc for fc in (camera_moves._curves(ride) if ride is not None else []) if fc.data_path == "rotation_euler"]
    marks = [m for m in scene.timeline_markers if m.name.startswith(camera_moves.MARKER)]
    tilt = [fc for fc in turns if fc.array_index == 0]
    up = tilt and tilt[0].keyframe_points[0].co[1] < max(k.co[1] for k in tilt[0].keyframe_points)
    rise = effect._rise_heights(s, s.mask)
    check(ride is not None and len(turns) == 3 and len(turns[0].keyframe_points) > 10 and len(marks) >= 2 and up,
          "rising reveal: the camera turns up with the change (%d keys), the markers cut to it and back (camera %s, "
          "rise %s, our cameras %s, markers %s; on %s %s, user %s, moment %s, focus %s)"
          % (len(turns[0].keyframe_points) if turns else 0, scene.camera.name if scene.camera else None,
             len(rise) if rise else rise, [o.get(camera_moves.P_ROLE) for o in camera_moves.shot_objects(s.mask)],
             [(m.frame, m.camera.name if m.camera else None) for m in marks], s.shot_enable, s.shot_style,
             camera_moves.user_camera(scene, s.mask), effect._big_frame(s, s.mask, float(s.mask[effect.P_WAVE])),
             effect._focus(s.mask)))
    s.shot_enable = False

    # taller and stronger: drivers on the armature, gone with the effect
    arm = base.armature
    scale_before = tuple(arm.delta_scale)
    s.path, s.body_grow = "SPHERE", 1.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build taller and stronger")
    scene.frame_set(s.frame_start - 5)
    early = arm.delta_scale[2]
    scene.frame_set(s.frame_end + 40)
    late = arm.delta_scale[2]
    check(abs(early - scale_before[2]) < 1e-4 and abs(late - scale_before[2] * (1.0 + grow.TALLER)) < 1e-3,
          "taller and stronger: %.4f -> %.4f" % (early, late))
    s.body_grow = 0.0
    driven = [d.data_path for d in (arm.animation_data.drivers if arm.animation_data else [])]
    check(tuple(arm.delta_scale) == scale_before and "delta_scale" not in driven and arm.get(grow.P_GROW) is None,
          "grow off: the armature as it was")

    # the outfits worn before the old one: a copy of the new outfit's model worn until the cut, then the old one
    copy_root = target_root.copy()
    scene.collection.objects.link(copy_root)
    copy_arm = target.armature.copy()
    scene.collection.objects.link(copy_arm)
    copy_arm.parent = copy_root
    copies = []
    for ob in target.meshes:
        c = ob.copy()
        c.data = ob.data.copy()
        scene.collection.objects.link(c)
        c.parent = copy_arm
        for mod in list(c.modifiers):  # (a plain outfit: none of the effect's modifiers or marks)
            if mod.type == "NODES":
                c.modifiers.remove(mod)
            elif mod.type == "ARMATURE":
                mod.object = copy_arm
        for key_ in [k for k in c.keys() if k.startswith("mmd_disperse")]:
            del c[key_]
        copies.append(c)
    for c in list(copy_root.constraints):  # (the copy took the new outfit's follow constraint along)
        copy_root.constraints.remove(c)
    s.chain.clear()
    s.chain.add().outfit = copy_root
    s.chain_pace, s.chain_cut = "BAR", "FLASH"
    s.frame_start, s.frame_end = 80, 140
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with an outfit before the old one")
    cut = int(outfit_chain.cut_frames(s, 1)[0])
    scene.frame_set(cut - 1)
    before_cut = (evaluated_counts(copies[0]), evaluated_counts(old_mesh))
    scene.frame_set(cut)
    at_cut = (evaluated_counts(copies[0]), evaluated_counts(old_mesh))
    card = [o for o in bpy.data.objects if o.get(outfit_chain.P_CARD) == s.mask]
    bound = all(m.object == base.armature for c in copies for m in c.modifiers if m.type == "ARMATURE")
    # (a mesh that does not share the old skeleton stays on its own armature, which copies the old pose bone by bone)
    copying = copy_arm.name in list(s.mask.get(effect.P_FOLLOWERS, [])) and any(
        con.name == effect.FOLLOW for pb in copy_arm.pose.bones for con in pb.constraints)
    models = list(s.mask.get(outfit_chain.P_MODELS, []))
    check(models == [copy_root.name] and (bound or copying) and card
          and before_cut[0] > 0 and before_cut[1] == 0 and at_cut[0] == 0 and at_cut[1] > 0,
          "outfit before the old one: worn until the cut at %d %s, then the old one %s, a card hides it "
          "(%s, models %s, %d card)" % (cut, before_cut, at_cut, "bound" if bound else "copying the pose" if copying
                                       else "not following", models, len(card)))
    check(not draw_panels(bpy.context), "panels draw with the outfits before the old one")
    bpy.ops.mmd_disperse.remove()
    back = all(m.object == copy_arm for c in copies for m in c.modifiers if m.type == "ARMATURE")
    back = back and not any(con.name == effect.FOLLOW for pb in copy_arm.pose.bones for con in pb.constraints)
    check(back and not [c for c in copies if c.modifiers.get(outfit_chain.MOD)] and not copy_root.constraints
          and not [o for o in bpy.data.objects if o.get(outfit_chain.P_CARD) is not None]
          and not [o for o in base.meshes if o.modifiers.get(outfit_chain.MOD)],
          "outfit chain removed with the effect: back on its own armature")
    s.chain.clear()
    for c in copies:
        me = c.data
        bpy.data.objects.remove(c)
        bpy.data.meshes.remove(me)
    bpy.data.objects.remove(copy_arm)
    bpy.data.objects.remove(copy_root)

    check(not draw_panels(bpy.context), "panels draw with the 1.13 options")
    if made_camera is not None:
        scene.camera = None
        bpy.data.objects.remove(made_camera)
    for key_, value in saved.items():
        setattr(s, key_, value)
    if had_beats and s.beat_audio:
        bpy.ops.mmd_disperse.find_beats()
    else:
        beats.remove()
    s.beat_sync = saved["beat_sync"]
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.13 checks")

    # --- 1.14: printed layer by layer (the supports, the laser heads), the dimension switch
    from mmd_disperse import dimension, printer  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "noise_amount", "edge_glow",
        "print_layers", "print_supports", "print_lasers", "dim_style", "dim_reverse", "dim_length", "dim_film",
        "dim_lights", "beat_sync", "trigger", "finale")}
    made_camera = None
    if scene.camera is None:  # (the laser heads stand round her from it, the film sheet hangs in front of it)
        made_camera = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(made_camera)
        made_camera.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
        made_camera.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = made_camera
    s.trigger, s.finale, s.beat_sync = "NONE", False, False
    s.path, s.entrance, s.exit_style, s.easing = "PRINT", "GROW", "FRAGMENTS", "LINEAR"
    s.noise_amount, s.print_layers, s.print_supports, s.print_lasers = 0.0, 40, True, 4
    s.frame_start, s.frame_end = 20, 80
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build printed layer by layer")
    mask = s.mask
    rec = printer.record(mask) or {}
    layer, lead = float(rec.get("layer", 0.0)), float(rec.get("lead", 0.0))
    new_mesh = target.meshes[0]
    stored = np.empty(len(new_mesh.data.vertices), dtype=np.float32)
    new_mesh.data.attributes[ATTR_ARRIVAL].data.foreach_get("value", stored)
    scale = new_mesh.matrix_world.to_scale()
    steps = (stored * (abs(scale.x) + abs(scale.y) + abs(scale.z)) / 3.0 - lead) / max(layer, 1e-9)
    check(rec and abs(layer * 40 - float(rec["height"])) < 1e-4 * height
          and float(np.abs(steps - np.round(steps)).max()) < 1e-3 and len(np.unique(np.round(steps))) > 20,
          "printed layer by layer: layers of %.3f, every vertex of the new outfit on a whole layer (%d of them)"
          % (layer, len(np.unique(np.round(steps)))))
    twins = printer.objects(mask, "TWIN")
    check(len(twins) == len(target.meshes) and all(t.data == m.data and t.hide_render for t, m in
                                                   zip(sorted(twins, key=lambda t: t[printer.P_SOURCE]),
                                                       sorted(target.meshes, key=lambda m: m.name)))
          and len(printer.objects(mask, "LASERS")) == 1 and len(printer.objects(mask, "LIGHT")) == 1,
          "print: a hidden twin of each mesh of the new outfit (%d), the laser heads and their light" % len(twins))
    first = effect._frame_at(mask, lead)
    last = effect._frame_at(mask, lead + float(rec.get("height", 0.0)))
    lasers = printer.objects(mask, "LASERS")[0]
    supports = printer.objects(mask, "SUPPORTS")
    fps = scene.render.fps / scene.render.fps_base
    scene.frame_set(int(first) - 2)
    waiting = evaluated_counts(lasers)
    mid = int(round((first + last) / 2.0))
    scene.frame_set(mid)
    shooting = evaluated_counts(lasers)
    whole = evaluated_counts(twins[0])
    light_z = printer.objects(mask, "LIGHT")[0].matrix_world.translation.z
    standing = sum(evaluated_counts(o) for o in supports)
    scene.frame_set(int(last) + 3)
    stopped = evaluated_counts(lasers)
    gone_at = last + (printer.SNAP + printer.SNAP_SPREAD + printer.CRUMBLE) * fps + 2.0
    scene.frame_set(int(math.ceil(last + (printer.SNAP + 0.5 * printer.SNAP_SPREAD) * fps)))
    crumbling = sum(evaluated_counts(o) for o in supports)
    scene.frame_set(int(math.ceil(gone_at)))
    left = sum(evaluated_counts(o) for o in supports)
    check(waiting == 0 and shooting > 0 and stopped == 0 and whole == len(new_mesh.data.vertices)
          and rec["lo"] < light_z < rec["lo"] + rec["height"],
          "laser heads shoot only while it prints (%d, %d, %d vertices), the twin is all of her (%d), the light on "
          "the layer (%.2f)" % (waiting, shooting, stopped, whole, light_z))
    check(rec["supports"] == 0 or (standing > 0 and crumbling > 0 and left == 0),
          "supports: %d found, printed (%d vertices half way), crumbling once it is done (%d), gone after (%d)"
          % (rec["supports"], standing, crumbling, left))
    glowing = [sl.material.name for ob in target.meshes for sl in ob.material_slots
               if sl.material is not None and sl.material.get(materials.P_PRINT)]
    check(glowing and not [sl.material for ob in base.meshes for sl in ob.material_slots
                           if sl.material is not None and sl.material.get(materials.P_PRINT)],
          "the newest layers glow on the new outfit (%d materials), not on the old one" % len(glowing))
    check(not draw_panels(bpy.context), "panels draw printed layer by layer")
    s.path, s.exit_style = "SPHERE", "SHRINK"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and not printer.objects(s.mask)
          and not [m for m in bpy.data.materials if m.get(materials.P_PRINT)]
          and not [o for o in bpy.data.objects if o.get(printer.P_PRINT) is not None],
          "print off: its twins, supports, lasers and light gone, the glow out of the materials")

    # the dimension switch: along the front the new outfit comes in realistic, the head turns as the front passes it
    s.path, s.seeds, s.entrance, s.easing = "SURFACE", "ORIGIN", "GROW", "EASE"
    s.dim_style, s.dim_reverse, s.dim_film, s.dim_lights = "FRONT", False, True, True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the dimension switch")
    mask = s.mask

    def real(mat):
        node = mat.node_tree.nodes.get(materials.REAL + " On") if mat.node_tree else None
        return node.outputs[0].default_value if node is not None else None

    new_mats = [m for ob in target.meshes for m in dimension._materials(ob)]
    old_free = [m for ob in base.meshes for m in dimension._materials(ob) if not dimension._locked(s, m)]
    old_locked = [m for ob in base.meshes for m in dimension._materials(ob) if dimension._locked(s, m)]
    film = next(iter(dimension.objects(mask, "FILM")), None)
    lights_ = [o for o in dimension.objects(mask) if o.type == "LIGHT"]
    kinds = sorted({m.get(materials.P_REAL) for m in new_mats + old_free + old_locked})
    scene.frame_set(s.frame_start - 1)
    early = ([real(m) for m in old_locked], film.get(dimension.FILM) if film else None)
    scene.frame_set(s.frame_end + 20)
    late = ([real(m) for m in old_locked], film.get(dimension.FILM) if film else None,
            sum(o.data.energy for o in lights_))
    check(film is not None and len(lights_) == 3 and all(real(m) == 1.0 for m in new_mats)
          and all(real(m) == 0.0 for m in old_free) and old_locked and all(v == 0.0 for v in early[0])
          and all(v == 1.0 for v in late[0]) and early[1] == 0.0 and late[1] == 1.0 and late[2] > 0.0,
          "along the front: the new outfit realistic, the old one as it is, the head turning as the front passes it "
          "(%s), the film look and the lights coming up (kinds %s)" % (early[0][:2] + late[0][:2], kinds))
    s.dim_reverse = True
    check(all(real(m) == 0.0 for m in new_mats) and all(real(m) == 1.0 for m in old_free),
          "reversed: the new outfit as it is, the old one realistic")
    s.dim_reverse = False
    # on the beats: the whole of her flips, ending realistic
    s.dim_style, s.dim_length = "BEATS", 1.5
    wave = float(mask[effect.P_WAVE])
    moment = effect._frame_at(mask, effect._finale_start(s, wave, mask))
    probe = new_mats[0]
    seen = []
    for f in range(int(moment - 1.5 * fps) - 2, int(moment) + 4):
        scene.frame_set(f)
        seen.append(real(probe))
    flips = sum(1 for a, b in zip(seen, seen[1:]) if a != b)
    check(flips >= 3 and seen[-1] == 1.0 and seen[0] == 0.0,
          "on the beats: she flips %d times before the moment and stays realistic" % flips)
    check(not draw_panels(bpy.context), "panels draw with the dimension switch")
    s.dim_style = "NONE"
    check(not [m for m in bpy.data.materials if m.get(materials.P_REAL)] and not dimension.objects(mask),
          "dimension switch off: the realistic look out of the materials, the film sheet and the lights gone")
    if made_camera is not None:
        scene.camera = None
        bpy.data.objects.remove(made_camera)
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.14 checks")

    # --- 1.15: the slot machine (a cover), the totem in the mist
    from mmd_disperse import cover_nodes, slot, totem  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "cover_style",
        "cover_color", "slot_tease", "beat_sync", "trigger", "finale", "totem_enable", "totem_shape", "totem_text",
        "totem_object", "totem_size", "totem_lead", "arc_enable", "arc_strike")}
    made_camera = None
    if scene.camera is None:  # (the machine is fitted to its picture, the totem stands behind her from it)
        made_camera = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(made_camera)
        made_camera.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
        made_camera.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = made_camera
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.arc_enable = "NONE", False, False, False
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end, s.slot_tease = 20, 80, False
    s.cover_style = "SLOT"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the slot machine")
    mask = s.mask
    kinds = sorted({o.get(cover.P_KIND) for o in cover.objects(mask)})
    check(kinds == ["COINS", "LEVER", "REEL_0", "REEL_1", "REEL_2", "SLOT"],
          "slot machine: the cabinet, three reels, the lever and the coins (%s)" % kinds)
    moment = effect._frame_at(mask, effect._finale_start(s, float(mask.get(effect.P_WAVE, 0.0)), mask))
    rounds, when = slot.plan(moment, [], fps, False)
    machine = cover.objects(mask, "SLOT")[0]
    reels = [cover.objects(mask, "REEL_%d" % k)[0] for k in range(3)]
    coins = cover.objects(mask, "COINS")[0]
    step = 2.0 * math.pi / len(slot.SLOTS)

    def showing():
        out = []
        for r in reels:
            a = r.rotation_euler[0] / step
            out.append((int(round(a)) % len(slot.SLOTS), abs(a - round(a)) < 0.02, float(r.get("mmdd_blur", 0.0))))
        return out

    from mmd_disperse.model import rest_bounds  # noqa: E402
    floor_z = rest_bounds(base.meshes)[0].z  # (where she stands: what is left of the old outfit may be her head)
    scene.frame_set(int(math.floor(when["start"])) - 1)
    hidden_before = machine.hide_render
    scene.frame_set(int(math.ceil(when["land"])) + 1)
    landed_z = machine.matrix_world.translation.z
    stops = rounds[-1][2]
    scene.frame_set(int(round(0.5 * (stops[0] + stops[1]))))
    halfway = showing()
    scene.frame_set(int(math.ceil(moment)) + 1)
    jackpot = showing()
    check(hidden_before and abs(landed_z - floor_z) < 0.02 * height and halfway[0][:2] == (0, True)
          and halfway[1][2] > 0.5 and halfway[2][2] > 0.5 and all(j[:2] == (0, True) and j[2] == 0.0 for j in jackpot),
          "slot machine: lands on the floor, the reels stop one by one and show 7 7 7 at the moment (%s, %s)"
          % (halfway, jackpot))
    # it hides all of her at the moment: her box on the picture inside its front
    here = cover.row(cover.seen_of(mask), moment)
    xs, ys, ok = sampling.project(scene, scene.camera, [machine.matrix_world @ Vector((x, -0.5 * slot.DEPTH, z)) for x in
                                                         (-0.5 * float(machine.get(cover.P_KEY).split(":")[1]),
                                                          0.5 * float(machine.get(cover.P_KEY).split(":")[1]))
                                                         for z in (0.0, 1.0)])
    box = here["box"] if here else (0.0, 0.0, 0.0, 0.0)
    check(ok.all() and xs.min() <= box[0] + 1e-3 and xs.max() >= box[1] - 1e-3 and ys.min() <= box[2] + 1e-3
          and ys.max() >= box[3] - 1e-3,
          "slot machine: its front covers all of her on the picture at the moment (%.2f..%.2f x %.2f..%.2f over "
          "%.2f..%.2f x %.2f..%.2f)" % (xs.min(), xs.max(), ys.min(), ys.max(), box[0], box[1], box[2], box[3]))
    blink = [d for d in (machine.animation_data.drivers if machine.animation_data else [])
             if d.data_path == '["mmdd_blink"]']
    check(len(blink) == 1 and blink[0].driver.is_valid and blink[0].driver.is_simple_expression,
          "slot machine: the bulbs take turns by a simple expression of the frame (no Python)")
    scene.frame_set(int(math.floor(moment)) - 2)
    before_coins = evaluated_counts(coins)
    scene.frame_set(int(math.ceil(moment + (slot.COIN_GUSH + 1.6) * fps)))
    flying = evaluated_counts(coins)
    lowest = None
    if flying:
        ev = coins.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me = ev.to_mesh()
        lowest = min((coins.matrix_world @ v.co).z for v in me.vertices)
        ev.to_mesh_clear()
    scene.frame_set(int(math.ceil(when["gone"])) + 2)
    gone = machine.hide_render and all(r.hide_render for r in reels)
    check(before_coins == 0 and flying > 0 and lowest is not None and lowest > floor_z - 0.01 * height and gone,
          "slot machine: coins gush out at the moment and lie on the floor (lowest %.3f, floor %.3f), the machine "
          "gone after it rises" % (lowest if lowest is not None else float("nan"), floor_z))
    s.slot_tease = True
    rounds, when = slot.plan(moment, [], fps, True)
    lever = cover.objects(mask, "LEVER")[0]
    scene.frame_set(int(math.ceil(rounds[0][2][2])) + 1)
    miss = showing()
    pulls = []
    for f in range(int(when["start"]), int(moment)):
        scene.frame_set(f)
        pulls.append(lever.rotation_euler[0])
    peaks = sum(1 for i in range(1, len(pulls) - 1) if pulls[i] > 0.8 and pulls[i] >= pulls[i - 1]
                and pulls[i] > pulls[i + 1])
    check([m_[0] for m_ in miss] == list(slot.MISS) and peaks == 2,
          "cherries first: the first pull stops on cherry, cherry, bell (%s) and the lever is pulled twice (%d)"
          % (miss, peaks))
    # an orbiting camera (on an animated pivot): its matrix at a frame without going there; the machine is turned to
    # the camera as it is at the moment, wherever the scene is when the effect syncs
    pivot = bpy.data.objects.new("MMDD Test Pivot", None)
    scene.collection.objects.link(pivot)
    pivot.location = (float(centre_xy[0]), float(centre_xy[1]), 0.0)
    orbiting = bpy.data.objects.new("MMDD Orbit Camera", bpy.data.cameras.new("MMDD Orbit Camera"))
    scene.collection.objects.link(orbiting)
    orbiting.parent = pivot
    orbiting.location = (0.0, -2.5 * height, 0.55 * height)
    orbiting.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    for f_, a_ in ((1, -25.0), (100, 25.0)):
        pivot.rotation_euler = (0.0, 0.0, math.radians(a_))
        pivot.keyframe_insert("rotation_euler", index=2, frame=f_)
    was_camera = scene.camera
    scene.camera = orbiting
    scene.frame_set(1)
    guess = sampling.matrix_at(orbiting, 63.0)
    scene.frame_set(63)
    real_m = orbiting.matrix_world.copy()
    check(max(abs(guess[i][j] - real_m[i][j]) for i in range(4) for j in range(4)) < 1e-3 * height,
          "matrix_at: an orbiting camera's matrix at a frame without going there")
    s.slot_tease = False
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "slot machine built for an orbiting camera")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    scene.frame_set(1)
    effect.sync(s)  # (synced far from the moment: the camera is somewhere else then)
    machine = cover.objects(s.mask, "SLOT")[0]
    scene.frame_set(int(round(moment)))
    front = machine.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))
    to_cam = orbiting.matrix_world.translation - machine.matrix_world.translation
    front.z = to_cam.z = 0.0
    turned = math.degrees(front.angle(to_cam)) if front.length and to_cam.length else 180.0
    check(turned < 3.0, "slot machine: faces the camera as it is at the moment though synced at frame 1 (%.1f deg off)"
          % turned)
    scene.camera = was_camera
    bpy.data.objects.remove(orbiting)
    bpy.data.objects.remove(pivot)
    s.cover_style = "SLOT"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "slot machine built again for the test camera")
    check(not draw_panels(bpy.context), "panels draw with the slot machine")
    s.cover_style = "NONE"
    check(not cover.objects(mask) and not [m_ for m_ in bpy.data.materials if m_.name.startswith(
        materials.COVER_MATERIAL + " Slot") or m_.name.startswith(materials.COVER_MATERIAL + " Reel")],
          "slot machine off: its pieces and materials gone")
    # the totem in the mist: it swirls, gathers into the shape at the start of the transformation, blows away after
    s.cover_style, s.slot_tease = "NONE", False
    s.totem_enable, s.totem_shape, s.totem_size, s.totem_lead = True, "STAR", 1.25, 2.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the totem in the mist")
    mask = s.mask
    obs = totem.objects(mask)
    mod = obs[0].modifiers[0] if obs and obs[0].modifiers else None
    ids = input_identifiers(mod.node_group) if mod else {}
    gather = float(mod[ids["Gather"]]) if mod else -1.0
    release = float(mod[ids["Release"]]) if mod else -1.0
    moment = effect._frame_at(mask, effect._finale_start(s, float(mask.get(effect.P_WAVE, 0.0)), mask))
    check(len(obs) == 1 and len(obs[0].data.vertices) == totem.PUFFS and abs(gather - s.frame_start) < 0.5
          and release >= moment, "totem: %d puffs gathering at the start (%.1f), blowing away after the new outfit is "
                                  "complete (%.1f >= %.1f)" % (len(obs[0].data.vertices) if obs else 0, gather,
                                                              release, moment))
    if obs:
        ob = obs[0]
        target_at = np.empty(3 * totem.PUFFS, dtype=np.float32)
        ob.data.attributes["mmdd_target"].data.foreach_get("vector", target_at)
        target_at = target_at.reshape(-1, 3)
        scene.frame_set(int(math.floor(mod[ids["Start"]])) - 2)
        dark = evaluated_counts(ob)
        scene.frame_set(int(math.ceil(gather + 0.8 * float(mod[ids["Gather Time"]]))) + 1)
        deps = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(deps)
        me = ev.to_mesh()
        corners = np.empty(3 * len(me.vertices), dtype=np.float32)
        me.vertices.foreach_get("co", corners)
        ev.to_mesh_clear()
        per = len(corners) // (3 * totem.PUFFS) if len(corners) else 0
        centres = corners.reshape(totem.PUFFS, per, 3).mean(axis=1) if per else np.zeros((0, 3))
        off = np.linalg.norm(centres - target_at, axis=1) if len(centres) else np.array([np.inf])
        scene.frame_set(int(math.ceil(release + float(mod[ids["Blow Time"]]) * 1.4)) + 2)
        after = evaluated_counts(ob)
        check(dark == 0 and per > 0 and float(np.median(off)) < 0.08 * height and after == 0,
              "totem: no mist before it swirls, the puffs in their places in the star once it gathers (median %.3f "
              "model heights off), none left once it has blown away" % (float(np.median(off)) / height))
    sizes = {}
    for shape in ("HEART", "TEXT"):
        s.totem_shape = shape
        made = totem.objects(mask)
        sizes[shape] = len(made[0].data.vertices) if made else 0
    s.totem_shape = "OBJECT"
    nothing = not totem.objects(mask)
    bpy.ops.mesh.primitive_monkey_add(size=1.0)
    monkey = bpy.context.active_object
    s.totem_object = monkey
    made = totem.objects(mask)
    check(sizes == {"HEART": totem.PUFFS, "TEXT": totem.PUFFS} and nothing and made
          and made[0].get(totem.P_KEY, "").count(monkey.name) == 1,
          "totem: a heart, words, nothing without a mesh, then the shape of a mesh (%s)" % sizes)
    check(not draw_panels(bpy.context), "panels draw with the totem")
    s.totem_object = None
    bpy.data.objects.remove(monkey)
    s.totem_enable = False
    check(not totem.objects(mask) and bpy.data.node_groups.get(cover_nodes.TOTEM_GROUP) is None
          and bpy.data.objects.get(cover_nodes.PUFF) is None,
          "totem off: its mist, group and puff gone")
    if made_camera is not None:
        scene.camera = None
        bpy.data.objects.remove(made_camera)
    for key_, value in saved.items():
        setattr(s, key_, value)
    # a preset's own sizes (the print's even layers: no noise, no push) do not carry over into the next preset (on a
    # stand-in for the panel: nothing to rebuild, nothing left behind)
    from mmd_disperse import presets as presets_  # noqa: E402

    class _Panel:
        def __init__(self, size):
            self.auto_size, self.size_reference, self.base, self.target = True, size, None, None

        def __getattr__(self, name):
            return None

    stand_in = _Panel(height)
    presets_.apply(stand_in, "LASER_PRINT")
    printed = (stand_in.noise_amount, stand_in.edge_push)
    presets_.apply(stand_in, "MAGICAL")
    check(printed == (0.0, 0.0) and abs(stand_in.noise_amount - effect.SIZE_RATIOS["noise_amount"] * height) < 1e-6 * height
          and abs(stand_in.edge_push - effect.SIZE_RATIOS["edge_push"] * height) < 1e-6 * height,
          "presets: the next preset starts from the sizes fitted to the model (noise %.4f, push %.4f)"
          % (stand_in.noise_amount, stand_in.edge_push))
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.15 checks")

    # --- 1.16: the ghost, the marionette, the shadow play and the painting, the mirror first
    from mmd_disperse import ghost as ghost_mod, mirror as mirror_mod, puppet as puppet_mod  # noqa: E402
    from mmd_disperse import shadowplay, timewarp  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "float_up", "float_height", "time_warp", "warp_length", "ghost_enable", "ghost_mist",
        "ghost_light", "puppet_enable", "shadow_enable", "shadow_style", "shadow_length", "mirror_enable",
        "mirror_length", "mirror_first")}
    made_camera = None
    if scene.camera is None:  # (the shadow play and the mirror turn to it)
        made_camera = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(made_camera)
        made_camera.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
        made_camera.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = made_camera
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end = 20, 80

    def moment_of():
        return effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))

    def outfit_materials(model):
        return {sl.material for ob in model.meshes for sl in ob.material_slots
                if sl.material is not None and sl.material.node_tree is not None}

    def node_value(mat, name):
        return mat.node_tree.nodes[name].outputs[0].default_value

    # the ghost: see-through from the feet up while she is a spirit, floating, the mist and the candle
    s.float_up, s.float_height = True, 0.1
    s.ghost_enable, s.ghost_mist, s.ghost_light = True, True, True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the ghost")
    moment = moment_of()
    start = effect._frame_at(s.mask, 0.0)
    both = outfit_materials(base) | outfit_materials(target)
    spirits = [mm for mm in bpy.data.materials if mm.get(materials.P_GHOST)]
    drivers = [d for mm in spirits for d in (mm.node_tree.animation_data.drivers if mm.node_tree.animation_data else [])]
    one = next(iter(sorted(spirits, key=lambda mm: mm.name)), None)
    seen_on, seen_feet = [], []
    for f_ in (start - ghost_mod.IN * fps - 3, 0.5 * (start + moment), moment + (ghost_mod.AFTER + ghost_mod.OUT) * fps + 3):
        scene.frame_set(int(round(f_)))
        seen_on.append(round(node_value(one, materials.GHOST + " On"), 2) if one else -1.0)
        seen_feet.append(node_value(one, materials.GHOST + " Feet") if one else 0.0)
    mist = next(iter(ghost_mod.objects(s.mask, "MIST")), None)
    candle = next(iter(ghost_mod.objects(s.mask, "CANDLE")), None)
    scene.frame_set(int(round(0.5 * (start + moment))))
    lit = candle.data.energy if candle else 0.0
    puffs = evaluated_counts(mist) if mist else 0
    check(set(spirits) == both and drivers and all(d.driver.is_valid and d.driver.is_simple_expression for d in drivers)
          and seen_on == [0.0, 1.0, 0.0] and seen_feet[1] > seen_feet[0] + 0.05 * height and puffs > 0 and lit > 0.0,
          "ghost: every material of both outfits a spirit (by simple expressions) while she changes (%s), her feet "
          "lifted with the float, the mist sinking (%d), the candle lit" % (seen_on, puffs))
    check(not draw_panels(bpy.context), "panels draw with the ghost")
    s.ghost_enable = False
    check(not [mm for mm in bpy.data.materials if mm.get(materials.P_GHOST) or mm.get(materials.P_GHOST_BLEND)]
          and not ghost_mod.objects(s.mask), "ghost off: the spirit look out of the materials, the mist and candle gone")
    s.float_up = False
    # the marionette: the bar, its strings snapping one by one up to the moment, porcelain on the old outfit only
    s.puppet_enable, s.time_warp, s.warp_length = True, "TWOS", 2.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the marionette")
    moment = moment_of()
    snaps_ = puppet_mod.snaps(moment, [], fps)
    kinds = sorted(o.get(puppet_mod.P_KIND) for o in puppet_mod.objects(s.mask))
    porcelain = {mm for mm in bpy.data.materials if mm.get(materials.P_PORCELAIN)}
    strings = next(iter(puppet_mod.objects(s.mask, "STRINGS")), None)

    def string_area():
        ev = strings.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me_ = ev.to_mesh()
        area = sum(p.area for p in me_.polygons)
        ev.to_mesh_clear()
        return area

    scene.frame_set(int(snaps_[0]) - 2)
    hanging = string_area()
    scene.frame_set(int(math.ceil(moment + (puppet_mod.WHIP + puppet_mod.AWAY[1]) * fps)) + 2)
    snapped = string_area()
    locked_mats = [mm for mm in porcelain if dimension._locked(s, mm)]
    scene.frame_set(int(math.ceil(moment)) + 1)
    turned_back = all(node_value(mm, materials.PORCELAIN + " On") < 0.01 for mm in locked_mats)
    time_keys, _speeds = timewarp.keys_for("TWOS", int(moment), s.warp_length, fps, before=True)
    parts_ = {"objects": kinds == ["BAR", "HOOK_0", "HOOK_1", "HOOK_2", "HOOK_3", "HOOK_4", "STRINGS"],
              "porcelain": bool(porcelain) and porcelain <= outfit_materials(base)
              and not porcelain & outfit_materials(target),
              "snaps": abs(snaps_[-1] - moment) < 0.5 and all(b_ > a_ for a_, b_ in zip(snaps_, snaps_[1:])),
              "strings": hanging > 0.0 and snapped < 1e-5 * hanging, "head back": turned_back,
              "twos": max(f_ for f_, _v, _i in time_keys) <= moment + 1}
    check(all(parts_.values()), "marionette: the bar, five strings snapping up to the moment (%s; %.4f then %.6f), "
                                "porcelain on the old outfit, her head and hair back at the moment, on twos only "
                                "before it (%s)" % ([round(x_, 1) for x_ in snaps_], hanging, snapped,
                                                    [k_ for k_, ok_ in parts_.items() if not ok_] or "all"))
    check(not draw_panels(bpy.context), "panels draw with the marionette")
    s.puppet_enable, s.time_warp = False, "NONE"
    check(not puppet_mod.objects(s.mask) and not [mm for mm in bpy.data.materials if mm.get(materials.P_PORCELAIN)],
          "marionette off: its bar, strings and porcelain gone")
    # the shadow play and the painting: pressed flat onto the plane, leather or oil paint, out again after the moment
    for style in ("SHADOW", "PAINTING"):
        s.shadow_enable, s.shadow_style, s.shadow_length = True, style, 1.5
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the %s" % style.lower())
        moment = moment_of()
        meshes_ = base.meshes + target.meshes
        mods = [ob.modifiers.get(shadowplay.MOD) for ob in meshes_]
        plane = next(iter(shadowplay.objects(s.mask, "PLANE")), None)
        normal = plane.matrix_world.to_3x3().normalized() @ Vector((0.0, 1.0, 0.0)) if plane else Vector()
        scene.frame_set(int(round(moment - 0.5 * s.shadow_length * fps)))
        ev = base.meshes[0].evaluated_get(bpy.context.evaluated_depsgraph_get())
        me_ = ev.to_mesh()
        depths = [(base.meshes[0].matrix_world @ v.co).dot(normal) for v in me_.vertices]
        ev.to_mesh_clear()
        flat_depth = (max(depths) - min(depths)) if depths else -1.0
        look = materials.P_OIL if style == "PAINTING" else materials.P_LEATHER
        dressed = {mm for mm in bpy.data.materials if mm.get(look)}
        kinds = sorted(o.get(shadowplay.P_KIND) for o in shadowplay.objects(s.mask))
        want = ["CANVAS", "FRAME", "PLANE"] if style == "PAINTING" else ["HOOK_L", "HOOK_R", "PLANE", "RODS", "SCREEN"]
        check(all(mod is not None and ob.modifiers[-1] == mod for ob, mod in zip(meshes_, mods))
              and 0.0 <= flat_depth < 0.01 * height and dressed == outfit_materials(base) | outfit_materials(target)
              and kinds == want,
              "%s: both outfits pressed flat (%.4f model heights deep), every material %s, %s"
              % (style.lower(), flat_depth / height, "oil paint" if style == "PAINTING" else "leather", kinds))
    check(not draw_panels(bpy.context), "panels draw with the shadow play")
    s.shadow_enable = False
    check(not shadowplay.objects(s.mask) and not any(ob.modifiers.get(shadowplay.MOD) for ob in base.meshes + target.meshes)
          and not [mm for mm in bpy.data.materials if mm.get(materials.P_LEATHER) or mm.get(materials.P_OIL)],
          "shadow play off: the modifiers, the screen, the frame and the looks gone")
    # the mirror first: her reflection in the old outfit, then in the new one before she changes, behind the glass
    s.mirror_enable, s.mirror_length, s.mirror_first = True, 2.0, 0.8
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the mirror first")
    moment = moment_of()
    copies = {o.get(mirror_mod.P_OUTFIT): o for o in mirror_mod.objects(s.mask, "REFLECTION")}
    glass = next(iter(mirror_mod.objects(s.mask, "GLASS")), None)
    shown = []
    behind_ok = True
    for f_ in (moment - 1.5 * fps, moment - 0.3 * fps):
        scene.frame_set(int(round(f_)))
        shown.append(sorted(k_ for k_, o in copies.items() if evaluated_counts(o) > 0))
        front_ = glass.matrix_world.to_3x3().normalized() @ Vector((0.0, -1.0, 0.0))
        for o in copies.values():
            ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
            me_ = ev.to_mesh()
            if any((o.matrix_world @ v.co - glass.matrix_world.translation).dot(front_) > 1e-4 * height
                   for v in me_.vertices):
                behind_ok = False
            ev.to_mesh_clear()
    check(shown == [["OLD"], ["NEW"]] and behind_ok,
          "mirror first: her reflection in the old outfit, then the new one before she changes (%s), all of it "
          "behind the glass" % shown)
    check(not draw_panels(bpy.context), "panels draw with the mirror")
    s.mirror_enable = False
    check(not mirror_mod.objects(s.mask), "mirror off: the glass, the frame, the twins and the reflections gone")
    # the polaroid: in her hand she is in it, small, in the new outfit, on the photo and in front of it
    from mmd_disperse import photo as photo_mod  # noqa: E402
    s.cover_style = "POLAROID"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the polaroid")
    moment = moment_of()
    figures = cover.objects(s.mask, "PHOTO_FIGURE")
    scene.frame_set(int(round(moment - 0.5 * (photo_mod.IN + photo_mod.FLY) * fps)))
    inside, total = True, 0
    for o in figures:
        ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me_ = ev.to_mesh()
        for v in me_.vertices:
            total += 1
            if (abs(v.co.x - photo_mod.PHOTO[2]) > 0.5 * photo_mod.PHOTO[0] + 1e-4
                    or abs(v.co.y - photo_mod.PHOTO[3]) > 0.5 * photo_mod.PHOTO[1] + 1e-4 or v.co.z < 0.0006):
                inside = False
        ev.to_mesh_clear()
    check(figures and total > 0 and inside and len(figures) == len(target.meshes),
          "polaroid: the new outfit in the photo in her hand (%d points), all on the photo and in front of it" % total)
    s.cover_style = "NONE"
    check(not cover.objects(s.mask), "polaroid off: the card, the figure and the twins gone")
    if made_camera is not None:
        scene.camera = None
        bpy.data.objects.remove(made_camera)
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.16 checks")

    # --- 1.17: the journeys out to the Earth and into the eye, the world folding round her
    from mmd_disperse import voyage  # noqa: E402
    from mmd_disperse.cover_nodes import FOLD_WAY  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "shot_enable", "shot_style", "shot_length", "domain_enable", "domain_style",
        "domain_arrive", "domain_open", "domain_hold", "domain_close")}
    made_camera = None
    if scene.camera is None:  # (the journeys start and end where the scene camera is; the ball holds it)
        made_camera = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(made_camera)
        made_camera.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
        made_camera.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = made_camera
    scene_cam = scene.camera
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end = 20, 80
    s.domain_enable = False

    def moment_of():
        return effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))

    def journey_span(cam_):
        """(first, last) frames our camera `cam_` shows, from the markers."""
        marks_ = sorted((m.frame, m.camera) for m in scene.timeline_markers if m.name.startswith(camera_moves.MARKER))
        ours_ = [f_ for f_, c_ in marks_ if c_ == cam_]
        after_ = [f_ for f_, c_ in marks_ if ours_ and f_ > ours_[0] and c_ != cam_]
        return (ours_[0] if ours_ else None), ((after_[0] - 1) if after_ else None)

    def role_of(name_):
        return next((o for o in camera_moves.shot_objects(s.mask) if o.get(camera_moves.P_ROLE) == name_), None)

    # the cuts (1.11): their focal length keys redone when the moment moves (they piled up before 1.17)
    s.shot_enable, s.shot_style, s.shot_length = True, "CUTS", 2.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the ultimate cuts")
    moment = moment_of()
    camera_moves.sync(s, s.mask, moment + 9, effect._focus(s.mask), base.armature, max(s.size_reference, 1e-3))
    cut_keys = []
    for role_ in ("LOW", "EYES", "WIDE"):
        cam_ = next((o for o in camera_moves.shot_objects(s.mask) if o.get(camera_moves.P_ROLE) == role_), None)
        ad_ = cam_.data.animation_data if cam_ is not None else None
        curves_ = camera_moves._curves(cam_.data) if ad_ is not None else []
        cut_keys.append(sum(len(fc.keyframe_points) for fc in curves_ if fc.data_path == "lens"))
    check(cut_keys == [2, 2, 2], "ultimate cuts: two focal length keys a camera after the moment moved (%s)" % cut_keys)
    # out to the Earth: from the scene camera up over her to where the whole Earth fills the picture, and back
    s.shot_enable, s.shot_style, s.shot_length = True, "EARTH", 2.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the journey out to the Earth")
    moment = moment_of()
    earth_cam, globe = role_of("EARTH_CAM"), role_of("EARTH")
    span_ = journey_span(earth_cam)
    parts_ = {"objects": sorted(o.get(camera_moves.P_ROLE) for o in camera_moves.shot_objects(s.mask))
              == sorted(voyage.EARTH_ROLES), "span": None not in span_}
    if parts_["span"]:
        scene.frame_set(span_[0])
        parts_["starts at the scene camera"] = (earth_cam.matrix_world.translation
                                                - scene_cam.matrix_world.translation).length < 1e-3 * height
        parts_["no Earth below the clouds"] = globe.hide_render
        scene.frame_set(int(round(moment)))
        spot_ = earth_cam.matrix_world.translation
        look_ = (earth_cam.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        middle_ = globe.matrix_world.translation
        radius_ = globe.matrix_world.to_scale().x
        off_ = math.degrees(look_.angle(middle_ - spot_))
        seen_ = math.degrees(math.asin(min(radius_ / max((middle_ - spot_).length, 1e-9), 1.0)))
        parts_["the whole Earth below at the moment"] = (not globe.hide_render and off_ < 1.0
                                                         and spot_.z - middle_.z > 1.5 * radius_
                                                         and 2.0 * seen_ < math.degrees(
                                                             camera_moves._width_angle(scene, earth_cam)))
        scene.frame_set(span_[1])
        parts_["ends at the scene camera"] = (earth_cam.matrix_world.translation
                                              - scene_cam.matrix_world.translation).length < 0.05 * height
    check(all(parts_.values()), "out to the Earth: from the scene camera, over her and out to the whole Earth below "
                                "at the moment (hidden below the clouds), back to the scene camera (%s)"
          % ([k_ for k_, ok_ in parts_.items() if not ok_] or "all"))
    check(not draw_panels(bpy.context), "panels draw with the journey out to the Earth")
    # into the eye: at the moment right at one of her pupils, looking into it, the iris shut; the eyes kept
    s.shot_style, s.shot_length = "PUPIL", 2.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the journey into the eye")
    moment = moment_of()
    eye_cam, iris_ = role_of("PUPIL_CAM"), role_of("IRIS")
    span_ = journey_span(eye_cam)
    record_ = s.mask.get(voyage.P_EYES)
    parts_ = {"objects": eye_cam is not None and iris_ is not None, "span": None not in span_,
              "eyes kept": record_ is not None}
    if all(parts_.values()):
        frames_ = [int(round(f_)) for f_ in record_["frames"]]
        at_ = frames_.index(int(round(moment)))
        pupils_ = [Vector(tuple(record_["eye%d" % k_])[3 * at_:3 * at_ + 3]) for k_ in range(2) if "eye%d" % k_ in record_]
        scene.frame_set(int(round(moment)))
        spot_ = eye_cam.matrix_world.translation
        look_ = (eye_cam.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        near_ = min(pupils_, key=lambda p_: (p_ - spot_).length)
        parts_["at the pupil"] = (near_ - spot_).length < 2.0 * voyage.NEAR * height
        parts_["looking into it"] = math.degrees(look_.angle(near_ - spot_)) < 2.0
        parts_["iris shut"] = iris_["mmdd_iris"] < 1e-3 and not iris_.hide_render
        scene.frame_set(span_[0])
        parts_["iris open at the start"] = iris_["mmdd_iris"] > 0.999
        parts_["starts at the scene camera"] = (eye_cam.matrix_world.translation
                                                - scene_cam.matrix_world.translation).length < 1e-3 * height
    check(all(parts_.values()), "into the eye: from the scene camera to right in front of a pupil at the moment, "
                                "looking into it, the iris shut (%s)" % ([k_ for k_, ok_ in parts_.items() if not ok_]
                                                                          or "all"))
    check(not draw_panels(bpy.context), "panels draw with the journey into the eye")
    s.shot_enable = False
    check(not camera_moves.shot_objects(s.mask) and voyage.P_EYES not in s.mask
          and not [m for m in scene.timeline_markers if m.name.startswith(camera_moves.MARKER)]
          and not [mm for mm in bpy.data.materials if mm.name in [materials._cover_name(k_)
                                                                 for k_ in materials.VOYAGE_KINDS]],
          "journeys off: the cameras, the Earth, the sheets, the markers, the kept eyes and the materials gone")
    # the world folding round her: the ground rolls in (nothing under her yet), closes into a ball over her at the
    # moment, opens out flat; the sky only after the moment
    s.domain_enable, s.domain_style, s.domain_arrive = True, "FLOWERS", "FOLD"
    s.domain_open, s.domain_hold, s.domain_close = 0.8, 0.3, "SHATTER"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the world folding round her")
    wave_ = float(s.mask.get(effect.P_WAVE, 0.0))
    big_ = effect._finale_start(s, wave_, s.mask)
    times_ = effect._fold_times(s, wave_, big_)
    world_ = domain.world_objects(s.mask)[0]
    fold_mod = world_.modifiers.get(domain.FOLD)
    ids_ = node_groups.input_identifiers(fold_mod.node_group) if fold_mod else {}
    shell_ = fold_mod[ids_["Shell"]] if fold_mod else 0.0
    floor_ = fold_mod[ids_["Floor"]] if fold_mod else 0.0
    mid_ = Vector(fold_mod[ids_["Center"]]) if fold_mod else Vector()

    def world_points(radius_at):
        """(sheet points, other points) of the world at the frame where the mask radius is `radius_at`."""
        at_ = effect._frame_at(s.mask, radius_at)  # (to a quarter frame)
        scene.frame_set(int(math.floor(at_)), subframe=float(at_ - math.floor(at_)))
        ev = world_.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me_ = ev.to_mesh()
        co_ = np.empty(len(me_.vertices) * 3)
        me_.vertices.foreach_get("co", co_)
        way_ = np.zeros(len(me_.vertices) * 3)
        if FOLD_WAY in me_.attributes:
            me_.attributes[FOLD_WAY].data.foreach_get("vector", way_)
        ev.to_mesh_clear()
        co_ = co_.reshape(-1, 3) @ np.array(world_.matrix_world)[:3, :3].T + np.array(world_.matrix_world)[:3, 3]
        on_ = np.linalg.norm(way_.reshape(-1, 3), axis=1) > 0.5
        return co_[on_], co_[~on_]

    rolling_at = times_["start"] + 0.5 * (times_["close"] - times_["start"])
    sheet_, other_ = world_points(rolling_at)
    out_ = np.hypot(sheet_[:, 0] - mid_.x, sheet_[:, 1] - mid_.y) if len(sheet_) else np.zeros(1)
    closing_at = times_["close"] - 1e-3 * wave_
    ball_, _other = world_points(closing_at)
    gap_ = (np.linalg.norm(ball_ - np.array((mid_.x, mid_.y, floor_ + shell_)), axis=1) / shell_
            if len(ball_) else np.zeros(1))
    flat_, sky_ = world_points(times_["end"] + 0.01 * wave_)
    parts_ = {"modifier": fold_mod is not None and world_.modifiers[-1] == fold_mod,
              "rolling, nothing under her": len(sheet_) > 0 and not len(other_) and out_.min() > 0.3 * shell_,
              "a ball round her": len(ball_) > 0 and float(np.percentile(np.abs(gap_ - 1.0), 95)) < 0.05,
              "flat after": len(flat_) > 0 and float(np.abs(flat_[:, 2] - floor_).max()) < 0.01 * height,
              "the sky after": len(sky_) > 0}
    check(all(parts_.values()), "world fold: the ground rolls in with nothing under her yet (%.2f of the ball's "
                                "radius clear), closes into a ball round her at the moment, opens out flat, the sky "
                                "only after (%s)" % (float(out_.min()) / max(shell_, 1e-9),
                                                     [k_ for k_, ok_ in parts_.items() if not ok_] or "all"))
    check(not draw_panels(bpy.context), "panels draw with the world fold")
    s.domain_arrive = "OPEN"
    check(world_.modifiers.get(domain.FOLD) is None, "world opening out of her again: the fold modifier gone")
    s.domain_enable = False
    check(not domain.world_objects(s.mask) and bpy.data.node_groups.get(cover_nodes.FOLD_GROUP) is None,
          "world change off: the world and the fold group gone")
    if made_camera is not None:
        scene.camera = None
        bpy.data.objects.remove(made_camera)
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.17 checks")

    # --- 1.18: a fingertip at an ear, the corner of an eye or the bridge of the nose; fists drummed on the chest
    # (made-up motions as in the 1.10 checks)
    up_, front_ = np.array((0.0, 0.0, 1.0)), np.array((0.0, -1.0, 0.0))
    left_ = np.cross(up_, front_)
    for case_, expect_ in (("ear", (30, ("EYE_L",))), ("glasses", (25, ("EYE_R",))), ("brief", None),
                           ("both hands", None)):
        touch_ = made_up(70)
        eyes_ = touch_.eyes[0]
        ear_l = eyes_ + left_ * (motion.EAR_SIDE * H) - front_ * (motion.EAR_BACK * H) - up_ * (motion.EAR_DOWN * H)
        ear_r = ear_l - 2.0 * left_ * (motion.EAR_SIDE * H)
        bridge_ = eyes_ + front_ * (motion.BRIDGE_FRONT * H)
        for side_ in ("L", "R"):
            touch_.index[side_][:] = touch_.tip[side_][0]
        if case_ == "ear":
            touch_.index["L"][30:41] = ear_l
        elif case_ == "glasses":
            touch_.index["R"][25:36] = bridge_
        elif case_ == "brief":
            touch_.index["L"][30:32] = ear_l
        else:
            touch_.index["L"][30:41] = ear_l
            touch_.index["R"][30:41] = ear_r
        found_ = motion.find(touch_, "TOUCH", H, FPS)
        check(found_ == expect_, "made-up touch (%s): %s" % (case_, found_))
    for case_, expect_ in (("drumming", (40, ("CHEST",))), ("slow", None)):
        beat_ = made_up(140)
        beat_.neck[:] = (0.0, 0.0, 0.85 * H)
        bone_ = motion.breastbone(beat_, H)[0]
        for side_, x_ in (("L", 1.0), ("R", -1.0)):
            beat_.palm[side_][:] = bone_ + (0.12 * H * x_, -0.2 * H, 0.0)
        for k_, at_ in enumerate((30, 35, 40) if case_ == "drumming" else (30, 75, 120)):
            side_ = "L" if k_ % 2 == 0 else "R"
            for d_ in range(-3, 4):
                beat_.palm[side_][at_ + d_] = bone_ + (0.0, -0.01 * H - 0.07 * H * abs(d_), 0.0)
        found_ = motion.find(beat_, "BEAT", H, FPS)
        check(found_ == expect_, "made-up chest beat (%s): %s" % (case_, found_))
    chest_points, chest_bones = motion.start_points(base.armature, ("CHEST",))
    check(len(chest_points) == 1, "the chest beat starts from the chest (%s)" % chest_bones)
    # the multiple exposure: copies of the old outfit swelling out up to the moment, of the new one gathering back
    from mmd_disperse import echo as echo_mod  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "echo_enable", "echo_count", "echo_spread", "echo_length", "domain_enable",
        "domain_style", "domain_arrive", "domain_open", "domain_hold")}
    made_camera = None
    if scene.camera is None:
        made_camera = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(made_camera)
        made_camera.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
        made_camera.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = made_camera
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end = 20, 80
    s.domain_enable = False
    s.echo_enable, s.echo_count, s.echo_spread, s.echo_length = True, 4, 0.6, 1.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the multiple exposure")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    copies_ = {o.get(echo_mod.P_OUTFIT): o for o in echo_mod.objects(s.mask, "COPIES")}

    def echo_instances(outfit_):
        """(how many copies of `outfit_` show now, the largest one's scale against its twin's)."""
        deps_ = bpy.context.evaluated_depsgraph_get()
        scales_ = [inst.matrix_world.to_scale().x / max(inst.object.original.matrix_world.to_scale().x, 1e-9)
                   for inst in deps_.object_instances
                   if inst.is_instance and inst.parent is not None
                   and inst.parent.original == copies_.get(outfit_)]
        return len(scales_), max(scales_) if scales_ else 0.0

    seen_ = {}
    for label_, f_ in (("before", moment - 1.5 * s.echo_length * fps), ("swelling", moment - 0.3 * s.echo_length * fps),
                       ("after", moment + 2), ("gathered", moment + (echo_mod.GATHER + 0.1) * s.echo_length * fps)):
        scene.frame_set(int(round(f_)))
        seen_[label_] = (echo_instances("OLD"), echo_instances("NEW"))
    echo_drivers = [d for o in copies_.values() for d in (o.animation_data.drivers if o.animation_data else [])]
    parts_ = {"objects": set(copies_) == {"OLD", "NEW"},
              "none before": seen_["before"][0][0] == 0 and seen_["before"][1][0] == 0,
              "old swelling": seen_["swelling"][0][0] == 4 and seen_["swelling"][0][1] > 1.1
              and seen_["swelling"][1][0] == 0,
              "new far out after": seen_["after"][1][0] == 4 and seen_["after"][1][1] > 1.3 and seen_["after"][0][0] == 0,
              "gathered": seen_["gathered"][1][0] == 0,
              "simple drivers": len(echo_drivers) == 4 and all(d.driver.is_valid and d.driver.is_simple_expression
                                                               for d in echo_drivers)}
    check(all(parts_.values()), "multiple exposure: four copies of the old outfit swelling out before the moment, of "
                                "the new one far out after it and gathered back in (%s; %s)"
          % (seen_, [k_ for k_, ok_ in parts_.items() if not ok_] or "all"))
    # the copies show in the twins' own materials: the echo light, cut out as hers are (hair cards, lace)
    slots_, cut_, wrong_ = 0, 0, []
    for twin_ in echo_mod.objects(s.mask, "TWIN"):
        hers_ = bpy.data.objects.get(twin_.get(echo_mod.P_SOURCE))
        for k_, slot_ in enumerate(twin_.material_slots):
            slots_ += 1
            her_ = hers_.material_slots[k_].material if hers_ is not None else None
            image_ = materials._alpha_image(her_)[0]
            key_ = slot_.material.get(materials.ECHO_OF) if slot_.material is not None else None
            cut_ += image_ is not None
            if (slot_.link != "OBJECT" or key_ is None or (image_ is None) != (key_ == "")
                    or (image_ is not None and not key_.startswith(image_.name + "|"))
                    or (her_ is not None and her_.get(materials.ECHO_OF) is not None)):
                wrong_.append((twin_.name, k_))
    check(slots_ > 0 and not wrong_, "multiple exposure: the twins in the echo light, %d of %d slots cut out as hers "
                                     "are, hers untouched (%s)" % (cut_, slots_, wrong_[:4] or "all"))
    check(not draw_panels(bpy.context), "panels draw with the multiple exposure")
    s.echo_enable = False
    check(not echo_mod.objects(s.mask) and bpy.data.node_groups.get(cover_nodes.ECHO_GROUP) is None
          and not materials.echo_materials(),
          "multiple exposure off: the twins, the copies, the group and the materials gone")
    # the dream world: eyelids shut as it comes and as it goes; it shows only between
    s.domain_enable, s.domain_style, s.domain_arrive, s.domain_open, s.domain_hold = True, "DREAM", "BLINK", 0.6, 0.5
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the dream world")
    world_ = domain.world_objects(s.mask)[0]
    lids_ = next((o for o in bpy.data.objects if o.get(domain.P_LIDS) == s.mask), None)
    lid_keys = []
    if lids_ is not None and lids_.animation_data is not None:
        lid_keys = [(k_.co[0], k_.co[1]) for fc in camera_moves._curves(lids_) if "mmdd_lid" in fc.data_path
                    for k_ in fc.keyframe_points]
    shut_ = [f_ for f_, v_ in lid_keys if v_ > 0.99]
    states_ = []
    if len(shut_) == 4:
        into_, out_ = 0.5 * (shut_[0] + shut_[1]), 0.5 * (shut_[2] + shut_[3])
        for f_ in (into_ - 8, into_, 0.5 * (into_ + out_), out_, out_ + 8):
            scene.frame_set(int(round(f_)))
            states_.append((not world_.hide_render, round(lids_["mmdd_lid"], 2)))
    check(lids_ is not None and lids_.parent == camera_moves.carrier(scene, s.mask) and len(shut_) == 4
          and [st_[0] for st_ in states_] == [False, True, True, True, False]
          and states_[1][1] > 0.99 and states_[2][1] < 0.01 and states_[3][1] > 0.99,
          "dream world: the eyelids shut as it comes and as it goes, the world only between (%s)" % states_)
    check(not draw_panels(bpy.context), "panels draw with the dream world")
    s.domain_arrive = "OPEN"
    check(not [o for o in bpy.data.objects if o.get(domain.P_LIDS) == s.mask]
          and (world_.animation_data is None or not camera_moves._curves(world_)),
          "dream world opening out of her instead: the eyelids gone, the world not keyed")
    # the big title: brushed in before the moment, blown away after it; or shrunk into the seal in the corner
    from mmd_disperse import title as title_mod  # noqa: E402
    saved_title = {key_: getattr(s, key_) for key_ in ("title_enable", "title_text", "title_end", "title_upright",
                                                  "title_time")}
    s.title_enable, s.title_text, s.title_end, s.title_upright, s.title_time = True, "HENSHIN", "BLOW", False, 1.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the big title")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    words_ = next(iter(title_mod.objects(s.mask, "WORDS")), None)
    looks_ = []
    for f_ in (moment - 1.2 * fps, moment - 0.65 * fps, moment, moment + (title_mod.HOLD + title_mod.GO) * fps + 2):
        scene.frame_set(int(round(f_)))
        looks_.append((round(words_["mmdd_reveal"], 2), round(words_["mmdd_blow"], 2), words_.hide_render)
                      if words_ else None)
    span_x = tuple(words_["mmdd_span_x"]) if words_ else (0.0, 0.0, 0.0)
    check(words_ is not None and words_.parent == camera_moves.carrier(scene, s.mask) and span_x[1] > span_x[0]
          and looks_[0][2] and not looks_[1][2] and 0.0 < looks_[1][0] < 1.0 and looks_[2][:2] == (1.0, 0.0)
          and (looks_[3][1] == 1.0 or looks_[3][2]),
          "big title: on the camera, brushed in before the moment, whole at it, blown away after (%s)" % looks_)
    s.title_end, s.title_upright = "SEAL", True
    scene.frame_set(int(round(moment)))
    words_ = next(iter(title_mod.objects(s.mask, "WORDS")), None)
    big_size = words_.scale[0] if words_ else 0.0
    scene.frame_set(int(round(moment + (title_mod.HOLD + title_mod.GO) * fps + 2)))
    frame_ = next(iter(title_mod.objects(s.mask, "SEAL")), None)
    check(words_ is not None and "\n" in words_.data.body and frame_ is not None and words_["mmdd_seal"] > 0.99
          and frame_["mmdd_seal"] > 0.99 and words_.scale[0] < 0.5 * big_size,
          "big title set upright, shrunk into the red seal in the corner (%.3f from %.3f)"
          % (words_.scale[0] if words_ else -1.0, big_size))
    check(not draw_panels(bpy.context), "panels draw with the big title")
    s.title_enable = False
    check(not title_mod.objects(s.mask), "big title off: the words and the seal gone")
    for key_, value in saved_title.items():
        setattr(s, key_, value)
    # the sweat: a sheen on every material of the old outfit only, rising to the moment, gone at it
    saved_sweat = {key_: getattr(s, key_) for key_ in ("sweat_enable", "sweat_time", "look_style", "look_length")}
    s.sweat_enable, s.sweat_time = True, 1.5
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the sweat")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    old_mats = {sl.material for ob in base.meshes for sl in ob.material_slots
                if sl.material is not None and sl.material.node_tree is not None}
    new_mats = {sl.material for ob in target.meshes for sl in ob.material_slots
                if sl.material is not None and sl.material.node_tree is not None}
    wet_mats = {mm for mm in bpy.data.materials if mm.get(materials.P_SWEAT)}
    one_ = next(iter(sorted(wet_mats, key=lambda mm: mm.name)), None)
    wetness = []
    for f_ in (moment - 2.0 * fps, moment - 0.2 * fps, moment + 2):
        scene.frame_set(int(round(f_)))
        wetness.append(round(one_.node_tree.nodes[materials.SWEAT + " On"].outputs[0].default_value, 2)
                       if one_ else -1.0)
    sweat_drivers = [d for mm in wet_mats for d in (mm.node_tree.animation_data.drivers
                                                     if mm.node_tree.animation_data else [])]
    check(wet_mats == old_mats and not wet_mats & new_mats and wetness[0] == 0.0 and wetness[1] > 0.5
          and wetness[2] == 0.0 and sweat_drivers and all(d.driver.is_simple_expression for d in sweat_drivers),
          "sweat: every material of the old outfit only, wetter up to the moment, dry after it (%s)" % wetness)
    s.sweat_enable = False
    check(not [mm for mm in bpy.data.materials if mm.get(materials.P_SWEAT)], "sweat off: out of the materials")
    # the plain look: on from Look Time before the swap up to it
    s.look_style, s.look_length = "PLAIN", 1.0
    tree_ = compositor._existing_tree(scene)
    look_ = tree_.nodes.get(compositor.LOOK) if tree_ is not None else None
    swap_ = int(math.ceil(moment - 1e-6))
    expr_ = [d.driver.expression for d in (tree_.animation_data.drivers if tree_ is not None and tree_.animation_data
                                           else []) if compositor.LOOK in d.data_path]
    check(look_ is not None and expr_ == [compositor.look_expression(swap_ - int(round(fps)), swap_)],
          "plain look: from Look Time before the swap up to it (%s)" % expr_)
    for key_, value in saved_sweat.items():
        setattr(s, key_, value)
    if made_camera is not None:
        scene.camera = None
        bpy.data.objects.remove(made_camera)
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.18 checks")
    # --- 1.19: tearing the old outfit off (ripped open, flipped down, yanked off, peeled off in strips)
    import fnmatch  # noqa: E402

    from mmd_disperse import model as mdl, peel  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "peel_enable", "peel_style", "peel_time", "peel_hold", "peel_strips",
        "peel_keep", "peel_lining")}
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end = 20, 80
    s.peel_time, s.peel_hold = 0.5, 0.5
    keep_ = mdl.split_patterns(mdl.DEFAULT_LOCK_PATTERNS) + mdl.split_patterns(s.peel_keep) \
        + (mdl.split_patterns(s.lock_patterns) if s.use_lock else [])

    def twin_shape(twins_, f_):
        """(faces, lowest z, highest z, how far its points are from their middle on average) of the twins at frame
        `f_` (their own space)."""
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        pts_ = np.array([tuple(v.co) for t_ in twins_ for v in t_.evaluated_get(deps_).data.vertices])
        faces_ = sum(len(t_.evaluated_get(deps_).data.polygons) for t_ in twins_)
        if not len(pts_):
            return faces_, 0.0, 0.0, 0.0
        return (faces_, float(pts_[:, 2].min()), float(pts_[:, 2].max()),
                float(np.linalg.norm(pts_ - pts_.mean(axis=0), axis=1).mean()))

    shapes_, wrong_ = {}, []
    for style_ in peel.STYLES[:4]:  # (the balloon and the wax: the 1.22 checks)
        s.peel_enable, s.peel_style = True, style_
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the tearing (%s)" % style_)
        moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
        span_ = s.peel_time * fps
        twins_ = peel.objects(s.mask, "TWIN")
        empties_ = peel.objects(s.mask, "UPPER") + peel.objects(s.mask, "LOWER")
        for t_ in twins_:
            kinds_ = [m_.type for m_ in t_.modifiers]
            if kinds_[-1:] != ["NODES"] or "ARMATURE" not in kinds_ or not t_.add_rest_position_attribute:
                wrong_.append((style_, t_.name, kinds_))
        end_ = (1.5 + s.peel_hold / s.peel_time) if style_ == "FLIP" else 1.15
        shapes_[style_] = (len(twins_), len(empties_), twin_shape(twins_, moment - 2),
                           twin_shape(twins_, moment + 0.04 * span_), twin_shape(twins_, moment + 0.6 * span_),
                           twin_shape(twins_, moment + 0.95 * span_), twin_shape(twins_, moment + end_ * span_ + 2))
    # what tears: every face whose material is none of the kept ones (skin, face, hair ...), and only those
    torn_, bad_ = 0, []
    for ob_ in base.meshes:
        attr_ = ob_.data.attributes.get(cover_nodes.ATTR_TEAR)
        if attr_ is None:
            continue
        marks_ = np.zeros(len(ob_.data.polygons), dtype=bool)
        attr_.data.foreach_get("value", marks_)
        index_ = np.zeros(len(ob_.data.polygons), dtype=np.int32)
        ob_.data.polygons.foreach_get("material_index", index_)
        for k_, slot_ in enumerate(ob_.material_slots):
            name_ = mdl.material_key(slot_.material) if slot_.material is not None else ""
            kept_ = slot_.material is None or any(fnmatch.fnmatchcase(name_, p_) for p_ in keep_)
            on_ = marks_[index_ == k_]
            if len(on_) and (on_.any() if kept_ else not on_.all()):
                bad_.append(("kept " if kept_ else "untorn ") + name_)
        torn_ += int(marks_.sum())
    lined_ = {mm for mm in bpy.data.materials if mm.get(materials.P_LINING)}
    new_mats_ = {sl.material for ob in target.meshes for sl in ob.material_slots if sl.material is not None}
    rip_, flip_, yank_, strips_ = (shapes_[k_] for k_ in peel.STYLES[:4])
    parts_ = {"twins and their bodies": all(v_[0] == len([o for o in base.meshes
                                                          if o.data.attributes.get(cover_nodes.ATTR_TEAR)])
                                            and v_[0] > 0 and v_[1] == 2 * v_[0] for v_ in shapes_.values())
              and not wrong_,
              "nothing before, nothing after": all(v_[2][0] == 0 and v_[6][0] == 0 and v_[3][0] > 0
                                                   for v_ in shapes_.values()),
              "rip: the halves fly apart": rip_[5][3] > 1.2 * rip_[3][3],
              "flip: the top turned down": flip_[5][2] < flip_[3][2] - 0.15 * height,
              "yank: the top yanked up": yank_[5][2] > yank_[3][2] + 0.3 * height,
              "strips: curled down from the top": strips_[5][2] < strips_[3][2] - 0.1 * height,
              "only what is not kept tears": torn_ > 0 and not bad_,
              "the lining in the torn materials only": bool(lined_) and not lined_ & new_mats_}
    check(all(parts_.values()), "tearing off: twins of the old outfit after their armature, nothing before the "
                                "moment or after it; ripped open, flipped down, yanked off, peeled off; only what "
                                "is not kept (%s; %s %s %s)" % ([k_ for k_, ok_ in parts_.items() if not ok_] or "all",
                                                                {k_: (v_[0], v_[1]) + tuple(v_[2:]) for k_, v_ in
                                                                 shapes_.items()} if not all(parts_.values()) else "",
                                                                wrong_, bad_[:4]))
    check(not draw_panels(bpy.context), "panels draw with the tearing")
    s.peel_enable = False
    check(not peel.objects(s.mask) and bpy.data.node_groups.get(cover_nodes.PEEL_GROUP) is None
          and not [mm for mm in bpy.data.materials if mm.get(materials.P_LINING)]
          and not [o for o in base.meshes if o.data.attributes.get(cover_nodes.ATTR_TEAR) is not None],
          "tearing off: the twins, their empties, the group, the lining and the marks gone")
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.19 checks")
    # --- 1.20: sticky threads on the tearing; the fumble (loose parts of the new outfit falling off)
    import fnmatch  # noqa: E402

    from mmd_disperse import fumble, model as mdl, peel  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "peel_enable", "peel_style", "peel_time", "peel_threads", "fumble_enable",
        "fumble_parts", "fumble_delay", "fumble_smoke")}
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end = 20, 80

    def faces_of(objs_, f_):
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        return sum(len(o_.evaluated_get(deps_).data.polygons) for o_ in objs_)

    # the threads: more faces while the torn cloth flies off (the threads), their material; gone when off
    s.peel_enable, s.peel_style, s.peel_time, s.peel_threads = True, "RIP", 0.5, 0.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the tearing, no threads")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    at_ = moment + 0.25 * s.peel_time * fps
    bare_ = faces_of(peel.objects(s.mask, "TWIN"), at_)
    s.peel_threads = 3.0
    strung_ = faces_of(peel.objects(s.mask, "TWIN"), at_)
    thread_ = bpy.data.materials.get(materials.THREAD_MATERIAL)
    check(strung_ > bare_ > 0 and thread_ is not None and thread_.users > 0,
          "sticky threads: more faces on the torn cloth as it flies off (%d -> %d), their material" % (bare_, strung_))
    s.peel_threads = 0.0
    s.peel_enable = False
    check(bpy.data.materials.get(materials.THREAD_MATERIAL) is None and not peel.objects(s.mask),
          "sticky threads off with the tearing: their material gone")
    # the fumble: the new outfit's smallest part (by faces) above her knees comes off half a second after the
    # moment, falls, lands
    sizes_ = {}
    for ob_ in target.meshes:
        index_ = np.zeros(len(ob_.data.polygons), dtype=np.int32)
        ob_.data.polygons.foreach_get("material_index", index_)
        centres_ = np.zeros(len(ob_.data.polygons) * 3, dtype=np.float32)
        ob_.data.polygons.foreach_get("center", centres_)
        zs_ = centres_.reshape(-1, 3)[:, 2]
        knee_ = float(zs_.min()) + 0.35 * float(np.ptp(zs_)) if len(zs_) else 0.0
        counts_ = np.bincount(index_, minlength=len(ob_.material_slots))
        locks_ = mdl.split_patterns(mdl.DEFAULT_LOCK_PATTERNS) + mdl.split_patterns(mdl.DEFAULT_KEEP)
        for k_, slot_ in enumerate(ob_.material_slots):
            key_ = mdl.material_key(slot_.material) if slot_.material is not None else ""
            if (key_ and counts_[k_] > 50 and not any(fnmatch.fnmatchcase(key_, p_) for p_ in locks_)
                    and float(zs_[index_ == k_].mean()) > knee_):
                sizes_[key_] = sizes_.get(key_, 0) + int(counts_[k_])
    part_ = min(sizes_, key=sizes_.get) if sizes_ else ""
    s.fumble_enable, s.fumble_parts, s.fumble_delay, s.fumble_smoke = True, part_.replace("*", "?"), 0.5, True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the fumble (%s)" % part_)
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    off_ = moment + 0.5 * fps
    twins_ = fumble.objects(s.mask, "TWIN")
    hidden_ = [o_ for o_ in target.meshes if o_.modifiers.get(fumble.HIDE) is not None]

    def lowest(f_):
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        zs_ = [v_.co.z for t_ in twins_ for v_ in t_.evaluated_get(deps_).data.vertices]
        return min(zs_) if zs_ else None

    seen_ = {"before": (faces_of(twins_, off_ - 2), faces_of(hidden_, off_ - 2)),
             "after": (faces_of(twins_, off_ + 2), faces_of(hidden_, off_ + 2)),
             "end": faces_of(twins_, off_ + 4.0 * fps)}
    falling_ = (lowest(off_ + 1), lowest(off_ + 0.15 * fps))
    real_arm_ = resolve(target_root).armature
    parts_ = {"objects": len(twins_) >= 1 and len(fumble.objects(s.mask, "STILL")) == 1 and bool(hidden_),
              "nothing before, then it comes off her": seen_["before"][0] == 0 and seen_["after"][0] > 0
              and seen_["after"][1] < seen_["before"][1],
              "falling": None not in falling_ and falling_[1] < falling_[0],
              "gone at the end": seen_["end"] <= 6 * 80 * 20,
              "her armature still hers": real_arm_ is not None and real_arm_.get(fumble.P_FUMBLE) is None}
    check(all(parts_.values()), "fumble: a part of the new outfit comes off after the moment, falls and goes "
                                "(%s; %s %s)" % ([k_ for k_, ok_ in parts_.items() if not ok_] or "all", seen_,
                                                 falling_))
    check(not draw_panels(bpy.context), "panels draw with the fumble")
    s.fumble_enable = False
    check(not fumble.objects(s.mask) and not [o_ for o_ in target.meshes if o_.modifiers.get(fumble.HIDE)]
          and not [o_ for o_ in target.meshes if o_.data.attributes.get(cover_nodes.ATTR_LOOSE) is not None]
          and bpy.data.node_groups.get(cover_nodes.FUMBLE_GROUP) is None,
          "fumble off: the twins, the still armature, the hiding, the marks and the groups gone")
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.20 checks")
    # --- 1.21: the tearing layer by layer; the talismans burning away
    from mmd_disperse import peel, talisman  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "peel_enable", "peel_style", "peel_time", "peel_layers", "peel_layer_gap",
        "talisman_enable", "talisman_count", "talisman_time", "talisman_burn")}
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end = 20, 80

    def faces_of(objs_, f_):
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        return sum(len(o_.evaluated_get(deps_).data.polygons) for o_ in objs_)

    # layer by layer: three layers torn off one after another, the inner two in the colours of earlier ages
    s.peel_enable, s.peel_style, s.peel_time, s.peel_layers, s.peel_layer_gap = True, "YANK", 0.3, 3, 0.4
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the tearing in three layers")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    gap_ = 0.4 * fps
    twins_ = peel.objects(s.mask, "TWIN")
    one_ = [t_ for t_ in twins_ if t_.get(peel.P_LAYER, 0) == 0]
    whole_ = faces_of(one_, moment - 2.0 * gap_ + 1)
    seen_ = (faces_of(twins_, moment - 2.0 * gap_ - 2), faces_of(twins_, moment - 2.0 * gap_ + 1),
             faces_of(twins_, moment - 2), faces_of(twins_, moment + 0.6 * fps))
    ages_ = [(t_.get(peel.P_LAYER, 0), t_.get(materials.LINING_ERA), tuple(t_.get(materials.LINING_ERA_COLOR, ())))
             for t_ in twins_]
    parts_ = {"three layers": sorted({a_[0] for a_ in ages_}) == [0, 1, 2],
              "nothing before, all three, then the inner one, then none": whole_ > 0 and seen_[0] == 0
              and seen_[1] == 3 * whole_ and seen_[2] == whole_ and seen_[3] == 0,
              "ages under the outer one": all((a_[1] == 0.0) == (a_[0] == 0) for a_ in ages_)
              and len({a_[2] for a_ in ages_ if a_[0]}) == 2}
    check(all(parts_.values()), "layer by layer: three layers of the old outfit torn off in turn, the inner ones in "
                                "the colours of earlier ages (%s; %s %s)" % ([k_ for k_, ok_ in parts_.items()
                                                                               if not ok_] or "all", seen_, ages_))
    s.peel_layers = 1
    s.peel_enable = False
    check(not peel.objects(s.mask), "layer by layer off with the tearing: the twins gone")
    # the talismans: from her fingertip onto her before the moment, burning away after it
    s.talisman_enable, s.talisman_count, s.talisman_time, s.talisman_burn = True, 30, 1.5, 0.4
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the talismans")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    twins_ = talisman.objects(s.mask, "TWIN")
    marked_ = [o_ for o_ in base.meshes if o_.data.attributes.get(cover_nodes.ATTR_STICK) is not None]
    seen_ = (faces_of(twins_, moment - 1.5 * fps - 2), faces_of(twins_, moment - 2),
             faces_of(twins_, moment + (0.4 + 1.0) * fps))
    scene.frame_set(int(round(moment - 2)))
    deps_ = bpy.context.evaluated_depsgraph_get()
    pts_ = np.array([tuple(t_.matrix_world @ v_.co) for t_ in twins_ for v_ in t_.evaluated_get(deps_).data.vertices])
    her_ = np.concatenate([rest_points_world(o_) for o_ in base.meshes])
    near_ = bool(len(pts_)) and float(np.abs(pts_[:, 2].mean() - her_[:, 2].mean())) < 0.3 * height
    parts_ = {"objects": len(twins_) >= 1 and len(talisman.objects(s.mask, "HAND")) == 1 and bool(marked_),
              "none before, on her before the moment, gone after": seen_[0] == 0 and seen_[1] >= 10 * 15
              and seen_[2] == 0,
              "on her": near_}
    check(all(parts_.values()), "talismans: from her fingertip onto her before the moment, burnt away after it "
                                "(%s; %s)" % ([k_ for k_, ok_ in parts_.items() if not ok_] or "all", seen_))
    check(not draw_panels(bpy.context), "panels draw with the talismans")
    s.talisman_enable = False
    check(not talisman.objects(s.mask) and bpy.data.node_groups.get(cover_nodes.TALISMAN_GROUP) is None
          and not [o_ for o_ in base.meshes if o_.data.attributes.get(cover_nodes.ATTR_STICK) is not None],
          "talismans off: the twins, the hand, the group and the marks gone")
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.21 checks")
    # --- 1.22: the tearing as a balloon popping and as wax melting
    from mmd_disperse import peel  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "peel_enable", "peel_style", "peel_time")}
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end = 20, 80

    def shape_of(objs_, f_):
        """(faces, lowest z, highest z, mean distance from the middle, mean distance across from it, its materials,
        how glossy at most) of `objs_` at frame `f_` (their own space)."""
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        evs_ = [o_.evaluated_get(deps_).data for o_ in objs_]
        pts_ = np.array([tuple(v_.co) for me_ in evs_ for v_ in me_.vertices]).reshape(-1, 3)
        mats_ = {m_.name for me_ in evs_ for m_ in me_.materials if m_ is not None}
        gloss_ = 0.0
        for me_ in evs_:
            attr_ = me_.attributes.get(materials.LINING_GLOSS)
            if attr_ is not None and len(attr_.data):
                vals_ = np.zeros(len(attr_.data), dtype=np.float32)
                attr_.data.foreach_get("value", vals_)
                gloss_ = max(gloss_, float(vals_.max()))
        faces_ = sum(len(me_.polygons) for me_ in evs_)
        if not len(pts_):
            return faces_, 0.0, 0.0, 0.0, 0.0, mats_, gloss_
        mid_ = pts_.mean(axis=0)
        return (faces_, float(pts_[:, 2].min()), float(pts_[:, 2].max()),
                float(np.linalg.norm(pts_ - mid_, axis=1).mean()),
                float(np.linalg.norm((pts_ - mid_)[:, :2], axis=1).mean()), mats_, gloss_)

    # the balloon: swelling from three quarters of the tearing time before the moment, glossy; popping at the
    # moment into scraps flying out and confetti; nothing before or after
    s.peel_enable, s.peel_style, s.peel_time = True, "INFLATE", 1.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the tearing as a balloon")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    span_ = fps
    twins_ = peel.objects(s.mask, "TWIN")
    start_ = moment - cover_nodes.PEEL_POP * span_
    confetti_ = materials.COVER_MATERIAL + " Confetti"
    # ("full" a twentieth of the time before the moment: two frames before it were too early at 24 fps, the balloon
    # 0.899 glossy)
    seen_ = {"before": shape_of(twins_, start_ - 2), "start": shape_of(twins_, start_ + 1),
             "full": shape_of(twins_, moment - 0.05 * span_), "pop": shape_of(twins_, moment + 0.15 * span_),
             "after": shape_of(twins_, start_ + (cover_nodes.PEEL_POP + 0.85) * span_ + 3)}
    parts_ = {"nothing before, nothing after": seen_["before"][0] == 0 and seen_["after"][0] == 0
              and seen_["start"][0] > 0,
              "swollen (across), glossy": seen_["full"][4] > seen_["start"][4] + 0.02 * height
              and seen_["full"][6] > 0.9,
              "popped: scraps flying out, confetti": seen_["pop"][3] > seen_["full"][3]
              and seen_["pop"][0] > seen_["full"][0] and confetti_ in seen_["pop"][5]
              and confetti_ not in seen_["full"][5]}
    check(all(parts_.values()), "inflate and pop: the old outfit swells up before the moment, glossy, and pops at it "
                                "into scraps and confetti (%s; %s)" % ([k_ for k_, ok_ in parts_.items() if not ok_]
                                                                       or "all", {k_: v_[:5] + (v_[6],) for k_, v_ in
                                                                                  seen_.items()}))
    # the wax: slumping to the floor and spreading after the moment, glossy; gone once the pool has shrunk back
    s.peel_style = "MELT"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the tearing as wax")
    twins_ = peel.objects(s.mask, "TWIN")
    seen_ = {"before": shape_of(twins_, moment - 2), "start": shape_of(twins_, moment + 1),
             "late": shape_of(twins_, moment + 0.8 * span_), "pool": shape_of(twins_, moment + span_),
             "after": shape_of(twins_, moment + 1.4 * span_ + 3)}
    tall_ = seen_["start"][2] - seen_["start"][1]
    parts_ = {"nothing before, nothing after": seen_["before"][0] == 0 and seen_["after"][0] == 0
              and seen_["start"][0] > 0,
              "slumped to the floor": tall_ > 0.0 and seen_["late"][2] - seen_["start"][1] < 0.45 * tall_,
              "spread into a pool, glossy": seen_["pool"][4] > seen_["start"][4] and seen_["pool"][6] > 0.9}
    check(all(parts_.values()), "melt away: the old outfit slumps to the floor after the moment and spreads into a "
                                "glossy pool (%s; %s)" % ([k_ for k_, ok_ in parts_.items() if not ok_] or "all",
                                                          {k_: v_[:5] + (v_[6],) for k_, v_ in seen_.items()}))
    check(not draw_panels(bpy.context), "panels draw with the balloon and the wax")
    s.peel_enable = False
    check(not peel.objects(s.mask) and bpy.data.materials.get(confetti_) is None
          and not [mm for mm in bpy.data.materials if mm.get(materials.P_LINING)],
          "the balloon and the wax off with the tearing: the twins, the confetti and the lining gone")
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.22 checks")
    # --- 1.23: shatter and fuse (the old outfit's chunks and the new one's); optical camouflage
    from mmd_disperse import peel  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "peel_enable", "peel_style", "peel_time", "peel_chunks", "old_surface",
        "surface_width", "holo_enable", "holo_style", "holo_width")}
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end = 20, 80

    def faces_of(objs_, f_):
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        return sum(len(o_.evaluated_get(deps_).data.polygons) for o_ in objs_)

    def heat_of(objs_, deps_):
        hot_ = 0.0
        for o_ in objs_:
            attr_ = o_.evaluated_get(deps_).data.attributes.get(cover_nodes.ATTR_HEAT)
            if attr_ is not None and len(attr_.data):
                vals_ = np.zeros(len(attr_.data), dtype=np.float32)
                attr_.data.foreach_get("value", vals_)
                hot_ = max(hot_, float(vals_.max()))
        return hot_

    def chunks_at(objs_, f_):
        """(faces, mean distance across from their middle, how hot at most) of `objs_` at frame `f_`."""
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        pts_ = np.array([tuple(v_.co) for o_ in objs_ for v_ in o_.evaluated_get(deps_).data.vertices]).reshape(-1, 3)
        faces_ = sum(len(o_.evaluated_get(deps_).data.polygons) for o_ in objs_)
        across_ = float(np.linalg.norm((pts_ - pts_.mean(axis=0))[:, :2], axis=1).mean()) if len(pts_) else 0.0
        return faces_, across_, heat_of(objs_, deps_)

    # shatter and fuse: from three quarters of the tearing time before the moment the old outfit's chunks (its own
    # cloth gone), cracks glowing, drifting out over a core; the new outfit's chunks in their place, slamming back
    # onto her by the moment and cooling; nothing before or after
    s.peel_enable, s.peel_style, s.peel_time, s.peel_chunks = True, "SHATTER", 1.2, 6
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the tearing as shatter and fuse")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    span_ = 1.2 * fps
    start_ = moment - cover_nodes.PEEL_LAND * span_
    twins_ = peel.objects(s.mask, "TWIN")
    olds_ = [t_ for t_ in twins_ if not t_.get(peel.P_INCOMING)]
    news_ = [t_ for t_ in twins_ if t_.get(peel.P_INCOMING)]
    hidden_ = [o_ for o_ in base.meshes if o_.modifiers.get(peel.HIDE) is not None]
    new_cloth_ = {sl.material for o_ in target.meshes if o_.data.attributes.get(cover_nodes.ATTR_TEAR) is not None
                  for sl, on_ in zip(o_.material_slots, peel._torn_slots(o_, peel._patterns(s))) if on_}
    lined_ = {mm for mm in bpy.data.materials if mm.get(materials.P_LINING)}
    seen_ = {"before": (chunks_at(olds_, start_ - 2), chunks_at(news_, start_ - 2)),
             "start": (chunks_at(olds_, start_ + 1), chunks_at(news_, start_ + 1)),
             "out": (chunks_at(olds_, start_ + 0.4 * span_), chunks_at(news_, start_ + 0.4 * span_)),
             "changed": (chunks_at(olds_, start_ + 0.62 * span_), chunks_at(news_, start_ + 0.62 * span_)),
             "landed": (chunks_at(olds_, moment + 1), chunks_at(news_, moment + 1)),
             "cooled": (chunks_at(olds_, start_ + 0.97 * span_), chunks_at(news_, start_ + 0.97 * span_)),
             "after": (chunks_at(olds_, start_ + span_ + 2), chunks_at(news_, start_ + span_ + 2))}
    real_ = (faces_of(hidden_, start_ - 2), faces_of(hidden_, start_ + 1))
    whole_ = seen_["start"][0][0]
    parts_ = {"objects": bool(olds_) and bool(news_) and bool(hidden_) and len(hidden_) == len(olds_)
              and bool(new_cloth_) and new_cloth_ <= lined_
              and bpy.data.materials.get(materials.MOLTEN_MATERIAL) is not None,
              "nothing before, nothing after": all(v_[0] == 0 for k_ in ("before", "after") for v_ in seen_[k_])
              and whole_ > 0 and seen_["start"][1][0] == 0,
              "her old outfit gone from the start": real_[1] < real_[0],
              "cracks glowing, drifting out over the core": seen_["start"][0][2] < seen_["out"][0][2]
              and seen_["out"][0][2] > 0.9 and seen_["out"][0][0] == 2 * whole_
              and seen_["out"][0][1] > seen_["start"][0][1] + 0.015 * height,
              "changed over: the core and the new chunks, out": seen_["changed"][0][0] == whole_
              and seen_["changed"][1][0] > 0,
              "slammed back by the moment, hot, cooling": seen_["landed"][0][0] == 0
              and seen_["landed"][1][1] < seen_["changed"][1][1] and seen_["landed"][1][2] > 0.5
              and seen_["cooled"][1][2] < 0.2}
    check(all(parts_.values()), "shatter and fuse: the old outfit cracks into chunks before the moment, they drift "
                                "out over a glowing core, turn into the new outfit's and slam back onto her by it, "
                                "cooling (%s; %s %s)" % ([k_ for k_, ok_ in parts_.items() if not ok_] or "all",
                                                         seen_, real_))
    check(not draw_panels(bpy.context), "panels draw with shatter and fuse")
    s.peel_enable = False
    check(not peel.objects(s.mask) and not [o_ for o_ in base.meshes if o_.modifiers.get(peel.HIDE)]
          and not [o_ for o_ in target.meshes if o_.data.attributes.get(cover_nodes.ATTR_TEAR) is not None]
          and bpy.data.materials.get(materials.MOLTEN_MATERIAL) is None
          and bpy.data.node_groups.get(cover_nodes.PEEL_HIDE_GROUP) is None
          and not [mm for mm in bpy.data.materials if mm.get(materials.P_LINING)],
          "shatter and fuse off: the twins, the hiding, the marks, the core and the lining gone")
    # optical camouflage: the old outfit's surface ahead of the edge and the new one's veil, both glass EEVEE
    # refracts through (made see-through before 4.2), hexagons sized to her; all put back when off
    olds_ = {sl.material for o_ in base.meshes for sl in o_.material_slots if sl.material is not None}
    news_ = {sl.material for o_ in target.meshes for sl in o_.material_slots if sl.material is not None}
    was_ = {mm.name: (mm.blend_method, getattr(mm, "use_screen_refraction", None),
                      getattr(mm, "use_raytrace_refraction", None)) for mm in olds_ | news_}
    s.old_surface, s.holo_enable, s.holo_style = "CAMO", True, "CAMO"
    s.surface_width, s.holo_width = 0.3 * height, 0.2 * height
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with optical camouflage")
    cloaked_ = [mm for mm in olds_ if mm.get(materials.P_SURFACE) == "CAMO"]
    veiled_ = [mm for mm in news_ if mm.get(materials.P_HOLO) == "CAMO"]

    def refracts(mm):
        if hasattr(mm, "use_raytrace_refraction"):
            return mm.use_raytrace_refraction
        return mm.use_screen_refraction and mm.blend_method != "OPAQUE"

    hexes_ = [mm.node_tree.nodes.get(materials.SURFACE + " Camo Hex Up") for mm in cloaked_]
    parts_ = {"the old outfit cloaked, the new one veiled": bool(cloaked_) and bool(veiled_),
              "refracting": all(refracts(mm) for mm in cloaked_ + veiled_),
              "hexagons sized to her": all(n_ is not None and 0.0 < n_.outputs[0].default_value for n_ in hexes_)}
    check(all(parts_.values()), "optical camouflage: glass ahead of the edge on both outfits, refracting, hexagons "
                                "(%s; %d %d)" % ([k_ for k_, ok_ in parts_.items() if not ok_] or "all",
                                                 len(cloaked_), len(veiled_)))
    check(not draw_panels(bpy.context), "panels draw with optical camouflage")
    s.old_surface, s.holo_enable = "NONE", False
    back_ = {mm.name: (mm.blend_method, getattr(mm, "use_screen_refraction", None),
                       getattr(mm, "use_raytrace_refraction", None)) for mm in olds_ | news_}
    check(back_ == was_ and not [mm for mm in olds_ | news_ if mm.get(materials.P_REFRACT) is not None
                                 or mm.get(materials.P_SURFACE) or mm.get(materials.P_HOLO)],
          "optical camouflage off: the materials as they were (%s)" % [k_ for k_ in was_ if back_.get(k_) != was_[k_]])
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.23 checks")
    # --- 1.24: feathers and flowers growing on her; the morph
    import fnmatch  # noqa: E402

    from mmd_disperse import model as mdl, morph, plumage  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "plume_enable", "plume_style", "plume_count", "plume_time", "morph_enable",
        "morph_style", "morph_time", "morph_parts")}
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end = 20, 80

    def grown_at(objs_, f_):
        """(faces, mean distance of the points from their middle, materials) of `objs_` at frame `f_`."""
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        evs_ = [o_.evaluated_get(deps_).data for o_ in objs_]
        pts_ = np.array([tuple(v_.co) for me_ in evs_ for v_ in me_.vertices]).reshape(-1, 3)
        spread_ = float(np.linalg.norm(pts_ - pts_.mean(axis=0), axis=1).mean()) if len(pts_) else 0.0
        return (sum(len(me_.polygons) for me_ in evs_), spread_,
                {m_.name for me_ in evs_ for m_ in me_.materials if m_ is not None})

    # feathers: none before they start, growing (more and more of them), all of them by the moment, blown off it
    # (out and away) and gone; flowers in their own material
    s.plume_enable, s.plume_style, s.plume_count, s.plume_time = True, "FEATHERS", 600, 1.2
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with feathers")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    lead_ = 1.2 * fps
    twins_ = plumage.objects(s.mask)
    marked_ = [o_ for o_ in base.meshes if o_.data.attributes.get(cover_nodes.ATTR_GROW) is not None]
    seen_ = {"before": grown_at(twins_, moment - lead_ - 2), "half": grown_at(twins_, moment - 0.55 * lead_),
             "full": grown_at(twins_, moment - 2), "blown": grown_at(twins_, moment + 0.5 * plumage.BLOW * fps),
             "after": grown_at(twins_, moment + 1.25 * plumage.BLOW * fps + 2)}
    parts_ = {"objects": bool(twins_) and bool(marked_),
              "none before, growing, all by the moment": seen_["before"][0] == 0
              and 0 < seen_["half"][0] < seen_["full"][0],
              "blown off her and gone": seen_["blown"][1] > seen_["full"][1] and seen_["after"][0] == 0,
              "feathers": materials._cover_name("PLUMAGE") in seen_["full"][2]}
    s.plume_style = "FLOWERS"
    flowers_ = grown_at(plumage.objects(s.mask), moment - 2)
    parts_["flowers"] = flowers_[0] > 0 and materials._cover_name("BLOSSOM") in flowers_[2]
    check(all(parts_.values()), "feathers and flowers: grown out of her old outfit on the way to the moment, blown "
                                "off at it (%s; %s %s)" % ([k_ for k_, ok_ in parts_.items() if not ok_] or "all",
                                                         {k_: v_[:2] for k_, v_ in seen_.items()}, flowers_[:2]))
    check(not draw_panels(bpy.context), "panels draw with feathers and flowers")
    s.plume_enable = False
    check(not plumage.objects(s.mask) and bpy.data.node_groups.get(cover_nodes.PLUMAGE_GROUP) is None
          and not [o_ for o_ in base.meshes if o_.data.attributes.get(cover_nodes.ATTR_GROW) is not None]
          and bpy.data.materials.get(materials._cover_name("PLUMAGE")) is None
          and bpy.data.materials.get(materials._cover_name("BLOSSOM")) is None,
          "feathers and flowers off: the twins, the group, the marks and their materials gone")

    # the morph from the old shape: a modifier before the new outfit's armature; its cloth comes in on the old outfit
    # (moved at the moment), in its own place again once the morph is over
    def new_points(f_, off_=False):
        scene.frame_set(int(round(f_)))
        mods_ = [o_.modifiers.get(morph.NAME) for o_ in target.meshes]
        for m_ in mods_:
            if m_ is not None and off_:
                m_.show_viewport = False
        deps_ = bpy.context.evaluated_depsgraph_get()
        pts_ = np.array([tuple(v_.co) for o_ in target.meshes for v_ in o_.evaluated_get(deps_).data.vertices])
        for m_ in mods_:
            if m_ is not None:
                m_.show_viewport = True
        return pts_.reshape(-1, 3)

    s.morph_enable, s.morph_style, s.morph_time = True, "SHAPE", 0.5
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the morph from the old shape")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    span_ = 0.5 * fps
    morphed_ = [o_ for o_ in target.meshes if o_.modifiers.get(morph.NAME) is not None]
    order_ = [[m_.type if m_.name != morph.NAME else "MORPH" for m_ in o_.modifiers] for o_ in morphed_]
    offsets_ = []
    for o_ in morphed_:
        attr_ = o_.data.attributes.get(cover_nodes.ATTR_MORPH)
        if attr_ is not None:
            vals_ = np.zeros(len(attr_.data) * 3, dtype=np.float32)
            attr_.data.foreach_get("vector", vals_)
            offsets_.append(float(np.abs(vals_).max()))
    moved_ = float(np.linalg.norm(new_points(moment + 1) - new_points(moment + 1, off_=True), axis=1).max())
    settled_ = float(np.linalg.norm(new_points(moment + span_ + 2) - new_points(moment + span_ + 2, off_=True),
                                    axis=1).max())
    parts_ = {"before her armature": bool(morphed_) and all(r_.index("MORPH") < r_.index("ARMATURE")
                                                            for r_ in order_ if "ARMATURE" in r_),
              "where to come from": bool(offsets_) and max(offsets_) > 0.0,
              "moved at the moment, its own after": moved_ > 1e-4 * height and settled_ < 1e-5 * height}
    check(all(parts_.values()), "morph: the new outfit comes in the old outfit's shape at the moment and settles "
                                "into its own (%s; %s %s %.5f %.6f)" % ([k_ for k_, ok_ in parts_.items() if not ok_]
                                                                        or "all", order_, offsets_[:3], moved_,
                                                                        settled_))
    # the skirt drop (a part of the new outfit between her knees and waist standing in for the skirt): gathered up at
    # the moment, dropped again by the end
    lows_ = {}
    for o_ in target.meshes:
        index_ = np.zeros(len(o_.data.polygons), dtype=np.int32)
        o_.data.polygons.foreach_get("material_index", index_)
        centres_ = np.zeros(len(o_.data.polygons) * 3, dtype=np.float32)
        o_.data.polygons.foreach_get("center", centres_)
        zs_ = centres_.reshape(-1, 3)[:, 2]
        if not len(zs_):
            continue
        lo_, top_ = float(zs_.min()), float(zs_.max())
        keep_ = mdl.split_patterns(mdl.DEFAULT_LOCK_PATTERNS) + mdl.split_patterns(mdl.DEFAULT_KEEP)
        for k_, slot_ in enumerate(o_.material_slots):
            key_ = mdl.material_key(slot_.material) if slot_.material is not None else ""
            if not key_ or any(fnmatch.fnmatchcase(key_, p_) for p_ in keep_) or (index_ == k_).sum() < 50:
                continue
            mid_ = (float(zs_[index_ == k_].mean()) - lo_) / max(top_ - lo_, 1e-6)
            if 0.25 < mid_ < 0.5:
                lows_[key_] = lows_.get(key_, 0) + int((index_ == k_).sum())
    part_ = max(lows_, key=lows_.get) if lows_ else ""
    s.morph_style, s.morph_parts = "SKIRT", "".join("?" if c_ in "[]*?" else c_ for c_ in part_)
    skirt_ = [o_ for o_ in target.meshes if o_.data.attributes.get(cover_nodes.ATTR_SKIRT) is not None]

    def skirt_low(f_):
        """The lowest point of the skirt at frame `f_` (its evaluated mesh carries ATTR_SKIRT)."""
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        low_ = None
        for o_ in skirt_:
            me_ = o_.evaluated_get(deps_).data
            attr_ = me_.attributes.get(cover_nodes.ATTR_SKIRT)
            if attr_ is None or not len(me_.vertices):
                continue
            vals_ = np.zeros(len(me_.vertices), dtype=np.float32)
            attr_.data.foreach_get("value", vals_)
            zs_ = np.zeros(len(me_.vertices) * 3, dtype=np.float32)
            me_.vertices.foreach_get("co", zs_)
            zs_ = zs_.reshape(-1, 3)[vals_ > 0.5, 2]
            if len(zs_):
                low_ = float(zs_.min()) if low_ is None else min(low_, float(zs_.min()))
        return low_

    gathered_, dropped_ = skirt_low(moment + 1), skirt_low(moment + span_ + 2)
    if part_:
        check(bool(skirt_) and None not in (gathered_, dropped_) and gathered_ > dropped_ + 0.02 * height,
              "skirt drop: the skirt (%s) gathered up at her waist at the moment, dropped by the end (%s %s)"
              % (part_, gathered_, dropped_))
    else:  # (an outfit with nothing at her hips: no skirt to find, nothing gathered)
        check(gathered_ is None and dropped_ is None, "skirt drop: no skirt in this outfit, nothing gathered")
    check(not draw_panels(bpy.context), "panels draw with the morph")
    s.morph_enable = False
    check(not [o_ for o_ in target.meshes if o_.modifiers.get(morph.NAME) or o_.get(morph.P_MORPH) is not None
               or o_.data.attributes.get(cover_nodes.ATTR_MORPH) is not None
               or o_.data.attributes.get(cover_nodes.ATTR_SKIRT) is not None]
          and bpy.data.node_groups.get(cover_nodes.MORPH_GROUP) is None,
          "morph off: the modifiers, the marks and the group gone")
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.24 checks")
    # --- 1.25: the follow-ups (tidier strips, the build plate, the magic trick's covers, the variant)
    import fnmatch  # noqa: E402

    from mmd_disperse import chain as outfit_chain, model as mdl, peel, printer  # noqa: E402
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "peel_enable", "peel_style", "peel_time", "peel_strips", "noise_amount",
        "print_layers", "print_supports", "print_lasers", "chain_cut", "chain_variant", "chain_variant_after",
        "dim_style", "dim_reverse", "dim_cel", "dim_outline", "dim_film", "dim_lights", "wind_style",
        "wind_strength", "wind_time")}
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end = 20, 80
    made_camera_ = None
    if scene.camera is None:  # (the cuts' card hangs in front of the camera)
        made_camera_ = bpy.data.objects.new("Test Camera 1.25", bpy.data.cameras.new("Test Camera 1.25"))
        scene.collection.objects.link(made_camera_)
        made_camera_.location = (0.0, -3.0 * height, 0.55 * height)
        made_camera_.rotation_euler = (1.5708, 0.0, 0.0)
        scene.camera = made_camera_

    def faces_of(objs_, f_):
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        return sum(len(o_.evaluated_get(deps_).data.polygons) for o_ in objs_)

    def longest_edge(objs_, f_):
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        out_ = 0.0
        for o_ in objs_:
            me_ = o_.evaluated_get(deps_).data
            if not len(me_.edges):
                continue
            co_ = np.zeros(len(me_.vertices) * 3, dtype=np.float32)
            me_.vertices.foreach_get("co", co_)
            co_ = co_.reshape(-1, 3)
            ed_ = np.zeros(len(me_.edges) * 2, dtype=np.int32)
            me_.edges.foreach_get("vertices", ed_)
            ed_ = ed_.reshape(-1, 2)
            out_ = max(out_, float(np.linalg.norm(co_[ed_[:, 0]] - co_[ed_[:, 1]], axis=1).max()))
        return out_

    # tidier strips: the sleeves and the collar burst off apart from the strips (no faces stretched between them)
    s.peel_enable, s.peel_style, s.peel_time, s.peel_strips = True, "STRIPS", 1.0, 12
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the strips")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    twins_ = peel.objects(s.mask, "TWIN")
    still_ = longest_edge(twins_, moment + 1)
    torn_ = max(longest_edge(twins_, moment + f_ * fps) for f_ in (0.2, 0.35, 0.5))
    check(still_ > 0.0 and torn_ < max(3.0 * still_, 0.2 * height),  # (the fins were most of her height long)
          "strips: no face stretched between the bursting sleeves and the strips (longest edge %.3f, %.3f at the "
          "start)" % (torn_, still_))
    # ... and no scrap of the popped balloon torn across (its points kicked apart)
    s.peel_style = "INFLATE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the balloon")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    twins_ = peel.objects(s.mask, "TWIN")
    still_ = longest_edge(twins_, moment - 0.3 * fps)  # (swollen)
    torn_ = max(longest_edge(twins_, moment + f_ * fps) for f_ in (0.1, 0.2, 0.3))
    check(still_ > 0.0 and torn_ < max(3.0 * still_, 0.2 * height),
          "inflate: no scrap torn across as it pops (longest edge %.3f, %.3f before)" % (torn_, still_))
    s.peel_enable = False
    # the build plate: supports standing on it where nothing of her is below, the plate only while she is printed
    s.path, s.entrance, s.exit_style, s.noise_amount = "PRINT", "GROW", "SHRINK", 0.0
    s.print_layers, s.print_supports, s.print_lasers = 30, True, 0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build printed layer by layer")
    rec_ = printer.record(s.mask) or {}
    on_plate_ = sum(1 for e_ in rec_.get("meshes", []) for i_ in range(0, len(e_["bottom"]), 3)
                    if e_["bottom"][i_] < 0)
    plates_ = printer.objects(s.mask, "PLATE")

    def plate_faces(f_):
        scene.frame_set(int(round(f_)))
        deps_ = bpy.context.evaluated_depsgraph_get()
        return sum(len(o_.evaluated_get(deps_).data.polygons) for o_ in plates_)

    first_ = effect._frame_at(s.mask, float(rec_.get("lead", 0.0))) if rec_ else None
    check(on_plate_ > 0 and len(plates_) == 1 and first_ is not None and plate_faces(first_ - 6) == 0
          and plate_faces(first_ + 4) > 0 and plate_faces(s.frame_end + 4.0 * fps) == 0,
          "build plate: %d supports stand on it, there while she is printed only" % on_plate_)
    s.print_supports = False
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and not printer.objects(s.mask, "PLATE"),
          "build plate gone when built without supports")
    s.print_supports = True
    # the variant: a part of the new outfit (its smallest above her knees) goes a while after the big moment, at a cut
    # of the magic trick (a cover of its own)
    s.path, s.entrance, s.exit_style = "SPHERE", "SWAP", "SHRINK"
    sizes_ = {}
    for ob_ in target.meshes:
        index_ = np.zeros(len(ob_.data.polygons), dtype=np.int32)
        ob_.data.polygons.foreach_get("material_index", index_)
        counts_ = np.bincount(index_, minlength=len(ob_.material_slots))
        locks_ = mdl.split_patterns(mdl.DEFAULT_LOCK_PATTERNS) + mdl.split_patterns(mdl.DEFAULT_KEEP)
        for k_, slot_ in enumerate(ob_.material_slots):
            key_ = mdl.material_key(slot_.material) if slot_.material is not None else ""
            if key_ and counts_[k_] > 50 and not any(fnmatch.fnmatchcase(key_, p_) for p_ in locks_):
                sizes_[key_] = sizes_.get(key_, 0) + int(counts_[k_])
    part_ = min(sizes_, key=sizes_.get) if sizes_ else ""
    s.chain_cut, s.chain_variant, s.chain_variant_after = "MAGIC", "".join("?" if c_ in "[]*?" else c_
                                                                           for c_ in part_), 0.5
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with a variant (%s)" % part_)
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    hidden_ = [o_ for o_ in target.meshes if o_.modifiers.get(outfit_chain.VARIANT_HIDE) is not None]
    at_ = moment + 0.5 * fps
    card_ = [o_ for o_ in bpy.data.objects if o_.get(outfit_chain.P_CARD) == s.mask]
    looks_ = [fc_ for c_ in card_ for fc_ in (c_.animation_data.action.fcurves if c_.animation_data
                                               and c_.animation_data.action
                                               and hasattr(c_.animation_data.action, "fcurves") else [])
              if fc_.data_path == '["mmdd_look"]']
    seen_ = (faces_of(hidden_, at_ - 2), faces_of(hidden_, at_ + 2))
    check(bool(part_) and bool(hidden_) and seen_[1] < seen_[0] and len(card_) == 1
          and (looks_ or bpy.app.version >= (5, 0, 0)),
          "variant: %s goes %.1f s after the moment (%s faces), behind a cover of the magic trick"
          % (part_, 0.5, seen_))
    check(not draw_panels(bpy.context), "panels draw with the 1.25 options")
    s.chain_variant = ""
    check(not [o_ for o_ in target.meshes if o_.modifiers.get(outfit_chain.VARIANT_HIDE)
               or o_.data.attributes.get(outfit_chain.ATTR_VARIANT) is not None]
          and not [o_ for o_ in bpy.data.objects if o_.get(outfit_chain.P_CARD) == s.mask],
          "variant off: the hiding, the marks and the card gone")
    # the cel look of the dimension switch: her own look as an anime drawing (two tones, a rim), outlined by a shell
    # turned inside out, the last modifier of each mesh; all of it gone with the look
    from mmd_disperse import cover_nodes, dimension  # noqa: E402
    s.chain_variant = ""
    s.dim_style, s.dim_reverse, s.dim_cel, s.dim_outline, s.dim_film, s.dim_lights =         "FRONT", False, True, 1.0, False, False
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the cel look")
    meshes_ = list(base.meshes) + list(target.meshes)
    mats_ = {m_ for o_ in meshes_ for m_ in dimension._materials(o_)}

    def cel_of(m_):
        n_ = m_.node_tree.nodes.get(materials.REAL + " Cel") if m_.node_tree else None
        return n_.outputs[0].default_value if n_ is not None else None

    lined_ = [o_ for o_ in meshes_ if o_.modifiers.get(dimension.OUTLINE_MOD) is not None
              and o_.modifiers[-1].name == dimension.OUTLINE_MOD]
    scene.frame_set(s.frame_start)
    deps_ = bpy.context.evaluated_depsgraph_get()
    probe_ = max(base.meshes, key=lambda o_: len(o_.data.polygons))
    me_ = probe_.evaluated_get(deps_).data
    shell_ = me_.attributes.get(cover_nodes.ATTR_OUTLINE)
    marked_ = np.zeros(len(me_.vertices), dtype=np.float32)
    if shell_ is not None and shell_.domain == "POINT":
        shell_.data.foreach_get("value", marked_)
    modes_ = {(m_.blend_method, m_.shadow_method) for m_ in mats_} if bpy.app.version < (4, 2, 0) else {
        (m_.surface_render_method, m_.use_transparent_shadow) for m_ in mats_}
    unlined_ = [m_ for m_ in mats_ if materials.cel_unlined(m_, dimension.kind_of(m_))]
    check(mats_ and all(cel_of(m_) == 1.0 for m_ in mats_) and len(lined_) == len(meshes_)
          and 0.3 < float(marked_.mean()) < 0.5 and not {"OPAQUE", "False"} & set(
              str(v_) for mode_ in modes_ for v_ in mode_) and len(unlined_) < len(mats_),
          "cel look: %d materials drawn as cels (%d without an outline), outlines last on %d of %d meshes (%.0f%% of "
          "the points a shell; modes %s)" % (len(mats_), len(unlined_), len(lined_), len(meshes_),
                                             100.0 * float(marked_.mean()), sorted(map(str, modes_))))
    s.dim_outline = 0.0
    check(not [o_ for o_ in meshes_ if o_.modifiers.get(dimension.OUTLINE_MOD) is not None]
          and all(cel_of(m_) == 1.0 for m_ in mats_), "cel look without outlines: no shell")
    s.dim_outline, s.dim_cel = 1.0, False
    check(not [o_ for o_ in meshes_ if o_.modifiers.get(dimension.OUTLINE_MOD) is not None]
          and all(cel_of(m_) == 0.0 for m_ in mats_) and not [m_ for m_ in mats_ if m_.get(materials.P_REAL_SAVED)],
          "cel look off: her own look back, no shell, the blend modes as they were")
    s.dim_cel = True
    check(not draw_panels(bpy.context), "panels draw with the cel look")
    s.dim_style = "NONE"
    check(not [o_ for o_ in meshes_ if o_.modifiers.get(dimension.OUTLINE_MOD) is not None]
          and not [m_ for m_ in bpy.data.materials if m_.get(materials.P_REAL) or m_.get(materials.P_REAL_SAVED)],
          "dimension switch off: the cel look and its outlines gone")
    # the wind at the change: a gust rising to the big moment and dying away (a field of ours: wind, or a vortex)
    from mmd_disperse import gust  # noqa: E402
    s.wind_style, s.wind_strength, s.wind_time = "FRONT", 1.0, 1.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the wind")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    fields_ = gust.objects(s.mask)

    def blowing(f_):
        scene.frame_set(int(round(f_)))
        return [round(o_.field.strength, 3) for o_ in fields_ if o_.field is not None]

    gusts_ = [blowing(moment - 1.0 * fps), blowing(moment), blowing(moment + 1.5 * fps)]
    front_ = (fields_[0].rotation_euler.to_matrix() @ Vector((0.0, 0.0, 1.0))) if fields_ else None
    check(len(fields_) == 1 and fields_[0].field.type == "WIND" and gusts_[0] == [0.0] and gusts_[1][0] > 1.0
          and gusts_[2] == [0.0] and front_ is not None and front_.z > 0.05,
          "wind from the front: one field, still before, %s at the moment, gone after (blowing %s; %d bodies to blow)"
          % (gusts_[1], tuple(round(v_, 2) for v_ in front_) if front_ is not None else None, gust.bodies(scene)))
    s.wind_style = "WHIRL"
    check(len(gust.objects(s.mask)) == 1 and gust.objects(s.mask)[0].field.type == "VORTEX",
          "whirlwind: a vortex round her")
    s.wind_style = "UP"
    up_ = gust.objects(s.mask)[0].rotation_euler.to_matrix() @ Vector((0.0, 0.0, 1.0))
    check(gust.objects(s.mask)[0].field.type == "WIND" and up_.z > 0.99, "updraft: the wind blows upwards")
    check(not draw_panels(bpy.context), "panels draw with the wind")
    s.wind_style = "NONE"
    check(not gust.objects(s.mask), "wind off: the field gone")
    if made_camera_ is not None:
        scene.camera = None
        bpy.data.objects.remove(made_camera_)
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.25 checks")

    # --- 1.26: the rainbow afterimages; turn to gem (the surface, the gems, the crown)
    from mmd_disperse import afterimage, crown  # noqa: E402  (particles: imported at the top)
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "exit_timing", "easing", "frame_start", "frame_end", "edge_glow",
        "beat_sync", "trigger", "finale", "time_warp", "particles", "particle_count", "old_surface", "surface_color",
        "after_enable", "after_style", "after_count", "after_gap", "after_lead", "after_tail", "after_drift",
        "after_glow", "crown_enable", "crown_time")}
    fps = scene.render.fps / scene.render.fps_base
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.entrance, s.exit_style, s.easing, s.edge_glow = "SPHERE", "SWAP", "SHRINK", "LINEAR", False
    s.frame_start, s.frame_end = 20, 80
    made_camera_ = None
    if scene.camera is None:  # (the afterimages drift away from the camera)
        made_camera_ = bpy.data.objects.new("Test Camera 1.26", bpy.data.cameras.new("Test Camera 1.26"))
        scene.collection.objects.link(made_camera_)
        made_camera_.location = (0.0, -3.0 * height, 0.55 * height)
        made_camera_.rotation_euler = (1.5708, 0.0, 0.0)
        scene.camera = made_camera_
    s.after_enable, s.after_style, s.after_count, s.after_gap = True, "RAINBOW", 6, 2
    s.after_lead, s.after_tail, s.after_drift = 0.8, 0.5, 0.0
    # (her left arm raised, so the new outfit, following the old armature, is not in its rest pose either)
    lifted_ = base.armature.pose.bones.get("腕.L") or base.armature.pose.bones.get("左腕")
    lift_rest_ = lifted_.matrix_basis.copy() if lifted_ is not None else None
    if lifted_ is not None:
        lifted_.matrix_basis = Matrix.Rotation(math.radians(60.0), 4, "X")
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the rainbow afterimages")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    twins_ = afterimage.objects(s.mask, "TWIN")
    records_ = afterimage.objects(s.mask, "RECORDING")
    old_twins_ = [o_ for o_ in twins_ if o_.get(afterimage.P_SOURCE) in {m_.name for m_ in base.meshes}]
    new_twins_ = [o_ for o_ in twins_ if o_.get(afterimage.P_SOURCE) in {m_.name for m_ in target.meshes}]
    first_ = int(round(moment - s.after_lead * fps))
    snaps_ = [first_ + 2 * k_ for k_ in range(int((moment + s.after_tail * fps - first_) // 2) + 1)]
    old_snaps_ = [f_ for f_ in snaps_ if f_ < moment]
    sizes_ok_ = all(len(r_.data.vertices) == len(bpy.data.objects[r_[afterimage.P_SOURCE]].data.vertices) * (
        len(old_snaps_) if r_[afterimage.P_SOURCE] in {m_.name for m_ in base.meshes}
        else len(snaps_) - len(old_snaps_)) for r_ in records_)
    check(old_twins_ and new_twins_ and len(records_) == len(twins_) and sizes_ok_
          and all(all(sl_.link == "OBJECT" and sl_.material is not None
                      and sl_.material.get(materials.AFTER_OF) is not None for sl_ in o_.material_slots)
                  for o_ in twins_),
          "afterimages: a twin and a recording for each mesh of both outfits (%d, %d; %d + %d snapshots), in the "
          "afterimages' own materials" % (len(old_twins_), len(new_twins_), len(old_snaps_),
                                         len(snaps_) - len(old_snaps_)))

    def showing(objs_, f_):
        """How many copies of its mesh each of `objs_` shows at frame `f_`."""
        scene.frame_set(int(round(f_)))
        return [round(evaluated_counts(o_) / max(len(o_.data.vertices), 1), 2) for o_ in objs_]

    big_old_ = max(old_twins_, key=lambda o_: len(o_.data.vertices))
    big_new_ = max(new_twins_, key=lambda o_: len(o_.data.vertices))
    counts_ = {"before": showing([big_old_, big_new_], first_ - 4), "old": showing([big_old_, big_new_], moment - 4),
               "new": showing([big_old_, big_new_], moment + 6), "later": showing([big_old_, big_new_],
                                                                                  moment + 2 * 6 + 3)}
    check(counts_["before"] == [0.0, 0.0] and counts_["old"][0] == 6.0 and counts_["old"][1] == 0.0
          and 0.0 < counts_["new"][0] < 6.0 and counts_["new"][1] >= 3.0 and counts_["later"][0] == 0.0,
          "afterimages: none before the trail, six of the old outfit before the moment, the new outfit's after it "
          "while the old ones go (%s)" % counts_)
    # each copy is a snapshot: the newest one at a frame is the recording of the last snapshot taken by then
    f_ = int(round(moment - 4))
    scene.frame_set(f_)
    copy_ = evaluated_values(big_old_, "mmdd_copy")
    hue_ = evaluated_values(big_old_, "mmdd_after_hue")
    fade_ = evaluated_values(big_old_, "mmdd_after_fade")
    pts_ = evaluated_positions(big_old_)
    rec_ = next(r_ for r_ in records_ if r_[afterimage.P_SOURCE] == big_old_[afterimage.P_SOURCE])
    n_ = len(big_old_.data.vertices)
    rec_co_ = np.zeros(len(rec_.data.vertices) * 3, dtype=np.float32)
    rec_.data.vertices.foreach_get("co", rec_co_)
    rec_co_ = rec_co_.reshape(-1, 3)
    taken_ = (f_ - first_) // 2  # the newest snapshot taken by now
    mod_ = next(m_ for m_ in big_old_.modifiers if m_.type == "NODES")
    push_ = np.array(mod_[input_identifiers(mod_.node_group)["Push"]][:], dtype=np.float32)
    newest_ = pts_[copy_ == 0] if copy_ is not None else np.zeros((0, 3))
    exact_ = (len(newest_) == n_ and float(np.abs(newest_ - push_ - rec_co_[taken_ * n_:(taken_ + 1) * n_]).max())
              < 1e-3 * height and 0.03 * height < float(np.linalg.norm(push_)) < 0.05 * height)
    # ... and the recording is where she was then (only the skinning: the effect's modifiers off)
    scene.frame_set(old_snaps_[taken_])
    her_ = skinned(bpy.data.objects[big_old_[afterimage.P_SOURCE]]) @ np.array(
        bpy.data.objects[big_old_[afterimage.P_SOURCE]].matrix_world)[:3, :3].T + np.array(
        bpy.data.objects[big_old_[afterimage.P_SOURCE]].matrix_world)[:3, 3]
    where_ = float(np.median(np.linalg.norm(her_ - rec_co_[taken_ * n_:(taken_ + 1) * n_], axis=1))) \
        if len(her_) == n_ else -1.0
    olds_ = sorted({int(c_) for c_ in copy_}) if copy_ is not None else []
    by_copy_ = [(float(hue_[copy_ == c_].mean()), float(fade_[copy_ == c_].mean())) for c_ in olds_] \
        if hue_ is not None and fade_ is not None else []
    check(exact_ and 0.0 <= where_ < 0.01 * height and len(by_copy_) == 6
          and len({round(h_, 3) for h_, _f in by_copy_}) == 6
          and all(a_[1] >= b_[1] - 1e-4 for a_, b_ in zip(by_copy_[2:], by_copy_[3:])),
          "afterimages: each copy is its snapshot (the newest exactly the recording pushed back %s), recorded where "
          "she was (median %.4f off), each its own hue, the older the fainter (%s)"
          % (exact_, where_, [(round(h_, 3), round(fd_, 2)) for h_, fd_ in by_copy_]))
    # the new outfit's are where it was too (it follows the old armature: that is kept while the dance is played)
    rec_new_ = next(r_ for r_ in records_ if r_[afterimage.P_SOURCE] == big_new_[afterimage.P_SOURCE])
    src_new_ = bpy.data.objects[big_new_[afterimage.P_SOURCE]]
    n_new_ = len(src_new_.data.vertices)
    new_co_ = np.zeros(len(rec_new_.data.vertices) * 3, dtype=np.float32)
    rec_new_.data.vertices.foreach_get("co", new_co_)
    scene.frame_set(snaps_[len(old_snaps_)])
    mw_new_ = np.array(src_new_.matrix_world)
    her_new_ = skinned(src_new_) @ mw_new_[:3, :3].T + mw_new_[:3, 3]
    group_ = src_new_.vertex_groups.get(lifted_.name) if lifted_ is not None else None
    arm_ = np.array([v_.index for v_ in src_new_.data.vertices
                     if group_ is not None and any(g_.group == group_.index and g_.weight > 0.5 for g_ in v_.groups)],
                    dtype=np.int64)
    off_ = np.linalg.norm(her_new_ - new_co_.reshape(-1, 3)[:n_new_], axis=1) if len(her_new_) == n_new_ else None
    where_new_ = (float(off_[arm_].max()) if len(arm_) else float(np.median(off_))) if off_ is not None else -1.0
    check(0.0 <= where_new_ < 0.01 * height,
          "afterimages: the new outfit's first snapshot is where it was then (%s %.4f off; her left arm raised: %s)"
          % ("its raised arm at most" if len(arm_) else "median", where_new_, lifted_ is not None))
    # (a new outfit with bones of its own copies the old armature's pose through constraints: those must stay on while
    # the dance is recorded; the rigid bodies' pull on the bones goes off)
    pb_ = target.armature.pose.bones[0]
    follow_ = pb_.constraints.new("COPY_TRANSFORMS")
    follow_.target = base.armature
    pull_ = pb_.constraints.new("DAMPED_TRACK")
    puller_ = bpy.data.objects.new("Test Rigid Body 1.26", None)
    scene.collection.objects.link(puller_)
    pull_.target = puller_
    held_ = afterimage._physics(scene, target.armature)
    check(follow_ not in held_ and pull_ in held_,
          "afterimages: while recording, the bones following the old armature keep following, the rigid bodies' pull "
          "is off")
    pb_.constraints.remove(follow_)
    pb_.constraints.remove(pull_)
    bpy.data.objects.remove(puller_)
    # drifting: an older copy has drifted further, Drift heights a second
    s.after_drift = 1.0
    scene.frame_set(f_)
    copy_ = evaluated_values(big_old_, "mmdd_copy")
    pts_ = evaluated_positions(big_old_)
    drifted_ = []
    for c_ in (0, 3):
        snap_ = taken_ - c_
        got_ = pts_[copy_ == c_] if copy_ is not None else np.zeros((0, 3))
        drifted_.append(float(np.linalg.norm((got_ - push_ - rec_co_[snap_ * n_:(snap_ + 1) * n_]).mean(axis=0)))
                        if len(got_) == n_ else -1.0)
    ages_ = [f_ - (first_ + 2 * (taken_ - c_)) for c_ in (0, 3)]
    pace_ = 1.0 * height / fps
    check(all(d_ >= 0.0 for d_ in drifted_) and abs(drifted_[0] - ages_[0] * pace_) < 0.02 * height
          and abs(drifted_[1] - ages_[1] * pace_) < 0.02 * height,
          "afterimages drift %s for ages %s (Drift 1: %.4f a frame)" % ([round(d_, 3) for d_ in drifted_], ages_,
                                                                        pace_))
    s.after_style = "MONO"
    mono_ = [m_.node_tree.nodes[materials.AFTER_MONO].outputs[0].default_value for m_ in materials.after_materials()]
    check(mono_ and all(v_ == 1.0 for v_ in mono_), "afterimages in the glow colour: every material in the one colour")
    check(not draw_panels(bpy.context), "panels draw with the afterimages")
    s.after_enable = False
    check(not afterimage.objects(s.mask) and not materials.after_materials(), "afterimages off: twins, recordings and "
                                                                             "materials gone")
    if lifted_ is not None:
        lifted_.matrix_basis = lift_rest_

    # turn to gem: the surface, the gems flying off, the crown over her head
    s.old_surface, s.surface_color, s.exit_style, s.exit_timing = "GEM", (0.5, 0.82, 1.0), "FRAGMENTS", "AT_ONCE"
    s.particles, s.particle_count, s.crown_enable, s.crown_time = "GEM", 300, True, 1.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build turning to gem")
    moment = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
    gem_mats_ = {sl_.material for m_ in base.meshes for sl_ in m_.material_slots if sl_.material is not None}
    gemmed_ = [m_ for m_ in gem_mats_ if m_.get(materials.P_SURFACE) == "GEM"
               and m_.node_tree.nodes.get(materials.SURFACE + " Gem Facets") is not None]
    asset_ = bpy.data.objects.get(particles.GEM)
    check(gemmed_ and asset_ is not None and asset_.data.materials[0].name == materials.GEM_MATERIAL
          and all(not p_.use_smooth for p_ in asset_.data.polygons),
          "turn to gem: the old outfit's materials turn to cut gem (%d), the gems are flat-faceted in their own "
          "material" % len(gemmed_))
    released_ = 0
    for f_ in (3, 8, 15):
        scene.frame_set(int(moment) + f_)
        released_ = max([released_] + [instance_count(m_) for m_ in base.meshes])
    check(released_ > 0, "gems fly off her at the moment (%d)" % released_)
    crowns_ = crown.objects(s.mask)
    head_ = crown._head(base.armature)

    def crowned(f_):
        scene.frame_set(int(round(f_)))
        ob_ = crowns_[0].evaluated_get(bpy.context.evaluated_depsgraph_get())
        return ob_.matrix_world.to_scale().length / math.sqrt(3.0), ob_.matrix_world.translation.copy(), \
            float(ob_.get("mmdd_crown_flash", 0.0)), float(ob_.get("mmdd_crown_fade", 1.0))

    if crowns_ and head_ is not None:
        early_, at_, held_, gone_ = (crowned(moment - 2.0 * fps), crowned(moment), crowned(moment + 0.5 * fps),
                                     crowned(moment + (1.0 + crown.BURST) * fps + 2))
        scene.frame_set(int(round(moment)))
        tip_ = base.armature.matrix_world @ base.armature.pose.bones[head_].tail
        check(early_[0] < 1e-4 and abs(at_[0] - crown.SIZE * height) < 0.05 * height and held_[0] > 0.5 * at_[0]
              and gone_[0] < 1e-4 and at_[2] > 0.5 and held_[3] == 1.0 and at_[1].z > tip_.z
              and math.hypot(at_[1].x - tip_.x, at_[1].y - tip_.y) < 0.05 * height
              and crowns_[0].data.materials[0].name == materials._cover_name("CROWN"),
              "gem crown: none before, %.3f across at the moment (flash %.2f) over her head (%.3f over its tip), "
              "still there after, gone after Crown Time" % (at_[0], at_[2], at_[1].z - tip_.z))
    else:
        check(False, "gem crown made (%d) over her head bone (%s)" % (len(crowns_), head_))
    check(not draw_panels(bpy.context), "panels draw turning to gem")
    s.crown_enable = False
    s.old_surface = "NONE"
    check(not crown.objects(s.mask) and not any(m_.get(materials.P_SURFACE) for m_ in gem_mats_),
          "gem off: the crown and the surface gone")
    for key_, preset_ in (("SANDEVISTAN", "after_enable"), ("TERASTAL", "crown_enable")):
        presets.apply(s, key_)
        s.frame_start, s.frame_end = 20, 80
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and getattr(s, preset_),
              "preset %s builds" % key_)
    if made_camera_ is not None:
        scene.camera = None
        bpy.data.objects.remove(made_camera_)
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.26 checks")

    # --- 1.27: the symbiote, more alive: coiling tendrils and feelers, pumping and flicking tendrils, drips off the
    # snapping strands, throbbing veins and goo, the oily sheen, and the symbiote's eyes on the goo coat
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "venom_enable", "venom_tendrils", "venom_strands", "venom_webs", "venom_coil",
        "venom_feelers", "venom_pulse", "venom_sheen", "venom_drips", "venom_eyes", "venom_metallic", "old_surface",
        "layer_enable", "layer_style", "layer_width", "layer_stay", "venom_teeth", "venom_split",
        "venom_split_after", "venom_split_hold", "use_lock", "lock_patterns", "last_preset")}
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "ORIGIN", "GROW", "SHRINK", "LINEAR"
    s.layer_width = 0.3 * height  # (the goo coat lingers, as the symbiote presets have it)
    s.edge_glow, s.frame_start, s.frame_end = False, 20, 80
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style, s.venom_metallic = True, "VEINS", True, "GOO", 0.0
    s.venom_tendrils, s.venom_strands, s.venom_webs = 160, 60, True
    s.venom_coil, s.venom_feelers, s.venom_pulse, s.venom_sheen, s.venom_drips = 0.0, False, 0.0, 0.0, False
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the symbiote (straight tendrils, no feelers)")
    old_mesh = base.meshes[0]
    sk_plain_ = venom.skeleton(old_mesh)

    def progress(sk_):
        """Per tendril of the skeleton: field distance gained from its root to its furthest point over its length
        (a coiling tendril gains less), the median of them; and how many points are thin (the feelers)."""
        values_ = venom.field_values(old_mesh, s.mask.matrix_world.translation, True)
        me_ = sk_.data
        n_ = len(me_.vertices)

        def col(name_, dtype=np.float32, size=1, prop="value"):
            arr_ = np.zeros(n_ * size, dtype=dtype)
            me_.attributes[name_].data.foreach_get(prop, arr_)
            return arr_.reshape(n_, size) if size > 1 else arr_

        kind_, s_, root_ = col("mmdd_kind"), col("mmdd_s"), col("mmdd_root", np.int32)
        thick_ = col("mmdd_thick") if me_.attributes.get("mmdd_thick") is not None else np.ones(n_, np.float32)
        idx_ = np.stack([col(nm_, np.int32) for nm_ in VENOM_ENDS[0][:3]], 1)
        f_ = (values_[idx_] * col(VENOM_ENDS[0][3], size=3, prop="vector")).sum(axis=1)
        gains_ = []
        for r_ in np.unique(root_[(kind_ < 0.5) & (thick_ > 0.99)]):
            mine_ = (root_ == r_) & (kind_ < 0.5) & (thick_ > 0.99)
            if s_[mine_].max() > 1e-6:
                gains_.append((f_[mine_].max() - f_[r_]) / s_[mine_].max())
        return float(np.median(gains_)) if gains_ else 0.0, int((thick_ < 0.99).sum())

    plain_gain_, plain_thin_ = progress(sk_plain_)
    s.venom_coil, s.venom_feelers = 1.0, True
    sk_coil_ = venom.skeleton(old_mesh)
    coil_gain_, coil_thin_ = progress(sk_coil_)
    check(sk_coil_ is not None and sk_coil_ != sk_plain_ and plain_thin_ == 0 and coil_thin_ > 50
          and coil_gain_ < plain_gain_ - 0.08,
          "coiling tendrils and feelers: traced again; coiling ones gain less ground along the field (%.2f -> %.2f of "
          "their length), %d thin feeler points" % (plain_gain_, coil_gain_, coil_thin_))
    s.venom_coil = 0.35
    # the pulse: the tubes change shape (bulges pumped along, the tips flicking), drips off the snapping strands
    frame_ = int(round(s.frame_start + 0.45 * (s.frame_end - s.frame_start)))
    scene.frame_set(frame_)
    still_ = goo_points(old_mesh)
    s.venom_pulse = 1.0
    scene.frame_set(frame_)
    pumped_ = goo_points(old_mesh)
    moved_ = float(np.abs(pumped_ - still_).max()) if still_.shape == pumped_.shape and len(still_) else -1.0
    check(len(still_) > 0 and moved_ > 0.1 * s.venom_thickness,
          "goo pulse: the tendrils' tubes change shape (%d goo points, moved up to %.4f)" % (len(still_), moved_))
    found_ = None
    for f_ in range(s.frame_start + 4, s.frame_end + 60, 4):
        s.venom_drips = True
        scene.frame_set(f_)
        with_ = len(goo_points(old_mesh))
        s.venom_drips = False
        scene.frame_set(f_)
        if with_ > len(goo_points(old_mesh)):
            found_ = (f_, with_ - len(goo_points(old_mesh)))
            break
    check(found_ is not None, "goo drips: drops fall off the snapping strands (%s)" % (found_,))
    s.venom_drips = True
    # the goo's look: its sheen and pulse pushed to the tendrils' material, the goo coat and the veins' goo; the
    # clocks of the creeping smears and the throbbing veins are simple drivers
    s.venom_sheen, s.venom_pulse = 0.6, 1.0
    goo_mat_ = bpy.data.materials.get(materials.GOO_MATERIAL)
    nodes_ = goo_mat_.node_tree.nodes if goo_mat_ is not None else {}
    drivers_ = list(goo_mat_.node_tree.animation_data.drivers) if goo_mat_ is not None and \
        goo_mat_.node_tree.animation_data else []
    coat_ = next((sl_.material for m_ in target.meshes for sl_ in m_.material_slots
                  if sl_.material is not None and sl_.material.get(materials.P_LAYER)), None)
    veined_ = next((sl_.material for m_ in base.meshes for sl_ in m_.material_slots
                    if sl_.material is not None and sl_.material.get(materials.P_SURFACE) == "VEINS"), None)
    coat_nodes_ = coat_.node_tree.nodes if coat_ is not None else {}
    vein_nodes_ = veined_.node_tree.nodes if veined_ is not None else {}
    look_ = {
        "sheen": nodes_.get("MMDD Goo Sheen") is not None
        and abs(nodes_["MMDD Goo Sheen"].outputs[0].default_value - 0.6) < 1e-6,
        "pulse": nodes_.get("MMDD Goo Pulse") is not None
        and abs(nodes_["MMDD Goo Pulse"].outputs[0].default_value - 1.0) < 1e-6,
        "ridges": nodes_.get("MMDD Goo Ridges") is not None, "coords": nodes_.get("Goo Coordinates") is not None,
        "clock": len(drivers_) == 1 and drivers_[0].driver.is_simple_expression,
        "coat": coat_nodes_.get(materials.LAYER + " Goo Sheen") is not None
        and abs(coat_nodes_[materials.LAYER + " Goo Sheen"].outputs[0].default_value - 0.6) < 1e-6,
        "veins": vein_nodes_.get(materials.SURFACE + " Veins Time") is not None
        and vein_nodes_.get(materials.SURFACE + " Cells Throb") is not None
        and vein_nodes_.get(materials.SURFACE + " Goo Ridges") is not None}
    check(all(look_.values()),
          "the goo's look: sheen and pulse on the tendrils, the goo coat and the veins' goo; the veins throb; one "
          "simple driver clocks the tendril material (%s)" % [k_ for k_, v_ in look_.items() if not v_])
    # the symbiote's eyes on the goo coat: by her eye bones, in the mesh's space; off, nothing
    s.venom_eyes = True
    eyes_ = effect._symbiote_eyes(target.meshes[0], s)
    coats_ = [sl_.material for m_ in target.meshes for sl_ in m_.material_slots
              if sl_.material is not None and sl_.material.get(materials.P_LAYER)
              and sl_.material.node_tree.nodes.get(materials.LAYER + " Eye Strength") is not None]
    def eye_clock(m_):
        """(open, shut) frames of a goo coat's eye driver, None without one."""
        ad_ = m_.node_tree.animation_data
        path_ = m_.node_tree.nodes[materials.LAYER + " Eye Strength"].outputs[0].path_from_id("default_value")
        d_ = next((d for d in (ad_.drivers if ad_ else []) if d.data_path == path_), None)
        if d_ is None or not d_.driver.is_simple_expression:
            return None
        nums_ = [float(v) for v in re.findall(r"-?\d+\.\d+", d_.driver.expression)]
        return (nums_[0], nums_[3]) if len(nums_) == 4 else None

    import re  # noqa: E402
    clocks_ = [eye_clock(m_) for m_ in coats_]
    strengths_ = [1.0 if c_ is not None and s.frame_start < c_[0] < c_[1] < s.frame_end + 100 else 0.0
                  for c_ in clocks_]
    bones_ = (target.armature or base.armature).data.bones
    eye_bone_ = next((bones_[n_] for n_ in motion.EYES[0] if n_ in bones_), None)
    if eyes_ is not None and coats_:
        got_ = coats_[0].node_tree.nodes[materials.LAYER + " Eye L"].inputs
        left_ = Vector((got_[0].default_value, got_[1].default_value, got_[2].default_value))
        size_ = coats_[0].node_tree.nodes[materials.LAYER + " Eye Size"].outputs[0].default_value
        check(all(v_ == 1.0 for v_ in strengths_) and (left_ - Vector(eyes_[0])).length < 1e-5
              and abs(size_ - eyes_[3]) < 1e-6 and 0.015 * height < size_ < 0.12 * height
              and eye_bone_ is not None and (left_ - target.meshes[0].matrix_world.inverted()
                                             @ (target.armature or base.armature).matrix_world
                                             @ eye_bone_.head_local).length < 0.4 * size_,
              "symbiote eyes: on every goo coat (%d), opening at frame %s and shutting at %s, by her eye bones (%.3f "
              "apart, the left one %.3f from its bone)"
              % (len(coats_), clocks_[0][0] if clocks_ and clocks_[0] else None,
                 clocks_[0][1] if clocks_ and clocks_[0] else None, size_,
                 (left_ - target.meshes[0].matrix_world.inverted()
                                      @ (target.armature or base.armature).matrix_world @ eye_bone_.head_local).length
                 if eye_bone_ is not None else -1.0))
    else:
        check(False, "symbiote eyes found by her eye bones (%s, %d coats)" % (eyes_ is not None, len(coats_)))
    # the grin and the mask splitting open: their own clocks on the coats (the split opens after Splits After and
    # closes after Stays Open while the coat stays; here the coat leaves, so it opens before the coat does and stays)

    def face_clock(m_, name_):
        ad_ = m_.node_tree.animation_data
        path_ = m_.node_tree.nodes[materials.LAYER + name_].outputs[0].path_from_id("default_value")
        d_ = next((d for d in (ad_.drivers if ad_ else []) if d.data_path == path_), None)
        return [float(v) for v in re.findall(r"-?\d+\.\d+", d_.driver.expression)] if d_ is not None else None

    s.venom_teeth, s.venom_split, s.venom_split_after, s.venom_split_hold = True, True, 0.3, 0.2
    teeth_ = face_clock(coats_[0], " Teeth Strength")
    split_ = face_clock(coats_[0], " Split Open")
    eyes_c_ = eye_clock(coats_[0])
    check(teeth_ is not None and len(teeth_) == 4 and eyes_c_ is not None and teeth_[0] > eyes_c_[0]
          and split_ is not None and len(split_) in (2, 4) and eyes_c_[0] < split_[0] < eyes_c_[1]
          and coats_[0].node_tree.nodes.get(materials.LAYER + " Eye White") is not None,
          "the grin opens after the eyes (%.1f > %.1f), the mask splits at %.1f, before the coat leaves (%.1f)"
          % (teeth_[0] if teeth_ else -1.0, eyes_c_[0] if eyes_c_ else -1.0, split_[0] if split_ else -1.0,
             eyes_c_[1] if eyes_c_ else -1.0))
    s.venom_split, s.venom_teeth = False, False
    check(face_clock(coats_[0], " Split Open") is None and face_clock(coats_[0], " Teeth Strength") is None,
          "grin and split off: their clocks gone")
    # the goo coat staying on: the coats' Stay is 1, the eyes never shut, and well after the coat would have left the
    # new outfit still shows the goo (the layer attribute is 0 there, the Stay keeps it)
    s.layer_stay = True
    stays_ = [m_.node_tree.nodes[materials.LAYER + " Stay"].outputs[0].default_value for m_ in coats_]
    late_ = eye_clock(coats_[0])
    check(stays_ and all(v_ == 1.0 for v_ in stays_) and late_ is not None and late_[1] > late_[0] + 1e5,
          "undersuit stays: every coat keeps the goo, the eyes stay open (shut at %.0f)" % (late_[1] if late_ else -1))
    s.layer_stay = False
    check(all(m_.node_tree.nodes[materials.LAYER + " Stay"].outputs[0].default_value == 0.0 for m_ in coats_),
          "undersuit stays off")
    s.venom_eyes = False
    check(all(m_.node_tree.nodes[materials.LAYER + " Eye Strength"].outputs[0].default_value == 0.0
              and eye_clock(m_) is None for m_ in coats_), "symbiote eyes off: gone from the goo coats, no driver")
    check(not draw_panels(bpy.context), "panels draw with the symbiote's new options")
    for key_ in ("VENOM", "LIQUID_METAL", "VENOM_HANDS", "VENOM_WHIP", "VENOM_CLASSIC"):
        presets.apply(s, key_)
        s.frame_start, s.frame_end = 20, 80
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and s.venom_feelers
              and s.venom_eyes == (key_ != "LIQUID_METAL") and s.venom_split == (key_ == "VENOM_CLASSIC"),
              "preset %s builds" % key_)
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.27 checks")

    # --- 1.28: the big moment at her face: the camera's push-in on her face, the time warp and the impact frames timed
    # on the symbiote's eyes opening (the classic beats cut on the face)
    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "warp_length", "venom_enable", "venom_eyes", "venom_tendrils",
        "venom_strands", "old_surface", "layer_enable", "layer_style", "layer_width", "layer_stay", "moment_at",
        "shot_enable", "shot_style", "shot_length", "impact_enable", "speed_lines", "shockwave", "impact_frames",
        "use_lock", "lock_patterns", "last_preset")}
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.shot_enable, s.impact_enable, s.moment_at = False, False, "FACE"
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "ORIGIN", "GROW", "SHRINK", "LINEAR"
    s.layer_width, s.layer_stay = 0.3 * height, True
    s.edge_glow, s.frame_start, s.frame_end = False, 20, 80
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style, s.venom_eyes = True, "VEINS", True, "GOO", True
    s.venom_tendrils, s.venom_strands = 60, 20
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the moment at her face")
    wave_ = float(s.mask[effect.P_WAVE])
    when_ = effect._symbiote_eye_frames(s, s.mask)
    at_face_ = effect._big_frame(s, s.mask, wave_)
    opens_ = materials.eyes_open_at(*when_) if when_ is not None else None
    check(when_ is not None and at_face_ is not None and at_face_ == int(math.ceil(opens_ - 1e-6))
          and s.mask.get(effect.P_AT_FACE) and s.mask.get(effect.P_MOMENT) == at_face_
          and s.frame_start < at_face_ < s.frame_end,
          "moment at her face: the big frame is where the symbiote's eyes are open (goo at her eyes %s, eyes open "
          "%.1f, big frame %s)" % (when_[0] if when_ else None, opens_ if opens_ else -1.0, at_face_))
    s.moment_at = "SWAP"
    at_swap_ = effect._big_frame(s, s.mask, wave_)  # (a frame past the swap: None when the mask stops right there)
    swap_ = effect._frame_at(s.mask, effect._finale_start(s, wave_, s.mask))
    check(swap_ is not None and swap_ > at_face_ + 5 and not s.mask.get(effect.P_AT_FACE)
          and (at_swap_ is None or at_swap_ >= swap_) and s.mask.get(effect.P_MOMENT) == (at_swap_ or -1),
          "moment at the swap again: later (%s, %s > %s), the panel's frame follows" % (at_swap_, swap_, at_face_))
    s.moment_at = "FACE"
    # the push-in on her face: the riding camera zooms in before the moment, turned onto her head by a damped track that
    # follows it, holds for Move Time and eases back; the markers switch to it and back
    arm_ = base.armature
    if scene.camera is None:
        scene.camera = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(scene.camera)
        scene.camera.location = (0.0, -3.0 * height, 0.6 * height)
        scene.camera.rotation_euler = (math.radians(88.0), 0.0, 0.0)
    user_ = camera_moves.user_camera(scene, s.mask) or scene.camera
    s.shot_enable, s.shot_style, s.shot_length = True, "CLOSEUP", 1.0
    ride_ = next((ob for ob in camera_moves.shot_objects(s.mask) if ob.get(camera_moves.P_ROLE) == "RIDE"), None)
    aim_ = ride_.constraints.get(camera_moves.AIM) if ride_ is not None else None
    head_ = next((arm_.pose.bones[n_] for n_ in camera_moves.HEAD_BONES if n_ in arm_.pose.bones), None)

    def zoomed(f_):
        scene.frame_set(f_)
        return round(float(ride_[camera_moves.ZOOM]), 3), round(float(aim_.influence), 3) if aim_ else None, scene.camera

    before_, at_, held_, after_ = (zoomed(f_) for f_ in (at_face_ - 30, at_face_, at_face_ + 20, at_face_ + 60))
    scene.frame_set(at_face_)
    bpy.context.view_layer.update()
    looking_ = -(ride_.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized() if ride_ is not None else None
    spot_ = (arm_.matrix_world @ (head_.head + camera_moves.CLOSEUP_AIM * (head_.tail - head_.head))
             if head_ is not None else None)
    to_head_ = (spot_ - ride_.matrix_world.translation).normalized() if spot_ is not None else None
    off_ = math.degrees(looking_.angle(to_head_)) if looking_ is not None and to_head_ is not None else -1.0
    check(ride_ is not None and aim_ is not None and aim_.type == "DAMPED_TRACK" and aim_.target == arm_
          and aim_.subtarget == (head_.name if head_ else "") and before_[0] == 1.0 and before_[1] == 0.0
          and at_[0] > 1.1 and at_[1] == 1.0 and held_[0] == at_[0] and held_[1] == 1.0 and after_[0] == 1.0
          and after_[1] == 0.0 and at_[2] == ride_ and held_[2] == ride_ and after_[2] == user_ and before_[2] == user_
          and 0.0 <= off_ < 3.0,
          "push-in on her face: zoom x%.2f at the moment (frame %d) on the riding camera, aimed at her head (%.1f deg "
          "off), held, back to x%.2f and the scene camera after (before %s, held %s, after %s)"
          % (at_[0], at_face_, off_, after_[0], before_[:2], held_[:2], after_[:2]))
    s.shot_style = "PUNCH"
    check(ride_ is not None and ride_.constraints.get(camera_moves.AIM) is None,
          "another move on the riding camera: the aim at her head gone")
    s.shot_enable = False
    # the slow motion and the impact frames come at her face too
    s.time_warp, s.warp_length = "SLOW", 1.2
    key_ = s.mask.get(effect.timewarp.P_KEY, "")
    check(key_.startswith("SLOW:%d:" % at_face_) and not draw_panels(bpy.context),
          "slow motion round the moment at her face (%s)" % key_)
    s.time_warp = "NONE"
    s.impact_enable, s.speed_lines, s.shockwave, s.impact_frames = True, True, False, 3
    check(bpy.ops.mmd_disperse.add_impact() == {"FINISHED"}, "impact frames added")
    tree_ = compositor._existing_tree(scene)
    grey_ = tree_.nodes.get(compositor.IMPACT_GREY) if tree_ is not None else None
    hits_ = []
    for f_ in (at_face_ - 2, at_face_, at_face_ + 1, at_face_ + 6):
        scene.frame_set(f_)
        hits_.append(round(compositor._flash_factor(grey_).default_value) if grey_ is not None else -1)
    check(hits_ == [0, 1, 1, 0], "impact frames at her face (frame %d: %s)" % (at_face_, hits_))
    s.impact_enable = False
    # the classic beats preset cuts on her face: push-in, slow motion and impact frames, one click
    presets.apply(s, "VENOM_CLASSIC")
    s.frame_start, s.frame_end = 20, 80
    check(s.moment_at == "FACE" and s.shot_enable and s.shot_style == "CLOSEUP" and s.time_warp == "SLOW"
          and s.impact_enable and not s.shockwave and bpy.ops.mmd_disperse.build() == {"FINISHED"}
          and s.mask.get(effect.P_AT_FACE)
          and any(ob.get(camera_moves.P_ROLE) == "RIDE" for ob in camera_moves.shot_objects(s.mask))
          and str(s.mask.get(effect.timewarp.P_KEY, "")).startswith("SLOW:%d:" % s.mask.get(effect.P_MOMENT)),
          "the classic beats: moment at her face, the push-in, slow motion and impact frames all on it (frame %s)"
          % s.mask.get(effect.P_MOMENT))
    check(not draw_panels(bpy.context), "panels draw with the moment at her face")
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.28 checks")

    # --- 1.29: the symbiote's prelude (black veins throbbing under her skin before the front sets off), the big
    # tendrils off her back, the roar (the jaws parting, the tongue, her head tilting back), the goo snapping back in
    from mmd_disperse import grow as grow_
    from mmd_disperse import roar as roar_

    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "venom_enable", "venom_eyes", "venom_teeth", "venom_split",
        "venom_split_after", "venom_split_hold", "venom_tendrils", "venom_strands", "old_surface", "layer_enable",
        "layer_style", "layer_width", "layer_stay", "moment_at", "shot_enable", "impact_enable", "surface_width",
        "surface_prelude", "venom_back", "venom_back_length", "venom_roar", "venom_roar_time", "venom_retract",
        "venom_retract_after", "body_grow", "warp_effect", "venom_inertia", "use_lock", "lock_patterns",
        "last_preset")}
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.shot_enable, s.impact_enable, s.moment_at, s.body_grow = False, False, "FACE", 0.0
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "ORIGIN", "GROW", "SHRINK", "LINEAR"
    s.layer_width, s.layer_stay, s.surface_width = 0.3 * height, True, 0.18 * height
    s.edge_glow, s.frame_start, s.frame_end = False, 40, 100
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style = True, "VEINS", True, "GOO"
    s.venom_eyes, s.venom_teeth, s.venom_split, s.venom_split_after, s.venom_split_hold = True, True, True, 1.2, 1.0
    s.venom_tendrils, s.venom_strands = 60, 20
    s.venom_back, s.venom_roar, s.venom_retract, s.surface_prelude = 0, False, False, 0.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build for the 1.29 checks")
    fps_ = scene.render.fps / scene.render.fps_base
    first_ = effect._first_key(s.mask)

    def ahead_max(f_):
        scene.frame_set(int(f_))
        vals_ = [evaluated_values(m_, "disperse_ahead") for m_ in base.meshes]
        vals_ = [v_ for v_ in vals_ if v_ is not None and len(v_)]
        return round(float(max(float(v_.max()) for v_ in vals_)), 4) if vals_ else -1.0

    # the prelude: nothing before it, the veins near the start points while it runs (throbbing: weak, strong), none
    # there without it
    no_prelude_ = ahead_max(first_ - 10)
    s.surface_prelude = 1.0
    span_ = 1.0 * fps_
    before_ = ahead_max(first_ - span_ - 6)
    during_ = [ahead_max(first_ - span_ + k_) for k_ in range(int(span_ * 0.45), int(span_) - 1, 2)]
    check(first_ is not None and no_prelude_ == 0.0 and before_ == 0.0 and max(during_) > 0.05
          and max(during_) - min(during_) > 0.02,
          "veins' prelude: none before it (%.3f) or without it (%.3f), throbbing near the start points while it runs "
          "(%s)" % (before_, no_prelude_, during_))
    mod_ = next(m_ for m_ in base.meshes[0].modifiers if m_.type == "NODES" and m_.node_group is not None
                and m_.node_group.name == node_groups.BASE_GROUP)
    ids_ = node_groups.input_identifiers(mod_.node_group)
    s.old_surface = "FROST"
    check(mod_[ids_["Prelude Beats"]] == 0.0 and mod_[ids_["Prelude Frames"]] > 0.0,
          "prelude of the frost: no heartbeat (%s, %s)" % (mod_[ids_["Prelude Beats"]], mod_[ids_["Prelude Frames"]]))
    s.old_surface = "VEINS"
    # the big tendrils off her back: one mesh carries them, rooted behind her spine, sticking far out of the body once
    # the edge has passed and lashing about; none before
    s.venom_back, s.venom_back_length = 4, 0.45
    backs_ = [m_ for m_ in base.meshes if venom.skeleton(m_) is not None and venom.skeleton(m_).get(venom.P_BACK, 0)]
    back_ = backs_[0] if len(backs_) == 1 else None
    roots_ok_, count_ = False, 0
    if back_ is not None:
        sk_ = venom.skeleton(back_)
        count_ = int(sk_[venom.P_BACK])
        me_ = sk_.data
        kind_ = np.zeros(len(me_.vertices), dtype=np.float32)
        me_.attributes["mmdd_kind"].data.foreach_get("value", kind_)
        s_ = np.zeros(len(me_.vertices), dtype=np.float32)
        me_.attributes["mmdd_s"].data.foreach_get("value", s_)
        co_ = np.zeros(len(me_.vertices) * 3, dtype=np.float32)
        me_.vertices.foreach_get("co", co_)
        roots_ = co_.reshape(-1, 3)[(kind_ > 2.5) & (s_ < 1e-6)]
        spine_, forward_, _up_ = venom.back_frame(back_)
        roots_ok_ = len(roots_) == count_ and bool(np.all((roots_ - spine_) @ forward_ < 0.0))
    check(back_ is not None and count_ >= 2 and roots_ok_,
          "big tendrils off her back: on one mesh (%s), %d of them, rooted behind her spine (%s)"
          % ([m_.name for m_ in backs_], count_, roots_ok_))

    def far_goo(f_, mesh_):
        scene.frame_set(int(f_))
        pts_ = goo_points(mesh_)
        if not len(pts_):
            return 0.0, pts_
        pts_ = pts_[::max(1, len(pts_) // 1500)]
        return float(surface_distance(pts_, mesh_).max()), pts_

    if back_ is not None:
        late_ = s.frame_end + 40
        early_far_, _p = far_goo(first_ + 1, back_)
        late_far_, late_pts_ = far_goo(late_, back_)
        _far2, later_pts_ = far_goo(late_ + 6, back_)
        moved_ = (float(np.abs(later_pts_ - late_pts_).max()) if later_pts_.shape == late_pts_.shape
                  and len(late_pts_) else -1.0)
        check(early_far_ < 0.15 * height and late_far_ > 0.25 * height and moved_ > 0.01 * height,
              "big tendrils: none at the start (%.3f), far out of her back once the edge has passed (%.3f of %.3f), "
              "lashing about (moved %.3f)" % (early_far_, late_far_, height, moved_))
    # the roar: after the grin, before the mask splits; the jaws part on the coat, the tongue comes out, her head
    # tilts back (a constraint on top of the dance); none of it without Roar
    s.venom_roar, s.venom_roar_time = True, 1.4
    beats_ = effect._face_beats(s, s.mask)
    span_r_ = beats_.get("roar") if beats_ else None
    coats_ = [sl_.material for m_ in target.meshes for sl_ in m_.material_slots
              if sl_.material is not None and sl_.material.node_tree is not None
              and sl_.material.node_tree.nodes.get(materials.LAYER + " Mouth Open") is not None]
    check(span_r_ is not None and span_r_[0] > beats_["teeth"][1] and beats_["split"][0] >= span_r_[1]
          and abs(span_r_[1] - span_r_[0] - 1.4 * fps_) < 1.0 and coats_,
          "roar: after the grin (%s), %.1f frames, the mask splits after it (%s; %d coats with a mouth)"
          % (beats_.get("teeth") if beats_ else None, (span_r_[1] - span_r_[0]) if span_r_ else -1.0,
             beats_.get("split") if beats_ else None, len(coats_)))
    if span_r_ is not None and coats_:
        mid_ = 0.5 * (span_r_[0] + span_r_[1])
        node_ = coats_[0].node_tree.nodes[materials.LAYER + " Mouth Open"]
        ad_ = coats_[0].node_tree.animation_data
        drv_ = next((d_ for d_ in (ad_.drivers if ad_ else []) if d_.data_path == node_.outputs[0].path_from_id(
            "default_value")), None)
        scene.frame_set(int(span_r_[0]) - 3)
        shut_ = float(node_.outputs[0].default_value)
        scene.frame_set(int(mid_))
        open_ = float(node_.outputs[0].default_value)
        tongue_ = roar_.tongue(s.mask)
        tilt_ = next((ob_ for ob_ in roar_.objects(s.mask) if ob_.type == "EMPTY"), None)
        arm_ = base.armature
        head_ = next((arm_.pose.bones[n_] for n_ in motion.HEAD if n_ in arm_.pose.bones), None)
        tilted_ = arm_.pose.bones.get(tilt_[roar_.P_BONE][1]) if tilt_ is not None else None  # (her neck)
        con_ = tilted_.constraints.get(roar_.CONSTRAINT) if tilted_ is not None else None
        bpy.context.view_layer.update()
        tip_on_ = arm_.matrix_world @ head_.tail if head_ is not None else None
        out_ = evaluated_positions(tongue_) if tongue_ is not None else np.zeros((0, 3))
        if con_ is not None:
            con_.mute = True
            bpy.context.view_layer.update()
        tip_off_ = arm_.matrix_world @ head_.tail if head_ is not None else None
        if con_ is not None:
            con_.mute = False
            bpy.context.view_layer.update()
        ahead_ = arm_.matrix_world.to_3x3() @ roar_._ahead(arm_.data.bones[head_.name], [
            next(arm_.data.bones[n_] for n_ in names_ if n_ in arm_.data.bones) for names_ in motion.EYES])
        back_tilt_ = float((tip_on_ - tip_off_).dot(ahead_.normalized())) if tip_on_ is not None else 0.0
        near_root_ = out_[out_[:, 1] < 0.02 * height] if len(out_) else out_
        wide_ = (float(np.ptp(near_root_[:, 0])), float(np.ptp(near_root_[:, 2]))) if len(near_root_) else (0.0, 1.0)
        scene.frame_set(int(span_r_[0]) - 3)
        in_ = evaluated_positions(tongue_) if tongue_ is not None else np.zeros((1, 3))
        reach_ = float(np.ptp(out_[:, 1])) if len(out_) else 0.0
        check(shut_ < 0.01 and open_ > 0.9 and drv_ is not None and drv_.driver.is_simple_expression,
              "roar: the jaws part on the coat (%.2f before, %.2f in the middle), a simple driver" % (shut_, open_))
        check(tongue_ is not None and len(in_) == 0 and len(out_) > 100 and reach_ > 0.05 * height
              and wide_[0] > 1.5 * wide_[1],
              "roar: the tongue comes out (%d vertices before, %d in the middle, %.3f long), flat side to side "
              "(%.3f wide, %.3f thick at its root)" % (len(in_), len(out_), reach_, wide_[0], wide_[1]))
        check(tilt_ is not None and con_ is not None and con_.target == tilt_ and back_tilt_ < -0.15 * head_.length
              and tilt_.animation_data.drivers[0].driver.is_simple_expression,
              "roar: her head tilts back (its tip %.3f the way she faces, head bone %.3f long), a simple driver"
              % (back_tilt_, head_.length if head_ is not None else -1.0))
    s.venom_roar = False
    # (1.33: the fangs and the strands across the splitting mask are not the roar's: they stay)
    check(not [o_ for o_ in roar_.objects(s.mask) if o_.get(roar_.P_PART) in (None, "SLIME")]
          and not any(c_.name == roar_.CONSTRAINT for pb_ in base.armature.pose.bones for c_ in pb_.constraints)
          and all(m_.node_tree.nodes[materials.LAYER + " Mouth Open"].outputs[0].default_value == 0.0
                  for m_ in coats_),
          "roar off: the tongue and the empty gone, the constraint off her head, the jaws shut")
    # the goo snaps back in: the coat stays until then, the ball it is left in shrinks to nothing, the big tendrils
    # whip back in, the growth goes
    s.layer_stay, s.body_grow = False, 1.0
    s.venom_retract, s.venom_retract_after = True, 1.0
    when_r_ = effect._retract_frames(s, s.mask)
    moment_ = s.mask.get(effect.P_MOMENT)
    check(when_r_ is not None and abs(when_r_[0] - (moment_ + 1.0 * fps_)) < 0.01
          and abs(when_r_[1] - effect.RETRACT * fps_) < 0.01,
          "snaps back: a second after the big moment (frame %s: %s)" % (moment_, when_r_))
    if when_r_ is not None and coats_:
        a_, d_ = when_r_
        rad_ = coats_[0].node_tree.nodes[materials.LAYER + " Retract Radius"].outputs[0]
        stay_ = coats_[0].node_tree.nodes[materials.LAYER + " Stay"].outputs[0].default_value
        ad_ = coats_[0].node_tree.animation_data
        drv_ = next((d for d in (ad_.drivers if ad_ else []) if d.data_path == rad_.path_from_id("default_value")),
                    None)
        values_ = []
        grown_ = []
        far_ = []
        chest_ = grow_.motion.find_bone(base.armature, grow_.CHEST)
        for f_ in (int(a_) - 2, int(a_ + 0.5 * d_), int(a_ + d_) + 2):
            scene.frame_set(f_)
            values_.append(round(float(rad_.default_value), 4))
            grown_.append(round(float(chest_.scale[0]), 4) if chest_ is not None else -1.0)
            far_.append(round(far_goo(f_, back_)[0], 4) if back_ is not None else 0.0)
        driven_ = [d.data_path for d in (base.armature.animation_data.drivers
                                         if base.armature.animation_data else [])]
        check(drv_ is not None and drv_.driver.is_simple_expression and stay_ == 1.0 and values_[0] > 0.5 * height
              and values_[1] < values_[0] and values_[2] == 0.0,
              "snaps back: the coat stays until then (Stay %.0f), the ball it is left in shrinks to nothing (%s)"
              % (stay_, values_))
        check(grown_[0] > grown_[2] + 1e-4 and abs(grown_[2] - grown_[0] / (1.0 + grow_.BROADER)) < 1e-3
              and "delta_scale" not in driven_,
              "snaps back: the growth goes (her chest %s; with the symbiote the armature object is not scaled: %s)"
              % (grown_, driven_))
        check(back_ is None or (far_[0] > 0.25 * height and far_[2] < 0.05 * height),
              "snaps back: the big tendrils whip back in (%s)" % far_)
        s.venom_roar = True
        beats_ = effect._face_beats(s, s.mask)
        check(beats_ is not None and (beats_["roar"] is None or beats_["roar"][1] <= a_ + 1e-6),
              "snaps back: the roar is over by then (%s, %.1f)" % (beats_.get("roar") if beats_ else None, a_))
        s.venom_roar = False
    s.venom_retract, s.body_grow = False, 0.0
    check(all(m_.node_tree.nodes[materials.LAYER + " Retract Radius"].outputs[0].default_value >= 1e5
              for m_ in coats_), "snaps back off: the coat keeps its goo")
    check(not draw_panels(bpy.context), "panels draw with the 1.29 options")
    for key_ in ("VENOM_CLASSIC", "VENOM_SNAP"):
        presets.apply(s, key_)
        s.frame_start, s.frame_end = 40, 100
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and s.surface_prelude > 0.0 and s.venom_back > 0
              and s.venom_roar and s.body_grow > 0.0 and s.venom_retract == (key_ == "VENOM_SNAP"),
              "preset %s builds" % key_)
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.29 checks")

    # --- 1.30: the transformation slowing down with the dance (its own time, fixed at the moment) and inertia on the
    # tongue and the big tendrils off her back (a spring following her, keyed frame by frame)
    from mmd_disperse import clock as clock_
    from mmd_disperse import inertia as inertia_
    from mmd_disperse import roar as roar30_

    saved = {key_: getattr(s, key_) for key_ in (
        "path", "seeds", "entrance", "exit_style", "easing", "frame_start", "frame_end", "edge_glow", "beat_sync",
        "trigger", "finale", "time_warp", "warp_length", "warp_effect", "venom_enable", "venom_eyes", "venom_teeth",
        "venom_split", "venom_tendrils", "venom_strands", "old_surface", "layer_enable", "layer_style", "layer_width",
        "layer_stay", "moment_at", "shot_enable", "impact_enable", "surface_prelude", "venom_back",
        "venom_back_length", "venom_roar", "venom_roar_time", "venom_retract", "venom_inertia", "body_grow",
        "use_lock", "lock_patterns", "last_preset")}
    s.trigger, s.finale, s.beat_sync, s.time_warp = "NONE", False, False, "NONE"
    s.shot_enable, s.impact_enable, s.moment_at, s.body_grow, s.surface_prelude = False, False, "FACE", 0.0, 0.0
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "ORIGIN", "GROW", "SHRINK", "LINEAR"
    s.layer_width, s.layer_stay = 0.3 * height, True
    s.edge_glow, s.frame_start, s.frame_end = False, 40, 100
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style = True, "VEINS", True, "GOO"
    s.venom_eyes, s.venom_teeth, s.venom_split, s.venom_roar, s.venom_retract = True, True, False, True, False
    s.venom_tendrils, s.venom_strands, s.venom_back, s.venom_inertia, s.warp_effect = 60, 20, 4, 0.0, False
    # (a dance: her body sways slowly from side to side, so her head and her back accelerate; well under the
    # tongue's own swing, so its lag goes against the acceleration)
    arm30_ = base.armature
    hips30_ = next((arm30_.pose.bones[n_] for n_ in motion.HIPS if n_ in arm30_.pose.bones), None)
    sway30_ = bpy.data.actions.new("MMDD Test Sway 1.30")
    ad30_ = arm30_.animation_data or arm30_.animation_data_create()
    action_before_ = ad30_.action
    ad30_.action = sway30_
    for k_, f_ in enumerate(range(10, 251, 30)):
        hips30_.location = (0.12 * height * (1.0 if k_ % 2 else -1.0), 0.0, 0.0)
        hips30_.keyframe_insert("location", frame=f_)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build for the 1.30 checks (a swaying dance)")
    fps30_ = scene.render.fps / scene.render.fps_base

    def radius_at(f_):
        whole_ = int(math.floor(f_))
        scene.frame_set(whole_, subframe=float(f_) - whole_)
        return float(s.mask.matrix_world.to_scale()[0])

    def node_value(m_, name_):
        return float(m_.node_tree.nodes[materials.LAYER + name_].outputs[0].default_value)

    coats30_ = [sl_.material for m_ in target.meshes for sl_ in m_.material_slots
                if sl_.material is not None and sl_.material.node_tree is not None
                and sl_.material.node_tree.nodes.get(materials.LAYER + " Teeth Strength") is not None]
    s.time_warp, s.warp_length = "SLOW", 1.2
    moment_ = s.mask.get(effect.P_MOMENT)
    before_ = {f_: radius_at(f_) for f_ in (moment_ - 4, moment_, moment_ + 4)}
    teeth_off_ = None
    if coats30_:
        scene.frame_set(int(moment_) + 6)
        teeth_off_ = node_value(coats30_[0], " Teeth Strength")
    s.warp_effect = True
    own_ = clock_.has_time(s.mask)
    moment2_ = s.mask.get(effect.P_MOMENT)
    after_ = {f_: radius_at(f_) for f_ in (moment_ - 4, moment_, moment_ + 4)}
    slope_before_ = (before_[moment_ + 4] - before_[moment_ - 4]) / 8.0
    slope_after_ = (after_[moment_ + 4] - after_[moment_ - 4]) / 8.0
    check(own_ and moment2_ == moment_ and abs(after_[moment_] - before_[moment_]) < 0.02 * max(abs(slope_before_) * 8,
                                                                                                1e-6)
          and 0.15 < slope_after_ / max(slope_before_, 1e-9) < 0.35,
          "transformation slows too: its own time, through the moment on the same frame (%s -> %s, radius %.4f / %.4f),"
          " the front a quarter as fast round it (%.5f -> %.5f a frame)"
          % (moment_, moment2_, before_[moment_], after_[moment_], slope_before_, slope_after_))
    keys30_ = effect.timewarp.effect_keys("SLOW", int(moment_), s.warp_length, fps30_, s.frame_start)
    delay_ = effect.timewarp.effect_delay(keys30_)
    late_ = int(keys30_[-1][0]) + 10
    behind_ = radius_at(late_)
    s.warp_effect = False
    plain_ = radius_at(late_ - delay_)
    s.warp_effect = True
    check(delay_ > 0.0 and abs(behind_ - plain_) < 0.02 * max(abs(slope_before_) * 8, 1e-6),
          "transformation slows too: after it the front stays %.1f frames behind instead of catching up (%.4f, %.4f)"
          % (delay_, behind_, plain_))
    if coats30_:
        scene.frame_set(int(moment_) + 6)
        teeth_on_ = node_value(coats30_[0], " Teeth Strength")
        ad_ = coats30_[0].node_tree.animation_data
        path_ = coats30_[0].node_tree.nodes[materials.LAYER + " Teeth Strength"].outputs[0].path_from_id(
            "default_value")
        drv_ = next((d_ for d_ in (ad_.drivers if ad_ else []) if d_.data_path == path_), None)
        check(teeth_off_ is not None and teeth_on_ < teeth_off_ - 0.05 and drv_ is not None
              and drv_.driver.is_simple_expression and any(v_.name == "t" for v_ in drv_.driver.variables),
              "transformation slows too: the grin opens slower by its own time (%.2f -> %.2f six frames after the "
              "moment), a simple driver reading it" % (teeth_off_ if teeth_off_ is not None else -1.0, teeth_on_))
    mod30_ = next(m_ for m_ in base.meshes[0].modifiers if m_.type == "NODES" and m_.node_group is not None
                  and m_.node_group.name == node_groups.BASE_GROUP)
    ids30_ = node_groups.input_identifiers(mod30_.node_group)
    ad_ = base.meshes[0].animation_data
    driven_ = [d_.data_path for d_ in (ad_.drivers if ad_ else [])]
    tongue30_ = roar30_.tongue(s.mask)
    tmod30_ = next((m_ for m_ in tongue30_.modifiers if m_.type == "NODES"), None) if tongue30_ else None
    tids_ = node_groups.input_identifiers(tmod30_.node_group) if tmod30_ else {}
    tdriven_ = [d_.data_path for d_ in (tongue30_.animation_data.drivers if tongue30_ and tongue30_.animation_data
                                        else [])]
    check(bool(mod30_[ids30_["Effect Clock"]]) and any(ids30_["Effect Time"] in p_ for p_ in driven_)
          and tmod30_ is not None and bool(tmod30_[tids_["Effect Clock"]])
          and any(tids_["Effect Time"] in p_ for p_ in tdriven_),
          "transformation slows too: the goo's and the tongue's node trees move by its time (Effect Clock, a driver "
          "on Effect Time)")
    s.warp_effect = False
    ad_ = base.meshes[0].animation_data
    check(not clock_.has_time(s.mask) and not bool(mod30_[ids30_["Effect Clock"]])
          and not any(ids30_["Effect Time"] in d_.data_path for d_ in (ad_.drivers if ad_ else []))
          and abs(radius_at(moment_ + 4) - before_[moment_ + 4]) < 1e-4,
          "transformation slows too off: the scene's frame again")
    s.time_warp = "NONE"
    # inertia: the tongue's lag keyed on its node tree, the big tendrils' on the clock (driving the back mesh), a spring
    # lagging behind her accelerating head; the same on any frame however it is reached
    s.venom_inertia = 1.0
    tongue30_ = roar30_.tongue(s.mask)
    tmod30_ = next((m_ for m_ in tongue30_.modifiers if m_.type == "NODES"), None) if tongue30_ else None
    lag_id_ = node_groups.input_identifiers(tmod30_.node_group).get("Lag") if tmod30_ else None
    lag_path_ = 'modifiers["%s"]["%s"]' % (tmod30_.name, lag_id_) if tmod30_ else ""
    tcurves_ = effect.timewarp._curves(tongue30_)[1] if tongue30_ else []
    lag_curves_ = [fc_ for fc_ in tcurves_ if fc_.data_path == lag_path_]
    holder_ = clock_.find(s.mask)
    back_curves_ = [fc_ for fc_ in effect.timewarp._curves(holder_)[1] if fc_.data_path == '["%s"]' % clock_.BACK_LAG] \
        if holder_ is not None else []
    backs30_ = [m_ for m_ in base.meshes if venom.skeleton(m_) is not None and venom.skeleton(m_).get(venom.P_BACK, 0)]
    ad_ = backs30_[0].animation_data if backs30_ else None
    back_driven_ = [d_ for d_ in (ad_.drivers if ad_ else []) if d_.data_path.startswith("modifiers[")
                    and any(v_.name == "v" for v_ in d_.driver.variables)]
    check(len(lag_curves_) == 3 and len(lag_curves_[0].keyframe_points) > 50 and len(back_curves_) == 3
          and len(back_driven_) == 3,
          "inertia: the tongue's lag keyed (%d curves, %d keys), the big tendrils' on the clock (%d curves) driving "
          "the back mesh (%d drivers)" % (len(lag_curves_), len(lag_curves_[0].keyframe_points) if lag_curves_ else 0,
                                          len(back_curves_), len(back_driven_)))
    if len(lag_curves_) == 3:
        frames_ = [int(k_.co[0]) for k_ in lag_curves_[0].keyframe_points]
        lag_ = np.array([[fc_.evaluate(f_) for fc_ in lag_curves_] for f_ in frames_])
        head30_ = next(n_ for n_ in motion.HEAD if n_ in arm30_.pose.bones)
        con_ = next(c_ for c_ in tongue30_.constraints if c_.type == "CHILD_OF")
        placed_ = []
        for f_ in frames_:
            scene.frame_set(f_)
            placed_.append(arm30_.matrix_world @ arm30_.pose.bones[head30_].matrix @ con_.inverse_matrix
                           @ tongue30_.matrix_basis)
        pts_ = np.array([tuple(p_.translation) for p_ in placed_])
        world_lag_ = np.array([tuple(p_.to_3x3().normalized() @ Vector(v_)) for p_, v_ in zip(placed_, lag_)])
        acc_ = np.gradient(np.gradient(pts_, axis=0), axis=0)
        moving_ = np.linalg.norm(acc_, axis=1) > 1e-6
        anti_ = float(np.mean(np.sum(world_lag_[moving_] * acc_[moving_], axis=1))) if moving_.any() else 0.0
        biggest_ = float(np.linalg.norm(lag_, axis=1).max())
        check(biggest_ > 1e-3 * height and biggest_ <= inertia_.LIMIT * roar30_.TONGUE_LENGTH * height * 1.0001
              and anti_ < 0.0,
              "inertia: the tongue lags behind her head (up to %.4f, at most %.4f), against its acceleration (%.6f)"
              % (biggest_, inertia_.LIMIT * roar30_.TONGUE_LENGTH * height, anti_))
        beats30_ = effect._face_beats(s, s.mask)
        mid30_ = int(0.5 * (beats30_["roar"][0] + beats30_["roar"][1])) if beats30_ and beats30_["roar"] else None
        if mid30_ is not None:
            scene.frame_set(mid30_ - 40)
            scene.frame_set(mid30_)
            jumped_ = evaluated_positions(tongue30_)
            scene.frame_set(mid30_ - 1)
            scene.frame_set(mid30_)
            stepped_ = evaluated_positions(tongue30_)
            check(len(jumped_) > 50 and jumped_.shape == stepped_.shape and float(np.abs(jumped_ - stepped_).max())
                  < 1e-5 * height, "inertia: the tongue the same on a frame jumped to as on one played to (%d points)"
                  % len(jumped_))
    s.venom_inertia = 0.0
    tcurves_ = effect.timewarp._curves(tongue30_)[1] if tongue30_ else []
    holder_ = clock_.find(s.mask)
    check(not [fc_ for fc_ in tcurves_ if fc_.data_path == lag_path_]
          and (holder_ is None or clock_.BACK_LAG not in holder_),
          "inertia 0: the lag keys gone")
    check(not draw_panels(bpy.context), "panels draw with the 1.30 options")
    # (the hint that the eyes need her face unlocked: the default patterns lock it with wildcards)
    hint_ = "Eyes need the goo on her face: unlock Face* and Eye*"
    lock_was_ = (s.use_lock, s.lock_patterns)
    s.use_lock, s.lock_patterns = True, "*face*;*hair*;*eye*"
    shown_ = hint_ in draw_panels(bpy.context, labels=True)
    s.lock_patterns = "*hair*;*Hair*"
    hidden_ = hint_ not in draw_panels(bpy.context, labels=True)
    s.use_lock, s.lock_patterns = lock_was_
    check(shown_ and hidden_, "symbiote eyes: the hint shows while her face is locked by a wildcard, not once unlocked")
    for key_ in ("VENOM_CLASSIC", "VENOM_SNAP"):
        presets.apply(s, key_)
        s.frame_start, s.frame_end = 40, 100
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and s.warp_effect and s.venom_inertia > 0.0
              and clock_.has_time(s.mask), "preset %s builds slowing down with the dance" % key_)
    ad30_.action = action_before_
    bpy.data.actions.remove(sway30_)
    hips30_.location = (0.0, 0.0, 0.0)
    for key_, value in saved.items():
        setattr(s, key_, value)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.30 checks")

    # --- 1.31: one click for a second copy of the old outfit as the new one; the symbiote's presets with eyes take her
    # face out of the lock patterns; a preset chosen before the models gets its sizes at her height at build time;
    # strands of slime between its jaws as it roars; the goo snapping back with a ridge at its edge, streaming in
    from mmd_disperse import model as mdl31_
    from mmd_disperse import node_groups as ng31_
    from mmd_disperse import roar as roar31_

    def plain31_(value_):
        if isinstance(value_, (str, set)):
            return set(value_) if isinstance(value_, set) else value_
        return tuple(value_) if hasattr(value_, "__len__") else value_

    # (every setting put back as it was afterwards: the presets below set many)
    saved31_ = {p_.identifier: plain31_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    target_was31_ = s.target
    try:
        refused_ = bpy.ops.mmd_disperse.copy_outfit() == {"CANCELLED"}
    except RuntimeError as err_:
        refused_ = "Remove the effect first" in str(err_)
    check(refused_ and s.target == target_root, "copy the old outfit: not while the effect is on it")
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and s.mask is None, "copy the old outfit: effect removed")
    objects_before_ = set(bpy.data.objects)
    check(bpy.ops.mmd_disperse.copy_outfit() == {"FINISHED"}, "copy the old outfit: one click")
    copy31_ = s.target
    new31_ = set(bpy.data.objects) - objects_before_
    found31_ = resolve(copy31_)
    base_mats_ = {sl_.material for ob_ in base.meshes for sl_ in ob_.material_slots if sl_.material}
    copy_mats_ = {sl_.material for ob_ in found31_.meshes for sl_ in ob_.material_slots if sl_.material}
    check(copy31_ in new31_ and copy31_ is not base_root and s.follow_base and found31_.armature in new31_
          and len(found31_.meshes) == len(base.meshes) and set(found31_.meshes) <= new31_
          and not {ob_.data for ob_ in found31_.meshes} & {ob_.data for ob_ in base.meshes}
          and copy_mats_ and not copy_mats_ & base_mats_,
          "copy the old outfit: %d objects, her meshes, armature and %d materials her own"
          % (len(new31_), len(copy_mats_)))
    check(not [ob_ for ob_ in new31_ if ob_.rigid_body is not None or ob_.rigid_body_constraint is not None
               or getattr(ob_, "mmd_type", "NONE") in ("RIGID_BODY", "JOINT", "RIGID_GRP_OBJ", "JOINT_GRP_OBJ")]
          and all(set(ob_.users_collection) == set(base_root.users_collection) for ob_ in [copy31_])
          and all(any(m_.type == "ARMATURE" and m_.object is found31_.armature for m_ in ob_.modifiers)
                  for ob_ in found31_.meshes if any(m_.type == "ARMATURE" for m_ in ob_.modifiers)),
          "copy the old outfit: no rigid bodies or joints, linked where she is, bound to its own armature")
    s.frame_start, s.frame_end = 1, 100
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and s.mask is not None
          and all(any(m_.type == "ARMATURE" and m_.object is base.armature for m_ in ob_.modifiers)
                  for ob_ in found31_.meshes if any(m_.type == "ARMATURE" for m_ in ob_.modifiers)),
          "copy the old outfit: the effect builds with it, its meshes follow the old armature")
    scene.frame_set(50)
    check(evaluated_counts(found31_.meshes[0]) > 0 or evaluated_counts(base.meshes[0]) > 0,
          "copy the old outfit: halfway, the outfits show")
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"}, "copy the old outfit: effect removed again")
    s.target = target_root
    datas_ = {ob_.data for ob_ in new31_ if ob_.data is not None}
    for ob_ in new31_:
        if ob_.name in bpy.data.objects:
            bpy.data.objects.remove(ob_)
    for d_ in datas_:
        if d_.users == 0 and isinstance(d_, bpy.types.Mesh):
            bpy.data.meshes.remove(d_)
        elif d_.users == 0 and isinstance(d_, bpy.types.Armature):
            bpy.data.armatures.remove(d_)
    for m_ in copy_mats_:
        if m_.users == 0:
            bpy.data.materials.remove(m_)

    # the symbiote's presets with eyes unlock her face (her hair and the rest stay locked)
    s.use_lock, s.lock_patterns = True, mdl31_.DEFAULT_LOCK_PATTERNS
    presets.apply(s, "VENOM_CLASSIC")
    left_ = mdl31_.split_patterns(s.lock_patterns)
    check(s.use_lock and "*hair*" in left_ and "*髪*" in left_ and "*inner*" in left_
          and not [p_ for p_ in left_ if any(w_ in p_ for w_ in ("face", "eye", "顔", "目", "mouth", "teeth", "舌"))],
          "the symbiote's preset unlocks her face: %s" % s.lock_patterns)
    check("Eyes need the goo on her face: unlock Face* and Eye*" not in draw_panels(bpy.context, labels=True),
          "the symbiote's preset unlocks her face: the hint is gone")
    s.use_lock, s.lock_patterns = False, "*face*;*hair*"
    presets.apply(s, "VENOM_SNAP")
    check(not s.use_lock and s.lock_patterns == "*face*;*hair*", "nothing locked: the patterns are left alone")
    s.use_lock = True
    presets.apply(s, "LIQUID_METAL")
    check(s.lock_patterns == "*face*;*hair*", "the liquid metal (no eyes) keeps her face locked")

    # a preset chosen before the models: its sizes made at her height when the effect is built
    s.auto_size, s.base, s.target = True, None, None
    s.size_reference = 0.0
    presets.apply(s, "VENOM_CLASSIC")
    early_ = (s.layer_width, s.surface_width, s.size_reference, s.last_preset)
    s.base, s.target = base_root, target_root
    s.frame_start, s.frame_end = 40, 100
    built_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
    tall_ = s.size_reference
    check(built_ and early_[3] == "VENOM_CLASSIC" and abs(early_[2] - 1.0) < 1e-6 and abs(tall_ - 1.0) > 0.05
          and abs(s.layer_width - 0.3 * tall_) < 1e-4 * tall_ and abs(s.surface_width - 0.18 * tall_) < 1e-4 * tall_,
          "preset before the models: its sizes at her height at build (%.3f -> %.3f, measured %.3f)"
          % (early_[0], s.layer_width, tall_))
    s.layer_width = 0.2 * tall_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and abs(s.layer_width - 0.2 * tall_) < 1e-6 * tall_,
          "sizes changed by hand after that stay on a rebuild")

    # the symbiote roaring: strands of slime between its jaws, thinning as they stretch; some snap
    s.trigger, s.finale, s.beat_sync, s.time_warp, s.warp_effect = "NONE", False, False, "NONE", False
    s.shot_enable, s.impact_enable, s.moment_at, s.body_grow, s.surface_prelude = False, False, "FACE", 0.0, 0.0
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "ORIGIN", "GROW", "SHRINK", "LINEAR"
    s.layer_width, s.layer_stay, s.edge_glow, s.frame_start, s.frame_end = 0.3 * height, True, False, 40, 100
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style = True, "VEINS", True, "GOO"
    s.venom_eyes, s.venom_teeth, s.venom_split, s.venom_roar, s.venom_retract = True, True, False, True, False
    s.venom_back, s.venom_inertia, s.venom_roar_time, s.venom_slime = 0, 0.0, 1.4, True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "the roar with slime: built")
    beats31_ = effect._face_beats(s, s.mask)
    span31_ = beats31_.get("roar") if beats31_ else None
    slime31_, tongue31_ = roar31_.slime(s.mask), roar31_.tongue(s.mask)
    per31_ = 2 * roar31_.SLIME_POINTS
    count31_ = len(slime31_.data.vertices) // per31_ if slime31_ is not None else 0
    smod31_ = next((m_ for m_ in slime31_.modifiers if m_.type == "NODES"), None) if slime31_ else None
    check(span31_ is not None and slime31_ is not None and tongue31_ is not None and count31_ >= 4
          and len(slime31_.data.vertices) == count31_ * per31_
          and all(slime31_.data.attributes.get(n_) is not None for n_ in roar31_.SLIME_ATTRS)
          and smod31_ is not None and smod31_.node_group.name == ng31_.SLIME_GROUP
          and slime31_.constraints.get(roar31_.CONSTRAINT) is not None
          and slime31_.matrix_basis == tongue31_.matrix_basis,
          "the roar with slime: %d strands, an object of its own riding on her head as the tongue does" % count31_)
    if span31_ is not None and smod31_ is not None and count31_:
        fps31_ = scene.render.fps / scene.render.fps_base
        a31_, e31_ = span31_
        open31_, close31_ = materials.ROAR_OPEN[0] * fps31_, materials.ROAR_OPEN[1] * fps31_
        ids31_ = input_identifiers(smod31_.node_group)
        up31_ = np.array(smod31_[ids31_["Up"]], dtype=np.float64)
        me31_ = slime31_.data

        def attr31_(name_):
            out_ = np.zeros(len(me31_.vertices), dtype=np.float32)
            me31_.attributes[name_].data.foreach_get("value", out_)
            return out_[::per31_].astype(np.float64)

        anchors31_ = np.array([me31_.vertices[i_ * per31_].co for i_ in range(count31_)], dtype=np.float64)
        halves31_ = attr31_("mmdd_gap") - attr31_("mmdd_teeth")  # (the jaws apart past the teeth, wide open)
        snaps31_ = attr31_("mmdd_snap")
        arm31_ = base.armature
        head31_, eyes31_ = roar31_._bones(arm31_)
        eye31_ = (arm31_.matrix_world @ eyes31_[1].head_local - arm31_.matrix_world @ eyes31_[0].head_local).length

        side31_ = np.cross(up31_, np.array(smod31_[ids31_["Out"]], dtype=np.float64))
        side31_ /= max(np.linalg.norm(side31_), 1e-9)
        across31_ = anchors31_ @ side31_  # (where each strand is across her mouth)

        def joined31_(f_):
            """How many strands still run across the middle of the jaws at frame f_ (any of its points there; each
            point belongs to the strand nearest it across her mouth)."""
            scene.frame_set(f_)
            pts_ = evaluated_positions(slime31_).astype(np.float64)
            pts_ = pts_[world_vertices(slime31_, "mmdd_fall")[1] < 0.5]  # (1.50: not the drops falling off them)
            if not len(pts_):
                return 0, 0, 0.0
            nearest_ = np.argmin(np.abs((pts_ @ side31_)[:, None] - across31_[None, :]), axis=1)
            n_ = 0
            for i_, p_ in enumerate(anchors31_):
                # (one strand runs unbroken from the upper teeth to the lower ones: no wide gap along it; 1.33: its
                # middle is lower than where it was put, as the jaw drops)
                h_ = np.sort((pts_[nearest_ == i_] - p_) @ up31_)
                n_ += int(len(h_) > 1 and float(np.diff(h_).max()) < 0.3 * max(float(h_[-1] - h_[0]), 1e-9))
            return n_, len(pts_), float(np.linalg.norm(pts_, axis=1).max())

        first31_ = a31_ + roar31_.SLIME_FIRST * open31_
        late31_ = int(e31_ - close31_) - 1
        pull31_ = roar31_.SLIME_PULL * fps31_
        before31_, wide31_, late_, after31_ = (joined31_(f_) for f_ in (int(a31_) - 2, int(first31_) - 1, late31_,
                                                                         int(e31_) + 2))
        snapping31_ = int((snaps31_ < 1e8).sum())
        check(before31_[1] == 0 and after31_[1] == 0 and wide31_[1] > 0 and wide31_[2] < 1.6 * eye31_,
              "the roar with slime: only while the jaws are parted (%d, %d, %d points), at her mouth (%.3f of %.3f)"
              % (before31_[1], wide31_[1], after31_[1], wide31_[2], eye31_))
        check(wide31_[0] == count31_ and 0 < snapping31_ < count31_ and late_[0] == count31_ - snapping31_
              and float(snaps31_[snaps31_ < 1e8].max()) + pull31_ < late31_,
              "the roar with slime: all %d across the jaws as they part, %d snap and pull back to the teeth, %d stay"
              % (wide31_[0], snapping31_, late_[0]))
    s.venom_slime = False
    check(roar31_.slime(s.mask) is None and roar31_.tongue(s.mask) is not None,
          "slime strands off: gone (the tongue stays)")
    s.venom_slime = True
    check(roar31_.slime(s.mask) is not None, "slime strands on again")

    # the goo snapping back into her chest: a ridge bunching up at the edge it pulls back from, its smears and veins
    # streaming in towards her chest
    s.venom_retract, s.venom_retract_after, s.layer_stay = True, 1.0, False
    when31_ = effect._retract_frames(s, s.mask)
    body31_ = max(target.meshes, key=lambda m_: len(m_.data.vertices))
    tmod31_ = next((m_ for m_ in body31_.modifiers if m_.type == "NODES" and m_.node_group is not None
                    and m_.node_group.name == TARGET_GROUP), None)
    tids31_ = input_identifiers(tmod31_.node_group) if tmod31_ is not None else {}
    ridge31_ = float(tmod31_[tids31_["Retract Ridge"]]) if "Retract Ridge" in tids31_ else 0.0
    to_world31_ = body31_.matrix_world.to_scale()[0]
    check(when31_ is not None and abs(ridge31_ * to_world31_ - effect.RETRACT_RIDGE * s.size_reference)
          < 1e-4 * s.size_reference and tmod31_[tids31_["Retract Reach"]] > 0.0,
          "snaps back: the ridge set on the new outfit (%.4f high)" % (ridge31_ * to_world31_))
    coat31_ = None
    if when31_ is not None and ridge31_ > 0.0:
        a31_, d31_ = when31_

        def lift31_(f_):
            """How far the ridge stands out at frame f_ (the most any vertex moves with it)."""
            scene.frame_set(f_)
            with_ = evaluated_positions(body31_)
            tmod31_[tids31_["Retract Ridge"]] = 0.0
            body31_.update_tag()
            bpy.context.view_layer.update()
            without_ = evaluated_positions(body31_)
            tmod31_[tids31_["Retract Ridge"]] = ridge31_
            body31_.update_tag()
            bpy.context.view_layer.update()
            if with_.shape != without_.shape:
                return -1.0
            return float(np.linalg.norm((with_ - without_).reshape(-1, 3), axis=1).max())

        lifts31_ = [lift31_(f_) for f_ in (int(a31_) - 2, int(a31_ + 0.5 * d31_), int(a31_ + d31_) + 2)]
        check(lifts31_[0] < 1e-6 and 0.3 * ridge31_ < lifts31_[1] <= 1.001 * ridge31_ and lifts31_[2] < 1e-6,
              "snaps back: the ridge stands out only while it pulls back (%s, at most %.4f)"
              % (["%.4f" % v_ for v_ in lifts31_], ridge31_))
        coat31_ = next((sl_.material for m_ in target.meshes for sl_ in m_.material_slots
                        if sl_.material is not None and sl_.material.node_tree is not None
                        and sl_.material.node_tree.nodes.get(materials.LAYER + " Retract Pull") is not None), None)
        pull_ = coat31_.node_tree.nodes[materials.LAYER + " Retract Pull"].outputs[0] if coat31_ else None
        ad31_ = coat31_.node_tree.animation_data if coat31_ else None
        drv31_ = next((d_ for d_ in (ad31_.drivers if ad31_ else [])
                       if pull_ is not None and d_.data_path == pull_.path_from_id("default_value")), None)
        pulls31_ = []
        for f_ in (int(a31_) - 2, int(a31_ + d31_) + 2):
            scene.frame_set(f_)
            pulls31_.append(round(float(pull_.default_value), 4) if pull_ is not None else -1.0)
        check(drv31_ is not None and drv31_.driver.is_simple_expression and pulls31_[0] == 0.0
              and abs(pulls31_[1] - materials.RETRACT_FLOW) < 1e-3,
              "snaps back: its smears and veins stream in towards her chest (%s), a simple driver" % pulls31_)
    s.venom_retract = False
    ad31_ = coat31_.node_tree.animation_data if coat31_ is not None else None
    check(tmod31_ is not None and tmod31_[tids31_["Retract Ridge"]] == 0.0
          and not [d_ for d_ in (ad31_.drivers if ad31_ else []) if "Retract Pull" in d_.data_path],
          "snaps back off: no ridge, nothing streaming")
    check(not draw_panels(bpy.context), "panels draw with the 1.31 options")
    for key_, value_ in saved31_.items():
        if plain31_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was31_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.31 checks")

    # --- 1.32: building faster (the poses for the strands sampled for all the meshes in one pass; the main node groups
    # also from a cache shipped with the add-on), drops of goo flung off the edge as it snaps back
    import os as os32_
    import shutil as shutil32_
    import tempfile as tempfile32_
    import time as time32_

    from mmd_disperse import node_groups as ng32_
    from mmd_disperse import venom as venom32_

    def plain32_(value_):
        if isinstance(value_, (str, set)):
            return set(value_) if isinstance(value_, set) else value_
        return tuple(value_) if hasattr(value_, "__len__") else value_

    saved32_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    target_was32_ = s.target
    # the poses: sampled for all the meshes at once they are the ones sampled mesh by mesh (a dance for the armature)
    arm32_ = base.armature
    hips32_ = next((arm32_.pose.bones[n_] for n_ in motion.HIPS if n_ in arm32_.pose.bones), None)
    ad32_ = arm32_.animation_data or arm32_.animation_data_create()
    action_was32_ = ad32_.action
    sway32_ = bpy.data.actions.new("MMDD Test Sway 1.32")
    ad32_.action = sway32_
    for k_, f_ in enumerate((1, 30, 60, 90)):
        hips32_.location = (0.1 * height * (1.0 if k_ % 2 else -1.0), 0.0, 0.05 * height * k_)
        hips32_.keyframe_insert("location", frame=f_)
    # (the new outfit's own armature dances too: a mesh counts as moving by its own model's armature)
    other32_ = target.armature if target.armature is not None and target.armature != arm32_ else None
    other_was32_ = None
    if other32_ is not None:
        ado32_ = other32_.animation_data or other32_.animation_data_create()
        other_was32_ = ado32_.action
        ado32_.action = sway32_
    meshes32_ = sorted((ob_ for ob_ in target.meshes + base.meshes if len(ob_.data.vertices) and venom32_._motion(ob_)),
                       key=lambda ob_: len(ob_.data.vertices))[:4]
    frames32_ = [25, 50, 75]
    venom32_.forget()
    one_by_one_ = [venom32_.sample_poses(scene, ob_, frames32_, [])[0] for ob_ in meshes32_]
    venom32_.forget()
    venom32_.sample_poses_many(scene, meshes32_, frames32_, [])
    kept_ = len(venom32_._POSES)
    together_ = [venom32_.sample_poses(scene, ob_, frames32_, [])[0] for ob_ in meshes32_]
    venom32_.forget()
    ad32_.action = action_was32_
    if other32_ is not None:
        other32_.animation_data.action = other_was32_
    bpy.data.actions.remove(sway32_)
    hips32_.location = (0.0, 0.0, 0.0)
    check(meshes32_ and kept_ == len(meshes32_) and all(len(a_) == len(frames32_) for a_ in together_)
          and all(len(a_) == len(b_) and all(np.array_equal(x_, y_) for x_, y_ in zip(a_, b_))
                  for a_, b_ in zip(one_by_one_, together_)),
          "poses for the strands: sampled for %d meshes at once, the same as one by one" % len(meshes32_))

    # drops of goo flung off the edge it snaps back from: only while it pulls back, an ico sphere each
    s.trigger, s.finale, s.beat_sync, s.time_warp, s.warp_effect = "NONE", False, False, "NONE", False
    s.shot_enable, s.impact_enable, s.moment_at, s.body_grow, s.surface_prelude = False, False, "FACE", 0.0, 0.0
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "ORIGIN", "GROW", "SHRINK", "LINEAR"
    s.layer_width, s.layer_stay, s.edge_glow, s.frame_start, s.frame_end = 0.3 * height, False, False, 40, 100
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style = True, "VEINS", True, "GOO"
    s.venom_eyes, s.venom_teeth, s.venom_split, s.venom_roar = True, True, False, False
    s.venom_back, s.venom_inertia, s.venom_retract, s.venom_retract_after = 0, 0.0, True, 1.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "drops as it snaps back: built")
    when32_ = effect._retract_frames(s, s.mask)
    body32_ = max(target.meshes, key=lambda m_: len(m_.data.vertices))
    tmod32_ = next((m_ for m_ in body32_.modifiers if m_.type == "NODES" and m_.node_group is not None
                    and m_.node_group.name == TARGET_GROUP), None)
    tids32_ = input_identifiers(tmod32_.node_group) if tmod32_ is not None else {}
    drops32_ = float(tmod32_[tids32_["Retract Drops"]]) if "Retract Drops" in tids32_ else 0.0
    if when32_ is not None and drops32_ > 0.0:
        a32_, d32_ = when32_
        life32_ = ng32_.DROP_LIFE * d32_

        def extra32_(f_):
            """How many vertices the drops add at frame f_ (with them against without)."""
            scene.frame_set(f_)
            with_ = evaluated_counts(body32_)
            tmod32_[tids32_["Retract Drops"]] = 0.0
            body32_.update_tag()
            bpy.context.view_layer.update()
            without_ = evaluated_counts(body32_)
            tmod32_[tids32_["Retract Drops"]] = drops32_
            body32_.update_tag()
            bpy.context.view_layer.update()
            return with_ - without_

        extras32_ = [extra32_(f_) for f_ in (int(a32_) - 2, int(a32_ + 0.6 * d32_), int(a32_ + d32_ + life32_) + 2)]
        check(extras32_[0] == 0 and extras32_[1] > 0 and extras32_[1] % 42 == 0 and extras32_[2] == 0,
              "drops as it snaps back: none before, %d flying while it pulls back, none once they are gone"
              % (extras32_[1] // 42))
    else:
        check(False, "drops as it snaps back: set on the new outfit (%s, %.4f)" % (when32_, drops32_))
    s.venom_retract = False
    check(tmod32_ is not None and float(tmod32_[tids32_["Retract Drops"]]) == 0.0, "snaps back off: no drops")

    # the main node groups from the cache shipped with the add-on: the first build after an upgrade
    path32_ = ng32_._cache_file()
    took32_, current32_ = None, False
    if path32_ is not None and os32_.path.exists(path32_):
        shipped_dir32_ = os32_.path.join(os32_.path.dirname(os32_.path.abspath(ng32_.__file__)), "cache")
        made_dir32_ = not os32_.path.isdir(shipped_dir32_)
        os32_.makedirs(shipped_dir32_, exist_ok=True)
        shipped32_ = os32_.path.join(shipped_dir32_, os32_.path.basename(path32_))
        shutil32_.copy(path32_, shipped32_)
        empty32_ = tempfile32_.mkdtemp()
        env_was32_ = os32_.environ.get("MMD_DISPERSE_CACHE")
        os32_.environ["MMD_DISPERSE_CACHE"] = empty32_
        try:
            bpy.data.node_groups[ng32_.TARGET_GROUP]["mmd_disperse_version"] = -1  # (outdated)
            t32_ = time32_.time()
            ng32_.ensure_node_groups()
            took32_ = time32_.time() - t32_
            current32_ = all(ng32_._is_current(n_) for n_ in ng32_.MAIN_GROUPS)
            made32_ = os32_.listdir(empty32_)
        finally:
            if env_was32_ is None:
                del os32_.environ["MMD_DISPERSE_CACHE"]
            else:
                os32_.environ["MMD_DISPERSE_CACHE"] = env_was32_
            os32_.remove(shipped32_)
            if made_dir32_:
                os32_.rmdir(shipped_dir32_)
            shutil32_.rmtree(empty32_, ignore_errors=True)
        check(current32_ and took32_ < 30.0 and not made32_,
              "node groups from the cache shipped with the add-on: %.1f s, none made" % took32_)
    else:
        check(False, "node groups: a cache file to ship (%s)" % path32_)
    check(not draw_panels(bpy.context), "panels draw with the 1.32 options")
    for key_, value_ in saved32_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was32_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.32 checks")

    # --- 1.33: the symbiote to the full: the push-in comes round to her face; the jaw drops (the mouth opens wider);
    # more, thinner strands; a meaty tongue that drools; the eyes and the teeth not flat; strands of goo across the
    # mask as it splits; the drops stretched the way they fly
    from mmd_disperse import roar as roar33_
    from mmd_disperse import shots as shots33_
    from mmd_disperse import node_groups as ng33_

    saved33_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    target_was33_ = s.target
    # (her rest pose for this block: the dance and the pose the other blocks leave on her turn her face away from where
    # these checks put the camera; both put back at its end)
    anim33_ = base.armature.animation_data
    action_was33_ = anim33_.action if anim33_ is not None else None
    if anim33_ is not None:
        anim33_.action = None
    pose_was33_ = {pb_.name: (tuple(pb_.location), tuple(pb_.rotation_quaternion), tuple(pb_.rotation_euler),
                              tuple(pb_.scale)) for pb_ in base.armature.pose.bones}
    for pb_ in base.armature.pose.bones:
        pb_.location, pb_.rotation_quaternion = (0.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0)
        pb_.rotation_euler, pb_.scale = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()
    s.trigger, s.finale, s.beat_sync, s.time_warp, s.warp_effect = "NONE", False, False, "NONE", False
    s.impact_enable, s.body_grow, s.surface_prelude, s.venom_back, s.venom_inertia = False, 0.0, 0.0, 0, 0.0
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "ORIGIN", "GROW", "SHRINK", "LINEAR"
    s.layer_width, s.layer_stay, s.edge_glow, s.frame_start, s.frame_end = 0.3 * height, True, False, 40, 160
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style = True, "VEINS", True, "GOO"
    s.venom_eyes, s.venom_teeth, s.venom_split, s.venom_roar, s.venom_retract = True, True, False, True, False
    s.venom_roar_time, s.venom_slime, s.moment_at = 1.6, True, "FACE"
    # (her face unlocked, as the symbiote's presets leave it: the fangs and the strands across the mask stand on it,
    # the big moment is when the goo reaches it; the other blocks may leave it locked)
    s.use_lock, s.lock_patterns = True, "*hair*;*髪*;*inner*"
    # the push-in, with the scene camera off to her side: it swings round to CLOSEUP_FACE off the way her face faces
    # (the camera the moves ride on, as the add-on finds it: after the other blocks the markers of an earlier build may
    # have switched the scene to our riding camera, which the build makes again)
    cam33_ = shots33_.user_camera(scene, s.mask)
    if cam33_ is None:
        cam33_ = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(cam33_)
    scene.camera = cam33_
    cam_was33_ = (tuple(cam33_.location), tuple(cam33_.rotation_euler))
    cam33_.location = (3.0 * height, 0.0, 0.9 * height)
    cam33_.rotation_euler = (math.radians(90.0), 0.0, math.radians(90.0))  # (looking along -X, at her side)
    s.shot_enable, s.shot_style, s.shot_length = True, "CLOSEUP", 1.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.33: built with the push-in from her side")
    moment33_ = effect._big_frame(s, s.mask, float(s.mask.get(effect.P_WAVE, 0.0)))
    ride33_ = shots33_._ours(s.mask, "RIDE")
    arm33_ = base.armature
    head33_ = next((arm33_.pose.bones[n_] for n_ in shots33_.HEAD_BONES if n_ in arm33_.pose.bones), None)

    def round33_(f_):
        """(degrees off the way her face faces seen from the riding camera, its distance / the scene camera's, how
        far it is from the scene camera) at frame f_"""
        scene.frame_set(f_)
        bpy.context.view_layer.update()
        spot_ = arm33_.matrix_world @ (head33_.head + shots33_.CLOSEUP_AIM * (head33_.tail - head33_.head))
        facing_ = ((arm33_.matrix_world @ head33_.matrix).to_3x3() @ shots33_._face_ahead(arm33_, head33_))
        here_ = ride33_.matrix_world.translation - spot_
        there_ = cam33_.matrix_world.translation - spot_
        flat_here_, flat_facing_ = here_.copy(), facing_.copy()
        flat_here_.z = flat_facing_.z = 0.0
        return (math.degrees(flat_here_.angle(flat_facing_.normalized())), here_.length / max(there_.length, 1e-9),
                (ride33_.matrix_world.translation - cam33_.matrix_world.translation).length / height)

    if moment33_ is not None and ride33_ is not None and head33_ is not None:
        at33_, before33_, after33_ = round33_(int(moment33_)), round33_(int(moment33_) - 40), round33_(
            int(moment33_) + 90)
        check(at33_[0] < math.degrees(shots33_.CLOSEUP_FACE) + 3.0 and abs(at33_[1] - 1.0) < 0.05
              and before33_[2] < 1e-3 and after33_[2] < 1e-3,
              "push-in from her side: comes round to %.1f deg off her face (as far away x%.2f), at the scene camera "
              "before and after (%.4f, %.4f)" % (at33_[0], at33_[1], before33_[2], after33_[2]))
        # a prop in the way round to her face (a board between her face and where it went): it comes round less
        spot33_ = arm33_.matrix_world @ (head33_.head + shots33_.CLOSEUP_AIM * (head33_.tail - head33_.head))
        went33_ = ride33_.matrix_world.translation.copy()
        board33_ = bpy.data.objects.new("MMDD Test Board", bpy.data.meshes.new("MMDD Test Board"))
        half33_ = 0.4 * height
        board33_.data.from_pydata([(-half33_, -half33_, 0.0), (half33_, -half33_, 0.0), (half33_, half33_, 0.0),
                                   (-half33_, half33_, 0.0)], [], [(0, 1, 2, 3)])
        scene.collection.objects.link(board33_)
        board33_.location = (spot33_ + went33_) / 2.0
        board33_.rotation_euler = (went33_ - spot33_).to_track_quat("Z", "Y").to_euler()
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.33: built with a board in the way")
        ride33_ = shots33_._ours(s.mask, "RIDE")  # (each build makes its riding camera again)
        scene.frame_set(int(moment33_))
        bpy.context.view_layer.update()
        now33_ = ride33_.matrix_world.translation.copy()
        mine33_ = [ob_ for m_ in (base, target) for ob_ in m_.meshes if not ob_.hide_viewport]
        for ob_ in mine33_:
            ob_.hide_viewport = True
        bpy.context.view_layer.update()
        way33_ = (now33_ - spot33_).normalized()
        start33_ = spot33_ + way33_ * (shots33_.CLOSEUP_CLEAR[0] * height)
        hit33_ = scene.ray_cast(bpy.context.evaluated_depsgraph_get(), start33_, way33_,
                                distance=max((now33_ - start33_).length, 0.0))
        for ob_ in mine33_:
            ob_.hide_viewport = False
        bpy.data.objects.remove(board33_)
        check(not (hit33_[0] and hit33_[4] is not None and hit33_[4].name == "MMDD Test Board")
              and (now33_ - went33_).length > 0.05 * height,
              "push-in with a board in its way: it comes round less (%.3f from where it went), nothing between"
              % ((now33_ - went33_).length / height))
    else:
        check(False, "push-in from her side: a moment (%s), the riding camera, her head" % moment33_)
    # looking down (her head bowed), the camera coming round to her face stays over her knees, not under the floor
    if moment33_ is not None and ride33_ is not None and head33_ is not None:
        cam33_.location = (0.0, -3.0 * height, 0.6 * height)
        cam33_.rotation_euler = (math.radians(88.0), 0.0, 0.0)
        mode33_ = head33_.rotation_mode
        head33_.rotation_mode = "XYZ"
        bowed33_ = None
        for angle33_ in (math.radians(70.0), math.radians(-70.0)):  # (whichever way bows her face down)
            head33_.rotation_euler = (angle33_, 0.0, 0.0)
            bpy.context.view_layer.update()
            facing33_ = ((arm33_.matrix_world @ head33_.matrix).to_3x3()
                         @ shots33_._face_ahead(arm33_, head33_)).normalized()
            if facing33_.z < -0.5:
                bowed33_ = angle33_
                break
        if bowed33_ is not None:
            check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.33: built with her head bowed")
            ride33_ = shots33_._ours(s.mask, "RIDE")
            scene.frame_set(int(moment33_))
            bpy.context.view_layer.update()
            low33_ = arm33_.matrix_world.translation.z + shots33_.CLOSEUP_LOW * height
            check(ride33_.matrix_world.translation.z >= low33_ - 1e-3,
                  "push-in on a bowed head: the camera at %.3f, not under %.3f" % (
                      ride33_.matrix_world.translation.z, low33_))
        else:
            check(False, "push-in on a bowed head: her head bowed")
        head33_.rotation_euler = (0.0, 0.0, 0.0)
        head33_.rotation_mode = mode33_
        bpy.context.view_layer.update()
    cam33_.location, cam33_.rotation_euler = cam_was33_
    s.shot_enable = False
    # the jaw drops: the upper teeth go up less than the lower ones down; the strands' middles go down with it
    slime33_ = roar33_.slime(s.mask)
    smod33_ = next((m_ for m_ in slime33_.modifiers if m_.type == "NODES"), None) if slime33_ else None
    sid33_ = input_identifiers(smod33_.node_group) if smod33_ is not None else {}
    drop33_ = float(smod33_[sid33_["Jaw Drop"]]) if "Jaw Drop" in sid33_ else None
    count33_ = len(slime33_.data.vertices) // (2 * roar33_.SLIME_POINTS) if slime33_ else 0
    check(materials.MOUTH_UPPER < 0.5 and drop33_ is not None and abs(drop33_ - (1.0 - 2.0 * materials.MOUTH_UPPER))
          < 1e-6 and 2 * len(roar33_.SLIME_ACROSS) - 2 <= count33_ <= 2 * len(roar33_.SLIME_ACROSS),
          "the jaw drops (Jaw Drop %s); %d strands between the jaws" % (drop33_, count33_))
    # the tongue: its coordinates for its material, the drool off its tip once it is out (and not without Slime
    # Strands)
    tongue33_ = roar33_.tongue(s.mask)
    beats33_ = effect._face_beats(s, s.mask)
    fps33_ = scene.render.fps / scene.render.fps_base
    roar_at33_ = beats33_.get("roar") if beats33_ else None

    def tongue_at33_(f_):
        scene.frame_set(f_)
        bpy.context.view_layer.update()
        ev_ = tongue33_.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me_ = ev_.data
        names_ = {m_.name for m_ in me_.materials if m_ is not None}
        return (len(me_.vertices), "mmdd_tongue_u" in me_.attributes and "mmdd_tongue_v" in me_.attributes,
                materials.DROOL_MATERIAL in names_)

    if tongue33_ is not None and roar_at33_ is not None:
        out33_ = roar_at33_[0] + (roar33_.OUT[0] + roar33_.OUT[1]) * fps33_
        early33_ = tongue_at33_(int(roar_at33_[0] + (roar33_.OUT[0] + 0.3 * roar33_.OUT[1]) * fps33_))
        late33_ = tongue_at33_(int(out33_ + 0.6 * ng33_.TONGUE_DROOL[0]))
        s.venom_slime = False
        dry33_ = tongue_at33_(int(out33_ + 0.6 * ng33_.TONGUE_DROOL[0]))
        s.venom_slime = True
        mat33_ = bpy.data.materials.get(materials.TONGUE_MATERIAL)
        check(late33_[1] and late33_[2] and not early33_[2] and not dry33_[2] and late33_[0] > dry33_[0]
              and mat33_ is not None and mat33_.get(materials.P_REVISION) == materials.TONGUE_REVISION,
              "the tongue: its coordinates, drool once it is out (%d more vertices; none coming out, none without "
              "Slime Strands), its material made again" % (late33_[0] - dry33_[0]))
    else:
        check(False, "the tongue and its roar (%s)" % (roar_at33_,))
    # the 3D fangs: out of the gums with the grin, the upper ones going up as the jaws part; the drawn teeth are gums
    s.shot_enable = False
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.33: built with the fangs")
    fangs33_ = roar33_.fangs(s.mask)
    beats33_ = effect._face_beats(s, s.mask)
    grin33_ = beats33_.get("teeth") if beats33_ else None
    roar_at33_ = beats33_.get("roar") if beats33_ else None
    fmod33_ = next((m_ for m_ in fangs33_.modifiers if m_.type == "NODES"), None) if fangs33_ else None
    if fmod33_ is not None and grin33_ is not None and roar_at33_ is not None:
        fid33_ = input_identifiers(fmod33_.node_group)
        up_f33_ = np.array(fmod33_[fid33_["Up"]], dtype=np.float64)

        def fang_top33_(f_):
            """(how many points the fangs have, the top of the upper ones along Up) at frame f_ (the top of them all
            is the lower ones' tips while the mouth is shut: they interlock)"""
            scene.frame_set(f_)
            bpy.context.view_layer.update()
            ev_ = fangs33_.evaluated_get(bpy.context.evaluated_depsgraph_get())
            me_ = ev_.to_mesh()
            try:
                pts_ = np.zeros(len(me_.vertices) * 3)
                me_.vertices.foreach_get("co", pts_)
                pts_ = pts_.reshape(-1, 3)
                a_ = me_.attributes.get("mmdd_upper")
                upper_ = np.zeros(len(me_.vertices))
                if a_ is not None and a_.domain == "POINT":
                    a_.data.foreach_get("value", upper_)
            finally:
                ev_.to_mesh_clear()
            on_ = upper_ > 0.5
            return len(pts_), float((pts_[on_] @ up_f33_).max()) if on_.any() else 0.0

        shut33_ = fang_top33_(int(grin33_[0]) - 2)
        grinning33_ = fang_top33_(int(roar_at33_[0]) - 1)
        roaring33_ = fang_top33_(int(roar_at33_[0] + materials.ROAR_OPEN[0] * fps33_) + 2)
        lifted33_ = roaring33_[1] - grinning33_[1]
        want33_ = 0.3 * materials.MOUTH_UPPER * float(fmod33_[fid33_["Gap"]])
        coat_f33_ = next((m_ for ob_ in target.meshes for m_ in ob_.data.materials
                          if m_ is not None and m_.node_tree is not None
                          and m_.node_tree.nodes.get(materials.LAYER + " Fangs") is not None), None)
        gums33_ = (float(coat_f33_.node_tree.nodes[materials.LAYER + " Fangs"].outputs[0].default_value)
                   if coat_f33_ else -1.0)
        check(shut33_[0] == 0 and grinning33_[0] > 0 and lifted33_ > want33_ and gums33_ == 1.0
              and len(fangs33_.data.vertices) >= 8,
              "3D fangs: %d of them, none before the grin, out with it, the upper ones %.4f higher as the jaws part "
              "(over %.4f), the drawn teeth gums" % (len(fangs33_.data.vertices), lifted33_, want33_))
        s.venom_fangs = False
        coat_f33_ = next((m_ for ob_ in target.meshes for m_ in ob_.data.materials
                          if m_ is not None and m_.node_tree is not None
                          and m_.node_tree.nodes.get(materials.LAYER + " Fangs") is not None), None)
        check(roar33_.fangs(s.mask) is None and coat_f33_ is not None
              and coat_f33_.node_tree.nodes[materials.LAYER + " Fangs"].outputs[0].default_value == 0.0,
              "3D fangs off: gone, the drawn teeth white again")
        s.venom_fangs = True
    else:
        check(False, "3D fangs: made (%s, grin %s, roar %s)" % (fangs33_, grin33_, roar_at33_))
    # the face not flat: a bump of its own on the goo (and its coat), the whites glossy
    coat33_ = next((m_ for ob_ in target.meshes for m_ in ob_.data.materials
                    if m_ is not None and m_.node_tree is not None
                    and m_.node_tree.nodes.get(materials.LAYER + " Face Bump") is not None), None)
    fb33_ = coat33_.node_tree.nodes.get(materials.LAYER + " Face Bump") if coat33_ else None
    goo33_ = coat33_.node_tree.nodes.get(materials.LAYER + " Goo BSDF") if coat33_ else None
    check(fb33_ is not None and goo33_ is not None and goo33_.inputs["Normal"].links
          and goo33_.inputs["Normal"].links[0].from_node == fb33_
          and coat33_.node_tree.nodes.get(materials.LAYER + " Eye Gloss") is not None
          and coat33_.get(materials.P_LAYER) == materials.LAYER_REVISION,
          "the face: the lips round the eyes and the rounded teeth bump the goo, the whites glossy")
    # strands across the mask as it splits: only while it is open, roots set back on her cheeks; none without Slime
    s.venom_roar, s.venom_split, s.venom_split_after, s.venom_split_hold = False, True, 0.5, 0.8
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.33: built with the mask splitting")
    split33_ = roar33_.split_slime(s.mask)
    beats33_ = effect._face_beats(s, s.mask)
    when33_ = beats33_.get("split") if beats33_ else None
    if split33_ is not None and when33_ is not None:
        values33_ = np.zeros(len(split33_.data.vertices), dtype=np.float32)
        if "mmdd_recede" in split33_.data.attributes and len(values33_):
            split33_.data.attributes["mmdd_recede"].data.foreach_get("value", values33_)

        def strands33_(f_):
            scene.frame_set(f_)
            bpy.context.view_layer.update()
            return evaluated_counts(split33_)

        shut33_, wide33_ = strands33_(int(when33_[0]) - 2), strands33_(int(when33_[0] + when33_[1]) + 2)
        check(shut33_ == 0 and wide33_ > 0 and len(values33_) and float(values33_.max()) > 0.0
              and roar33_.tongue(s.mask) is None,
              "strands across the mask: none shut, %d vertices open, roots set back (%.3f); no tongue without the "
              "roar" % (wide33_, float(values33_.max()) if len(values33_) else -1.0))
        s.venom_slime = False
        check(roar33_.split_slime(s.mask) is None, "no strands across the mask without Slime Strands")
        fangs_s33_ = roar33_.fangs(s.mask)
        fmod_s33_ = next((m_ for m_ in fangs_s33_.modifiers if m_.type == "NODES"), None) if fangs_s33_ else None
        if fmod_s33_ is not None:
            fid_s33_ = input_identifiers(fmod_s33_.node_group)
            up_s33_ = np.array(fmod_s33_[fid_s33_["Up"]], dtype=np.float64)
            side_s33_ = np.cross(up_s33_, np.array(fmod_s33_[fid_s33_["Out"]], dtype=np.float64))
            side_s33_ /= max(np.linalg.norm(side_s33_), 1e-9)
            middle33_ = float(fmod_s33_[fid_s33_["Split Width"]]) * 0.5

            def middle_reach33_(f_):
                """How far along Up the fangs in the middle of her mouth reach at frame f_"""
                scene.frame_set(f_)
                bpy.context.view_layer.update()
                pts_ = evaluated_positions(fangs_s33_).astype(np.float64)
                near_ = pts_[np.abs(pts_ @ side_s33_) < middle33_] if len(pts_) else pts_
                return float(np.ptp(near_ @ up_s33_)) if len(near_) else 0.0

            closed_s33_, open_s33_ = (middle_reach33_(int(when33_[0]) - 2),
                                      middle_reach33_(int(when33_[0] + when33_[1]) + 2))
            check(middle33_ > 0.0 and open_s33_ < 0.25 * closed_s33_,
                  "3D fangs in the mask's split: the middle ones gone as it opens (reach %.4f -> %.4f)"
                  % (closed_s33_, open_s33_))
        else:
            check(False, "3D fangs with the mask splitting")
        s.venom_slime = True
    else:
        check(False, "strands across the mask: made (%s, %s)" % (split33_, when33_))
    # the drops stretched the way they fly
    s.venom_split, s.venom_retract, s.venom_retract_after, s.layer_stay = False, True, 1.0, False
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.33: built snapping back")
    when33_ = effect._retract_frames(s, s.mask)
    body33_ = max(target.meshes, key=lambda m_: len(m_.data.vertices))
    if when33_ is not None:
        scene.frame_set(int(when33_[0] + 0.6 * when33_[1]))
        bpy.context.view_layer.update()
        pts33_ = evaluated_positions(body33_)
        ratio33_ = 0.0
        if pts33_ is not None and len(pts33_) >= 42:
            one33_ = np.asarray(pts33_[-42:], dtype=np.float64)
            spread33_ = np.linalg.svd(one33_ - one33_.mean(axis=0), compute_uv=False)
            ratio33_ = float(spread33_[0] / max(spread33_[-1], 1e-12))
        check(ratio33_ > 1.12, "a drop stretched the way it flies (%.2f times as long as wide)" % ratio33_)
    else:
        check(False, "snapping back for the drops (%s)" % (when33_,))
    check(not draw_panels(bpy.context), "panels draw with the 1.33 options")
    for key_, value_ in saved33_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    for pb_ in base.armature.pose.bones:
        if pb_.name in pose_was33_:
            pb_.location, pb_.rotation_quaternion, pb_.rotation_euler, pb_.scale = pose_was33_[pb_.name]
    if anim33_ is not None:
        anim33_.action = action_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.33 checks")

    # --- 1.34: the goo swallows her hair: it runs up the old model's locked hair and reels it into her head (a dome of
    # goo rounds her head off where the model has no skull under its hair), and lets it out again as it snaps back
    from mmd_disperse import swallow as swallow34_

    saved34_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    s.trigger, s.finale, s.beat_sync, s.time_warp, s.warp_effect = "NONE", False, False, "NONE", False
    s.impact_enable, s.body_grow, s.surface_prelude, s.venom_back, s.venom_inertia = False, 0.0, 0.0, 0, 0.0
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "ORIGIN", "GROW", "SHRINK", "LINEAR"
    s.layer_width, s.layer_stay, s.edge_glow, s.frame_start, s.frame_end = 0.3 * height, True, False, 40, 160
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style = True, "VEINS", True, "GOO"
    s.venom_eyes, s.venom_teeth, s.venom_split, s.venom_roar, s.venom_retract = True, True, False, False, True
    s.venom_retract_after, s.moment_at, s.shot_enable = 2.5, "FACE", False
    s.use_lock, s.lock_patterns, s.venom_hair = True, "*hair*;*髪*;*inner*", True
    s.base, s.target = base_root, target_root
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.34: built with the goo swallowing her hair")
    fps34_ = scene.render.fps / scene.render.fps_base
    when34_ = effect._symbiote_eye_frames(s, s.mask)
    back34_ = effect._retract_frames(s, s.mask)
    hairs34_ = swallow34_.hair_meshes(s.mask)
    dome34_ = swallow34_.skull(s.mask)
    check(bool(hairs34_) and all(ob_ in base.meshes for ob_ in hairs34_) and dome34_ is not None
          and when34_ is not None and back34_ is not None,
          "her hair (the old model's, locked) gets it, and the dome is made (%s)" % [ob_.name for ob_ in hairs34_])
    if hairs34_ and dome34_ is not None and when34_ is not None and back34_ is not None:
        ob34_ = hairs34_[0]
        mod34_ = ob34_.modifiers.get(swallow34_.NAME)
        hair_attr34_ = ob34_.data.attributes.get(ng33_.ATTR_HAIR)
        marked34_ = np.zeros(len(ob34_.data.vertices), dtype=np.float32)
        if hair_attr34_ is not None:
            hair_attr34_.data.foreach_get("value", marked34_)
        hair34_ = marked34_ > 0.5
        mats34_ = [sl_.material for sl_ in ob34_.material_slots if sl_.material is not None
                   and "hair" in sl_.material.name.lower()]
        check(mod34_ is not None and ob34_.modifiers[-1] == mod34_ and hair34_.any() and not hair34_.all()
              and mats34_ and all(m_.get(materials.P_SWALLOW) for m_ in mats34_)
              and not any(sl_.material.get(materials.P_SWALLOW) for sl_ in ob34_.material_slots
                          if sl_.material is not None and sl_.material not in mats34_),
              "the modifier last on her mesh, her hair's points marked (%d of %d), the goo coat on its materials only"
              % (int(hair34_.sum()), len(hair34_)))
        start34_ = when34_[0] - swallow34_.TIMES[0] * fps34_
        took34_ = swallow34_.TIMES[1] * fps34_
        out34_, out_n34_ = swallow34_.back_frames(when34_, back34_, fps34_)

        def hair_at34_(f_):
            """(world positions of the points with the swallow, without it, the dome's world place, its scale, the goo
            coat on them, which are her hair: as evaluated, the effect's own modifier before ours) at frame f_"""
            scene.frame_set(f_)
            bpy.context.view_layer.update()
            on_ = evaluated_positions(ob34_).astype(np.float64)
            deps_ = bpy.context.evaluated_depsgraph_get()
            ev_ = ob34_.evaluated_get(deps_)
            me_ = ev_.to_mesh()
            coat_ = None
            mark_ = np.zeros(len(me_.vertices), dtype=np.float64)
            try:
                a_ = me_.attributes.get(ng33_.ATTR_SWALLOW)
                if a_ is not None:
                    coat_ = np.zeros(len(a_.data), dtype=np.float64)
                    a_.data.foreach_get("value", coat_)
                h_ = me_.attributes.get(ng33_.ATTR_HAIR)
                if h_ is not None and h_.domain == "POINT":
                    h_.data.foreach_get("value", mark_)
            finally:
                ev_.to_mesh_clear()
            mod34_.show_viewport = False
            bpy.context.view_layer.update()
            off_ = evaluated_positions(ob34_).astype(np.float64)
            mod34_.show_viewport = True
            bpy.context.view_layer.update()
            mw_ = np.array(ob34_.matrix_world, dtype=np.float64)
            return (on_ @ mw_[:3, :3].T + mw_[:3, 3], off_ @ mw_[:3, :3].T + mw_[:3, 3],
                    np.array(dome34_.matrix_world.translation), dome34_.matrix_world.to_scale().x, coat_, mark_ > 0.5)

        eyes34_ = [arm33_.data.bones.get(n_) for n_ in ("目.L", "目.R")]
        size34_ = ((arm33_.matrix_world @ eyes34_[1].head_local - arm33_.matrix_world @ eyes34_[0].head_local).length
                   if all(eyes34_) else 0.1 * height)
        on34_, off34_, at34_, scale34_, coat34_, h34_ = hair_at34_(int(start34_) - 4)
        check(np.abs(on34_ - off34_).max() < 1e-4 * height and scale34_ < 0.01 and coat34_ is None,
              "before the goo comes: her hair as it was (%.2g), the dome not there (%.3f)" % (
                  np.abs(on34_ - off34_).max() / height, scale34_))
        on34_, off34_, at34_, scale34_, coat34_, h34_ = hair_at34_(int(start34_ + 0.4 * took34_))
        check(coat34_ is not None and h34_.any() and coat34_[h34_].max() > 0.9
              and (h34_.all() or coat34_[~h34_].max() < 1e-6),
              "the goo has her hair by its roots (coat up to %.2f), nothing else" % (
                  coat34_[h34_].max() if coat34_ is not None and h34_.any() else -1))
        on34_, off34_, at34_, scale34_, coat34_, h34_ = hair_at34_(int(start34_ + took34_) + 2)
        d34_ = np.linalg.norm(on34_[h34_] - at34_, axis=1) if h34_.any() else np.array([1e9])
        check(d34_.max() < (swallow34_.INSIDE + 0.05) * size34_ and abs(scale34_ - 1.0) < 1e-3
              and (h34_.all() or np.abs(on34_[~h34_] - off34_[~h34_]).max() < 1e-4 * height),
              "all of her hair reeled into her head (%.2f eye distances from its middle at most), the dome full size, "
              "nothing else moved" % (d34_.max() / size34_))
        on34_, off34_, at34_, scale34_, coat34_, h34_ = hair_at34_(int(out34_ + out_n34_) + 3)
        check(np.abs(on34_ - off34_).max() < 1e-4 * height and scale34_ < 0.01,
              "out again as the goo snaps back (%.2g), the dome gone (%.3f)" % (
                  np.abs(on34_ - off34_).max() / height, scale34_))
        # the dome: a closed egg round the middle of her head, riding on it, smaller where her face is
        dirs34_, _f34_ = swallow34_._directions()
        co34_ = np.zeros(len(dome34_.data.vertices) * 3)
        dome34_.data.vertices.foreach_get("co", co34_)
        r34_ = np.linalg.norm(co34_.reshape(-1, 3), axis=1) / size34_
        front34_ = r34_[dirs34_[:, 1] > 0.9].mean()
        back_r34_ = r34_[dirs34_[:, 1] < -0.9].mean()
        check(any(c_.type == "CHILD_OF" for c_ in dome34_.constraints) and dome34_.data.materials
              and dome34_.data.materials[0] == materials.ensure_goo_material() and front34_ < back_r34_
              and r34_.max() <= max(swallow34_.SKULL_HALF) + 1e-3,
              "the dome rides on her head, in the goo, inside her face in front (%.2f) and round at the back (%.2f)"
              % (front34_, back_r34_))
    # off: all of it gone
    s.venom_hair = False
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.34: built without swallowing her hair")
    check(not swallow34_.hair_meshes(s.mask) and swallow34_.skull(s.mask) is None
          and not any(ob_.modifiers.get(swallow34_.NAME) or ob_.data.attributes.get(ng33_.ATTR_HAIR)
                      for ob_ in base.meshes + target.meshes)
          and not any(sl_.material is not None and sl_.material.get(materials.P_SWALLOW)
                      for ob_ in base.meshes + target.meshes for sl_ in ob_.material_slots),
          "off: the modifier, the marks, the dome and the goo coat all gone")
    # her hair not locked: the new outfit's (in the goo) is swallowed, no goo coat needed on its material
    s.venom_hair, s.use_lock = True, False
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.34: built with her hair not locked")
    hairs34_ = swallow34_.hair_meshes(s.mask)
    check(bool(hairs34_) and all(ob_ in target.meshes for ob_ in hairs34_)
          and not any(sl_.material is not None and sl_.material.get(materials.P_SWALLOW)
                      for ob_ in hairs34_ for sl_ in ob_.material_slots),
          "not locked: the new outfit's hair is swallowed (%s), no goo coat spliced" % [o_.name for o_ in hairs34_])
    # remove: nothing of it left
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"}, "1.34: removed")
    check(not any(o_.get(swallow34_.P_SWALLOW) is not None for o_ in bpy.data.objects)
          and not any(ob_.modifiers.get(swallow34_.NAME) or ob_.data.attributes.get(ng33_.ATTR_HAIR)
                      for ob_ in base.meshes + target.meshes),
          "removed: no dome, modifier or marks left")
    check(not draw_panels(bpy.context), "panels draw with the 1.34 options")
    for key_, value_ in saved34_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.34 checks")

    # --- 1.35: as the goo snaps back it leaves strands of goo stretched between her limbs' far ends and its edge,
    # thinning, snapping, their free ends flying back to it
    saved35_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    s.trigger, s.finale, s.beat_sync, s.time_warp, s.warp_effect = "NONE", False, False, "NONE", False
    s.impact_enable, s.body_grow, s.surface_prelude, s.venom_back, s.venom_inertia = False, 0.0, 0.0, 0, 0.0
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "ORIGIN", "GROW", "SHRINK", "LINEAR"
    s.layer_width, s.layer_stay, s.edge_glow, s.frame_start, s.frame_end = 0.3 * height, False, False, 40, 160
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style = True, "VEINS", True, "GOO"
    s.venom_eyes, s.venom_split, s.venom_roar, s.venom_retract, s.venom_retract_after = True, False, False, True, 1.0
    s.moment_at, s.shot_enable, s.venom_hair = "FACE", False, False
    s.base, s.target = base_root, target_root
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.35: built snapping back")
    when35_ = effect._retract_frames(s, s.mask)
    body35_ = max(target.meshes, key=lambda m_: len(m_.data.vertices))
    mod35_ = next((m_ for m_ in body35_.modifiers if m_.type == "NODES" and m_.node_group is not None
                   and m_.node_group.name == ng33_.TARGET_GROUP), None)
    ids35_ = ng33_.input_identifiers(mod35_.node_group) if mod35_ is not None else {}
    if when35_ is not None and ids35_.get("Retract Strands") is not None:
        strands35_ = float(mod35_[ids35_["Retract Strands"]])

        def strand_points35_(f_, on_=True):
            """(points of the evaluated body carrying a strand's root, their roots) at frame f_ (with the strands, or
            without)"""
            mod35_[ids35_["Retract Strands"]] = strands35_ if on_ else 0.0
            body35_.update_tag()
            scene.frame_set(f_)
            bpy.context.view_layer.update()
            ev_ = body35_.evaluated_get(bpy.context.evaluated_depsgraph_get())
            me_ = ev_.to_mesh()
            try:
                a_ = me_.attributes.get("mmdd_sr")
                roots_ = np.zeros(0)
                if a_ is not None and len(a_.data):
                    roots_ = np.zeros(len(a_.data) * 3)
                    a_.data.foreach_get("vector", roots_)
                    roots_ = roots_.reshape(-1, 3)
                n_ = int((np.abs(roots_).sum(axis=1) > 0).sum()) if len(roots_) else 0
                return n_, len(me_.vertices)
            finally:
                ev_.to_mesh_clear()

        mid35_ = int(when35_[0] + 0.55 * when35_[1])
        with35_, all35_ = strand_points35_(mid35_)
        without35_, none35_ = strand_points35_(mid35_, False)
        before35_, _b35 = strand_points35_(int(when35_[0]) - 2)
        after35_, _a35 = strand_points35_(int(when35_[0] + when35_[1] + ng33_.SNAP_STRANDS[3]) + 3)
        mod35_[ids35_["Retract Strands"]] = strands35_
        body35_.update_tag()
        check(strands35_ > 0.0 and with35_ > 0 and all35_ > none35_ and without35_ == 0 and before35_ == 0
              and after35_ == 0,
              "strands stretched from her far ends half way in (%d points; %d more than without), none before it "
              "snaps back nor once it is all in" % (with35_, all35_ - none35_))
        # Snaps Back off: none asked for
        s.venom_retract = False
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.35: built not snapping back")
        mod35_ = next((m_ for m_ in body35_.modifiers if m_.type == "NODES" and m_.node_group is not None
                       and m_.node_group.name == ng33_.TARGET_GROUP), None)  # (a build makes our modifier again: the
        # one held from before is gone, and reading it crashes Blender 3.6)
        ids35_ = ng33_.input_identifiers(mod35_.node_group) if mod35_ is not None else {}
        check(mod35_ is not None and float(mod35_[ids35_["Retract Strands"]]) == 0.0, "not snapping back: no strands")
    else:
        check(False, "1.35: snapping back with strands (%s, %s)" % (when35_, sorted(ids35_)[:3]))
    for key_, value_ in saved35_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.35 checks")

    # --- 1.36: the new outfit is another creature dancing on a skeleton of its own (Follow Old Armature off here: the
    # two test models share their bones): its pose sized to the old model by their head bones about the point under
    # her hips (no object scaled), a front of its own paced by the old model's, the moment as the goo leaves its face,
    # then it rises and roars, her tendrils sucked back in as the last of her goes; all of it put back by remove
    from mmd_disperse import become as become36_

    saved36_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    arm36_ = target.armature
    scale_was36_ = tuple(arm36_.scale)
    arm36_.scale = tuple(v * 1.25 for v in scale_was36_)  # (the creature a quarter bigger than her)
    bpy.context.view_layer.update()
    s.trigger, s.finale, s.beat_sync, s.time_warp, s.warp_effect = "NONE", False, False, "NONE", False
    s.impact_enable, s.body_grow, s.surface_prelude, s.venom_back, s.venom_inertia = False, 0.0, 0.0, 0, 0.0
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "LIMBS", "GROW", "SHRINK", "LINEAR"
    s.layer_width, s.layer_stay, s.edge_glow, s.frame_start, s.frame_end = 0.3 * height, False, False, 40, 160
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style = True, "VEINS", True, "GOO"
    s.venom_eyes, s.venom_split, s.venom_roar, s.venom_retract, s.venom_hair = False, False, False, False, False
    s.moment_at, s.shot_enable, s.use_lock, s.follow_base = "FACE", False, False, False
    s.become_fit, s.become_rise, s.become_rise_time, s.become_roar, s.venom_roar_time = True, 1.3, 0.5, True, 1.0
    s.base, s.target = base_root, target_root
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.36: built with the new outfit on its own skeleton")
    fps36_ = scene.render.fps / scene.render.fps_base
    mask36_ = s.mask
    moment36_ = mask36_.get(effect.P_MOMENT, -1)
    roots36_ = [pb_ for pb_ in arm36_.pose.bones if pb_.parent is None]
    head36_ = next(n_ for n_ in ("頭", "head", "Head") if n_ in arm36_.pose.bones)
    hips36_ = next(n_ for n_ in become36_.HIPS if n_ in base.armature.pose.bones)

    def size_empty36_():
        return next(iter(become36_.empties(s.mask, become36_.SIZE)), None)

    def sized36_():
        """the root bones of the creature that carry our size constraint"""
        return [pb_.name for pb_ in roots36_ if any(c_.name == become36_.SIZE and c_.target == size_empty36_()
                                                    for c_ in pb_.constraints)]

    def spot36_(frame_, mute_):
        """where the creature's head bone is in the world at `frame_` (with our size constraints muted: its own size),
        where her hips are, and the size the empty gives then"""
        for pb_ in roots36_:
            for c_ in pb_.constraints:
                if c_.name == become36_.SIZE:
                    c_.mute = mute_
        scene.frame_set(int(frame_))
        bpy.context.view_layer.update()
        empty_ = size_empty36_()
        size_ = empty_.matrix_world.to_scale().x if empty_ is not None else 1.0
        return (np.array(arm36_.matrix_world @ arm36_.pose.bones[head36_].head),
                np.array(base.armature.matrix_world @ base.armature.pose.bones[hips36_].head), size_)

    def sized_right36_(frame_):
        """(the size the empty gives at `frame_`, how far the creature's head is from where that size about the point
        on the floor under her hips puts it)"""
        own_, _hips, _size = spot36_(frame_, True)
        now_, hips_, size_ = spot36_(frame_, False)
        floor_ = np.array((hips_[0], hips_[1], arm36_.matrix_world.translation.z))
        return size_, float(np.linalg.norm(now_ - (floor_ + size_ * (own_ - floor_))))

    check(bool(mask36_.get(effect.P_OWN)) and become36_.armatures(mask36_) == [arm36_] and moment36_ >= 0
          and abs(become36_.factor(s, base, target) - 0.8) < 2e-3 and size_empty36_() is not None
          and len(sized36_()) == len(roots36_) > 0
          and all(abs(v_ - w_) < 1e-6 for v_, w_ in zip(arm36_.delta_scale, (1.0, 1.0, 1.0)))
          and all(abs(v_ - 1.25 * w_) < 1e-6 for v_, w_ in zip(arm36_.scale, scale_was36_)),
          "a skeleton of its own: its %d root bones multiplied by the size empty (fit x%.3f), no object scaled"
          % (len(roots36_), become36_.factor(s, base, target)))
    if moment36_ >= 0 and size_empty36_() is not None:
        before36_, after36_ = sized_right36_(moment36_ - 6), sized_right36_(moment36_ + 0.5 * fps36_ + 3)
        check(abs(before36_[0] - 0.8) < 2e-3 and before36_[1] < 2e-3 * height
              and abs(after36_[0] - 0.8 * 1.3) < 5e-3 and after36_[1] < 2e-3 * height,
              "sized to her about the point under her hips (x%.3f, head %.4f off), then it rises to x%.3f (head %.4f "
              "off)" % (before36_[0], before36_[1], after36_[0], after36_[1]))
    else:
        check(False, "1.36: a moment and a size empty")

    def arrival_at36_(model_, bone_names_):
        """the arrival distance (world) of the vertex of `model_` nearest to the first of the bones it has"""
        bone_ = next((model_.armature.data.bones[n_] for n_ in bone_names_ if n_ in model_.armature.data.bones), None)
        if bone_ is None:
            return None
        spot_ = np.array(model_.armature.matrix_world @ bone_.head_local)
        best_ = None
        for ob_ in model_.meshes:
            attr_ = ob_.data.attributes.get(ATTR_ARRIVAL)
            if attr_ is None or not len(ob_.data.vertices):
                continue
            v_ = np.zeros(len(attr_.data))
            attr_.data.foreach_get("value", v_)
            d_ = np.linalg.norm(rest_points_world(ob_) - spot_, axis=1)
            k_ = int(d_.argmin())
            if best_ is None or d_[k_] < best_[0]:
                best_ = (float(d_[k_]), float(v_[k_]) * effect._object_scale(ob_))
        return best_[1] if best_ else None

    # (1.36.1) the pace is the median of the far marks' ratios: one mark on another part of one body (an MMD centre
    # bone at her knees, at its hips) does not pull it; the hands and feet (reached at once on both) say nothing
    check(abs(effect.pace_factor([(8.0, 8.4), (7.6, 8.0), (3.6, 8.6), (0.2, 0.1), (0.1, 0.3)]) - 7.6 / 8.0) < 1e-9
          and effect.pace_factor([(0.2, 0.1)]) == 2.0 and effect.pace_factor([]) == 1.0,
          "the pace: the median of the far marks' ratios (%.3f; an odd mark does not pull it)"
          % effect.pace_factor([(8.0, 8.4), (7.6, 8.0), (3.6, 8.6), (0.2, 0.1), (0.1, 0.3)]))
    heads36_ = [arrival_at36_(m_, ("頭", "head", "Head")) for m_ in (base, target)]
    hands36_ = [arrival_at36_(m_, ("手首.L", "左手首")) for m_ in (base, target)]
    check(None not in heads36_ and None not in hands36_ and abs(heads36_[0] - heads36_[1]) < 0.15 * heads36_[0]
          and max(hands36_) < 0.2 * min(heads36_),
          "a front of its own from its own hands, paced by the old model's (at the heads %.2f and %.2f, at the hands "
          "%.2f and %.2f)" % (heads36_[0], heads36_[1], hands36_[0], hands36_[1]))
    # nothing of hers is left once the front is over her head, and her tendrils are sucked back in from there
    last36_ = 0.0
    for ob_ in base.meshes:
        attr_ = ob_.data.attributes.get(ATTR_ARRIVAL)
        v_ = np.zeros(len(attr_.data))
        attr_.data.foreach_get("value", v_)
        last36_ = max(last36_, float(v_.max()) * effect._object_scale(ob_))
    gone36_ = float(mask36_.get(effect.P_GONE, -1.0))
    owner36_ = next((ob_ for ob_ in base.meshes if venom.skeleton(ob_) is not None), None)
    retract36_ = None
    if owner36_ is not None:
        mod_ = our_modifiers(owner36_)[0]
        ids_ = input_identifiers(mod_.node_group)
        retract36_ = (mod_[ids_["Retract At"]], mod_[ids_["Retract Frames"]])
    check(gone36_ > 0.0 and abs(last36_ - gone36_) < 1e-3 * height and gone36_ < heads36_[0] + 0.2 * height
          and retract36_ is not None and abs(retract36_[0] - effect._frame_at(mask36_, gone36_)) < 0.51
          and retract36_[1] >= 2.0,
          "all of her gone %.2f past her head (the last of her at %.2f), her tendrils sucked back in from frame %.1f "
          "over %.1f" % (gone36_ - heads36_[0], last36_, retract36_[0] if retract36_ else -1.0,
                         retract36_[1] if retract36_ else -1.0))
    # the moment as the goo leaves its face; a face without eye bones is guessed about where the eyes are
    when36_ = effect._symbiote_eye_frames(s, mask36_)
    face36_ = next((effect._face_guess(ob_) for ob_ in target.meshes if effect._face_guess(ob_) is not None), None)
    eyes36_ = next((effect._symbiote_eyes(ob_, s) for ob_ in target.meshes
                    if effect._face_guess(ob_) is not None and effect._symbiote_eyes(ob_, s) is not None), None)
    off36_ = -1.0
    if face36_ is not None and eyes36_ is not None:
        off36_ = ((Vector(face36_[0]) + Vector(face36_[1])) / 2.0 - (Vector(eyes36_[0]) + Vector(eyes36_[1])) / 2.0
                  ).length / eyes36_[3]
    check(bool(mask36_.get(effect.P_AT_FACE)) and when36_ is not None and when36_[1] > when36_[0] + 1.0
          and abs(moment36_ - when36_[1]) <= 1.0 and off36_ < 1.2,
          "the moment as the goo leaves its face (frame %d; it covers it at %.1f); a face without eye bones guessed "
          "%.2f eye distances from her eyes" % (moment36_, when36_[0] if when36_ else -1.0, off36_))
    # it roars
    if moment36_ >= 0:
        tilt36_ = next(iter(become36_.empties(mask36_, become36_.TILT)), None)
        start36_, end36_ = become36_.roar_frames(s, moment36_, fps36_)
        scene.frame_set(int((start36_ + end36_) / 2.0))
        bpy.context.view_layer.update()
        turned36_ = abs(tilt36_.rotation_euler.x) if tilt36_ is not None else 0.0
        tongue36_ = become36_.tongue_bones(arm36_)
        lashing36_ = max((abs(pb_.rotation_euler.x) + abs(pb_.rotation_euler.z) for pb_ in tongue36_), default=0.0)
        necks36_ = [c_.name for pb_ in arm36_.pose.bones for c_ in pb_.constraints if c_.name == become36_.TILT]
        check(turned36_ > 0.3 and len(necks36_) == 1 and (not tongue36_ or lashing36_ > 0.01),
              "it roars: its head back %.2f rad, its tongue's %d bones lashing (%.3f)"
              % (turned36_, len(tongue36_), lashing36_))
        s.become_roar, s.become_rise = False, 1.0
        still36_ = sized_right36_(moment36_ + 0.5 * fps36_ + 3)
        check(not become36_.empties(s.mask, become36_.TILT)
              and not any(c_.name == become36_.TILT for pb_ in arm36_.pose.bones for c_ in pb_.constraints)
              and abs(still36_[0] - 0.8) < 2e-3 and still36_[1] < 2e-3 * height
              and all(pb_.rotation_mode == "QUATERNION" for pb_ in tongue36_),
              "roar and rise off: its neck and tongue free, its size as fitted (x%.3f)" % still36_[0])
        s.become_fit = False
        check(not become36_.empties(s.mask) and not sized36_()
              and not any(c_.name.startswith(become36_.CONSTRAINT) for pb_ in arm36_.pose.bones
                          for c_ in pb_.constraints), "fit off too: its own size, nothing on its bones")
        s.become_fit = True
        check(len(sized36_()) == len(roots36_), "fit on again: its root bones sized")
    else:
        check(False, "1.36: a moment for the rise and the roar")
    # following the old skeleton again: nothing of it
    s.follow_base, s.become_roar, s.become_rise = True, True, 1.3
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.36: built following the old armature again")
    check(not s.mask.get(effect.P_OWN) and not become36_.armatures(s.mask) and not become36_.empties(s.mask)
          and effect.P_GONE not in s.mask
          and not any(c_.name.startswith(become36_.CONSTRAINT) for pb_ in arm36_.pose.bones
                      for c_ in pb_.constraints)
          and not any(ob_.type == "EMPTY" and ob_.get(become36_.P_BECOME) is not None for ob_ in bpy.data.objects),
          "following the old armature: no fit, no rise, no roar")
    s.follow_base = False
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.36: built on its own skeleton once more")
    check(len(sized36_()) == len(roots36_) and bool(become36_.empties(s.mask, become36_.TILT)),
          "on its own skeleton once more: sized, roaring")
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"}, "1.36: removed")
    check(become36_.P_BECOME not in arm36_ and become36_.P_TONGUE not in arm36_
          and not any(c_.name.startswith(become36_.CONSTRAINT) for pb_ in arm36_.pose.bones
                      for c_ in pb_.constraints)
          and not any(ob_.name.startswith(become36_.CONSTRAINT) for ob_ in bpy.data.objects)
          and all(pb_.rotation_mode == "QUATERNION" for pb_ in become36_.tongue_bones(arm36_)),
          "removed: its bones, its neck and its tongue as they were, our empties gone")
    check(not draw_panels(bpy.context), "panels draw with the 1.36 options")
    arm36_.scale = scale_was36_
    bpy.context.view_layer.update()
    for key_, value_ in saved36_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.36 checks")

    # --- 1.37: Evil Eyes: the eyes among a head's bright patches (a made-up head), the drawn eyes turning evil from
    # the big moment, a new model's own eyes found in its texture and coloured, all of it off again
    from mmd_disperse import evil as evil37_

    saved37_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    # a head facing -Y: a 41 x 41 grid across (X) and up (Z), dark; two white patches up top, a row of six small white
    # teeth low down (mirrored pairs too), a light patch with colour in it (skin)
    n37_ = 41
    gx37_, gz37_ = np.meshgrid(np.linspace(-10.0, 10.0, n37_), np.linspace(0.0, 20.0, n37_))
    co37_ = np.stack([gx37_.ravel(), np.zeros(n37_ * n37_), gz37_.ravel()], axis=1)
    grid37_ = np.arange(n37_ * n37_).reshape(n37_, n37_)
    edges37_ = np.concatenate([np.stack([grid37_[:, :-1].ravel(), grid37_[:, 1:].ravel()], 1),
                               np.stack([grid37_[:-1, :].ravel(), grid37_[1:, :].ravel()], 1)])
    head37_ = np.ones(n37_ * n37_, dtype=bool)

    def head_texture37_(eyes_, teeth_, skin_, visor_=False):
        lum_, sat_ = np.full(n37_ * n37_, 0.1), np.zeros(n37_ * n37_)
        for cx_ in ((-4.0, 4.0) if eyes_ else ()):
            lum_[(co37_[:, 0] - cx_) ** 2 + (co37_[:, 2] - 15.0) ** 2 <= 1.6 ** 2] = 0.9
        for cx_ in ((-5.0, -3.0, -1.0, 1.0, 3.0, 5.0) if teeth_ else ()):
            lum_[(np.abs(co37_[:, 0] - cx_) <= 0.5) & (np.abs(co37_[:, 2] - 6.0) <= 0.5)] = 0.95
        if skin_:
            skin = (np.abs(co37_[:, 0]) <= 6.0) & (np.abs(co37_[:, 2] - 11.0) <= 1.0)
            lum_[skin], sat_[skin] = 0.85, 0.45
        if visor_:
            lum_[(np.abs(co37_[:, 0]) <= 5.0) & (np.abs(co37_[:, 2] - 15.0) <= 1.0)] = 0.9
        return lum_, sat_

    pair37_ = evil37_.eye_patches(co37_, *head_texture37_(True, True, True), head37_, edges37_)
    none37_ = [evil37_.eye_patches(co37_, *head_texture37_(*flags_), head37_, edges37_)
               for flags_ in ((False, True, True), (False, False, False))]
    visor37_ = evil37_.eye_patches(co37_, *head_texture37_(False, True, False, True), head37_, edges37_)
    check(len(pair37_) == 2 and np.allclose(pair37_[0][0], (-4.0, 0.0, 15.0), atol=1e-6)
          and np.allclose(pair37_[1][0], (4.0, 0.0, 15.0), atol=1e-6)
          and abs(pair37_[0][1][0] - 1.5 * evil37_.MARGIN) < 1e-6 and none37_ == [[], []]
          and len(visor37_) == 1 and np.allclose(visor37_[0][0], (0.0, 0.0, 15.0), atol=1e-6),
          "evil eyes: the white pair high on a head found, not its teeth nor its skin; none without them; a visor as "
          "one (%s)" % [tuple(round(float(v_), 2) for v_ in m_) for m_, _h in pair37_])

    # the drawn eyes (the symbiote's face on the goo coat) turn evil from the big moment
    s.base, s.target = base_root, target_root
    presets.apply(s, "VENOM_CLASSIC")
    check(s.venom_evil_eyes and all(values_.get("venom_evil_eyes") for key_, _l, _d, values_ in presets.PRESETS
                                    if key_ in ("VENOM_CLASSIC", "VENOM_SNAP", "VENOM_BECOME")),
          "the symbiote's three film presets turn Evil Eyes on")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.venom_evil_eyes, s.venom_evil_color, s.venom_evil_glow = True, (0.2, 1.0, 0.1), 5.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.37: built the symbiote with Evil Eyes")
    fps37_ = scene.render.fps / scene.render.fps_base
    moment37_ = s.mask.get(effect.P_MOMENT, -1)
    drawn37_ = [mat_ for ob_ in target.meshes for mat_ in (sl_.material for sl_ in ob_.material_slots)
                if mat_ is not None and mat_.node_tree is not None
                and mat_.node_tree.nodes.get(materials.LAYER + " Evil Spread") is not None
                and abs(mat_.node_tree.nodes[materials.LAYER + " Eye Size"].outputs[0].default_value - 1.0) > 1e-9]

    def turned37_(mat_, frame_):
        scene.frame_set(int(frame_))
        nodes_ = mat_.node_tree.nodes
        return (nodes_[materials.LAYER + " Evil Spread"].outputs[0].default_value,
                nodes_[materials.LAYER + " Evil Glow"].outputs[0].default_value)

    if moment37_ >= 0 and drawn37_:
        start37_ = moment37_ + evil37_.AFTER * fps37_
        before37_ = turned37_(drawn37_[0], moment37_ - 3)
        after37_ = turned37_(drawn37_[0], start37_ + evil37_.SPREAD * fps37_ + 2)
        tint37_ = tuple(drawn37_[0].node_tree.nodes[materials.LAYER + " Evil Color"].outputs[0].default_value)[:3]
        check(before37_ == (0.0, 0.0) and abs(after37_[0] - materials.EVIL_REACH) < 1e-3
              and 5.0 * (1 - evil37_.PULSE[0]) - 1e-3 <= after37_[1] <= 5.0 * (1 + evil37_.PULSE[0]) + 1e-3
              and np.allclose(tint37_, (0.2, 1.0, 0.1), atol=1e-6),
              "the drawn eyes turn from the big moment (frame %d): spread %.2f -> %.2f, glow %.2f -> %.2f, %d "
              "materials" % (moment37_, before37_[0], after37_[0], before37_[1], after37_[1], len(drawn37_)))
        s.venom_evil_eyes = False
        check(turned37_(drawn37_[0], start37_ + evil37_.SPREAD * fps37_ + 2) == (0.0, 0.0),
              "Evil Eyes off: the drawn eyes stay white")
    else:
        check(False, "1.37: a big moment (%d) and drawn eyes (%d materials)" % (moment37_, len(drawn37_)))

    # a new model's own eyes (Becomes Another Model): found in its texture, coloured under the goo coat
    s.venom_evil_eyes, s.follow_base, s.use_lock, s.venom_eyes, s.moment_at = True, False, False, False, "FACE"
    s.become_fit, s.become_rise, s.become_roar = True, 1.3, True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.37: built the new outfit on its own skeleton, Evil Eyes on")

    def evil_mats37_():
        return {mat_.name for ob_ in target.meshes for mat_ in (sl_.material for sl_ in ob_.material_slots)
                if mat_ is not None and mat_.get(materials.P_EVIL)}

    found37_ = {ob_.name: evil37_.creature_eyes(ob_) for ob_ in target.meshes}
    wanted37_ = {ob_.data.materials[k_].name for ob_ in target.meshes for k_ in found37_[ob_.name][1]
                 if found37_[ob_.name][0]}
    under37_ = True
    for name_ in wanted37_:
        mat_ = bpy.data.materials[name_]
        for out_ in [n_ for n_ in mat_.node_tree.nodes if n_.bl_idname == "ShaderNodeOutputMaterial"
                     and n_.inputs["Surface"].links]:
            chain_ = []
            sock_ = out_.inputs["Surface"]
            while sock_.links:
                node_ = sock_.links[0].from_node
                place_ = materials._place(node_)
                if place_ is None:
                    break
                chain_.append(node_.name)
                sock_ = node_.inputs[place_[1]]
            evil_at_ = next((k_ for k_, n_ in enumerate(chain_) if n_.startswith(materials.EVIL)), None)
            layer_at_ = next((k_ for k_, n_ in enumerate(chain_) if n_.startswith(materials.LAYER)), None)
            under37_ = under37_ and evil_at_ is not None and (layer_at_ is None or layer_at_ < evil_at_)
    check(evil_mats37_() == wanted37_ and under37_ and s.mask.get(effect.P_OWN),
          "a new model's own eyes coloured where found, under the goo coat (%d pair(s) on %s)"
          % (sum(len(f_[0]) for f_ in found37_.values()), sorted(wanted37_)))
    s.venom_evil_eyes = False
    check(not evil_mats37_(), "Evil Eyes off: none of its materials coloured")
    s.venom_evil_eyes = True
    check(evil_mats37_() == wanted37_, "Evil Eyes on again")
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not evil_mats37_()
          and not any(mat_.node_tree.nodes.get(materials.LAYER + " Evil Spread") is not None
                      for ob_ in target.meshes for mat_ in (sl_.material for sl_ in ob_.material_slots)
                      if mat_ is not None and mat_.node_tree is not None),
          "1.37: removed, no evil eyes left")
    check(not draw_panels(bpy.context), "panels draw with the 1.37 options")
    for key_, value_ in saved37_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.37 checks")

    # --- 1.38: Swells Out of Her (a new creature on a skeleton of its own comes out of her: each of its points from
    # where the same part of her is, laid on her skeleton bone by bone and moved by her armature, to its own place
    # within Swell Width behind the edge) and Evil Eye Light (a lamp in front of each evil eye, carried by the head
    # bone, lit as they turn)
    from mmd_disperse import evil as evil38_
    from mmd_disperse import swell as swell38_

    saved38_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    # the bones and the box fit: a D twin either way; a point laid from the creature's bone's frame and box into hers,
    # one on two bones blended, one on none by the fallback; each point's heaviest bone
    turn38_ = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])  # (columns: across, along, ahead)
    laid38_ = swell38_.lay(np.array([(1.0, 3.0, 0.0), (1.0, 3.0, 0.0), (5.0, 5.0, 5.0)]), np.array([0, 1, 1]),
                           np.array([0, 0, 1]), np.array([1.0, 0.5, 0.5]), 3, np.zeros((2, 3)),
                           np.stack([np.eye(3), np.eye(3)]), np.array([(10.0, 0.0, 0.0), (10.0, 0.0, 0.0)]),
                           np.stack([turn38_, np.eye(3)]), np.array([(0.0, 1.0, 0.0), (0.0, 1.0, 0.0)]),
                           np.array([(0.0, 0.5, 0.0), (0.0, 0.5, 0.0)]), np.array([(0.5, 0.25, 0.5), (1.0, 1.0, 1.0)]),
                           lambda p_: p_ * 0.0 - 1.0)
    check(swell38_.twins("足D.L") == ("足D.L", "足.L") and swell38_.twins("左足") == ("左足", "左足D")
          and np.allclose(laid38_, [(9.0, 0.5, 0.0), (10.0, 1.5, 0.0), (-1.0, -1.0, -1.0)], atol=1e-9)
          and swell38_.dominant(np.array([0, 0, 1]), np.array([3, 5, 7]), np.array([0.2, 0.8, 1.0]), 3).tolist()
          == [5, 7, -1],
          "swell: a D twin either way; a point laid from the creature's bone's frame and box into hers, one on two "
          "bones blended, one on none by the fallback; each point's heaviest bone")

    # a new creature on a skeleton of its own (the 1.36 set-up: a quarter bigger, here not fitted to her: it swells
    # out of her and over to where it stands)
    arm38_ = target.armature
    scale_was38_ = tuple(arm38_.scale)
    arm38_.scale = tuple(v_ * 1.25 for v_ in scale_was38_)
    bpy.context.view_layer.update()
    s.trigger, s.finale, s.beat_sync, s.time_warp, s.warp_effect = "NONE", False, False, "NONE", False
    s.impact_enable, s.body_grow, s.surface_prelude, s.venom_back, s.venom_inertia = False, 0.0, 0.0, 0, 0.0
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "LIMBS", "GROW", "SHRINK", "LINEAR"
    s.layer_width, s.layer_stay, s.edge_glow, s.frame_start, s.frame_end = 0.3 * height, False, False, 40, 160
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style = False, "VEINS", True, "GOO"
    s.venom_eyes, s.venom_split, s.venom_roar, s.venom_retract, s.venom_hair = False, False, False, False, False
    s.moment_at, s.shot_enable, s.use_lock, s.follow_base = "FACE", False, False, False
    s.become_fit, s.become_rise, s.become_roar, s.venom_evil_eyes = False, 1.0, False, False
    s.become_swell, s.wire_enable = True, False  # (the hex wire along the edge would outnumber the body's points)
    s.base, s.target = base_root, target_root
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.38: built the new outfit on its own skeleton, swelling")
    width38_ = s.become_swell_width  # (sized to the measured model as the build sizes everything: here the creature)
    mask38_ = s.mask
    meshes38_ = [ob_ for ob_ in target.meshes if any(m_.type == "ARMATURE" and m_.object == arm38_
                                                     for m_ in ob_.modifiers)]
    by_for38_ = {c_.get(swell38_.P_FOR): c_ for c_ in swell38_.copies(mask38_)}

    def inputs38_(ob_):
        mod_ = our_modifiers(ob_)[0]
        ids_ = input_identifiers(mod_.node_group)
        return mod_[ids_["Swell Object"]], mod_[ids_["Swell Width"]] * effect._object_scale(ob_)

    mapped38_ = swell38_.bone_map(arm38_, base.armature)
    own38_ = sum(1 for k_, v_ in mapped38_.items() if k_ == v_[0] == v_[1])
    made38_ = bool(meshes38_) and sorted(by_for38_) == sorted(ob_.name for ob_ in meshes38_)
    copied38_ = all(len(c_.data.vertices) == len(bpy.data.objects[name_].data.vertices) and c_.parent == base.armature
                    and c_.hide_render and not c_.data.polygons and not resolve(base_root).meshes.count(c_)
                    and any(m_.type == "ARMATURE" and m_.object == base.armature for m_ in c_.modifiers)
                    for name_, c_ in by_for38_.items())
    given38_ = all(inputs38_(ob_)[0] == by_for38_.get(ob_.name) and abs(inputs38_(ob_)[1] - width38_) < 1e-4 * height
                   for ob_ in meshes38_)
    check(bool(mask38_.get(effect.P_OWN)) and made38_ and copied38_ and given38_ and width38_ > 0.0
          and own38_ >= 0.9 * len(mapped38_) > 0,
          "a copy of each of its %d meshes on her armature, points only, not one of her meshes (%s %s), given to its "
          "modifier (%s, Swell Width %.2f); %d of its %d bones each to her own of its name"
          % (len(meshes38_), made38_, copied38_, given38_, width38_, own38_, len(mapped38_)))

    def world38_(ob_):
        dg_ = bpy.context.evaluated_depsgraph_get()
        ev_ = ob_.evaluated_get(dg_)
        m_ = ev_.to_mesh()
        co_ = np.empty(len(m_.vertices) * 3)
        m_.vertices.foreach_get("co", co_)
        w_ = np.array(ob_.matrix_world)
        out_ = co_.reshape(-1, 3) @ w_[:3, :3].T + w_[:3, 3]
        ev_.to_mesh_clear()
        return out_

    # the copy lies on her as she dances (before the front sets off: all of her there)
    main38_ = max(meshes38_, key=lambda ob_: len(ob_.data.vertices)) if meshes38_ else None
    scene.frame_set(s.frame_start - 10)
    bpy.context.view_layer.update()
    her38_ = np.concatenate([world38_(ob_) for ob_ in base.meshes])
    tree38_ = KDTree(len(her38_))
    for i_, p_ in enumerate(her38_):
        tree38_.insert(p_, i_)
    tree38_.balance()
    fit38_ = (world38_(by_for38_[main38_.name]) if main38_ is not None and main38_.name in by_for38_
              else np.zeros((1, 3)))
    near38_ = np.array([tree38_.find(p_)[2] for p_ in fit38_[::5]])
    check(float(np.median(near38_)) < 0.02 * height,
          "the copy lies on her as she dances, though the creature is a quarter bigger and stands aside (half its "
          "points within %.3f of her height of her)" % (float(np.median(near38_)) / height))

    def body38_(frame_):
        scene.frame_set(int(frame_))
        bpy.context.view_layer.update()
        return world38_(main38_)

    # mid-way the same points show with it on and off: those the edge has long passed at their places, those it has
    # just reached on her (on the copy), between them on their way
    done38_ = mask38_.get(effect.P_MOMENT, -1)  # (by the big moment all of it is out)
    mid38_ = (s.frame_start + int(done38_)) // 2 if done38_ >= 0 else (s.frame_start + s.frame_end) // 2
    on38_ = body38_(mid38_)
    copy38_ = world38_(by_for38_[main38_.name])
    s.become_swell = False
    off38_ = body38_(mid38_)
    gone38_ = not swell38_.copies(s.mask) and all(inputs38_(ob_)[1] == 0.0 for ob_ in meshes38_)
    same38_ = len(on38_) == len(off38_) and len(on38_) > 0
    moved38_ = np.linalg.norm(on38_ - off38_, axis=1) if same38_ else np.zeros(1)
    tree_copy38_ = KDTree(len(copy38_))
    for i_, p_ in enumerate(copy38_):
        tree_copy38_.insert(p_, i_)
    tree_copy38_.balance()
    on_her38_ = np.array([tree_copy38_.find(p_)[2] for p_ in on38_]) if same38_ else np.full(1, 1e9)
    # (a wide band: mid-way most of what the front has shown is on its way; those it has just reached are on her, far
    # from where they are going)
    check(same38_ and gone38_ and (moved38_ > 0.05 * height).mean() > 0.3
          and ((on_her38_ < 0.05 * height) & (moved38_ > 0.2 * height)).mean() > 0.005,
          "mid-way (frame %d) the same %d points with it on and off (its mesh %d): %.0f%% on their way (up to %.2f of "
          "her height off), %.1f%% still on her and far from their places; off: no copies, Swell Width 0"
          % (mid38_, len(on38_), len(main38_.data.vertices), 100.0 * (moved38_ > 0.05 * height).mean(),
             float(moved38_.max()) / height, 100.0 * ((on_her38_ < 0.05 * height) & (moved38_ > 0.2 * height)).mean()))
    s.become_swell = True
    mod38_ = our_modifiers(main38_)[0]
    ids38_ = input_identifiers(mod38_.node_group)
    swell_done38_ = mod38_[ids38_["Swell Done"]] * effect._object_scale(main38_)
    then38_ = [body38_(done38_ + k_) if done38_ >= 0 else np.zeros((0, 3)) for k_ in (1, 3)]
    radius38_ = [effect._scale_curves(s.mask)[0].evaluate(int(done38_ + k_)) for k_ in (1, 3)]
    end38_ = body38_(s.frame_end + 20)
    s.become_swell = False
    then_off38_ = [body38_(done38_ + k_) if done38_ >= 0 else np.zeros((0, 3)) for k_ in (1, 3)]
    end_off38_ = body38_(s.frame_end + 20)
    s.become_swell = True
    again38_ = len(swell38_.copies(s.mask)) == len(meshes38_)

    def apart38_(a_, b_):
        return float(np.abs(a_ - b_).max()) / height if len(a_) == len(b_) and len(a_) else 1e9

    def off_count38_(a_, b_):
        return int((np.abs(a_ - b_).max(axis=1) > 1e-4 * height).sum()) if len(a_) == len(b_) and len(a_) else -1

    check(done38_ >= 0 and apart38_(then38_[0], then_off38_[0]) < 1e-4 and apart38_(end38_, end_off38_) < 1e-4
          and again38_,
          "by the big moment (frame %.2f, Swell Done %.3f; the mask %.3f and %.3f a frame and three after) every point "
          "is at its own place (%.6f off, %d points; three frames on %.6f, %d; at the end %.6f); on again: its copies "
          "again" % (done38_, swell_done38_, radius38_[0], radius38_[1], apart38_(then38_[0], then_off38_[0]),
                     off_count38_(then38_[0], then_off38_[0]), apart38_(then38_[1], then_off38_[1]),
                     off_count38_(then38_[1], then_off38_[1]), apart38_(end38_, end_off38_)))
    check(not draw_panels(bpy.context), "panels draw with the 1.38 options")
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not swell38_.copies(mask38_)
          and not any(ob_.get(swell38_.P_SWELL) is not None for ob_ in bpy.data.objects)
          and not any(me_.name.startswith(swell38_.NAME) for me_ in bpy.data.meshes),
          "1.38: removed, no copies left")
    arm38_.scale = scale_was38_
    bpy.context.view_layer.update()

    # Evil Eye Light: a lamp in front of each drawn eye (the classic symbiote), carried by her head bone, dark until
    # the big moment, then lit in the eyes' colour and throbbing with them
    s.base, s.target = base_root, target_root
    presets.apply(s, "VENOM_CLASSIC")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.follow_base, s.venom_evil_color = True, (0.9, 0.1, 0.05)
    check(s.venom_evil_eyes and abs(s.venom_evil_light - 1.0) < 1e-9 and bpy.ops.mmd_disperse.build() == {"FINISHED"},
          "1.38: built the classic symbiote, Evil Eyes and their light on by its preset")
    fps38_ = scene.render.fps / scene.render.fps_base
    moment38_ = s.mask.get(effect.P_MOMENT, -1)
    lamps38_ = evil38_.lamps(s.mask)
    head38_ = next((n_ for n_ in ("頭", "head", "Head") if n_ in base.armature.data.bones), None)

    def lit38_(frame_):
        scene.frame_set(int(frame_))
        bpy.context.view_layer.update()
        return [l_.data.energy for l_ in lamps38_]

    def carried38_(lamp_):
        """how far the lamp is from its rest point carried by the head bone as the mesh is"""
        arm_ = lamp_.parent
        bone_ = arm_.data.bones[lamp_.parent_bone]
        pb_ = arm_.pose.bones[lamp_.parent_bone]
        moved_ = arm_.matrix_world @ pb_.matrix @ bone_.matrix_local.inverted() @ arm_.matrix_world.inverted()
        return (moved_ @ lamp_.matrix_basis.translation - lamp_.matrix_world.translation).length

    if moment38_ >= 0 and len(lamps38_) == 2 and head38_ is not None:
        start38_ = moment38_ + evil38_.AFTER * fps38_
        before38_ = lit38_(moment38_ - 3)
        after38_ = lit38_(start38_ + evil38_.SPREAD * fps38_ + 2)
        power38_ = evil38_.lamp_power(s)
        off_bone38_ = max(carried38_(l_) for l_ in lamps38_)
        face38_ = next((effect._symbiote_eyes(ob_, s) for ob_ in target.meshes
                        if effect._symbiote_eyes(ob_, s) is not None), None)
        ahead38_ = -1.0
        if face38_ is not None:
            mw_ = next(ob_ for ob_ in target.meshes if effect._symbiote_eyes(ob_, s) is not None).matrix_world
            eyes_ = sorted((mw_ @ Vector(face38_[0]), mw_ @ Vector(face38_[1])), key=lambda v_: v_.x)
            rests_ = sorted((l_.matrix_basis.translation for l_ in lamps38_), key=lambda v_: v_.x)
            apart_ = (eyes_[1] - eyes_[0]).length
            ahead38_ = max(float(np.linalg.norm(np.array(r_ - e_) - np.array((0.0, -evil38_.LAMP_AHEAD * apart_, 0.0))))
                           for r_, e_ in zip(rests_, eyes_)) / max(apart_, 1e-9)
        check(all(l_.parent == base.armature and l_.parent_type == "BONE" and l_.parent_bone == head38_
                  and np.allclose(tuple(l_.data.color), (0.9, 0.1, 0.05), atol=1e-6) for l_ in lamps38_)
              and max(before38_) == 0.0 and power38_ > 0.0
              and all(power38_ * (1 - evil38_.PULSE[0]) - 1e-3 <= e_ <= power38_ * (1 + evil38_.PULSE[0]) + 1e-3
                      for e_ in after38_)
              and off_bone38_ < 1e-4 * height and 0.0 <= ahead38_ < 0.05,
              "a lamp in front of each drawn eye (%.2f eye distances ahead, %.3f off), on her head bone and moving "
              "with it (%.6f off), dark before the big moment (frame %d), then %.1f W (%.1f W before it throbs)"
              % (evil38_.LAMP_AHEAD, ahead38_, off_bone38_ / height, moment38_, max(after38_), power38_))
    else:
        check(False, "1.38: a big moment (%d), two lamps (%d), a head bone (%s)" % (moment38_, len(lamps38_), head38_))
    s.venom_evil_light = 0.0
    no_light38_ = not evil38_.lamps(s.mask)
    s.venom_evil_light = 1.0
    back38_ = len(evil38_.lamps(s.mask)) == 2
    s.venom_evil_eyes = False
    check(no_light38_ and back38_ and not evil38_.lamps(s.mask),
          "Evil Eye Light 0: no lamps; 1: two again; Evil Eyes off: none")

    # a new model's own eyes (found in its texture): the lamps ride its head bone
    s.venom_evil_eyes, s.follow_base, s.use_lock, s.venom_eyes, s.moment_at = True, False, False, False, "FACE"
    s.become_fit, s.become_rise, s.become_roar = True, 1.3, True
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.38: built the new outfit on its own skeleton, its eyes lit")
    found38_ = next((evil38_.creature_eyes(ob_)[0] for ob_ in target.meshes if evil38_.creature_eyes(ob_)[0]), [])
    lamps38_ = evil38_.lamps(s.mask)
    check(bool(s.mask.get(effect.P_OWN)) and len(lamps38_) == len(found38_) > 0
          and all(l_.parent == target.armature and l_.parent_type == "BONE" for l_ in lamps38_),
          "a new model's own eyes (%d found): a lamp in front of each, on its own head bone" % len(found38_))
    mask_was38_ = s.mask
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not evil38_.lamps(mask_was38_)
          and not any(ob_.get(evil38_.P_LAMP) is not None for ob_ in bpy.data.objects),
          "1.38: removed, no lamps left")
    for key_, value_ in saved38_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.38 checks")

    # --- 1.39: part by part (each vertex in the turn of its bone's body part), mini armour (the fly-in pieces out of a
    # pack, the new outfit waiting folded small in it; through glowing rings), a flash as each lands, the awakening
    # (the plates stay up, light in the seams), three moves of the dance
    from mmd_disperse import pack as pack39_

    saved39_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    named39_ = {"左足首": "FEET", "足首D.L": "FEET", "足D.L": "THIGHS", "右ひざ": "SHINS", "上半身2": "CHEST",
                "上半身": "BELLY", "右手首": "HANDS", "左人指２": "HANDS", "首": "NECK", "頭": "HEAD", "左腕捩": "UPPER_ARMS",
                "右手捩": "FOREARMS", "肩.L": "UPPER_ARMS", "スカート_0_1": "HIPS", "下半身": "HIPS", "前髪1": "HEAD",
                "hogehoge": None}
    wrong39_ = {k_: arrival.bone_part(k_) for k_, v_ in named39_.items() if arrival.bone_part(k_) != v_}
    check(not wrong39_, "body parts by bone name (a side, a leg's D twin, fingers, a twist bone, a skirt, hair): %s"
          % (wrong39_ or "all right"))

    def part_means39_(meshes_):
        """{body part: (lowest, mean, highest) arrival} over the free vertices of `meshes_` (world units)."""
        out_ = {}
        for ob_ in meshes_:
            values_ = arrival_values(ob_) * ob_.matrix_world.to_scale().x
            for part_, v_ in zip(arrival.vertex_parts(ob_), values_):
                if part_ is not None:
                    out_.setdefault(part_, []).append(float(v_))
        return {k_: (min(v_), sum(v_) / len(v_), max(v_)) for k_, v_ in out_.items()}

    s.path, s.part_order, s.entrance, s.fly_from = "PARTS", "UP", "ASSEMBLE", "AROUND"
    s.wire_enable, s.lock_flash, s.easing = False, 0.0, "LINEAR"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.39: built part by part (from the feet up)")
    up39_ = part_means39_(target.meshes)
    order39_ = sorted(up39_, key=lambda k_: up39_[k_][1])
    gaps39_ = all(up39_[a_][2] < up39_[b_][0] for a_, b_ in zip(order39_, order39_[1:]))
    check(order39_[0] == "FEET" and order39_[-1] == "HEAD" and gaps39_ and len(order39_) >= 8,
          "from the feet up: %s, each part's turn after the one before (a pause between)" % " < ".join(order39_))
    s.part_order = "DOWN"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.39: built part by part (from the head down)")
    down39_ = part_means39_(target.meshes)
    check(min(down39_, key=lambda k_: down39_[k_][1]) == "HEAD"
          and max(down39_, key=lambda k_: down39_[k_][1]) == "FEET", "from the head down: the head first, the feet last")
    s.part_order = "LIMBS"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.39: built part by part (hands and feet first)")
    limbs39_ = part_means39_(target.meshes)
    check(max(limbs39_["HANDS"][1], limbs39_["FEET"][1]) < min(limbs39_[k_][1] for k_ in ("THIGHS", "BELLY", "HEAD"))
          and abs(limbs39_["HANDS"][0] - limbs39_["FEET"][0]) < 1e-3 * height
          and limbs39_["HEAD"][1] == max(v_[1] for v_ in limbs39_.values()),
          "hands and feet first (together), the head last")

    # mini armour out of a case on her back: the new outfit waits in it folded small from the start, then flies out
    # piece by piece onto her; the case draws, lies open, and is gone by the end
    s.part_order, s.fly_from, s.pack_place, s.pack_shell = "UP", "PACK", "BACK", "CASE"
    s.pack_scale, s.pack_fold = 0.15, math.radians(90.0)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.39: built mini armour out of a case on her back")
    packs39_ = pack39_.objects(s.mask)
    po39_ = packs39_[0] if packs39_ else None
    mod39_ = po39_.modifiers[0] if po39_ is not None and po39_.modifiers else None
    check(len(packs39_) == 1 and po39_.parent == base.armature and po39_.parent_type == "BONE"
          and po39_.parent_bone in motion.CHEST and mod39_ is not None
          and mod39_[input_identifiers(mod39_.node_group)["Style"]] == 1,
          "one pack, carried by her chest bone, drawing a case")
    early39_ = next(f_ for f_ in range(s.frame_start, s.frame_end) if f_ > s.frame_start + 1)
    scene.frame_set(early39_)
    at39_ = np.array(po39_.matrix_world.translation)
    pts39_ = np.concatenate([world_vertices(ob_)[0] for ob_ in target.meshes])
    near39_ = float((np.linalg.norm(pts39_ - at39_, axis=1) < 0.2 * height).mean()) if len(pts39_) else 0
    drawn39_ = evaluated_counts(po39_)
    check(near39_ > 0.6 and drawn39_ > 0,
          "frame %d: %.0f %% of the new outfit waits folded small at the pack; the case is drawn (%d points)"
          % (early39_, 100 * near39_, drawn39_))
    scene.frame_set(s.frame_end)
    end39_ = np.concatenate([world_vertices(ob_)[0] for ob_ in target.meshes])
    rest39_ = np.concatenate([rest_points_world(ob_) for ob_ in target.meshes])
    left39_ = int((np.linalg.norm(end39_ - np.array(po39_.matrix_world.translation), axis=1) < 0.05 * height).sum())
    case39_ = evaluated_counts(po39_)
    s.fly_from = "AROUND"  # (the same frame with the pieces flying in from all round: all of them on her)
    scene.frame_set(s.frame_end)
    plain_end39_ = np.concatenate([world_vertices(ob_)[0] for ob_ in target.meshes])
    s.fly_from = "PACK"
    scene.frame_set(s.frame_end)
    tall39_ = (float(end39_[:, 2].max() - end39_[:, 2].min()), float(plain_end39_[:, 2].max() - plain_end39_[:, 2].min()))
    check(abs(tall39_[0] - tall39_[1]) < 0.01 * tall39_[1] and len(end39_) == len(plain_end39_),
          "at the end the new outfit is on her at full size (%.2f tall, %.2f flying in from all round)" % tall39_)
    check(left39_ == 0 and case39_ == 0, "at the end nothing is left at the pack (%d points), the case is gone (%d)"
          % (left39_, case39_))
    # a flash as each piece lands (over the frames of the wave: just after a part lands)
    mid39_ = (s.frame_start + s.frame_end) // 2
    frames39_ = list(range(s.frame_start + 3, s.frame_end - 5, 3))

    def top_rim39_():
        top_ = 0.0
        for f_ in frames39_:
            scene.frame_set(f_)
            top_ = max([top_] + [evaluated_faces_and_edge(ob_)[1] for ob_ in target.meshes])
        return top_

    plain39_ = top_rim39_()
    s.lock_flash = 3.0
    lit39_ = top_rim39_()
    check(lit39_ > 1.05 and lit39_ > plain39_ + 0.05, "Lock Flash: the pieces just landed flash (rim %.2f, %.2f "
          "without)" % (lit39_, plain39_))
    # the other places: over the head, the case by her feet (standing on the floor, not carried)
    s.pack_place, s.pack_shell = "ABOVE", "FRUIT"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.39: built mini armour out of a fruit over her head")
    po39_ = pack39_.objects(s.mask)[0]
    head39_ = motion.rest_head(base.armature, motion.HEAD)
    check(po39_.parent_bone in motion.HEAD and po39_.matrix_world.translation.z > head39_.z,
          "the fruit rides her head bone, over her head")
    s.pack_place, s.pack_shell = "CASE", "EGG"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.39: built mini armour out of an egg by her feet")
    po39_ = pack39_.objects(s.mask)[0]
    lo39_ = min(float(p_[:, 2].min()) for p_ in [rest_points_world(ob_) for ob_ in base.meshes])
    check(po39_.parent is None and po39_.matrix_world.translation.z < lo39_ + 0.3 * height,
          "the case by her feet stands on the floor where she starts")

    # through glowing rings behind her: what has not come through the rings' plane yet does not show
    s.fly_from, s.pack_place, s.ring_count = "RING", "BACK", 5
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.39: built mini armour through five rings behind her")
    po39_ = pack39_.objects(s.mask)[0]
    scene.frame_set(mid39_)
    normal39_ = np.array(po39_.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0)))
    at39_ = np.array(po39_.matrix_world.translation)
    body39_ = rest39_.mean(axis=0)
    side39_ = np.sign(float((body39_ - at39_) @ normal39_))
    pts39_, rims39_ = (np.concatenate(v_) for v_ in zip(*[world_vertices(ob_) for ob_ in target.meshes]))
    flying39_ = rims39_ > 0.85  # (pieces in the air glow)
    beyond39_ = int(((((pts39_ - at39_) @ normal39_) * side39_ < -0.02 * height) & flying39_).sum())
    check(evaluated_counts(po39_) > 0 and beyond39_ == 0 and side39_ != 0.0,
          "the rings are drawn; none of the new outfit shows beyond their plane (%d points)" % beyond39_)
    # the pieces' sizes in flight: out of a pack small, through a ring full size
    check(abs(pack39_.ring_spread(s) - pack39_.RING_SPREAD * s.pack_size * math.sqrt(5)) < 1e-6,
          "five rings spread on a sunflower")

    # the awakening: from the big moment every plate pushes out and stays up, light in the seams (a copy inside)
    s.fly_from, s.entrance, s.path = "AROUND", "GROW", "SURFACE"
    s.plates, s.plate_awaken, s.seam_glow = True, False, 0.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.39: built with the plates")
    scene.frame_set(s.frame_end)
    settled39_ = sum(evaluated_counts(ob_) for ob_ in target.meshes)
    s.plate_awaken, s.seam_glow = True, 6.0
    scene.frame_set(s.frame_end)
    awake39_ = sum(evaluated_counts(ob_) for ob_ in target.meshes)
    seam39_ = [m_ for ob_ in target.meshes for m_ in ob_.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.materials
               if m_ is not None and m_.name == materials.SEAM_MATERIAL]
    check(awake39_ > settled39_ and seam39_,
          "awake at the end: the plates are split off and up (%d points, %d settled), the seam light inside"
          % (awake39_, settled39_))
    s.seam_glow = 0.0
    scene.frame_set(s.frame_end)
    seam39_ = [m_ for ob_ in target.meshes for m_ in ob_.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.materials
               if m_ is not None and m_.name == materials.SEAM_MATERIAL]
    check(not seam39_, "Seam Glow 0: no light in the seams")
    s.plates, s.plate_awaken = False, False

    # three moves of the dance (made-up motions): the flash step (a slide braked hard, the waist twisting), a finger
    # gun (the forefinger straight, the others curled, the arm out), a belt pulled (both hands out from the hips)
    def stand39_(count_):
        t_ = made_up(count_)
        t_.hips[:] = (0.0, 0.0, 0.5 * H)
        t_.lower_facing[:] = (0.0, -1.0, 0.0)
        for side_ in ("L", "R"):
            t_.stretch["index"][side_][:] = 0.5
            t_.stretch["middle"][side_][:] = 0.5
        return t_

    for twist_, expect_ in ((25.0, (41, ("HIPS",))), (0.0, None)):
        dash_ = stand39_(70)
        for i_ in range(70):
            x_ = 0.04 * H * min(i_, 40)  # (1.2 heights a second, stopping dead at frame 40)
            dash_.hips[i_] = (x_, 0.0, 0.5 * H)
            a_ = math.radians(twist_) * (1.0 if i_ >= 40 else 0.0)
            dash_.facing[i_] = (math.sin(a_), -math.cos(a_), 0.0)
        check(motion.find(dash_, "DASH", H, FPS) == expect_,
              "flash step with a %d degree twist: %s" % (twist_, motion.find(dash_, "DASH", H, FPS)))
    gun_ = stand39_(60)
    for i_ in range(30, 45):
        gun_.wrist["R"][i_] = (-0.35 * H, -0.2 * H, 0.75 * H)
        gun_.stretch["index"]["R"][i_] = 0.97
        gun_.stretch["middle"]["R"][i_] = 0.3
    check(motion.find(gun_, "GUN", H, FPS) == (30, ("TIP_R",)), "finger gun: %s" % (motion.find(gun_, "GUN", H, FPS),))
    gun_.stretch["middle"]["R"][30:45] = 0.95  # (a hand held out flat is no gun)
    check(motion.find(gun_, "GUN", H, FPS) is None, "a flat hand held out is no finger gun")
    belt_ = stand39_(60)
    for i_ in range(60):
        out_ = 0.0 if i_ < 30 else min(1.0, (i_ - 30) / 5.0)
        for side_, x_ in (("L", 1.0), ("R", -1.0)):
            belt_.palm[side_][i_] = (x_ * (0.08 + 0.15 * out_) * H, -0.02 * H, (0.5 - 0.05 * out_) * H)
    found39_ = motion.find(belt_, "BELT", H, FPS)
    check(found39_ is not None and 30 < found39_[0] <= 36 and found39_[1] == ("HIPS",),
          "belt pulled: both hands out from the hips at frame %s" % (found39_,))
    check(set(("DASH", "GUN", "BELT")) <= set(motion.TRIGGERS) and "GUN" in motion.GESTURES
          and "DASH" in motion.MOMENTS and "BELT" in motion.MOMENTS, "the three moves are triggers")

    mask_was39_ = s.mask
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not pack39_.objects(mask_was39_)
          and not any(ob_.get(pack39_.P_PACK) is not None for ob_ in bpy.data.objects),
          "1.39: removed, no pack left")
    for key_, value_ in saved39_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.39 checks")

    # --- 1.40: the monster's first signs: horns, blades or chainsaws, dorsal plates, eyes and a tail grow out from under
    # her skin ahead of the edge (or out of the new outfit behind it), lumps crawl under the old outfit, one arm first
    from mmd_disperse import growth as growth40_, model as mdl40_

    saved40_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    sided40_ = {"腕.L": "L", "右ひじ": "R", "左手首": "L", "J_Bip_R_LowerArm": "R", "Arm_L": "L", "上半身": None,
                "RightHand": "R", "hand.r": "R", "頭": None}
    wrong40_ = {k_: arrival.bone_side(k_) for k_, v_ in sided40_.items() if arrival.bone_side(k_) != v_}
    check(not wrong40_, "bone sides by name: %s" % (wrong40_ or "all right"))

    def grown40_(ob_):
        """{kind index: evaluated points} of what is drawn on our growth object now (-1: the eyes' lids)."""
        deps_ = bpy.context.evaluated_depsgraph_get()
        ev_ = ob_.evaluated_get(deps_)
        me_ = ev_.to_mesh()
        try:
            attr_ = me_.attributes.get("mmdd_grow")
            if attr_ is None or not len(me_.vertices):
                return {}
            v_ = np.zeros(len(attr_.data) * 3, dtype=np.float32)
            attr_.data.foreach_get("vector", v_)
            kinds_ = np.round(v_.reshape(-1, 3)[:, 0]).astype(int)
            return {int(k_): int((kinds_ == k_).sum()) for k_ in np.unique(kinds_)}
        finally:
            ev_.to_mesh_clear()

    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "ORIGIN", "GROW", "SHRINK", "LINEAR"
    s.grow_horns, s.grow_blades, s.grow_plates, s.grow_eyes, s.grow_tail = True, "SAW", True, 20, True
    s.grow_on, s.grow_size = "OLD", 1.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.40: built with everything growing out of her")
    gobs40_ = growth40_.objects(s.mask)
    check(len(gobs40_) == 1 and gobs40_[0].modifiers[-1].type == "NODES"
          and gobs40_[0].modifiers[0].type == "ARMATURE" and gobs40_[0].modifiers[0].object == base.armature,
          "one growth object, carried by her armature")
    go40_ = gobs40_[0]
    count40_ = len(go40_.data.vertices) // 3
    kinds40_ = np.zeros(3 * count40_, dtype=np.float32)
    go40_.data.attributes["mmdd_grow_kind"].data.foreach_get("value", kinds40_)
    ats40_ = np.zeros(3 * count40_, dtype=np.float32)
    go40_.data.attributes["mmdd_grow_at"].data.foreach_get("value", ats40_)
    tally40_ = {growth40_.GROWTH_KINDS[int(k_)]: int((kinds40_[::3] == k_).sum()) for k_ in np.unique(kinds40_)}
    check(tally40_.get("HORN") == 2 and tally40_.get("SAW") == 3 and 5 <= tally40_.get("PLATE", 0) <= 9
          and 10 <= tally40_.get("EYE", 0) <= 20 and tally40_.get("TAIL") == 1,
          "two horns, three chainsaws (forearms and forehead), plates up the spine, eyes, a tail: %s" % tally40_)
    roots40_ = np.array([v_.co[:] for v_ in go40_.data.vertices])[::3]
    skin40_ = np.concatenate([mdl40_.rest_points_world(ob_) for ob_ in base.meshes])
    tree40_ = KDTree(len(skin40_))
    for i_, p_ in enumerate(skin40_):
        tree40_.insert(p_, i_)
    tree40_.balance()
    off40_ = max(tree40_.find(p_)[2] for p_ in roots40_)
    check(off40_ < 0.02 * height, "every root on her skin at rest (%.4f h off at most)" % (off40_ / height))
    plates40_ = ats40_[::3][kinds40_[::3] == growth40_.GROWTH_KINDS.index("PLATE")]
    check(np.all(np.diff(plates40_) > 0.0), "the plates come one after another up the spine")
    horn_at40_ = float(ats40_[::3][kinds40_[::3] == 0].min())
    scene.frame_set(s.frame_start)
    check(not grown40_(go40_), "nothing has grown at the start")
    ahead40_ = s.grow_ahead
    f_grown40_ = effect._frame_at(s.mask, horn_at40_ - ahead40_)
    f_before40_ = effect._frame_at(s.mask, horn_at40_ - ahead40_ - growth40_.SPAN * height - 0.02 * height)
    if f_grown40_ is not None and f_before40_ is not None:
        scene.frame_set(int(math.ceil(f_grown40_)))
        now40_ = grown40_(go40_)
        scene.frame_set(int(math.floor(f_before40_)))
        before40_ = grown40_(go40_)
        check(now40_.get(0, 0) > 0 and before40_.get(0, 0) == 0,
              "the horns have grown out a little ahead of the edge (%d points), not before (%d)"
              % (now40_.get(0, 0), before40_.get(0, 0)))
    scene.frame_set(s.frame_end)
    end40_ = grown40_(go40_)
    check(all(end40_.get(k_, 0) > 0 for k_ in (0, 2, 3, 4, 5)) and end40_.get(1, 0) == 0 and end40_.get(-1, 0) > 0,
          "at the end the horns, saws, plates, eyes and tail are there (no bone blades: saws asked for), the eyes' "
          "lids open round them (same skeleton: they stay): %s" % end40_)
    s.grow_on = "NEW"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.40: built growing out of the new outfit")
    go40_ = growth40_.objects(s.mask)[0]
    check(go40_.modifiers[0].object == target.armature or target.armature == base.armature,
          "on the new outfit, carried by its armature")
    scene.frame_set(s.frame_start)
    check(not grown40_(go40_), "out of the new outfit: nothing at the start")
    scene.frame_set(s.frame_end)
    check(len(grown40_(go40_)) >= 6, "out of the new outfit: all there at the end (five kinds and the lids)")
    s.grow_on = "OLD"
    s.grow_horns, s.grow_blades, s.grow_plates, s.grow_eyes, s.grow_tail = False, "NONE", False, 0, False
    mask40_ = s.mask
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and not growth40_.objects(s.mask)
          and not growth40_.objects(mask40_), "nothing growing: no growth object")

    # the lumps under the old outfit
    def aged40_(ob_):
        """(evaluated positions, how far the edge is past each (radius - its distance; object units) or None)."""
        deps_ = bpy.context.evaluated_depsgraph_get()
        ev_ = ob_.evaluated_get(deps_)
        me_ = ev_.to_mesh()
        try:
            co_ = np.zeros(len(me_.vertices) * 3, dtype=np.float32)
            me_.vertices.foreach_get("co", co_)
            attr_ = me_.attributes.get(node_groups.ATTR_AGE)
            age_ = None
            if attr_ is not None and attr_.domain == "POINT":
                age_ = np.zeros(len(attr_.data), dtype=np.float32)
                attr_.data.foreach_get("value", age_)
            return co_.reshape(-1, 3), age_
        finally:
            ev_.to_mesh_clear()

    def lumps40_(frame_):
        """How far (world units, at most) the lumps move the old outfit at `frame_`."""
        s.old_bulges = 0.0
        scene.frame_set(frame_ + 1)
        scene.frame_set(frame_)
        plain_ = [aged40_(ob_)[0] for ob_ in base.meshes]
        s.old_bulges = 2.0
        scene.frame_set(frame_ + 1)
        scene.frame_set(frame_)
        moved_ = 0.0
        for ob_, a_ in zip(base.meshes, plain_):
            b_ = aged40_(ob_)[0]
            if a_.shape == b_.shape and len(a_):
                moved_ = max(moved_, float(np.linalg.norm(a_ - b_, axis=1).max()) * ob_.matrix_world.to_scale().x)
        return moved_

    s.old_bulges = 0.0
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.40: built without lumps")
    moved40_ = lumps40_(int(round(0.5 * (s.frame_start + s.frame_end))))
    early40_ = lumps40_(s.frame_start)
    limit40_ = 0.35 * 2.0 * s.bulge_size * 1.01
    check(0.002 * height < moved40_ <= limit40_ and early40_ < 1e-4 * height,
          "lumps move the old outfit half way through (%.4f h, at most %.4f h), none before the edge sets off "
          "(%.5f h)" % (moved40_ / height, limit40_ / height, early40_ / height))
    s.old_bulges = 0.0

    # one arm first
    def arm40_(ob_, side_):
        arm_ = ob_.find_armature()
        parts_, sides_ = arrival._bone_parts(arm_), arrival._bone_sides(arm_)
        return np.array([b_ is not None and parts_.get(b_) in arrival.ARM_PARTS and sides_.get(b_) == side_
                         for b_ in arrival.vertex_bones(ob_)], dtype=bool)

    for side_, key_ in (("R", "RIGHT"), ("L", "LEFT")):
        s.first_limb = key_
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.40: built with the %s arm first" % key_.lower())
        arm_v_, rest_v_ = [], []
        for ob_ in base.meshes + target.meshes:
            pick_ = arm40_(ob_, side_)
            values_ = arrival_values(ob_) * ob_.matrix_world.to_scale().x
            arm_v_.extend(values_[pick_].tolist())
            rest_v_.extend(values_[~pick_].tolist())
        check(arm_v_ and rest_v_ and max(arm_v_) + 0.25 * height < min(rest_v_),
              "the %s arm (%d points) all before the rest of her, a pause between (%.3f h)"
              % (key_.lower(), len(arm_v_), (min(rest_v_) - max(arm_v_)) / height if arm_v_ and rest_v_ else -1))
    hand40_ = next((ob_ for ob_ in base.meshes if arm40_(ob_, "L").any()), None)
    if hand40_ is not None:
        pick_ = arm40_(hand40_, "L")
        pts_ = mdl40_.rest_points_world(hand40_)[pick_]
        vals_ = (arrival_values(hand40_) * hand40_.matrix_world.to_scale().x)[pick_]
        shoulder_ = motion.rest_head(base.armature, arrival.ARM_ROOTS[0])
        if shoulder_ is not None:
            r_ = np.linalg.norm(pts_ - np.asarray(shoulder_), axis=1)
            check(vals_[np.argmax(r_)] < vals_[np.argmin(r_)], "the arm changes from the fingertips to the shoulder")
    s.first_limb = "NONE"

    for key_, test_ in (("DEMON_HORNS", lambda: s.grow_horns and s.old_bulges > 0.0),
                        ("GHOUL", lambda: s.grow_blades == "BLADE" and s.grow_tail),
                        ("CHAINSAW", lambda: s.grow_blades == "SAW"),
                        ("ATOMIC", lambda: s.grow_plates and s.grow_tail and s.path == "UP"),
                        ("HUNDRED_EYES", lambda: s.grow_eyes >= 30),
                        ("PARASYTE", lambda: s.first_limb == "RIGHT" and s.old_bulges > 0.0),
                        ("UNDER_SKIN", lambda: s.old_bulges >= 1.5 and s.surface_prelude > 0.0),
                        ("TITAN", lambda: s.arc_strike and s.body_grow > 0.0 and s.entrance == "POOF")):
        check(bpy.ops.mmd_disperse.apply_preset(preset=key_) == {"FINISHED"} and test_(),
              "1.40 preset %s sets what it says" % key_)
    mask_was40_ = s.mask
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not growth40_.objects(mask_was40_)
          and not any(ob_.get(growth40_.P_GROWTH) is not None for ob_ in bpy.data.objects),
          "1.40: removed, no growth object left")
    for key_, value_ in saved40_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.40 checks")

    # --- 1.41: new looks from VFX: the splat storm (the outfits as soft dots of their own colours in a storm), the blocks,
    # the coral (reaction-diffusion) surface, the 1-bit dither and ASCII wipes, the muscle undersuit, the liquid glass
    from mmd_disperse import colors as colors41_, glass as glass41_, pattern as pattern41_, screens as screens41_

    saved41_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    camera41_ = scene.camera
    if camera41_ is None:
        camera41_ = bpy.data.objects.new("MMDD Test Camera 41", bpy.data.cameras.new("MMDD Test Camera 41"))
        scene.collection.objects.link(camera41_)
        camera41_.location = (0.0, -3.0 * height, 0.55 * height)
        camera41_.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = camera41_

    def drawn41_(obs_):
        """{object name: [instance world positions]} of what `obs_` draw as instances now."""
        deps_ = bpy.context.evaluated_depsgraph_get()
        names_ = {ob_.name for ob_ in obs_}
        out_ = {}
        for inst_ in deps_.object_instances:
            if inst_.is_instance and inst_.parent is not None and inst_.parent.original.name in names_:
                out_.setdefault(inst_.parent.original.name, []).append(tuple(inst_.matrix_world.translation))
        return out_

    s.path, s.seeds, s.easing = "SURFACE", "ORIGIN", "LINEAR"
    s.exit_style, s.entrance, s.splat_motion = "SPLATS", "SPLATS", "TORNADO"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.41: built the splat storm")
    rgb41_ = []
    for ob_ in base.meshes + target.meshes:
        attr_ = ob_.data.attributes.get(colors41_.ATTR_RGB)
        if attr_ is None or attr_.domain != "FACE":
            rgb41_ = None
            break
        v_ = np.zeros(len(attr_.data) * 4, dtype=np.float32)
        attr_.data.foreach_get("color", v_)
        rgb41_.append(v_.reshape(-1, 4)[:, :3])
    flat41_ = np.concatenate(rgb41_) if rgb41_ else np.zeros((0, 3))
    check(rgb41_ is not None and len(flat41_) and flat41_.min() >= 0.0 and flat41_.max() <= 1.0
          and len(np.unique(np.round(flat41_, 2), axis=0)) > 5,
          "each face's own colour on both outfits (%d colours)" % len(np.unique(np.round(flat41_, 2), axis=0)))
    meshes41_ = base.meshes + target.meshes
    scene.frame_set(s.frame_start)
    start41_ = drawn41_(base.meshes)
    f_mid41_ = int(round(0.5 * (s.frame_start + s.frame_end)))
    scene.frame_set(f_mid41_)
    mid_old41_ = sum(len(v_) for v_ in drawn41_(base.meshes).values())
    mid_new41_ = sum(len(v_) for v_ in drawn41_(target.meshes).values())
    check(not start41_ and mid_old41_ > 100 and mid_new41_ > 100,
          "no dots at the start; half way the old outfit's (%d) going and the new one's (%d) coming"
          % (mid_old41_, mid_new41_))
    places41_ = {}
    for motion_ in ("TORNADO", "RAIN", "BURST"):
        s.splat_motion = motion_
        scene.frame_set(f_mid41_ + 1)
        scene.frame_set(f_mid41_)
        pts_ = np.array([p_ for v_ in drawn41_(base.meshes).values() for p_ in v_])
        places41_[motion_] = pts_.mean(axis=0) if len(pts_) else None
    check(all(v_ is not None for v_ in places41_.values())
          and places41_["TORNADO"][2] > places41_["RAIN"][2] + 0.01 * height
          and np.linalg.norm(places41_["BURST"] - places41_["RAIN"]) > 0.01 * height,
          "the storm carries the dots up, the rain lets them fall, the burst throws them out (mean heights %s)"
          % {k_: round(float(v_[2]) / height, 3) for k_, v_ in places41_.items() if v_ is not None})
    s.splat_motion = "TORNADO"
    s.exit_style, s.entrance = "BLOCKS", "BLOCKS"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.41: built the blocks")
    scene.frame_set(f_mid41_)
    cell41_ = s.dot_size
    landing41_ = []
    for ob_ in target.meshes:
        to_local_ = ob_.matrix_world.inverted()
        for p_ in drawn41_([ob_]).get(ob_.name, []):
            q_ = to_local_ @ Vector(p_)
            landing41_.append((q_.x, q_.y))
    cell_local41_ = cell41_ / max(target.meshes[0].matrix_world.to_scale().x, 1e-9) if target.meshes else cell41_
    off41_ = np.abs(np.mod(np.array(landing41_) / cell_local41_, 1.0) - 0.5) if landing41_ else np.ones((1, 2))
    check(len(landing41_) > 20 and float(off41_.max()) < 0.02,
          "the new outfit's bricks (%d) fall straight down onto their grid (%.3f of a cell off at most)"
          % (len(landing41_), float(off41_.max())))
    scene.frame_set(s.frame_end + 200)
    check(not drawn41_(base.meshes), "no bricks of the old outfit left at the end")
    s.exit_style, s.entrance = "SHRINK", "GROW"
    mask41_ = s.mask
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}
          and not any(ob_.data.attributes.get(colors41_.ATTR_RGB) for ob_ in meshes41_),
          "no dots: the face colours taken off again")

    v41_ = pattern41_.grow(size=32, steps=400)
    check(v41_.shape == (32, 32) and 0.0 <= float(v41_.min()) and float(v41_.max()) < 1.0 and float(v41_.std()) > 0.01,
          "the Gray-Scott pattern grows stripes (%.3f .. %.3f)" % (float(v41_.min()), float(v41_.max())))
    s.old_surface = "CORAL"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.41: built the coral surface")
    img41_ = bpy.data.images.get(pattern41_.IMAGE)
    coral41_ = [m_ for ob_ in base.meshes for m_ in effect._glow_materials(ob_, s)
                if m_.node_tree and m_.node_tree.nodes.get(materials.SURFACE + " Coral Pattern")]
    check(img41_ is not None and tuple(img41_.size) == (pattern41_.SIZE, pattern41_.SIZE)
          and img41_.packed_file is not None and coral41_,
          "the pattern made once and packed, the coral on %d materials of the old outfit" % len(coral41_))
    s.old_surface = "NONE"

    b41_ = screens41_.bayer(8)
    check(sorted(np.round(b41_.ravel() * 64 - 0.5).astype(int).tolist()) == list(range(64)),
          "the ordered dither's 8 x 8 thresholds are each level once")
    atlas41_ = screens41_.atlas_pixels(scale=2)
    side41_ = 16
    inks41_ = [float(atlas41_[:, k_ * side41_:(k_ + 1) * side41_].sum()) for k_ in range(len(screens41_.GLYPHS))]
    check(inks41_[0] == 0.0 and inks41_[-1] > inks41_[1] > 0.0, "the glyphs go from blank to dense: %s"
          % [int(v_) for v_ in inks41_])
    res41_ = (scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage)
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 120, 240, 100
    s.path = "LEFT_RIGHT"
    for look_ in ("DITHER", "ASCII"):
        s.look_style = look_
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.41: built with the %s look" % look_)
        tree_ = scene.node_tree
        kinds_ = {n_.bl_idname for n_ in tree_.nodes if n_.name.startswith(compositor.LOOK)} if tree_ else set()
        imgs_ = [bpy.data.images.get(n_) for n_ in (screens41_.BAYER, screens41_.CELLS, screens41_.SWEEP)]
        check(all(i_ is not None and tuple(i_.size) == (120, 240) for i_ in imgs_)
              and "CompositorNodeImage" in kinds_ and (look_ == "DITHER" or "CompositorNodeMapUV" in kinds_),
              "%s: its pictures the render's size, %d kinds of nodes" % (look_.lower(), len(kinds_)))
    expr41_ = compositor.sweep_expression(10, 50, 0.2)
    check(abs(eval(expr41_, {"frame": 10, "min": min, "max": max}) + 0.2) < 1e-6
          and abs(eval(expr41_, {"frame": 50, "min": min, "max": max}) - 1.2) < 1e-6,
          "the band sweeps from before the first corner to past the far one")
    s.look_style = "NONE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}
          and not any(n_.name.startswith(compositor.LOOK) for n_ in (scene.node_tree.nodes if scene.node_tree else [])),
          "the look taken out again")
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = res41_

    s.layer_enable, s.layer_style = True, "MUSCLE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.41: built with the muscle undersuit")
    meat41_ = [m_ for ob_ in target.meshes for m_ in effect._glow_materials(ob_, s)
               if m_.node_tree and m_.node_tree.nodes.get(materials.LAYER + " Muscle BSDF")]
    styled41_ = all(m_.node_tree.nodes[materials.LAYER + " Style"].outputs[0].default_value == 2.0 for m_ in meat41_)
    check(meat41_ and styled41_, "the muscle on %d materials of the new outfit, style 2" % len(meat41_))
    s.layer_enable, s.layer_style = False, "NANO"

    s.path, s.glass_enable, s.glass_drops = "LEFT_RIGHT", True, 3
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.41: built the liquid glass")
    gl41_ = glass41_.objects(s.mask)
    check(len(gl41_) == 1, "one glass object")
    scene.frame_set(s.frame_start)
    at_start41_ = len(evaluated_positions(gl41_[0])) if gl41_ else -1
    scene.frame_set(f_mid41_)
    at_mid41_ = len(evaluated_positions(gl41_[0])) if gl41_ else -1
    check(at_start41_ == 0 and at_mid41_ > 50, "the drops: none at the start, %d points half way" % at_mid41_)
    s.path = "SURFACE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and not glass41_.objects(s.mask),
          "no glass without a sweeping edge")
    s.glass_enable = False

    for key_, test_ in (("SPLAT_STORM", lambda: s.exit_style == "SPLATS" and s.entrance == "SPLATS"),
                        ("SPLAT_RAIN", lambda: s.splat_motion == "RAIN" and s.path == "DOWN"),
                        ("BLOCK_BUILD", lambda: s.exit_style == "BLOCKS" and s.entrance == "BLOCKS"),
                        ("CORAL", lambda: s.old_surface == "CORAL"),
                        ("DITHER_WIPE", lambda: s.look_style == "DITHER"),
                        ("ASCII_WIPE", lambda: s.look_style == "ASCII"),
                        ("LIQUID_GLASS", lambda: s.glass_enable and "LIQUID_GLASS" in presets.REFRACTION),
                        ("MUSCLE_SKIN", lambda: s.layer_enable and s.layer_style == "MUSCLE")):
        check(bpy.ops.mmd_disperse.apply_preset(preset=key_) == {"FINISHED"} and test_(),
              "1.41 preset %s sets what it says" % key_)
    mask_was41_ = s.mask
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not glass41_.objects(mask_was41_)
          and not any(ob_.data.attributes.get(colors41_.ATTR_RGB) for ob_ in meshes41_),
          "1.41: removed, no face colours or glass left")
    for key_, value_ in saved41_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.41 checks")

    # --- 1.42: the creature turns back into her (Turns Back Into Her): its size back to hers and its points back to
    # where the same part of her is, then it is gone from its far ends in while she comes back there, strands
    # stretched between the two; the evil eye lamps go out
    from mmd_disperse import become as become42_, evil as evil42_, swell as swell42_

    saved42_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    arm42_ = target.armature
    scale_was42_ = tuple(arm42_.scale)
    arm42_.scale = tuple(v_ * 1.25 for v_ in scale_was42_)  # (the creature a quarter bigger than her)
    bpy.context.view_layer.update()
    s.trigger, s.finale, s.beat_sync, s.time_warp, s.warp_effect = "NONE", False, False, "NONE", False
    s.impact_enable, s.body_grow, s.surface_prelude, s.venom_back, s.venom_inertia = False, 0.0, 0.0, 0, 0.0
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "LIMBS", "GROW", "SHRINK", "LINEAR"
    s.layer_width, s.layer_stay, s.edge_glow, s.frame_start, s.frame_end = 0.3 * height, False, False, 40, 160
    s.venom_enable, s.old_surface, s.layer_enable, s.layer_style = False, "NONE", False, "GOO"
    s.venom_eyes, s.venom_split, s.venom_roar, s.venom_retract, s.venom_hair = False, False, False, False, False
    s.moment_at, s.shot_enable, s.use_lock, s.follow_base = "FACE", False, False, False
    s.become_fit, s.become_rise, s.become_rise_time, s.become_roar = True, 1.3, 0.3, False
    s.become_swell, s.wire_enable, s.venom_evil_eyes, s.venom_evil_light = True, False, True, 1.0
    s.become_back, s.become_back_after, s.become_back_time = True, 0.5, 1.0
    s.base, s.target = base_root, target_root
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.42: built a creature on its own skeleton turning back")
    fps42_ = scene.render.fps / scene.render.fps_base
    mask42_ = s.mask
    moment42_ = mask42_.get(effect.P_MOMENT, -1)
    back42_ = effect._back_frames(s, mask42_)
    meshes42_ = [ob_ for ob_ in target.meshes if any(m_.type == "ARMATURE" and m_.object == arm42_
                                                     for m_ in ob_.modifiers)]
    main42_ = max(meshes42_, key=lambda ob_: len(ob_.data.vertices)) if meshes42_ else None

    def values42_(ob_, names_):
        mod_ = our_modifiers(ob_)[0]
        ids_ = input_identifiers(mod_.node_group)
        return [mod_[ids_[n_]] if n_ in ids_ else None for n_ in names_]

    gone42_ = effect._back_gone(back42_) if back42_ is not None else (0.0, 0.0)
    whole42_ = (effect._frame_at(mask42_, float(mask42_[effect.P_GONE]) + s.base_delete_offset + s.noise_amount)
                if mask42_.get(effect.P_GONE) else None)  # (her last faces go Delete Behind past it, the noise later)
    ok_times42_ = (back42_ is not None and moment42_ >= 0 and whole42_ is not None
                   and abs(back42_[0] - max(moment42_ + 0.5 * fps42_, whole42_)) < 1e-3
                   and abs(back42_[1] - fps42_) < 1e-3
                   and abs(gone42_[0] - (back42_[0] + become42_.BACK_GONE * back42_[1])) < 1e-3)
    creature_in42_ = all(
        bool(v_[0]) and abs(v_[1] - gone42_[0]) < 1e-3 and abs(v_[2] - gone42_[1]) < 1e-3
        and abs(v_[3] - back42_[0]) < 1e-3 and abs(v_[4] - become42_.BACK_SHRINK * back42_[1]) < 1e-3
        and v_[5] > 0.0 and v_[6] == 0.0 and v_[7] > 0.0
        for v_ in (values42_(ob_, ("Retract Hide", "Retract At", "Retract Frames", "Swell Back", "Swell Back Frames",
                                   "Retract Strands", "Retract Drops", "Retract Reach")) for ob_ in meshes42_)
    ) if back42_ is not None else False
    her_in42_ = all(
        abs(v_[0] - gone42_[0]) < 1e-3 and abs(v_[1] - gone42_[1]) < 1e-3 and v_[2] > 0.0
        for v_ in (values42_(ob_, ("Return At", "Return Frames", "Return Reach")) for ob_ in base.meshes)
    ) if back42_ is not None else False
    check(bool(mask42_.get(effect.P_OWN)) and ok_times42_ and creature_in42_ and her_in42_ and bool(meshes42_),
          "turning back %.1f s after the big moment (frame %d), not before the last of her is gone (frame %s), over "
          "%.1f s: from frame %s, gone from %.1f over %.1f frames; its %d meshes hide outside the ball, their points "
          "back to hers, strands but no drops on a plain creature (%s); her %d meshes back outside it (%s)"
          % (s.become_back_after, moment42_, whole42_, s.become_back_time, back42_ and "%.1f" % back42_[0],
             gone42_[0], gone42_[1], len(meshes42_), creature_in42_, len(base.meshes), her_in42_))

    def faces42_(obs_):
        dg_ = bpy.context.evaluated_depsgraph_get()
        total_ = 0
        for ob_ in obs_:
            ev_ = ob_.evaluated_get(dg_)
            m_ = ev_.to_mesh()
            total_ += len(m_.polygons)
            ev_.to_mesh_clear()
        return total_

    def at42_(frame_):
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        return faces42_(base.meshes), faces42_(meshes42_)

    def world42_(ob_):
        dg_ = bpy.context.evaluated_depsgraph_get()
        ev_ = ob_.evaluated_get(dg_)
        m_ = ev_.to_mesh()
        co_ = np.empty(len(m_.vertices) * 3)
        m_.vertices.foreach_get("co", co_)
        w_ = np.array(ob_.matrix_world)
        out_ = co_.reshape(-1, 3) @ w_[:3, :3].T + w_[:3, 3]
        ev_.to_mesh_clear()
        return out_

    if back42_ is not None and main42_ is not None:
        her_full42_, creature_none42_ = at42_(s.frame_start - 10)
        her_held42_, creature_full42_ = at42_(back42_[0] + 1)
        her_mid42_, creature_mid42_ = at42_(gone42_[0] + 0.5 * gone42_[1])
        her_end42_, creature_end42_ = at42_(back42_[0] + back42_[1] + 3)
        check(her_full42_ > 0 and creature_none42_ == 0 and her_held42_ == 0 and creature_full42_ > 0
              and 0 < her_mid42_ < her_full42_ and 0 < creature_mid42_ < creature_full42_
              and her_end42_ == her_full42_ and creature_end42_ == 0,
              "her faces / its faces: before %d / %d, as it starts turning back %d / %d, half way %d / %d, after %d / %d"
              % (her_full42_, creature_none42_, her_held42_, creature_full42_, her_mid42_, creature_mid42_,
                 her_end42_, creature_end42_))
        # its size back to hers, its points on her (the copy) once it has shrunk back
        size42_ = become42_.empties(mask42_, become42_.SIZE)
        fit42_ = become42_.factor(s, base, target)

        def size_at42_(frame_):
            scene.frame_set(int(round(frame_)))
            bpy.context.view_layer.update()
            return size42_[0].scale[0] if size42_ else -1.0

        risen42_ = size_at42_(back42_[0] - 2)
        shrunk42_ = size_at42_(back42_[0] + become42_.BACK_SHRINK * back42_[1] + 1)
        copy42_ = next((c_ for c_ in swell42_.copies(mask42_) if c_.get(swell42_.P_FOR) == main42_.name), None)

        def on_her42_(frame_):
            scene.frame_set(int(round(frame_)))
            bpy.context.view_layer.update()
            mine_, hers_ = world42_(main42_), world42_(copy42_)
            tree_ = KDTree(len(hers_))
            for i_, p_ in enumerate(hers_):
                tree_.insert(p_, i_)
            tree_.balance()
            return float(np.median([tree_.find(p_)[2] for p_ in mine_[::7]])) / height if len(mine_) else -1.0

        apart_before42_ = on_her42_(back42_[0] + 1) if copy42_ is not None else -1.0
        apart_after42_ = on_her42_(back42_[0] + become42_.BACK_SHRINK * back42_[1] + 1) if copy42_ else -1.0
        check(bool(size42_) and abs(risen42_ - 1.3 * fit42_) < 1e-3 * fit42_ and abs(shrunk42_ - fit42_) < 1e-3 * fit42_
              and copy42_ is not None and apart_before42_ > 0.01 and 0.0 <= apart_after42_ < 0.005,
              "its size %.3f risen, %.3f once shrunk back (fit %.3f); its points %.3f of her height off her before it "
              "turns back, %.4f once shrunk back" % (risen42_, shrunk42_, fit42_, apart_before42_, apart_after42_))
        # the evil eye lamps go out as it turns back
        lamps42_ = evil42_.lamps(mask42_)

        def lit42_(frame_):
            scene.frame_set(int(round(frame_)))
            bpy.context.view_layer.update()
            return max((l_.data.energy for l_ in lamps42_), default=-1.0)

        on42_, out42_ = lit42_(back42_[0] + 1), lit42_(gone42_[0] + 2)
        check(not lamps42_ or (on42_ > 0.0 and out42_ == 0.0),
              "its %d evil eye lamps: %.2f W before it turns back, %.2f W once it goes" % (len(lamps42_), on42_, out42_))
        # off: no turning back (she stays gone, it stays)
        s.become_back = False
        her_off42_, creature_off42_ = at42_(back42_[0] + back42_[1] + 3)
        off_in42_ = all(not values42_(ob_, ("Retract Hide",))[0] for ob_ in meshes42_) and all(
            values42_(ob_, ("Return Frames",))[0] == 0.0 for ob_ in base.meshes)
        check(her_off42_ == 0 and creature_off42_ == creature_full42_ and off_in42_
              and effect._back_frames(s, s.mask) is None,
              "off: after that frame her faces %d, its %d; nothing hides, nothing comes back" % (her_off42_,
                                                                                               creature_off42_))
        s.become_back = True
    else:
        check(False, "1.42: a turning back (%s) and a creature mesh (%s)" % (back42_, main42_))
    check(not draw_panels(bpy.context), "panels draw with the 1.42 options")
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not swell42_.copies(mask42_)
          and not become42_.empties(mask42_) and not evil42_.lamps(mask42_),
          "1.42 (turning back): removed, no copies, empties or lamps left")
    arm42_.scale = scale_was42_
    bpy.context.view_layer.update()

    # muscle fibres: the symbiote's tendrils as thin red-and-white fibres lying on her
    from mmd_disperse import bones as bones42_, growth as growth42_, model as mdl42_, venom as venom42_
    from mmd_disperse.node_groups import ATTR_BONE_KIND as BONE_KIND42_, ATTR_BONE_POINT as BONE_POINT42_

    s.base, s.target = base_root, target_was33_
    presets.apply(s, "MUSCLE_FIBRES")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.use_lock, s.follow_base = True, True
    check(s.venom_enable and s.venom_look == "FIBRES" and s.venom_strands == 0 and not s.venom_webs
          and s.layer_style == "MUSCLE" and bpy.ops.mmd_disperse.build() == {"FINISHED"},
          "1.42: built the muscle fibres preset")
    traced42_ = [ob_ for ob_ in base.meshes + target.meshes if venom42_.skeleton(ob_) is not None]
    fibre_mat42_ = bpy.data.materials.get(materials.FIBRE_MATERIAL)

    def inputs_of42_(ob_, names_):
        mod_ = our_modifiers(ob_)[0]
        ids_ = input_identifiers(mod_.node_group)
        return [mod_[ids_[n_]] if n_ in ids_ else None for n_ in names_]

    set42_ = all(bool(v_[0]) and v_[1] == fibre_mat42_ for v_ in (inputs_of42_(ob_, ("Fibres", "Venom Material"))
                                                                  for ob_ in base.meshes + target.meshes))
    red42_ = (fibre_mat42_ is not None and np.allclose(
        tuple(fibre_mat42_.node_tree.nodes["Fibre Color"].inputs[1].default_value)[:3], s.venom_color, atol=1e-6))

    def fibre_faces42_(obs_):
        """faces drawn in the fibres' material by `obs_` now, and whether they carry the random number"""
        dg_ = bpy.context.evaluated_depsgraph_get()
        count_, rnd_ = 0, False
        for ob_ in obs_:
            ev_ = ob_.evaluated_get(dg_)
            m_ = ev_.to_mesh()
            slots_ = [i_ for i_, mat_ in enumerate(m_.materials) if mat_ is not None and fibre_mat42_ is not None
                      and mat_.name == fibre_mat42_.name]
            if slots_ and len(m_.polygons):
                idx_ = np.zeros(len(m_.polygons), dtype=np.int32)
                m_.polygons.foreach_get("material_index", idx_)
                count_ += int(np.isin(idx_, slots_).sum())
                rnd_ = rnd_ or m_.attributes.get("mmdd_goo_rnd") is not None
            ev_.to_mesh_clear()
        return count_, rnd_

    scene.frame_set(100)
    bpy.context.view_layer.update()
    faces42_f_, rnd42_ = fibre_faces42_(base.meshes + target.meshes)
    check(bool(traced42_) and set42_ and red42_ and faces42_f_ > 0 and rnd42_,
          "the fibres traced on %d meshes, Fibres on and their material given to every modifier (%s), its red the "
          "goo colour (%s); mid-way %d faces in it, with each fibre's random number (%s)" % (
              len(traced42_), set42_, red42_, faces42_f_, rnd42_))

    # bones first: glowing bones on the new outfit's skeleton, the flesh growing out over them
    presets.apply(s, "BONES_FIRST")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.use_lock, s.follow_base = True, True
    check(s.bones_first and bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.42: built the bones first preset")
    bobs42_ = bones42_.objects(s.mask)
    bo42_ = bobs42_[0] if bobs42_ else None
    count42_ = len(bo42_.data.vertices) if bo42_ else 0
    kinds42_ = np.zeros(count42_, dtype=np.float32)
    if bo42_ is not None:
        bo42_.data.attributes[BONE_KIND42_].data.foreach_get("value", kinds42_)
    tally42_ = {int(k_): int((kinds42_ == k_).sum()) for k_ in np.unique(kinds42_)}
    arm_of42_ = next((m_.object for m_ in (bo42_.modifiers if bo42_ else ()) if m_.type == "ARMATURE"), None)
    weighted42_ = bo42_ is not None and all(
        len(v_.groups) == 1 and abs(v_.groups[0].weight - 1.0) < 1e-6 for v_ in bo42_.data.vertices)
    marked42_ = []
    for ob_ in target.meshes:
        attr_ = ob_.data.attributes.get(BONE_POINT42_)
        if attr_ is not None and len(attr_.data):
            v_ = np.zeros(len(attr_.data), dtype=np.int32)
            attr_.data.foreach_get("value", v_)
            marked42_.append(0 <= int(v_.min()) and int(v_.max()) < count42_)
        else:
            marked42_.append(False)
    given42_ = all(v_[0] == bo42_ and abs(v_[1] * effect._object_scale(ob_) - s.flesh_width) < 1e-4 * height
                   for ob_, v_ in ((ob_, inputs_of42_(ob_, ("Bone Object", "Flesh Width"))) for ob_ in target.meshes))
    check(len(bobs42_) == 1 and count42_ > 100 and all(tally42_.get(k_, 0) > 0 for k_ in (0, 1, 2, 3))
          and tally42_.get(2) == 1 and arm_of42_ is not None and arm_of42_ == mdl42_.find_armature(target.meshes[0])
          and weighted42_ and all(marked42_) and given42_,
          "one bones object: %d points (long bones, ribs, the skull, the pelvis: %s), each all on one bone of the new "
          "outfit's armature (%s, %s); its %d meshes' points marked with their nearest bone point (%s); the bones "
          "and Flesh Width given to their modifiers (%s)" % (count42_, tally42_, arm_of42_ and arm_of42_.name,
                                                             weighted42_, len(target.meshes), marked42_, given42_))

    def bone_faces42_(frame_):
        scene.frame_set(int(frame_))
        bpy.context.view_layer.update()
        dg_ = bpy.context.evaluated_depsgraph_get()
        ev_ = bo42_.evaluated_get(dg_)
        m_ = ev_.to_mesh()
        n_ = len(m_.polygons)
        mats_ = [mat_.name for mat_ in m_.materials if mat_ is not None]
        ev_.to_mesh_clear()
        return n_, mats_

    main42b_ = max(target.meshes, key=lambda ob_: len(ob_.data.vertices))

    def new_points42_(frame_):
        scene.frame_set(int(frame_))
        bpy.context.view_layer.update()
        return world42_(main42b_)

    if bo42_ is not None:
        before42b_ = bone_faces42_(s.frame_start - 10)
        mid42b_ = bone_faces42_(100)
        after42b_ = bone_faces42_(s.frame_end + 20)
        flesh_mid42_ = new_points42_(100)
        flesh_end42_ = new_points42_(s.frame_end + 20)
        s.bones_first = False
        gone42b_ = not bones42_.objects(s.mask) and all(ob_.data.attributes.get(BONE_POINT42_) is None
                                                       for ob_ in target.meshes)
        plain_mid42_ = new_points42_(100)
        plain_end42_ = new_points42_(s.frame_end + 20)
        s.bones_first = True
        same42_ = len(flesh_mid42_) == len(plain_mid42_) > 0 and len(flesh_end42_) == len(plain_end42_)
        moved42_ = np.linalg.norm(flesh_mid42_ - plain_mid42_, axis=1) if same42_ else np.zeros(1)
        end_off42_ = float(np.abs(flesh_end42_ - plain_end42_).max()) / height if same42_ and len(plain_end42_) else 1e9
        check(before42b_[0] == 0 and mid42b_[0] > 0 and materials.BONES_MATERIAL in mid42b_[1] and after42b_[0] == 0
              and gone42b_ and same42_ and 0.0 < float((moved42_ > 0.01 * height).mean()) < 0.9
              and end_off42_ < 1e-4,
              "the bones: %d faces before, %d mid-way (%s), %d at the end; off: no bones, no marks (%s); mid-way "
              "%.0f%% of the new outfit's points still growing out over them (up to %.2f h off), at the end all at "
              "their places (%.6f h off)" % (before42b_[0], mid42b_[0], mid42b_[1], after42b_[0], gone42b_,
                                             100.0 * float((moved42_ > 0.01 * height).mean()),
                                             float(moved42_.max()) / height, end_off42_))

    # the palm eye: one big eye in her right palm, with the right arm first
    presets.apply(s, "PALM_EYE")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.use_lock, s.follow_base = True, True
    check(s.grow_palm_eye and s.grow_eyes == 0 and bpy.ops.mmd_disperse.build() == {"FINISHED"},
          "1.42: built the palm eye preset")
    gob42_ = next(iter(growth42_.objects(s.mask)), None)
    eye_roots42_ = []
    if gob42_ is not None:
        k42_ = np.zeros(len(gob42_.data.vertices), dtype=np.float32)
        gob42_.data.attributes["mmdd_grow_kind"].data.foreach_get("value", k42_)
        eye_roots42_ = [gob42_.data.vertices[3 * n_].co.copy() for n_ in range(len(k42_) // 3)
                        if int(k42_[3 * n_]) == growth42_.GROWTH_KINDS.index("EYE")]
    wrist42_ = motion.rest_head(base.armature, motion.WRISTS[1])
    finger42_ = motion.rest_head(base.armature, motion.FINGERS[1])
    palm42_ = wrist42_ + (finger42_ - wrist42_) * 0.55 if wrist42_ is not None and finger42_ is not None else None
    near42_ = (eye_roots42_[0] - palm42_).length / height if len(eye_roots42_) == 1 and palm42_ is not None else -1.0
    check(len(eye_roots42_) == 1 and 0.0 <= near42_ < 0.06,
          "one eye (%d), in her right palm (%.3f h from its middle)" % (len(eye_roots42_), near42_))
    s.grow_palm_eye = False
    check(not growth42_.objects(s.mask), "palm eye off: nothing grows")
    check(not draw_panels(bpy.context), "panels draw with the 1.42 fibres, bones and palm eye")
    mask42b_ = s.mask
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not bones42_.objects(mask42b_)
          and all(ob_.data.attributes.get(BONE_POINT42_) is None for ob_ in target.meshes),
          "1.42: removed, no bones or marks left")
    for key_, value_ in saved42_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.42 checks")

    # --- 1.43: steam off the new model (身上冒蒸汽) after the big moment, and a creature dropping from the sky
    # (机甲从天而降): whole from the frame it starts falling, landing at the big moment, her gone that frame
    from mmd_disperse import become as become43_

    saved43_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    fps43_ = scene.render.fps / scene.render.fps_base

    def values43_(ob_, names_):
        mod_ = our_modifiers(ob_)[0]
        ids_ = input_identifiers(mod_.node_group)
        return [mod_[ids_[n_]] if n_ in ids_ else None for n_ in names_]

    def puffs43_(obs_, frame_):
        """instances drawn by `obs_` at frame `frame_`"""
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        deps_ = bpy.context.evaluated_depsgraph_get()
        names_ = {ob_.name for ob_ in obs_}
        return sum(1 for inst_ in deps_.object_instances
                   if inst_.is_instance and inst_.parent is not None and inst_.parent.original.name in names_)

    def faces43_(obs_, frame_):
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        dg_ = bpy.context.evaluated_depsgraph_get()
        total_ = 0
        for ob_ in obs_:
            ev_ = ob_.evaluated_get(dg_)
            m_ = ev_.to_mesh()
            total_ += len(m_.polygons)
            ev_.to_mesh_clear()
        return total_

    # steam off the new outfit (on her skeleton here): only in its window, puffs drawn as instances
    s.base, s.target = base_root, target_was33_
    s.trigger, s.finale, s.beat_sync, s.time_warp, s.warp_effect = "NONE", False, False, "NONE", False
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "ORIGIN", "GROW", "SHRINK", "LINEAR"
    s.frame_start, s.frame_end, s.use_lock, s.follow_base, s.moment_at = 40, 160, True, True, "FACE"
    s.particles, s.shockwave, s.soul_enable, s.flame_enable, s.arc_enable = "NONE", False, False, False, False
    s.steam_enable, s.steam_time, s.steam_amount = True, 1.0, 200
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.43: built with steam off the new outfit")
    big43_ = effect._big_frame(s, s.mask, float(s.mask.get(effect.P_WAVE, 0.0)))
    steam43_ = effect._steam_frames(s, s.mask, None, big43_)
    moment43_ = steam43_[0] if steam43_ is not None else -1
    mat43_ = bpy.data.materials.get(materials.STEAM_MATERIAL)
    given43_ = all(abs(v_[0] - moment43_) < 1e-3 and abs(v_[1] - fps43_) < 1e-3 and v_[2] > 0.0 and v_[3] == mat43_
                   for v_ in (values43_(ob_, ("Steam From", "Steam Frames", "Steam Density", "Steam Material"))
                              for ob_ in target.meshes))
    if moment43_ is not None and moment43_ >= 0 and steam43_ is not None:
        before43_ = puffs43_(target.meshes, moment43_ - 2)
        during43_ = puffs43_(target.meshes, moment43_ + 0.5 * fps43_)
        after43_ = puffs43_(target.meshes, moment43_ + fps43_ + 2)
    else:
        before43_ = during43_ = after43_ = -1
    check(mat43_ is not None and given43_ and before43_ == 0 and during43_ > 10 and after43_ == 0,
          "steam from the big moment (frame %s) for %.1f s, its material and density given (%s); puffs %d before, %d "
          "half way, %d after" % (moment43_, s.steam_time, given43_, before43_, during43_, after43_))
    s.steam_enable = False
    off43_ = all(values43_(ob_, ("Steam Frames",))[0] == 0.0 for ob_ in target.meshes)
    check(off43_ and puffs43_(target.meshes, moment43_ + 0.5 * fps43_) == 0, "steam off: no puffs")

    # a creature (the 1.36 set-up) dropping from the sky
    arm43_ = target.armature
    scale_was43_ = tuple(arm43_.scale)
    arm43_.scale = tuple(v_ * 1.25 for v_ in scale_was43_)
    bpy.context.view_layer.update()
    s.use_lock, s.follow_base, s.moment_at, s.edge_glow = False, False, "SWAP", False
    s.become_fit, s.become_rise, s.become_roar, s.become_swell = True, 1.0, False, True
    s.become_from, s.drop_height, s.drop_time = "SKY", 4.0, 0.5
    s.exit_timing, s.venom_enable, s.layer_enable, s.old_surface = "AT_ONCE", False, False, "NONE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.43: built a creature dropping from the sky")
    mask43_ = s.mask
    moment43b_ = mask43_.get(effect.P_MOMENT, -1)
    drop43_ = effect._drop_frames(s, mask43_)
    meshes43_ = [ob_ for ob_ in target.meshes if any(m_.type == "ARMATURE" and m_.object == arm43_
                                                     for m_ in ob_.modifiers)]
    timed43_ = (drop43_ is not None and moment43b_ is not None and moment43b_ >= 0
                and abs(drop43_[0] - (moment43b_ - 0.5 * fps43_)) < 1e-3 and abs(drop43_[1] - 0.5 * fps43_) < 1e-3)
    inputs43_ = all(abs(v_[0] - drop43_[0]) < 1e-3 and v_[1] == 0.0
                    for v_ in (values43_(ob_, ("Whole From", "Swell Width")) for ob_ in meshes43_)) if timed43_ else False
    def up43_(frame_):
        """how far up the creature's pose is lifted (world units) at frame `frame_` (its size empty made anew by
        every sync)"""
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        size_ = become43_.empties(s.mask, become43_.SIZE)
        if not size_:
            return -1.0
        return (arm43_.matrix_world.to_3x3() @ Vector((0.0, 0.0, size_[0].location.z))).z

    if timed43_ and meshes43_:
        high43_ = up43_(drop43_[0] - 2)
        half43_ = up43_(drop43_[0] + 0.5 * drop43_[1])
        landed43_ = up43_(moment43b_ + 1)
        none43_ = faces43_(meshes43_, drop43_[0] - 2)
        whole43_ = faces43_(meshes43_, drop43_[0] + 2)
        her_before43_ = faces43_(base.meshes, moment43b_ - 2)
        her_after43_ = faces43_(base.meshes, moment43b_ + 0.5 * fps43_)
        drop_h43_ = 4.0 * s.size_reference  # (Drop Height times the measured height: here the creature's)
        check(inputs43_ and abs(high43_ - drop_h43_) < 0.01 * drop_h43_ and 0.5 * drop_h43_ < half43_ < 0.95 * drop_h43_
              and abs(landed43_) < 1e-3 * height and none43_ == 0 and whole43_ > 0 and her_before43_ > 0
              and her_after43_ == 0,
              "falling from frame %.1f over %.1f to the big moment (%d), Whole From given, no swell (%s); lifted %.2f, "
              "%.2f, %.4f of its height before, half way and landed; its faces %d before, %d whole as it falls; hers "
              "%d just before, %d after" % (drop43_[0], drop43_[1], moment43b_, inputs43_, high43_ / s.size_reference,
                                            half43_ / s.size_reference, landed43_ / s.size_reference, none43_, whole43_,
                                            her_before43_, her_after43_))
    else:
        check(False, "1.43: a drop (%s), a big moment (%s), creature meshes (%d)" % (drop43_, moment43b_,
                                                                                   len(meshes43_)))
    s.become_from = "HER"
    back_in43_ = all(values43_(ob_, ("Whole From",))[0] >= 1e8 for ob_ in meshes43_)
    check(back_in43_ and abs(up43_(moment43b_ - 10)) < 1e-6 and effect._drop_frames(s, s.mask) is None,
          "out of her again: no drop, nothing lifted")
    check(not draw_panels(bpy.context), "panels draw with the 1.43 options")
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not become43_.empties(mask43_),
          "1.43: removed, no empties left")
    arm43_.scale = scale_was43_
    bpy.context.view_layer.update()
    # the two presets
    presets.apply(s, "TITAN_STEAM")
    titan43_ = s.steam_enable and s.become_back and abs(s.become_rise - 2.0) < 1e-6 and s.entrance == "POOF"
    presets.apply(s, "MECH_DROP")
    mech43_ = s.become_from == "SKY" and s.exit_timing == "AT_ONCE" and s.shockwave and not s.steam_enable
    check(titan43_ and mech43_, "the steaming titan (%s) and the mech from the sky (%s)" % (titan43_, mech43_))
    for key_, value_ in saved43_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.43 checks")

    # --- 1.44: the pieces flying in land as armour goes on (Landing Moves: marked on the new outfit's points by body
    # part, the way along each limb), sparks fly as they lock, the picture shakes as they land (keyed on the mask, a
    # Translate node in the compositor), and panels flip on about an edge instead of flying (Fly From: Flip On)
    from mmd_disperse import compositor as compositor44_, landing as landing44_, model as mdl44_

    saved44_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}

    def values44_(ob_, names_):
        mod_ = our_modifiers(ob_)[0]
        ids_ = input_identifiers(mod_.node_group)
        return [mod_[ids_[n_]] if n_ in ids_ else None for n_ in names_]

    def points44_(ob_, frame_):
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        dg_ = bpy.context.evaluated_depsgraph_get()
        ev_ = ob_.evaluated_get(dg_)
        m_ = ev_.to_mesh()
        co_ = np.empty(len(m_.vertices) * 3)
        m_.vertices.foreach_get("co", co_)
        w_ = np.array(ob_.matrix_world)
        out_ = co_.reshape(-1, 3) @ w_[:3, :3].T + w_[:3, 3]
        ev_.to_mesh_clear()
        return out_

    def instances44_(obs_, frame_):
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        deps_ = bpy.context.evaluated_depsgraph_get()
        names_ = {ob_.name for ob_ in obs_}
        return sum(1 for inst_ in deps_.object_instances
                   if inst_.is_instance and inst_.parent is not None and inst_.parent.original.name in names_)

    s.base, s.target = base_root, target_was33_
    presets.apply(s, "ARMOR_CLICK")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.use_lock, s.follow_base, s.finale = True, True, False
    check(s.land_moves and s.lock_sparks == 4 and s.lock_shake > 0.0 and bpy.ops.mmd_disperse.build() == {"FINISHED"},
          "1.44: built the armour that clicks on")
    main44_ = max(target.meshes, key=lambda ob_: len(ob_.data.vertices))
    mv44_ = main44_.data.attributes.get(landing44_.ATTR_MOVE)
    way44_ = main44_.data.attributes.get(landing44_.ATTR_LIMB_WAY)
    moves44_ = np.zeros(len(main44_.data.vertices), dtype=np.float32)
    ways44_ = np.zeros(len(main44_.data.vertices) * 3, dtype=np.float32)
    if mv44_ is not None and way44_ is not None:
        mv44_.data.foreach_get("value", moves44_)
        way44_.data.foreach_get("vector", ways44_)
    ways44_ = ways44_.reshape(-1, 3)
    tally44_ = {int(k_): int((moves44_ == k_).sum()) for k_ in np.unique(moves44_)}
    # the forearms' points: their way along the forearm, from the elbow to the wrist
    parts44_ = arrival.vertex_parts(main44_)
    fore44_ = np.array([p_ == "FOREARMS" for p_ in parts44_])
    along44_ = []
    for side_ in range(2):
        e_ = motion.rest_head(target.armature, ("ひじ.L", "左ひじ") if side_ == 0 else ("ひじ.R", "右ひじ"))
        w_ = motion.rest_head(target.armature, motion.WRISTS[side_])
        if e_ is not None and w_ is not None:
            along44_.append(np.array(main44_.matrix_world.inverted().to_3x3() @ (w_ - e_).normalized()))
    lined44_ = 0.0
    if fore44_.any() and len(along44_) == 2:
        ok_ = [max(float(np.dot(ways44_[i_], a_)) for a_ in along44_) for i_ in np.nonzero(fore44_)[0][::23]]
        lined44_ = float(np.mean(np.array(ok_) > 0.8))
    given44_ = all(bool(v_[0]) and not v_[1] and abs(v_[2] - 4.0) < 1e-6 and v_[3] > 0.0
                   for v_ in (values44_(ob_, ("Land Moves", "Hinge", "Lock Sparks", "Land Reach"))
                              for ob_ in target.meshes))
    check(mv44_ is not None and way44_ is not None and all(tally44_.get(k_, 0) > 0 for k_ in (0, 1, 2))
          and lined44_ > 0.8 and given44_,
          "the new outfit's points marked: %s (closing in, sliding on, clicking down); %.0f%% of the forearms' ways run "
          "elbow to wrist; the inputs given (%s)" % (tally44_, 100.0 * lined44_, given44_))
    # the shake: keyed on the mask, the busiest frames 1, a Translate node driven by it
    fc44_ = next((fc_ for fc_ in (s.mask.animation_data.action.fcurves if s.mask.animation_data else ())
                  if fc_.data_path == '["%s"]' % landing44_.P_SHAKE), None)
    keys44_ = [k_.co[1] for k_ in fc44_.keyframe_points] if fc44_ is not None else []
    tree44_ = compositor44_._existing_tree(scene)
    node44_ = tree44_.nodes.get(compositor44_.SHAKE) if tree44_ is not None else None
    driven44_ = node44_ is not None and all(
        any(d_.data_path == 'nodes["%s"].inputs[%d].default_value' % (compositor44_.SHAKE, i_)
            for d_ in (tree44_.animation_data.drivers if tree44_.animation_data else ())) for i_ in (1, 2))
    check(len(keys44_) > 10 and abs(max(keys44_) - 1.0) < 1e-6 and min(keys44_) >= 0.0 and node44_ is not None
          and driven44_,
          "the shake keyed on the mask (%d keys, up to %.2f), a Translate node driven by it (%s, %s)"
          % (len(keys44_), max(keys44_) if keys44_ else -1.0, node44_ is not None, driven44_))
    # mid-way some pieces land along their moves (off: straight in), at the end all of them in place; sparks
    mid44_ = (s.frame_start + s.frame_end) // 2
    on_mid44_ = points44_(main44_, mid44_)
    on_end44_ = points44_(main44_, s.frame_end + 20)
    sparks44_ = max(instances44_(target.meshes, f_) for f_ in (mid44_ - 10, mid44_, mid44_ + 10))
    s.land_moves, s.lock_sparks = False, 0
    unmarked44_ = main44_.data.attributes.get(landing44_.ATTR_MOVE) is None
    off_mid44_ = points44_(main44_, mid44_)
    off_end44_ = points44_(main44_, s.frame_end + 20)
    no_sparks44_ = instances44_(target.meshes, mid44_)
    same44_ = len(on_mid44_) == len(off_mid44_) > 0 and len(on_end44_) == len(off_end44_)
    moved44_ = np.linalg.norm(on_mid44_ - off_mid44_, axis=1) if same44_ else np.zeros(1)
    end44_ = float(np.abs(on_end44_ - off_end44_).max()) / height if same44_ and len(on_end44_) else 1e9
    check(same44_ and float((moved44_ > 0.01 * height).mean()) > 0.001 and end44_ < 1e-4 and unmarked44_
          and sparks44_ > 0 and no_sparks44_ == 0,
          "mid-way %.1f%% of the points on a landing move (up to %.2f h off), at the end all in place (%.6f h off); "
          "off: marks gone (%s); sparks %d, %d without" % (100.0 * float((moved44_ > 0.01 * height).mean()),
                                                         float(moved44_.max()) / height, end44_, unmarked44_,
                                                         sparks44_, no_sparks44_))
    # a time effect that puts the mask's keys into a strip of its own (rewind and replay here) keeps them: the shake's
    # keys go into that same action (an action of their own took the radius keys' place); two syncs later the radius
    # keys and the big moment are still there, and with the time effect off the mask's action holds both again
    from mmd_disperse import timewarp as timewarp44_

    s.moment_at, s.use_lock = "FACE", False
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.44: rebuilt with the big moment at her face")
    s.time_warp, s.warp_length = "REWIND", 2.0
    effect.sync(s)
    effect.sync(s)
    shake_path44_ = '["%s"]' % landing44_.P_SHAKE
    act44_ = timewarp44_.strip_action(s.mask)[0]
    paths44_ = sorted({fc_.data_path for fc_ in act44_.fcurves}) if act44_ is not None else []
    warped44_ = bool(timewarp44_._warped(s.mask)) and s.mask.animation_data.action is None
    moment44_ = int(s.mask.get(effect.P_MOMENT, -1))
    own44_ = [a_.name for a_ in bpy.data.actions if a_.name.endswith(" Shake")]
    s.time_warp = "NONE"
    act44_ = s.mask.animation_data.action if s.mask.animation_data else None
    back44_ = sorted({fc_.data_path for fc_ in act44_.fcurves}) if act44_ is not None else []
    check(warped44_ and "scale" in paths44_ and shake_path44_ in paths44_ and moment44_ >= 0 and not own44_
          and "scale" in back44_ and shake_path44_ in back44_,
          "rewind and replay: the shake's keys in the warped radius action (%s, %s), the big moment kept (%d), no "
          "action of their own (%s); time effect off: the mask's action holds both again (%s)"
          % (warped44_, paths44_, moment44_, own44_, back44_))
    s.moment_at, s.use_lock = saved44_["moment_at"], True
    s.lock_shake = 0.0
    tree44_ = compositor44_._existing_tree(scene)
    check((tree44_ is None or tree44_.nodes.get(compositor44_.SHAKE) is None)
          and landing44_.P_SHAKE not in s.mask, "shake off: no node, no keys")
    # panels flipping on: nothing flies far, all in place at the end
    presets.apply(s, "HINGE_FLIP")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.use_lock, s.follow_base = True, True
    check(s.fly_from == "HINGE" and bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.44: built the panels flipping on")
    hinge_in44_ = all(bool(values44_(ob_, ("Hinge",))[0]) and not values44_(ob_, ("Land Moves",))[0]
                      for ob_ in target.meshes)
    lo44_, hi44_ = mdl44_.rest_bounds(target.meshes)
    far44_ = -1.0
    if lo44_ is not None:
        pts_ = points44_(main44_, (s.frame_start + s.frame_end) // 2)
        lo_, hi_ = np.array(lo44_), np.array(hi44_)
        out_ = np.maximum(np.maximum(lo_ - pts_, pts_ - hi_), 0.0)
        far44_ = float(np.linalg.norm(out_, axis=1).max()) / height if len(pts_) else 0.0
    end_pts44_ = points44_(main44_, s.frame_end + 20)
    s.fly_from = "AROUND"
    around_end44_ = points44_(main44_, s.frame_end + 20)
    s.fly_from = "HINGE"
    settled44_ = (float(np.abs(end_pts44_ - around_end44_).max()) / height
                  if len(end_pts44_) == len(around_end44_) and len(end_pts44_) else 1e9)
    check(hinge_in44_ and 0.0 <= far44_ < 0.35 and settled44_ < 1e-4,
          "hinged: no flight (%s); mid-way nothing more than %.2f h outside her body's box; at the end all in place "
          "(%.6f h off flying in)" % (hinge_in44_, far44_, settled44_))
    check(not draw_panels(bpy.context), "panels draw with the 1.44 options")
    mask44_ = s.mask
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"}
          and all(ob_.data.attributes.get(landing44_.ATTR_MOVE) is None for ob_ in target.meshes),
          "1.44: removed, no marks left")
    for key_, value_ in saved44_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.44 checks")

    # --- 1.45: the empty clothes falling (人去衣落: the husk without her skin, hair and face drops to the floor and
    # piles up there) and the clouds parting over her (云层开洞: a disc of cloud whose hole opens round the big moment,
    # a spot light shining down through it)
    from mmd_disperse import clouds as clouds45_, vanish as vanish45_
    from mmd_disperse.node_groups import ATTR_SKIN as SKIN45_

    saved45_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}

    def world45_(obs_, frame_):
        """the husk's points (world) drawn by `obs_` at frame `frame_` (those with disperse_husk), and all the faces"""
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        dg_ = bpy.context.evaluated_depsgraph_get()
        out_, faces_ = [], 0
        for ob_ in obs_:
            ev_ = ob_.evaluated_get(dg_)
            m_ = ev_.to_mesh()
            co_ = np.empty(len(m_.vertices) * 3)
            m_.vertices.foreach_get("co", co_)
            w_ = np.array(ob_.matrix_world)
            pts_ = co_.reshape(-1, 3) @ w_[:3, :3].T + w_[:3, 3]
            h_ = m_.attributes.get("disperse_husk")
            if h_ is not None and h_.domain == "POINT" and len(h_.data) == len(pts_):
                hv_ = np.zeros(len(pts_), dtype=np.float32)
                h_.data.foreach_get("value", hv_)
                out_.append(pts_[hv_ > 0.0])
            faces_ += len(m_.polygons)
            ev_.to_mesh_clear()
        return (np.concatenate(out_) if out_ else np.zeros((0, 3))), faces_

    s.base, s.target = base_root, target_was33_
    presets.apply(s, "VANISH")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.follow_base = True  # (the preset: no locked parts, the person goes, her face and hair too)
    check(s.exit_style == "HUSK" and s.husk_away == "COLLAPSE" and not s.use_lock
          and bpy.ops.mmd_disperse.build() == {"FINISHED"},
          "1.45: built the empty clothes falling")
    names45_ = sorted({sl_.material.name for ob_ in base.meshes for sl_ in ob_.material_slots if sl_.material})
    skins45_ = [n_ for n_ in names45_ if vanish45_.is_skin(n_)]
    marked45_ = 0
    for ob_ in base.meshes:
        attr_ = ob_.data.attributes.get(SKIN45_)
        if attr_ is not None and len(attr_.data):
            v_ = np.zeros(len(attr_.data), dtype=np.float32)
            attr_.data.foreach_get("value", v_)
            marked45_ += int((v_ > 0.5).sum())
    print("1.45 old outfit materials:", names45_, "skin:", skins45_)
    wave45_ = float(s.mask.get(effect.P_WAVE, 0.0))
    at45_ = effect._frame_at(s.mask, effect._moment(s, wave45_, s.mask))
    full45_ = sum(len(ob_.data.polygons) for ob_ in base.meshes)
    floor45_ = float(min(mdl_pts_[:, 2].min() for mdl_pts_ in (rest_points_world(ob_) for ob_ in base.meshes)))
    if at45_ is not None:
        hold45_ = s.husk_hold * wave45_
        span45_ = s.husk_time * wave45_
        hang_f_ = effect._frame_at(s.mask, effect._moment(s, wave45_, s.mask) + 0.5 * hold45_) or at45_ + 1
        down_f_ = effect._frame_at(s.mask, effect._moment(s, wave45_, s.mask) + hold45_ + 1.05 * span45_)
        hang45_, hang_faces45_ = world45_(base.meshes, hang_f_)
        down45_, _down_faces = world45_(base.meshes, down_f_ if down_f_ is not None else s.frame_end + 5)
        top_hang45_ = float(hang45_[:, 2].max() - floor45_) / height if len(hang45_) else -1.0
        top_down45_ = float(down45_[:, 2].max() - floor45_) / height if len(down45_) else -1.0
        _hang_all, after_faces45_ = world45_(base.meshes, hang_f_ + 8)
        check(bool(skins45_) and "Body" in skins45_ and marked45_ > 0 and 0 < after_faces45_ < full45_
              and top_hang45_ > 0.6 and 0.0 <= top_down45_ < 0.2,
              "her skin marked (%d faces of %d skin materials: %s); the husk hanging at the moment (frame %.1f), up to "
              "%.2f h, %d faces drawn a little later of her %d (no skin); fallen, up to %.2f h"
              % (marked45_, len(skins45_), skins45_, at45_, top_hang45_, after_faces45_, full45_, top_down45_))
    else:
        check(False, "1.45: no moment for the husk")
    s.husk_away = "CRUMBLE"
    check(all(ob_.data.attributes.get(SKIN45_) is None for ob_ in base.meshes), "crumbling instead: no skin marks")

    # the clouds parting
    presets.apply(s, "CLOUD_BREAK")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.use_lock, s.follow_base = True, True
    check(s.cloud_enable and bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.45: built the clouds parting")
    obs45_ = clouds45_.objects(s.mask)
    disc45_ = next((ob_ for ob_ in obs45_ if ob_.type == "MESH"), None)
    lamp45_ = next((ob_ for ob_ in obs45_ if ob_.type == "LIGHT"), None)

    def cloud_at45_(frame_):
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        d_ = next((ob_ for ob_ in clouds45_.objects(s.mask) if ob_.type == "MESH"), None)
        l_ = next((ob_ for ob_ in clouds45_.objects(s.mask) if ob_.type == "LIGHT"), None)
        return (float(d_[clouds45_.HOLE]) if d_ is not None else -1.0), (l_.data.energy if l_ is not None else -1.0)

    hole0_, light0_ = cloud_at45_(s.frame_start - 10)
    hole1_, light1_ = cloud_at45_(s.frame_end + 30)
    high45_ = (disc45_.location.z - floor45_) / height if disc45_ is not None else -1.0
    check(disc45_ is not None and lamp45_ is not None and disc45_.data.materials[0].name == materials.CLOUD_MATERIAL
          and abs(high45_ - clouds45_.CLOUD_HEIGHT) < 0.02 and hole0_ == 0.0 and light0_ == 0.0
          and abs(hole1_ - 1.0) < 1e-6 and light1_ > 0.0 and lamp45_.data.type == "SPOT",
          "a disc of cloud %.2f of her height over the floor in its material and a spot light; the hole %.2f, the "
          "light %.1f W before, %.2f and %.1f W after" % (high45_, hole0_, light0_, hole1_, light1_))
    s.cloud_enable = False
    check(not clouds45_.objects(s.mask), "clouds off: none")
    check(not draw_panels(bpy.context), "panels draw with the 1.45 options")
    s.cloud_enable = True
    # the shell of light: the veil's light style on the new outfit's materials, cracking next to the edge
    presets.apply(s, "LIGHT_SHELL")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.use_lock, s.follow_base = True, True
    check(s.holo_enable and s.holo_style == "LIGHT" and bpy.ops.mmd_disperse.build() == {"FINISHED"},
          "1.45: built the shell of light")
    mats45_ = {sl_.material for ob_ in target.meshes for sl_ in ob_.material_slots if sl_.material is not None}
    lit45_ = [m_ for m_ in mats45_ if m_.get(materials.P_HOLO) == "LIGHT"]
    cracked45_ = all(m_.node_tree.nodes.get(materials.HOLO + " Crack Line") is not None
                     and m_.node_tree.nodes.get(materials.HOLO + " Lines").feature == "DISTANCE_TO_EDGE"
                     for m_ in lit45_)
    check(len(lit45_) > 0 and cracked45_, "the shell of light on %d of the new outfit's %d materials, cracks in it (%s)"
          % (len(lit45_), len(mats45_), cracked45_))
    mask45_ = s.mask
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not clouds45_.objects(mask45_)
          and all(ob_.data.attributes.get(SKIN45_) is None for ob_ in base.meshes),
          "1.45: removed, no clouds or skin marks left")
    check(not any(m_.get(materials.P_HOLO) for m_ in mats45_), "and no shell of light left on the materials")
    for key_, value_ in saved45_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.45 checks")

    # --- 1.46: wings unfolding from her back as the change reaches her shoulder blades (翅膀展开), their feathers growing
    # out from root to tip, and the fallen angel's folding up on the big moment to open again as black bat wings (堕天)
    from mmd_disperse import wings as wings46_
    from mmd_disperse.node_groups import ATTR_WING as WING46_

    saved46_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}

    def wings_at46_(frame_):
        """(faces, how far out to either side of her middle the wings reach (world, her height's units), styles drawn)"""
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        ob_ = next(iter(wings46_.objects(s.mask)), None)
        if ob_ is None:
            return -1, -1.0, set()
        dg_ = bpy.context.evaluated_depsgraph_get()
        ev_ = ob_.evaluated_get(dg_)
        m_ = ev_.to_mesh()
        co_ = np.empty(len(m_.vertices) * 3)
        m_.vertices.foreach_get("co", co_)
        pts_ = co_.reshape(-1, 3) @ np.array(ob_.matrix_world)[:3, :3].T + np.array(ob_.matrix_world)[:3, 3]
        styles_ = set()
        a_ = m_.attributes.get(WING46_)
        if a_ is not None and len(a_.data):
            v_ = np.zeros(len(a_.data) * 3, dtype=np.float32)
            a_.data.foreach_get("vector", v_)
            styles_ = set(int(round(x_)) for x_ in v_.reshape(-1, 3)[:, 0])
        out_ = (len(m_.polygons), float(np.abs(pts_[:, 0] - middle46_).max()) / height if len(pts_) else 0.0, styles_)
        ev_.to_mesh_clear()
        return out_

    s.base, s.target = base_root, target_was33_
    presets.apply(s, "ANGEL_WINGS")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.use_lock, s.follow_base, s.finale, s.moment_at = True, True, False, "FACE"
    check(s.wings_enable and bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.46: built the wings of light")
    pts46_ = np.concatenate([rest_points_world(ob_) for ob_ in target.meshes])
    middle46_ = float((pts46_[:, 0].min() + pts46_[:, 0].max()) / 2.0)
    obs46_ = wings46_.objects(s.mask)
    wo46_ = obs46_[0] if obs46_ else None
    mods46_ = [m_.type for m_ in wo46_.modifiers] if wo46_ else []
    check(len(obs46_) == 1 and len(wo46_.data.vertices) == 6 and mods46_ == ["ARMATURE", "NODES"]
          and wo46_.modifiers[0].object == target.armature,
          "one wings object: two wings of three points (%d), carried by the new outfit's armature (%s)"
          % (len(wo46_.data.vertices) if wo46_ else -1, mods46_))
    before46_ = wings_at46_(s.frame_start - 10)
    end46_ = wings_at46_(s.frame_end + 25)
    span46_ = s.wings_span / height
    check(before46_[0] == 0 and end46_[0] > 0 and end46_[2] == {0} and end46_[1] > 0.6 * span46_,
          "no wings before the change; at the end open, %d faces, reaching %.2f h out to the side (span %.2f h), "
          "feathers (%s)" % (end46_[0], end46_[1], span46_, sorted(end46_[2])))
    # the fallen angel: folded just before the big moment, bat wings after it
    s.wings_fall = True
    big46_ = s.mask.get(effect.P_MOMENT, -1)
    if big46_ is None or big46_ < 0:
        big46_ = effect._big_frame(s, s.mask, float(s.mask.get(effect.P_WAVE, 0.0)))
    fps46_ = scene.render.fps / scene.render.fps_base
    if big46_ is not None and big46_ >= 0:
        shut46_ = wings_at46_(big46_ - 1)
        open46_ = wings_at46_(big46_ + wings46_.FALL * fps46_ * 1.5 + 20)
        check(open46_[2] == {4} and shut46_[1] < 0.75 * open46_[1] and 4 not in shut46_[2],
              "fallen angel: folded to %.2f h just before the big moment (frame %d, %s), open again as bat wings to "
              "%.2f h (%s)" % (shut46_[1], big46_, sorted(shut46_[2]), open46_[1], sorted(open46_[2])))
    else:
        check(False, "1.46: no big moment for the fallen angel")
    s.wings_enable = False
    check(not wings46_.objects(s.mask), "wings off: none")
    check(not draw_panels(bpy.context), "panels draw with the 1.46 options")
    s.wings_enable = True
    presets.apply(s, "FALLEN_ANGEL")
    fallen46_ = s.wings_fall and s.grow_horns and s.grow_tail and s.grow_on == "NEW"
    presets.apply(s, "GOLD_WINGS")
    gold46_ = s.wings_style == "GOLD" and s.wings_span > 0.6 * height
    check(fallen46_ and gold46_, "the fallen angel (%s) and the gilded wings (%s)" % (fallen46_, gold46_))
    mask46_ = s.mask
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not wings46_.objects(mask46_), "1.46: removed, no wings")
    for key_, value_ in saved46_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.46 checks")

    # --- 1.47: her shadow changes first (影子先变): a shadow-only twin of the creature's meshes from Shadow Lead before
    # the big moment to it, her materials letting shadow rays through then (hashed shadows), a wall and a hard light
    from mmd_disperse import umbra as umbra47_

    saved47_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    arm47_ = target.armature
    scale_was47_ = tuple(arm47_.scale)
    arm47_.scale = tuple(v_ * 1.25 for v_ in scale_was47_)
    bpy.context.view_layer.update()
    s.base, s.target = base_root, target_root
    s.trigger, s.finale, s.beat_sync, s.time_warp, s.warp_effect = "NONE", False, False, "NONE", False
    s.path, s.seeds, s.entrance, s.exit_style, s.easing = "SURFACE", "LIMBS", "GROW", "SHRINK", "LINEAR"
    s.frame_start, s.frame_end, s.use_lock, s.follow_base, s.moment_at = 40, 160, False, False, "FACE"
    s.venom_enable, s.layer_enable, s.old_surface, s.edge_glow, s.become_from = False, False, "NONE", False, "HER"
    s.become_fit, s.become_rise, s.become_roar, s.become_swell, s.become_back = True, 1.0, False, False, False
    s.umbra_enable, s.umbra_lead, s.umbra_wall = True, 1.0, True
    shadows_were47_ = {sl_.material.name: getattr(sl_.material, "shadow_method", None)
                       for ob_ in base.meshes for sl_ in ob_.material_slots if sl_.material is not None}
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.47: built a creature whose shadow comes first")
    fps47_ = scene.render.fps / scene.render.fps_base
    moment47_ = s.mask.get(effect.P_MOMENT, -1)
    meshes47_ = [ob_ for ob_ in target.meshes if any(m_.type == "ARMATURE" and m_.object == arm47_
                                                     for m_ in ob_.modifiers)]
    obs47_ = umbra47_.objects(s.mask)
    twins47_ = [ob_ for ob_ in obs47_ if ob_.get("mmd_disperse_umbra_twin")]
    walls47_ = [ob_ for ob_ in obs47_ if ob_.type == "MESH" and not ob_.get("mmd_disperse_umbra_twin")]
    lamps47_ = [ob_ for ob_ in obs47_ if ob_.type == "LIGHT"]
    shared47_ = sorted(t_.data.name for t_ in twins47_) == sorted(ob_.data.name for ob_ in meshes47_)
    dressed47_ = all(sl_.link == "OBJECT" and sl_.material is not None
                     and sl_.material.name == materials.UMBRA_MATERIAL for t_ in twins47_ for sl_ in t_.material_slots)
    window47_ = (moment47_ - s.umbra_lead * fps47_, float(moment47_))

    def window_of47_(ob_):
        mod_ = ob_.modifiers.get("MMD Disperse Window")
        if mod_ is None or mod_.node_group is None:
            return None
        items_ = (mod_.node_group.interface.items_tree if hasattr(mod_.node_group, "interface")
                  else mod_.node_group.inputs)
        ids_ = {i_.name: i_.identifier for i_ in items_ if getattr(i_, "in_out", "INPUT") == "INPUT"}
        return mod_[ids_["From"]], mod_[ids_["Until"]]

    timed47_ = all(window_of47_(t_) is not None and abs(window_of47_(t_)[0] - window47_[0]) < 1e-3
                   and abs(window_of47_(t_)[1] - window47_[1]) < 1e-3 for t_ in twins47_)
    her_mats47_ = {sl_.material for ob_ in base.meshes for sl_ in ob_.material_slots if sl_.material is not None}
    cut47_ = all(m_.get(materials.P_UMBRA) is not None and m_.node_tree.nodes.get(materials.UMBRA + " Window")
                 is not None and getattr(m_, "shadow_method", "HASHED") == "HASHED" for m_ in her_mats47_)
    check(moment47_ is not None and moment47_ >= 0 and len(twins47_) == len(meshes47_) > 0 and shared47_
          and dressed47_ and timed47_ and len(walls47_) == 1 and len(lamps47_) == 1 and cut47_,
          "a shadow twin for each of its %d meshes on the same mesh (%s), all in the shadow-only material (%s), shown "
          "from frame %.1f to the big moment (%d) (%s); a wall and a lamp; her %d materials cut for shadow rays, "
          "hashed (%s)" % (len(meshes47_), shared47_, dressed47_, window47_[0], moment47_, timed47_,
                           len(her_mats47_), cut47_))

    def twin_faces47_(frame_):
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        dg_ = bpy.context.evaluated_depsgraph_get()
        total_ = 0
        for t_ in umbra47_.objects(s.mask):
            if t_.get("mmd_disperse_umbra_twin"):
                ev_ = t_.evaluated_get(dg_)
                m_ = ev_.to_mesh()
                total_ += len(m_.polygons)
                ev_.to_mesh_clear()
        some_ = next(iter(her_mats47_), None)
        node_ = some_.node_tree.nodes.get(materials.UMBRA + " Window") if some_ is not None else None
        return total_, (node_.outputs[0].default_value if node_ is not None else -1.0)

    before47_ = twin_faces47_(window47_[0] - 2)
    inside47_ = twin_faces47_(window47_[0] + 2)
    after47_ = twin_faces47_(window47_[1] + 2)
    check(before47_ == (0, 0.0) and inside47_[0] > 0 and inside47_[1] == 1.0 and after47_ == (0, 0.0),
          "the twin's faces and her shadow cut: %s before, %s inside the window, %s after" % (before47_, inside47_,
                                                                                            after47_))
    s.umbra_enable = False
    back47_ = all(m_.get(materials.P_UMBRA) is None and getattr(m_, "shadow_method", None)
                  == shadows_were47_.get(m_.name) for m_ in her_mats47_)
    check(not umbra47_.objects(s.mask) and back47_, "off: no twins, wall or lamp; her materials as they were (%s)"
          % back47_)
    s.umbra_enable = True
    check(not draw_panels(bpy.context), "panels draw with the 1.47 options")
    mask47_ = s.mask
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not umbra47_.objects(mask47_)
          and all(m_.get(materials.P_UMBRA) is None for m_ in her_mats47_), "1.47: removed, nothing left")
    arm47_.scale = scale_was47_
    bpy.context.view_layer.update()
    presets.apply(s, "SHADOW_FIRST")
    shadow47_ = s.umbra_enable and s.umbra_wall and s.become_fit
    presets.apply(s, "CLOTHES_BURST")
    burst47_ = s.exit_style == "CHUNKS" and s.become_swell and s.old_bulges > 0.0
    check(shadow47_ and burst47_, "the presets: shadow first (%s), clothes burst (%s)" % (shadow47_, burst47_))
    for key_, value_ in saved47_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.47 checks")

    # --- 1.48: the ceiling-fan shot (吊扇俯拍): the riding camera rises over her chest and looks straight down for the
    # change (Overhead), a ceiling fan's four wide blades round a lamp turning in front of it (Ceiling Fan)
    from mmd_disperse import cover as cover48_, shots as shots48_

    saved48_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    if scene.camera is None:
        cam48_ = bpy.data.objects.new("MMDD Test Camera 48", bpy.data.cameras.new("MMDD Test Camera 48"))
        scene.collection.objects.link(cam48_)
        cam48_.location = (0.0, -3.0 * height, 0.55 * height)
        cam48_.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = cam48_
    s.base, s.target = base_root, target_was33_
    presets.apply(s, "CEILING_FAN")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.use_lock, s.follow_base = True, True
    check(s.cover_style == "CEILING" and s.shot_style == "OVERHEAD" and bpy.ops.mmd_disperse.build() == {"FINISHED"},
          "1.48: built the ceiling-fan shot")
    big48_ = effect._big_frame(s, s.mask, float(s.mask.get(effect.P_WAVE, 0.0)))
    rides48_ = [ob_ for ob_ in shots48_.shot_objects(s.mask) if ob_.get(shots48_.P_ROLE) == "RIDE"]
    fans48_ = [ob_ for ob_ in cover48_.objects(s.mask) if ob_.type == "MESH"]
    fps48_ = scene.render.fps / scene.render.fps_base
    focus48_ = effect._focus(s.mask)
    if big48_ is not None and rides48_ and fans48_ and focus48_ is not None:
        ride48_ = rides48_[0]
        half48_ = max(int(round(0.5 * s.shot_length * fps48_)), 4)

        def view48_(frame_):
            scene.frame_set(int(round(frame_)))
            bpy.context.view_layer.update()
            mw_ = ride48_.matrix_world
            look_ = (mw_.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
            return mw_.translation.copy(), look_

        at48_, look48_ = view48_(big48_)
        user48_ = shots48_.user_camera(scene, s.mask)
        before48_, _look = view48_(big48_ - half48_ - 5)
        up48_ = (at48_.z - focus48_[2]) / height
        over48_ = math.hypot(at48_.x - focus48_[0], at48_.y - focus48_[1]) / height
        on_user48_ = (before48_ - user48_.matrix_world.translation).length / height if user48_ else 1e9
        fan48_ = fans48_[0]
        part48_ = fan48_.data.attributes.get("mmdd_part")
        parts_ = np.zeros(len(fan48_.data.vertices), dtype=np.float32)
        if part48_ is not None:
            part48_.data.foreach_get("value", parts_)
        blades48_ = int((parts_ < 0.5).sum()) // 175  # (each blade: 25 x 7 points)
        check(abs(up48_ - shots48_.OVERHEAD_UP) < 0.05 and over48_ < 0.05 and look48_.z < -0.99 and on_user48_ < 1e-3
              and fan48_.parent == ride48_ and blades48_ == cover48_.CEILING_BLADES,
              "at the big moment (frame %d) the camera %.2f h over her chest (%.3f h aside), looking down (%.3f); "
              "before it on the scene camera (%.4f h off); a fan of %d blades on it (%s)"
              % (big48_, up48_, over48_, look48_.z, on_user48_, blades48_, fan48_.parent == ride48_))
    else:
        check(False, "1.48: a big moment (%s), the riding camera (%d), the fan (%d)" % (big48_, len(rides48_),
                                                                                       len(fans48_)))
    check(not draw_panels(bpy.context), "panels draw with the 1.48 options")
    mask48_ = s.mask
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not shots48_.shot_objects(mask48_)
          and not cover48_.objects(mask48_), "1.48: removed, no cameras or fan left")
    for key_, value_ in saved48_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.48 checks")

    # --- 1.49: the belt wrapping round her (腰带缠腰): a ring of points round her waist carried by her armature, growing
    # out of the buckle both ways round her just before the front sets off, closing at her back, fading once the new
    # outfit has covered her waist
    from mmd_disperse import belt as belt49_

    saved49_ = {p_.identifier: plain32_(getattr(s, p_.identifier)) for p_ in s.bl_rna.properties
                if not p_.is_readonly and p_.type not in ("POINTER", "COLLECTION")
                and p_.identifier not in ("rna_type", "name")}
    s.base, s.target = base_root, target_was33_
    presets.apply(s, "BELT_WRAP")
    s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = 40, 160, "NONE", "NONE", False
    s.use_lock, s.follow_base = True, True
    check(s.belt_enable and bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.49: built the henshin belt")
    fps49_ = scene.render.fps / scene.render.fps_base
    first49_ = effect._first_key(s.mask)
    obs49_ = belt49_.objects(s.mask)
    bo49_ = obs49_[0] if obs49_ else None
    mods49_ = [m_.type for m_ in bo49_.modifiers] if bo49_ else []
    waist49_ = motion.rest_head(base.armature, ("下半身", "lower body"))
    zs49_ = [v_.co.z for v_ in bo49_.data.vertices] if bo49_ else []
    level49_ = (max(abs(z_ - waist49_.z) for z_ in zs49_) / height) if zs49_ and waist49_ is not None else 1e9
    check(len(obs49_) == 1 and len(bo49_.data.vertices) == belt49_.POINTS and mods49_ == ["ARMATURE", "NODES"]
          and level49_ < 0.05 and first49_ is not None,
          "one belt: a ring of %d points round her waist (within %.3f h of her waist's height), carried by her armature "
          "(%s)" % (len(bo49_.data.vertices) if bo49_ else -1, level49_, mods49_))

    def belt_at49_(frame_):
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        ob_ = next(iter(belt49_.objects(s.mask)), None)
        if ob_ is None:
            return -1
        dg_ = bpy.context.evaluated_depsgraph_get()
        ev_ = ob_.evaluated_get(dg_)
        m_ = ev_.to_mesh()
        n_ = len(m_.polygons)
        ev_.to_mesh_clear()
        return n_

    if first49_ is not None:
        wrap_ = belt49_.BELT_TIME * fps49_
        before49_ = belt_at49_(first49_ - wrap_ - 2)
        half49_ = belt_at49_(first49_ - 0.5 * wrap_)
        closed49_ = belt_at49_(first49_ + 1)
        end49_ = belt_at49_(s.frame_end + 30)
        check(before49_ == 0 and 0 < half49_ < closed49_ and end49_ == 0,
              "its faces: %d before it wraps, %d half way round, %d closed as the front sets off (frame %.1f), %d once "
              "the new outfit has her waist" % (before49_, half49_, closed49_, first49_, end49_))
    s.belt_enable = False
    check(not belt49_.objects(s.mask), "belt off: none")
    check(not draw_panels(bpy.context), "panels draw with the 1.49 options")
    s.belt_enable = True
    mask49_ = s.mask
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not belt49_.objects(mask49_), "1.49: removed, no belt")
    was49_ = s.origin_bone
    presets.apply(s, "MINI_ARMOR")  # (with no effect built: nothing to sync)
    check(was49_ == "下半身" and s.origin_bone == "",
          "the next preset starts from its own bone again, not the belt's (%r, then %r)" % (was49_, s.origin_bone))
    for key_, value_ in saved49_.items():
        if plain32_(getattr(s, key_)) != value_:
            try:
                setattr(s, key_, value_)
            except (AttributeError, TypeError, ValueError, RuntimeError):
                pass
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.49 checks")

    # --- 1.50a: the armour (装甲): up out of a magic circle on the floor, a hiss of steam as pieces lock, the body parts
    # clicking on with the beat of the music, all of it on as she lands, the final look waiting for all of the undersuit,
    # the egg standing on the floor
    from mmd_disperse import landing as landing50_, pack as pack50_

    kept50_ = settings_kept(s)
    end50_ = scene.frame_end
    s.base, s.target = base_root, target_was33_
    s.use_lock, s.follow_base, s.cue_markers = True, True, True
    floor50_ = min(float(rest_points_world(ob_)[:, 2].min()) for ob_ in base.meshes)
    fps50_ = scene.render.fps / scene.render.fps_base

    def plain50_(first_, last_):
        s.frame_start, s.frame_end, s.trigger, s.time_warp, s.warp_effect = first_, last_, "NONE", "NONE", False

    fresh_preset(s, "FLOOR_SUMMON")
    plain50_(40, 160)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.50: built the summoning circle")
    po50_ = next(iter(pack50_.objects(s.mask)), None)
    scene.frame_set(60)
    ring50_ = world_vertices(po50_)[0]
    mid50_ = np.array(po50_.matrix_world.translation)
    high50_ = float(np.abs(ring50_[:, 2] - floor50_).max()) / height if len(ring50_) else 9.0
    wide50_ = float(np.linalg.norm((ring50_ - mid50_)[:, :2], axis=1).max()) / height if len(ring50_) else 0.0
    check(pack50_.style(s) == "MAGIC" and len(ring50_) > 1000 and high50_ < 0.02 and 0.44 < wide50_ < 0.47,
          "the magic circle lies on the floor under her (%d points, at most %.3f h off it, %.2f h round)"
          % (len(ring50_), high50_, wide50_))

    def rising50_(frame_):
        """(how far from the middle the pieces in the air near the floor are (median), how far the lowest of those in
        the air is over the floor; shares of her height; how many points they are) at frame `frame_`."""
        scene.frame_set(frame_)
        pts_, rim_ = (np.concatenate(v_) for v_ in zip(*[world_vertices(ob_) for ob_ in target.meshes]))
        up_ = (pts_[:, 2] - floor50_) / height
        fly_ = rim_ > 0.85
        low_ = fly_ & (up_ < 0.15)
        out_ = np.linalg.norm((pts_ - mid50_)[:, :2], axis=1) / height
        return (float(np.median(out_[low_])) if low_.any() else -1.0, float(up_[fly_].min()) if fly_.any() else -1.0,
                int(low_.sum()))

    seen50_ = {f_: rising50_(f_) for f_ in range(70, 131, 6)}
    best50_ = max(seen50_, key=lambda f_: seen50_[f_][2])
    rim50_ = seen50_[best50_]
    for ob_ in target.meshes:
        m_ = our_modifiers(ob_)[0]
        m_[input_identifiers(m_.node_group)["Ring Rise"]] = False
        ob_.update_tag()
    any50_ = rising50_(best50_)
    under50_ = min(v_[1] for v_ in seen50_.values() if v_[1] > -0.9)
    check(rim50_[2] > 20 and rim50_[0] > any50_[0] + 0.03 and rim50_[0] > 0.2 and under50_ > -0.005,
          "the pieces come up near its rim (frame %d: %.2f h from its middle, %.2f h from random spots; %d points), none "
          "under the floor at any frame (%.3f h)" % (best50_, rim50_[0], any50_[0], rim50_[2], under50_))

    # a hiss of steam as the pieces lock
    fresh_preset(s, "STEAM_ARMOR")
    plain50_(40, 160)
    s.lock_sparks, s.finale = 0, False
    check(s.lock_steam == 3 and bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.50: built the steam armour")

    def puffs50_(frame_):
        scene.frame_set(int(round(frame_)))
        bpy.context.view_layer.update()
        names_ = {ob_.name for ob_ in target.meshes}
        return sum(1 for i_ in bpy.context.evaluated_depsgraph_get().object_instances
                   if i_.is_instance and i_.parent is not None and i_.parent.original.name in names_)

    steam50_ = [puffs50_(f_) for f_ in (41, 80, 100, 120, s.frame_end)]
    s.lock_steam = 1
    one50_ = puffs50_(100)
    s.lock_steam = 0
    none50_ = puffs50_(100)
    check(steam50_[0] == 0 and min(steam50_[1:4]) > 0 and steam50_[4] == 0 and none50_ == 0
          and steam50_[2] == 3 * one50_ > 0 and steam50_[2] < 6000,
          "steam as the pieces lock: %s puffs at the start, on the way and at the end (all cleared); with one puff a "
          "piece %d, with none %d" % (steam50_, one50_, none50_))

    # the parts on the beat: a beat every 15 frames
    write_beats(scene, 7, 15, 40)
    fresh_preset(s, "BEAT_ARMOR")
    plain50_(40, 100)
    check(s.part_beats and s.beat_sync and bpy.ops.mmd_disperse.build() == {"FINISHED"},
          "1.50: built the armour on the beat")
    parts50_ = s.mask.get(effect.P_PARTS)
    turns50_ = list(parts50_["turns"]) if parts50_ is not None else []

    def clicks50_():
        return [effect._frame_at(s.mask, effect._part_mark(parts50_, k_)) for k_ in range(len(turns50_))]

    at50_ = clicks50_()
    beat50_ = beats.beat_frames()
    off50_ = max(min(abs(c_ - b_) for b_ in beat50_) for c_ in at50_) if at50_ and None not in at50_ else 99.0
    big50_ = int(s.mask[effect.P_MOMENT])
    check(len(turns50_) == 8 and "HANDS" in turns50_[0] and "FEET" in turns50_[0] and turns50_[-1] == "HEAD"
          and off50_ <= 0.5 and all(abs(b_ - a_ - 15) <= 0.5 for a_, b_ in zip(at50_, at50_[1:]))
          and at50_[-1] + 13 <= big50_ <= at50_[-1] + 17,
          "%d turns (%s), each on a beat (%.2f frames off at most), a beat apart; the big moment %d with the beat after "
          "the last (%.0f)" % (len(turns50_), turns50_, off50_, big50_, at50_[-1] if at50_ else -1))
    fc50_ = next((fc_ for fc_ in s.mask.animation_data.action.fcurves
                  if fc_.data_path == '["%s"]' % landing50_.P_SHAKE), None)
    hit50_ = [max(fc50_.evaluate(c_ + d_) for d_ in (-2, -1, 0, 1, 2)) for c_ in at50_] if fc50_ else []
    quiet50_ = [fc50_.evaluate(c_ + 7) for c_ in at50_[:-1]] if fc50_ else []
    check(sum(v_ > 0.1 for v_ in hit50_) >= 6 and max(quiet50_) < 0.35 * float(np.median(hit50_)),
          "the pieces really lock round the beats: the shake there %s, half way between at most %.2f"
          % (["%.2f" % v_ for v_ in hit50_], max(quiet50_) if quiet50_ else -1))
    marks50_ = cue_marks(scene)
    said50_ = sorted(f_ for name_, frames_ in marks50_.items() if name_.startswith("MMDD Click") for f_ in frames_)
    check(len(said50_) == 8 and all(abs(a_ - b_) <= 1 for a_, b_ in zip(said50_, at50_))
          and marks50_.get("MMDD Big Moment") == [big50_] and marks50_.get("MMDD Sets Off") == [40]
          and "MMDD Click Head" in marks50_, "marked on the timeline: %s" % marks50_)
    last50_ = s.frame_end
    s.finale_length = 0.5
    check(max(abs(a_ - b_) for a_, b_ in zip(clicks50_(), at50_)) <= 0.25 and s.frame_end > last50_,
          "a longer finale afterwards: the parts stay on their beats, the change ends later (%d -> %d)"
          % (last50_, s.frame_end))
    s.cue_markers = False
    gone50_ = cue_marks(scene)
    s.cue_markers = True
    check(not gone50_ and cue_marks(scene), "Timeline Markers off: none; on again: there")
    check(not draw_panels(bpy.context), "panels draw with the parts on the beat")
    beats.remove()
    s.beat_sync = False
    plain50_(40, 100)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"} and s.mask.get(effect.P_PART_PACE) is None
          and s.frame_end == 100, "without beats: the even pace, frames 40 to 100")

    # all of it on as she lands: two jumps (the model's root goes up and down, an arm held up: not the rest pose)
    arm50_ = base.armature
    pose50_ = arm50_.animation_data.action if arm50_.animation_data else None
    root50_ = base_root.animation_data.action if base_root.animation_data else None
    place50_ = base_root.location.copy()
    held50_ = bpy.data.actions.new("MMDD Test Held")
    if arm50_.animation_data is None:
        arm50_.animation_data_create()
    arm50_.animation_data.action = held50_
    limb50_ = arm50_.pose.bones.get("腕.L") or arm50_.pose.bones.get("左腕")
    mode50_ = limb50_.rotation_mode
    limb50_.rotation_mode = "QUATERNION"
    limb50_.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(-40.0))
    limb50_.keyframe_insert("rotation_quaternion", frame=1)
    leap50_ = bpy.data.actions.new("MMDD Test Leap")
    if base_root.animation_data is None:
        base_root.animation_data_create()
    base_root.animation_data.action = leap50_
    for frame_, up_ in ((14, 0.0), (20, 0.3), (26, 0.0), (150, 0.0), (156, 0.3), (162, 0.0)):
        base_root.location.z = place50_.z + up_ * height
        base_root.keyframe_insert("location", index=2, frame=frame_)
    try:
        scene.frame_end = 260
        fresh_preset(s, "SYMPHOGEAR_LAND")
        s.frame_start, s.frame_end, s.time_warp, s.warp_effect = 1, 100, "NONE", False
        check(s.trigger_at == "DONE" and bpy.ops.mmd_disperse.build() == {"FINISHED"},
              "1.50: built the armour done as she lands")
        first50_ = (float(s.mask[effect.P_TRIGGER]), int(s.mask[effect.P_MOMENT]), s.frame_start, s.frame_end)
        bpy.ops.mmd_disperse.build()
        again50_ = (float(s.mask[effect.P_TRIGGER]), int(s.mask[effect.P_MOMENT]), s.frame_start, s.frame_end)
        check(160 <= first50_[0] <= 163 and abs(first50_[1] - first50_[0]) <= 2 and first50_[2] > 40
              and all(abs(a_ - b_) <= 1 for a_, b_ in zip(first50_, again50_)),
              "all of it on as she lands from the second jump (the first comes too soon): landing %.0f, the big moment "
              "%d, frames %d to %d; built again: %s" % (first50_ + (again50_,)))
        scene.frame_end = 120
        s.frame_start, s.frame_end = 1, 100
        bpy.ops.mmd_disperse.build()
        soon50_ = (float(s.mask[effect.P_TRIGGER]), int(s.mask[effect.P_MOMENT]), s.frame_start, s.frame_end)
        check(24 <= soon50_[0] <= 28 and abs(soon50_[1] - soon50_[0]) <= 2 and soon50_[2] == scene.frame_start,
              "only the first jump: the change runs faster, from the scene's start: landing %.0f, the big moment %d, "
              "frames %d to %d" % soon50_)
        scene.frame_end = 260
        s.trigger_at, s.frame_start, s.frame_end = "SWAP", 1, 100
        bpy.ops.mmd_disperse.build()
        half50_ = effect._frame_at(s.mask, 0.5 * float(s.mask[effect.P_WAVE]))
        check(24 <= float(s.mask[effect.P_TRIGGER]) <= 28 and abs(half50_ - float(s.mask[effect.P_TRIGGER])) <= 1.0,
              "Move Comes At: The Swap: half way through the wave as she first lands (%.1f, %.1f), as before 1.50"
              % (half50_, float(s.mask[effect.P_TRIGGER])))
        check(not draw_panels(bpy.context), "panels draw with a landing")
        # with the parts on the beat: the beat after the last one is the landing's
        write_beats(scene, 2, 10, 60)
        s.beat_sync, s.part_beats, s.trigger_at, s.frame_start, s.frame_end = True, True, "DONE", 1, 100
        bpy.ops.mmd_disperse.build()
        parts50_ = s.mask.get(effect.P_PARTS)
        turns50_ = list(parts50_["turns"])
        at50_ = clicks50_()
        found50_ = float(s.mask[effect.P_TRIGGER])
        check(160 <= found50_ <= 163 and all(min(abs(c_ - b_) for b_ in beats.beat_frames()) <= 0.5 for c_ in at50_)
              and abs(at50_[-1] + 10 - found50_) <= 1.0,
              "on the beat and as she lands: the parts at %s, the landing's beat %.0f" % (at50_, found50_))
    finally:
        beats.remove()
        s.trigger, s.beat_sync, s.part_beats = "NONE", False, False
        arm50_.animation_data.action, base_root.animation_data.action = pose50_, root50_
        bpy.data.actions.remove(held50_)
        bpy.data.actions.remove(leap50_)
        limb50_.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        limb50_.rotation_mode = mode50_
        base_root.location = place50_
        scene.frame_end = end50_
        bpy.context.view_layer.update()

    # the final look waits for all of the undersuit, then runs over her
    fresh_preset(s, "PHASE_SHIFT")
    plain50_(40, 200)
    check(s.layer_wait and bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.50: built the phase shift armour")
    wave50_ = float(s.mask[effect.P_WAVE])

    def grey50_(radius_):
        scene.frame_set(int(math.ceil(effect._frame_at(s.mask, radius_))))
        v_ = np.concatenate([world_vertices(ob_, ATTR_LAYER)[1] for ob_ in target.meshes])
        return float((v_ > 0.5).mean()) if len(v_) else -1.0

    share50_ = [grey50_(k_ * wave50_) for k_ in (1.0, 1.4, 2.02)]
    done50_ = effect._frame_at(s.mask, 2.0 * wave50_)
    check(share50_[0] > 0.85 and 0.05 < share50_[1] < share50_[0] - 0.1 and share50_[2] < 0.001
          and abs(int(s.mask[effect.P_MOMENT]) - done50_) <= 3,
          "all of it on in grey first (%.0f %%), then its colours run over it (%.0f %% grey on the way, %.1f %% at the "
          "end), the big moment %d as they are all on (%.1f)" % (100 * share50_[0], 100 * share50_[1], 100 * share50_[2],
                                                               int(s.mask[effect.P_MOMENT]), done50_))

    # the egg stands on the floor by her feet
    fresh_preset(s, "EGG_ARMOR")
    plain50_(60, 160)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.50: built the egg armour")
    scene.frame_set(60)
    egg50_ = world_vertices(pack50_.objects(s.mask)[0])[0]
    under50_ = (float(egg50_[:, 2].min()) - floor50_) / height if len(egg50_) else 9.0
    check(abs(under50_) < 0.006 and len(egg50_) > 100, "the egg stands on the floor (its bottom %.4f h over it)" % under50_)
    check(not draw_panels(bpy.context), "panels draw with the 1.50 armour options")
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not cue_marks(scene), "removed: no markers left")
    settings_back(s, kept50_)
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.50a checks")

    # --- 1.50b: the symbiote (毒液): its moments marked on the timeline and shaking the picture, the big tendrils off her
    # back whipping on the first beat of each bar, the strands between its jaws sagging and dripping, Carnage
    from mmd_disperse import clock as clock50_, compositor as compositor50_, inertia as inertia50_, roar as roar50_

    kept50_ = settings_kept(s)
    s.base, s.target = base_root, target_was33_
    s.use_lock, s.follow_base, s.cue_markers = True, True, True
    fps50_ = scene.render.fps / scene.render.fps_base
    arm50_ = base.armature
    hips50_ = motion.find_bone(arm50_, ("センター", "center", "Center"))
    if arm50_.animation_data is None:
        arm50_.animation_data_create()
    pose50_ = arm50_.animation_data.action
    sway50_ = bpy.data.actions.new("MMDD Test Sway")
    arm50_.animation_data.action = sway50_
    for frame_ in range(1, 260, 12):  # (she sways: the tendrils have something to lag behind)
        hips50_.location = (0.02 * height * math.sin(frame_ / 15.0), 0.0, 0.0)
        hips50_.keyframe_insert("location", frame=frame_)
    write_beats(scene, 22, 12, 30)  # (a bar every 48 frames, from frame 22)
    fresh_preset(s, "VENOM_CLASSIC")
    s.frame_start, s.frame_end, s.shot_enable, s.beat_sync = 40, 100, False, True
    s.venom_tendrils, s.venom_strands = 60, 20
    check(s.impact_shake > 0.0 and s.venom_whip > 0.0 and bpy.ops.mmd_disperse.build() == {"FINISHED"},
          "1.50: built the classic symbiote beats")
    big50_ = int(s.mask[effect.P_MOMENT])
    face50_ = effect._face_beats(s, s.mask)
    marks50_ = cue_marks(scene)
    hold50_ = clock50_.find(s.mask)
    time50_ = clock50_._curve(hold50_, '["%s"]' % clock50_.TIME) if hold50_ is not None else None
    roars50_ = marks50_.get("MMDD Roars", [0])[0]
    check(marks50_.get("MMDD Big Moment") == [big50_] and marks50_.get("MMDD Mask Splits") and time50_ is not None
          and face50_["roar"] is not None and abs(time50_.evaluate(roars50_) - face50_["roar"][0]) <= 1.0
          and roars50_ > face50_["roar"][0] + 3,
          "marked on the timeline: %s; the roar where its own slowed time gets to it (%.1f at frame %d)"
          % (marks50_, face50_["roar"][0] if face50_ and face50_["roar"] else -1, roars50_))
    fc50_ = clock50_._curve(hold50_, '["%s"]' % clock50_.SHAKE) if hold50_ is not None else None
    node50_ = compositor50_._existing_tree(scene).nodes.get(compositor50_.SHAKE)
    drive50_ = [d_ for d_ in compositor50_._existing_tree(scene).animation_data.drivers
                if compositor50_.SHAKE in d_.data_path]
    ends50_ = int(clock50_.scene_frame(s.mask, face50_["roar"][1]))
    shaken50_ = [round(fc50_.evaluate(f_), 3) for f_ in (big50_ - 3, big50_, roars50_, (roars50_ + ends50_) // 2,
                                                         ends50_ + 12)] if fc50_ else []
    check(shaken50_ and shaken50_[0] == 0.0 and shaken50_[1] == 1.0 and shaken50_[2] >= 0.69 and shaken50_[3] >= 0.25
          and shaken50_[4] == 0.0 and node50_ is not None and len(drive50_) == 2,
          "the picture shakes at the big moment, at the roar and all through it: %s; %d drivers on its Translate node "
          "(%s)" % (shaken50_, len(drive50_), node50_ is not None))
    moved50_ = 0.0
    for f_ in (big50_, big50_ + 1, big50_ + 2):
        scene.frame_set(f_)
        bpy.context.view_layer.update()
        moved50_ = max([moved50_] + ([abs(node50_.inputs[k_].default_value) for k_ in (1, 2)] if node50_ else []))
    scene.frame_set(big50_ - 5)
    still50_ = max(abs(node50_.inputs[k_].default_value) for k_ in (1, 2)) if node50_ else 9.0
    check(0.2 < moved50_ <= s.impact_shake and still50_ == 0.0 and all(d_.driver.is_valid for d_ in drive50_),
          "moved by up to %.1f pixels in the three frames from the moment, not at all before it (%.1f); its drivers: %s"
          % (moved50_, still50_, [(d_.driver.is_valid, d_.driver.expression) for d_ in drive50_]))
    s.venom_retract, s.venom_retract_after = True, 3.0
    back50_ = effect._retract_frames(s, s.mask)
    ends50_ = clock50_.scene_frame(s.mask, back50_[0] + back50_[1])
    fc50_ = clock50_._curve(clock50_.find(s.mask), '["%s"]' % clock50_.SHAKE)
    marks50_ = cue_marks(scene)
    check(marks50_.get("MMDD Goo Snaps Back") and abs(marks50_["MMDD Goo Snaps Back"][0]
                                                      - clock50_.scene_frame(s.mask, back50_[0])) <= 1.0
          and abs(fc50_.evaluate(math.ceil(ends50_)) - 0.6) < 1e-3,
          "the goo snapping back: marked as it starts (%s), a jolt as it is all in (frame %.1f)"
          % (marks50_.get("MMDD Goo Snaps Back"), ends50_))
    s.venom_retract, s.impact_shake = False, 0.0
    check(compositor50_._existing_tree(scene).nodes.get(compositor50_.SHAKE) is None
          and clock50_.SHAKE not in (clock50_.find(s.mask) or {}), "Impact Shake 0: no node, no keys")

    # the lag keyed on the clock reaches the back mesh while the dance is slowed too (the clock empty is made before the
    # dance is played: what was keyed on it afterwards was not on its evaluated copy, the drivers reading it invalid)
    back50_ = next((ob_ for ob_ in base.meshes if venom.skeleton(ob_) is not None
                    and venom.skeleton(ob_).get(venom.P_BACK, 0)), None)
    bmod50_ = our_modifiers(back50_)[0] if back50_ is not None else None
    lag_id50_ = input_identifiers(bmod50_.node_group).get("Back Lag") if bmod50_ is not None else None
    keyed50_ = [clock50_._curve(clock50_.find(s.mask), '["%s"]' % clock50_.BACK_LAG, k_) for k_ in range(3)]
    if lag_id50_ is not None and None not in keyed50_:
        most50_ = max(range(41, 200), key=lambda f_: sum(abs(fc_.evaluate(f_)) for fc_ in keyed50_))
        scene.frame_set(most50_)
        bpy.context.view_layer.update()
        got50_ = [float(v_) for v_ in bmod50_[lag_id50_]]
        want50_ = [fc_.evaluate(most50_) for fc_ in keyed50_]
        path50_ = 'modifiers["%s"]["%s"]' % (bmod50_.name, lag_id50_)
        valid50_ = [d_.driver.is_valid for d_ in back50_.animation_data.drivers if d_.data_path == path50_]
        check(clock50_.has_time(s.mask) and len(valid50_) == 3 and all(valid50_)
              and max(abs(v_) for v_ in want50_) > 1e-3 * height
              and max(abs(a_ - b_) for a_, b_ in zip(got50_, want50_)) < 1e-5 * height,
              "the dance slowed: the lag keyed on the clock drives the back mesh (frame %d: %s on the mesh, %s keyed; "
              "drivers valid %s)" % (most50_, ["%.4f" % v_ for v_ in got50_], ["%.4f" % v_ for v_ in want50_], valid50_))
    else:
        check(False, "the big tendrils' lag is keyed and the back mesh takes it (%s, %s)" % (lag_id50_, keyed50_))

    # the big tendrils whip on the first beat of each bar
    def lags50_():
        hold_ = clock50_.find(s.mask)
        curves_ = [clock50_._curve(hold_, '["%s"]' % clock50_.BACK_LAG, k_) for k_ in range(3)] if hold_ else [None]
        if None in curves_:
            return None
        return np.array([[fc_.evaluate(f_) for fc_ in curves_] for f_ in range(0, 260)])

    s.time_warp, s.venom_whip = "NONE", 1.0
    on50_ = lags50_()
    s.venom_whip = 0.0
    off50_ = lags50_()
    long50_ = s.venom_back_length * s.size_reference
    bars50_ = [f_ for f_ in beats.bar_starts()[0] if f_ <= min(200, scene.frame_end - 20)]
    both50_ = on50_ is not None and off50_ is not None
    swung50_ = on50_ - off50_ if both50_ else np.zeros((260, 3))
    peaks50_ = [swung50_[int(b_):int(b_) + 16][int(np.linalg.norm(swung50_[int(b_):int(b_) + 16], axis=1).argmax())]
                for b_ in bars50_]
    sides50_ = [float(p_[0]) for p_ in peaks50_]
    sizes50_ = [float(np.linalg.norm(p_)) / long50_ for p_ in peaks50_]
    before50_ = float(np.abs(swung50_[:int(bars50_[0])]).max()) if bars50_ else 9.0
    most50_ = float(np.linalg.norm(on50_, axis=1).max()) / long50_ if both50_ else 9.0
    check(len(bars50_) >= 3 and min(sizes50_) > 0.15 and most50_ <= inertia50_.LIMIT * 1.001 and before50_ < 1e-6
          and all(a_ * b_ < 0.0 for a_, b_ in zip(sides50_, sides50_[1:])),
          "whipping on the first beat of each bar (%s): out by %s of their length, to one side and the other in turn, "
          "never more than %.2f" % (bars50_, ["%.2f" % v_ for v_ in sizes50_], most50_))
    s.venom_inertia, s.venom_whip = 0.0, 1.0
    alone50_ = lags50_()
    s.beat_sync = False
    silent50_ = lags50_()
    check(alone50_ is not None and float(np.abs(alone50_).max()) > 0.1 * long50_ and silent50_ is None,
          "Whip on the Beat works without Inertia; without beat sync there is none")
    s.venom_inertia, s.venom_whip = 1.0, 0.0
    beats.remove()

    # the strands between its jaws sag; the drops hanging off the snapped ones let go and fall
    slime50_ = roar50_.slime(s.mask)
    face50_ = effect._face_beats(s, s.mask)
    told50_ = {}
    if slime50_ is not None:
        for name_ in ("mmdd_sag", "mmdd_snap", "mmdd_seed", "mmdd_upper"):
            told50_[name_] = np.zeros(len(slime50_.data.vertices), dtype=np.float32)
            slime50_.data.attributes[name_].data.foreach_get("value", told50_[name_])
    pull50_ = roar50_.SLIME_PULL * fps50_
    low_, high_ = node_groups.SLIME_FALL[:2]
    goes50_ = sorted({round(float(a_ + (1.0 + low_ + (high_ - low_) * b_) * pull50_), 2) for a_, b_, up_ in zip(
        told50_["mmdd_snap"], told50_["mmdd_seed"], told50_["mmdd_upper"]) if a_ < 1e8 and up_ > 0.5}) if told50_ else []

    def drops50_(frame_):
        scene.frame_set(int(frame_), subframe=float(frame_) - int(frame_))
        pts_, fall_ = world_vertices(slime50_, node_groups.ATTR_FALL)
        return pts_[fall_ > 0.5], pts_[fall_ <= 0.5]

    if goes50_ and face50_ and face50_["roar"]:
        lasts_ = node_groups.SLIME_FALL[2] * pull50_
        none50_ = len(drops50_(face50_["roar"][0] + roar50_.SLIME_FIRST * materials.ROAR_OPEN[0] * fps50_)[0])
        early50_, held50_ = drops50_(goes50_[0] + 0.1 * lasts_)
        late50_, _held = drops50_(goes50_[0] + 0.7 * lasts_)
        shut50_ = len(drops50_(face50_["roar"][1] + 2)[1])
        after50_ = len(drops50_(max(max(goes50_) + lasts_, face50_["roar"][1]) + 2)[0])
        fell50_ = (float(early50_[:, 2].min() - late50_[:, 2].min()) / height) if len(early50_) and len(late50_) else 0.0
        eye50_ = float(np.ptp(held50_[:, 2])) / height if len(held50_) else 9.0
        check(float(told50_["mmdd_sag"].min()) > 0.05 and none50_ == 0 and len(early50_) >= 12 and fell50_ > 0.01
              and shut50_ == 0 and after50_ == 0,
              "the strands sag (%.2f to %.2f of their length); no drops as the jaws part, the first lets go at frame %.1f "
              "of %s and falls %.3f h (the open mouth %.3f h); the jaws shut, no strands; the last drop fallen, none"
              % (told50_["mmdd_sag"].min(), told50_["mmdd_sag"].max(), goes50_[0], goes50_, fell50_, eye50_))
    else:
        check(False, "the slime between its jaws: strands that snap (%s)" % goes50_)
    check(not draw_panels(bpy.context), "panels draw with the 1.50 symbiote options")

    fresh_preset(s, "CARNAGE")
    s.frame_start, s.frame_end = 40, 100
    s.venom_tendrils, s.venom_strands = 60, 20
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.50: built Carnage")
    backs50_ = [int(venom.skeleton(ob_)[venom.P_BACK]) for ob_ in base.meshes if venom.skeleton(ob_) is not None
                and venom.skeleton(ob_).get(venom.P_BACK, 0)]
    check(sum(backs50_) >= 4 and s.venom_color[0] > 0.2 > 10 * s.venom_color[1],
          "Carnage: blood red, %s big tendrils off her back" % backs50_)
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"} and not cue_marks(scene)
          and compositor50_._existing_tree(scene).nodes.get(compositor50_.SHAKE) is None, "removed: no markers, no shake")
    arm50_.animation_data.action = pose50_
    bpy.data.actions.remove(sway50_)
    hips50_.location = (0.0, 0.0, 0.0)
    settings_back(s, kept50_)
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.50b checks")

    # --- 1.50c: the other new presets build; a preset that turns the shared parts' lock off does not leave it off; the
    # cues in Chinese
    from mmd_disperse import clouds as clouds50_, cues as cues50_

    kept50_ = settings_kept(s)
    s.base, s.target = base_root, target_was33_
    s.use_lock, s.follow_base, s.cue_markers = True, True, True
    fresh_preset(s, "AKUMA")
    s.frame_start, s.frame_end, s.venom_tendrils, s.venom_strands = 40, 140, 80, 20
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.50: built the dark butterfly")
    grown50_ = [len(goo_points(ob_)) for f_ in (80, 100) if scene.frame_set(f_) is None for ob_ in base.meshes]
    check(sum(grown50_) > 100, "tendrils crawl out from where the token lands (%d points)" % sum(grown50_))
    for key_, seen_ in (("STORM_CREATURE", lambda: bool(clouds50_.objects(s.mask))), ("KINTSUGI", None),
                        ("ASH_BATS", None), ("PAPER_CRANES", None)):
        fresh_preset(s, key_)
        s.frame_start, s.frame_end = 40, 140
        built_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
        scene.frame_set(int(s.mask.get(effect.P_MOMENT, 90)) + 3 if built_ else 1)
        there_ = sum(evaluated_counts(ob_) for ob_ in target.meshes) if built_ else 0
        check(built_ and there_ > 1000 and (seen_ is None or seen_()),
              "1.50: built %s (the new outfit there just after its big moment: %d points)" % (key_, there_))
    check(not draw_panels(bpy.context), "panels draw with them")

    # a modifier of ours taken off her meshes takes the driver on its input with it (Kintsugi's peel hide left its own
    # on the old outfit, invalid from then on; the fumble's hide, the morph and the flat figure's did the same)
    import fnmatch as fnmatch50_

    from mmd_disperse import fumble as fumble50_, model as mdl50_, morph as morph50_, peel as peel50_
    from mmd_disperse import shadowplay as shadow50_

    hers50_ = list(base.meshes) + list(target.meshes)
    left50_ = stale_drivers(hers50_)  # (after Kintsugi, the bats and the cranes)
    locks50_ = mdl50_.split_patterns(s.lock_patterns) + mdl50_.split_patterns(mdl50_.DEFAULT_KEEP)
    sizes50_ = {}
    for ob_ in target.meshes:  # (a part of the new outfit to come loose: its smallest material that is not locked)
        index_ = np.zeros(len(ob_.data.polygons), dtype=np.int32)
        ob_.data.polygons.foreach_get("material_index", index_)
        counts_ = np.bincount(index_, minlength=len(ob_.material_slots))
        for k_, slot_ in enumerate(ob_.material_slots):
            name_ = mdl50_.material_key(slot_.material) if slot_.material is not None else ""
            if name_ and counts_[k_] > 50 and not any(fnmatch50_.fnmatchcase(name_, p_) for p_ in locks50_):
                sizes50_[name_] = sizes50_.get(name_, 0) + int(counts_[k_])
    part50_ = "".join("?" if c_ in "[]*?" else c_ for c_ in min(sizes50_, key=sizes50_.get)) if sizes50_ else ""
    driven50_ = {}
    for key_, mod_ in (("SHATTER_FUSE", peel50_.HIDE), ("FUMBLE", fumble50_.HIDE), ("MORPH_SHAPE", morph50_.NAME),
                       ("SHADOW_PLAY", shadow50_.MOD)):
        fresh_preset(s, key_)  # (takes the one before away)
        s.frame_start, s.frame_end = 40, 140
        if key_ == "FUMBLE":
            s.fumble_parts = part50_
        built_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
        driven50_[key_] = sum(1 for ob_ in hers50_ if ob_.animation_data is not None
                              for fc_ in ob_.animation_data.drivers
                              if fc_.data_path.startswith('modifiers["%s"]' % mod_)) if built_ else -1
        left50_ += stale_drivers(hers50_)
    # Blender 3.6's Mesh Island node now and then leaves one island in two (a join lost between its threads): it is
    # asked only inside node_groups._islands, twice, each answer captured (an island named by its first point, the
    # smaller name of the two); nothing else reads it
    asked50_ = [(g_.name, n_) for g_ in bpy.data.node_groups if g_.get("mmd_disperse_version") is not None
                for n_ in g_.nodes if n_.bl_idname == "GeometryNodeInputMeshIsland"]
    loose50_ = ["%s: %s" % (name_, l_.to_node.bl_idname) for name_, n_ in asked50_ for l_ in n_.outputs[0].links
                if l_.to_node.bl_idname != "GeometryNodeCaptureAttribute"]
    bpy.ops.mmd_disperse.remove()
    left50_ += stale_drivers(hers50_)
    check(not left50_ and min(driven50_.values()) > 0,
          "our modifiers off her meshes take the drivers on their inputs with them (driven while on: %s; the loose part "
          "%s; left behind: %s)" % (driven50_, part50_, left50_))
    check(len(asked50_) >= 4 and not loose50_,
          "Mesh Island is only asked where its answer is captured (%d nodes in %d groups; read elsewhere: %s)"
          % (len(asked50_), len({name_ for name_, _n in asked50_}), loose50_))
    s.use_lock = True
    fresh_preset(s, "VANISH")
    freed50_ = s.use_lock
    fresh_preset(s, "MECH_DROP")
    fresh_preset(s, "NANOTECH")
    locked50_ = s.use_lock
    s.use_lock = False
    fresh_preset(s, "DUST")
    check(not freed50_ and locked50_ and not s.use_lock and not s.lock_released,
          "Keep Shared Parts turned off by a preset is on again with the next other one; turned off by hand it stays off")
    view50_ = bpy.context.preferences.view
    was50_ = (view50_.language, view50_.use_translate_interface, view50_.use_translate_new_dataname)
    try:
        view50_.language = "zh_CN" if bpy.app.version < (4, 0, 0) else "zh_HANS"
        view50_.use_translate_interface = True
        named50_ = (cues50_.label("CLICK", "FEET HANDS"), cues50_.label("MOMENT"), cues50_.label("ROAR"))
    finally:
        view50_.language, view50_.use_translate_interface, view50_.use_translate_new_dataname = was50_
    check(named50_ == ("MMDD 咔 脚/手", "MMDD 关键时刻", "MMDD 咆哮"), "the cues in Chinese: %s" % (named50_,))
    settings_back(s, kept50_)
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.50c checks")

    # --- 1.51a: her twin beside her (分身同框), the shadow twin: her mirror image steps out of her in the new outfit as
    # her old outfit goes dark, the front sets off at the mirror between the two and they swap outfits, it steps back
    from mmd_disperse import cover_nodes as nodes51_, tint as tint51_, twin as twin51_, vanish as vanish51_

    kept51_ = settings_kept(s)
    s.base, s.target = base_root, target_was33_
    s.use_lock, s.follow_base = True, True
    fresh_preset(s, "SHADOW_DUO")
    s.frame_start, s.frame_end, s.twin_distance = 100, 160, 1.2 * height  # (the mirror beyond her arms' reach)
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "1.51: built the shadow twin")
    mask51_ = s.mask
    fps51_ = scene.render.fps / scene.render.fps_base
    hers51_ = list(base.meshes) + list(target.meshes)
    glass51_ = next(iter(twin51_.objects(mask51_, "PLANE")), None)
    copies51_ = {o_.get(twin51_.P_SOURCE): o_ for o_ in twin51_.objects(mask51_, "COPY")}
    check(glass51_ is not None and len(twin51_.objects(mask51_, "TWIN")) == len(hers51_)
          and sorted(copies51_) == sorted(o_.name for o_ in hers51_),
          "a mirror between the two, and for each mesh of both outfits a twin and its mirror image (%d meshes)"
          % len(hers51_))

    def faces51_(meshes_):
        """(faces of the parts kept from the old model, the other faces) of the meshes as they are."""
        locked_ = total_ = 0
        for ob_ in meshes_:
            lock_ = np.zeros(len(ob_.data.polygons), dtype=bool)
            attr_ = ob_.data.attributes.get(ATTR_LOCK)
            if attr_ is not None and attr_.domain == "FACE" and len(lock_):
                attr_.data.foreach_get("value", lock_)
            locked_ += int(lock_.sum())
            total_ += len(lock_)
        return locked_, total_ - locked_

    def worn51_(meshes_):
        """What the twin shows now of `meshes_` (their mirror images): (world positions of its points, of the points
        of its faces that are not of the kept parts, how many faces of the kept parts, how many others, the era the
        tint paints it in: the largest on it)."""
        all_, free_, locked_, loose_, era_ = [np.zeros((0, 3))], [np.zeros((0, 3))], 0, 0, 0.0
        deps_ = bpy.context.evaluated_depsgraph_get()
        for ob_ in meshes_:
            copy_ = copies51_[ob_.name]
            ev_ = copy_.evaluated_get(deps_)
            me_ = ev_.to_mesh()
            try:
                co_ = np.zeros(len(me_.vertices) * 3, dtype=np.float32)
                me_.vertices.foreach_get("co", co_)
                lock_ = np.zeros(len(me_.polygons), dtype=bool)
                attr_ = me_.attributes.get(ATTR_LOCK)
                if attr_ is not None and attr_.domain == "FACE" and len(lock_):
                    attr_.data.foreach_get("value", lock_)
                totals_ = np.zeros(len(me_.polygons), dtype=np.int32)
                me_.polygons.foreach_get("loop_total", totals_)
                corner_ = np.zeros(len(me_.loops), dtype=np.int32)
                me_.loops.foreach_get("vertex_index", corner_)
                painted_ = me_.attributes.get("mmdd_era")
                if painted_ is not None and painted_.domain == "POINT" and len(me_.vertices):
                    values_ = np.zeros(len(me_.vertices), dtype=np.float32)
                    painted_.data.foreach_get("value", values_)
                    era_ = max(era_, float(values_.max()))
            finally:
                ev_.to_mesh_clear()
            mw_ = np.array(copy_.matrix_world, dtype=np.float64)
            world_ = co_.reshape(-1, 3) @ mw_[:3, :3].T + mw_[:3, 3]
            all_.append(world_)
            free_.append(world_[np.unique(corner_[np.repeat(~lock_, totals_)])])
            locked_ += int(lock_.sum())
            loose_ += int((~lock_).sum())
        return np.concatenate(all_), np.concatenate(free_), locked_, loose_, era_

    def glass_at51_():
        """(a point of the mirror, its unit normal toward the twin), world, at the current frame."""
        bpy.context.view_layer.update()
        turn_ = glass51_.matrix_world.to_3x3().normalized()
        return np.array(glass51_.matrix_world.translation), np.array(turn_ @ Vector((1.0, 0.0, 0.0)))

    def hidden51_(ob_, frame_):
        curves_ = fcurves(ob_, "hide_render")
        return bool(curves_) and curves_[0].evaluate(frame_) > 0.5

    axes51_ = twin51_.frame_of(base_root, hers51_)
    first51_ = effect._first_key(mask51_)
    done51_ = effect._frame_at(mask51_, float(mask51_[effect.P_WAVE]))
    out0_, out1_, back0_, back1_ = twin51_.times(s, first51_, done51_)
    gap51_ = twin51_.gap(s, hers51_, axes51_, s.path)
    layout51_ = mask51_.get(effect.P_LAYOUT)
    check(s.path == twin51_.sweep(s, axes51_) and len(mask51_.get(twin51_.P_PLANE, ())) == 9
          and gap51_ > 0.05 * height and layout51_ is not None and float(layout51_["mirror"]) == 1.0
          and abs(float(layout51_["span_back"]) - float(layout51_["span"])) < 1e-6,
          "the sweep is the one that sets off on the twin's side (%s), from the mirror %.2f h beyond her; the front's "
          "decoration runs both ways from it" % (s.path, gap51_ / height))
    check(first51_ == 100.0 and abs(out0_ - (100.0 - 2.5 * fps51_)) < 1e-6
          and abs(out1_ - out0_ - twin51_.STEP_OUT * fps51_) < 1e-6 and done51_ > first51_
          and abs(back0_ - done51_ - twin51_.HOLD * fps51_) < 1e-6
          and abs(back1_ - back0_ - twin51_.STEP_BACK * fps51_) < 1e-6,
          "the twin steps out 2.5 s before the front sets off, and back once all of her has changed (frames %.0f to "
          "%.0f, %.0f to %.0f; the change %.0f to %.1f)" % (out0_, out1_, back0_, back1_, first51_, done51_))
    check(all(hidden51_(o_, out0_ - 2) and not hidden51_(o_, out0_) and not hidden51_(o_, done51_)
              and hidden51_(o_, math.ceil(back1_) + 2) for o_ in copies51_.values()),
          "the mirror images show only while the twin is out")
    # stepping out: the mirror slides out from her middle, the twin's faces coming at random
    stepping51_ = []
    for frame_ in (int(out0_), int(round(0.5 * (out0_ + out1_))), int(out1_)):
        scene.frame_set(frame_)
        point_, normal51_ = glass_at51_()
        stepping51_.append((float(point_ @ normal51_), sum(worn51_(hers51_)[2:4])))
    check(stepping51_[0][1] == 0 < stepping51_[1][1] < stepping51_[2][1]
          and abs(stepping51_[2][0] - stepping51_[0][0] - 0.5 * s.twin_distance) < 1e-3 * height,
          "it steps out of her: the mirror slides half the Twin Distance out from her middle while its faces come "
          "(faces %s, the mirror %.2f h out)" % ([n_ for _p, n_ in stepping51_],
                                                 (stepping51_[2][0] - stepping51_[0][0]) / height))
    # all out, before the change: the whole new outfit and the kept parts of the old model, her mirror image
    scene.frame_set(int(out1_) + 5)
    point_, normal51_ = glass_at51_()
    old_locked51_, old_free51_ = faces51_(base.meshes)
    new_locked51_, new_free51_ = faces51_(target.meshes)
    in_new51_, in_old51_ = worn51_(target.meshes), worn51_(base.meshes)
    check(in_new51_[2:4] == (0, new_free51_) and in_old51_[2:4] == (old_locked51_, 0) and new_free51_ > 1000
          and old_locked51_ > 100,
          "before the change the twin wears all of the new outfit (%d of %d faces) on the kept parts of the old model "
          "(%d of %d faces), none of the old outfit (%d)"
          % (in_new51_[3], new_free51_, in_old51_[2], old_locked51_, in_old51_[3]))
    her51_ = np.concatenate([world_vertices(ob_)[0] for ob_ in base.meshes])
    its51_ = np.concatenate([in_new51_[0], in_old51_[0]])
    her_c51_, its_c51_ = (her51_ - point_) @ normal51_, (its51_ - point_) @ normal51_
    check(her_c51_.max() < 0.0 < its_c51_.min() and abs(its_c51_.max() + her_c51_.min()) < 0.05 * height
          and abs(its_c51_.min() + her_c51_.max()) < 0.05 * height
          and abs(its51_[:, 2].max() - her51_[:, 2].max()) < 0.03 * height
          and abs(its51_[:, 2].min() - her51_[:, 2].min()) < 0.03 * height,
          "it is her mirror image: as far beyond the mirror as she is before it (%.2f to %.2f h; she %.2f to %.2f h), "
          "as tall" % (its_c51_.min() / height, its_c51_.max() / height, -her_c51_.max() / height,
                       -her_c51_.min() / height))
    check(in_new51_[4] == 0.0 and in_old51_[4] == 1.0,
          "the old outfit on the twin is painted the shadow's colour, the new one is not (eras %.0f, %.0f)"
          % (in_old51_[4], in_new51_[4]))
    # her own old outfit: its clothes dark while the twin is out, her skin, hair and face as they are
    dark51_ = [m_ for ob_ in base.meshes for m_ in tint51_._materials(ob_) if m_.get(materials.P_TINT)]
    skin51_ = [m_.name for ob_ in base.meshes for m_ in tint51_._materials(ob_) if vanish51_.is_skin(m_.name)]
    on51_ = []
    for m_ in dark51_:
        drivers_ = m_.node_tree.animation_data.drivers if m_.node_tree.animation_data else []
        on51_ += [d_.driver.expression for d_ in drivers_ if (materials.TINT + " On") in d_.data_path]
    lit51_ = [[eval(e_, {"frame": f_, "__builtins__": {}}) for f_ in (out0_ - 1, out0_, back1_, back1_ + 2)]
              for e_ in on51_]
    ramp51_ = dark51_[0].node_tree.nodes[materials.TINT + " Palette"].color_ramp if dark51_ else None
    check(dark51_ and skin51_ and not [m_.name for m_ in dark51_ if vanish51_.is_skin(m_.name)]
          and len(on51_) == len(dark51_) and all(v_ == [0, 1, 1, 0] for v_ in lit51_)
          and np.allclose(ramp51_.elements[0].color[:3], tuple(s.twin_color), atol=1e-4),
          "her old outfit's clothes go dark from the frame the twin steps out till it is back (%d materials), her "
          "skin, hair and face do not (%d)" % (len(dark51_), len(skin51_)))
    # half way through the change: on both the new outfit comes from the mirror's side, the two of them swapping
    scene.frame_set(int(round(0.5 * (first51_ + done51_))))
    point_, normal51_ = glass_at51_()
    in_new51_, in_old51_ = worn51_(target.meshes), worn51_(base.meshes)
    her_new51_ = np.concatenate([world_vertices(ob_)[0] for ob_ in target.meshes])
    her_old51_ = np.concatenate([world_vertices(ob_)[0] for ob_ in base.meshes])

    def beyond51_(points_):
        return float(np.median((points_ - point_) @ normal51_)) / height if len(points_) else float("nan")

    check(0 < in_new51_[3] < new_free51_ and 0 < in_old51_[3] < old_free51_ and in_old51_[2] == old_locked51_
          and beyond51_(in_old51_[1]) < beyond51_(in_new51_[0]) and beyond51_(her_new51_) > beyond51_(her_old51_),
          "half way: they swap from the mirror out (on the twin the old outfit %.2f h beyond it, what is left of the "
          "new one %.2f h; on her the new outfit %.2f h before it, what is left of the old one %.2f h)"
          % (beyond51_(in_old51_[1]), beyond51_(in_new51_[0]), -beyond51_(her_new51_), -beyond51_(her_old51_)))
    scene.frame_set(int(math.ceil(done51_)) + 2)
    in_new51_, in_old51_ = worn51_(target.meshes), worn51_(base.meshes)
    check(in_new51_[2:4] == (0, 0) and in_old51_[2:4] == (old_locked51_, old_free51_),
          "all of her changed: the twin wears all of the old outfit (%d of %d faces), none of the new one (%d)"
          % (in_old51_[3], old_free51_, in_new51_[3]))
    check(not draw_panels(bpy.context) and "Build again after changing these" in draw_panels(bpy.context, labels=True),
          "panels draw with a twin")
    # the twin off without building again, then the effect removed: nothing of it left
    s.twin_style = "NONE"
    left51_ = [o_.name for o_ in bpy.data.objects if o_.get(twin51_.P_TWIN) is not None]
    still51_ = [m_.name for ob_ in base.meshes for m_ in tint51_._materials(ob_) if m_.get(materials.P_TINT)]
    check(not left51_ and not still51_ and nodes51_.TWIN_GROUP not in bpy.data.node_groups,
          "the twin switched off: its objects, its group and the shadow's tint are gone (%s, %s)" % (left51_, still51_))
    s.twin_style = "SHADOW"
    back51_ = len(twin51_.objects(mask51_, "COPY"))
    bpy.ops.mmd_disperse.remove()
    left51_ = [o_.name for o_ in bpy.data.objects if o_.get(twin51_.P_TWIN) is not None]
    check(back51_ == len(hers51_) and not left51_ and not stale_drivers(hers51_)
          and nodes51_.TWIN_GROUP not in bpy.data.node_groups,
          "switched on again it is back (%d mirror images); removing the effect takes it all away" % back51_)
    s.path = "UP"
    hint51_ = "Give the path a sweep across her" in draw_panels(bpy.context, labels=True)
    s.path = "RIGHT_LEFT"
    check(hint51_ and "Give the path a sweep across her" not in draw_panels(bpy.context, labels=True),
          "the panel asks for a sweep across her when the path is another")
    settings_back(s, kept51_)
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.51a checks")

    # --- 1.51b: the fire twin (火焰分身握手): a twin in the new outfit wrapped in flames; with Start On: Twin's Touch the
    # mirror stands where her hand is held out furthest, so their hands meet, and the front sets off from that hand
    from mmd_disperse import cover_nodes as nodes51_, tint as tint51_, twin as twin51_

    kept51_ = settings_kept(s)
    s.base, s.target = base_root, target_was33_
    s.use_lock, s.follow_base = True, True
    was_camera51_ = scene.camera
    camera51_ = bpy.data.objects.new("MMDD Test Camera 51", bpy.data.cameras.new("MMDD Test Camera 51"))
    scene.collection.objects.link(camera51_)  # (in front of her: the right of the picture is her left)
    camera51_.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
    camera51_.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    scene.camera = camera51_
    hers51_ = list(base.meshes) + list(target.meshes)
    arm51_ = base.armature
    fps51_ = scene.render.fps / scene.render.fps_base

    def glass51b_():
        """(a point of the mirror, its unit normal toward the twin), world, at the current frame."""
        glass_ = next(iter(twin51_.objects(s.mask, "PLANE")))
        bpy.context.view_layer.update()
        turn_ = glass_.matrix_world.to_3x3().normalized()
        return np.array(glass_.matrix_world.translation), np.array(turn_ @ Vector((1.0, 0.0, 0.0)))

    def twin51b_(meshes_):
        """What the twin shows now of `meshes_`: (world positions of its points, how many faces, how many tongues of
        flame and embers it carries)."""
        deps_ = bpy.context.evaluated_depsgraph_get()
        points_, faces_, extras_ = [np.zeros((0, 3))], 0, 0
        for ob_ in meshes_:
            copy_ = next(o_ for o_ in twin51_.objects(s.mask, "COPY") if o_.get(twin51_.P_SOURCE) == ob_.name)
            ev_ = copy_.evaluated_get(deps_)
            me_ = ev_.to_mesh()
            try:
                co_ = np.zeros(len(me_.vertices) * 3, dtype=np.float32)
                me_.vertices.foreach_get("co", co_)
                faces_ += len(me_.polygons)
            finally:
                ev_.to_mesh_clear()
            mw_ = np.array(copy_.matrix_world, dtype=np.float64)
            points_.append(co_.reshape(-1, 3) @ mw_[:3, :3].T + mw_[:3, 3])
            extras_ += instance_count(copy_)
        return np.concatenate(points_), faces_, extras_

    # no hand held out in the dance: the front sets off at the start frame, the mirror half the Twin Distance away
    fresh_preset(s, "FIRE_TWIN")
    s.frame_start, s.frame_end = 20, 80
    built51_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
    lo51_ = np.min([rest_points_world(ob_).min(axis=0) for ob_ in hers51_], axis=0)
    hi51_ = np.max([rest_points_world(ob_).max(axis=0) for ob_ in hers51_], axis=0)
    point_, normal51_ = glass51b_() if built51_ else (np.zeros(3), np.zeros(3))
    check(built51_ and float(s.mask.get(effect.P_TRIGGER, 0.0)) < 0.0 and s.frame_start == 20
          and abs((point_ - 0.5 * (lo51_ + hi51_)) @ normal51_ - 0.5 * s.twin_distance) < 1e-3 * height
          and normal51_[0] > 0.99,
          "1.51: built the fire twin; no hand held out to it: the front sets off at the start frame, the mirror half "
          "the Twin Distance to the right of the picture")
    pose51_ = arm51_.animation_data.action if arm51_.animation_data else None
    reach51_ = bpy.data.actions.new("MMDD Test Reach")
    if arm51_.animation_data is None:
        arm51_.animation_data_create()
    arm51_.animation_data.action = reach51_
    limb51_ = arm51_.pose.bones.get("腕.L") or arm51_.pose.bones.get("左腕")
    mode51_ = limb51_.rotation_mode
    limb51_.rotation_mode = "QUATERNION"
    for frame_, angle_ in ((1, -40.0), (50, -40.0), (60, 60.0), (70, -40.0)):  # (her left arm out to the side and up)
        limb51_.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(angle_))
        limb51_.keyframe_insert("rotation_quaternion", frame=frame_)
    try:
        s.frame_start, s.frame_end = 1, 60
        built51_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
        touch51_ = float(s.mask.get(effect.P_TRIGGER, -1.0)) if built51_ else -1.0
        check(built51_ and 52.0 <= touch51_ <= 66.0 and s.frame_start == int(round(touch51_))
              and s.frame_end == s.frame_start + 59,
              "Twin's Touch: her left hand held out to the twin's side found at frame %.0f (the arm goes out from 50 "
              "to 70), the change starts there (frames %d to %d)" % (touch51_, s.frame_start, s.frame_end))
        scene.frame_set(int(round(touch51_)))
        point_, normal51_ = glass51b_()
        wrist_, finger_ = motion._hand(arm51_, "L")
        tip51_ = np.array(arm51_.matrix_world @ (wrist_.head + 2.0 * (finger_.head - wrist_.head)))
        seen51_ = twin51b_(target.meshes)
        near51_ = float(np.linalg.norm(seen51_[0] - tip51_, axis=1).min()) if len(seen51_[0]) else 9e9
        soonest51_ = []  # (where the front comes first: the point of the old outfit with the least way to go)
        for ob_ in base.meshes:
            way_ = np.zeros(len(ob_.data.vertices), dtype=np.float32)
            ob_.data.attributes[ATTR_ARRIVAL].data.foreach_get("value", way_)
            soonest51_.append((float(way_.min()), rest_points_world(ob_)[int(way_.argmin())]))
        start51_ = np.array(min(soonest51_, key=lambda p_: p_[0])[1])
        rest_wrist51_ = np.array(arm51_.matrix_world @ wrist_.bone.head_local)
        check(abs((tip51_ - point_) @ normal51_) < 0.005 * height and near51_ < 0.04 * height
              and seen51_[1] > 1000 and seen51_[2] > 20,
              "the mirror stands at her fingertips then (%.3f h off), so the twin's hand meets hers (%.3f h away); the "
              "twin wears the new outfit (%d faces) and burns (%d tongues of flame)"
              % (abs((tip51_ - point_) @ normal51_) / height, near51_ / height, seen51_[1], seen51_[2]))
        check(s.path == "SURFACE" and np.linalg.norm(start51_ - rest_wrist51_) < 0.08 * height
              and not [m_.name for ob_ in base.meshes for m_ in tint51_._materials(ob_) if m_.get(materials.P_TINT)],
              "the front sets off from that hand (it comes first %.3f h from her left wrist); her old outfit keeps "
              "its colours" % (np.linalg.norm(start51_ - rest_wrist51_) / height))
        first51_ = effect._first_key(s.mask)
        done51_ = effect._frame_at(s.mask, float(s.mask[effect.P_WAVE]))
        scene.frame_set(int(round(0.5 * (first51_ + done51_))))
        half51_ = twin51b_(target.meshes)
        s.twin_embers = 0
        scene.frame_set(int(round(0.5 * (first51_ + done51_))))
        bare51_ = twin51b_(target.meshes)
        s.twin_embers = 600
        copy_ = next(iter(twin51_.objects(s.mask, "COPY")))
        check(0 < half51_[1] < seen51_[1] and half51_[2] > bare51_[2] > 0
              and fcurves(copy_, "hide_render")[0].evaluate(math.ceil(done51_) + 2) > 0.5
              and fcurves(copy_, "hide_render")[0].evaluate(math.floor(done51_)) < 0.5,
              "as she changes the twin goes where she does (%d of %d faces left half way), embers coming off it (%d "
              "more than its %d tongues of flame), and it is gone as she is done"
              % (half51_[1], seen51_[1], half51_[2] - bare51_[2], bare51_[2]))
        check(not draw_panels(bpy.context), "panels draw with the fire twin")
    finally:
        arm51_.animation_data.action = pose51_
        bpy.data.actions.remove(reach51_)
        limb51_.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        limb51_.rotation_mode = mode51_
    bpy.ops.mmd_disperse.remove()
    left51_ = [o_.name for o_ in bpy.data.objects if o_.get(twin51_.P_TWIN) is not None]
    check(not left51_ and not stale_drivers(hers51_) and nodes51_.TWIN_GROUP not in bpy.data.node_groups,
          "removed: nothing of the fire twin left (%s)" % left51_)
    scene.camera = was_camera51_
    data51_ = camera51_.data
    bpy.data.objects.remove(camera51_)
    bpy.data.cameras.remove(data51_)
    settings_back(s, kept51_)
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.51b checks")

    # --- 1.51c: the colour card (色卡变装): a card in her hand flips over on the beats, three colours of the new outfit
    # with their codes, her clothes turning each; the fourth flip is the photo, and the new outfit comes
    from mmd_disperse import clock as clock51_, cover as cover51_, cues as cues51_, photo as photo51_
    from mmd_disperse import tint as tint51_, vanish as vanish51_

    kept51_ = settings_kept(s)
    s.base, s.target = base_root, target_was33_
    s.use_lock, s.follow_base, s.cue_markers = True, True, True
    was_camera51_ = scene.camera
    camera51_ = bpy.data.objects.new("MMDD Test Camera 51", bpy.data.cameras.new("MMDD Test Camera 51"))
    scene.collection.objects.link(camera51_)
    camera51_.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
    camera51_.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    scene.camera = camera51_
    fps51_ = scene.render.fps / scene.render.fps_base
    write_beats(scene, 4, 12, 40)  # (a beat every 12 frames: 4, 16 .. 100, 112 ..)
    beat51_ = set(beats.beat_frames())

    def card_plan51_():
        """(the card's plan as the effect syncs it, the big moment's frame)."""
        wave_ = float(s.mask[effect.P_WAVE])
        moment_ = effect._frame_at(s.mask, effect._finale_start(s, wave_, s.mask))
        return photo51_.plan_for(s, moment_, clock51_.scene_frame(s.mask, effect._first_key(s.mask))), moment_

    def showing51_(frame_):
        """The kinds of the card's chips and figures that show at `frame_`."""
        out_ = set()
        for o_ in cover51_.objects(s.mask):
            kind_ = o_.get(cover51_.P_KIND)
            curves_ = fcurves(o_, "hide_render")
            if (kind_.startswith("CHIP") or kind_ == "PHOTO_FIGURE") and curves_ and curves_[0].evaluate(frame_) < 0.5:
                out_.add(kind_)
        return sorted(out_)

    fresh_preset(s, "COLOR_CARD_SNAP")
    s.frame_start, s.frame_end = 100, 130
    check(s.cover_style == "SWATCH" and s.swatch_end == "SNAP" and bpy.ops.mmd_disperse.build() == {"FINISHED"},
          "1.51: built the colour card, the new outfit all at once on its last flip")
    plan51_, moment51_ = card_plan51_()
    flips51_ = [int(f_) for f_ in plan51_["flips"]]
    kinds51_ = sorted({o_.get(cover51_.P_KIND) for o_ in cover51_.objects(s.mask)})
    check(kinds51_ == sorted(set(cover51_.KINDS["SWATCH"])) and cover51_.seen_of(s.mask) is not None,
          "its pieces: the card, four chips, the photo's figure (%s)" % kinds51_)
    check(flips51_[3] == math.ceil(moment51_ - 1e-6) and all(f_ in beat51_ for f_ in flips51_[:3])
          and [b_ - a_ for a_, b_ in zip(flips51_, flips51_[1:3])] == [12, 12] and 6 <= flips51_[3] - flips51_[2] <= 18,
          "it flips on the three beats before the big moment and to the photo with it (%s; the moment %.2f)"
          % (flips51_, moment51_))
    card51_ = next(iter(cover51_.objects(s.mask, "POLAROID")))
    colors51_ = photo51_.swatch_colors(s, s.mask)
    kept_colors51_ = [float(v_) for v_ in s.mask.get(photo51_.P_SWATCH, ())]
    found51_ = [tuple(kept_colors51_[3 * k_:3 * k_ + 3]) for k_ in range(len(kept_colors51_) // 3)]
    own51_ = [tuple(s.swatch_color_a), tuple(s.swatch_color_b), tuple(s.swatch_color_c)]
    chips51_ = [next(iter(cover51_.objects(s.mask, "CHIP_%d" % k_))) for k_ in range(4)]
    apart51_ = min(float(np.linalg.norm(np.subtract(a_, b_))) for k_, a_ in enumerate(colors51_)
                   for b_ in colors51_[k_ + 1:])
    check(len(found51_) == 3 and apart51_ > 0.05 and s.swatch_auto
          and np.allclose(colors51_, photo51_.card_colors(found51_, own51_), atol=1e-6)
          and all(np.allclose(chips51_[k_ + 1].color[:3], colors51_[k_], atol=1e-4) for k_ in range(3))
          and np.allclose(chips51_[0].color[:3], photo51_.SWATCH_BLANK, atol=1e-4)
          and all(c_.parent == card51_ for c_ in chips51_),
          "three colours on the card, a chip for each and a blank one: the new outfit's own (%s), its greys replaced "
          "by the panel's (on the card: %s)" % ([photo51_.hex_code(c_) for c_ in found51_],
                                               [photo51_.hex_code(c_) for c_ in colors51_]))
    inked51_ = []
    for k_, chip_ in enumerate(chips51_):
        ink_ = np.zeros(len(chip_.data.polygons), dtype=np.float32)
        chip_.data.attributes["mmdd_ink"].data.foreach_get("value", ink_)
        co_ = np.zeros(len(chip_.data.vertices) * 3, dtype=np.float32)
        chip_.data.vertices.foreach_get("co", co_)
        code_ = co_.reshape(-1, 3)[4:]
        inside_ = (not len(code_)) or bool(
            np.abs(code_[:, 0]).max() <= 0.5 * photo51_.CODE[2] + 1e-4
            and np.abs(code_[:, 1] - photo51_.CODE[1]).max() <= 0.5 * photo51_.CODE[0] + 1e-4)
        inked51_.append((int(ink_.sum()), inside_,
                         chip_.get(cover51_.P_KEY) == "chip:1:" + (photo51_.hex_code(colors51_[k_ - 1]) if k_ else "")))
    check(inked51_[0][0] == 0 and all(n_ > 20 and in_ and key_ for n_, in_, key_ in inked51_[1:]),
          "each colour's code is written under its block, on the card's white margin (faces of ink: %s)"
          % [n_ for n_, _in, _key in inked51_])
    shows51_ = [showing51_(f_) for f_ in (flips51_[0] - 1, flips51_[0], flips51_[1] - 1, flips51_[1], flips51_[2],
                                           flips51_[3] - 1, flips51_[3])]
    check(shows51_ == [["CHIP_0"], ["CHIP_1"], ["CHIP_1"], ["CHIP_2"], ["CHIP_3"], ["CHIP_3"], ["PHOTO_FIGURE"]],
          "the card shows one thing at a time: blank, the three colours from their flips on, then the photo (%s)"
          % shows51_)
    turn51_ = next(fc_ for fc_ in fcurves(card51_, "rotation_euler") if fc_.array_index == 1)
    half51_ = plan51_["half"]
    turns51_ = [[math.degrees(turn51_.evaluate(f_ + d_)) for d_ in (-half51_, -1, 0, half51_ - 1)] for f_ in flips51_]
    edge51_ = max(abs(math.degrees(turn51_.evaluate(f_)))
                  for f_ in range(int(plan51_["first"]), int(math.ceil(plan51_["gone"])) + 1))
    check(all(abs(t_[0]) < 1e-3 and t_[1] > 30.0 and t_[2] < -30.0 and abs(t_[3]) < 1e-3 for t_ in turns51_)
          and edge51_ < 89.0,
          "each flip turns the card away and back from the other side on its frame (never edge on at a whole frame: "
          "%.0f degrees at most; the first: %s)" % (edge51_, ["%.0f" % t_ for t_ in turns51_[0]]))
    scene.frame_set(flips51_[1] + 3)
    bpy.context.view_layer.update()
    wrist_, finger_ = motion._hand(base.armature, "R")
    palm51_ = np.array(base.armature.matrix_world @ (wrist_.head + 0.6 * (finger_.head - wrist_.head)))
    held51_ = np.array(card51_.matrix_world.translation) - palm51_ - np.array((0.0, 0.0, 0.06 * height))
    check(np.linalg.norm(held51_) < 0.03 * height and not showing51_(plan51_["first"] - 2)
          and fcurves(card51_, "hide_render")[0].evaluate(flips51_[1] + 3) < 0.5
          and fcurves(card51_, "hide_render")[0].evaluate(plan51_["first"] - 2) > 0.5,
          "the card is in her right hand, just over her palm (%.3f h off)" % (np.linalg.norm(held51_) / height))
    # her clothes: the card's colours from its flips on, her own again after the moment; her skin, hair and face not
    dyed51_ = [m_ for ob_ in base.meshes for m_ in tint51_._materials(ob_) if m_.get(materials.P_TINT)]
    on51_, slot51_ = [], []
    for m_ in dyed51_:
        drivers_ = m_.node_tree.animation_data.drivers if m_.node_tree.animation_data else []
        on51_ += [d_.driver.expression for d_ in drivers_ if (materials.TINT + " On") in d_.data_path]
        slot51_ += [d_.driver.expression for d_ in drivers_ if (materials.TINT + " A") in d_.data_path]
    after51_ = int(math.ceil(moment51_ + 1.0)) + 1
    lit51_ = [[eval(e_, {"frame": f_, "__builtins__": {}}) for f_ in (flips51_[0] - 1, flips51_[0], flips51_[3],
                                                                        after51_)] for e_ in on51_]
    which51_ = [[eval(e_, {"frame": f_, "__builtins__": {}}) for f_ in (flips51_[0], flips51_[1] - 1, flips51_[1],
                                                                          flips51_[2], flips51_[3])] for e_ in slot51_]
    ramp51_ = dyed51_[0].node_tree.nodes[materials.TINT + " Palette"].color_ramp if dyed51_ else None
    check(dyed51_ and len(on51_) == len(slot51_) == len(dyed51_) and all(v_ == [0, 1, 1, 0] for v_ in lit51_)
          and all(v_ == [0, 0, 1, 2, 2] for v_ in which51_)
          and all(np.allclose(ramp51_.elements[k_].color[:3], colors51_[k_], atol=1e-4) for k_ in range(3))
          and not [m_.name for m_ in dyed51_ if vanish51_.is_skin(m_.name)],
          "her clothes turn the colour the card shows at each flip, till the new outfit is on (%d materials; not her "
          "skin, hair and face)" % len(dyed51_))
    # Outfit's Colours off: the panel's three, on the card and on her clothes, without building again
    s.swatch_auto, s.swatch_color_b = False, (0.1, 0.8, 0.3)
    own51_ = [tuple(s.swatch_color_a), tuple(s.swatch_color_b), tuple(s.swatch_color_c)]
    chips51_ = [next(iter(cover51_.objects(s.mask, "CHIP_%d" % k_))) for k_ in range(4)]
    ramp51_ = dyed51_[0].node_tree.nodes[materials.TINT + " Palette"].color_ramp if dyed51_ else None
    check(all(np.allclose(chips51_[k_ + 1].color[:3], own51_[k_], atol=1e-4) for k_ in range(3))
          and chips51_[2].get(cover51_.P_KEY) == "chip:1:" + photo51_.hex_code(own51_[1])
          and ramp51_ is not None
          and all(np.allclose(ramp51_.elements[k_].color[:3], own51_[k_], atol=1e-4) for k_ in range(3)),
          "Outfit's Colours off: the panel's three on the card (the second: %s) and on her clothes"
          % photo51_.hex_code(own51_[1]))
    s.swatch_auto, s.swatch_color_b = True, (1.0, 0.72, 0.12)
    card51_ = next(iter(cover51_.objects(s.mask, "POLAROID")))
    marks51_ = cue_marks(scene)
    check(sorted(marks51_.get(cues51_.label("FLIP"), [])) == flips51_,
          "the flips are marked on the timeline (%s)" % sorted(marks51_.get(cues51_.label("FLIP"), [])))
    check(not draw_panels(bpy.context), "panels draw with the colour card")
    # Card Ends: Fills the Picture: the photo in her hand a moment, then the card flies at the lens like the polaroid
    s.swatch_end = "POLAROID"
    plan51_, moment51_ = card_plan51_()
    card51_ = next(iter(cover51_.objects(s.mask, "POLAROID")))
    size51_ = next(fc_ for fc_ in fcurves(card51_, "scale") if fc_.array_index == 0)
    depth51_ = next(fc_ for fc_ in fcurves(card51_, "location") if fc_.array_index == 2)

    def looks51_(frame_):
        """How big the card looks at `frame_`: its size over how far in front of the camera it is."""
        return size51_.evaluate(frame_) / max(-depth51_.evaluate(frame_), 1e-9)

    check(plan51_["flips"][3] == math.ceil(moment51_ - (photo51_.FLY + photo51_.SWATCH_SHOW) * fps51_ - 1e-6)
          and looks51_(moment51_ - 1.0) > 4.0 * looks51_(plan51_["flips"][3])
          and showing51_(plan51_["flips"][3]) == ["PHOTO_FIGURE"],
          "Fills the Picture: the photo %.1f s before the moment, the card over the lens by then (it looks %.0f times "
          "as big)" % ((moment51_ - plan51_["flips"][3]) / fps51_,
                       looks51_(moment51_ - 1.0) / max(looks51_(plan51_["flips"][3]), 1e-9)))
    # Card Ends: From Her Hand: the last flip where the front sets off, from the hand that holds the card
    fresh_preset(s, "COLOR_CARD")
    s.frame_start, s.frame_end = 100, 130
    built51_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
    plan51_, moment51_ = card_plan51_()
    bpy.context.view_layer.update()
    start51_ = np.array(s.mask.matrix_world.translation)
    rest_wrist51_ = np.array(base.armature.matrix_world @ wrist_.bone.head_local)
    check(built51_ and s.swatch_end == "HAND" and plan51_["flips"] == [64.0, 76.0, 88.0, 100.0]
          and np.linalg.norm(start51_ - rest_wrist51_) < 1e-3 * height and moment51_ > 101.0
          and showing51_(100) == ["PHOTO_FIGURE"],
          "From Her Hand: the card flips to the photo as the front sets off (%s; the new outfit complete at %.1f), "
          "from her right wrist" % (plan51_["flips"], moment51_))
    s.swatch_pace = "TWO"
    plan51_, moment51_ = card_plan51_()
    watched51_ = cover51_.seen_of(s.mask)["frames"]
    check(plan51_["flips"] == [28.0, 52.0, 76.0, 100.0] and showing51_(28) == ["CHIP_1"]
          and showing51_(27) == ["CHIP_0"] and min(watched51_) <= plan51_["first"]
          and max(watched51_) >= plan51_["gone"],
          "On Every Other Beat: two beats apart, without building again (%s; she was watched from frame %d to %d)"
          % (plan51_["flips"], min(watched51_), max(watched51_)))
    # the cover off: the card, the colours on her clothes and the marks go
    s.cover_style = "NONE"
    still51_ = [m_.name for ob_ in base.meshes for m_ in tint51_._materials(ob_) if m_.get(materials.P_TINT)]
    check(not cover51_.objects(s.mask) and not still51_ and cues51_.label("FLIP") not in cue_marks(scene),
          "the cover off: the card, the colours on her clothes and the marks of its flips are gone (%s)" % still51_)
    bpy.ops.mmd_disperse.remove()
    s.cover_style, s.swatch_end, s.entrance = "SWATCH", "SNAP", "GROW"
    hint51_ = "Pair it with New Outfit Entrance: All at Once" in draw_panels(bpy.context, labels=True)
    s.entrance = "SWAP"
    check(hint51_ and "Pair it with New Outfit Entrance: All at Once" not in draw_panels(bpy.context, labels=True),
          "the panel asks for the swap entrance with the endings that are the big moment")
    view51_ = bpy.context.preferences.view
    was51_ = (view51_.language, view51_.use_translate_interface, view51_.use_translate_new_dataname)
    try:
        view51_.language = "zh_CN" if bpy.app.version < (4, 0, 0) else "zh_HANS"
        view51_.use_translate_interface = True
        named51_ = cues51_.label("FLIP")
    finally:
        view51_.language, view51_.use_translate_interface, view51_.use_translate_new_dataname = was51_
    check(named51_ == "MMDD 翻卡", "the flips' cue in Chinese: %s" % named51_)
    beats.remove()
    scene.camera = was_camera51_
    data51_ = camera51_.data
    bpy.data.objects.remove(camera51_)
    bpy.data.cameras.remove(data51_)
    settings_back(s, kept51_)
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.51c checks")

    # --- 1.51d: split down the back (后背裂开: Rip Open mirrored to her back, on a turn) and the bracelet (手环变身: Start
    # On: Touch the Wrist, the arm whose wrist is pressed changing first)
    from mmd_disperse import cover_nodes as nodes51_, peel as peel51_

    kept51_ = settings_kept(s)
    s.base, s.target = base_root, target_was33_
    s.use_lock, s.follow_base = True, True
    fps51_ = scene.render.fps / scene.render.fps_base
    was_camera51_ = scene.camera
    camera51_ = bpy.data.objects.new("MMDD Test Camera 51", bpy.data.cameras.new("MMDD Test Camera 51"))
    scene.collection.objects.link(camera51_)
    camera51_.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
    camera51_.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    scene.camera = camera51_

    def torn51_(style_):
        """The old outfit torn off the way `style_` says: (built, how far back (world +Y: she faces -Y) the middle of
        the torn cloth has gone 0.6 of the way through the tearing, how much wider apart its points are across her
        then, the faces it has before the moment / during / after, the group's Style and Back on its twins)."""
        fresh_preset(s, "SHIRT_RIP")
        s.trigger, s.frame_start, s.frame_end, s.peel_style, s.peel_time = "NONE", 20, 80, style_, 0.5
        built_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
        moment_ = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
        span_ = s.peel_time * fps51_
        twins_ = peel51_.objects(s.mask, "TWIN")
        ids_ = input_identifiers(bpy.data.node_groups[nodes51_.PEEL_GROUP])
        set_ = sorted({(int(m_[ids_["Style"]]), bool(m_[ids_["Back"]])) for t_ in twins_ for m_ in t_.modifiers
                       if m_.type == "NODES"})
        shots_ = []
        for f_ in (moment_ - 2, moment_ + 0.04 * span_, moment_ + 0.6 * span_, moment_ + 1.15 * span_ + 2):
            scene.frame_set(int(round(f_)))
            deps_ = bpy.context.evaluated_depsgraph_get()
            pts_ = np.array([tuple(t_.matrix_world @ v_.co) for t_ in twins_
                             for v_ in t_.evaluated_get(deps_).data.vertices]).reshape(-1, 3)
            shots_.append((pts_, sum(len(t_.evaluated_get(deps_).data.polygons) for t_ in twins_)))
        (_p0, before_), (start_, during_), (flown_, _n), (_p3, after_) = shots_
        if not len(start_) or not len(flown_):
            return built_, 0.0, 0.0, (before_, during_, after_), set_
        return (built_, float(flown_[:, 1].mean() - start_[:, 1].mean()),
                float(np.abs(flown_[:, 0] - flown_[:, 0].mean()).mean() / max(
                    np.abs(start_[:, 0] - start_[:, 0].mean()).mean(), 1e-9)), (before_, during_, after_), set_)

    rip51_, back51_ = torn51_("RIP"), torn51_(peel51_.BACK)
    check(rip51_[0] and back51_[0] and rip51_[4] == [(0, False)] and back51_[4] == [(0, True)]
          and back51_[3][0] == 0 and back51_[3][1] > 100 and back51_[3][2] == 0,
          "1.51: split down the back is the group's rip with its Back on (%s, %s); nothing before the moment or after "
          "it (%s faces)" % (rip51_[4], back51_[4], back51_[3]))
    check(rip51_[1] > 0.05 * height and back51_[1] < -0.05 * height and back51_[2] > 1.2 and rip51_[2] > 1.2,
          "ripped open the halves go off behind her (%.2f h), split down the back they go forward (%.2f h), wide "
          "apart both ways (%.1f and %.1f times as wide)"
          % (rip51_[1] / height, back51_[1] / height, rip51_[2], back51_[2]))
    # the preset: her back splits open as she turns it to the camera (her root spins round from frame 30 to 70)
    root51_ = base_root.animation_data.action if base_root.animation_data else None
    try:
        base_root.rotation_euler.z = 0.0
        base_root.keyframe_insert("rotation_euler", index=2, frame=30)
        base_root.rotation_euler.z = 2.0 * math.pi
        base_root.keyframe_insert("rotation_euler", index=2, frame=70)
        fresh_preset(s, "BACK_SPLIT")
        s.frame_start, s.frame_end = 1, 100
        scene.frame_set(1)
        built51_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
        turned51_ = float(s.mask.get(effect.P_TRIGGER, -1.0)) if built51_ else -1.0
        moment51_ = effect._frame_at(s.mask, effect._finale_start(s, float(s.mask.get(effect.P_WAVE, 0.0)), s.mask))
        check(built51_ and s.peel_style == peel51_.BACK and abs(turned51_ - 50.0) <= 1.0
              and abs(moment51_ - turned51_) <= 1.0 and len(peel51_.objects(s.mask, "TWIN")) > 0,
              "the preset: her back turned to the camera at frame %.0f, the tearing from then (the moment %.1f)"
              % (turned51_, moment51_))
        check(not draw_panels(bpy.context), "panels draw with the back split")
    finally:
        spun51_ = base_root.animation_data.action if base_root.animation_data else None
        if base_root.animation_data is not None:
            base_root.animation_data.action = root51_
        if spun51_ is not None and spun51_ != root51_:
            bpy.data.actions.remove(spun51_)
        base_root.rotation_euler.z = 0.0
    # the bracelet: the arm whose wrist is pressed changes first (the move itself is checked on made-up motions; here
    # it is handed to the build), her left arm when the dance has no such move
    def arms51_():
        """How far the front has to go to the points of her old outfit's left arm and of her right one (medians)."""
        left_, right_ = [], []
        for ob_ in base.meshes:
            way_ = np.zeros(len(ob_.data.vertices), dtype=np.float32)
            ob_.data.attributes[ATTR_ARRIVAL].data.foreach_get("value", way_)
            across_ = rest_points_world(ob_)[:, 0] - float(centre_xy[0])
            left_.append(way_[across_ > 0.25 * height])  # (she faces -Y: her left arm is at +X)
            right_.append(way_[across_ < -0.25 * height])
        left_, right_ = np.concatenate(left_), np.concatenate(right_)
        return (float(np.median(left_)) if len(left_) else -1.0, float(np.median(right_)) if len(right_) else -1.0)

    fresh_preset(s, "BRACELET")
    s.frame_start, s.frame_end = 20, 80
    built51_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
    plain51_ = arms51_() if built51_ else (-1.0, -1.0)
    check(built51_ and s.trigger == "WRIST" and float(s.mask.get(effect.P_TRIGGER, 0.0)) < 0.0 and s.frame_start == 20
          and 0.0 <= plain51_[0] < 0.6 * plain51_[1],
          "1.51: built the bracelet; no wrist pressed in the dance: from the start frame, her left arm first (the "
          "front's way to her left arm %.2f, to her right %.2f)" % plain51_)
    find51_ = effect._find_move
    spots51_ = motion.start_points(base.armature, ("R",))

    def pressed51_(*_args, **_kw):
        return {"frame": 30.0, "points": spots51_[0], "bones": spots51_[1], "parts": ("R",)}

    try:
        effect._find_move = pressed51_
        built51_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
    finally:
        effect._find_move = find51_
    pressed_arms51_ = arms51_() if built51_ else (-1.0, -1.0)
    check(built51_ and s.frame_start == 30 and float(s.mask.get(effect.P_TRIGGER, -1.0)) == 30.0
          and s.first_limb == "LEFT" and 0.0 <= pressed_arms51_[1] < 0.6 * pressed_arms51_[0],
          "her right wrist pressed at frame 30: the change starts there and her right arm goes first, whatever One "
          "Arm First says (the front's way to her right arm %.2f, to her left %.2f)"
          % (pressed_arms51_[1], pressed_arms51_[0]))
    check(not draw_panels(bpy.context), "panels draw with the bracelet")
    bpy.ops.mmd_disperse.remove()
    check(not [o_.name for o_ in bpy.data.objects if o_.get(peel51_.P_PEEL) is not None]
          and not stale_drivers(list(base.meshes) + list(target.meshes)),
          "removed: no twins of the tearing and no drivers left on her meshes")
    scene.camera = was_camera51_
    data51_ = camera51_.data
    bpy.data.objects.remove(camera51_)
    bpy.data.cameras.remove(data51_)
    settings_back(s, kept51_)
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.51d checks")

    # --- 1.51e: the hollow mask (白骨面具: goo that stays on her face alone, two red stripes on it) and the zombie's skin
    # (僵尸皮肤: the new outfit's bare skin in another colour)
    from mmd_disperse import tint as tint51_, vanish as vanish51_

    kept51_ = settings_kept(s)
    s.base, s.target = base_root, target_was33_
    s.use_lock, s.follow_base = True, True
    locks51_ = s.lock_patterns
    was_camera51_ = scene.camera
    camera51_ = bpy.data.objects.new("MMDD Test Camera 51", bpy.data.cameras.new("MMDD Test Camera 51"))
    scene.collection.objects.link(camera51_)
    camera51_.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
    camera51_.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    scene.camera = camera51_

    def mask51_():
        """(Mask Only, Stripes) as the goo coat's materials of the new outfit have them: the sets of their values."""
        only_, stripes_ = set(), set()
        for ob_ in target.meshes:
            for slot_ in ob_.material_slots:
                mat_ = slot_.material
                if mat_ is None or mat_.get(materials.P_LAYER) != materials.LAYER_REVISION:
                    continue
                nodes_ = mat_.node_tree.nodes
                only_.add(float(nodes_[materials.LAYER + " Mask Only"].outputs[0].default_value))
                stripes_.add(float(nodes_[materials.LAYER + " Stripes"].outputs[0].default_value))
        return only_, stripes_

    fresh_preset(s, "HOLLOW_MASK")
    s.frame_start, s.frame_end = 20, 80
    built51_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
    coat51_ = next((sl_.material for ob_ in target.meshes for sl_ in ob_.material_slots if sl_.material is not None
                    and sl_.material.get(materials.P_LAYER) == materials.LAYER_REVISION), None)
    wired51_ = False
    if coat51_ is not None:
        nodes_ = coat51_.node_tree.nodes
        wired51_ = (nodes_[materials.LAYER + " Mask Only"].outputs[0].is_linked
                    and nodes_[materials.LAYER + " Stripes"].outputs[0].is_linked
                    and nodes_[materials.LAYER + " Stripe Mix"].inputs[0].is_linked
                    and nodes_[materials.LAYER + " Stripe Mix"].outputs[0].is_linked
                    and nodes_[materials.LAYER + " Stay"].outputs[0].default_value == 1.0)
    check(built51_ and s.venom_mask_only and s.layer_stay and "face" not in s.lock_patterns.lower()
          and mask51_() == ({1.0}, {1.0}) and wired51_,
          "1.51: built the hollow mask: the goo coat stays, on her face only, with its stripes (Mask Only %s, Stripes "
          "%s on the new outfit's materials)" % mask51_())
    s.venom_mask_only = False
    plain51_ = mask51_()
    s.venom_mask_stripes = False
    bare51_ = mask51_()
    s.venom_mask_only, s.venom_mask_stripes = True, True
    check(plain51_ == ({0.0}, {1.0}) and bare51_ == ({0.0}, {0.0}) and mask51_() == ({1.0}, {1.0})
          and not draw_panels(bpy.context),
          "Mask Only and Red Stripes go off and on again without building; the panels draw")
    bpy.ops.mmd_disperse.remove()
    s.lock_patterns = locks51_

    def dyed51_(meshes_):
        return sorted({m_.name for ob_ in meshes_ for m_ in tint51_._materials(ob_) if m_.get(materials.P_TINT)})

    fresh_preset(s, "ZOMBIE")
    s.frame_start, s.frame_end = 20, 80
    built51_ = bpy.ops.mmd_disperse.build() == {"FINISHED"}
    skins51_ = dyed51_(target.meshes)
    first51_ = next((m_ for ob_ in target.meshes for m_ in tint51_._materials(ob_) if m_.get(materials.P_TINT)), None)
    look51_ = False
    if first51_ is not None:
        nodes_ = first51_.node_tree.nodes
        look51_ = (nodes_[materials.TINT + " On"].outputs[0].default_value == 1.0
                   and np.allclose(nodes_[materials.TINT + " Palette"].color_ramp.elements[0].color[:3],
                                   tuple(s.skin_tint_color), atol=1e-4))
    # (the new outfit of the test covers all of her body: her face is all the bare skin it has)
    check(built51_ and s.skin_tint and "face" not in s.lock_patterns.lower() and len(skins51_) >= 1
          and any("face" in n_.lower() for n_ in skins51_)
          and all(vanish51_.is_bare_skin(n_) for n_ in skins51_) and not dyed51_(base.meshes) and look51_,
          "1.51: built the zombie: the new outfit's bare skin has the new colour, all through (%s); the old outfit "
          "keeps its own; her face is no longer among the shared parts" % skins51_)
    s.skin_tint = False
    none51_ = dyed51_(target.meshes)
    s.skin_tint = True
    check(not none51_ and dyed51_(target.meshes) == skins51_ and not draw_panels(bpy.context),
          "New Skin Colour goes off and on again without building; the panels draw")
    bpy.ops.mmd_disperse.remove()
    check(not dyed51_(target.meshes) and not dyed51_(base.meshes), "removed: no tint left in her materials")
    scene.camera = was_camera51_
    data51_ = camera51_.data
    bpy.data.objects.remove(camera51_)
    bpy.data.cameras.remove(data51_)
    settings_back(s, kept51_)
    s.lock_patterns = locks51_
    s.base, s.target = base_root, target_was33_
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "rebuilt after the 1.51e checks")

    # --- leave behind: the body slides sideways while it disintegrates; recorded flakes stay where they
    # broke off, the others ride along
    arm = base.armature
    centre = arm.pose.bones.get("センター") or next(pb for pb in arm.pose.bones if pb.parent is None)
    old_action = arm.animation_data.action if arm.animation_data else None
    centre.location = (0.0, 0.0, 0.0)
    centre.keyframe_insert("location", frame=1)
    centre.location = (0.5 * height, 0.0, 0.0)
    centre.keyframe_insert("location", frame=100)
    to_mesh = base.meshes[0].matrix_world.inverted() @ arm.matrix_world
    scene.frame_set(30)
    head30 = to_mesh @ centre.head
    scene.frame_set(60)
    slide = (to_mesh @ centre.head) - head30
    direction = np.array(slide.normalized())
    s.exit_style, s.particles = "FRAGMENTS", "PETAL"
    shots, petals = {}, {}
    for keep in (False, True):
        s.leave_behind = keep
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with leave behind = %s" % keep)
        scene.frame_set(60)
        shots[keep] = flake_positions(base.meshes[0])
        petals[keep] = instance_count(base.meshes[0])
    check(launch.has_launch(base.meshes[0]), "launch positions recorded")
    # (Blender 3.6 lost the petal shape when it was first referenced during the recording)
    check(petals[True] == petals[False] > 0, "the same petals released with leave behind (%s)" % petals)
    check(not draw_panels(bpy.context), "panels draw with leave behind")
    # Same flakes in both builds; recorded ones trail the riding ones by the slide since they broke off
    # (flakes live a few frames), and none is ahead of where the body was.
    (riding, flying), (left, flying_left) = shots[False], shots[True]
    same = riding.shape == left.shape and bool((flying == flying_left).all()) and bool(flying.any())
    lag = (riding[flying] - left[flying]) @ direction if same else np.zeros(1)
    per_frame = slide.length / 30.0
    check(same and np.percentile(lag, 90) > per_frame and lag.min() > -0.01 * height,
          "flakes left behind: 10%% trail by over %.2f (body slides %.2f per frame), none ahead (%.3f)"
          % (np.percentile(lag, 90), per_frame, lag.min()))
    s.particle_life = s.particle_life + 0.05  # the petals set the tail: the mask keys change
    check(not launch.has_launch(base.meshes[0]), "recording dropped when the timing changes")
    s.particle_life = s.particle_life - 0.05
    # Chunks break off whole: each is thrown from where the body was at that moment, all of it at once (its
    # vertices taken at their own moments would shear it along the slide).
    s.exit_style, s.particles = "CHUNKS", "NONE"
    shots = {}
    for keep in (False, True):
        s.leave_behind = keep
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build cast-off with leave behind = %s" % keep)
        scene.frame_set(60)
        shots[keep] = flake_positions(base.meshes[0])
    check(launch.has_launch(base.meshes[0], chunks=True), "chunk launch positions recorded")
    check(not draw_panels(bpy.context), "panels draw with chunks left behind")
    (riding, flying), (left, flying_left) = shots[False], shots[True]
    same = riding.shape == left.shape and bool((flying == flying_left).all()) and bool(flying.any())
    along, spread = np.zeros(1), np.full(1, np.inf)
    if same:
        lag = riding[flying] - left[flying]
        along = lag @ direction
        spread = piece_spread(lag, evaluated_islands(base.meshes[0])[flying])
    check(same and np.percentile(along, 90) > per_frame and along.min() > -0.01 * height,
          "chunks left behind: 10%% trail by over %.2f, none ahead (%.3f)" % (np.percentile(along, 90), along.min()))
    check(float(np.median(spread)) < 0.002 * height, "each chunk left behind in one piece (median spread %.4f, "
          "%d chunks in the air)" % (float(np.median(spread)), len(spread)))
    s.piece_size = s.piece_size * 1.2
    check(not launch.has_launch(base.meshes[0], chunks=True) and launch.has_launch(base.meshes[0]),
          "chunk recording dropped when the piece size changes, the flakes' kept")
    s.piece_size = s.piece_size / 1.2
    s.leave_behind, s.exit_style, s.particles = False, "SHRINK", "NONE"
    centre.location = (0.0, 0.0, 0.0)
    if old_action is None:
        arm.animation_data_clear()
    else:
        arm.animation_data.action = old_action

    # --- leave behind while the whole model moves (object animation, not bones): the flakes stay where they
    # broke off in the world; moving the model afterwards (the same offset on every frame) takes them along
    s.path, s.exit_style = "SURFACE", "FRAGMENTS"
    start_x = base_root.location.x
    base_root.keyframe_insert("location", index=0, frame=1)
    base_root.location.x = start_x + 0.5 * height
    base_root.keyframe_insert("location", index=0, frame=100)
    world = {}
    for keep in (False, True):
        s.leave_behind = keep
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with the model sliding, leave behind = %s" % keep)
        if not keep:  # from the hands and feet: on some models the old outfit is done by frame 60
            busiest = busiest_frame(base.meshes[0], (40, 50, 60, 70, 80))
        scene.frame_set(busiest)
        world[keep] = world_flakes(base.meshes[0])
    (riding, flying), (left, flying_left) = world[False], world[True]
    same = riding.shape == left.shape and bool((flying == flying_left).all()) and bool(flying.any())
    lag = (riding[flying] - left[flying])[:, 0] if same else np.zeros(1)
    per_frame = 0.5 * height / 99.0
    check(same and np.percentile(lag, 90) > per_frame and lag.min() > -0.01 * height,
          "flakes left behind in the world while the model slides: 10%% trail by over %.2f (it slides %.2f per "
          "frame), none ahead (%.3f), frame %d" % (np.percentile(lag, 90), per_frame, lag.min(), busiest))
    space = launch.space(base.meshes[0])
    check(space is not None and bool(fcurves(space, "location")), "the model's motion is kept on its motion empty")
    check((target_root.matrix_world.translation - base_root.matrix_world.translation).length < 1e-4,
          "the new outfit moves along with the old model")
    for fc in fcurves(base_root, "location"):
        for key in fc.keyframe_points:
            key.co[1] += 3.0
            key.handle_left[1] += 3.0
            key.handle_right[1] += 3.0
        fc.update()
    scene.frame_set(busiest + 1)
    scene.frame_set(busiest)
    moved = world_flakes(base.meshes[0])[0]
    off = np.full(1, np.inf)
    if same and moved.shape == left.shape:
        off = np.abs(moved[flying] - left[flying] - np.array((3.0, 0.0, 0.0)))
    check(float(off.max()) < 1e-3 * height, "moving the model afterwards carries the flakes along (off by %.5f)"
          % float(off.max()))
    # The new outfit too: its pieces fly in from fixed points in the world (homing in on the sliding body) and the
    # finale stars stay where they burst out; without leave behind both ride along with the body.
    s.exit_style, s.entrance, s.finale, s.finale_style = "SHRINK", "ASSEMBLE", True, "PULSE"
    pieces, stars = {}, {}
    for keep in (False, True):
        s.leave_behind = keep
        check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build fly-in + finale with the model sliding, "
              "leave behind = %s" % keep)
        if not keep:
            counts = []
            for f in (30, 45, 60, 75):
                scene.frame_set(f)
                counts.append(int((world_vertices(target.meshes[0])[1] >= 0.89).sum()))
            fly_frame = (30, 45, 60, 75)[int(np.argmax(counts))]
            wave = float(s.mask[effect.P_WAVE])
            finale_frame = None
            for f in range(1, 101):
                scene.frame_set(f)
                if finale_frame is None and (s.mask.scale[0] - wave) / (s.finale_length * wave) >= 0.4:
                    finale_frame = f
        scene.frame_set(fly_frame)
        pieces[keep] = world_vertices(target.meshes[0])
        scene.frame_set(finale_frame or 100)
        stars[keep] = instance_positions(target.meshes[0])
    check(launch.has_launch(target.meshes[0]) and launch.has_launch(target.meshes[0], chunks=True),
          "the new outfit's star births and take-offs recorded")
    (riding, edge), (left, _edge) = pieces[False], pieces[True]
    moved, lag = np.zeros(1, dtype=bool), np.zeros(1)
    if riding.shape == left.shape:
        moved = np.linalg.norm(riding - left, axis=1) > 1e-4 * height
        lag = (riding - left)[moved, 0] if moved.any() else np.zeros(1)
    # A piece trails by the slide since it took off, less and less as it homes in (by the square of the flight left),
    # so the lag is smaller than the flakes'.
    check(moved.any() and bool((edge[moved] >= 0.89).all()) and np.percentile(lag, 90) > 0.3 * per_frame
          and lag.min() > -0.01 * height, "pieces fly in from fixed points: only those in the air differ (%d vertices), "
          "10%% trail by over %.2f (a third of a frame's slide: %.2f), none ahead (%.3f), frame %d"
          % (int(moved.sum()), np.percentile(lag, 90), 0.3 * per_frame, lag.min(), fly_frame))
    lag = (stars[False] - stars[True])[:, 0] if stars[False].shape == stars[True].shape else np.zeros(1)
    check(len(stars[True]) > 0 and np.percentile(lag, 90) > per_frame and lag.min() > -0.01 * height,
          "finale stars stay where they burst out: %d stars, 10%% trail by over %.2f, none ahead (%.3f), frame %s"
          % (len(stars[True]), np.percentile(lag, 90), lag.min(), finale_frame))
    # A turning model: in the air (no spin) a piece keeps the orientation it took off with in the world; riding along
    # with the body it turns with the model, by as much as the model turned since the piece took off.
    saved_spin, s.frag_spin = s.frag_spin, 0.0
    base_root.animation_data_clear()
    base_root.location.x = start_x
    turn_z = base_root.rotation_euler.z
    base_root.keyframe_insert("rotation_euler", index=2, frame=1)
    base_root.rotation_euler.z = turn_z + math.radians(90.0)
    base_root.keyframe_insert("rotation_euler", index=2, frame=100)
    poses = {}
    for keep in (False, True):
        s.leave_behind = keep
        scene.frame_set(1)  # (the body path is voxelised in the world: build both with the model turned alike)
        bpy.ops.mmd_disperse.build()
        scene.frame_set(fly_frame)
        poses[keep] = world_vertices(target.meshes[0])
    islands = evaluated_islands(target.meshes[0])
    (ride, edge), (kept, _edge) = poses[False], poses[True]
    angles = []
    if ride.shape == kept.shape and len(islands) == len(ride):
        for piece in np.unique(islands[edge >= 0.89]):
            sel = islands == piece
            if sel.sum() < 3:
                continue
            a = ride[sel][:, :2] - ride[sel][:, :2].mean(axis=0)
            k = kept[sel][:, :2] - kept[sel][:, :2].mean(axis=0)
            angles.append(math.degrees(math.atan2(float((k[:, 0] * a[:, 1] - k[:, 1] * a[:, 0]).sum()),
                                                  float((k * a).sum()))))
    angles = np.array(angles) if angles else np.zeros(1)
    check(len(angles) > 3 and np.percentile(angles, 90) > 1.0 and angles.max() > 3.0 and angles.min() > -1.0,
          "in the air the pieces keep their orientation in the world while the model turns: %d pieces, turned by "
          "%.1f..%.1f degrees against riding along (90%%: %.1f)" % (len(angles), angles.min(), angles.max(),
                                                                  np.percentile(angles, 90)))
    s.frag_spin = saved_spin
    base_root.animation_data_clear()
    base_root.rotation_euler.z = turn_z
    s.leave_behind = True
    s.fly_range = s.fly_range * 1.2
    check(not launch.has_launch(target.meshes[0], chunks=True) and launch.has_launch(target.meshes[0]),
          "take-offs dropped when the fly range changes, star births kept")
    s.fly_range = s.fly_range / 1.2
    s.finale_style = "SWEEP"
    check(not launch.has_launch(target.meshes[0]) and launch.space(target.meshes[0]) is None,
          "star births dropped when the finale's timing changes (and the motion empty with them)")
    s.finale_style, s.entrance, s.finale = "PULSE", "GROW", False
    s.leave_behind, s.path, s.exit_style = False, "SPHERE", "SHRINK"
    base_root.animation_data_clear()
    base_root.location.x = start_x
    bpy.context.view_layer.update()
    # The sphere's centre (rest space) moves with the model too: moving the model changes nothing.
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build a sphere on the model")
    check(any(c.type == "CHILD_OF" and c.target == base_root for c in s.mask.constraints), "mask moves with the model")
    scene.frame_set(50)
    here = (evaluated_counts(target.meshes[0]), evaluated_counts(base.meshes[0]))
    base_root.location.x += 5.0
    bpy.context.view_layer.update()
    scene.frame_set(51)
    scene.frame_set(50)
    there = (evaluated_counts(target.meshes[0]), evaluated_counts(base.meshes[0]))
    base_root.location.x -= 5.0
    bpy.context.view_layer.update()
    check(here == there, "moving the model keeps the sphere on the body (%s vs %s)" % (here, there))

    # --- presets; the magical girl adds light ribbons, sparkles and the glowing silhouette
    preset_camera = None
    if scene.camera is None:  # (the fronts on the picture and the finishing poses need one)
        preset_camera = bpy.data.objects.new("MMDD Test Camera", bpy.data.cameras.new("MMDD Test Camera"))
        scene.collection.objects.link(preset_camera)
        preset_camera.location = (float(centre_xy[0]), float(centre_xy[1]) - 2.5 * height, 0.55 * height)
        preset_camera.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        scene.camera = preset_camera
    lock_before_presets_ = s.lock_patterns  # (1.31: the symbiote's presets unlock her face; put back after them)
    for key, _label, _desc in presets.ITEMS:
        s.frame_start, s.frame_end = 1, 100  # (a move of the dance or the hands' pace moves them)
        check(bpy.ops.mmd_disperse.apply_preset(preset=key) == {"FINISHED"}, "preset " + key)
        if key == "VENOM_BECOME":  # (1.36)
            check(not s.use_lock and s.become_fit and s.become_roar and abs(s.become_rise - 1.3) < 1e-6
                  and not s.venom_eyes and not s.mask.get(effect.P_OWN) and s.venom_evil_eyes and s.become_swell
                  and s.become_swell_width > 0.0,
                  "becoming it preset: nothing of hers kept, fit, rise, roar and swell on (the test models share a "
                  "skeleton: the new one follows)")
            s.use_lock = True
        if key in ("MINI_ARMOR", "FRUIT_ARMOR", "SAINT_CLOTH", "GARO", "BABYLON", "SYMPHOGEAR"):  # (1.39)
            from mmd_disperse import pack as pack_presets_
            check(s.path == "PARTS" and s.entrance == "ASSEMBLE" and s.fly_from in ("PACK", "RING")
                  and len(pack_presets_.objects(s.mask)) == 1, "%s preset: part by part out of a pack" % key)
        if key == "AWAKENING":
            check(s.plates and s.plate_awaken and s.seam_glow > 0.0, "awakening preset: plates, awake, seam light")
        if key in ("SPLAT_STORM", "SPLAT_RAIN", "BLOCK_BUILD"):  # (1.41)
            from mmd_disperse import colors as colors_presets_
            check(all(ob_.data.attributes.get(colors_presets_.ATTR_RGB) is not None for ob_ in base.meshes),
                  "%s preset: the old outfit's face colours" % key)
        if key == "LIQUID_GLASS":
            from mmd_disperse import glass as glass_presets_
            check(len(glass_presets_.objects(s.mask)) == 1, "liquid glass preset: the drops")
        if key in ("DEMON_HORNS", "GHOUL", "CHAINSAW", "ATOMIC", "HUNDRED_EYES"):  # (1.40)
            from mmd_disperse import growth as growth_presets_
            check(len(growth_presets_.objects(s.mask)) == 1, "%s preset: something grows out of her" % key)
        if key == "VENOM":
            check(s.venom_enable and s.layer_style == "GOO" and s.old_surface == "VEINS"
                  and venom.skeleton(base.meshes[0]) is not None, "symbiote preset: tendrils traced, veins, goo")
        if key in ("CLAMP", "GHOSTS"):
            check(s.entrance == key and len(white_flash(scene)[1]) == 1, "%s preset: entrance and white flash" % key)
        if key in ("ICE", "BURN"):
            mats = set(effect._glow_materials(base.meshes[0], s))
            check(mats and all(m.get(materials.P_SURFACE) == s.old_surface for m in mats)
                  and s.particles in ("SHARD", "EMBER"), "%s preset: %s ahead of the edge, %s"
                  % (key, s.old_surface.lower(), s.particles.lower()))
        if key == "NANO_FINALE":
            check(s.layer_enable and s.inner_glow and s.finale_style == "SWEEP" and white_flash(scene)[0] is not None
                  and len(white_flash(scene)[1]) == 1, "nanotech finale: undersuit, light sweep and the white flash")
        if key == "ICE":
            ee = scene.eevee
            check(s.exit_timing == "AT_ONCE" and s.ice_clarity > 0.0
                  and (getattr(ee, "use_raytracing", False) or getattr(ee, "use_ssr_refraction", False)),
                  "freeze and shatter: clear ice, all at once, EEVEE refraction on")
        if key == "LIQUID_METAL":
            goo_bsdf = bpy.data.materials[materials.GOO_MATERIAL].node_tree.nodes.get("MMDD Goo BSDF")
            check(s.venom_enable and venom.skeleton(base.meshes[0]) is not None and s.venom_metallic == 1.0
                  and goo_bsdf.inputs["Metallic"].default_value == 1.0, "liquid metal preset: metal tendrils and goo")
        if key == "MYSTIQUE":
            mod = our_modifiers(target.meshes[0])[0]
            check(s.entrance == "SCALES" and mod[input_identifiers(mod.node_group)["Scales"]],
                  "Mystique preset: flipping scales")
        if key == "BEAT_DROP":
            check(s.beat_sync and s.finale and s.glitch_enable and len(white_flash(scene)[1]) == 1,
                  "beat drop preset: on the beat, glitch, finale and the white flash")
        if key in ("MAGIC_CIRCLE", "SPARK_PORTAL", "TV_BARRIER", "SPARKLE_SPIRAL"):
            check(s.ring_enable and len(rings.ring_objects(s.mask)) == 1, "%s preset: a %s at the front"
                  % (key, s.ring_style.lower()))
        if key in ("EVOLUTION", "SMOKE_PUFF", "SHADOW_RISE"):
            check(s.easing == "LINEAR" and s.entrance in effect.AT_ONCE, "%s preset: %s on a linear timeline"
                  % (key, s.entrance.lower()))
        if key == "SKETCH":
            check(s.paint_style == "LINEART" and s.path == "UP", "sketch preset: line art from the feet up")
        if key == "INK_WASH":
            check(s.paint_style == "INK" and s.old_surface == "INK" and s.particles == "INK",
                  "ink wash preset: ink over the old outfit, ink drops, the new one in ink")
        if key == "BROOCH":
            check(s.exit_style == "SUCK" and s.finale, "brooch preset: sucked into the brooch")
        if key == "MARK50":
            check(s.reactor and s.plates and s.layer_enable and len(white_flash(scene)[1]) == 1,
                  "Mark 50 preset: reactor, plates, undersuit and the white flash")
        if key == "LIGHTNING":
            check(s.arc_enable and s.arc_strike and len(white_flash(scene)[1]) == 1,
                  "lightning preset: arcs, the strike and the white flash")
        if key == "MATRIX":
            check(s.old_surface == "CODE" and s.paint_style == "CODE" and s.particles == "GLYPH",
                  "digital rain preset: code over both outfits, falling glyphs")
        if key in ("PETRIFY", "MIDAS", "COCOON"):
            check(s.old_surface == {"PETRIFY": "STONE", "MIDAS": "GOLD", "COCOON": "SILK"}[key]
                  and s.exit_timing == "AT_ONCE" and effect._held(s), "%s preset: %s, all at once"
                  % (key, s.old_surface.lower()))
        if key == "COCOON":
            check(len(ribbons.ribbon_objects(s.mask, ribbons.SILK)) >= 10 and s.particles == "BUTTERFLY",
                  "cocoon preset: silk threads, butterflies")
        if key == "TRANSPORTER":
            check(s.entrance == "BEAM" and s.easing == "LINEAR", "transporter preset: the beam on a linear timeline")
        if key in ("CLAP", "TURN", "HAND_SWIPE"):
            started = {"CLAP": s.trigger == "CLAP" and s.path == "SURFACE",
                       "TURN": s.trigger == "TURN" and s.entrance == "SWAP", "HAND_SWIPE": s.path == "HAND"}
            check(started[key], "%s preset: set off by the dance" % key)
        if key in ("BLUE_FLAME", "PHOENIX", "SUPER_AURA"):
            check(s.flame_enable and s.flame_mode == ("EDGE" if key == "PHOENIX" else "AURA")
                  and bpy.data.materials.get(materials.FLAME_MATERIAL) is not None,
                  "%s preset: toon flames (%s)" % (key, s.flame_mode.lower()))
        if key in ("CLAP", "BLUE_FLAME", "SUPER_AURA", "HUSK", "IMPACT"):
            tree = compositor._existing_tree(scene)
            check(s.impact_enable and tree is not None and tree.nodes.get(compositor.IMPACT_GREY) is not None
                  and tree.nodes.get(compositor.IMPACT_INVERT) is not None, "%s preset: impact frames" % key)
        if key == "LOTUS":
            check(s.entrance == "LOTUS" and s.easing == "LINEAR", "lotus preset: the lotus on a linear timeline")
        if key in ("HUSK", "SOUL_DEPART"):
            check(s.exit_style == "HUSK" and s.husk_away == ("CRUMBLE" if key == "HUSK" else "FLOAT")
                  and effect._recording(s, "BASE"), "%s preset: the old self left behind as a husk" % key)
        if key == "DANNY":
            check(s.path == "MIDDLE" and s.ring_enable and s.ring_style == "HALO"
                  and len(rings.ring_objects(s.mask)) == 1, "two rings preset: rings of light from the waist")
        if key == "IDOL":
            check(s.path == "GARMENTS" and s.garment_order == "DOWN", "idol preset: garment by garment from the top")
        if key == "SOUL_RINGS":
            check(s.soul_enable and s.soul_count == 7, "soul rings preset: seven soul rings")
        if key in ("DOMAIN", "CRIMSON", "FLOWER_FIELD", "SKY_MIRROR", "CONCERT"):
            check(s.domain_enable and len(domain.world_objects(s.mask)) == 1, "%s preset: the %s world opens"
                  % (key, s.domain_style.lower()))
        if key in ("BULLET_TIME", "VELOCITY"):
            check(s.time_warp == ("FREEZE" if key == "BULLET_TIME" else "SLOW") and s.shot_enable,
                  "%s preset: time %s, a camera move" % (key, s.time_warp.lower()))
        if key in ("CONCERT", "SLEEVES", "NEZHA"):
            check(s.trail_enable and len(trails.objects(s.mask, "TRAIL")) == 1, "%s preset: dance ribbons (%s)"
                  % (key, s.trail_style.lower()))
        if key in ("SQUISH", "PAPER_FLIP", "CARD_FLIP"):
            check(s.toon_style != "NONE" and s.entrance in effect.AT_ONCE and len(toon.anchors(s.mask)) == 1,
                  "%s preset: cartoon physics (%s)" % (key, s.toon_style.lower()))
        if key in ("SPLIT", "FIGURINE"):
            check(s.exit_style == "HUSK" and (s.husk_motion == "DANCE" if key == "SPLIT" else s.husk_away == "FIGURINE"),
                  "%s preset: the old self left beside the dancer" % key)
        if key in ("SILHOUETTE", "SONG_PAINTING"):
            tree = compositor._existing_tree(scene)
            check(tree is not None and tree.nodes.get(compositor.LOOK) is not None, "%s preset: the picture's look"
                  % key)
        if key == "STARRY_VEIL":
            check(all(m.get(materials.P_HOLO) == "STARS" for m in effect._glow_materials(target.meshes[0], s)),
                  "starry veil preset: the veil of stars on the new outfit")
        if key == "PAPER_CUT":
            check(s.old_surface == "PAPERCUT" and bpy.data.objects.get(particles.PAPER_BIRD) is not None,
                  "paper cut preset: the paper cut, paper birds")
        if key == "WATER_BREATHING":
            check(s.ring_style == "WATER" and len(rings.ring_objects(s.mask)) == 1,
                  "water breathing preset: the band of toon water")
    s.lock_patterns = lock_before_presets_
    s.beat_sync = False  # (the beat drop preset turned it on; the finale checks below are not on the beat)
    s.finish_style = "NONE"  # (a layer the presets keep: its hold would stop the mask for a while)
    s.frame_start, s.frame_end = 1, 100
    check(bpy.ops.mmd_disperse.apply_preset(preset="MAGICAL") == {"FINISHED"}, "magical girl preset again (the 1.11 "
          "presets came after it)")
    check(s.path == "SURFACE" and s.seeds == "LIMBS" and s.ribbon_enable and s.particles == "STAR",
          "magical girl preset applied (and rebuilt)")
    strands = ribbons.ribbon_objects(s.mask)
    check(len(strands) == 8, "a ribbon around each arm and leg segment (%d)" % len(strands))
    check(bpy.data.objects.get(particles.STAR) is not None, "sparkle shape created")
    check(any(m.get(materials.P_GLOW) for m in base_mats), "old outfit glows for the silhouette")
    scene.frame_set(30)
    deps = bpy.context.evaluated_depsgraph_get()
    drawn = 0
    for ob in strands:
        me = ob.evaluated_get(deps).to_mesh()
        drawn += bool(me is not None and len(me.polygons))
        ob.evaluated_get(deps).to_mesh_clear()
    check(drawn > 0, "ribbons drawn at frame 30 (%d of %d)" % (drawn, len(strands)))
    scene.frame_set(100)
    check(evaluated_faces_and_edge(base.meshes[0])[0] == locked_faces(base.meshes[0]),
          "magical girl: only the shared parts of the old outfit left")

    # --- finale: once the new outfit is complete all of it flashes and stars burst out, then it settles
    check(s.finale, "magical girl preset has the finale")
    wave = float(s.mask[effect.P_WAVE])
    before_flash = flash_frame = None
    for f in range(1, 101):
        scene.frame_set(f)
        progress = (s.mask.scale[0] - wave) / (s.finale_length * wave)
        if progress < -0.05:
            before_flash = f
        elif 0.1 <= progress <= 0.4:
            flash_frame = f
            break
    check(flash_frame is not None and before_flash is not None,
          "finale inside the frame range (frame %s)" % flash_frame)
    if flash_frame is not None and before_flash is not None:
        scene.frame_set(before_flash)
        glow = evaluated_values(target.meshes[0], ATTR_EDGE)
        check(float(np.median(glow)) == 0.0 and instance_count(target.meshes[0]) == 0,
              "no flash and no stars before the outfit is complete (frame %d)" % before_flash)
        scene.frame_set(flash_frame)
        glow = evaluated_values(target.meshes[0], ATTR_EDGE)
        stars = instance_count(target.meshes[0])
        check(float(np.median(glow)) > 0.5, "the whole new outfit flashes at frame %d (median %.2f)"
              % (flash_frame, float(np.median(glow))))
        check(stars > 50, "stars burst out with the flash (%d)" % stars)
    scene.frame_set(100)
    glow = evaluated_values(target.meshes[0], ATTR_EDGE)
    check(float(glow.max()) == 0.0 and instance_count(target.meshes[0]) == 0, "flash and stars over at the end")

    # --- light sweep: instead, a band of light runs out along the wave's path (from the hands and feet here)
    # and stars burst where it passes
    s.finale_style = "SWEEP"
    check(not draw_panels(bpy.context), "panels draw with the light sweep")
    moments = {}
    for f in range(1, 101):
        scene.frame_set(f)
        progress = (s.mask.scale[0] - wave) / (s.finale_length * wave)
        for key_, at in (("early", 0.15), ("late", 0.45)):
            if key_ not in moments and progress >= at:
                moments[key_] = f
    bands = []
    for key_ in ("early", "late"):
        if key_ in moments:
            scene.frame_set(moments[key_])
            lit = evaluated_values(target.meshes[0], ATTR_EDGE) > 0.5
            path = evaluated_values(target.meshes[0], ATTR_ARRIVAL)
            bands.append((round(float(lit.mean()), 3), round(float(np.median(path[lit])), 2) if lit.any() else 0.0,
                          instance_count(target.meshes[0])))
    check(len(bands) == 2 and all(0.0 < b_[0] < 0.5 for b_ in bands) and bands[1][1] > 1.3 * bands[0][1],
          "light sweep: a band moving out along the path (lit share, median path, stars at frames %s: %s)"
          % (sorted(moments.values()), bands))
    check(len(bands) == 2 and bands[1][2] > 0, "stars burst where the light passes")
    scene.frame_set(100)
    check(float(evaluated_values(target.meshes[0], ATTR_EDGE).max()) == 0.0 and instance_count(target.meshes[0]) == 0,
          "light sweep and its stars over at the end")
    s.finale_style = "PULSE"

    # --- white flash: the compositor blends the picture to white as the finale starts, driven by the mask
    check(bpy.ops.mmd_disperse.add_white_flash() == {"FINISHED"}, "white flash added")
    check(bpy.ops.mmd_disperse.add_white_flash() == {"FINISHED"}, "white flash idempotent")
    flash_node, flash_drivers = white_flash(scene)
    check(flash_node is not None and len(flash_drivers) == 1 and flash_drivers[0].driver.is_valid
          and flash_drivers[0].driver.is_simple_expression, "one white flash node driven by the mask (simple expression)")
    # Driven values against the expression evaluated here on the mask radius: a flash where the finale starts.
    seen = []
    if flash_frame is not None and before_flash is not None and flash_drivers:
        functions = {"clamp": lambda v, lo, hi: min(max(v, lo), hi), "pow": pow}
        for f in list(range(before_flash, flash_frame + 2)) + [100]:
            scene.frame_set(f)
            radius_now = sum(s.mask.matrix_world.to_scale()) / 3.0
            want = eval(flash_drivers[0].driver.expression, dict(functions, r=radius_now))
            seen.append((round(white_flash_value(scene), 3), round(want, 3)))
    check(len(seen) > 2 and all(abs(a - b) < 2e-3 for a, b in seen) and seen[0][0] == 0.0 and seen[-1][0] == 0.0
          and max(a for a, _b in seen) > 0.2, "white flash only around the start of the finale (driven, expected: %s)"
          % seen)

    # --- the tail follows the panel: without the sparkles the mask stops sooner (the flakes and finale fit)
    reach = float(s.mask[effect.P_REACH])
    s.particles = "NONE"
    radius = wave * (1.0 + max(s.frag_life, s.finale_length))
    scene.frame_set(100)
    last_key = effect._scale_curves(s.mask)[0].keyframe_points[-1].co if effect._scale_curves(s.mask) else None
    check(abs(float(s.mask[effect.P_REACH]) - radius) < 1e-4 * radius and abs(s.mask.scale[0] - radius) < 1e-3 * radius,
          "mask keys retimed live (%.3f -> %.3f; want %.3f, reach %.3f, frames %d..%d, last key %s, speed %s)"
          % (reach, s.mask.scale[0], radius, float(s.mask[effect.P_REACH]), s.frame_start, s.frame_end,
             tuple(round(v, 3) for v in last_key) if last_key is not None else None, s.mask.get(effect.P_SPEED)))
    s.particles = "STAR"
    check(abs(float(s.mask[effect.P_REACH]) - reach) < 1e-4 * reach, "and stretched again with the sparkles")
    s.ribbon_enable = False
    check(not ribbons.ribbon_objects(s.mask), "ribbons removed when switched off")
    s.ribbon_enable = True
    check(len(ribbons.ribbon_objects(s.mask)) == 8, "ribbons back when switched on")
    check(not draw_panels(bpy.context), "panels draw with the magical girl preset")
    bpy.ops.mmd_disperse.apply_preset(preset="NANOTECH")
    check(not ribbons.ribbon_objects(s.mask) and s.path == "SPHERE", "back to the nanotech suit")
    flash_drivers = white_flash(scene)[1]
    check(len(flash_drivers) == 1 and flash_drivers[0].driver.is_valid
          and flash_drivers[0].driver.variables[0].targets[0].id == s.mask, "white flash follows the rebuilt mask")

    # --- remove restores everything (attributes, materials, particle shapes, motion empties)
    check(bpy.ops.mmd_disperse.remove() == {"FINISHED"}, "remove after the new paths")
    after = snapshot([base, target])
    check(all(before[k] == after[k] for k in before), "models restored after flakes, sweeps and petals")
    check(not any(bpy.data.objects.get(n) for n in particles.NAMES.values()), "particle shapes removed")
    check(not any(o.name.startswith(ribbons.NAME) for o in bpy.data.objects), "ribbons removed")
    if preset_camera is not None:
        scene.camera = None
        bpy.data.objects.remove(preset_camera)
    check(not any(o.name.startswith(launch.SPACE) for o in bpy.data.objects), "motion empties removed")
    check(not any(o.name.startswith(venom.SKELETON) for o in bpy.data.objects)
          and bpy.data.materials.get(materials.GOO_MATERIAL) is None, "symbiote skeletons and goo removed")
    flash_node, flash_drivers = white_flash(scene)
    check(flash_node is not None and not flash_drivers and white_flash_value(scene) == 0.0,
          "white flash node kept but switched off")

    # --- a scaled model transforms the same way: sizes are converted to object space
    s.exit_style, s.particles = "FRAGMENTS", "PETAL"

    def picture(path):
        s.path = path
        bpy.ops.mmd_disperse.build()
        seen = []
        for f in (35, 65):
            scene.frame_set(f)
            seen.append((evaluated_faces_and_edge(target.meshes[0])[0], evaluated_faces_and_edge(base.meshes[0])[0],
                         instance_count(base.meshes[0])))
        bpy.ops.mmd_disperse.remove()
        return seen

    def close(a, b):
        return all(abs(x - y) <= 0.01 * max(x, y) + 2 for x, y in zip(a, b))

    for path in ("SPHERE", "SURFACE"):
        plain = picture(path)
        base_root.scale = [v * 0.5 for v in base_root.scale]
        bpy.context.view_layer.update()
        scaled = picture(path)
        base_root.scale = [v * 2.0 for v in base_root.scale]
        bpy.context.view_layer.update()
        check(all(close(a, b) for a, b in zip(plain, scaled)),
              "half-size model, %s: same faces and petals (%s vs %s)" % (path, plain, scaled))
    s.path, s.exit_style, s.particles = "SPHERE", "SHRINK", "NONE"

    # --- old outfit only: the whole model disintegrates
    s.target, s.use_lock, s.particles = None, False, "NONE"
    check(bpy.ops.mmd_disperse.build() == {"FINISHED"}, "build with only the old outfit")
    scene.frame_set(100)
    check(evaluated_faces_and_edge(base.meshes[0])[0] == 0, "old outfit gone completely")
    bpy.ops.mmd_disperse.remove()

    mmd_disperse.unregister()
    check(not hasattr(bpy.types.Scene, "mmd_disperse"), "unregistered cleanly")


try:
    run()
except Exception:
    traceback.print_exc()
    FAILURES.append("exception")
print("RESULT", "OK" if not FAILURES else "FAILED: %s" % FAILURES)
