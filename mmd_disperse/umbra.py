"""Her shadow changes first (1.47, 影子先变): for a few seconds before the big moment the shadow she throws is already
the creature's - horns, claws, its bulk - while she still dances as herself; then she changes too (Werewolf by Night:
the change seen as a shadow on the wall; the oldest horror trick).

EEVEE (3.6 and on) leaves a material out of the shadow maps where it is see-through to shadow rays (Light Path: Is
Shadow Ray) when its shadows are hashed: so

* a shadow twin of each of the creature's meshes (a second object on the same mesh, moved by its armature only,
  every material slot given our shadow-only material: clear to the camera, solid to shadow rays) shows from Shadow
  Lead seconds before the big moment to the moment (the creature itself is there from then on: our Window group cuts
  the twin away outside that), and
* her own materials let shadow rays through in that time (UMBRA, spliced last before the output, its window driven
  by the frame; their shadows hashed while it is there, put back after).

With Wall and Light: a wall behind her and a hard spot light in front of her, so the shadows fall on the wall.
"""

import bpy
from mathutils import Vector

from . import materials
from .model import rest_bounds

P_UMBRA = "mmd_disperse_umbra"  # on our objects: the mask of their effect
TWIN = "MMD Disperse Shadow Twin"
WALL = "MMD Disperse Shadow Wall"
LAMP = "MMD Disperse Shadow Lamp"
WINDOW_GROUP = "MMDDisperse Window"
WALL_BEHIND = 0.9  # the wall this many of her heights behind her middle ...
WALL_SIZE = 6.0  # ... this many heights wide and high
LAMP_AWAY = (2.6, 0.55)  # the lamp this many heights in front of her, this many up
LAMP_POWER = 600.0  # watts for each square metre of her height


def objects(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_UMBRA) == mask]


def _window_group():
    """A Geometry Nodes group: the geometry only from frame From to frame Until (else nothing)."""
    ng = bpy.data.node_groups.get(WINDOW_GROUP)
    if ng is not None:
        return ng
    ng = bpy.data.node_groups.new(WINDOW_GROUP, "GeometryNodeTree")
    if hasattr(ng, "interface"):
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("From", in_out="INPUT", socket_type="NodeSocketFloat")
        ng.interface.new_socket("Until", in_out="INPUT", socket_type="NodeSocketFloat")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    else:
        ng.inputs.new("NodeSocketGeometry", "Geometry")
        ng.inputs.new("NodeSocketFloat", "From")
        ng.inputs.new("NodeSocketFloat", "Until")
        ng.outputs.new("NodeSocketGeometry", "Geometry")
    if hasattr(ng, "is_modifier"):
        ng.is_modifier = True
    gi = ng.nodes.new("NodeGroupInput")
    go = ng.nodes.new("NodeGroupOutput")
    time = ng.nodes.new("GeometryNodeInputSceneTime")
    before = ng.nodes.new("FunctionNodeCompare")
    before.data_type, before.operation = "FLOAT", "LESS_THAN"
    after = ng.nodes.new("FunctionNodeCompare")
    after.data_type, after.operation = "FLOAT", "GREATER_EQUAL"
    either = ng.nodes.new("FunctionNodeBooleanMath")
    either.operation = "OR"
    cut = ng.nodes.new("GeometryNodeDeleteGeometry")
    cut.domain = "POINT"
    links = ng.links
    links.new(time.outputs["Frame"], before.inputs[0])
    links.new(gi.outputs["From"], before.inputs[1])
    links.new(time.outputs["Frame"], after.inputs[0])
    links.new(gi.outputs["Until"], after.inputs[1])
    links.new(before.outputs[0], either.inputs[0])
    links.new(after.outputs[0], either.inputs[1])
    links.new(gi.outputs["Geometry"], cut.inputs["Geometry"])
    links.new(either.outputs[0], cut.inputs["Selection"])
    links.new(cut.outputs["Geometry"], go.inputs[0])
    return ng


def remove(mask, meshes=()):
    """Our twins, wall and lamp gone, her materials' shadow cut taken out (`meshes`: hers)."""
    for ob in objects(mask) if mask is not None else []:
        data = ob.data
        twin = ob.get("mmd_disperse_umbra_twin")
        bpy.data.objects.remove(ob)
        if twin:
            continue  # (the twin shares the creature's mesh)
        if isinstance(data, bpy.types.Mesh) and data.users == 0:
            bpy.data.meshes.remove(data)
        elif isinstance(data, bpy.types.Light) and data.users == 0:
            bpy.data.lights.remove(data)
    for ob in meshes:
        for slot in ob.material_slots:
            if slot.material is not None:
                materials.remove_umbra(slot.material)
    if not any(ob.get(P_UMBRA) is not None for ob in bpy.data.objects):
        mat = bpy.data.materials.get(materials.UMBRA_MATERIAL)
        if mat is not None and mat.users == 0:
            bpy.data.materials.remove(mat)


def sync(settings, mask, models, moment, height, own):
    """The shadow twins, her shadows cut and the wall as the panel says (Shadow Changes First: a creature on a skeleton
    of its own, `own`, and a big moment at frame `moment`)."""
    base = models[0] if models else None
    creature = models[-1] if len(models) > 1 else None
    remove(mask, base.meshes if base else ())
    if (mask is None or not getattr(settings, "umbra_enable", False) or not own or moment is None or moment < 0
            or base is None or creature is None):
        return []
    scene = settings.id_data
    fps = scene.render.fps / scene.render.fps_base
    start, end = float(moment) - max(settings.umbra_lead, 0.0) * fps, float(moment)
    collection = mask.users_collection[0] if mask.users_collection else scene.collection
    made = []
    shadow_only = materials.ensure_umbra_material()
    window = _window_group()
    for ob in creature.meshes:
        twin = bpy.data.objects.new(TWIN, ob.data)
        collection.objects.link(twin)
        twin.parent = ob.parent
        twin.parent_type = ob.parent_type
        twin.matrix_parent_inverse = ob.matrix_parent_inverse.copy()
        twin.matrix_basis = ob.matrix_basis.copy()
        for slot in twin.material_slots:
            slot.link = "OBJECT"
            slot.material = shadow_only
        arm = next((m.object for m in ob.modifiers if m.type == "ARMATURE" and m.object), None)
        if arm is not None:
            mod = twin.modifiers.new("Armature", "ARMATURE")
            mod.object = arm
            mod.use_vertex_groups, mod.use_bone_envelopes = True, False
        mod = twin.modifiers.new("MMD Disperse Window", "NODES")
        mod.node_group = window
        ids = {s.name: s.identifier for s in (window.interface.items_tree if hasattr(window, "interface")
                                               else window.inputs) if getattr(s, "in_out", "INPUT") == "INPUT"}
        mod[ids["From"]] = start
        mod[ids["Until"]] = end
        twin[P_UMBRA] = mask
        twin["mmd_disperse_umbra_twin"] = True
        twin.hide_select = True
        made.append(twin)
    for ob in base.meshes:
        for slot in ob.material_slots:
            if slot.material is not None:
                materials.add_umbra(slot.material, start, end)
    if settings.umbra_wall:
        made += _wall(mask, base, height, collection, settings)
    return made


def _wall(mask, base, height, collection, settings):
    lo, hi = rest_bounds(base.meshes)
    h = max(float(height), 1e-3)
    mid = (lo + hi) / 2.0
    me = bpy.data.meshes.new(WALL)
    s = WALL_SIZE * h / 2.0
    me.from_pydata([(-s, 0.0, 0.0), (s, 0.0, 0.0), (s, 0.0, 2 * s), (-s, 0.0, 2 * s)], [], [(0, 1, 2, 3)])
    me.update()
    wall = bpy.data.objects.new(WALL, me)
    collection.objects.link(wall)
    wall.location = (mid.x, mid.y + WALL_BEHIND * h, lo.z)  # (MMD models face -y: behind her is +y)
    wall.data.materials.append(materials.ensure_wall_material())
    wall[P_UMBRA] = mask
    wall.hide_select = True
    data = bpy.data.lights.new(LAMP, "SPOT")
    data.energy = LAMP_POWER * h * h
    data.spot_size = 1.2
    data.spot_blend = 0.3
    data.shadow_soft_size = 0.01 * h
    data.color = (1.0, 0.95, 0.88)
    lamp = bpy.data.objects.new(LAMP, data)
    collection.objects.link(lamp)
    at = Vector((mid.x, mid.y - LAMP_AWAY[0] * h, lo.z + LAMP_AWAY[1] * h))
    lamp.location = at
    aim = (Vector((mid.x, mid.y + WALL_BEHIND * h, lo.z + 0.5 * h)) - at)
    lamp.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
    lamp[P_UMBRA] = mask
    lamp.hide_select = True
    return [wall, lamp]
