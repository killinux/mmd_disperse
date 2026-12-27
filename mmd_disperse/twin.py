"""The twin beside her (分身同框, 1.51): her mirror image stands beside her and dances along, in the outfit she is not
wearing.

* SHADOW (黑白双版同框; 名探偵プリキュア's キュアアルカナ・シャドウ turning into キュアアルカナ): a little before the change her
  mirror image steps out of her in the new outfit, and her old outfit goes dark, a shadow of itself (the tint, on her
  clothes only: not her skin, hair and face). The two dance side by side. The front then sets off at the mirror
  between them and runs both ways (a sweep across her: build() starts it at the mirror), so they swap outfits at the
  same time, from the middle out. When all of her has changed the shadow twin steps back into her and is gone.
* FIRE (火焰分身; Higgsfield's Burning man): a twin in the new outfit, wrapped in flames, flares up beside her. As
  the front runs over her the twin goes where she changes, embers rising off it, and is gone as she is done. With
  Start On: Twin's Touch the front sets off from her hand as it meets the twin's.

Our objects, per effect: the plane (an empty: the mirror between the two, its X axis pointing to the twin; it follows
the model's root like the mask, and slides out from her middle and back for the shadow twin), a hidden twin of every
mesh of both outfits (the same mesh data posed by its armature only) and a copy of each (cover_nodes' Twin Copy group
on an object standing where the mesh does: the twin mirrored in the plane, showing what she does not, measured by the
main Field group with the inputs of her own modifier, so that the two edges are the same one)."""

import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import materials
from . import model as mdl

STYLES = ("NONE", "SHADOW", "FIRE")
SIDEWAYS = ("LEFT_RIGHT", "RIGHT_LEFT")  # the sweeps across her (arrival.SWEEPS): one of them starts at the mirror
P_TWIN = "mmd_disperse_twin"  # on our objects: the mask of their effect ...
P_KIND = "mmd_disperse_twin_kind"  # ... PLANE, TWIN or COPY
P_SOURCE = "mmd_disperse_twin_source"  # ... on a twin / copy: the mesh it is of
P_OUTFIT = "mmd_disperse_twin_outfit"  # ... OLD or NEW
P_PLANE = "mmd_disperse_twin_plane"  # on the mask: the mirror the effect was built with, in the root's own space (a
# point of it, its normal toward the twin, her middle: 9 numbers)
NAME = "MMD Disperse Twin"
FOLLOW = "MMD Disperse Follow"
STEP_OUT = 0.5  # seconds the shadow twin takes to step out of her ...
HOLD = 0.3  # ... it stays this long after all of her has changed ...
STEP_BACK = 0.4  # ... and takes this long to step back into her
FLARE = 0.4  # seconds the fire twin takes to flare up (it shows from its feet up meanwhile)
EMBER_SIZE = 0.012  # an ember (model heights) ...
EMBER_BAND = 0.12  # ... they come off the last this much of the front's way over the twin ...
EMBER_RISE = 0.3  # ... and rise this far as they go out


def objects(mask, kind=None):
    return [ob for ob in bpy.data.objects if ob.get(P_TWIN) == mask and (kind is None or ob.get(P_KIND) == kind)]


def remove(mask):
    """Our plane, twins and copies (the shadow's tint goes with the tint: tint.py, effect._cleanup_mesh)."""
    for ob in objects(mask):
        data = ob.data
        bpy.data.objects.remove(ob)
        if isinstance(data, bpy.types.Mesh) and data.users == 0:
            bpy.data.meshes.remove(data)
    if not any(ob.get(P_TWIN) is not None for ob in bpy.data.objects):
        from . import cover_nodes

        cover_nodes.remove_twin_assets()


def wanted(settings):
    return getattr(settings, "twin_style", "NONE") != "NONE"


def shades(settings):
    """True when the twin has the old outfit's tint (the shadow), not the Recolour panel."""
    return getattr(settings, "twin_style", "NONE") == "SHADOW"


def frame_of(root, meshes):
    """The model's own axes (its rotation in the world)."""
    return (root or meshes[0]).matrix_world.to_3x3().normalized()


def way(settings, frame):
    """The level unit direction from her to her twin (world): along the model's own X axis (`frame` its rotation), to
    the side of the picture the panel asks for as the scene camera sees it."""
    across = frame @ Vector((1.0, 0.0, 0.0))
    across.z = 0.0
    across = across.normalized() if across.length > 1e-6 else Vector((1.0, 0.0, 0.0))
    camera = settings.id_data.camera
    right = Vector((1.0, 0.0, 0.0))
    if camera is not None:
        col = camera.matrix_world.to_3x3().col[0]
        right = Vector((col.x, col.y, 0.0))
        right = right.normalized() if right.length > 1e-6 else Vector((1.0, 0.0, 0.0))
    if getattr(settings, "twin_side", "RIGHT") != "RIGHT":
        right = -right
    return across if across.dot(right) >= 0.0 else -across


def sweep(settings, frame):
    """The sweep across her whose front sets off on the twin's side (arrival.SWEEPS: RIGHT_LEFT runs toward the
    model's -X, so it starts at +X)."""
    return "RIGHT_LEFT" if way(settings, frame).dot(frame @ Vector((1.0, 0.0, 0.0))) > 0.0 else "LEFT_RIGHT"


def plane(settings, meshes, frame):
    """(a point of the mirror between her and her twin, its unit normal toward the twin, her middle), world, on the
    rest pose: the mirror stands half the Twin Distance from her middle, so the twin's middle is that distance away."""
    lo, hi = mdl.rest_bounds(meshes)
    middle = (lo + hi) / 2.0
    normal = way(settings, frame)
    return middle + normal * (0.5 * max(settings.twin_distance, 0.0)), normal, middle


def gap(settings, meshes, frame, path):
    """How far beyond her the mirror stands (world), when the twin is wanted and `path` is the sweep that sets off on
    its side: the front starts that far out, at the mirror. 0 otherwise (or when the mirror cuts through her)."""
    if not wanted(settings) or path not in SIDEWAYS or path != sweep(settings, frame):
        return 0.0
    point, normal, _middle = plane(settings, meshes, frame)
    n = np.asarray(normal, dtype=np.float64)
    far = max(float((mdl.rest_points_world(ob) @ n).max()) for ob in meshes)
    return max(float(point.dot(normal)) - far, 0.0)


def _to_root(root):
    """World to the root's own space (its location and rotation; not its scale: as the mask follows it)."""
    if root is None:
        return Matrix.Identity(4)
    loc, rot, _scale = root.matrix_world.decompose()
    return Matrix.LocRotScale(loc, rot, None).inverted()


def record(mask, settings, meshes, root, frame, touch=None):
    """Keep the mirror the effect is built with on the mask (the front was started at it), in the root's own space.
    With `touch` (world: her fingertips as she holds a hand out to her twin, Start On: Twin's Touch) the mirror
    stands there, so the twin's hand meets hers."""
    if not wanted(settings):
        if P_PLANE in mask:
            del mask[P_PLANE]
        return
    point, normal, middle = plane(settings, meshes, frame)
    if touch is not None:
        point = point + normal * (Vector(touch) - point).dot(normal)
    into = _to_root(root)
    mask[P_PLANE] = list(into @ point) + list(into.to_3x3() @ normal) + list(into @ middle)


def _plane_local(settings, mask, meshes, root):
    """(point, normal, her middle) of the mirror in the root's own space: as the effect was built, else as the panel
    says now."""
    kept = mask.get(P_PLANE)
    if kept is not None and len(kept) == 9:
        values = [float(v) for v in kept]
        return Vector(values[0:3]), Vector(values[3:6]).normalized(), Vector(values[6:9])
    point, normal, middle = plane(settings, meshes, frame_of(root, meshes))
    into = _to_root(root)
    return into @ point, (into.to_3x3() @ normal).normalized(), into @ middle


def _scale(ob):
    s = ob.matrix_world.to_scale()
    return max((abs(s.x) + abs(s.y) + abs(s.z)) / 3.0, 1e-9)


def _place(ob, source):
    """`ob` where `source` stands, moving as it does (the same parent, the same transform)."""
    ob.parent = source.parent
    ob.parent_type = source.parent_type
    ob.parent_bone = source.parent_bone
    ob.matrix_parent_inverse = source.matrix_parent_inverse.copy()
    ob.matrix_basis = source.matrix_basis.copy()


def _twin(source, mask, collection, outfit):
    """The hidden twin of a mesh: its mesh data, posed by its armature only, with its rest position (the front is
    measured on it)."""
    ob = next((o for o in objects(mask, "TWIN") if o.get(P_SOURCE) == source.name), None)
    if ob is None or ob.data != source.data:
        if ob is not None:
            bpy.data.objects.remove(ob)
        ob = bpy.data.objects.new("%s %s" % (NAME, source.name), source.data)
        collection.objects.link(ob)
        ob[P_TWIN], ob[P_KIND], ob[P_SOURCE] = mask, "TWIN", source.name
        ob.hide_select = True
        ob.hide_render = True
        ob.display_type = "WIRE"
    ob[P_OUTFIT] = outfit
    ob.add_rest_position_attribute = True
    _place(ob, source)
    for mod in list(ob.modifiers):
        ob.modifiers.remove(mod)
    for mod in source.modifiers:
        if mod.type != "ARMATURE":
            continue
        twin = ob.modifiers.new(mod.name, "ARMATURE")
        for prop in ("object", "use_vertex_groups", "use_bone_envelopes", "use_deform_preserve_volume",
                     "use_multi_modifier", "vertex_group", "invert_vertex_group"):
            setattr(twin, prop, getattr(mod, prop))
    try:
        ob.hide_set(True)
    except RuntimeError:  # (not in the view layer: hidden there anyway)
        pass
    return ob


def _copy(source, mask, collection, outfit):
    """The object that shows the twin of `source` in the mirror (the Twin Copy group goes on it)."""
    ob = next((o for o in objects(mask, "COPY") if o.get(P_SOURCE) == source.name), None)
    if ob is None:
        ob = bpy.data.objects.new("%s Copy %s" % (NAME, source.name), bpy.data.meshes.new(NAME))
        collection.objects.link(ob)
        ob[P_TWIN], ob[P_KIND], ob[P_SOURCE] = mask, "COPY", source.name
        ob.hide_select = True
    ob[P_OUTFIT] = outfit
    _place(ob, source)
    return ob


def _front_modifier(ob):
    """The effect's own modifier on one of her meshes (the front's inputs are on it)."""
    from .node_groups import BASE_GROUP, TARGET_GROUP

    return next((m for m in ob.modifiers if m.type == "NODES" and m.node_group is not None
                 and m.node_group.name in (TARGET_GROUP, BASE_GROUP)), None)


def _drive(mod, ident, value):
    """The modifier's input `ident`: a number, or driven by an expression on the frame."""
    path = '["%s"]' % ident
    try:
        mod.driver_remove(path)
    except TypeError:
        pass
    if isinstance(value, str):
        driver = mod.driver_add(path).driver
        driver.type = "SCRIPTED"
        driver.expression = value
    else:
        mod[ident] = float(value)


def times(settings, first, done):
    """The twin's frames for a front that sets off at frame `first` and has changed all of her at `done`: (it starts
    to step out / flare up, it is all there, it starts back, it is gone). The fire twin is gone as she is done."""
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    out0 = max(float(first) - max(settings.twin_lead, 0.0) * fps, float(scene.frame_start))
    if settings.twin_style == "SHADOW":
        out1 = max(min(out0 + STEP_OUT * fps, float(first)), out0 + 1.0)
        back0 = max(float(done), out1) + HOLD * fps
        return out0, out1, back0, back0 + STEP_BACK * fps
    return out0, out0 + FLARE * fps, float(done), float(done)


def sync(settings, mask, models, first, done):
    """The twin as the panel says, for a front that sets off at frame `first` and has changed all of her at frame
    `done` (called once her own modifiers have their values: the copies take the front's from them); all of it taken
    away without one."""
    from . import cover_nodes, particles, tint
    from .cover import _clear_keys, _key, _shown
    from .node_groups import FIELD_INPUTS, input_identifiers

    if mask is None:
        return
    style = getattr(settings, "twin_style", "NONE")
    if style == "NONE" or first is None or done is None or not models:
        remove(mask)
        return
    scene = settings.id_data
    height = max(settings.size_reference, 1e-3)
    meshes = [ob for model in models for ob in model.meshes]
    root = models[0].root
    swap = style == "SHADOW"
    point, normal, middle = _plane_local(settings, mask, meshes, root)
    out0, out1, back0, back1 = times(settings, first, done)
    collection = mask.users_collection[0] if mask.users_collection else scene.collection

    glass = next(iter(objects(mask, "PLANE")), None)
    if glass is None:
        glass = bpy.data.objects.new(NAME + " Plane", None)
        collection.objects.link(glass)
        glass[P_TWIN], glass[P_KIND] = mask, "PLANE"
        glass.empty_display_type = "PLAIN_AXES"
        glass.hide_select = True
        glass.hide_render = True
    glass.empty_display_size = 0.1 * height
    for con in list(glass.constraints):
        glass.constraints.remove(con)
    if root is not None:  # (it follows the model as a whole, like the mask; its place is in the root's own space)
        con = glass.constraints.new("CHILD_OF")
        con.name = FOLLOW
        con.target = root
        con.use_scale_x = con.use_scale_y = con.use_scale_z = False
        con.inverse_matrix = Matrix.Identity(4)
    glass.rotation_mode = "QUATERNION"
    glass.rotation_quaternion = Vector((1.0, 0.0, 0.0)).rotation_difference(normal)
    _clear_keys(glass)
    glass.location = point
    if swap:  # the mirror slides out from her middle (the twin steps out of her twice as far), and back
        _key(glass, "location", ((out0, middle), (out1, point), (back0, point), (back1, middle)),
             interpolation="BEZIER")

    group = cover_nodes.ensure_twin_group()
    ids = input_identifiers(group)
    fire = style == "FIRE"
    flame = None
    if fire:
        materials.ensure_flame_material()
        materials.update_flame_material(settings.flame_color, settings.flame_strength, height)
        flame = bpy.data.materials.get(materials.FLAME_MATERIAL)
    ember = particles.ensure_asset("EMBER", scene) if fire and settings.twin_embers > 0 else None
    area = sum(mdl.free_area(ob) for ob in models[-1].meshes)  # (the new outfit's: the fire twin wears it)
    lo, hi = mdl.rest_bounds(meshes)
    feet = Vector((0.5 * (lo.x + hi.x), 0.5 * (lo.y + hi.y), lo.z))
    if swap:
        dissolve = "1-clamp((frame-%.2f)/%.2f,0,1)+clamp((frame-%.2f)/%.2f,0,1)" % (
            out0, max(out1 - out0, 1.0), back0, max(back1 - back0, 1.0))
        rise = 2.0
    else:
        dissolve = 0.0
        rise = "1.1*clamp((frame-%.2f)/%.2f,0,1)" % (out0, max(out1 - out0, 1.0))
    keep = [glass]
    for model, outfit in zip(models, ("OLD", "NEW") if len(models) > 1 else ("NEW",)):
        for ob in model.meshes:
            ours = _front_modifier(ob)
            if ours is None:
                continue
            twin = _twin(ob, mask, collection, outfit)
            copy = _copy(ob, mask, collection, outfit)
            keep += [twin, copy]
            mod = next((m for m in copy.modifiers if m.type == "NODES"), None) or copy.modifiers.new(NAME, "NODES")
            if mod.node_group != group:
                mod.node_group = group
            theirs = input_identifiers(ours.node_group)
            for spec in FIELD_INPUTS:  # the front, as her own modifier measures it
                a, b = ids.get(spec[0]), theirs.get(spec[0])
                if a is not None and b is not None and b in ours.keys() and ours[b] is not None:
                    mod[a] = ours[b]
            s = _scale(ob)
            values = {
                "Twin": twin, "Plane": glass, "New": outfit == "NEW", "Swap": swap,
                "Shade": 1.0 if swap and outfit == "OLD" else 0.0,
                "Floor": (ob.matrix_world.inverted() @ feet).z, "Height": (hi.z - lo.z) / s,
                "Flames": fire, "Flame Aura": True, "Flame Width": 1.0, "Flame Height": settings.flame_height / s,
                "Flame Density": (settings.flame_count / area if area > 0.0 else 0.0) * s * s,
                "Flame Start": out0, "Flame Peak": out1, "Flame End": 1e9, "Flame Material": flame,
                "Camera": scene.camera, "Ember Object": ember,
                "Ember Density": (settings.twin_embers / area if fire and area > 0.0 else 0.0) * s * s,
                "Ember Size": EMBER_SIZE * height / s, "Ember Band": EMBER_BAND * height / s,
                "Ember Rise": EMBER_RISE * height / s,
            }
            for name, value in values.items():
                if ids.get(name) is not None and value is not None:
                    mod[ids[name]] = value
            _drive(mod, ids["Dissolve"], dissolve)
            _drive(mod, ids["Rise"], rise)
            _clear_keys(copy)
            _shown(copy, int(math.floor(out0)), int(math.ceil(back1)))
            copy.update_tag()
    for ob in objects(mask):
        if ob not in keep:
            data = ob.data
            bpy.data.objects.remove(ob)
            if isinstance(data, bpy.types.Mesh) and data.users == 0:
                bpy.data.meshes.remove(data)

    # the shadow: her old outfit's clothes dark from the frame the twin steps out (the copies of them always:
    # mmdd_era); tint.sync leaves the tint to us then
    if swap and len(models) > 1:
        drivers = {"On": "%s*(frame<%s)" % (tint._past(out0), tint._num(back1 + 1.0)), "A": 0.0, "B": 0.0,
                   "Front": 2.0, "Side": 1.0}
        for ob in models[0].meshes:
            across, half = tint._across(ob)
            cloth = tint.cloth(settings, ob)
            for mat in tint._materials(ob):
                if mat in cloth:
                    materials.add_tint(mat)
                    materials.update_tint(mat, (tuple(settings.twin_color),), across, half, drivers)
                else:
                    materials.remove_tint(mat)
