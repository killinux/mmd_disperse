"""The liquid glass lens (1.41, 液态玻璃透镜): a few drops of thick clear glass slide along the edge as it sweeps over
her, magnifying and bending the body behind them, running together and splitting again; behind them she is changed
(Apple's Liquid Glass of 2025, on a body). With a sweeping edge only (up, down, across ...: the drops ride on its
plane).

One object of ours at the world's origin carrying node_groups.build_glass_group (the drops: points on the front's
plane made a volume and a mesh again, so they melt together), in materials.ensure_glass_material (clear glass with a
rainbow rim; EEVEE refracts through it as through the clear ice)."""

import bpy
from mathutils import Matrix

from . import arrival, materials
from .node_groups import GLASS_GROUP, ensure_glass_group, input_identifiers

NAME = "MMD Disperse Glass"
P_GLASS = "mmd_disperse_glass"  # on our object: the mask of its effect
VOXEL = 0.012  # the drops' mesh is made on a grid this share of the model height
P_LAYOUT = "mmd_disperse_layout"  # (the mask's: where a sweep starts, its axes and the body's half sizes; effect.py)


def objects(mask):
    return [ob for ob in bpy.data.objects if ob.get(P_GLASS) == mask]


def wanted(settings, mask):
    return (mask is not None and settings.glass_enable and settings.glass_drops > 0
            and mask.get("mmd_disperse_path") in arrival.SWEEPS and mask.get(P_LAYOUT) is not None)


def sync(settings, mask, height, wave):
    """Create / update / remove the drops as the panel says."""
    if not wanted(settings, mask):
        remove(mask)
        return None
    layout = mask[P_LAYOUT].to_dict() if hasattr(mask[P_LAYOUT], "to_dict") else dict(mask[P_LAYOUT])
    ob = next(iter(objects(mask)), None)
    if ob is None:
        me = bpy.data.meshes.new(NAME)
        ob = bpy.data.objects.new(NAME, me)
        collection = mask.users_collection[0] if mask.users_collection else settings.id_data.collection
        collection.objects.link(ob)
        ob[P_GLASS] = mask
        ob.hide_select = True
        mod = ob.modifiers.new(NAME, "NODES")
        mod.node_group = ensure_glass_group()
    ob.matrix_world = Matrix.Identity(4)
    mat = materials.ensure_glass_material()
    values = {
        "Mask": mask,
        "U": tuple(layout["u"]),
        "V": tuple(layout["v"]),
        "Half U": float(layout["half_u"]),
        "Half V": float(layout["half_v"]),
        "Count": int(settings.glass_drops),
        "Size": settings.glass_size,
        "Voxel": max(VOXEL * height, 1e-4),
        "Wave": wave,
        "Material": mat,
    }
    for mod in ob.modifiers:
        if mod.type == "NODES" and mod.node_group and mod.node_group.name == GLASS_GROUP:
            ids = input_identifiers(mod.node_group)
            for name, value in values.items():
                if ids.get(name) is not None and value is not None:
                    mod[ids[name]] = value
    ob.update_tag()
    return ob


def remove(mask):
    for ob in objects(mask) if mask is not None else []:
        data = ob.data
        bpy.data.objects.remove(ob)
        if isinstance(data, bpy.types.Mesh) and data.users == 0:
            bpy.data.meshes.remove(data)
