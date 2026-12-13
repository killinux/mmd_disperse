"""Swells out of her (从她身上膨胀出来, 1.38): when she turns into another model, a creature with a skeleton of its own
(become.py), its body does not appear beside hers where the front passes, its arms and shoulders where its own
proportions put them (in the same move of the dance its hands are elsewhere): it comes out of her. Each point of it
starts where the same part of her is, as thick as she is there, and swells out to its own place as the front leaves it
behind (Swell Width): Venom bulking up out of Eddie.

Where the same part of her is: a copy of each of its meshes, points only, deformed by her armature (where she is in
her dance, every frame, by Blender's own skinning). The copy's rest shape is the creature's laid on her skeleton bone
by bone: a point on a bone of the creature (or, when she has no bone of that name, the nearest of its parents she has:
MMD models name their bones alike) is taken in that bone's frame (along it, ahead as the model faces, across) and laid
in the frame of her bone of the same name, the box the creature's points of that bone fill (the middle 80 % along and
across each axis) fitted to the box her points of it fill; its weights go to her bones the same way. An MMD leg's
deforming D bones are stubs pointing up (mmd_tools gives them no direction): their frames are the leg bones' they
follow. The node group (node_groups._swell) takes each point from its copy's place to its own (Swell Object, Swell
Width)."""
import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import model as mdl

P_SWELL = "mmd_disperse_swell"  # on our copies: the mask of their effect ...
P_FOR = "mmd_disperse_swell_for"  # ... the name of the creature's mesh each stands for ...
P_KEY = "mmd_disperse_swell_key"  # ... and what its points were worked out from
NAME = "MMD Disperse Swell"
REVISION = 1  # (a copy worked out by older code is made again)
BOX = (10.0, 90.0)  # a bone's box: its points between these percentiles along and across each axis ...
NEAR = 0.2  # ... of those no farther from the bone than this share of the model's height
FEW = 24  # a bone with fewer points on either model is fitted by the bones' lengths along it, the others' across
SCALES = (0.15, 1.5)  # a box's scale is kept within these
WIDTH = 0.35  # Swell Width's share of her height (properties, presets): a wide band, the body bulking up as the goo
# climbs it (a narrow one only shows the edge coming out of her, the limbs already where they are going)
SIDES = (".L", ".R", "_L", "_R")
_SEEN = {}  # weights and points of the meshes looked at in a build, keyed by what they depend on


def forget():
    _SEEN.clear()


def _split(name):
    return (name[:-2], name[-2:]) if name[-2:] in SIDES else (name, "")


def twins(name):
    """The bone name and its D twin: an MMD leg's deforming bone (足D.L for 足.L, 左足D for 左足) or its plain one."""
    base, side = _split(name)
    if base.endswith("D") and len(base) > 1:
        return name, base[:-1] + side
    return name, base + "D" + side


def _deforming(arm, name):
    bone = arm.data.bones.get(name)
    return bone is not None and bone.use_deform


def bone_map(creature, her):
    """{each deforming bone of the creature's armature: (its bone a point on it is fitted by, her deforming bone it
    moves with)}: a bone of hers of the same name or its D twin, or else the nearest of its parents that has one.
    Bones with neither are left out."""
    out = {}
    for bone in creature.data.bones:
        if not bone.use_deform:
            continue
        b = bone
        while b is not None:
            mine = next((n for n in twins(b.name) if _deforming(her, n)), None)
            if mine is not None:
                out[bone.name] = (b.name, mine)
                break
            b = b.parent
    return out


def _frame_bone(arm, name):
    """The bone a bone's frame takes its direction from: an MMD leg's D bone takes its plain twin's."""
    bones = arm.data.bones
    base, side = _split(name)
    if base.endswith("D") and len(base) > 1 and bones.get(base[:-1] + side) is not None:
        return bones[base[:-1] + side]
    return bones[name]


def frame(arm, name):
    """(origin (3,), axes (3, 3): columns across, along, ahead; its head, tail) of bone `name` of armature `arm` at
    rest, world space: along it, ahead as the model faces (-Y; up for a bone pointing forward or back), across both."""
    bone = _frame_bone(arm, name)
    mw = arm.matrix_world
    head, tail = mw @ bone.head_local, mw @ bone.tail_local
    turn = mw.to_3x3()
    along = tail - head
    along = along.normalized() if along.length > 1e-9 else (turn @ Vector((0.0, 0.0, 1.0))).normalized()
    forward = (turn @ Vector((0.0, -1.0, 0.0))).normalized()
    ahead = forward - along * forward.dot(along)
    if ahead.length < 0.3:
        up = (turn @ Vector((0.0, 0.0, 1.0))).normalized()
        ahead = up - along * up.dot(along)
    ahead.normalize()
    across = along.cross(ahead)
    axes = np.array([tuple(across), tuple(along), tuple(ahead)], dtype=np.float64).T
    return np.array(head, dtype=np.float64), axes, np.array(tail, dtype=np.float64)


def weights(ob, arm):
    """(point indices, group indices, weights, group names) of mesh `ob`'s points on the deforming bones of `arm`."""
    me = ob.data
    key = ("weights", ob.name, len(me.vertices), len(ob.vertex_groups), arm.name)
    found = _SEEN.get(key)
    if found is not None:
        return found
    names = [g.name for g in ob.vertex_groups]
    deform = {b.name for b in arm.data.bones if b.use_deform}
    usable = {i for i, n in enumerate(names) if n in deform}
    vi, gi, w = [], [], []
    for v in me.vertices:
        for g in v.groups:
            if g.group in usable and g.weight > 0.0:
                vi.append(v.index)
                gi.append(g.group)
                w.append(g.weight)
    found = (np.array(vi, dtype=np.int64), np.array(gi, dtype=np.int64), np.array(w, dtype=np.float64), names)
    _SEEN[key] = found
    return found


def dominant(vi, keys, w, count):
    """Each of `count` points' heaviest key (-1 for a point without one)."""
    out = np.full(count, -1, dtype=np.int64)
    if len(vi):
        order = np.lexsort((w, vi))
        last = order[np.r_[vi[order][1:] != vi[order][:-1], True]]
        out[vi[last]] = keys[last]
    return out


def _off_bone(points, head, tail):
    seg = tail - head
    t = np.clip(((points - head) @ seg) / max(float(seg @ seg), 1e-12), 0.0, 1.0)
    return np.linalg.norm(points - (head + t[:, None] * seg), axis=1)


def _height(meshes):
    lo, hi = mdl.rest_bounds(meshes)
    return float(hi[2] - lo[2]) if np.all(np.isfinite(lo)) and np.all(np.isfinite(hi)) else 0.0


def _her_points(her, hers):
    """(world points at rest, the name of the deforming bone of `her` each moves with most ('' for none)) of her
    meshes `hers`."""
    key = ("hers", her.name, tuple((ob.name, len(ob.data.vertices)) for ob in hers))
    found = _SEEN.get(key)
    if found is not None:
        return found
    points, bones = [], []
    for ob in hers:
        vi, gi, w, names = weights(ob, her)
        top = dominant(vi, gi, w, len(ob.data.vertices))
        points.append(mdl.rest_points_world(ob))
        bones.append(np.array([names[k] if k >= 0 else "" for k in top], dtype=object))
    found = (np.concatenate(points) if points else np.zeros((0, 3)),
             np.concatenate(bones) if bones else np.zeros(0, dtype=object))
    _SEEN[key] = found
    return found


def box(u):
    """(middle, size) along each axis of the points `u` (n, 3): the middle BOX percentiles."""
    lo, hi = np.percentile(u, BOX, axis=0)
    return (lo + hi) / 2.0, np.maximum(hi - lo, 1e-9)


def lay(points, vi, keys, w, count, origins_c, axes_c, origins_h, axes_h, middles_c, middles_h, scales, fallback):
    """The points (n, 3) laid on her skeleton: each entry (point vi, bone key, weight w) takes its point from the
    creature's bone's frame (origins_c, axes_c) into her bone's (origins_h, axes_h), its box (middles_c) fitted to hers
    (middles_h, scales), weighted; a point without entries by `fallback` (a function of points)."""
    out = np.zeros((count, 3))
    total = np.zeros(count)
    if len(vi):
        u = np.einsum("kji,kj->ki", axes_c[keys], points[vi] - origins_c[keys])
        u = middles_h[keys] + (u - middles_c[keys]) * scales[keys]
        laid = origins_h[keys] + np.einsum("kij,kj->ki", axes_h[keys], u)
        np.add.at(out, vi, laid * w[:, None])
        np.add.at(total, vi, w)
    some = total > 1e-9
    out[some] /= total[some, None]
    if (~some).any():
        out[~some] = fallback(points[~some])
    return out


def fit_points(ob, creature, her, hers):
    """The rest shape of the copy of the creature's mesh `ob` laid on her skeleton (world points (n, 3)) and the
    weights it moves by ({her bone: (point indices, weights)}). `creature`, `her`: the armatures; `hers`: her
    meshes."""
    mapping = bone_map(creature, her)
    points = mdl.rest_points_world(ob)
    count = len(points)
    vi, gi, w, names = weights(ob, creature)
    known = np.array([names[g] in mapping for g in gi], dtype=bool) if len(gi) else np.zeros(0, dtype=bool)
    vi, gi, w = vi[known], gi[known], w[known]
    fitted = sorted({mapping[names[g]][0] for g in set(gi.tolist())})
    index = {name: k for k, name in enumerate(fitted)}
    keys = np.array([index[mapping[names[g]][0]] for g in gi], dtype=np.int64)
    mine = {name: next(n for n in twins(name) if _deforming(her, n)) for name in fitted}
    tall_c, tall_h = _height([ob]), _height(hers)
    whole = tall_h / tall_c if tall_c > 1e-9 and tall_h > 1e-9 else 1.0
    her_points, her_bones = _her_points(her, hers)
    top = dominant(vi, keys, w, count)
    k_all = len(fitted)
    origins_c, axes_c = np.zeros((k_all, 3)), np.zeros((k_all, 3, 3))
    origins_h, axes_h = np.zeros((k_all, 3)), np.zeros((k_all, 3, 3))
    middles_c, middles_h, scales = np.zeros((k_all, 3)), np.zeros((k_all, 3)), np.ones((k_all, 3))
    fitted_boxes = np.zeros(k_all, dtype=bool)
    for k, name in enumerate(fitted):
        o_c, a_c, t_c = frame(creature, name)
        o_h, a_h, t_h = frame(her, mine[name])
        origins_c[k], axes_c[k], origins_h[k], axes_h[k] = o_c, a_c, o_h, a_h
        ours = points[top == k]
        ours = ours[_off_bone(ours, o_c, t_c) <= NEAR * tall_c] if len(ours) else ours
        theirs = her_points[her_bones == mine[name]]
        theirs = theirs[_off_bone(theirs, o_h, t_h) <= NEAR * tall_h] if len(theirs) else theirs
        if len(ours) >= FEW and len(theirs) >= FEW:
            mid_c, size_c = box((ours - o_c) @ a_c)
            mid_h, size_h = box((theirs - o_h) @ a_h)
            middles_c[k], middles_h[k] = mid_c, mid_h
            scales[k] = np.clip(size_h / size_c, *SCALES)
            fitted_boxes[k] = True
        else:  # (along it by the bones' lengths, across by the boxes of the others)
            len_c, len_h = float(np.linalg.norm(t_c - o_c)), float(np.linalg.norm(t_h - o_h))
            scales[k, 1] = np.clip(len_h / len_c, *SCALES) if len_c > 1e-6 and len_h > 1e-6 else whole
    across = np.median(scales[fitted_boxes][:, [0, 2]]) if fitted_boxes.any() else whole
    scales[~fitted_boxes, 0] = scales[~fitted_boxes, 2] = np.clip(across, *SCALES)
    o_c = np.array(creature.matrix_world.translation, dtype=np.float64)
    o_h = np.array(her.matrix_world.translation, dtype=np.float64)
    laid = lay(points, vi, keys, w, count, origins_c, axes_c, origins_h, axes_h, middles_c, middles_h, scales,
               lambda p: o_h + whole * (p - o_c))
    # her bones' weights: an entry's weight to the bone of hers its bone moves with (two bones on one of hers: summed)
    hers_of = sorted(set(mine.values()))
    h_index = {name: k for k, name in enumerate(hers_of)}
    h_keys = np.array([h_index[mine[fitted[k]]] for k in keys], dtype=np.int64)
    moves = {}
    if len(vi):
        joint = vi * len(hers_of) + h_keys
        uniq, inverse = np.unique(joint, return_inverse=True)
        summed = np.bincount(inverse, weights=w)
        for k, name in enumerate(hers_of):
            sel = (uniq % len(hers_of)) == k
            if sel.any():
                moves[name] = (uniq[sel] // len(hers_of), summed[sel])
    return laid, moves


def _key(ob, creature, her, hers):
    rounded = tuple(round(v, 4) for m in (creature.matrix_world, her.matrix_world, ob.matrix_world) for row in m
                    for v in row)
    return repr((REVISION, ob.name, len(ob.data.vertices), creature.name, her.name, rounded,
                 tuple((m.name, len(m.data.vertices)) for m in hers)))


def copies(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_SWELL) == mask]


def _delete(ob):
    data = ob.data
    bpy.data.objects.remove(ob)
    if data is not None and data.users == 0:
        bpy.data.meshes.remove(data)


def ensure_copy(mask, ob, creature, her, hers, collection):
    """The copy of the creature's mesh `ob` on her armature `her` (points only, made again when what it was worked
    out from changed)."""
    key = _key(ob, creature, her, hers)
    copy = next((c for c in copies(mask) if c.get(P_FOR) == ob.name), None)
    if (copy is not None and copy.get(P_KEY) == key and copy.parent == her
            and len(copy.data.vertices) == len(ob.data.vertices)):
        return copy
    laid, moves = fit_points(ob, creature, her, hers)
    to_her = np.array(her.matrix_world.inverted(), dtype=np.float64)
    local = laid @ to_her[:3, :3].T + to_her[:3, 3]
    me = bpy.data.meshes.new(NAME + " " + ob.name)
    me.vertices.add(len(local))
    me.vertices.foreach_set("co", local.astype(np.float32).ravel())
    me.update()
    if copy is None:
        copy = bpy.data.objects.new(NAME + " " + ob.name, me)
        collection.objects.link(copy)
    else:
        old = copy.data
        copy.data = me
        if old is not None and old.users == 0:
            bpy.data.meshes.remove(old)
        copy.vertex_groups.clear()
        for mod in list(copy.modifiers):
            copy.modifiers.remove(mod)
    copy.parent = her
    copy.parent_type = "OBJECT"
    copy.matrix_parent_inverse = Matrix.Identity(4)
    copy.matrix_basis = Matrix.Identity(4)
    for name, (idx, wts) in moves.items():
        group = copy.vertex_groups.new(name=name)
        whole = wts >= 1.0 - 1e-6
        if whole.any():
            group.add(idx[whole].tolist(), 1.0, "REPLACE")
        for i, wt in zip(idx[~whole].tolist(), wts[~whole].tolist()):
            group.add([i], float(wt), "REPLACE")
    mod = copy.modifiers.new("Armature", "ARMATURE")
    mod.object = her
    mod.use_vertex_groups, mod.use_bone_envelopes = True, False
    like = next((m for h in hers for m in h.modifiers if m.type == "ARMATURE" and m.object == her), None)
    if like is not None:
        mod.use_deform_preserve_volume = like.use_deform_preserve_volume
    copy[P_SWELL], copy[P_FOR], copy[P_KEY] = mask, ob.name, key
    copy.hide_select = True
    copy.hide_render = True
    return copy


def sync(settings, mask, models):
    """The copies the new creature's meshes swell out of her from (Swells Out of Her, a creature on a skeleton of its
    own), made or kept: {its mesh's name: copy}; none (and no copies left) otherwise."""
    from . import become

    if mask is None:
        return {}
    arms = become.armatures(mask)
    if not (arms and getattr(settings, "become_swell", False) and settings.become_swell_width > 0.0):
        remove(mask)
        return {}
    arm = arms[0]
    base = next((m for m in models if m.armature is not None and m.armature != arm), None)
    target = next((m for m in models if m.armature == arm), None)
    if base is None or target is None or not base.meshes:
        remove(mask)
        return {}
    collection = mask.users_collection[0] if mask.users_collection else settings.id_data.collection
    out = {}
    for ob in target.meshes:
        if any(m.type == "ARMATURE" and m.object == arm for m in ob.modifiers):
            out[ob.name] = ensure_copy(mask, ob, arm, base.armature, base.meshes, collection)
    for copy in [c for c in copies(mask) if c.get(P_FOR) not in out]:
        _delete(copy)
    return out


def remove(mask):
    for copy in copies(mask):
        _delete(copy)
