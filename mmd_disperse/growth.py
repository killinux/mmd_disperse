"""Things growing out from under the skin (1.40, 怪物的先兆和破体): horns out of the head (Nezuko awakened, a demon), bone
blades or chainsaws out of the forearms (Tokyo Ghoul, Chainsaw Man's Denji pulling his cord), plates up the spine
lighting one after another (Godzilla Minus One's atomic breath), eyes opening all over the body (Black Myth's
Hundred-Eyed Daoist), a tail out of the lower back.

The research of round seven (docs/research.md 「十一」): what 1.36 / 1.38 lacked was what comes before the monster, its
first signs and what breaks out of her; each grows out a little ahead of the transformation's edge (Grow Ahead) and, on
her, is gone a little behind it, swallowed with the rest of her (the creature swells out over it).

One mesh object of ours: three points for each thing (its root on the skin, its tip, a point the way it bends), carried
by the model's armature as the skin under it is (the weights of the nearest vertex), and a Geometry Nodes modifier
(node_groups.build_growth_group) after the armature that grows each thing out of its root. Where they go is worked out
on the rest pose from the bones and the skin: the head's top, the forearms' outsides, the back along the spine, the
skin of the body and limbs for the eyes.
"""

import random

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

from . import arrival, materials, motion
from .model import rest_points_world
from .node_groups import (ATTR_ARRIVAL, ATTR_GROW_AT, ATTR_GROW_END, ATTR_GROW_KIND, ATTR_GROW_ORDER, ATTR_GROW_SIZE,
                          GROWTH_GROUP, GROWTH_KINDS, ensure_growth_group, input_identifiers)

NAME = "MMD Disperse Growth"
P_GROWTH = "mmd_disperse_growth"  # on our spots' object: the mask of its effect
P_KEY = "mmd_disperse_growth_key"  # ... and what its spots were worked out from
# sizes as shares of the model height
SIZES = {"HORN": 0.1, "BLADE": 0.13, "SAW": 0.2, "PLATE": 0.075, "EYE": 0.03, "TAIL": 0.34,
         "PALM": 0.05}  # (1.42: the eye in her palm)
PLATES = 9  # plates up the spine
PLATE_STEP = 0.02  # ... one after another, this share of the height of the edge's way apart, from the waist up
EYE_GAP = 0.05  # eyes no closer than this share of the height
SPAN = 0.06  # each grows out while the edge moves this share of the height
LINGER = 0.35  # on her, gone this far behind the edge when she becomes another creature (it swells out over them)
ELBOWS = (("ひじ.L", "左ひじ", "elbow.L", "Elbow_L", "LeftForeArm", "J_Bip_L_LowerArm"),
          ("ひじ.R", "右ひじ", "elbow.R", "Elbow_R", "RightForeArm", "J_Bip_R_LowerArm"))
UPPER = ("上半身", "upper body", "UpperBody", "Spine", "spine", "J_Bip_C_Spine")
EYE_PARTS = ("CHEST", "BELLY", "UPPER_ARMS", "FOREARMS", "THIGHS", "SHINS", "HIPS")


def wanted(settings):
    """The kinds the panel asks for."""
    kinds = []
    if settings.grow_horns:
        kinds.append("HORN")
    if settings.grow_blades in ("BLADE", "SAW"):
        kinds.append(settings.grow_blades)
    if settings.grow_plates:
        kinds.append("PLATE")
    if settings.grow_eyes > 0 or getattr(settings, "grow_palm_eye", False):
        kinds.append("EYE")
    if settings.grow_tail:
        kinds.append("TAIL")
    return kinds


def objects(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_GROWTH) == mask]


class _Body:
    """The model's skin at rest (world): its points, normals, body parts, which mesh and vertex each is, and the
    model's own axes (MMD models face -Y: back is +Y, its left +X)."""

    def __init__(self, model):
        self.meshes = list(model.meshes)
        self.points = [rest_points_world(ob) for ob in self.meshes]
        self.all = np.concatenate(self.points) if self.points else np.zeros((0, 3))
        self.owner = np.concatenate([np.full(len(p), i) for i, p in enumerate(self.points)]) if self.points else []
        self.local = np.concatenate([np.arange(len(p)) for p in self.points]) if self.points else []
        self.parts = [p for ob in self.meshes for p in arrival.vertex_parts(ob)]
        names = [part for part, _f in arrival.PART_RULES]
        self.codes = np.array([names.index(p) if p is not None else -1 for p in self.parts], dtype=np.int32)
        self.names = names
        self._tree = None
        arm = model.armature
        turn = (arm.matrix_world if arm is not None else self.meshes[0].matrix_world).to_3x3().normalized()
        self.up = (turn @ Vector((0.0, 0.0, 1.0))).normalized()
        self.back = (turn @ Vector((0.0, 1.0, 0.0))).normalized()
        self.left = (turn @ Vector((1.0, 0.0, 0.0))).normalized()
        self.arm = arm

    def normal(self, k):
        ob = self.meshes[self.owner[k]]
        n = ob.matrix_world.to_3x3() @ ob.data.vertices[int(self.local[k])].normal
        return n.normalized() if n.length > 1e-9 else self.back

    def surface(self, centre, way, near, parts=None):
        """The skin point (index into `all`) farthest along `way` from `centre` within `near` of it (of `parts`)."""
        c = np.asarray(centre, dtype=np.float64)
        d = np.linalg.norm(self.all - c, axis=1)
        pick = d < near
        if parts is not None:
            pick &= np.isin(self.codes, [self.names.index(p) for p in parts])
        if not pick.any():
            pick = d < 2.0 * near
        if not pick.any():
            return None
        idx = np.nonzero(pick)[0]
        k = idx[int(np.argmax((self.all[idx] - c) @ np.asarray(way, dtype=np.float64)))]
        return int(k)

    def bone(self, names):
        return motion.rest_head(self.arm, names) if self.arm is not None else None

    def covered(self, k, normal, h):
        """Whether skin point `k` lies under another layer (a garment over the body): some other skin point close to
        the points a little way out along its normal."""
        if self._tree is None:
            self._tree = KDTree(len(self.all))
            for i, q in enumerate(self.all):
                self._tree.insert(q, i)
            self._tree.balance()
        p = Vector(self.all[k])
        for t in (0.008, 0.016, 0.03):
            _co, _i, dist = self._tree.find(p + normal * (t * h))
            if dist < 0.6 * t * h:
                return True
        return False


def spots(model, settings, height):
    """[(kind, root index into the skin, root, tip, bend point, length, order)] for what the panel asks for, worked out
    on the rest pose (world)."""
    body = _Body(model)
    if not len(body.all):
        return [], body
    h = max(height, 1e-6)
    out = []
    size = settings.grow_size
    kinds = wanted(settings)
    head = body.bone(motion.HEAD)
    up, back, left = body.up, body.back, body.left
    if "HORN" in kinds and head is not None:
        middle = head + up * (0.05 * h)
        for s in (1.0, -1.0):
            way = (up + left * (0.55 * s) - back * 0.2).normalized()
            k = body.surface(middle, way, 0.16 * h, ("HEAD",))
            if k is None:
                continue
            root = Vector(body.all[k])
            grow = (up + left * (0.45 * s) + back * 0.35).normalized()
            length = SIZES["HORN"] * h * size
            out.append(("HORN", k, root, root + grow * length, root + back * (0.1 * h), length, 0))
    for kind in [k for k in kinds if k in ("BLADE", "SAW")]:
        for side, s in (("L", 1.0), ("R", -1.0)):
            i = motion.SIDES.index(side)
            elbow, wrist = body.bone(ELBOWS[i]), body.bone(motion.WRISTS[i])
            if elbow is None or wrist is None:
                continue
            along = (wrist - elbow).normalized()
            outer = left * s
            at = elbow + (wrist - elbow) * (0.55 if kind == "BLADE" else 0.85)
            k = body.surface(at, outer, 0.07 * h, ("FOREARMS", "HANDS"))
            if k is None:
                continue
            root = Vector(body.all[k])
            grow = (along + outer * (0.35 if kind == "BLADE" else 0.1)).normalized()
            length = SIZES[kind] * h * size
            out.append((kind, k, root, root + grow * length, root + outer * (0.05 * h), length, 0))
        if kind == "SAW" and head is not None:  # (one out of the forehead too)
            front = -back
            k = body.surface(head + up * (0.05 * h), (front + up * 0.4).normalized(), 0.16 * h, ("HEAD",))
            if k is not None:
                root = Vector(body.all[k])
                grow = (front + up * 0.5).normalized()
                length = 0.8 * SIZES["SAW"] * h * size
                out.append(("SAW", k, root, root + grow * length, root + up * (0.05 * h), length, 0))
    if "PLATE" in kinds:
        chain = [body.bone(names) for names in (arrival.WAIST_BONES, UPPER, motion.CHEST, motion.NECK)]
        chain = [p for p in chain if p is not None]
        if len(chain) >= 2:
            lengths = [(b - a).length for a, b in zip(chain, chain[1:])]
            total = sum(lengths)
            for n in range(PLATES):
                t = (n + 0.5) / PLATES
                left_ = t * total
                for a, b, l_ in zip(chain, chain[1:], lengths):
                    if left_ <= l_ or (a, b) == (chain[-2], chain[-1]):
                        spine = a + (b - a) * (left_ / max(l_, 1e-9))
                        break
                    left_ -= l_
                k = body.surface(spine, back, 0.14 * h, ("HIPS", "BELLY", "CHEST", "NECK"))
                if k is None:
                    continue
                root = Vector(body.all[k])
                length = SIZES["PLATE"] * h * size * (0.55 + 0.9 * np.sin(np.pi * t))
                grow = (back + up * 0.3).normalized()
                out.append(("PLATE", k, root, root + grow * length, root + up * (0.05 * h), length, n))
    if "EYE" in kinds:
        rnd = random.Random(7919 + len(body.all))
        candidates = np.nonzero(np.isin(body.codes, [body.names.index(p) for p in EYE_PARTS]))[0].tolist()
        rnd.shuffle(candidates)
        chosen = []
        for k in candidates[:max(40 * settings.grow_eyes, 2000)]:
            if len(chosen) >= settings.grow_eyes:
                break
            if all(np.linalg.norm(body.all[k] - body.all[c]) > EYE_GAP * h for c in chosen) and not body.covered(
                    k, body.normal(k), h):
                chosen.append(k)
        for n, k in enumerate(chosen):
            normal = body.normal(k)
            root = Vector(body.all[k]) + normal * (0.002 * h)
            length = SIZES["EYE"] * h * size * (0.7 + 0.6 * rnd.random())
            out.append(("EYE", k, root, root + normal * length, root + up * (0.03 * h), length, n))
    if getattr(settings, "grow_palm_eye", False):  # (1.42) a big eye in her right palm, facing the way it does
        i = motion.SIDES.index("R")
        wrist, finger = body.bone(motion.WRISTS[i]), body.bone(motion.FINGERS[i])
        if wrist is not None and finger is not None:
            k = body.surface(wrist + (finger - wrist) * 0.55, -up, 0.05 * h, ("HANDS",))
            if k is not None:
                normal = body.normal(k)
                root = Vector(body.all[k]) + normal * (0.002 * h)
                length = SIZES["PALM"] * h * size
                out.append(("EYE", k, root, root + normal * length, root + (finger - wrist).normalized() * (0.03 * h),
                            length, 0))
    if "TAIL" in kinds:
        waist = body.bone(arrival.WAIST_BONES)
        if waist is not None:
            way = (back - up * 0.3).normalized()
            k = body.surface(waist, way, 0.16 * h, ("HIPS", "BELLY", "THIGHS"))
            if k is not None:
                root = Vector(body.all[k])
                grow = (back * 0.6 - up * 0.8).normalized()
                length = SIZES["TAIL"] * h * size
                out.append(("TAIL", k, root, root + grow * length, root + back * (0.05 * h), length, 0))
    return out, body


def _arrivals(body, mask):
    """The edge's distance (world) at each skin point: the arrival field where there is one, else (the sphere) the
    distance from the mask at rest."""
    out = []
    for ob, p in zip(body.meshes, body.points):
        attr = ob.data.attributes.get(ATTR_ARRIVAL)
        if attr is not None and len(attr.data) == len(p):
            v = np.zeros(len(p), dtype=np.float32)
            attr.data.foreach_get("value", v)
            out.append(v.astype(np.float64) * float(ob.matrix_world.to_scale().x))
        else:
            out.append(np.linalg.norm(p - np.asarray(mask.matrix_world.translation), axis=1))
    return np.concatenate(out) if out else np.zeros(0)


def _weights(body, k):
    """[(bone name, weight)] of skin point `k` (its mesh's deforming vertex groups)."""
    ob = body.meshes[body.owner[k]]
    names = [g.name for g in ob.vertex_groups]
    arm = body.arm
    deform = {b.name for b in arm.data.bones if b.use_deform} if arm is not None else set()
    return [(names[g.group], g.weight) for g in ob.data.vertices[int(body.local[k])].groups
            if g.group < len(names) and names[g.group] in deform and g.weight > 0.0]


def _key(model, settings, height):
    return repr((model.armature.name if model.armature else "", tuple(ob.name for ob in model.meshes),
                 tuple(len(ob.data.vertices) for ob in model.meshes), tuple(wanted(settings)), settings.grow_eyes,
                 round(settings.grow_size, 4), round(height, 4), settings.grow_on,
                 bool(getattr(settings, "grow_palm_eye", False))))


def ensure(settings, mask, model, height, collection):
    """Our spots' object for `model` (made again when what it is worked out from changed)."""
    key = _key(model, settings, height)
    ob = next(iter(objects(mask)), None)
    if ob is not None and ob.get(P_KEY) == key:
        return ob
    found, body = spots(model, settings, height)
    edge = _arrivals(body, mask)
    me = bpy.data.meshes.new(NAME)
    count = len(found)
    co, kinds, sizes, ats, ends, orders, edges = [], [], [], [], [], [], []
    for n, (kind, k, root, tip, bend, length, order) in enumerate(found):
        at = float(edge[k]) if len(edge) else 0.0
        if kind == "PLATE":  # (one after another up the spine, the first where the edge reaches the waist's)
            at = float(edge[found[[f[0] for f in found].index("PLATE")][1]]) + order * PLATE_STEP * height
        for e, p in enumerate((root, tip, bend)):
            co.extend(p)
            kinds.append(float(GROWTH_KINDS.index(kind)))
            sizes.append(length)
            ats.append(at)
            ends.append(float(e))
            orders.append(float(order))
        edges.append((3 * n, 3 * n + 1))
    me.vertices.add(3 * count)
    if count:
        me.vertices.foreach_set("co", np.asarray(co, dtype=np.float32))
        me.edges.add(len(edges))
        me.edges.foreach_set("vertices", np.asarray(edges, dtype=np.int32).ravel())
    for name, values in ((ATTR_GROW_KIND, kinds), (ATTR_GROW_SIZE, sizes), (ATTR_GROW_AT, ats),
                         (ATTR_GROW_END, ends), (ATTR_GROW_ORDER, orders)):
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
    for n, (_kind, k, *_rest) in enumerate(found):
        for name, wt in _weights(body, k):
            if name not in groups:
                groups[name] = ob.vertex_groups.new(name=name)
            groups[name].add([3 * n, 3 * n + 1, 3 * n + 2], float(wt), "REPLACE")
    if model.armature is not None:
        mod = ob.modifiers.new("Armature", "ARMATURE")
        mod.object = model.armature
        mod.use_vertex_groups, mod.use_bone_envelopes = True, False
    mod = ob.modifiers.new(NAME, "NODES")
    mod.node_group = ensure_growth_group()
    ob[P_GROWTH], ob[P_KEY] = mask, key
    ob.hide_select = True
    return ob


def sync(settings, mask, models, height):
    """Create / update / remove what grows out as the panel says: on her (Grow On: Old) or on the new outfit."""
    kinds = wanted(settings) if mask is not None else []
    model = None
    if kinds:
        model = models[0] if settings.grow_on == "OLD" else models[-1]
        if model is None or not model.meshes:
            model = None
    if model is None:
        remove(mask)
        return None
    scene = settings.id_data
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    ob = ensure(settings, mask, model, height, collection)
    mat = materials.ensure_growth_material()
    materials.update_growth_material(settings.grow_color, settings.glow_color, settings.grow_eye_color)
    old = settings.grow_on == "OLD"
    # (on her: they stay on what she becomes when it is on her skeleton; another creature swells out over them)
    own = bool(mask.get("mmd_disperse_own_skeleton"))
    values = {
        "Mask": mask,
        "Lead": settings.grow_ahead if old else -SPAN * height,
        "Span": SPAN * height,
        "Linger": LINGER * height if old and own else 1e9,
        "Size": 1.0,
        "Glow": settings.grow_glow,
        "Material": mat,
    }
    for mod in ob.modifiers:
        if mod.type == "NODES" and mod.node_group and mod.node_group.name == GROWTH_GROUP:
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
