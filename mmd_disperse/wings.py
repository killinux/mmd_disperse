"""Wings unfolding from her back (1.46, 翅膀展开) and the fallen angel's wings turning black (堕天).

The Victoria's Secret show of 2026 was nearly all wings (beaded flowers, white plumes, spiralling blue feathers, petals,
sequins, a huge gilded pair); the fan animation 「天使变身小恶魔」 turns a white-winged angel into a little devil on one
beat, her halo bending into horns, the wings shutting and opening again as a bat's. Here, as the change reaches her
shoulder blades two wings unfold from lying down along her back to spread out and up, their feathers (or petals,
sequins, gold leaf, a bat's webs) growing out one after another from root to tip; once open they beat once and then
sway. With Fallen Angel they fold up just before the big moment and open again as black bat wings after it.

One mesh object of ours: three points a wing (its root on her back by the shoulder blade, a point the way it spreads,
a point up), carried by her chest as the skin under the root is (its weights), and a Geometry Nodes modifier
(node_groups.build_wings_group) that draws them, on the new outfit (they come with it).
"""

import bpy
import numpy as np
from mathutils import Matrix

from . import growth, materials, motion
from .node_groups import (ATTR_WING_AT, ATTR_WING_END, ATTR_WING_SIDE, WING_STYLES, WINGS_GROUP, ensure_wings_group,
                          input_identifiers)

NAME = "MMD Disperse Wings"
P_WINGS = "mmd_disperse_wings"  # on our wings' object: the mask of its effect
P_KEY = "mmd_disperse_wings_key"  # ... and what its roots were worked out from
SPAN = 0.14  # the wings unfold while the edge moves this share of her height ...
LEAD = 0.02  # ... from a little before it reaches their roots
CHORD = 0.42  # the longest feather is this share of the wing's span
FEATHERS = {"FEATHER": 18, "PETAL": 14, "SEQUIN": 22, "GOLD": 16, "BAT": 6}  # feathers (webs) along a wing
WIDTHS = {"FEATHER": 0.22, "PETAL": 0.5, "SEQUIN": 0.3, "GOLD": 0.28, "BAT": 0.75}  # ... this wide for their length
FALL = 0.4  # the fallen angel's wings fold up in this many seconds before the big moment
ROOT = (0.06, 0.075, 0.18)  # a root: this far up from her chest bone, this far to the side, on her back within this


def objects(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_WINGS) == mask]


def remove(mask):
    for ob in objects(mask) if mask is not None else []:
        data = ob.data
        bpy.data.objects.remove(ob)
        if isinstance(data, bpy.types.Mesh) and data.users == 0:
            bpy.data.meshes.remove(data)


def roots(model, height):
    """([(side, skin index, root point)], the growth module's _Body of `model`): a root on her back by each shoulder
    blade (side 1: her left), worked out on the rest pose."""
    body = growth._Body(model)
    if not len(body.all):
        return [], body
    h = max(height, 1e-6)
    chest = body.bone(motion.CHEST) or body.bone(growth.UPPER)
    if chest is None:
        return [], body
    out = []
    for side in (1.0, -1.0):
        centre = chest + body.up * (ROOT[0] * h) + body.left * (side * ROOT[1] * h)
        k = body.surface(centre, body.back, ROOT[2] * h, ("CHEST", "BELLY", "UPPER_ARMS", "NECK"))
        if k is not None:
            out.append((side, k, body.all[k] + np.asarray(body.back) * (0.01 * h)))
    return out, body


def _key(model, height):
    return repr((model.armature.name if model.armature else "", tuple(ob.name for ob in model.meshes),
                 tuple(len(ob.data.vertices) for ob in model.meshes), round(height, 4)))


def ensure(settings, mask, model, height, collection):
    """Our wings' object for `model` (made again when what it is worked out from changed)."""
    key = _key(model, height)
    ob = next(iter(objects(mask)), None)
    if ob is not None and ob.get(P_KEY) == key:
        return ob
    found, body = roots(model, height)
    edge = growth._arrivals(body, mask)
    h = max(height, 1e-6)
    co, ats, ends, sides = [], [], [], []
    for side, k, root in found:
        at = float(edge[k]) if len(edge) else 0.0
        out = np.asarray(body.left) * side
        for e, p in enumerate((root, root + out * (0.1 * h), root + np.asarray(body.up) * (0.1 * h))):
            co.extend(p)
            ats.append(at)
            ends.append(float(e))
            sides.append(side)
    me = bpy.data.meshes.new(NAME)
    me.vertices.add(len(ats))
    if ats:
        me.vertices.foreach_set("co", np.asarray(co, dtype=np.float32))
    for name, values in ((ATTR_WING_AT, ats), (ATTR_WING_END, ends), (ATTR_WING_SIDE, sides)):
        attr = me.attributes.new(name, "FLOAT", "POINT")
        if values:
            attr.data.foreach_set("value", np.asarray(values, dtype=np.float32))
    me.update()
    if ob is None:
        ob = bpy.data.objects.new(NAME, me)
        collection.objects.link(ob)
    else:
        old = ob.data
        ob.data = me
        if old is not None and old.users == 0:
            bpy.data.meshes.remove(old)
        ob.vertex_groups.clear()
        for mod in list(ob.modifiers):
            ob.modifiers.remove(mod)
    ob.parent = None
    ob.matrix_world = Matrix.Identity(4)
    groups = {}
    for n, (_side, k, _root) in enumerate(found):
        for name, wt in growth._weights(body, k):
            if name not in groups:
                groups[name] = ob.vertex_groups.new(name=name)
            groups[name].add([3 * n, 3 * n + 1, 3 * n + 2], float(wt), "REPLACE")
    if model.armature is not None:
        mod = ob.modifiers.new("Armature", "ARMATURE")
        mod.object = model.armature
        mod.use_vertex_groups, mod.use_bone_envelopes = True, False
    mod = ob.modifiers.new(NAME, "NODES")
    mod.node_group = ensure_wings_group()
    ob[P_WINGS], ob[P_KEY] = mask, key
    ob.hide_select = True
    return ob


def sync(settings, mask, models, height, moment):
    """Create / update / remove the wings as the panel says (Wings: on the new outfit), the fallen angel's turning at
    the big moment at frame `moment` (None: no moment). Returns our object (None: off)."""
    model = models[-1] if mask is not None and models and getattr(settings, "wings_enable", False) else None
    if model is None or not model.meshes:
        remove(mask)
        return None
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    ob = ensure(settings, mask, model, height, collection)
    mat = materials.ensure_wings_material()
    materials.update_wings_material(settings.wings_color, settings.glow_color)
    style = settings.wings_style
    falls = bool(settings.wings_fall) and moment is not None and moment >= 0
    values = {
        "Mask": mask,
        "Lead": LEAD * height,
        "Span": SPAN * height,
        "Wing Span": settings.wings_span,
        "Wing Chord": CHORD * settings.wings_span,
        "Feather Width": WIDTHS.get(style, 0.22),
        "Feathers": FEATHERS.get(style, 18),
        "Style": WING_STYLES.index(style),
        "Fall At": float(moment) if falls else 1e9,
        "Fall Frames": FALL * fps,
        "Fall Style": WING_STYLES.index("BAT"),
        "Glow": settings.wings_glow,
        "Material": mat,
    }
    for mod in ob.modifiers:
        if mod.type == "NODES" and mod.node_group and mod.node_group.name == WINGS_GROUP:
            ids = input_identifiers(mod.node_group)
            for name, value in values.items():
                if ids.get(name) is not None and value is not None:
                    mod[ids[name]] = value
    ob.update_tag()
    return ob
