"""The belt wrapping round her (1.49, 腰带缠腰): on the first beat a band of light grows out of a buckle at the front of
her waist both ways round her and closes at her back, the buckle flashes, and the change sets off from it (Kamen Rider
Gaim's Sengoku Driver, the transformation belts of Chinese tokusatsu).

One mesh object of ours: a ring of points round her waist (on her skin there, a little out, sized to her body at that
height), each carried by her armature as the skin under it is, the first one the buckle at her front; a Geometry Nodes
modifier (node_groups.build_belt_group) draws as much of the ring as has wrapped round (BELT_TIME before the front
sets off: from the buckle both ways, meeting at her back), a tube glowing in the glow colour, and the buckle, a small
plate that flashes as the ring closes; the belt fades once the new outfit has covered her waist.
"""

import math

import bpy
import numpy as np
from mathutils import Matrix

from . import arrival, bones, growth, materials
from .node_groups import ATTR_BELT, BELT_GROUP, ensure_belt_group, input_identifiers

NAME = "MMD Disperse Belt"
P_BELT = "mmd_disperse_belt"  # on our belt's object: the mask of its effect
P_KEY = "mmd_disperse_belt_key"
POINTS = 48  # points round the belt
OUT = 1.06  # the belt this much bigger round than her waist
BELT_TIME = 0.6  # seconds it takes to wrap round her, closing as the front sets off
FADE = 0.12  # it fades while the front moves this share of her height past her waist


def objects(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_BELT) == mask]


def remove(mask):
    for ob in objects(mask) if mask is not None else []:
        data = ob.data
        bpy.data.objects.remove(ob)
        if isinstance(data, bpy.types.Mesh) and data.users == 0:
            bpy.data.meshes.remove(data)


def ring(model, height):
    """([(point, how far round from the buckle 0 .. 1, skin index)], the growth module's _Body): her waist's ring at
    rest, from the buckle at her front round both ways to her back."""
    body = growth._Body(model)
    if not len(body.all):
        return [], body
    h = max(height, 1e-6)
    waist = body.bone(arrival.WAIST_BONES) or body.bone(growth.UPPER)
    if waist is None:
        return [], body
    centre = waist + body.up * (0.01 * h)
    half = bones._extent(body, centre, ("HIPS", "BELLY"), 0.02 * h, body.left, body.back)
    from mathutils.kdtree import KDTree

    tree = KDTree(len(body.all))
    for i, q in enumerate(body.all):
        tree.insert(q, i)
    tree.balance()
    out = []
    for k in range(POINTS):
        t = 2.0 * math.pi * k / POINTS  # (0 at her front, -y)
        depth = half[2] if math.cos(t) > 0 else half[1]
        p = (centre - body.back * (OUT * depth * math.cos(t)) + body.left * (OUT * half[0] * math.sin(t)))
        round_ = abs(((t + math.pi) % (2.0 * math.pi)) - math.pi) / math.pi  # (0 at the buckle .. 1 at her back)
        out.append((p, round_, tree.find(p)[1]))
    return out, body


def _key(model, height):
    return repr((model.armature.name if model.armature else "", tuple(ob.name for ob in model.meshes),
                 tuple(len(ob.data.vertices) for ob in model.meshes), round(height, 4)))


def ensure(settings, mask, model, height, collection):
    key = _key(model, height)
    ob = next(iter(objects(mask)), None)
    if ob is not None and ob.get(P_KEY) == key:
        return ob
    found, body = ring(model, height)
    edge = growth._arrivals(body, mask)
    me = bpy.data.meshes.new(NAME)
    me.vertices.add(len(found))
    if found:
        me.vertices.foreach_set("co", np.array([tuple(p) for p, _r, _k in found], dtype=np.float32).ravel())
        me.edges.add(len(found))
        me.edges.foreach_set("vertices", np.array([(n, (n + 1) % len(found)) for n in range(len(found))],
                                                  dtype=np.int32).ravel())
    belt = np.array([(r, float(edge[k]) if len(edge) else 0.0, 1.0 if n == 0 else 0.0)
                     for n, (_p, r, k) in enumerate(found)], dtype=np.float32)
    attr = me.attributes.new(ATTR_BELT, "FLOAT_VECTOR", "POINT")
    if found:
        attr.data.foreach_set("vector", belt.ravel())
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
    for n, (_p, _r, k) in enumerate(found):
        for name, wt in growth._weights(body, k):
            if name not in groups:
                groups[name] = ob.vertex_groups.new(name=name)
            groups[name].add([n], float(wt), "REPLACE")
    if model.armature is not None:
        mod = ob.modifiers.new("Armature", "ARMATURE")
        mod.object = model.armature
        mod.use_vertex_groups, mod.use_bone_envelopes = True, False
    mod = ob.modifiers.new(NAME, "NODES")
    mod.node_group = ensure_belt_group()
    ob[P_BELT], ob[P_KEY] = mask, key
    ob.hide_select = True
    return ob


def sync(settings, mask, models, height, first):
    """The belt as the panel says (Belt Wraps First: round the old outfit's waist), closing at frame `first` (the
    front setting off; None: none)."""
    model = models[0] if mask is not None and models and getattr(settings, "belt_enable", False) else None
    if model is None or not model.meshes or first is None:
        remove(mask)
        return None
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    ob = ensure(settings, mask, model, height, collection)
    mat = materials.ensure_belt_material()
    materials.update_belt_material(settings.glow_color, settings.belt_glow)
    values = {
        "Mask": mask,
        "Wrap From": float(first) - BELT_TIME * fps,
        "Wrap Frames": BELT_TIME * fps,
        "Fade": FADE * height,
        "Thickness": 0.012 * height,
        "Buckle": 0.045 * height,
        "Material": mat,
    }
    for mod in ob.modifiers:
        if mod.type == "NODES" and mod.node_group and mod.node_group.name == BELT_GROUP:
            ids = input_identifiers(mod.node_group)
            for name, value in values.items():
                if ids.get(name) is not None and value is not None:
                    mod[ids[name]] = value
    ob.update_tag()
    return ob
