"""The photo first (拍立得, 1.16): a cover (cover.py, style POLAROID). A polaroid shows up in her hand, and in it she
is dancing already in the new outfit, small; a little before the big moment it flies at the camera and fills the
picture, the outfits swap behind it, and it tumbles away: the girl in the photo has come to life (the badge and
polaroid transitions of short videos, 「画里先换好」).

The card is ours, parented to the camera like the other lens covers and keyed in its space: held where her palm is on
the picture (as the coverage check saw it, every few frames), then rushing at the lens. On it, the figure: an object
of ours parented to the card carrying cover_nodes' photo group, which takes a twin of each mesh of the new outfit
(the same mesh data posed by its armature only: the whole outfit as it is when complete), moves it from round her
centre bone (an empty following it) onto the photo, small, pressed flat and cut to the photo's edge.

The colour card (色卡变装, 1.51: cover style SWATCH; 陶阿狗君's 「给点颜色瞧瞧」) is the same card in her hand. It flips
over four times: three times it shows a block of colour with its code under it (a chip: an object of ours on the card,
shown from its flip to the next) and all her clothes turn that colour on the same frame (tint.py); the colours are the
three main ones of the new outfit's clothes (picture.outfit_colors, found when the effect is built), a grey among them
replaced by one of the panel's three (card_colors: a black outfit has no colours to show). The fourth time
it shows the photo of her in the new outfit, and the new outfit comes: all at once on that frame, behind the card
flown at the lens like the polaroid, or spreading from the hand that holds it (Card Ends).
"""

import math

import bpy
from mathutils import Vector

from . import materials

IN = 2.2  # seconds before the moment it shows up in her hand ...
FLY = 0.5  # ... it flies at the camera over this long before the moment ...
AWAY = 0.55  # ... and tumbles away over this long after it
HELD = 0.24  # its height in her hand (model heights)
PHOTO = (0.78, 0.78, 0.0, 0.1)  # the photo on the card (a unit wide): its width, height and middle (x, y)
CARD = (1.0, 1.22)  # the card: wide and tall

# (1.51) the colour card
SWATCH_IN = 0.4  # seconds before its first flip it shows up in her hand ...
SWATCH_GAP = 0.5  # ... flipped over every this long without beats (every beat, or every other, with them) ...
SWATCH_FLIP = 0.13  # ... a flip taking this long ...
SWATCH_SHOW = 0.6  # ... the photo showing this long in her hand before the card flies at the lens, or drops ...
SWATCH_AWAY = 0.45  # ... out of the picture in this long
SWATCH_BLANK = (0.82, 0.82, 0.8)  # its block before the first flip: none yet
SWATCH_COLORS = ((0.9, 0.12, 0.3), (1.0, 0.72, 0.12), (0.12, 0.45, 0.95))  # the panel's three colours to begin with
SWATCH_GREY = 0.2  # a colour of the outfit with less colour in it than this (display values: (max - min) / max) is a
# grey: no colour for a colour card ...
SWATCH_APART = 0.45  # ... and one of the panel's stands in for it, this far (display values) from the others on it
# (the panel's pink is 0.37 from a plain red: too close)
CODE = (0.105, -0.45, 0.8)  # a colour's code under its block: how tall, where (y on the card), how wide at most
CHIP_Z = (0.002, 0.004)  # a chip's block and its code lie this far in front of the card
P_SWATCH = "mmd_disperse_swatch"  # on the mask: the card's three colours (9 floats, linear RGB), the new outfit's own
ENDS = ("HAND", "SNAP", "POLAROID")  # Card Ends: the change spreads from her hand, comes at once, or behind the card
PACES = {"BEAT": 1, "TWO": 2}  # Card Flips: on every beat, on every other


def card_mesh(name):
    """The polaroid: a white card a unit wide (X) and CARD[1] tall (Y), facing +Z (the camera), the photo a little
    above its middle (mmdd_photo 1 there), a UV over it."""
    w, h = 0.5 * CARD[0], 0.5 * CARD[1]
    pw, ph, px, py = 0.5 * PHOTO[0], 0.5 * PHOTO[1], PHOTO[2], PHOTO[3]
    verts = [(-w, -h, 0.0), (w, -h, 0.0), (w, h, 0.0), (-w, h, 0.0),
             (px - pw, py - ph, 0.0005), (px + pw, py - ph, 0.0005), (px + pw, py + ph, 0.0005), (px - pw, py + ph,
                                                                                                  0.0005)]
    faces = [(0, 1, 2, 3), (4, 5, 6, 7)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    attr = me.attributes.new("mmdd_photo", "FLOAT", "FACE")
    attr.data.foreach_set("value", [0.0, 1.0])
    layer = me.uv_layers.new(name="UVMap")
    for loop in me.loops:
        x, y, _z = me.vertices[loop.vertex_index].co
        layer.data[loop.index].uv = ((x + w) / (2 * w), (y + h) / (2 * h))
    me.update()
    return me


# --------------------------------------------------------------------------- 1.51: the colour card

def hex_code(color):
    """The code of a colour as it is written on a colour card ("#RRGGBB": the display values of linear `color`)."""
    return "#%02X%02X%02X" % tuple(int(round(255.0 * min(max(v, 0.0), 1.0))) for v in _shown(color))


def code_shape(pts, middle=CODE[1], widest=CODE[2]):
    """The points of a code's glyphs (slot.glyphs, its middle at (0, `middle`)) made narrower when the code is wider
    than `widest`: smaller about its middle, so it stays on the card."""
    if not pts:
        return []
    wide = max(p[0] for p in pts) - min(p[0] for p in pts)
    k = min(1.0, widest / wide) if wide > 1e-9 else 1.0
    return [(x * k, middle + (y - middle) * k) for x, y in pts]


def chip_mesh(name, code=""):
    """A chip of the colour card: a block over the card's photo (the chip object's colour) and, under it, the colour's
    `code` in ink (mmdd_ink 1 on its faces); just the block without one."""
    pw, ph, px, py = 0.5 * PHOTO[0], 0.5 * PHOTO[1], PHOTO[2], PHOTO[3]
    verts = [(px - pw, py - ph, CHIP_Z[0]), (px + pw, py - ph, CHIP_Z[0]), (px + pw, py + ph, CHIP_Z[0]),
             (px - pw, py + ph, CHIP_Z[0])]
    faces = [(0, 1, 2, 3)]
    ink = [0.0]
    if code:
        from .slot import glyphs

        pts, tris = glyphs(code, CODE[0], 0.0, CODE[1])
        verts += [(x, y, CHIP_Z[1]) for x, y in code_shape(pts)]
        faces += [tuple(4 + i for i in t) for t in tris]
        ink += [1.0] * len(tris)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    attr = me.attributes.new("mmdd_ink", "FLOAT", "FACE")
    attr.data.foreach_set("value", ink)
    me.update()
    return me


def swatch_plan(end, pace, moment, start, fps, beat_frames=(), opening=None):
    """When the colour card does what, in frames: "flips", the four frames from which it shows something new (three
    colours, then the photo); "first", it shows up in her hand; "fly", it sets off for the lens (Card Ends: POLAROID;
    else None); "leave", it starts to drop out of the picture (POLAROID: to tumble away); "gone"; "half", the frames
    half a flip takes.

    The fourth flip is where the new outfit comes: the big moment `moment` (SNAP), the frame the change sets off,
    `start` (HAND; the moment without one), or SWATCH_SHOW before the card flies at the lens (POLAROID). The three
    before it are on the beats before it (`beat_frames`; every `pace`-th of them), or SWATCH_GAP (times `pace`) apart
    without three such beats; closer together when the scene starts (`opening`) too soon before it."""
    step = max(int(pace), 1)
    half = max(int(round(0.5 * SWATCH_FLIP * fps)), 2)
    least = 2.0 * half + 1.0  # (a flip is over before the next one starts)
    if end == "POLAROID":
        last = moment - (FLY + SWATCH_SHOW) * fps
    elif end == "HAND" and start is not None:
        last = min(start, moment)
    else:
        last = moment
    last = float(math.ceil(last - 1e-6))
    gap = max(SWATCH_GAP * step * fps, least)
    flips = None
    beat_list = sorted(float(b) for b in beat_frames)
    if len(beat_list) > 1:
        gaps = sorted(b - a for a, b in zip(beat_list, beat_list[1:]))
        beat = gaps[len(gaps) // 2]
        gap = max(beat * step, least)
        before = [b for b in beat_list if b <= last - max((step - 0.5) * beat, least)]
        picked = before[::-1][::step][:3]
        if len(picked) == 3 and all(a - b >= least for a, b in zip(picked, picked[1:])):
            flips = picked[::-1]
    if flips is None:
        flips = [last - (3 - k) * gap for k in range(3)]
    if opening is not None and flips[0] - SWATCH_IN * fps < opening:
        gap = max((last - opening - SWATCH_IN * fps) / 3.0, least)
        flips = [last - (3 - k) * gap for k in range(3)]
    flips = [float(round(f)) for f in flips] + [last]
    for k in (2, 1, 0):
        flips[k] = min(flips[k], flips[k + 1] - least)
    if end == "POLAROID":
        fly, leave, gone = moment - FLY * fps, moment + 1.0, moment + AWAY * fps
    else:
        fly, leave = None, last + SWATCH_SHOW * fps
        gone = leave + SWATCH_AWAY * fps
    return {"flips": flips, "first": float(math.floor(flips[0] - SWATCH_IN * fps)), "fly": fly, "leave": leave,
            "gone": gone, "half": half}


def flip_keys(flips, half):
    """The keys of the card's turn about its upright axis (frame, radians): at each of `flips` it turns away till it
    is seen edge on, half a frame before the flip, and back from the other side, so its face (what is on it changed
    while it was edge on) is the one seen all along; flat again `half` frames after it started turning back."""
    keys = []
    for f in flips:
        keys += [(f - half, 0.0), (f - 0.5, 0.5 * math.pi), (f - 0.49, -0.5 * math.pi), (f + half - 1.0, 0.0)]
    return keys


def plan_for(settings, moment, start, end=None, pace=None):
    """The colour card's plan (swatch_plan) as the panel says (or for the ending `end` and the pace `pace`), for the
    big moment at frame `moment`, the change setting off at frame `start`."""
    from . import beats

    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    return swatch_plan(end or settings.swatch_end, pace or PACES.get(settings.swatch_pace, 1), float(moment), start,
                       fps, beats.beat_frames() if settings.beat_sync else (), float(scene.frame_start))


def _shown(color):
    """The display values of a linear colour."""
    return [12.92 * c if c <= 0.0031308 else 1.055 * c ** (1.0 / 2.4) - 0.055
            for c in (min(max(float(v), 0.0), 1.0) for v in tuple(color)[:3])]


def card_colors(found, own):
    """The card's three colours (linear RGB) from the outfit's own (`found`: three, or None) and the panel's (`own`:
    three). The outfit's are kept where they are colours; a grey among them (SWATCH_GREY: a black suit gives three
    greys) gives way to one of the panel's, the first that is not close (SWATCH_APART) to the ones on the card."""
    own = [tuple(float(v) for v in c) for c in own]
    if not found:
        return own
    out = []
    for color in found:
        shown = _shown(color)
        colourful = max(shown) > 1e-6 and (max(shown) - min(shown)) / max(shown) >= SWATCH_GREY
        out.append(tuple(float(v) for v in color) if colourful else None)
    spare = list(own)
    for k, color in enumerate(out):
        if color is not None:
            continue
        kept = [_shown(c) for c in out if c is not None]
        pick = next((c for c in spare if all(math.dist(_shown(c), other) > SWATCH_APART for other in kept)), spare[0])
        spare.remove(pick)
        out[k] = pick
    return out


def swatch_colors(settings, mask):
    """The card's three colours (linear RGB): the new outfit's own, found when the effect was built (Outfit's
    Colours; its greys replaced by the panel's: card_colors), or the panel's three."""
    own = [tuple(getattr(settings, name)) for name in ("swatch_color_a", "swatch_color_b", "swatch_color_c")]
    found = mask.get(P_SWATCH) if mask is not None and getattr(settings, "swatch_auto", True) else None
    if found is not None and len(found) >= 9:
        return card_colors([tuple(float(v) for v in found[3 * k:3 * k + 3]) for k in range(3)], own)
    return card_colors(None, own)


def find_colors(outfit, patterns=()):
    """The three main colours of the outfit's clothes for the card (9 floats; None without three): of its materials
    that are not her skin, hair or face (by their names) nor locked (`patterns`); of all of them when none is left."""
    from . import picture, vanish
    from .model import material_areas

    pairs = [pair for ob in outfit.meshes for pair in material_areas(ob, patterns)]
    cloth = [(mat, area) for mat, area in pairs if not vanish.is_skin(mat.name)]
    colors = picture.outfit_colors(cloth or pairs, count=3) if (cloth or pairs) else []
    return [float(v) for c in colors[:3] for v in c] if len(colors) >= 3 else None


def card_hand(armature):
    """The hand the card is held in: (the world rest position of its wrist, that bone's name); her right hand, her
    left without one, None without either."""
    from . import motion

    for side in ("R", "L"):
        wrist, _finger = motion._hand(armature, side)
        if wrist is not None:
            return armature.matrix_world @ wrist.bone.head_local, wrist.name
    return None


# --------------------------------------------------------------------------- the card in her hand, the figure on it

def _twin(source, mask, collection):
    """The hidden twin of a mesh of the new outfit: its mesh data, posed by its armature only (a cover piece)."""
    from .cover import NAME, P_COVER, P_KEY, P_KIND, objects

    ob = next((o for o in objects(mask, "PHOTO_TWIN") if o.get(P_KEY) == source.name), None)
    if ob is None or ob.data != source.data:
        if ob is not None:
            bpy.data.objects.remove(ob)
        ob = bpy.data.objects.new("%s Photo Twin %s" % (NAME, source.name), source.data)
        collection.objects.link(ob)
        ob[P_COVER], ob[P_KIND], ob[P_KEY] = mask, "PHOTO_TWIN", source.name
        ob.hide_select = True
        ob.hide_render = True
        ob.display_type = "WIRE"
    ob.parent = source.parent
    ob.parent_type = source.parent_type
    ob.parent_bone = source.parent_bone
    ob.matrix_parent_inverse = source.matrix_parent_inverse.copy()
    ob.matrix_basis = source.matrix_basis.copy()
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


def _held(seen, scene, camera, f, last, height, depth_end, h_end):
    """Where the card is held at frame `f` (the camera's space): a little above her palm as the coverage check saw it
    then (her right, or her left; for the camera as it was then), where it was last (`last`) when it saw none; kept in
    the picture when her hand reaches past its edge."""
    from . import cover

    here = cover.row(seen, f)
    palm = None
    if here is not None:
        inverse = cover.at_moment(seen, f, camera).matrix_world.inverted()
        for key in ("palm_r", "palm_l"):
            if cover._finite(here[key]):
                palm = inverse @ (Vector(here[key]) + Vector((0.0, 0.0, 0.06 * height)))
                break
    if palm is None:
        palm = last.copy() if last is not None else Vector((0.15 * h_end, -0.1 * h_end, -6.0 * depth_end))
    palm.z = min(palm.z, -2.0 * depth_end)
    _c, pic_w, pic_h = cover._plane(scene, camera, -palm.z)
    half_w, half_h = 0.5 * HELD * height * CARD[0] / CARD[1], 0.5 * HELD * height
    palm.x = min(max(palm.x, -0.5 * pic_w + 1.15 * half_w), 0.5 * pic_w - 1.15 * half_w)
    palm.y = min(max(palm.y, -0.5 * pic_h + 1.15 * half_h), 0.5 * pic_h - 1.15 * half_h)
    return palm


def _hold(seen, scene, camera, first, until, height, depth_end, h_end):
    """The card's keys (frame, place in the camera's space, size) while it is in her hand, every few frames from
    `first` to before `until`."""
    keys = []
    f = first
    last = None
    while f < until:
        last = _held(seen, scene, camera, f, last, height, depth_end, h_end)
        keys.append((f, last.copy(), HELD * height / CARD[1]))
        f += 3.0
    if not keys:
        keys.append((first, Vector((0.0, 0.0, -6.0 * depth_end)), HELD * height / CARD[1]))
    return keys


def _rush(keys, fly, m, gone, depth_end, w_end, h_end, height):
    """More of the card's `keys`: from where it is held it rushes at the lens from frame `fly`, fills the picture a
    frame before the moment `m` and tumbles away till `gone`."""
    start_at = keys[-1][1]
    fill = 1.15 * max(w_end, h_end * CARD[0] / CARD[1]) / CARD[0]  # (its width over the picture's, at the lens)
    for k in range(1, 7):
        u = k / 6.0
        eased = u * u * (3.0 - 2.0 * u)
        d = -start_at.z * (depth_end / -start_at.z) ** u
        size = (HELD * height / CARD[1]) * (1.0 - eased) * d / -start_at.z + fill * eased
        loc = Vector((start_at.x * (1.0 - eased) * d / -start_at.z, start_at.y * (1.0 - eased) * d / -start_at.z, -d))
        keys.append((fly + u * (m - 1.0 - fly), loc, size))
    keys.append((m + 1.0, Vector((0.0, 0.0, -depth_end)), fill))
    keys.append((gone, Vector((0.25 * w_end, -1.4 * h_end, -depth_end)), fill))


def _figures(mask, card, target, collection, first, gone):
    """The figure on the card's photo, shown from frame `first` to `gone`: her centre (an empty the figure turns
    about), the twins of the new outfit's meshes and an object of ours on the card for each."""
    from . import cover, cover_nodes
    from .model import rest_bounds
    from .spirit import CENTRE

    arm = target.armature
    centre_bone = next((n for n in CENTRE if arm is not None and n in arm.data.bones), None)
    anchor = next(iter(cover.objects(mask, "PHOTO_ANCHOR")), None)
    if anchor is None:
        anchor = cover._link(bpy.data.objects.new(cover.NAME + " Photo Anchor", None), mask, "PHOTO_ANCHOR",
                             collection)
        anchor.hide_render = True
    for c in list(anchor.constraints):
        anchor.constraints.remove(c)
    lo, hi = rest_bounds(target.meshes)
    anchor.location = (0.5 * (lo.x + hi.x), 0.5 * (lo.y + hi.y), lo.z + 0.5 * (hi.z - lo.z))
    if centre_bone is not None:
        con = anchor.constraints.new("COPY_LOCATION")
        con.target, con.subtarget = arm, centre_bone
    twins = [_twin(ob, mask, collection) for ob in target.meshes]
    for ob in cover.objects(mask, "PHOTO_TWIN"):
        if ob not in twins:
            bpy.data.objects.remove(ob)
    group = cover_nodes.ensure_photo_group()
    figures = []
    for k, twin in enumerate(twins):
        kind = "PHOTO_FIGURE"
        fig = next((o for o in cover.objects(mask, kind) if o.get(cover.P_KEY) == twin.name), None)
        if fig is None:
            fig = cover._link(bpy.data.objects.new("%s Photo Figure %d" % (cover.NAME, k),
                                                   bpy.data.meshes.new(cover.NAME + " Photo Figure")), mask, kind,
                              collection, twin.name)
        fig.parent = card
        fig.location, fig.rotation_euler, fig.scale = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
        cover._modifier(fig, group, {"Twin": twin, "Anchor": anchor, "Height": max(hi.z - lo.z, 1e-6),
                                     "Photo Width": PHOTO[0], "Photo Height": PHOTO[1],
                                     "Photo X": PHOTO[2], "Photo Y": PHOTO[3]})
        cover._clear_keys(fig)
        cover._shown(fig, int(math.floor(first)), int(math.ceil(gone)))
        figures.append(fig)
    for ob in cover.objects(mask, "PHOTO_FIGURE"):
        if ob not in figures:
            cover._delete(ob)


def _card(mask, camera, collection):
    from . import cover

    card = cover._piece(mask, "POLAROID", collection, "polaroid:1", lambda: card_mesh(cover.NAME + " Polaroid"),
                        parent=camera)
    if not card.data.materials:
        card.data.materials.append(materials.ensure_cover_material("POLAROID"))
    card.rotation_mode = "XYZ"
    return card


def place(settings, mask, seen, moment, camera, collection, fps, aspect, height, models):
    """The polaroid for the big moment at frame `moment` (cover.sync, style POLAROID): the card, the figure on it, the
    twins of the new outfit and the empty at her centre."""
    from . import cover

    scene = settings.id_data
    m = float(moment)
    target = models[-1] if models else None
    if target is None or not target.meshes:
        return None
    first, fly = m - IN * fps, m - FLY * fps
    gone = m + AWAY * fps
    depth_end = cover._near_depth(camera)
    _c, w_end, h_end = cover._plane(scene, camera, depth_end)
    card = _card(mask, camera, collection)
    # held where her palm is (every few frames as the coverage check saw it), then rushing at the lens
    keys = _hold(seen, scene, camera, first, fly, height, depth_end, h_end)
    _rush(keys, fly, m, gone, depth_end, w_end, h_end, height)
    cover._key(card, "location", [(f_, loc) for f_, loc, _s in keys])
    cover._key(card, "scale", [(f_, (s_, s_, s_)) for f_, _l, s_ in keys])
    cover._key(card, "rotation_euler", ((first, (0.0, 0.0, math.radians(-6.0))), (fly, (0.0, 0.0, math.radians(4.0))),
                                        (m - 1.0, (0.0, 0.0, 0.0)), (m + 1.0, (0.0, 0.0, 0.0)),
                                        (gone, (math.radians(35.0), 0.0, math.radians(-40.0)))))
    cover._shown(card, int(math.floor(first)), int(math.ceil(gone)))
    _figures(mask, card, target, collection, first, gone)
    return card


def place_swatch(settings, mask, seen, moment, camera, collection, fps, aspect, height, models, start=None):
    """The colour card (cover.sync, style SWATCH) for the big moment at frame `moment`, the change setting off at
    frame `start`: the card in her hand flipping over as swatch_plan says, a chip on it for each colour (and a blank
    one before the first), the photo's figure from the fourth flip on; then it flies at the lens like the polaroid
    (Card Ends: POLAROID) or drops out of the picture."""
    from . import cover

    scene = settings.id_data
    m = float(moment)
    target = models[-1] if models else None
    if target is None or not target.meshes:
        return None
    plan = plan_for(settings, m, start)
    flips, first, gone = plan["flips"], plan["first"], plan["gone"]
    rushing = plan["fly"] is not None
    until = plan["fly"] if rushing else plan["leave"]
    depth_end = cover._near_depth(camera)
    _c, w_end, h_end = cover._plane(scene, camera, depth_end)
    card = _card(mask, camera, collection)
    keys = _hold(seen, scene, camera, first, until, height, depth_end, h_end)
    tilt = [(first, math.radians(-6.0)), (until, math.radians(4.0))]
    if rushing:
        _rush(keys, until, m, gone, depth_end, w_end, h_end, height)
        tilt += [(m - 1.0, 0.0), (m + 1.0, 0.0), (gone, math.radians(-40.0))]
        lean = [(first, 0.0), (m + 1.0, 0.0), (gone, math.radians(35.0))]
    else:  # it drops out of the bottom of the picture, faster and faster, tumbling
        size = keys[-1][2]
        at = _held(seen, scene, camera, until, keys[-1][1], height, depth_end, h_end)
        _c_, _w, pic_h = cover._plane(scene, camera, -at.z)
        down = -0.5 * pic_h - 0.8 * HELD * height
        keys.append((until, at.copy(), size))
        for k in range(1, 5):
            u = k / 4.0
            keys.append((until + u * (gone - until), Vector((at.x + 0.3 * HELD * height * u,
                                                              at.y + (down - at.y) * u * u, at.z)), size))
        tilt.append((gone, math.radians(-40.0)))
        lean = [(first, 0.0), (until, 0.0), (gone, math.radians(35.0))]
    cover._key(card, "location", [(f_, loc) for f_, loc, _s in keys])
    cover._key(card, "scale", [(f_, (s_, s_, s_)) for f_, _l, s_ in keys])
    cover._key(card, "rotation_euler", lean, index=0)
    cover._key(card, "rotation_euler", [(first, 0.0)] + flip_keys(flips, plan["half"]), index=1)
    cover._key(card, "rotation_euler", tilt, index=2)
    cover._shown(card, int(math.floor(first)), int(math.ceil(gone)))
    # the chips: a blank one till the first flip, then a colour from each flip to the next
    colors = swatch_colors(settings, mask)
    spans = [(first, flips[0])] + [(flips[k], flips[k + 1]) for k in range(3)]
    for k, (a, b) in enumerate(spans):
        color = colors[k - 1] if k else SWATCH_BLANK
        code = hex_code(color) if k else ""
        chip = cover._piece(mask, "CHIP_%d" % k, collection, "chip:1:%s" % code,
                            lambda code=code: chip_mesh("%s Chip" % cover.NAME, code), parent=card)
        if not chip.data.materials:
            chip.data.materials.append(materials.ensure_cover_material("CHIP"))
        chip.location, chip.rotation_euler, chip.scale = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
        chip.color = tuple(color) + (1.0,)
        cover._shown(chip, int(math.floor(a)), int(b) - 1)
    _figures(mask, card, target, collection, flips[3], gone)
    return card
