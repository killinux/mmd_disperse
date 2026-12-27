"""Build, update and remove a suit-up effect (mask empty + modifiers + materials)."""

import fnmatch
import math
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import (arrival, beats, chain, compositor, cover, dimension, domain, finish, glint, grow, impact, launch, lights,
               echo, ghost, materials, mirror, mist, motion, origins, particles, picture, printer, puppet, pyro,
               afterimage, crown, fumble, gust, morph, peel, plumage, replay, sweat, talisman, title,
               ribbons, rings, sampling, shadowplay, shell, shots, spirit, timewarp, tint, toon, totem, trails, venom)
from . import roar  # noqa: E402  (1.29: the symbiote's roar)
from . import clock, inertia  # noqa: E402  (1.30: the transformation's own time, inertia)
from . import swallow  # noqa: E402  (1.34: the goo swallows her hair)
from . import become  # noqa: E402  (1.36: the new outfit is another creature with its own skeleton)
from . import evil  # noqa: E402  (1.37: the eyes turning evil)
from . import swell  # noqa: E402  (1.38: the new creature swells out of her)
from . import growth  # noqa: E402  (1.40: horns, blades, plates, eyes, a tail out from under the skin)
from . import colors as rgb  # noqa: E402  (1.41: the outfits' face colours, for the splat storm and the blocks)
from . import glass  # noqa: E402  (1.41: the liquid glass lens)
from . import pack  # noqa: E402  (1.39: mini armour's pack)
from . import bones  # noqa: E402  (1.42: bones first, then the flesh)
from . import landing  # noqa: E402  (1.44: how the pieces land, the picture shaking)
from . import vanish  # noqa: E402  (1.45: the empty clothes falling)
from . import clouds  # noqa: E402  (1.45: the clouds part over her)
from . import wings  # noqa: E402  (1.46: wings unfolding from her back)
from . import umbra  # noqa: E402  (1.47: her shadow changes first)
from . import belt  # noqa: E402  (1.49: the belt wrapping round her)
from . import cues  # noqa: E402  (1.50: the big moments marked on the timeline, the picture shaking at them)
from . import twin  # noqa: E402  (1.51: her twin beside her)
from . import photo  # noqa: E402  (1.51: the colour card)
from . import model as mdl
from .node_groups import (ATTR_ARRIVAL, BASE_GROUP, DISTANCE_INPUTS, LOCK_STEAM, SPLAT_MOTIONS, TARGET_GROUP,
                          ensure_node_groups, input_identifiers)

MOD_NAME = "MMD Disperse"
MASK_NAME = "MMD Disperse Mask"
WIRE_MATERIAL = materials.WIRE_MATERIAL

# Custom properties used to undo what build() changed.
P_MASK = "mmd_disperse_mask"
P_ROLE = "mmd_disperse_role"
P_REST = "mmd_disperse_rest_attr"
P_ARM = "mmd_disperse_armatures"
P_MATRIX = "mmd_disperse_matrix"
P_ROOTS = "mmd_disperse_roots"
P_FOLLOWERS = "mmd_disperse_followers"  # on the mask: armatures whose bones copy the old armature's pose
P_OWN = "mmd_disperse_own_skeleton"  # (1.36) on the mask: the new outfit dances on a skeleton of its own (become.py)
P_GONE = "mmd_disperse_gone"  # (1.36) on the mask: the radius at which the last of the old model is gone then
GONE_TIME = 0.25  # ... and her tendrils and strands are sucked back in over this many seconds from there
FOLLOW = "MMD Disperse Follow"  # name of those bone constraints
# What sync() needs to know about the built effect (stored on the mask).
P_PATH = "mmd_disperse_path"
P_REACH = "mmd_disperse_reach"  # largest mask radius (end of the keys)
P_WAVE = "mmd_disperse_wave"  # mask radius at which the wave has passed everything
P_AREA = "mmd_disperse_area"
P_AREA_NEW = "mmd_disperse_area_new"
P_LAYOUT = "mmd_disperse_layout"  # sweeps and the spiral: where the front starts and the axes it moves along
P_ROOT = "mmd_disperse_root"  # the model the effect follows when it moves as a whole
P_PITCH = "mmd_disperse_pitch"  # the spiral's pitch the arrival field was built with
P_BROOCH = "mmd_disperse_brooch"  # world rest position the old outfit is sucked into (the start bone)
P_TRIGGER = "mmd_disperse_trigger"  # the frame the move of the dance that starts it was found on (-1: none found)
P_SPEED = "mmd_disperse_speed"  # hand path: how far the front gets in a frame (its keys go linearly at that pace)
P_PICTURE = "mmd_disperse_picture"  # picture path: the front and what the camera saw while it was sampled
P_PALETTE = "mmd_disperse_palette"  # ... the paint smear's two colours, the new outfit's main ones (6 floats)
FLAKES = ("FRAGMENTS", "SUCK")  # exit styles that break the old outfit into flakes
DOTS = ("SPLATS", "BLOCKS")  # (1.41) exit styles / entrances that turn the outfit into dots or bricks
P_LIT = "mmd_disperse_lit"  # 1.12, lit / sprayed / moved: what building found (the spot's aim, the palms' nozzles)
P_STEPPED = "mmd_disperse_stepped"  # ... the interpolations of the mask's own keys while the flash steps hold them
P_PARTS = "mmd_disperse_parts"  # (1.50) part by part: {"turns": the body parts of each turn ("FEET", "HANDS FEET" ...),
# "slot": the front's way per turn, "lead": the way before the first}
P_PART_PACE = "mmd_disperse_part_pace"  # ... clicking on with the beat: (the last beat's frame, the mask's radius then,
# how far it goes in a frame after it)
LIT = ("SPOTLIGHT", "SPRAY", "MOTION", "MIRROR")  # 1.12: lit by a follow spot, sprayed on, the moving parts first;
# 1.13: swept by a mirror ball's spots
SAMPLED = ("HAND", "PICTURE") + LIT  # paths found by playing the transformation (sampling.py), at the pace of P_SPEED
SPOT_ABOVE = 2.2  # the follow spot hangs this many model heights above the dancer's middle ...
SPOT_AHEAD = 0.9  # ... this far in front of her (towards the camera) ...
SPOT_ASIDE = 0.9  # ... and this far out to the side its beam comes in from
LIGHTS_BACK = 0.6  # seconds after the big moment the lights come back up (lights out)
STEP_KEY = "JITTER"  # keyframe type marking the keys the camera flash's steps add to the mask
PICTURE_NOISE = 0.3  # the picture path's edge noise is this share of the panel's, so the change keeps to the front

# Sizes as a fraction of the model height (tuned on Tifa, ~20.7 MMD units tall).
SIZE_RATIOS = {
    "noise_amount": 0.05,
    "edge_width": 0.05,
    "edge_push": 0.01,
    "wire_inner": 0.03,
    "wire_outer": 0.015,
    "wire_radius": 0.0008,
    "wire_lift": 0.0015,
    "base_shrink": 0.004,
    "base_delete_offset": 0.03,
    "frag_burst": 0.012,
    "frag_wind": 0.3,
    "frag_turbulence": 0.05,
    "particle_size": 0.018,
    "holo_width": 0.12,
    "glitch_width": 0.15,
    "glitch_slice": 0.012,
    "glitch_shift": 0.02,
    "piece_size": 0.06,
    "fly_distance": 0.25,
    "fly_range": 0.08,
    "chunk_force": 0.15,
    "silhouette_width": 0.1,
    "ribbon_width": 0.004,
    "ribbon_linger": 0.12,
    "finale_distance": 0.17,
    "finale_width": 0.04,
    "layer_width": 0.12,
    "become_swell_width": swell.WIDTH,  # (1.38)
    "inner_depth": 0.1,
    "venom_length": 0.16,
    "venom_thickness": 0.004,
    "surface_width": 0.12,
    "crystal_size": 0.03,
    "clamp_distance": 0.22,
    "ghost_distance": 0.25,
    "scale_size": 0.025,
    "flip_width": 0.08,
    "spiral_pitch": 0.1,
    "smoke_size": 0.09,
    "paint_width": 0.12,
    "sketch_width": 0.15,
    "outline_width": 0.0012,
    "reactor_size": 0.03,
    "plate_size": 0.045,
    "plate_lift": 0.02,
    "plate_width": 0.12,
    "arc_length": 0.05,
    "arc_reach": 0.03,
    "arc_thickness": 0.001,
    "silk_swell": 0.008,
    "hand_reach": 0.07,
    "flame_width": 0.1,
    "flame_height": 0.12,
    "shock_size": 0.6,
    "split_distance": 0.4,
    "trail_width": 0.035,
    "spray_reach": 0.35,
    "pack_size": 0.15,  # (1.39)
    "bulge_size": 0.08,  # (1.40)
    "dot_size": 0.0175,  # (1.41)
    "dot_flight": 0.4,
    "splat_rise": 0.4,
    "glass_size": 0.15,
    "grow_ahead": 0.1,
    "flesh_width": 0.2,  # (1.42)
    "wings_span": 0.55,  # (1.46)
    "steam_size": 0.06,  # (1.43)
    "lock_steam_size": 0.03,  # (1.50)
    "twin_distance": 0.8,  # (1.51)
    "seam_depth": 0.002,
}
LOCK_TIME = 0.03  # (1.39) a piece's flash fades as the front moves this share of the model height on
AWAKE_SPAN = 0.06  # ... the plates push out (the awakening) over this share of the wave
PAINT_STYLES = ("NONE", "LINEART", "INK", "CODE")
PAINT_CELL = 0.012  # size of the hatching / washes of the drawings, fraction of the model height
CODE_CELL = 0.015  # width of a column of the digital rain, fraction of the model height
STRIKE_FRAMES = 8  # how long the lightning strike lasts, in frames from the start
STRIKE_HEIGHT = 1.4  # how far above the start point the strike comes from, in model heights
HOLO_LINE_SPACING = 0.006  # scan line spacing of the hologram, fraction of the model height
LAYER_CELL = 0.012  # cell size of the line web on the undersuit, fraction of the model height
LAYER_SOFT = 0.11  # (1.50) the final look comes in over at most this share of the height ahead of the undersuit's seam
GOO_CELL = 0.02  # size of the goo's wet and dry smears, fraction of the model height
SURFACE_CELL = 0.03  # cell size of the veins, frost and char ahead of the edge, fraction of the model height
STRAND_LIFE = 2.0  # how far the edge moves on before a strand is gone, in tendril lengths
ABSORB = 0.6  # how far behind the edge the goo swallows a tendril, in tendril lengths
CLAMP_AT = 0.8  # share of the wave at which the halves of the new outfit clamp shut, or the ghosts meet
# entrances where all of the new outfit is there at that moment (the old one goes then): the halves clamp shut, the
# ghosts meet, the evolution flash ends, the smoke puff hides the swap, the new outfit has stood up out of the shadow
# or shimmered in in the transporter beam, it simply swaps, or the lotus bud is shut round it
AT_ONCE = ("CLAMP", "GHOSTS", "EVOLVE", "POOF", "SHADOW", "BEAM", "SWAP", "LOTUS", "GIANT", "ARMS")
LOTUS_END = 1.65  # share of the moment by which the lotus has opened and sunk away
FLAME_AFTER = 0.25  # share of the wave the flames' aura burns on after the big moment
SHOCK_SPAN = 0.2  # share of the wave the shockwave takes to spread
SOUL_PEAK = 0.6  # share of the big moment by which the soul rings have risen ...
SOUL_AFTER = 0.3  # ... and the share of the wave they stay after it
HUSK_RISE = 0.5  # how far the husk floats up, in model heights
SPLIT_SLIDE = 0.06  # share of the wave the old self takes to step out beside the dancer
FIGURINE_AWAY = (0.3, 0.12)  # where the figurine lands: to the side and towards the camera, in model heights
SHATTER_AT = 1.0  # share of the wave at which the old outfit goes all at once (exit timing): when the wave is done
BEAT_REACH = 2.0  # seconds a moment may wait for the next beat
WORLD_CLOSE = 0.12  # share of the wave the world change takes to shatter or close back
WORLD_UNFOLD = 0.4  # ... and, folded round her (1.17), to open out again after the big moment
FOLD_SKY = 3.2  # ... its sky then this many times as far as the ball's radius (outside it as it opens)
SHELL_GO = 0.12  # share of the wave the shell takes to go after the big moment
NOISE_CELLS_PER_HEIGHT = 6.0


class EffectError(Exception):
    pass


def fit_sizes(settings, height):
    height = max(height, 1e-6)
    for key, ratio in SIZE_RATIOS.items():
        setattr(settings, key, ratio * height)
    settings.noise_scale = NOISE_CELLS_PER_HEIGHT / height
    settings.size_reference = height


def model_height(ob):
    model = mdl.resolve(ob)
    if not model:
        return 0.0
    lo, hi = mdl.rest_bounds(model.meshes)
    return hi.z - lo.z


def _object_scale(ob):
    s = ob.matrix_world.to_scale()
    return max((abs(s.x) + abs(s.y) + abs(s.z)) / 3.0, 1e-9)


# --------------------------------------------------------------------------- mask

def _origin(context, settings, model):
    if settings.origin_mode == "CURSOR":
        return context.scene.cursor.location.copy(), None
    if settings.origin_mode == "BONE" and model.armature is not None:
        name = settings.origin_bone or mdl.auto_origin_bone(model.armature)
        bone = model.armature.data.bones.get(name)
        if bone is not None:
            return model.armature.matrix_world @ bone.head_local, name
    lo, hi = mdl.rest_bounds(model.meshes)
    return (lo + hi) / 2, None


def _insert_scale_keys(mask, frames_values, interpolation):
    prefs = bpy.context.preferences.edit
    old = prefs.keyframe_new_interpolation_type
    prefs.keyframe_new_interpolation_type = interpolation
    try:
        for frame, value in frames_values:
            mask.scale = (value, value, value)
            mask.keyframe_insert("scale", frame=frame)
    finally:
        prefs.keyframe_new_interpolation_type = old
    # (set on the keys too: Blender 3.6 run from the command line keeps Bezier keys whatever the preference says)
    for fc in _scale_curves(mask):
        for key in fc.keyframe_points:
            key.interpolation = interpolation
        fc.update()


def _create_mask(settings, location, armature, bone, collection, radius_max, path, root=None, axis=None, speed=0.0):
    mask = bpy.data.objects.new(MASK_NAME, None)
    # The scale is how far the wave has travelled; for the sweeps an arrow shows the direction.
    mask.empty_display_type = "SINGLE_ARROW" if path in arrival.SWEEPS else "SPHERE"
    if path in arrival.SWEEPS and axis is not None:
        mask.rotation_euler = Vector((0.0, 0.0, 1.0)).rotation_difference(axis).to_euler()
    mask.empty_display_size = 1.0
    mask.show_in_front = True
    mask.hide_render = True
    collection.objects.link(mask)
    mask.location = location
    if path == "SPHERE" and settings.space == "POSED" and armature is not None and bone:
        con = mask.constraints.new("COPY_LOCATION")
        con.target = armature
        con.subtarget = bone
    elif root is not None:
        # The centre stays where it is on the body when the whole model moves or turns (object animation);
        # the scale is the radius, so it is not inherited.
        con = mask.constraints.new("CHILD_OF")
        con.name = FOLLOW
        con.target = root
        con.use_scale_x = con.use_scale_y = con.use_scale_z = False
        loc, rot, _scale = root.matrix_world.decompose()
        con.inverse_matrix = Matrix.LocRotScale(loc, rot, None).inverted()
    start = settings.frame_start
    end = max(settings.frame_end, start + 1)
    if speed > 0.0:  # (the hand path: at the pace the hands set)
        end = start + radius_max / speed
    keys = [(start, 0.0), (end, radius_max)]
    if settings.direction == "SHRINK":
        keys = [(start, radius_max), (end, 0.0)]
    _insert_scale_keys(mask, keys, "LINEAR" if settings.easing == "LINEAR" or speed > 0.0 else "BEZIER")
    return mask


def _layer(settings, wave=0.0):
    """How far the new outfit's final look trails behind the edge (the dark undersuit), in world units: Undersuit Width,
    or with Final Look Waits (1.50) at least the whole `wave` (it sets off once all of the undersuit is on)."""
    if not settings.layer_enable:
        return 0.0
    return max(settings.layer_width, wave) if settings.layer_wait else settings.layer_width


def _lock_steam(settings, mask=None):
    """(1.50) How far the front moves on while a puff of the lock steam clears (0: none): LOCK_STEAM[1] Lock Times; the
    parts clicking on with the beat (the front rushes through a part and waits for the next beat), PART_STEAM of a
    part's way: gone before the next beat's rush."""
    if settings.entrance != "ASSEMBLE" or settings.lock_steam <= 0:
        return 0.0
    parts = mask.get(P_PARTS) if mask is not None and mask.get(P_PART_PACE) is not None else None
    if parts is not None:
        return PART_STEAM * float(parts["slot"])
    return LOCK_STEAM[1] * LOCK_TIME * max(settings.size_reference, 1e-3)


def _old_at_once(settings):
    """True when all of the old outfit goes at one moment: the new outfit's halves clamp shut or its ghosts meet, or
    the old outfit stays (freezing over ...) while the wave crosses it and then goes all at once, or leaves its husk."""
    return (settings.entrance in AT_ONCE or settings.exit_style == "HUSK"
            or (settings.exit_timing == "AT_ONCE" and settings.entrance != "SCALES"))


def _held(settings):
    """True when the new outfit waits under the old one's opaque surface (veins, char, ink, stone, gold, silk, code)
    until the old outfit goes all at once, instead of growing at the edge and showing through it (under clear ice it
    is seen forming), or for the moment the old outfit is left behind as a husk."""
    if settings.entrance != "GROW":
        return False
    return settings.exit_style == "HUSK" or (settings.exit_timing == "AT_ONCE"
                                             and settings.old_surface not in ("NONE", "FROST"))


def _on_beat(settings, mask, radius):
    """`radius` moved on to where the mask is a frame before the next beat (with beat sync on and beats found), so what
    starts there peaks on the beat. Unchanged without a beat within BEAT_REACH seconds."""
    frames = beats.beat_frames() if settings.beat_sync and settings.direction == "GROW" and mask is not None else []
    curves = _scale_curves(mask) if frames else []
    keys = curves[0].keyframe_points if curves else []
    if len(keys) < 2:
        return radius
    fc = curves[0]
    frame, last = keys[0].co[0], keys[-1].co[0]
    while frame <= last and fc.evaluate(frame) < radius:
        frame += 0.25
    scene = settings.id_data
    reach = BEAT_REACH * scene.render.fps / scene.render.fps_base
    beat = next((f for f in frames if f >= frame), None)
    if frame > last or beat is None or beat > last or beat - frame > reach:
        return radius
    return fc.evaluate(beat - 1.0)


def _moment(settings, wave, mask=None):
    """Mask radius at which all of the old outfit goes (when it goes at once): the halves clamp shut / the ghosts meet,
    or the wave is done. On the beat with beat sync."""
    return _on_beat(settings, mask, (CLAMP_AT if settings.entrance in AT_ONCE else SHATTER_AT) * wave)


def _finale_start(settings, wave, mask=None):
    """Mask radius at which the new outfit is complete and the finale starts: when the halves clamp shut, or once the
    wave has passed and the final look (behind the undersuit) is complete. On the beat with beat sync."""
    if settings.entrance in AT_ONCE:
        return _moment(settings, wave, mask)
    return _on_beat(settings, mask, wave + _layer(settings, wave))


def _extra(settings, wave, has_base, has_target):
    """How much further the mask grows after the wave has passed (radius `wave`) so everything finishes: flakes and
    particles (their flight is a share of the wave), the undersuit turning into the final look and then the finale, the
    last armour plates settling."""
    extra = 0.0
    if has_base:
        if settings.exit_style in FLAKES + ("CHUNKS",):
            extra = settings.frag_life * wave
        if settings.exit_style in DOTS:  # (1.41) the last dots and bricks finish their way
            extra = max(extra, settings.dot_flight)
        if settings.particles != "NONE":
            extra = max(extra, settings.particle_life * wave)
        if _old_at_once(settings) and settings.entrance not in AT_ONCE:
            # it goes once the wave is done (give or take a few percent), then shrinks away or flies off
            extra = max(extra, settings.base_delete_offset) + (SHATTER_AT + 0.05 - 1.0) * wave
    if has_target:
        extra = max(extra, _layer(settings, wave) + (settings.finale_length * wave if settings.finale else 0.0))
    if has_target and _lock_steam(settings) > 0.0:  # (1.50) the last pieces' steam clears
        extra = max(extra, _lock_steam(settings) + LOCK_STEAM[0] * LOCK_TIME * max(settings.size_reference, 1e-3))
    if has_target and settings.plates:  # the last plates rise and settle up to a plate width (and their jitter) behind
        extra = max(extra, settings.plate_width + 0.25 * settings.plate_size)
    if has_target and settings.entrance == "POOF":  # the smoke drifts up and thins out after the moment
        extra = max(extra, (1.35 * CLAMP_AT - 1.0) * wave)
    if settings.venom_enable:  # the last strands snap
        extra = max(extra, STRAND_LIFE * settings.venom_length)
    # 1.10: what goes on after the big moment (the swap, or the new outfit complete)
    big = (CLAMP_AT * wave if settings.entrance in AT_ONCE else wave + _layer(settings, wave))
    if settings.entrance == "LOTUS":  # the lotus opens and sinks away
        extra = max(extra, (LOTUS_END * CLAMP_AT - 1.0) * wave)
    if has_base and settings.exit_style == "HUSK":  # the husk holds, then crumbles or floats away
        moment = (CLAMP_AT if settings.entrance in AT_ONCE else SHATTER_AT) * wave
        extra = max(extra, moment - wave + (settings.husk_hold + settings.husk_time + 0.02) * wave)
    if settings.flame_enable and settings.flame_mode == "AURA":
        extra = max(extra, big + FLAME_AFTER * wave - wave)
    if settings.impact_enable and settings.shockwave:
        extra = max(extra, big + SHOCK_SPAN * wave - wave)
    if settings.soul_enable:
        extra = max(extra, big + SOUL_AFTER * wave - wave)
    if settings.domain_enable:  # 1.11: the world change stays a while, then shatters or closes back
        extra = max(extra, _world_times(settings, wave, big)[2] - wave)
    if settings.shell_enable:  # 1.12: the shell goes after the big moment (and the mask a little past that)
        extra = max(extra, big + (SHELL_GO + 0.01) * wave - wave)
    return extra


def _world_times(settings, wave, big):
    """(open end, close start, close end) of the world change in mask radius: it opens over a share of the way to the
    big moment `big`, stays for a share of the wave after it and then shatters or closes back. Folded round her (1.17)
    it is all there at once (held back by the fold until the moment) and stays for that share once it has opened out."""
    open_end = max(settings.domain_open * big, 1e-3 * max(wave, 1e-3))
    close_start = big + settings.domain_hold * wave
    if settings.domain_arrive == "FOLD":  # (it stays for Stays For once it has opened out)
        open_end = 1e-3 * max(wave, 1e-3)
        close_start += WORLD_UNFOLD * wave
    elif settings.domain_arrive == "BLINK":  # (there at once behind the eyelids; gone behind them again)
        open_end = 1e-3 * max(wave, 1e-3)
    return open_end, close_start, close_start + WORLD_CLOSE * wave


def _fold_times(settings, wave, big):
    """The world folding round her (1.17): {"start", "close", "end"} in mask radius (it rolls in over Opens Over's
    share of the way to the big moment, is closed at it and opens out after it); None when it opens out of her."""
    if settings.domain_arrive != "FOLD":
        return None
    return {"start": big * (1.0 - settings.domain_open), "close": big, "end": big + WORLD_UNFOLD * wave}


def _fold_size(scene, mask, centre, floor, height, reach, moment):
    """(the ball's radius, the sky's size as a share of its own) for the world folding round her: the ball holds the
    scene camera as it is at the moment (frame `moment`) when it can, so the camera sees it close round itself too; a
    camera very low or far off sees it close from outside. Both stay well inside what the camera can see (its clip
    end): a sky out past it would be cut away and show the scene's own world."""
    camera = shots.user_camera(scene, mask) or scene.camera
    shell = 1.6 * height
    sky = FOLD_SKY * shell
    if camera is not None:
        spot = (sampling.matrix_at(camera, moment) if moment is not None else camera.matrix_world).translation
        across = (spot.x - centre.x) ** 2 + (spot.y - centre.y) ** 2
        up = spot.z - floor
        if up > 0.05 * height:
            shell = min(max(1.15 * (across + up * up) / (2.0 * up), 1.6 * height), 25.0 * height)
        far = camera.data.clip_end
        shell = min(shell, 0.42 * far)
        sky = min(FOLD_SKY * shell, max(0.92 * (far - (spot - centre).length), reach))
    return shell, max(1.0, sky / max(reach, 1e-6))


def _scale_curves(ob):
    """F-curves animating the object's scale (the mask radius), also while a finishing pose holds it (in a strip of
    timewarp's)."""
    action, slot = timewarp.strip_action(ob)
    if action is None:
        return []
    curves = getattr(action, "fcurves", None)  # gone in Blender 5.0: layered actions keep them per slot
    if curves is None:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(action, slot)
        curves = bag.fcurves if bag is not None else []
    return [fc for fc in curves if fc.data_path == "scale"]


def _retime(settings, mask, objects):
    """Stretch the mask's keys so it grows far enough for the flakes, particles and finale to finish after
    the wave (their timing follows the panel). Scaling the key values keeps any retiming done by hand."""
    wave = float(mask.get(P_WAVE, 0.0))
    old = float(mask.get(P_REACH, 0.0))
    if wave <= 0.0 or old <= 0.0:
        return
    roles = {ob.get(P_ROLE) for ob in objects}
    radius = wave + _extra(settings, wave, "BASE" in roles, "TARGET" in roles)
    curves = _scale_curves(mask)
    tail = mask.get(P_PART_PACE)  # (1.50) the parts click on with the beat: only the last key, after them, moves
    if tail is not None:
        radius = max(radius, float(tail[1]))
    if abs(radius - old) <= 1e-6 * radius or not curves:
        return
    ratio = radius / old
    speed = float(mask.get(P_SPEED, 0.0))  # the hand path keeps its pace: the keys move later instead
    if tail is not None:
        end = _part_tail(tail, radius)
        for fc in curves:
            key = fc.keyframe_points[-1]
            key.co = (end, radius)
            key.handle_left = key.handle_right = (end, radius)
            fc.update()
        settings.frame_end = int(math.ceil(end))
    for fc in curves if tail is None else ():
        first = fc.keyframe_points[0].co[0]
        for key in fc.keyframe_points:
            key.co[1] *= ratio
            key.handle_left[1] *= ratio
            key.handle_right[1] *= ratio
            if speed > 0.0 and settings.direction == "GROW":
                key.co[0] = key.handle_left[0] = key.handle_right[0] = first + key.co[1] / speed
        fc.update()
    if speed > 0.0 and settings.direction == "GROW":
        settings.frame_end = int(math.ceil(curves[0].keyframe_points[-1].co[0]))
    mask[P_REACH] = radius
    for ob in objects:  # recorded for the old timing: follow the body until the next build
        launch.remove(ob)
    frame = settings.id_data.frame_current
    for fc in curves:  # show the new radius now, not only after the next frame change
        mask.scale[fc.array_index] = fc.evaluate(frame)


# --------------------------------------------------------------------------- objects

def _move_after_armature(ob, mod):
    """Place our modifier right after the last Armature modifier (before outlines etc.)."""
    mods = list(ob.modifiers)
    arm = [i for i, m in enumerate(mods) if m.type == "ARMATURE"]
    target = arm[-1] + 1 if arm else 0
    current = mods.index(mod)
    if current != target:
        ob.modifiers.move(current, target)


def _prepare_mesh(ob, role, mask, group, patterns):
    ob[P_MASK] = mask
    ob[P_ROLE] = role
    ob[P_REST] = int(ob.add_rest_position_attribute)
    ob.add_rest_position_attribute = True
    locked = mdl.write_lock_attribute(ob, patterns)
    mod = ob.modifiers.new(MOD_NAME, "NODES")
    mod.node_group = group
    _move_after_armature(ob, mod)
    return locked


def _shares_skeleton(ob, armature, threshold=0.8):
    """True when most of the mesh's vertex groups are bones of `armature`."""
    groups = [vg.name for vg in ob.vertex_groups if not vg.name.startswith("mmd_")]
    if not groups:
        return True
    bones = armature.data.bones
    return sum(1 for name in groups if name in bones) >= threshold * len(groups)


def _bind_to_armature(meshes, armature):
    """Let the new outfit follow the old model's armature (same MMD skeleton).

    Returns the meshes that were left alone because their bone names do not match."""
    skipped = []
    for ob in meshes:
        if not _shares_skeleton(ob, armature):
            skipped.append(ob.name)
            continue
        saved = {}
        for mod in ob.modifiers:
            if mod.type == "ARMATURE":
                saved[mod.name] = mod.object.name if mod.object else ""
                mod.object = armature
        if saved:
            ob[P_ARM] = saved
    return skipped


def _contains_skeleton(armature, source, threshold=0.8):
    """True when `armature` has most of the bones of `source` (e.g. the same skeleton plus skirt bones)."""
    bones = source.data.bones
    return len(bones) > 0 and sum(1 for b in bones if b.name in armature.data.bones) >= threshold * len(bones)


def _copy_pose(armature, source):
    """Make every bone of `armature` that `source` also has copy that bone's local pose, so a new outfit
    with extra bones (skirt, ribbons ...) still dances along: the extra bones follow their parents.
    Returns how many bones copy."""
    count = 0
    for pb in armature.pose.bones:
        if pb.name not in source.pose.bones:
            continue
        con = pb.constraints.new("COPY_TRANSFORMS")
        con.name = FOLLOW
        con.target = source
        con.subtarget = pb.name
        con.owner_space = con.target_space = "LOCAL"
        count += 1
    return count


def _uncopy_pose(armature):
    for pb in armature.pose.bones:
        for con in [c for c in pb.constraints if c.name.startswith(FOLLOW)]:
            pb.constraints.remove(con)


def _drop_input_drivers(ob, mod):
    """(1.30) The drivers on the inputs of our modifier `mod` of `ob` (the transformation's own time, the lag)."""
    ad = ob.animation_data
    prefix = 'modifiers["%s"]' % mod.name
    for fc in [fc for fc in (ad.drivers if ad is not None else []) if fc.data_path.startswith(prefix)]:
        ad.drivers.remove(fc)


def _cleanup_mesh(ob):
    for mod in list(ob.modifiers):
        if mod.type == "NODES" and mod.node_group and mod.node_group.name in (TARGET_GROUP, BASE_GROUP):
            _drop_input_drivers(ob, mod)
            ob.modifiers.remove(mod)
    if ob.get(P_ROLE) in ("TARGET", "BASE"):
        for slot in ob.material_slots:
            if slot.material is not None:
                materials.remove_husk(slot.material)
                materials.remove_edge_glow(slot.material)
                materials.remove_hologram(slot.material)
                materials.remove_inner_glow(slot.material)
                materials.remove_layer(slot.material)
                materials.remove_evil_eyes(slot.material)  # (1.37)
                materials.remove_surface(slot.material)
                materials.remove_shadow(slot.material)
                materials.remove_paint(slot.material)
                materials.remove_tint(slot.material)
                materials.remove_print(slot.material)
                materials.remove_real(slot.material)
                materials.remove_lining(slot.material)
        peel.clear_tear([ob])
        fumble.clear_loose([ob])
        talisman.clear_stick([ob])
        plumage.clear_grow([ob])
        morph.clear([ob])
        dimension.clear_outline([ob])
        swallow.clear([ob])  # (1.34)
    saved = ob.get(P_ARM)
    if saved:
        for mod_name, arm_name in saved.to_dict().items():
            mod = ob.modifiers.get(mod_name)
            if mod is not None and mod.type == "ARMATURE":
                mod.object = bpy.data.objects.get(arm_name) if arm_name else None
    if P_REST in ob:
        ob.add_rest_position_attribute = bool(ob[P_REST])
    if ob.type == "MESH":
        mdl.remove_lock_attribute(ob)
        arrival.remove(ob)
        launch.remove(ob)
        rgb.remove(ob)  # (1.41)
        bones.clear(ob)  # (1.42)
        landing.clear(ob)  # (1.44)
        vanish.clear(ob)  # (1.45)
        venom.remove(ob)
        spirit.remove_limbs(ob)
    for key in (P_MASK, P_ROLE, P_REST, P_ARM):
        if key in ob:
            del ob[key]


def _restore_root(root):
    for con in [c for c in root.constraints if c.name.startswith(FOLLOW)]:
        root.constraints.remove(con)
    flat = root.get(P_MATRIX)  # effects built before 1.4 moved the root itself
    if flat is not None:
        flat = list(flat)
        root.matrix_basis = Matrix([flat[0:4], flat[4:8], flat[8:12], flat[12:16]])
        del root[P_MATRIX]


def effect_objects(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_MASK) == mask]


def remove_effect(mask):
    for ob in effect_objects(mask):
        _cleanup_mesh(ob)
    for root_name in list(mask.get(P_ROOTS, [])):
        root = bpy.data.objects.get(root_name)
        if root is not None:
            _restore_root(root)
    for arm_name in list(mask.get(P_FOLLOWERS, [])):
        arm = bpy.data.objects.get(arm_name)
        if arm is not None and arm.type == "ARMATURE":
            _uncopy_pose(arm)
    for scene in bpy.data.scenes:  # the white flash node stays, switched off until the next build drives it
        settings = getattr(scene, "mmd_disperse", None)
        if settings is not None and settings.mask == mask:
            compositor.update_white_flash(scene, None, 0.0, 0.0, 0.0, 0.0)
            compositor.update_impact(scene, None, 0)
            compositor.update_streaks(scene, None, 1.0)
            compositor.remove_look(scene)
    ribbons.remove(mask)
    rings.remove(mask)
    impact.remove(mask)
    picture.remove(mask)
    lights.remove(mask)
    mist.remove(mask)
    glint.remove(mask)
    finish.remove(mask)
    replay.remove(mask)
    domain.remove(mask)
    shots.remove(mask)
    timewarp.restore(mask)
    toon.remove(mask)
    trails.remove(mask)
    spirit.remove(mask)
    shell.remove(mask)
    cover.remove(mask)
    pyro.remove(mask)
    tint.remove(mask)
    origins.remove(mask)
    printer.remove(mask)
    dimension.remove(mask)
    totem.remove(mask)
    ghost.remove(mask)
    puppet.remove(mask)
    shadowplay.remove(mask)
    mirror.remove(mask)
    echo.remove(mask)
    title.remove(mask)
    sweat.remove(mask)
    peel.remove(mask)
    fumble.remove(mask)
    talisman.remove(mask)
    plumage.remove(mask)
    morph.remove(mask)
    gust.remove(mask)
    afterimage.remove(mask)
    crown.remove(mask)
    clouds.remove(mask)  # 1.45
    grow.remove(mask)
    roar.remove(mask)  # 1.29
    swallow.remove(mask)  # 1.34
    become.remove(mask)  # 1.36
    swell.remove(mask)  # 1.38
    pack.remove(mask)  # 1.39
    growth.remove(mask)  # 1.40
    bones.remove(mask)  # 1.42
    wings.remove(mask)  # 1.46
    belt.remove(mask)  # 1.49
    twin.remove(mask)  # 1.51
    umbra.remove(mask, [ob for m in _models(bpy.context.scene.mmd_disperse) for ob in m.meshes])  # 1.47
    compositor.update_shake(bpy.context.scene, [])  # 1.44
    cues.clear(bpy.context.scene)  # 1.50
    glass.remove(mask)  # 1.41
    evil.remove_lamps(mask)  # 1.38
    clock.remove(mask)  # 1.30
    inertia.forget()
    chain.remove(mask)
    action = mask.animation_data.action if mask.animation_data else None
    bpy.data.objects.remove(mask)
    if action is not None and action.users == 0:
        bpy.data.actions.remove(action)
    if not any(ob.type == "EMPTY" and ob.name.startswith(MASK_NAME) for ob in bpy.data.objects):
        particles.remove_assets()
        for name in (materials.GOO_MATERIAL, materials.FIBRE_MATERIAL):  # (1.42: and the muscle fibres')
            goo = bpy.data.materials.get(name)
            if goo is not None and goo.users == 0:
                bpy.data.materials.remove(goo)


# --------------------------------------------------------------------------- settings -> scene

def _glow_materials(ob, settings, locked=False):
    """Materials of an outfit mesh that may glow (locked parts never break or show the rim), or with `locked` the
    locked ones."""
    patterns = mdl.split_patterns(settings.lock_patterns) if settings.use_lock else []
    for slot in ob.material_slots:
        mat = slot.material
        if mat is None or mat.name == WIRE_MATERIAL:
            continue
        name = mdl.material_key(mat)
        if any(fnmatch.fnmatchcase(name, p) for p in patterns) == locked:
            yield mat


def _update_glow(ob, settings, enabled, strength):
    # the evolution flash, the shadow and the transporter beam light up the locked parts (head, hair) too
    whole = settings.entrance in ("EVOLVE", "SHADOW", "BEAM") and ob.get(P_ROLE) == "BASE"
    for locked in (False, True):
        for mat in _glow_materials(ob, settings, locked):
            if enabled and (whole or not locked):
                materials.add_edge_glow(mat)
                materials.update_edge_glow(mat, settings.glow_color, strength)
            else:
                materials.remove_edge_glow(mat)


def _update_shadow(ob, settings):
    """Rising from the shadow: every material of the outfit (the locked head too) can turn into the black shadow."""
    for slot in ob.material_slots:
        mat = slot.material
        if mat is None or mat.name == WIRE_MATERIAL:
            continue
        if settings.entrance == "SHADOW":
            materials.add_shadow(mat)
        else:
            materials.remove_shadow(mat)


def _update_hologram(ob, settings):
    spacing = HOLO_LINE_SPACING * max(settings.size_reference, 1e-3)
    cell = SURFACE_CELL * max(settings.size_reference, 1e-3) / _object_scale(ob)  # (the camouflage's hexagons)
    for mat in _glow_materials(ob, settings):
        if settings.holo_enable:
            materials.add_hologram(mat, settings.holo_style)
            materials.update_hologram(mat, settings.glow_color, settings.holo_strength, settings.holo_opacity,
                                      spacing, cell)
        else:
            materials.remove_hologram(mat)


def _update_inner_glow(ob, settings):
    for mat in _glow_materials(ob, settings):
        if settings.inner_glow:
            materials.add_inner_glow(mat)
            materials.update_inner_glow(mat, settings.glow_color, settings.inner_glow_strength)
        else:
            materials.remove_inner_glow(mat)


def _update_layer(ob, settings):
    # the cells sit on the rest position, which is in object units
    height = max(settings.size_reference, 1e-3) / _object_scale(ob)
    goo = ((settings.venom_color, GOO_CELL * height, settings.venom_metallic, settings.venom_sheen,
            settings.venom_pulse) if settings.layer_style == "GOO" else None)
    eyes = _symbiote_eyes(ob, settings) if goo is not None and settings.venom_eyes else None
    if eyes is not None:  # (open and shut by the frame: the goo covers her face, the eyes open, the goo leaves)
        beats = _face_beats(settings, settings.mask)
        eyes = eyes[:4] + (beats,) if beats is not None else None
    retract = None
    when = _retract_frames(settings, settings.mask) if goo is not None else None
    centre = _retract_centre(ob) if when is not None else None
    if centre is not None:  # (1.29: the goo snaps back into her chest: from the farthest vertex in)
        far = _far_from(ob, centre) if len(ob.data.vertices) else height
        retract = (tuple(centre), far + RETRACT_RIM * height, RETRACT_RIM * height, when[0], when[1])
    mask = settings.mask  # (1.37: the drawn eyes turning evil from the big moment)
    turning = evil.look(settings, mask.get(P_MOMENT) if mask is not None else None) if eyes is not None else None
    for mat in _glow_materials(ob, settings):
        if settings.layer_enable:
            materials.add_layer(mat)
            materials.update_layer(mat, settings.layer_color, settings.glow_color, settings.layer_lines,
                                   LAYER_CELL * height, goo, eyes, settings.layer_stay or when is not None, retract,
                                   settings.mask, turning, muscle=settings.layer_style == "MUSCLE",
                                   mask_only=settings.venom_mask_only, stripes=settings.venom_mask_stripes)  # (1.51)
        else:
            materials.remove_layer(mat)
    ridge = retract if settings.layer_enable else None
    back = _back_retract(ob, settings) if ridge is None else None  # (1.42: the creature turning back into her)
    _update_ridge(ob, back if back is not None else ridge, height, back is not None,
                  back is not None and (goo is None or not settings.layer_enable))


def _update_ridge(ob, retract, height, hide=False, plain=False):
    """(1.31) The ridge of goo at the edge it snaps back from on mesh `ob` of the new outfit (node_groups.RIDGE_INPUTS
    of our modifier): the ball the coat is left in as `retract` says (object space, as the material's; None: no
    ridge), RETRACT_RIDGE of her height (`height`, object units) high. With `hide` (1.42: the creature turning back
    into her) what is outside the ball is gone; `plain` (no goo on it): no ridge, no drops, only the strands."""
    for mod in ob.modifiers:
        group = mod.node_group if mod.type == "NODES" else None
        ids = input_identifiers(group) if group is not None and group.name == TARGET_GROUP else {}
        if ids.get("Retract Ridge") is None:
            continue
        if ids.get("Retract Hide") is not None:
            mod[ids["Retract Hide"]] = bool(hide and retract is not None)
        mod[ids["Retract Ridge"]] = RETRACT_RIDGE * height if retract is not None and not plain else 0.0
        if retract is not None:
            mod[ids["Retract Centre"]] = tuple(float(c) for c in retract[0])
            mod[ids["Retract Reach"]] = float(retract[1])
            mod[ids["Retract Width"]] = float(retract[2])
        if ids.get("Retract Drops") is not None:  # (1.32: the drops flung off its edge, spread over her area)
            on = retract is not None and not plain
            mod[ids["Retract Drops"]] = RETRACT_DROPS[0] / (BODY_AREA * height * height) if on else 0.0
            mod[ids["Drop Size"]] = RETRACT_DROPS[1] * height if on else 0.0
            mod[ids["Drop Fling"]] = RETRACT_DROPS[2] * height if on else 0.0
            if on and ids.get("Drop Material") is not None:
                mod[ids["Drop Material"]] = materials.ensure_goo_material()
        if ids.get("Retract Strands") is not None:  # (1.35: strands left stretched from her limbs' far ends)
            on = retract is not None
            if on and ids.get("Drop Material") is not None:  # (1.42: also when there are no drops)
                mod[ids["Drop Material"]] = materials.ensure_goo_material()
            mod[ids["Retract Strands"]] = (RETRACT_STRANDS[0] / (RETRACT_STRANDS[3] * BODY_AREA * height * height)
                                           if on else 0.0)
            mod[ids["Strand Width"]] = RETRACT_STRANDS[1] * height if on else 0.0
            mod[ids["Strand Snap"]] = RETRACT_STRANDS[2] * height if on else 0.0


RETRACT = 0.45  # 1.29: seconds the goo takes to snap back into her chest ...
RETRACT_RIM = 0.04  # ... the edge of what is left of it this soft (a share of her height) ...
RETRACT_RIDGE = 0.02  # ... (1.31) and the goo bunches up in a ridge this high just inside it ...
RETRACT_DROPS = (160, 0.007, 0.07)  # ... (1.32) and flings about this many drops off its edge in all, this big
# (radius) and flying this far (shares of her height) ...
RETRACT_STRANDS = (14, 0.008, 0.3, 0.3)  # ... (1.35) and leaves about this many strands of goo stretched from her
# limbs' far ends to it, this thick (radius), snapping about this long (shares of her height; her far ends are about
# this share of her skin)
BODY_AREA = 0.7  # (a body's skin is about this many times its height squared)
PRELUDE_BEATS = 1.1  # the veins' prelude: this many heartbeats a second at first (then faster, 2.6 times by its end)
BACK_EMERGE = 0.06  # the big tendrils off her back come out once the edge is this far past their root ...
BACK_GROW = 0.3  # ... and are grown out once it is this much further (shares of her height)


def _retract_frames(settings, mask):
    """(first frame, frames) the goo snaps back in over (1.29: Snaps Back, Snaps Back After seconds after the big
    moment as last placed); None when it does not."""
    if not getattr(settings, "venom_retract", False) or mask is None:
        return None
    moment = mask.get(P_MOMENT, -1)
    if moment is None or moment < 0:
        return None
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    return float(moment) + settings.venom_retract_after * fps, max(RETRACT * fps, 2.0)


def _back_frames(settings, mask):
    """(1.42) (first frame, frames) the creature turns back into her over (become.back_frames: not before the last
    of her is gone), or None (not turning back, no creature on a skeleton of its own, no big moment yet)."""
    if mask is None or not mask.get(P_OWN):
        return None
    scene = settings.id_data
    whole = None
    if mask.get(P_GONE) is not None:  # (her last faces go Delete Behind past it, the edge's noise later still)
        whole = _frame_at(mask, float(mask[P_GONE]) + settings.base_delete_offset + settings.noise_amount)
        curves = _scale_curves(mask) if whole is None else []
        if curves and len(curves[0].keyframe_points):
            whole = float(curves[0].keyframe_points[-1].co[0])
    return become.back_frames(settings, mask.get(P_MOMENT, -1), scene.render.fps / scene.render.fps_base, whole)


def _drop_frames(settings, mask):
    """(1.43) (first frame, frames) the creature falls from the sky over (become.drop_frames), or None."""
    if mask is None or not mask.get(P_OWN):
        return None
    scene = settings.id_data
    return become.drop_frames(settings, mask.get(P_MOMENT, -1), scene.render.fps / scene.render.fps_base)


def _steam_frames(settings, mask, back, big=None):
    """(1.43) (first frame, frames) steam rises off the new model over: from the big moment (or without one placed
    the big frame `big`) for Steam Time seconds, and on to just after it has turned back into her (`back`); None when
    off or there is neither."""
    moment = mask.get(P_MOMENT, -1) if mask is not None else -1
    if moment is None or moment < 0:
        moment = big if big is not None else -1
    if not settings.steam_enable or moment is None or moment < 0:
        return None
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    until = float(moment) + settings.steam_time * fps
    if back is not None:
        until = max(until, back[0] + back[1] + STEAM_AFTER * fps)
    return float(moment), until - float(moment)


STEAM_AFTER = 0.3  # (1.43) seconds the steam goes on after the creature has turned back into her
LAND_REACH = 0.3  # (1.44) a landing piece slides or closes in from this share of her height away ...
LAND_TILT = 0.44  # ... or clicks down from this tilt (radians, 25 degrees)
SPARK_REACH = 0.06  # ... and its sparks fly this share of her height


def _update_landing(settings, mask, objects):
    """(1.44) Mark the new outfit's points with how their pieces land (Landing Moves; none otherwise) and key the
    picture's shake as they lock on (Lock Shake): [what shakes it (compositor.update_shake)]."""
    pieces = settings.entrance == "ASSEMBLE"
    targets = [ob for ob in objects if ob.type == "MESH" and ob.get(P_ROLE) == "TARGET"]
    for ob in targets:
        if pieces and settings.land_moves and settings.fly_from != "HINGE":
            landing.mark(ob)
        else:
            landing.clear(ob)
    shake = pieces and settings.lock_shake > 0.0
    curves = _scale_curves(mask) if shake else []
    keys = curves[0].keyframe_points if curves else []
    values = landing.shake_values(mask, targets, curves[0], keys[0].co[0], keys[-1].co[0]) if len(keys) >= 2 else {}
    landing.key_shake(mask, values)
    return [(mask, landing.P_SHAKE, settings.lock_shake)] if values else []


def _cues(settings, mask, big, face, back):
    """(1.50) The moments worth a cue, in the scene's frames: [(kind (cues.NAMES), frame, frames it lasts, the body
    parts clicking on)]. `big` the big moment's frame, `face` what the symbiote's face does (_face_beats), `back` when
    the creature turns back into her (_back_frames)."""
    out = []

    def add(kind, frame, lasts=0.0, parts=""):  # (from the transformation's own time to the scene's)
        at = clock.scene_frame(mask, frame)
        out.append((kind, at, clock.scene_frame(mask, frame + lasts) - at if lasts > 0.0 else 0.0, parts))

    first = _first_key(mask)
    if first is not None:
        add("START", first)
    wave = float(mask.get(P_WAVE, 0.0))
    if settings.cover_style == "SWATCH" and first is not None and wave > 0.0:  # (1.51) the colour card's flips
        camera = shots.carrier(settings.id_data, mask)
        moment = _frame_at(mask, _finale_start(settings, wave, mask))
        if moment is not None and camera is not None and camera.type == "CAMERA":
            for frame in photo.plan_for(settings, moment, clock.scene_frame(mask, first))["flips"]:
                out.append(("FLIP", frame, 0.0, ""))  # (keyed by the scene's frames)
    parts = mask.get(P_PARTS)
    if parts is not None and settings.entrance == "ASSEMBLE":
        for k, names in enumerate(parts["turns"]):
            frame = _frame_at(mask, _part_mark(parts, k))
            if frame is not None:
                add("CLICK", frame, parts=names)
    if big is not None:
        out.append(("MOMENT", float(big), 0.0, ""))  # (the same frame in both times)
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    span = face["roar"] if face is not None else None
    if span is None and big is not None and mask.get(P_OWN) and settings.become_roar:
        span = become.roar_frames(settings, big, fps)
    if span is not None:
        add("ROAR", span[0], span[1] - span[0])
    if face is not None and face["split"] is not None:
        add("SPLIT", face["split"][0])
    retract = _retract_frames(settings, mask) if settings.venom_enable else None
    if retract is not None:
        add("SNAP_BACK", *retract)
    if back is not None:
        add("TURN_BACK", *back)
    return out


def _update_cues(settings, mask, big, face, back, shakes):
    """(1.50) Mark the cues on the timeline (Timeline Markers) and shake the picture at them (Impact Shake, with the
    impact frames) on top of `shakes`, what shakes it already (the pieces locking on)."""
    scene = settings.id_data
    found = _cues(settings, mask, big, face, back)
    cues.mark(scene, found if settings.cue_markers else [])
    pixels = settings.impact_shake if settings.impact_enable else 0.0
    values = cues.shake_values(found, scene.render.fps / scene.render.fps_base) if pixels > 0.0 else {}
    holder = clock.ensure(mask) if values else clock.find(mask)
    if holder is not None:
        clock.key_scalar(holder, clock.SHAKE, values)
    try:
        compositor.update_shake(scene, shakes + ([(holder, clock.SHAKE, pixels)] if values else []))
    except RuntimeError:  # (no compositor output)
        pass


STEAM_RISE = 0.25  # ... how far a puff rises in its life (a share of her height)


def _back_gone(back):
    """(first frame, frames) the creature is gone and she is back over, from its far ends in (1.42)."""
    return back[0] + become.BACK_GONE * back[1], (1.0 - become.BACK_GONE) * back[1]


def _far_from(ob, centre):
    """The farthest of mesh `ob`'s points from `centre` at rest (object space)."""
    co = np.empty(len(ob.data.vertices) * 3, dtype=np.float32)
    ob.data.vertices.foreach_get("co", co)
    if not len(co):
        return 0.0
    return float(np.linalg.norm(co.reshape(-1, 3) - np.array(tuple(centre), dtype=np.float32), axis=1).max())


def _back_retract(ob, settings):
    """(1.42) The ball the creature's mesh `ob` is left in as it turns back into her, as _update_layer's `retract`:
    (centre, radius, width, first frame, frames) in its object space; None when it does not turn back."""
    back = _back_frames(settings, settings.mask)
    if back is None or ob.get(P_ROLE) != "TARGET":
        return None
    centre = _retract_centre(ob)
    if centre is None:
        return None
    height = max(settings.size_reference, 1e-3) / _object_scale(ob)
    return (tuple(centre), _far_from(ob, centre) + RETRACT_RIM * height, RETRACT_RIM * height) + _back_gone(back)


def _retract_centre(ob):
    """Where in her chest the goo snaps back to, in mesh `ob`'s object space (rest): the middle of her chest bone;
    None without one."""
    arm = mdl.find_armature(ob)
    if arm is None:
        return None
    bone = next((arm.data.bones[n] for n in venom.BACK_CHEST if n in arm.data.bones), None)
    if bone is None:
        return None
    return ob.matrix_world.inverted() @ arm.matrix_world @ ((bone.head_local + bone.tail_local) / 2.0)


def _face_beats(settings, mask):
    """When the symbiote's face does what (materials.face_beats: the eyes, the grin, the roar, the mask splitting), or
    None (no eyes on a goo coat, or the goo never reaches her eyes)."""
    if not (settings.layer_enable and settings.layer_style == "GOO" and settings.venom_eyes) or mask is None:
        return None
    when = _symbiote_eye_frames(settings, mask)
    if when is None:
        return None
    scene = settings.id_data
    retract = _retract_frames(settings, mask)
    beats = materials.face_beats(when[0], when[1], scene.render.fps / scene.render.fps_base, settings.venom_teeth,
                                 (settings.venom_split_after, settings.venom_split_hold) if settings.venom_split
                                 else None, settings.venom_roar_time if settings.venom_roar else 0.0,
                                 retract[0] if retract is not None else None)
    beats["fangs"] = bool(settings.venom_teeth and getattr(settings, "venom_fangs", False))  # (1.33)
    return beats


INERTIA_LEAD = 1.0  # 1.30: seconds before the front sets off the spring starts following her, at rest
INERTIA_MOST = 1500  # ... and the most frames it follows her for


def _back_lag_drivers(objects, mask, back):
    """(1.30) The Back Lag input of our modifier on the mesh `back` driven by the clock's keyed lag; zero (no driver)
    on every other mesh of the effect."""
    for ob in objects:
        if ob.type != "MESH":
            continue
        for mod in ob.modifiers:
            group = mod.node_group if mod.type == "NODES" else None
            if group is None or group.name not in (TARGET_GROUP, BASE_GROUP):
                continue
            ident = input_identifiers(group).get("Back Lag")
            if ident is None:
                continue
            path = 'modifiers["%s"]["%s"]' % (mod.name, ident)
            for k in range(3):
                ob.driver_remove(path, k)
            if ob == back:
                for k in range(3):
                    clock.drive_value(ob, path, mask, clock.BACK_LAG, component=k, index=k)
            else:
                mod[ident] = (0.0, 0.0, 0.0)


def _update_inertia(settings, mask, objects):
    """1.30: the tongue and the big tendrils off her back swing behind the way her head and her back move
    (inertia.py): her armature played through once, a spring following each, its lag keyed frame by frame; nothing
    when Inertia is 0 or there is neither. 1.50: Whip on the Beat kicks the big tendrils on the first beat of each bar
    of the music (with Inertia at 0 too)."""
    scene = settings.id_data
    strength = float(getattr(settings, "venom_inertia", 0.0)) if settings.venom_enable else 0.0
    whip = float(getattr(settings, "venom_whip", 0.0)) if settings.venom_enable and settings.beat_sync else 0.0
    bars = beats.bar_starts()[0] if whip > 0.0 else []
    whip = whip if bars else 0.0
    tongue = roar.tongue(mask)
    tmod = next((m for m in tongue.modifiers if m.type == "NODES"), None) if tongue is not None else None
    tid = input_identifiers(tmod.node_group).get("Lag") if tmod is not None and tmod.node_group else None
    back = next((ob for ob in objects if ob.type == "MESH" and venom.skeleton(ob) is not None
                 and venom.skeleton(ob).get(venom.P_BACK, 0)), None)
    models = _models(settings)
    arm = models[0].armature if models else None
    if models and mask.get(P_OWN):  # (1.36: the big tendrils ride the new creature's own back)
        arm = models[-1].armature
    head = next((n for n in motion.HEAD if arm is not None and n in arm.pose.bones), None)
    chest = next((n for n in venom.BACK_CHEST if arm is not None and n in arm.pose.bones), None)
    want_tongue = strength > 0.0 and tongue is not None and tid is not None and head is not None
    want_back = (strength > 0.0 or whip > 0.0) and back is not None and chest is not None
    if not want_tongue and tongue is not None and tid is not None:
        inertia.clear(tongue, tmod, tid)
    if not want_back:
        inertia.clear(mask=mask)
        _back_lag_drivers(objects, mask, None)
    if not (want_tongue or want_back):
        return
    fps = scene.render.fps / scene.render.fps_base
    first = _first_key(mask)
    first = settings.frame_start if first is None else first
    retract = _retract_frames(settings, mask)
    start = int(first - INERTIA_LEAD * fps)
    last = max(scene.frame_end, settings.frame_end, int(retract[0] + retract[1]) + 2 if retract else 0)
    frames = list(range(start, min(last, start + INERTIA_MOST) + 1))
    face = _face_beats(settings, mask)
    joints = [b for b in (head if want_tongue else None, chest if want_back else None) if b]
    extra = (str(mask.get(timewarp.P_KEY, "")), str(face.get("roar") if face else None), round(settings.body_grow, 4),
             str(retract), tuple(joints))
    key = inertia._motion_key(scene, arm, frames, extra)
    hidden = list({ob for m in models for ob in m.meshes} | {ob for ob in objects if ob.type == "MESH"}
                  | {ob for ob in roar.objects(mask) if ob.type == "MESH"})
    mats = inertia.play(scene, arm, joints, frames, hidden, key)
    height = max(settings.size_reference, 1e-3)
    if want_tongue:
        sig = repr((key, round(strength, 4)))
        if tongue.get(inertia.P_KEY) != sig:
            lag = inertia.tongue_lag(scene, arm, head, tongue, mats[head], strength, roar.TONGUE_LENGTH * height)
            inertia.key_tongue(tongue, tmod, tid, frames, lag)
            tongue[inertia.P_KEY] = sig
    if want_back:
        holder = clock.ensure(mask)
        hits = [int(round(f)) - frames[0] for f in bars if frames[0] <= int(round(f)) <= frames[-1]]
        sig = repr((key, round(strength, 4), back.name, round(whip, 4), hits))
        if holder.get(inertia.P_KEY) != sig:
            spine, forward, up = venom.back_frame(back)
            bone = arm.data.bones[chest]
            turn = back.matrix_world.to_3x3().normalized()
            axes = (turn @ Vector(-forward), turn @ Vector(up), turn @ Vector(up).cross(Vector(forward)))
            lag = inertia.back_lag(scene, chest, arm.matrix_world @ bone.matrix_local, back.matrix_world @ Vector(spine),
                                   back, mats[chest], strength, settings.venom_back_length * height, whip, hits, axes)
            clock.key_vector(holder, clock.BACK_LAG, frames, lag)
            holder[inertia.P_KEY] = sig
        _back_lag_drivers(objects, mask, back)


def _first_key(mask):
    """The frame of the mask's first key (where the front sets off); None without keys."""
    curves = _scale_curves(mask) if mask is not None else []
    keys = curves[0].keyframe_points if curves else []
    return float(keys[0].co[0]) if len(keys) else None


EYE_SHIFT = (0.15, 0.1)  # the symbiote's eyes sit this far out and up from her eyes (in eye distances)


def _evil_spots(settings, mask, objects):
    """(1.38) Where the lamps of the evil eyes go (evil.sync_lamps): [(the armature that moves the face, its head bone,
    world point at rest)], a little in front of each eye: a new creature's own (found in its texture: Becomes Another
    Model) or the ones drawn on the goo coat (Symbiote Eyes); [] without either."""
    if not getattr(settings, "venom_evil_eyes", False) or getattr(settings, "venom_evil_light", 0.0) <= 0.0:
        return []
    own = bool(mask.get(P_OWN))
    if not own and not (settings.layer_enable and settings.layer_style == "GOO" and settings.venom_eyes):
        return []
    for ob in [o for o in objects if o.type == "MESH" and o.get(P_ROLE) == "TARGET"]:
        arm = next((m.object for m in ob.modifiers if m.type == "ARMATURE" and m.object is not None), None)
        head = next((n for n in motion.HEAD if arm is not None and n in arm.data.bones), None)
        if head is None:
            continue
        mw = ob.matrix_world
        if own:
            eyes = evil.creature_eyes(ob)[0]
            centres = [mw @ Vector(tuple(float(v) for v in middle)) for middle, _half in eyes]
            if len(centres) == 1:  # (a visor: as wide as it is)
                apart = (mw.to_3x3() @ Vector((2.0 * float(eyes[0][1][0]), 0.0, 0.0))).length
            else:
                apart = (centres[1] - centres[0]).length if len(centres) == 2 else 0.0
        else:
            found = _symbiote_eyes(ob, settings)
            if found is None:
                continue
            centres = [mw @ Vector(found[0]), mw @ Vector(found[1])]
            apart = (centres[1] - centres[0]).length
        if not centres or apart <= 1e-9:
            continue
        ahead = (arm.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()  # (an MMD model faces -Y)
        return [(arm, head, c + ahead * (evil.LAMP_AHEAD * apart)) for c in centres]
    return []


def _symbiote_eyes(ob, settings):
    """(left centre, right centre, axis from the left to the right, eye distance, 1.0) of the symbiote's eyes on mesh
    `ob` (1.27), in its object space (where its rest position is): her eye bones' heads, shifted a little out and up;
    None without eye bones."""
    arm = mdl.find_armature(ob)
    if arm is None:
        return None
    bones = arm.data.bones
    found = [next((bones[n] for n in names if n in bones), None) for names in motion.EYES]
    if any(b is None for b in found):
        return None
    to_mesh = ob.matrix_world.inverted() @ arm.matrix_world
    left, right = (to_mesh @ b.head_local for b in found)
    axis = right - left
    size = axis.length
    if size < 1e-6:
        return None
    axis.normalize()
    up = Vector((0.0, 0.0, 1.0))
    shift = EYE_SHIFT[0] * size * axis + EYE_SHIFT[1] * size * up
    return (tuple(left - EYE_SHIFT[0] * size * axis + EYE_SHIFT[1] * size * up), tuple(right + shift), tuple(axis),
            size, 1.0)


def _face_guess(ob):
    """(1.36) Where the face of a model without eye bones is, to time the front's arrival at it: as _symbiote_eyes
    (left centre, right centre, the axis between them, their distance, 1.0; mesh `ob`'s object space) guessed from the
    vertices its head bone moves: two spots on their front, a third of their width apart, 0.6 of their height up.
    None without a head bone or such vertices on this mesh."""
    arm = mdl.find_armature(ob)
    head = next((arm.data.bones[n] for n in motion.HEAD if n in arm.data.bones), None) if arm is not None else None
    group = ob.vertex_groups.get(head.name) if head is not None else None
    if group is None:
        return None
    me = ob.data
    index = group.index
    mine = [v.index for v in me.vertices if any(g.group == index and g.weight > 0.5 for g in v.groups)]
    if len(mine) < 30:
        return None
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    to_arm = np.array(arm.matrix_world.inverted() @ ob.matrix_world, dtype=np.float64)
    pts = co.reshape(-1, 3)[mine] @ to_arm[:3, :3].T + to_arm[:3, 3]  # (armature space: an MMD model faces -Y)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    wide = hi[0] - lo[0]
    if wide <= 1e-9:
        return None
    middle = np.array(((lo[0] + hi[0]) / 2.0, lo[1] + 0.2 * (hi[1] - lo[1]), lo[2] + 0.6 * (hi[2] - lo[2])))
    to_mesh = ob.matrix_world.inverted() @ arm.matrix_world
    left = to_mesh @ Vector(middle - np.array((wide / 6.0, 0.0, 0.0)))
    right = to_mesh @ Vector(middle + np.array((wide / 6.0, 0.0, 0.0)))
    axis = right - left
    size = axis.length
    if size < 1e-9:
        return None
    return tuple(left), tuple(right), tuple(axis.normalized()), size, 1.0


BECOME_OVER = 0.12  # (1.36) all of the old model is gone this far (a share of her height) past her head bone
BULGE_REACH = 0.3  # (1.40) the lumps under her skin start this far (a share of her height) ahead of the edge


def _head_arrival(model, values):
    """(1.36) The arrival distance at the model's head bone (the vertex nearest to it; world units), None without."""
    bones = model.armature.data.bones if model.armature is not None else {}
    head = next((bones[n] for n in motion.HEAD if n in bones), None)
    if head is None:
        return None
    spot = np.asarray(model.armature.matrix_world @ head.head_local, dtype=np.float64)
    best = None
    for ob, v in zip(model.meshes, values):
        pts = mdl.rest_points_world(ob)
        if len(pts):
            d = np.linalg.norm(pts - spot, axis=1)
            k = int(d.argmin())
            if best is None or d[k] < best[0]:
                best = (float(d[k]), float(v[k]))
    return best[1] if best is not None else None


PACE_FAR = 0.25  # (1.36.1) the marks the pace is read at: this share of the farthest one's distance or farther


def pace_factor(pairs):
    """(1.36.1) The pace from (old model's, new model's) arrival distances at the same marks: the median of their
    ratios at the marks far from where the fronts set off (PACE_FAR: the hands and feet are reached at once on both,
    their ratios say nothing). A median: one mark that sits on another part of one body does not pull it (least squares
    did); 1.0 when no mark tells."""
    far = max((b for _a, b in pairs), default=0.0)
    ratios = sorted(a / b for a, b in pairs if b > max(PACE_FAR * far, 1e-9) and a > 1e-9)
    if not ratios:
        return 1.0
    middle = len(ratios) // 2
    return ratios[middle] if len(ratios) % 2 else 0.5 * (ratios[middle - 1] + ratios[middle])


def _pace(base, old_values, target, new_values):
    """(1.36) What the new creature's own arrival distances are to be multiplied by for its front to keep pace with
    the old model's: as far along at its head, its neck, its hips, its hands and its feet (the bones both have;
    pace_factor). The hips by the lower-body bone (1.36.1: an MMD model's centre bone is a handle, put anywhere)."""
    def at(model, values, point):
        best, found = None, 0.0
        for ob, v in zip(model.meshes, values):
            pts = mdl.rest_points_world(ob)
            if not len(pts):
                continue
            d = np.linalg.norm(pts - np.asarray(point, dtype=np.float64), axis=1)
            k = int(d.argmin())
            if best is None or d[k] < best:
                best, found = float(d[k]), float(v[k])
        return found

    def marks(model):
        bones = model.armature.data.bones
        out = []
        for names in (motion.HEAD, motion.NECK, become.HIPS) + tuple(arrival.LIMB_BONES):
            bone = next((bones[n] for n in names if n in bones), None)
            out.append(None if bone is None else model.armature.matrix_world @ bone.head_local)
        return out

    return pace_factor([(at(base, old_values, old), at(target, new_values, new))
                        for old, new in zip(marks(base), marks(target)) if old is not None and new is not None])


_EYE_FRAMES = {}  # the symbiote's eye frames of a build, keyed by what they depend on (one scan a sync)


def _symbiote_eye_frames(settings, mask):
    """(frame the goo coat reaches her eyes, frame it leaves them): from the arrival of the new outfit's vertices
    round the eye centres, the earliest of its meshes (her face surface; the eyeballs behind it arrive later), and the
    undersuit's width behind the edge. None when the goo never gets there."""
    meshes = [ob for ob in effect_objects(mask) if ob.type == "MESH" and ob.get(P_ROLE) == "TARGET"]
    stays = settings.layer_stay or getattr(settings, "venom_retract", False)  # (1.29: it stays until it snaps back)
    layer = _layer(settings, float(mask.get(P_WAVE, 0.0)))
    key = (mask.name, float(mask.get(P_WAVE, 0.0)), mask.get(P_PATH, ""), settings.seeds, settings.frame_start,
           settings.frame_end, round(layer, 6), stays, tuple(ob.name for ob in meshes))
    if key in _EYE_FRAMES:
        return _EYE_FRAMES[key]
    _EYE_FRAMES.clear()
    reach = None
    for ob in meshes:
        eyes = _symbiote_eyes(ob, settings) or _face_guess(ob)  # (1.36: a creature without eye bones)
        if eyes is None:
            continue
        me = ob.data
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        centres = np.array([eyes[0], eyes[1]], dtype=np.float32)
        near = np.minimum(np.linalg.norm(co - centres[0], axis=1), np.linalg.norm(co - centres[1], axis=1)) \
            < 0.6 * eyes[3]
        if int(near.sum()) < 10:
            continue
        attr = me.attributes.get(ATTR_ARRIVAL)
        if attr is not None:
            values = np.empty(len(me.vertices), dtype=np.float32)
            attr.data.foreach_get("value", values)
            there = float(np.median(values[near])) * _object_scale(ob)
        else:
            there = float(np.median(np.linalg.norm(mdl.rest_points_world(ob)[near]
                                                   - np.asarray(mask.matrix_world.translation), axis=1)))
        reach = there if reach is None else min(reach, there)
    when = None
    if reach is not None:
        cover = _frame_at(mask, reach)
        if cover is not None:
            back = None if stays else _frame_at(mask, reach + layer)
            when = (float(cover), float(back) if back is not None else float(cover) + 1e6)
    _EYE_FRAMES[key] = when
    return when


def _update_paint(ob, settings):
    height = max(settings.size_reference, 1e-3) / _object_scale(ob)  # (the cells sit on the rest position)
    for mat in _glow_materials(ob, settings):
        if settings.paint_style != "NONE":
            materials.add_paint(mat)
            # line art 0, ink wash 1, the digital rain 2
            materials.update_paint(mat, float(PAINT_STYLES.index(settings.paint_style) - 1), settings.paper_color,
                                   settings.ink_color, PAINT_CELL * height, settings.glow_color, CODE_CELL * height)
        else:
            materials.remove_paint(mat)


def _update_print(ob, settings, mask):
    """1.14: the newest layers of the print glow, with the lines between the layers (printed layer by layer)."""
    rec = printer.record(mask) if mask.get(P_PATH) == "PRINT" else None
    scale = _object_scale(ob)
    for mat in _glow_materials(ob, settings):
        if rec is not None:
            materials.add_print(mat)
            # the layers start at the feet: rec["lo"] along the up axis, in the mesh's own space
            foot = ob.matrix_world.inverted() @ (Vector(rec["axis"]) * rec["lo"])
            materials.update_print(mat, settings.glow_color, settings.edge_glow_strength, rec["layer"] / scale,
                                   foot.z)
        else:
            materials.remove_print(mat)


def _update_surface(ob, settings):
    height = max(settings.size_reference, 1e-3) / _object_scale(ob)
    cell = SURFACE_CELL * height
    for mat in _glow_materials(ob, settings):
        if settings.old_surface != "NONE":
            materials.add_surface(mat, settings.old_surface)
            materials.update_surface(mat, settings.surface_color, settings.glow_color, cell, settings.venom_metallic,
                                     settings.ice_clarity, CODE_CELL * height, settings.venom_sheen,
                                     settings.venom_pulse)
            if settings.old_surface == "INK":  # its drawing uses the paint colours (and its cells)
                materials.update_paint(mat, 1.0, settings.paper_color, settings.ink_color,
                                       PAINT_CELL * max(settings.size_reference, 1e-3) / _object_scale(ob))
        else:
            materials.remove_surface(mat)


def _update_husk(ob, settings):
    """The husk: every material of the old outfit (its head and hair are left behind too) shows it as the husk style."""
    for slot in ob.material_slots:
        mat = slot.material
        if mat is None or mat.name == WIRE_MATERIAL:
            continue
        if settings.exit_style == "HUSK":
            materials.add_husk(mat)
            materials.update_husk(mat, settings.husk_style, settings.glow_color)
        else:
            materials.remove_husk(mat)


def _venom_owners(objects):
    """The meshes the symbiote's tendrils run over: the old outfit's, or the new one's when there is no old one."""
    meshes = [ob for ob in objects if ob.type == "MESH" and ob.get(P_ROLE) in ("BASE", "TARGET")]
    role = "BASE" if any(ob.get(P_ROLE) == "BASE" for ob in meshes) else "TARGET"
    return [ob for ob in meshes if ob.get(P_ROLE) == role]


def _venom_counts(owners, settings):
    """(1.34) (tendrils, strands) on each of the meshes the tendrils run over, by name: Tendril Count and Strand Count
    on the biggest of them (its unlocked area) and as many for their area on the others. Each mesh had the full counts:
    on a model in many pieces her face, her eyes and every ribbon were crowded with as many as her whole body (a nest of
    thin black wires over her head as the camera pushed in)."""
    areas = {ob.name: mdl.free_area(ob) for ob in owners}
    most = max(areas.values(), default=0.0)
    return {name: (int(round(settings.venom_tendrils * (area / most if most > 0.0 else 1.0))),
                   int(round(settings.venom_strands * (area / most if most > 0.0 else 1.0))))
            for name, area in areas.items()}


def _update_venom(settings, mask, objects):
    """Trace the tendrils and strands when the symbiote is on (again when what they depend on or the mesh changed),
    drop them when it is off. Returns the goo material (None when off)."""
    owners = _venom_owners(objects) if settings.venom_enable else []
    height = max(settings.size_reference, 1e-3)
    # (1.36) another creature on its own skeleton: the big tendrils grow off ITS back (the new outfit's mesh there
    # carries them, and nothing else)
    creature = None
    if owners and mask.get(P_OWN) and settings.venom_back > 0:
        creature = venom.back_mesh([ob for ob in objects if ob.type == "MESH" and ob.get(P_ROLE) == "TARGET"], height)
    for ob in objects:
        if ob.type == "MESH" and ob not in owners and ob != creature and venom.skeleton(ob) is not None:
            venom.remove(ob)
    if not owners:
        return None
    arrival_path = mask.get(P_PATH, "SPHERE") != "SPHERE"
    scene = settings.id_data
    back = venom.back_mesh(owners, height) if settings.venom_back > 0 and not mask.get(P_OWN) else None  # (1.29)
    if creature is not None and not venom.matches(creature, venom.signature(settings, _object_scale(creature), True,
                                                                             (0, 0))):
        venom.build(creature, venom.field_values(creature, mask.matrix_world.translation, arrival_path), settings,
                    height, scene, (), None, True, (0, 0))
    # strands are also looked for in the poses the body takes while it transforms (1.32: sampled for all the meshes
    # to trace in one pass over those frames)
    start, end = settings.frame_start, max(settings.frame_end, settings.frame_start + 1)
    frames = [int(round(start + (end - start) * (i + 1) / (venom.POSES + 1))) for i in range(venom.POSES)]
    counts = _venom_counts(owners, settings)  # (1.34: by their area)
    stale = [ob for ob in owners
             if not venom.matches(ob, venom.signature(settings, _object_scale(ob), ob == back, counts[ob.name]))]
    if stale and settings.venom_strands > 0:
        venom.sample_poses_many(scene, stale, frames, objects)
    for ob in stale:
        values = venom.field_values(ob, mask.matrix_world.translation, arrival_path)
        poses, key = venom.sample_poses(scene, ob, frames, objects) if settings.venom_strands > 0 else ([], None)
        venom.build(ob, values, settings, height, scene, poses, key, ob == back, counts[ob.name])
    if settings.venom_look == "FIBRES":  # (1.42: muscle fibres)
        fibres = materials.ensure_fibre_material()
        materials.update_fibre_material(settings.venom_color)
        return fibres
    goo = materials.ensure_goo_material()
    materials.update_goo_material(settings.venom_color, GOO_CELL * height, settings.venom_metallic,
                                  settings.venom_sheen, settings.venom_pulse)
    return goo


def _update_ribbons(settings, mask, snap):
    """Create / recreate / remove the limb ribbons and the cocoon's silk threads to match the panel (they need the
    built effect); the threads snap at the mask radius `snap` (None: after the edge)."""
    meshes = [ob for ob in effect_objects(mask) if ob.type == "MESH"]
    old = [ob for ob in meshes if ob.get(P_ROLE) == "BASE"]
    collection = mask.users_collection[0] if mask.users_collection else settings.id_data.collection
    height = max(settings.size_reference, 1e-3)
    for kind, wanted, around in ((ribbons.LIGHT, settings.ribbon_enable, meshes),
                                 (ribbons.SILK, settings.old_surface == "SILK" and settings.silk_threads, old)):
        current = ribbons.ribbon_objects(mask, kind)
        if not wanted or any(ribbons.stale(ob, settings) for ob in current):
            ribbons.remove(mask, kind)
            current = []
        if wanted and not current and around:
            owner = next((ob for ob in around if ob.get(P_ROLE) == "BASE"), around[0])
            ribbons.create(settings, mask, around, mdl.find_armature(owner), height, collection, kind)
    ribbons.sync(settings, mask, snap)


def _update_ring(settings, mask, beat):
    """Create / remove the front's decoration to match the panel (sweeps and the spiral only) and push its values."""
    layout = mask.get(P_LAYOUT)
    current = rings.ring_objects(mask)
    if not settings.ring_enable or layout is None:
        if current:
            rings.remove(mask)
        return
    if not current:
        root = bpy.data.objects.get(mask.get(P_ROOT, ""))
        collection = mask.users_collection[0] if mask.users_collection else settings.id_data.collection
        rings.create(mask, layout, root, collection)
    rings.sync(settings, mask, layout.to_dict(), beat)


def _update_world(settings, mask, wave, big):
    """Create / remove the world change to match the panel and push its values: it opens round the middle of the
    body, past wherever the camera is while it is there."""
    current = domain.world_objects(mask)
    meshes = [ob for ob in effect_objects(mask) if ob.type == "MESH" and ob.get(P_ROLE) in ("BASE", "TARGET")]
    if not settings.domain_enable or wave <= 0.0 or not meshes:
        if current:
            domain.remove(mask)
        return
    if not current:
        collection = mask.users_collection[0] if mask.users_collection else settings.id_data.collection
        domain.create(mask, collection)
    lo, hi = mdl.rest_bounds(meshes)
    height = max(hi.z - lo.z, 1e-3)
    centre = _focus(mask)
    open_end, close_start, close_end = _world_times(settings, wave, big)
    last = _frame_at(mask, close_end)
    first = settings.frame_start
    last = int(last) if last is not None else max(settings.frame_end, first + 1)
    reach = domain.camera_reach(settings.id_data, mask, centre, first, last, height)
    models = _models(settings)
    fold = _fold_times(settings, wave, big)
    if fold is not None:  # 1.17: the world folding round her
        fold["shell"], fold["sky"] = _fold_size(settings.id_data, mask, centre, lo.z, height, reach,
                                                _frame_at(mask, big))
    blink = None
    if settings.domain_arrive == "BLINK":  # 1.18: eyelids shut as it comes and as it goes (it does not close itself)
        into, out = _frame_at(mask, big * (1.0 - settings.domain_open)), _frame_at(mask, close_start)
        if into is not None and out is not None:
            blink = (into, max(out, into + 2.0))
        close_start, close_end = 1e9, 1e9 + 1.0
    domain.sync(settings, mask, centre, lo.z, height, open_end, close_start, close_end, reach,
                models[0].armature if models else None, fold, blink, _frame_at(mask, big))


def _unstep(mask):
    """Take the camera flash's steps (keys of type STEP_KEY) out of the mask's keys, giving its own keys back their
    interpolation."""
    saved = str(mask.get(P_STEPPED, "")).split(",") if mask.get(P_STEPPED) else []
    for fc in _scale_curves(mask):
        points = fc.keyframe_points
        for k in reversed([k for k in points if k.type == STEP_KEY]):
            points.remove(k)
        for k, how in zip(points, saved):
            k.interpolation = how
        fc.update()
    if P_STEPPED in mask:
        del mask[P_STEPPED]


def _step(mask, frames):
    """Hold the mask's growth between the camera flashes at `frames` (sorted), stepping on at each to where it would
    have grown by then: constant keys of type STEP_KEY, the mask's own keys before the last flash constant too."""
    curves = _scale_curves(mask)
    if not curves or not frames:
        return
    mask[P_STEPPED] = ",".join(k.interpolation for k in curves[0].keyframe_points)
    for fc in curves:
        values = [fc.evaluate(f) for f in frames]
        own = [k.co[0] for k in fc.keyframe_points]
        for k in fc.keyframe_points:
            if k.co[0] < frames[-1]:
                k.interpolation = "CONSTANT"
        for i, (f, v) in enumerate(zip(frames, values)):
            if any(abs(f - x) < 1e-3 for x in own):  # (a key of the mask's own there: a step key would replace it,
                continue                            # and _unstep would then take it away)
            k = fc.keyframe_points.insert(f, v, options={"FAST"})
            k.type = STEP_KEY
            k.interpolation = "CONSTANT" if i < len(frames) - 1 else "LINEAR"
        fc.update()


def _spread_flashes(start, moment, count, beat_frames):
    """`count` flash frames spread evenly from the start to the big moment (the last at it), each on the nearest beat
    when there are beats (a beat no further than half the gap)."""
    gap = (moment - start) / float(max(count, 1))
    frames = []
    for k in range(1, count + 1):
        f = start + k * gap if k < count else moment
        near = min(beat_frames, key=lambda b: abs(b - f)) if beat_frames and k < count else None
        if near is not None and abs(near - f) <= 0.5 * gap and start < near < moment:
            f = near
        frames.append(float(round(f)) if k < count else float(f))
    return sorted(set(f for f in frames if f > start))


def _smoke_material(settings):
    """The smoke puff's material: white smoke, or the toon explosion's fire burning out into black smoke."""
    if settings.entrance != "POOF":
        return None
    if settings.smoke_style == "BOOM":
        return materials.ensure_explosion_material()
    return materials.ensure_smoke_material()


def _update_lights(settings, mask, wave, big):
    """1.12: the follow spot (Under the Spotlight) and the spray's mist (Sprayed On) from what building found, lights
    out round the transformation, the camera flash at the big moment `big` (a mask radius: the swap, or the new outfit
    complete), the change stepping on with its flashes, the lens streaks."""
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    height = max(settings.size_reference, 1e-3)
    rec = mask.get(P_LIT)
    rec = rec.to_dict() if rec is not None else {}
    kind = rec.get("kind")
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    lights.sync_spot(settings, mask, rec if kind == "SPOTLIGHT" else None, height, collection)
    lights.sync_mirror(settings, mask, rec if kind == "MIRROR" else None, height, collection)
    mist.sync(settings, mask, rec if kind == "SPRAY" else None, height, collection, sampling.SPRAY_ANGLE)
    _unstep(mask)
    moment = _frame_at(mask, big) if wave > 0.0 else None
    lights.sync_dim(settings, mask, settings.frame_start, None if moment is None else moment + LIGHTS_BACK * fps)
    frames = []
    if moment is not None and settings.flash_enable:
        beat_frames = beats.beat_frames() if settings.beat_sync else []
        if settings.flash_steps and settings.direction == "GROW":
            frames = _spread_flashes(settings.frame_start, moment, settings.flash_count, beat_frames)
            _step(mask, frames)
        else:
            frames = lights.flash_frames(moment, settings.flash_count, beat_frames, fps)
    lights.sync_flash(settings, mask, frames, height, scene.camera)
    # the toon explosion's light, from where the outfits are, at the moment
    boom = settings.entrance == "POOF" and settings.smoke_style == "BOOM" and moment is not None
    models = _models(settings)
    middle = None
    if boom and models:
        lo, hi = mdl.rest_bounds([ob for m in models for ob in m.meshes])
        middle = (lo + hi) * 0.5
    lights.sync_boom(settings, mask, settings.frame_start if boom else None, moment, middle, height, collection)
    if settings.streaks:
        try:
            compositor.add_streaks(scene)
        except RuntimeError:
            pass
    compositor.update_streaks(scene, moment if settings.streaks else None, fps)


def _update_shell(settings, mask, wave, big):
    """Create / remove the shell round the dancer to match the panel and push its timing: it forms over a share of the
    way to the big moment `big` (a mask radius) and goes then."""
    meshes = [ob for ob in effect_objects(mask) if ob.type == "MESH" and ob.get(P_ROLE) in ("BASE", "TARGET")]
    if not settings.shell_enable or wave <= 0.0 or not meshes:
        shell.remove(mask)
        return
    lo, hi = mdl.rest_bounds(meshes)
    models = _models(settings)
    spot = Vector(((lo.x + hi.x) / 2.0, (lo.y + hi.y) / 2.0, lo.z))
    go_end = big + SHELL_GO * wave
    reach = float(mask.get(P_REACH, 0.0))
    if reach > 0.0:  # (the shell shows while the mask is short of its end: the mask must get past it, on the beat too)
        go_end = min(go_end, reach * (1.0 - 1e-4))
    shell.sync(settings, mask, spot, lo.z, max(hi.z - lo.z, 1e-3), max(settings.shell_form * big, 1e-4), big,
               go_end, models[0].armature if models else None)


def _particle_object(settings):
    """Object the old outfit's particles are made of (built-in petal / butterfly, or the user's)."""
    if settings.particles == "OBJECT":
        return settings.particle_object
    if settings.particles in particles.NAMES:
        return particles.ensure_asset(settings.particles, settings.id_data)
    return None


def _radius_step(mask, radius):
    """How much the mask radius changes per frame where it passes `radius` (0 when it never does)."""
    curves = _scale_curves(mask)
    keys = curves[0].keyframe_points if curves else []
    if len(keys) < 2:
        return 0.0
    fc = curves[0]
    frame, last = keys[0].co[0], keys[-1].co[0]
    before = fc.evaluate(frame)
    while frame < last:
        after = fc.evaluate(frame + 0.25)
        if (before - radius) * (after - radius) <= 0.0 and after != before:
            return abs(after - before) * 4.0
        before, frame = after, frame + 0.25
    return 0.0


def _radius_at(mask, frames):
    """The mask radius `frames` frames after its first key (0 without keys)."""
    curves = _scale_curves(mask) if mask is not None else []
    keys = curves[0].keyframe_points if curves else []
    if len(keys) < 2:
        return 0.0
    return float(curves[0].evaluate(keys[0].co[0] + frames))


def _striking(settings):
    """True when lightning strikes the start point as the transformation begins."""
    return settings.arc_enable and settings.arc_strike and settings.direction == "GROW"


def _from_move(settings, mask):
    """True when a move of the dance (a clap ...) was found and the front sets off from it."""
    return settings.trigger in motion.GESTURES and mask is not None and mask.get(P_TRIGGER, -1.0) >= 0.0


def _impact_start(settings, mask, wave):
    """Mask radius the impact frames (and the shockwave) start at: as the front sets off when a move of the dance
    starts it, otherwise a frame after the big moment (the swap, or the new outfit complete), when its glow is up and
    the figure stands out of a dark stage in black and white."""
    if _from_move(settings, mask):
        return max(0.5 * _radius_at(mask, 1.0), 1e-6)
    big = _finale_start(settings, wave, mask)
    return big + (_radius_step(mask, big) if mask is not None else 0.0)


FOCUS_CHEST, FOCUS_FACE = 0.62, 0.92  # the focus up the rest pose: the chest; her face (the moment at her face)


def _focus(mask, face=False):
    """World point the speed lines rush towards and the camera moves centre on: the middle of the body, a little above
    (the chest); her face with `face` (1.28: the moment at her face)."""
    meshes = [ob for ob in effect_objects(mask) if ob.type == "MESH" and ob.get(P_ROLE) in ("BASE", "TARGET")]
    if not meshes:
        return None
    lo, hi = mdl.rest_bounds(meshes)
    up = FOCUS_FACE if face else FOCUS_CHEST
    return Vector(((lo.x + hi.x) / 2.0, (lo.y + hi.y) / 2.0, lo.z + up * (hi.z - lo.z)))


def _rise_heights(settings, mask, step=2):
    """(frame, height) every `step` frames from the start of the wave to its end: the top of what has changed so far
    (rest pose, world), for the rising reveal. The sphere's distances are measured from where the mask stands."""
    meshes = [ob for ob in effect_objects(mask) if ob.type == "MESH" and ob.get(P_ROLE) in ("BASE", "TARGET")]
    reach, tops = [], []
    for ob in meshes:
        points = mdl.rest_points_world(ob)
        attr = ob.data.attributes.get(ATTR_ARRIVAL)
        if attr is not None:
            values = np.empty(len(ob.data.vertices), dtype=np.float32)
            attr.data.foreach_get("value", values)
            reach.append(values.astype(np.float64) * _object_scale(ob))
        else:
            reach.append(np.linalg.norm(points - np.asarray(mask.matrix_world.translation), axis=1))
        tops.append(points[:, 2])
    curves = _scale_curves(mask)
    keys = curves[0].keyframe_points if curves else []
    if not reach or len(keys) < 2 or settings.direction != "GROW":
        return None
    reach, tops = np.concatenate(reach), np.concatenate(tops)
    order = np.argsort(reach)
    reach, highest = reach[order], np.maximum.accumulate(tops[order])
    floor = float(tops.min())
    out = []
    frame, last = keys[0].co[0], keys[-1].co[0]
    while frame <= last:
        k = int(np.searchsorted(reach, curves[0].evaluate(frame), side="right"))
        out.append((frame, float(highest[k - 1]) if k > 0 else floor))
        frame += step
    return out


def update_impact(settings):
    """Drive the impact frames (when the compositor has them) and the speed lines from the current effect."""
    mask = settings.mask
    scene = settings.id_data
    wave = float(mask.get(P_WAVE, 0.0)) if mask is not None else 0.0
    if mask is None or wave <= 0.0 or not settings.impact_enable:
        compositor.update_impact(scene, None, 0)
        if mask is not None:
            impact.remove(mask)
        return
    # the first whole frame of the big moment (the mask keys as they are now: this runs again whenever the effect syncs)
    first = _big_frame(settings, mask, wave)
    compositor.update_impact(scene, first, settings.impact_frames)
    camera = shots.carrier(scene, mask)
    if settings.speed_lines and camera is not None and first is not None:
        if any(ob.parent != camera for ob in impact.sheets(mask)):  # (a camera move came or went)
            impact.remove(mask)
        if not impact.sheets(mask):
            collection = mask.users_collection[0] if mask.users_collection else scene.collection
            impact.create(scene, mask, collection, camera)
        impact.sync(scene, mask, _focus(mask, _at_face(settings, mask)), first, settings.impact_frames,
                    shots.user_camera(scene, mask))
    else:
        impact.remove(mask)


P_MOMENT = "mmd_disperse_moment"  # on the mask: the big frame as it was last placed (the panel shows it) ...
P_AT_FACE = "mmd_disperse_at_face"  # ... and whether it is at her face (Moment At: Her Face found her face)


def _face_moment(settings, mask):
    """The frame of the big moment at her face (Moment At: Her Face, 1.28): the symbiote's eyes open on the goo coat
    (when the goo coat with its eyes is on), else the front reaching her eyes; None when it never does (locked, or no
    eye bones) or the panel puts the moment at the swap."""
    if settings.moment_at != "FACE" or mask is None:
        return None
    when = _symbiote_eye_frames(settings, mask)
    if when is None:
        return None
    if settings.layer_enable and settings.layer_style == "GOO" and settings.venom_eyes:
        return materials.eyes_open_at(when[0], when[1])
    if mask.get(P_OWN) and settings.layer_enable and when[1] < when[0] + 1e5:
        # (1.36) another creature with a face of its own under the coat: the moment is its face showing, as the coat
        # leaves it (the front reaching her face is only the goo closing over it)
        return when[1]
    return when[0]


def _at_face(settings, mask):
    return bool(mask is not None and mask.get(P_AT_FACE, False))


def _big_frame(settings, mask, wave):
    """The first whole frame of the big moment (where the impact frames start, the camera moves and the time warps are
    timed on): a frame after the swap or the new outfit complete, as the front sets off from a move of the dance, or
    at her face (Moment At); None without mask keys. Kept on the mask for the panel."""
    if mask is None or wave <= 0.0:
        if mask is not None:
            mask[P_MOMENT], mask[P_AT_FACE] = -1, False
        return None
    at = _face_moment(settings, mask)
    mask[P_AT_FACE] = at is not None
    if at is None:
        at = _frame_at(mask, _impact_start(settings, mask, wave))
    frame = None if at is None else int(math.ceil(at - 1e-6))
    mask[P_MOMENT] = -1 if frame is None else frame
    return frame


def _models(settings):
    return [m for m in (mdl.resolve(settings.base) if settings.base else None,
                        mdl.resolve(settings.target) if settings.target else None) if m]


LOOK_BEFORE = 0.4  # share of the look's time it comes before the big moment


def _update_look(settings, moment):
    """The picture's look round the big moment (compositor.update_look): on from a little before it for Look Time;
    the dancer it picks out (the silhouette, the colour that stays, the painted figure) is both outfits."""
    scene = settings.id_data
    if settings.look_style == "NONE" or moment is None:
        compositor.remove_look(scene)
        return
    fps = scene.render.fps / scene.render.fps_base
    span = max(int(round(settings.look_length * fps)), 1)
    first = moment - int(round(LOOK_BEFORE * span))
    if settings.look_style == "PLAIN":  # (all of it before the swap: it cuts to the full colour then; the big frame
        # is where a move of the dance sets the front off, when it does)
        mask = settings.mask
        wave = float(mask.get(P_WAVE, 0.0)) if mask is not None else 0.0
        swap = _frame_at(mask, _finale_start(settings, wave, mask)) if wave > 0.0 else None
        moment = int(math.ceil(swap - 1e-6)) if swap is not None else moment
        first = moment - span
    if settings.look_style in ("DITHER", "ASCII"):  # (1.41) the band sweeps across while the wave crosses her
        mask = settings.mask
        wave = float(mask.get(P_WAVE, 0.0)) if mask is not None else 0.0
        done = _frame_at(mask, wave) if wave > 0.0 else None
        first = settings.frame_start
        span = max(int(math.ceil(done - first)) if done is not None else span, 1)
    dancer = [ob for m in _models(settings) for ob in m.meshes]
    try:
        compositor.update_look(scene, settings.look_style, first, first + span, dancer, tuple(settings.look_color),
                               peak=moment)
    except RuntimeError:  # (no compositor output)
        pass


def update_white_flash(settings):
    """Drive the compositor's white flash (when the scene has one) from the current effect's finale: it comes up
    within a frame where the finale starts and is gone about six frames later, however long the finale is. When
    lightning strikes at the start the picture flashes white then too, for a frame or two."""
    mask = settings.mask
    wave = float(mask.get(P_WAVE, 0.0)) if mask is not None else 0.0
    start = _finale_start(settings, wave, mask) if wave > 0.0 else 0.0
    step = _radius_step(mask, start) if mask is not None else 0.0
    if step <= 0.0:  # no keys to measure: a share of the finale instead
        step = 0.05 * settings.finale_length * wave
    if settings.impact_enable and wave > 0.0 and not _from_move(settings, mask):
        # the impact frames first, then the flash (it would wash them out)
        start = _impact_start(settings, mask, wave) + settings.impact_frames * step
    amount = settings.finale_white if settings.finale else 0.0
    strike = None
    if _striking(settings) and _radius_at(mask, STRIKE_FRAMES) > 0.0:  # a frame or two, the bolt shows after it
        strike = (max(_radius_at(mask, 1.0), 1e-6), _radius_at(mask, 3.0), 0.8 * settings.finale_white)
    compositor.update_white_flash(settings.id_data, mask, start, step, 6.0 * step, amount, strike)


def _signatures(settings, role, s):
    """What the recorded moments of a mesh depend on besides the mask keys, in object space (`s` is its scale):
    (its vertices', its pieces'). A recording that does not match any more is dropped (launch.py)."""
    mask = settings.mask
    wave = float(mask.get(P_WAVE, 0.0)) if mask is not None else 0.0
    synced = settings.beat_sync and beats.beat_object() is not None  # moments on the beat move with the beats
    if role == "BASE":
        at_once = (_moment(settings, wave, mask) / s,) if _old_at_once(settings) else ()
        return at_once, (settings.piece_size / s,) + at_once
    layer = _layer(settings, wave) / s  # the finale starts when the final look is complete
    if settings.finale_style == "SWEEP":
        stars = (1.0, settings.finale_length, settings.finale_width / s, layer)
    else:
        stars = (0.0, layer)
    if settings.entrance in AT_ONCE:  # ... or when the halves clamp shut / the ghosts meet
        stars += (1.0,)
    if synced:
        stars += (_finale_start(settings, wave, mask) / s,)
    return stars, (settings.piece_size / s, settings.fly_range / s, float(settings.subdivide))


def _record_parts(settings, role, shown=False):
    """(vertices, pieces): which moments of a mesh of `role` leave behind records with the current settings, or with
    `shown` only those the current settings show. The old outfit's vertices are recorded with its chunks too, so
    switching between flakes and chunks needs no new recording."""
    if role == "BASE":
        pieces = settings.exit_style == "CHUNKS"
        vertices = (settings.exit_style in FLAKES or settings.particles != "NONE"
                    or (settings.exit_style == "HUSK" and settings.husk_motion == "STILL"))
        return vertices or (pieces and not shown), pieces
    stars = settings.finale and settings.finale_sparkles > 0
    # with Subdivide the fly-in pieces are cut from another mesh than the one recorded
    return stars, settings.entrance == "ASSEMBLE" and settings.subdivide == 0


def _recording(settings, role):
    """True when the meshes of `role` are recorded: with leave behind, or the old outfit for its husk (one that holds
    still: a husk dancing beside the dancer is the live old self)."""
    return settings.leave_behind or (role == "BASE" and settings.exit_style == "HUSK" and settings.husk_motion == "STILL")


def missing_recording(settings):
    """True when leave behind (or the husk) is on but some part of the built effect that needs a recording has none
    (rebuild)."""
    if settings.mask is None:
        return False
    for ob in effect_objects(settings.mask):
        if ob.type != "MESH" or ob.get(P_ROLE) not in ("BASE", "TARGET") or not _recording(settings, ob.get(P_ROLE)):
            continue
        vertices, chunks = _record_parts(settings, ob.get(P_ROLE), shown=True)
        if (vertices and not launch.has_launch(ob)) or (chunks and not launch.has_launch(ob, chunks=True)):
            return True
    return False


def sync(settings):
    """Push the panel values to every modifier and material of the current effect."""
    mask = settings.mask
    if mask is None:
        return
    objects = effect_objects(mask)
    _retime(settings, mask, objects)
    # 1.11: the dance frozen or slowed round the big moment (before anything below plays it), the camera move then
    wave_big = float(mask.get(P_WAVE, 0.0))
    big_frame = _big_frame(settings, mask, wave_big)
    held = finish.hold(settings, mask, _models(settings), big_frame)  # 1.12: the finishing pose holds everything still
    timewarp.sync(settings, mask, _models(settings), big_frame, held)
    back = _back_frames(settings, mask)  # 1.42: and turning back into her
    drop = _drop_frames(settings, mask)  # 1.43: or dropping from the sky
    become.sync(settings, mask, _models(settings), big_frame, back, drop)  # 1.36: the new creature's size, its rise and its roar
    evil.sync(settings, mask, [ob for ob in objects if ob.type == "MESH" and ob.get(P_ROLE) == "TARGET"],
              [ob for ob in objects if ob.type == "MESH"], bool(mask.get(P_OWN)), big_frame)  # 1.37: its eyes turn
    evil.sync_lamps(settings, mask, _evil_spots(settings, mask, objects), big_frame, back)  # 1.38: and light her face
    swollen = swell.sync(settings, mask, _models(settings))  # 1.38: the new creature swells out of her
    replay.sync(settings, mask, big_frame)  # 1.12: the tape look of Rewind and Replay
    update_white_flash(settings)
    update_impact(settings)
    picture.sync(settings, mask, _models(settings))  # 1.12: the front on the picture
    models = _models(settings)
    focus = _focus(mask, _at_face(settings, mask))
    rise = _rise_heights(settings, mask) if settings.shot_enable and settings.shot_style == "RISE" else None
    # (1.17: the journey into the pupil plays the dance once with all of this switched off, and finds the eyes on the
    # dancing model)
    hidden = [ob for m in models for ob in m.meshes] + [ob for ob in objects if ob.type == "MESH"]
    seen = models[-1] if models and mask.get(P_OWN) else (models[0] if models else None)  # (1.36: the new creature)
    shots.sync(settings, mask, big_frame, focus, seen.armature if seen else None,
               max(settings.size_reference, 1e-3), rise, hidden, seen.meshes if seen else ())
    _update_look(settings, big_frame)
    wire = bpy.data.materials.get(WIRE_MATERIAL)
    materials.update_wire_material(wire, settings)
    shape = _particle_object(settings)
    crystal = None
    if settings.old_surface == "FROST" and settings.ice_crystals > 0:
        crystal = particles.ensure_asset("CRYSTAL", settings.id_data)
    sparkle = None
    if (settings.finale and settings.finale_sparkles > 0) or (settings.entrance == "ASSEMBLE"
                                                              and settings.lock_sparks > 0):  # (1.44: lock sparks)
        sparkle = particles.ensure_asset("STAR", settings.id_data)
    materials.update_particle_material(settings)
    materials.update_outline_material(settings.ink_color)
    wave_now = float(mask.get(P_WAVE, 0.0))
    _update_ribbons(settings, mask, _moment(settings, wave_now, mask) if _old_at_once(settings) else None)
    goo = _update_venom(settings, mask, objects)
    beat = beats.beat_object() if settings.beat_sync else None
    _update_ring(settings, mask, beat)
    compositor.update_glitch(settings.id_data, settings.frame_start, settings.frame_end, settings.glitch_rate,
                             beat=beat)
    height = max(settings.size_reference, 1e-3)
    # Lightning runs over the new outfit (the old one when there is none); one mesh of the effect (the biggest of
    # those) draws what there is once: the strike, the transporter beam's column.
    meshes = [ob for ob in objects if ob.type == "MESH" and ob.get(P_ROLE) in ("BASE", "TARGET")]
    arc_role = "TARGET" if any(ob.get(P_ROLE) == "TARGET" for ob in meshes) else "BASE"
    main = max((ob for ob in meshes if ob.get(P_ROLE) == arc_role), key=lambda ob: len(ob.data.vertices),
               default=None)
    arc_area = float(mask.get(P_AREA_NEW if arc_role == "TARGET" else P_AREA, 0.0))
    # about Arc Count arcs where the edge crosses the body: the faces within Arc Reach of it are about 2 reach / height
    # of the outfit
    arc_density = (settings.arc_count * height / (2.0 * max(settings.arc_reach, 1e-6) * arc_area)
                   if arc_area > 0.0 else 0.0)
    if settings.arc_enable:
        materials.ensure_arc_material()
    materials.update_arc_material(settings)
    beam = settings.entrance == "BEAM"
    # (1.41) the splat storm and the blocks paint the dots with the outfits' own colours: worked out once per mesh
    dots_wanted = settings.exit_style in DOTS or settings.entrance in DOTS
    for model, wanted in zip(_models(settings), (settings.exit_style in DOTS, settings.entrance in DOTS)
                             if settings.base else (settings.entrance in DOTS,)):
        for ob in model.meshes if wanted else ():
            rgb.ensure(ob)
    if beam:
        materials.ensure_beam_material()
    materials.update_beam_material(settings)
    strike_until = _radius_at(mask, STRIKE_FRAMES) if _striking(settings) else 0.0
    # 1.10: the lotus, flames, the shockwave and the soul rings, timed by the big moment
    scene = settings.id_data
    wave_at = float(mask.get(P_WAVE, 0.0))
    big = _finale_start(settings, wave_at, mask)
    # 1.11: the dance ribbons and the flowers underfoot (whose lotus shares the lotus entrance's material)
    models = _models(settings)
    trails.sync(settings, mask, next(iter(models), None), [ob for m in models for ob in m.meshes])
    lotus = settings.entrance == "LOTUS"
    if lotus:
        materials.ensure_lotus_material()
    materials.update_lotus_material(settings.particle_color, settings.glow_color, settings.edge_glow_strength)
    if settings.flame_enable:
        materials.ensure_flame_material()
    materials.update_flame_material(settings.flame_color, settings.flame_strength, height)
    shock = settings.impact_enable and settings.shockwave
    if shock:
        materials.ensure_shock_material()
    materials.update_shock_material(settings.glow_color, 1.5 * settings.edge_glow_strength)
    if settings.soul_enable:
        materials.ensure_soul_material()
    materials.update_soul_material(settings.soul_strength)
    shock_start = _impact_start(settings, mask, wave_at) if wave_at > 0.0 else 0.0
    _update_world(settings, mask, wave_at, big)
    _update_shell(settings, mask, wave_at, big)
    _update_lights(settings, mask, wave_at, big)
    finish.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None, held)
    # 1.13: what covers the dancer at the big moment (1.51: the colour card's last flip may be where the front sets
    # off, in the scene's frames)
    sets_off = _first_key(mask)
    sets_off = clock.scene_frame(mask, sets_off) if sets_off is not None else None
    cover.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None, sets_off)
    pyro.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)
    tint.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None, sets_off)
    tint.sync_skin(settings, mask)  # 1.51: the new outfit's bare skin in another colour
    dimension.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None,
                   lambda radius: _frame_at(mask, radius))  # 1.14: toon to realistic
    origins.sync(settings, mask, _models(settings), lambda radius: _frame_at(mask, radius))
    printer.sync(settings, mask, _models(settings), lambda radius: _frame_at(mask, radius))  # 1.14
    chain.sync(settings, mask, mdl.resolve(settings.base) if settings.base else None,
               mdl.resolve(settings.target) if settings.target else None,
               _frame_at(mask, big) if wave_at > 0.0 else None)  # (1.25: the variant after the big moment)
    glint.sync(settings, mask, next(iter(_models(settings)), None))  # 1.12: the star in the eyes (eye contact)
    totem.sync(settings, mask, _models(settings), lambda radius: _frame_at(mask, radius),
               _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.15: the totem in the mist
    ghost.sync(settings, mask, _models(settings), _frame_at(mask, 0.0),
               _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.16: the ghost
    puppet.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.16
    shadowplay.sync(settings, mask, _models(settings), _frame_at(mask, 0.0),
                    _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.16: the shadow play
    mirror.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.16
    echo.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.18
    title.sync(settings, mask, _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.18: the big title
    sweat.sync(settings, mask, _models(settings), _frame_at(mask, 0.0),
               _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.18: the sweat
    peel.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.19
    fumble.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.20
    talisman.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.21
    plumage.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.24
    morph.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.24
    gust.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.25: the wind
    afterimage.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.26
    crown.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None)  # 1.26
    clouds.sync(settings, mask, _models(settings), _frame_at(mask, big) if wave_at > 0.0 else None,
                max(settings.size_reference, 1e-3))  # 1.45: the clouds part over her
    # 1.11: cartoon physics at the big moment (the first frame of it: the swap, or the new outfit complete), about an
    # anchor under the old model's hips; the float lands then
    landing = _frame_at(mask, big) if wave_at > 0.0 else None
    landing = None if landing is None else int(math.ceil(landing - 1e-6))
    toon_anchor = toon.sync(settings, mask, next(iter(_models(settings)), None), settings.frame_start, landing)
    # 1.13: taller and stronger (1.29: at her face when the big moment is there, and back as the goo snaps back)
    grow_at = mask.get(P_MOMENT) if settings.moment_at == "FACE" and _at_face(settings, mask) else landing
    grow.sync(settings, mask, next(iter(_models(settings)), None), grow_at, _retract_frames(settings, mask),
              taller=not settings.venom_enable)
    face_now = _face_beats(settings, mask)
    roar.sync(settings, mask, _models(settings), face_now)  # 1.29: the symbiote's roar
    swallow.sync(settings, mask, _models(settings), _symbiote_eye_frames(settings, mask) if face_now else None,
                 _retract_frames(settings, mask))  # 1.34: the goo swallows her hair
    _update_inertia(settings, mask, objects)  # 1.30: the tongue and the big tendrils swing behind her
    # 1.12: the spirit self (the Dharma form, three heads and six arms), about empties following the dancer's joints
    outfit_meshes = [ob for ob in objects if ob.type == "MESH" and ob.get(P_ROLE) in ("BASE", "TARGET")]
    pivots = spirit.sync(settings, mask, next(iter(_models(settings)), None), outfit_meshes) or {}
    spirit_on = bool(pivots)
    if spirit_on:
        materials.ensure_spirit_material()
    materials.update_spirit_material(settings.spirit_color, settings.spirit_glow)
    fps = scene.render.fps / scene.render.fps_base
    retract_at = _retract_frames(settings, mask)  # 1.29: the goo snaps back in
    first_key = _first_key(mask)
    prelude = settings.old_surface != "NONE" and settings.surface_prelude > 0.0 and first_key is not None
    common = {
        "Mask": mask,
        "Use Rest Position": settings.space == "REST",
        "Use Arrival": mask.get(P_PATH, "SPHERE") != "SPHERE",
        "Noise Scale": settings.noise_scale,
        "Noise Detail": settings.noise_detail,
        "Noise Amount": settings.noise_amount * (PICTURE_NOISE if mask.get(P_PATH) == "PICTURE" else 1.0)
        * (PART_NOISE if mask.get(P_PART_PACE) is not None else 1.0),
        "Glitch": settings.glitch_enable,
        "Glitch Width": settings.glitch_width,
        "Slice Height": settings.glitch_slice,
        "Glitch Rate": settings.glitch_rate,
        "Glitch Shift": settings.glitch_shift,
        "Glitch Flash": settings.glitch_flash,
        "Beat Sync": beat is not None,
        "Beat Object": beat,
        "Leave Behind": settings.leave_behind,
        "Inner Glow": settings.inner_glow,
        "Inner Depth": settings.inner_depth,
        "Tendril Radius": settings.venom_thickness,
        "Tendril Speed": settings.venom_speed,
        "Tendril Absorb": ABSORB * settings.venom_length,
        "Strand Life": STRAND_LIFE * settings.venom_length,
        "Venom Material": goo,
        "Tendril Pulse": settings.venom_pulse,
        "Goo Drips": settings.venom_drips,
        "Fibres": settings.venom_look == "FIBRES",  # 1.42
        "Effect Clock": clock.has_time(mask),  # 1.30 (the time itself: a driver on Effect Time, below)
        "Back Emerge": BACK_EMERGE * height,
        "Back Grow": BACK_GROW * height,
        "Retract At": retract_at[0] if retract_at is not None else 1e9,
        "Retract Frames": retract_at[1] if retract_at is not None else 0.0,
        "Edge Glow": settings.edge_glow,
        # 1.41: the splat storm and the blocks (which outfit makes them: below)
        "Dot Chance": settings.dot_chance,
        "Dot Size": settings.dot_size,
        "Dot Flight": settings.dot_flight,
        "Splat Motion": SPLAT_MOTIONS.index(settings.splat_motion),
        "Splat Spin": settings.splat_spin,
        "Splat Rise": settings.splat_rise,
        "Dot Camera": settings.id_data.camera,
        "Splat Material": materials.ensure_splat_material() if dots_wanted else None,
        "Block Material": materials.ensure_block_material() if dots_wanted else None,
        "Scales": settings.entrance == "SCALES",
        "Scale Size": settings.scale_size,
        "Flip Width": settings.flip_width,
        "Evolve": settings.entrance == "EVOLVE",
        "Shadow": settings.entrance == "SHADOW",
        "Shadow Direction": tuple(settings.shadow_dir),
        "Beam": beam,
        "Arc Length": settings.arc_length,
        "Arc Reach": settings.arc_reach,
        "Arc Thickness": settings.arc_thickness,
        "Arc Material": bpy.data.materials.get(materials.ARC_MATERIAL),
        "Strike Until": strike_until,
        "Strike Height": STRIKE_HEIGHT * height,
        "Beam Count": settings.beam_sparkles,
        "Beam Material": bpy.data.materials.get(materials.BEAM_MATERIAL),
        "Star Object": particles.ensure_asset("STAR", settings.id_data) if beam else None,
        "Star Size": settings.particle_size,
        # (the spirit self's entrances swap all at once at the moment too)
        "Swap": settings.entrance in ("SWAP",) + tuple(spirit.MODES),
        "Lotus": lotus,
        "Lotus Petals": settings.lotus_petals,
        "Lotus Material": bpy.data.materials.get(materials.LOTUS_MATERIAL),
        "Flames": settings.flame_enable,
        "Flame Aura": settings.flame_mode == "AURA",
        "Flame Width": settings.flame_width,
        "Flame Height": settings.flame_height,
        "Flame Start": 0.05 * big,
        "Flame Peak": big,
        "Flame End": big + FLAME_AFTER * wave_at,
        "Flame Material": bpy.data.materials.get(materials.FLAME_MATERIAL),
        "Camera": scene.camera,
        "Shock": shock,
        "Shock Start": shock_start,
        "Shock End": shock_start + SHOCK_SPAN * wave_at,
        "Shock Size": settings.shock_size,
        "Shock Material": bpy.data.materials.get(materials.SHOCK_MATERIAL),
        "Dust Material": materials.ensure_dust_material() if shock else None,
        "Soul Rings": settings.soul_count if settings.soul_enable else 0,
        "Soul Start": 0.0,
        "Soul Peak": SOUL_PEAK * big,
        "Soul End": big + SOUL_AFTER * wave_at,
        "Soul Material": bpy.data.materials.get(materials.SOUL_MATERIAL),
        "Toon": toon.SHAPES.get(settings.toon_style, 0) if toon_anchor is not None and landing is not None else 0,
        "Toon Frame": float(landing or 0),
        "Toon Rate": 30.0 / max(fps, 1e-3),
        "Toon Anchor": toon_anchor,
        "Toon Gap": toon.GAP * height,
        "Card Material": bpy.data.materials.get(materials.TOON_CARD_MATERIAL),
        "Spirit": spirit.MODES.get(settings.entrance, 0) if spirit_on else 0,
        "Spirit Scale": settings.spirit_scale,
        "Spirit Offset": tuple(spirit.back(scene, outfit_meshes) * settings.spirit_distance * height)
        if outfit_meshes else (0.0, 0.0, 0.0),
        "Spirit Height": height,
        "Spirit Pairs": settings.arm_pairs,
        "Spirit Spread": settings.arm_spread,
        "Spirit Heads": settings.arm_heads,
        "Spirit Material": bpy.data.materials.get(materials.SPIRIT_MATERIAL),
    }
    common.update(pivots)
    values = {
        TARGET_GROUP: dict(common, **{
            "Subdivide": settings.subdivide,
            "Edge Width": settings.edge_width,
            "Edge Push": settings.edge_push,
            "Wire": settings.wire_enable,
            "Hex Wire": settings.wire_hex,
            "Wire Inner": settings.wire_inner,
            "Wire Outer": settings.wire_outer,
            "Wire Radius": settings.wire_radius,
            "Wire Lift": settings.wire_lift,
            "Wire Resolution": settings.wire_resolution,
            "Wire Material": wire,
            "Hologram": settings.holo_enable,
            "Hologram Width": settings.holo_width,
            "Assemble": settings.entrance == "ASSEMBLE",
            "Splats": settings.entrance == "SPLATS",  # 1.41
            "Blocks": settings.entrance == "BLOCKS",
            "Piece Size": settings.piece_size,
            "Fly Distance": settings.fly_distance,
            "Fly Range": settings.fly_range,
            "Spin": settings.frag_spin,
            "Finale": settings.finale,
            # the material multiplies the stored flash by the edge glow strength
            "Finale Glow": settings.finale_glow / max(settings.edge_glow_strength, 1e-3),
            "Sparkles": sparkle is not None,
            "Sparkle Object": sparkle,
            "Sparkle Size": settings.particle_size,
            "Sparkle Distance": settings.finale_distance,
            "Finale Sweep": settings.finale_style == "SWEEP",
            "Sweep Width": settings.finale_width,
            "Undersuit": settings.layer_enable,
            "Undersuit Width": _layer(settings, wave_at) or settings.layer_width,
            "Undersuit Soft": LAYER_SOFT * height,
            "Goo": settings.layer_enable and settings.layer_style == "GOO",
            "Clamp": settings.entrance == "CLAMP",
            "Ghosts": settings.entrance == "GHOSTS",
            "Ghost Count": settings.ghost_count,
            "Ghost Distance": settings.ghost_distance,
            "Reactor": settings.reactor,
            "Reactor Size": settings.reactor_size,
            "Plates": settings.plates,
            "Plate Size": settings.plate_size,
            "Plate Lift": settings.plate_lift,
            "Plate Width": settings.plate_width,
            "Paint Style": PAINT_STYLES.index(settings.paint_style),
            "Paint Width": settings.paint_width,
            "Sketch Width": settings.sketch_width,
            "Outline Width": settings.outline_width,
            "Outline Material": materials.ensure_outline_material() if settings.paint_style != "NONE" else None,
            "Poof": settings.entrance == "POOF",
            # 1.39: mini armour (the pack object itself: below, per object), the awakening
            "Pack": pack.wanted(settings),
            # 1.44: how the pieces land, the hinge, sparks as they lock
            "Land Moves": settings.land_moves and settings.fly_from != "HINGE",
            "Land Reach": LAND_REACH * height,
            "Land Tilt": LAND_TILT,
            "Hinge": settings.fly_from == "HINGE",
            "Lock Sparks": float(settings.lock_sparks),
            "Spark Reach": SPARK_REACH * height,
            "Lock Steam": float(settings.lock_steam),  # 1.50
            "Lock Steam Size": settings.lock_steam_size,
            "Lock Steam Life": _lock_steam(settings, mask) or 1.0,
            "Pack Ring": settings.fly_from == "RING",
            "Pack Scale": settings.pack_scale,
            "Pack Fold": settings.pack_fold,
            "Ring Count": settings.ring_count if settings.fly_from == "RING" else 1,
            "Ring Radius": 0.5 * settings.pack_size,
            "Ring Spread": pack.ring_spread(settings),
            "Ring Rise": pack.style(settings) == "MAGIC",  # 1.50: up out of the magic circle on the floor
            "Lock Flash": settings.lock_flash,
            "Lock Time": LOCK_TIME * height,
            "Seam Glow": settings.plates and settings.plate_awaken and settings.seam_glow > 0.0,
            "Seam Depth": settings.seam_depth,
            "Seam Material": materials.ensure_seam_material() if settings.plate_awaken and settings.seam_glow > 0.0
            else None,
            "Smoke Size": settings.smoke_size,
            "Smoke Material": _smoke_material(settings),
        }),
        BASE_GROUP: dict(common, **{
            "Shrink": settings.base_shrink,
            "Delete Offset": settings.base_delete_offset,
            "Fragments": settings.exit_style in FLAKES,
            "Splats": settings.exit_style == "SPLATS",  # 1.41
            "Blocks": settings.exit_style == "BLOCKS",
            "Suck": settings.exit_style == "SUCK",
            "Suck Turns": settings.suck_turns,
            "Brooch Object": (particles.ensure_asset("STAR", settings.id_data) if settings.exit_style == "SUCK"
                              else None),
            "Chunks": settings.exit_style == "CHUNKS",
            "Piece Size": settings.piece_size,
            "Chunk Force": settings.chunk_force,
            "Silhouette": settings.silhouette,
            "Silhouette Width": settings.silhouette_width,
            "Flake Size": settings.frag_size,
            "Flake Subdivide": settings.frag_subdivide,
            "Burst": settings.frag_burst,
            "Turbulence": settings.frag_turbulence,
            "Spin": settings.frag_spin,
            "Flake Glow": settings.frag_glow,
            "Particles": shape is not None,
            "Particle Object": shape,
            "Flap": settings.particles in particles.FLAPPING,
            "Upright": settings.particles in particles.UPRIGHT,
            "Flap Speed": settings.flap_speed,
            "Particle Size": settings.particle_size,
            "Surface Ahead": settings.old_surface != "NONE",
            "Surface Reach": settings.surface_width,
            "Prelude From": (first_key - settings.surface_prelude * fps) if prelude else 0.0,
            "Prelude Frames": settings.surface_prelude * fps if prelude else 0.0,
            "Prelude Beats": (max(settings.surface_prelude * PRELUDE_BEATS, 1.0)
                              if prelude and settings.old_surface == "VEINS" else 0.0),
            "Crystals": crystal is not None,
            "Crystal Object": crystal,
            "Crystal Size": settings.crystal_size,
            "Clamp": _old_at_once(settings),  # the old outfit goes all at once
            "Swell": settings.silk_swell if settings.old_surface == "SILK" else 0.0,
            "Glyphs": settings.particles in particles.VARIANTS,
            "Husk": settings.exit_style == "HUSK",
            "Husk Hold": settings.husk_hold * wave_at,
            "Husk Span": settings.husk_time * wave_at,
            "Husk Float": settings.husk_away == "FLOAT",
            "Husk Rise": HUSK_RISE * height,
            "Husk Dance": settings.husk_motion == "DANCE",
            "Split Slide": SPLIT_SLIDE * wave_at,
            "Split Mirror": settings.split_mirror,
            "Husk Figurine": settings.husk_away == "FIGURINE",
            "Husk Collapse": settings.husk_away == "COLLAPSE",  # (1.45)
            "Husk Skinless": settings.husk_away == "COLLAPSE",
            "Stand Material": materials.ensure_stand_material() if settings.husk_away == "FIGURINE" else None,
            # the husk is the old outfit at one moment: all of it goes then, none of it a little before or after
            "Clamp Jitter": 0.0 if settings.exit_style == "HUSK" else 0.04,
            "Bulges": settings.old_bulges,  # 1.40
            "Bulge Size": settings.bulge_size,
            "Bulge Reach": BULGE_REACH * height,
        }),
    }
    reach = float(mask.get(P_REACH, 0.0)) or 1e6
    wave = float(mask.get(P_WAVE, 0.0)) or reach
    area = float(mask.get(P_AREA, 0.0))
    density = settings.particle_count / area if area > 0.0 else 0.0
    area_new = float(mask.get(P_AREA_NEW, 0.0))
    sparkle_density = settings.finale_sparkles / area_new if area_new > 0.0 else 0.0
    wind = Vector(settings.frag_wind_dir)
    wind = wind.normalized() * settings.frag_wind if wind.length > 1e-9 else Vector((0.0, 0.0, 0.0))
    moment = _moment(settings, wave, mask)  # (on the beat with beat sync)
    finale_start = _finale_start(settings, wave, mask)
    swell_done = reach  # (1.38) the mask's radius at the big moment, by which the creature has swollen out of her
    # 1.39: mini armour's pack, carried by the old model (or the new one alone)
    packed = pack.sync(settings, mask, next(iter(_models(settings)), None), wave, reach, height)
    growth.sync(settings, mask, _models(settings), height)  # 1.40: what grows out from under the skin
    bone_object = bones.sync(settings, mask, _models(settings), height)  # 1.42: bones first, then the flesh
    wings.sync(settings, mask, _models(settings), height,
               mask.get(P_MOMENT, -1) if mask.get(P_MOMENT, -1) >= 0 else big_frame)  # 1.46: wings
    umbra.sync(settings, mask, _models(settings), mask.get(P_MOMENT, -1) if mask.get(P_MOMENT, -1) >= 0 else big_frame,
               height, bool(mask.get(P_OWN)))  # 1.47: her shadow changes first
    shakes = _update_landing(settings, mask, objects)  # 1.44: how the pieces land, the picture shaking
    _update_cues(settings, mask, big_frame, face_now, back, shakes)  # 1.50: marked on the timeline, shaking it too
    belt.sync(settings, mask, _models(settings), height, _first_key(mask))  # 1.49: the belt wrapping round her
    for ob in objects:  # 1.45: her skin marked on the old outfit for the empty clothes falling
        if ob.type == "MESH" and ob.get(P_ROLE) == "BASE":
            if settings.exit_style == "HUSK" and settings.husk_away == "COLLAPSE":
                vanish.mark(ob)
            else:
                vanish.clear(ob)
    glass.sync(settings, mask, height, wave)  # 1.41: the liquid glass lens on a sweeping edge
    materials.update_plain_glow(materials.SEAM_MATERIAL, settings.seam_color, settings.seam_glow)
    moment_frame = mask.get(P_MOMENT, -1)
    curves = _scale_curves(mask) if swollen and moment_frame is not None and moment_frame >= 0 else []
    if curves:
        swell_done = min(reach, float(curves[0].evaluate(float(moment_frame))))
    steam = _steam_frames(settings, mask, back, big_frame)  # 1.43: steam off the new model
    gone_at = None
    if mask.get(P_OWN) and mask.get(P_GONE) is not None and not getattr(settings, "venom_retract", False):
        at = _frame_at(mask, float(mask[P_GONE]))
        if at is not None:
            scene = settings.id_data
            gone_at = (float(at), max(GONE_TIME * scene.render.fps / scene.render.fps_base, 2.0))
    for ob in objects:
        role = ob.get(P_ROLE)
        # Node trees work in object space: world distances shrink with the object's scale (densities and
        # frequencies grow), so a scaled model looks the same as an unscaled one.
        s = _object_scale(ob)
        skeleton = venom.skeleton(ob)
        flame_area = float(mask.get(P_AREA_NEW if role == "TARGET" else P_AREA, 0.0))
        flame_density = settings.flame_count / flame_area if flame_area > 0.0 else 0.0
        own = {"Reach": reach, "Venom": skeleton is not None, "Venom Skeleton": skeleton, "Clamp Distance": moment,
               "Flame Density": flame_density * s * s,
               "Main": ob == main, "Arcs": settings.arc_enable and role == arc_role, "Arc Density": arc_density * s * s,
               "Strike": _striking(settings) and ob == main,
               "Code": (role == "TARGET" and settings.paint_style == "CODE")
               or (role == "BASE" and settings.old_surface == "CODE")}
        if role in ("BASE", "TARGET") and launch.space(ob) is not None:
            # A recording made with other settings (piece size, the finale's timing ...) does not match any more:
            # those pieces follow the body again until the next build records them.
            for chunks, wanted in enumerate(_signatures(settings, role, s)):
                if launch.has_launch(ob, chunks) and not launch.matches(ob, chunks, wanted):
                    launch.remove(ob, "chunks" if chunks else "vertices")
            if launch.space(ob) is not None:
                own["Launch Space"] = launch.space(ob)
        if role == "BASE" and gone_at is not None:  # (1.36: nothing of hers floats on where she was)
            own["Retract At"], own["Retract Frames"] = gone_at
        if back is not None and role == "TARGET":  # (1.42: the creature turning back into her)
            own["Swell Back"], own["Swell Back Frames"] = back[0], become.BACK_SHRINK * back[1]
            own["Retract At"], own["Retract Frames"] = _back_gone(back)
        elif role in ("BASE", "TARGET"):
            own["Swell Back"], own["Swell Back Frames"] = 1e9, 0.0
        back_centre = _retract_centre(ob) if back is not None and role == "BASE" else None
        if back_centre is not None:  # (... she is back outside a ball shrinking to her chest)
            own["Return At"], own["Return Frames"] = _back_gone(back)
            own["Return Centre"] = tuple(back_centre)
            own["Return Reach"] = _far_from(ob, back_centre) + RETRACT_RIM * height / s
        elif role == "BASE":
            own["Return At"], own["Return Frames"] = 1e9, 0.0
        if role == "BASE":
            own["Split Offset"], own["Figurine Offset"] = _beside(settings, height)
            brooch = mask.get(P_BROOCH)
            if brooch is not None:  # the rest pose is in object space
                own["Suck Target"] = tuple(ob.matrix_world.inverted() @ Vector(brooch))
            own.update({
                "Flight": settings.frag_life * wave,
                "Particle Flight": settings.particle_life * wave,
                "Wind": tuple(wind),  # world direction: the node group turns it into object space every frame
                "Particle Density": density * s * s,
                "Crystal Density": (settings.ice_crystals / area if area > 0.0 else 0.0) * s * s,
            })
        elif role == "TARGET":
            own.update({
                "Swell Object": swollen.get(ob.name),  # (1.38; None: the input stays as it was, Swell Width 0)
                "Swell Width": settings.become_swell_width if ob.name in swollen and drop is None else 0.0,
                "Whole From": drop[0] if drop is not None else 1e9,  # (1.43: from the sky, whole)
                "Steam From": steam[0] if steam is not None else 1e9,
                "Steam Frames": steam[1] if steam is not None else 0.0,
                "Steam Density": (settings.steam_amount / area_new if steam is not None and area_new > 0.0
                                  else 0.0) * s * s,
                "Steam Size": settings.steam_size,
                "Steam Rise": STEAM_RISE * height,
                "Steam Material": materials.ensure_steam_material() if steam is not None
                or (settings.entrance == "ASSEMBLE" and settings.lock_steam > 0) else None,  # (1.50: as pieces lock too)
                "Swell Done": swell_done,  # (all of it out by the big moment)
                "Bone Object": bone_object,  # (1.42; None: the input stays as it was, Flesh Width 0)
                "Flesh Width": settings.flesh_width if bone_object is not None else 0.0,
                "Pack Object": packed,  # (1.39; None: the input stays as it was, Pack off)
                "Awake At": moment if settings.plates and settings.plate_awaken else 1e9,
                "Awake Span": AWAKE_SPAN * wave,
                "Hold Until": moment if _held(settings) else 0.0,
                "Finale Start": finale_start,
                "Clamp Offset": settings.clamp_distance,
                "Finale Length": settings.finale_length * wave,
                "Sparkle Density": sparkle_density * s * s,
                "Smoke Density": (settings.smoke_count / area_new if area_new > 0.0 else 0.0) * s * s,
            })
        for mod in ob.modifiers:
            group = mod.node_group if mod.type == "NODES" else None
            if group is None or group.name not in values:
                continue
            ids = input_identifiers(group)
            for name, value in list(values[group.name].items()) + list(own.items()):
                key = ids.get(name)
                if key is None or value is None:
                    continue
                if name in DISTANCE_INPUTS:
                    value = value / s
                elif name == "Noise Scale":
                    value = value * s
                mod[key] = value
            # (1.30) the transformation's own time for the goo and the prelude: a driver on Effect Time
            time_id = ids.get("Effect Time")
            if time_id is not None:
                path = 'modifiers["%s"]["%s"]' % (mod.name, time_id)
                ob.driver_remove(path)
                if clock.has_time(mask):
                    clock.drive(ob, path, "frame", mask)
            ob.update_tag()
        flashes = settings.glitch_enable and settings.glitch_flash
        evolve = settings.entrance == "EVOLVE"
        if role == "TARGET":
            _update_glow(ob, settings, settings.edge_glow or flashes or settings.finale or evolve or settings.reactor
                         or settings.plates,
                         settings.edge_glow_strength)
            _update_hologram(ob, settings)
            _update_layer(ob, settings)
            _update_paint(ob, settings)
            _update_print(ob, settings, mask)
        elif role == "BASE":
            flakes = settings.exit_style in FLAKES + ("CHUNKS",) and settings.frag_glow
            shiny = settings.entrance == "SCALES" and settings.edge_glow  # the turning scales glint
            # it glows darkly while it slides into the shadow, or as it shimmers away in the beam
            timeline = settings.entrance in ("SHADOW", "BEAM") and settings.edge_glow
            _update_glow(ob, settings, flakes or flashes or settings.silhouette or shiny or evolve or timeline,
                         settings.frag_glow_strength if (flakes or settings.silhouette) and not (evolve or timeline)
                         else settings.edge_glow_strength)
            _update_surface(ob, settings)
            _update_husk(ob, settings)
        if role in ("TARGET", "BASE"):
            _update_inner_glow(ob, settings)
            _update_shadow(ob, settings)
    dimension.last([ob for ob in objects if ob.type == "MESH"])  # (1.25: the cel look's outlines after all ours)
    # 1.51: her twin beside her shows what she does not (its copies take the front's values from her modifiers, set
    # above), from the frame the front sets off to the frame all of her has changed
    changed = _frame_at(mask, wave_at) if wave_at > 0.0 else None
    twin.sync(settings, mask, _models(settings), sets_off,
              clock.scene_frame(mask, changed) if changed is not None else None)  # (in the scene's frames)


def _beside(settings, height):
    """(world offsets) where the old self steps out to dance beside the dancer, and where its figurine lands: to the
    side the panel says as the scene camera sees it (level), the figurine a little towards the camera too."""
    camera = settings.id_data.camera
    right, toward = Vector((1.0, 0.0, 0.0)), Vector((0.0, -1.0, 0.0))
    if camera is not None:
        m = camera.matrix_world.to_3x3()
        right = Vector((m.col[0].x, m.col[0].y, 0.0))
        toward = Vector((m.col[2].x, m.col[2].y, 0.0))
        right = right.normalized() if right.length > 1e-6 else Vector((1.0, 0.0, 0.0))
        toward = toward.normalized() if toward.length > 1e-6 else Vector((0.0, -1.0, 0.0))
    side = 1.0 if settings.split_side == "RIGHT" else -1.0
    step = right * (side * settings.split_distance)
    figurine = (right * (side * FIGURINE_AWAY[0]) + toward * FIGURINE_AWAY[1]) * height
    return tuple(step), tuple(figurine)


def _seeds(settings, location, model):
    seeds = [] if settings.seeds == "LIMBS" else [location]
    if settings.seeds != "ORIGIN":
        seeds += arrival.limb_points(model.armature)
    return seeds or [location]


def _find_move(context, settings, owner, meshes, height, least=None):
    """The first move of the kind the panel asks for (Start On) in the old model's motion, from the start frame to the
    end of the scene (1.50: with `least` the first one at that frame or later, or the last before it): a dict with its
    frame (on the nearest beat with beat sync) and the rest positions and bone names the front starts from; None when
    there is none."""
    scene = context.scene
    fps = scene.render.fps / scene.render.fps_base
    first = settings.frame_start
    frames = list(range(first, max(scene.frame_end, first + 1) + 1))
    track = motion.play(scene, owner.armature, frames, hidden=meshes)
    motion.read_winks(track, owner.meshes)
    toward = None
    if settings.trigger == "TWIN":  # (1.51) a hand held out to the side her twin stands on
        toward = tuple(twin.way(settings, twin.frame_of(owner.root, meshes)))
    if least is None:
        hit = motion.find(track, settings.trigger, height, fps, toward)
    else:
        hit = motion.find_late(track, settings.trigger, height, fps, least)
    if hit is None:
        return None
    index, parts = hit
    frame = float(frames[index])
    if settings.beat_sync:
        frame = motion.snap(frame, beats.beat_frames(), fps)
    points, names = motion.start_points(owner.armature, parts)
    found = {"frame": frame, "points": points, "bones": names, "parts": tuple(parts)}
    if toward is not None and parts and parts[0] in motion.SIDES:  # (where her fingertips were: the mirror goes there)
        found["touch"] = [float(v) for v in track.tip[parts[0]][index]]
    return found


DONE_SLACK = 3  # (1.50) frames a move may come before the change is quite done and still be the one it is done at (so a
# rebuild finds the same one again)
SQUEEZE_LEAST = 10  # ... and a change is squeezed in before a move that comes too soon when there are this many frames


def _done_at_move(settings):
    """(1.50) True when the move of the dance is to come as all of the change is done (Move Comes At), not as the
    outfits swap: for the moves it is put on (motion.MOMENTS; not for the paths found by playing the dance)."""
    return settings.trigger in motion.MOMENTS and settings.trigger_at == "DONE" and settings.path not in SAMPLED


def _hand_arrival(context, settings, owner, meshes, height, location):
    """Hand path: arrival distances (one array per mesh) and the front's pace (world units a frame). A point arrives
    when a hand first sweeps over it during the transformation (a body height of the front for the whole of it), the
    rest of the body in turn from there, along it."""
    start, end = settings.frame_start, max(settings.frame_end, settings.frame_start + 1)
    sides = {"BOTH": ("L", "R"), "LEFT": ("L",), "RIGHT": ("R",)}[settings.hand_side]
    reach = settings.hand_reach
    if settings.trail_enable and settings.trail_style in ("SLEEVE", "SASH"):
        reach += settings.trail_width  # (the silk sweeps a wider way than the bare hand)
    # (the hands never came near the body: flow out from the wrists)
    seeds = arrival.limb_points(owner.armature)[:2] or [location]
    return sampling.arrival(context.scene, owner.armature, meshes, start, end,
                            sampling.HandSweep(owner.armature, sides, reach), height, seeds)


def _picture_arrival(context, settings, owner, meshes, height, location):
    """Picture path: arrival distances, the front's pace and what the camera saw (sampling.PictureFront): a point
    arrives when the front on the picture comes over it, a body height of the front for the whole transformation, the
    rest of the body in turn from there."""
    scene = context.scene
    start, end = settings.frame_start, max(settings.frame_end, settings.frame_start + 1)
    if sampling.camera_at(scene, start) is None:
        raise EffectError("The picture path needs a scene camera")
    question = sampling.picture_question(scene, settings, owner.armature, start, end)
    values, speed = sampling.arrival(scene, owner.armature, meshes, start, end, question, height, [location])
    return values, speed, question


def _lit_arrival(context, settings, owner, meshes, height, location):
    """The paths Under the Spotlight, Sprayed On and Moving Parts First: arrival distances, the front's pace and what
    was asked (sampling.Spotlight / Spray / Moving: their records make the follow spot and the mist)."""
    scene = context.scene
    start, end = settings.frame_start, max(settings.frame_end, settings.frame_start + 1)
    armature = owner.armature
    if armature is None:
        raise EffectError("This path needs a model with an armature")
    path = settings.path
    if path == "SPOTLIGHT":
        lo, hi = mdl.rest_bounds(meshes)
        middle = Vector(((lo.x + hi.x) / 2.0, (lo.y + hi.y) / 2.0, lo.z + 0.6 * (hi.z - lo.z)))
        camera = sampling.camera_at(scene, start)
        toward = camera.matrix_world.translation - middle if camera is not None else Vector((0.0, -1.0, 0.0))
        toward.z = 0.0
        toward = toward.normalized() if toward.length > 1e-6 else Vector((0.0, -1.0, 0.0))
        up = Vector((0.0, 0.0, 1.0))
        right = (-toward).cross(up)  # the picture's right, seen from the camera
        side = -right if settings.spot_side == "LEFT" else right
        source = middle + toward * (SPOT_AHEAD * height) + up * (SPOT_ABOVE * height) + side * (SPOT_ASIDE * height)
        question = sampling.Spotlight(armature, source, side, start, end, height)
    elif path == "MIRROR":  # the ball hangs high in front of her, its spots sweeping over her as it turns
        lo, hi = mdl.rest_bounds(meshes)
        middle = Vector(((lo.x + hi.x) / 2.0, (lo.y + hi.y) / 2.0, lo.z))
        camera = sampling.camera_at(scene, start)
        toward = camera.matrix_world.translation - middle if camera is not None else Vector((0.0, -1.0, 0.0))
        toward.z = 0.0
        toward = toward.normalized() if toward.length > 1e-6 else Vector((0.0, -1.0, 0.0))
        ball = middle + toward * (sampling.MIRROR_AHEAD * height) + Vector((0.0, 0.0, sampling.MIRROR_UP * height))
        dirs = sampling.mirror_spots(tuple(ball), lo.z, lo.z + height, tuple(middle))
        fps = scene.render.fps / scene.render.fps_base
        question = sampling.MirrorBall(tuple(ball), dirs, start, fps)
    else:
        points = [mdl.rest_points_world(ob) for ob in meshes]
        if path == "SPRAY":
            sides = {"BOTH": ("L", "R"), "LEFT": ("L",), "RIGHT": ("R",)}[settings.hand_side]
            needs = [0.6 + 0.8 * sampling.patches(p, height) for p in points]
            question = sampling.Spray(armature, sides, settings.spray_reach, needs, height)
        else:
            needs = [settings.motion_amount * height * (0.5 + sampling.patches(p, height, 3.0)) for p in points]
            question = sampling.Moving(armature, needs)
    values, speed = sampling.arrival(scene, armature, meshes, start, end, question, height, [location])
    return values, speed, question


def _lit_record(path, question):
    """What the lit / sprayed / moved paths found, to keep on the mask (flat lists of floats): the follow spot's source
    and its aim every frame, the palms' nozzles every frame (frame, position, direction)."""
    out = {"kind": path}
    if path == "SPOTLIGHT":
        frames = sorted(question.aims)
        out.update({"source": [float(v) for v in question.source], "frames": [float(f) for f in frames],
                    "aims": [float(v) for f in frames for v in question.aims[f][0]],
                    "halves": [float(question.aims[f][1]) for f in frames]})
    elif path == "MIRROR":
        out.update({"ball": [float(v) for v in question.ball], "dirs": [float(v) for v in question.dirs.ravel()],
                    "start": question.start})
    elif path == "SPRAY":
        for side, way in question.nozzles.items():
            frames = sorted(way)
            out["nozzle_" + side] = [float(v) for f in frames for v in (f,) + tuple(way[f][0]) + tuple(way[f][1])]
    return out


def _moment_lead(settings, scene):
    """Frames the big moment comes after the move of the dance it is put on (MOMENTS): the balloons' cloud bursts out
    as the arms fly open and the outfits swap once it covers her."""
    if settings.trigger == "OPEN" and settings.cover_style == "BALLOONS":
        return cover.BALLOON_RISE * scene.render.fps / scene.render.fps_base
    return 0.0


def _cover_watch(context, settings, mask, owner, meshes, wave, height):
    """1.13: watch where the dancer is on the picture round the big moment (cover.watch) and keep it on the mask; for
    the covers that hide only part of her, move the moment to where they cover most of her (the coverage check)."""
    scene = context.scene
    big = _finale_start(settings, wave, mask)
    planned = _frame_at(mask, big)
    if planned is None:
        return
    fps = scene.render.fps / scene.render.fps_base
    first = max(int(math.floor(planned - cover.WATCH * fps)), 0)  # (no negative frames)
    last = int(math.ceil(planned + cover.WATCH * fps))
    if settings.cover_style == "SWATCH":
        # (1.51) the colour card is in her hand from before its first flip on: as long as any of its paces and
        # endings take (Card Flips and Card Ends may change without building again)
        plans = [photo.plan_for(settings, planned, _first_key(mask), end, pace)
                 for end in photo.ENDS for pace in photo.PACES.values()]
        first = max(min([first] + [int(math.floor(p["first"])) - 1 for p in plans]), 0)
        last = max([last] + [int(math.ceil(p["gone"])) + 1 for p in plans])
    seen, _points = cover.watch(scene, owner.armature, range(first, last + 1), hidden=meshes,
                                style=settings.cover_style, height=height)
    best, _share = cover.best_frame(settings.cover_style, seen, planned, fps)
    moved = 0.0
    if abs(best - planned) > 0.25:
        moved = best - planned
        _shift_keys(mask, moved)
        settings.frame_start = int(round(settings.frame_start + moved))
        settings.frame_end = int(round(settings.frame_end + moved))
    cover.keep(mask, seen, moved)


def _music_pace(mask):
    """The mask's keys redone frame by frame so the front runs with the music (the loudness found with the beats):
    from the same start to the same end, on through the loud parts and slow in the quiet ones."""
    curves = _scale_curves(mask)
    keys = curves[0].keyframe_points if curves else []
    if len(keys) < 2:
        return
    first, last = keys[0].co[0], keys[-1].co[0]
    start, end = keys[0].co[1], keys[-1].co[1]
    frames = np.arange(math.floor(first), math.ceil(last) + 1, dtype=np.float64)
    loud = beats.loudness_at(frames)
    if loud is None or len(frames) < 3:
        return
    push = np.maximum(loud - np.percentile(loud, 20), 0.0) ** 2
    push += 0.08 * max(float(push.mean()), 1e-6)  # (never quite stopping)
    done = np.concatenate([[0.0], np.cumsum(push[1:])])
    done /= max(done[-1], 1e-9)
    for fc in curves:
        fc.keyframe_points.clear()
    _insert_scale_keys(mask, [(float(f), start + (end - start) * float(d)) for f, d in zip(frames, done)], "LINEAR")


PART_LEAD_IN = 0.35  # (1.50) Parts on the Beat: the first part clicks on with the first beat this many seconds at least
# after the front sets off ...
PART_QUICKEST = 0.3  # ... a part a beat, or every other beat when they come quicker than this (seconds) ...
PART_RUSH = 0.85  # ... the front rushing through a part round its beat, hardly moving half way between (0: evenly) ...
PART_NOISE = 0.3  # ... and the edge's noise this share of the panel's, so the pieces of a part click on together
PART_STEAM = 0.6  # ... (the lock steam clears while the front goes this share of a part's way on)


def _part_mark(parts, k):
    """(1.50) The mask's radius at which the pieces of turn `k` click on: the middle of its stretch (`parts`:
    P_PARTS)."""
    return float(parts["lead"]) + (k + 0.5 * arrival.PART_SPREAD) * float(parts["slot"])


def _part_beats(scene, turns, first, pin=None):
    """(1.50) (the beats the `turns` body parts click on with and the next one, frames from one to the next, the frame
    the front sets off): from frame `first` on, or with `pin` (turn, frame) that turn on the beat nearest to that frame
    and the front setting off just before the first. None without beats (or past the last of them)."""
    frames = beats.beat_frames()
    if len(frames) < 2:
        return None
    fps = scene.render.fps / scene.render.fps_base
    gap = float(np.median(np.diff(frames)))
    step = 1
    while gap * step < PART_QUICKEST * fps:
        step += 1

    def beat(i):  # (beyond the ones found they go on evenly)
        if i < 0:
            return float(round(frames[0] + i * gap))
        if i >= len(frames):
            return float(round(frames[-1] + (i - len(frames) + 1) * gap))
        return float(frames[i])

    if pin is None:
        at = next((i for i, f in enumerate(frames) if f >= first + PART_LEAD_IN * fps - 0.25), None)
        if at is None:
            return None
    else:
        at = int(np.argmin(np.abs(np.asarray(frames) - pin[1]))) - pin[0] * step
        first = math.floor(beat(at) - max(PART_LEAD_IN * fps, gap))
    return [beat(at + k * step) for k in range(turns + 1)], gap * step, float(first)


def _part_tail(tail, radius):
    """(1.50) The frame the mask gets to `radius` after the parts have clicked on (`tail`: P_PART_PACE)."""
    frame, done, pace = (float(v) for v in tail)
    return max(frame + (radius - done) / max(pace, 1e-9), frame + 1.0)


def _part_pace(settings, mask, pin=None):
    """(1.50) Parts on the Beat (部位卡拍): the mask's keys redone frame by frame so the pieces of each body part click on
    round a beat of the music and all of it is on (the finale starts) with the beat after the last; then on to the end
    as fast. `pin`: _part_beats. False (the keys as they were) without the beats or the parts."""
    parts = mask.get(P_PARTS)
    curves = _scale_curves(mask)
    keys = curves[0].keyframe_points if curves else []
    if parts is None or len(keys) < 2 or settings.direction != "GROW":
        return False
    turns, radius = len(parts["turns"]), float(keys[-1].co[1])
    if not settings.beat_sync:
        return False
    found = _part_beats(settings.id_data, turns, float(math.floor(keys[0].co[0])), pin)
    if found is None:
        return False
    clicks, gap, first = found
    marks = [min(_part_mark(parts, k), radius) for k in range(turns + 1)]
    values = []
    for frame in range(int(first), int(clicks[-1]) + 1):
        if frame <= clicks[0]:
            values.append((float(frame), marks[0] * ((frame - first) / max(clicks[0] - first, 1.0)) ** 2))
            continue
        k = max(i for i, c in enumerate(clicks[:-1]) if c < frame)
        u = (frame - clicks[k]) / (clicks[k + 1] - clicks[k])
        u = (1.0 - PART_RUSH) * u + PART_RUSH * (0.5 + 4.0 * (u - 0.5) ** 3)
        values.append((float(frame), marks[k] + (marks[k + 1] - marks[k]) * u))
    tail = [clicks[-1], marks[-1], float(parts["slot"]) / gap]
    values.append((_part_tail(tail, radius), radius))
    for fc in curves:
        fc.keyframe_points.clear()
    _insert_scale_keys(mask, values, "LINEAR")
    mask[P_PART_PACE] = tail
    settings.frame_start, settings.frame_end = int(first), int(math.ceil(values[-1][0]))
    return True


def _squeeze_keys(mask, pivot, ratio):
    """(1.50) The mask's keys `ratio` times as far from frame `pivot` as they were."""
    for fc in _scale_curves(mask):
        for key in fc.keyframe_points:
            key.co[0] = pivot + (key.co[0] - pivot) * ratio
            key.handle_left[0] = pivot + (key.handle_left[0] - pivot) * ratio
            key.handle_right[0] = pivot + (key.handle_right[0] - pivot) * ratio
        fc.update()


def _shift_keys(mask, delta):
    """Move the mask's keys `delta` frames later."""
    for fc in _scale_curves(mask):
        for key in fc.keyframe_points:
            key.co[0] += delta
            key.handle_left[0] += delta
            key.handle_right[0] += delta
        fc.update()


def _frame_at(mask, radius):
    """First frame (to a quarter) at which the mask radius reaches `radius`; None if it never does."""
    curves = _scale_curves(mask)
    keys = curves[0].keyframe_points if curves else []
    if len(keys) < 2:
        return None
    frame, last = keys[0].co[0], keys[-1].co[0]
    reach = radius - 1e-5 * max(1.0, abs(radius))  # (the radius is often the last key's own value)
    while frame < last:
        if curves[0].evaluate(frame) >= reach:
            return frame
        frame += 0.25
    return last if curves[0].evaluate(last) >= reach else None  # (a last key between the quarters)


def build(context, settings):
    context.view_layer.update()  # matrix_world must reflect recent transform edits
    venom.forget()  # the motion may have changed: look for the strands in its poses again
    evil.forget()  # (1.37: and a creature's eyes in its texture)
    swell.forget()  # (1.38: and the weights a creature swells out of her by)
    shots._ROUND.clear()  # (1.33: and the push-in round her face looks again for what stands between)
    target = mdl.resolve(settings.target)
    base = mdl.resolve(settings.base) if settings.base else mdl.Model(None, None, [])
    if not target and not base:
        raise EffectError("Pick the old or the new outfit first")
    if base.root is not None and base.root == target.root:
        raise EffectError("Old and new outfit must be different models")

    # Rebuilding replaces any effect already attached to these meshes (and the dance warped by one is put back first:
    # the moves of the dance and the hands are looked for in it as it is).
    timewarp.restore_models([target, base])
    for ob in target.meshes + base.meshes:
        old = ob.get(P_MASK)
        if isinstance(old, bpy.types.Object):
            remove_effect(old)
        else:
            _cleanup_mesh(ob)

    roots = []
    unbound = []
    followers = []
    copied = 0
    if settings.follow_base and base.armature is not None and target.armature is not None:
        if target.root.type in {"EMPTY", "ARMATURE"} and base.root.type in {"EMPTY", "ARMATURE"}:
            # The new outfit takes the old one's place, also while that moves as a whole (object animation:
            # an armature modifier follows the bones, not the armature object).
            con = target.root.constraints.new("COPY_TRANSFORMS")
            con.name = FOLLOW
            con.target = base.root
            roots.append(target.root.name)
            context.view_layer.update()  # the meshes' matrix_world now include the snap
        unbound = _bind_to_armature(target.meshes, base.armature)
        # Extra bones in the new outfit (skirt, ribbons ...): keep its own armature, copying the old pose.
        if unbound and _contains_skeleton(target.armature, base.armature):
            copied = _copy_pose(target.armature, base.armature)
            followers.append(target.armature.name)
            unbound = []
    # 1.13: the outfits worn before the old one follow it the same way (chain.py shows each in its turn)
    links = chain.models(settings) if base else []
    for link in links:
        if not settings.follow_base or base.armature is None or link.armature is None:
            continue
        if link.root.type in {"EMPTY", "ARMATURE"} and base.root.type in {"EMPTY", "ARMATURE"}:
            con = link.root.constraints.new("COPY_TRANSFORMS")
            con.name = FOLLOW
            con.target = base.root
            roots.append(link.root.name)
        if _bind_to_armature(link.meshes, base.armature) and _contains_skeleton(link.armature, base.armature):
            _copy_pose(link.armature, base.armature)
            followers.append(link.armature.name)

    # (1.36) another creature on its own skeleton (become.py sizes its pose to the old model in sync: no object is
    # scaled, what is measured here is its own rest shape)
    own = become.own_skeleton(base, target, followers)
    # Measured after the snap: the new outfit takes over the old one's transform (and scale).
    lo, hi = mdl.rest_bounds((target or base).meshes)
    height = hi.z - lo.z
    if settings.auto_size and abs(height - settings.size_reference) > 1e-4 * max(height, 1.0):
        fit_sizes(settings, height)
        from . import presets  # (1.31: the preset's own sizes at her height, also when it was chosen first)

        presets.refit(settings, height)

    owner = base if base else target
    meshes = target.meshes + base.meshes
    path = settings.path
    # (1.51) the shadow twin: a sweep across her is the one that sets off on the twin's side (at the mirror between
    # the two: the gap below)
    twin_frame = twin.frame_of(owner.root, meshes)
    if settings.twin_style == "SHADOW" and path in twin.SIDEWAYS:
        path = twin.sweep(settings, twin_frame)
        if settings.path != path:
            settings.path = path
    twin_gap = 0.0
    location, bone = _origin(context, settings, owner)
    seeds = []
    layout = None
    gone = None  # (1.36) the radius at which the last of the old model is gone, when she becomes another creature
    starts = None  # the many starting points (origins.py)
    turns = {}  # (1.50) part by part: {body part: its turn}
    t0 = time.time()
    # A move of the dance starts it (Start On): found from the start frame on. A clap, a kiss, a salute or a toss of
    # the head moves the transformation to start there, from the hands or the head; turning away moves it so the swap
    # (or the middle of the wave) comes as the back is turned to the camera (after the mask is made).
    found = None
    # (1.50: a move that is to come as all of the change is done is looked for once it is known how long that takes)
    done = owner.armature is not None and _done_at_move(settings)
    if settings.trigger != "NONE" and owner.armature is not None and not done:
        found = _find_move(context, settings, owner, meshes, height)
    if found is not None and settings.trigger in motion.GESTURES:
        length = max(settings.frame_end - settings.frame_start, 1)
        settings.frame_start = int(round(found["frame"]))
        settings.frame_end = settings.frame_start + length
        if found["points"] and path == "SPHERE":
            location, bone = found["points"][0], found["bones"][0]
    elif (settings.cover_style == "SWATCH" and settings.swatch_end == "HAND" and path == "SPHERE"
          and owner.armature is not None):
        held = photo.card_hand(owner.armature)  # (1.51) the colour card: the change spreads from the hand holding it
        if held is not None:
            location, bone = held
    # (1.40) one arm first: (1.51) with Start On: Touch the Wrist the arm whose wrist she presses
    limb = settings.first_limb[0]
    if settings.trigger == "WRIST" and found is not None and (found.get("parts") or ("",))[0] in motion.SIDES:
        limb = found["parts"][0]
    speed = 0.0
    if path == "SPHERE":
        reach = mdl.max_distance(meshes, location)
    else:
        if path == "SURFACE":
            moved = found is not None and settings.trigger in motion.GESTURES and found["points"]
            seeds = found["points"] if moved else _seeds(settings, location, owner)
        # Start a little short of the surface so nothing (not even the wire ahead of the edge) shows at
        # radius 0, like the sphere that starts inside the body.
        lead = settings.wire_outer + 0.005 * height
        # sweeps and the spiral follow the model's own axes (it may stand turned in the world)
        frame = (owner.root or meshes[0]).matrix_world.to_3x3().normalized()
        if path == "HAND":
            values, speed = _hand_arrival(context, settings, owner, meshes, height, location)
        elif path == "PICTURE":
            values, speed, seen = _picture_arrival(context, settings, owner, meshes, height, location)
        elif path in LIT:
            values, speed, lit = _lit_arrival(context, settings, owner, meshes, height, location)
        elif path == "ORIGINS":
            values, speed, starts = origins.arrival_field(context, settings, owner, meshes, height)
        elif path == "PARTS" and settings.first_limb == "NONE":  # (1.50: and which part comes in which turn)
            values = arrival.part_distances(meshes, height, settings.part_order, turns)
        else:
            patterns = mdl.split_patterns(settings.lock_patterns) if settings.use_lock else []
            keys = [[None if s.material is None or any(fnmatch.fnmatchcase(mdl.material_key(s.material), q)
                                                       for q in patterns) else mdl.material_key(s.material)
                     for s in ob.material_slots] for ob in meshes]
            roles = ["TARGET"] * len(target.meshes) + ["BASE"] * len(base.meshes)
            if own and path == "SURFACE":
                # (1.36) another creature: the front runs along each body by itself, from its own hands and feet (in
                # one field the two rest shapes short-cut each other), the new one's paced by the old one's: as far
                # along at its head, its hips, its hands and feet
                count = len(target.meshes)
                own_seeds = _seeds(settings, _origin(context, settings, target)[0], target)
                new_values = arrival.compute(target.meshes, path, own_seeds, height, frame, settings.spiral_pitch,
                                             target.armature, roles[:count], keys[:count], settings.garment_order)
                old_values = arrival.compute(base.meshes, path, seeds, height, frame, settings.spiral_pitch,
                                             base.armature, roles[count:], keys[count:], settings.garment_order)
                if settings.first_limb != "NONE":  # (1.40) one arm first on each body
                    new_values = arrival.limb_first(target.meshes, new_values, limb, height)
                    old_values = arrival.limb_first(base.meshes, old_values, limb, height)
                pace = _pace(base, old_values, target, new_values)
                # (and nothing of hers left once the front is over her head: her hair's tips, a halo, props floating
                # round her are reached long after it along the body)
                last = _head_arrival(base, old_values)
                if last is not None:
                    old_values = [np.minimum(v, last + BECOME_OVER * height) for v in old_values]
                gone = max((float(v.max()) for v in old_values if len(v)), default=0.0) + lead
                values = [v * pace for v in new_values] + old_values
            else:
                values = arrival.compute(meshes, path, seeds, height, frame, settings.spiral_pitch, owner.armature,
                                         roles, keys,
                                         settings.part_order if path == "PARTS" else settings.garment_order)
                if settings.first_limb != "NONE":  # (1.40) one arm first, then the rest of her
                    values = arrival.limb_first(meshes, values, limb, height)
            if path == "PRINT":  # 1.14: the sweep up in whole layers, each coming at once (printer.py)
                values = printer.layered(values, printer.layer_height(settings, height))
        twin_gap = twin.gap(settings, meshes, frame, path)  # (1.51: from the mirror between her and her twin)
        values = [v + lead + twin_gap for v in values]
        for ob, v in zip(meshes, values):
            arrival.write(ob, v / _object_scale(ob))
        reach = max(float(v.max()) for v in values)
        if path in arrival.LAID_OUT:
            layout = arrival.front_layout(meshes, path, frame, owner.armature)
            if twin_gap > 0.0:  # (the front's decoration from the mirror too, a second one the other way: her twin's)
                layout["start"] = layout["start"] - layout["axis"] * twin_gap
                layout["span"] += twin_gap
                layout["span_back"], layout["mirror"] = layout["span"], 1.0
            location = layout["start"].copy()
            layout["lead"] = lead
    arrival_seconds = time.time() - t0

    margin = settings.noise_amount + max(settings.edge_width, settings.wire_outer) + 0.02 * height
    if path == "SPHERE" and settings.space == "POSED":
        margin += 0.1 * height
    # Flakes, particles, the undersuit and the finale go on after the front has passed: leave them time to finish.
    wave = reach + margin
    radius = wave + _extra(settings, wave, bool(base), bool(target))
    root = target.root or base.root
    collection = root.users_collection[0] if root.users_collection else context.scene.collection
    mask = _create_mask(settings, location, owner.armature, bone, collection, radius, path, owner.root,
                        layout["axis"] if layout else None, speed)
    if turns:  # 1.50: the body parts' turns, for the cues and the beats
        names = [" ".join(p for p in cues.PARTS if turns.get(p) == k) for k in range(max(turns.values()) + 1)]
        mask[P_PARTS] = {"turns": names, "slot": arrival.PART_SLOT * height, "lead": lead}
    clicking = settings.part_beats and _part_pace(settings, mask)  # ... each clicking on with a beat of the music
    if settings.music_pace and speed <= 0.0 and not clicking:  # 1.13: the front runs with the music
        _music_pace(mask)
    if speed > 0.0:  # the hand and picture paths run at their own pace: the transformation lasts as long as that takes
        mask[P_SPEED] = speed
        settings.frame_end = int(math.ceil(settings.frame_start + radius / speed))
    if path == "PICTURE":  # what the camera saw, for the sheet that draws the front (picture.py)
        mask[P_PICTURE] = picture.record(seen)
        if settings.picture_front == "SMEAR":  # the paint: the new outfit's two main colours
            outfit = target or base
            patterns = mdl.split_patterns(settings.lock_patterns) if settings.use_lock else []
            colors = picture.outfit_colors([pair for ob in outfit.meshes for pair in mdl.material_areas(ob, patterns)])
            if len(colors) >= 2:
                mask[P_PALETTE] = [v for c in colors[:2] for v in c]
    if settings.cover_style == "SWATCH":  # 1.51: the colour card's three colours, the new outfit's clothes' own
        colors = photo.find_colors(target or base,
                                   mdl.split_patterns(settings.lock_patterns) if settings.use_lock else [])
        if colors is not None:
            mask[photo.P_SWATCH] = colors
    if path in LIT:  # the follow spot's aim, the palms' nozzles (for the light, its beam and the mist)
        mask[P_LIT] = _lit_record(path, lit)
    if starts is not None:  # where the fronts set off (with the lead), for what flies onto them there
        starts["delay"] = [d + lead for d in starts["delay"]]
        mask[origins.P_ORIGINS] = starts
    if path == "PRINT":  # 1.14: the supports, picked on the rest pose, and what the laser heads aim by
        mask[printer.P_PRINT] = printer.build_record(settings, target, meshes, frame, height,
                                                     printer.layer_height(settings, height), lead)
    if (found is not None or done) and settings.trigger in motion.MOMENTS and path not in SAMPLED:
        # the swap (or the middle of the wave) as the back is turned to the camera, at the bottom of the squat, the top
        # of the jump, as the feet land; 1.50: or, with Move Comes At: All of It On, the end of the change (as the
        # finale starts), a landing as its pose: the first such move it has the time to come before
        aim = _moment(settings, wave) if _old_at_once(settings) else 0.5 * wave
        if done:
            aim = _finale_start(settings, wave)
        at = _frame_at(mask, aim)
        if done and at is not None:
            found = _find_move(context, settings, owner, meshes, height, at - DONE_SLACK)
        if found is not None and clicking:  # (that turn of the parts on the move's beat)
            count = len(mask[P_PARTS]["turns"])
            _part_pace(settings, mask, (count if done else (count - 1) // 2, found["frame"]))
        elif found is not None and at is not None:
            delta = found["frame"] + _moment_lead(settings, context.scene) - at
            _shift_keys(mask, delta)
            settings.frame_start = int(round(settings.frame_start + delta))
            settings.frame_end = int(round(settings.frame_end + delta))
            first, opening = settings.frame_start, context.scene.frame_start
            if done and first < opening and found["frame"] - opening >= SQUEEZE_LEAST:
                # (it comes too soon for all of the change to come before it: that runs faster, from the scene's first
                # frame on)
                ratio = (found["frame"] - opening) / (found["frame"] - first)
                _squeeze_keys(mask, found["frame"], ratio)
                settings.frame_start = opening
                settings.frame_end = int(math.ceil(found["frame"] + (settings.frame_end - found["frame"]) * ratio))
    if settings.cover_style != "NONE" and owner.armature is not None:
        _cover_watch(context, settings, mask, owner, meshes, wave, height)
    mask[P_TRIGGER] = found["frame"] if found is not None else -1.0
    chain.attach(mask, links)
    mask[P_ROOTS] = roots
    mask[P_FOLLOWERS] = followers
    mask[P_OWN] = bool(own)
    if own:
        become.attach(mask, target)
    if gone is not None:
        mask[P_GONE] = gone
    mask[P_PATH] = path
    mask[P_REACH] = radius
    mask[P_WAVE] = wave
    if layout is not None:  # where the front's decoration (rings.py) goes
        mask[P_LAYOUT] = {key: list(value) if isinstance(value, Vector) else value for key, value in layout.items()}
    mask[P_ROOT] = owner.root.name if owner.root is not None else ""
    # 1.51: the mirror the front was started at (where her hand was held out to her twin, with that move)
    twin.record(mask, settings, meshes, owner.root, twin_frame, found.get("touch") if found else None)
    mask[P_BROOCH] = list(_origin(context, settings, owner)[0])
    mask[P_PITCH] = settings.spiral_pitch

    target_group, base_group = ensure_node_groups()
    settings.mask = mask
    materials.ensure_wire_material(settings)
    patterns = mdl.split_patterns(settings.lock_patterns) if settings.use_lock else []
    locked = 0
    for ob in target.meshes:
        locked += _prepare_mesh(ob, "TARGET", mask, target_group, patterns)
    for ob in base.meshes:
        locked += _prepare_mesh(ob, "BASE", mask, base_group, patterns)
    mask[P_AREA] = sum(mdl.free_area(ob) for ob in base.meshes)
    mask[P_AREA_NEW] = sum(mdl.free_area(ob) for ob in target.meshes)
    sync(settings)

    # Leave behind: play the transformation once and record where the old outfit (and each chunk) breaks off, where
    # the new outfit's stars are born and where its pieces take off.
    recorded, record_seconds = 0, 0.0
    jobs = []
    for role, outfit in (("BASE", base.meshes), ("TARGET", target.meshes)):
        if _recording(settings, role):
            vertices, chunks = _record_parts(settings, role)
            for ob in outfit if vertices or chunks else ():
                jobs.append(launch.Job(ob, role == "TARGET", vertices, chunks,
                                       *_signatures(settings, role, _object_scale(ob))))
    if jobs:
        t0 = time.time()
        scene = context.scene
        physics = scene.rigidbody_world is not None and scene.rigidbody_world.enabled
        start, end = settings.frame_start, max(settings.frame_end, settings.frame_start + 1)
        warmup = scene.frame_start if physics and scene.frame_start < start else None
        busy = {job.ob for job in jobs}
        others = [ob for ob in meshes if ob not in busy] + ribbons.ribbon_objects(mask) + rings.ring_objects(mask)
        recorded = launch.record(context, jobs, others, range(start, end + 1), warmup)
        record_seconds = time.time() - t0
    return {
        "mask": mask,
        "height": height,
        "radius": radius,
        "path": path,
        "seeds": len(seeds),
        "arrival_seconds": arrival_seconds,
        "target_meshes": len(target.meshes),
        "base_meshes": len(base.meshes),
        "locked_faces": locked,
        "origin_bone": bone,
        "unbound": unbound,
        "recorded": recorded,
        "record_seconds": record_seconds,
        "trigger": found["frame"] if found is not None else None,
    }
