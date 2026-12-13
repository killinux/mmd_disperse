"""Camera moves at the big moment (变身镜头): a whip pan, a roll, a zoom punch, a dolly zoom, an orbit round the dancer
(with the dance frozen: bullet time) or the cuts of a game's ultimate; or a camera rising with the change from the
feet to the head (1.13, the rising reveal); or a journey out to the Earth or into her eye (1.17, voyage.py).

The scene camera's own animation is never touched. A camera of ours rides on it (Child Of: where it is when its own
transform is zero) and makes the whip, the roll, the punch and the dolly on its own keys; the orbit and the cuts have
cameras of their own. Timeline markers switch to ours just for the move and back to the scene camera (or the one the
scene's own markers pick then). The compositor smears the picture in the fast moves (Directional Blur on the frame).
"""

import math

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Matrix, Quaternion, Vector

from . import compositor, voyage

NAME = "MMD Disperse Camera"
PIVOT = "MMD Disperse Camera Pivot"
P_SHOT = "mmd_disperse_shot"  # on our cameras and the pivot: the mask of their effect
P_ROLE = "mmd_disperse_shot_role"  # ... RIDE (on the scene camera), ORBIT, PIVOT, LOW, EYES, WIDE (the cuts)
P_USER = "mmd_disperse_user_camera"  # on the mask: the scene camera the moves ride on and go back to
P_KEY = "mmd_disperse_shot_key"  # on the mask: the orbit and the cuts as they were set up (redone when it changes)
ZOOM = "mmdd_zoom"  # on the riding camera: its focal length as a share of the scene camera's (keyed)
MARKER = "MMD Disperse Shot"  # our timeline markers' names start with it
STYLES = ("WHIP", "ROLL", "PUNCH", "DOLLY", "ORBIT", "CUTS", "RISE", "EARTH", "PUPIL", "CLOSEUP", "OVERHEAD")
RIDING = ("WHIP", "ROLL", "PUNCH", "DOLLY", "RISE", "CLOSEUP", "OVERHEAD")
OVERHEAD_UP = 1.7  # (1.48) the overhead shot: this many of her heights over her chest, looking straight down ...
OVERHEAD_EASE = 0.35  # ... getting up there and back down in this many seconds
AIM = "MMD Disperse Aim"  # the riding camera's Damped Track at her head for the push-in on her face (1.28)
CLOSEUP_SHARE = 0.33  # the push-in on her face: her head this share of the picture's height ...
CLOSEUP_ZOOM = (1.15, 4.0)  # ... within these focal length factors ...
CLOSEUP_IN, CLOSEUP_OUT = 0.5, 0.7  # ... pushed in over these seconds before the moment and eased back out after ...
CLOSEUP_AIM = 0.55  # ... aimed this far up her head bone (0 its root at the neck, 1 the crown)
CLOSEUP_FACE = math.radians(30.0)  # (1.33) ... coming round her as it pushes in, to at most this far off the way her
# face faces at the moment (from the front, not the top of her head when she looks down or away) ...
CLOSEUP_SWING = math.radians(60.0)  # ... swinging at most this far round her from the scene camera's side ...
CLOSEUP_LEVEL = (math.radians(-15.0), math.radians(30.0))  # ... from no further below / above her face's level ...
CLOSEUP_LOW = 0.3  # ... and never lower than this share of her height over her feet (looking down, her face
# would take it under the floor) ...
CLOSEUP_AWAY = (math.radians(120.0), math.radians(165.0))  # ... and less, then not at all, when she faces this far away
CLOSEUP_AIM_LEAD = 0.25  # (1.33) ... its aim at her head fully on by this share of the push-in (and kept on until
# the ease back is this share from its end): half on while it came round her face, it looked past her
CLOSEUP_SMOOTH = 0.5  # ... following her face frame by frame, smoothed over this many seconds ...
CLOSEUP_TURN = math.radians(90.0)  # ... turning round her no faster than this a second ...
CLOSEUP_CLEAR = (0.25, 0.3)  # ... and less where something stands between her face and it (looked for from this
# share of her height off her face; the camera stays that much clear of it, a share of the way round)
_ROUND = {}  # (1.33) what the push-in came round to, for what (kept while Blender runs: a sync on every setting
# changed would hide and show her meshes again to look for what stands between)
SWING = 2.5  # how far a whip pan swings each way, in the picture's widths (between ...
SWING_RANGE = (math.radians(20.0), math.radians(75.0))  # ... these angles)
ROLL = math.radians(100.0)  # ... and a roll
PUNCH = 1.3  # how far a zoom punch zooms in (focal length)
RISE_ZOOM = 2.2  # the rising reveal comes this close (focal length) ...
RISE_BELOW = 0.12  # ... looking this far (model heights) below the top of what has changed ...
RISE_BACK = 0.7  # ... and pulls back to the scene camera's picture over this many seconds when it is all done
BLUR = {"WHIP": 0.12, "ROLL": math.radians(35.0), "PUNCH": 0.25}  # the compositor's smear at the fastest
# The cuts (a game's ultimate): a low angle, the eyes close up, a wide shot from above at the moment; when each starts
# and ends as a share of the Move Time before (-) or after (+) the moment, and its focal lengths (it pushes in)
CUTS = (("LOW", -0.45, -0.25, (18.0, 22.0)), ("EYES", -0.25, 0.0, (50.0, 62.0)), ("WIDE", 0.0, 0.3, (30.0, 30.0)))
CENTER_BONES = ("センター", "center", "Center", "下半身", "lower body", "Hips", "hips", "J_Bip_C_Hips")
HEAD_BONES = ("頭", "head", "Head", "J_Bip_C_Head")


def shot_objects(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_SHOT) == mask]


def _ours(mask, role):
    return next((ob for ob in shot_objects(mask) if ob.get(P_ROLE) == role), None)


def user_camera(scene, mask):
    """The camera the moves ride on and switch back to: the one kept on the mask, else the scene camera when it is
    not one of ours."""
    cam = mask.get(P_USER) if mask is not None else None
    if isinstance(cam, bpy.types.Object) and cam.type == "CAMERA" and cam.name in bpy.data.objects:
        return cam
    cam = scene.camera
    if cam is not None and cam.type == "CAMERA" and cam.get(P_SHOT) is None:
        return cam
    return None


def carrier(scene, mask):
    """The camera a sheet in front of the picture (the speed lines) hangs on: the riding camera when there is one
    (it is the scene camera outside the moves), else the scene camera."""
    ride = _ours(mask, "RIDE") if mask is not None else None
    return ride or user_camera(scene, mask) or scene.camera


def _curves(ob):
    ad = ob.animation_data
    action = ad.action if ad is not None else None
    if action is None:
        return []
    curves = getattr(action, "fcurves", None)
    if curves is None:  # Blender 5.0+: the curves are kept per slot
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(action, ad.action_slot)
        curves = bag.fcurves if bag is not None else []
    return list(curves)


def _key(ob, path, keys, index=-1, interpolation="LINEAR"):
    """Key `path` of `ob` (or its `index`) at (frame, value) and set the keys' interpolation (Blender 3.6 run from the
    command line ignores the preference)."""
    for frame, value in keys:
        if index >= 0:
            getattr(ob, path)[index] = value
            ob.keyframe_insert(path, index=index, frame=frame)
        elif path.startswith('["'):
            ob[path[2:-2]] = value
            ob.keyframe_insert(path, frame=frame)
        elif path.startswith("constraints["):
            ob.constraints[path.split('"')[1]].influence = value
            ob.keyframe_insert(path, frame=frame)
        else:
            setattr(ob, path, value)
            ob.keyframe_insert(path, frame=frame)
    for fc in _curves(ob):
        for k in fc.keyframe_points:
            k.interpolation = interpolation
        fc.update()


def _new_camera(name, source, collection, mask, role):
    data = source.data.copy()
    data.name = name
    if data.animation_data is not None:
        data.animation_data_clear()
    ob = bpy.data.objects.new(name, data)
    collection.objects.link(ob)
    ob[P_SHOT] = mask
    ob[P_ROLE] = role
    return ob


def _riding(mask, user, collection):
    """Our camera on the scene camera: Child Of with nothing in between, its focal length the scene camera's times
    ZOOM (so a camera whose zoom is animated keeps it)."""
    ob = _ours(mask, "RIDE")
    if ob is not None:
        return ob
    ob = _new_camera(NAME, user, collection, mask, "RIDE")
    con = ob.constraints.new("CHILD_OF")
    con.name = "MMD Disperse Ride"
    con.target = user
    con.inverse_matrix = Matrix.Identity(4)
    ob[ZOOM] = 1.0
    driver = ob.data.driver_add("lens").driver
    driver.type = "SCRIPTED"
    for name, id_type, target, path in (("lens", "CAMERA", user.data, "lens"), ("zoom", "OBJECT", ob, '["%s"]' % ZOOM)):
        var = driver.variables.new()
        var.name = name
        var.type = "SINGLE_PROP"
        var.targets[0].id_type = id_type
        var.targets[0].id = target
        var.targets[0].data_path = path
    driver.expression = "lens * zoom"
    return ob


def _clear_keys(ob):
    if ob.animation_data is not None:
        ob.animation_data_clear()


def _width_angle(scene, camera):
    """The angle across the picture of `camera` (its sensor fit and the render's shape)."""
    corners = camera.data.view_frame(scene=scene)
    if camera.data.type == "ORTHO":
        return math.radians(30.0)
    half = max(abs(c.x) for c in corners) / max(abs(corners[0].z), 1e-9)
    return 2.0 * math.atan(half)


def _swing(frame, before, after, angle):
    """Keys of a swing out to `angle` over `before` frames (faster and faster), a jump to -`angle` at `frame` and
    back to 0 over `after` frames (slower and slower)."""
    keys = [(frame - before + i, angle * (i / before) ** 2) for i in range(before)]
    keys.append((frame - 0.02, angle))
    keys += [(frame + j, -angle * (1.0 - j / after) ** 2) for j in range(after + 1)]
    return keys


def _ramp(frame, before, after, amount):
    """Driver expression on the frame: up to `amount` at `frame` over `before` frames, down over `after` (the
    compositor's smear, as fast as the move)."""
    return ("{a:.4f} * (clamp((frame - {s}) / {b}, 0, 1) * (frame < {f}) + clamp(1 - (frame - {f}) / {n}, 0, 1) * "
            "(frame >= {f}))").format(a=amount, s=frame - before, b=float(before), f=frame, n=float(after))


def _markers(scene):
    return [m for m in scene.timeline_markers if m.name.startswith(MARKER)]


def _camera_at(scene, frame):
    """The camera the scene's own markers pick at `frame` (None when it has none)."""
    picked, best, first, first_frame = None, None, None, None
    for m in scene.timeline_markers:
        if m.camera is None or m.name.startswith(MARKER):
            continue
        if m.frame <= frame and (best is None or m.frame > best):
            picked, best = m.camera, m.frame
        if first_frame is None or m.frame < first_frame:
            first, first_frame = m.camera, m.frame
    return picked or first


def _set_markers(scene, user, cuts):
    """Our markers: each of `cuts` (frame, camera), then back to the scene camera; before them the scene camera too
    when the scene has no markers of its own (the first marker's camera holds before it)."""
    for m in _markers(scene):
        scene.timeline_markers.remove(m)
    if not cuts:
        return
    own = any(m.camera is not None for m in scene.timeline_markers)
    first, last = cuts[0][0], cuts[-1][0]
    marks = list(cuts[:-1]) + [(last, _camera_at(scene, last) or user)]
    if not own:
        marks.insert(0, (first - 1, user))
    for i, (frame, camera) in enumerate(marks):
        m = scene.timeline_markers.new("%s %d" % (MARKER, i), frame=int(frame))
        m.camera = camera


def _orbit(scene, mask, user, collection, start, end, focus, angle):
    """The orbit: a camera on a pivot at the dancer, set where the scene camera is as it starts (no jump), the pivot
    turning `angle` about the up from `start` to `end`, eased in and out."""
    pivot = _ours(mask, "PIVOT")
    if pivot is None:
        pivot = bpy.data.objects.new(PIVOT, None)
        pivot.empty_display_type = "SPHERE"
        collection.objects.link(pivot)
        pivot[P_SHOT] = mask
        pivot[P_ROLE] = "PIVOT"
    cam = _ours(mask, "ORBIT") or _new_camera(NAME + " Orbit", user, collection, mask, "ORBIT")
    current = scene.frame_current
    scene.frame_set(int(start))
    seen, lens = user.matrix_world.copy(), user.data.lens
    scene.frame_set(current)
    _clear_keys(pivot)
    pivot.location = focus
    pivot.rotation_euler = (0.0, 0.0, 0.0)
    cam.parent = pivot
    cam.matrix_parent_inverse = Matrix.Translation(-focus)
    cam.matrix_basis = seen
    cam.data.lens = lens
    _key(pivot, "rotation_euler", ((start, 0.0), (end, angle)), index=2, interpolation="BEZIER")
    return cam


def _bone(armature, names):
    bones = armature.pose.bones if armature is not None else {}
    return next((bones[n] for n in names if n in bones), None)


def _follow(cam, armature, names, level_only):
    """Let `cam`, placed for the armature's rest pose, follow the bone of `names` from there (with `level_only` only
    across the floor: a squat must not take a low camera under it): Child Of with the bone's rest matrix as the
    inverse. False without such a bone."""
    bone = _bone(armature, names)
    for con in [c for c in cam.constraints if c.name == "MMD Disperse Follow"]:
        cam.constraints.remove(con)
    if bone is None:
        return False
    con = cam.constraints.new("CHILD_OF")
    con.name = "MMD Disperse Follow"
    con.target = armature
    con.subtarget = bone.name
    rest = armature.matrix_world @ bone.bone.matrix_local
    if level_only:
        con.use_location_z = False
        con.use_rotation_x = con.use_rotation_y = con.use_rotation_z = False
        con.use_scale_x = con.use_scale_y = con.use_scale_z = False
        rest = Matrix.Translation((rest.translation.x, rest.translation.y, 0.0))
    con.inverse_matrix = rest.inverted()
    return True


def _aim(cam, spot, at):
    """`cam` at `spot`, looking at `at`, upright."""
    cam.matrix_basis = Matrix.Translation(spot) @ (at - spot).to_track_quat("-Z", "Y").to_matrix().to_4x4()


def _cuts(scene, mask, user, collection, armature, frame, length, focus, height):
    """The three cameras of the cuts placed round the dancer as the scene camera sees it at the moment, following the
    hips across the floor (the low and the wide shot) and the head (the eyes): (start frame, camera) of each."""
    fps = scene.render.fps / scene.render.fps_base
    current = scene.frame_current
    scene.frame_set(int(frame))
    seen = user.matrix_world.translation.copy()
    scene.frame_set(current)
    focus = Vector(focus)
    back = focus - seen
    back.z = 0.0
    back = back.normalized() if back.length > 1e-6 else Vector((0.0, 1.0, 0.0))
    side = back.cross(Vector((0.0, 0.0, 1.0)))
    up = Vector((0.0, 0.0, 1.0))
    floor = focus.z - 0.62 * height  # (the focus is the chest)
    eyes = None
    head = _bone(armature, HEAD_BONES)
    if head is not None:
        eyes = armature.matrix_world @ (head.bone.head_local + Vector((0.0, -0.8 * head.bone.length,
                                                                         0.8 * head.bone.length)))
    out = []
    for role, start, _end, lens in CUTS:
        cam = _ours(mask, role) or _new_camera("%s %s" % (NAME, role.title()), user, collection, mask, role)
        _clear_keys(cam)
        _clear_keys(cam.data)  # (its focal length keys too: the moment may have moved)
        cam.data.sensor_fit = user.data.sensor_fit
        if role == "LOW":  # from the front, low, close: looking up at the dancer
            _aim(cam, focus - back * (0.75 * height) - up * (focus.z - floor - 0.12 * height) + side * (0.15 * height),
                 focus + up * (0.2 * height))
            _follow(cam, armature, CENTER_BONES, True)
        elif role == "EYES" and eyes is not None:  # the eyes close up, riding on the head
            _aim(cam, eyes - Vector((0.0, 0.2 * height, 0.0)), eyes)
            if not _follow(cam, armature, HEAD_BONES, False):
                _aim(cam, focus + up * (0.3 * height) - back * (0.25 * height), focus + up * (0.3 * height))
        elif role == "EYES":
            _aim(cam, focus + up * (0.3 * height) - back * (0.25 * height), focus + up * (0.3 * height))
        else:  # WIDE: high and a quarter round
            spot = focus + (-back * math.cos(0.6) + side * math.sin(0.6)) * (2.3 * height) + up * (0.45 * height)
            _aim(cam, spot, focus - up * (0.08 * height))
            _follow(cam, armature, CENTER_BONES, True)
        first = int(round(frame + start * length * fps))
        last = int(round(frame + _end * length * fps))
        _key(cam.data, "lens", ((first, lens[0]), (max(last, first + 1), lens[1])), interpolation="LINEAR")
        out.append((first, cam))
    return out


def _face_ahead(armature, head):
    """(1.33) The way her face faces in her head bone's own space: her eyes in front of her head (level, in her rest
    pose), else -Y (an MMD model faces -Y)."""
    from .motion import EYES

    bones = armature.data.bones
    eyes = [next((bones[n] for n in names if n in bones), None) for names in EYES]
    ahead = Vector((0.0, -1.0, 0.0))
    if all(e is not None for e in eyes):
        mid = (eyes[0].head_local + eyes[1].head_local) / 2.0 - head.bone.head_local
        mid.z = 0.0
        if mid.length > 1e-6:
            ahead = mid.normalized()
    return head.bone.matrix_local.to_3x3().inverted() @ ahead


def _face_swing(seen, facing, spot, far, low):
    """(1.33) The way from her face `spot` to the riding camera for the push-in, from the scene camera's way `seen` (at
    `far`) towards the way her face faces `facing`: to CLOSEUP_FACE off it (swinging at most CLOSEUP_SWING; less and
    less when she faces away), from no further below or above her face's level than CLOSEUP_LEVEL (never past where
    the scene camera is), never under the world height `low`."""
    off = seen.angle(facing)
    away = min(max((off - CLOSEUP_AWAY[0]) / (CLOSEUP_AWAY[1] - CLOSEUP_AWAY[0]), 0.0), 1.0)
    swing = min(max(off - CLOSEUP_FACE, 0.0), CLOSEUP_SWING) * (1.0 - away)
    turn_axis = seen.cross(facing)
    if swing < 1e-3 or turn_axis.length < 1e-6:
        return seen.copy()
    goal = Quaternion(turn_axis.normalized(), swing) @ seen
    level = math.asin(min(max(goal.z, -1.0), 1.0))
    was = math.asin(min(max(seen.z, -1.0), 1.0))
    keep = min(max(level, min(CLOSEUP_LEVEL[0], was)), max(CLOSEUP_LEVEL[1], was))
    if low is not None:  # (not under the floor)
        keep = max(keep, math.asin(min(max((low - spot.z) / max(far, 1e-9), -1.0), 1.0)))
    flat = Vector((goal.x, goal.y, 0.0))
    if flat.length < 1e-6:
        flat = Vector((seen.x, seen.y, 0.0))
    if flat.length < 1e-6:
        return goal
    return flat.normalized() * math.cos(keep) + Vector((0.0, 0.0, math.sin(keep)))


def _clear_shares(scene, hidden, spots, seens, fars, goals, shares, near):
    """(1.33) How far round to her face (0 .. the share pushed in) the riding camera can come at each frame with
    nothing between her face `spots` and it (the way `seens` -> `goals`, `fars` away): her meshes and the effect's
    (`hidden`) off meanwhile, our own objects looked through; from `near` off her face. A prop she dances by, the
    floor or a wall in the way: it comes round less there (pulled back a little more, to stay clear)."""
    off = [ob for ob in hidden if ob is not None and not ob.hide_viewport]
    for ob in off:
        ob.hide_viewport = True
    out = []
    try:
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()

        def blocked(spot, way, far):
            start, left = spot + way * near, far - near
            for _try in range(6):
                if left <= 0.0:
                    return False
                hit, where, _n, _i, ob, _m = scene.ray_cast(deps, start, way, distance=left)
                if not hit:
                    return False
                if ob is None or not (ob.name.startswith("MMD Disperse") or any(
                        str(k).startswith("mmd_disperse") for k in ob.keys())):
                    return True
                step = (where - start).length + 1e-4  # (ours: looked through)
                start, left = where + way * 1e-4, left - step
            return False

        for spot, seen, far, goal, share in zip(spots, seens, fars, goals, shares):
            whole = seen.rotation_difference(goal)

            def way_at(k):
                return Quaternion().slerp(whole, k) @ seen

            if share <= 0.0 or far <= near or not blocked(spot, way_at(share), far):
                out.append(share)
                continue
            low, high = 0.0, share
            for _step in range(7):
                mid = (low + high) / 2.0
                if blocked(spot, way_at(mid), far):
                    high = mid
                else:
                    low = mid
            out.append(max(low - CLOSEUP_CLEAR[1] * share, 0.0))
    finally:
        for ob in off:
            ob.hide_viewport = False
        bpy.context.view_layer.update()
    return out


def _round_to_face(scene, user, armature, head, keys, hidden, low, fps, height=1.0):
    """(1.33) The riding camera's place in the scene camera's space at each of `keys` ((frame, how far it is pushed in
    0 .. 1), a frame apart) for the push-in to come round to her face: her dance played once (her head and the scene
    camera, `hidden` off meanwhile: inertia.play), at each frame the way round to her face (_face_swing), smoothed
    over CLOSEUP_SMOOTH seconds and turning at most CLOSEUP_TURN a second (her head's quick turns do not shake it),
    as far round as it is pushed in, never under the world height `low`, and less where something stands between
    (_clear_shares). [] when it never need move."""
    from . import inertia

    frames = [int(f) for f, _e in keys]
    drive = next((tuple(d.driver.expression for d in ob.animation_data.drivers) for ob in bpy.data.objects
                  if ob.type == "EMPTY" and ob.get("mmd_disperse_roar") is not None and ob.animation_data), ())
    ua = user.animation_data.action.name if user.animation_data and user.animation_data.action else ""
    key = inertia._motion_key(scene, armature, frames, ("CLOSEUP", user.name, ua, str(drive),
                                                         tuple(round(v, 4) for v in user.location)))
    want = (key, round(low, 5) if low is not None else None, round(height, 5),
            tuple(round(min(max(e, 0.0), 1.0), 4) for _f, e in keys))
    if want in _ROUND:
        return _ROUND[want]
    played = inertia.play(scene, armature, [head.name], frames, hidden, key, objects=[user])
    heads, cams = played[head.name], played[("OB", user.name)]
    ahead = _face_ahead(armature, head)
    aim = Vector((0.0, CLOSEUP_AIM * head.bone.length, 0.0))
    spots, seens, fars, goals = [], [], [], []
    for m, c in zip(heads, cams):
        spot = m @ aim
        there = c.translation - spot
        far = max(there.length, 1e-9)
        seen = there / far
        facing = m.to_3x3() @ ahead
        goal = _face_swing(seen, facing.normalized(), spot, far, low) if facing.length > 1e-9 else seen.copy()
        spots.append(spot)
        seens.append(seen)
        fars.append(far)
        goals.append(goal)
    if all(g.angle(v) < 1e-3 for g, v in zip(goals, seens)):
        _ROUND.clear()
        _ROUND[want] = []
        return []
    # smoothed (a Gaussian over CLOSEUP_SMOOTH seconds) and turning no faster than CLOSEUP_TURN
    sigma = max(CLOSEUP_SMOOTH * fps / 4.0, 0.5)
    reach = int(math.ceil(2.0 * sigma))
    smooth = []
    for i in range(len(goals)):
        total = Vector((0.0, 0.0, 0.0))
        for j in range(max(0, i - reach), min(len(goals), i + reach + 1)):
            total += goals[j] * math.exp(-0.5 * ((j - i) / sigma) ** 2)
        smooth.append(total.normalized() if total.length > 1e-9 else goals[i])
    step = CLOSEUP_TURN / max(fps, 1.0)
    for i in range(1, len(smooth)):
        apart = smooth[i - 1].angle(smooth[i])
        if apart > step:
            smooth[i] = Quaternion().slerp(smooth[i - 1].rotation_difference(smooth[i]), step / apart) @ smooth[i - 1]
    # (less round where a prop, the floor or a wall stands between; that eased in and out over the frames about - on
    # the share of the push-in it keeps, so where nothing stands between it comes round with the push-in: eased on the
    # push-in itself it lagged it, not half way round at the moment)
    pushed = [min(max(e, 0.0), 1.0) for _f, e in keys]
    shares = _clear_shares(scene, hidden, spots, seens, fars, smooth, pushed, CLOSEUP_CLEAR[0] * height)
    kept = [share / push if push > 1e-6 else 1.0 for share, push in zip(shares, pushed)]
    least = [min(kept[max(0, i - reach):i + reach + 1]) for i in range(len(kept))]
    eased = []
    for i in range(len(least)):
        total = weight = 0.0
        for j in range(max(0, i - reach), min(len(least), i + reach + 1)):
            w = math.exp(-0.5 * ((j - i) / sigma) ** 2)
            total += least[j] * w
            weight += w
        eased.append(pushed[i] * min(total / max(weight, 1e-9), kept[i]))
    out = []
    for (f, _e), e, spot, seen, far, goal, c in zip(keys, eased, spots, seens, fars, smooth, cams):
        way = Quaternion().slerp(seen.rotation_difference(goal), min(max(e, 0.0), 1.0)) @ seen
        there = spot + way * far
        if low is not None and there.z < low and e > 0.0:
            there.z = low
        out.append((f, c.inverted() @ there))
    _ROUND.clear()
    _ROUND[want] = out
    return out


def _lead(e):
    """(1.33) How far the push-in's aim is on when it is pushed in `e` (0 .. 1): fully by CLOSEUP_AIM_LEAD, smoothly."""
    t = min(max(e / CLOSEUP_AIM_LEAD, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def _closeup(scene, ride, user, armature, frame, length, focus, height, fps, hidden=()):
    """The push-in on her face on the riding camera (1.28): its focal length up to where her head takes CLOSEUP_SHARE
    of the picture's height (as the scene camera sees it at the moment), over CLOSEUP_IN seconds before frame `frame`,
    held for `length` seconds and eased back; a Damped Track at her head bone, its influence keyed with the zoom, turns
    the camera onto her face and follows it (without a head bone it zooms on the chest `focus`, lifted); 1.33: and
    it comes round to the front of her face, following it (_round_to_face). Its cuts."""
    head = _bone(armature, HEAD_BONES)
    current = scene.frame_current
    scene.frame_set(int(frame))
    if head is not None:
        bottom = armature.matrix_world @ head.head
        top = armature.matrix_world @ head.tail
    else:
        bottom = Vector(focus) + Vector((0.0, 0.0, 0.2 * height))
        top = bottom + Vector((0.0, 0.0, 0.14 * height))
    seen = [world_to_camera_view(scene, user, p) for p in (bottom, top)]
    scene.frame_set(current)
    share = max(abs(seen[1].y - seen[0].y), 1e-3) if all(v.z > 0.0 for v in seen) else CLOSEUP_SHARE
    zoom = min(max(CLOSEUP_SHARE / share, CLOSEUP_ZOOM[0]), CLOSEUP_ZOOM[1])
    for con in [c for c in ride.constraints if c.name == AIM]:
        ride.constraints.remove(con)
    if head is not None:
        con = ride.constraints.new("DAMPED_TRACK")
        con.name = AIM
        con.target = armature
        con.subtarget = head.name
        con.head_tail = CLOSEUP_AIM
        con.track_axis = "TRACK_NEGATIVE_Z"
        con.influence = 0.0
    before, after = max(int(round(CLOSEUP_IN * fps)), 2), max(int(round(CLOSEUP_OUT * fps)), 3)
    hold = frame + max(int(round(length * fps)), 1)
    eased_in = [(k / float(before)) ** 2 * (3.0 - 2.0 * k / float(before)) for k in range(before + 1)]
    eased_out = [1.0 - (k / float(after)) ** 2 * (3.0 - 2.0 * k / float(after)) for k in range(1, after + 1)]
    shares = ([(frame - before + k, e) for k, e in enumerate(eased_in)] + [(hold, 1.0)]
              + [(hold + k, e) for k, e in enumerate(eased_out, 1)])
    _key(ride, '["%s"]' % ZOOM, [(f, 1.0 + (zoom - 1.0) * e) for f, e in shares])
    if head is not None:  # (on ahead of the push-in: it comes round her face with it)
        _key(ride, 'constraints["%s"].influence' % AIM,
             [(f, _lead(e)) for f, e in shares])
    if head is not None:  # (1.33) round to her face as it pushes in, following it, and back as it eases out
        every = dict(shares)
        frames = range(frame - before, hold + after + 1)
        keys = _round_to_face(scene, user, armature, head, [(f, every.get(f, 1.0)) for f in frames], hidden,
                              armature.matrix_world.translation.z + CLOSEUP_LOW * height, fps, height)
        if keys:
            _key(ride, "location", keys)
    return [(frame - before, ride), (hold + after + 1, None)]


def _rise(ride, user, rise, focus, height, fps):
    """The rising reveal on the riding camera: close up (RISE_ZOOM), turned to look at the part just changed as the
    change climbs (`rise`: (frame, height of the top of what has changed)), then back out to the scene camera's
    picture. Its cuts."""
    to_camera = user.matrix_world.inverted()
    floor = rise[0][1]
    turns, last = [], None
    for frame, top in rise:
        z = max(top - RISE_BELOW * height, floor + 0.1 * height)
        aim = (to_camera @ Vector((focus[0], focus[1], z))).normalized()
        euler = Vector((0.0, 0.0, -1.0)).rotation_difference(aim).to_euler("XYZ")  # (no roll: the least turn)
        if last is not None:
            euler.make_compatible(last)
        turns.append((frame, euler))
        last = euler
    first, end = rise[0][0], rise[-1][0]
    back = max(int(round(RISE_BACK * fps)), 2)
    eased = [1.0 - (k / float(back)) ** 2 * (3.0 - 2.0 * k / float(back)) for k in range(1, back + 1)]
    turns += [(end + k, Euler((last.x * e, last.y * e, last.z * e), "XYZ")) for k, e in enumerate(eased, 1)]
    _key(ride, "rotation_euler", turns)
    _key(ride, '["%s"]' % ZOOM, [(first, RISE_ZOOM), (end, RISE_ZOOM)]
         + [(end + k, 1.0 + (RISE_ZOOM - 1.0) * e) for k, e in enumerate(eased, 1)])
    return [(first, ride), (end + back + 1, None)]


def _overhead(ride, user, focus, height, frame, half, fps):
    """(1.48) The overhead shot on the riding camera (the ceiling-fan shot): from the scene camera's place up over her
    chest (OVERHEAD_UP of her height), looking straight down with her front at the top of the picture, held through the
    change, and back. Its cuts."""
    ease = max(int(round(OVERHEAD_EASE * fps)), 2)
    above = Matrix.LocRotScale(Vector((focus[0], focus[1], focus[2] + OVERHEAD_UP * height)),
                               Euler((0.0, 0.0, math.pi), "XYZ").to_quaternion(), Vector((1.0, 1.0, 1.0)))
    loc, rot, _scale = (user.matrix_world.inverted() @ above).decompose()
    euler = rot.to_euler("XYZ")
    first, last = frame - half, frame + half
    for index in range(3):
        _key(ride, "location", [(first, 0.0), (first + ease, loc[index]), (last - ease, loc[index]), (last, 0.0)],
             index=index, interpolation="BEZIER")
        _key(ride, "rotation_euler", [(first, 0.0), (first + ease, euler[index]), (last - ease, euler[index]),
                                      (last, 0.0)], index=index, interpolation="BEZIER")
    return [(first, ride), (last + 1, None)]


def sync(settings, mask, moment, focus, armature=None, height=1.0, rise=None, hidden=(), meshes=()):
    """Set up the camera move of the panel round the big moment (frame `moment`) at `focus` (a world point, the
    chest): our cameras, their keys, the markers and the compositor's smear; or remove it when it is off. The rising
    reveal follows `rise` ((frame, height of the top of the change) from the start of the wave to its end). The journey
    into the pupil finds the eyes on `meshes` (the dancing model's) and plays the dance with `hidden` switched off."""
    scene = settings.id_data
    user = user_camera(scene, mask)
    style = settings.shot_style
    # (the rising reveal follows the change, not the big moment: it needs `rise` only)
    if (not settings.shot_enable or user is None or focus is None
            or (not rise if style == "RISE" else moment is None)):
        remove(mask, scene)
        return
    mask[P_USER] = user
    fps = scene.render.fps / scene.render.fps_base
    frame = int(moment) if moment is not None else 0
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    keep = (("RIDE",) if style in RIDING else ("ORBIT", "PIVOT") if style == "ORBIT"
            else voyage.EARTH_ROLES if style == "EARTH" else voyage.PUPIL_ROLES if style == "PUPIL"
            else tuple(c[0] for c in CUTS))
    for ob in [o for o in shot_objects(mask) if o.get(P_ROLE) not in keep]:
        _delete(ob)
    blur, center = {}, (0.5, 0.5)
    if style in RIDING:
        ride = _riding(mask, user, collection)
        _clear_keys(ride)
        ride[ZOOM] = 1.0
        ride.location = (0.0, 0.0, 0.0)  # (1.33: the push-in's swing round her face left it elsewhere)
        ride.rotation_euler = (0.0, 0.0, 0.0)
        if style != "CLOSEUP":
            for con in [c for c in ride.constraints if c.name == AIM]:
                ride.constraints.remove(con)
        if style in ("WHIP", "ROLL"):
            before, after = max(int(round(0.12 * fps)), 2), max(int(round(0.18 * fps)), 3)
            # (a whip swings a few widths of the picture: the dancer is out of it for two or three frames)
            swing = min(max(SWING * _width_angle(scene, user), SWING_RANGE[0]), SWING_RANGE[1])
            _key(ride, "rotation_euler", _swing(frame, before, after, swing if style == "WHIP" else ROLL),
                 index=1 if style == "WHIP" else 2)
            blur["shift" if style == "WHIP" else "turn"] = _ramp(frame, before, after, BLUR[style])
            cuts = [(frame - before, ride), (frame + after + 1, None)]
        elif style == "RISE":
            cuts = _rise(ride, user, rise, focus, height, fps)
        elif style == "CLOSEUP":
            cuts = _closeup(scene, ride, user, armature, frame, settings.shot_length, focus, height, fps, hidden)
        elif style == "OVERHEAD":  # (1.48)
            cuts = _overhead(ride, user, focus, height, frame, max(int(round(0.5 * settings.shot_length * fps)), 4),
                             fps)
        elif style == "PUNCH":
            before, after = max(int(round(0.07 * fps)), 2), max(int(round(0.15 * fps)), 3)
            _key(ride, '["%s"]' % ZOOM, [(frame - before, 1.0), (frame, PUNCH), (frame + 1, PUNCH),
                                          (frame + 1 + after, 1.0)])
            blur["zoom"] = _ramp(frame, before, after + 1, BLUR["PUNCH"])
            cuts = [(frame - before, ride), (frame + after + 2, None)]
        else:  # DOLLY: back away and zoom in just as much, so the dancer stays the same size and the world stretches
            half = max(int(round(0.5 * settings.shot_length * fps)), 4)
            away = (user.matrix_world.translation - Vector(focus)).length
            back = 0.8 * away
            keys = [(frame - half + i, back * math.sin(0.5 * math.pi * i / half) ** 2) for i in range(2 * half + 1)]
            _key(ride, "location", keys, index=2)
            _key(ride, '["%s"]' % ZOOM, [(f, (away + b) / max(away, 1e-6)) for f, b in keys])
            cuts = [(frame - half, ride), (frame + half + 1, None)]
        seen = world_to_camera_view(scene, user, Vector(focus))
        center = (min(max(seen.x, 0.0), 1.0), min(max(seen.y, 0.0), 1.0))
    elif style == "ORBIT":
        half = max(int(round(0.5 * settings.shot_length * fps)), 4)
        cam = _orbit(scene, mask, user, collection, frame - half, frame + half, Vector(focus),
                     math.radians(settings.shot_angle))
        cuts = [(frame - half, cam), (frame + half + 1, None)]
    elif style == "CUTS":
        cuts = _cuts(scene, mask, user, collection, armature, frame, settings.shot_length, focus, height)
        cuts.append((int(round(frame + CUTS[-1][2] * settings.shot_length * fps)) + 1, None))
    elif style == "EARTH":
        cuts = voyage.earth(scene, mask, user, collection, frame, settings.shot_length, focus, height)
    elif style == "PUPIL":
        cuts = voyage.pupil(scene, mask, user, collection, armature, frame, settings.shot_length, focus, height,
                            hidden, meshes)
    else:
        cuts = []
    _set_markers(scene, user, cuts)
    if blur:
        compositor.add_camera_blur(scene)
    compositor.update_camera_blur(scene, blur, center)


def _delete(ob):
    data = ob.data
    bpy.data.objects.remove(ob)
    if data is not None and data.users == 0:
        if isinstance(data, bpy.types.Camera):
            bpy.data.cameras.remove(data)
        elif isinstance(data, bpy.types.Mesh):
            bpy.data.meshes.remove(data)


def remove(mask, scene=None):
    """Our cameras, the pivot and the markers go; the scene camera is the scene's again and the smear is off."""
    scenes = [scene] if scene is not None else list(bpy.data.scenes)
    user = user_camera(scenes[0], mask) if scenes else None
    for ob in shot_objects(mask):
        _delete(ob)
    for sc in scenes:
        if _markers(sc):
            for m in _markers(sc):
                sc.timeline_markers.remove(m)
            if user is not None and (sc.camera is None or sc.camera.name not in bpy.data.objects
                                     or sc.camera.get(P_SHOT) is not None):
                sc.camera = user
        compositor.update_camera_blur(sc, {})
    for key in (P_USER, P_KEY):
        if mask is not None and key in mask:
            del mask[key]
    voyage.forget(mask)
    from . import materials

    materials.remove_voyage_materials()
