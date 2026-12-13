"""Evil eyes (邪眼, 1.37): at the big moment the symbiote's eyes turn a glowing evil colour, spreading out from their
middle, hotter there, then throb. The eyes drawn on the goo coat (Symbiote Eyes) are coloured in the coat's own nodes
(materials._symbiote_face). A creature's own white eyes (Becomes Another Model: they are in its texture) are found
here: on the vertices its head bone and the bones under it move (not its tongue), where its base texture is a bright,
colourless white, in patches of connected vertices; the pair of patches mirrored across its face standing highest, in
the upper half of its head (teeth are many small patches under them, a light skin one big patch with colour in it, a
white emblem on the chest is not on the head). They are coloured by a splice of their own (materials.add_evil_eyes).

(1.38) Evil Eye Light: they light what is round them in their colour, her face, the teeth, the tongue (an emitting
material lights nothing else in EEVEE): a small point lamp a little in front of each, carried by the head bone (its
pose, sized and roaring as it is), as bright as the eyes are turned and throbbing with them."""
import bpy
import numpy as np
from mathutils import Matrix

from . import motion
from . import model as mdl

AFTER = 0.0  # seconds after the big moment the eyes start to turn (as the goo leaves the face: in the push-in) ...
SPREAD = 0.25  # ... spreading from their middle to their edge in this many seconds (the transformation's own: in its
# slow motion it bleeds red through the close-up)
PULSE = (0.25, 1.1)  # then they throb: their glow this much more and less, this many times a second
HOT = (1.0, 0.45, 0.1)  # the middle of an eye hotter: this colour ...
HOT_SHARE = 0.3  # ... mixed in this much at the very middle (more read pink once it glows)
LIGHT = (0.4, 0.65)  # a creature's eye white: its texture brighter than this (0..1, as stored) and than this share of
GREY = 0.25  # the brightest on its head, and no more saturated than this
HEAD_WEIGHT = 0.3  # the vertices its head bone (with the bones under it but its tongue) moves this much or more
TONGUE_WORDS = ("tongue", "舌")
PATCH = (8, 0.3)  # a patch of fewer vertices is no eye, nor one of more than this share of the head's (a light skin)
MIRROR = (0.3, 0.4)  # two patches are a pair of eyes when mirrored across the face to within this share of the distance
# between them (across, and up and down) ...
UPPER = 0.5  # ... standing in the upper half of the head (from the lowest of its vertices to the highest)
MARGIN = 1.15  # an eye's region: its patch's extent from its middle, this many times
_FOUND = {}  # the eyes found on a mesh, keyed by what they depend on
LAMP = "MMD Disperse Evil Light"  # (1.38) the lamps' names
P_LAMP = "mmd_disperse_evil_light"  # ... on each: the mask of its effect
LAMP_POWER = 0.06  # ... watts per square model height at Evil Eye Light 1 and Evil Eye Glow 3.5 ...
LAMP_AHEAD = 0.6  # ... each this many eye distances in front of its eye ...
LAMP_SIZE = 0.02  # ... this big (a share of her height: a smaller one glints in dots on glossy goo) ...
LAMP_REACH = 0.3  # ... lighting nothing farther off than this (a share of her height; EEVEE's custom distance)


def light_threshold(lum, head):
    """How bright a creature's texture must be on its head to be an eye's white (as stored, 0..1)."""
    lum, head = np.asarray(lum), np.asarray(head, dtype=bool)
    return max(LIGHT[0], LIGHT[1] * float(lum[head].max())) if head.any() else 1.0


def linear(value):
    """An sRGB value (as an 8-bit texture stores it) in the linear space the shader sees it in."""
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _patches(light, edges):
    """Connected patches of the vertices flagged in `light` (by `edges` between two of them), largest first."""
    idx = np.flatnonzero(light)
    parent = np.arange(len(light))

    def root(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    if len(edges):
        for a, b in edges[light[edges[:, 0]] & light[edges[:, 1]]]:
            ra, rb = root(int(a)), root(int(b))
            if ra != rb:
                parent[ra] = rb
    groups = {}
    for i in idx:
        groups.setdefault(root(int(i)), []).append(int(i))
    return sorted((np.array(g) for g in groups.values()), key=len, reverse=True)


def eye_patches(co, lum, sat, head, edges):
    """The eyes among a head's bright patches. `co`: (n, 3) rest positions (an MMD model: X across its face, Z up),
    `lum` / `sat`: (n,) its texture's brightness and saturation at each vertex, `head`: (n,) True on the vertices of
    its head, `edges`: (m, 2). Returns [(middle (3,), half extent (3,))], left first: two eyes, one (both in one
    patch across the middle, a visor) or none."""
    co, lum, sat = (np.asarray(a, dtype=np.float64) for a in (co, lum, sat))
    head = np.asarray(head, dtype=bool)
    if not head.any():
        return []
    light = head & (lum >= light_threshold(lum, head)) & (sat <= GREY)
    total = int(head.sum())
    patches = [p for p in _patches(light, np.asarray(edges, dtype=np.int64).reshape(-1, 2))
               if PATCH[0] <= len(p) <= PATCH[1] * total][:8]
    if not patches:
        return []
    middles = [co[p].mean(axis=0) for p in patches]
    zs = co[head, 2]
    upper = zs.min() + UPPER * (zs.max() - zs.min())
    across = float(co[head, 0].mean())
    best = None
    for i in range(len(patches)):
        for j in range(i + 1, len(patches)):
            a, b = middles[i], middles[j]
            apart = abs(a[0] - b[0])
            if apart <= 1e-9 or abs((a[0] - across) + (b[0] - across)) > MIRROR[0] * apart \
                    or abs(a[2] - b[2]) > MIRROR[1] * apart or (a[2] + b[2]) / 2.0 < upper:
                continue
            key = ((a[2] + b[2]) / 2.0, len(patches[i]) + len(patches[j]))
            if best is None or key > best[0]:
                best = (key, (i, j))
    if best is not None:
        chosen = sorted((patches[k] for k in best[1]), key=lambda p: co[p, 0].mean())
    else:
        width = float(co[head, 0].max() - co[head, 0].min())
        if abs(middles[0][0] - across) < 0.15 * width and middles[0][2] >= upper:
            chosen = [patches[0]]
        else:
            return []
    out = []
    for p in chosen:
        middle = co[p].mean(axis=0)
        out.append((middle, np.maximum(np.abs(co[p] - middle).max(axis=0) * MARGIN, 1e-4)))
    return out


def _texture_at_vertices(ob):
    """(brightness, saturation) of the base texture of mesh `ob` at each vertex (the brightest of its corners; -1 and
    1 where none), and the material index it was seen on; None without any texture."""
    from .materials import base_texture_image

    me = ob.data
    if me.uv_layers.active is None or not len(me.loops):
        return None
    loops = np.zeros(len(me.loops), dtype=np.int64)
    me.loops.foreach_get("vertex_index", loops)
    uvs = np.zeros(len(me.loops) * 2, dtype=np.float64)
    me.uv_layers.active.data.foreach_get("uv", uvs)
    uvs = uvs.reshape(-1, 2)
    totals = np.zeros(len(me.polygons), dtype=np.int64)
    indices = np.zeros(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_total", totals)
    me.polygons.foreach_get("material_index", indices)
    of_loop = np.repeat(indices, totals)
    seen = []  # (vertices, brightness, saturation, material index) of each textured material's corners
    images = {}
    for k, mat in enumerate(me.materials):
        image = base_texture_image(mat)
        sel = of_loop == k
        if image is None or not sel.any() or not image.size[0] or not image.size[1] or image.channels < 3:
            continue
        if image.name not in images:
            px = np.zeros(image.size[0] * image.size[1] * image.channels, dtype=np.float32)
            image.pixels.foreach_get(px)
            images[image.name] = px.reshape(image.size[1], image.size[0], image.channels)[:, :, :3]
        px = images[image.name]
        u = np.clip(((uvs[sel, 0] % 1.0) * px.shape[1]).astype(np.int64), 0, px.shape[1] - 1)
        v = np.clip(((uvs[sel, 1] % 1.0) * px.shape[0]).astype(np.int64), 0, px.shape[0] - 1)
        rgb = px[v, u].astype(np.float64)
        top = rgb.max(axis=1)
        seen.append((loops[sel], rgb @ np.array((0.2126, 0.7152, 0.0722)),
                     np.where(top > 1e-6, (top - rgb.min(axis=1)) / np.maximum(top, 1e-6), 0.0),
                     np.full(int(sel.sum()), k, dtype=np.int64)))
    if not seen:
        return None
    verts, bright, grey, mats = (np.concatenate([part[i] for part in seen]) for i in range(4))
    order = np.lexsort((bright, verts))  # (by vertex, then brightness: each vertex's brightest corner last)
    last = order[np.r_[verts[order][1:] != verts[order][:-1], True]]
    lum = np.full(len(me.vertices), -1.0)
    sat = np.ones(len(me.vertices))
    where = np.full(len(me.vertices), -1, dtype=np.int64)
    lum[verts[last]], sat[verts[last]], where[verts[last]] = bright[last], grey[last], mats[last]
    return lum, sat, where


def _head_vertices(ob, arm):
    """True on the vertices of mesh `ob` its head bone and the bones under it (not its tongue) move HEAD_WEIGHT or
    more; None without a head bone."""
    bones = arm.data.bones
    head = next((bones[n] for n in motion.HEAD if n in bones), None)
    if head is None:
        return None
    names = {b.name for b in [head] + list(head.children_recursive)
             if not any(word in b.name.lower() for word in TONGUE_WORDS)}
    groups = {g.index for g in ob.vertex_groups if g.name in names}
    if not groups:
        return None
    weight = np.zeros(len(ob.data.vertices))
    for v in ob.data.vertices:
        for g in v.groups:
            if g.group in groups:
                weight[v.index] += g.weight
    return weight >= HEAD_WEIGHT


def creature_eyes(ob):
    """The white eyes of mesh `ob` of a creature (its rest pose, object space): ([(middle, half extent)], the indices
    of the materials they are on, how bright its texture is there at least (linear, as the shader sees it)); ([], [],
    1.0) when none are found. Kept until the mesh or its textures change."""
    from .materials import base_texture_image

    me = ob.data
    arm = mdl.find_armature(ob)
    images = tuple((m.name if m else "", getattr(base_texture_image(m), "name", "")) for m in me.materials)
    key = (ob.name, len(me.vertices), len(me.polygons), images, arm.name if arm is not None else "")
    if key in _FOUND:
        return _FOUND[key]
    found = ([], [], 1.0)
    head = _head_vertices(ob, arm) if arm is not None else None
    texture = _texture_at_vertices(ob) if head is not None and head.any() else None
    if texture is not None:
        lum, sat, where = texture
        head = head & (lum >= 0.0)
        co = np.zeros(len(me.vertices) * 3, dtype=np.float64)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        edges = np.zeros(len(me.edges) * 2, dtype=np.int64)
        me.edges.foreach_get("vertices", edges)
        eyes = eye_patches(co, lum, sat, head, edges.reshape(-1, 2))
        if eyes:
            inside = np.zeros(len(me.vertices), dtype=bool)
            for middle, half in eyes:
                inside |= (np.abs(co - middle) <= half).all(axis=1)
            found = (eyes, sorted({int(k) for k in where[inside & (where >= 0)]}),
                     linear(light_threshold(lum, head)))
    _FOUND[key] = found
    return found


def forget():
    _FOUND.clear()


def look(settings, moment):
    """What the materials need to colour the eyes (materials.update_layer / update_evil_eyes): (colour, glow, first
    frame, frames it spreads over, frames a throb), or None (Evil Eyes off, or no big moment at frame `moment`)."""
    if not getattr(settings, "venom_evil_eyes", False) or moment is None or moment < 0:
        return None
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    return (tuple(settings.venom_evil_color), float(settings.venom_evil_glow), float(moment) + AFTER * fps,
            max(SPREAD * fps, 1.0), fps / max(PULSE[1], 1e-3))


def sync(settings, mask, targets, meshes, own, moment):
    """A creature's own eyes coloured (`own`: the new outfit, the meshes `targets`, dances on a skeleton of its own)
    when Evil Eyes is on and there is a big moment at frame `moment`; taken off every other material of the effect's
    `meshes`."""
    from . import materials

    wanted = look(settings, moment) if own else None
    done = set()
    for ob in targets if wanted is not None else ():
        eyes, indices, light = creature_eyes(ob)
        for k in indices if eyes else ():
            mat = ob.data.materials[k] if k < len(ob.data.materials) else None
            if mat is None or mat.node_tree is None or mat.name in done:
                continue
            materials.add_evil_eyes(mat)
            materials.update_evil_eyes(mat, eyes, light, wanted, mask)
            done.add(mat.name)
    remove(meshes, keep=done)


def remove(meshes, keep=()):
    from . import materials

    for ob in meshes:
        for slot in ob.material_slots if ob.type == "MESH" else ():
            mat = slot.material
            if mat is not None and mat.name not in keep and mat.get(materials.P_EVIL):
                materials.remove_evil_eyes(mat)


def lamps(mask):
    """(1.38) The lamps of the evil eyes of the effect of `mask`."""
    return [ob for ob in bpy.data.objects if ob.type == "LIGHT" and ob.get(P_LAMP) == mask]


def remove_lamps(mask):
    for ob in lamps(mask):
        data = ob.data
        bpy.data.objects.remove(ob)
        if data is not None and data.users == 0:
            bpy.data.lights.remove(data)


def lamp_power(settings):
    """(1.38) A lamp's most power (watts; before it throbs) as the panel says: Evil Eye Light, Evil Eye Glow, her
    height."""
    height = max(float(settings.size_reference), 1e-3)
    return (LAMP_POWER * max(float(getattr(settings, "venom_evil_light", 0.0)), 0.0)
            * float(settings.venom_evil_glow) / 3.5 * height * height)


def sync_lamps(settings, mask, spots, moment, back=None):
    """(1.38) A lamp in front of each evil eye (`spots`: [(armature, its bone that carries it, world point at rest)]),
    lit as the eyes turn from the big moment at frame `moment` and throbbing with them (the transformation's own
    time), going out as a creature turns back into her (1.42: `back`, become.back_frames); none when Evil Eyes is
    off, Evil Eye Light is 0 or there are no eyes. Returns the lamps."""
    from . import become, clock

    remove_lamps(mask)
    wanted = look(settings, moment) if mask is not None else None
    power = lamp_power(settings)
    if wanted is None or power <= 0.0 or not spots:
        return []
    tint, _glow, start, frames, beat = wanted
    height = max(float(settings.size_reference), 1e-3)
    out = (" * (1 - smoothstep(%.2f, %.2f, frame))" % (back[0], back[0] + become.BACK_GONE * back[1])
           if back is not None else "")
    collection = mask.users_collection[0] if mask.users_collection else settings.id_data.collection
    made = []
    for k, (arm, bone_name, point) in enumerate(spots):
        data = bpy.data.lights.new("%s %d" % (LAMP, k + 1), "POINT")
        data.color = tuple(tint)[:3]
        data.shadow_soft_size = LAMP_SIZE * height
        data.use_shadow = False  # (inside the brow it would light nothing; it lights the inside of the mouth too)
        cycles = getattr(data, "cycles", None)
        if cycles is not None and hasattr(cycles, "cast_shadow"):
            cycles.cast_shadow = False
        if hasattr(data, "use_custom_distance"):
            data.use_custom_distance = True
            data.cutoff_distance = LAMP_REACH * height
        lamp = bpy.data.objects.new("%s %d" % (LAMP, k + 1), data)
        collection.objects.link(lamp)
        lamp[P_LAMP] = mask
        lamp.hide_select = True
        # carried by the bone as a point of the mesh weighted to it all is: its matrix times its rest one's inverse
        # (a child of a bone sits at the bone's tail)
        bone = arm.data.bones[bone_name]
        rest = arm.matrix_world @ bone.matrix_local @ Matrix.Translation((0.0, bone.length, 0.0))
        lamp.parent = arm
        lamp.parent_type = "BONE"
        lamp.parent_bone = bone_name
        lamp.matrix_parent_inverse = rest.inverted()
        lamp.matrix_basis = Matrix.Translation(point)
        clock.drive(data, "energy", "%.5f * smoothstep(%.2f, %.2f, frame) * (1 + %.3f * sin(6.28319 * (frame - %.2f)"
                    " / %.3f))%s" % (power, start, start + frames, PULSE[0], start, max(beat, 1e-3), out), mask)
        made.append(lamp)
    return made
