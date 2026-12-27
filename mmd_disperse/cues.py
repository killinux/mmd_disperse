"""Cues (1.50): the moments of the transformation a video is cut and dubbed on, in the scene's frames - the front setting
off, the big moment, the symbiote's (or the new creature's) roar, the mask splitting open, the goo snapping back, the
creature turning back into her, each body part of the armour clicking on, each flip of the colour card (1.51).

They are marked on the timeline (Timeline Markers: 时间轴标记; our markers' names start with MARKER and carry no camera,
so they switch nothing) and, with the impact frames, shake the picture (Impact Shake: 冲击震动): a jolt at each, a rumble
all through a roar. The shake is keyed on the effect's clock empty (clock.SHAKE), the compositor moves the picture by it
(compositor.update_shake). effect.py works out the moments.
"""

import math

from bpy.app.translations import pgettext_iface as iface_

MARKER = "MMDD "  # our markers' names start with it (the camera moves' with shots.MARKER)
CONTEXT = "MMDDCue"  # the cues' names are translated in a context of their own (Blender's words for Click, Head ... are
# others)
NAMES = {"START": "Sets Off", "MOMENT": "Big Moment", "ROAR": "Roars", "SPLIT": "Mask Splits", "SNAP_BACK": "Goo Snaps Back",
         "TURN_BACK": "Turns Back", "CLICK": "Click", "FLIP": "Card Flips"}  # (1.51: the colour card's flips)
PARTS = {"FEET": "Feet", "HANDS": "Hands", "SHINS": "Shins", "FOREARMS": "Forearms", "THIGHS": "Thighs",
         "UPPER_ARMS": "Upper Arms", "HIPS": "Hips", "BELLY": "Belly", "CHEST": "Chest", "NECK": "Neck", "HEAD": "Head"}
JOLTS = {"MOMENT": 1.0, "ROAR": 0.7, "SNAP_BACK": 0.6, "TURN_BACK": 0.4}  # how hard each shakes the picture ...
JOLT_FADE = 0.06  # ... fading to a third in this many seconds
RUMBLE = 0.3  # a roar goes on shaking it this hard ...
RUMBLE_EASE = (0.1, 0.25)  # ... easing in and out over these shares of it


def _ours(scene):
    from .shots import MARKER as SHOTS

    return [m for m in scene.timeline_markers if m.name.startswith(MARKER) and not m.name.startswith(SHOTS)
            and m.camera is None]


def clear(scene):
    """Our cue markers off the timeline."""
    for m in _ours(scene):
        scene.timeline_markers.remove(m)


def label(kind, parts=""):
    """A cue's name in the interface's language: its kind and, clicking on, its body parts (`parts`: names of PARTS)."""
    text = iface_(NAMES[kind], CONTEXT)
    where = "/".join(iface_(PARTS[p], CONTEXT) for p in parts.split() if p in PARTS)
    return MARKER + text + (" " + where if where else "")


def mark(scene, cues):
    """Our markers: one at each of `cues` (kind, frame, frames it lasts, body parts); the ones there were go."""
    clear(scene)
    for kind, frame, _lasts, parts in cues:
        scene.timeline_markers.new(label(kind, parts), frame=int(math.ceil(frame - 1e-6)))


def shake_values(cues, fps):
    """{frame: how hard the picture shakes, 0 .. 1} for `cues`: up at once at each of JOLTS (as the goo snaps back when
    it is all in) and fading, and a rumble while it roars."""
    out = {}
    for kind, frame, lasts, _parts in cues:
        top = JOLTS.get(kind)
        if top is None:
            continue
        first = int(math.ceil(frame - 1e-6))
        if kind == "ROAR":
            for i in range(int(lasts) + 1):
                u = i / max(lasts, 1.0)
                env = min(u / RUMBLE_EASE[0], 1.0) * min((1.0 - u) / RUMBLE_EASE[1], 1.0)
                out[first + i] = max(out.get(first + i, 0.0), RUMBLE * env)
        at = int(math.ceil(frame + lasts - 1e-6)) if kind == "SNAP_BACK" else first
        i, value = 0, top
        while value > 0.02:
            out[at + i] = max(out.get(at + i, 0.0), value)
            i += 1
            value = top * math.exp(-i / max(JOLT_FADE * fps, 1e-3))
    return out
