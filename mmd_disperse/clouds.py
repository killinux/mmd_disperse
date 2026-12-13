"""Clouds part (1.45, 云层开洞): a ceiling of dark cloud over her turns slowly and, as the big moment comes, opens a
hole right over her head, light pouring down through it onto her (Dragon Ball Super: Beerus, the god form: "clouds
gather and part, streams of light descend from the heavens").

Our objects: a flat disc of cloud CLOUD_HEIGHT of her height over the floor where she starts, CLOUD_REACH of her height
out from her (its scale her height, so its material works in heights: materials.ensure_cloud_material), its custom
properties driven by the frame (HOLE: 0 shut .. 1 open, TURN: how far the clouds have turned; the material reads them
as object attributes), and a spot light in the hole shining down on her, as bright as the hole is open.
"""

import math

import bpy
import numpy as np

from . import clock, materials
from .model import rest_points_world

P_CLOUD = "mmd_disperse_cloud"  # on our objects: the mask of their effect
NAME = "MMD Disperse Clouds"
LIGHT = "MMD Disperse Cloud Light"
HOLE = "mmdd_cloud_hole"
TURN = "mmdd_cloud_turn"
CLOUD_HEIGHT = 2.6  # the clouds this many of her heights over the floor ...
CLOUD_REACH = 9.0  # ... reaching this many out from her
RINGS, SIDES = 10, 96  # the disc: this many rings of this many points
OPEN = (1.4, 0.25)  # the hole opens from this many seconds before the big moment to this many after
TURN_RATE = 0.012  # the clouds turn this many radians a frame
LIGHT_POWER = 900.0  # the light at full: this many watts for each square metre of her height, times Light From Above
SPOT = math.radians(26.0)  # how wide it shines


def objects(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_CLOUD) == mask]


def remove(mask):
    for ob in objects(mask) if mask is not None else []:
        data = ob.data
        bpy.data.objects.remove(ob)
        if isinstance(data, bpy.types.Mesh) and data.users == 0:
            bpy.data.meshes.remove(data)
        elif isinstance(data, bpy.types.Light) and data.users == 0:
            bpy.data.lights.remove(data)


def _disc():
    """The disc, CLOUD_REACH across in each direction (its own units: her heights), in rings so it bends no light."""
    verts = [(0.0, 0.0, 0.0)]
    faces = []
    for r in range(1, RINGS + 1):
        rad = CLOUD_REACH * (r / RINGS) ** 1.5
        for k in range(SIDES):
            t = 2.0 * math.pi * k / SIDES
            verts.append((rad * math.cos(t), rad * math.sin(t), 0.0))
    for k in range(SIDES):
        faces.append((0, 1 + k, 1 + (k + 1) % SIDES))
    for r in range(1, RINGS):
        a, b = 1 + (r - 1) * SIDES, 1 + r * SIDES
        for k in range(SIDES):
            k2 = (k + 1) % SIDES
            faces.append((a + k, b + k, b + k2, a + k2))
    me = bpy.data.meshes.new(NAME)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def _drive(owner, path, expression, mask, index=-1):
    clock.drive(owner, path, expression, mask, index)


def sync(settings, mask, models, moment, height):
    """The clouds and their light as the panel says (Clouds Part), the hole opening round the big moment at frame
    `moment`; none without it or a moment."""
    remove(mask)
    if mask is None or not getattr(settings, "cloud_enable", False) or moment is None or not models:
        return []
    pts = [rest_points_world(ob) for ob in models[0].meshes]
    pts = np.concatenate([p for p in pts if len(p)]) if any(len(p) for p in pts) else np.zeros((0, 3))
    if not len(pts):
        return []
    h = max(float(height), 1e-3)
    where = ((pts[:, 0].min() + pts[:, 0].max()) / 2.0, (pts[:, 1].min() + pts[:, 1].max()) / 2.0,
             pts[:, 2].min() + CLOUD_HEIGHT * h)
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    disc = bpy.data.objects.new(NAME, _disc())
    collection.objects.link(disc)
    disc.location = where
    disc.scale = (h, h, h)
    disc[P_CLOUD] = mask
    disc.hide_select = True
    disc.data.materials.append(materials.ensure_cloud_material())
    materials.update_cloud_material(settings.cloud_color, settings.glow_color, settings.cloud_light)
    opens = "smoothstep(%.2f, %.2f, frame)" % (float(moment) - OPEN[0] * fps, float(moment) + OPEN[1] * fps)
    disc[HOLE] = 0.0
    disc[TURN] = 0.0
    _drive(disc, '["%s"]' % HOLE, opens, mask)
    _drive(disc, '["%s"]' % TURN, "frame * %.4f" % TURN_RATE, mask)
    made = [disc]
    power = LIGHT_POWER * h * h * float(settings.cloud_light)
    if power > 0.0:
        data = bpy.data.lights.new(LIGHT, "SPOT")
        data.color = tuple(settings.glow_color)[:3]
        data.spot_size = SPOT
        data.spot_blend = 0.5
        data.shadow_soft_size = 0.05 * h
        lamp = bpy.data.objects.new(LIGHT, data)
        collection.objects.link(lamp)
        lamp.location = (where[0], where[1], where[2] - 0.05 * h)
        lamp[P_CLOUD] = mask
        lamp.hide_select = True
        _drive(data, "energy", "%.2f * %s" % (power, opens), mask)
        made.append(lamp)
    return made
