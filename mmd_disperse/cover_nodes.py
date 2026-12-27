"""Geometry Nodes groups of the covers (cover.py, 1.13). Kept out of node_groups.py: that module's checksum keys the
cache of the main groups (a new one takes a couple of minutes to build), and these small groups are quick to make
whenever they are missing or out of date.

* Shatter: the glass's shards slide apart along the slash just before the moment and then fly at the camera,
  tumbling (camera space);
* Ripple: a cloth's waves running across it;
* Pieces: points that each set off at their own frame (mmdd_t0) at their own speed (mmdd_v, units a frame), slowed
  by the air (Drag), pulled by Gravity (falling no faster than the air lets them), fluttering and tumbling, an
  instance of an object each (confetti, petals, feathers);
* Balloons: the balloon cloud (cover.balloon_at's formula);
* Fan Feathers: a feather fan on a single point (the hand), its feathers spread by Open;
* Curtain: a curtain's folds, dropping (Drop: 1 its whole height) and piling up on the floor;
* Eras: the copies of the dancer of every era (tint.py), coming one after another and flying into her;
* Origin Flights: sparks, blobs of paint and tokens flying onto the dancer, each landing where a point of her body
  is now (origins.py);
* Chain Show: a mesh shown only from one frame to another (chain.py, the outfits before the old one);
* Print Supports and Print Lasers (1.14, printer.py): the supports under what hangs over, printed with the layers and
  breaking into cubes once the print is done, and the laser heads shooting at the layer being printed;
* Twin Copy (1.51, twin.py): her mirror image beside her, in the outfit she is not wearing.
"""

import math

import bpy

from . import cover
from .node_groups import (ATTR_AXIS, ATTR_DOMAIN, ATTR_GROUND, ATTR_LOCK, ATTR_REST, ATTR_SMOKE, FIELD_GROUP,
                          FIELD_INPUTS, _add_socket, _Builder, _enabled, _field_node, _flames, _islands, _new_group,
                          _self_info, _unrotate, ensure_node_groups, VERSION)

SHATTER_GROUP = "MMDDisperse Cover Shatter"
RIPPLE_GROUP = "MMDDisperse Cover Ripple"
PIECES_GROUP = "MMDDisperse Cover Pieces"
BALLOONS_GROUP = "MMDDisperse Cover Balloons"
FAN_GROUP = "MMDDisperse Cover Fan Feathers"
CURTAIN_GROUP = "MMDDisperse Cover Curtain"
ERAS_GROUP = "MMDDisperse Eras"
ORIGINS_GROUP = "MMDDisperse Origin Flights"
CHAIN_GROUP = "MMDDisperse Chain Show"
PRINT_SUPPORTS_GROUP = "MMDDisperse Print Supports"
PRINT_LASERS_GROUP = "MMDDisperse Print Lasers"
STREAMER = "MMD Disperse Streamer"
BALLOON = "MMD Disperse Balloon"
SPARK = "MMD Disperse Spark"
SPLAT = "MMD Disperse Splat"
TOKEN = "MMD Disperse Token"
PLUME = "MMD Disperse Plume"
ROD = "MMD Disperse Print Rod"
TIP = "MMD Disperse Print Tip"
BEAM = "MMD Disperse Laser Beam"
CUBE = "MMD Disperse Print Cube"
LASER_HEAD = "MMD Disperse Laser Head"
TOTEM_GROUP = "MMDDisperse Totem Mist"
PUPPET_STRINGS_GROUP = "MMDDisperse Puppet Strings"
FLATTEN_GROUP = "MMDDisperse Shadow Flatten"
RODS_GROUP = "MMDDisperse Shadow Rods"
MIRROR_GROUP = "MMDDisperse Mirror Copy"
PHOTO_GROUP = "MMDDisperse Photo Figure"
FOLD_GROUP = "MMDDisperse World Fold"
FOLD_WAY = "mmdd_fold_way"  # on the folding sheet: each point's way out from the middle (its ring's angle)
ECHO_GROUP = "MMDDisperse Echo"
ECHO_NUMBER = "mmdd_echo"  # on the multiple exposure's copies (instances): which copy, k / Count ...
ECHO_FADE = "mmdd_fade"  # ... and how much it shows
PEEL_GROUP = "MMDDisperse Peel"
PEEL_POP = 0.75  # 1.22, the tearing's INFLATE: when (0 .. 1 of the tearing time) the balloon pops (the big moment)
PEEL_LAND = 0.75  # 1.23, the tearing's SHATTER: when the new outfit's chunks have slammed back onto her (the moment)
PEEL_HIDE_GROUP = "MMDDisperse Peel Hide"  # 1.23: on the old outfit's meshes, its torn faces gone (Shatter and Fuse)
ATTR_HEAT = "mmdd_heat"  # 1.23, on the peel twins' geometry: how hot the chunks' cracks glow (the lining's fire) ...
ATTR_CELL_CO = "mmdd_cell_co"  # ... and where each point is in the chunks' cells (the lining draws their cracks)
FUMBLE_GROUP = "MMDDisperse Fumble"
TALISMAN_GROUP = "MMDDisperse Talisman"
ATTR_STICK = "mmdd_stick"  # on the old outfit's meshes (a face attribute): 1 where talisman.py's talismans may stick
FUMBLE_HIDE_GROUP = "MMDDisperse Fumble Hide"
ATTR_LOOSE = "mmdd_loose"  # on the new outfit's meshes (a face attribute): 1 where fumble.py lets it fall off
ATTR_TEAR = "mmdd_tear"  # on the outfits' meshes (a face attribute): 1 where peel.py tears it off (cuts it, 1.23)
PLUMAGE_GROUP = "MMDDisperse Plumage"  # 1.24 (plumage.py): feathers or flowers growing on her
ATTR_GROW = "mmdd_grow"  # on the old outfit's meshes (a face attribute): 1 where plumage.py lets them grow
MORPH_GROUP = "MMDDisperse Morph"  # 1.24 (morph.py): the new outfit from the old one's shape, or its skirt dropping
ATTR_MORPH = "mmdd_morph"  # on the new outfit's meshes (a point vector, at rest): to the old outfit's nearest surface
ATTR_SKIRT = "mmdd_skirt"  # ... (a point float): 1 on the skirt that drops
AFTER_GROUP = "MMDDisperse Afterimage"  # 1.26 (afterimage.py): her snapshots left behind her, fading
ATTR_AFTER_HUE = "mmdd_after_hue"  # on the afterimages (point floats): each one's hue (0 .. 1) ...
ATTR_AFTER_FADE = "mmdd_after_fade"  # ... and how much it shows
PUFF = "MMD Disperse Totem Puff"
TWIN_GROUP = "MMDDisperse Twin Copy"  # 1.51 (twin.py): her mirror image beside her
REVISION = 27  # bumped when one of these groups changes


def _current(name):
    ng = bpy.data.node_groups.get(name)
    return (ng is not None and ng.get("mmd_disperse_version") == VERSION
            and ng.get("mmd_disperse_cover_revision") == REVISION)


def _group(name, inputs):
    ng = _new_group(name, is_modifier=True)
    ng["mmd_disperse_cover_revision"] = REVISION
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in inputs:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    return ng, _Builder(ng)


def _finish(b, geometry, gi, go, x, y):
    shaded = b.node("GeometryNodeSetMaterial", x, y)
    b.feed(shaded.inputs["Geometry"], geometry)
    b.feed(shaded.inputs["Material"], gi.outputs["Material"])
    b.feed(go.inputs["Geometry"], shaded.outputs["Geometry"])


# --------------------------------------------------------------------------- the glass

def build_shatter_group():
    ng, b = _group(SHATTER_GROUP, (
        ("Moment", "NodeSocketFloat", 0.0),
        ("Rate", "NodeSocketFloat", 30.0),
        ("Slide", "NodeSocketFloat", 0.01),
        ("Spread", "NodeSocketFloat", 0.6),
        ("Slash Angle", "NodeSocketFloat", 0.0),
        ("Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -1800, 0)
    go = b.node("NodeGroupOutput", 1600, 0)
    frame = b.node("GeometryNodeInputSceneTime", -1800, -300).outputs["Frame"]
    c = b.named_attribute("mmdd_c", "FLOAT_VECTOR", x=-1800, y=-450)[0]
    r = b.named_attribute("mmdd_r", "FLOAT", x=-1800, y=-600)[0]
    side = b.named_attribute("mmdd_side", "FLOAT", x=-1800, y=-750)[0]
    position = b.node("GeometryNodeInputPosition", -1800, -900).outputs[0]
    t = b.math("SUBTRACT", frame, gi.outputs["Moment"], x=-1600, y=-300)  # frames after the moment
    s = b.math("DIVIDE", t, b.math("MAXIMUM", gi.outputs["Rate"], 1.0, x=-1600, y=-450), x=-1400, y=-300)
    after = b.math("MAXIMUM", s, 0.0, x=-1200, y=-300)
    # just before the moment the two sides of the slash slide apart along it (错开)
    slide = b.map_range(s, -0.25, 0.0, 0.0, 1.0, x=-1200, y=-600, smooth=True)
    along = b.combine(b.math("COSINE", gi.outputs["Slash Angle"], x=-1400, y=-1100),
                      b.math("SINE", gi.outputs["Slash Angle"], x=-1400, y=-1250), 0.0, x=-1200, y=-1100)
    shift = b.vmath("SCALE", along, scale=b.math("MULTIPLY", b.math("MULTIPLY", slide, side, x=-1000, y=-600),
                                                 gi.outputs["Slide"], x=-800, y=-600), x=-600, y=-1000)
    # then each shard flies out from the middle and at the camera (+Z), falling a little, tumbling about its middle
    fly = b.math("MULTIPLY", after, b.math("MULTIPLY_ADD", r, 0.8, 0.8, x=-1000, y=-1400), x=-800, y=-1400)
    cx, cy, cz = b.split_xyz(c, x=-1400, y=-1600)
    out = b.combine(b.math("MULTIPLY", b.math("MULTIPLY", cx, fly, x=-1000, y=-1600), gi.outputs["Spread"], x=-800,
                           y=-1600),
                    b.math("SUBTRACT", b.math("MULTIPLY", b.math("MULTIPLY", cy, fly, x=-1000, y=-1750),
                                              gi.outputs["Spread"], x=-800, y=-1750),
                           b.math("MULTIPLY", b.math("MULTIPLY", after, after, x=-1000, y=-1900),
                                  b.math("MULTIPLY", cz, 0.25, x=-1000, y=-2050), x=-800, y=-1900), x=-600, y=-1750),
                    b.math("MULTIPLY", b.math("MULTIPLY", cz, -0.9, x=-1000, y=-2200), fly, x=-800, y=-2200),
                    x=-400, y=-1700)
    axis = b.vmath("NORMALIZE", b.combine(b.math("SINE", b.math("MULTIPLY", r, 7.3, x=-1200, y=-2400), x=-1000,
                                                 y=-2400),
                                          b.math("COSINE", b.math("MULTIPLY", r, 13.1, x=-1200, y=-2550), x=-1000,
                                                 y=-2550), 0.6, x=-800, y=-2450), x=-600, y=-2450)
    angle = b.math("MULTIPLY", after, b.math("MULTIPLY_ADD", r, 6.0, 4.0, x=-800, y=-2650), x=-600, y=-2650)
    turned = b.rotate(position, c, axis, angle, x=-400, y=-2200)
    moved = b.vmath("ADD", b.vmath("ADD", turned, out, x=-200, y=-1900), shift, x=0, y=-1500)
    geometry = b.set_position(gi.outputs["Geometry"], position=moved, x=200, y=0)
    _finish(b, geometry, gi, go, 400, 0)
    return ng


def ensure_shatter_group():
    if not _current(SHATTER_GROUP):
        build_shatter_group()
    return bpy.data.node_groups[SHATTER_GROUP]


# --------------------------------------------------------------------------- the cloth

def build_ripple_group():
    ng, b = _group(RIPPLE_GROUP, (
        ("Moment", "NodeSocketFloat", 0.0),
        ("Rate", "NodeSocketFloat", 30.0),
        ("Amount", "NodeSocketFloat", 0.06),
        ("Waves", "NodeSocketFloat", 2.5),
        ("Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -1400, 0)
    go = b.node("NodeGroupOutput", 1000, 0)
    frame = b.node("GeometryNodeInputSceneTime", -1400, -300).outputs["Frame"]
    uv = b.named_attribute("mmdd_uv", "FLOAT_VECTOR", x=-1400, y=-450)[0]
    u, v, _w = b.split_xyz(uv, x=-1200, y=-450)
    seconds = b.math("DIVIDE", frame, b.math("MAXIMUM", gi.outputs["Rate"], 1.0, x=-1200, y=-300), x=-1000, y=-300)
    phase = b.math("SUBTRACT", b.math("MULTIPLY", b.math("MULTIPLY_ADD", u, gi.outputs["Waves"],
                                                         b.math("MULTIPLY", v, 0.7, x=-1000, y=-600), x=-800,
                                                         y=-500), 2.0 * math.pi, x=-600, y=-500),
                   b.math("MULTIPLY", seconds, 9.0, x=-800, y=-300), x=-400, y=-400)
    edge = b.math("MULTIPLY_ADD", b.math("ABSOLUTE", b.math("SUBTRACT", u, 0.5, x=-800, y=-800), x=-600, y=-800),
                  1.4, 0.3, x=-400, y=-800)
    curl = b.math("MULTIPLY", b.math("MULTIPLY", b.math("SUBTRACT", v, 0.5, x=-800, y=-1000),
                                     b.math("SUBTRACT", v, 0.5, x=-800, y=-1150), x=-600, y=-1050), 0.8, x=-400,
                  y=-1050)
    z = b.math("MULTIPLY", gi.outputs["Amount"], b.math("ADD", b.math("MULTIPLY", b.math("SINE", phase, x=-200, y=-400),
                                                                       edge, x=0, y=-500), curl, x=200, y=-600),
               x=400, y=-500)
    geometry = b.set_position(gi.outputs["Geometry"], offset=b.combine(0.0, 0.0, z, x=600, y=-500), x=600, y=0)
    _finish(b, geometry, gi, go, 800, 0)
    return ng


def ensure_ripple_group():
    if not _current(RIPPLE_GROUP):
        build_ripple_group()
    return bpy.data.node_groups[RIPPLE_GROUP]


# --------------------------------------------------------------------------- pieces in the air

def build_pieces_group():
    ng, b = _group(PIECES_GROUP, (
        ("Instance", "NodeSocketObject"),
        ("Size", "NodeSocketFloat", 0.1),
        ("Gravity", "NodeSocketVector", (0.0, 0.0, -0.01)),
        ("Drag", "NodeSocketFloat", 0.05),
        ("Flutter", "NodeSocketFloat", 0.05),
        ("Spin", "NodeSocketFloat", 0.2),
        ("Life", "NodeSocketFloat", 60.0),
        ("Floor", "NodeSocketFloat", -1.0e9),
        ("Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -2000, 0)
    go = b.node("NodeGroupOutput", 2400, 0)
    frame = b.node("GeometryNodeInputSceneTime", -2000, -300).outputs["Frame"]
    t0 = b.named_attribute("mmdd_t0", "FLOAT", x=-2000, y=-450)[0]
    vel = b.named_attribute("mmdd_v", "FLOAT_VECTOR", x=-2000, y=-600)[0]
    r = b.named_attribute("mmdd_r", "FLOAT", x=-2000, y=-750)[0]
    axis = b.named_attribute("mmdd_axis", "FLOAT_VECTOR", x=-2000, y=-900)[0]
    life = b.math("MAXIMUM", gi.outputs["Life"], 1.0, x=-1800, y=-1050)
    age = b.math("SUBTRACT", frame, t0, x=-1800, y=-300)
    gone = b.boolean("OR", b.compare("LESS_THAN", age, 0.0, x=-1600, y=-300),
                     b.compare("GREATER_THAN", age, life, x=-1600, y=-450), x=-1400, y=-350)
    alive = b.delete(gi.outputs["Geometry"], gone, "POINT", x=-1400, y=0)
    k = b.math("MAXIMUM", gi.outputs["Drag"], 1e-4, x=-1600, y=-1200)
    slow = b.math("SUBTRACT", 1.0, b.math("EXPONENT", b.math("MULTIPLY", b.math("MULTIPLY", age, k, x=-1400, y=-1200),
                                                             -1.0, x=-1200, y=-1200), x=-1000, y=-1200),
                  x=-800, y=-1200)  # 1 - e^(-k age)
    flown = b.vmath("SCALE", vel, scale=b.math("DIVIDE", slow, k, x=-600, y=-1200), x=-400, y=-1000)
    # gravity with the air's drag: g / k (age - (1 - e^(-k age)) / k), falling no faster than g / k at last
    fall = b.vmath("SCALE", gi.outputs["Gravity"], scale=b.math(
        "DIVIDE", b.math("SUBTRACT", age, b.math("DIVIDE", slow, k, x=-600, y=-1400), x=-400, y=-1400), k, x=-200,
        y=-1400), x=0, y=-1300)
    ramp = b.math("MINIMUM", b.math("DIVIDE", age, 12.0, x=-800, y=-1650), 1.0, x=-600, y=-1650)
    wobble = b.vmath("SCALE", b.combine(b.math("SINE", b.math("MULTIPLY_ADD", age, 0.31, b.math("MULTIPLY", r, 6.28,
                                                                                               x=-800, y=-1800),
                                                             x=-600, y=-1800), x=-400, y=-1800),
                                        b.math("COSINE", b.math("MULTIPLY_ADD", age, 0.27, b.math("MULTIPLY", r, 3.1,
                                                                                                 x=-800, y=-1950),
                                                               x=-600, y=-1950), x=-400, y=-1950), 0.0,
                                        x=-200, y=-1850),
                     scale=b.math("MULTIPLY", gi.outputs["Flutter"], ramp, x=-200, y=-1650), x=0, y=-1700)
    moved = b.set_position(alive, offset=b.vmath("ADD", b.vmath("ADD", flown, fall, x=200, y=-1100), wobble, x=400,
                                                 y=-1300), x=400, y=0)
    # what falls onto the floor (the slot machine's coins) lies there flat; nothing is below it by default
    px, py, pz = b.split_xyz(b.node("GeometryNodeInputPosition", 400, -150).outputs[0], x=500, y=-150)
    landed = b.compare("LESS_THAN", pz, gi.outputs["Floor"], x=600, y=-250)
    moved = b.store(moved, "mmdd_landed", landed, data_type="BOOLEAN", x=500, y=0)  # (before it is put on it)
    moved = b.set_position(moved, position=b.combine(px, py, b.math("MAXIMUM", pz, gi.outputs["Floor"], x=600,
                                                                     y=-150), x=700, y=-150), x=600, y=100)
    share = b.math("DIVIDE", age, life, x=200, y=-300, clamp=True)
    moved = b.store(moved, "mmdd_age", share, x=700, y=0)
    info = b.node("GeometryNodeObjectInfo", 400, -500)
    b.feed(info.inputs["Object"], gi.outputs["Instance"])
    spin = b.vmath("SCALE", b.vmath("NORMALIZE", axis, x=400, y=-900),
                   scale=b.math("MULTIPLY", b.math("MULTIPLY", age, gi.outputs["Spin"], x=200, y=-1000),
                                b.math("ADD", r, 0.5, x=200, y=-1150), x=400, y=-1050), x=600, y=-900)
    flat = b.combine(0.0, 0.0, b.math("MULTIPLY", r, 6.2832, x=400, y=-750), x=600, y=-750)
    spin = b.switch("VECTOR", b.named_attribute("mmdd_landed", "BOOLEAN", x=600, y=-600)[0], spin, flat, x=800,
                    y=-850)
    grow = b.math("MULTIPLY", b.math("MINIMUM", b.math("DIVIDE", age, 3.0, x=400, y=-1300), 1.0, x=600, y=-1300),
                  b.map_range(share, 0.8, 1.0, 1.0, 0.0, x=600, y=-1450), x=800, y=-1350)
    pieces = b.node("GeometryNodeInstanceOnPoints", 800, 0)
    b.feed(pieces.inputs["Points"], moved)
    b.feed(pieces.inputs["Instance"], info.outputs["Geometry"])
    b.feed(pieces.inputs["Rotation"], spin)
    b.feed(pieces.inputs["Scale"], b.math("MULTIPLY", gi.outputs["Size"], grow, x=1000, y=-1300))
    real = b.node("GeometryNodeRealizeInstances", 1000, 0)
    b.feed(real.inputs["Geometry"], pieces.outputs["Instances"])
    _finish(b, real.outputs["Geometry"], gi, go, 1200, 0)
    return ng


def ensure_pieces_group():
    if not _current(PIECES_GROUP):
        build_pieces_group()
    return bpy.data.node_groups[PIECES_GROUP]


def _asset(name, make, scene):
    """An object of ours to instance (in the particles' hidden collection), made on first use."""
    from . import particles

    ob = bpy.data.objects.get(name)
    if ob is not None and ob.type == "MESH":
        return ob
    ob = bpy.data.objects.new(name, make())
    particles.asset_collection(scene).objects.link(ob)
    return ob


def _streamer_mesh():
    """A strip of foil confetti: 1 long along X, a quarter of that wide, curled a little; mmdd_part 0."""
    verts, faces = [], []
    steps = 6
    for i in range(steps + 1):
        u = i / float(steps)
        x = u - 0.5
        z = 0.12 * math.sin(math.pi * u)
        verts += [(x, -0.125, z), (x, 0.125, z)]
    for i in range(steps):
        a = 2 * i
        faces.append((a, a + 2, a + 3, a + 1))
    me = bpy.data.meshes.new(STREAMER)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def ensure_streamer_object(scene):
    return _asset(STREAMER, _streamer_mesh, scene)


def ensure_balloon_object(scene):
    return _asset(BALLOON, cover._balloon_shape, scene)


def _spark_mesh():
    """A streak of a spark: 1 long along Z (its head at +Z), a tenth of that thick, a double cone."""
    verts = [(0.0, 0.0, 0.5), (0.0, 0.0, -0.5)]
    sides = 6
    for k in range(sides):
        a = 2.0 * math.pi * k / sides
        verts.append((0.05 * math.cos(a), 0.05 * math.sin(a), 0.3))
    faces = []
    for k in range(sides):
        a, b = 2 + k, 2 + (k + 1) % sides
        faces += [(0, a, b), (1, b, a)]
    me = bpy.data.meshes.new(SPARK)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def _splat_mesh():
    """A splat of paint lying in the XY plane, about 1 across: a blob with lobes and a few drops round it (UV x 0 in
    the middle, 1 at the rim)."""
    verts, faces, rim = [(0.0, 0.0, 0.0)], [], []
    steps = 28
    for k in range(steps):
        a = 2.0 * math.pi * k / steps
        r = 0.42 + 0.08 * math.sin(5.0 * a + 0.7) + 0.05 * math.sin(9.0 * a + 2.1)
        verts.append((r * math.cos(a), r * math.sin(a), 0.0))
        rim.append(len(verts) - 1)
    for k in range(steps):
        faces.append((0, rim[k], rim[(k + 1) % steps]))
    for a, r, size in ((0.5, 0.62, 0.06), (1.9, 0.58, 0.045), (3.3, 0.66, 0.05), (4.6, 0.6, 0.04), (5.6, 0.7, 0.035)):
        middle = len(verts)
        verts.append((r * math.cos(a), r * math.sin(a), 0.0))
        ring = []
        for j in range(8):
            b = 2.0 * math.pi * j / 8
            verts.append((r * math.cos(a) + size * math.cos(b), r * math.sin(a) + size * math.sin(b), 0.0))
            ring.append(len(verts) - 1)
        faces += [(middle, ring[j], ring[(j + 1) % 8]) for j in range(8)]
    me = bpy.data.meshes.new(SPLAT)
    me.from_pydata(verts, [], faces)
    layer = me.uv_layers.new(name="UVMap")
    for loop in me.loops:
        x, y, _z = verts[loop.vertex_index]
        layer.data[loop.index].uv = (min(math.hypot(x, y) / 0.5, 1.0), 0.0)
    me.update()
    return me


def _token_mesh():
    """A puffy five-pointed star lying in the XY plane, 1 across, a fifth of that thick (its faces at +-Z)."""
    rim = []
    for k in range(10):
        a = 0.5 * math.pi + math.pi * k / 5.0
        r = 0.5 if k % 2 == 0 else 0.21
        rim.append((r * math.cos(a), r * math.sin(a)))
    verts = [(0.0, 0.0, 0.1), (0.0, 0.0, -0.1)] + [(x, y, 0.0) for x, y in rim]
    faces = []
    for k in range(10):
        a, b = 2 + k, 2 + (k + 1) % 10
        faces += [(0, a, b), (1, b, a)]
    me = bpy.data.meshes.new(TOKEN)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def _plume_mesh(length=1.3, rows=16):
    """An ostrich plume for the feather fans, `length` long along Y (the quill at -Y, like particles' feather): a bare
    quill, then a vane widening to a broad rounded end. UV x is 1 along the shaft and 0.3 at the rim (as on the
    feather), UV y 0 .. 1 from the quill to the tip."""
    verts, uvs, faces = [], [], []
    across = (-1.0, -0.5, 0.0, 0.5, 1.0)
    for i in range(rows + 1):
        t = i / float(rows)
        if t < 0.16:
            half = 0.006
        elif t < 0.82:
            half = 0.006 + 0.19 * math.sin(0.5 * math.pi * (t - 0.16) / 0.66) ** 0.7
        else:  # the rounded end
            half = 0.196 * math.sqrt(max(1.0 - ((t - 0.82) / 0.18) ** 2, 0.0)) + 0.004
        bend = 0.03 * math.sin(math.pi * t)
        for a in across:
            verts.append(((bend + a * half) * length, (t - 0.5) * length, 0.015 * abs(a) * length))
            uvs.append((1.0 - 0.7 * abs(a), t))
    width = len(across)
    for i in range(rows):
        for j in range(width - 1):
            a = i * width + j
            faces.append((a, a + 1, a + width + 1, a + width))
    me = bpy.data.meshes.new(PLUME)
    me.from_pydata(verts, [], faces)
    layer = me.uv_layers.new(name="UVMap")
    for loop in me.loops:
        layer.data[loop.index].uv = uvs[loop.vertex_index]
    me.update()
    return me


def ensure_plume_object(scene):
    return _asset(PLUME, _plume_mesh, scene)


def ensure_token_object(scene):
    return _asset(TOKEN, _token_mesh, scene)


def ensure_spark_object(scene):
    return _asset(SPARK, _spark_mesh, scene)


def ensure_splat_object(scene):
    return _asset(SPLAT, _splat_mesh, scene)


# --------------------------------------------------------------------------- the balloons

def build_balloons_group():
    ng, b = _group(BALLOONS_GROUP, (
        ("Start", "NodeSocketFloat", 0.0),
        ("Rate", "NodeSocketFloat", 30.0),
        ("Height", "NodeSocketFloat", 1.0),
        ("Size", "NodeSocketFloat", 0.08),
        ("Life", "NodeSocketFloat", 80.0),
        ("Side", "NodeSocketVector", (1.0, 0.0, 0.0)),
        ("Balloon", "NodeSocketObject"),
        ("Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -2000, 0)
    go = b.node("NodeGroupOutput", 2000, 0)
    frame = b.node("GeometryNodeInputSceneTime", -2000, -300).outputs["Frame"]
    off = b.named_attribute("mmdd_off", "FLOAT_VECTOR", x=-2000, y=-450)[0]
    speed = b.named_attribute("mmdd_k", "FLOAT", x=-2000, y=-600)[0]
    phase = b.named_attribute("mmdd_phase", "FLOAT", x=-2000, y=-750)[0]
    r = b.named_attribute("mmdd_r", "FLOAT", x=-2000, y=-900)[0]
    age = b.math("SUBTRACT", frame, gi.outputs["Start"], x=-1800, y=-300)
    gone = b.boolean("OR", b.compare("LESS_THAN", age, 0.0, x=-1600, y=-300),
                     b.compare("GREATER_THAN", age, gi.outputs["Life"], x=-1600, y=-450), x=-1400, y=-350)
    alive = b.delete(gi.outputs["Geometry"], gone, "POINT", x=-1400, y=0)
    t = b.math("DIVIDE", b.math("MAXIMUM", age, 0.0, x=-1600, y=-600),
               b.math("MAXIMUM", gi.outputs["Rate"], 1.0, x=-1600, y=-750), x=-1400, y=-650)  # seconds
    # (cover.balloon_at's formula)
    early = b.math("MINIMUM", b.math("DIVIDE", t, 0.25, x=-1200, y=-800), 1.0, x=-1000, y=-800)
    spread = b.math("MULTIPLY_ADD", b.math("MULTIPLY", early, b.math("SUBTRACT", 2.0, early, x=-800, y=-900), x=-600,
                                           y=-850), 0.65, 0.35, x=-400, y=-850)
    lift = b.math("MULTIPLY", b.math("ADD", b.math("MULTIPLY", t, cover.BALLOON_UP[0], x=-1000, y=-1050),
                                     b.math("MULTIPLY", b.math("MULTIPLY", t, t, x=-1200, y=-1200),
                                            0.5 * cover.BALLOON_UP[1], x=-1000, y=-1200), x=-800, y=-1100),
                  speed, x=-600, y=-1100)
    sway = b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY", b.math("MULTIPLY_ADD", t, 0.7, phase, x=-1000,
                                                                       y=-1400), 2.0 * math.pi, x=-800, y=-1400),
                                     x=-600, y=-1400), 0.03, x=-400, y=-1400)
    h = gi.outputs["Height"]
    moved = b.vmath("ADD", b.vmath("ADD", b.vmath("SCALE", off, scale=b.math("MULTIPLY", h, spread, x=-200, y=-850),
                                                  x=0, y=-800),
                                   b.combine(0.0, 0.0, b.math("MULTIPLY", h, lift, x=-200, y=-1100), x=0, y=-1050),
                                   x=200, y=-900),
                    b.vmath("SCALE", gi.outputs["Side"], scale=b.math("MULTIPLY", h, sway, x=0, y=-1400), x=200,
                            y=-1300), x=400, y=-1000)
    alive = b.set_position(alive, offset=moved, x=600, y=0)
    alive = b.store(alive, "mmdd_r", r, x=800, y=0)
    info = b.node("GeometryNodeObjectInfo", 600, -500)
    b.feed(info.inputs["Object"], gi.outputs["Balloon"])
    wobble = b.combine(b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY_ADD", t, 2.1, b.math("MULTIPLY", r, 6.28,
                                                                                              x=400, y=-1700),
                                                                x=600, y=-1700), x=800, y=-1700), 0.12, x=1000,
                              y=-1700),
                       b.math("MULTIPLY", b.math("COSINE", b.math("MULTIPLY_ADD", t, 1.7, phase, x=600, y=-1850),
                                                 x=800, y=-1850), 0.12, x=1000, y=-1850),
                       b.math("MULTIPLY", r, 6.28, x=1000, y=-2000), x=1200, y=-1800)
    grow = b.math("MINIMUM", b.math("DIVIDE", t, 0.12, x=800, y=-1200), 1.0, x=1000, y=-1200)
    pieces = b.node("GeometryNodeInstanceOnPoints", 1000, 0)
    b.feed(pieces.inputs["Points"], alive)
    b.feed(pieces.inputs["Instance"], info.outputs["Geometry"])
    b.feed(pieces.inputs["Rotation"], wobble)
    b.feed(pieces.inputs["Scale"], b.math("MULTIPLY", gi.outputs["Size"], grow, x=1200, y=-1200))
    real = b.node("GeometryNodeRealizeInstances", 1400, 0)
    b.feed(real.inputs["Geometry"], pieces.outputs["Instances"])
    _finish(b, real.outputs["Geometry"], gi, go, 1600, 0)
    return ng


def ensure_balloons_group():
    if not _current(BALLOONS_GROUP):
        build_balloons_group()
    return bpy.data.node_groups[BALLOONS_GROUP]


# --------------------------------------------------------------------------- the feather fans

def build_fan_group():
    ng, b = _group(FAN_GROUP, (
        ("Feather", "NodeSocketObject"),
        ("Radius", "NodeSocketFloat", 1.0),
        ("Count", "NodeSocketInt", 22),
        ("Spread", "NodeSocketFloat", 1.6),
        ("Lean", "NodeSocketFloat", 0.0),
        ("Open", "NodeSocketFloat", 1.0),
        ("Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -1600, 0)
    go = b.node("NodeGroupOutput", 1800, 0)
    line = b.node("GeometryNodeMeshLine", -1400, 0)
    b.feed(line.inputs["Count"], gi.outputs["Count"])
    index = b.node("GeometryNodeInputIndex", -1400, -300).outputs[0]
    share = b.math("DIVIDE", index, b.math("MAXIMUM", b.math("SUBTRACT", gi.outputs["Count"], 1.0, x=-1200, y=-450),
                                           1.0, x=-1000, y=-450), x=-800, y=-300)  # 0 .. 1 across the fan
    theta = b.math("ADD", b.math("ADD", 0.5 * math.pi, gi.outputs["Lean"], x=-800, y=-600),
                   b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Open"], gi.outputs["Spread"], x=-800, y=-750),
                          b.math("MULTIPLY_ADD", share, 2.0, -1.0, x=-800, y=-900), x=-600, y=-800), x=-400, y=-700)
    radius = gi.outputs["Radius"]
    half = b.math("MULTIPLY", radius, 0.5, x=-400, y=-1000)
    # each feather's middle half a radius out from the hand along its own way, a hair nearer the camera than the last
    place = b.combine(b.math("MULTIPLY", b.math("COSINE", theta, x=-200, y=-700), half, x=0, y=-700),
                      b.math("MULTIPLY", b.math("SINE", theta, x=-200, y=-850), half, x=0, y=-850),
                      b.math("MULTIPLY", share, b.math("MULTIPLY", radius, 0.01, x=-200, y=-1050), x=0, y=-1000),
                      x=200, y=-800)
    points = b.set_position(line.outputs["Mesh"], position=place, x=200, y=0)
    info = b.node("GeometryNodeObjectInfo", 200, -400)
    b.feed(info.inputs["Object"], gi.outputs["Feather"])
    turn = b.combine(0.0, 0.0, b.math("SUBTRACT", theta, 0.5 * math.pi, x=200, y=-1200), x=400, y=-1200)
    pieces = b.node("GeometryNodeInstanceOnPoints", 600, 0)
    b.feed(pieces.inputs["Points"], points)
    b.feed(pieces.inputs["Instance"], info.outputs["Geometry"])
    b.feed(pieces.inputs["Rotation"], turn)
    b.feed(pieces.inputs["Scale"], b.math("DIVIDE", radius, 1.3, x=400, y=-1400))  # (the feather is 1.3 long)
    real = b.node("GeometryNodeRealizeInstances", 900, 0)
    b.feed(real.inputs["Geometry"], pieces.outputs["Instances"])
    _finish(b, real.outputs["Geometry"], gi, go, 1200, 0)
    return ng


def ensure_fan_feathers_group():
    if not _current(FAN_GROUP):
        build_fan_group()
    return bpy.data.node_groups[FAN_GROUP]


# --------------------------------------------------------------------------- the curtain

def build_curtain_group():
    ng, b = _group(CURTAIN_GROUP, (
        ("Drop", "NodeSocketFloat", 0.0),
        ("Folds", "NodeSocketFloat", 9.0),
        ("Depth", "NodeSocketFloat", 0.03),
        ("Floor", "NodeSocketFloat", -0.5),
        ("Aspect", "NodeSocketFloat", 1.0),
        ("Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -1600, 0)
    go = b.node("NodeGroupOutput", 1600, 0)
    position = b.node("GeometryNodeInputPosition", -1600, -300).outputs[0]
    uv = b.named_attribute("mmdd_uv", "FLOAT_VECTOR", x=-1600, y=-450)[0]
    u, _v, _w = b.split_xyz(uv, x=-1400, y=-450)
    px, py, _pz = b.split_xyz(position, x=-1400, y=-300)
    folds = b.math("MULTIPLY", gi.outputs["Depth"], b.math("SINE", b.math("MULTIPLY", u, b.math(
        "MULTIPLY", gi.outputs["Folds"], 2.0 * math.pi, x=-1200, y=-700), x=-1000, y=-650), x=-800, y=-650),
        x=-600, y=-650)
    low = b.math("SUBTRACT", py, gi.outputs["Drop"], x=-1200, y=-300)
    floor = gi.outputs["Floor"]
    under = b.math("MAXIMUM", b.math("SUBTRACT", floor, low, x=-1000, y=-400), 0.0, x=-800, y=-400)  # how far past
    # the floor, in its own heights: laid down in front of where it stood, in heaps
    y = b.math("ADD", b.math("MAXIMUM", low, floor, x=-600, y=-300),
               b.math("MULTIPLY", b.math("MINIMUM", under, 0.05, x=-600, y=-500), 0.4, x=-400, y=-500), x=-200, y=-350)
    heap = b.math("MULTIPLY", b.math("ABSOLUTE", b.math("SINE", b.math("MULTIPLY", under, 23.0, x=-600, y=-900),
                                                        x=-400, y=-900), x=-200, y=-900),
                  b.math("MULTIPLY", gi.outputs["Depth"], 1.5, x=-400, y=-1050), x=0, y=-950)
    z = b.math("ADD", b.math("ADD", folds, b.math("MULTIPLY", b.math("MULTIPLY", under, gi.outputs["Aspect"], x=-400,
                                                                     y=-1200), 0.35, x=-200, y=-1200), x=0, y=-700),
               b.math("MULTIPLY", heap, b.math("MINIMUM", b.math("MULTIPLY", under, 40.0, x=-200, y=-1350), 1.0,
                                               x=0, y=-1350), x=200, y=-1100), x=400, y=-800)
    geometry = b.set_position(gi.outputs["Geometry"], position=b.combine(px, y, z, x=600, y=-400), x=800, y=0)
    _finish(b, geometry, gi, go, 1000, 0)
    return ng


def ensure_curtain_group():
    if not _current(CURTAIN_GROUP):
        build_curtain_group()
    return bpy.data.node_groups[CURTAIN_GROUP]


# --------------------------------------------------------------------------- the dancers of every era (tint.py)

def build_eras_group():
    """Copies of the Dancer (its geometry as it is now, posed, in our object's space) on our points (each an offset
    from her, mmdd_era its age 1 .., mmdd_t0 the frame it comes): each fades in from its frame over Fade frames,
    from Converge Start to Converge End they all fly into her, and then they are gone. The copies carry mmdd_era and
    mmdd_era_fade (how much of them shows), which the tint turns into the colours of their age."""
    ng, b = _group(ERAS_GROUP, (
        ("Dancer", "NodeSocketObject"),
        ("Converge Start", "NodeSocketFloat", 0.0),
        ("Converge End", "NodeSocketFloat", 10.0),
        ("Fade", "NodeSocketFloat", 8.0),
    ))
    gi = b.node("NodeGroupInput", -1600, 0)
    go = b.node("NodeGroupOutput", 1400, 0)
    frame = b.node("GeometryNodeInputSceneTime", -1600, -300).outputs["Frame"]
    t0 = b.named_attribute("mmdd_t0", "FLOAT", x=-1600, y=-450)[0]
    position = b.node("GeometryNodeInputPosition", -1600, -600).outputs[0]
    age = b.math("SUBTRACT", frame, t0, x=-1400, y=-300)
    gone = b.boolean("OR", b.compare("LESS_THAN", age, 0.0, x=-1200, y=-300),
                     b.compare("GREATER_EQUAL", frame, gi.outputs["Converge End"], x=-1200, y=-450), x=-1000, y=-350)
    alive = b.delete(gi.outputs["Geometry"], gone, "POINT", x=-1000, y=0)
    together = b.map_range(frame, gi.outputs["Converge Start"], gi.outputs["Converge End"], 0.0, 1.0, x=-1200,
                           y=-700, smooth=True)
    moved = b.set_position(alive, position=b.vmath("SCALE", position, scale=b.math("SUBTRACT", 1.0, together,
                                                                                   x=-1000, y=-700),
                                                   x=-800, y=-650), x=-600, y=0)
    shown = b.math("MULTIPLY", b.math("DIVIDE", age, b.math("MAXIMUM", gi.outputs["Fade"], 1.0, x=-1000, y=-950),
                                      x=-800, y=-900, clamp=True),
                   b.math("MULTIPLY_ADD", together, -0.6, 1.0, x=-800, y=-1050), x=-600, y=-950)
    moved = b.store(moved, "mmdd_era_fade", shown, x=-400, y=0)
    info = b.node("GeometryNodeObjectInfo", -400, -500, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Dancer"])
    copies = b.node("GeometryNodeInstanceOnPoints", 0, 0)
    b.feed(copies.inputs["Points"], moved)
    b.feed(copies.inputs["Instance"], info.outputs["Geometry"])
    real = b.node("GeometryNodeRealizeInstances", 400, 0)
    b.feed(real.inputs["Geometry"], copies.outputs["Instances"])
    b.feed(go.inputs["Geometry"], real.outputs["Geometry"])
    return ng


def ensure_eras_group():
    if not _current(ERAS_GROUP):
        build_eras_group()
    return bpy.data.node_groups[ERAS_GROUP]


# --------------------------------------------------------------------------- the flights onto her (origins.py)

def build_origins_group():
    """Things flying onto the dancer: our points each set off at mmdd_t0 from mmdd_from and land at mmdd_t1 on her
    body, on the vertex of Dancer nearest to mmdd_rest (its rest position, in Dancer's own space) where it is now (it
    moves with the dance). Each is shown Appear frames before it sets off (growing in), flies in an arc Arc high head
    first, sits on her skin when it lands and pops (Burst times bigger at the peak of Pop frames), and is gone mmdd_stay
    frames after landing (shrinking away over the last Pop frames of them). An instance of Shape each, Size big;
    mmdd_age (0 .. 1 over the pop) for the material, which With Material sets (else the shape keeps its own)."""
    ng, b = _group(ORIGINS_GROUP, (
        ("Dancer", "NodeSocketObject"),
        ("Shape", "NodeSocketObject"),
        ("Size", "NodeSocketFloat", 0.05),
        ("Arc", "NodeSocketFloat", 0.2),
        ("Appear", "NodeSocketFloat", 6.0),
        ("Pop", "NodeSocketFloat", 6.0),
        ("Burst", "NodeSocketFloat", 1.5),
        ("With Material", "NodeSocketBool", True),
        ("Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -2600, 0)
    go = b.node("NodeGroupOutput", 2000, 0)
    frame = b.node("GeometryNodeInputSceneTime", -2600, -300).outputs["Frame"]
    t0 = b.named_attribute("mmdd_t0", "FLOAT", x=-2600, y=-450)[0]
    t1 = b.named_attribute("mmdd_t1", "FLOAT", x=-2600, y=-600)[0]
    start = b.named_attribute("mmdd_from", "FLOAT_VECTOR", x=-2600, y=-750)[0]
    rest = b.named_attribute("mmdd_rest", "FLOAT_VECTOR", x=-2600, y=-900)[0]
    stay = b.named_attribute("mmdd_stay", "FLOAT", x=-2600, y=-1050)[0]
    age = b.math("SUBTRACT", frame, t1, x=-2400, y=-600)  # frames since it landed
    shown = b.math("SUBTRACT", t0, gi.outputs["Appear"], x=-2400, y=-450)
    gone = b.boolean("OR", b.compare("LESS_THAN", frame, shown, x=-2200, y=-450),
                     b.compare("GREATER_THAN", age, stay, x=-2200, y=-600), x=-2000, y=-500)
    alive = b.delete(gi.outputs["Geometry"], gone, "POINT", x=-2000, y=0)
    # the spot on her body: the vertex nearest to the rest position, where it is now
    info = b.node("GeometryNodeObjectInfo", -2400, -1200, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Dancer"])
    on_rest = b.set_position(info.outputs["Geometry"],
                             position=b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-2400, y=-1400)[0],
                             x=-2200, y=-1200)
    nearest = b.node("GeometryNodeSampleNearest", -2000, -1200, domain="POINT")
    b.feed(nearest.inputs["Geometry"], on_rest)
    b.feed(nearest.inputs["Sample Position"], rest)

    def now(value, x, y):
        n = b.node("GeometryNodeSampleIndex", x, y, data_type="FLOAT_VECTOR", domain="POINT")
        b.feed(n.inputs["Geometry"], info.outputs["Geometry"])
        b.feed(_enabled(n.inputs, "Value")[0], value)
        b.feed(n.inputs["Index"], nearest.outputs["Index"])
        return _enabled(n.outputs, "Value")[0]

    spot = now(b.node("GeometryNodeInputPosition", -2000, -1500).outputs[0], -1800, -1300)
    normal = b.vmath("NORMALIZE", now(b.node("GeometryNodeInputNormal", -2000, -1700).outputs[0], -1800, -1600),
                     x=-1600, y=-1600)
    # the flight: from the start to the spot in an arc, a little off her skin at the end
    u = b.math("DIVIDE", b.math("SUBTRACT", frame, t0, x=-1800, y=-300),
               b.math("MAXIMUM", b.math("SUBTRACT", t1, t0, x=-1800, y=-450), 1.0, x=-1600, y=-450),
               x=-1600, y=-300, clamp=True)
    bump = b.math("MULTIPLY", b.math("MULTIPLY", u, b.math("SUBTRACT", 1.0, u, x=-1400, y=-400), x=-1200, y=-350),
                  4.0, x=-1000, y=-350)
    way = b.vmath("SUBTRACT", spot, start, x=-1400, y=-800)
    line = b.vmath("ADD", start, b.vmath("SCALE", way, scale=u, x=-1200, y=-800), x=-1000, y=-800)
    lift = b.combine(0.0, 0.0, b.math("MULTIPLY", bump, gi.outputs["Arc"], x=-800, y=-500), x=-600, y=-500)
    off = b.vmath("SCALE", normal, scale=b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Size"], 0.3, x=-1000,
                                                                   y=-1100), u, x=-800, y=-1100), x=-600, y=-1100)
    position = b.vmath("ADD", b.vmath("ADD", line, lift, x=-400, y=-700), off, x=-200, y=-800)
    moved = b.set_position(alive, position=position, x=0, y=0)
    # head first while it flies (along the line, rising then falling with the arc), on her skin once it has landed
    rise = b.math("MULTIPLY", b.math("MULTIPLY_ADD", u, -8.0, 4.0, x=-800, y=-1300), gi.outputs["Arc"], x=-600,
                  y=-1300)
    heading = b.vmath("ADD", way, b.combine(0.0, 0.0, rise, x=-400, y=-1300), x=-200, y=-1300)
    landed = b.compare("GREATER_EQUAL", age, 0.0, x=-400, y=-1500)
    aim = b.switch("VECTOR", landed, heading, normal, x=0, y=-1400)
    align = b.node("FunctionNodeAlignEulerToVector", 200, -1400, axis="Z")
    b.feed(align.inputs["Vector"], aim)
    pop_frames = b.math("MAXIMUM", gi.outputs["Pop"], 1.0, x=-400, y=-1800)
    pop = b.math("DIVIDE", age, pop_frames, x=-200, y=-1700, clamp=True)
    grow = b.math("DIVIDE", b.math("SUBTRACT", frame, shown, x=-400, y=-2000),
                  b.math("MAXIMUM", gi.outputs["Appear"], 1.0, x=-400, y=-2150), x=-200, y=-2000, clamp=True)
    peak = b.math("MULTIPLY", b.math("MULTIPLY", pop, b.math("SUBTRACT", 1.0, pop, x=0, y=-1850), x=200, y=-1800),
                  4.0, x=400, y=-1800)
    burst = b.math("MULTIPLY_ADD", peak, gi.outputs["Burst"], 1.0, x=600, y=-1800)
    late = b.math("SUBTRACT", age, b.math("SUBTRACT", stay, pop_frames, x=0, y=-2300), x=200, y=-2250)
    fade = b.math("SUBTRACT", 1.0, b.math("DIVIDE", late, pop_frames, x=400, y=-2250, clamp=True), x=600, y=-2250)
    scale = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Size"], grow, x=800, y=-2000), burst,
                                      x=1000, y=-1900), fade, x=1200, y=-2000)
    moved = b.store(moved, "mmdd_age", pop, x=400, y=0)
    shape = b.node("GeometryNodeObjectInfo", 400, -500)
    b.feed(shape.inputs["Object"], gi.outputs["Shape"])
    flights = b.node("GeometryNodeInstanceOnPoints", 800, 0)
    b.feed(flights.inputs["Points"], moved)
    b.feed(flights.inputs["Instance"], shape.outputs["Geometry"])
    b.feed(flights.inputs["Rotation"], align.outputs["Rotation"])
    b.feed(flights.inputs["Scale"], scale)
    real = b.node("GeometryNodeRealizeInstances", 1000, 0)
    b.feed(real.inputs["Geometry"], flights.outputs["Instances"])
    shaded = b.node("GeometryNodeSetMaterial", 1200, -200)
    b.feed(shaded.inputs["Geometry"], real.outputs["Geometry"])
    b.feed(shaded.inputs["Material"], gi.outputs["Material"])
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", gi.outputs["With Material"], real.outputs["Geometry"],
                                           shaded.outputs["Geometry"], x=1500, y=0))
    return ng


def ensure_origins_group():
    if not _current(ORIGINS_GROUP):
        build_origins_group()
    return bpy.data.node_groups[ORIGINS_GROUP]


# --------------------------------------------------------------------------- the outfits of the chain (chain.py)

def build_chain_group():
    """The geometry as it is from frame From to before frame To, nothing at other frames."""
    ng = _new_group(CHAIN_GROUP, is_modifier=True)
    ng["mmd_disperse_cover_revision"] = REVISION
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    _add_socket(ng, "From", "INPUT", "NodeSocketFloat", 0.0)
    _add_socket(ng, "To", "INPUT", "NodeSocketFloat", 1.0e6)
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -600, 0)
    go = b.node("NodeGroupOutput", 400, 0)
    frame = b.node("GeometryNodeInputSceneTime", -600, -300).outputs["Frame"]
    hidden = b.boolean("OR", b.compare("LESS_THAN", frame, gi.outputs["From"], x=-400, y=-300),
                       b.compare("GREATER_EQUAL", frame, gi.outputs["To"], x=-400, y=-450), x=-200, y=-350)
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", hidden, gi.outputs["Geometry"], None, x=0, y=0))
    return ng


def ensure_chain_group():
    if not _current(CHAIN_GROUP):
        build_chain_group()
    return bpy.data.node_groups[CHAIN_GROUP]


VARIANT_HIDE_GROUP = "MMDDisperse Variant Hide"


def build_variant_hide_group():
    """The parts of the new outfit marked mmdd_variant (a face attribute, chain.py) gone from frame From on (1.25, the
    variant: the main change and then, at a cut, the jacket off)."""
    ng, b = _group(VARIANT_HIDE_GROUP, (
        ("From", "NodeSocketFloat", 1.0e6),
    ))
    gi = b.node("NodeGroupInput", -600, 0)
    go = b.node("NodeGroupOutput", 400, 0)
    frame = b.node("GeometryNodeInputSceneTime", -600, -400).outputs["Frame"]
    gone = b.boolean("AND", b.named_attribute("mmdd_variant", "BOOLEAN", x=-600, y=-200)[0],
                     b.compare("GREATER_EQUAL", frame, gi.outputs["From"], x=-400, y=-400), x=-200, y=-200)
    b.feed(go.inputs["Geometry"], b.delete(gi.outputs["Geometry"], gone, "FACE", x=0, y=0))
    return ng


def ensure_variant_hide_group():
    if not _current(VARIANT_HIDE_GROUP):
        build_variant_hide_group()
    return bpy.data.node_groups[VARIANT_HIDE_GROUP]


CEL_OUTLINE_GROUP = "MMDDisperse Cel Outline"
ATTR_OUTLINE = "mmdd_outline"  # (materials.CEL_OUTLINE)
ATTR_UNLINED = "mmdd_unlined"  # (a face attribute, dimension.py) faces that make no shell


def build_cel_outline_group():
    """The outlines of the dimension switch's cel look (1.25, dimension.py): a shell of the mesh, without the faces
    marked ATTR_UNLINED, turned inside out (its faces flipped) and marked ATTR_OUTLINE; her materials
    (materials.add_real) draw only its far side, a dark line of her colour round her, where she is toon: the inverted
    hull outlines of anime games. The shell grows out by Width as the Camera sees her (its normals with what points
    at the camera taken out: most at her outline, hardly at all where she faces it) and is pushed back from the
    camera by Back: the shell of an inner layer (her skin under a tight suit) stays behind the outer one rather than
    coming out through it in creases. Without a camera, out along the normals."""
    ng, b = _group(CEL_OUTLINE_GROUP, (
        ("Width", "NodeSocketFloat", 0.01),
        ("Back", "NodeSocketFloat", 0.02),
        ("Camera", "NodeSocketObject"),
    ))
    gi = b.node("NodeGroupInput", -1400, 0)
    go = b.node("NodeGroupOutput", 600, 0)
    normal = b.node("GeometryNodeInputNormal", -1400, -300).outputs[0]
    here = b.node("GeometryNodeInputPosition", -1400, -450).outputs[0]
    info = b.node("GeometryNodeObjectInfo", -1400, -650, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Camera"])
    # (no camera: Object Info gives the origin, and the view is no way at all)
    view = b.vmath("SCALE", b.vmath("NORMALIZE", b.vmath("SUBTRACT", here, info.outputs["Location"], x=-1200,
                                                          y=-500), x=-1000, y=-500), scale=b.compare(
        "GREATER_THAN", b.vmath("LENGTH", info.outputs["Location"], x=-1000, y=-800), 0.0, x=-800, y=-800),
        x=-800, y=-500)
    side = b.vmath("SUBTRACT", normal, b.vmath("SCALE", view, scale=b.vmath("DOT_PRODUCT", normal, view, x=-800,
                                                                           y=-350), x=-600, y=-400), x=-600, y=-300)
    toward = b.switch("VECTOR", b.compare("GREATER_THAN", b.vmath("LENGTH", view, x=-600, y=-600), 0.5, x=-400,
                                          y=-600), normal, side, x=-400, y=-300)
    offset = b.vmath("ADD", b.vmath("SCALE", toward, scale=gi.outputs["Width"], x=-300, y=-300),
                     b.vmath("SCALE", view, scale=gi.outputs["Back"], x=-300, y=-500), x=-200, y=-350)
    parts = b.node("GeometryNodeSeparateComponents", -1000, -150)  # (only the mesh: particles stay as they are)
    b.feed(parts.inputs["Geometry"], gi.outputs["Geometry"])
    lined = b.delete(parts.outputs["Mesh"], b.named_attribute(ATTR_UNLINED, "BOOLEAN", x=-800, y=-1000)[0], "FACE",
                     x=-600, y=-150)
    pushed = b.set_position(lined, offset=offset, x=-400, y=-150)
    flipped = b.node("GeometryNodeFlipFaces", -200, -150)
    b.feed(flipped.inputs["Mesh"], pushed)
    shell = b.store(flipped.outputs["Mesh"], ATTR_OUTLINE, 1.0, x=0, y=-150)
    b.feed(go.inputs["Geometry"], b.join([gi.outputs["Geometry"], shell], x=300, y=0))
    return ng


def ensure_cel_outline_group():
    if not _current(CEL_OUTLINE_GROUP):
        build_cel_outline_group()
    return bpy.data.node_groups[CEL_OUTLINE_GROUP]


# --------------------------------------------------------------------------- 1.14: the print (printer.py)

def _ring(radius, z, sides):
    return [(radius * math.cos(2.0 * math.pi * k / sides), radius * math.sin(2.0 * math.pi * k / sides), z)
            for k in range(sides)]


def _tube(name, rings, sides=6, cap_bottom=True, cap_top=True):
    """A mesh of `rings` ((radius, z) from the bottom up) joined side by side, closed at either end."""
    verts, faces = [], []
    for radius, z in rings:
        verts += _ring(radius, z, sides)
    for i in range(len(rings) - 1):
        for k in range(sides):
            a, b = i * sides + k, i * sides + (k + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    if cap_bottom:
        faces.append(tuple(reversed(range(sides))))
    if cap_top:
        top = (len(rings) - 1) * sides
        faces.append(tuple(range(top, top + sides)))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def _rod_mesh():
    """The column of a support of the print: 1 long up Z from 0, radius 1."""
    return _tube(ROD, ((1.0, 0.0), (1.0, 1.0)))


def _tip_mesh():
    """The tip of a support where it holds the outfit up: 1 long up Z from 0, narrowing from radius 1 to 0.3."""
    return _tube(TIP, ((1.0, 0.0), (0.3, 1.0)))


def _beam_mesh():
    """A laser beam: 1 long up Z from 0, radius 1, open at the ends."""
    return _tube(BEAM, ((1.0, 0.0), (1.0, 1.0)), sides=8, cap_bottom=False, cap_top=False)


def _cube_mesh():
    """A cube 1 across about its middle."""
    verts = [(x * 0.5, y * 0.5, z * 0.5) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me = bpy.data.meshes.new(CUBE)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def _laser_head_mesh():
    """A laser head: a box 1 across and 1.6 long behind its lens (looking up +Z from 0), mmdd_lens 1 on the lens."""
    box = [(x * 0.5, y * 0.5, z) for x in (-1, 1) for y in (-1, 1) for z in (-1.6, 0.0)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    lens = _ring(0.32, 0.0, 12) + _ring(0.3, 0.12, 12)
    verts = box + lens
    for k in range(12):
        a, b = 8 + k, 8 + (k + 1) % 12
        faces.append((a, b, b + 12, a + 12))
    faces.append(tuple(range(20, 32)))
    me = bpy.data.meshes.new(LASER_HEAD)
    me.from_pydata(verts, [], faces)
    attr = me.attributes.new("mmdd_lens", "FLOAT", "POINT")
    attr.data.foreach_set("value", [0.0] * 8 + [1.0] * 24)
    me.update()
    return me


def ensure_rod_object(scene):
    return _asset(ROD, _rod_mesh, scene)


def ensure_tip_object(scene):
    return _asset(TIP, _tip_mesh, scene)


def ensure_beam_object(scene):
    return _asset(BEAM, _beam_mesh, scene)


def ensure_cube_object(scene):
    return _asset(CUBE, _cube_mesh, scene)


def ensure_laser_head_object(scene):
    return _asset(LASER_HEAD, _laser_head_mesh, scene)


def _layer_radius(b, gi, x, y):
    info = b.node("GeometryNodeObjectInfo", x, y, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    return b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=x + 200, y=y)


def _instances(b, points, shape, rotation, scale, x, y):
    n = b.node("GeometryNodeInstanceOnPoints", x, y)
    b.feed(n.inputs["Points"], points)
    b.feed(n.inputs["Instance"], shape)
    b.feed(n.inputs["Rotation"], rotation)
    b.feed(n.inputs["Scale"], scale)
    return n.outputs["Instances"]


def _realize(b, geometry, x, y):
    n = b.node("GeometryNodeRealizeInstances", x, y)
    b.feed(n.inputs["Geometry"], geometry)
    return n.outputs["Geometry"]


def _aim(b, vector, x, y):
    n = b.node("FunctionNodeAlignEulerToVector", x, y, axis="Z")
    b.feed(n.inputs["Vector"], vector)
    return n.outputs["Rotation"]


def _shape(b, gi, name, x, y):
    n = b.node("GeometryNodeObjectInfo", x, y)
    b.feed(n.inputs["Object"], gi.outputs[name])
    return n.outputs["Geometry"]


def build_print_supports_group():
    """The supports of the print (printer.py): each of our points is a support from mmdd_bottom (three vertices of
    Twin, mmdd_bottom_w their weights) up to mmdd_top (the same), where those points of the dancing body are now. It
    is printed from its foot as the front (the Mask's size) goes from mmdd_a0 to mmdd_a1, glowing hot (mmdd_heat 1)
    and cooling over the next four layers; at Snap + mmdd_r * Spread it snaps off and breaks into cubes that fall
    (Gravity: units a frame squared) and shrink away over Crumble frames. Rod and Cube are the shapes, Size the
    support's radius."""
    ng, b = _group(PRINT_SUPPORTS_GROUP, (
        ("Twin", "NodeSocketObject"),
        ("Mask", "NodeSocketObject"),
        ("Layer", "NodeSocketFloat", 0.1),
        ("Size", "NodeSocketFloat", 0.01),
        ("Snap", "NodeSocketFloat", 100.0),
        ("Spread", "NodeSocketFloat", 10.0),
        ("Crumble", "NodeSocketFloat", 20.0),
        ("Gravity", "NodeSocketFloat", 0.01),
        ("Rod", "NodeSocketObject"),
        ("Tip", "NodeSocketObject"),
        ("Cube", "NodeSocketObject"),
        ("Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -3200, 0)
    go = b.node("NodeGroupOutput", 2800, 0)
    frame = b.node("GeometryNodeInputSceneTime", -3200, -300).outputs["Frame"]
    radius = _layer_radius(b, gi, -3200, 400)
    twin = b.node("GeometryNodeObjectInfo", -3200, -2000, transform_space="RELATIVE")
    b.feed(twin.inputs["Object"], gi.outputs["Twin"])
    position = b.node("GeometryNodeInputPosition", -3200, -2200).outputs[0]

    def at(name, x, y):
        """The point of the twin three of its vertices (mmdd_<name>) make with their weights (mmdd_<name>_w)."""
        ix, iy, iz = b.split_xyz(b.named_attribute("mmdd_" + name, "FLOAT_VECTOR", x=x, y=y)[0], x=x + 200, y=y)
        wx, wy, wz = b.split_xyz(b.named_attribute("mmdd_%s_w" % name, "FLOAT_VECTOR", x=x, y=y - 200)[0],
                                 x=x + 200, y=y - 200)
        total = None
        for k, (index, weight) in enumerate(((ix, wx), (iy, wy), (iz, wz))):
            n = b.node("GeometryNodeSampleIndex", x + 400, y - 200 * k, data_type="FLOAT_VECTOR", domain="POINT")
            b.feed(n.inputs["Geometry"], twin.outputs["Geometry"])
            b.feed(_enabled(n.inputs, "Value")[0], position)
            b.feed(n.inputs["Index"], b.math("ROUND", index, x=x + 300, y=y - 200 * k - 100))
            part = b.vmath("SCALE", _enabled(n.outputs, "Value")[0], scale=weight, x=x + 600, y=y - 200 * k)
            total = part if total is None else b.vmath("ADD", total, part, x=x + 800, y=y - 200 * k)
        return total

    top = at("top", -3000, -1000)
    bottom = at("bottom", -3000, -1700)
    # (1.25) a support standing on the build plate: no vertices for its foot (-1), its weights are where it stands
    foot_x, _foot_y, _foot_z = b.split_xyz(b.named_attribute("mmdd_bottom", "FLOAT_VECTOR", x=-3000, y=-2500)[0],
                                           x=-2800, y=-2500)
    bottom = b.switch("VECTOR", b.compare("LESS_THAN", foot_x, -0.5, x=-2600, y=-2500), bottom,
                      b.named_attribute("mmdd_bottom_w", "FLOAT_VECTOR", x=-2800, y=-2650)[0], x=-2400, y=-1700)
    a0 = b.named_attribute("mmdd_a0", "FLOAT", x=-3000, y=-400)[0]
    a1 = b.named_attribute("mmdd_a1", "FLOAT", x=-3000, y=-550)[0]
    r = b.named_attribute("mmdd_r", "FLOAT", x=-3000, y=-700)[0]
    grown = b.math("DIVIDE", b.math("SUBTRACT", radius, a0, x=-2600, y=300),
                   b.math("MAXIMUM", b.math("SUBTRACT", a1, a0, x=-2600, y=150), 1e-4, x=-2400, y=150),
                   x=-2200, y=300, clamp=True)
    t = b.math("SUBTRACT", frame, b.math("MULTIPLY_ADD", r, gi.outputs["Spread"], gi.outputs["Snap"], x=-2600,
                                         y=-300), x=-2400, y=-300)  # frames since it snapped off
    broken = b.compare("GREATER_EQUAL", t, 0.0, x=-2200, y=-300)
    gone = b.boolean("OR", b.compare("LESS_THAN", radius, a0, x=-2200, y=0),
                     b.compare("GREATER_THAN", t, gi.outputs["Crumble"], x=-2200, y=-150), x=-2000, y=0)
    heat = b.math("SUBTRACT", 1.0, b.math("DIVIDE", b.math("SUBTRACT", radius, a1, x=-2400, y=600),
                                          b.math("MULTIPLY", gi.outputs["Layer"], 4.0, x=-2400, y=750),
                                          x=-2200, y=600, clamp=True), x=-2000, y=600)
    way = b.vmath("SUBTRACT", top, bottom, x=-1800, y=-1300)
    length = b.vmath("LENGTH", way, x=-1600, y=-1300)
    aim = _aim(b, way, -1600, -1100)
    alive = b.delete(gi.outputs["Geometry"], gone, "POINT", x=-1800, y=0)
    alive = b.set_position(alive, position=bottom, x=-1600, y=0)
    alive = b.store(alive, "mmdd_heat", heat, x=-1400, y=0)
    alive = b.store(alive, "mmdd_t", t, x=-1200, y=0)
    alive = b.store(alive, "mmdd_way", way, data_type="FLOAT_VECTOR", x=-1000, y=0)
    # standing: the column as far up as it is printed, and its tip (the last stretch, a quarter of it at most) once
    # the print gets there
    standing = b.delete(alive, broken, "POINT", x=-800, y=300)
    size = gi.outputs["Size"]
    tip = b.math("MINIMUM", b.math("MULTIPLY", length, 0.25, x=-1200, y=900), b.math("MULTIPLY", size, 6.0, x=-1200,
                                                                                    y=1050), x=-1000, y=900)
    printed = b.math("MULTIPLY", grown, length, x=-1200, y=450)
    below_tip = b.math("SUBTRACT", length, tip, x=-1000, y=1050)
    rods = _instances(b, standing, _shape(b, gi, "Rod", -1000, 600), aim,
                      b.combine(size, size, b.math("MINIMUM", printed, below_tip, x=-1000, y=450), x=-800, y=450),
                      -600, 300)
    tip_part = b.math("DIVIDE", b.math("SUBTRACT", printed, below_tip, x=-800, y=1200),
                      b.math("MAXIMUM", tip, 1e-6, x=-800, y=1350), x=-600, y=1200, clamp=True)
    tips = b.delete(standing, b.compare("LESS_EQUAL", tip_part, 0.0, x=-600, y=1350), "POINT", x=-400, y=900)
    tips = b.set_position(tips, offset=b.vmath("SCALE", b.vmath("NORMALIZE", way, x=-600, y=1500),
                                               scale=below_tip, x=-400, y=1500), x=-200, y=900)
    tips = _instances(b, tips, _shape(b, gi, "Tip", -200, 1200), aim,
                      b.combine(size, size, b.math("MULTIPLY", tip, tip_part, x=-200, y=1100), x=0, y=1100), 200,
                      900)
    rods = b.join([rods, tips], x=400, y=600)
    # broken: cubes along it, falling, drifting and shrinking
    bits = b.delete(alive, b.boolean("NOT", broken, x=-1000, y=-500), "POINT", x=-800, y=-300)
    line = b.node("GeometryNodeMeshLine", -1000, -700, mode="OFFSET")
    line.inputs["Count"].default_value = 6
    b.feed(line.inputs["Start Location"], (0.0, 0.0, 1.0 / 12.0))
    b.feed(line.inputs["Offset"], (0.0, 0.0, 1.0 / 6.0))
    bits = _realize(b, _instances(b, bits, line.outputs["Mesh"], aim,
                                  b.combine(1.0, 1.0, length, x=-800, y=-650), -600, -300), -400, -300)
    t_bit = b.named_attribute("mmdd_t", "FLOAT", x=-400, y=-600)[0]
    jitter, spin = b.white_noise(b.combine(b.node("GeometryNodeInputIndex", -600, -900).outputs[0], 0.37, 0.71,
                                           x=-400, y=-900), x=-200, y=-900)
    jx, jy, jz = b.split_xyz(spin, x=0, y=-900)
    drop = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", t_bit, t_bit, x=0, y=-600),
                                     gi.outputs["Gravity"], x=200, y=-600),
                  b.math("MULTIPLY_ADD", jitter, 0.6, 0.35, x=200, y=-750), x=400, y=-600)
    drift = b.math("MULTIPLY", t_bit, b.math("MULTIPLY", size, 0.6, x=200, y=-1100), x=400, y=-1100)
    offset = b.combine(b.math("MULTIPLY", b.math("SUBTRACT", jx, 0.5, x=200, y=-1250), drift, x=400, y=-1250),
                       b.math("MULTIPLY", b.math("SUBTRACT", jy, 0.5, x=200, y=-1400), drift, x=400, y=-1400),
                       b.math("MULTIPLY", drop, -1.0, x=600, y=-600), x=800, y=-1000)
    bits = b.set_position(bits, offset=offset, x=1000, y=-300)
    left = b.math("SUBTRACT", 1.0, b.math("DIVIDE", t_bit, b.math("MAXIMUM", gi.outputs["Crumble"], 1.0, x=800,
                                                                   y=-1500), x=1000, y=-1500, clamp=True),
                  x=1200, y=-1500)
    bits = b.store(bits, "mmdd_heat", b.math("MULTIPLY", left, 0.8, x=1200, y=-1650), x=1200, y=-300)
    turn = b.vmath("SCALE", spin, scale=b.math("MULTIPLY", t_bit, 0.25, x=1000, y=-1800), x=1200, y=-1800)
    cube_size = b.math("MULTIPLY", b.math("MULTIPLY", size, 2.4, x=1200, y=-2000), left, x=1400, y=-2000)
    bits = _instances(b, bits, _shape(b, gi, "Cube", 1200, -2200), turn, cube_size, 1400, -300)
    joined = _realize(b, b.join([rods, bits], x=1800, y=0), 2000, 0)
    _finish(b, joined, gi, go, 2400, 0)
    return ng


def ensure_print_supports_group():
    if not _current(PRINT_SUPPORTS_GROUP):
        build_print_supports_group()
    return bpy.data.node_groups[PRINT_SUPPORTS_GROUP]


def build_print_lasers_group():
    """The laser heads of the print (printer.py), one on each of our points, shooting while the front (the Mask's
    size) is between Lead and Lead + Span + Layer: each frame each head aims at a point of the layer being printed at
    random (a vertex of Twin with that layer's disperse_arrival, not locked), its beam stopping where it first meets
    the dancer, a glowing spot there. Beam and Spot are sizes, Head the shape of a head (looking up its +Z), Head Size
    its size; mmdd_part says what is what for the material: 0 a head, 1 a beam, 2 a spot."""
    ng, b = _group(PRINT_LASERS_GROUP, (
        ("Twin", "NodeSocketObject"),
        ("Mask", "NodeSocketObject"),
        ("Lead", "NodeSocketFloat", 0.0),
        ("Layer", "NodeSocketFloat", 0.1),
        ("Span", "NodeSocketFloat", 1.0),
        ("Beam", "NodeSocketFloat", 0.005),
        ("Spot", "NodeSocketFloat", 0.03),
        ("Beam Shape", "NodeSocketObject"),
        ("Head", "NodeSocketObject"),
        ("Head Size", "NodeSocketFloat", 0.1),
        ("Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -3000, 0)
    go = b.node("NodeGroupOutput", 2600, 0)
    frame = b.node("GeometryNodeInputSceneTime", -3000, -300).outputs["Frame"]
    radius = _layer_radius(b, gi, -3000, 400)
    s = b.math("SUBTRACT", radius, gi.outputs["Lead"], x=-2600, y=400)
    layer = b.math("MAXIMUM", gi.outputs["Layer"], 1e-5, x=-2600, y=250)
    now = b.math("ADD", b.math("MULTIPLY", b.math("FLOOR", b.math("ADD", b.math("DIVIDE", s, layer, x=-2400, y=400),
                                                                  1e-4, x=-2200, y=400), x=-2000, y=400),
                               layer, x=-1800, y=400), gi.outputs["Lead"], x=-1600, y=400)
    printing = b.boolean("AND", b.compare("GREATER_EQUAL", s, 0.0, x=-2400, y=700),
                         b.compare("LESS_EQUAL", s, b.math("ADD", gi.outputs["Span"], layer, x=-2600, y=850),
                                   x=-2400, y=850), x=-2200, y=750)
    twin = b.node("GeometryNodeObjectInfo", -3000, -1200, transform_space="RELATIVE")
    b.feed(twin.inputs["Object"], gi.outputs["Twin"])
    arrival = b.named_attribute("disperse_arrival", "FLOAT", x=-3000, y=-1500)[0]
    lock = b.named_attribute("disperse_lock", "BOOLEAN", x=-3000, y=-1650)[0]
    in_layer = b.boolean("AND", b.compare("LESS_THAN", b.math("ABSOLUTE", b.math("SUBTRACT", arrival, now, x=-2800,
                                                                                  y=-1500), x=-2600, y=-1500),
                                          b.math("MULTIPLY", layer, 0.5, x=-2600, y=-1350), x=-2400, y=-1450),
                         b.boolean("NOT", lock, x=-2600, y=-1650), x=-2200, y=-1500)
    slab = b.separate(twin.outputs["Geometry"], in_layer, "POINT", x=-2000, y=-1300)[0]
    size = b.node("GeometryNodeAttributeDomainSize", -1800, -1500, component="MESH")
    b.feed(size.inputs["Geometry"], slab)
    count = size.outputs["Point Count"]
    pick = b.node("FunctionNodeRandomValue", -1800, -1000, data_type="FLOAT")
    b.feed(pick.inputs["Seed"], frame)
    index = b.math("MINIMUM", b.math("FLOOR", b.math("MULTIPLY", _enabled(pick.outputs, "Value")[0], count, x=-1600,
                                                     y=-1000), x=-1400, y=-1000),
                   b.math("SUBTRACT", count, 1.0, x=-1600, y=-1150), x=-1200, y=-1000)
    sample = b.node("GeometryNodeSampleIndex", -1000, -1200, data_type="FLOAT_VECTOR", domain="POINT")
    b.feed(sample.inputs["Geometry"], slab)
    b.feed(_enabled(sample.inputs, "Value")[0], b.node("GeometryNodeInputPosition", -1200, -1300).outputs[0])
    b.feed(sample.inputs["Index"], index)
    target = _enabled(sample.outputs, "Value")[0]
    head = b.node("GeometryNodeInputPosition", -1000, -600).outputs[0]
    way = b.vmath("SUBTRACT", target, head, x=-800, y=-800)
    ray = b.node("GeometryNodeRaycast", -600, -1000)
    b.feed(ray.inputs["Target Geometry"], twin.outputs["Geometry"])
    b.feed(ray.inputs["Source Position"], head)
    b.feed(ray.inputs["Ray Direction"], way)
    b.feed(ray.inputs["Ray Length"], b.math("ADD", b.vmath("LENGTH", way, x=-800, y=-1100), 0.01, x=-600, y=-1300))
    end = b.switch("VECTOR", ray.outputs["Is Hit"], target, ray.outputs["Hit Position"], x=-400, y=-900)
    beam_way = b.vmath("SUBTRACT", end, head, x=-200, y=-800)
    shooting = b.boolean("AND", printing, b.compare("GREATER_THAN", count, 0.5, x=-1600, y=-1700), x=-200, y=-1600)
    heads = b.delete(gi.outputs["Geometry"], b.boolean("NOT", shooting, x=0, y=-1600), "POINT", x=200, y=0)
    heads = b.store(heads, "mmdd_end", end, data_type="FLOAT_VECTOR", x=400, y=0)
    heads = b.store(heads, "mmdd_way", beam_way, data_type="FLOAT_VECTOR", x=600, y=0)
    stored_way = b.named_attribute("mmdd_way", "FLOAT_VECTOR", x=600, y=-300)[0]
    stored_end = b.named_attribute("mmdd_end", "FLOAT_VECTOR", x=600, y=-450)[0]
    stored_aim = _aim(b, stored_way, 800, -300)
    beam = gi.outputs["Beam"]
    beams = _instances(b, heads, _shape(b, gi, "Beam Shape", 800, 400), stored_aim,
                       b.combine(beam, beam, b.vmath("LENGTH", stored_way, x=800, y=200), x=1000, y=200), 1200, 300)
    beams = b.store(beams, "mmdd_part", 1.0, domain="INSTANCE", x=1400, y=300)
    flicker = b.white_noise(b.combine(frame, b.node("GeometryNodeInputIndex", 800, -900).outputs[0], 0.5, x=1000,
                                      y=-900), x=1200, y=-900)[0]
    sphere = b.node("GeometryNodeMeshIcoSphere", 1000, -1200)
    sphere.inputs["Radius"].default_value = 1.0
    sphere.inputs["Subdivisions"].default_value = 2
    spots = _instances(b, b.set_position(heads, position=stored_end, x=1000, y=-600), sphere.outputs["Mesh"], None,
                       b.math("MULTIPLY", gi.outputs["Spot"], b.math("MULTIPLY_ADD", flicker, 0.6, 0.7, x=1200,
                                                                     y=-1050), x=1400, y=-1050), 1400, -600)
    spots = b.store(spots, "mmdd_part", 2.0, domain="INSTANCE", x=1600, y=-600)
    housings = _instances(b, heads, _shape(b, gi, "Head", 800, 800), stored_aim, gi.outputs["Head Size"], 1200, 800)
    housings = b.store(housings, "mmdd_part", 0.0, domain="INSTANCE", x=1400, y=800)
    joined = _realize(b, b.join([housings, beams, spots], x=1800, y=0), 2000, 0)
    _finish(b, joined, gi, go, 2300, 0)
    return ng


def ensure_print_lasers_group():
    if not _current(PRINT_LASERS_GROUP):
        build_print_lasers_group()
    return bpy.data.node_groups[PRINT_LASERS_GROUP]


# --------------------------------------------------------------------------- 1.15: the totem in the mist (totem.py)

def _puff_mesh():
    """A puff of the totem's mist: a round blob (an icosphere) of radius 1, shaded smooth."""
    import bmesh

    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    me = bpy.data.meshes.new(PUFF)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    return me


def ensure_puff_object(scene):
    return _asset(PUFF, _puff_mesh, scene)


def build_totem_group():
    """The totem's puffs (totem.py's points) by the frame: they turn in their swirl (a vortex in the X/Z plane at
    mmdd_depth, or round the Z axis near the floor: mmdd_ground) from Start, are drawn into their places in the shape
    (mmdd_target) round Gather (each a little earlier or later: mmdd_delay), stir there, and from Release blow away
    along mmdd_way and a noise, growing and fading out over Blow Time. mmdd_fade (how bright each is) for the
    material; a Puff on each, realised."""
    ng, b = _group(TOTEM_GROUP, (
        ("Start", "NodeSocketFloat", 0.0),
        ("Gather", "NodeSocketFloat", 60.0),
        ("Gather Time", "NodeSocketFloat", 12.0),
        ("Release", "NodeSocketFloat", 90.0),
        ("Blow Time", "NodeSocketFloat", 36.0),
        ("Fps", "NodeSocketFloat", 30.0),
        ("Height", "NodeSocketFloat", 1.6),
        ("Puff", "NodeSocketObject"),
        ("Size", "NodeSocketFloat", 0.1),
        ("Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -2600, 0)
    go = b.node("NodeGroupOutput", 2400, 0)
    frame = b.node("GeometryNodeInputSceneTime", -2600, -300).outputs["Frame"]
    height = gi.outputs["Height"]
    r, lift, phase = b.split_xyz(b.named_attribute("mmdd_orbit", "FLOAT_VECTOR", x=-2600, y=-450)[0], x=-2400,
                                 y=-450)
    speed = b.named_attribute("mmdd_speed", "FLOAT", x=-2600, y=-650)[0]
    depth = b.named_attribute("mmdd_depth", "FLOAT", x=-2600, y=-800)[0]
    ground = b.named_attribute("mmdd_ground", "FLOAT", x=-2600, y=-950)[0]
    delay = b.named_attribute("mmdd_delay", "FLOAT", x=-2600, y=-1100)[0]
    seed = b.named_attribute("mmdd_seed", "FLOAT", x=-2600, y=-1250)[0]
    way = b.named_attribute("mmdd_way", "FLOAT_VECTOR", x=-2600, y=-1400)[0]
    target = b.named_attribute("mmdd_target", "FLOAT_VECTOR", x=-2600, y=-1550)[0]
    gather, span = gi.outputs["Gather"], gi.outputs["Gather Time"]
    # the swirl (mmdd_speed: radians a second), turning on through the gathering, so it spirals in
    seconds = b.math("DIVIDE", b.math("SUBTRACT", frame, gather, x=-2200, y=-600),
                     b.math("MAXIMUM", gi.outputs["Fps"], 1.0, x=-2200, y=-750), x=-2000, y=-600)
    angle = b.math("ADD", phase, b.math("MULTIPLY", speed, seconds, x=-1800, y=-600), x=-1600, y=-500)
    wobble = b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY_ADD", frame, 0.077, b.math("MULTIPLY", phase, 3.0,
                                                                                            x=-2000, y=-800),
                                                      x=-1800, y=-800), x=-1600, y=-800),
                    b.math("MULTIPLY", height, 0.04, x=-1600, y=-950), x=-1400, y=-850)
    c, sn = b.math("COSINE", angle, x=-1400, y=-450), b.math("SINE", angle, x=-1400, y=-600)
    rc, rs = b.math("MULTIPLY", r, c, x=-1200, y=-450), b.math("MULTIPLY", r, sn, x=-1200, y=-600)
    vortex = b.combine(rc, depth, b.math("ADD", b.math("ADD", lift, rs, x=-1000, y=-650), wobble, x=-800, y=-650),
                       x=-600, y=-500)
    ring = b.combine(rc, rs, b.math("MULTIPLY_ADD", wobble, 0.3, lift, x=-1000, y=-800), x=-600, y=-750)
    orbit = b.switch("VECTOR", b.compare("GREATER_THAN", ground, 0.5, x=-800, y=-950), vortex, ring, x=-400, y=-600)
    # drawn into the shape round Gather, each in its turn, stirring there
    s0 = b.math("ADD", b.math("SUBTRACT", gather, b.math("MULTIPLY", span, 0.5, x=-1400, y=-1100), x=-1200, y=-1100),
                b.math("MULTIPLY", b.math("SUBTRACT", delay, 0.5, x=-1400, y=-1250), b.math("MULTIPLY", span, 0.6,
                                                                                            x=-1400, y=-1400),
                       x=-1200, y=-1300), x=-1000, y=-1200)
    g = b.map_range(frame, s0, b.math("ADD", s0, span, x=-800, y=-1300), x=-600, y=-1200, smooth=True)
    stir = b.node("ShaderNodeTexNoise", -1200, -1600, noise_dimensions="4D")
    b.feed(stir.inputs["Vector"], b.vmath("SCALE", target, scale=b.math("DIVIDE", 1.5, height, x=-1400, y=-1700),
                                          x=-1400, y=-1600))
    b.feed(stir.inputs["W"], b.math("MULTIPLY", frame, 0.02, x=-1400, y=-1800))
    stir.inputs["Scale"].default_value = 1.0
    held = b.vmath("ADD", target, b.vmath("SCALE", b.vmath("SUBTRACT", stir.outputs["Color"], (0.5, 0.5, 0.5),
                                                           x=-1000, y=-1600),
                                          scale=b.math("MULTIPLY", height, 0.04, x=-1000, y=-1750), x=-800, y=-1600),
                   x=-600, y=-1550)
    here = b.vmath("ADD", orbit, b.vmath("SCALE", b.vmath("SUBTRACT", held, orbit, x=-400, y=-1300), scale=g,
                                         x=-200, y=-1300), x=0, y=-900)
    # blown away from Release on (one side of the shape first: mmdd_delay)
    blow = gi.outputs["Blow Time"]
    b0 = b.math("ADD", gi.outputs["Release"], b.math("MULTIPLY", delay, b.math("MULTIPLY", blow, 0.35, x=-400,
                                                                                y=-2000), x=-200, y=-2000),
                x=0, y=-2000)
    gone = b.map_range(frame, b0, b.math("ADD", b0, blow, x=200, y=-2100), x=400, y=-2000, smooth=True)
    wind = b.node("ShaderNodeTexNoise", 0, -2300)
    b.feed(wind.inputs["Vector"], b.vmath("SCALE", here, scale=b.math("DIVIDE", 0.8, height, x=-200, y=-2400),
                                          x=-200, y=-2300))
    wind.inputs["Scale"].default_value = 1.0
    gust = b.vmath("ADD", b.vmath("ADD", b.vmath("SCALE", way, scale=0.6, x=200, y=-2500),
                                  b.vmath("SUBTRACT", wind.outputs["Color"], (0.5, 0.5, 0.5), x=200, y=-2300), x=400,
                                  y=-2400), (0.7, 0.0, 0.3), x=600, y=-2400)
    away = b.vmath("SCALE", gust, scale=b.math("MULTIPLY", b.math("POWER", gone, 1.4, x=600, y=-2100),
                                               b.math("MULTIPLY", height, 1.3, x=600, y=-2250), x=800, y=-2150),
                   x=1000, y=-2300)
    moved = b.set_position(gi.outputs["Geometry"], position=b.vmath("ADD", here, away, x=1200, y=-1000), x=200, y=0)
    # how bright: coming up from Start, brighter in the shape, fading out as it blows away
    rise = b.map_range(frame, gi.outputs["Start"], b.math("ADD", gi.outputs["Start"], 15.0, x=200, y=-400), x=400,
                       y=-400, smooth=True)
    fade = b.math("MULTIPLY", b.math("MULTIPLY", rise, b.math("SUBTRACT", 1.0, gone, x=400, y=-600), x=600,
                                     y=-500), b.math("MULTIPLY_ADD", g, 0.92, 0.08, x=600, y=-700), x=800, y=-550)
    moved = b.store(moved, "mmdd_fade", fade, x=600, y=0)
    moved = b.delete(moved, b.compare("LESS_THAN", fade, 0.002, x=800, y=-300), "POINT", x=800, y=0)
    size = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Size"], b.math("MULTIPLY_ADD", seed, 0.6, 0.7, x=800,
                                                                             y=-800), x=1000, y=-800),
                  b.math("MULTIPLY", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", g, 0.6, x=800, y=-1000), x=1000,
                                            y=-1000),
                         b.math("MULTIPLY_ADD", gone, 1.5, 1.0, x=1000, y=-1150), x=1200, y=-1050), x=1400, y=-900)
    spin = b.combine(b.math("MULTIPLY", seed, 6.2832, x=1200, y=-1300),
                     b.math("MULTIPLY", b.math("FRACT", b.math("MULTIPLY", seed, 7.13, x=1000, y=-1450), x=1100,
                                               y=-1450), 6.2832, x=1200, y=-1450),
                     b.math("MULTIPLY", b.math("FRACT", b.math("MULTIPLY", seed, 3.71, x=1000, y=-1600), x=1100,
                                               y=-1600), 6.2832, x=1200, y=-1600), x=1400, y=-1400)
    info = b.node("GeometryNodeObjectInfo", 1200, -300)
    b.feed(info.inputs["Object"], gi.outputs["Puff"])
    puffs = b.node("GeometryNodeInstanceOnPoints", 1600, 0)
    b.feed(puffs.inputs["Points"], moved)
    b.feed(puffs.inputs["Instance"], info.outputs["Geometry"])
    b.feed(puffs.inputs["Rotation"], spin)
    b.feed(puffs.inputs["Scale"], size)
    real = b.node("GeometryNodeRealizeInstances", 1800, 0)
    b.feed(real.inputs["Geometry"], puffs.outputs["Instances"])
    _finish(b, real.outputs["Geometry"], gi, go, 2100, 0)
    return ng


def ensure_totem_group():
    if not _current(TOTEM_GROUP):
        build_totem_group()
    return bpy.data.node_groups[TOTEM_GROUP]


def remove_totem_assets():
    """The totem's puff and group (totem.py), once no totem uses them (and no ghost the puff: ghost.py's mist)."""
    ob = bpy.data.objects.get(PUFF)
    if ob is not None and not any(o.get("mmd_disperse_totem") is not None or o.get("mmd_disperse_ghost") is not None
                                  for o in bpy.data.objects):
        me = ob.data
        bpy.data.objects.remove(ob)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)
    ng = bpy.data.node_groups.get(TOTEM_GROUP)
    if ng is not None and ng.users == 0:
        bpy.data.node_groups.remove(ng)


# --------------------------------------------------------------------------- 1.16: the marionette's strings (puppet.py)

PUPPET_STRINGS = 5


def build_puppet_strings_group():
    """The marionette's strings: one from each Attach point of the Bar (in the bar's own space) down to its Hook. From
    Show (a little later for each) it drops down to the hook over Grow, sagging a little as it goes taut; at its Snap
    frame its lower end whips up to the bar over Whip, curling, and it thins away; none after Gone. Tubes of Radius."""
    inputs = [("Bar", "NodeSocketObject")]
    for k in range(PUPPET_STRINGS):
        inputs += [("Hook %d" % k, "NodeSocketObject"), ("Attach %d" % k, "NodeSocketVector", (0.0, 0.0, 0.0)),
                   ("Snap %d" % k, "NodeSocketFloat", 100.0)]
    inputs += [("Show", "NodeSocketFloat", 0.0), ("Grow", "NodeSocketFloat", 10.0), ("Whip", "NodeSocketFloat", 6.0),
               ("Radius", "NodeSocketFloat", 0.002), ("Sag", "NodeSocketFloat", 0.03), ("Gone", "NodeSocketFloat", 1e6),
               ("Material", "NodeSocketMaterial")]
    ng, b = _group(PUPPET_STRINGS_GROUP, inputs)
    gi = b.node("NodeGroupInput", -2400, 0)
    go = b.node("NodeGroupOutput", 1600, 0)
    frame = b.node("GeometryNodeInputSceneTime", -2400, -300).outputs["Frame"]
    bar = b.node("GeometryNodeObjectInfo", -2200, 300)
    bar.transform_space = "RELATIVE"
    b.feed(bar.inputs["Object"], gi.outputs["Bar"])
    alive = b.compare("LESS_THAN", frame, gi.outputs["Gone"], x=-2200, y=-450)
    tubes = []
    for k in range(PUPPET_STRINGS):
        y = -900 * k
        hook = b.node("GeometryNodeObjectInfo", -2200, y - 200)
        hook.transform_space = "RELATIVE"
        b.feed(hook.inputs["Object"], gi.outputs["Hook %d" % k])
        # where it hangs from: the attach point turned and scaled with the bar
        turned = b.node("ShaderNodeVectorRotate", -2000, y)
        turned.rotation_type = "EULER_XYZ"
        b.feed(turned.inputs["Vector"], b.vmath("MULTIPLY", gi.outputs["Attach %d" % k], bar.outputs["Scale"],
                                                x=-2200, y=y + 100))
        b.feed(turned.inputs["Rotation"], bar.outputs["Rotation"])
        top = b.vmath("ADD", turned.outputs[0], bar.outputs["Location"], x=-1800, y=y)
        show = b.math("ADD", gi.outputs["Show"], 2.0 * k, x=-2000, y=y - 400)
        grow = b.map_range(frame, show, b.math("ADD", show, gi.outputs["Grow"], x=-1800, y=y - 450), x=-1600,
                           y=y - 400, smooth=True)
        snap = gi.outputs["Snap %d" % k]
        snapped = b.map_range(frame, snap, b.math("ADD", snap, gi.outputs["Whip"], x=-1800, y=y - 600), x=-1600,
                              y=y - 600, smooth=True)
        down = b.vmath("ADD", top, b.vmath("SCALE", b.vmath("SUBTRACT", hook.outputs["Location"], top, x=-1600,
                                                            y=y - 150), scale=grow, x=-1400, y=y - 150),
                       x=-1200, y=y - 100)
        end = b.vmath("ADD", down, b.vmath("SCALE", b.vmath("SUBTRACT", top, down, x=-1200, y=y - 300),
                                           scale=b.math("POWER", snapped, 0.6, x=-1200, y=y - 600), x=-1000,
                                           y=y - 300), x=-800, y=y - 200)
        line = b.node("GeometryNodeCurvePrimitiveLine", -600, y)
        b.feed(line.inputs["Start"], top)
        b.feed(line.inputs["End"], end)
        dense = b.node("GeometryNodeResampleCurve", -400, y)
        b.feed(dense.inputs["Curve"], line.outputs["Curve"])
        dense.inputs["Count"].default_value = 16
        # a little sag while it drops, a curl while it whips up (across the picture: X of the bar)
        t = b.node("GeometryNodeSplineParameter", -600, y - 300).outputs["Factor"]
        arc = b.math("SINE", b.math("MULTIPLY", t, 3.14159, x=-400, y=y - 300), x=-200, y=y - 300)
        sway = b.math("ADD", b.math("MULTIPLY", gi.outputs["Sag"], b.math("SUBTRACT", 1.0, grow, x=-400, y=y - 500),
                                    x=-200, y=y - 500),
                      b.math("MULTIPLY", b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY_ADD", t, 11.0, b.math(
                          "MULTIPLY", frame, 0.7, x=-600, y=y - 750), x=-400, y=y - 700), x=-200, y=y - 700),
                          b.math("MULTIPLY", snapped, b.math("SUBTRACT", 1.0, snapped, x=-400, y=y - 850), x=-200,
                                 y=y - 850), x=0, y=y - 750), b.math("MULTIPLY", gi.outputs["Sag"], 4.0, x=0,
                                                                      y=y - 900), x=200, y=y - 800),
                      x=400, y=y - 600)
        across = b.node("ShaderNodeVectorRotate", -200, y - 150)
        across.rotation_type = "EULER_XYZ"
        across.inputs["Vector"].default_value = (1.0, 0.0, 0.0)
        b.feed(across.inputs["Rotation"], bar.outputs["Rotation"])
        bent = b.set_position(dense.outputs["Curve"], offset=b.vmath("SCALE", across.outputs[0],
                                                                     scale=b.math("MULTIPLY", arc, sway, x=600,
                                                                                  y=y - 400), x=800, y=y - 300),
                              x=800, y=y)
        # (its own profile, as thick as the string is: Curve to Mesh does not scale by the curve radius in 5.x)
        profile = b.node("GeometryNodeCurvePrimitiveCircle", 1000, y - 400)
        profile.inputs["Resolution"].default_value = 5
        b.feed(profile.inputs["Radius"], b.math("MAXIMUM", b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Radius"], b.math(
            "SUBTRACT", 1.0, snapped, x=800, y=y - 550), x=1000, y=y - 500), alive, x=1000, y=y - 650), 0.0,
            x=1000, y=y - 750))
        tube = b.node("GeometryNodeCurveToMesh", 1200, y)
        b.feed(tube.inputs["Curve"], bent)
        b.feed(tube.inputs["Profile Curve"], profile.outputs["Curve"])
        tubes.append(tube.outputs["Mesh"])
    joined = b.join(tubes, x=1400, y=0)
    _finish(b, joined, gi, go, 1500, 0)
    return ng


def ensure_puppet_strings_group():
    if not _current(PUPPET_STRINGS_GROUP):
        build_puppet_strings_group()
    return bpy.data.node_groups[PUPPET_STRINGS_GROUP]


def remove_puppet_assets():
    """The marionette's strings group (puppet.py), once no marionette uses it."""
    ng = bpy.data.node_groups.get(PUPPET_STRINGS_GROUP)
    if ng is not None and ng.users == 0:
        bpy.data.node_groups.remove(ng)


# --------------------------------------------------------------------------- 1.16: the shadow play (shadowplay.py)

def build_flatten_group():
    """Pressed flat onto a Plane (an empty: through its origin, across its Y axis) as much as Flat says (0 .. 1),
    keeping Keep of the depth (so what is in front stays in front)."""
    ng, b = _group(FLATTEN_GROUP, (
        ("Plane", "NodeSocketObject"),
        ("Flat", "NodeSocketFloat", 0.0),
        ("Keep", "NodeSocketFloat", 0.004),
    ))
    gi = b.node("NodeGroupInput", -1200, 0)
    go = b.node("NodeGroupOutput", 600, 0)
    plane = b.node("GeometryNodeObjectInfo", -1200, -300)
    plane.transform_space = "RELATIVE"
    b.feed(plane.inputs["Object"], gi.outputs["Plane"])
    normal = b.node("ShaderNodeVectorRotate", -1000, -400)
    normal.rotation_type = "EULER_XYZ"
    normal.inputs["Vector"].default_value = (0.0, 1.0, 0.0)
    b.feed(normal.inputs["Rotation"], plane.outputs["Rotation"])
    position = b.node("GeometryNodeInputPosition", -1200, -600).outputs[0]
    depth = b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", position, plane.outputs["Location"], x=-1000, y=-600),
                    normal.outputs[0], x=-800, y=-600)
    squeeze = b.math("MULTIPLY", gi.outputs["Flat"], b.math("SUBTRACT", 1.0, gi.outputs["Keep"], x=-800, y=-800),
                     x=-600, y=-800)
    moved = b.set_position(gi.outputs["Geometry"], offset=b.vmath("SCALE", normal.outputs[0], scale=b.math(
        "MULTIPLY", b.math("MULTIPLY", depth, squeeze, x=-400, y=-700), -1.0, x=-200, y=-700), x=0, y=-500), x=200,
                           y=0)
    b.feed(go.inputs["Geometry"], moved)
    return ng


def ensure_flatten_group():
    if not _current(FLATTEN_GROUP):
        build_flatten_group()
    return bpy.data.node_groups[FLATTEN_GROUP]


def build_rods_group():
    """The shadow play's two rods: from each Hook (her wrists), pressed onto the Plane as much as Flat says, down to
    Floor and Spread out to her sides along the plane; tubes of Radius, only while she is flat."""
    ng, b = _group(RODS_GROUP, (
        ("Plane", "NodeSocketObject"),
        ("Hook L", "NodeSocketObject"),
        ("Hook R", "NodeSocketObject"),
        ("Floor", "NodeSocketFloat", -1.0),
        ("Spread", "NodeSocketFloat", 0.5),
        ("Radius", "NodeSocketFloat", 0.005),
        ("Flat", "NodeSocketFloat", 0.0),
        ("Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -1600, 0)
    go = b.node("NodeGroupOutput", 1200, 0)
    plane = b.node("GeometryNodeObjectInfo", -1600, -300)
    plane.transform_space = "RELATIVE"
    b.feed(plane.inputs["Object"], gi.outputs["Plane"])
    normal = b.node("ShaderNodeVectorRotate", -1400, -400)
    normal.rotation_type = "EULER_XYZ"
    normal.inputs["Vector"].default_value = (0.0, 1.0, 0.0)
    b.feed(normal.inputs["Rotation"], plane.outputs["Rotation"])
    across = b.node("ShaderNodeVectorRotate", -1400, -600)
    across.rotation_type = "EULER_XYZ"
    across.inputs["Vector"].default_value = (1.0, 0.0, 0.0)
    b.feed(across.inputs["Rotation"], plane.outputs["Rotation"])
    profile = b.node("GeometryNodeCurvePrimitiveCircle", 400, -600)  # (as thick as a rod while she is flat)
    profile.inputs["Resolution"].default_value = 6
    b.feed(profile.inputs["Radius"], b.math("MULTIPLY", gi.outputs["Radius"], b.compare(
        "GREATER_THAN", gi.outputs["Flat"], 0.98, x=200, y=-700), x=300, y=-650))
    tubes = []
    for k, (name, way) in enumerate((("Hook L", 1.0), ("Hook R", -1.0))):
        y = -900 * k
        hook = b.node("GeometryNodeObjectInfo", -1400, y + 200)
        hook.transform_space = "RELATIVE"
        b.feed(hook.inputs["Object"], gi.outputs[name])
        depth = b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", hook.outputs["Location"], plane.outputs["Location"],
                                                x=-1200, y=y + 200), normal.outputs[0], x=-1000, y=y + 200)
        top = b.vmath("SUBTRACT", hook.outputs["Location"], b.vmath("SCALE", normal.outputs[0], scale=b.math(
            "MULTIPLY", depth, gi.outputs["Flat"], x=-800, y=y + 300), x=-600, y=y + 300), x=-400, y=y + 200)
        tx, ty, _tz = b.split_xyz(top, x=-200, y=y + 100)
        foot = b.vmath("ADD", b.combine(tx, ty, gi.outputs["Floor"], x=0, y=y + 100),
                       b.vmath("SCALE", across.outputs[0], scale=b.math("MULTIPLY", gi.outputs["Spread"], way, x=-200,
                                                                         y=y - 100), x=0, y=y - 100), x=200, y=y)
        line = b.node("GeometryNodeCurvePrimitiveLine", 400, y)
        b.feed(line.inputs["Start"], top)
        b.feed(line.inputs["End"], foot)
        tube = b.node("GeometryNodeCurveToMesh", 800, y)
        b.feed(tube.inputs["Curve"], line.outputs["Curve"])
        b.feed(tube.inputs["Profile Curve"], profile.outputs["Curve"])
        tubes.append(tube.outputs["Mesh"])
    _finish(b, b.join(tubes, x=1000, y=0), gi, go, 1100, 0)
    return ng


def ensure_rods_group():
    if not _current(RODS_GROUP):
        build_rods_group()
    return bpy.data.node_groups[RODS_GROUP]


def remove_shadow_assets():
    """The shadow play's groups (shadowplay.py), once nothing uses them."""
    for name in (FLATTEN_GROUP, RODS_GROUP):
        ng = bpy.data.node_groups.get(name)
        if ng is not None and ng.users == 0:
            bpy.data.node_groups.remove(ng)


# --------------------------------------------------------------------------- 1.16: the mirror first (mirror.py)

def build_mirror_group():
    """A reflection: the Twin (a mesh posed by its armature only) mirrored in the Mirror (an object: a plane through its
    origin, its front at -Y), kept only where the Camera sees it through the glass (Width across X, Height up Z, round
    the mirror's origin) and behind it; nothing while Show is off."""
    ng, b = _group(MIRROR_GROUP, (
        ("Twin", "NodeSocketObject"),
        ("Mirror", "NodeSocketObject"),
        ("Camera", "NodeSocketObject"),
        ("Width", "NodeSocketFloat", 0.5),
        ("Height", "NodeSocketFloat", 1.0),
        ("Show", "NodeSocketFloat", 0.0),
    ))
    gi = b.node("NodeGroupInput", -2000, 0)
    go = b.node("NodeGroupOutput", 1400, 0)
    twin = b.node("GeometryNodeObjectInfo", -1800, 200)
    twin.transform_space = "RELATIVE"
    b.feed(twin.inputs["Object"], gi.outputs["Twin"])
    glass = b.node("GeometryNodeObjectInfo", -1800, -200)
    glass.transform_space = "RELATIVE"
    b.feed(glass.inputs["Object"], gi.outputs["Mirror"])
    eye = b.node("GeometryNodeObjectInfo", -1800, -500)
    eye.transform_space = "RELATIVE"
    b.feed(eye.inputs["Object"], gi.outputs["Camera"])
    axes = []
    for k, v in enumerate(((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))):
        turned = b.node("ShaderNodeVectorRotate", -1600, -300 - 150 * k)
        turned.rotation_type = "EULER_XYZ"
        turned.inputs["Vector"].default_value = v
        b.feed(turned.inputs["Rotation"], glass.outputs["Rotation"])
        axes.append(turned.outputs[0])
    front, across, up = axes
    centre = glass.outputs["Location"]
    position = b.node("GeometryNodeInputPosition", -1600, 400).outputs[0]
    depth = b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", position, centre, x=-1400, y=400), front, x=-1200, y=400)
    mirrored = b.set_position(twin.outputs["Geometry"], offset=b.vmath("SCALE", front, scale=b.math(
        "MULTIPLY", depth, -2.0, x=-1000, y=400), x=-800, y=400), x=-600, y=200)
    flipped = b.node("GeometryNodeFlipFaces", -400, 200)
    b.feed(flipped.inputs["Mesh"], mirrored)
    # where the ray from the camera to each point crosses the glass
    p = b.node("GeometryNodeInputPosition", -1200, -800).outputs[0]
    ray = b.vmath("SUBTRACT", p, eye.outputs["Location"], x=-1000, y=-800)
    t = b.math("DIVIDE", b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", centre, eye.outputs["Location"], x=-1000,
                                                         y=-950), front, x=-800, y=-950),
               b.vmath("DOT_PRODUCT", ray, front, x=-800, y=-800), x=-600, y=-850)
    cross = b.vmath("ADD", eye.outputs["Location"], b.vmath("SCALE", ray, scale=t, x=-400, y=-800), x=-200, y=-800)
    off = b.vmath("SUBTRACT", cross, centre, x=0, y=-800)
    qx = b.math("ABSOLUTE", b.vmath("DOT_PRODUCT", off, across, x=200, y=-750), x=400, y=-750)
    qz = b.math("ABSOLUTE", b.vmath("DOT_PRODUCT", off, up, x=200, y=-900), x=400, y=-900)
    ahead = b.compare("GREATER_THAN", b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", p, centre, x=0, y=-1100), front,
                                               x=200, y=-1100), 0.0, x=400, y=-1100)
    inside = b.boolean("AND", b.boolean("AND", b.compare("LESS_THAN", qx, b.math("MULTIPLY", gi.outputs["Width"], 0.5,
                                                                                   x=400, y=-600), x=600, y=-700),
                                        b.compare("LESS_THAN", qz, b.math("MULTIPLY", gi.outputs["Height"], 0.5,
                                                                           x=400, y=-1000), x=600, y=-900),
                                        x=800, y=-800), b.boolean("NOT", ahead, x=600, y=-1100), x=1000, y=-900)
    shown = b.boolean("AND", inside, b.compare("GREATER_THAN", gi.outputs["Show"], 0.5, x=800, y=-1250), x=1100,
                      y=-1000)
    kept = b.delete(flipped.outputs["Mesh"], b.boolean("NOT", shown, x=1200, y=-900), "POINT", x=1200, y=0)
    b.feed(go.inputs["Geometry"], kept)
    return ng


def ensure_mirror_group():
    if not _current(MIRROR_GROUP):
        build_mirror_group()
    return bpy.data.node_groups[MIRROR_GROUP]


def remove_mirror_assets():
    """The mirror's group (mirror.py), once no mirror uses it."""
    ng = bpy.data.node_groups.get(MIRROR_GROUP)
    if ng is not None and ng.users == 0:
        bpy.data.node_groups.remove(ng)


# --------------------------------------------------------------------------- 1.16: the polaroid's figure (photo.py)

def build_photo_group():
    """The figure on the photo: the Twin (her new outfit posed by its armature only) moved from round the Anchor (her
    centre) onto the photo of the card this object hangs on (Photo X / Y its middle, Photo Width / Height, in the
    card's own space), as tall as the photo (Height: hers, in the world), pressed flat onto it, cut to its edge."""
    ng, b = _group(PHOTO_GROUP, (
        ("Twin", "NodeSocketObject"),
        ("Anchor", "NodeSocketObject"),
        ("Height", "NodeSocketFloat", 1.6),
        ("Photo Width", "NodeSocketFloat", 0.78),
        ("Photo Height", "NodeSocketFloat", 0.78),
        ("Photo X", "NodeSocketFloat", 0.0),
        ("Photo Y", "NodeSocketFloat", 0.1),
    ))
    gi = b.node("NodeGroupInput", -1800, 0)
    go = b.node("NodeGroupOutput", 1400, 0)
    twin = b.node("GeometryNodeObjectInfo", -1600, 200)
    twin.transform_space = "RELATIVE"
    b.feed(twin.inputs["Object"], gi.outputs["Twin"])
    anchor = b.node("GeometryNodeObjectInfo", -1600, -200)
    anchor.transform_space = "RELATIVE"
    b.feed(anchor.inputs["Object"], gi.outputs["Anchor"])
    me = b.node("GeometryNodeObjectInfo", -1600, -500)
    b.feed(me.inputs["Object"], b.node("GeometryNodeSelfObject", -1800, -500).outputs[0])
    sx, _sy, _sz = b.split_xyz(me.outputs["Scale"], x=-1400, y=-500)
    # how much smaller: the photo's height over hers, both in the card's own space
    shrink = b.math("DIVIDE", b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Photo Height"], 0.86, x=-1300,
                                                        y=-400), sx, x=-1200, y=-450),
                    b.math("MAXIMUM", gi.outputs["Height"], 1e-6, x=-1200, y=-600), x=-1000, y=-500)
    position = b.node("GeometryNodeInputPosition", -1400, 300).outputs[0]
    qx, qy, qz = b.split_xyz(b.vmath("SUBTRACT", position, anchor.outputs["Location"], x=-1200, y=300), x=-1000,
                             y=300)
    mx = b.math("ADD", gi.outputs["Photo X"], b.math("MULTIPLY", qx, shrink, x=-800, y=400), x=-600, y=400)
    my = b.math("ADD", gi.outputs["Photo Y"], b.math("MULTIPLY", qy, shrink, x=-800, y=250), x=-600, y=250)
    # (pressed onto the photo, just in front of it: what is nearer the camera a hair nearer still)
    mz = b.math("ADD", 0.0016, b.math("MULTIPLY", b.math("MINIMUM", b.math("MAXIMUM", b.math("DIVIDE", b.math(
        "MULTIPLY", qz, shrink, x=-900, y=100), gi.outputs["Photo Height"], x=-800, y=100), -0.5, x=-750, y=100), 0.5,
        x=-700, y=100), 0.0016, x=-650, y=100), x=-600, y=100)
    moved = b.set_position(twin.outputs["Geometry"], position=b.combine(mx, my, mz, x=-400, y=300), x=-200, y=200)
    p2 = b.node("GeometryNodeInputPosition", -200, -200).outputs[0]
    px_, py_, _pz = b.split_xyz(p2, x=0, y=-200)
    out_x = b.compare("GREATER_THAN", b.math("ABSOLUTE", b.math("SUBTRACT", px_, gi.outputs["Photo X"], x=200, y=-150),
                                             x=400, y=-150), b.math("MULTIPLY", gi.outputs["Photo Width"], 0.5, x=400,
                                                                    y=-300), x=600, y=-200)
    out_y = b.compare("GREATER_THAN", b.math("ABSOLUTE", b.math("SUBTRACT", py_, gi.outputs["Photo Y"], x=200, y=-450),
                                             x=400, y=-450), b.math("MULTIPLY", gi.outputs["Photo Height"], 0.5, x=400,
                                                                    y=-600), x=600, y=-500)
    kept = b.delete(moved, b.boolean("OR", out_x, out_y, x=800, y=-300), "POINT", x=1000, y=0)
    b.feed(go.inputs["Geometry"], kept)
    return ng


def ensure_photo_group():
    if not _current(PHOTO_GROUP):
        build_photo_group()
    return bpy.data.node_groups[PHOTO_GROUP]


def remove_unused():
    """Our shapes to instance and our groups, once no cover uses them."""
    for name in (STREAMER, BALLOON, SPARK, SPLAT, TOKEN, PLUME):
        ob = bpy.data.objects.get(name)
        if ob is not None:
            me = ob.data
            bpy.data.objects.remove(ob)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
    for name in (SHATTER_GROUP, RIPPLE_GROUP, PIECES_GROUP, BALLOONS_GROUP, FAN_GROUP, CURTAIN_GROUP, ERAS_GROUP,
                 ORIGINS_GROUP, CHAIN_GROUP, PHOTO_GROUP, FOLD_GROUP, VARIANT_HIDE_GROUP, CEL_OUTLINE_GROUP):
        ng = bpy.data.node_groups.get(name)
        if ng is not None and ng.users == 0:
            bpy.data.node_groups.remove(ng)


def remove_print_assets():
    """The shapes of the print (printer.py) and its groups, once no print uses them."""
    for name in (ROD, TIP, BEAM, CUBE, LASER_HEAD):
        ob = bpy.data.objects.get(name)
        if ob is not None:
            me = ob.data
            bpy.data.objects.remove(ob)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
    for name in (PRINT_SUPPORTS_GROUP, PRINT_LASERS_GROUP):
        ng = bpy.data.node_groups.get(name)
        if ng is not None and ng.users == 0:
            bpy.data.node_groups.remove(ng)


# --------------------------------------------------------------------------- 1.17: the world folding round her

def build_fold_group():
    """The world folding round her (世界折叠, domain.py: a second modifier on the world object, after its own): the
    new world comes by folding in round her instead of opening out of her. Its ground is a sheet, a disc of rings round
    Center pi Shell in radius, that from Fold Start of the mask radius rolls in from the horizon all round: each ring
    comes up off the floor at the foot of the roll and curls up and over towards her, the foot drawing in, until at
    Fold Close it is a closed ball round her, Shell in radius, standing on the floor under her feet; from Fold Close to
    Fold End it opens out from the top like a flower and lies flat, the new world's floor. Until Fold Close the
    world's sky and its props are not there (the scene's own world shows round the rolling ground); after it the sky is
    as large as Sky says (a share of its size: outside the ball) and the props stand on the sheet, bent with it. The
    world's own floor disc and the rim of its window are always gone (the sheet is its floor); the sheet draws in like
    that disc as the world closes (Close Start .. Close End).

    The bend: a point at arc length s from the middle and z over the floor goes onto the circle that leaves the floor
    at the foot of the roll (s0) with curvature k (1 / Shell while rolling in, then down to 0 as it opens): at the
    angle a = k (s - s0) round it, s0 + sin(a) / k out and (1 - cos(a)) / k up, z along its normal (turned by a towards
    the middle); the sheet before the foot is gathered at it."""
    ng, b = _group(FOLD_GROUP, (
        ("Mask", "NodeSocketObject"),
        ("Center", "NodeSocketVector", (0.0, 0.0, 0.0)),
        ("Floor", "NodeSocketFloat", 0.0),
        ("Height", "NodeSocketFloat", 1.0),
        ("Reach", "NodeSocketFloat", 10.0),
        ("Shell", "NodeSocketFloat", 5.0),
        ("Sky", "NodeSocketFloat", 1.0),
        ("Fold Start", "NodeSocketFloat", 0.0),
        ("Fold Close", "NodeSocketFloat", 1.0),
        ("Fold End", "NodeSocketFloat", 2.0),
        ("Close Start", "NodeSocketFloat", 10.0),
        ("Close End", "NodeSocketFloat", 11.0),
        ("Follow", "NodeSocketObject"),
        ("Ground Material", "NodeSocketMaterial"),
        ("Sky Material", "NodeSocketMaterial"),
        ("Rim Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -3400, 0)
    go = b.node("NodeGroupOutput", 4200, 0)
    info = b.node("GeometryNodeObjectInfo", -3200, 1200, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    r = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-3000, y=1200)
    roll = b.map_range(r, gi.outputs["Fold Start"], gi.outputs["Fold Close"], x=-2800, y=1300, smooth=True)
    unroll = b.map_range(r, gi.outputs["Fold Close"], gi.outputs["Fold End"], x=-2800, y=1100, smooth=True)
    closed = b.map_range(r, gi.outputs["Close Start"], b.math("MAXIMUM", gi.outputs["Close End"], b.math(
        "ADD", gi.outputs["Close Start"], 1e-4, x=-3000, y=850), x=-2900, y=900), x=-2800, y=900)
    after = b.compare("GREATER_EQUAL", r, gi.outputs["Fold Close"], x=-2800, y=1500)
    started = b.compare("GREATER_THAN", r, gi.outputs["Fold Start"], x=-2800, y=1650)
    shell = b.math("MAXIMUM", gi.outputs["Shell"], 1e-4, x=-3000, y=600)
    sheet_r = b.math("MULTIPLY", shell, math.pi, x=-2800, y=600)  # (pi Shell: it closes into the ball)
    foot = b.math("MULTIPLY", sheet_r, b.math("SUBTRACT", 1.0, roll, x=-2600, y=700), x=-2400, y=650)
    bend = b.math("DIVIDE", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, unroll, x=-2600, y=500), 1e-5, x=-2400,
                                   y=500), shell, x=-2200, y=550)
    cx, cy, _cz = b.split_xyz(gi.outputs["Center"], x=-3200, y=300)
    floor = gi.outputs["Floor"]
    reach = b.math("MAXIMUM", gi.outputs["Reach"], 1e-4, x=-3000, y=450)
    frame = b.node("GeometryNodeInputSceneTime", -3200, 1500).outputs["Frame"]

    def bent(position, lift, x, y, direction=None):
        """(where `position`, `lift` over the floor, goes with the sheet bent; the sheet's normal there). Its way out
        from the middle is `direction` when given (the sheet's middle has none of its own)."""
        px, py, pz = b.split_xyz(position, x=x, y=y)
        dx = b.math("SUBTRACT", px, cx, x=x + 200, y=y)
        dy = b.math("SUBTRACT", py, cy, x=x + 200, y=y - 150)
        s = b.vmath("LENGTH", b.combine(dx, dy, 0.0, x=x + 400, y=y), x=x + 600, y=y)
        if direction is not None:
            ux, uy, _uz = b.split_xyz(direction, x=x + 1000, y=y)
        else:
            safe = b.math("MAXIMUM", s, 1e-6, x=x + 800, y=y - 150)
            ux = b.math("DIVIDE", dx, safe, x=x + 1000, y=y)
            uy = b.math("DIVIDE", dy, safe, x=x + 1000, y=y - 150)
        z = b.math("ADD", b.math("SUBTRACT", pz, floor, x=x + 400, y=y - 300), lift, x=x + 600, y=y - 300)
        a = b.math("MULTIPLY", bend, b.math("MAXIMUM", b.math("SUBTRACT", s, foot, x=x + 800, y=y - 450), 0.0,
                                            x=x + 1000, y=y - 450), x=x + 1200, y=y - 450)
        sa = b.math("SINE", a, x=x + 1400, y=y - 400)
        ca = b.math("COSINE", a, x=x + 1400, y=y - 550)
        half = b.math("SINE", b.math("MULTIPLY", a, 0.5, x=x + 1400, y=y - 700), x=x + 1600, y=y - 700)
        out = b.math("ADD", foot, b.math("SUBTRACT", b.math("DIVIDE", sa, bend, x=x + 1600, y=y - 400),
                                         b.math("MULTIPLY", z, sa, x=x + 1600, y=y - 550), x=x + 1800, y=y - 450),
                     x=x + 2000, y=y - 400)
        up = b.math("ADD", b.math("DIVIDE", b.math("MULTIPLY", b.math("MULTIPLY", half, half, x=x + 1800, y=y - 700),
                                                   2.0, x=x + 2000, y=y - 700), bend, x=x + 2200, y=y - 700),
                    b.math("MULTIPLY", z, ca, x=x + 2000, y=y - 850), x=x + 2400, y=y - 750)
        where = b.combine(b.math("MULTIPLY_ADD", ux, out, cx, x=x + 2200, y=y), b.math("MULTIPLY_ADD", uy, out, cy,
                                                                                         x=x + 2200, y=y - 150),
                          b.math("ADD", floor, up, x=x + 2600, y=y - 750), x=x + 2800, y=y)
        normal = b.combine(b.math("MULTIPLY", b.math("MULTIPLY", ux, sa, x=x + 1800, y=y - 1000), -1.0, x=x + 2000,
                                  y=y - 1000),
                           b.math("MULTIPLY", b.math("MULTIPLY", uy, sa, x=x + 1800, y=y - 1150), -1.0, x=x + 2000,
                                  y=y - 1150), ca, x=x + 2200, y=y - 1050)
        return where, normal

    def picked(material, x, y):
        n = b.node("GeometryNodeMaterialSelection", x, y)
        b.feed(n.inputs["Material"], gi.outputs[material])
        return n.outputs[0]

    parts = b.node("GeometryNodeSeparateComponents", -3000, -200)
    b.feed(parts.inputs["Geometry"], gi.outputs["Geometry"])
    # the world's mesh: its own floor and the rim gone; the sky only once the ball has closed, grown round Center
    sky = picked("Sky Material", -2800, -600)
    gone = b.boolean("OR", b.boolean("OR", picked("Ground Material", -2800, -400), picked("Rim Material", -2800, -500),
                                     x=-2600, y=-450),
                     b.boolean("AND", sky, b.boolean("NOT", after, x=-2600, y=-700), x=-2400, y=-650), x=-2200,
                     y=-500)
    mesh = b.delete(parts.outputs["Mesh"], gone, "FACE", x=-2000, y=-200)
    position = b.node("GeometryNodeInputPosition", -2400, -900).outputs[0]
    grown = b.vmath("ADD", gi.outputs["Center"], b.vmath("SCALE", b.vmath("SUBTRACT", position, gi.outputs["Center"],
                                                                         x=-2200, y=-900),
                                                        scale=gi.outputs["Sky"], x=-2000, y=-900), x=-1800, y=-900)
    mesh = b.set_position(mesh, position=grown, x=-1600, y=-200)
    # the props: once the ball has closed, on the sheet, bent with it (turned about where they stand first, then
    # carried along)
    props = b.delete(parts.outputs["Instances"], b.boolean("NOT", after, x=-2800, y=-1300), "INSTANCE", x=-2600,
                     y=-1200)
    _where, normal = bent(position, 0.0, -2600, -1600)
    align = b.node("FunctionNodeAlignEulerToVector", 400, -1600, axis="Z")
    b.feed(align.inputs["Vector"], normal)
    turned = b.node("GeometryNodeRotateInstances", 600, -1200)
    b.feed(turned.inputs["Instances"], props)
    b.feed(turned.inputs["Rotation"], align.outputs[0])
    b.feed(turned.inputs["Pivot Point"], position)
    turned.inputs["Local Space"].default_value = False
    where_p, _normal = bent(position, 0.0, -2600, -2900)
    props = b.set_position(turned.outputs["Instances"], position=where_p, x=800, y=-1200)
    # the sheet: rings round the middle (a tube's side opened out flat: its height across the disc), drawing in as the
    # world closes; what the floor's material needs (where on the floor, the pool of light), then bent
    tube = b.node("GeometryNodeMeshCylinder", -2800, 2200, fill_type="NONE")
    tube.inputs["Vertices"].default_value = 160
    tube.inputs["Side Segments"].default_value = 96
    tube.inputs["Radius"].default_value = 1.0
    tube.inputs["Depth"].default_value = 1.0
    tx, ty, tz = b.split_xyz(position, x=-2600, y=2000)
    drawn = b.math("MULTIPLY", sheet_r, b.math("SUBTRACT", 1.0, closed, x=-2600, y=1800), x=-2400, y=1850)
    s_flat = b.math("MULTIPLY", b.math("SUBTRACT", 0.5, tz, x=-2400, y=2000), drawn, x=-2200, y=2000)
    gx = b.math("MULTIPLY", tx, s_flat, x=-2000, y=2100)
    gy = b.math("MULTIPLY", ty, s_flat, x=-2000, y=1950)
    # (stored while the tube is still a tube: its points say where on the floor they go)
    ground = b.store(tube.outputs["Mesh"], ATTR_GROUND, b.combine(b.math("DIVIDE", gx, reach, x=-1800, y=1800),
                                                                  b.math("DIVIDE", gy, reach, x=-1800, y=1650),
                                                                  b.math("DIVIDE", drawn, reach, x=-1800, y=1500),
                                                                  x=-1600, y=1700), "FLOAT_VECTOR", x=-1400, y=2200)
    ground = b.store(ground, ATTR_DOMAIN, b.combine(1.0, closed, frame, x=-1400, y=1700), "FLOAT_VECTOR", x=-1200,
                     y=2200)
    follow = b.node("GeometryNodeObjectInfo", -1400, 1400, transform_space="RELATIVE")
    b.feed(follow.inputs["Object"], gi.outputs["Follow"])
    fx, fy, _fz = b.split_xyz(follow.outputs["Location"], x=-1200, y=1400)
    pool = b.combine(b.math("DIVIDE", b.math("SUBTRACT", fx, cx, x=-1000, y=1500), reach, x=-800, y=1500),
                     b.math("DIVIDE", b.math("SUBTRACT", fy, cy, x=-1000, y=1350), reach, x=-800, y=1350),
                     b.math("DIVIDE", b.math("MULTIPLY", gi.outputs["Height"], 0.28, x=-1000, y=1200), reach,
                            x=-800, y=1200), x=-600, y=1400)
    ground = b.store(ground, ATTR_AXIS, pool, "FLOAT_VECTOR", x=-1000, y=2200)
    ground = b.store(ground, FOLD_WAY, b.combine(tx, ty, 0.0, x=-1000, y=2650), "FLOAT_VECTOR", x=-800, y=2200)
    ground = b.set_position(ground, position=b.combine(b.math("ADD", cx, gx, x=-1000, y=2500),
                                                       b.math("ADD", cy, gy, x=-1000, y=2350), floor, x=-800,
                                                       y=2400), x=-600, y=2200)
    lift = b.math("MULTIPLY", gi.outputs["Height"], 0.0015, x=-800, y=1900)
    where_s, _normal = bent(position, lift, -800, 2900,
                            direction=b.named_attribute(FOLD_WAY, "FLOAT_VECTOR", x=-1000, y=3100)[0])
    ground = b.set_position(ground, position=where_s, x=2200, y=2200)
    smooth = b.node("GeometryNodeSetShadeSmooth", 2400, 2200)
    b.feed(smooth.inputs[0], ground)
    shaded = b.node("GeometryNodeSetMaterial", 2600, 2200)
    b.feed(shaded.inputs["Geometry"], smooth.outputs[0])
    b.feed(shaded.inputs["Material"], gi.outputs["Ground Material"])
    sheet = b.switch("GEOMETRY", started, None, shaded.outputs["Geometry"], x=2800, y=2200)
    b.feed(go.inputs["Geometry"], b.join([mesh, props, sheet], x=3600, y=0))
    return ng


def ensure_fold_group():
    if not _current(FOLD_GROUP):
        build_fold_group()
    return bpy.data.node_groups[FOLD_GROUP]


# --------------------------------------------------------------------------- 1.18: the multiple exposure

def build_echo_group():
    """The multiple exposure (echo.py): Count copies of Twin round Anchor, as instances of it (they cost little and
    show in its materials), the k-th
    (k = 1 .. Count) scaled by 1 + Spread * Size * k / Count, turned about the up by Turn * Spread * k (every other
    one the other way) and pushed Push * Spread * k along Back (away from the camera: each one behind the one inside
    it, showing round it); each carries its number (mmdd_echo: k / Count) and how much it shows (mmdd_fade: Fade, the
    outer ones less) for the material. Nothing while Fade is 0."""
    ng, b = _group(ECHO_GROUP, (
        ("Twin", "NodeSocketObject"),
        ("Anchor", "NodeSocketObject"),
        ("Count", "NodeSocketInt", 5),
        ("Spread", "NodeSocketFloat", 0.0),
        ("Fade", "NodeSocketFloat", 0.0),
        ("Size", "NodeSocketFloat", 0.6),
        ("Turn", "NodeSocketFloat", 0.06),
        ("Back", "NodeSocketVector", (0.0, 1.0, 0.0)),
        ("Push", "NodeSocketFloat", 0.0),
    ))
    gi = b.node("NodeGroupInput", -1800, 0)
    go = b.node("NodeGroupOutput", 1800, 0)
    twin = b.node("GeometryNodeObjectInfo", -1600, 300, transform_space="RELATIVE")
    b.feed(twin.inputs["Object"], gi.outputs["Twin"])
    twin.inputs["As Instance"].default_value = True
    anchor = b.node("GeometryNodeObjectInfo", -1600, -300, transform_space="RELATIVE")
    b.feed(anchor.inputs["Object"], gi.outputs["Anchor"])
    centre = anchor.outputs["Location"]
    moved = b.node("GeometryNodeTransform", -1400, 300)
    b.feed(moved.inputs["Geometry"], twin.outputs["Geometry"])
    b.feed(moved.inputs["Translation"], b.vmath("SCALE", centre, scale=-1.0, x=-1600, y=0))
    pts = b.node("GeometryNodePoints", -1200, -200)
    b.feed(pts.inputs["Count"], gi.outputs["Count"])
    index = b.node("GeometryNodeInputIndex", -1400, -500).outputs[0]
    k = b.math("ADD", index, 1.0, x=-1200, y=-500)
    push = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Push"], gi.outputs["Spread"], x=-1400, y=-350), k,
                  x=-1300, y=-350)
    b.feed(pts.inputs["Position"], b.vmath("ADD", centre, b.vmath("SCALE", gi.outputs["Back"], scale=push, x=-1300,
                                                                 y=-250), x=-1250, y=-200))
    share = b.math("DIVIDE", k, b.math("MAXIMUM", gi.outputs["Count"], 1.0, x=-1200, y=-700), x=-1000, y=-550)
    grow = b.math("MULTIPLY_ADD", b.math("MULTIPLY", gi.outputs["Spread"], gi.outputs["Size"], x=-1000, y=-800),
                  share, 1.0, x=-800, y=-650)
    way = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", b.math("MODULO", index, 2.0, x=-1200, y=-950), 2.0,
                                         x=-1000, y=-950), x=-800, y=-950)
    angle = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Turn"], gi.outputs["Spread"],
                                                         x=-1000, y=-1100), k, x=-800, y=-1100), way, x=-600,
                   y=-1000)
    on = b.node("GeometryNodeInstanceOnPoints", -400, 0)
    b.feed(on.inputs["Points"], pts.outputs["Geometry"])
    b.feed(on.inputs["Instance"], moved.outputs["Geometry"])
    b.feed(on.inputs["Rotation"], b.combine(0.0, 0.0, angle, x=-600, y=-1200))
    b.feed(on.inputs["Scale"], b.combine(grow, grow, grow, x=-600, y=-650))
    copies = b.store(on.outputs["Instances"], ECHO_NUMBER, share, "FLOAT", "INSTANCE", x=-200, y=0)
    copies = b.store(copies, ECHO_FADE, b.math("MULTIPLY", gi.outputs["Fade"], b.math(
        "MULTIPLY_ADD", share, -0.45, 1.0, x=-400, y=-400), x=-200, y=-300), "FLOAT", "INSTANCE", x=0, y=0)
    shown = b.switch("GEOMETRY", b.compare("GREATER_THAN", gi.outputs["Fade"], 0.001, x=0, y=-300), None, copies,
                     x=400, y=0)
    b.feed(go.inputs["Geometry"], shown)
    return ng


def ensure_echo_group():
    if not _current(ECHO_GROUP):
        build_echo_group()
    return bpy.data.node_groups[ECHO_GROUP]


# --------------------------------------------------------------------------- 1.19: tearing the old outfit off (peel.py)

def build_peel_group():
    """Tearing the old outfit off (peel.py), on a twin of one of its meshes AFTER its armature: the pieces are told
    apart by where they are at rest (the rest_position attribute) and moved as she is posed now, rigidly round hinges
    that go with her body (Upper and Lower, empties following her upper and lower body: at rest they are where the
    twin is). Only the faces marked torn (ATTR_TEAR, a face attribute peel.py writes) are kept. Time runs 0 .. 1 over
    the tearing (nothing before 0, nothing once it is done); Centre is the middle of her waist at rest (x, y of her
    middle line, z of the waist), Size her half width at the shoulders, her half depth and her height, Shoulder the
    height of her shoulders. Style:
    0 RIP: split down the middle, each half swings open round a hinge at the back of her side and flies off (the arms'
      cloth flies out along the arms); with Back (1.51) mirrored front to back: the hinges in front of her sides, the
      halves swinging forward;
    1 FLIP: everything above the waist turns down over it inside out (round a hinge on the waist under each point),
      hangs there for Hold, then drops (the arms', the collar's and the legs' cloth drops at once);
    2 YANK: the top is yanked up and back, the bottom drops;
    3 STRIPS: it comes off in Strips strips round her, each curling down from the top in its turn and gone at the
      bottom;
    4 INFLATE: its seams welded, it swells up like a balloon (out along its normals, smoothed out: the wrinkles go),
      in a long breath and two jerks, trembles, and at PEEL_POP pops into rubber scraps flying off and shrinking (the
      cells of a Voronoi of where they are at rest, cut apart) and confetti (Confetti Material) fluttering down till
      PEEL_POP + 0.85;
    5 MELT: it slumps to the floor like wax, some columns ahead (dripping), the sleeves dropping, and spreads into a
      pool round her feet (the higher it was the further out), smoothed out; the pool shrinks back under her from 1
      to 1.4;
    6 SHATTER (1.23): cut into big chunks (the cells of one Voronoi of where it is at rest, Cell Size big, from Cell
      Origin, Chunks of them over her height: a twin of the new outfit (Incoming) is cut the same), its cracks glowing,
      each chunk drifts out from her and hangs there turning a little; at its moment (the top first) the old chunk is
      gone and the new outfit's chunk of the same cell is there instead, which slams back onto her by PEEL_LAND, its
      seams glowing and cooling till 1. Till PEEL_LAND a glowing core (Core Material) shows where the old outfit was,
      between the chunks.
    INFLATE and MELT store how far along they are (mmdd_gloss, 0 .. 1) for the lining's gloss, SHATTER how hot the
    cracks are (ATTR_HEAT) and where each point is in the cells (ATTR_CELL_CO) for the lining's cracks.
    The mesh is cut between the pieces (told apart face by face), so no face stretches across two.
    It lies a hair out along its normals (over the new outfit; Push times that: the outer of several layers further),
    and shows, still whole, from Show From (a layer of several waiting for its turn). With Threads (1 about one point in 250) sticky threads
    run from some points of the torn cloth back to where they were on her (藕断丝连: Ne Zha's lotus-root body),
    sagging, thinner as they stretch and gone past a quarter of her height, in the Thread Material."""
    ng, b = _group(PEEL_GROUP, (
        ("Time", "NodeSocketFloat", -1.0),
        ("Style", "NodeSocketInt", 0),
        ("Upper", "NodeSocketObject"),
        ("Lower", "NodeSocketObject"),
        ("Centre", "NodeSocketVector", (0.0, 0.0, 1.0)),
        ("Size", "NodeSocketVector", (0.2, 0.12, 1.6)),
        ("Shoulder", "NodeSocketFloat", 1.4),
        ("Strips", "NodeSocketInt", 12),
        ("Hold", "NodeSocketFloat", 1.0),
        ("Seed", "NodeSocketInt", 0),
        ("Threads", "NodeSocketFloat", 0.0),
        ("Thread Material", "NodeSocketMaterial"),
        ("Show From", "NodeSocketFloat", 0.0),
        ("Push", "NodeSocketFloat", 1.0),
        ("Confetti Material", "NodeSocketMaterial"),
        ("Incoming", "NodeSocketBool", False),
        ("Cell Size", "NodeSocketFloat", 0.2),
        ("Cell Origin", "NodeSocketVector", (0.0, 0.0, 1.0)),
        ("Chunks", "NodeSocketFloat", 7.0),
        ("Core Material", "NodeSocketMaterial"),
        ("Back", "NodeSocketBool", False),
    ))
    gi = b.node("NodeGroupInput", -3400, 0)
    go = b.node("NodeGroupOutput", 3400, 0)
    t = gi.outputs["Time"]
    style = gi.outputs["Style"]
    w, d, h = b.split_xyz(gi.outputs["Size"], x=-3200, y=-400)
    cx, cy, cz = b.split_xyz(gi.outputs["Centre"], x=-3200, y=-600)
    tear = b.named_attribute(ATTR_TEAR, "BOOLEAN", x=-3400, y=300)[0]
    torn = b.delete(gi.outputs["Geometry"], b.boolean("NOT", tear, x=-3200, y=300), "FACE", x=-3200, y=0)

    def no_wires(mesh, x, y):
        """`mesh` without its wire edges (in no face): welding seams leaves some where a sliver face collapsed, and
        a wire edge between two pieces stretches between them as they part (Remake's gloves, 1.26)."""
        return b.delete(mesh, b.compare("EQUAL", b.node("GeometryNodeInputMeshEdgeNeighbors", x - 200, y - 300).outputs[
            "Face Count"], 0.0, x=x, y=y - 300), "EDGE", x=x + 200, y=y)
    rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-3400, y=-1100)[0]
    shoulder_rel = b.math("SUBTRACT", gi.outputs["Shoulder"], cz, x=-3000, y=-1800)
    count = b.math("MAXIMUM", gi.outputs["Strips"], 1.0, x=-3000, y=-1950)

    def unshared(mesh, ids, x, y):
        """`mesh`, cut between the pieces `ids` tells apart (a face field), with every edge at a point still in faces
        of two pieces split as well: where two pieces only touch at a point there is no edge between them to cut, and
        that point (an average of the two ids, neither's) went with neither, tearing them both (1.25)."""
        off = b.math("ABSOLUTE", b.math("SUBTRACT", ids, b.on_domain(ids, "POINT", x=x, y=y - 300), x=x + 200,
                                        y=y - 200), x=x + 400, y=y - 200)
        mixed = b.on_domain(b.math("MULTIPLY", b.compare("GREATER_THAN", b.on_domain(b.on_domain(
            off, "CORNER", x=x + 600, y=y - 200), "POINT", x=x + 800, y=y - 200), 0.05, x=x + 1000, y=y - 200), 1.0,
            x=x + 1200, y=y - 200), "POINT", x=x + 1400, y=y - 200)
        n = b.node("GeometryNodeSplitEdges", x + 1800, y)
        b.feed(n.inputs["Mesh"], mesh)
        b.feed(n.inputs["Selection"], b.compare("GREATER_THAN", b.on_domain(mixed, "EDGE", x=x + 1600, y=y - 200),
                                                0.01, x=x + 1800, y=y - 200))
        return n.outputs["Mesh"]

    def kinds(where, x, y):
        """(side +1 her left / -1 her right, arm, lower (under the waist), collar (above the shoulders), strip) of
        the rest point `where`."""
        rx_, ry_, rz_ = b.split_xyz(b.vmath("SUBTRACT", where, gi.outputs["Centre"], x=x, y=y), x=x + 200, y=y)
        side_ = b.math("SUBTRACT", b.math("MULTIPLY", b.compare("GREATER_THAN", rx_, 0.0, x=x + 400, y=y), 2.0,
                                          x=x + 600, y=y), 1.0, x=x + 800, y=y)
        arm_ = b.compare("GREATER_THAN", b.math("ABSOLUTE", rx_, x=x + 400, y=y - 150),
                         b.math("MULTIPLY", w, 1.15, x=x + 400, y=y - 300), x=x + 600, y=y - 150)
        lower_ = b.compare("LESS_THAN", rz_, 0.0, x=x + 600, y=y - 300)
        collar_ = b.compare("GREATER_THAN", rz_, shoulder_rel, x=x + 600, y=y - 450)
        angle_ = b.math("ARCTAN2", rx_, b.math("MULTIPLY", ry_, -1.0, x=x + 400, y=y - 600), x=x + 600, y=y - 600)
        strip_ = b.math("FLOOR", b.math("MULTIPLY", b.math("DIVIDE", b.math("ADD", angle_, 3.1416, x=x + 800,
                                                                            y=y - 600), 6.2832, x=x + 1000, y=y - 600),
                                        count, x=x + 1200, y=y - 600), x=x + 1400, y=y - 600)
        return side_, arm_, lower_, collar_, strip_

    # the pieces it tears into, told apart face by face (by where its middle is at rest); the mesh is cut between
    # them, so a face never stretches across two of them
    # (worked out per face: averaged over an edge or a point only after that)
    side_f, arm_f, lower_f, collar_f, strip_f = (
        b.on_domain(k, "FACE", x=-1600, y=-2400 - 150 * i) for i, k in enumerate(kinds(
            b.on_domain(rest, "FACE", "FLOAT_VECTOR", x=-3200, y=-2400), -3000, -2400)))
    rip_piece = b.math("ADD", b.math("ADD", b.compare("GREATER_THAN", side_f, 0.0, x=-1400, y=-2400),
                                     b.math("MULTIPLY", lower_f, 2.0, x=-1400, y=-2550), x=-1200, y=-2400),
                       b.math("MULTIPLY", arm_f, 4.0, x=-1400, y=-2700), x=-1000, y=-2450)
    flip_piece = b.math("ADD", arm_f, b.math("MULTIPLY", collar_f, 2.0, x=-1400, y=-2850), x=-1200, y=-2850)
    piece = b.switch("FLOAT", b.compare("EQUAL", style, 1.0, x=-1000, y=-2700), rip_piece, flip_piece,
                     x=-800, y=-2600)
    piece = b.switch("FLOAT", b.compare("EQUAL", style, 2.0, x=-800, y=-2850), piece, b.math(
        "SUBTRACT", 1.0, lower_f, x=-1000, y=-3000), x=-600, y=-2750)
    # (1.25: the sleeves and the collar of the strips burst off apart from the strips, each sleeve and each half of
    # the collar a piece of its own, whole: or the faces between a falling sleeve and its strip on her, or between a
    # sleeve and the collar pulled to two middles, stretched into long fins)
    loose_f = b.math("MAXIMUM", arm_f, collar_f, x=-1200, y=-3300)
    loose_piece = b.math("ADD", b.math("ADD", b.compare("GREATER_THAN", side_f, 0.0, x=-1400, y=-3450),
                                       b.math("MULTIPLY", collar_f, 2.0, x=-1400, y=-3600), x=-1200, y=-3450),
                         1000.0, x=-1000, y=-3450)
    strip_piece = b.math("MULTIPLY_ADD", loose_f, b.math("SUBTRACT", loose_piece, strip_f, x=-1000, y=-3600),
                         strip_f, x=-800, y=-3300)
    piece = b.switch("FLOAT", b.compare("EQUAL", style, 3.0, x=-600, y=-3000), piece, strip_piece, x=-400, y=-2900)
    piece = b.switch("FLOAT", b.compare("GREATER_THAN", style, 3.5, x=-600, y=-3150), piece, 0.0, x=-400,
                     y=-3050)  # (a balloon and wax stay whole)
    piece = b.on_domain(piece, "FACE", x=-200, y=-2750)
    mean = b.on_domain(piece, "EDGE", x=0, y=-2900)  # an edge between two pieces: the ids of its faces differ
    spread = b.math("SUBTRACT", b.on_domain(b.on_domain(b.math("MULTIPLY", piece, piece, x=-200, y=-3150), "FACE",
                                                        x=0, y=-3150), "EDGE", x=200, y=-3150),
                    b.math("MULTIPLY", mean, mean, x=200, y=-2900), x=400, y=-3000)
    cut = b.node("GeometryNodeSplitEdges", 600, -2800)
    b.feed(cut.inputs["Mesh"], torn)
    b.feed(cut.inputs["Selection"], b.compare("GREATER_THAN", spread, 0.01, x=600, y=-3000))
    cloth = unshared(cut.outputs["Mesh"], piece, 600, -3400)
    # (each point now in faces of one piece only: its kinds are its faces')
    side, arm, lower, collar, strip = (b.on_domain(k, "POINT", x=800, y=-2400 - 150 * i)
                                       for i, k in enumerate((side_f, arm_f, lower_f, collar_f, strip_f)))
    # (1.25: an average of 3s comes out 3.0000002 at some points in float32, which the strip's random turn hashes
    # apart from 3: a strip torn across, half of it curling down long before the other half)
    strip = b.math("ROUND", strip, x=1000, y=-3000)
    upper = b.compare("LESS_THAN", lower, 0.5, x=800, y=-2550)
    arm = b.compare("GREATER_THAN", arm, 0.5, x=800, y=-2700)
    collar = b.compare("GREATER_THAN", collar, 0.5, x=800, y=-2850)
    posed = b.node("GeometryNodeInputPosition", -3400, -800).outputs[0]
    normal = b.node("GeometryNodeInputNormal", -3400, -950).outputs[0]
    rel = b.vmath("SUBTRACT", rest, gi.outputs["Centre"], x=-3000, y=-1100)
    rx, ry, rz = b.split_xyz(rel, x=-2800, y=-1100)
    pushed = b.vmath("ADD", posed, b.vmath("SCALE", normal, scale=b.math("MULTIPLY", b.math(
        "MULTIPLY", h, 0.003, x=-3000, y=-1500), gi.outputs["Push"], x=-2800, y=-1500), x=-2600, y=-1500),
                     x=-2400, y=-1500)
    radial = b.vmath("NORMALIZE", b.combine(rx, ry, 0.0, x=-2600, y=-1650), x=-2400, y=-1650)
    rad_x, rad_y, _rad_z = b.split_xyz(radial, x=-2200, y=-1650)

    def frame_of(name, y):
        info = b.node("GeometryNodeObjectInfo", -3200, y, transform_space="RELATIVE")
        b.feed(info.inputs["Object"], gi.outputs[name])
        return info.outputs["Location"], info.outputs["Rotation"]

    upper_frame = frame_of("Upper", -2000)
    lower_frame = frame_of("Lower", -2200)

    def turned(vector, frame, x, y):
        """`vector` (a direction at rest) as her body part of `frame` is turned now."""
        n = b.node("ShaderNodeVectorRotate", x, y, rotation_type="EULER_XYZ")
        b.feed(n.inputs["Vector"], vector)
        b.feed(n.inputs["Rotation"], frame[1])
        return n.outputs[0]

    def placed(point, frame, x, y):
        """`point` (at rest) where her body part of `frame` has taken it now."""
        return b.vmath("ADD", turned(point, frame, x, y), frame[0], x=x + 200, y=y)

    def shrunk(p, group, amount, x, y):
        """`p` pulled to its group's middle (Accumulate Field) as `amount` goes 0 .. 1."""
        total = b.accumulate(p, group, data_type="FLOAT_VECTOR", x=x, y=y)
        count = b.accumulate(1.0, group, x=x, y=y - 200)
        middle = b.vmath("SCALE", total, scale=b.math("DIVIDE", 1.0, b.math("MAXIMUM", count, 1.0, x=x + 200, y=y - 200),
                                                      x=x + 400, y=y - 200), x=x + 600, y=y)
        return b.vmath("ADD", middle, b.vmath("SCALE", b.vmath("SUBTRACT", p, middle, x=x + 800, y=y),
                                              scale=b.math("SUBTRACT", 1.0, amount, x=x + 800, y=y - 200),
                                              x=x + 1000, y=y), x=x + 1200, y=y)

    def hang(p, v, x, y):
        """`p` dropped as `v` goes 0 .. 1 (as if falling)."""
        drop = b.math("MULTIPLY", b.math("MULTIPLY", v, v, x=x, y=y - 150), b.math("MULTIPLY", h, -0.6, x=x, y=y - 300),
                      x=x + 200, y=y - 150)
        return b.vmath("ADD", p, b.combine(0.0, 0.0, drop, x=x + 400, y=y - 150), x=x + 600, y=y)

    # --- RIP: each half round a hinge at the back of her side, upright as her upper body is; then out to the side
    # and back (as her upper body faces), falling. (1.51) With Back all of it is mirrored front to back: split down
    # her back, the hinges in front of her sides, the halves swinging forward round them and flying off forward
    y0 = 600
    fore = b.switch("FLOAT", gi.outputs["Back"], 1.0, -1.0, x=-2200, y=y0 + 500)
    theta = b.math("MULTIPLY", b.math("MULTIPLY", b.map_range(t, 0.0, 0.55, 0.0, 1.83, x=-2000, y=y0 + 200,
                                                              smooth=True), side, x=-1800, y=y0 + 200),
                   b.math("MULTIPLY_ADD", lower, -0.5, 1.0, x=-2000, y=y0 + 350), x=-1600, y=y0 + 200)
    theta = b.math("MULTIPLY", theta, fore, x=-1400, y=y0 + 350)
    hinge = placed(b.combine(b.math("MULTIPLY_ADD", side, w, cx, x=-2000, y=y0),
                             b.math("MULTIPLY_ADD", d, fore, cy, x=-2000, y=y0 - 150),
                             b.math("MULTIPLY_ADD", shoulder_rel, 0.5, cz, x=-2000, y=y0 - 300), x=-1800, y=y0),
                   upper_frame, -1600, y0)
    opened = b.rotate(pushed, hinge, turned((0.0, 0.0, 1.0), upper_frame, -1600, y0 - 400), theta, x=-1200, y=y0)
    u = b.map_range(t, 0.35, 1.0, x=-1400, y=y0 - 600)
    u2 = b.math("MULTIPLY", u, u, x=-1200, y=y0 - 600)
    away = turned(b.combine(b.math("MULTIPLY", b.math("MULTIPLY", side, u2, x=-1200, y=y0 - 750),
                                   b.math("MULTIPLY", h, 0.45, x=-1200, y=y0 - 900), x=-1000, y=y0 - 750),
                            b.math("MULTIPLY", b.math("MULTIPLY", u, b.math("MULTIPLY", h, 0.35, x=-1200,
                                                                            y=y0 - 1050), x=-1000, y=y0 - 1000),
                                   fore, x=-900, y=y0 - 1100), 0.0, x=-800, y=y0 - 850), upper_frame, -600, y0 - 850)
    fall = b.switch("FLOAT", upper, b.map_range(t, 0.0, 0.5, x=-600, y=y0 + 300), u, x=-400, y=y0 + 300)
    rip_body = hang(b.vmath("ADD", opened, away, x=-400, y=y0), fall, -200, y0)
    # the arms' cloth: out along the arm from her shoulder (as it is now), falling
    joint = placed(b.combine(b.math("MULTIPLY_ADD", side, w, cx, x=-2000, y=y0 - 1300), cy, gi.outputs["Shoulder"],
                             x=-1800, y=y0 - 1300), upper_frame, -1600, y0 - 1300)
    along = b.vmath("NORMALIZE", b.vmath("SUBTRACT", posed, joint, x=-1200, y=y0 - 1300), x=-1000, y=y0 - 1300)
    ua = b.map_range(t, 0.0, 0.45, x=-1200, y=y0 - 1500)
    rip_arm = hang(b.vmath("ADD", pushed, b.vmath("SCALE", along, scale=b.math("MULTIPLY", ua, b.math(
        "MULTIPLY", h, 0.25, x=-1000, y=y0 - 1650), x=-800, y=y0 - 1500), x=-600, y=y0 - 1400), x=-400, y=y0 - 1300),
        ua, -200, y0 - 1300)
    rip = b.switch("VECTOR", arm, rip_body, rip_arm, x=400, y=y0)
    rip_group = b.math("ADD", b.math("ADD", b.compare("GREATER_THAN", side, 0.0, x=200, y=y0 - 1800),
                                     b.math("MULTIPLY", lower, 2.0, x=200, y=y0 - 1950), x=400, y=y0 - 1850),
                       b.math("MULTIPLY", arm, 4.0, x=200, y=y0 - 2100), x=600, y=y0 - 1900)
    gone = b.switch("FLOAT", upper, b.map_range(t, 0.25, 0.5, x=200, y=y0 - 2250, smooth=True),
                    b.map_range(t, 0.7, 1.0, x=200, y=y0 - 2400, smooth=True), x=400, y=y0 - 2300)
    gone = b.switch("FLOAT", arm, gone, b.map_range(t, 0.2, 0.45, x=400, y=y0 - 2550, smooth=True), x=600,
                    y=y0 - 2400)
    rip = shrunk(rip, rip_group, gone, 600, y0)

    # --- FLIP: above the waist turned down over it inside out, round the waist as her hips are now; the arms'
    # cloth drops; all of it drops after Hold
    y0 = -2800
    hinge = placed(b.vmath("ADD", b.combine(b.math("ADD", cx, rx, x=-2000, y=y0), b.math("ADD", cy, ry, x=-2000,
                                                                                        y=y0 - 150),
                                            cz, x=-1800, y=y0),
                           b.vmath("SCALE", radial, scale=b.math("MULTIPLY", h, 0.012, x=-2000, y=y0 - 300), x=-1800,
                                   y=y0 - 300), x=-1600, y=y0), lower_frame, -1400, y0)
    axis = turned(b.combine(b.math("MULTIPLY", rad_y, -1.0, x=-2000, y=y0 - 450), rad_x, 0.0, x=-1800, y=y0 - 450),
                  lower_frame, -1600, y0 - 450)
    phi = b.map_range(t, 0.0, 1.0, 0.0, 3.0, x=-1600, y=y0 - 650, smooth=True)
    folded = b.rotate(pushed, hinge, axis, phi, x=-1200, y=y0)
    flip_body = b.switch("VECTOR", upper, pushed, folded, x=-1000, y=y0)
    flip_arm = hang(pushed, b.map_range(t, 0.0, 0.8, x=-1200, y=y0 - 850), -1000, y0 - 850)
    loose = b.boolean("OR", b.boolean("OR", arm, collar, x=-1000, y=y0 - 1000), b.boolean("NOT", upper, x=-1000,
                                                                                           y=y0 - 1150),
                      x=-800, y=y0 - 1000)  # (only the turned-down top stays: the rest drops at once)
    flip = b.switch("VECTOR", loose, flip_body, flip_arm, x=-600, y=y0)
    late = b.math("ADD", gi.outputs["Hold"], 1.0, x=-1000, y=y0 - 1150)
    v = b.map_range(t, late, b.math("ADD", late, 0.5, x=-800, y=y0 - 1300), x=-600, y=y0 - 1150)
    flip = hang(flip, v, -400, y0)
    flip_group = b.math("ADD", b.math("ADD", upper, b.math("MULTIPLY", arm, 2.0, x=-200, y=y0 - 1450), x=0,
                                      y=y0 - 1450), b.math("MULTIPLY", collar, 4.0, x=-200, y=y0 - 1600), x=200,
                        y=y0 - 1500)
    arm_gone = b.math("MULTIPLY", loose, b.map_range(t, 0.5, 0.8, x=0, y=y0 - 1600), x=200, y=y0 - 1600)
    flip = shrunk(flip, flip_group, b.math("MAXIMUM", arm_gone, b.map_range(v, 0.4, 1.0, x=0, y=y0 - 1750),
                                           x=200, y=y0 - 1750), 400, y0)

    # --- YANK: the top up and back (as her upper body faces), the bottom down, faster and faster
    y0 = -5000
    after = b.math("MAXIMUM", t, 0.0, x=-1800, y=y0)
    e = b.math("MULTIPLY", after, after, x=-1600, y=y0)
    back = turned((0.0, 1.0, 0.0), upper_frame, -1600, y0 - 150)
    up_off = b.vmath("ADD", b.vmath("SCALE", back, scale=b.math("MULTIPLY", e, b.math("MULTIPLY", h, 0.3, x=-1600,
                                                                                    y=y0 - 300), x=-1400, y=y0 - 300),
                                    x=-1200, y=y0 - 200),
                     b.combine(0.0, 0.0, b.math("MULTIPLY", e, h, x=-1400, y=y0 - 450), x=-1200, y=y0 - 450),
                     x=-1000, y=y0 - 300)
    down_off = b.combine(0.0, 0.0, b.math("MULTIPLY", e, b.math("MULTIPLY", h, -0.7, x=-1600, y=y0 - 600), x=-1400,
                                          y=y0 - 600), x=-1200, y=y0 - 600)
    yank = b.vmath("ADD", pushed, b.switch("VECTOR", upper, down_off, up_off, x=-800, y=y0 - 400), x=-600, y=y0)
    yank = shrunk(yank, upper, b.map_range(t, 0.6, 1.0, x=-600, y=y0 - 700, smooth=True), -400, y0)

    # --- STRIPS: strips round her, each in its turn curling down from the top (a roll of radius 2% of her height):
    # a point of a strip finds where the curl is in its column at rest (the nearest point of the rest mesh to its
    # column at the curl's height) and so where that is now and which way it faces; the roll is round that. The
    # sleeves and the collar burst off at once.
    y0 = -7000
    turn, _c = b.white_noise(b.combine(strip, gi.outputs["Seed"], 0.37, x=-1200, y=y0 - 150), x=-1000, y=y0 - 150)
    t0 = b.math("MULTIPLY", turn, 0.45, x=-800, y=y0 - 150)
    tau = b.map_range(b.math("SUBTRACT", t, t0, x=-800, y=y0 - 300), 0.0, 0.55, x=-600, y=y0 - 300)
    top = b.math("MULTIPLY_ADD", h, 0.08, shoulder_rel, x=-1200, y=y0 - 450)
    bottom = b.math("MULTIPLY_ADD", h, 0.04, b.math("MULTIPLY", cz, -1.0, x=-1400, y=y0 - 600), x=-1200, y=y0 - 600)
    front = b.math("SUBTRACT", top, b.math("MULTIPLY", tau, b.math("SUBTRACT", top, bottom, x=-1000, y=y0 - 600),
                                           x=-800, y=y0 - 500), x=-600, y=y0 - 450)
    held = b.store(b.store(cloth, "mmdd_posed", posed, "FLOAT_VECTOR", x=-1400, y=y0 - 900), "mmdd_posed_normal",
                   normal, "FLOAT_VECTOR", x=-1200, y=y0 - 900)
    at_rest = b.set_position(held, position=b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-1400, y=y0 - 1100)[0],
                             x=-1000, y=y0 - 900)
    at_rest = b.store(at_rest, "mmdd_rest_normal", b.node("GeometryNodeInputNormal", -1000, y0 - 1050).outputs[0],
                      "FLOAT_VECTOR", x=-800, y=y0 - 900)
    strip_base = b.set_position(at_rest, position=b.named_attribute("mmdd_posed", "FLOAT_VECTOR", x=-800,
                                                                    y=y0 - 1100)[0], x=-600, y=y0 - 900)
    # (the column pushed a little into her along its normal at rest: on the inside of a thigh it finds its own leg)
    rest_nx, rest_ny, _rest_nz = b.split_xyz(b.named_attribute("mmdd_rest_normal", "FLOAT_VECTOR", x=-1600,
                                                               y=y0 - 1400)[0], x=-1400, y=y0 - 1400)
    inward = b.vmath("SCALE", b.vmath("NORMALIZE", b.combine(rest_nx, rest_ny, 0.0, x=-1200, y=y0 - 1400), x=-1000,
                                      y=y0 - 1400), scale=b.math("MULTIPLY", h, -0.02, x=-1000, y=y0 - 1550),
                     x=-800, y=y0 - 1400)
    rest_x, rest_y, _rest_z = b.split_xyz(rest, x=-1400, y=y0 - 1250)
    column = b.vmath("ADD", b.combine(rest_x, rest_y, b.math("ADD", cz, front, x=-1200, y=y0 - 1300), x=-1000,
                                      y=y0 - 1250), inward, x=-600, y=y0 - 1300)

    # (1.25: found on the strips only: a column of her side found her arm, which bursts off apart, at rest by it)
    strips_at_rest = b.delete(at_rest, b.compare("GREATER_THAN", loose_f, 0.5, x=-1200, y=y0 - 1900), "FACE",
                              x=-1000, y=y0 - 1900)

    def nearest(name, yy):
        n = b.node("GeometryNodeSampleNearestSurface", -800, yy, data_type="FLOAT_VECTOR")
        b.feed(n.inputs["Mesh"], strips_at_rest)
        b.feed(_enabled(n.inputs, "Value")[0], b.named_attribute(name, "FLOAT_VECTOR", x=-1000, y=yy - 150)[0])
        b.feed(n.inputs["Sample Position"], column)
        return _enabled(n.outputs, "Value")[0]

    curl_at = nearest("mmdd_posed", y0 - 1400)
    facing = b.vmath("NORMALIZE", nearest("mmdd_posed_normal", y0 - 1700), x=-600, y=y0 - 1700)
    up = b.switch("VECTOR", upper, turned((0.0, 0.0, 1.0), lower_frame, -1400, y0 - 2000),
                  turned((0.0, 0.0, 1.0), upper_frame, -1400, y0 - 2150), x=-1200, y=y0 - 2050)
    r = b.math("MULTIPLY", h, 0.02, x=-1000, y=y0 - 2300)
    chord = b.vmath("SUBTRACT", posed, curl_at, x=-600, y=y0 - 1900)
    flat = b.vmath("SUBTRACT", chord, b.vmath("SCALE", facing, scale=b.vmath("DOT_PRODUCT", chord, facing, x=-400,
                                                                               y=y0 - 2000), x=-200, y=y0 - 2000),
                   x=0, y=y0 - 1950)
    along = b.vmath("NORMALIZE", b.vmath("ADD", flat, b.vmath("SCALE", up, scale=r, x=0, y=y0 - 2150), x=200,
                                         y=y0 - 2050), x=400, y=y0 - 2050)
    # (1.25) a roll like a rolled-up carpet, layer on layer: the strip's top end at its core, the part just peeled its
    # outer layer, touching her at the curl. From the core outwards the radius grows a layer's thickness a turn:
    # R(x) = sqrt(r0^2 + 2 k x), x the length from the core, k = layer / 2 pi; a point at `lift` above the curl is
    # (peeled - lift) from the core, at angle (R_out - R) / k from where the roll touches her. (One radius for every
    # layer, as before, put them all on one circle: crumpled red lumps.)
    lift = b.math("MAXIMUM", b.math("SUBTRACT", rz, front, x=-1000, y=y0 - 2450), 0.0, x=-900, y=y0 - 2450)
    peeled_len = b.math("MAXIMUM", b.math("SUBTRACT", top, front, x=-1000, y=y0 - 2350), 0.0, x=-900, y=y0 - 2350)
    r0 = b.math("MULTIPLY", h, 0.008, x=-1000, y=y0 - 2550)
    k = b.math("MULTIPLY", h, 0.005 / 6.2832, x=-1000, y=y0 - 2650)  # (a layer: half a percent of her height)
    r0_sq = b.math("MULTIPLY", r0, r0, x=-800, y=y0 - 2550)
    two_k = b.math("MULTIPLY", k, 2.0, x=-800, y=y0 - 2650)
    r_out = b.math("SQRT", b.math("MULTIPLY_ADD", two_k, peeled_len, r0_sq, x=-700, y=y0 - 2350), x=-600, y=y0 - 2350)
    r_here = b.math("SQRT", b.math("MULTIPLY_ADD", two_k, b.math("MAXIMUM", b.math(
        "SUBTRACT", peeled_len, lift, x=-800, y=y0 - 2750), 0.0, x=-700, y=y0 - 2750), r0_sq, x=-600, y=y0 - 2700),
        x=-500, y=y0 - 2700)
    beta = b.math("DIVIDE", b.math("SUBTRACT", r_out, r_here, x=-400, y=y0 - 2500), b.math(
        "MAXIMUM", k, 1e-9, x=-400, y=y0 - 2650), x=-300, y=y0 - 2550)
    centre = b.vmath("ADD", curl_at, b.vmath("SCALE", facing, scale=r_out, x=-400, y=y0 - 1500), x=-200, y=y0 - 1450)
    rolled = b.vmath("ADD", centre, b.vmath("ADD", b.vmath("SCALE", facing, scale=b.math(
        "MULTIPLY", b.math("COSINE", beta, x=-200, y=y0 - 2600), b.math("MULTIPLY", r_here, -1.0, x=-200,
                                                                        y=y0 - 2750),
        x=0, y=y0 - 2650), x=200, y=y0 - 2600), b.vmath("SCALE", along, scale=b.math(
            "MULTIPLY", b.math("SINE", beta, x=-200, y=y0 - 2900), r_here, x=0, y=y0 - 2900), x=200, y=y0 - 2900),
        x=400, y=y0 - 2750), x=600, y=y0 - 1600)
    peeled = b.boolean("AND", b.compare("GREATER_THAN", rz, front, x=400, y=y0 - 2400),
                       b.compare("GREATER_THAN", tau, 0.0, x=400, y=y0 - 2550), x=600, y=y0 - 2450)
    strips = b.switch("VECTOR", peeled, pushed, rolled, x=800, y=y0)
    # once the curl reaches the bottom, the roll shrinks away out from her
    gone = b.map_range(b.math("SUBTRACT", t, b.math("ADD", t0, 0.55, x=600, y=y0 - 3100), x=800, y=y0 - 3100),
                       0.0, 0.12, x=1000, y=y0 - 3100)
    away = b.vmath("ADD", centre, b.vmath("SCALE", facing, scale=b.math("MULTIPLY", gone, b.math(
        "MULTIPLY", h, 0.08, x=800, y=y0 - 3400), x=1000, y=y0 - 3400), x=1200, y=y0 - 3300), x=1400, y=y0 - 3200)
    strips = b.vmath("ADD", away, b.vmath("SCALE", b.vmath("SUBTRACT", strips, centre, x=1200, y=y0 - 2900),
                                          scale=b.math("SUBTRACT", 1.0, gone, x=1200, y=y0 - 3050), x=1400,
                                          y=y0 - 2900), x=1600, y=y0)
    # (a point is loose where its faces are: they are all of one piece; each loose piece shrinks to its own middle,
    # the strips' points kept out of it)
    loose = b.compare("GREATER_THAN", b.on_domain(loose_f, "POINT", x=1000, y=y0 + 300), 0.5, x=1200, y=y0 + 300)
    burst = shrunk(hang(pushed, b.map_range(t, 0.0, 0.3, x=1000, y=y0 + 500), 1200, y0 + 500),
                   b.math("MULTIPLY", loose, b.math("ADD", b.math("ADD", b.compare("GREATER_THAN", side, 0.0, x=1400,
                                                                                   y=y0 + 700), 1.0, x=1500,
                                                                 y=y0 + 700),
                                                    b.math("MULTIPLY", collar, 2.0, x=1400, y=y0 + 850), x=1600,
                                                    y=y0 + 700), x=1700, y=y0 + 700),
                   b.map_range(t, 0.1, 0.3, x=1600, y=y0 + 850, smooth=True), 1800, y0 + 500)
    strips = b.switch("VECTOR", loose, strips, burst, x=2000, y=y0)

    def smoothed(geometry, amount, iterations, x, y):
        """`geometry` with its positions blurred (Blur Attribute) as much as `amount` 0 .. 1 says."""
        here_ = b.node("GeometryNodeInputPosition", x - 200, y - 450).outputs[0]
        blur = b.node("GeometryNodeBlurAttribute", x, y - 300, data_type="FLOAT_VECTOR")
        b.feed(_enabled(blur.inputs, "Value")[0], here_)
        blur.inputs["Iterations"].default_value = iterations
        to = b.vmath("ADD", here_, b.vmath("SCALE", b.vmath("SUBTRACT", _enabled(blur.outputs, "Value")[0], here_,
                                                            x=x + 200, y=y - 300), scale=amount, x=x + 400,
                                           y=y - 300), x=x + 600, y=y - 300)
        return b.set_position(geometry, position=to, x=x + 800, y=y)

    # --- INFLATE: its seams welded, swollen out along its normals and smoothed out (the wrinkles gone) in a long
    # breath and two jerks, trembling; popped at PEEL_POP into rubber scraps (the cells of a Voronoi of where they
    # are at rest, cut apart) flying out from her middle and shrinking away, and confetti fluttering down
    y0 = -11000
    welded = b.node("GeometryNodeMergeByDistance", -1800, y0)
    b.feed(welded.inputs["Geometry"], b.set_position(b.store(cloth, "mmdd_from", pushed, "FLOAT_VECTOR", x=-2200,
                                                             y=y0), position=pushed, x=-2000, y=y0))
    b.feed(welded.inputs["Distance"], b.math("MULTIPLY", h, 0.0001, x=-2000, y=y0 - 200))  # (its seams only: the
    # mesh may be finer than a few millimetres)
    swell = b.math("MULTIPLY_ADD", b.map_range(t, 0.0, 0.45, x=-2000, y=y0 - 400, smooth=True), 0.7, b.math(
        "MULTIPLY", b.math("ADD", b.map_range(t, 0.5, 0.57, x=-2000, y=y0 - 550, smooth=True),
                           b.map_range(t, 0.64, 0.71, x=-2000, y=y0 - 700, smooth=True), x=-1800, y=y0 - 600),
        0.15, x=-1600, y=y0 - 600), x=-1400, y=y0 - 450)
    tremble = b.math("MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY", t, 90.0, x=-1800, y=y0 - 850), x=-1600,
                                            y=y0 - 850),
                     b.math("MULTIPLY", b.map_range(t, 0.55, PEEL_POP, x=-1800, y=y0 - 1000), 0.05, x=-1600,
                            y=y0 - 1000), 1.0, x=-1400, y=y0 - 900)
    smooth_ = smoothed(no_wires(welded.outputs["Geometry"], -1700, y0 + 300), swell, 20, -1400, y0)
    puffed = b.set_position(smooth_, offset=b.vmath("SCALE", normal, scale=b.math("MULTIPLY", b.math(
        "MULTIPLY", swell, tremble, x=-800, y=y0 - 700), b.math("MULTIPLY", h, 0.11, x=-800, y=y0 - 850), x=-600,
        y=y0 - 750), x=-400, y=y0 - 600), x=-400, y=y0)
    bx, by, bz = b.split_xyz(b.node("GeometryNodeInputPosition", 400, y0 - 900).outputs[0], x=600, y=y0 - 900)
    floored = b.set_position(smoothed(puffed, swell, 10, -200, y0), position=b.combine(
        bx, by, b.math("MAXIMUM", bz, 0.0, x=800, y=y0 - 1000), x=1000, y=y0 - 900), x=800, y=y0)  # (on the floor)
    balloon = b.store(floored, "mmdd_gloss", swell, x=1000, y=y0)
    # the pop: cut into the cells, each flying out from her middle (and a little up), falling, shrinking away
    yp = y0 - 1600
    cells = b.node("ShaderNodeTexVoronoi", -1200, yp)
    b.feed(cells.inputs["Vector"], b.on_domain(rest, "FACE", "FLOAT_VECTOR", x=-1400, y=yp))
    b.feed(cells.inputs["Scale"], b.math("DIVIDE", 13.0, h, x=-1400, y=yp - 200))
    cell_r, _cell_g, _cell_b = b.split_xyz(cells.outputs["Color"], x=-1000, y=yp)
    cell = b.on_domain(b.math("FLOOR", b.math("MULTIPLY", cell_r, 997.0, x=-800, y=yp), x=-600, y=yp), "FACE",
                       x=-400, y=yp)
    cell_mean = b.on_domain(cell, "EDGE", x=-200, y=yp - 200)
    cell_spread = b.math("SUBTRACT", b.on_domain(b.on_domain(b.math("MULTIPLY", cell, cell, x=-400, y=yp - 400),
                                                             "FACE", x=-200, y=yp - 400), "EDGE", x=0, y=yp - 400),
                         b.math("MULTIPLY", cell_mean, cell_mean, x=0, y=yp - 200), x=200, y=yp - 300)
    scraps = b.node("GeometryNodeSplitEdges", 1000, y0)
    b.feed(scraps.inputs["Mesh"], balloon)
    b.feed(scraps.inputs["Selection"], b.compare("GREATER_THAN", cell_spread, 0.1, x=400, y=yp - 300))
    scrap = b.math("ROUND", b.on_domain(cell, "POINT", x=400, y=yp - 600), x=600, y=yp - 600)  # (1.25: as the
    # strips' ids; or a scrap's points fall into two groups and two kicks, and it tears across)
    pop = b.map_range(t, PEEL_POP, 1.0, x=600, y=yp - 800)
    here = b.node("GeometryNodeInputPosition", 600, yp - 1000).outputs[0]
    middle = b.vmath("SCALE", b.accumulate(here, scrap, data_type="FLOAT_VECTOR", x=800, y=yp - 1000),
                     scale=b.math("DIVIDE", 1.0, b.math("MAXIMUM", b.accumulate(1.0, scrap, x=800, y=yp - 1200), 1.0,
                                                        x=1000, y=yp - 1200), x=1200, y=yp - 1200),
                     x=1400, y=yp - 1000)
    waist = placed(gi.outputs["Centre"], lower_frame, 800, yp - 1500)
    out_ = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("SUBTRACT", middle, waist, x=1600, y=yp - 1300),
                                        b.combine(0.0, 0.0, b.math("MULTIPLY", h, 0.12, x=1400, y=yp - 1600),
                                                  x=1600, y=yp - 1600), x=1800, y=yp - 1400), x=2000, y=yp - 1400)
    kick, _kc = b.white_noise(b.combine(scrap, gi.outputs["Seed"], 0.61, x=1600, y=yp - 1800), x=1800,
                              y=yp - 1800)
    flown = b.vmath("ADD", b.vmath("SCALE", out_, scale=b.math("MULTIPLY", pop, b.math(
        "MULTIPLY", h, b.math("MULTIPLY_ADD", kick, 0.3, 0.35, x=2000, y=yp - 1800), x=2200, y=yp - 1800),
        x=2400, y=yp - 1700), x=2600, y=yp - 1500),
                    b.combine(0.0, 0.0, b.math("MULTIPLY", b.math("MULTIPLY", pop, pop, x=2200, y=yp - 2000),
                                               b.math("MULTIPLY", h, -0.45, x=2200, y=yp - 2150), x=2400,
                                               y=yp - 2000), x=2600, y=yp - 2000), x=2800, y=yp - 1600)
    left_ = b.math("SUBTRACT", 1.0, b.map_range(pop, 0.15, 1.0, x=2600, y=yp - 2300, smooth=True), x=2800,
                   y=yp - 2300)
    popped = b.set_position(unshared(scraps.outputs["Mesh"], cell, 800, yp - 2400), position=b.vmath(
        "ADD", b.vmath("ADD", middle, flown, x=3000, y=yp - 1300),
        b.vmath("SCALE", b.vmath("SUBTRACT", here, middle, x=2800, y=yp - 1100), scale=left_, x=3000, y=yp - 1100),
        x=3200, y=yp - 1200), x=3200, y=y0)
    # the confetti: from a few hundred of its points (picked by where they are at rest), flung out along its normals,
    # slowed by the air, fluttering down, spinning, fading at the end (the confetti material's mmdd_age)
    yc = y0 - 4400
    sized = b.node("GeometryNodeAttributeDomainSize", 0, yc - 300, component="MESH")
    b.feed(sized.inputs["Geometry"], balloon)
    lucky, _lc = b.white_noise(b.vmath("SCALE", rest, scale=b.math("DIVIDE", 89.0, h, x=-400, y=yc - 600),
                                       x=-200, y=yc - 600), x=0, y=yc - 600)
    life = b.map_range(t, PEEL_POP, PEEL_POP + 0.85, x=0, y=yc - 800)
    sprinkled = b.node("GeometryNodeMeshToPoints", 400, yc)
    b.feed(sprinkled.inputs["Mesh"], b.store(balloon, "mmdd_n", normal, "FLOAT_VECTOR", x=200, y=yc))
    b.feed(sprinkled.inputs["Selection"], b.boolean("AND", b.compare("LESS_THAN", lucky, b.math(
        "DIVIDE", 320.0, b.math("MAXIMUM", sized.outputs["Point Count"], 1.0, x=200, y=yc - 300), x=200,
        y=yc - 450), x=400, y=yc - 500), b.compare("GREATER_EQUAL", t, PEEL_POP, x=200, y=yc - 800), x=400,
        y=yc - 700))
    r_, spin = b.white_noise(b.vmath("SCALE", rest, scale=b.math("DIVIDE", 71.0, h, x=200, y=yc - 1100), x=400,
                                     y=yc - 1100), x=600, y=yc - 1100)
    way_ = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("ADD", b.named_attribute("mmdd_n", "FLOAT_VECTOR", x=600,
                                                                                y=yc - 1300)[0],
                                                       b.vmath("SCALE", b.vmath("SUBTRACT", spin, (0.5, 0.5, 0.5),
                                                                                x=800, y=yc - 1450), scale=1.4,
                                                               x=1000, y=yc - 1450), x=1200, y=yc - 1350),
                                        (0.0, 0.0, 0.5), x=1400, y=yc - 1350), x=1600, y=yc - 1350)
    eased = b.math("SUBTRACT", 1.0, b.math("POWER", b.math("SUBTRACT", 1.0, life, x=800, y=yc - 1650), 3.0, x=1000,
                                           y=yc - 1650), x=1200, y=yc - 1650)
    flutter = b.combine(b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY_ADD", life, 19.0, b.math(
        "MULTIPLY", r_, 40.0, x=1000, y=yc - 1900), x=1200, y=yc - 1850), x=1400, y=yc - 1850), b.math(
        "MULTIPLY", b.math("MULTIPLY", h, 0.03, x=1200, y=yc - 2000), life, x=1400, y=yc - 2000), x=1600,
        y=yc - 1900),
                        b.math("MULTIPLY", b.math("COSINE", b.math("MULTIPLY_ADD", life, 15.0, b.math(
                            "MULTIPLY", r_, 30.0, x=1000, y=yc - 2200), x=1200, y=yc - 2150), x=1400, y=yc - 2150),
                               b.math("MULTIPLY", b.math("MULTIPLY", h, 0.03, x=1200, y=yc - 2300), life, x=1400,
                                      y=yc - 2300), x=1600, y=yc - 2200),
                        b.math("MULTIPLY", b.math("MULTIPLY", life, life, x=1400, y=yc - 2450), b.math(
                            "MULTIPLY", h, -0.3, x=1400, y=yc - 2600), x=1600, y=yc - 2500), x=1800, y=yc - 2200)
    thrown = b.set_position(b.store(sprinkled.outputs["Points"], "mmdd_r", r_, x=600, y=yc), offset=b.vmath(
        "ADD", b.vmath("SCALE", way_, scale=b.math("MULTIPLY", eased, b.math("MULTIPLY", h, b.math(
            "MULTIPLY_ADD", r_, 0.4, 0.3, x=1400, y=yc - 1550), x=1600, y=yc - 1550), x=1800, y=yc - 1550),
                       x=2000, y=yc - 1400), flutter, x=2200, y=yc - 1500), x=2200, y=yc)
    bit = b.node("GeometryNodeMeshGrid", 2000, yc + 300)
    b.feed(bit.inputs["Size X"], b.math("MULTIPLY", h, 0.024, x=1800, y=yc + 300))
    b.feed(bit.inputs["Size Y"], b.math("MULTIPLY", h, 0.012, x=1800, y=yc + 150))
    bit.inputs["Vertices X"].default_value = 2
    bit.inputs["Vertices Y"].default_value = 2
    bits = b.node("GeometryNodeInstanceOnPoints", 2400, yc)
    b.feed(bits.inputs["Points"], thrown)
    b.feed(bits.inputs["Instance"], bit.outputs["Mesh"])
    b.feed(bits.inputs["Rotation"], b.vmath("ADD", b.vmath("SCALE", spin, scale=6.2832, x=2000, y=yc - 2700),
                                            b.vmath("SCALE", (11.0, 7.0, 5.0), scale=life, x=2000, y=yc - 2850),
                                            x=2200, y=yc - 2750))
    confetti = b.node("GeometryNodeRealizeInstances", 2600, yc)
    b.feed(confetti.inputs["Geometry"], bits.outputs["Instances"])
    dressed_bits = b.node("GeometryNodeSetMaterial", 3000, yc)
    b.feed(dressed_bits.inputs["Geometry"], b.store(confetti.outputs["Geometry"], "mmdd_age", life, x=2800, y=yc))
    b.feed(dressed_bits.inputs["Material"], gi.outputs["Confetti Material"])
    inflate = b.switch("GEOMETRY", b.compare("GREATER_THAN", t, PEEL_POP, x=3200, y=y0 + 200), balloon,
                       b.join([popped, dressed_bits.outputs["Geometry"]], x=3400, y=y0 - 200), x=3600, y=y0)

    # --- MELT: slumping to the floor like wax, some columns ahead (dripping), the sleeves dropping; spreading into
    # a pool round her feet (the higher it was the further out), smoothed out; the pool shrinking back under her
    y0 = -17500
    melt = b.map_range(t, 0.0, 1.0, x=-2000, y=y0 - 200, smooth=True)
    px, py, pz = b.split_xyz(pushed, x=-2000, y=y0 - 400)
    floor_ = b.math("MULTIPLY", h, 0.003, x=-2000, y=y0 - 600)
    drips = b.node("ShaderNodeTexNoise", -2000, y0 - 800)
    b.feed(drips.inputs["Vector"], b.combine(rx, ry, 0.0, x=-2200, y=y0 - 800))
    b.feed(drips.inputs["Scale"], b.math("DIVIDE", 16.0, h, x=-2200, y=y0 - 950))
    drip = b.map_range(drips.outputs["Fac"], 0.52, 0.66, x=-1800, y=y0 - 800, smooth=True)
    sink = b.math("POWER", b.math("SUBTRACT", 1.0, melt, x=-1600, y=y0 - 600),
                  b.math("MULTIPLY_ADD", drip, 2.5, 1.0, x=-1600, y=y0 - 800), x=-1400, y=y0 - 700)
    above = b.math("MAXIMUM", b.math("SUBTRACT", pz, floor_, x=-1600, y=y0 - 400), 0.0, x=-1400, y=y0 - 400)
    low = b.math("MULTIPLY_ADD", above, sink, floor_, x=-1200, y=y0 - 500)
    # (the sleeves drop off her arms instead, falling to the floor)
    fallen = b.math("MAXIMUM", b.math("SUBTRACT", pz, b.math("MULTIPLY", b.math("POWER", b.map_range(
        t, 0.0, 0.6, x=-1600, y=y0 - 1000), 2.0, x=-1400, y=y0 - 1000), b.math("MULTIPLY", h, 1.4, x=-1400,
                                                                                y=y0 - 1150), x=-1200, y=y0 - 1050),
                                      x=-1000, y=y0 - 1000), floor_, x=-800, y=y0 - 1000)
    low = b.switch("FLOAT", arm, low, fallen, x=-800, y=y0 - 500)
    waist = placed(gi.outputs["Centre"], lower_frame, -1600, y0 - 1400)
    wx, wy, _wz = b.split_xyz(waist, x=-1200, y=y0 - 1400)
    outward = b.vmath("NORMALIZE", b.combine(b.math("SUBTRACT", px, wx, x=-1000, y=y0 - 1300),
                                             b.math("SUBTRACT", py, wy, x=-1000, y=y0 - 1450), 0.0, x=-800,
                                             y=y0 - 1350), x=-600, y=y0 - 1350)
    reach = b.math("MULTIPLY", b.math("MULTIPLY", melt, melt, x=-800, y=y0 - 1600), b.math("MULTIPLY", b.math(
        "DIVIDE", b.math("ADD", rz, cz, x=-1200, y=y0 - 1750), h, x=-1000, y=y0 - 1750, clamp=True), b.math(
        "MULTIPLY", h, 0.3, x=-1000, y=y0 - 1900), x=-800, y=y0 - 1800), x=-600, y=y0 - 1700)
    ox, oy, _oz = b.split_xyz(b.vmath("SCALE", outward, scale=reach, x=-400, y=y0 - 1500), x=-200, y=y0 - 1500)
    slumped = b.set_position(b.store(cloth, "mmdd_from", pushed, "FLOAT_VECTOR", x=-200, y=y0), position=b.combine(
        b.math("ADD", px, ox, x=0, y=y0 - 1300), b.math("ADD", py, oy, x=0, y=y0 - 1450), low, x=200, y=y0 - 1300),
        x=400, y=y0)
    waxy = smoothed(slumped, melt, 10, 600, y0)
    gather = b.map_range(t, 1.0, 1.4, x=1200, y=y0 - 400, smooth=True)
    under = b.combine(wx, wy, floor_, x=1200, y=y0 - 600)
    here_m = b.node("GeometryNodeInputPosition", 1200, y0 - 800).outputs[0]
    melted = b.store(b.set_position(waxy, position=b.vmath("ADD", under, b.vmath("SCALE", b.vmath(
        "SUBTRACT", here_m, under, x=1400, y=y0 - 700), scale=b.math("SUBTRACT", 1.0, gather, x=1400, y=y0 - 500),
        x=1600, y=y0 - 600), x=1800, y=y0 - 600), x=1800, y=y0), "mmdd_gloss", melt, x=2000, y=y0)

    # --- SHATTER (1.23, 碎开再熔合: Ne Zha reborn in the cauldron): cut into big chunks, the cells of one Voronoi of
    # where it is at rest in cells from Cell Origin (the old outfit's twins and the new one's are cut alike), its cracks
    # glowing; each chunk drifts out from her (along its own facing and away from her middle) and hangs there turning a
    # little; at its moment (the top first) the old chunk is gone and the new outfit's chunk of that cell is there
    # instead, which slams back onto her by PEEL_LAND, its seams glowing and cooling. A glowing core shows between them.
    y0 = -21000
    cell_size = b.math("MAXIMUM", gi.outputs["Cell Size"], 1e-5, x=-2800, y=y0 - 300)
    tall = b.math("MULTIPLY", cell_size, gi.outputs["Chunks"], x=-2600, y=y0 - 450)  # (her height)
    cc = b.vmath("SCALE", b.vmath("SUBTRACT", rest, gi.outputs["Cell Origin"], x=-2800, y=y0 - 150),
                 scale=b.math("DIVIDE", 1.0, cell_size, x=-2600, y=y0 - 300), x=-2400, y=y0 - 150)
    hot = b.store(cloth, ATTR_CELL_CO, cc, "FLOAT_VECTOR", x=-2200, y=y0)
    lumps = b.node("ShaderNodeTexVoronoi", -2000, y0 - 600)
    b.feed(lumps.inputs["Vector"], b.on_domain(cc, "FACE", "FLOAT_VECTOR", x=-2200, y=y0 - 600))
    lumps.inputs["Scale"].default_value = 1.0
    lr, lg, lb = b.split_xyz(lumps.outputs["Color"], x=-1800, y=y0 - 600)
    _lx, _ly, lz = b.split_xyz(lumps.outputs["Position"], x=-1800, y=y0 - 800)
    k1 = b.math("FLOOR", b.math("MULTIPLY", lr, 997.0, x=-1600, y=y0 - 500), x=-1400, y=y0 - 500)
    k1_f = b.on_domain(k1, "FACE", x=-1200, y=y0 - 500)
    key_f = b.on_domain(b.math("MULTIPLY_ADD", b.math("FLOOR", b.math("MULTIPLY", lg, 31.0, x=-1600, y=y0 - 650),
                                                      x=-1400, y=y0 - 650), 997.0, k1, x=-1200, y=y0 - 650),
                        "FACE", x=-1000, y=y0 - 650)
    per_face = [b.on_domain(v, "FACE", x=-1200, y=y0 - 800 - 150 * i) for i, v in enumerate((lr, lg, lb, lz))]
    # cut between the chunks (an edge between two of them: the ids of its faces differ)
    k1_mean = b.on_domain(k1_f, "EDGE", x=-1000, y=y0 - 1500)
    k1_spread = b.math("SUBTRACT", b.on_domain(b.on_domain(b.math("MULTIPLY", k1_f, k1_f, x=-1200, y=y0 - 1650),
                                                           "FACE", x=-1000, y=y0 - 1650), "EDGE", x=-800, y=y0 - 1650),
                       b.math("MULTIPLY", k1_mean, k1_mean, x=-800, y=y0 - 1500), x=-600, y=y0 - 1550)
    split = b.node("GeometryNodeSplitEdges", -400, y0)
    b.feed(split.inputs["Mesh"], b.store(hot, "mmdd_from", pushed, "FLOAT_VECTOR", x=-1000, y=y0))
    b.feed(split.inputs["Selection"], b.compare("GREATER_THAN", k1_spread, 0.1, x=-400, y=y0 - 1550))
    # (each point now in faces of one chunk only: the chunk's values are its faces')
    chunk = b.math("ROUND", b.on_domain(key_f, "POINT", x=-200, y=y0 - 650), x=0, y=y0 - 650)
    sr, sg, sb, sz = (b.on_domain(v, "POINT", x=-200, y=y0 - 800 - 150 * i) for i, v in enumerate(per_face))
    here_s = b.node("GeometryNodeInputPosition", -200, y0 - 1500).outputs[0]
    many = b.math("MAXIMUM", b.accumulate(1.0, chunk, x=0, y=y0 - 1700), 1.0, x=200, y=y0 - 1700)
    pivot = b.vmath("SCALE", b.accumulate(here_s, chunk, data_type="FLOAT_VECTOR", x=0, y=y0 - 1500),
                    scale=b.math("DIVIDE", 1.0, many, x=400, y=y0 - 1700), x=600, y=y0 - 1500)
    facing_s = b.vmath("NORMALIZE", b.accumulate(normal, chunk, data_type="FLOAT_VECTOR", x=0, y=y0 - 1900),
                       x=200, y=y0 - 1900)
    waist_s = placed(gi.outputs["Centre"], lower_frame, 200, y0 - 2100)
    wsx, wsy, _wsz = b.split_xyz(waist_s, x=600, y=y0 - 2100)
    psx, psy, _psz = b.split_xyz(pivot, x=800, y=y0 - 1500)
    away_s = b.vmath("NORMALIZE", b.combine(b.math("SUBTRACT", psx, wsx, x=1000, y=y0 - 2000),
                                            b.math("SUBTRACT", psy, wsy, x=1000, y=y0 - 2150), 0.0, x=1200,
                                            y=y0 - 2050), x=1400, y=y0 - 2050)
    way_s = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("ADD", facing_s, b.vmath("SCALE", away_s, scale=0.2, x=1600,
                                                                                y=y0 - 2050), x=1800, y=y0 - 1950),
                                         (0.0, 0.0, 0.1), x=2000, y=y0 - 1950), x=2200, y=y0 - 1950)
    # its moments: drifting out from 0.12 .. 0.2 (by chance) till 0.42; changed over from 0.47 (her head) to 0.55
    # (her feet); back on her at PEEL_LAND, ever faster
    zn = b.math("ADD", 0.5, b.math("DIVIDE", sz, b.math("MAXIMUM", gi.outputs["Chunks"], 1.0, x=-200, y=y0 - 2400),
                                   x=0, y=y0 - 2350), x=200, y=y0 - 2350, clamp=True)
    swap = b.math("MULTIPLY_ADD", b.math("SUBTRACT", 1.0, zn, x=400, y=y0 - 2350), 0.08, 0.47, x=600, y=y0 - 2350)
    drift = b.map_range(t, b.math("MULTIPLY_ADD", sb, 0.08, 0.12, x=400, y=y0 - 2550), 0.42, x=600, y=y0 - 2550,
                        smooth=True)
    back_ = b.map_range(t, swap, PEEL_LAND, x=800, y=y0 - 2500)
    slam = b.math("SUBTRACT", 1.0, b.math("POWER", back_, 3.0, x=1000, y=y0 - 2500), x=1200, y=y0 - 2500)
    amount = b.switch("FLOAT", gi.outputs["Incoming"], drift, slam, x=1400, y=y0 - 2500)
    bob = b.math("MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY_ADD", t, 13.0, b.math("MULTIPLY", sg, 6.2832, x=1000,
                                                                                     y=y0 - 2800), x=1200,
                                                       y=y0 - 2750), x=1400, y=y0 - 2750), 0.05, 1.0, x=1600,
                     y=y0 - 2750)
    reach_s = b.math("MULTIPLY", b.math("MULTIPLY", tall, b.math("MULTIPLY_ADD", sg, 0.05, 0.05, x=1400, y=y0 - 2950),
                                        x=1600, y=y0 - 2950), b.math("MULTIPLY", amount, bob, x=1800, y=y0 - 2650),
                       x=2000, y=y0 - 2800)
    tilt = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", way_s, b.combine(
        b.math("ADD", sr, -0.2, x=2000, y=y0 - 3100), b.math("ADD", sg, -0.7, x=2000, y=y0 - 3250),
        b.math("ADD", sb, -0.4, x=2000, y=y0 - 3400), x=2200, y=y0 - 3250), x=2400, y=y0 - 3150), x=2600, y=y0 - 3150)
    turn_s = b.math("MULTIPLY", amount, b.math("MULTIPLY_ADD", sb, 0.3, 0.12, x=2400, y=y0 - 3400), x=2600,
                    y=y0 - 3400)
    moved_s = b.vmath("ADD", b.rotate(pushed, pivot, tilt, turn_s, x=2800, y=y0 - 1500),
                      b.vmath("SCALE", way_s, scale=reach_s, x=2800, y=y0 - 2000), x=3000, y=y0 - 1700)
    # how hot: the old chunks' cracks glow up at first; the new chunks flash as they come and as they land, then cool
    hot_old = b.math("MULTIPLY", b.map_range(t, 0.0, 0.16, x=1400, y=y0 - 3700, smooth=True), b.math(
        "MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY_ADD", t, 31.0, b.math("MULTIPLY", sr, 6.2832, x=1000,
                                                                              y=y0 - 3900), x=1200, y=y0 - 3850),
                               x=1400, y=y0 - 3850), 0.15, 0.85, x=1600, y=y0 - 3850), x=1800, y=y0 - 3700)
    cooled = b.math("SUBTRACT", 1.0, b.map_range(t, PEEL_LAND + 0.02, 1.0, x=1400, y=y0 - 4100, smooth=True),
                    x=1600, y=y0 - 4100)
    came = b.math("SUBTRACT", 1.0, b.map_range(t, swap, b.math("ADD", swap, 0.06, x=1200, y=y0 - 4300), x=1400,
                                               y=y0 - 4250, smooth=True), x=1600, y=y0 - 4250)
    landed = b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("DIVIDE", b.math("ABSOLUTE", b.math(
        "SUBTRACT", t, PEEL_LAND, x=1000, y=y0 - 4450), x=1200, y=y0 - 4450), 0.04, x=1400, y=y0 - 4450), x=1600,
        y=y0 - 4450), 0.0, x=1800, y=y0 - 4450)
    hot_new = b.math("ADD", b.math("MULTIPLY_ADD", came, 0.7, cooled, x=1800, y=y0 - 4200),
                     b.math("MULTIPLY", landed, 0.6, x=2000, y=y0 - 4450), x=2200, y=y0 - 4300)
    heat = b.switch("FLOAT", gi.outputs["Incoming"], hot_old, hot_new, x=2400, y=y0 - 3900)
    flown_s = b.set_position(b.store(unshared(split.outputs["Mesh"], k1_f, -400, y0 - 2300), ATTR_HEAT, heat,
                                     x=2800, y=y0), position=moved_s,
                             x=3200, y=y0)
    # (an old chunk is gone from its moment on; a new one is there from then)
    shattered = b.delete(flown_s, b.boolean("XOR", b.compare("GREATER_EQUAL", t, swap, x=3200, y=y0 - 2400),
                                            gi.outputs["Incoming"], x=3400, y=y0 - 2400), "POINT", x=3600, y=y0)
    # the glowing core: where the old outfit is (a hair out, under the chunks: in, a tight suit's would be inside
    # her), hotter as the chunks drift off, flaring as they change
    core_heat = b.math("ADD", b.map_range(t, 0.1, 0.3, x=-1000, y=y0 - 5000, smooth=True), b.math(
        "MULTIPLY", b.math("MULTIPLY", b.map_range(t, 0.42, 0.48, x=-1000, y=y0 - 5150, smooth=True), b.math(
            "SUBTRACT", 1.0, b.map_range(t, 0.5, 0.62, x=-1000, y=y0 - 5300, smooth=True), x=-800, y=y0 - 5300),
                    x=-600, y=y0 - 5200), 0.8, x=-400, y=y0 - 5200), x=-200, y=y0 - 5100)
    # (cooling and fading as the new chunks come back: where the new outfit does not cover her it is gone by then)
    core_heat = b.math("MULTIPLY", core_heat, b.math("SUBTRACT", 1.0, b.map_range(
        t, 0.6, PEEL_LAND - 0.01, x=-400, y=y0 - 5450, smooth=True), x=-200, y=y0 - 5450), x=0, y=y0 - 5300)
    core_geo = b.set_position(b.store(hot, ATTR_HEAT, core_heat, x=0, y=y0 - 4800), offset=b.vmath(
        "SCALE", normal, scale=b.math("MULTIPLY", tall, 0.0012, x=0, y=y0 - 5300), x=200, y=y0 - 5200), x=400,
        y=y0 - 4800)
    core_dressed = b.node("GeometryNodeSetMaterial", 600, y0 - 4800)
    b.feed(core_dressed.inputs["Geometry"], core_geo)
    b.feed(core_dressed.inputs["Material"], gi.outputs["Core Material"])
    core_on = b.boolean("AND", b.boolean("AND", b.boolean("NOT", gi.outputs["Incoming"], x=400, y=y0 - 5400),
                                         b.compare("GREATER_EQUAL", t, 0.1, x=400, y=y0 - 5550), x=600, y=y0 - 5450),
                        b.boolean("AND", b.compare("LESS_THAN", t, PEEL_LAND, x=600, y=y0 - 5700),
                                  b.compare("EQUAL", style, 6.0, x=600, y=y0 - 5850), x=800, y=y0 - 5750),
                        x=1000, y=y0 - 5550)
    core = b.switch("GEOMETRY", core_on, None, core_dressed.outputs["Geometry"], x=1200, y=y0 - 4800)

    # the style's positions (only the one picked is worked out), and nothing outside the tearing; each point keeps
    # where it was on her (for the threads)
    def picked(positions, x, y, base=None):
        kept = b.store(cloth if base is None else base, "mmdd_from", pushed, "FLOAT_VECTOR", x=x - 200, y=y)
        return b.set_position(kept, position=positions, x=x, y=y)

    shaped = picked(rip, 2000, 600)
    for k, positions, yy in ((1, flip, -2800), (2, yank, -5000), (3, strips, -7000)):
        moved = picked(positions, 2000, yy, strip_base if k == 3 else None)
        shaped = b.switch("GEOMETRY", b.compare("EQUAL", style, float(k), x=2000, y=yy + 200), shaped, moved,
                          x=2200, y=yy)
    for k, made, yy in ((4, inflate, -11000), (5, melted, -17500), (6, shattered, -21000)):  # (these keep where
        # they were themselves)
        shaped = b.switch("GEOMETRY", b.compare("EQUAL", style, float(k), x=3800, y=yy + 200), shaped, made,
                          x=4000, y=yy)
    # --- the threads: from a few of its points (picked by where they are at rest) back to where they were on her
    tx, ty = 2600, -9000
    pick, _pc = b.white_noise(b.vmath("SCALE", rest, scale=b.math("DIVIDE", 97.0, h, x=tx - 600, y=ty - 200),
                                      x=tx - 400, y=ty - 200), x=tx - 200, y=ty - 200)
    m2p = b.node("GeometryNodeMeshToPoints", tx, ty)
    b.feed(m2p.inputs["Mesh"], shaped)
    b.feed(m2p.inputs["Selection"], b.compare("LESS_THAN", pick, b.math("MULTIPLY", b.math(
        "MULTIPLY", gi.outputs["Threads"], 0.004, x=tx - 400, y=ty - 400), b.compare("GREATER_THAN", t, 0.0, x=tx - 400,
                                                                                    y=ty - 550),
        x=tx - 200, y=ty - 400), x=tx, y=ty - 300))
    came_from = b.named_attribute("mmdd_from", "FLOAT_VECTOR", x=tx, y=ty - 500)[0]
    way = b.vmath("SUBTRACT", b.node("GeometryNodeInputPosition", tx, ty - 650).outputs[0], came_from, x=tx + 200,
                  y=ty - 550)
    ends = b.set_position(b.store(m2p.outputs["Points"], "mmdd_way", way, "FLOAT_VECTOR", x=tx + 400, y=ty),
                          position=came_from, x=tx + 600, y=ty)
    line = b.node("GeometryNodeCurvePrimitiveLine", tx + 400, ty - 300)
    line.inputs["End"].default_value = (0.0, 0.0, 1.0)
    dense = b.node("GeometryNodeResampleCurve", tx + 600, ty - 300)
    b.feed(dense.inputs["Curve"], line.outputs["Curve"])
    dense.inputs["Count"].default_value = 8
    stored_way = b.named_attribute("mmdd_way", "FLOAT_VECTOR", x=tx + 600, y=ty - 600)[0]
    span = b.vmath("LENGTH", stored_way, x=tx + 800, y=ty - 600)
    align = b.node("FunctionNodeAlignEulerToVector", tx + 800, ty - 450, axis="Z")
    b.feed(align.inputs["Vector"], stored_way)
    strands = b.node("GeometryNodeInstanceOnPoints", tx + 1000, ty)
    b.feed(strands.inputs["Points"], ends)
    b.feed(strands.inputs["Instance"], dense.outputs["Curve"])
    b.feed(strands.inputs["Rotation"], align.outputs[0])
    b.feed(strands.inputs["Scale"], b.combine(1.0, 1.0, b.math("MAXIMUM", span, 1e-5, x=tx + 1000, y=ty - 600),
                                             x=tx + 1000, y=ty - 450))
    real = b.node("GeometryNodeRealizeInstances", tx + 1200, ty)
    b.feed(real.inputs["Geometry"], strands.outputs["Instances"])
    u = b.node("GeometryNodeSplineParameter", tx + 1200, ty - 300).outputs["Factor"]
    reach = b.math("MULTIPLY", h, 0.25, x=tx + 1200, y=ty - 450)
    length = b.vmath("LENGTH", stored_way, x=tx + 1200, y=ty - 600)
    arc = b.math("SINE", b.math("MULTIPLY", u, 3.1416, x=tx + 1400, y=ty - 300), x=tx + 1600, y=ty - 300)
    sagged = b.set_position(real.outputs["Geometry"], offset=b.combine(0.0, 0.0, b.math(
        "MULTIPLY", b.math("MULTIPLY", arc, length, x=tx + 1600, y=ty - 450), -0.12, x=tx + 1800, y=ty - 450),
        x=tx + 2000, y=ty - 400), x=tx + 2000, y=ty)
    # thinner in the middle and the further it stretches; gone past the reach
    thick = b.math("MULTIPLY", b.math("MULTIPLY", h, 0.0026, x=tx + 1800, y=ty - 700), b.math(
        "SUBTRACT", 1.0, b.map_range(length, b.math("MULTIPLY", reach, 0.5, x=tx + 1600, y=ty - 850), reach,
                                     x=tx + 1800, y=ty - 850, smooth=True), x=tx + 2000, y=ty - 850),
        x=tx + 2200, y=ty - 750)
    thick = b.math("MULTIPLY", thick, b.math("MULTIPLY_ADD", b.math("ABSOLUTE", b.math(
        "MULTIPLY_ADD", u, 2.0, -1.0, x=tx + 1800, y=ty - 1000), x=tx + 2000, y=ty - 1000), 0.7, 0.3, x=tx + 2200,
        y=ty - 1000), x=tx + 2400, y=ty - 850)
    radius = b.node("GeometryNodeSetCurveRadius", tx + 2400, ty)
    b.feed(radius.inputs["Curve"], sagged)
    b.feed(radius.inputs["Radius"], thick)
    strung = b.delete(radius.outputs["Curve"], b.compare("GREATER_THAN", length, reach, x=tx + 2400, y=ty - 1200),
                      "CURVE", x=tx + 2600, y=ty)
    profile = b.node("GeometryNodeCurvePrimitiveCircle", tx + 2600, ty - 300)
    profile.inputs["Resolution"].default_value = 5
    profile.inputs["Radius"].default_value = 1.0
    tube = b.curve_to_mesh(strung, profile.outputs["Curve"], x=tx + 2800, y=ty)
    dressed = b.node("GeometryNodeSetMaterial", tx + 3000, ty)
    b.feed(dressed.inputs["Geometry"], tube)
    b.feed(dressed.inputs["Material"], gi.outputs["Thread Material"])
    with_threads = b.join([shaped, dressed.outputs["Geometry"]], x=tx + 3200, y=ty)
    shaped = b.switch("GEOMETRY", b.compare("GREATER_THAN", gi.outputs["Threads"], 0.0, x=tx + 3200, y=ty - 300),
                      shaped, with_threads, x=tx + 3400, y=ty)

    end = b.switch("FLOAT", b.compare("EQUAL", style, 1.0, x=2200, y=-800), 1.0,
                   b.math("ADD", gi.outputs["Hold"], 1.5, x=2200, y=-950), x=2400, y=-800)
    end = b.switch("FLOAT", b.compare("EQUAL", style, 3.0, x=2400, y=-1100), end, 1.15, x=2600, y=-1000)
    end = b.switch("FLOAT", b.compare("EQUAL", style, 4.0, x=2600, y=-1250), end, PEEL_POP + 0.85, x=2800,
                   y=-1150)
    end = b.switch("FLOAT", b.compare("EQUAL", style, 5.0, x=2800, y=-1400), end, 1.4, x=3000, y=-1300)
    shown = b.boolean("AND", b.compare("GREATER_EQUAL", t, gi.outputs["Show From"], x=2600, y=-300),
                      b.compare("LESS_THAN", t, end, x=2800, y=-1000), x=2800, y=-300)
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", shown, None, b.join([shaped, core], x=2800, y=0), x=3000,
                                           y=0))
    return ng


def ensure_peel_group():
    if not _current(PEEL_GROUP):
        build_peel_group()
    return bpy.data.node_groups[PEEL_GROUP]


def build_peel_hide_group():
    """The old outfit's torn faces (ATTR_TEAR) gone once Time reaches 0 (1.23, Shatter and Fuse: from then on its
    twin's chunks are there instead, before the big moment)."""
    ng, b = _group(PEEL_HIDE_GROUP, (
        ("Time", "NodeSocketFloat", -1.0),
    ))
    gi = b.node("NodeGroupInput", -600, 0)
    go = b.node("NodeGroupOutput", 400, 0)
    tear = b.named_attribute(ATTR_TEAR, "BOOLEAN", x=-600, y=-200)[0]
    gone = b.boolean("AND", tear, b.compare("GREATER_EQUAL", gi.outputs["Time"], 0.0, x=-400, y=-300), x=-200,
                     y=-200)
    b.feed(go.inputs["Geometry"], b.delete(gi.outputs["Geometry"], gone, "FACE", x=0, y=0))
    return ng


def ensure_peel_hide_group():
    if not _current(PEEL_HIDE_GROUP):
        build_peel_hide_group()
    return bpy.data.node_groups[PEEL_HIDE_GROUP]

# --------------------------------------------------------------------------- 1.20: the fumble (fumble.py)

def build_fumble_hide_group():
    """The new outfit's loose parts (ATTR_LOOSE, a face attribute fumble.py writes) gone once Time reaches 0 (they
    fall off as fumble.py's twins)."""
    ng, b = _group(FUMBLE_HIDE_GROUP, (
        ("Time", "NodeSocketFloat", -1.0),
    ))
    gi = b.node("NodeGroupInput", -600, 0)
    go = b.node("NodeGroupOutput", 400, 0)
    loose = b.named_attribute(ATTR_LOOSE, "BOOLEAN", x=-600, y=-200)[0]
    gone = b.boolean("AND", loose, b.compare("GREATER_EQUAL", gi.outputs["Time"], 0.0, x=-400, y=-300), x=-200,
                     y=-200)
    b.feed(go.inputs["Geometry"], b.delete(gi.outputs["Geometry"], gone, "FACE", x=0, y=0))
    return ng


def ensure_fumble_hide_group():
    if not _current(FUMBLE_HIDE_GROUP):
        build_fumble_hide_group()
    return bpy.data.node_groups[FUMBLE_HIDE_GROUP]


def build_fumble_group():
    """The fumble (fumble.py), on a twin of a mesh of the new outfit posed by a still copy of her armature (as she is
    the moment they fall off): only its loose parts (ATTR_LOOSE) are kept, each piece (a mesh island) falling from
    Time 0 (seconds), tumbling and drifting a little, landing on the Floor (z), bouncing twice and lying there; a
    little after it lands it goes in a puff of smoke (Smoke, for the bigger pieces: puffs of the Puff Material round
    where it lies, growing and clearing: ATTR_SMOKE). Height is her height (the fall is at the speed of a real one: a
    height is 1.6 metres). (What it moves by is kept on the points before they move: after it, their position is
    another.)"""
    ng, b = _group(FUMBLE_GROUP, (
        ("Time", "NodeSocketFloat", -1.0),
        ("Floor", "NodeSocketFloat", 0.0),
        ("Height", "NodeSocketFloat", 1.6),
        ("Seed", "NodeSocketInt", 0),
        ("Smoke", "NodeSocketBool", True),
        ("Puff Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -3000, 0)
    go = b.node("NodeGroupOutput", 3000, 0)
    t = gi.outputs["Time"]
    h = gi.outputs["Height"]
    loose = b.named_attribute(ATTR_LOOSE, "BOOLEAN", x=-3000, y=300)[0]
    parts = b.delete(gi.outputs["Geometry"], b.boolean("NOT", loose, x=-2800, y=300), "FACE", x=-2800, y=0)
    parts, island = _islands(b, parts, -4400, -600)  # (1.50: the same every time; named by their first points)
    position = b.node("GeometryNodeInputPosition", -3000, -400).outputs[0]
    total = b.accumulate(position, island, data_type="FLOAT_VECTOR", x=-2800, y=-400)
    count = b.accumulate(1.0, island, x=-2800, y=-600)
    middle = b.vmath("SCALE", total, scale=b.math("DIVIDE", 1.0, b.math("MAXIMUM", count, 1.0, x=-2600, y=-600),
                                                  x=-2400, y=-600), x=-2400, y=-400)
    off = b.vmath("SUBTRACT", position, middle, x=-2200, y=-400)
    size = b.math("SQRT", b.math("DIVIDE", b.accumulate(b.vmath("DOT_PRODUCT", off, off, x=-2200, y=-700), island,
                                                        x=-2000, y=-700),
                                 b.math("MAXIMUM", count, 1.0, x=-2000, y=-850), x=-1800, y=-700), x=-1600, y=-700)
    _mx, _my, mz = b.split_xyz(middle, x=-2200, y=-1000)
    drop = b.math("MAXIMUM", b.math("SUBTRACT", b.math("SUBTRACT", mz, gi.outputs["Floor"], x=-2000, y=-1000), size,
                                    x=-1800, y=-1000), 0.0, x=-1600, y=-1000)
    g = b.math("MULTIPLY", h, 9.81 / 1.6, x=-1800, y=-1200)  # (a fall as fast as a real one)
    hit = b.math("SQRT", b.math("DIVIDE", b.math("MULTIPLY", drop, 2.0, x=-1600, y=-1200), b.math(
        "MAXIMUM", g, 1e-6, x=-1600, y=-1350), x=-1400, y=-1250), x=-1200, y=-1250)  # seconds to the floor
    fall_t = b.math("MINIMUM", b.math("MAXIMUM", t, 0.0, x=-1400, y=-1450), hit, x=-1200, y=-1450)
    fallen = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", fall_t, fall_t, x=-1000, y=-1450), g, x=-800,
                                       y=-1450), 0.5, x=-600, y=-1450)
    since = b.math("MAXIMUM", b.math("SUBTRACT", t, hit, x=-1000, y=-1650), 0.0, x=-800, y=-1650)  # after landing
    bounce = b.math("MULTIPLY", b.math("MULTIPLY", b.math("ABSOLUTE", b.math("SINE", b.math(
        "MULTIPLY", since, 11.0, x=-800, y=-1800), x=-600, y=-1800), x=-400, y=-1800), b.math(
        "EXPONENT", b.math("MULTIPLY", since, -5.0, x=-600, y=-1950), x=-400, y=-1950), x=-200, y=-1850),
        b.math("MULTIPLY", h, 0.05, x=-200, y=-2000), x=0, y=-1900)
    rnd, rnd_c = b.white_noise(b.combine(b.math("ADD", island, 0.5, x=-1600, y=-2200), gi.outputs["Seed"], 0.71,
                                         x=-1400, y=-2200), x=-1200, y=-2200)
    rx_, ry_, rz_ = b.split_xyz(rnd_c, x=-1000, y=-2300)
    axis = b.vmath("NORMALIZE", b.combine(b.math("SUBTRACT", rx_, 0.5, x=-800, y=-2300),
                                          b.math("SUBTRACT", ry_, 0.5, x=-800, y=-2450), 0.15, x=-600, y=-2350),
                   x=-400, y=-2350)
    flight = b.math("DIVIDE", fall_t, b.math("MAXIMUM", hit, 1e-3, x=-800, y=-2600), x=-600, y=-2600)
    spin = b.math("MULTIPLY", b.math("MULTIPLY", flight, b.math("MULTIPLY_ADD", rnd, 4.0, 2.5, x=-600, y=-2750),
                                     x=-400, y=-2700), 3.1416, x=-200, y=-2700)
    drift = b.vmath("SCALE", b.combine(b.math("SUBTRACT", rx_, 0.5, x=-600, y=-2900),
                                       b.math("SUBTRACT", rz_, 0.5, x=-600, y=-3050), 0.0, x=-400, y=-2950),
                    scale=b.math("MULTIPLY", flight, b.math("MULTIPLY", h, 0.12, x=-400, y=-3150), x=-200, y=-3100),
                    x=0, y=-3000)
    lowered = b.vmath("ADD", b.vmath("ADD", middle, drift, x=200, y=-2900),
                      b.combine(0.0, 0.0, b.math("ADD", b.math("MULTIPLY", fallen, -1.0, x=0, y=-1450), bounce,
                                                 x=200, y=-1600), x=400, y=-1600), x=600, y=-2000)
    turned = b.rotate(off, (0.0, 0.0, 0.0), axis, spin, x=400, y=-2400)
    # a little after it lands: gone in a puff (shrunk away quickly)
    poof = b.math("ADD", hit, 0.35, x=200, y=-3300)
    shrink = b.map_range(t, poof, b.math("ADD", poof, 0.12, x=400, y=-3400), x=600, y=-3300, smooth=True)
    placed = b.vmath("ADD", lowered, b.vmath("SCALE", turned, scale=b.math("SUBTRACT", 1.0, shrink, x=800, y=-3300),
                                             x=1000, y=-2400), x=1200, y=-2200)
    kept = b.store(b.store(b.store(parts, "mmdd_land", lowered, "FLOAT_VECTOR", x=1000, y=-3500), "mmdd_poof", poof,
                           "FLOAT", x=1100, y=-3500), "mmdd_gone", shrink, "FLOAT", x=1200, y=-3500)
    moved = b.set_position(kept, position=placed, x=1400, y=0)
    moved = b.delete(moved, b.compare("GREATER_THAN", b.named_attribute("mmdd_gone", "FLOAT", x=1400, y=-450)[0],
                                      0.999, x=1400, y=-300), "FACE", x=1600, y=0)
    # the puffs: round the first point of each bigger piece, where the piece lies, as it goes
    first = b.boolean("AND", b.compare("EQUAL", b.accumulate(1.0, island, x=1000, y=-3700, output="Leading"), 1.0,
                                       x=1200, y=-3700),
                      b.compare("GREATER_THAN", size, b.math("MULTIPLY", h, 0.03, x=1000, y=-3850), x=1200, y=-3850),
                      x=1300, y=-3750)
    seeds = b.node("GeometryNodeMeshToPoints", 1400, -3600)
    b.feed(seeds.inputs["Mesh"], kept)
    b.feed(seeds.inputs["Selection"], first)
    landed = b.set_position(seeds.outputs["Points"], position=b.named_attribute("mmdd_land", "FLOAT_VECTOR",
                                                                                x=1400, y=-3850)[0],
                            x=1600, y=-3600)
    ball = b.node("GeometryNodeMeshIcoSphere", 1600, -3900)
    ball.inputs["Radius"].default_value = 1.0
    ball.inputs["Subdivisions"].default_value = 1
    cloud = b.node("GeometryNodeDistributePointsOnFaces", 1800, -3900)  # (a few puff centres on a unit ball)
    b.feed(cloud.inputs["Mesh"], ball.outputs["Mesh"])
    cloud.inputs["Density"].default_value = 0.6
    puff_ball = b.node("GeometryNodeMeshIcoSphere", 1800, -4150)
    puff_ball.inputs["Radius"].default_value = 0.55
    puff_ball.inputs["Subdivisions"].default_value = 2
    puffs = b.node("GeometryNodeInstanceOnPoints", 2000, -3900)
    b.feed(puffs.inputs["Points"], cloud.outputs["Points"])
    b.feed(puffs.inputs["Instance"], puff_ball.outputs["Mesh"])
    one_cloud = b.node("GeometryNodeRealizeInstances", 2200, -3900)
    b.feed(one_cloud.inputs["Geometry"], puffs.outputs["Instances"])
    since_poof = b.math("SUBTRACT", t, b.named_attribute("mmdd_poof", "FLOAT", x=1600, y=-4300)[0], x=1800,
                        y=-4300)
    grow = b.map_range(since_poof, 0.0, 0.5, 0.0, 1.0, x=2000, y=-4300, smooth=True)
    clouds = b.node("GeometryNodeInstanceOnPoints", 2400, -3700)
    b.feed(clouds.inputs["Points"], landed)
    b.feed(clouds.inputs["Instance"], one_cloud.outputs["Geometry"])
    scale = b.math("MULTIPLY", b.math("MULTIPLY_ADD", grow, 0.06, 0.025, x=2200, y=-4300), h, x=2400, y=-4300)
    b.feed(clouds.inputs["Scale"], b.combine(scale, scale, scale, x=2400, y=-4450))
    shown_puff = b.compare("GREATER_THAN", since_poof, 0.0, x=2200, y=-4500)
    b.feed(clouds.inputs["Selection"], b.boolean("AND", shown_puff, b.compare("LESS_THAN", since_poof, 0.6, x=2200,
                                                                               y=-4650), x=2400, y=-4600))
    smoke = b.store(clouds.outputs["Instances"], ATTR_SMOKE, grow, "FLOAT", "INSTANCE", x=2600, y=-3700)
    smoke_mesh = b.node("GeometryNodeRealizeInstances", 2800, -3700)
    b.feed(smoke_mesh.inputs["Geometry"], smoke)
    dressed = b.node("GeometryNodeSetMaterial", 3000, -3700)
    b.feed(dressed.inputs["Geometry"], smoke_mesh.outputs["Geometry"])
    b.feed(dressed.inputs["Material"], gi.outputs["Puff Material"])
    with_smoke = b.join([moved, dressed.outputs["Geometry"]], x=2600, y=0)
    out = b.switch("GEOMETRY", gi.outputs["Smoke"], moved, with_smoke, x=2800, y=0)
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", b.compare("GREATER_EQUAL", t, 0.0, x=2600, y=-300), None, out,
                                           x=2900, y=0))
    return ng


def ensure_fumble_group():
    if not _current(FUMBLE_GROUP):
        build_fumble_group()
    return bpy.data.node_groups[FUMBLE_GROUP]


# --------------------------------------------------------------------------- 1.21: the talismans (talisman.py)

def build_talisman_group():
    """The talismans burning away (talisman.py), on a twin of a mesh of the old outfit after its armature: Count paper
    talismans, their places spread evenly over her below Top at rest (Poisson; only where ATTR_STICK marks her: not
    her hair, face and the like), each where its place is now and facing
    out from there. From Start, one after another over Spread frames, each flies from the Hand (an object at her
    fingertip) to its place in Fly frames, swirling round it and tumbling, and lies there upright on her, a little out;
    from Burn (a few frames apart) it burns in Burn Time frames, curling as it goes, ashes rising from it. On the cards:
    mmdd_card (x, y across it 0 .. 1), mmdd_burn (0 .. 1), mmdd_glow (its runes, 0 .. 1), mmdd_seed; on the ashes
    mmdd_fade. Size is a card's height; Height hers."""
    ng, b = _group(TALISMAN_GROUP, (
        ("Start", "NodeSocketFloat", 0.0),
        ("Spread", "NodeSocketFloat", 30.0),
        ("Fly", "NodeSocketFloat", 12.0),
        ("Burn", "NodeSocketFloat", 60.0),
        ("Burn Time", "NodeSocketFloat", 18.0),
        ("Count", "NodeSocketInt", 40),
        ("Hand", "NodeSocketObject"),
        ("Size", "NodeSocketFloat", 0.12),
        ("Height", "NodeSocketFloat", 1.6),
        ("Top", "NodeSocketFloat", 1.4),
        ("Seed", "NodeSocketInt", 0),
        ("Paper Material", "NodeSocketMaterial"),
        ("Ash Material", "NodeSocketMaterial"),
    ))
    gi = b.node("NodeGroupInput", -3600, 0)
    go = b.node("NodeGroupOutput", 3600, 0)
    frame = b.node("GeometryNodeInputSceneTime", -3600, -300).outputs["Frame"]
    size = gi.outputs["Size"]
    count = b.math("MAXIMUM", gi.outputs["Count"], 1.0, x=-3400, y=-500)
    # her as she is now, kept on her at rest; the part of her below Top
    held = b.store(b.store(gi.outputs["Geometry"], "mmdd_posed", b.node("GeometryNodeInputPosition", -3600, -700)
                           .outputs[0], "FLOAT_VECTOR", x=-3400, y=0),
                   "mmdd_posed_normal", b.node("GeometryNodeInputNormal", -3600, -850).outputs[0], "FLOAT_VECTOR",
                   x=-3200, y=0)
    rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-3400, y=-1000)[0]
    at_rest = b.set_position(held, position=rest, x=-3000, y=0)
    _rx, _ry, rz = b.split_xyz(b.node("GeometryNodeInputPosition", -3200, -1200).outputs[0], x=-3000, y=-1200)
    body = b.delete(at_rest, b.boolean("OR", b.compare("GREATER_THAN", b.on_domain(rz, "FACE", x=-2800, y=-1200),
                                                       gi.outputs["Top"], x=-2600, y=-1200),
                                       b.boolean("NOT", b.named_attribute(ATTR_STICK, "BOOLEAN", x=-2800,
                                                                          y=-1400)[0], x=-2600, y=-1400),
                                       x=-2400, y=-1300), "FACE", x=-2600, y=0)
    stat = b.node("GeometryNodeAttributeStatistic", -2400, -400, data_type="FLOAT", domain="FACE")
    b.feed(stat.inputs["Geometry"], body)
    b.feed(_enabled(stat.inputs, "Attribute")[0], b.node("GeometryNodeInputMeshFaceArea", -2600, -500).outputs[0])
    area = b.math("MAXIMUM", stat.outputs["Sum"], 1e-6, x=-2200, y=-400)
    spots = b.node("GeometryNodeDistributePointsOnFaces", -2000, 0, distribute_method="POISSON")
    b.feed(spots.inputs["Mesh"], body)
    b.feed(spots.inputs["Distance Min"], b.math("MULTIPLY", b.math("SQRT", b.math("DIVIDE", area, count, x=-2200,
                                                                                  y=-600), x=-2000, y=-600), 0.5,
                                                x=-1800, y=-600))
    b.feed(spots.inputs["Density Max"], b.math("DIVIDE", b.math("MULTIPLY", count, 10.0, x=-2200, y=-800), area,
                                               x=-2000, y=-800))
    b.feed(spots.inputs["Seed"], gi.outputs["Seed"])
    index = b.node("GeometryNodeInputIndex", -2000, -1000).outputs[0]
    places = b.delete(spots.outputs["Points"], b.compare("GREATER_EQUAL", index, count, x=-1800, y=-1000), "POINT",
                      x=-1800, y=0)
    # each talisman: when it leaves the hand, arrives, catches fire
    k = b.node("GeometryNodeInputIndex", -1600, -1200).outputs[0]
    rnd, rnd_c = b.white_noise(b.combine(k, gi.outputs["Seed"], 0.53, x=-1600, y=-1400), x=-1400, y=-1400)
    r1, r2, r3 = b.split_xyz(rnd_c, x=-1200, y=-1500)
    leave = b.math("ADD", gi.outputs["Start"], b.math("MULTIPLY", gi.outputs["Spread"], b.math(
        "DIVIDE", b.math("ADD", k, b.math("MULTIPLY", rnd, 0.8, x=-1400, y=-1700), x=-1200, y=-1700), count,
        x=-1000, y=-1700), x=-800, y=-1700), x=-600, y=-1650)
    u = b.map_range(frame, leave, b.math("ADD", leave, gi.outputs["Fly"], x=-400, y=-1700), x=-200, y=-1650)
    s = b.map_range(u, 0.0, 1.0, x=0, y=-1650, smooth=True)
    burn = b.math("ADD", gi.outputs["Burn"], b.math("MULTIPLY", r2, 6.0, x=-600, y=-1900), x=-400, y=-1900)
    burnt = b.map_range(frame, burn, b.math("ADD", burn, gi.outputs["Burn Time"], x=-200, y=-1950), x=0, y=-1900)
    target = b.named_attribute("mmdd_posed", "FLOAT_VECTOR", x=-1600, y=-2200)[0]
    facing = b.vmath("NORMALIZE", b.named_attribute("mmdd_posed_normal", "FLOAT_VECTOR", x=-1600, y=-2400)[0],
                     x=-1400, y=-2400)
    hand = b.node("GeometryNodeObjectInfo", -1600, -2600, transform_space="RELATIVE")
    b.feed(hand.inputs["Object"], gi.outputs["Hand"])
    # the flight: from the hand to the place, swirling round the place (about the up) and up in an arc
    straight = b.vmath("ADD", hand.outputs["Location"], b.vmath("SCALE", b.vmath(
        "SUBTRACT", target, hand.outputs["Location"], x=-1200, y=-2600), scale=s, x=-1000, y=-2600), x=-800, y=-2600)
    swirl = b.math("MULTIPLY", b.math("MULTIPLY_ADD", r1, 6.2832, 6.2832, x=-1000, y=-2800),
                   b.math("SUBTRACT", 1.0, s, x=-1000, y=-2950), x=-800, y=-2850)
    swirled = b.rotate(straight, target, (0.0, 0.0, 1.0), swirl, x=-600, y=-2600)
    lift = b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY", s, 3.1416, x=-600, y=-3100), x=-400, y=-3100),
                  b.math("MULTIPLY", gi.outputs["Height"], 0.12, x=-400, y=-3250), x=-200, y=-3100)
    out = b.math("MULTIPLY", size, 0.05, x=-400, y=-2450)  # (a little out from her)
    where = b.vmath("ADD", b.vmath("ADD", swirled, b.combine(0.0, 0.0, lift, x=0, y=-3100), x=200, y=-2700),
                    b.vmath("SCALE", facing, scale=b.math("MULTIPLY", out, s, x=-200, y=-2450), x=0, y=-2450),
                    x=400, y=-2600)
    flying = b.set_position(places, position=where, x=600, y=0)
    # facing out from her, upright, a little askew; tumbling while it flies
    tumble_axis = b.vmath("NORMALIZE", b.vmath("SUBTRACT", rnd_c, (0.5, 0.5, 0.5), x=-400, y=-3500), x=-200, y=-3500)
    tumble = b.math("MULTIPLY", b.math("SUBTRACT", 1.0, s, x=-400, y=-3700), b.math("MULTIPLY_ADD", r3, 9.0, 6.0,
                                                                                    x=-400, y=-3850),
                    x=-200, y=-3700)
    askew = b.rotate((0.0, 0.0, 1.0), (0.0, 0.0, 0.0), facing, b.math("MULTIPLY", b.math("SUBTRACT", r3, 0.5,
                                                                                          x=-400, y=-4000),
                                                                      0.5, x=-200, y=-4000), x=0, y=-3900)
    face_t = b.rotate(facing, (0.0, 0.0, 0.0), tumble_axis, tumble, x=200, y=-3600)
    up_t = b.rotate(askew, (0.0, 0.0, 0.0), tumble_axis, tumble, x=200, y=-3800)
    first = b.node("FunctionNodeAlignEulerToVector", 400, -3600, axis="Z")
    b.feed(first.inputs["Vector"], face_t)
    turned = b.node("FunctionNodeAlignEulerToVector", 600, -3700, axis="Y", pivot_axis="Z")
    b.feed(turned.inputs["Rotation"], first.outputs[0])
    b.feed(turned.inputs["Vector"], up_t)
    # the card (1 wide, 2 tall in its own units; mmdd_card across it)
    card = b.node("GeometryNodeMeshGrid", 400, -4200)
    for name, value in (("Size X", 0.45), ("Size Y", 1.0), ("Vertices X", 3), ("Vertices Y", 6)):
        card.inputs[name].default_value = value
    cx, cy, _cz = b.split_xyz(b.node("GeometryNodeInputPosition", 400, -4400).outputs[0], x=600, y=-4400)
    card_uv = b.combine(b.math("ADD", b.math("DIVIDE", cx, 0.45, x=800, y=-4400), 0.5, x=1000, y=-4400),
                        b.math("ADD", cy, 0.5, x=800, y=-4550), 0.0, x=1200, y=-4450)
    card_mesh = b.store(card.outputs["Mesh"], "mmdd_card", card_uv, "FLOAT_VECTOR", x=1400, y=-4200)
    shown = b.boolean("AND", b.compare("GREATER_THAN", u, 0.0, x=800, y=-1600),
                      b.compare("LESS_THAN", burnt, 0.999, x=800, y=-1800), x=1000, y=-1700)
    cards = b.node("GeometryNodeInstanceOnPoints", 1000, 0)
    b.feed(cards.inputs["Points"], flying)
    b.feed(cards.inputs["Selection"], shown)
    b.feed(cards.inputs["Instance"], card_mesh)
    b.feed(cards.inputs["Rotation"], turned.outputs[0])
    b.feed(cards.inputs["Scale"], b.combine(size, size, size, x=800, y=-2000))
    glow = b.math("MULTIPLY", s, b.map_range(frame, b.math("ADD", leave, gi.outputs["Fly"], x=600, y=-2200),
                                              gi.outputs["Burn"], 0.3, 1.0, x=800, y=-2200), x=1000, y=-2200)
    tagged = cards.outputs["Instances"]
    for name, value in (("mmdd_burn", burnt), ("mmdd_glow", glow), ("mmdd_seed", rnd)):
        tagged = b.store(tagged, name, value, "FLOAT", "INSTANCE", x=1200, y=0)
    real = b.node("GeometryNodeRealizeInstances", 1400, 0)
    b.feed(real.inputs["Geometry"], tagged)
    # curling as it burns: its top bends away from her
    burning = b.named_attribute("mmdd_burn", "FLOAT", x=1400, y=-400)[0]
    _ux, uy, _uz = b.split_xyz(b.named_attribute("mmdd_card", "FLOAT_VECTOR", x=1400, y=-600)[0], x=1600, y=-600)
    bend = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", uy, uy, x=1800, y=-600), burning, x=2000,
                                     y=-550), b.math("MULTIPLY", size, 0.5, x=1800, y=-750), x=2200, y=-600)
    curled = b.set_position(real.outputs["Geometry"], offset=b.vmath("SCALE", b.node(
        "GeometryNodeInputNormal", 2000, -800).outputs[0], scale=bend, x=2400, y=-700), x=2400, y=0)
    paper = b.node("GeometryNodeSetMaterial", 2600, 0)
    b.feed(paper.inputs["Geometry"], curled)
    b.feed(paper.inputs["Material"], gi.outputs["Paper Material"])
    # the ashes: specks of the burning cards, each lifting off when the fire reaches it and rising, fading
    specks = b.node("GeometryNodeDistributePointsOnFaces", 2400, -1400, distribute_method="RANDOM")
    b.feed(specks.inputs["Mesh"], curled)
    b.feed(specks.inputs["Selection"], b.compare("GREATER_THAN", b.on_domain(burning, "FACE", x=2200, y=-1500), 0.02,
                                                 x=2200, y=-1600))
    b.feed(specks.inputs["Density"], b.math("DIVIDE", 60.0, b.math("MAXIMUM", b.math("MULTIPLY", size, size, x=2000,
                                                                                     y=-1800), 1e-6, x=2200,
                                                                   y=-1800), x=2200, y=-1700))
    spec_rnd, spec_c = b.white_noise(b.node("GeometryNodeInputPosition", 2400, -2000).outputs[0], x=2600, y=-2000)
    _sx, spec_y, _sz = b.split_xyz(b.named_attribute("mmdd_card", "FLOAT_VECTOR", x=2400, y=-2200)[0], x=2600,
                                   y=-2200)
    since = b.math("SUBTRACT", burning, spec_y, x=2800, y=-2100)  # (the fire runs up the card)
    rise = b.math("MULTIPLY", b.math("MAXIMUM", since, 0.0, x=3000, y=-2100), b.math(
        "MULTIPLY", gi.outputs["Height"], 0.35, x=2800, y=-2300), x=3200, y=-2100)
    ash_pos = b.vmath("ADD", b.node("GeometryNodeInputPosition", 2800, -1900).outputs[0], b.vmath(
        "ADD", b.combine(0.0, 0.0, rise, x=3000, y=-2300), b.vmath("SCALE", b.vmath(
            "SUBTRACT", spec_c, (0.5, 0.5, 0.5), x=2800, y=-2500), scale=b.math("MULTIPLY", rise, 0.4, x=3000,
                                                                                 y=-2500), x=3200, y=-2500),
        x=3400, y=-2300), x=3400, y=-2000)
    flying_ash = b.set_position(specks.outputs["Points"], position=ash_pos, x=2800, y=-1400)
    flying_ash = b.delete(flying_ash, b.boolean("OR", b.compare("LESS_THAN", since, 0.0, x=3000, y=-1600),
                                                b.compare("GREATER_THAN", since, 0.6, x=3000, y=-1750), x=3200,
                                                y=-1650), "POINT", x=3000, y=-1400)
    flake = b.node("GeometryNodeMeshIcoSphere", 2800, -2700)
    flake.inputs["Subdivisions"].default_value = 1
    flake.inputs["Radius"].default_value = 1.0
    flakes = b.node("GeometryNodeInstanceOnPoints", 3200, -1400)
    b.feed(flakes.inputs["Points"], flying_ash)
    b.feed(flakes.inputs["Instance"], flake.outputs["Mesh"])
    flake_size = b.math("MULTIPLY", size, b.math("MULTIPLY_ADD", spec_rnd, 0.02, 0.008, x=3000, y=-2900), x=3200,
                        y=-2900)
    b.feed(flakes.inputs["Scale"], b.combine(flake_size, flake_size, flake_size, x=3200, y=-3000))
    faded = b.store(flakes.outputs["Instances"], "mmdd_fade", b.math("SUBTRACT", 1.0, b.math(
        "DIVIDE", since, 0.6, x=3200, y=-3200, clamp=True), x=3400, y=-3200), "FLOAT", "INSTANCE", x=3400, y=-1400)
    ash_mesh = b.node("GeometryNodeRealizeInstances", 3400, -1200)
    b.feed(ash_mesh.inputs["Geometry"], faded)
    ash = b.node("GeometryNodeSetMaterial", 3500, -1000)
    b.feed(ash.inputs["Geometry"], ash_mesh.outputs["Geometry"])
    b.feed(ash.inputs["Material"], gi.outputs["Ash Material"])
    b.feed(go.inputs["Geometry"], b.join([paper.outputs["Geometry"], ash.outputs["Geometry"]], x=3500, y=0))
    return ng


def ensure_talisman_group():
    if not _current(TALISMAN_GROUP):
        build_talisman_group()
    return bpy.data.node_groups[TALISMAN_GROUP]


# --------------------------------------------------------------------------- 1.24: feathers and flowers (plumage.py)

def build_plumage_group():
    """Feathers or flowers growing on her (plumage.py), on a twin of a mesh of the old outfit after its armature: about
    Count of them, their places spread evenly over her at rest (Poisson; only where ATTR_GROW marks her), each where
    its place is now. From Start, in a wave over Grow frames out from From (at rest), each first rises as a little bump
    (goosebumps) and then grows out in Sprout frames, a little too big and settling: Style 0 a feather (Feather, an
    object 1.3 long along Y, the quill at -Y) lying along her, down her body and out along her arms (beyond Width from
    Centre), lifting off her as it grows and then lying down; Style 1 a flower (Flower, 2 across, facing +Z) opening on
    her, facing out. From Moment (a few frames apart) they blow off her in Blow frames, tumbling, falling and fading
    (mmdd_age on them, 0 .. 1). Size is a feather's length or a flower's width; Height hers."""
    ng, b = _group(PLUMAGE_GROUP, (
        ("Start", "NodeSocketFloat", 0.0),
        ("Grow", "NodeSocketFloat", 48.0),
        ("Sprout", "NodeSocketFloat", 10.0),
        ("Moment", "NodeSocketFloat", 60.0),
        ("Blow", "NodeSocketFloat", 27.0),
        ("Count", "NodeSocketInt", 2000),
        ("Size", "NodeSocketFloat", 0.1),
        ("Height", "NodeSocketFloat", 1.6),
        ("From", "NodeSocketVector", (0.0, 0.1, 1.3)),
        ("Centre", "NodeSocketVector", (0.0, 0.0, 1.0)),
        ("Width", "NodeSocketFloat", 0.2),
        ("Style", "NodeSocketInt", 0),
        ("Feather", "NodeSocketObject"),
        ("Flower", "NodeSocketObject"),
        ("Material", "NodeSocketMaterial"),
        ("Seed", "NodeSocketInt", 0),
    ))
    gi = b.node("NodeGroupInput", -3800, 0)
    go = b.node("NodeGroupOutput", 4000, 0)
    frame = b.node("GeometryNodeInputSceneTime", -3800, -300).outputs["Frame"]
    h = gi.outputs["Height"]
    size = gi.outputs["Size"]
    count = b.math("MAXIMUM", gi.outputs["Count"], 1.0, x=-3600, y=-500)
    flowers = b.compare("GREATER_THAN", gi.outputs["Style"], 0.5, x=-3600, y=-650)
    # her as she is now (where, which way she faces), kept on her at rest; the part of her they grow on
    held = b.store(b.store(gi.outputs["Geometry"], "mmdd_posed", b.node("GeometryNodeInputPosition", -3800, -700)
                           .outputs[0], "FLOAT_VECTOR", x=-3600, y=0),
                   "mmdd_posed_normal", b.node("GeometryNodeInputNormal", -3800, -850).outputs[0], "FLOAT_VECTOR",
                   x=-3400, y=0)
    rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-3600, y=-1000)[0]
    at_rest = b.set_position(held, position=rest, x=-3200, y=0)
    at_rest = b.store(at_rest, "mmdd_rest_normal", b.node("GeometryNodeInputNormal", -3200, -200).outputs[0],
                      "FLOAT_VECTOR", x=-3000, y=0)
    body = b.delete(at_rest, b.boolean("NOT", b.named_attribute(ATTR_GROW, "BOOLEAN", x=-3000, y=-1400)[0], x=-2800,
                                       y=-1400), "FACE", x=-2800, y=0)
    stat = b.node("GeometryNodeAttributeStatistic", -2600, -400, data_type="FLOAT", domain="FACE")
    b.feed(stat.inputs["Geometry"], body)
    b.feed(_enabled(stat.inputs, "Attribute")[0], b.node("GeometryNodeInputMeshFaceArea", -2800, -500).outputs[0])
    area = b.math("MAXIMUM", stat.outputs["Sum"], 1e-6, x=-2400, y=-400)
    spots = b.node("GeometryNodeDistributePointsOnFaces", -2200, 0, distribute_method="POISSON")
    b.feed(spots.inputs["Mesh"], body)
    b.feed(spots.inputs["Distance Min"], b.math("MULTIPLY", b.math("SQRT", b.math("DIVIDE", area, count, x=-2400,
                                                                                  y=-600), x=-2200, y=-600), 0.5,
                                                x=-2000, y=-600))
    b.feed(spots.inputs["Density Max"], b.math("DIVIDE", b.math("MULTIPLY", count, 10.0, x=-2400, y=-800), area,
                                               x=-2200, y=-800))
    b.feed(spots.inputs["Seed"], gi.outputs["Seed"])
    places = b.delete(spots.outputs["Points"], b.compare("GREATER_EQUAL", b.node("GeometryNodeInputIndex", -2200,
                                                                                 -1000).outputs[0], count, x=-2000,
                                                         y=-1000), "POINT", x=-2000, y=0)
    here = b.node("GeometryNodeInputPosition", -1800, -1200).outputs[0]
    k = b.node("GeometryNodeInputIndex", -1800, -1400).outputs[0]
    rnd, rnd_c = b.white_noise(b.combine(k, gi.outputs["Seed"], 0.71, x=-1600, y=-1400), x=-1400, y=-1400)
    r1, r2, r3 = b.split_xyz(rnd_c, x=-1200, y=-1500)
    # when: a wave out from From over Grow (the farthest last), a little ragged
    dist = b.vmath("LENGTH", b.vmath("SUBTRACT", here, gi.outputs["From"], x=-1600, y=-1200), x=-1400, y=-1200)
    far = b.node("GeometryNodeAttributeStatistic", -1400, -1700, data_type="FLOAT", domain="POINT")
    b.feed(far.inputs["Geometry"], places)
    b.feed(_enabled(far.inputs, "Attribute")[0], dist)
    # (the first bumps rise at Start: the growing begins a bump's time after it)
    bump = b.math("MULTIPLY", gi.outputs["Sprout"], 0.4, x=-1000, y=-2050)
    born = b.math("ADD", b.math("ADD", gi.outputs["Start"], bump, x=-600, y=-2000), b.math(
        "MULTIPLY", b.math("MAXIMUM", b.math("SUBTRACT", gi.outputs["Grow"], bump, x=-800, y=-1950), 0.0, x=-600,
                           y=-1950), b.math(
            "MULTIPLY_ADD", b.math("DIVIDE", dist, b.math("MAXIMUM", far.outputs["Max"], 1e-6, x=-1200, y=-1800),
                                   x=-1000, y=-1700), 0.85, b.math("MULTIPLY", rnd, 0.12, x=-1000, y=-1900), x=-800,
            y=-1800), x=-600, y=-1800), x=-400, y=-1750)
    nub = b.map_range(frame, b.math("SUBTRACT", born, b.math("MULTIPLY", gi.outputs["Sprout"], 0.4, x=-400, y=-2100),
                                    x=-200, y=-2050), born, x=0, y=-2000)
    g = b.map_range(frame, born, b.math("ADD", born, gi.outputs["Sprout"], x=-200, y=-2250), x=0, y=-2200)
    eased = b.map_range(g, 0.0, 1.0, x=200, y=-2200, smooth=True)
    grown = b.math("MULTIPLY", eased, b.math("MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY", g, 3.1416, x=200,
                                                                                    y=-2400), x=400, y=-2400), 0.18,
                                             1.0, x=600, y=-2400), x=800, y=-2300)
    scale_ = b.math("MULTIPLY", b.math("MAXIMUM", b.math("MULTIPLY", nub, 0.12, x=600, y=-2050), grown, x=800,
                                       y=-2100), b.math("MULTIPLY_ADD", r1, 0.5, 0.75, x=800, y=-2550), x=1000,
                    y=-2200)
    # which way: her normal now; down her body (out along her arms) along her at rest, carried to where it is now
    posed = b.named_attribute("mmdd_posed", "FLOAT_VECTOR", x=-1800, y=-2800)[0]
    n = b.vmath("NORMALIZE", b.named_attribute("mmdd_posed_normal", "FLOAT_VECTOR", x=-1800, y=-3000)[0], x=-1600,
                y=-3000)
    n_rest = b.vmath("NORMALIZE", b.named_attribute("mmdd_rest_normal", "FLOAT_VECTOR", x=-1800, y=-3200)[0],
                     x=-1600, y=-3200)
    rx, _ry, _rz = b.split_xyz(here, x=-1600, y=-3400)
    cx, _cy, _cz = b.split_xyz(gi.outputs["Centre"], x=-1600, y=-3550)
    off_x = b.math("SUBTRACT", rx, cx, x=-1400, y=-3450)
    arm = b.compare("GREATER_THAN", b.math("ABSOLUTE", off_x, x=-1200, y=-3450),
                    b.math("MULTIPLY", gi.outputs["Width"], 1.15, x=-1200, y=-3600), x=-1000, y=-3500)
    side = b.math("SIGN", off_x, x=-1200, y=-3700)
    want = b.switch("VECTOR", arm, (0.0, 0.0, -1.0), b.combine(side, 0.0, -0.35, x=-1000, y=-3700), x=-800, y=-3600)
    tangent = b.vmath("NORMALIZE", b.vmath("SUBTRACT", want, b.vmath("SCALE", n_rest, scale=b.vmath(
        "DOT_PRODUCT", want, n_rest, x=-800, y=-3300), x=-600, y=-3300), x=-400, y=-3400), x=-200, y=-3400)
    probe = b.vmath("ADD", here, b.vmath("SCALE", tangent, scale=b.math("MULTIPLY", h, 0.012, x=-200, y=-3600),
                                         x=0, y=-3500), x=200, y=-3450)
    nearest = b.node("GeometryNodeSampleNearestSurface", 400, -3300, data_type="FLOAT_VECTOR")
    b.feed(nearest.inputs["Mesh"], at_rest)
    b.feed(_enabled(nearest.inputs, "Value")[0], b.named_attribute("mmdd_posed", "FLOAT_VECTOR", x=200, y=-3200)[0])
    b.feed(nearest.inputs["Sample Position"], probe)
    along = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("SUBTRACT", _enabled(nearest.outputs, "Value")[0], posed,
                                                        x=600, y=-3300),
                                         b.combine(0.0, 0.0, b.math("MULTIPLY", h, -1e-4, x=600, y=-3500), x=800,
                                                   y=-3500), x=1000, y=-3400), x=1200, y=-3400)
    # a feather: lifting off her as it grows, then lying down along her; its quill on her
    lean = b.math("MULTIPLY", b.math("MULTIPLY_ADD", eased, -0.85, 1.15, x=1000, y=-3800),
                  b.math("MULTIPLY_ADD", r2, 0.3, 0.7, x=1000, y=-3950), x=1200, y=-3850)
    tip = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("SCALE", along, scale=b.math("COSINE", lean, x=1400, y=-3800),
                                                      x=1600, y=-3700),
                                       b.vmath("SCALE", n, scale=b.math("SINE", lean, x=1400, y=-3950), x=1600,
                                               y=-3900), x=1800, y=-3800), x=2000, y=-3800)
    f_first = b.node("FunctionNodeAlignEulerToVector", 2200, -3700, axis="Y")
    b.feed(f_first.inputs["Vector"], tip)
    f_turned = b.node("FunctionNodeAlignEulerToVector", 2400, -3800, axis="Z", pivot_axis="Y")
    b.feed(f_turned.inputs["Rotation"], f_first.outputs[0])
    b.feed(f_turned.inputs["Vector"], n)
    feather_at = b.vmath("ADD", b.vmath("ADD", posed, b.vmath("SCALE", n, scale=b.math("MULTIPLY", h, 0.003, x=2000,
                                                                                         y=-4100), x=2200, y=-4100),
                                        x=2400, y=-4050),
                         b.vmath("SCALE", tip, scale=b.math("MULTIPLY", b.math("MULTIPLY", size, 0.5, x=2200,
                                                                               y=-4300), scale_, x=2400, y=-4300),
                                 x=2600, y=-4250), x=2800, y=-4100)
    # a flower: facing out from her (a little askew), turned by chance about its middle
    face = b.vmath("NORMALIZE", b.vmath("ADD", n, b.vmath("SCALE", b.vmath("SUBTRACT", rnd_c, (0.5, 0.5, 0.5), x=1400,
                                                                           y=-4600), scale=0.6, x=1600, y=-4600),
                                        x=1800, y=-4500), x=2000, y=-4500)
    l_first = b.node("FunctionNodeAlignEulerToVector", 2200, -4500, axis="Z")
    b.feed(l_first.inputs["Vector"], face)
    l_turned = b.node("FunctionNodeAlignEulerToVector", 2400, -4600, axis="X", pivot_axis="Z")
    b.feed(l_turned.inputs["Rotation"], l_first.outputs[0])
    b.feed(l_turned.inputs["Vector"], b.vmath("CROSS_PRODUCT", face, b.vmath("SUBTRACT", (0.31, -0.62, 0.45), rnd_c,
                                                                              x=2000, y=-4800), x=2200, y=-4800))
    flower_at = b.vmath("ADD", posed, b.vmath("SCALE", n, scale=b.math("MULTIPLY", h, 0.004, x=2400, y=-4900), x=2600,
                                              y=-4900), x=2800, y=-4800)
    at = b.switch("VECTOR", flowers, feather_at, flower_at, x=3000, y=-4100)
    turn = b.switch("VECTOR", flowers, f_turned.outputs[0], l_turned.outputs[0], x=3000, y=-4300)
    # blown off her from Moment (a few frames apart): out from her and up, slowing, falling, tumbling
    off = b.math("ADD", gi.outputs["Moment"], b.math("MULTIPLY", b.math("MULTIPLY", rnd, gi.outputs["Blow"], x=1800,
                                                                        y=-5200), 0.25, x=2000, y=-5200), x=2200,
                 y=-5200)
    tau = b.math("DIVIDE", b.math("MAXIMUM", b.math("SUBTRACT", frame, off, x=2400, y=-5200), 0.0, x=2600, y=-5200),
                 b.math("MAXIMUM", gi.outputs["Blow"], 1.0, x=2600, y=-5350), x=2800, y=-5250)
    away = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("ADD", n, (0.0, 0.0, 0.6), x=2400, y=-5500), b.vmath(
        "SCALE", b.vmath("SUBTRACT", rnd_c, (0.5, 0.5, 0.5), x=2200, y=-5700), scale=1.2, x=2400, y=-5700),
                                       x=2600, y=-5600), x=2800, y=-5600)
    flung = b.math("MULTIPLY", b.math("MULTIPLY", h, b.math("MULTIPLY_ADD", r2, 0.4, 0.35, x=2600, y=-5900), x=2800,
                                      y=-5900), b.math("SUBTRACT", 1.0, b.math("POWER", b.math(
                                          "SUBTRACT", 1.0, b.math("MINIMUM", tau, 1.0, x=2600, y=-6050), x=2800,
                                          y=-6050), 2.0, x=3000, y=-6050), x=3200, y=-6050), x=3200, y=-5900)
    blown_at = b.vmath("ADD", b.vmath("ADD", at, b.vmath("SCALE", away, scale=flung, x=3200, y=-5600), x=3400,
                                      y=-5000),
                       b.combine(0.0, 0.0, b.math("MULTIPLY", b.math("MULTIPLY", tau, tau, x=3000, y=-6300), b.math(
                           "MULTIPLY", h, -0.25, x=3000, y=-6450), x=3200, y=-6350), x=3400, y=-6300), x=3600,
                       y=-5100)
    spin = b.vmath("ADD", turn, b.vmath("SCALE", b.vmath("ADD", b.vmath("SCALE", rnd_c, scale=9.0, x=3000, y=-6700),
                                                         (2.0, 1.5, 1.0), x=3200, y=-6700), scale=tau, x=3400,
                                        y=-6700), x=3600, y=-6600)
    moved = b.set_position(places, position=blown_at, x=3400, y=0)
    shown = b.boolean("AND", b.compare("GREATER_THAN", nub, 0.0, x=3200, y=-300),
                      b.compare("LESS_THAN", tau, 1.0, x=3200, y=-450), x=3400, y=-350)
    feather = b.node("GeometryNodeObjectInfo", 3000, 600)
    b.feed(feather.inputs["Object"], gi.outputs["Feather"])
    flower = b.node("GeometryNodeObjectInfo", 3000, 900)
    b.feed(flower.inputs["Object"], gi.outputs["Flower"])
    shape = b.switch("GEOMETRY", flowers, feather.outputs["Geometry"], flower.outputs["Geometry"], x=3200, y=700)
    # (the feather 1.3 long, the flower 2 across: Size either way; a flower cupped while it opens)
    unit = b.math("MULTIPLY", size, b.switch("FLOAT", flowers, 1.0 / 1.3, 0.5, x=3200, y=-800), x=3400, y=-800)
    s_ = b.math("MULTIPLY", unit, scale_, x=3600, y=-800)
    cup = b.switch("FLOAT", flowers, 1.0, b.math("MULTIPLY_ADD", eased, 0.6, 0.4, x=3400, y=-950), x=3600, y=-950)
    grown_on = b.node("GeometryNodeInstanceOnPoints", 3600, 0)
    b.feed(grown_on.inputs["Points"], moved)
    b.feed(grown_on.inputs["Selection"], shown)
    b.feed(grown_on.inputs["Instance"], shape)
    b.feed(grown_on.inputs["Rotation"], spin)
    # (a feather broader than the particles' one: a body feather, not a quill)
    wide = b.math("MULTIPLY", s_, b.switch("FLOAT", flowers, 1.7, 1.0, x=3600, y=-650), x=3800, y=-650)
    b.feed(grown_on.inputs["Scale"], b.combine(wide, s_, b.math("MULTIPLY", s_, cup, x=3800, y=-950), x=3800,
                                               y=-800))
    aged = b.store(grown_on.outputs["Instances"], "mmdd_age", b.math("MINIMUM", tau, 1.0, x=3600, y=-1100), "FLOAT",
                   "INSTANCE", x=3800, y=0)
    real = b.node("GeometryNodeRealizeInstances", 3900, 200)
    b.feed(real.inputs["Geometry"], aged)
    dressed = b.node("GeometryNodeSetMaterial", 4000, 200)
    b.feed(dressed.inputs["Geometry"], real.outputs["Geometry"])
    b.feed(dressed.inputs["Material"], gi.outputs["Material"])
    b.feed(go.inputs["Geometry"], dressed.outputs["Geometry"])
    return ng


def ensure_plumage_group():
    if not _current(PLUMAGE_GROUP):
        build_plumage_group()
    return bpy.data.node_groups[PLUMAGE_GROUP]


# --------------------------------------------------------------------------- 1.24: the morph (morph.py)

def build_morph_group():
    """The new outfit at rest, moved BEFORE its armature (morph.py), as Time goes 0 .. 1 (from the big moment):
    Style 0 SHAPE: each point is where ATTR_MORPH takes it (the old outfit's nearest surface) until 0, then less and
    less so, a little past its own place and back by 1; Style 1 SKIRT: the skirt's points (ATTR_SKIRT) are pulled up
    to the Waist (z), Gather as long as they are, and in round her (what reaches out past her hips, a tenth of Height
    from the upright line through Centre) as much, until 0, then the skirt drops (fast, a little bounce) and flares
    out (the hem most, as far as a share of Height) on the way, settled by 1."""
    ng, b = _group(MORPH_GROUP, (
        ("Time", "NodeSocketFloat", -1.0),
        ("Style", "NodeSocketInt", 0),
        ("Waist", "NodeSocketFloat", 1.0),
        ("Centre", "NodeSocketVector", (0.0, 0.0, 1.0)),
        ("Height", "NodeSocketFloat", 1.6),
        ("Gather", "NodeSocketFloat", 0.12),
    ))
    gi = b.node("NodeGroupInput", -2000, 0)
    go = b.node("NodeGroupOutput", 1600, 0)
    t = gi.outputs["Time"]
    tc = b.math("MINIMUM", b.math("MAXIMUM", t, 0.0, x=-1800, y=-300), 1.0, x=-1600, y=-300)
    pos = b.node("GeometryNodeInputPosition", -1800, -500).outputs[0]
    # SHAPE: the way back to its own place, a little past it and back
    settle = b.math("ADD", b.map_range(t, 0.0, 1.0, x=-1400, y=-200, smooth=True), b.math(
        "MULTIPLY", b.math("SINE", b.math("MULTIPLY", tc, 3.1416, x=-1400, y=-400), x=-1200, y=-400), 0.08, x=-1000,
        y=-400), x=-800, y=-300)
    shaped = b.vmath("ADD", pos, b.vmath("SCALE", b.named_attribute(ATTR_MORPH, "FLOAT_VECTOR", x=-1200, y=-700)[0],
                                         scale=b.math("SUBTRACT", 1.0, settle, x=-800, y=-500), x=-600, y=-600),
                     x=-400, y=-500)
    # SKIRT: gathered up at the waist, then dropping, bouncing a little, flaring out on the way
    px, py, pz = b.split_xyz(pos, x=-1600, y=-1000)
    cx, cy, _cz = b.split_xyz(gi.outputs["Centre"], x=-1600, y=-1200)
    dz = b.math("SUBTRACT", pz, gi.outputs["Waist"], x=-1400, y=-1000)
    drop = b.math("SUBTRACT", 1.0, b.math("POWER", b.math("SUBTRACT", 1.0, tc, x=-1400, y=-1400), 2.0, x=-1200,
                                          y=-1400), x=-1000, y=-1400)
    bounce = b.math("MULTIPLY", b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY", tc, 6.2832, x=-1400, y=-1600),
                                                          x=-1200, y=-1600), b.math("SUBTRACT", 1.0, tc, x=-1200,
                                                                                    y=-1750), x=-1000, y=-1650),
                    0.15, x=-800, y=-1650)
    length = b.math("ADD", gi.outputs["Gather"], b.math("MULTIPLY", b.math("SUBTRACT", 1.0, gi.outputs["Gather"],
                                                                         x=-800, y=-1300),
                                                        b.math("ADD", drop, bounce, x=-800, y=-1450), x=-600,
                                                        y=-1350), x=-400, y=-1300)
    depth = b.math("DIVIDE", b.math("MULTIPLY", dz, -1.0, x=-1200, y=-1900),
                   b.math("MULTIPLY", gi.outputs["Height"], 0.25, x=-1200, y=-2050), x=-1000, y=-1950, clamp=True)
    flare = b.math("MULTIPLY_ADD", b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY", tc, 3.1416, x=-1000, y=-2200),
                                                             x=-800, y=-2200), depth, x=-600, y=-2100), 0.4, 1.0,
                   x=-400, y=-2100)
    # (gathered in round her as well as up: whatever reaches out past her waist, a tail or a train, is pulled in as
    # much as the skirt is pulled up, or it would stick out like a plank)
    ox, oy = b.math("SUBTRACT", px, cx, x=-800, y=-900), b.math("SUBTRACT", py, cy, x=-800, y=-1050)
    r = b.vmath("LENGTH", b.combine(ox, oy, 0.0, x=-600, y=-2400), x=-400, y=-2400)
    hips = b.math("MULTIPLY", gi.outputs["Height"], 0.1, x=-600, y=-2550)
    r_new = b.math("MULTIPLY", b.math("ADD", b.math("MINIMUM", r, hips, x=-200, y=-2400), b.math(
        "MULTIPLY", b.math("MAXIMUM", b.math("SUBTRACT", r, hips, x=-400, y=-2650), 0.0, x=-200, y=-2650), length,
        x=0, y=-2600), x=200, y=-2500), flare, x=400, y=-2400)
    spread = b.math("DIVIDE", r_new, b.math("MAXIMUM", r, 1e-6, x=400, y=-2600), x=600, y=-2500)
    dropped = b.combine(b.math("MULTIPLY_ADD", ox, spread, cx, x=-200, y=-900),
                        b.math("MULTIPLY_ADD", oy, spread, cy, x=-200, y=-1050),
                        b.math("MULTIPLY_ADD", dz, length, gi.outputs["Waist"], x=-200, y=-1200), x=0, y=-1000)
    skirt = b.named_attribute(ATTR_SKIRT, "FLOAT", x=-400, y=-1500)[0]
    skirted = b.vmath("ADD", pos, b.vmath("SCALE", b.vmath("SUBTRACT", dropped, pos, x=200, y=-1100), scale=skirt,
                                          x=400, y=-1100), x=600, y=-1000)
    moved = b.switch("VECTOR", b.compare("GREATER_THAN", gi.outputs["Style"], 0.5, x=600, y=-200), shaped, skirted,
                     x=800, y=-500)
    b.feed(go.inputs["Geometry"], b.set_position(gi.outputs["Geometry"], position=moved, x=1200, y=0))
    return ng


def ensure_morph_group():
    if not _current(MORPH_GROUP):
        build_morph_group()
    return bpy.data.node_groups[MORPH_GROUP]


# --------------------------------------------------------------------------- 1.26: the rainbow afterimages

def build_after_group():
    """The rainbow afterimages (afterimage.py): copies of the mesh (its own faces, UVs and materials) where she was.
    Recording holds Spawns snapshots of the mesh's vertices one after another (world space), snapshot s taken at
    frame First + s * Gap. At each frame the Count latest snapshots show (as instances first: the ones not taken yet,
    or long gone, are dropped before they are made real), each moved by Push (away from the camera: the newest, still
    where she is, stays behind her) and drifting Drift (units a frame) for each frame of its age, fading out over
    Count * Gap frames (and in over its first two and a half Gaps); each carries its hue (Hue + s * Hue Step, ATTR_AFTER_HUE) and how much it shows (ATTR_AFTER_FADE) for
    the material. Nothing at all outside the frames they show."""
    ng, b = _group(AFTER_GROUP, (
        ("Recording", "NodeSocketObject"),
        ("First", "NodeSocketFloat", 0.0),
        ("Gap", "NodeSocketFloat", 2.0),
        ("Spawns", "NodeSocketInt", 0),
        ("Count", "NodeSocketInt", 8),
        ("Hue", "NodeSocketFloat", 0.0),
        ("Hue Step", "NodeSocketFloat", 0.07),
        ("Drift", "NodeSocketVector", (0.0, 0.0, 0.0)),
        ("Push", "NodeSocketVector", (0.0, 0.0, 0.0)),
    ))
    gi = b.node("NodeGroupInput", -2200, 0)
    go = b.node("NodeGroupOutput", 1800, 0)
    frame = b.node("GeometryNodeInputSceneTime", -2200, -500).outputs["Frame"]
    gap = b.math("MAXIMUM", gi.outputs["Gap"], 0.01, x=-2000, y=-650)
    # the latest snapshot taken by this frame, the last there is, the oldest still showing
    newest = b.math("FLOOR", b.math("DIVIDE", b.math("SUBTRACT", frame, gi.outputs["First"], x=-2000, y=-500), gap,
                                    x=-1800, y=-500), x=-1600, y=-500)
    last = b.math("SUBTRACT", gi.outputs["Spawns"], 1.0, x=-1800, y=-800)
    oldest = b.math("SUBTRACT", newest, b.math("SUBTRACT", gi.outputs["Count"], 1.0, x=-1800, y=-950), x=-1600,
                    y=-900)
    showing = b.boolean("AND", b.compare("GREATER_EQUAL", newest, 0.0, x=-1400, y=-500),
                        b.compare("LESS_EQUAL", oldest, last, x=-1400, y=-800), x=-1200, y=-600)
    # Count copies of the mesh, each vertex knowing its own index and each copy its number (0: the newest)
    mesh = b.store(gi.outputs["Geometry"], "mmdd_vi", b.node("GeometryNodeInputIndex", -2000, 300).outputs[0],
                   "INT", "POINT", x=-1800, y=200)
    size = b.node("GeometryNodeAttributeDomainSize", -1800, 500, component="MESH")
    b.feed(size.inputs["Geometry"], gi.outputs["Geometry"])
    verts = size.outputs["Point Count"]
    pts = b.node("GeometryNodePoints", -1600, 0)
    b.feed(pts.inputs["Count"], gi.outputs["Count"])
    on = b.node("GeometryNodeInstanceOnPoints", -1400, 200)
    b.feed(on.inputs["Points"], pts.outputs["Geometry"])
    b.feed(on.inputs["Instance"], mesh)
    copies = b.store(on.outputs["Instances"], "mmdd_copy", b.node("GeometryNodeInputIndex", -1400, -100).outputs[0],
                     "INT", "INSTANCE", x=-1200, y=200)
    taken = b.math("SUBTRACT", newest, b.node("GeometryNodeInputIndex", -1200, -200).outputs[0], x=-1000, y=-200)
    unseen = b.boolean("OR", b.compare("LESS_THAN", taken, 0.0, x=-800, y=-150),
                       b.compare("GREATER_THAN", taken, last, x=-800, y=-300), x=-600, y=-200)
    real = b.node("GeometryNodeRealizeInstances", -400, 200)
    b.feed(real.inputs["Geometry"], b.delete(copies, unseen, "INSTANCE", x=-600, y=200))
    # each point where its vertex was in its snapshot, drifted as it has aged
    copy = b.named_attribute("mmdd_copy", "INT", x=-400, y=-400)[0]
    vi = b.named_attribute("mmdd_vi", "INT", x=-400, y=-550)[0]
    s = b.math("SUBTRACT", newest, copy, x=-200, y=-400)
    age = b.math("SUBTRACT", frame, b.math("MULTIPLY_ADD", s, gap, gi.outputs["First"], x=-200, y=-600), x=0,
                 y=-600)
    rec = b.node("GeometryNodeObjectInfo", -400, -900, transform_space="ORIGINAL")
    b.feed(rec.inputs["Object"], gi.outputs["Recording"])
    sample = b.node("GeometryNodeSampleIndex", 0, -900, data_type="FLOAT_VECTOR", domain="POINT")
    b.feed(sample.inputs["Geometry"], rec.outputs["Geometry"])
    b.feed(_enabled(sample.inputs, "Value")[0], b.node("GeometryNodeInputPosition", -200, -1100).outputs[0])
    b.feed(sample.inputs["Index"], b.math("MULTIPLY_ADD", s, verts, vi, x=-200, y=-800))
    where = b.vmath("ADD", b.vmath("ADD", _enabled(sample.outputs, "Value")[0], gi.outputs["Push"], x=200, y=-900),
                    b.vmath("SCALE", gi.outputs["Drift"], scale=age, x=0, y=-1200), x=200, y=-1000)
    moved = b.set_position(real.outputs[0], position=where, x=400, y=200)
    life = b.math("MULTIPLY", gi.outputs["Count"], gap, x=0, y=-1400)
    out_ = b.math("POWER", b.math("SUBTRACT", 1.0, b.math("DIVIDE", age, life, x=200, y=-1400, clamp=True), x=400,
                                  y=-1400), 1.3, x=600, y=-1400)
    in_ = b.map_range(age, 0.0, b.math("MULTIPLY", gap, 2.5, x=200, y=-1600), 0.0, 1.0, x=400, y=-1600, smooth=True)
    fade = b.math("MULTIPLY", out_, in_, x=800, y=-1500)
    hue = b.math("FRACT", b.math("MULTIPLY_ADD", s, gi.outputs["Hue Step"], gi.outputs["Hue"], x=600, y=-1700),
                 x=800, y=-1700)
    shaded = b.store(b.store(moved, ATTR_AFTER_FADE, fade, "FLOAT", "POINT", x=1000, y=200), ATTR_AFTER_HUE, hue,
                     "FLOAT", "POINT", x=1200, y=200)
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", showing, None, shaded, x=1500, y=0))
    return ng


def ensure_after_group():
    if not _current(AFTER_GROUP):
        build_after_group()
    return bpy.data.node_groups[AFTER_GROUP]


# --------------------------------------------------------------------------- 1.51: her twin beside her (twin.py)

TWIN_INPUTS = (
    ("Twin", "NodeSocketObject"),
    ("Plane", "NodeSocketObject"),
    ("New", "NodeSocketBool", False),
    ("Swap", "NodeSocketBool", True),
    ("Shade", "NodeSocketFloat", 0.0),
    ("Dissolve", "NodeSocketFloat", 0.0),
    ("Rise", "NodeSocketFloat", 2.0),
    ("Floor", "NodeSocketFloat", 0.0),
    ("Height", "NodeSocketFloat", 1.6),
    ("Flames", "NodeSocketBool", False),
    ("Flame Aura", "NodeSocketBool", True),
    ("Flame Width", "NodeSocketFloat", 1.0),
    ("Flame Height", "NodeSocketFloat", 0.3),
    ("Flame Density", "NodeSocketFloat", 0.0),
    ("Flame Start", "NodeSocketFloat", 0.0),
    ("Flame Peak", "NodeSocketFloat", 1.0),
    ("Flame End", "NodeSocketFloat", 1e9),
    ("Flame Material", "NodeSocketMaterial"),
    ("Camera", "NodeSocketObject"),
    ("Ember Object", "NodeSocketObject"),
    ("Ember Density", "NodeSocketFloat", 0.0),
    ("Ember Size", "NodeSocketFloat", 0.02),
    ("Ember Band", "NodeSocketFloat", 0.3),
    ("Ember Rise", "NodeSocketFloat", 0.3),
)


def build_twin_group():
    """Her twin beside her (twin.py), one of these for each mesh of the outfits: the Twin (that mesh posed by its
    armature only; this object stands where the mesh does) mirrored in the Plane (an object: the plane through its
    origin across its X axis, which points to the twin's side), without what would land on her side of it.

    It shows what she does not, the front measured as her own meshes measure it (the main Field group, its inputs
    copied from her modifier). Of the new outfit (New): what the front has not reached. Of the old one: with Swap what
    the front has passed and the parts locked to the old model (the two of them swap outfits); without it only those
    locked parts, until the front reaches them (a twin in the new outfit that goes as she changes).

    Faces go at random as Dissolve rises (the twin stepping out of her and back into her); it shows from the Floor up
    as far as Rise says (a share of Height; rest positions, this object's space); Shade is the era the tint paints it
    in (materials.add_tint: 1 its first colour, 0 none). With Flames it burns all over (node_groups._flames, timed by
    the frame: between the frames Flame Start and Flame End, strongest from Flame Peak); Ember Density embers come off
    what the front has just taken from it (the last Ember Band of the front's way), rising Ember Rise and going out."""
    ensure_node_groups()
    ng, b = _group(TWIN_GROUP, TWIN_INPUTS + FIELD_INPUTS)
    gi = b.node("NodeGroupInput", -3000, 0)
    go = b.node("NodeGroupOutput", 9000, 0)
    twin = b.node("GeometryNodeObjectInfo", -2800, 400, transform_space="RELATIVE")
    b.feed(twin.inputs["Object"], gi.outputs["Twin"])
    plane = b.node("GeometryNodeObjectInfo", -2800, 800, transform_space="RELATIVE")
    b.feed(plane.inputs["Object"], gi.outputs["Plane"])
    turned = b.node("ShaderNodeVectorRotate", -2600, 800, rotation_type="EULER_XYZ")
    turned.inputs["Vector"].default_value = (1.0, 0.0, 0.0)
    b.feed(turned.inputs["Rotation"], plane.outputs["Rotation"])
    way, on_plane = turned.outputs[0], plane.outputs["Location"]
    me = _self_info(b, -2800, 1200)

    # what of this mesh the twin wears now
    field = _field_node(b, bpy.data.node_groups[FIELD_GROUP], gi, -2800, -300)
    d, radius = field["Distance"], field["Radius"]
    passed = b.compare("LESS_EQUAL", d, radius, x=-2500, y=-300)
    ahead = b.boolean("NOT", passed, x=-2300, y=-300)
    lock = b.named_attribute(ATTR_LOCK, "BOOLEAN", x=-2800, y=-800)[0]
    free = b.boolean("NOT", lock, x=-2500, y=-800)
    of_new = b.boolean("AND", free, ahead, x=-2100, y=-500)
    of_old = b.switch("BOOLEAN", gi.outputs["Swap"], b.boolean("AND", lock, ahead, x=-2300, y=-1000),
                      b.boolean("OR", lock, passed, x=-2300, y=-1150), x=-2100, y=-1050)
    worn = b.switch("BOOLEAN", gi.outputs["New"], of_old, of_new, x=-1900, y=-800)
    # ... less the faces gone at random (Dissolve) and what is above where it has risen to
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-2800, y=-1500)
    still = b.switch("VECTOR", has_rest, b.node("GeometryNodeInputPosition", -2800, -1650).outputs[0], rest, x=-2600,
                     y=-1550)
    dice = b.white_noise(b.vmath("SCALE", b.on_domain(still, "FACE", "FLOAT_VECTOR", x=-2400, y=-1550), scale=5.71,
                                 x=-2200, y=-1550), x=-2000, y=-1550)[0]
    faded = b.compare("LESS_THAN", dice, gi.outputs["Dissolve"], x=-1800, y=-1550)
    top = b.math("MULTIPLY_ADD", gi.outputs["Rise"], gi.outputs["Height"], gi.outputs["Floor"], x=-2400, y=-1950)
    above = b.compare("GREATER_THAN", b.split_xyz(still, x=-2400, y=-1750)[2], top, x=-2200, y=-1850)
    unseen = b.boolean("OR", faded, above, x=-1600, y=-1700)
    body = b.delete(twin.outputs["Geometry"], b.boolean("OR", b.boolean("NOT", worn, x=-1700, y=-800), unseen,
                                                         x=-1400, y=-1000), "FACE", x=-1200, y=400)

    def mirrored(geometry, x, y):
        """`geometry` mirrored in the plane, without what would land on her side of it."""
        position = b.node("GeometryNodeInputPosition", x, y - 300).outputs[0]
        depth = b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", position, on_plane, x=x + 200, y=y - 300), way, x=x + 400,
                        y=y - 300)
        there = b.delete(geometry, b.compare("GREATER_THAN", depth, 0.0, x=x + 600, y=y - 300), "POINT", x=x + 800,
                         y=y)
        return b.set_position(there, offset=b.vmath("SCALE", way, scale=b.math("MULTIPLY", depth, -2.0, x=x + 600,
                                                                                y=y - 450), x=x + 800, y=y - 450),
                              x=x + 1000, y=y)

    flipped = b.node("GeometryNodeFlipFaces", 200, 400)
    b.feed(flipped.inputs["Mesh"], mirrored(body, -1000, 400))
    marked = b.store(b.store(flipped.outputs["Mesh"], "mmdd_era", gi.outputs["Shade"], x=400, y=400), "mmdd_era_fade",
                     1.0, x=600, y=400)
    # the fire twin: flames all over it (by the frame), embers off what the front has just taken from it
    frame = b.node("GeometryNodeInputSceneTime", 800, -600).outputs["Frame"]
    fire = _flames(b, gi, marked, d, frame, me, 1000, -1000)
    age = b.math("SUBTRACT", radius, d, x=-2300, y=-2400)
    band = b.math("MAXIMUM", gi.outputs["Ember Band"], 1e-4, x=-2300, y=-2550)
    was = b.switch("BOOLEAN", gi.outputs["New"], lock, free, x=-2100, y=-2250)  # (what of this mesh the twin wore)
    shed = b.boolean("AND", b.boolean("AND", was, passed, x=-1900, y=-2300),
                     b.boolean("AND", b.compare("LESS_THAN", age, band, x=-2100, y=-2450),
                               b.boolean("NOT", unseen, x=-1400, y=-1850), x=-1900, y=-2500), x=-1700, y=-2400)
    lost = b.separate(twin.outputs["Geometry"], shed, "FACE", x=-1500, y=-2400)[0]
    spread = b.node("GeometryNodeDistributePointsOnFaces", -1300, -2400, distribute_method="RANDOM")
    b.feed(spread.inputs["Mesh"], lost)
    b.feed(spread.inputs["Density"], gi.outputs["Ember Density"])
    spread.inputs["Seed"].default_value = 23
    # (on the points: how far along the band each is, 0 as the front takes it .. 1 gone out)
    t = b.math("DIVIDE", age, band, x=-1100, y=-2700, clamp=True)
    rnd, rnd_c = b.white_noise(b.vmath("SCALE", still, scale=9.13, x=-1300, y=-2900), x=-1100, y=-2900)
    lively = b.math("MULTIPLY_ADD", rnd, 0.8, 0.6, x=-900, y=-2900)
    up = _unrotate(b, me, (0.0, 0.0, 1.0), -1100, -3200)
    lift = b.vmath("SCALE", up, scale=b.math("MULTIPLY", b.math("MULTIPLY", t, lively, x=-700, y=-2800),
                                             gi.outputs["Ember Rise"], x=-500, y=-2800), x=-300, y=-3000)
    drift = b.vmath("SCALE", b.vmath("SUBTRACT", rnd_c, (0.5, 0.5, 0.5), x=-900, y=-3100),
                    scale=b.math("MULTIPLY", t, b.math("MULTIPLY", gi.outputs["Ember Rise"], 0.5, x=-700, y=-3250),
                                 x=-500, y=-3200), x=-300, y=-3200)
    risen = b.set_position(spread.outputs["Points"], offset=b.vmath("ADD", lift, drift, x=-100, y=-3100), x=100,
                           y=-2400)
    size = b.math("MULTIPLY", gi.outputs["Ember Size"], b.math("MULTIPLY", b.math("SUBTRACT", 1.0, t, x=-700,
                                                                                  y=-3450), lively, x=-500, y=-3450),
                  x=-300, y=-3450)
    embers = _instances(b, mirrored(risen, 300, -2400), _shape(b, gi, "Ember Object", 1300, -2800),
                        b.vmath("SCALE", rnd_c, scale=6.2832, x=1300, y=-3000), size, 1500, -2400)
    glowing = b.boolean("AND", b.boolean("NOT", gi.outputs["Swap"], x=1300, y=-2100),
                        b.compare("GREATER_THAN", gi.outputs["Ember Density"], 0.0, x=1300, y=-2250), x=1500,
                        y=-2150)
    b.feed(go.inputs["Geometry"], b.join([marked, fire, b.switch("GEOMETRY", glowing, None, embers, x=1700,
                                                                 y=-2300)], x=8600, y=0))
    return ng


def ensure_twin_group():
    ensure_node_groups()  # (it holds the main Field group)
    if not _current(TWIN_GROUP):
        build_twin_group()
    return bpy.data.node_groups[TWIN_GROUP]


def remove_twin_assets():
    """The twin's group (twin.py), once no twin uses it."""
    ng = bpy.data.node_groups.get(TWIN_GROUP)
    if ng is not None and ng.users == 0:
        bpy.data.node_groups.remove(ng)
