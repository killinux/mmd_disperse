"""Mini armour (1.39, 迷你装甲展开): where the new outfit's pieces come from when they fly in out of a pack or through
glowing rings (Fly From), and what is drawn there: a case, a fruit or an egg that glows and bursts open as the first
pieces fly out, or the rings.

Iron Man's suitcase suit packs the whole suit into a case; Mark 7 flies to him as a missile whose fairings burst off;
Gaim's armour drops onto his head as a fruit and unfolds down his body; Garo's armour comes down through a halo he
draws over his head, the Gate of Babylon's weapons out of ripples in the air. The new outfit's node group does the
flight (node_groups, the Assemble part: Pack, Pack Ring); this module puts the pack where the panel says and draws it.

One mesh object with no vertices of its own and a Geometry Nodes modifier (node_groups.build_pack_group), carried by a
bone of the old model as a point of the mesh weighted to it all is (her back, her head, her right hand, her chest), or
standing on the floor (by her feet, staying where she started; under her, going with her centre bone). Its origin is the
pack's middle, its XY plane the rings' plane (its Z axis turned towards her from behind her and in front of her chest).
Through a ring under her feet (1.50) it is a magic circle on the floor, the pieces coming up through it near its rim.
"""

import math

import bpy
from mathutils import Matrix, Vector

from . import materials, motion
from .model import rest_bounds
from .node_groups import PACK_GROUP, PACK_STYLES, ensure_pack_group, input_identifiers
from .toon import CENTER_BONES

NAME = "MMD Disperse Pack"
P_PACK = "mmd_disperse_pack"  # on the pack object: the mask of its effect
# where each place puts it: (the bones that may carry it, from that bone's head in the model's own frame (MMD models
# face -Y: +Y is behind her), shares of her height; the rings' plane turned about X, degrees)
PLACES = {
    "BACK": (motion.CHEST, (0.0, 0.16, 0.02), 90.0),
    "ABOVE": (motion.HEAD, (0.0, 0.0, 0.24), 0.0),
    "HAND": (motion.WRISTS[1], None, 0.0),  # (the right palm: worked out from the hand)
    "CHEST": (motion.CHEST, (0.0, -0.12, 0.07), -90.0),
    "CASE": ((), None, 0.0),  # (on the floor beside her feet)
    "FLOOR": ((), None, 0.0),  # (on the floor under her)
}
CASE_AWAY = (0.3, -0.35)  # the case: this far to her left and to the front of her middle (shares of her height)
CASE_TALL = 0.375  # (the case stands on the floor: its middle this share of its size up ...
SHELL_TALL = {"FRUIT": 0.56, "EGG": 0.55}  # ... a fruit's or an egg's is rounder; 1.50: they sank into the floor)
FLOOR_UP = (0.005, 0.01)  # what lies under her is this far over the floor (a share of her height), a magic circle this
POP_SECONDS = 0.6  # the pack pops in this long before the transformation starts ...
CASE_EARLY = 1.5  # ... the case on the floor this long
OPEN_SHARE = 0.08  # it bursts open over this share of the wave from the start
RING_SPREAD = 1.15  # rings this many ring sizes apart (several of them)
PACK_GLOW = 0.4  # the shell glows this share of the edge's glow (what is in it shows)


def objects(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_PACK) == mask]


def wanted(settings):
    """Whether the panel asks for a pack: Fly In from a pack or through rings."""
    return settings.entrance == "ASSEMBLE" and settings.fly_from in ("PACK", "RING")


def style(settings):
    """What the pack draws (PACK_STYLES)."""
    if settings.fly_from == "RING":
        return "MAGIC" if settings.pack_place == "FLOOR" else "RING"  # (1.50: on the floor a magic circle)
    return settings.pack_shell if settings.pack_shell in PACK_STYLES else "NONE"


def _palm(arm):
    """The right palm's rest point (world) and the bone that carries it."""
    wrist = motion.find_bone(arm, motion.WRISTS[1])
    finger = motion.find_bone(arm, motion.FINGERS[1])
    if wrist is None:
        return None, None
    w = arm.matrix_world @ wrist.bone.head_local
    f = arm.matrix_world @ (finger.bone.head_local if finger is not None else wrist.bone.tail_local)
    return w + 0.6 * (f - w), wrist.name


def _floor(model):
    lo, _hi = rest_bounds(model.meshes)
    return float(lo.z)


def spot(settings, model, height):
    """(world rest point of the pack's middle, the bone carrying it or None, the rings' plane's turn about X)."""
    arm = model.armature
    place = settings.pack_place
    names, offset, tilt = PLACES.get(place, PLACES["BACK"])
    if place == "HAND" and arm is not None:
        point, bone = _palm(arm)
        if point is not None:
            return point, bone, tilt
    if place in ("CASE", "FLOOR") or arm is None:
        lo, hi = rest_bounds(model.meshes)
        middle = (lo + hi) / 2.0
        floor = float(lo.z)
        if place == "CASE":
            frame = (model.root or model.meshes[0]).matrix_world.to_3x3().normalized()
            aside = frame @ Vector((CASE_AWAY[0] * height, CASE_AWAY[1] * height, 0.0))
            tall = SHELL_TALL.get(style(settings), CASE_TALL)
            return Vector((middle.x + aside.x, middle.y + aside.y, floor + tall * settings.pack_size)), None, tilt
        return Vector((middle.x, middle.y, floor + FLOOR_UP[style(settings) == "MAGIC"] * height)), None, tilt
    bone = next((arm.data.bones[n] for n in names if n in arm.data.bones), None)
    if bone is None:
        lo, hi = rest_bounds(model.meshes)
        return (lo + hi) / 2.0, None, tilt
    frame = arm.matrix_world.to_3x3().normalized()
    point = arm.matrix_world @ bone.head_local + frame @ (Vector(offset) * height)
    return point, bone.name, tilt


def _object(mask, collection):
    ob = next(iter(objects(mask)), None)
    if ob is None:
        me = bpy.data.meshes.new(NAME)
        ob = bpy.data.objects.new(NAME, me)
        collection.objects.link(ob)
        ob[P_PACK] = mask
        ob.hide_select = True
        mod = ob.modifiers.new(NAME, "NODES")
        mod.node_group = ensure_pack_group()
    return ob


def _place(ob, model, point, bone_name, tilt, follow):
    """Carry `ob` with the bone (as a point of the mesh weighted to it all is: the bone's matrix times its rest one's
    inverse; a child of a bone sits at its tail), or keep it upright where it is (`follow`: going with the centre bone
    sideways, at the same height: under her, rings in the air round her); its own turn: the model's, then `tilt` about
    X."""
    arm = model.armature
    for con in list(ob.constraints):
        ob.constraints.remove(con)
    turn = ((model.root or model.meshes[0]).matrix_world.to_3x3().normalized().to_4x4()
            @ Matrix.Rotation(math.radians(tilt), 4, "X"))
    ob.parent = None
    ob.matrix_parent_inverse = Matrix.Identity(4)
    if bone_name is not None and arm is not None:
        bone = arm.data.bones[bone_name]
        rest = arm.matrix_world @ bone.matrix_local @ Matrix.Translation((0.0, bone.length, 0.0))
        ob.parent = arm
        ob.parent_type = "BONE"
        ob.parent_bone = bone_name
        ob.matrix_parent_inverse = rest.inverted()
        ob.matrix_basis = Matrix.Translation(point) @ turn
        return
    ob.matrix_basis = Matrix.Translation(point) @ turn
    if follow and arm is not None:
        centre = next((name for name in CENTER_BONES if name in arm.data.bones), None)
        if centre is not None:  # (its own place: from the centre bone where it stands at rest)
            rest = arm.matrix_world @ arm.data.bones[centre].head_local
            ob.matrix_basis = Matrix.Translation((point.x - rest.x, point.y - rest.y, point.z)) @ turn
            con = ob.constraints.new("COPY_LOCATION")
            con.target = arm
            con.subtarget = centre
            con.use_z = False
            con.use_offset = True


def sync(settings, mask, model, wave, reach, height):
    """Create / update / remove the pack as the panel says (None when there is none): its object (for the new outfit's
    node group: Pack Object), where it is, what it draws and when (`wave`, `reach`: the mask's radii; the transformation
    starts at the start frame)."""
    if mask is None or model is None or not wanted(settings) or not model.meshes:
        remove(mask)
        return None
    scene = settings.id_data
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    ob = _object(mask, collection)
    point, bone_name, tilt = spot(settings, model, height)
    kind = style(settings)
    # (rings stay upright in the air, going with her: a gate opens in the air, not on her back)
    follow = settings.pack_place == "FLOOR" or (settings.fly_from == "RING" and settings.pack_place != "HAND")
    _place(ob, model, point, None if follow else bone_name, tilt, follow)
    fps = scene.render.fps / scene.render.fps_base
    shell = None
    if kind in ("CASE", "FRUIT", "EGG"):
        shell = materials.ensure_pack_material(kind)
        materials.update_pack_material(kind, settings.glow_color, PACK_GLOW * settings.edge_glow_strength)
    ring = None
    if kind in ("RING", "MAGIC"):
        ring = materials.ensure_pack_ring_material()
        materials.update_plain_glow(materials.PACK_RING_MATERIAL, settings.glow_color,
                                    1.5 * settings.edge_glow_strength)
    early = CASE_EARLY if settings.pack_place == "CASE" else POP_SECONDS
    values = {
        "Mask": mask,
        "Style": PACK_STYLES.index(kind),
        "Size": settings.pack_size,
        "Ring Count": settings.ring_count if kind == "RING" else 1,
        "Ring Spread": ring_spread(settings),
        "Start Frame": float(settings.frame_start),
        "Lead Frames": early * fps,
        "Open At": 0.0,
        "Open Span": max(OPEN_SHARE * wave, 1e-3),
        "Until": reach,
        "Glow": 1.0,
        "Material": shell,
        "Ring Material": ring,
    }
    for mod in ob.modifiers:
        if mod.type == "NODES" and mod.node_group and mod.node_group.name == PACK_GROUP:
            ids = input_identifiers(mod.node_group)
            for name, value in values.items():
                if ids.get(name) is not None and value is not None:
                    mod[ids[name]] = value
    ob.update_tag()
    return ob


def ring_spread(settings):
    """How far across the rings' sunflower spreads (0 for one ring)."""
    count = settings.ring_count if settings.fly_from == "RING" else 1
    return RING_SPREAD * settings.pack_size * math.sqrt(count) if count > 1 else 0.0


def remove(mask):
    for ob in objects(mask) if mask is not None else []:
        data = ob.data
        bpy.data.objects.remove(ob)
        if isinstance(data, bpy.types.Mesh) and data.users == 0:
            bpy.data.meshes.remove(data)
