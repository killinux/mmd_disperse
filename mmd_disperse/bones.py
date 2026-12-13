"""Bones first, then the flesh (骨架先成形再长肉, 1.42): glowing bones form inside her where the transformation's edge
is coming - spine, ribs, pelvis, the bones of her arms and legs, the skull - and the new outfit grows out over them as
flesh (Flesh Width), with the muscle undersuit bone, then muscle, then skin (Attack on Titan's titans forming round
their skeleton in a cloud of steam; Westworld's bodies printed bone, sinew and muscle).

One mesh object of ours: the bones as chains of points on the new outfit's skeleton (each from a bone's head to the
next one's; ribs round the chest and a ring for the pelvis sized to her body there; one point for the skull), every
point carried by the one bone that deforms that part of her (all its weight on it: an MMD leg's D bone), and a Geometry
Nodes modifier (node_groups.build_bones_group) that draws them, each chain growing from its start to its end a little
ahead of the edge. The new outfit's points carry the index of their nearest bone point at rest (ATTR_BONE_POINT): its
node group (Flesh Width, Bone Object) starts each of them there and lets it swell out to its own place behind the edge.
"""

import math

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

from . import arrival, growth, materials, motion, swell
from . import model as mdl
from .node_groups import (ATTR_ARRIVAL, ATTR_BONE_ALONG, ATTR_BONE_AT, ATTR_BONE_KIND, ATTR_BONE_POINT, ATTR_BONE_SIZE,
                          BONES_GROUP, ensure_bones_group, input_identifiers)

NAME = "MMD Disperse Bones"
P_BONES = "mmd_disperse_bones"  # on our bones' object: the mask of its effect
P_KEY = "mmd_disperse_bones_key"  # ... and what its bones were worked out from
STEP = 0.012  # a point every this share of the height along a bone
LEAD = 0.06  # the bones form this share of the height ahead of the edge ...
SPAN = 0.05  # ... while the edge moves this share of it
LINGER = 0.15  # ... and are gone this share of the height behind the flesh's full width (inside it by then)
RIBS = 5  # ribs on either side
SIZES = {"SPINE": 0.013, "NECK": 0.009, "COLLAR": 0.007, "UPPER_ARM": 0.01, "FOREARM": 0.0075, "HAND": 0.0055,
         "THIGH": 0.013, "SHIN": 0.0105, "FOOT": 0.0075, "RIB": 0.0042, "PELVIS": 0.011}  # radii (shares of the height)
SPINE = (("上半身", "upper body", "UpperBody", "Spine", "spine", "J_Bip_C_Spine"),
         motion.CHEST, motion.NECK, motion.HEAD)
SHOULDERS = (("肩.L", "左肩", "shoulder.L", "Shoulder_L", "LeftShoulder", "J_Bip_L_Shoulder"),
             ("肩.R", "右肩", "shoulder.R", "Shoulder_R", "RightShoulder", "J_Bip_R_Shoulder"))
ARMS = arrival.ARM_ROOTS
LEGS = (("足.L", "左足", "leg.L", "Leg_L", "LeftUpLeg", "J_Bip_L_UpperLeg", "thigh.L"),
        ("足.R", "右足", "leg.R", "Leg_R", "RightUpLeg", "J_Bip_R_UpperLeg", "thigh.R"))
KNEES = (("ひざ.L", "左ひざ", "knee.L", "Knee_L", "LeftLeg", "J_Bip_L_LowerLeg", "shin.L"),
         ("ひざ.R", "右ひざ", "knee.R", "Knee_R", "RightLeg", "J_Bip_R_LowerLeg", "shin.R"))
KIND_LONG, KIND_RIB, KIND_SKULL, KIND_PELVIS = 0.0, 1.0, 2.0, 3.0


def objects(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_BONES) == mask]


def _bone(arm, names):
    """The first of `names` the armature has (its name), or None."""
    return next((n for n in names if n in arm.data.bones), None) if arm is not None else None


def _deformer(arm, name, used):
    """The bone that moves the part of her that bone `name` stands for: the bone or its D twin, the one her meshes
    are weighted to (`used`: their vertex groups); else the bone itself if it deforms; else None."""
    if name is None:
        return None
    for cand in swell.twins(name):
        if cand in arm.data.bones and cand in used:
            return cand
    bone = arm.data.bones.get(name)
    return name if bone is not None and bone.use_deform else None


class _Skeleton:
    """The bones' points (world, at rest) as chains, each point's bone, how far along its chain, how thick, its kind."""

    def __init__(self):
        self.points, self.bones, self.along, self.sizes, self.kinds, self.edges = [], [], [], [], [], []

    def chain(self, points, bone, size, kind, closed=False):
        first = len(self.points)
        count = len(points)
        for n, p in enumerate(points):
            self.points.append(Vector(p))
            self.bones.append(bone)
            self.along.append(n / max(count - (0 if closed else 1), 1))
            self.sizes.append(size)
            self.kinds.append(kind)
        self.edges.extend((first + n, first + n + 1) for n in range(count - 1))
        if closed and count > 2:
            self.edges.append((first + count - 1, first))

    def segment(self, a, b, bone, size, h):
        if a is None or b is None or bone is None:
            return
        count = max(3, int(math.ceil((b - a).length / (STEP * h)))) + 1
        self.chain([a + (b - a) * (n / (count - 1)) for n in range(count)], bone, size, KIND_LONG)


def skeleton(model, height):
    """(_Skeleton, the growth module's _Body of `model`) worked out on its rest pose."""
    body = growth._Body(model)
    sk = _Skeleton()
    arm = mdl.find_armature(model.meshes[0]) if model.meshes else None
    arm = arm if arm is not None and arm.type == "ARMATURE" else model.armature
    if arm is None or not len(body.all):
        return sk, body
    h = max(height, 1e-6)
    used = {vg.name for ob in model.meshes for vg in ob.vertex_groups}
    up, back, left = body.up, body.back, body.left

    def head(names):
        name = _bone(arm, names)
        return (arm.matrix_world @ arm.data.bones[name].head_local) if name is not None else None

    def mover(names):
        return _deformer(arm, _bone(arm, names), used)

    # the spine: the waist up to the head, a bone a segment
    joints = [head(names) for names in SPINE]
    for (a, b), names, size in zip(zip(joints, joints[1:]), SPINE, ("SPINE", "SPINE", "NECK")):
        sk.segment(a, b, mover(names), SIZES[size] * h, h)
    # arms and legs
    for i in range(2):
        arm_joints = [head(names) for names in (SHOULDERS[i], ARMS[i], growth.ELBOWS[i], motion.WRISTS[i],
                                                 motion.FINGERS[i])]
        movers = [mover(names) for names in (SHOULDERS[i], ARMS[i], growth.ELBOWS[i], motion.WRISTS[i])]
        for (a, b), bone, size in zip(zip(arm_joints, arm_joints[1:]), movers,
                                      ("COLLAR", "UPPER_ARM", "FOREARM", "HAND")):
            sk.segment(a, b, bone, SIZES[size] * h, h)
        leg_joints = [head(names) for names in (LEGS[i], KNEES[i], arrival.LIMB_BONES[2 + i], motion.TOES[i])]
        movers = [mover(names) for names in (LEGS[i], KNEES[i], arrival.LIMB_BONES[2 + i])]
        for (a, b), bone, size in zip(zip(leg_joints, leg_joints[1:]), movers, ("THIGH", "SHIN", "FOOT")):
            sk.segment(a, b, bone, SIZES[size] * h, h)
    # the lower back down to the pelvis, a ring for the pelvis round the hip joints
    waist, hips = head(SPINE[0]), [head(names) for names in LEGS]
    hip_mover = mover(arrival.WAIST_BONES)
    if waist is not None and None not in hips and hip_mover is not None:
        middle = (hips[0] + hips[1]) / 2.0 + up * (0.03 * h)
        sk.segment(waist, middle, hip_mover, SIZES["SPINE"] * h, h)
        half = _extent(body, middle, ("HIPS", "THIGHS"), 0.03 * h, left, back)
        ring = [middle + left * (0.72 * half[0] * math.sin(t)) + back * (0.6 * (half[1] if math.cos(t) > 0 else
                                                                                half[2]) * math.cos(t))
                for t in (2.0 * math.pi * n / 18 for n in range(18))]
        sk.chain(ring, hip_mover, SIZES["PELVIS"] * h, KIND_PELVIS, closed=True)
    # ribs round the chest, from the spine round to the front on either side, sloping down to the front
    low, top = head(motion.CHEST) or head(SPINE[0]), head(motion.NECK)
    chest_mover = mover(motion.CHEST) or mover(SPINE[0])
    if low is not None and top is not None and chest_mover is not None:
        for n in range(RIBS):
            c = low + (top - low) * (0.12 + 0.72 * n / max(RIBS - 1, 1))
            half = _extent(body, c, ("CHEST", "BELLY"), 0.012 * h, left, back)
            shrink = 0.8 - 0.06 * abs(n - (RIBS - 1) / 2.0)
            for s in (1.0, -1.0):
                rib = []
                for k in range(10):
                    t = 0.15 + (math.pi - 0.4) * k / 9.0
                    depth = half[1] if math.cos(t) > 0 else 0.85 * half[2]
                    rib.append(c + back * (shrink * depth * math.cos(t)) + left * (s * shrink * half[0] * math.sin(t))
                               - up * (0.03 * h * t / math.pi))
                sk.chain(rib, chest_mover, SIZES["RIB"] * h, KIND_RIB)
    # the skull: a ball inside the head, as big as fits
    neck_top = head(motion.HEAD)
    head_mover = mover(motion.HEAD)
    if neck_top is not None and head_mover is not None:
        centre = neck_top + up * (0.055 * h)
        pick = np.isin(body.codes, [body.names.index("HEAD")]) if "HEAD" in body.names else None
        near = np.linalg.norm(body.all[pick] - np.asarray(centre), axis=1) if pick is not None and pick.any() else []
        size = 0.85 * float(np.percentile(near, 5)) if len(near) else 0.045 * h
        sk.chain([centre], head_mover, min(max(size, 0.025 * h), 0.06 * h), KIND_SKULL)
    return sk, body


def _extent(body, centre, parts, slab, left, back):
    """(half width, half depth behind, half depth in front) of her body round `centre` in a slab `slab` thick (the skin
    points of `parts`), from the most of them out (their 95th percentiles); small numbers without any."""
    c = np.asarray(centre, dtype=np.float64)
    pick = np.isin(body.codes, [body.names.index(p) for p in parts if p in body.names])
    rel = body.all[pick] - c if pick.any() else np.zeros((0, 3))
    upv = np.cross(np.asarray(left), np.asarray(back))
    rel = rel[np.abs(rel @ upv) < slab] if len(rel) else rel
    if len(rel) < 8:
        return 0.08, 0.05, 0.05
    x = np.abs(rel @ np.asarray(left))
    y = rel @ np.asarray(back)
    behind = y[y > 0]
    ahead = -y[y < 0]
    return (float(np.percentile(x, 95)), float(np.percentile(behind, 95)) if len(behind) else 0.05,
            float(np.percentile(ahead, 95)) if len(ahead) else 0.05)


def _arrival_sum(model):
    total = 0.0
    for ob in model.meshes:
        attr = ob.data.attributes.get(ATTR_ARRIVAL)
        if attr is not None and len(attr.data):
            v = np.zeros(len(attr.data), dtype=np.float32)
            attr.data.foreach_get("value", v)
            total += float(v.sum())
    return round(total, 2)


def _key(model, height):
    return repr((model.armature.name if model.armature else "", tuple(ob.name for ob in model.meshes),
                 tuple(len(ob.data.vertices) for ob in model.meshes), round(height, 4), _arrival_sum(model)))


def ensure(settings, mask, model, height, collection):
    """Our bones' object for `model` (the new outfit; made again when what it is worked out from changed), and the
    nearest bone point of each of its meshes' points written on them."""
    key = _key(model, height)
    ob = next(iter(objects(mask)), None)
    if ob is not None and ob.get(P_KEY) == key:
        return ob
    sk, body = skeleton(model, height)
    edge = growth._arrivals(body, mask)
    count = len(sk.points)
    me = bpy.data.meshes.new(NAME)
    me.vertices.add(count)
    if count:
        co = np.array([tuple(p) for p in sk.points], dtype=np.float32)
        me.vertices.foreach_set("co", co.ravel())
        me.edges.add(len(sk.edges))
        if sk.edges:
            me.edges.foreach_set("vertices", np.asarray(sk.edges, dtype=np.int32).ravel())
        tree = KDTree(len(body.all))
        for i, q in enumerate(body.all):
            tree.insert(q, i)
        tree.balance()
        ats = [float(edge[tree.find(p)[1]]) if len(edge) else 0.0 for p in sk.points]
    else:
        ats = []
    for name, values in ((ATTR_BONE_AT, ats), (ATTR_BONE_ALONG, sk.along), (ATTR_BONE_SIZE, sk.sizes),
                         (ATTR_BONE_KIND, sk.kinds)):
        attr = me.attributes.new(name, "FLOAT", "POINT")
        if count:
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
    for n, bone in enumerate(sk.bones):
        if bone not in groups:
            groups[bone] = ob.vertex_groups.new(name=bone)
        groups[bone].add([n], 1.0, "REPLACE")
    arm = mdl.find_armature(model.meshes[0]) if model.meshes else None
    arm = arm if arm is not None and arm.type == "ARMATURE" else model.armature
    if arm is not None:
        mod = ob.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        mod.use_vertex_groups, mod.use_bone_envelopes = True, False
    mod = ob.modifiers.new(NAME, "NODES")
    mod.node_group = ensure_bones_group()
    ob[P_BONES], ob[P_KEY] = mask, key
    ob.hide_select = True
    _mark(model, sk)
    return ob


def _mark(model, sk):
    """Each of `model`'s meshes' points: the index of its nearest bone point at rest (ATTR_BONE_POINT)."""
    if not sk.points:
        return
    tree = KDTree(len(sk.points))
    for i, p in enumerate(sk.points):
        tree.insert(p, i)
    tree.balance()
    for ob in model.meshes:
        pts = mdl.rest_points_world(ob)
        index = np.array([tree.find(p)[1] for p in pts], dtype=np.int32)
        attr = ob.data.attributes.get(ATTR_BONE_POINT)
        if attr is not None and (attr.data_type != "INT" or attr.domain != "POINT"):
            ob.data.attributes.remove(attr)
            attr = None
        if attr is None:
            attr = ob.data.attributes.new(ATTR_BONE_POINT, "INT", "POINT")
        if len(index):
            attr.data.foreach_set("value", index)


def clear(ob):
    """Take the bone points' indices off mesh `ob`."""
    if ob.type == "MESH":
        attr = ob.data.attributes.get(ATTR_BONE_POINT)
        if attr is not None:
            ob.data.attributes.remove(attr)


def sync(settings, mask, models, height):
    """Create / update / remove the bones as the panel says (Bones First: on the new outfit's skeleton). Returns our
    bones' object (None: off)."""
    model = models[-1] if mask is not None and models and settings.bones_first else None
    if model is None or not model.meshes:
        remove(mask)
        for m in models or ():
            for ob in m.meshes:
                clear(ob)
        return None
    scene = settings.id_data
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    ob = ensure(settings, mask, model, height, collection)
    mat = materials.ensure_bones_material()
    materials.update_bones_material(settings.bone_color, settings.bone_glow)
    values = {
        "Mask": mask,
        "Lead": LEAD * height,
        "Span": SPAN * height,
        "Linger": settings.flesh_width + LINGER * height,
        "Material": mat,
    }
    for mod in ob.modifiers:
        if mod.type == "NODES" and mod.node_group and mod.node_group.name == BONES_GROUP:
            ids = input_identifiers(mod.node_group)
            for name, value in values.items():
                if ids.get(name) is not None and value is not None:
                    mod[ids[name]] = value
    ob.update_tag()
    return ob


def remove(mask):
    for ob in objects(mask) if mask is not None else []:
        data = ob.data
        bpy.data.objects.remove(ob)
        if isinstance(data, bpy.types.Mesh) and data.users == 0:
            bpy.data.meshes.remove(data)
