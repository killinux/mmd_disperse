"""The empty clothes falling (1.45, 人去衣落: Higgsfield's Vanish, "the subject's body instantly disappears, leaving
their empty clothing to suddenly collapse and fall flat onto the ground"): the husk left at the moment drops to the floor
and piles up there (node_groups._husk, Husk Collapse), without her skin, hair and face (Husk Skinless): the faces whose
material's name says so are marked here (ATTR_SKIN, a face attribute on the old outfit's meshes).
"""

import re

import numpy as np

from .node_groups import ATTR_SKIN

# a material is her skin, hair, face or eyes when a whole word of its name says so (Tifa's skin is "Body") or, in
# Japanese and Chinese names, a part of it does - unless a word says it is clothing ("Latex Bodysuit.Body")
SKIN_WORDS = ("skin", "body", "face", "hair", "eye", "eyes", "eyelash", "eyelashes", "lash", "lashes", "brow", "brows",
              "mouth", "teeth", "tooth", "tongue", "gen", "lips")
SKIN_PARTS = ("肌", "顔", "髪", "髮", "头发", "目", "瞳", "眉", "睫", "まつげ", "唇", "歯", "牙", "舌", "皮肤", "脸")
CLOTH_WORDS = ("suit", "bodysuit", "latex", "cloth", "clothes", "dress", "shirt", "skirt", "glove", "gloves", "shoe",
               "shoes", "legging", "leggings", "sock", "socks", "jacket", "coat", "pants", "armor", "armour")
CLOTH_PARTS = ("服", "衣", "裙", "袜", "靴", "鞋", "手袋", "手套")
P_KEY = "mmd_disperse_skin_key"


def is_skin(name):
    n = name.lower()
    words = set(w for w in re.split(r"[^a-z0-9]+", n) if w)
    if words & set(CLOTH_WORDS) or any(part in n for part in CLOTH_PARTS):
        return False
    return bool(words & set(SKIN_WORDS)) or any(part in n for part in SKIN_PARTS)


# (1.51) of those, what is not her bare skin: her hair, eyes, brows, lashes, the inside of her mouth
NOT_BARE = ("hair", "eye", "brow", "lash", "mouth", "teeth", "tooth", "tongue", "髪", "髮", "头发", "目", "瞳", "眉", "睫",
            "まつげ", "歯", "牙", "舌")


def is_bare_skin(name):
    """(1.51) True when a material of that name is her bare skin (her body, her face, her lips): what another colour
    of skin goes on (tint.sync_skin)."""
    n = name.lower()
    return is_skin(name) and not any(part in n for part in NOT_BARE)


def mark(ob):
    """Mark mesh `ob`'s faces whose material is her skin, hair or face (once for its materials)."""
    if ob.type != "MESH":
        return
    names = [slot.material.name if slot.material is not None else "" for slot in ob.material_slots]
    key = repr(names) + str(len(ob.data.polygons))
    me = ob.data
    if ob.get(P_KEY) == key and me.attributes.get(ATTR_SKIN) is not None:
        return
    skin = np.array([1.0 if is_skin(n) else 0.0 for n in names] or [0.0], dtype=np.float32)
    index = np.zeros(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get("material_index", index)
    values = skin[np.clip(index, 0, len(skin) - 1)] if len(index) else np.zeros(0, dtype=np.float32)
    attr = me.attributes.get(ATTR_SKIN)
    if attr is not None and (attr.data_type != "FLOAT" or attr.domain != "FACE"):
        me.attributes.remove(attr)
        attr = None
    if attr is None:
        attr = me.attributes.new(ATTR_SKIN, "FLOAT", "FACE")
    if len(values):
        attr.data.foreach_set("value", values.astype(np.float32))
    ob[P_KEY] = key


def clear(ob):
    if ob.type != "MESH":
        return
    attr = ob.data.attributes.get(ATTR_SKIN)
    if attr is not None:
        ob.data.attributes.remove(attr)
    if P_KEY in ob:
        del ob[P_KEY]
