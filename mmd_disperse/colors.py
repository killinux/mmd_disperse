"""The colour of every face of an outfit (1.41): what the splat storm's dots and the voxels are painted with, so they
are the outfit's own colours. Worked out once at building time: each face's colour is its material's base texture at
the middle of the face's UVs (the texture read once, at most MAX_SIDE pixels on a side), times the material's own
colour (an untextured material: its colour alone), as linear RGB; stored on the mesh as a face attribute (ATTR_RGB),
which the dots and blocks made from the faces carry along."""

import bpy
import numpy as np

ATTR_RGB = "mmdd_rgb"
MAX_SIDE = 512  # textures are read at most this many pixels on a side
P_KEY = "mmd_disperse_rgb_key"  # on the mesh: what its colours were worked out from


def _texture(mat):
    """The material's base texture: mmd_tools' "mmd_base_tex", else an image node feeding the base colour, else the
    first image node with an image."""
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return None
    nodes = mat.node_tree.nodes
    node = nodes.get("mmd_base_tex")
    if node is not None and getattr(node, "image", None) is not None:
        return node.image
    images = [n for n in nodes if n.bl_idname == "ShaderNodeTexImage" and n.image is not None]
    for n in images:
        if any(link.to_socket.name in ("Base Color", "Color", "Base Tex", "Color1", "A") for out in n.outputs
               for link in out.links):
            return n.image
    return images[0] if images else None


def _tint(mat):
    """The material's own colour (mmd_tools' diffuse colour, else its viewport colour), linear RGB."""
    if mat is None:
        return np.array([0.8, 0.8, 0.8])
    mmd = getattr(mat, "mmd_material", None)
    if mmd is not None and hasattr(mmd, "diffuse_color"):
        return np.clip(np.array(mmd.diffuse_color[:3], dtype=np.float64), 0.0, 1.0)
    return np.clip(np.array(mat.diffuse_color[:3], dtype=np.float64), 0.0, 1.0)


def _to_linear(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


_PIXELS = {}


def _pixels(img):
    """The image as an (h, w, 3) array of linear colours, at most MAX_SIDE on a side (cached for one build)."""
    key = (img.name, tuple(img.size))
    if key in _PIXELS:
        return _PIXELS[key]
    w, h = img.size
    if w == 0 or h == 0:
        return None
    try:
        buf = np.empty(w * h * img.channels, dtype=np.float32)
        img.pixels.foreach_get(buf)
    except (RuntimeError, ValueError):
        return None
    px = buf.reshape(h, w, img.channels)[..., :3]
    step = max(1, max(w, h) // MAX_SIDE)
    px = np.ascontiguousarray(px[::step, ::step]).astype(np.float64)
    if img.colorspace_settings.name in ("sRGB", "Filmic sRGB", "AgX Base sRGB") and not img.is_float:
        px = _to_linear(px)
    _PIXELS[key] = px
    return px


def forget():
    _PIXELS.clear()


def face_colors(ob):
    """(faces, 3) linear RGB of the faces of mesh `ob`."""
    me = ob.data
    count = len(me.polygons)
    out = np.full((count, 3), 0.8)
    if not count:
        return out
    mats = np.zeros(count, dtype=np.int32)
    me.polygons.foreach_get("material_index", mats)
    starts = np.zeros(count, dtype=np.int32)
    me.polygons.foreach_get("loop_start", starts)
    totals = np.zeros(count, dtype=np.int32)
    me.polygons.foreach_get("loop_total", totals)
    uv_layer = me.uv_layers.active
    uv_mid = None
    if uv_layer is not None and len(me.loops):
        uv = np.zeros(len(me.loops) * 2, dtype=np.float32)
        uv_layer.data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2).astype(np.float64)
        uv_mid = np.add.reduceat(uv, starts, axis=0) / np.maximum(totals, 1)[:, None]
    slots = ob.material_slots
    for k in np.unique(mats):
        mat = slots[k].material if k < len(slots) else None
        pick = mats == k
        tint = _tint(mat)
        img = _texture(mat)
        px = _pixels(img) if img is not None and uv_mid is not None else None
        if px is None:
            out[pick] = tint
            continue
        h, w = px.shape[:2]
        u = np.mod(uv_mid[pick, 0], 1.0)
        v = np.mod(uv_mid[pick, 1], 1.0)
        out[pick] = px[np.clip((v * h).astype(int), 0, h - 1), np.clip((u * w).astype(int), 0, w - 1)] * tint
    return out


def write(ob, colors):
    me = ob.data
    attr = me.attributes.get(ATTR_RGB)
    if attr is not None and (attr.domain != "FACE" or attr.data_type != "FLOAT_COLOR"):
        me.attributes.remove(attr)
        attr = None
    if attr is None:
        attr = me.attributes.new(ATTR_RGB, "FLOAT_COLOR", "FACE")
    rgba = np.ones((len(colors), 4), dtype=np.float32)
    rgba[:, :3] = colors
    attr.data.foreach_set("color", rgba.ravel())


def ensure(ob):
    """Our face colours on mesh `ob` (worked out again when its faces or materials changed)."""
    me = ob.data
    key = repr((len(me.polygons), tuple(s.material.name if s.material else "" for s in ob.material_slots)))
    if me.attributes.get(ATTR_RGB) is not None and me.get(P_KEY) == key:
        return
    write(ob, face_colors(ob))
    me[P_KEY] = key


def remove(ob):
    me = ob.data
    attr = me.attributes.get(ATTR_RGB)
    if attr is not None:
        me.attributes.remove(attr)
    if P_KEY in me:
        del me[P_KEY]
