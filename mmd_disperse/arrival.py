"""Arrival field: how far the transformation front travels before it reaches each vertex.

The node trees compare this distance with the radius of the mask empty, so every path is driven by the
same keyframed mask. SPHERE is measured live by the node tree (distance to the mask). The other paths are
computed once at build time on the rest pose and stored in the 'disperse_arrival' point attribute:

* SURFACE - shortest paths through a voxelised copy of both outfits, so the wave flows over the body
  (around the torso, down the arms) instead of jumping through the air. Voxels instead of mesh edges
  because MMD meshes are thousands of disconnected pieces: PMX splits the vertices at every UV seam.
* UP / DOWN and the sideways sweeps - a flat front crossing the body along one of the model's axes (from the feet up,
  from the head down, across from one side to the other, from the front to the back ...).
* SPIRAL - the front winds up around the body: something circling it once per pitch changes, at each height, the
  part it passes over (Cinderella's sparkles spiralling up).
* MIDDLE - two flat fronts set off from the waist, one up and one down (Danny Phantom's two rings).
* GARMENTS - one garment (a material of the new outfit) after the other, each swept over in its own turn, like an idol
  anime's card-by-card outfit change; the old outfit goes where the new garment over it comes.
* HAND - where the dancing hands sweep over the body (sampling.py), filled in from there over the rest of it.
* PICTURE - where a front on the picture passes over the body as the camera sees it (sampling.py), likewise.
* SPOTLIGHT, SPRAY, MOTION - where a follow spot's light falls, where the spray from the palms coats the body, which
  parts have moved far enough (sampling.py), likewise.
* SLICES - the body cut into bands at the neck, the waist and the knees, band by band in turn: a quick wipe across it
  takes the old outfit away and the new one comes half a turn later, so the background shows between (切片拼装).
* PARTS (1.39) - body part by body part: the feet, the shins, the thighs, the hips, the belly, the chest, the upper arms,
  the forearms, the hands, the neck, the head, each vertex going with the part of the bone that moves it most, one part
  after the other with a pause between (from the feet up, from the head down, or the hands and feet first), so pieces
  of armour flying in click on in turns (迷你装甲展开: Iron Man's suitcase suit, a Kamen Rider's armour).
"""

import itertools
import math
import random

import numpy as np
from mathutils import Matrix, Vector

from .model import rest_points_world
from .node_groups import ATTR_ARRIVAL

# Flat sweeps: the direction the front moves in, in the model's own axes (MMD models face -Y, so from the front the
# camera sees their right hand on the left of the picture, at -X).
SWEEPS = {"UP": (0.0, 0.0, 1.0), "DOWN": (0.0, 0.0, -1.0), "LEFT_RIGHT": (1.0, 0.0, 0.0),
          "RIGHT_LEFT": (-1.0, 0.0, 0.0), "FRONT_BACK": (0.0, 1.0, 0.0), "BACK_FRONT": (0.0, -1.0, 0.0),
          "PRINT": (0.0, 0.0, 1.0)}  # (1.14: up in whole layers, printer.py)
PATHS = ("SPHERE", "SURFACE", "SPIRAL", "MIDDLE", "GARMENTS", "HAND", "PICTURE", "SPOTLIGHT", "SPRAY",
         "MOTION", "SLICES", "PARTS") + tuple(SWEEPS)
# paths whose front has a decoration (rings.py) and a layout: the sweeps, the spiral and the two fronts from the waist
LAID_OUT = tuple(SWEEPS) + ("SPIRAL", "MIDDLE")
CELLS_PER_HEIGHT = 96
WAIST_BONES = ("下半身", "LowerBody", "lower body", "Hips", "hips", "pelvis")
WAIST_SHARE = 0.53  # height of the waist up the body when there is no lower-body bone
GARMENT_GAP = 0.12  # pause between two garments, in garment sweeps
NECK_BONES = ("首", "neck", "Neck", "J_Bip_C_Neck")
KNEE_BONES = (("ひざ.L", "左ひざ", "knee.L", "Knee_L", "LeftLeg", "J_Bip_L_LowerLeg"),
              ("ひざ.R", "右ひざ", "knee.R", "Knee_R", "RightLeg", "J_Bip_R_LowerLeg"))
SLICE_SHARES = (0.28, WAIST_SHARE, 0.86)  # without the bones: the knees, the waist and the neck this far up the body
SLICE_WIPE = 0.6  # a band's wipe across it takes this share of its turn ...
SLICE_GAP = 0.5  # ... and the new outfit comes this share of a turn after the old one went
SLICE_ORDER = (2, 0, 3, 1)  # the random order: the turn of the band under the knees, to the thighs, the body, the head
MAX_GARMENTS = 6  # small materials (buttons, trims) go with the garment nearest to them
MIN_GARMENT = 0.04  # ... below this share of the outfit's area
# 1.39, body part by body part (PARTS): the parts in the order of the hands and feet first (LIMBS), each with the
# fragments of bone names (MMD, mmd_tools, other rigs; the side and a twist's "D" taken off, lower case) that make a bone
# one of it, tested in this order (足首 is a foot before it is a 首, 上半身2 the chest before it is the belly)
PART_RULES = (
    ("FEET", ("つま先", "足首", "足先", "toe", "ankle", "foot")),
    ("HANDS", ("手首", "親指", "人指", "人差指", "中指", "薬指", "小指", "thumb", "index", "middle", "ring", "pinky",
               "little", "finger", "hand", "wrist")),
    ("SHINS", ("ひざ", "膝", "knee", "calf", "shin", "lowerleg")),
    ("FOREARMS", ("ひじ", "肘", "手捩", "elbow", "forearm", "lowerarm")),
    ("THIGHS", ("足", "leg", "thigh", "upperleg")),
    ("UPPER_ARMS", ("腕", "肩", "shoulder", "upperarm", "arm", "clavicle")),
    ("HIPS", ("下半身", "腰", "スカート", "hip", "pelvis", "skirt", "waist")),
    ("CHEST", ("上半身2", "上半身3", "胸", "おっぱい", "chest", "bust", "breast", "upper body2", "upperbody2")),
    ("BELLY", ("上半身", "spine", "upper body", "upperbody", "abdomen")),
    ("NECK", ("首", "neck")),
    ("HEAD", ("頭", "髪", "目", "舌", "あご", "head", "hair", "eye", "jaw", "tongue", "face")),
)
# the hands and feet first, then the forearms and shins, the upper arms and thighs, the hips, the belly, the chest, the
# neck and the head last (a Symphogear's armour forming on her limbs)
PART_LIMBS = {"FEET": 0, "HANDS": 0, "SHINS": 1, "FOREARMS": 1, "THIGHS": 2, "UPPER_ARMS": 2, "HIPS": 3, "BELLY": 4,
              "CHEST": 5, "NECK": 6, "HEAD": 7}
PART_SLOT = 0.16  # the front's way per part (a share of the model height) ...
PART_SPREAD = 0.35  # ... of which the part's own pieces take this share (from its bottom up, or top down), then a pause

# Extra start points for "hands and feet" (mmd_tools names first, then the original PMX / other rigs).
LIMB_BONES = (
    ("手首.L", "左手首", "wrist.L", "Wrist_L", "LeftHand", "hand.L"),
    ("手首.R", "右手首", "wrist.R", "Wrist_R", "RightHand", "hand.R"),
    ("足首.L", "左足首", "ankle.L", "Ankle_L", "LeftFoot", "foot.L"),
    ("足首.R", "右足首", "ankle.R", "Ankle_R", "RightFoot", "foot.R"),
)

_MOVES = [m for m in itertools.product((-1, 0, 1), repeat=3) if m != (0, 0, 0)]


def limb_points(armature):
    """Rest-pose world positions of both wrists and ankles (bones that are missing are skipped)."""
    if armature is None:
        return []
    bones = armature.data.bones
    points = []
    for names in LIMB_BONES:
        bone = next((bones[n] for n in names if n in bones), None)
        if bone is not None:
            points.append(armature.matrix_world @ bone.head_local)
    return points


def _triangles(ob):
    me = ob.data
    if hasattr(me, "calc_loop_triangles"):
        me.calc_loop_triangles()
    tris = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tris)
    return tris.reshape(-1, 3)


def _surface_samples(points, tris, step):
    """Extra points on triangles longer than a voxel, so the voxelised surface has no holes."""
    a, b, c = points[tris[:, 0]], points[tris[:, 1]], points[tris[:, 2]]
    longest = np.maximum(np.maximum(np.linalg.norm(a - b, axis=1), np.linalg.norm(b - c, axis=1)),
                         np.linalg.norm(c - a, axis=1))
    splits = np.clip(np.ceil(longest / step).astype(np.int64), 1, 64)
    samples = []
    for k in np.unique(splits[splits > 1]):
        sel = splits == k
        i, j = np.meshgrid(np.arange(k + 1), np.arange(k + 1), indexing="ij")
        keep = (i + j) <= k
        u = (i[keep] / k)[None, :, None]
        v = (j[keep] / k)[None, :, None]
        samples.append((a[sel][:, None] * (1.0 - u - v) + b[sel][:, None] * u + c[sel][:, None] * v).reshape(-1, 3))
    return samples


def _slices(move):
    """(to, frm) so that grid[to] is the neighbour `move` away from grid[frm]."""
    to, frm = [], []
    for m in move:
        if m > 0:
            to.append(slice(m, None))
            frm.append(slice(None, -m))
        elif m < 0:
            to.append(slice(None, m))
            frm.append(slice(-m, None))
        else:
            to.append(slice(None))
            frm.append(slice(None))
    return tuple(to), tuple(frm)


def _relax(dist, blocked, step):
    """Shortest paths over the voxel grid (26 neighbours), in place. `blocked` is +inf where paths may not go."""
    moves = [_slices(m) + (np.float32(step * math.sqrt(sum(v * v for v in m))),) for m in _MOVES]
    sweeps = 0
    while True:
        sweeps += 1
        before = dist.copy()
        for to, frm, length in moves:
            reach = dist[frm] + blocked[to]
            reach += length
            np.minimum(dist[to], reach, out=dist[to])
        if np.array_equal(before, dist):
            return sweeps


def _sample(dist, origin, step, points):
    """Trilinear interpolation of the voxel distances at `points`, ignoring voxels that were never reached."""
    grid = (points - origin) / step - 0.5
    base = np.clip(np.floor(grid).astype(np.int64), 0, np.array(dist.shape) - 2)
    frac = np.clip(grid - base, 0.0, 1.0)
    total = np.zeros(len(points))
    weight = np.zeros(len(points))
    for corner in itertools.product((0, 1), repeat=3):
        w = np.ones(len(points))
        for axis, c in enumerate(corner):
            w *= frac[:, axis] if c else 1.0 - frac[:, axis]
        value = dist[base[:, 0] + corner[0], base[:, 1] + corner[1], base[:, 2] + corner[2]]
        ok = np.isfinite(value)
        total += np.where(ok, value, 0.0) * w
        weight += np.where(ok, w, 0.0)
    return total / np.maximum(weight, 1e-12)


def _voxelize(point_sets, tri_sets, height):
    """(voxels on the surface of both outfits, grid origin, voxel size): the body as a grid the paths run through."""
    step = height / CELLS_PER_HEIGHT
    every = list(point_sets)
    for points, tris in zip(point_sets, tri_sets):
        every += _surface_samples(points, tris, step)
    every = np.concatenate(every)
    origin = every.min(axis=0) - 2.0 * step
    dims = tuple(int(n) for n in np.ceil((every.max(axis=0) + 2.0 * step - origin) / step) + 1)

    voxels = np.zeros(dims, dtype=bool)
    idx = np.floor((every - origin) / step).astype(np.int64)
    voxels[idx[:, 0], idx[:, 1], idx[:, 2]] = True
    # Grow by one voxel: closes small gaps (clothes floating over the skin, accessories).
    grown = voxels.copy()
    for move in _MOVES:
        to, frm = _slices(move)
        grown[to] |= voxels[frm]
    return grown, origin, step


def _spread(dist, voxels, origin, step, point_sets):
    """Run the distances started in `dist` over the body (and through the air to pieces that do not touch it), then
    read them at every point set."""
    _relax(dist, np.where(voxels, 0.0, np.inf).astype(np.float32), step)
    lost = voxels & ~np.isfinite(dist)
    if lost.any():  # pieces that do not touch the body (floating accessories): reach them through the air
        air = dist.copy()
        _relax(air, np.zeros(dist.shape, dtype=np.float32), step)
        dist[lost] = air[lost]
    return [_sample(dist, origin, step, points) for points in point_sets]


def surface_distances(point_sets, tri_sets, seeds, height, delays=None):
    """Distance along the body from the nearest seed, for each point set (world units). With `delays` (one per seed)
    a seed sets off that much later: the front is where the first one to get there has come to."""
    voxels, origin, step = _voxelize(point_sets, tri_sets, height)
    # Seeds usually sit inside the body (bones): start from the surface nearest to each of them.
    dist = np.full(voxels.shape, np.inf, dtype=np.float32)
    cells = np.argwhere(voxels)
    centers = origin + (cells + 0.5) * step
    for k, seed in enumerate(seeds):
        d = np.linalg.norm(centers - np.asarray(seed, dtype=np.float64), axis=1)
        near = d <= d.min() + 2.5 * step
        c = cells[near]
        late = float(delays[k]) if delays is not None else 0.0
        dist[c[:, 0], c[:, 1], c[:, 2]] = np.minimum(dist[c[:, 0], c[:, 1], c[:, 2]],
                                                     (d[near] - d.min() + late).astype(np.float32))
    return _spread(dist, voxels, origin, step, point_sets)


def surface_fill(point_sets, tri_sets, known, height):
    """The distances `known` at some points (np.inf where not, one array per point set) carried on over the body to the
    rest of it: a point gets the smallest known distance plus how far along the body it is from there. The known
    points keep theirs."""
    voxels, origin, step = _voxelize(point_sets, tri_sets, height)
    dist = np.full(voxels.shape, np.inf, dtype=np.float32)
    for points, values in zip(point_sets, known):
        ok = np.isfinite(values)
        if ok.any():
            idx = np.floor((points[ok] - origin) / step).astype(np.int64)
            np.minimum.at(dist, (idx[:, 0], idx[:, 1], idx[:, 2]), values[ok].astype(np.float32))
    filled = _spread(dist, voxels, origin, step, point_sets)
    return [np.where(np.isfinite(values), values, out) for values, out in zip(known, filled)]


def axes(frame, path):
    """World (axis, u, v) of a sweep or the spiral: the direction the front moves in and two directions across it, a
    right-handed set (u, v, axis). For the upward sweep and the spiral u points at the model's front and v at its left,
    so angles around the body start in front of it and turn left (counter-clockwise from above). `frame` is the model's
    rotation (3x3)."""
    axis = (frame @ Vector(SWEEPS.get(path, (0.0, 0.0, 1.0)))).normalized()
    up = (frame @ Vector((0.0, 0.0, 1.0))).normalized()
    front = (frame @ Vector((0.0, -1.0, 0.0))).normalized()
    u = front if abs(axis.dot(up)) > 0.5 else up  # across a sideways sweep: up the body
    u = (u - axis * u.dot(axis)).normalized()
    return axis, u, axis.cross(u)


def sweep_distances(point_sets, axis):
    """Distance along `axis` from the point set's first point the front reaches, for each point set."""
    axis = np.asarray(axis, dtype=np.float64)
    proj = [p @ axis for p in point_sets]
    lo = min(float(v.min()) for v in proj)
    return [v - lo for v in proj]


def spiral_distances(point_sets, frame, pitch):
    """The front winding up around the body: at each height a point changes when the thing circling the body (once
    per `pitch`, starting in front) passes over it, on the turn that reaches that height:
    d = h + pitch * (1 - frac(h / pitch - angle / 2pi)), h the height above the lowest point."""
    axis, u, v = (np.asarray(a, dtype=np.float64) for a in axes(frame, "SPIRAL"))
    every = np.concatenate(point_sets)
    centre = (every.min(axis=0) + every.max(axis=0)) / 2.0
    low = float((every @ axis).min())
    pitch = max(float(pitch), 1e-6)
    out = []
    for p in point_sets:
        rel = p - centre
        h = p @ axis - low
        angle = np.mod(np.arctan2(rel @ v, rel @ u), 2.0 * math.pi)
        turn = h / pitch - angle / (2.0 * math.pi)
        out.append(h + pitch * (1.0 - (turn - np.floor(turn))))
    return out


def waist_level(point_sets, axis, armature=None):
    """How far up `axis` the waist is (world units): the lower body bone's rest position, or a share of the body."""
    a = np.asarray(axis, dtype=np.float64)
    bones = armature.data.bones if armature is not None else {}
    bone = next((bones[n] for n in WAIST_BONES if n in bones), None)
    if bone is not None:
        return float(np.dot(np.asarray(armature.matrix_world @ bone.head_local), a))
    along = np.concatenate([p @ a for p in point_sets])
    return float(along.min() + WAIST_SHARE * (along.max() - along.min()))


def _bone_level(armature, names, axis):
    bones = armature.data.bones if armature is not None else {}
    bone = next((bones[n] for n in names if n in bones), None)
    if bone is None:
        return None
    return float(np.dot(np.asarray(armature.matrix_world @ bone.head_local), axis))


def slice_distances(point_sets, roles, frame, armature, height, order="RANDOM"):
    """Sliced (切片拼装): the body cut into four bands at the knees, the waist and the neck (rest pose, the bones or
    shares of the body); band after band (in a fixed random order, from the top or from the feet) a quick wipe across
    it, every other one the other way, takes the old outfit away, and the new one (role TARGET) comes SLICE_GAP of a
    turn later, so the background shows between them. A band's turn is a quarter of the body height of the front's
    way."""
    up = np.asarray((frame @ Vector((0.0, 0.0, 1.0))).normalized(), dtype=np.float64)
    side = np.asarray((frame @ Vector((1.0, 0.0, 0.0))).normalized(), dtype=np.float64)
    every = np.concatenate(point_sets)
    rise = every @ up
    lo, hi = float(rise.min()), float(rise.max())
    across = every @ side
    left, right = float(across.min()), float(across.max())
    levels = []
    for names, share in zip((None, WAIST_BONES, NECK_BONES), SLICE_SHARES):
        if names is None:  # (the knees: both of them)
            found = [_bone_level(armature, n, up) for n in KNEE_BONES]
            found = [f for f in found if f is not None]
            level = sum(found) / len(found) if found else None
        else:
            level = _bone_level(armature, names, up)
        levels.append(level if level is not None and lo < level < hi else lo + share * (hi - lo))
    levels = sorted(levels)
    turns = {"DOWN": (3, 2, 1, 0), "UP": (0, 1, 2, 3)}.get(order, SLICE_ORDER)
    turn = max(height, 1e-6) / 4.0
    out = []
    for points, role in zip(point_sets, roles or ["BASE"] * len(point_sets)):
        band = np.searchsorted(np.asarray(levels), points @ up)  # 0 under the knees .. 3 over the neck
        k = np.asarray(turns)[band]
        x = (points @ side - left) / max(right - left, 1e-6)
        x = np.where(k % 2 == 0, x, 1.0 - x)
        out.append(turn * (k + SLICE_WIPE * x + (SLICE_GAP if role == "TARGET" else 0.0)))
    return out


def middle_distances(point_sets, axis, waist):
    """Two flat fronts set off from the waist, one up the body and one down: the distance from the waist."""
    a = np.asarray(axis, dtype=np.float64)
    return [np.abs(p @ a - waist) for p in point_sets]


def _face_data(ob):
    """(material index, world area, world centre) of every face and, per face corner, its face and its vertex."""
    me = ob.data
    n = len(me.polygons)
    index = np.zeros(n, dtype=np.int32)
    me.polygons.foreach_get("material_index", index)
    area = np.zeros(n, dtype=np.float32)
    me.polygons.foreach_get("area", area)
    centre = np.zeros(n * 3, dtype=np.float32)
    me.polygons.foreach_get("center", centre)
    total = np.zeros(n, dtype=np.int32)
    me.polygons.foreach_get("loop_total", total)
    corner_vertex = np.zeros(len(me.loops), dtype=np.int32)
    me.loops.foreach_get("vertex_index", corner_vertex)
    mw = np.array(ob.matrix_world, dtype=np.float64)
    s = ob.matrix_world.to_scale()
    world_area = area.astype(np.float64) * abs(s.x * s.y * s.z) ** (2.0 / 3.0)
    world_centre = centre.reshape(-1, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
    return index, world_area, world_centre, np.repeat(np.arange(n), total), corner_vertex


def _garments(faces, keys, axis):
    """The new outfit's garments: its materials (by name, over all its meshes), small ones joined to the nearest
    bigger one, at most MAX_GARMENTS. Each is a dict: names, area, centre, lowest and highest point along `axis`."""
    found = {}
    for (index, area, centre, _face, _vertex), names in zip(faces, keys):
        for k, name in enumerate(names):
            if name is None:
                continue
            pick = index == k
            if not pick.any():
                continue
            g = found.setdefault(name, {"names": {name}, "area": 0.0, "moment": np.zeros(3), "lo": np.inf,
                                        "hi": -np.inf})
            g["area"] += float(area[pick].sum())
            g["moment"] += (centre[pick] * area[pick, None]).sum(axis=0)
            h = centre[pick] @ axis
            g["lo"], g["hi"] = min(g["lo"], float(h.min())), max(g["hi"], float(h.max()))
    groups = [g for g in found.values() if g["area"] > 0.0]
    for g in groups:
        g["centre"] = g.pop("moment") / g["area"]
    total = sum(g["area"] for g in groups)
    while len(groups) > 1:
        small = min(groups, key=lambda g: g["area"])
        if len(groups) <= MAX_GARMENTS and small["area"] >= MIN_GARMENT * total:
            break
        others = [g for g in groups if g is not small]
        near = min(others, key=lambda g: float(np.linalg.norm(g["centre"] - small["centre"])))
        joined = near["area"] + small["area"]
        near["centre"] = (near["centre"] * near["area"] + small["centre"] * small["area"]) / joined
        near["area"] = joined
        near["lo"], near["hi"] = min(near["lo"], small["lo"]), max(near["hi"], small["hi"])
        near["names"] |= small["names"]
        groups.remove(small)
    return groups


def garment_distances(meshes, roles, keys, axis, height, order="DOWN"):
    """One garment after the other: each material of the new outfit (`keys`: per mesh, the material names of its slots,
    None for the parts locked to the old model) in its own turn, a sweep over it from its top down (from its bottom up
    for the order UP) that takes a body height of the front; the garments go from the top of the body down (DOWN), from
    the feet up (UP) or in a random order. The old outfit goes where the new garment nearest to it comes. With no new
    outfit the old outfit's own materials take their turns."""
    from mathutils.kdtree import KDTree

    a = np.asarray(axis, dtype=np.float64)
    points = [rest_points_world(ob) for ob in meshes]
    lead = [i for i, r in enumerate(roles) if r == "TARGET"] or list(range(len(meshes)))
    faces = [_face_data(meshes[i]) for i in lead]
    groups = _garments(faces, [keys[i] for i in lead], a)
    if not groups:
        return sweep_distances(points, -a)
    if order == "RANDOM":
        random.Random(len(groups) * 7919 + int(sum(g["area"] for g in groups) * 1000.0)).shuffle(groups)
    else:
        groups.sort(key=lambda g: (g["lo"] + g["hi"]) / 2.0, reverse=order != "UP")
    slot = 0.6 * height
    rank = {}
    for k, g in enumerate(groups):
        for name in g["names"]:
            rank[name] = k
    out = [np.full(len(p), np.inf) for p in points]
    for i, (index, _area, _centre, face, vertex) in zip(lead, faces):
        names = keys[i]
        h = points[i][vertex] @ a
        k = np.array([rank.get(n, -1) if n is not None else -1 for n in names] or [-1])[np.clip(index[face], 0, max(
            len(names) - 1, 0))]
        ok = k >= 0
        lo = np.array([g["lo"] for g in groups])[np.maximum(k, 0)]
        hi = np.array([g["hi"] for g in groups])[np.maximum(k, 0)]
        local = np.clip((h - lo) / np.maximum(hi - lo, 1e-6), 0.0, 1.0)
        local = local if order == "UP" else 1.0 - local
        d = k * slot * (1.0 + GARMENT_GAP) + slot * local
        np.minimum.at(out[i], vertex[ok], d[ok])
    # Everything else (the old outfit, locked parts, loose vertices) goes with the nearest point of a garment.
    known = [(i, np.nonzero(np.isfinite(out[i]))[0]) for i in lead]
    count = sum(len(v) for _i, v in known)
    if count == 0:
        return sweep_distances(points, -a)
    tree = KDTree(count)
    values = np.empty(count)
    n = 0
    for i, idx in known:
        for j in idx:
            tree.insert(points[i][j], n)
            values[n] = out[i][j]
            n += 1
    tree.balance()
    for i, p in enumerate(points):
        for j in np.nonzero(~np.isfinite(out[i]))[0]:
            out[i][j] = values[tree.find(p[j])[1]]
    return out


def _bare(name):
    """A bone's name without its side (.L, _R, 左, 右 ...) and a twist bone's "D" (足D, ひざD), lower case."""
    n = name.strip()
    for mark in (".L", ".R", "_L", "_R", ".l", ".r", "_l", "_r"):
        if n.endswith(mark):
            n = n[:-len(mark)]
    for mark in ("左", "右", "Left", "Right", "left", "right", "L_", "R_"):
        if n.startswith(mark):
            n = n[len(mark):]
    if len(n) > 1 and n[-1] in "DＤ" and ord(n[-2]) > 127:  # (足D, ひざD, 足首D: the leg's deforming twins)
        n = n[:-1]
    return n.lower()


def bone_part(name):
    """The body part (PART_RULES) a bone of this name is in, None when the name says nothing."""
    n = _bare(name)
    for part, fragments in PART_RULES:
        if any(f in n for f in fragments):
            return part
    return None


def _bone_parts(armature):
    """{bone name: body part} for the bones of `armature`, a bone whose name says nothing taking its nearest parent's."""
    out = {}
    if armature is None:
        return out
    for bone in armature.data.bones:
        b, part = bone, None
        while b is not None and part is None:
            part = bone_part(b.name)
            b = b.parent
        out[bone.name] = part
    return out


def vertex_parts(ob):
    """The body part of each vertex of mesh `ob`: the part of the bone that weighs on it most (its own armature's), None
    for a vertex no bone moves."""
    arm = ob.find_armature()
    parts = _bone_parts(arm)
    names = [g.name for g in ob.vertex_groups]
    deform = {b.name for b in arm.data.bones if b.use_deform} if arm is not None else set()
    group_part = [parts.get(n) if n in deform else None for n in names]
    out = [None] * len(ob.data.vertices)
    for v in ob.data.vertices:
        best, part = 0.0, None
        for g in v.groups:
            if g.weight > best and g.group < len(group_part) and group_part[g.group] is not None:
                best, part = g.weight, group_part[g.group]
        out[v.index] = part
    return out


def part_distances(meshes, height, order="UP", turns=None):
    """Body part by body part (PARTS, 1.39): every vertex in the turn of its part (vertex_parts), the parts in turn from
    the feet up (by how high each is in the rest pose), from the head down, or the hands and feet first (LIMBS), each
    part's turn PART_SLOT of the model height of the front's way: its own vertices across PART_SPREAD of it (from its
    bottom up, from its top down going down), a pause after. A vertex no bone moves goes with the nearest one that
    has a part; with none at all, a sweep up. `turns` (1.50, a dict) is filled with {part: its turn, from 0}."""
    from mathutils.kdtree import KDTree

    points = [rest_points_world(ob) for ob in meshes]
    if not points or sum(len(p) for p in points) == 0:
        return points
    parts = [vertex_parts(ob) for ob in meshes]
    heights = {}
    for p, labels in zip(points, parts):
        for z, label in zip(p[:, 2], labels):
            if label is not None:
                heights.setdefault(label, []).append(float(z))
    if not heights:
        return sweep_distances(points, (0.0, 0.0, 1.0))
    span = {label: (min(zs), max(zs), sum(zs) / len(zs)) for label, zs in heights.items()}
    if order == "LIMBS":
        rank = {label: PART_LIMBS.get(label, 0) for label in span}
    else:
        ranked = sorted(span, key=lambda label: span[label][2], reverse=order == "DOWN")
        rank = {label: k for k, label in enumerate(ranked)}
    used = sorted(set(rank.values()))
    turn = {label: used.index(rank[label]) for label in span}
    if turns is not None:
        turns.update(turn)
    slot = PART_SLOT * max(height, 1e-6)
    out = []
    for p, labels in zip(points, parts):
        d = np.full(len(p), np.inf)
        for j, label in enumerate(labels):
            if label is None:
                continue
            lo, hi, _mean = span[label]
            local = (p[j, 2] - lo) / max(hi - lo, 1e-6)
            if order == "DOWN":
                local = 1.0 - local
            d[j] = turn[label] * slot + PART_SPREAD * slot * min(max(local, 0.0), 1.0)
        out.append(d)
    known = [(i, np.nonzero(np.isfinite(d))[0]) for i, d in enumerate(out)]
    count = sum(len(idx) for _i, idx in known)
    missing = any(not np.isfinite(d).all() for d in out)
    if missing and count:
        tree = KDTree(count)
        values = np.empty(count)
        n = 0
        for i, idx in known:
            for j in idx:
                tree.insert(points[i][j], n)
                values[n] = out[i][j]
                n += 1
        tree.balance()
        for i, p in enumerate(points):
            for j in np.nonzero(~np.isfinite(out[i]))[0]:
                out[i][j] = values[tree.find(p[j])[1]]
    return out


# (1.40) One Arm First: her arm (hand, forearm, upper arm, on that side) in the front's first stretch, from the
# fingertips to the shoulder, then the rest of her after a pause (Parasyte's Migi)
ARM_PARTS = ("HANDS", "FOREARMS", "UPPER_ARMS")
ARM_ROOTS = (("腕.L", "左腕", "arm.L", "Arm_L", "LeftArm", "J_Bip_L_UpperArm", "upper_arm.L", "UpperArm_L"),
             ("腕.R", "右腕", "arm.R", "Arm_R", "RightArm", "J_Bip_R_UpperArm", "upper_arm.R", "UpperArm_R"))
LIMB_PAUSE = 0.3  # the rest of her waits this share of the model height of the front's way


def bone_side(name):
    """"L" or "R" from a bone's name (.L, _R, 左, Right ..., J_Bip_L_...), None when it says neither."""
    n = name.strip()
    if n.endswith((".L", "_L", ".l", "_l")) or n.startswith(("左", "Left", "left", "L_")) or "_L_" in n:
        return "L"
    if n.endswith((".R", "_R", ".r", "_r")) or n.startswith(("右", "Right", "right", "R_")) or "_R_" in n:
        return "R"
    return None


def _bone_sides(armature):
    """{bone name: "L" / "R" / None}, a bone whose name says neither taking its nearest parent's."""
    out = {}
    if armature is None:
        return out
    for bone in armature.data.bones:
        b, side = bone, None
        while b is not None and side is None:
            side = bone_side(b.name)
            b = b.parent
        out[bone.name] = side
    return out


def vertex_bones(ob):
    """The deforming bone that weighs most on each vertex of mesh `ob` (None for a vertex no bone moves)."""
    arm = ob.find_armature()
    names = [g.name for g in ob.vertex_groups]
    deform = {b.name for b in arm.data.bones if b.use_deform} if arm is not None else set()
    usable = [n if n in deform else None for n in names]
    out = [None] * len(ob.data.vertices)
    for v in ob.data.vertices:
        best, name = 0.0, None
        for g in v.groups:
            if g.weight > best and g.group < len(usable) and usable[g.group] is not None:
                best, name = g.weight, usable[g.group]
        out[v.index] = name
    return out


def limb_first(meshes, values, side, height):
    """One Arm First (1.40): the points of the arm on `side` ("L" / "R": the hand, forearm and upper arm, sleeves and
    all, by the bone that weighs on each most) in the front's first stretch, from the fingertips to the shoulder (by
    how far each is from the shoulder at rest); the rest of her after a pause of LIMB_PAUSE of the model height, in the
    order `values` had them. `values`: the arrival distances, one array per mesh (world units); returned remapped
    (unchanged when no arm is found)."""
    points = [rest_points_world(ob) for ob in meshes]
    picks, shoulders = [], []
    for ob in meshes:
        arm = ob.find_armature()
        parts, sides = _bone_parts(arm), _bone_sides(arm)
        picks.append(np.array([b is not None and parts.get(b) in ARM_PARTS and sides.get(b) == side
                               for b in vertex_bones(ob)], dtype=bool))
        root = None
        if arm is not None:
            names = ARM_ROOTS[0 if side == "L" else 1]
            bone = next((arm.data.bones[n] for n in names if n in arm.data.bones), None)
            if bone is not None:
                root = np.asarray(arm.matrix_world @ bone.head_local, dtype=np.float64)
        shoulders.append(root)
    if not any(pk.any() for pk in picks):
        return values
    # (a mesh whose armature has no such bone: the arm's highest point)
    for i, (pk, p) in enumerate(zip(picks, points)):
        if shoulders[i] is None and pk.any():
            shoulders[i] = p[pk][np.argmax(p[pk][:, 2])]
    reach = [np.linalg.norm(p - sh, axis=1) if sh is not None else np.zeros(len(p))
             for p, sh in zip(points, shoulders)]
    far = max(float(r[pk].max()) for r, pk in zip(reach, picks) if pk.any())
    rest_low = min((float(v[~pk].min()) for v, pk in zip(values, picks) if (~pk).any()), default=0.0)
    span = far + LIMB_PAUSE * max(height, 1e-6)
    out = []
    for v, r, pk in zip(values, reach, picks):
        nv = np.asarray(v, dtype=np.float64) - rest_low + span
        nv[pk] = far - r[pk]
        out.append(nv)
    return out


def compute(meshes, path, seeds, height, frame=None, pitch=1.0, armature=None, roles=None, keys=None,
            order="DOWN"):
    """Arrival distance of every vertex (rest pose, world units): one array per mesh. `frame` is the model's rotation
    (sweeps and the spiral follow the model's own axes). The waist is found on `armature` (MIDDLE); `roles` and `keys`
    (the meshes' roles and material names) make the garments (GARMENTS)."""
    points = [rest_points_world(ob) for ob in meshes]
    frame = frame if frame is not None else Matrix.Identity(3)
    if path in SWEEPS:
        return sweep_distances(points, axes(frame, path)[0])
    if path == "SPIRAL":
        return spiral_distances(points, frame, pitch)
    if path == "MIDDLE":
        axis = axes(frame, path)[0]
        return middle_distances(points, axis, waist_level(points, axis, armature))
    if path == "GARMENTS":
        return garment_distances(meshes, roles, keys, np.asarray(axes(frame, "UP")[0]), height, order)
    if path == "SLICES":
        return slice_distances(points, roles, frame, armature, height, order)
    if path == "PARTS":  # (1.39: its own order, passed in `order` too)
        return part_distances(meshes, height, order)
    return surface_distances(points, [_triangles(ob) for ob in meshes], seeds, height)


def front_layout(meshes, path, frame, armature=None):
    """Where a sweep or the spiral starts, for the mask and the front's decoration (world units, rest pose): a dict with
    the start centre (on the plane the front starts from, through the middle of the body; the bottom centre for the
    spiral; the waist for the two fronts from there), the axes (axis, u, v), the length the front travels across the
    body ('span') and the body's half size across it along u and v ('half_u', 'half_v'). 'mirror' is 1 when a second
    front goes the other way from the start (MIDDLE), as far as 'span_back'."""
    every = np.concatenate([rest_points_world(ob) for ob in meshes])
    axis, u, v = axes(frame, path)
    lo, hi = every.min(axis=0), every.max(axis=0)
    centre = Vector(((lo + hi) / 2.0).tolist())
    a, uu, vv = (np.asarray(x, dtype=np.float64) for x in (axis, u, v))
    along = every @ a
    level, span, mirror = float(along.min()), float(along.max() - along.min()), 0.0
    span_back = span
    if path == "MIDDLE":
        level = waist_level([every], a, armature)
        span, span_back, mirror = float(along.max()) - level, level - float(along.min()), 1.0
    start = centre + axis * (level - float(np.dot(np.asarray(centre), a)))
    rel = every - np.asarray(centre)
    return {"start": start, "axis": axis, "u": u, "v": v, "span": span, "span_back": span_back, "mirror": mirror,
            "half_u": float(np.abs(rel @ uu).max()), "half_v": float(np.abs(rel @ vv).max())}


def write(ob, values):
    remove(ob)
    attr = ob.data.attributes.new(ATTR_ARRIVAL, "FLOAT", "POINT")
    attr.data.foreach_set("value", np.ascontiguousarray(values, dtype=np.float32))


def remove(ob):
    attr = ob.data.attributes.get(ATTR_ARRIVAL)
    if attr is not None:
        ob.data.attributes.remove(attr)
