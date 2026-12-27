"""The dance itself: when and from where the transformation starts (a clap, a blown kiss, a salute, a toss of the head,
the back turned to the camera; 1.11: a squat, a jump, landing, a footfall, a hand thrown up to the sky, a finger heart,
a wink, a cord pulled on the chest; 1.18: a fingertip at an ear, the corner of an eye or the bridge of the nose, fists
drummed on the chest; 1.39: the flash step's slide and brake with a twist of the waist, a finger gun, a belt pulled;
1.51: a hand held out to her twin, a fingertip pressed on the other wrist), and where the hands sweep over the body
(the hand path).

Short-video outfit changes are set off by a move of the dance (#拍手变装 "clap change", #飞吻变装 "kiss change" ...), and
Lynda Carter's Wonder Woman changed in the middle of a spin. The build looks for the move in the old model's motion,
from the transformation's start frame on, and moves the transformation there.

Only the armature is needed for the bones: while the frames play the meshes of both models are switched off in the
viewport, so nothing else is computed. The hand path needs the posed outfits too: their skinned vertices are read every
frame (our modifiers are not on them yet when it is worked out).
"""

import math

import numpy as np
from mathutils import Vector

from . import arrival
from .model import ORIGIN_BONES

TRIGGERS = ("NONE", "CLAP", "KISS", "SALUTE", "FLIP", "TURN", "SQUAT", "JUMP", "LAND", "STEP", "RAISE", "HEART",
            "WINK", "PULL", "GAZE", "OPEN", "TOUCH", "BEAT", "DASH", "GUN", "BELT", "TWIN", "WRIST")
# moves the front starts from (where they are made) ...
GESTURES = ("CLAP", "KISS", "SALUTE", "FLIP", "STEP", "RAISE", "HEART", "WINK", "PULL", "GAZE", "TOUCH", "BEAT",
            "GUN", "TWIN", "WRIST")
# ... and moves the big moment (the swap, or the middle of the wave) is put on
MOMENTS = ("TURN", "SQUAT", "JUMP", "LAND", "OPEN", "DASH", "BELT")
OPEN_WIDE = 0.32  # 1.13: both wrists this far out from the body's middle (a share of the height), at about the chest
OPEN_LOW = 0.06  # ... or higher (no more than this share below it), for OPEN_FRAMES frames: the arms flung open
OPEN_FRAMES = 3
ANKLES = arrival.LIMB_BONES[2:4]
TOES = (("つま先ＩＫ.L", "左つま先ＩＫ", "つま先.L", "左つま先", "toe.L", "Toes_L", "LeftToeBase", "J_Bip_L_ToeBase"),
        ("つま先ＩＫ.R", "右つま先ＩＫ", "つま先.R", "右つま先", "toe.R", "Toes_R", "RightToeBase", "J_Bip_R_ToeBase"))
HIPS = ("センター", "center", "Center", "下半身", "lower body", "Hips", "hips", "J_Bip_C_Hips")
NECK = ("首", "neck", "Neck", "J_Bip_C_Neck")
THUMBS = (("親指２.L", "左親指２", "thumb2.L", "Thumb2_L", "LeftHandThumb3", "J_Bip_L_Thumb3"),
          ("親指２.R", "右親指２", "thumb2.R", "Thumb2_R", "RightHandThumb3", "J_Bip_R_Thumb3"))
INDEXES = (("人指３.L", "左人指３", "index3.L", "Index3_L", "LeftHandIndex3", "J_Bip_L_Index3"),
           ("人指３.R", "右人指３", "index3.R", "Index3_R", "RightHandIndex3", "J_Bip_R_Index3"))
WINKS = (("ウィンク", "ウインク", "wink", "Wink", "wink_l", "Wink_L", "ウィンク２", "ウインク２"),
         ("ウィンク右", "ウインク右", "wink_r", "Wink_R", "ｳｨﾝｸ２右", "ウィンク２右", "ウインク２右"))
WRISTS = arrival.LIMB_BONES[:2]
HEAD = ("頭", "head", "Head", "J_Bip_C_Head")
CHEST = ("上半身2", "upper body2", "UpperBody2", "Chest", "chest", "J_Bip_C_Chest")
EYES = (("目.L", "左目", "eye.L", "Eye_L", "J_Adj_L_FaceEye"), ("目.R", "右目", "eye.R", "Eye_R", "J_Adj_R_FaceEye"))
FINGERS = (("中指１.L", "左中指１", "middle1.L", "MiddleFinger1_L", "J_Bip_L_Middle1"),
           ("中指１.R", "右中指１", "middle1.R", "MiddleFinger1_R", "J_Bip_R_Middle1"))
INDEX_ROOTS = (("人指１.L", "左人指１", "index1.L", "Index1_L", "LeftHandIndex1", "J_Bip_L_Index1"),
               ("人指１.R", "右人指１", "index1.R", "Index1_R", "RightHandIndex1", "J_Bip_R_Index1"))
MIDDLE_TIPS = (("中指３.L", "左中指３", "middle3.L", "MiddleFinger3_L", "LeftHandMiddle3", "J_Bip_L_Middle3"),
               ("中指３.R", "右中指３", "middle3.R", "MiddleFinger3_R", "RightHandMiddle3", "J_Bip_R_Middle3"))
SIDES = ("L", "R")
# Shares of the model height and seconds (tuned on 20 MMD dances):
CLAP_GAP = 0.06  # the palms closer than this ...
CLAP_RUSH = 0.1  # ... after coming together by this much within CLAP_TIME
CLAP_TIME = 0.4
MOUTH_DOWN = 0.035  # the mouth this far below the eyes ...
BROW_UP = 0.02  # ... the brow this far above them ...
FACE_FRONT = 0.015  # ... both this far in front of them (on the face)
LIPS_NEAR = 0.04  # the fingers (palm to fingertips) this close to the mouth, below the eyes by FACE_LOW ...
FACE_LOW = 0.015
KISS_AWAY = 0.15  # ... then the palm this much further from the mouth within KISS_TIME
KISS_TIME = 0.5
BROW_NEAR = 0.04  # the fingers at the brow, above the eyes ...
SALUTE_TIME = 0.15  # ... for this long; for both, the other hand no nearer the face than twice that
FLIP_SPEED = 350.0  # degrees a second the head tilts at against the body, at least, in a toss
BACK_TURNED = -0.5  # the body faces away from the camera at least this much (cosine)
REST_NEAR = 0.005  # hands this close to where they are in the rest pose: the motion has not started yet ...
SETTLE = 1.0  # ... and moves found within this many seconds after it leaves the rest pose do not count
SNAP = 0.3  # seconds: a move this close to a beat (with beat sync) is taken to be on it
SQUAT_DEPTH = 0.12  # the hips this far below where they stand (a share of the height): a squat
FLOOR_NEAR = 0.025  # a foot this close to its lowest is on the floor ...
JUMP_CLEAR = 0.035  # ... and both this far above it, in the air: a jump (for JUMP_TIME at least)
JUMP_TIME = 0.1
STEP_STILL = 0.5  # a foot on the floor moving slower than this (heights a second) has come down: a footfall ...
STEP_LIFT = 0.02  # ... once it was this far up since the last one
KICK_HIGH = 0.25  # a foot kicked up this high comes down within KICK_TIME: a landing (and the end of a jump)
KICK_TIME = 0.6
RAISE_UP = 0.08  # a wrist this far above the top of the head: a hand thrown up to the sky
HEART_PINCH = 0.015  # thumb and forefinger tips this close (the hand above the chest) for HEART_TIME ...
HEART_INDEX = 0.8  # ... the forefinger about straight past its knuckle (its tip this share of its length from it) ...
HEART_CURL = 0.5  # ... the middle finger curled into the palm (at most this share): not a fist, an OK sign, a claw
HEART_TIME = 0.2
PULL_NEAR = 0.07  # a palm this close to the chest or the neck ...
PULL_AWAY = 0.18  # ... then this much further from it within PULL_TIME (a cord pulled, a pin pulled out)
PULL_TIME = 0.3
WINK_SHUT = 0.6  # a wink morph past this
# 1.18: touching an earring or pushing up one's glasses (VRChat's outfit gimmicks): the forefinger's tip this close
# to an ear (out to the side and back from the eyes), the corner of an eye or the bridge of the nose for TOUCH_TIME
TOUCH_NEAR = 0.03
TOUCH_TIME = 0.15
EAR_SIDE, EAR_BACK, EAR_DOWN = 0.055, 0.035, 0.01  # where an ear is from between the eyes (model heights)
TEMPLE_SIDE, TEMPLE_BACK = 0.04, 0.005  # ... the corner of an eye, where glasses rest
BRIDGE_FRONT = 0.025  # ... the bridge of the nose
# a chest beat (Donkey Kong Bananza's ritual): a palm on the front of the chest and back out in front of it, BEAT_HITS
# times (either hand) within BEAT_SPAN seconds
BEAT_NEAR = 0.05  # (in front of the breastbone)
BEAT_SIDE = 0.1
BEAT_LEVEL = 0.09
BEAT_AWAY = 0.035
BEAT_HITS = 3
BEAT_SPAN = 1.2
# 1.39, the flash step (闪身步, the autumn 2026 dance meme: "the body slides back, the feet brake all at once, the
# waist flashes round"): the hips sliding at DASH_SPEED model heights a second at least over DASH_SLIDE seconds, then
# down to DASH_STOP within DASH_BRAKE, the upper body twisting against the legs by DASH_TWIST degrees about then
DASH_SPEED = 0.8
DASH_SLIDE = 0.15
DASH_STOP = 0.2
DASH_BRAKE = 0.1
DASH_TWIST = 15.0
DASH_NEAR = 0.15  # (seconds either side of the brake the twist is looked for in)
LOWER = ("下半身", "lower body", "LowerBody", "Hips", "hips", "pelvis", "J_Bip_C_Hips")
# a finger gun (IVE's Looks Can Kill): the forefinger straight, the middle finger curled, the wrist held out GUN_REACH
# from the chest at about its height or higher, for GUN_TIME
GUN_INDEX = 0.85
GUN_CURL = 0.6
GUN_REACH = 0.2
GUN_LOW = 0.08
GUN_TIME = 0.15
# a belt pulled (芮豆变装摇): both palms at the hips (within BELT_NEAR, BELT_LEVEL of their height), then both this much
# further from them within BELT_TIME
BELT_NEAR = 0.16
BELT_LEVEL = 0.1
BELT_AWAY = 0.1
BELT_TIME = 0.35
# (1.51) a hand held out to her twin: its fingertips this far out to the twin's side of her chest ...
TWIN_OUT = 0.3
TWIN_ARM = 0.2  # ... the wrist this far from the chest (the arm held out), above the hips ...
TWIN_TIME = 0.1  # ... for this long; the frame it is furthest out is the touch
# (1.51) a bracelet pressed: a forefinger's tip this close to the other hand's wrist ...
WRIST_NEAR = 0.045
WRIST_TIME = 0.15  # ... for this long
GAZE_ON = 15.0  # degrees: the face turned this close to the way to the camera ...
GAZE_OFF = 30.0  # ... after it was turned further away than this: eye contact (1.12)


def find_bone(armature, names):
    bones = armature.pose.bones if armature is not None else {}
    return next((bones[n] for n in names if n in bones), None)


def rest_head(armature, names):
    """World rest position of the first of `names` the armature has (None without)."""
    bones = armature.data.bones if armature is not None else {}
    bone = next((bones[n] for n in names if n in bones), None)
    return armature.matrix_world @ bone.head_local if bone is not None else None


class Track:
    """World positions of the hands (palm, wrist, fingertip) and the eyes, which way the face is turned (up and front),
    the turn of the head and of the body, the body's facing and up, the camera and how far the hands are from the
    rest pose, one row per frame."""

    def __init__(self, frames):
        self.frames = np.asarray(frames, dtype=np.float64)
        count = len(frames)
        self.palm = {side: np.full((count, 3), np.nan) for side in SIDES}
        self.wrist = {side: np.full((count, 3), np.nan) for side in SIDES}
        self.tip = {side: np.full((count, 3), np.nan) for side in SIDES}
        self.eyes = np.full((count, 3), np.nan)
        self.up = np.full((count, 3), np.nan)
        self.front = np.full((count, 3), np.nan)
        self.head_turn = np.full((count, 3, 3), np.nan)
        self.body_turn = np.full((count, 3, 3), np.nan)
        self.body_up = np.full((count, 3), np.nan)
        self.chest = np.full((count, 3), np.nan)
        self.facing = np.full((count, 3), np.nan)
        self.camera = np.full((count, 3), np.nan)
        self.from_rest = np.full(count, np.nan)  # how far the hands are from where they are in the rest pose
        # 1.11: the feet (ankles, toes), the hips, the neck, the thumb and forefinger tips, the winks (0 .. 1)
        self.ankle = {side: np.full((count, 3), np.nan) for side in SIDES}
        self.toe = {side: np.full((count, 3), np.nan) for side in SIDES}
        self.thumb = {side: np.full((count, 3), np.nan) for side in SIDES}
        self.index = {side: np.full((count, 3), np.nan) for side in SIDES}
        self.hips = np.full((count, 3), np.nan)
        self.neck = np.full((count, 3), np.nan)
        self.wink = {side: np.zeros(count) for side in SIDES}
        # how straight the forefinger and the middle finger are: knuckle to tip as a share of the rest length
        self.stretch = {finger: {side: np.full(count, np.nan) for side in SIDES} for finger in ("index", "middle")}
        # 1.39: which way the lower body faces (the waist's twist against the upper body)
        self.lower_facing = np.full((count, 3), np.nan)

    def after(self, first):
        """(1.50) The track from its row `first` on."""
        def cut(value):
            if isinstance(value, dict):
                return {key: cut(v) for key, v in value.items()}
            return value[first:] if isinstance(value, np.ndarray) else value

        out = Track(())
        for name, value in vars(self).items():
            setattr(out, name, cut(value))
        return out

    def mouth(self, height):
        return self.eyes - self.up * (MOUTH_DOWN * height) + self.front * (FACE_FRONT * height)

    def brow(self, height):
        return self.eyes + self.up * (BROW_UP * height) + self.front * (FACE_FRONT * height)


def rest_eyes(armature):
    """Armature-space rest position between the eyes: the eye bones, or about where they are from the head bone."""
    bones = armature.data.bones
    eyes = [next((bones[n] for n in names if n in bones), None) for names in EYES]
    if all(b is not None for b in eyes):
        return (eyes[0].head_local + eyes[1].head_local) / 2.0
    head = next((bones[n] for n in HEAD if n in bones), None)
    if head is None:
        return None
    reach = 0.8 * head.length
    return head.head_local + Vector((0.0, -reach, reach))


def _hand(armature, side):
    k = SIDES.index(side)
    return find_bone(armature, WRISTS[k]), find_bone(armature, FINGERS[k])


def _record(track, i, armature, camera, eyes):
    mw = armature.matrix_world
    turn = mw.to_3x3().normalized()
    for side in SIDES:
        wrist, finger = _hand(armature, side)
        if wrist is None:
            continue
        w = mw @ wrist.head
        away = (w - mw @ wrist.bone.head_local).length
        track.from_rest[i] = away if not np.isfinite(track.from_rest[i]) else max(track.from_rest[i], away)
        # the hand: from the wrist to about the fingertips (twice the way to the middle finger's root)
        f = mw @ finger.head if finger is not None else mw @ wrist.tail
        track.wrist[side][i] = w
        track.palm[side][i] = w + 0.6 * (f - w)
        track.tip[side][i] = w + 2.0 * (f - w)
    for k, side in enumerate(SIDES):
        for store, names, end in ((track.ankle, ANKLES[k], "head"), (track.toe, TOES[k], "head"),
                                  (track.thumb, THUMBS[k], "tail"), (track.index, INDEXES[k], "tail")):
            bone = find_bone(armature, names)
            if bone is not None:
                store[side][i] = mw @ getattr(bone, end)
        for finger, roots, tips in (("index", INDEX_ROOTS[k], INDEXES[k]), ("middle", FINGERS[k], MIDDLE_TIPS[k])):
            root, tip = find_bone(armature, roots), find_bone(armature, tips)
            rest = (tip.bone.tail_local - root.bone.head_local).length if root and tip else 0.0
            if rest > 1e-6:
                track.stretch[finger][side][i] = (tip.tail - root.head).length / rest
    for store, names in ((track.hips, HIPS), (track.neck, NECK)):
        bone = find_bone(armature, names)
        if bone is not None:
            store[i] = mw @ bone.head
    head = find_bone(armature, HEAD)
    if head is not None:
        track.head_turn[i] = np.array(turn @ head.matrix.to_3x3())
        if eyes is not None:
            # the face goes with the head: rest (armature space) -> posed -> world
            deform = mw @ head.matrix @ head.bone.matrix_local.inverted()
            track.eyes[i] = deform @ eyes
            spin = deform.to_3x3()
            track.up[i] = (spin @ Vector((0.0, 0.0, 1.0))).normalized()
            track.front[i] = (spin @ Vector((0.0, -1.0, 0.0))).normalized()
    body = find_bone(armature, ORIGIN_BONES)
    if body is not None:
        track.chest[i] = mw @ body.head
        track.body_turn[i] = np.array(turn @ body.matrix.to_3x3())
        # the body's facing: MMD models face -Y; turned as the bone has turned from its rest pose
        delta = body.matrix.to_3x3() @ body.bone.matrix_local.to_3x3().inverted()
        track.facing[i] = turn @ (delta @ Vector((0.0, -1.0, 0.0)))
        track.body_up[i] = (turn @ (delta @ Vector((0.0, 0.0, 1.0)))).normalized()
    lower = find_bone(armature, LOWER)
    if lower is not None:
        delta = lower.matrix.to_3x3() @ lower.bone.matrix_local.to_3x3().inverted()
        track.lower_facing[i] = turn @ (delta @ Vector((0.0, -1.0, 0.0)))
    if camera is not None:
        track.camera[i] = camera.matrix_world.translation


def play(scene, armature, frames, hidden=(), meshes=(), visit=None):
    """Play `frames` and record a Track of `armature`. The objects in `hidden` are switched off in the viewport
    meanwhile (nothing to compute for them). With `meshes`, `visit(i, frame, positions)` gets their skinned world
    positions every frame (they must stay on)."""
    track = Track(frames)
    eyes = rest_eyes(armature)
    current = scene.frame_current
    off = [ob for ob in hidden if not ob.hide_viewport and ob not in meshes]
    for ob in off:
        ob.hide_viewport = True
    try:
        for i, f in enumerate(frames):
            whole = int(math.floor(f))
            scene.frame_set(whole, subframe=float(f) - whole)  # (subframes: the dance ribbons are recorded twice a frame)
            _record(track, i, armature, scene.camera, eyes)
            if visit is not None:
                visit(i, f, [world_positions(ob) for ob in meshes])
    finally:
        for ob in off:
            ob.hide_viewport = False
        scene.frame_set(current)
    return track


def world_positions(ob):
    """Evaluated (skinned) vertex positions of a mesh in world space."""
    import bpy

    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    try:
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        mw = np.array(ev.matrix_world, dtype=np.float64)
    finally:
        ev.to_mesh_clear()
    return co.reshape(-1, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]


def _distance(a, b):
    return np.linalg.norm(a - b, axis=1)


def _fingers(track, side, points):
    """Per frame: how close the fingers (palm to fingertips) of hand `side` come to `points`, and the nearest point."""
    a, b = track.palm[side], track.tip[side]
    ab = b - a
    t = np.clip(((points - a) * ab).sum(axis=1) / np.maximum((ab * ab).sum(axis=1), 1e-12), 0.0, 1.0)
    near = a + t[:, None] * ab
    return _distance(points, near), near


def _settled(track, height, fps):
    """Per frame: False while the motion is in the rest pose and for SETTLE seconds after it leaves it (motions often
    start in the rest pose and jump into the dance, which looks like a rush of the hands)."""
    at_rest = track.from_rest <= REST_NEAR * height
    settled = np.ones(len(at_rest), dtype=bool)
    if len(at_rest) and at_rest[0]:
        moving = np.nonzero(~at_rest)[0]
        settled[:moving[0] + int(round(SETTLE * fps)) if len(moving) else len(at_rest)] = False
    return settled & ~at_rest


def _clap(track, height, fps):
    """The palms come together fast: closer than CLAP_GAP, having closed in by CLAP_RUSH within CLAP_TIME."""
    gap = _distance(track.palm["L"], track.palm["R"])
    reach = max(1, int(round(CLAP_TIME * fps)))
    settled = _settled(track, height, fps)
    for i in range(1, len(gap) - 1):
        if not np.isfinite(gap[i]) or gap[i] > CLAP_GAP * height or not settled[max(0, i - reach):i + 1].all():
            continue
        if gap[i] > gap[i - 1] or gap[i] > gap[i + 1]:
            continue
        before = gap[max(0, i - reach):i]
        if before.size and np.nanmax(before) - gap[i] > CLAP_RUSH * height:
            return i, ("L", "R")
    return None


def _alone(track, side, points, near):
    """Per frame: the other hand's fingers are not within `near` of `points` (one hand at the face, not both)."""
    other = SIDES[1 - SIDES.index(side)]
    return ~(_fingers(track, other, points)[0] <= near)


def _kiss(track, height, fps):
    """A kiss blown: the fingers of one hand at the lips (below the eyes), then its palm KISS_AWAY further from the
    mouth within KISS_TIME."""
    reach = max(1, int(round(KISS_TIME * fps)))
    mouth = track.mouth(height)
    settled = _settled(track, height, fps)
    best = None
    for side in SIDES:
        near, spot = _fingers(track, side, mouth)
        low = ((spot - track.eyes) * track.up).sum(axis=1) < -FACE_LOW * height
        ok = (near <= LIPS_NEAR * height) & low & _alone(track, side, mouth, 2.0 * LIPS_NEAR * height) & settled
        palm = _distance(track.palm[side], mouth)
        for i in range(1, len(near) - 1):
            if not ok[i] or near[i] > near[i - 1] or near[i] > near[i + 1]:
                continue
            after = palm[i + 1:i + 1 + reach]
            if after.size and np.nanmax(after) - palm[i] > KISS_AWAY * height:
                if best is None or i < best[0]:
                    best = (i, (side,))
                break
    return best


def _salute(track, height, fps):
    """A salute: the fingers of one hand held at the brow, above the eyes, for SALUTE_TIME."""
    hold = max(2, int(round(SALUTE_TIME * fps)))
    brow = track.brow(height)
    settled = _settled(track, height, fps)
    best = None
    for side in SIDES:
        near, spot = _fingers(track, side, brow)
        above = ((spot - track.eyes) * track.up).sum(axis=1) > 0.0
        at = (near < BROW_NEAR * height) & above & _alone(track, side, brow, 2.0 * BROW_NEAR * height) & settled
        run = 0
        for i, close in enumerate(at):
            run = run + 1 if close else 0
            if run >= hold:
                start = i - hold + 1
                if best is None or start < best[0]:
                    best = (start, (side,))
                break
    return best


def head_tilt_speed(track, fps):
    """Per frame: degrees a second the head tilts at against the body (nodding, tipping to the side; turning it about
    the body's up, as dancers do in a spin, does not count)."""
    head, body, up = track.head_turn, track.body_turn, track.body_up
    speed = np.zeros(len(head))
    last = None
    for i in range(len(head)):
        if not (np.isfinite(head[i]).all() and np.isfinite(body[i]).all() and np.isfinite(up[i]).all()):
            last = None
            continue
        rel = body[i].T @ head[i]
        if last is not None:
            d = rel @ last.T
            angle = math.acos(min(1.0, max(-1.0, (np.trace(d) - 1.0) / 2.0)))
            axis = np.array((d[2, 1] - d[1, 2], d[0, 2] - d[2, 0], d[1, 0] - d[0, 1]))
            length = np.linalg.norm(axis)
            if angle > 1e-6 and length > 1e-9:
                local_up = body[i].T @ up[i]
                along = float(axis @ local_up) / (length * max(np.linalg.norm(local_up), 1e-9))
                speed[i] = math.degrees(angle) * fps * math.sqrt(max(0.0, 1.0 - along * along))
        last = rel
    return speed


def _flip(track, height, fps):
    speed = head_tilt_speed(track, fps)
    settled = _settled(track, height, fps)
    for i in range(1, len(speed) - 1):
        if not (settled[i - 1] and settled[i]):
            continue
        if speed[i] >= FLIP_SPEED and speed[i] >= speed[i - 1] and speed[i] >= speed[i + 1]:
            return i, ("HEAD",)
    return None


def facing_camera(track):
    """Per frame: how much the body faces the camera (1 straight at it, -1 its back to it), on the floor plane. With
    no camera the view is taken to be from the front of the scene (-Y)."""
    face = track.facing.copy()
    face[:, 2] = 0.0
    to_cam = track.camera - track.chest
    no_cam = ~np.isfinite(to_cam).all(axis=1)
    to_cam[no_cam] = (0.0, -1.0, 0.0)
    to_cam[:, 2] = 0.0
    lengths = np.linalg.norm(face, axis=1) * np.linalg.norm(to_cam, axis=1)
    return np.where(lengths > 1e-9, (face * to_cam).sum(axis=1) / np.maximum(lengths, 1e-9), 1.0)


def _turn(track):
    facing = facing_camera(track)
    away = np.nonzero(facing < BACK_TURNED)[0]
    if not len(away):
        return None
    start = away[0]
    end = start
    while end + 1 < len(facing) and facing[end + 1] < BACK_TURNED:
        end += 1
    return start + int(np.argmin(facing[start:end + 1])), ()


def read_winks(track, meshes):
    """Fill the track's winks from the shape key animation of `meshes` (the facial expressions of the dance: read off
    their curves, nothing evaluated): per frame the strongest wink morph of each eye."""
    for ob in meshes:
        keys = ob.data.shape_keys if ob.type == "MESH" and ob.data is not None else None
        ad = keys.animation_data if keys is not None else None
        action = ad.action if ad is not None else None
        if action is None:
            continue
        curves = getattr(action, "fcurves", None)
        if curves is None:  # Blender 5.0+
            from bpy_extras import anim_utils
            bag = anim_utils.action_get_channelbag_for_slot(action, ad.action_slot)
            curves = bag.fcurves if bag is not None else []
        for fc in curves:
            path = fc.data_path
            if not path.startswith('key_blocks["') or not path.endswith('"].value'):
                continue
            name = path[len('key_blocks["'):-len('"].value')]
            for k, side in enumerate(SIDES):
                if name in WINKS[k]:
                    values = np.array([fc.evaluate(float(f)) for f in track.frames])
                    track.wink[side] = np.maximum(track.wink[side], values)
    return track


def _floor(track):
    """The lowest each foot gets (its ankle) over the track: where it stands on the floor."""
    return {side: np.nanmin(track.ankle[side][:, 2]) if np.isfinite(track.ankle[side][:, 2]).any() else np.nan
            for side in SIDES}


def _lift(track):
    """Per frame and foot: how far its ankle is above the floor."""
    low = _floor(track)
    return {side: track.ankle[side][:, 2] - low[side] for side in SIDES}


def _runs(flags):
    """(start, end) index pairs of the runs of True in `flags`."""
    runs, start = [], None
    for i, flag in enumerate(flags):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(flags) - 1))
    return runs


def _squat(track, height, fps):
    """The hips sink SQUAT_DEPTH below where they stand: the lowest point of the first such dip."""
    hips = track.hips[:, 2]
    if not np.isfinite(hips).any():
        return None
    stand = np.nanpercentile(hips, 80)  # (where they stand: a dance with many squats lowers the median)
    settled = _settled(track, height, fps)
    low = (hips < stand - SQUAT_DEPTH * height) & settled
    for start, end in _runs(low):
        return start + int(np.nanargmin(hips[start:end + 1])), ("HIPS",)
    return None


def _airborne(track, height, fps):
    """(start, end) of the runs of frames with both feet off the floor for JUMP_TIME at least."""
    lift = _lift(track)
    up = (lift["L"] > JUMP_CLEAR * height) & (lift["R"] > JUMP_CLEAR * height) & _settled(track, height, fps)
    least = max(1, int(round(JUMP_TIME * fps)))
    return [(a, b) for a, b in _runs(up) if b - a + 1 >= least]


def _jump(track, height, fps):
    """A jump: both feet in the air; its top (the hips highest)."""
    for start, end in _airborne(track, height, fps):
        hips = track.hips[start:end + 1, 2]
        top = int(np.nanargmax(hips)) if np.isfinite(hips).any() else (end - start) // 2
        return start + top, ("FEET",)
    return None


def _land(track, height, fps):
    """Landing: the first frame back on the floor after a jump, or a foot kicked KICK_HIGH up coming down within
    KICK_TIME."""
    best = None
    for _start, end in _airborne(track, height, fps):
        if end + 1 < len(track.frames):
            best = (end + 1, ("FEET",))
        break
    lift = _lift(track)
    settled = _settled(track, height, fps)
    reach = max(1, int(round(KICK_TIME * fps)))
    for side in SIDES:
        high = np.nonzero((lift[side] > KICK_HIGH * height) & settled)[0]
        if not len(high):
            continue
        i = high[0]
        down = np.nonzero(lift[side][i:i + reach] < FLOOR_NEAR * height)[0]
        if len(down) and (best is None or i + down[0] < best[0]):
            best = (i + down[0], ("FOOT_" + side,))
    return best


def footfalls(track, height, fps):
    """Every footfall of the track: (index, side, world position of the ankle on the floor). A foot comes down once
    it was STEP_LIFT up since its last footfall and is back near the floor, slow."""
    lift = _lift(track)
    settled = _settled(track, height, fps)
    steps = []
    for side in SIDES:
        a = track.ankle[side]
        if not np.isfinite(a).all(axis=1).any():
            continue
        speed = np.zeros(len(a))
        speed[1:] = np.linalg.norm(np.diff(a, axis=0), axis=1) * fps
        lifted = False  # (a foot standing when the dance starts has not come down: it must be lifted first)
        for i in range(len(a)):
            if not np.isfinite(lift[side][i]):
                continue
            if lift[side][i] > STEP_LIFT * height and settled[i]:  # (not while it leaves the rest pose)
                lifted = True
            elif lifted and settled[i] and lift[side][i] < FLOOR_NEAR * height and speed[i] < STEP_STILL * height:
                steps.append((i, side, a[i].copy()))
                lifted = False
    return sorted(steps, key=lambda step: step[0])


def _step(track, height, fps):
    steps = footfalls(track, height, fps)
    return (steps[0][0], ("FOOT_" + steps[0][1],)) if steps else None


def _raise(track, height, fps):
    """A hand thrown up to the sky: its wrist RAISE_UP above the top of the head, at its highest."""
    top = track.eyes[:, 2] + 0.08 * height  # (about the top of the head)
    settled = _settled(track, height, fps)
    best = None
    for side in SIDES:
        over = track.wrist[side][:, 2] - top
        for start, end in _runs((over > RAISE_UP * height) & settled):
            peak = start + int(np.nanargmax(over[start:end + 1]))
            if best is None or peak < best[0]:
                best = (peak, (side,))
            break
    return best


def _open(track, height, fps):
    """Both arms flung open (a drag queen's reveal, opening her cape): both wrists OPEN_WIDE out from the body's middle
    line and at about the chest's height or higher, for OPEN_FRAMES frames, after they were not; the first frame of
    that."""
    middle = track.chest if np.isfinite(track.chest).any() else track.hips
    wide = np.ones(len(track.frames), dtype=bool)
    for side in SIDES:
        reach = np.linalg.norm(track.wrist[side][:, :2] - middle[:, :2], axis=1)
        wide &= np.nan_to_num(reach) > OPEN_WIDE * height
        wide &= track.wrist[side][:, 2] > middle[:, 2] - OPEN_LOW * height  # (False where either is unknown)
    wide &= _settled(track, height, fps)
    for start, end in _runs(wide):
        if start > 0 and end - start + 1 >= OPEN_FRAMES:
            return start, ("L", "R")
    return None


def _heart(track, height, fps):
    """A finger heart: the thumb and forefinger tips of a hand crossed above the chest, the forefinger about straight,
    the other fingers curled (or both hands making one: the forefinger tips together and the thumb tips together), for
    HEART_TIME. (Over 20 dances fists, claws, thumbs up and OK signs had the tips as close: the fingers tell them
    apart.)"""
    hold = max(2, int(round(HEART_TIME * fps)))
    settled = _settled(track, height, fps)
    raised = {side: track.wrist[side][:, 2] > track.chest[:, 2] for side in SIDES}
    held = {side: (_distance(track.thumb[side], track.index[side]) < HEART_PINCH * height)
            & (track.stretch["index"][side] > HEART_INDEX) & (track.stretch["middle"][side] < HEART_CURL)
            & raised[side] & settled for side in SIDES}
    held["BOTH"] = ((_distance(track.index["L"], track.index["R"]) < 2.0 * HEART_PINCH * height)
                    & (_distance(track.thumb["L"], track.thumb["R"]) < 2.0 * HEART_PINCH * height)
                    & (_distance(track.wrist["L"], track.wrist["R"]) > 0.06 * height)
                    & raised["L"] & raised["R"] & settled)
    best = None
    for key, flags in held.items():
        for start, end in _runs(flags):
            if end - start + 1 >= hold:
                parts = ("L", "R") if key == "BOTH" else (key,)
                if best is None or start < best[0]:
                    best = (start, parts)
                break
    return best


def _wink(track):
    best = None
    for side in SIDES:
        shut = np.nonzero(track.wink[side] > WINK_SHUT)[0]
        if len(shut) and (best is None or shut[0] < best[0]):
            best = (int(shut[0]), ("EYE_" + side,))
    return best


def gaze_angles(track):
    """Per frame: the angle (degrees) between the way the face looks and the way from the eyes to the camera (nan where
    the face is unknown). With no camera the view is taken to be from the front of the scene (-Y)."""
    to_cam = track.camera - track.eyes
    no_cam = ~np.isfinite(track.camera).all(axis=1)
    to_cam[no_cam] = (0.0, -1.0, 0.0)
    lengths = np.linalg.norm(track.front, axis=1) * np.linalg.norm(to_cam, axis=1)
    cos = (track.front * to_cam).sum(axis=1) / np.maximum(lengths, 1e-9)
    return np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))


def _gaze(track, height, fps):
    """Eye contact (对视): the face turns to look straight into the camera (within GAZE_ON degrees) after looking away
    (further than GAZE_OFF), once the dance has started; from the eyes."""
    angle = gaze_angles(track)
    settled = _settled(track, height, fps)
    away = False
    for i, a in enumerate(angle):
        if not np.isfinite(a):
            continue
        if a > GAZE_OFF:
            away = True
        elif away and a < GAZE_ON and settled[i]:
            return i, ("EYE_L", "EYE_R")
    return None


def _pull(track, height, fps):
    """A cord pulled (Chainsaw Man): one palm at the chest or the neck, then PULL_AWAY further from it within
    PULL_TIME, the other hand not there."""
    reach = max(1, int(round(PULL_TIME * fps)))
    settled = _settled(track, height, fps)
    best = None
    for side in SIDES:
        palm = track.palm[side]
        # nearest point on the line from the chest to the neck
        a, b = track.chest, track.neck
        ab = b - a
        t = np.clip(((palm - a) * ab).sum(axis=1) / np.maximum((ab * ab).sum(axis=1), 1e-12), 0.0, 1.0)
        spot = a + t[:, None] * ab
        near = _distance(palm, spot)
        other = SIDES[1 - SIDES.index(side)]
        alone = ~(_distance(track.palm[other], spot) < 2.0 * PULL_NEAR * height)
        ok = (near < PULL_NEAR * height) & alone & settled
        for i in range(1, len(near) - 1):
            if not ok[i] or near[i] > near[i - 1] or near[i] > near[i + 1]:
                continue
            after = _distance(palm[i + 1:i + 1 + reach], spot[i])
            if after.size and np.nanmax(after) - near[i] > PULL_AWAY * height:
                if best is None or i < best[0]:
                    best = (i, (side,))
                break
    return best


def _touch(track, height, fps):
    """A fingertip held at an ear, the corner of an eye (one's glasses) or the bridge of the nose for TOUCH_TIME, the
    other hand not there: (the first frame of it, the eye on that side)."""
    hold = max(2, int(round(TOUCH_TIME * fps)))
    settled = _settled(track, height, fps)
    left = np.cross(track.up, track.front)  # (MMD models face -Y: their left is +X)
    best = None
    for side in SIDES:
        out = left if side == "L" else -left
        spots = (track.eyes + out * (EAR_SIDE * height) - track.front * (EAR_BACK * height)
                 - track.up * (EAR_DOWN * height),
                 track.eyes + out * (TEMPLE_SIDE * height) - track.front * (TEMPLE_BACK * height),
                 track.eyes + track.front * (BRIDGE_FRONT * height))
        tip = track.index[side]
        near = np.min([_distance(tip, spot) for spot in spots], axis=0)
        other = SIDES[1 - SIDES.index(side)]
        alone = ~(_distance(track.index[other], track.eyes) <= (EAR_SIDE + 2.0 * TOUCH_NEAR) * height)
        at = (near < TOUCH_NEAR * height) & alone & settled
        run = 0
        for i, close in enumerate(at):
            run = run + 1 if close else 0
            if run >= hold:
                start = i - hold + 1
                if best is None or start < best[0]:
                    best = (start, ("EYE_" + side,))
                break
    return best


def breastbone(track, height):
    """Per frame: about the middle of the chest: seven tenths of the way from the upper body's root to the neck (or
    0.12 model heights over the root without a neck), a little in front of the bones."""
    neck = np.where(np.isfinite(track.neck), track.neck, track.chest + track.body_up * (0.17 * height))
    return track.chest + 0.7 * (neck - track.chest) + track.facing * (0.05 * height)


def _beat(track, height, fps):
    """Fists drummed on the chest: BEAT_HITS hits (either hand) within BEAT_SPAN. A hit: a palm on the front of the
    chest (at most BEAT_NEAR in front of the breastbone, within BEAT_SIDE of its middle line and BEAT_LEVEL of its
    height), having come in from the front and going back out to it by BEAT_AWAY, never far to the side meanwhile (an
    arm swept across the chest is no beat); the last of those hits, the chest."""
    settled = _settled(track, height, fps)
    bone = breastbone(track, height)
    bounce = max(2, int(round(0.2 * fps)))
    hits = []
    for side in SIDES:
        rel = track.palm[side] - bone
        depth = (rel * track.facing).sum(axis=1)
        level = (rel * track.body_up).sum(axis=1)
        aside = np.linalg.norm(rel - depth[:, None] * track.facing - level[:, None] * track.body_up, axis=1)
        on = (depth < BEAT_NEAR * height) & (aside < BEAT_SIDE * height) & (np.abs(level) < BEAT_LEVEL * height)
        for i in range(1, len(depth) - 1):
            if not settled[i] or not on[i] or depth[i] > depth[i - 1] or depth[i] > depth[i + 1]:
                continue
            window = slice(max(0, i - bounce), i + 1 + bounce)
            before, after = depth[max(0, i - bounce):i], depth[i + 1:i + 1 + bounce]
            if (after.size and before.size and np.nanmax(after) - depth[i] > BEAT_AWAY * height
                    and np.nanmax(before) - depth[i] > BEAT_AWAY * height
                    and np.nanmax(aside[window]) < 2.0 * BEAT_SIDE * height):
                hits.append(i)
    hits.sort()
    span = BEAT_SPAN * fps
    for k in range(len(hits) - BEAT_HITS + 1):
        if hits[k + BEAT_HITS - 1] - hits[k] <= span:
            return hits[k + BEAT_HITS - 1], ("CHEST",)
    return None


def _heading(vectors):
    """Per frame: the direction (radians) of `vectors` in the floor's plane."""
    return np.arctan2(vectors[:, 1], vectors[:, 0])


def _wrap(angle):
    return (angle + np.pi) % (2.0 * np.pi) - np.pi


def waist_twist(track):
    """Per frame: how far (degrees) the upper body is turned against the lower body about the vertical (nan when either
    is unknown)."""
    return np.degrees(_wrap(_heading(track.facing) - _heading(track.lower_facing)))


def _dash(track, height, fps):
    """The flash step: the hips slide at DASH_SPEED at least over DASH_SLIDE, then are down to DASH_STOP within
    DASH_BRAKE, the waist's twist changing by DASH_TWIST within DASH_NEAR of then; the first frame they are stopped."""
    hips = track.hips[:, :2]
    if len(hips) < 4 or not np.isfinite(hips).any():
        return None
    speed = np.full(len(hips), np.nan)
    speed[1:-1] = np.linalg.norm(hips[2:] - hips[:-2], axis=1) * fps / 2.0 / max(height, 1e-9)
    twist = waist_twist(track)
    slide = max(2, int(round(DASH_SLIDE * fps)))
    brake = max(1, int(round(DASH_BRAKE * fps)))
    near = max(1, int(round(DASH_NEAR * fps)))
    settled = _settled(track, height, fps)
    for i in range(slide + 1, len(hips) - 1):
        before = speed[i - slide:i]
        if not settled[i] or not np.isfinite(before).all() or before.min() < DASH_SPEED:
            continue
        after = speed[i:i + brake + 1]
        stops = np.nonzero(np.nan_to_num(after, nan=np.inf) <= DASH_STOP)[0]
        if not len(stops):
            continue
        stop = i + int(stops[0])
        window = twist[max(0, stop - near):stop + near + 1]
        window = window[np.isfinite(window)]
        if window.size and window.max() - window.min() >= DASH_TWIST:
            return stop, ("HIPS",)
    return None


def _gun(track, height, fps):
    """A finger gun: the forefinger straight, the middle finger curled, the wrist held out GUN_REACH from the chest and no
    more than GUN_LOW below it, for GUN_TIME; (the first frame of it, the fingertip of that hand)."""
    hold = max(2, int(round(GUN_TIME * fps)))
    settled = _settled(track, height, fps)
    best = None
    for side in SIDES:
        out = _distance(track.wrist[side], track.chest)
        aim = ((track.stretch["index"][side] > GUN_INDEX) & (track.stretch["middle"][side] < GUN_CURL)
               & (out > GUN_REACH * height) & (track.wrist[side][:, 2] > track.chest[:, 2] - GUN_LOW * height)
               & settled)
        for start, end in _runs(aim):
            if end - start + 1 >= hold:
                if best is None or start < best[0]:
                    best = (start, ("TIP_" + side,))
                break
    return best


def _belt(track, height, fps):
    """A belt pulled: both palms at the hips (within BELT_NEAR of them, BELT_LEVEL of their height), then both
    BELT_AWAY further from them within BELT_TIME; the frame they are both that far."""
    reach = max(1, int(round(BELT_TIME * fps)))
    settled = _settled(track, height, fps)
    hips = track.hips
    gaps = {side: _distance(track.palm[side], hips) for side in SIDES}
    level = {side: np.abs(track.palm[side][:, 2] - hips[:, 2]) for side in SIDES}
    at = (np.nan_to_num(gaps["L"], nan=np.inf) < BELT_NEAR * height) & \
         (np.nan_to_num(gaps["R"], nan=np.inf) < BELT_NEAR * height) & \
         (np.nan_to_num(level["L"], nan=np.inf) < BELT_LEVEL * height) & \
         (np.nan_to_num(level["R"], nan=np.inf) < BELT_LEVEL * height) & settled
    for i in np.nonzero(at)[0]:
        for k in range(i + 1, min(len(hips), i + 1 + reach)):
            if (gaps["L"][k] - gaps["L"][i] > BELT_AWAY * height
                    and gaps["R"][k] - gaps["R"][i] > BELT_AWAY * height):
                return k, ("HIPS",)
    return None


def _twin(track, height, fps, toward):
    """(1.51) A hand held out to her twin, who stands to the side `toward` (a level unit vector, world): the wrist or
    the fingertips TWIN_OUT out that way from the chest, the wrist TWIN_ARM from the chest and above the hips, for
    TWIN_TIME; (the frame of the first such reach at which the hand is furthest out, that hand)."""
    if toward is None:
        return None
    way = np.asarray(toward, dtype=np.float64)
    hold = max(2, int(round(TWIN_TIME * fps)))
    settled = _settled(track, height, fps)
    hips = np.nan_to_num(track.hips[:, 2], nan=-np.inf)
    best = None
    for side in SIDES:
        out = np.fmax((track.tip[side] - track.chest) @ way, (track.wrist[side] - track.chest) @ way)
        out = np.nan_to_num(out, nan=-np.inf)
        arm = np.nan_to_num(_distance(track.wrist[side], track.chest), nan=0.0)
        held = (out > TWIN_OUT * height) & (arm > TWIN_ARM * height) & (track.wrist[side][:, 2] > hips) & settled
        for start, end in _runs(held):
            if end - start + 1 >= hold:
                peak = start + int(np.argmax(out[start:end + 1]))
                if best is None or peak < best[0]:
                    best = (peak, (side,))
                break
    return best


def _wrist(track, height, fps):
    """(1.51) A fingertip pressed on the other wrist (a bracelet, a watch): the forefinger's tip of one hand (its
    fingertips, without that bone) within WRIST_NEAR of the other hand's wrist for WRIST_TIME; (the first frame of
    it, the hand whose wrist is pressed)."""
    hold = max(2, int(round(WRIST_TIME * fps)))
    settled = _settled(track, height, fps)
    best = None
    for side in SIDES:
        other = SIDES[1 - SIDES.index(side)]
        tip = np.where(np.isfinite(track.index[side]), track.index[side], track.tip[side])
        near = np.nan_to_num(_distance(tip, track.wrist[other]), nan=np.inf)
        at = (near < WRIST_NEAR * height) & settled
        run = 0
        for i, close in enumerate(at):
            run = run + 1 if close else 0
            if run >= hold:
                start = i - hold + 1
                if best is None or start < best[0]:
                    best = (start, (other,))
                break
    return best


def find(track, kind, height, fps, toward=None):
    """(index into the track's frames, what it starts from: hand sides "L" / "R", "HEAD", "HIPS", "FEET", "FOOT_L" /
    "FOOT_R" or "EYE_L" / "EYE_R") of the first `kind` of move in the track, None when there is none. `toward` (1.51):
    the side her twin stands on, for the hand held out to it."""
    if kind == "SQUAT":
        return _squat(track, height, fps)
    if kind == "JUMP":
        return _jump(track, height, fps)
    if kind == "LAND":
        return _land(track, height, fps)
    if kind == "STEP":
        return _step(track, height, fps)
    if kind == "RAISE":
        return _raise(track, height, fps)
    if kind == "HEART":
        return _heart(track, height, fps)
    if kind == "WINK":
        return _wink(track)
    if kind == "GAZE":
        return _gaze(track, height, fps)
    if kind == "PULL":
        return _pull(track, height, fps)
    if kind == "CLAP":
        return _clap(track, height, fps)
    if kind == "KISS":
        return _kiss(track, height, fps)
    if kind == "SALUTE":
        return _salute(track, height, fps)
    if kind == "FLIP":
        return _flip(track, height, fps)
    if kind == "TURN":
        return _turn(track)
    if kind == "OPEN":
        return _open(track, height, fps)
    if kind == "TOUCH":
        return _touch(track, height, fps)
    if kind == "BEAT":
        return _beat(track, height, fps)
    if kind == "DASH":
        return _dash(track, height, fps)
    if kind == "GUN":
        return _gun(track, height, fps)
    if kind == "BELT":
        return _belt(track, height, fps)
    if kind == "TWIN":
        return _twin(track, height, fps, toward)
    if kind == "WRIST":
        return _wrist(track, height, fps)
    return None


def find_late(track, kind, height, fps, least):
    """(1.50) As find: the first `kind` of move at frame `least` or later; when there is none, the last before it."""
    best, first = None, 0
    while first < len(track.frames):
        hit = find(track.after(first), kind, height, fps)
        if hit is None:
            break
        best = (first + hit[0], hit[1])
        if track.frames[best[0]] >= least:
            break
        first = best[0] + 1
    return best


def start_points(armature, parts):
    """Rest-pose world positions (and bone names) the front starts from for the found move's parts."""
    points, names = [], []
    for part in parts:
        if part == "HEAD":
            choices = [HEAD]
        elif part == "HIPS":
            choices = [HIPS]
        elif part == "FEET":
            choices = list(ANKLES)
        elif part.startswith("FOOT_"):
            choices = [ANKLES[SIDES.index(part[-1])]]
        elif part.startswith("EYE_"):
            choices = [EYES[SIDES.index(part[-1])], HEAD]
            choices = [next((c for c in choices if rest_head(armature, c) is not None), HEAD)]
        elif part.startswith("TIP_"):  # (1.39: the forefinger's tip, else the wrist)
            choices = [INDEXES[SIDES.index(part[-1])], WRISTS[SIDES.index(part[-1])]]
            choices = [next((c for c in choices if rest_head(armature, c) is not None), choices[-1])]
        elif part == "CHEST":  # (the upper body's second bone, else its root)
            choices = [next((c for c in (CHEST, ORIGIN_BONES) if rest_head(armature, c) is not None), ORIGIN_BONES)]
        else:
            choices = [WRISTS[SIDES.index(part)]]
        for bones in choices:
            p = rest_head(armature, bones)
            if p is not None:
                points.append(p)
                names.append(next(n for n in bones if n in armature.data.bones))
    return points, names


def snap(frame, beats, fps):
    """`frame` moved onto the nearest beat within SNAP seconds (unchanged when there is none)."""
    near = [b for b in beats if abs(b - frame) <= SNAP * fps]
    return min(near, key=lambda b: abs(b - frame)) if near else frame


def hand_touches(scene, armature, meshes, frames, sides, reach, hidden=()):
    """For every vertex of `meshes`: the frame (fractional) at which one of the hands (`sides`) first came within
    `reach` of it while the frames played, np.inf if never (sampling.HandSweep)."""
    from . import sampling

    return sampling.touch_frames(scene, armature, meshes, frames, sampling.HandSweep(armature, sides, reach), hidden)
