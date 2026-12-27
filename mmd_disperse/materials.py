"""Wire, particle and goo materials, and what we inject into the outfits' own materials: the glowing rim, the
hologram, the glowing inside (back faces near the cut), the dark undersuit, the old outfit's surface ahead of the
edge (black veins, frost, char, ink, stone, gold, silk, digital rain) and the husk it leaves behind; the flames, the
lotus, the soul rings and the shockwave."""

import math

import bpy

from .node_groups import (ATTR_ACROSS, ATTR_AHEAD, ATTR_AXIS, ATTR_BAND, ATTR_BEAM, ATTR_CARD, ATTR_CUT, ATTR_DIR,
                          ATTR_DOMAIN, ATTR_EDGE, ATTR_FLAME,
                          ATTR_FLAME_CARD, ATTR_FLAME_SEED, ATTR_FRAME, ATTR_GROUND, ATTR_HOLO, ATTR_HUSK, ATTR_LAYER,
                          ATTR_PAINT, ATTR_PETAL, ATTR_REST, ATTR_SCREEN, ATTR_SCREEN_STYLE, ATTR_SHADOW, ATTR_SMOKE,
                          ATTR_SHELL, ATTR_SHELL_DIR, ATTR_SOUL, ATTR_SPIRIT, ATTR_TRAIL, ATTR_WATER)

WIRE_MATERIAL = "MMD Disperse Wire"
RIBBON_MATERIAL = "MMD Disperse Ribbon"
PARTICLE_MATERIAL = "MMD Disperse Particle"
GOO_MATERIAL = "MMD Disperse Goo"
TONGUE_MATERIAL = "MMD Disperse Tongue"  # 1.29: the symbiote's tongue (roar.py)
SLIME_MATERIAL = "MMD Disperse Slime"  # 1.31: the strands of slime between its jaws (roar.py)
FANG_MATERIAL = "MMD Disperse Fang"  # 1.33: the symbiote's 3D fangs (roar.py)
DROOL_MATERIAL = "MMD Disperse Drool"  # 1.33: the drool off its tongue (roar.py)
COIN_MATERIAL = "MMD Disperse Coin"
ICE_MATERIAL = "MMD Disperse Ice"
CARD_MATERIAL = "MMD Disperse Card"
BAT_MATERIAL = "MMD Disperse Bat"
INK_MATERIAL = "MMD Disperse Ink"
RING_MATERIAL = "MMD Disperse Ring Glow"
SMOKE_MATERIAL = "MMD Disperse Smoke"
PUFF_MATERIAL = "MMD Disperse Puff"  # 1.20, fumble.py
DUST_MATERIAL = "MMD Disperse Dust"  # the shockwave's dust: the smoke's puffs in a dusty grey
OUTLINE_MATERIAL = "MMD Disperse Outline"
SCREEN_MATERIAL = "MMD Disperse Screen"
ARC_MATERIAL = "MMD Disperse Lightning"
BEAM_MATERIAL = "MMD Disperse Beam"
SILK_MATERIAL = "MMD Disperse Silk"
PEBBLE_MATERIAL = "MMD Disperse Pebble"
FLAME_MATERIAL = "MMD Disperse Flame"
LOTUS_MATERIAL = "MMD Disperse Lotus"
SOUL_MATERIAL = "MMD Disperse Soul Ring"
SHOCK_MATERIAL = "MMD Disperse Shockwave"
GLOW = "MMDD Edge"  # prefix of every node we add to a user material
P_GLOW = "mmd_disperse_glow"
HOLO = "MMDD Holo"
P_HOLO = "mmd_disperse_holo"
P_BLEND = "mmd_disperse_blend"  # blend mode to restore (legacy EEVEE needs Hashed for the hologram)
INNER = "MMDD Inner"
P_INNER = "mmd_disperse_inner"
LAYER = "MMDD Layer"
P_LAYER = "mmd_disperse_layer"
LAYER_REVISION = 8  # bumped when the undersuit's nodes change (1.41: the muscle; 1.29: the snap back, the roaring mouth; 1.31: the goo
# streaming in as it snaps back; 1.33: the face's lips round the eyes, rounded glossy teeth, the jaw dropping; 1.35: the
# split mask's opening up to her brow; 1.37: the eyes turning evil; 1.51: a mask on her face alone, its stripes): made again
RETRACT_FLOW = 0.55  # 1.31: the goo's smears and veins come this share of the way in to her chest as it snaps back
SWALLOW = "MMDD Swallow"  # 1.34 (swallow.py): her hair turning into wet goo as the symbiote swallows it
EVIL = "MMDD Evil"  # 1.37 (evil.py): a creature's own white eyes turning a glowing evil colour
P_EVIL = "mmd_disperse_evil"
EVIL_REVISION = 1
EVIL_REACH = 1.4  # an evil eye's colour spreads from its middle (0) past its edge (1) to this ...
EVIL_EDGE = 0.35  # ... its spreading front this soft
EVIL_FALL = (1.25, 0.5)  # ... and glows this much at its middle, this much less at its edge
EVIL_GLOSS = (0.3, 0.2)  # ... wet: a white reflection this strong, this rough
P_SWALLOW = "mmd_disperse_swallow_coat"
SWALLOW_GLOSS = (0.12, 0.6)  # its roughness and specular (under a clear coat)
SURFACE = "MMDD Surface"
P_SURFACE = "mmd_disperse_surface"  # the style the surface nodes were made for
SURFACE_STYLES = ("VEINS", "FROST", "CHAR", "INK", "STONE", "GOLD", "SILK", "CODE", "PAPERCUT", "TATTOO", "LED",
                  "EPAPER", "GEM", "CORAL")
CORAL_TILE = 10.0  # (1.41) the reaction-diffusion pattern repeats every this many surface cells
P_SURFACE_BLEND = "mmd_disperse_surface_blend"  # blend mode to put back once the paper cut is gone (before 4.2)
CODE_ROW = 1.4  # a glyph of the digital rain is this many times as tall as it is wide
PAINT = "MMDD Paint"
P_PAINT = "mmd_disperse_paint"
P_REFRACT = "mmd_disperse_refract"  # material settings to put back once the clear ice is gone
SHADOW = "MMDD Shadow"
UMBRA = "MMDD Umbra"  # 1.47 (umbra.py): her shadow changes first - shadow rays let through her in a window of frames
P_UMBRA = "mmd_disperse_umbra"  # (on a material: the shadow mode to put back)
P_SHADOW = "mmd_disperse_shadow"
HUSK = "MMDD Husk"
P_HUSK = "mmd_disperse_husk"
P_HUSK_BLEND = "mmd_disperse_husk_blend"  # blend mode to put back once the husk is gone (it needs Hashed before 4.2)
ICE_IOR = 1.31

# The shader nodes we splice in front of a material output always run in this order, whatever order they are added
# in: the surface ahead of the edge and the undersuit (replace the surface) -> inner glow (replaces it on back faces) ->
# hologram -> the husk -> edge glow (added on top) -> the black shadow (rising from the shadow: replaces everything).
# (name prefix of the node, its pass-through input), first to last.
TINT = "MMDD Tint"  # 1.13 (tint.py): the outfit recoloured (face change, colour tug) and the dancers of every era
P_TINT = "mmd_disperse_tint"
TINT_SLOTS = 8  # colours in the tint's palette
PRINT = "MMDD Print"  # 1.14 (printer.py): the newest layers of the print glowing hot, the lines between the layers
P_PRINT = "mmd_disperse_print"
REAL = "MMDD Real"  # 1.14 (dimension.py): the realistic look, a Principled BSDF made from the MMD material
P_REAL = "mmd_disperse_real"
P_REAL_SAVED = "mmd_disperse_real_saved"  # 1.25: the blend / shadow modes the cel look's outlines changed, to put back
CEL_OUTLINE = "mmdd_outline"  # 1.25: 1 on the cel look's outline shell (cover_nodes.ATTR_OUTLINE)
PORCELAIN = "MMDD Porcelain"  # 1.16 (puppet.py): the marionette's old outfit turned to white porcelain
P_PORCELAIN = "mmd_disperse_porcelain"
LEATHER = "MMDD Leather"  # 1.16 (shadowplay.py): pressed flat, dyed leather lit from behind, flowers cut out
P_LEATHER = "mmd_disperse_leather"
P_LEATHER_BLEND = "mmd_disperse_leather_blend"  # blend mode to put back (Hashed before 4.2)
OIL = "MMDD Oil"  # 1.16 (shadowplay.py, into the painting): pressed flat, painted in oils on the canvas
P_OIL = "mmd_disperse_oil"
LINING = "MMDD Lining"  # 1.19 (peel.py): the lining inside the torn cloth, on the twins only
P_LINING = "mmd_disperse_lining"  # on the materials it is spliced into
LINING_ON = "mmdd_lining"  # on peel.py's twins (an object attribute the splice reads): 1 ...
LINING_SCALE = "mmdd_lining_scale"  # ... and the crests on the lining a unit
LINING_ERA = "mmdd_era_amount"  # 1.21, on a layer of peel.py's: how much its outside takes the colour of its age ...
LINING_ERA_COLOR = "mmdd_era_color"  # ... which colour
LINING_GLOSS = "mmdd_gloss"  # 1.22, on the twins' geometry (a point attribute of the group): how glossy it has got
LINING_HEAT = "mmdd_heat"  # 1.23, ... how hot the cracks of the chunks are (cover_nodes.ATTR_HEAT) ...
LINING_CELLS = "mmdd_cell_co"  # ... and where it is in the cells the chunks are (cover_nodes.ATTR_CELL_CO)
# (the balloon of Inflate and Pop, the wax of Melt Away)
SWEAT = "MMDD Sweat"  # 1.18 (sweat.py): a wet sheen and beads of sweat on the old outfit, added on top
P_SWEAT = "mmd_disperse_sweat"
GHOST = "MMDD Ghost"  # 1.16 (ghost.py): she turns see-through from the feet up, a rim of light flowing up her
P_GHOST = "mmd_disperse_ghost"
P_GHOST_BLEND = "mmd_disperse_ghost_blend"  # blend mode to put back once the ghost is gone (Hashed before 4.2)
_CHAIN = ((REAL + " Cel Mix", 1), (REAL + " Mix", 1), (PORCELAIN + " Mix", 1), (LEATHER + " Mix", 1), (OIL + " Mix", 1), (SURFACE + " Mix", 1), (EVIL + " Mix", 1), (LAYER + " Mix", 1), (SWALLOW + " Mix", 1), (PAINT + " Mix", 1), (TINT + " Mix", 1),
          (INNER + " Mix", 1), (HOLO + " Mix", 1),
          (HUSK + " Mix", 1), (GLOW + " Add", 0), (PRINT + " Add", 0), (SWEAT + " Add", 0), (LINING + " Mix", 1), (GHOST + " Mix", 1),
          (SHADOW + " Mix", 1), (UMBRA + " Mix", 1))


def _set_input(node, names, value):
    for name in names:
        sock = node.inputs.get(name)
        if sock is not None:
            sock.default_value = value
            return


def _refraction(mat, on):
    """Let EEVEE refract through `mat` (clear ice): raytraced transmission (4.2+) or screen space refraction with
    alpha-hashed blending (before). Off puts back what the material had."""
    if on and P_REFRACT not in mat:
        if hasattr(mat, "use_raytrace_refraction"):  # EEVEE Next
            mat[P_REFRACT] = {"use_raytrace_refraction": int(mat.use_raytrace_refraction)}
            mat.use_raytrace_refraction = True
        elif hasattr(mat, "use_screen_refraction"):
            mat[P_REFRACT] = {"use_screen_refraction": int(mat.use_screen_refraction), "blend_method": mat.blend_method}
            mat.use_screen_refraction = True
            if mat.blend_method == "OPAQUE":
                mat.blend_method = "HASHED"
    elif not on and P_REFRACT in mat:
        for name, value in mat[P_REFRACT].to_dict().items():
            setattr(mat, name, bool(value) if name.startswith("use_") else value)
        del mat[P_REFRACT]


def enable_refraction(scene):
    """Scene settings EEVEE needs to refract through clear ice: raytracing (4.2+) or screen space reflections with
    refraction (before). Returns True when something was turned on."""
    ee = scene.eevee
    changed = False
    for name in ("use_raytracing", "use_ssr", "use_ssr_refraction"):
        if hasattr(ee, name) and not getattr(ee, name):
            setattr(ee, name, True)
            changed = True
    return changed


def _new(nt, idname, name, x, y, **props):
    node = nt.nodes.new(idname)
    node.name = name
    node.label = name
    node.location = (x, y)
    for key, value in props.items():
        setattr(node, key, value)
    return node


def ensure_wire_material(settings):
    mat = bpy.data.materials.get(WIRE_MATERIAL)
    if mat is None:
        mat = bpy.data.materials.new(WIRE_MATERIAL)
        if mat.node_tree is None:  # Blender 5.0+ always has a node tree
            mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = _new(nt, "ShaderNodeOutputMaterial", "Output", 600, 0)
        bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "MMDD_BSDF", 250, 0)
        attr = _new(nt, "ShaderNodeAttribute", "Edge", -500, -250,
                    attribute_type="GEOMETRY", attribute_name=ATTR_EDGE)
        # Brightest where the wire is thickest, i.e. right at the boundary.
        falloff = _new(nt, "ShaderNodeMath", "Falloff", -300, -250, operation="POWER")
        falloff.inputs[1].default_value = 3.0
        floor = _new(nt, "ShaderNodeMath", "Floor", -100, -250, operation="MULTIPLY_ADD")
        floor.inputs[1].default_value = 0.9
        floor.inputs[2].default_value = 0.1
        strength = _new(nt, "ShaderNodeValue", "MMDD_Strength", -100, -450)
        glow = _new(nt, "ShaderNodeMath", "Glow", 80, -300, operation="MULTIPLY")
        # outputs[2] is "Fac" before Blender 5.0 and "Factor" after.
        nt.links.new(attr.outputs[2], falloff.inputs[0])
        nt.links.new(falloff.outputs[0], floor.inputs[0])
        nt.links.new(floor.outputs[0], glow.inputs[0])
        nt.links.new(strength.outputs[0], glow.inputs[1])
        nt.links.new(glow.outputs[0], bsdf.inputs["Emission Strength"])
        # The wires are light, not matter: keep them out of shadow rays, or they print a
        # dark lace onto the skin next to the glowing band.
        light_path = _new(nt, "ShaderNodeLightPath", "Light Path", 250, 300)
        clear = _new(nt, "ShaderNodeBsdfTransparent", "Shadow Clear", 250, 150)
        mix = _new(nt, "ShaderNodeMixShader", "No Shadow", 450, 0)
        nt.links.new(light_path.outputs["Is Shadow Ray"], mix.inputs[0])
        nt.links.new(bsdf.outputs[0], mix.inputs[1])
        nt.links.new(clear.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
        out.location = (650, 0)
        if hasattr(mat, "use_transparent_shadow"):  # EEVEE (4.2+) honours it per material
            mat.use_transparent_shadow = True
        if bpy.app.version < (4, 2, 0):  # legacy EEVEE ignores "Is Shadow Ray"
            mat.shadow_method = "NONE"
        _set_input(bsdf, ("Metallic",), 1.0)
        _set_input(bsdf, ("Roughness",), 0.25)
    update_wire_material(mat, settings)
    return mat


def update_wire_material(mat, settings):
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    bsdf = nodes.get("MMDD_BSDF")
    if bsdf is not None:
        _set_input(bsdf, ("Base Color",), tuple(settings.wire_color) + (1.0,))
        _set_input(bsdf, ("Emission Color", "Emission"), tuple(settings.glow_color) + (1.0,))
    strength = nodes.get("MMDD_Strength")
    if strength is not None:
        strength.outputs[0].default_value = settings.glow_strength
    mat.diffuse_color = tuple(settings.glow_color) + (1.0,)


def ensure_ribbon_material():
    """Light ribbons: pure glow in the glow colour, invisible to shadow rays."""
    mat = bpy.data.materials.get(RIBBON_MATERIAL)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(RIBBON_MATERIAL)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 600, 0)
    emission = _new(nt, "ShaderNodeEmission", "MMDD_Emission", 100, 0)
    light_path = _new(nt, "ShaderNodeLightPath", "Light Path", 100, 300)
    clear = _new(nt, "ShaderNodeBsdfTransparent", "Shadow Clear", 100, 150)
    mix = _new(nt, "ShaderNodeMixShader", "No Shadow", 350, 0)
    nt.links.new(light_path.outputs["Is Shadow Ray"], mix.inputs[0])
    nt.links.new(emission.outputs[0], mix.inputs[1])
    nt.links.new(clear.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    if hasattr(mat, "use_transparent_shadow"):
        mat.use_transparent_shadow = True
    if bpy.app.version < (4, 2, 0):
        mat.shadow_method = "NONE"
    return mat


def update_ribbon_material(settings):
    mat = bpy.data.materials.get(RIBBON_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    emission = mat.node_tree.nodes.get("MMDD_Emission")
    if emission is not None:
        emission.inputs["Color"].default_value = tuple(settings.glow_color) + (1.0,)
        emission.inputs["Strength"].default_value = settings.ribbon_strength
    mat.diffuse_color = tuple(settings.glow_color) + (1.0,)


def _no_shadow(mat):
    """Light, not matter: keep a glowing material out of the shadows."""
    if hasattr(mat, "use_transparent_shadow"):
        mat.use_transparent_shadow = True
    if bpy.app.version < (4, 2, 0):
        mat.shadow_method = "NONE"


def ensure_ring_material():
    """The front's decoration (magic circle, sparks, comet): pure glow in the glow colour, as bright as the stored
    disperse_edge says (it fades in and out with the front), invisible to shadow rays."""
    return _glow_material(RING_MATERIAL)


def ensure_arc_material():
    """Lightning (the arcs and the strike): pure glow like the ring's, as bright as the arcs' disperse_edge says."""
    return _glow_material(ARC_MATERIAL)


def update_arc_material(settings):
    mat = bpy.data.materials.get(ARC_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Emission"].inputs["Color"].default_value = tuple(settings.glow_color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = settings.arc_strength
    mat.diffuse_color = tuple(settings.glow_color) + (1.0,)


def _glow_material(name):
    """Pure glow (the value MMDD_Emission's colour) as bright as disperse_edge times the value MMDD_Strength,
    invisible to shadow rays."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 600, 0)
    attr = _new(nt, "ShaderNodeAttribute", "Glow", -400, -150, attribute_type="GEOMETRY", attribute_name=ATTR_EDGE)
    strength = _new(nt, "ShaderNodeValue", "MMDD_Strength", -400, -350)
    amount = _new(nt, "ShaderNodeMath", "Amount", -150, -200, operation="MULTIPLY")
    nt.links.new(attr.outputs[2], amount.inputs[0])  # "Fac" / "Factor"
    nt.links.new(strength.outputs[0], amount.inputs[1])
    emission = _new(nt, "ShaderNodeEmission", "MMDD_Emission", 100, 0)
    nt.links.new(amount.outputs[0], emission.inputs["Strength"])
    light_path = _new(nt, "ShaderNodeLightPath", "Light Path", 100, 300)
    clear = _new(nt, "ShaderNodeBsdfTransparent", "Shadow Clear", 100, 150)
    mix = _new(nt, "ShaderNodeMixShader", "No Shadow", 350, 0)
    nt.links.new(light_path.outputs["Is Shadow Ray"], mix.inputs[0])
    nt.links.new(emission.outputs[0], mix.inputs[1])
    nt.links.new(clear.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    _no_shadow(mat)
    return mat


def ensure_screen_material():
    """The front's glowing panel and TV static (mmdd_screen: x, y across the sheet in -1 .. 1, z the frame;
    mmdd_screen_style: 0 panel, 1 static). The panel: a faint see-through screen with a grid and a scan band rolling
    down it. The static: grey snow changing every frame over scan lines, tinted a little in the glow colour. Both fade
    out towards their borders and with disperse_edge."""
    mat = bpy.data.materials.get(SCREEN_MATERIAL)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(SCREEN_MATERIAL)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 1600, 0)

    def math(op, a, b=None, c=None, x=0, y=0, clamp=False):
        n = _new(nt, "ShaderNodeMath", "%s %d %d" % (op, x, y), x, y, operation=op, use_clamp=clamp)
        for sock, value in ((n.inputs[0], a), (n.inputs[1], b), (n.inputs[2], c)):
            if isinstance(value, bpy.types.NodeSocket):
                nt.links.new(value, sock)
            elif value is not None:
                sock.default_value = value
        return n.outputs[0]

    screen = _new(nt, "ShaderNodeAttribute", "Screen", -1400, 0, attribute_type="GEOMETRY",
                  attribute_name=ATTR_SCREEN)
    style = _new(nt, "ShaderNodeAttribute", "Style", -1400, -300, attribute_type="GEOMETRY",
                 attribute_name=ATTR_SCREEN_STYLE).outputs[2]
    glow = _new(nt, "ShaderNodeAttribute", "Glow", -1400, -500, attribute_type="GEOMETRY",
                attribute_name=ATTR_EDGE).outputs[2]
    xyz = _new(nt, "ShaderNodeSeparateXYZ", "Across", -1200, 0)
    nt.links.new(screen.outputs["Vector"], xyz.inputs[0])
    sx, sy, t = xyz.outputs[0], xyz.outputs[1], xyz.outputs[2]
    # fade towards the border
    border = math("MAXIMUM", math("ABSOLUTE", sx, x=-1000, y=200), math("ABSOLUTE", sy, x=-1000, y=50), x=-800, y=150)
    soft = math("SUBTRACT", 1.0, math("POWER", math("MINIMUM", border, 1.0, x=-600, y=150), 6.0, x=-400, y=150),
                x=-200, y=150)

    def grid_line(value, count, x, y):
        cell = math("FRACT", math("MULTIPLY", value, count, x=x, y=y), x=x + 200, y=y)
        return math("GREATER_THAN", math("ABSOLUTE", math("SUBTRACT", cell, 0.5, x=x + 400, y=y), x=x + 600, y=y),
                    0.475, x=x + 800, y=y)

    grid = math("MAXIMUM", grid_line(sx, 4.0, -1000, -800), grid_line(sy, 9.0, -1000, -950), x=0, y=-850)
    # one bright band rolling down the panel (y runs -1 .. 1, so fract(y/2 - t) passes 0.5 once)
    roll = math("FRACT", math("ADD", math("MULTIPLY", sy, 0.5, x=-1000, y=-1300), math("MULTIPLY", t, -0.015, x=-1000,
                                                                                         y=-1450), x=-800, y=-1350),
                x=-600, y=-1350)
    band = math("SUBTRACT", 1.0, math("MULTIPLY", math("ABSOLUTE", math("SUBTRACT", roll, 0.5, x=-400, y=-1350),
                                                      x=-200, y=-1350), 12.0, x=0, y=-1350, clamp=True), x=200,
                y=-1350, clamp=True)
    panel_alpha = math("ADD", math("MULTIPLY_ADD", grid, 0.3, 0.06, x=200, y=-850), math("MULTIPLY", band, 0.2,
                                                                                         x=200, y=-1000), x=400,
                       y=-900)
    panel_light = math("ADD", math("MULTIPLY_ADD", grid, 1.0, 0.25, x=200, y=-1150), math("MULTIPLY", band, 1.2, x=200,
                                                                                         y=-1500), x=400, y=-1200)
    # static: snow on cells of the sheet, new every frame, over scan lines
    cells = _new(nt, "ShaderNodeCombineXYZ", "Cells", -800, -1800)
    nt.links.new(math("FLOOR", math("MULTIPLY", sx, 90.0, x=-1200, y=-1700), x=-1000, y=-1700), cells.inputs[0])
    nt.links.new(math("FLOOR", math("MULTIPLY", sy, 160.0, x=-1200, y=-1900), x=-1000, y=-1900), cells.inputs[1])
    snow = _new(nt, "ShaderNodeTexWhiteNoise", "Snow", -600, -1800, noise_dimensions="4D")
    nt.links.new(cells.outputs[0], snow.inputs["Vector"])
    nt.links.new(t, snow.inputs["W"])
    lines = math("MULTIPLY_ADD", math("SINE", math("MULTIPLY", sy, 420.0, x=-600, y=-2100), x=-400, y=-2100), 0.2, 0.8,
                 x=-200, y=-2100)
    static_alpha = math("MULTIPLY_ADD", snow.outputs[0], 0.3, 0.08, x=0, y=-1800)
    static_light = math("MULTIPLY", math("MULTIPLY_ADD", snow.outputs[0], 0.8, 0.15, x=0, y=-1950), lines, x=200,
                        y=-2000)
    alpha = math("ADD", panel_alpha, math("MULTIPLY", math("SUBTRACT", static_alpha, panel_alpha, x=600, y=-1600),
                                          style, x=800, y=-1600), x=1000, y=-1500)
    light = math("ADD", panel_light, math("MULTIPLY", math("SUBTRACT", static_light, panel_light, x=600, y=-1900),
                                          style, x=800, y=-1900), x=1000, y=-1800)
    alpha = math("MULTIPLY", math("MULTIPLY", alpha, soft, x=1200, y=-1400), glow, x=1400, y=-1400, clamp=True)
    strength = _new(nt, "ShaderNodeValue", "MMDD_Strength", 1000, -2100)
    light = math("MULTIPLY", math("MULTIPLY", light, glow, x=1200, y=-1900), strength.outputs[0], x=1400, y=-1950)
    tint = _new(nt, "ShaderNodeRGB", "MMDD_Color", 600, -2300)
    color = _lerp(nt, tint.outputs[0], (0.85, 0.87, 0.9), math("MULTIPLY", style, 0.7, x=800, y=-2400), "Tint",
                  1000, -2300)
    emission = _new(nt, "ShaderNodeEmission", "Emission", 1300, -2200)
    nt.links.new(color, emission.inputs["Color"])
    nt.links.new(light, emission.inputs["Strength"])
    clear = _new(nt, "ShaderNodeBsdfTransparent", "Clear", 1300, -2400)
    mix = _new(nt, "ShaderNodeMixShader", "Cover", 1450, -2300)
    nt.links.new(alpha, mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(emission.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    if bpy.app.version < (4, 2, 0):  # legacy EEVEE ignores transparency otherwise
        mat.blend_method = "HASHED"
    _no_shadow(mat)
    return mat


def ensure_beam_material():
    """The transporter beam's column (ATTR_BEAM: x, y round it, z up it): see-through light in the glow colour, in
    streaks up it that shimmer (a noise round it and up it, changing with the frame), brighter towards its sides,
    where you look through more of it, and fading out at the top and the bottom; as bright as disperse_edge says (it
    fades in and out). Invisible to shadow rays."""
    mat = bpy.data.materials.get(BEAM_MATERIAL)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(BEAM_MATERIAL)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 1400, 0)
    beam = _new(nt, "ShaderNodeAttribute", "Beam", -1400, 0, attribute_type="GEOMETRY", attribute_name=ATTR_BEAM)
    frame = _new(nt, "ShaderNodeAttribute", "Frame", -1400, -250, attribute_type="GEOMETRY",
                 attribute_name=ATTR_FRAME).outputs[2]
    glow = _new(nt, "ShaderNodeAttribute", "Glow", -1400, -450, attribute_type="GEOMETRY",
                attribute_name=ATTR_EDGE).outputs[2]
    xyz = _new(nt, "ShaderNodeSeparateXYZ", "Round", -1200, 0)
    nt.links.new(beam.outputs["Vector"], xyz.inputs[0])
    around = _new(nt, "ShaderNodeCombineXYZ", "Around", -1000, 100)
    for i, k in enumerate((2.5, 2.5, 0.5)):
        nt.links.new(_math(nt, "Beam", "MULTIPLY", xyz.outputs[i], k, x=-1100, y=100 - 150 * i), around.inputs[i])
    streak = _new(nt, "ShaderNodeTexNoise", "Streaks", -800, 100, noise_dimensions="4D")
    nt.links.new(around.outputs[0], streak.inputs["Vector"])
    nt.links.new(_math(nt, "Beam", "MULTIPLY", frame, 0.03, x=-1000, y=-150), streak.inputs["W"])
    streak.inputs["Scale"].default_value = 1.0
    streak.inputs["Detail"].default_value = 1.0
    streaks = _new(nt, "ShaderNodeMapRange", "Streak Level", -600, 100, interpolation_type="SMOOTHSTEP")
    nt.links.new(streak.outputs[0], streaks.inputs[0])
    streaks.inputs[1].default_value = 0.4
    streaks.inputs[2].default_value = 0.68
    h = xyz.outputs[2]
    rise = _new(nt, "ShaderNodeMapRange", "Bottom", -800, -350, interpolation_type="SMOOTHSTEP")
    nt.links.new(h, rise.inputs[0])
    rise.inputs[2].default_value = 0.1
    fall = _new(nt, "ShaderNodeMapRange", "Top", -800, -600, interpolation_type="SMOOTHSTEP")
    nt.links.new(h, fall.inputs[0])
    fall.inputs[1].default_value = 0.6
    fall.inputs[3].default_value = 1.0
    fall.inputs[4].default_value = 0.0
    # clear where you look straight through it, glowing towards its sides
    facing = _new(nt, "ShaderNodeLayerWeight", "Sides", -800, -850)
    facing.inputs["Blend"].default_value = 0.5
    sides = _math(nt, "Beam", "MULTIPLY_ADD", _math(nt, "Beam", "POWER", facing.outputs["Facing"], 1.5, x=-700,
                                                    y=-850), 0.92, 0.08, x=-600, y=-850)
    alpha = _math(nt, "Beam", "MULTIPLY", glow, _math(nt, "Beam", "MULTIPLY", rise.outputs[0], fall.outputs[0], x=-600,
                                                      y=-450), x=-400, y=-400)
    alpha = _math(nt, "Beam", "MULTIPLY", alpha, _math(nt, "Beam", "MULTIPLY_ADD", streaks.outputs[0], 0.8, 0.2,
                                                       x=-400, y=100), x=-200, y=-200)
    alpha = _math(nt, "Beam", "MULTIPLY", alpha, _math(nt, "Beam", "MULTIPLY", sides, 0.3, x=-400, y=-850), x=0,
                  y=-300, clamp=True)
    strength = _new(nt, "ShaderNodeValue", "MMDD_Strength", 0, -600)
    emission = _new(nt, "ShaderNodeEmission", "MMDD_Emission", 400, -300)
    nt.links.new(_math(nt, "Beam", "MULTIPLY", strength.outputs[0], 1.5, x=200, y=-400), emission.inputs["Strength"])
    clear = _new(nt, "ShaderNodeBsdfTransparent", "Clear", 400, -100)
    mix = _new(nt, "ShaderNodeMixShader", "Light", 800, -200)
    nt.links.new(alpha, mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(emission.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    # blended, not dithered: a smooth haze of light (it casts no shadow, so nothing needs sorting against it)
    if hasattr(mat, "surface_render_method"):  # EEVEE Next
        mat.surface_render_method = "BLENDED"
    elif hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
        mat.show_transparent_back = True
    _no_shadow(mat)
    return mat


def update_beam_material(settings):
    mat = bpy.data.materials.get(BEAM_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Emission"].inputs["Color"].default_value = tuple(settings.glow_color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = settings.beam_strength
    mat.diffuse_color = tuple(settings.glow_color) + (1.0,)


def ensure_silk_material():
    """The silk threads of the cocoon: soft, sheeny silk that glows faintly (so it reads on a dark stage)."""
    mat = bpy.data.materials.get(SILK_MATERIAL)
    if mat is not None:
        return mat
    mat = _plain_material(SILK_MATERIAL, (0.93, 0.91, 0.86), 0.4)
    bsdf = mat.node_tree.nodes["MMDD_BSDF"]
    _set_input(bsdf, ("Sheen Weight", "Sheen"), 1.0)
    _set_input(bsdf, ("Emission Strength",), 0.35)
    return mat


def update_silk_material(color):
    mat = bpy.data.materials.get(SILK_MATERIAL)
    bsdf = mat.node_tree.nodes.get("MMDD_BSDF") if mat is not None and mat.node_tree else None
    if bsdf is not None:
        _set_input(bsdf, ("Base Color",), tuple(color) + (1.0,))
        _set_input(bsdf, ("Emission Color", "Emission"), tuple(color) + (1.0,))
        mat.diffuse_color = tuple(color) + (1.0,)


def update_ring_materials(settings):
    """Colour and brightness of the front's decoration."""
    for name in (RING_MATERIAL, SCREEN_MATERIAL):
        mat = bpy.data.materials.get(name)
        if mat is None or mat.node_tree is None:
            continue
        nodes = mat.node_tree.nodes
        emission = nodes.get("MMDD_Emission")
        if emission is not None:
            emission.inputs["Color"].default_value = tuple(settings.glow_color) + (1.0,)
        tint = nodes.get("MMDD_Color")
        if tint is not None:
            tint.outputs[0].default_value = tuple(settings.glow_color) + (1.0,)
        strength = nodes.get("MMDD_Strength")
        if strength is not None:
            strength.outputs[0].default_value = settings.ring_strength
        mat.diffuse_color = tuple(settings.glow_color) + (1.0,)


def ensure_particle_material():
    """Petals / butterflies: flat colour that glows, brighter towards the tips (UV x)."""
    mat = bpy.data.materials.get(PARTICLE_MATERIAL)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(PARTICLE_MATERIAL)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 500, 0)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "MMDD_BSDF", 150, 0)
    coord = _new(nt, "ShaderNodeTexCoord", "Coordinates", -650, -200)
    xyz = _new(nt, "ShaderNodeSeparateXYZ", "UV", -450, -200)
    tips = _new(nt, "ShaderNodeMapRange", "Tips", -250, -200)
    tips.inputs[3].default_value = 0.3
    strength = _new(nt, "ShaderNodeValue", "MMDD_Strength", -250, -450)
    glow = _new(nt, "ShaderNodeMath", "Glow", -50, -250, operation="MULTIPLY")
    nt.links.new(coord.outputs["UV"], xyz.inputs[0])
    nt.links.new(xyz.outputs[0], tips.inputs[0])
    nt.links.new(tips.outputs[0], glow.inputs[0])
    nt.links.new(strength.outputs[0], glow.inputs[1])
    nt.links.new(glow.outputs[0], bsdf.inputs["Emission Strength"])
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    _set_input(bsdf, ("Roughness",), 0.45)
    return mat


def ensure_coin_material():
    """Coins: polished metal in the particle colour (gold by default in the coin preset)."""
    mat = bpy.data.materials.get(COIN_MATERIAL)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(COIN_MATERIAL)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 400, 0)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "MMDD_BSDF", 100, 0)
    _set_input(bsdf, ("Metallic",), 1.0)
    _set_input(bsdf, ("Roughness",), 0.22)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return mat


def ensure_ice_material():
    """Ice shards and crystals: clear ice like glass (it refracts what is behind it), tinted in the particle colour,
    with a faint cold glow so it still reads against a dark background."""
    mat = bpy.data.materials.get(ICE_MATERIAL)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(ICE_MATERIAL)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 400, 0)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "MMDD_BSDF", 100, 0)
    _set_input(bsdf, ("Roughness",), 0.05)
    _set_input(bsdf, ("IOR",), ICE_IOR)
    _set_input(bsdf, ("Transmission Weight", "Transmission"), 1.0)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 1.0)
    _set_input(bsdf, ("Emission Strength",), 0.3)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    _refraction(mat, True)
    if hasattr(mat, "shadow_method"):  # legacy EEVEE: a light, see-through shadow
        mat.shadow_method = "HASHED"
    return mat


def _lerp(nt, a, b, fac, name, x, y):
    """a + (b - a) * fac on colours (vector math, the same in every Blender version)."""
    span = _new(nt, "ShaderNodeVectorMath", name + " Span", x, y, operation="SUBTRACT")
    for sock, value in ((span.inputs[0], b), (span.inputs[1], a)):
        if isinstance(value, bpy.types.NodeSocket):
            nt.links.new(value, sock)
        else:
            sock.default_value = value
    mix = _new(nt, "ShaderNodeVectorMath", name, x + 180, y, operation="MULTIPLY_ADD")
    nt.links.new(span.outputs[0], mix.inputs[0])
    if isinstance(fac, bpy.types.NodeSocket):
        nt.links.new(fac, mix.inputs[1])
    else:
        mix.inputs[1].default_value = (fac, fac, fac)
    if isinstance(a, bpy.types.NodeSocket):
        nt.links.new(a, mix.inputs[2])
    else:
        mix.inputs[2].default_value = a
    return mix.outputs[0]


def _plain_material(name, color, roughness, coat=0.0):
    """A plain Principled material (bats, ink drops): `color`, `roughness`, a clear coat for a wet look."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 400, 0)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "MMDD_BSDF", 100, 0)
    _set_input(bsdf, ("Base Color",), tuple(color) + (1.0,))
    _set_input(bsdf, ("Roughness",), roughness)
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), coat)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    mat.diffuse_color = tuple(color) + (1.0,)
    return mat


PAPER_MATERIAL = "MMD Disperse Paper"
THREAD_MATERIAL = "MMD Disperse Thread"  # 1.20 (peel.py): the sticky threads of the torn cloth


def ensure_thread_material(colour):
    """The sticky threads (藕断丝连, peel.py): a translucent, glossy lotus-root paste of `colour`, glowing a little."""
    mat = _plain_material(THREAD_MATERIAL, colour, 0.25)
    bsdf = mat.node_tree.nodes.get("MMDD_BSDF")
    if bsdf is not None:
        _set_input(bsdf, ("Base Color",), tuple(colour[:3]) + (1.0,))
        _set_input(bsdf, ("Emission Color", "Emission"), tuple(colour[:3]) + (1.0,))
        _set_input(bsdf, ("Emission Strength",), 0.15)
        _set_input(bsdf, ("Alpha",), 0.7)
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = tuple(colour[:3]) + (0.7,)
    return mat


MOLTEN_MATERIAL = "MMD Disperse Molten"  # 1.23 (peel.py): the glowing core between the chunks of Shatter and Fuse


def ensure_molten_material(colour):
    """The glowing core between the chunks (Shatter and Fuse, peel.py): molten fire of `colour`, yellow hot in its
    veins and dark red where a crust floats on it (a noise of where it is in the chunks' cells, cover_nodes.
    ATTR_CELL_CO), as bright as the geometry's heat (cover_nodes.ATTR_HEAT) says, and see-through as it cools."""
    mat = bpy.data.materials.get(MOLTEN_MATERIAL)
    if mat is None:
        mat = bpy.data.materials.new(MOLTEN_MATERIAL)
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        m = _shader_math(nt, "MMDD Molten")
        out = _new(nt, "ShaderNodeOutputMaterial", "Output", 800, 0)
        heat = _new(nt, "ShaderNodeAttribute", "MMDD Molten Heat", -1200, 300, attribute_type="GEOMETRY",
                    attribute_name="mmdd_heat")
        hot = m("MAXIMUM", heat.outputs[2], 0.0, x=-900, y=500)
        where = _new(nt, "ShaderNodeAttribute", "MMDD Molten Where", -1600, -100, attribute_type="GEOMETRY",
                     attribute_name="mmdd_cell_co")
        flow = _new(nt, "ShaderNodeTexNoise", "MMDD Molten Flow", -1300, -100, noise_dimensions="3D")
        nt.links.new(where.outputs["Vector"], flow.inputs["Vector"])
        flow.inputs["Scale"].default_value = 2.5
        flow.inputs["Detail"].default_value = 6.0
        flow.inputs["Distortion"].default_value = 1.5
        crust = _smooth_node(nt, "MMDD Molten Crust", flow.outputs[0], 0.3, 0.5, -1000, -100)
        veins = _smooth_node(nt, "MMDD Molten Veins", flow.outputs[0], 0.55, 0.75, -1000, -300)
        colour_node = _new(nt, "ShaderNodeRGB", "MMDD Molten Colour", -1000, 300)
        dark = _new(nt, "ShaderNodeVectorMath", "MMDD Molten Dark", -800, 400, operation="SCALE")
        nt.links.new(colour_node.outputs[0], dark.inputs[0])
        dark.inputs[3].default_value = 0.12
        lava = _lerp(nt, dark.outputs[0], colour_node.outputs[0], crust, "MMDD Molten Lava", -600, 300)
        white = _lerp(nt, lava, (1.0, 0.62, 0.2), veins, "MMDD Molten White", -300, 200)
        emission = _new(nt, "ShaderNodeEmission", "MMDD Molten Emission", 200, 0)
        nt.links.new(white, emission.inputs["Color"])
        # (not too bright: the view transform washes a bright orange out to yellow)
        nt.links.new(m("MULTIPLY", hot, m("MULTIPLY_ADD", veins, 1.4, m("MULTIPLY_ADD", crust, 0.7, 0.2, x=-800,
                                                                         y=-650), x=-600, y=-650), x=-300,
                       y=-550), emission.inputs["Strength"])
        # (gone as it cools: see-through where the heat is low)
        clear = _new(nt, "ShaderNodeBsdfTransparent", "MMDD Molten Clear", 200, 300)
        shader = _new(nt, "ShaderNodeMixShader", "MMDD Molten Shader", 500, 100)
        nt.links.new(m("MULTIPLY", hot, 3.0, x=200, y=500, clamp=True), shader.inputs[0])
        nt.links.new(clear.outputs[0], shader.inputs[1])
        nt.links.new(emission.outputs[0], shader.inputs[2])
        nt.links.new(shader.outputs[0], out.inputs["Surface"])
        _blended(mat)
        _no_shadow(mat)
    node = mat.node_tree.nodes.get("MMDD Molten Colour")
    if node is not None:
        node.outputs[0].default_value = tuple(colour[:3]) + (1.0,)
    mat.diffuse_color = tuple(colour[:3]) + (1.0,)
    return mat



def ensure_paper_material():
    """Red paper (the paper birds): matte, glowing a little so it reads on a dark stage."""
    mat = _plain_material(PAPER_MATERIAL, (0.75, 0.05, 0.035), 0.85)
    bsdf = mat.node_tree.nodes.get("MMDD_BSDF")
    if bsdf is not None:
        _set_input(bsdf, ("Emission Color", "Emission"), (0.75, 0.05, 0.035, 1.0))
        _set_input(bsdf, ("Emission Strength",), 0.12)
    return mat


def ensure_bat_material():
    """Bats: dull black, a dark red light along their outline so they read against a dark background."""
    mat = bpy.data.materials.get(BAT_MATERIAL)
    if mat is not None:
        return mat
    mat = _plain_material(BAT_MATERIAL, (0.012, 0.01, 0.012), 0.6)
    nt = mat.node_tree
    bsdf = nt.nodes["MMDD_BSDF"]
    facing = _new(nt, "ShaderNodeLayerWeight", "Outline", -500, -300)
    facing.inputs["Blend"].default_value = 0.4
    glow = _new(nt, "ShaderNodeMath", "Outline Glow", -300, -300, operation="POWER")
    nt.links.new(facing.outputs["Facing"], glow.inputs[0])
    glow.inputs[1].default_value = 3.0
    strength = _new(nt, "ShaderNodeMath", "Outline Strength", -100, -300, operation="MULTIPLY")
    nt.links.new(glow.outputs[0], strength.inputs[0])
    strength.inputs[1].default_value = 3.0
    _set_input(bsdf, ("Emission Color", "Emission"), (0.8, 0.03, 0.06, 1.0))
    nt.links.new(strength.outputs[0], bsdf.inputs["Emission Strength"])
    return mat


def ensure_ink_material():
    """Ink drops: wet black ink."""
    return _plain_material(INK_MATERIAL, (0.004, 0.004, 0.005), 0.12, coat=0.6)


def ensure_pebble_material():
    """Pebbles: dull stone in the particle colour."""
    return _plain_material(PEBBLE_MATERIAL, (0.45, 0.43, 0.4), 0.85)


def ensure_card_material():
    """Playing cards: the face white with a red border line and a red diamond in the middle, the back red with a white
    border (UV across the card; the back is the face seen from behind). A faint glow keeps them readable."""
    mat = bpy.data.materials.get(CARD_MATERIAL)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(CARD_MATERIAL)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 900, 0)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "MMDD_BSDF", 600, 0)
    coord = _new(nt, "ShaderNodeTexCoord", "Coordinates", -1300, 0)
    uv = _new(nt, "ShaderNodeSeparateXYZ", "UV", -1100, 0)
    nt.links.new(coord.outputs["UV"], uv.inputs[0])
    axes = []
    for i, name in enumerate(("U", "V")):
        off = _new(nt, "ShaderNodeMath", "Off " + name, -900, 100 - 200 * i, operation="SUBTRACT")
        nt.links.new(uv.outputs[i], off.inputs[0])
        off.inputs[1].default_value = 0.5
        far = _new(nt, "ShaderNodeMath", "Far " + name, -700, 100 - 200 * i, operation="ABSOLUTE")
        nt.links.new(off.outputs[0], far.inputs[0])
        axes.append(far.outputs[0])
    # m: 0 in the middle .. 1 at the edge of the card (square measure); the diamond in the middle
    edge = _new(nt, "ShaderNodeMath", "Edge", -500, 200, operation="MAXIMUM")
    nt.links.new(axes[0], edge.inputs[0])
    nt.links.new(axes[1], edge.inputs[1])
    m = _new(nt, "ShaderNodeMath", "M", -300, 200, operation="MULTIPLY")
    nt.links.new(edge.outputs[0], m.inputs[0])
    m.inputs[1].default_value = 2.0
    line_in = _new(nt, "ShaderNodeMath", "Line In", -100, 300, operation="GREATER_THAN")
    nt.links.new(m.outputs[0], line_in.inputs[0])
    line_in.inputs[1].default_value = 0.8
    line_out = _new(nt, "ShaderNodeMath", "Line Out", -100, 150, operation="LESS_THAN")
    nt.links.new(m.outputs[0], line_out.inputs[0])
    line_out.inputs[1].default_value = 0.87
    line = _new(nt, "ShaderNodeMath", "Line", 100, 250, operation="MULTIPLY")
    nt.links.new(line_in.outputs[0], line.inputs[0])
    nt.links.new(line_out.outputs[0], line.inputs[1])
    du = _new(nt, "ShaderNodeMath", "Diamond U", -500, -100, operation="DIVIDE")
    nt.links.new(axes[0], du.inputs[0])
    du.inputs[1].default_value = 0.17
    dv = _new(nt, "ShaderNodeMath", "Diamond V", -500, -250, operation="DIVIDE")
    nt.links.new(axes[1], dv.inputs[0])
    dv.inputs[1].default_value = 0.24
    dsum = _new(nt, "ShaderNodeMath", "Diamond Sum", -300, -150, operation="ADD")
    nt.links.new(du.outputs[0], dsum.inputs[0])
    nt.links.new(dv.outputs[0], dsum.inputs[1])
    diamond = _new(nt, "ShaderNodeMath", "Diamond", -100, -150, operation="LESS_THAN")
    nt.links.new(dsum.outputs[0], diamond.inputs[0])
    diamond.inputs[1].default_value = 1.0
    red_face = _new(nt, "ShaderNodeMath", "Red Face", 100, 50, operation="MAXIMUM")
    nt.links.new(line.outputs[0], red_face.inputs[0])
    nt.links.new(diamond.outputs[0], red_face.inputs[1])
    white, red = (0.92, 0.92, 0.9), (0.72, 0.03, 0.05)
    face = _lerp(nt, white, red, red_face.outputs[0], "Face", 250, 100)
    rim = _new(nt, "ShaderNodeMath", "Back Rim", 100, -350, operation="GREATER_THAN")
    nt.links.new(m.outputs[0], rim.inputs[0])
    rim.inputs[1].default_value = 0.86
    back = _lerp(nt, (0.5, 0.03, 0.05), white, rim.outputs[0], "Back", 250, -300)
    geometry = _new(nt, "ShaderNodeNewGeometry", "Geometry", 250, -550)
    color = _lerp(nt, face, back, geometry.outputs["Backfacing"], "Color", 450, -100)
    nt.links.new(color, bsdf.inputs["Base Color"])
    emission = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    nt.links.new(color, emission)
    _set_input(bsdf, ("Emission Strength",), 0.25)
    _set_input(bsdf, ("Roughness",), 0.35)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    mat.diffuse_color = white + (1.0,)
    return mat


def update_particle_material(settings):
    color = tuple(settings.particle_color) + (1.0,)
    for name in (COIN_MATERIAL, ICE_MATERIAL, PEBBLE_MATERIAL):
        shiny = bpy.data.materials.get(name)
        bsdf = shiny.node_tree.nodes.get("MMDD_BSDF") if shiny is not None and shiny.node_tree else None
        if bsdf is not None:
            # clear ice tinted the colour, a faint glow (coins do not glow; 3.x's Emission is a colour)
            if name == ICE_MATERIAL:
                _set_input(bsdf, ("Base Color",), color)
                _set_input(bsdf, ("Emission Color", "Emission"), color)
            else:
                _set_input(bsdf, ("Base Color",), color)
            shiny.diffuse_color = color
    for name in (GLITTER_MATERIAL, GEM_MATERIAL):  # (1.26: the gems)
        glitter = bpy.data.materials.get(name)
        if glitter is not None and glitter.node_tree is not None:
            glitter.node_tree.nodes["MMDD_Color"].outputs[0].default_value = color
            glitter.node_tree.nodes["MMDD_Strength"].outputs[0].default_value = settings.particle_glow
    mat = bpy.data.materials.get(PARTICLE_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    bsdf = mat.node_tree.nodes.get("MMDD_BSDF")
    if bsdf is not None:
        _set_input(bsdf, ("Base Color",), color)
        _set_input(bsdf, ("Emission Color", "Emission"), color)
    strength = mat.node_tree.nodes.get("MMDD_Strength")
    if strength is not None:
        strength.outputs[0].default_value = settings.particle_glow
    mat.diffuse_color = color


GOO_SHEEN = ((0.0, (0.02, 0.05, 0.4)), (0.45, (0.3, 0.04, 0.45)), (1.0, (0.0, 0.4, 0.42)))  # oil on wet tar: deep
# blue, violet, teal, from facing the camera to grazing


def _goo_shader(nt, prefix, coord, x, y):
    """Wet black goo: a Principled BSDF (`prefix` + " BSDF") under a clear coat, its roughness smeared by a noise on
    `coord` with a matching bump, so it is not equally wet everywhere (DNEG's "semi-dry" symbiote). 1.27: the smears
    creep (the noise drifts with the frame), veins throb under the goo (cell walls on `coord`, raised and wetter, each
    cell on its own beat, as much as the value `prefix` + " Pulse") and an oily rainbow lies on it at grazing angles
    (GOO_SHEEN, as much as `prefix` + " Sheen"). Returns the BSDF; the noise (`prefix` + " Smear") and the veins
    (`prefix` + " Ridges") get their scale from _set_goo()."""
    time = _camo_time(nt, prefix + " Time", x - 1500, y - 350)
    smear = _new(nt, "ShaderNodeTexNoise", prefix + " Smear", x - 700, y - 200, noise_dimensions="4D")
    nt.links.new(coord, smear.inputs["Vector"])
    nt.links.new(_math(nt, prefix, "MULTIPLY", time, 0.02, x=x - 1100, y=y - 350), smear.inputs["W"])
    smear.inputs["Detail"].default_value = 3.0
    ridges = _new(nt, "ShaderNodeTexVoronoi", prefix + " Ridges", x - 1300, y - 600, voronoi_dimensions="3D",
                  feature="DISTANCE_TO_EDGE")
    nt.links.new(coord, ridges.inputs["Vector"])
    cells = _new(nt, "ShaderNodeTexVoronoi", prefix + " Ridge Cells", x - 1300, y - 900, voronoi_dimensions="3D")
    nt.links.new(coord, cells.inputs["Vector"])
    ridge = _math(nt, prefix, "SUBTRACT", 1.0, _smooth_node(nt, prefix + " Ridge", ridges.outputs["Distance"], 0.0,
                                                           0.14, x - 1100, y - 600), x=x - 900, y=y - 600)
    beat = _new(nt, "ShaderNodeSeparateXYZ", prefix + " Ridge Beat", x - 1100, y - 900)
    nt.links.new(cells.outputs["Color"], beat.inputs[0])
    throb = _math(nt, prefix, "MULTIPLY_ADD", _math(nt, prefix, "SINE", _math(
        nt, prefix, "MULTIPLY_ADD", time, 0.25, _math(nt, prefix, "MULTIPLY", beat.outputs[0], 6.283, x=x - 900,
                                                     y=y - 1000), x=x - 900, y=y - 900), x=x - 700, y=y - 900), 0.5,
                  0.5, x=x - 500, y=y - 900)
    pulse = _new(nt, "ShaderNodeValue", prefix + " Pulse", x - 1300, y - 1150)
    pulse.outputs[0].default_value = 1.0
    raised = _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "MULTIPLY", ridge, _math(
        nt, prefix, "MULTIPLY_ADD", throb, 0.65, 0.35, x=x - 500, y=y - 1050), x=x - 700, y=y - 700),
                   pulse.outputs[0], x=x - 500, y=y - 700)
    wet = _new(nt, "ShaderNodeMapRange", prefix + " Wet", x - 500, y - 100)
    for i, value in ((1, 0.35), (2, 0.65), (3, 0.04), (4, 0.45)):
        wet.inputs[i].default_value = value
    nt.links.new(smear.outputs[0], wet.inputs[0])  # "Fac" / "Factor"
    rough = _math(nt, prefix, "SUBTRACT", wet.outputs[0], _math(nt, prefix, "MULTIPLY", raised, 0.15, x=x - 300,
                                                                 y=y - 50), x=x - 300, y=y + 50, clamp=True)
    bump = _new(nt, "ShaderNodeBump", prefix + " Bump", x - 500, y - 400)
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.05
    nt.links.new(_math(nt, prefix, "MULTIPLY_ADD", raised, 0.8, smear.outputs[0], x=x - 700, y=y - 450),
                 bump.inputs["Height"])
    # the oily sheen: a thin rainbow where the goo turns away from the camera
    facing = _new(nt, "ShaderNodeLayerWeight", prefix + " Facing", x - 1300, y - 1350)
    facing.inputs["Blend"].default_value = 0.5
    ramp = _new(nt, "ShaderNodeValToRGB", prefix + " Sheen Ramp", x - 1100, y - 1350)
    _ramp_stops(ramp, [(pos, tuple(c) + (1.0,)) for pos, c in GOO_SHEEN])
    nt.links.new(facing.outputs["Facing"], ramp.inputs[0])
    sheen = _new(nt, "ShaderNodeValue", prefix + " Sheen", x - 1300, y - 1600)
    sheen.outputs[0].default_value = 0.6
    glint = _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "MULTIPLY", sheen.outputs[0], _math(
        nt, prefix, "POWER", facing.outputs["Facing"], 2.5, x=x - 900, y=y - 1500), x=x - 700, y=y - 1500),
                  _math(nt, prefix, "MULTIPLY_ADD", _math(nt, prefix, "MULTIPLY", throb, ridge, x=x - 700, y=y - 1650),
                        0.3, 0.45, x=x - 500, y=y - 1650), x=x - 300, y=y - 1500)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", prefix + " BSDF", x - 250, y - 200)
    _set_input(bsdf, ("Metallic",), 0.0)
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), 1.0)
    _set_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.03)
    nt.links.new(rough, bsdf.inputs["Roughness"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission"))
    nt.links.new(glint, bsdf.inputs["Emission Strength"])
    return bsdf


def _set_goo(nodes, prefix, color, cell, metallic=0.0, sheen=None, pulse=None):
    """Goo colour, the size of its wet / dry smears (`cell`, in the units of the noise's coordinates), how metallic
    it is (liquid metal: polished, with only faint smears), and (1.27) how much of the oily sheen and of the throbbing
    veins it has (None: left as they are)."""
    bsdf = nodes.get(prefix + " BSDF")
    if bsdf is not None:
        _set_input(bsdf, ("Base Color",), tuple(color) + (1.0,))
        _set_input(bsdf, ("Metallic",), metallic)
    smear = nodes.get(prefix + " Smear")
    if smear is not None:
        smear.inputs["Scale"].default_value = 1.0 / max(cell, 1e-6)
    for name in (" Ridges", " Ridge Cells"):  # (the veins' cells: a few smears across)
        node = nodes.get(prefix + name)
        if node is not None:
            node.inputs["Scale"].default_value = 0.4 / max(cell, 1e-6)
    for name, value in ((" Sheen", sheen), (" Pulse", pulse)):
        node = nodes.get(prefix + name)
        if node is not None and value is not None:
            node.outputs[0].default_value = float(value)
    wet = nodes.get(prefix + " Wet")
    if wet is not None:  # roughness range of the smears (metal: brushed enough to catch the lights)
        wet.inputs[3].default_value = 0.04 + 0.08 * metallic
        wet.inputs[4].default_value = 0.45 - 0.17 * metallic


def ensure_goo_material():
    """The symbiote's tendrils and strands: wet black goo (smears on the object coordinates)."""
    mat = bpy.data.materials.get(GOO_MATERIAL)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(GOO_MATERIAL)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 400, 0)
    # (1.27) along the tendril and round it, in object units (the tubes carry them from the node group): the smears
    # stay put on a tendril while it rides the dancing body
    along = _new(nt, "ShaderNodeAttribute", "Goo S", -1800, -100, attribute_type="GEOMETRY",
                 attribute_name="mmdd_goo_s")
    around = _new(nt, "ShaderNodeAttribute", "Goo V", -1800, -350, attribute_type="GEOMETRY",
                  attribute_name="mmdd_goo_v")
    radius = _new(nt, "ShaderNodeAttribute", "Goo Radius", -1800, -600, attribute_type="GEOMETRY",
                  attribute_name="mmdd_venom_radius")
    coord = _new(nt, "ShaderNodeCombineXYZ", "Goo Coordinates", -1400, -200)
    nt.links.new(along.outputs[2], coord.inputs[0])
    nt.links.new(_math(nt, "MMDD Goo", "MULTIPLY", _math(nt, "MMDD Goo", "MULTIPLY", around.outputs[2], 6.2832,
                                                          x=-1600, y=-350), radius.outputs[2], x=-1600, y=-500),
                 coord.inputs[1])
    bsdf = _goo_shader(nt, "MMDD Goo", coord.outputs[0], 200, 0)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return mat


FIBRE_MATERIAL = "MMD Disperse Fibres"  # 1.42: the tendrils as muscle fibres
FIBRE_TENDON = (0.85, 0.78, 0.72)  # white tendons: this colour ...
FIBRE_WHITE = 0.22  # ... on this share of the fibres ...
FIBRE_BANDS = (36.0, 0.86)  # ... and in pale bands along the others, one every this many of their radii, this share
# of the way into each


def ensure_fibre_material():
    """(1.42) Muscle fibres: wet red (Goo Color, update_fibre_material), some of them white tendons, the others with
    pale bands along them (by the coordinates the venom group leaves on its tubes: along, radius, a random number)."""
    mat = bpy.data.materials.get(FIBRE_MATERIAL)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(FIBRE_MATERIAL)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 600, 0)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "Fibre BSDF", 300, 0)
    _set_input(bsdf, ("Roughness",), 0.35)
    _set_input(bsdf, ("Subsurface Weight", "Subsurface"), 0.12)
    _set_input(bsdf, ("Subsurface Radius",), (1.0, 0.2, 0.1))
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), 0.5)
    _set_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.1)
    along = _new(nt, "ShaderNodeAttribute", "Fibre S", -1400, 100, attribute_type="GEOMETRY",
                 attribute_name="mmdd_goo_s").outputs["Fac"]
    radius = _new(nt, "ShaderNodeAttribute", "Fibre Radius", -1400, -100, attribute_type="GEOMETRY",
                  attribute_name="mmdd_venom_radius").outputs["Fac"]
    rnd = _new(nt, "ShaderNodeAttribute", "Fibre Random", -1400, -300, attribute_type="GEOMETRY",
               attribute_name="mmdd_goo_rnd").outputs["Fac"]

    def m(op, a, b=None, x=-1000, y=0, clamp=False):
        return _math(nt, "MMDD Fibre", op, a, b, x=x, y=y, clamp=clamp)

    phase = m("FRACT", m("DIVIDE", along, m("MULTIPLY", m("MAXIMUM", radius, 1e-6, x=-1200, y=-100),
                                                FIBRE_BANDS[0], x=-1100, y=-100), x=-1000, y=0), x=-800, y=0)
    band = _smooth_node(nt, "MMDD Fibre Band", phase, FIBRE_BANDS[1], FIBRE_BANDS[1] + 0.06, -600, 0)
    tendon = _smooth_node(nt, "MMDD Fibre Tendon", rnd, 1.0 - FIBRE_WHITE - 0.01, 1.0 - FIBRE_WHITE, -600, -300)
    white = m("MAXIMUM", band, tendon, x=-400, y=-100)
    mix = _new(nt, "ShaderNodeMixRGB", "Fibre Color", 0, 0, blend_type="MIX")
    mix.inputs[1].default_value = (0.45, 0.03, 0.035, 1.0)
    mix.inputs[2].default_value = FIBRE_TENDON + (1.0,)
    nt.links.new(white, mix.inputs[0])
    nt.links.new(mix.outputs[0], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return mat


def update_fibre_material(color):
    """(1.42) The fibres' red (the panel's Goo Color)."""
    mat = bpy.data.materials.get(FIBRE_MATERIAL)
    node = mat.node_tree.nodes.get("Fibre Color") if mat is not None and mat.node_tree is not None else None
    if node is not None:
        node.inputs[1].default_value = tuple(color)[:3] + (1.0,)
        bsdf = mat.node_tree.nodes.get("Fibre BSDF")
        if bsdf is not None:
            _set_input(bsdf, ("Subsurface Color",), tuple(color)[:3] + (1.0,))


P_REVISION = "mmd_disperse_revision"  # (1.33) on a material of ours made once: what its nodes are (made again if not)
TONGUE_REVISION = 2  # (1.33) bumped when the tongue's nodes change: made again
TONGUE_MEAT = ((0.3, 0.03, 0.045), (0.075, 0.006, 0.012))  # 1.33: meat red, and darker: at its root (in the mouth),
# down its groove, towards its tip, in blotches (was a flat bubble-gum pink)
TONGUE_SPOTS = (34.0, 9.0, 0.3)  # the fine bumps on it: this many along it, this many round it, this strong


def ensure_tongue_material():
    """The symbiote's tongue (1.29): wet, red going dark, a little translucent, fine bumps over it. 1.33: by the
    coordinates its node tree leaves on it (mmdd_tongue_u along it, mmdd_tongue_v round it): darker at its root, at its
    tip and in blotches, a groove down its middle (top and bottom), its bumps the same size on any model."""
    mat = bpy.data.materials.get(TONGUE_MATERIAL)
    if mat is not None and mat.get(P_REVISION) == TONGUE_REVISION:
        return mat
    if mat is None:
        mat = bpy.data.materials.new(TONGUE_MATERIAL)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 400, 0)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "Tongue BSDF", 100, 0)
    _set_input(bsdf, ("Roughness",), 0.3)
    _set_input(bsdf, ("Subsurface Weight", "Subsurface"), 0.3)
    _set_input(bsdf, ("Subsurface Color",), (0.5, 0.04, 0.05, 1.0))  # (3.x; 4.x takes the base colour)
    _set_input(bsdf, ("Subsurface Radius",), (1.0, 0.2, 0.1))
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), 0.8)
    _set_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.05)
    u = _new(nt, "ShaderNodeAttribute", "Tongue Along", -1500, 0, attribute_type="GEOMETRY",
             attribute_name="mmdd_tongue_u").outputs["Fac"]
    v = _new(nt, "ShaderNodeAttribute", "Tongue Round", -1500, -200, attribute_type="GEOMETRY",
             attribute_name="mmdd_tongue_v").outputs["Fac"]

    def m(op, a, b=None, c=None, x=-1100, y=0, clamp=False):
        return _math(nt, "Tongue", op, a, b, c, x=x, y=y, clamp=clamp)

    # the groove down the middle of its flat sides (round it at a quarter and three quarters), not at its root or tip
    groove = m("ADD", *[m("EXPONENT", m("MULTIPLY", m("POWER", m("DIVIDE", m("SUBTRACT", v, c), 0.05), 2.0), -1.0))
                        for c in (0.25, 0.75)])
    groove = m("MULTIPLY", groove, m("MULTIPLY", _smooth_node(nt, "Tongue Groove In", u, 0.04, 0.2, -900, -400),
                                     m("SUBTRACT", 1.0, _smooth_node(nt, "Tongue Groove Out", u, 0.8, 0.97, -900,
                                                                     -500))), clamp=True)
    spots_at = _new(nt, "ShaderNodeCombineXYZ", "Tongue Spots At", -1100, -700)
    nt.links.new(m("MULTIPLY", u, TONGUE_SPOTS[0]), spots_at.inputs[0])
    nt.links.new(m("MULTIPLY", v, TONGUE_SPOTS[1]), spots_at.inputs[1])
    spots = _new(nt, "ShaderNodeTexNoise", "Tongue Spots", -900, -700, noise_dimensions="3D")
    nt.links.new(spots_at.outputs[0], spots.inputs["Vector"])
    spots.inputs["Scale"].default_value = 1.0
    spots.inputs["Detail"].default_value = 1.0
    blotch = _new(nt, "ShaderNodeTexNoise", "Tongue Blotches", -900, -950, noise_dimensions="3D")
    nt.links.new(spots_at.outputs[0], blotch.inputs["Vector"])
    blotch.inputs["Scale"].default_value = 0.18
    dark = m("ADD", m("ADD", m("MULTIPLY", _smooth_node(nt, "Tongue Tip", u, 0.7, 1.0, -900, -100), 0.55),
                      m("MULTIPLY", m("SUBTRACT", 1.0, _smooth_node(nt, "Tongue Root", u, 0.0, 0.16, -900, -200)),
                        0.7)),
             m("ADD", m("MULTIPLY", groove, 0.45), m("MULTIPLY", m("SUBTRACT", blotch.outputs[0], 0.45), 0.6)),
             clamp=True)
    colour = _new(nt, "ShaderNodeMixRGB", "Tongue Colour", -300, 100, blend_type="MIX")
    nt.links.new(dark, colour.inputs[0])
    colour.inputs[1].default_value = TONGUE_MEAT[0] + (1.0,)
    colour.inputs[2].default_value = TONGUE_MEAT[1] + (1.0,)
    nt.links.new(colour.outputs[0], bsdf.inputs["Base Color"])
    nt.links.new(m("MULTIPLY_ADD", spots.outputs[0], 0.25, 0.18), bsdf.inputs["Roughness"])
    bump = _new(nt, "ShaderNodeBump", "Tongue Bump", -250, -300)
    bump.inputs["Strength"].default_value = TONGUE_SPOTS[2]
    nt.links.new(m("SUBTRACT", spots.outputs[0], m("MULTIPLY", groove, 0.6)), bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    mat[P_REVISION] = TONGUE_REVISION
    return mat


def ensure_slime_material(color=(0.006, 0.006, 0.009), metallic=0.0):
    """The strands of slime between the symbiote's jaws (1.31): wet black goo under a clear coat, a little lighter
    along their edges (1.32), the highlights showing them against the dark mouth; made once, the colours and metal
    kept up."""
    mat = bpy.data.materials.get(SLIME_MATERIAL)
    if mat is None:
        mat = bpy.data.materials.new(SLIME_MATERIAL)
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = _new(nt, "ShaderNodeOutputMaterial", "Output", 300, 0)
        bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "Slime BSDF", 0, 0)
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
        facing = _new(nt, "ShaderNodeLayerWeight", "Slime Facing", -500, 0)
        ramp = _new(nt, "ShaderNodeValToRGB", "Slime Ramp", -250, 0)
        nt.links.new(facing.outputs["Facing"], ramp.inputs[0])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    # (kept up on every call: a file made by an earlier version gets these too)
    nodes = mat.node_tree.nodes if mat.node_tree is not None else {}
    if nodes.get("Slime Facing") is not None:
        nodes["Slime Facing"].inputs["Blend"].default_value = 0.25
    if nodes.get("Slime Ramp") is not None:
        # (1.32: wet black as the goo itself, a little lighter at the edges - the light silver of 1.31 read as metal)
        _ramp_stops(nodes["Slime Ramp"], [(0.0, tuple(min(1.0, 0.8 * c + 0.012) for c in color) + (1.0,)),
                                          (1.0, tuple(min(1.0, 0.6 * c + 0.07) for c in color) + (1.0,))])
    bsdf = nodes.get("Slime BSDF")
    if bsdf is not None:
        for names, value in ((("Roughness",), 0.08), (("Specular IOR Level", "Specular"), 0.7),
                             (("Coat Weight", "Clearcoat"), 1.0), (("Coat Roughness", "Clearcoat Roughness"), 0.03),
                             (("Metallic",), float(metallic))):
            _set_input(bsdf, names, value)
    return mat


FANG_COLOURS = ((0.5, 0.45, 0.4), (0.9, 0.88, 0.8))  # (1.33) the fangs: darker where they leave the gums, ivory
DROOL_COLOUR = (0.55, 0.42, 0.42)  # (1.33) the drool: wet, pale (black goo would not show against her chest)


def ensure_drool_material():
    """(1.33) The drool off the symbiote's tongue (roar.py): pale and wet under a clear coat, light catching it;
    made once, its values kept up."""
    mat = bpy.data.materials.get(DROOL_MATERIAL)
    if mat is None:
        mat = bpy.data.materials.new(DROOL_MATERIAL)
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = _new(nt, "ShaderNodeOutputMaterial", "Output", 300, 0)
        bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "Drool BSDF", 0, 0)
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    bsdf = mat.node_tree.nodes.get("Drool BSDF") if mat.node_tree is not None else None
    if bsdf is not None:
        for names, value in ((("Base Color",), DROOL_COLOUR + (1.0,)), (("Roughness",), 0.05),
                             (("Specular IOR Level", "Specular"), 0.8), (("Coat Weight", "Clearcoat"), 1.0),
                             (("Coat Roughness", "Clearcoat Roughness"), 0.02)):
            _set_input(bsdf, names, value)
    return mat


def ensure_fang_material():
    """(1.33) The symbiote's 3D fangs (roar.py): ivory under a clear coat, darker towards their roots (mmdd_fang_w, 0
    at the gums .. 1 at the tip, from their node tree), a little translucent; made once, its values kept up."""
    mat = bpy.data.materials.get(FANG_MATERIAL)
    if mat is None:
        mat = bpy.data.materials.new(FANG_MATERIAL)
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = _new(nt, "ShaderNodeOutputMaterial", "Output", 300, 0)
        bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "Fang BSDF", 0, 0)
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
        along = _new(nt, "ShaderNodeAttribute", "Fang Along", -700, 0, attribute_type="GEOMETRY",
                     attribute_name="mmdd_fang_w")
        ramp = _new(nt, "ShaderNodeValToRGB", "Fang Ramp", -450, 0)
        nt.links.new(along.outputs["Fac"], ramp.inputs[0])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nodes = mat.node_tree.nodes if mat.node_tree is not None else {}
    if nodes.get("Fang Ramp") is not None:
        _ramp_stops(nodes["Fang Ramp"], [(0.0, FANG_COLOURS[0] + (1.0,)), (0.45, FANG_COLOURS[1] + (1.0,))])
    bsdf = nodes.get("Fang BSDF")
    if bsdf is not None:
        for names, value in ((("Roughness",), 0.22), (("Specular IOR Level", "Specular"), 0.6),
                             (("Subsurface Weight", "Subsurface"), 0.12),
                             (("Subsurface Color",), FANG_COLOURS[1] + (1.0,)),
                             (("Coat Weight", "Clearcoat"), 0.6), (("Coat Roughness", "Clearcoat Roughness"), 0.05)):
            _set_input(bsdf, names, value)
    return mat


def update_goo_material(color, cell, metallic=0.0, sheen=None, pulse=None):
    mat = bpy.data.materials.get(GOO_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    _set_goo(mat.node_tree.nodes, "MMDD Goo", color, cell, metallic, sheen, pulse)
    mat.diffuse_color = tuple(color) + (1.0,)
    mat.metallic = metallic


def _alpha_source(nt):
    """Texture alpha of the material, so cut-out texels (lace, hair cards) do not glow."""
    tex = nt.nodes.get("mmd_base_tex")  # mmd_tools base texture
    if tex is not None and tex.bl_idname == "ShaderNodeTexImage" and tex.image is not None:
        return tex.outputs["Alpha"]
    for node in nt.nodes:
        if node.bl_idname == "ShaderNodeBsdfPrincipled":
            alpha = node.inputs.get("Alpha")
            if alpha is not None and alpha.links:
                return alpha.links[0].from_socket
    return None


def _place(node):
    """(position in _CHAIN, pass-through input) of one of our spliced nodes; None for any other node."""
    for rank, (prefix, through) in enumerate(_CHAIN):
        if node.name.startswith(prefix):
            return rank, through
    return None


def _splice(nt, out, node):
    """Put `node` (a spliced node of ours, see _CHAIN) between the surface and the material output `out`, after
    those of ours that come before it and in front of those that come after."""
    rank, through = _place(node)
    socket = out.inputs["Surface"]
    while socket.links:
        found = _place(socket.links[0].from_node)
        if found is None or found[0] < rank:
            break
        socket = socket.links[0].from_node.inputs[found[1]]
    if socket.links:
        nt.links.new(socket.links[0].from_socket, node.inputs[through])
    nt.links.new(node.outputs[0], socket)


def _unsplice(nt, prefix):
    """Remove our spliced nodes whose names start with `prefix`, reconnecting what ran through them."""
    for node in [n for n in nt.nodes if n.name.startswith(prefix)]:
        place = _place(node)
        through = node.inputs[place[1]] if place is not None else None
        source = through.links[0].from_socket if through is not None and through.links else None
        targets = [link.to_socket for link in node.outputs[0].links]
        nt.nodes.remove(node)
        if source is not None:
            for socket in targets:
                nt.links.new(source, socket)


def add_edge_glow(mat):
    """Add `surface + emission * disperse_edge^8` in front of every material output."""
    nt = mat.node_tree
    if nt is None or mat.get(P_GLOW):
        return
    outputs = [n for n in nt.nodes
               if n.bl_idname == "ShaderNodeOutputMaterial" and n.inputs["Surface"].links]
    if not outputs:
        return
    x = min(n.location.x for n in outputs) - 200
    y = min(n.location.y for n in outputs) - 300
    attr = _new(nt, "ShaderNodeAttribute", GLOW + " Attribute", x - 800, y,
                attribute_type="GEOMETRY", attribute_name=ATTR_EDGE)
    # outputs[2] is "Fac" before Blender 5.0 and "Factor" after.
    falloff = _new(nt, "ShaderNodeMath", GLOW + " Falloff", x - 600, y, operation="POWER")
    nt.links.new(attr.outputs[2], falloff.inputs[0])
    falloff.inputs[1].default_value = 8.0  # only the last ~15% of the edge width lights up
    strength = _new(nt, "ShaderNodeValue", GLOW + " Strength", x - 600, y - 200)
    amount = _new(nt, "ShaderNodeMath", GLOW + " Amount", x - 400, y, operation="MULTIPLY")
    nt.links.new(falloff.outputs[0], amount.inputs[0])
    nt.links.new(strength.outputs[0], amount.inputs[1])
    alpha = _alpha_source(nt)
    if alpha is not None:
        masked = _new(nt, "ShaderNodeMath", GLOW + " Alpha", x - 250, y, operation="MULTIPLY")
        nt.links.new(amount.outputs[0], masked.inputs[0])
        nt.links.new(alpha, masked.inputs[1])
        amount = masked
    emission = _new(nt, "ShaderNodeEmission", GLOW + " Emission", x - 50, y)
    nt.links.new(amount.outputs[0], emission.inputs["Strength"])
    for i, out in enumerate(outputs):
        add = _new(nt, "ShaderNodeAddShader", "%s Add %d" % (GLOW, i), out.location.x - 180, out.location.y - 120)
        nt.links.new(emission.outputs[0], add.inputs[1])
        _splice(nt, out, add)
    mat[P_GLOW] = 1


def update_edge_glow(mat, color, strength):
    nodes = mat.node_tree.nodes if mat.node_tree else {}
    emission = nodes.get(GLOW + " Emission")
    if emission is not None:
        emission.inputs["Color"].default_value = tuple(color) + (1.0,)
    value = nodes.get(GLOW + " Strength")
    if value is not None:
        value.outputs[0].default_value = strength


def remove_edge_glow(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_GLOW):
        return
    _unsplice(nt, GLOW + " Add")
    for node in [n for n in nt.nodes if n.name.startswith(GLOW)]:
        nt.nodes.remove(node)
    del mat[P_GLOW]


def _outputs(nt):
    return [n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial" and n.inputs["Surface"].links]


HOLO_STYLES = ("SCAN", "STARS", "SHADOW", "ICE", "CAMO", "LIGHT")
LIGHT_CRACK = (0.35, 0.025)  # 1.45, the shell of light: cracks show over this share of the veil next to the edge,
# this wide (a share of a cell)
CAMO_IOR = 1.12  # 1.23, optical camouflage: glass that bends what is behind it a little


def _hex_walls(nt, prefix, rest, x, y):
    """The walls of hexagons drawn round her (prefix + " Hex Around" of them round the up axis of the rest position,
    prefix + " Hex Up" rows a unit up: update_surface / update_hologram size them; seamless round her when the first
    is a whole number): 1 on a wall, 0 inside a hexagon (a socket)."""
    m = _shader_math(nt, prefix + " Hex")
    split = _new(nt, "ShaderNodeSeparateXYZ", prefix + " Hex Rest", x, y)
    nt.links.new(rest, split.inputs[0])
    around = _new(nt, "ShaderNodeValue", prefix + " Hex Around", x, y - 250)
    around.outputs[0].default_value = 30.0
    up = _new(nt, "ShaderNodeValue", prefix + " Hex Up", x, y - 400)
    up.outputs[0].default_value = 30.0
    # (u, v): round her in hexagon widths (the angle from the front, -y) and up in hexagon widths
    u = m("MULTIPLY", m("DIVIDE", m("ARCTAN2", split.outputs[0], m("MULTIPLY", split.outputs[1], -1.0, x=x + 200,
                                                                     y=y - 100), x=x + 400, y=y), 6.2832, x=x + 600,
                        y=y), around.outputs[0], x=x + 800, y=y)
    v = m("MULTIPLY", split.outputs[2], up.outputs[0], x=x + 800, y=y - 300)

    def offset(su, sv, yy):
        """(u, v) from the nearest centre of the lattice shifted by (su, sv) (hexagons a unit wide)."""
        du = m("SUBTRACT", m("FRACT", m("SUBTRACT", u, su, x=x + 1000, y=yy), x=x + 1200, y=yy), 0.5, x=x + 1400, y=yy)
        dv = m("SUBTRACT", m("MULTIPLY", m("FRACT", m("DIVIDE", m("SUBTRACT", v, sv, x=x + 1000, y=yy - 150), 1.7321,
                                                      x=x + 1200, y=yy - 150), x=x + 1400, y=yy - 150), 1.7321,
                             x=x + 1600, y=yy - 150), 0.866, x=x + 1800, y=yy - 150)
        return du, dv

    au, av = offset(0.0, 0.0, y)
    bu, bv = offset(0.5, 0.866, y - 400)
    nearer = m("LESS_THAN", m("ADD", m("MULTIPLY", au, au, x=x + 2000, y=y), m("MULTIPLY", av, av, x=x + 2000,
                                                                                 y=y - 150), x=x + 2200, y=y),
               m("ADD", m("MULTIPLY", bu, bu, x=x + 2000, y=y - 400), m("MULTIPLY", bv, bv, x=x + 2000, y=y - 550),
                 x=x + 2200, y=y - 450), x=x + 2400, y=y - 200)
    gu = m("ABSOLUTE", m("ADD", bu, m("MULTIPLY", m("SUBTRACT", au, bu, x=x + 2400, y=y - 400), nearer, x=x + 2600,
                                      y=y - 400), x=x + 2800, y=y - 400), x=x + 3000, y=y - 400)
    gv = m("ABSOLUTE", m("ADD", bv, m("MULTIPLY", m("SUBTRACT", av, bv, x=x + 2400, y=y - 600), nearer, x=x + 2600,
                                      y=y - 600), x=x + 2800, y=y - 600), x=x + 3000, y=y - 600)
    far = m("MAXIMUM", gu, m("MULTIPLY_ADD", gu, 0.5, m("MULTIPLY", gv, 0.866, x=x + 3000, y=y - 750), x=x + 3200,
                             y=y - 700), x=x + 3400, y=y - 500)
    return _smooth_node(nt, prefix + " Hex Wall", far, 0.43, 0.49, x + 3600, y - 500)


def _camo_time(nt, name, x, y):
    """A value node that is the scene frame (a driver), for a shimmer that runs."""
    node = _new(nt, "ShaderNodeValue", name, x, y)
    sock = node.outputs[0]
    sock.driver_remove("default_value")
    driver = sock.driver_add("default_value").driver
    driver.type = "SCRIPTED"
    driver.expression = "frame"
    return sock


def _camo_glass(nt, prefix, glow, alpha, x, y):
    """Clear glass that bends what is behind it (optical camouflage), glowing as `glow` says in the colour of
    prefix + " Tint" (set with the glow colour); cut-outs stay cut out (`alpha`)."""
    tint = nt.nodes.get(prefix + " Tint") or _new(nt, "ShaderNodeRGB", prefix + " Tint", x - 300, y - 300)
    glass = _new(nt, "ShaderNodeBsdfPrincipled", prefix + " Glass", x, y)
    _set_input(glass, ("Base Color",), (1.0, 1.0, 1.0, 1.0))
    _set_input(glass, ("Roughness",), 0.03)
    _set_input(glass, ("IOR",), CAMO_IOR)
    _set_input(glass, ("Transmission Weight", "Transmission"), 1.0)
    _set_input(glass, ("Specular IOR Level", "Specular"), 0.6)
    nt.links.new(tint.outputs[0], glass.inputs.get("Emission Color") or glass.inputs.get("Emission"))
    _feed(nt, glass.inputs["Emission Strength"], glow)
    if alpha is not None:
        nt.links.new(alpha, glass.inputs["Alpha"])
    return glass


def add_hologram(mat, style="SCAN"):
    """Where `disperse_holo` > 0 (ahead of the edge) the surface turns into a see-through veil, then turns solid at the
    edge: SCAN a glowing hologram with horizontal scan lines; STARS a dark veil of night sky full of stars (a starry
    veil first, the outfit after); SHADOW a black silhouette with a thin glowing rim; ICE pale clear ice with frost;
    CAMO (1.23) optical camouflage, clear glass bending what is behind it with a web of hexagons glinting on it, which
    turns into the outfit over the near part of the veil (it decloaks). All with a bright rim and a scan ring at the
    front of the veil."""
    nt = mat.node_tree
    if nt is None:
        return
    if mat.get(P_HOLO):
        if mat[P_HOLO] == style or (mat[P_HOLO] == 1 and style == "SCAN"):
            return
        remove_hologram(mat)  # (made in another style)
    outputs = _outputs(nt)
    if not outputs:
        return
    x = min(n.location.x for n in outputs) - 250
    y = min(n.location.y for n in outputs) - 700
    attr = _new(nt, "ShaderNodeAttribute", HOLO + " Attribute", x - 1300, y,
                attribute_type="GEOMETRY", attribute_name=ATTR_HOLO)
    # outputs[2] is "Fac" before Blender 5.0 and "Factor" after.
    switch = _new(nt, "ShaderNodeMath", HOLO + " On", x - 1100, y + 200, operation="MULTIPLY", use_clamp=True)
    switch.inputs[1].default_value = 50.0
    nt.links.new(attr.outputs[2], switch.inputs[0])
    ring = _new(nt, "ShaderNodeMath", HOLO + " Ring", x - 1100, y, operation="POWER")
    ring.inputs[1].default_value = 24.0
    nt.links.new(attr.outputs[2], ring.inputs[0])
    math = _shader_math(nt, HOLO)
    geometry = _new(nt, "ShaderNodeNewGeometry", HOLO + " Geometry", x - 1500, y - 300)
    tint = _new(nt, "ShaderNodeRGB", HOLO + " Tint", x - 700, y - 1100)  # the glow colour
    rim = _new(nt, "ShaderNodeLayerWeight", HOLO + " Rim", x - 900, y - 550)
    rim.inputs["Blend"].default_value = 0.35
    strength = _new(nt, "ShaderNodeValue", HOLO + " Strength", x - 700, y - 750)
    opacity = _new(nt, "ShaderNodeValue", HOLO + " Opacity", x - 700, y - 900)
    color = tint.outputs[0]
    if style == "STARS":
        # stars: a few cells of a Voronoi pattern, a bright dot in each ("Lines": update_hologram sizes it)
        cells = _new(nt, "ShaderNodeTexVoronoi", HOLO + " Lines", x - 1300, y - 300)
        nt.links.new(geometry.outputs["Position"], cells.inputs["Vector"])
        pick = _new(nt, "ShaderNodeSeparateXYZ", HOLO + " Pick", x - 1100, y - 500)
        nt.links.new(cells.outputs["Color"], pick.inputs[0])
        dot = math("POWER", math("SUBTRACT", 1.0, math("DIVIDE", cells.outputs["Distance"], 0.3, x=x - 1100,
                                                       y=y - 300, clamp=True), x=x - 900, y=y - 300), 2.0, x=x - 700,
                   y=y - 300)
        stars = math("MULTIPLY", dot, math("GREATER_THAN", pick.outputs[0], 0.35, x=x - 900, y=y - 500), x=x - 500,
                     y=y - 300)
        level = math("MULTIPLY_ADD", stars, 4.0, 0.08, x=x - 400, y=y - 200)  # (the night itself glows faintly)
        color = _lerp(nt, (0.05, 0.04, 0.2), (1.0, 1.0, 1.0), stars, HOLO + " Night", x - 400, y - 1100)
        cover = math("ADD", math("MULTIPLY", opacity.outputs[0], 2.0, x=x - 500, y=y - 700), stars, x=x - 300,
                     y=y - 700)
    elif style == "SHADOW":
        level = 0.0  # no light of its own but the rim ...
        cover = math("ADD", opacity.outputs[0], 0.55, x=x - 500, y=y - 700)  # ... and nearly solid: a black shape
    elif style == "ICE":
        frost = _new(nt, "ShaderNodeTexNoise", HOLO + " Lines", x - 1300, y - 300)
        frost.inputs["Detail"].default_value = 8.0
        nt.links.new(geometry.outputs["Position"], frost.inputs["Vector"])
        level = math("MULTIPLY_ADD", math("POWER", frost.outputs[0], 3.0, x=x - 1100, y=y - 300), 1.2, 0.15,
                     x=x - 900, y=y - 300)
        icy = _new(nt, "ShaderNodeRGB", HOLO + " Ice", x - 700, y - 1300)
        icy.outputs[0].default_value = (0.55, 0.85, 1.0, 1.0)
        color = icy.outputs[0]
        cover = math("MULTIPLY_ADD", level, opacity.outputs[0], 0.1, x=x - 500, y=y - 700)
    elif style == "CAMO":
        # a web of hexagons round her, a shimmer running up through it
        rest = _new(nt, "ShaderNodeAttribute", HOLO + " Rest", x - 5600, y - 300, attribute_type="GEOMETRY",
                    attribute_name=ATTR_REST).outputs["Vector"]
        walls = _hex_walls(nt, HOLO + " Camo", rest, x - 5400, y - 300)
        shimmer = _new(nt, "ShaderNodeTexNoise", HOLO + " Shimmer", x - 1500, y - 1500, noise_dimensions="4D")
        nt.links.new(rest, shimmer.inputs["Vector"])
        nt.links.new(math("MULTIPLY", _camo_time(nt, HOLO + " Time", x - 1900, y - 1600), 0.05, x=x - 1700,
                          y=y - 1600), shimmer.inputs["W"])
        level = math("MULTIPLY", walls, math("MULTIPLY_ADD", _smooth_node(nt, HOLO + " Shimmer Band",
                                                                          shimmer.outputs[0], 0.5, 0.65, x - 1300,
                                                                          y - 1500), 1.2, 0.25, x=x - 1100,
                                             y=y - 1500), x=x - 900, y=y - 1300)
        cover = opacity.outputs[0]
    elif style == "LIGHT":
        # (1.45) a solid shell of white light: cracks run over it (the edges of rest-space cells, "Lines": sized by
        # update_hologram) next to the edge, where it is about to turn into the outfit
        rest = _new(nt, "ShaderNodeAttribute", HOLO + " Rest", x - 1700, y - 300, attribute_type="GEOMETRY",
                    attribute_name=ATTR_REST).outputs["Vector"]
        cells = _new(nt, "ShaderNodeTexVoronoi", HOLO + " Lines", x - 1500, y - 300, feature="DISTANCE_TO_EDGE")
        nt.links.new(rest, cells.inputs["Vector"])
        line = math("SUBTRACT", 1.0, _smooth_node(nt, HOLO + " Crack Line", cells.outputs["Distance"], 0.0,
                                                  LIGHT_CRACK[1], x - 1300, y - 300), x=x - 1100, y=y - 300)
        near = math("SUBTRACT", 1.0, _smooth_node(nt, HOLO + " Crack Near", attr.outputs[2], 0.0, LIGHT_CRACK[0],
                                                  x - 1300, y - 500), x=x - 1100, y=y - 500)
        crack = math("MULTIPLY", line, near, x=x - 900, y=y - 400)
        level = math("MULTIPLY", math("SUBTRACT", 1.0, crack, x=x - 700, y=y - 300), 1.6, x=x - 500, y=y - 250)
        color = _lerp(nt, (1.0, 1.0, 1.0), (1.0, 0.95, 0.85), 0.25, HOLO + " White", x - 400, y - 1100)
        cover = math("MULTIPLY_ADD", crack, -0.85, 1.0, x=x - 500, y=y - 700)
    else:  # SCAN
        lines = _new(nt, "ShaderNodeTexWave", HOLO + " Lines", x - 1100, y - 300, wave_type="BANDS",
                     bands_direction="Z")
        nt.links.new(geometry.outputs["Position"], lines.inputs["Vector"])
        sharp = _new(nt, "ShaderNodeMath", HOLO + " Sharpen", x - 900, y - 300, operation="POWER")
        sharp.inputs[1].default_value = 4.0
        nt.links.new(lines.outputs[1], sharp.inputs[0])  # "Fac" / "Factor"
        level = math("MULTIPLY_ADD", sharp.outputs[0], 0.7, 0.3, x=x - 700, y=y - 300)
        cover = math("MULTIPLY", level, opacity.outputs[0], x=x - 500, y=y - 700)

    # Light: (pattern + 1.5 * rim) * strength + ring * 6 * strength (the silhouette's rim is a thin line)
    rim_light = math("POWER", rim.outputs["Facing"], 6.0, x=x - 700, y=y - 450) if style == "SHADOW" else \
        rim.outputs["Facing"]
    lit = math("MULTIPLY_ADD", rim_light, 1.5 if style != "SHADOW" else 3.0, level, x=x - 500, y=y - 400)
    glow = math("MULTIPLY", math("MULTIPLY_ADD", ring.outputs[0], 6.0, lit, x=x - 500, y=y - 150), strength.outputs[0],
                x=x - 300, y=y - 200)
    emission = _new(nt, "ShaderNodeEmission", HOLO + " Emission", x - 100, y - 200)
    nt.links.new(color, emission.inputs["Color"])
    nt.links.new(glow, emission.inputs["Strength"])

    # Cover: the pattern's own + 0.4 * rim + ring, times the texture alpha (lace stays see-through).
    cover_ring = math("ADD", math("MULTIPLY_ADD", rim.outputs["Facing"], 0.4, cover, x=x - 300, y=y - 650),
                      ring.outputs[0], x=x - 100, y=y - 650, clamp=True)
    alpha = cover_ring
    texture_alpha = _alpha_source(nt)
    if texture_alpha is not None:
        alpha = math("MULTIPLY", cover_ring, texture_alpha, x=x + 50, y=y - 650)
    clear = _new(nt, "ShaderNodeBsdfTransparent", HOLO + " Clear", x + 50, y - 400)
    hologram = _new(nt, "ShaderNodeMixShader", HOLO + " Shader", x + 200, y - 300)
    nt.links.new(alpha, hologram.inputs[0])
    nt.links.new(clear.outputs[0], hologram.inputs[1])
    nt.links.new(emission.outputs[0], hologram.inputs[2])
    shown = switch.outputs[0]
    if style == "CAMO":  # glass instead, faintly lit (hexagons, a thin rim, the ring), turning into the outfit over
        # the near part of the veil
        faint = math("MULTIPLY", math("ADD", math("MULTIPLY_ADD", math("POWER", rim.outputs["Facing"], 4.0, x=x - 700,
                                                                       y=y - 1700), 0.35, level, x=x - 500,
                                                  y=y - 1700), math("MULTIPLY", ring.outputs[0], 4.0, x=x - 500,
                                                                    y=y - 1850), x=x - 300, y=y - 1750),
                     strength.outputs[0], x=x - 100, y=y - 1750)
        hologram = _camo_glass(nt, HOLO, faint, texture_alpha, x + 200, y - 1000)
        shown = _smooth_node(nt, HOLO + " Decloak", attr.outputs[2], 0.0, 0.4, x - 900, y + 300)

    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (HOLO, i), out.location.x - 180, out.location.y + 150)
        nt.links.new(shown, mix.inputs[0])
        nt.links.new(hologram.outputs[0], mix.inputs[2])
        _splice(nt, out, mix)
    if bpy.app.version < (4, 2, 0) and mat.blend_method == "OPAQUE":  # legacy EEVEE ignores transparency
        mat[P_BLEND] = mat.blend_method
        mat.blend_method = "HASHED"
    mat[P_HOLO] = style
    _refraction(mat, _wants_refraction(mat))


def update_hologram(mat, color, strength, opacity, line_spacing, cell=None):
    """The veil's colour, glow, opacity and line spacing (world units); `cell` (object units) sizes the hexagons of
    the camouflage."""
    nodes = mat.node_tree.nodes if mat.node_tree else {}
    tint = nodes.get(HOLO + " Tint")
    if tint is not None:
        tint.outputs[0].default_value = tuple(color) + (1.0,)
    for name, value in ((" Strength", strength), (" Opacity", opacity)):
        node = nodes.get(HOLO + name)
        if node is not None:
            node.outputs[0].default_value = value
    lines = nodes.get(HOLO + " Lines")
    if lines is not None:  # scan bands repeat every 2*pi/20 texture units; a star every few line spacings
        scale = {"ShaderNodeTexWave": 0.31416, "ShaderNodeTexVoronoi": 0.2, "ShaderNodeTexNoise": 0.12}
        if lines.bl_idname == "ShaderNodeTexVoronoi" and getattr(lines, "feature", "") == "DISTANCE_TO_EDGE":
            scale["ShaderNodeTexVoronoi"] = 0.6  # (1.45: the shell of light's cracks: cells a few line spacings wide)
        lines.inputs["Scale"].default_value = scale.get(lines.bl_idname, 0.31416) / max(line_spacing, 1e-6)
    if cell is not None:
        _size_hexes(nodes, HOLO + " Camo", cell)


HEX_AROUND = 29  # 1.23: hexagons of the camouflage round her (a whole number: no seam at her back) ...
HEX_RADIUS = 4.6  # ... on a waist this many hexagons wide in radius


def _size_hexes(nodes, prefix, cell):
    """Hexagons about `cell` wide (object units) round her."""
    around, up = nodes.get(prefix + " Hex Around"), nodes.get(prefix + " Hex Up")
    if around is not None and up is not None:
        around.outputs[0].default_value = float(HEX_AROUND)
        up.outputs[0].default_value = HEX_AROUND / (2.0 * math.pi * HEX_RADIUS * max(cell, 1e-6))


def _wants_refraction(mat):
    """True when something of ours in `mat` wants EEVEE to refract through it: clear ice, optical camouflage."""
    clear = mat.node_tree.nodes.get(SURFACE + " Clarity") if mat.node_tree else None
    return ((clear is not None and clear.outputs[0].default_value > 0.0) or mat.get(P_SURFACE) == "CAMO"
            or mat.get(P_HOLO) == "CAMO")


def remove_hologram(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_HOLO):
        return
    _unsplice(nt, HOLO + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(HOLO)]:
        if node.bl_idname == "ShaderNodeValue":
            node.outputs[0].driver_remove("default_value")
        nt.nodes.remove(node)
    del mat[P_HOLO]
    _refraction(mat, _wants_refraction(mat))  # (put back before the blend mode it found)
    if P_BLEND in mat:
        mat.blend_method = mat[P_BLEND]
        del mat[P_BLEND]


def add_inner_glow(mat):
    """Back faces near the cut (`disperse_cut`) turn into flat glow: where an outfit is cut open its inside looks
    lit and solid instead of hollow. Front faces and the rest of the inside keep the surface."""
    nt = mat.node_tree
    if nt is None or mat.get(P_INNER):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    x = min(n.location.x for n in outputs) - 250
    y = min(n.location.y for n in outputs) - 1700
    attr = _new(nt, "ShaderNodeAttribute", INNER + " Attribute", x - 900, y,
                attribute_type="GEOMETRY", attribute_name=ATTR_CUT)
    # Fully lit over the first half of the depth, fading over the rest. outputs[2] is "Fac" / "Factor".
    near = _new(nt, "ShaderNodeMath", INNER + " Near", x - 700, y, operation="MULTIPLY", use_clamp=True)
    near.inputs[1].default_value = 2.0
    nt.links.new(attr.outputs[2], near.inputs[0])
    geometry = _new(nt, "ShaderNodeNewGeometry", INNER + " Geometry", x - 900, y - 250)
    back = _new(nt, "ShaderNodeMath", INNER + " Back", x - 500, y, operation="MULTIPLY")
    nt.links.new(near.outputs[0], back.inputs[0])
    nt.links.new(geometry.outputs["Backfacing"], back.inputs[1])
    fac = back
    alpha = _alpha_source(nt)
    if alpha is not None:  # cut-out texels stay see-through
        fac = _new(nt, "ShaderNodeMath", INNER + " Alpha", x - 300, y, operation="MULTIPLY")
        nt.links.new(back.outputs[0], fac.inputs[0])
        nt.links.new(alpha, fac.inputs[1])
    emission = _new(nt, "ShaderNodeEmission", INNER + " Emission", x - 300, y - 250)
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (INNER, i), out.location.x - 180, out.location.y + 300)
        nt.links.new(fac.outputs[0], mix.inputs[0])
        nt.links.new(emission.outputs[0], mix.inputs[2])
        _splice(nt, out, mix)
    mat[P_INNER] = 1


def update_inner_glow(mat, color, strength):
    nodes = mat.node_tree.nodes if mat.node_tree else {}
    emission = nodes.get(INNER + " Emission")
    if emission is not None:
        emission.inputs["Color"].default_value = tuple(color) + (1.0,)
        emission.inputs["Strength"].default_value = strength


def remove_inner_glow(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_INNER):
        return
    _unsplice(nt, INNER + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(INNER)]:
        nt.nodes.remove(node)
    del mat[P_INNER]


def add_layer(mat):
    """Where `disperse_layer` > 0 the surface is a dark, glossy undersuit with a fine web of glowing lines (cells
    on the rest position, so they stick to the body), or the symbiote's wet black goo."""
    nt = mat.node_tree
    if nt is None or mat.get(P_LAYER) == LAYER_REVISION:
        return
    remove_layer(mat)  # (one of an older revision)
    outputs = _outputs(nt)
    if not outputs:
        return
    x = min(n.location.x for n in outputs) - 250
    y = min(n.location.y for n in outputs) - 2300
    attr = _new(nt, "ShaderNodeAttribute", LAYER + " Attribute", x - 300, y + 200,
                attribute_type="GEOMETRY", attribute_name=ATTR_LAYER)
    rest = _new(nt, "ShaderNodeAttribute", LAYER + " Rest", x - 1100, y - 200,
                attribute_type="GEOMETRY", attribute_name=ATTR_REST)
    cells = _new(nt, "ShaderNodeTexVoronoi", LAYER + " Cells", x - 900, y - 200, voronoi_dimensions="3D",
                 feature="DISTANCE_TO_EDGE")
    nt.links.new(rest.outputs["Vector"], cells.inputs["Vector"])
    lines = _new(nt, "ShaderNodeMapRange", LAYER + " Lines", x - 700, y - 200)
    lines.inputs[2].default_value = 0.06  # line width, in cells
    lines.inputs[3].default_value = 1.0
    lines.inputs[4].default_value = 0.0
    nt.links.new(cells.outputs["Distance"], lines.inputs[0])
    strength = _new(nt, "ShaderNodeValue", LAYER + " Strength", x - 700, y - 450)
    glow = _new(nt, "ShaderNodeMath", LAYER + " Glow", x - 500, y - 250, operation="MULTIPLY")
    nt.links.new(lines.outputs[0], glow.inputs[0])
    nt.links.new(strength.outputs[0], glow.inputs[1])
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", LAYER + " BSDF", x - 300, y - 200)
    _set_input(bsdf, ("Metallic",), 0.8)
    _set_input(bsdf, ("Roughness",), 0.32)
    nt.links.new(glow.outputs[0], bsdf.inputs["Emission Strength"])
    # The symbiote's style: wet black goo instead (Style 1). (1.31) As it snaps back into her chest its smears and
    # veins stream in towards there: they are drawn that share (" Retract Pull", a frame driver) of the way from
    # where they are to " Retract Centre"
    centre = _new(nt, "ShaderNodeCombineXYZ", LAYER + " Retract Centre", x - 1300, y + 700)
    pull = _new(nt, "ShaderNodeValue", LAYER + " Retract Pull", x - 1700, y - 1000)
    pull.outputs[0].default_value = 0.0
    towards = _new(nt, "ShaderNodeVectorMath", LAYER + " Retract Towards", x - 1500, y - 900, operation="SUBTRACT")
    nt.links.new(centre.outputs[0], towards.inputs[0])
    nt.links.new(rest.outputs["Vector"], towards.inputs[1])
    pulled = _new(nt, "ShaderNodeVectorMath", LAYER + " Retract Pulled", x - 1300, y - 900, operation="SCALE")
    nt.links.new(towards.outputs["Vector"], pulled.inputs[0])
    nt.links.new(pull.outputs[0], pulled.inputs[3])
    flow = _new(nt, "ShaderNodeVectorMath", LAYER + " Retract Flow", x - 1100, y - 900, operation="ADD")
    nt.links.new(rest.outputs["Vector"], flow.inputs[0])
    nt.links.new(pulled.outputs["Vector"], flow.inputs[1])
    goo = _goo_shader(nt, LAYER + " Goo", flow.outputs["Vector"], x - 300, y - 800)
    alpha = _alpha_source(nt)
    if alpha is not None:  # lace and other cut-outs keep their holes
        nt.links.new(alpha, bsdf.inputs["Alpha"])
        nt.links.new(alpha, goo.inputs["Alpha"])
    # (1.27) the symbiote's face on the goo (set by update_layer; nothing while its strengths are 0): the eyes and
    # the teeth in white, and the mask split down the middle showing what is under the coat
    eyed, split, visor = _symbiote_face(nt, rest.outputs["Vector"], goo.outputs[0], x - 2000, y - 2600, goo)
    style = _new(nt, "ShaderNodeValue", LAYER + " Style", x - 300, y - 500)
    pick = _new(nt, "ShaderNodeMixShader", LAYER + " Pick", x - 50, y - 300)
    nt.links.new(_math(nt, LAYER, "MINIMUM", style.outputs[0], 1.0, x=x - 150, y=y - 500), pick.inputs[0])
    nt.links.new(bsdf.outputs[0], pick.inputs[1])
    nt.links.new(eyed, pick.inputs[2])
    # (1.41) Style 2: red muscle, its fibres running up and down the body
    muscle = _muscle_shader(nt, LAYER + " Muscle", rest.outputs["Vector"], x - 300, y - 1600)
    if alpha is not None:
        nt.links.new(alpha, muscle.inputs["Alpha"])
    meat = _new(nt, "ShaderNodeMixShader", LAYER + " Pick Muscle", x + 100, y - 300)
    nt.links.new(_math(nt, LAYER, "GREATER_THAN", style.outputs[0], 1.5, x=x - 150, y=y - 650), meat.inputs[0])
    nt.links.new(pick.outputs[0], meat.inputs[1])
    nt.links.new(muscle.outputs[0], meat.inputs[2])
    pick = meat
    # (1.27) Stay 1: the undersuit never turns into the final look (what shows of the new outfit has been reached)
    stay = _new(nt, "ShaderNodeValue", LAYER + " Stay", x - 900, y + 350)
    stay.outputs[0].default_value = 0.0
    # (1.51) Mask Only 1: it stays on her face alone, a mask; on the rest of her it passes with the edge
    only = _new(nt, "ShaderNodeValue", LAYER + " Mask Only", x - 1300, y + 250)
    only.outputs[0].default_value = 0.0
    off_face = _math(nt, LAYER, "MULTIPLY", only.outputs[0],
                     _math(nt, LAYER, "SUBTRACT", 1.0, visor, x=x - 1300, y=y + 150), x=x - 1100, y=y + 200)
    kept = _math(nt, LAYER, "MULTIPLY", stay.outputs[0], _math(nt, LAYER, "SUBTRACT", 1.0, off_face, x=x - 900,
                                                               y=y + 200), x=x - 800, y=y + 280)
    shown = _math(nt, LAYER, "MULTIPLY", _math(nt, LAYER, "MAXIMUM", attr.outputs[2], kept, x=x - 700,
                                              y=y + 350), _math(nt, LAYER, "SUBTRACT", 1.0, split, x=x - 500,
                                                                y=y + 350), x=x - 300, y=y + 350)
    # (1.29) the goo snaps back into her chest: gone outside a ball round " Retract Centre" whose radius " Retract
    # Radius" (a frame driver) shrinks to nothing, its edge " Retract Width" soft
    radius = _new(nt, "ShaderNodeValue", LAYER + " Retract Radius", x - 1300, y + 550)
    radius.outputs[0].default_value = 1e6
    width = _new(nt, "ShaderNodeValue", LAYER + " Retract Width", x - 1300, y + 450)
    width.outputs[0].default_value = 1.0
    far = _new(nt, "ShaderNodeVectorMath", LAYER + " Retract Distance", x - 1100, y + 650, operation="DISTANCE")
    nt.links.new(rest.outputs["Vector"], far.inputs[0])
    nt.links.new(centre.outputs[0], far.inputs[1])
    gone = _smooth_node(nt, LAYER + " Retract Gone", far.outputs["Value"],
                        _math(nt, LAYER, "SUBTRACT", radius.outputs[0], width.outputs[0], x=x - 1100, y=y + 500),
                        radius.outputs[0], x - 900, y + 600)
    shown = _math(nt, LAYER, "MULTIPLY", shown, _math(nt, LAYER, "SUBTRACT", 1.0, gone, x=x - 700, y=y + 600),
                  x=x - 200, y=y + 500)
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (LAYER, i), out.location.x - 180, out.location.y + 450)
        nt.links.new(shown, mix.inputs[0])
        nt.links.new(pick.outputs[0], mix.inputs[2])
        _splice(nt, out, mix)
    mat[P_LAYER] = LAYER_REVISION


EYE_TILT = 0.5236  # the symbiote's eyes: tilted up and out this far (radians, 30 degrees) ...
EYE_SHAPE = (0.6, 0.32, 0.5)  # ... half their length, half their width, their depth, in eye distances (their
# inner points stop short of the nose, the outer ones reach the temples)
TEETH_SHAPE = (1.0, 1.3, 0.19, 3.5)  # the grin: this far under the eye line, half its width, half its height (eye
# distances), this many teeth across an eye distance
MOUTH_GAP = 0.7  # 1.29, the roar: the jaws part this far at the middle (eye distances), less towards the corners ...
MOUTH_UPPER = 0.35  # ... (1.33) the upper teeth going up this share of it, the lower ones down the rest (the jaw drops;
# was 0.55, half each: 1.33 opens it wider, and the upper teeth would reach the eyes) ...
MOUTH_INSIDE = (0.09, 0.006, 0.012)  # ... the mouth dark red inside
EYE_RIDGE = (0.8, 1.05, 1.1, 1.6)  # (1.33) a lip of goo round each eye (raised from .. to its top, falling off from
# .. to; how far in by the eye's own shape: 1 its edge) ...
EYE_EDGE = 0.62  # ... the eye's white this much darker at its edge (a little grey-blue; full white in its middle) ...
FACE_BUMP = (0.05, 0.7)  # ... the bump of the lip and the teeth: as high as this many eye distances, this strong ...
TEETH_SHADE = (0.55, 0.45)  # ... the teeth this dark at their edges (rounded, not flat white), white this far in
GUM_SHARE = 0.5  # ... with 3D fangs, the drawn teeth gums: a band this share of their height, this red
GUM_COLOR = (0.16, 0.012, 0.022)
WHITE_GLOSS = (0.5, 0.18)  # ... and the eyes and teeth glossy: this much of a white reflection this rough
SPLIT_SHAPE = (0.9, 1.25, 1.7, 0.3)  # the mask splitting: half the opening at its widest, the face's half width and
# half height (eye distances), how far under the eye line the face's middle is
SPLIT_TOP = 1.2  # (1.35) ... and its half height above the middle: the goo stays on her brow and her head (a hood round
# her face; up to 1.7 her head showed bald once the goo had swallowed her hair)
FACE_DEPTH = (0.7, 1.0)  # the front of her head: this far from the eyes' plane the face marks fade (eye distances)
# (1.51) the hollow mask's stripes: two bars down one cheek (how far to that side of her middle line, half their
# width; eye distances), from this far under the eye line up to this far over it, in this red
MASK_STRIPES = ((0.85, 0.09), (0.5, 0.07))
MASK_STRIPE_SPAN = (-2.2, 1.0)
MASK_STRIPE_COLOR = (0.6, 0.02, 0.02)


def _symbiote_face(nt, rest, shader, x, y, goo=None):
    """The symbiote's face on the goo coat (1.27), on the rest position round her eye centres LAYER + " Eye L" /
    " Eye R" (vectors, object space; the axis from the left to the right " Eye Axis", the eye distance " Eye Size",
    set by update_layer): two big white almond eyes tilted EYE_TILT up and out (EYE_SHAPE), as much as " Eye
    Strength"; a grin of white teeth under them (TEETH_SHAPE), as much as " Teeth Strength"; and the mask splitting
    down the middle (SPLIT_SHAPE, as wide as " Split Open"), which the goo coat shows her face through. 1.33: the
    eyes and the teeth not flat: a lip of goo raised round each eye and the teeth rounded (a bump on the goo's BSDF
    `goo`, its coat too), the whites darker to their edges and glossy. 1.51: two red stripes down one cheek (" Stripes"
    1; MASK_STRIPES), under the eyes and the teeth. Returns (`shader` with the white light mixed in, the split: 1
    where the face shows, the face: 1 on the front of her head inside the split's oval, where a mask is)."""
    count = [0]

    def m(op, a, b=None, c=None, clamp=False):
        count[0] += 1
        return _math(nt, LAYER + " Face", op, a, b, c, x=x + 200 * (count[0] % 9), y=y - 40 * count[0], clamp=clamp)

    def v(op, a, b=None, scale=None):
        count[0] += 1
        node = _new(nt, "ShaderNodeVectorMath", "%s Face %s %d" % (LAYER, op, count[0]), x + 200 * (count[0] % 9),
                    y - 40 * count[0], operation=op)
        _feed(nt, node.inputs[0], a)
        if b is not None:
            _feed(nt, node.inputs[1], b)
        if scale is not None:
            _feed(nt, node.inputs[3], scale)
        return node.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else "Vector"]

    def smooth(value, low, high):
        count[0] += 1
        return _smooth_node(nt, "%s Face Smooth %d" % (LAYER, count[0]), value, low, high, x + 200 * (count[0] % 9),
                            y - 40 * count[0])

    size = _new(nt, "ShaderNodeValue", LAYER + " Eye Size", x - 400, y)
    size.outputs[0].default_value = 1.0
    strengths = {}
    for i, name in enumerate((" Eye Strength", " Teeth Strength", " Split Open", " Mouth Open")):
        node = _new(nt, "ShaderNodeValue", LAYER + name, x - 400, y - 150 - 120 * i)
        node.outputs[0].default_value = 0.0  # (frame drivers when they open and shut: update_layer)
        strengths[name] = node.outputs[0]
    axis = _new(nt, "ShaderNodeCombineXYZ", LAYER + " Eye Axis", x - 400, y - 550)
    axis.inputs[0].default_value = 1.0
    centres = {}
    for i, name in enumerate((" Eye L", " Eye R")):
        centres[name] = _new(nt, "ShaderNodeCombineXYZ", LAYER + name, x - 400, y - 700 - 150 * i).outputs[0]
    c30, s30 = math.cos(EYE_TILT), math.sin(EYE_TILT)
    half_long, half_wide, depth = (m("MULTIPLY", size.outputs[0], k) for k in EYE_SHAPE)
    # --- the eyes
    masks, insides = [], []
    for name, sign in ((" Eye L", -1.0), (" Eye R", 1.0)):
        out = v("SCALE", axis.outputs[0], scale=sign)
        e_u = v("ADD", v("SCALE", out, scale=c30), (0.0, 0.0, s30))  # along the almond, up and out
        e_v = v("ADD", v("SCALE", out, scale=-s30), (0.0, 0.0, c30))  # across it
        d = v("SUBTRACT", rest, centres[name])
        u, w = v("DOT_PRODUCT", d, e_u), v("DOT_PRODUCT", d, e_v)
        off = v("LENGTH", v("SUBTRACT", v("SUBTRACT", d, v("SCALE", e_u, scale=u)), v("SCALE", e_v, scale=w)))
        xu = m("DIVIDE", u, half_long)
        x2 = m("MULTIPLY", xu, xu)
        pointed = m("MAXIMUM", m("SUBTRACT", 1.0, x2), 0.05)  # (the almond narrows to its points)
        yw = m("DIVIDE", w, m("MULTIPLY", half_wide, pointed))
        zo = m("DIVIDE", off, depth)
        inside = m("ADD", m("ADD", x2, m("MULTIPLY", yw, yw)), m("MULTIPLY", zo, zo))
        masks.append(m("SUBTRACT", 1.0, smooth(inside, 0.92, 1.12)))
        insides.append(inside)
    eyes = m("MULTIPLY", m("MAXIMUM", masks[0], masks[1]), strengths[" Eye Strength"])
    near = m("MINIMUM", insides[0], insides[1])  # (1.33: 0 in the middle of an eye, 1 at its edge)
    # --- her face's frame: across (the axis), up, and how far off the eyes' plane (the front of her head only)
    mid = v("SCALE", v("ADD", centres[" Eye L"], centres[" Eye R"]), scale=0.5)
    d0 = v("SUBTRACT", rest, mid)
    hx = v("DOT_PRODUCT", d0, axis.outputs[0])
    hz = v("DOT_PRODUCT", d0, (0.0, 0.0, 1.0))
    off0 = v("LENGTH", v("SUBTRACT", v("SUBTRACT", d0, v("SCALE", axis.outputs[0], scale=hx)),
                        v("SCALE", (0.0, 0.0, 1.0), scale=hz)))
    front = m("SUBTRACT", 1.0, smooth(m("DIVIDE", off0, size.outputs[0]), FACE_DEPTH[0], FACE_DEPTH[1]))
    gx = m("DIVIDE", hx, size.outputs[0])  # (in eye distances)
    gz = m("DIVIDE", hz, size.outputs[0])
    # --- the grin: a band of teeth under the eye line, pointed top and bottom, narrowing to the corners
    tz = m("ADD", gz, TEETH_SHAPE[0])
    taper = m("MAXIMUM", m("SUBTRACT", 1.0, m("MULTIPLY", m("DIVIDE", gx, TEETH_SHAPE[1]),
                                              m("DIVIDE", gx, TEETH_SHAPE[1]))), 0.0)
    saw = m("MULTIPLY", m("ABSOLUTE", m("SUBTRACT", m("FRACT", m("MULTIPLY_ADD", gx, TEETH_SHAPE[3], 0.5)), 0.5)),
            2.0)
    half = m("MULTIPLY", m("MULTIPLY", taper, TEETH_SHAPE[2]), m("MULTIPLY_ADD", saw, 0.55, 0.45))
    # (1.29) the roar: the jaws part (Mouth Open), the upper teeth up and the lower ones down, dark red between them
    # (1.33: the upper teeth go up MOUTH_UPPER of it, the lower ones down the rest)
    gap = m("MULTIPLY", m("MULTIPLY", strengths[" Mouth Open"], MOUTH_GAP), m("SQRT", taper))
    dists = [m("ABSOLUTE", m("SUBTRACT", tz, m("MULTIPLY", gap, MOUTH_UPPER))),
             m("ABSOLUTE", m("ADD", tz, m("MULTIPLY", gap, 1.0 - MOUTH_UPPER)))]
    rows = [m("SUBTRACT", 1.0, smooth(m("SUBTRACT", d, half), 0.0, 0.05)) for d in dists]
    teeth = m("MULTIPLY", m("MAXIMUM", rows[0], rows[1]),
              m("MULTIPLY", smooth(taper, 0.0, 0.08), strengths[" Teeth Strength"]))
    middle = m("SUBTRACT", tz, m("MULTIPLY", gap, MOUTH_UPPER - 0.5))  # (from the middle of the open mouth)
    inside = m("MULTIPLY", m("MULTIPLY", m("SUBTRACT", 1.0, smooth(m("ABSOLUTE", middle), m("MULTIPLY", gap, 0.38),
                                                                  m("MULTIPLY", gap, 0.5))),
                             smooth(taper, 0.0, 0.08)), m("MULTIPLY", front, smooth(gap, 0.0, 0.02)), clamp=True)
    # (1.33) with 3D fangs (" Fangs" 1) the drawn teeth are the gums they stand in: a smooth dark red band each
    fangs = _new(nt, "ShaderNodeValue", LAYER + " Fangs", x - 400, y - 650).outputs[0]
    gum_half = m("MULTIPLY", m("MULTIPLY", taper, TEETH_SHAPE[2]), GUM_SHARE)
    gums = m("MAXIMUM", *[m("SUBTRACT", 1.0, smooth(m("SUBTRACT", d, gum_half), 0.0, 0.04)) for d in dists])
    gums = m("MULTIPLY", m("MULTIPLY", m("MULTIPLY", gums, smooth(taper, 0.0, 0.08)), strengths[" Teeth Strength"]),
             m("MULTIPLY", fangs, front), clamp=True)
    teeth = m("MULTIPLY", teeth, m("SUBTRACT", 1.0, fangs))
    white_mask = m("MULTIPLY", m("MAXIMUM", eyes, teeth), front, clamp=True)
    # (1.33) not flat: how far into a tooth (from its saw edge) and into an eye (from its rim) a point is
    inner = m("MAXIMUM", m("SUBTRACT", half, dists[0]), m("SUBTRACT", half, dists[1]))
    teeth_shade = m("MULTIPLY_ADD", smooth(inner, 0.0, TEETH_SHADE[1] * TEETH_SHAPE[2]), 1.0 - TEETH_SHADE[0],
                    TEETH_SHADE[0])
    eye_shade = m("MULTIPLY_ADD", m("SUBTRACT", 1.0, smooth(near, 0.25, 1.0)), 1.0 - EYE_EDGE, EYE_EDGE)
    shade = m("MULTIPLY_ADD", m("SUBTRACT", eye_shade, teeth_shade), m("GREATER_THAN", eyes, teeth), teeth_shade)
    lip = m("MULTIPLY", m("MULTIPLY", smooth(near, EYE_RIDGE[0], EYE_RIDGE[1]),
                          m("SUBTRACT", 1.0, smooth(near, EYE_RIDGE[2], EYE_RIDGE[3]))), strengths[" Eye Strength"])
    rounded = m("MULTIPLY", m("MULTIPLY", smooth(inner, 0.0, 0.5 * TEETH_SHAPE[2]), teeth), 0.6)
    height = m("MULTIPLY", m("MAXIMUM", lip, rounded), front, clamp=True)
    bump = _new(nt, "ShaderNodeBump", LAYER + " Face Bump", x - 400, y - 1500)
    bump.inputs["Strength"].default_value = FACE_BUMP[1]
    nt.links.new(height, bump.inputs["Height"])
    nt.links.new(m("MULTIPLY", size.outputs[0], FACE_BUMP[0]), bump.inputs["Distance"])
    if goo is not None:  # (on the goo itself: what bumps it now goes through ours; its coat gets ours alone)
        normal = goo.inputs["Normal"]
        if normal.links:
            nt.links.new(normal.links[0].from_socket, bump.inputs["Normal"])
        nt.links.new(bump.outputs["Normal"], normal)
        coat = goo.inputs.get("Coat Normal") or goo.inputs.get("Clearcoat Normal")
        if coat is not None:
            coat_bump = _new(nt, "ShaderNodeBump", LAYER + " Face Coat Bump", x - 400, y - 1700)
            coat_bump.inputs["Strength"].default_value = FACE_BUMP[1]
            nt.links.new(height, coat_bump.inputs["Height"])
            nt.links.new(m("MULTIPLY", size.outputs[0], FACE_BUMP[0]), coat_bump.inputs["Distance"])
            nt.links.new(coat_bump.outputs["Normal"], coat)
    # --- the mask splitting down the middle: her face shows inside a band round the middle line, Split Open wide
    opening = m("MULTIPLY", strengths[" Split Open"], SPLIT_SHAPE[0])
    upright = m("ADD", gz, SPLIT_SHAPE[3])
    tall = m("SUBTRACT", SPLIT_SHAPE[2], m("MULTIPLY", m("GREATER_THAN", upright, 0.0),
                                           SPLIT_SHAPE[2] - SPLIT_TOP))  # (1.35: less above its middle)
    face = m("SUBTRACT", 1.0, smooth(m("ADD", m("MULTIPLY", m("DIVIDE", gx, SPLIT_SHAPE[1]),
                                                  m("DIVIDE", gx, SPLIT_SHAPE[1])),
                                         m("MULTIPLY", m("DIVIDE", upright, tall), m("DIVIDE", upright, tall))),
                                     0.85, 1.0))
    split = m("MULTIPLY", m("MULTIPLY", m("SUBTRACT", 1.0, smooth(m("ABSOLUTE", gx), m("MULTIPLY", opening, 0.85),
                                                                 opening)),
                            smooth(opening, 0.0, 0.02)), m("MULTIPLY", face, front), clamp=True)
    # (1.51) the mask's stripes: two bars down one cheek from over the brow to the jaw, in dark red on the goo
    stripes = _new(nt, "ShaderNodeValue", LAYER + " Stripes", x - 400, y - 2200).outputs[0]
    bars = m("MAXIMUM", *[m("SUBTRACT", 1.0, smooth(m("ABSOLUTE", m("ADD", gx, at)), 0.7 * wide, wide))
                          for at, wide in MASK_STRIPES])
    long = m("MULTIPLY", smooth(gz, MASK_STRIPE_SPAN[0], MASK_STRIPE_SPAN[0] + 0.15),
             m("SUBTRACT", 1.0, smooth(gz, MASK_STRIPE_SPAN[1] - 0.15, MASK_STRIPE_SPAN[1])))
    visor = m("MULTIPLY", face, front)
    drawn = m("MULTIPLY", m("MULTIPLY", bars, long), m("MULTIPLY", stripes, visor), clamp=True)
    red = _new(nt, "ShaderNodeBsdfPrincipled", LAYER + " Stripe Red", x - 400, y - 1600)
    _set_input(red, ("Base Color",), MASK_STRIPE_COLOR + (1.0,))
    _set_input(red, ("Roughness",), 0.35)
    gum = _new(nt, "ShaderNodeBsdfPrincipled", LAYER + " Gums", x - 400, y - 1450)
    _set_input(gum, ("Base Color",), GUM_COLOR + (1.0,))
    _set_input(gum, ("Roughness",), 0.3)
    mouth = _new(nt, "ShaderNodeBsdfPrincipled", LAYER + " Mouth Inside", x - 400, y - 1300)
    _set_input(mouth, ("Base Color",), MOUTH_INSIDE + (1.0,))
    _set_input(mouth, ("Roughness",), 0.25)
    gaping = _new(nt, "ShaderNodeMixShader", LAYER + " Mouth Mix", x - 250, y - 1250)
    nt.links.new(inside, gaping.inputs[0])
    nt.links.new(shader, gaping.inputs[1])
    nt.links.new(mouth.outputs[0], gaping.inputs[2])
    white = _new(nt, "ShaderNodeEmission", LAYER + " Eye White", x - 400, y - 1050)
    white.inputs["Color"].default_value = (0.92, 0.96, 1.0, 1.0)
    white.inputs["Strength"].default_value = 1.8
    # (1.37) Evil Eyes: from their middle out (" Evil Spread", a frame driver: 0 .. EVIL_REACH) the eyes, not the
    # teeth, turn " Evil Color", hotter in the middle, glowing " Evil Glow" (a frame driver: it throbs)
    spread = _new(nt, "ShaderNodeValue", LAYER + " Evil Spread", x - 400, y - 1900).outputs[0]
    glow = _new(nt, "ShaderNodeValue", LAYER + " Evil Glow", x - 400, y - 2000).outputs[0]
    evil = _new(nt, "ShaderNodeRGB", LAYER + " Evil Color", x - 400, y - 2100)
    evil.outputs[0].default_value = (1.0, 0.03, 0.015, 1.0)
    turned = m("MULTIPLY", m("SUBTRACT", 1.0, smooth(near, m("SUBTRACT", spread, EVIL_EDGE), spread)),
               m("GREATER_THAN", eyes, teeth))
    colour, strength = _evil_colour(nt, LAYER + " Evil", evil.outputs[0], near, glow, turned,
                                    (0.92, 0.96, 1.0, 1.0), m("MULTIPLY", shade, 1.8), x - 900, y - 2300)
    nt.links.new(colour, white.inputs["Color"])
    nt.links.new(strength, white.inputs["Strength"])  # (1.33: darker to their edges)
    gloss = _new(nt, "ShaderNodeBsdfGlossy", LAYER + " Eye Gloss", x - 400, y - 1200)
    gloss.inputs["Color"].default_value = (WHITE_GLOSS[0],) * 3 + (1.0,)
    gloss.inputs["Roughness"].default_value = WHITE_GLOSS[1]
    nt.links.new(bump.outputs["Normal"], gloss.inputs["Normal"])
    wet = _new(nt, "ShaderNodeAddShader", LAYER + " Eye Wet", x - 250, y - 1100)
    nt.links.new(white.outputs[0], wet.inputs[0])
    nt.links.new(gloss.outputs[0], wet.inputs[1])
    mix = _new(nt, "ShaderNodeMixShader", LAYER + " Eye Mix", x - 150, y - 1050)
    nt.links.new(white_mask, mix.inputs[0])
    striped = _new(nt, "ShaderNodeMixShader", LAYER + " Stripe Mix", x - 250, y - 1600)
    nt.links.new(drawn, striped.inputs[0])
    nt.links.new(gaping.outputs[0], striped.inputs[1])
    nt.links.new(red.outputs[0], striped.inputs[2])
    gummed = _new(nt, "ShaderNodeMixShader", LAYER + " Gum Mix", x - 200, y - 1350)
    nt.links.new(gums, gummed.inputs[0])
    nt.links.new(striped.outputs[0], gummed.inputs[1])
    nt.links.new(gum.outputs[0], gummed.inputs[2])
    nt.links.new(gummed.outputs[0], mix.inputs[1])
    nt.links.new(wet.outputs[0], mix.inputs[2])
    return mix.outputs[0], split, visor


EYES_OPEN = (3.0, 7.0, 0.12, 0.3)  # the symbiote's eyes open from (frames, share of the coat's span) to (frames, share)


def eyes_open_at(cover, back):
    """The frame the symbiote's eyes are open on a goo coat that reaches her eyes at frame `cover` and leaves them at
    `back` (a thin coat squeezes the beats): the picture's big moment at her face (1.28)."""
    span = max(float(back) - float(cover), 1.0)
    return float(cover) + min(EYES_OPEN[1], EYES_OPEN[3] * span)


ROAR_LEAD = 0.25  # 1.29: the roar starts this many seconds after the grin is open ...
ROAR_OPEN = (0.2, 0.25)  # ... the jaws part over this many seconds and close over this many at its end ...
SPLIT_AFTER_ROAR = 0.15  # ... and the mask splits no sooner than this many seconds after it


def face_beats(cover, back, fps, teeth=True, split=None, roar=0.0, retract=None):
    """When the symbiote's face does what, in frames (1.27, 1.29), for a goo coat that reaches her eyes at frame
    `cover` and leaves them at `back` (a thin coat squeezes the beats; past cover + 1e5 it stays): {"fps", "eyes": the
    eyes open from .. to, "shut": they shut from .. to, "teeth": the grin opens from .. to (None without `teeth`),
    "roar": (start, end) the jaws are parted roaring for `roar` seconds after the grin (None: no roar, or no room for
    one before the coat leaves or the goo snaps back in at frame `retract`), "split": (open at, frames it takes,
    close at or None) with `split` (seconds after `cover` the mask splits, seconds it stays open; 0: for good), after
    the roar}."""
    cover, back = float(cover), float(back)
    span = max(back - cover, 1.0)  # (frames the coat covers her eyes)
    lasting = back > cover + 1e5  # (the goo coat stays: the mask closes again after Stays Open)

    def at(frames, share):
        return min(frames, share * span)

    out = {"fps": fps, "eyes": (cover + at(EYES_OPEN[0], EYES_OPEN[2]), eyes_open_at(cover, back)),
           "shut": (back - at(6.0, 0.3), back - at(2.0, 0.1)),
           "teeth": (cover + at(8.0, 0.4), cover + at(13.0, 0.55)) if teeth else None, "roar": None, "split": None}
    if roar > 0.0:
        start = (out["teeth"] or out["eyes"])[1] + ROAR_LEAD * fps
        end = start + roar * fps
        if not lasting:
            end = min(end, back - at(8.0, 0.4))
        if retract is not None:
            end = min(end, float(retract))
        if end - start >= 0.3 * fps:
            out["roar"] = (start, end)
    if split is not None:
        after, hold = split
        open_at = max(cover + at(6.0, 0.3), cover + after * fps)
        if out["roar"] is not None:
            open_at = max(open_at, out["roar"][1] + SPLIT_AFTER_ROAR * fps)
        if not lasting:
            open_at = min(open_at, back - at(8.0, 0.4))
        opens = at(5.0, 0.15)
        close_at = open_at + opens + hold * fps if hold > 0.0 else None
        if close_at is not None and not lasting and close_at > back - at(4.0, 0.2):
            close_at = None  # (the coat goes before it would close: it stays open)
        out["split"] = (open_at, opens, close_at)
    return out


def _face_clock(sock, expression, mask=None):
    """A frame driver `expression` on the value socket `sock` (None: no driver, 0); by the transformation's own time
    when the effect of `mask` has one (1.30, clock.py)."""
    sock.driver_remove("default_value")
    sock.default_value = 0.0
    if expression is not None:
        from . import clock

        clock.drive(sock, "default_value", expression, mask)


def _muscle_shader(nt, prefix, rest, x, y):
    """(1.41) Wet red muscle: fibres running up and down the body (a noise on the rest position squeezed along its
    height, so its streaks run up and down; `prefix` + " Fibres" sized by update_layer), darker between them, raised a
    little, a few pale tendon streaks. Returns the BSDF node."""
    squeeze = _new(nt, "ShaderNodeVectorMath", prefix + " Squeeze", x - 1200, y, operation="MULTIPLY")
    nt.links.new(rest, squeeze.inputs[0])
    squeeze.inputs[1].default_value = (1.0, 1.0, 0.12)
    fibres = _new(nt, "ShaderNodeTexNoise", prefix + " Fibres", x - 1000, y, noise_dimensions="3D")
    nt.links.new(squeeze.outputs[0], fibres.inputs["Vector"])
    fibres.inputs["Detail"].default_value = 3.0
    lines = _smooth_node(nt, prefix + " Lines", fibres.outputs[0], 0.42, 0.62, x - 800, y)
    tendon = _new(nt, "ShaderNodeTexNoise", prefix + " Tendons", x - 1000, y - 350, noise_dimensions="3D")
    nt.links.new(squeeze.outputs[0], tendon.inputs["Vector"])
    tendon.inputs["Detail"].default_value = 1.0
    pale = _smooth_node(nt, prefix + " Pale", tendon.outputs[0], 0.68, 0.74, x - 800, y - 350)
    red = _lerp(nt, (0.16, 0.01, 0.012), (0.55, 0.045, 0.04), lines, prefix + " Red", x - 600, y)
    color = _lerp(nt, red, (0.8, 0.68, 0.6), pale, prefix + " Color", x - 400, y)
    bump = _new(nt, "ShaderNodeBump", prefix + " Bump", x - 400, y - 300)
    bump.inputs["Strength"].default_value = 0.45
    nt.links.new(lines, bump.inputs["Height"])
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", prefix + " BSDF", x - 150, y)
    nt.links.new(color, bsdf.inputs["Base Color"])
    _set_input(bsdf, ("Roughness",), 0.27)
    nt.links.new(bump.outputs[0], bsdf.inputs["Normal"])
    return bsdf


def update_layer(mat, color, glow_color, lines, cell, goo=None, eyes=None, stay=False, retract=None, mask=None,
                 evil=None, muscle=False, mask_only=False, stripes=False):
    """Undersuit colour, colour and brightness of its lines, cell size in object units; `goo` = (colour, smear size,
    metallic, sheen, pulse) for the symbiote's goo instead, and with it `eyes` = (left centre, right centre, the axis
    from the left to the right, the eye distance, clock) for the symbiote's face on it (None: none). The clock is a
    strength, or the face's beats (face_beats). `retract` (1.29): (centre, radius, width, first frame, frames) of the
    goo snapping back into her chest (object space: it is gone outside a ball round the centre shrinking from the
    radius to nothing), or None. `mask`: the effect's, whose own time the face's drivers follow (1.30). `evil` (1.37,
    evil.look): the eyes turning evil, or None. With the face (1.51): `mask_only`, a coat that stays does so on her
    face alone; `stripes`, two red stripes down one cheek."""
    nodes = mat.node_tree.nodes if mat.node_tree else {}
    for name, on in ((" Mask Only", mask_only), (" Stripes", stripes)):  # (they need her face's frame: the eyes)
        node = nodes.get(LAYER + name)
        if node is not None:
            node.outputs[0].default_value = 1.0 if on and goo is not None and eyes is not None else 0.0
    _evil_clock(nodes, LAYER + " Evil", evil if eyes is not None else None, mask)
    bsdf = nodes.get(LAYER + " BSDF")
    if bsdf is not None:
        _set_input(bsdf, ("Base Color",), tuple(color) + (1.0,))
        _set_input(bsdf, ("Emission Color", "Emission"), tuple(glow_color) + (1.0,))
    strength = nodes.get(LAYER + " Strength")
    if strength is not None:
        strength.outputs[0].default_value = lines
    cells = nodes.get(LAYER + " Cells")
    if cells is not None:
        cells.inputs["Scale"].default_value = 1.0 / max(cell, 1e-6)
    style = nodes.get(LAYER + " Style")
    if style is not None:
        style.outputs[0].default_value = 2.0 if muscle else (0.0 if goo is None else 1.0)
    for name, scale in ((" Muscle Fibres", 2.5), (" Muscle Tendons", 0.6)):  # (1.41)
        node = nodes.get(LAYER + name)
        if node is not None:
            node.inputs["Scale"].default_value = scale / max(cell, 1e-6)
    if nodes.get(LAYER + " Stay") is not None:
        nodes[LAYER + " Stay"].outputs[0].default_value = 1.0 if stay else 0.0
    if goo is not None:
        _set_goo(nodes, LAYER + " Goo", *goo)
    strength = nodes.get(LAYER + " Eye Strength")
    if strength is not None:
        when = eyes[4] if eyes is not None else 0.0
        clocks = {" Eye Strength": None, " Teeth Strength": None, " Split Open": None, " Mouth Open": None}
        if isinstance(when, dict):
            fps = float(when.get("fps", 30.0))
            shut = "(1 - smoothstep(%.2f, %.2f, frame))" % when["shut"]
            clocks[" Eye Strength"] = "smoothstep(%.2f, %.2f, frame) * %s" % (when["eyes"] + (shut,))
            if when.get("teeth") is not None:
                clocks[" Teeth Strength"] = "smoothstep(%.2f, %.2f, frame) * %s" % (when["teeth"] + (shut,))
            if when.get("roar") is not None:
                start, end = when["roar"]
                clocks[" Mouth Open"] = "smoothstep(%.2f, %.2f, frame) * (1 - smoothstep(%.2f, %.2f, frame))" % (
                    start, start + ROAR_OPEN[0] * fps, end - ROAR_OPEN[1] * fps, end)
            if when.get("split") is not None:
                open_at, opens, close_at = when["split"]
                clocks[" Split Open"] = "smoothstep(%.2f, %.2f, frame)" % (open_at, open_at + opens) + (
                    " * (1 - smoothstep(%.2f, %.2f, frame))" % (close_at, close_at + opens) if close_at is not None
                    else "")
        for name, expression in clocks.items():
            node = nodes.get(LAYER + name)
            if node is not None:
                _face_clock(node.outputs[0], expression, mask)
        fangs = nodes.get(LAYER + " Fangs")  # (1.33: 3D fangs stand in the drawn teeth, now gums)
        if fangs is not None:
            fangs.outputs[0].default_value = 1.0 if isinstance(when, dict) and when.get("fangs") else 0.0
        if not isinstance(when, dict):
            strength.outputs[0].default_value = float(when)
        if eyes is not None:
            for name, vector in ((" Eye L", eyes[0]), (" Eye R", eyes[1]), (" Eye Axis", eyes[2])):
                node = nodes.get(LAYER + name)
                if node is not None:
                    for i in range(3):
                        node.inputs[i].default_value = float(vector[i])
            if nodes.get(LAYER + " Eye Size") is not None:
                nodes[LAYER + " Eye Size"].outputs[0].default_value = float(eyes[3])
    # (1.29) the goo snapping back into her chest: the ball it is left in shrinks from the radius to nothing, slowly
    # then fast
    radius = nodes.get(LAYER + " Retract Radius")
    if radius is not None:
        radius.outputs[0].driver_remove("default_value")
        radius.outputs[0].default_value = 1e6
        centre = nodes.get(LAYER + " Retract Centre")
        width = nodes.get(LAYER + " Retract Width")
        if retract is not None and centre is not None and width is not None:
            for i in range(3):
                centre.inputs[i].default_value = float(retract[0][i])
            width.outputs[0].default_value = float(retract[2])
            _face_clock(radius.outputs[0], "%.5f * (1 - pow(clamp((frame - %.2f) / %.2f, 0, 1), 2))" % (
                retract[1], retract[3], max(retract[4], 1e-3)), mask)
    pull = nodes.get(LAYER + " Retract Pull")  # (1.31: its smears and veins streaming in)
    if pull is not None:
        _face_clock(pull.outputs[0], "%.3f * pow(clamp((frame - %.2f) / %.2f, 0, 1), 2)" % (
            RETRACT_FLOW, retract[3], max(retract[4], 1e-3)) if retract is not None else None, mask)


def _evil_colour(nt, prefix, evil, near, glow, turned, white, white_strength, x, y):
    """(1.37) The colour and the emission strength of an eye turning evil: `white` glowing `white_strength` where it
    has not (`turned` 0), `evil` (a socket) hotter towards its middle (`near`: 0 in its middle, 1 at its edge; evil.HOT
    mixed in up to evil.HOT_SHARE) glowing `glow` (more in the middle, EVIL_FALL) where it has (`turned` 1). Each
    value a socket or a number; returns (colour, strength) sockets."""
    from . import evil as evil_mod

    core = _math(nt, prefix, "SUBTRACT", 1.0, _smooth_node(nt, prefix + " Core", near, 0.0, 0.6, x, y), x=x + 200, y=y)
    hot = _new(nt, "ShaderNodeMixRGB", prefix + " Hot", x + 400, y, blend_type="MIX")
    nt.links.new(_math(nt, prefix, "MULTIPLY", core, evil_mod.HOT_SHARE, x=x + 200, y=y - 100), hot.inputs[0])
    _feed(nt, hot.inputs[1], evil)
    hot.inputs[2].default_value = tuple(evil_mod.HOT) + (1.0,)
    colour = _new(nt, "ShaderNodeMixRGB", prefix + " Colour", x + 600, y, blend_type="MIX")
    _feed(nt, colour.inputs[0], turned)
    _feed(nt, colour.inputs[1], white)
    nt.links.new(hot.outputs[0], colour.inputs[2])
    fall = _math(nt, prefix, "SUBTRACT", EVIL_FALL[0],
                 _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "MINIMUM", near, 1.0, x=x, y=y - 300), EVIL_FALL[1],
                       x=x + 200, y=y - 300), x=x + 400, y=y - 300)
    lit = _math(nt, prefix, "MULTIPLY", glow, fall, x=x + 600, y=y - 300)
    strength = _math(nt, prefix, "MULTIPLY_ADD", turned, _math(nt, prefix, "SUBTRACT", lit, white_strength, x=x + 800,
                                                               y=y - 300), white_strength, x=x + 1000, y=y - 300)
    return colour.outputs[0], strength


def _evil_clock(nodes, prefix, evil, mask):
    """(1.37) An evil eye's colour and the frame drivers of how far it has spread and how it glows from `evil`
    (evil.look: colour, glow, first frame, frames it spreads over, frames a throb; None: never)."""
    from . import evil as evil_mod

    spread, glow, colour = (nodes.get(prefix + name) for name in (" Spread", " Glow", " Color"))
    if spread is None or glow is None:
        return
    if evil is None:
        _face_clock(spread.outputs[0], None, mask)
        _face_clock(glow.outputs[0], None, mask)
        return
    tint, strength, start, frames, beat = evil
    if colour is not None:
        colour.outputs[0].default_value = tuple(tint)[:3] + (1.0,)
    _face_clock(spread.outputs[0], "%.3f * smoothstep(%.2f, %.2f, frame)" % (EVIL_REACH, start, start + frames), mask)
    _face_clock(glow.outputs[0], "%.4f * smoothstep(%.2f, %.2f, frame) * (1 + %.3f * sin(6.28319 * (frame - %.2f)"
                " / %.3f))" % (strength, start, start + frames, evil_mod.PULSE[0], start, max(beat, 1e-3)), mask)


def base_texture_image(mat):
    """(1.37) The image of a material's base texture: the mmd_tools base texture, else the first image upstream of a
    Principled BSDF's Base Color (not one of ours); None."""
    nt = mat.node_tree if mat is not None else None
    if nt is None:
        return None
    tex = nt.nodes.get("mmd_base_tex")
    if tex is not None and tex.bl_idname == "ShaderNodeTexImage" and tex.image is not None:
        return tex.image
    for node in nt.nodes:
        if node.bl_idname != "ShaderNodeBsdfPrincipled" or node.name.startswith("MMDD"):
            continue
        todo, seen = [node.inputs["Base Color"]], set()
        while todo:
            for link in todo.pop().links:
                source = link.from_node
                if source.name in seen:
                    continue
                seen.add(source.name)
                if source.bl_idname == "ShaderNodeTexImage" and source.image is not None:
                    return source.image
                todo.extend(sock for sock in source.inputs if sock.links)
    return None


def add_evil_eyes(mat):
    """(1.37) A creature's own white eyes turning evil (evil.py finds them, update_evil_eyes sets them): where the
    material's base texture is a bright (" Light", linear), colourless white inside the region round either eye
    (" Centre L" / " R", " Half L" / " R": object space, the rest position), from the eye's middle out as " Spread"
    grows, the colour and glow of _evil_colour instead of the surface, wet. Under the goo coat (before LAYER in
    _CHAIN): it shows once the goo has left the face."""
    from . import evil as evil_mod

    nt = mat.node_tree
    if nt is None or mat.get(P_EVIL) == EVIL_REVISION:
        return
    remove_evil_eyes(mat)
    outputs = _outputs(nt)
    if not outputs:
        return
    x = min(n.location.x for n in outputs) - 250
    y = min(n.location.y for n in outputs) - 4200
    count = [0]

    def m(op, a, b=None, c=None):
        count[0] += 1
        return _math(nt, EVIL, op, a, b, c, x=x - 1800 + 200 * (count[0] % 8), y=y - 40 * count[0])

    def smooth(value, low, high):
        count[0] += 1
        return _smooth_node(nt, "%s Smooth %d" % (EVIL, count[0]), value, low, high, x - 1800 + 200 * (count[0] % 8),
                            y - 40 * count[0])

    rest = _new(nt, "ShaderNodeAttribute", EVIL + " Rest", x - 2400, y, attribute_type="GEOMETRY",
                attribute_name=ATTR_REST).outputs["Vector"]
    base = _base_color(nt)
    gray = _new(nt, "ShaderNodeRGBToBW", EVIL + " Gray", x - 2400, y - 200)
    _feed(nt, gray.inputs[0], base)
    hsv = _new(nt, "ShaderNodeSeparateColor", EVIL + " HSV", x - 2400, y - 400, mode="HSV")
    _feed(nt, hsv.inputs[0], base)
    light = _new(nt, "ShaderNodeValue", EVIL + " Light", x - 2400, y - 600)
    light.outputs[0].default_value = 1.0
    bright = m("MULTIPLY", smooth(gray.outputs[0], m("MULTIPLY", light.outputs[0], 0.8), light.outputs[0]),
               m("SUBTRACT", 1.0, smooth(hsv.outputs[1], evil_mod.GREY, evil_mod.GREY + 0.12)))
    nears, insides = [], []
    for k, side in enumerate((" L", " R")):
        centre = _new(nt, "ShaderNodeCombineXYZ", EVIL + " Centre" + side, x - 2400, y - 800 - 300 * k)
        half = _new(nt, "ShaderNodeCombineXYZ", EVIL + " Half" + side, x - 2400, y - 950 - 300 * k)
        for i in range(3):
            centre.inputs[i].default_value = 0.0
            half.inputs[i].default_value = 1e-4
        offset = _new(nt, "ShaderNodeVectorMath", "%s Offset%s" % (EVIL, side), x - 2200, y - 800 - 300 * k,
                      operation="SUBTRACT")
        nt.links.new(rest, offset.inputs[0])
        nt.links.new(centre.outputs[0], offset.inputs[1])
        scaled = _new(nt, "ShaderNodeVectorMath", "%s Scaled%s" % (EVIL, side), x - 2000, y - 800 - 300 * k,
                      operation="DIVIDE")
        nt.links.new(offset.outputs["Vector"], scaled.inputs[0])
        nt.links.new(half.outputs[0], scaled.inputs[1])
        length = _new(nt, "ShaderNodeVectorMath", "%s Length%s" % (EVIL, side), x - 1800, y - 800 - 300 * k,
                      operation="LENGTH")
        nt.links.new(scaled.outputs["Vector"], length.inputs[0])
        nears.append(length.outputs["Value"])
        insides.append(m("SUBTRACT", 1.0, smooth(length.outputs["Value"], 1.0, 1.3)))
    near = m("MINIMUM", nears[0], nears[1])
    spread = _new(nt, "ShaderNodeValue", EVIL + " Spread", x - 2400, y - 1500).outputs[0]
    glow = _new(nt, "ShaderNodeValue", EVIL + " Glow", x - 2400, y - 1600).outputs[0]
    colour_node = _new(nt, "ShaderNodeRGB", EVIL + " Color", x - 2400, y - 1700)
    colour_node.outputs[0].default_value = (1.0, 0.03, 0.015, 1.0)
    turned = m("SUBTRACT", 1.0, smooth(near, m("SUBTRACT", spread, EVIL_EDGE), spread))
    amount = m("MULTIPLY", m("MULTIPLY", bright, m("MAXIMUM", insides[0], insides[1])), turned)
    alpha = _alpha_source(nt)
    if alpha is not None:  # (cut-out texels stay cut out)
        amount = m("MULTIPLY", amount, alpha)
    colour, strength = _evil_colour(nt, EVIL, colour_node.outputs[0], near, glow, 1.0, (1.0, 1.0, 1.0, 1.0), 0.0,
                                    x - 900, y - 1900)
    emission = _new(nt, "ShaderNodeEmission", EVIL + " Emission", x - 300, y - 1500)
    nt.links.new(colour, emission.inputs["Color"])
    nt.links.new(strength, emission.inputs["Strength"])
    gloss = _new(nt, "ShaderNodeBsdfGlossy", EVIL + " Gloss", x - 300, y - 1700)
    gloss.inputs["Color"].default_value = (EVIL_GLOSS[0],) * 3 + (1.0,)
    gloss.inputs["Roughness"].default_value = EVIL_GLOSS[1]
    wet = _new(nt, "ShaderNodeAddShader", EVIL + " Wet", x - 100, y - 1600)
    nt.links.new(emission.outputs[0], wet.inputs[0])
    nt.links.new(gloss.outputs[0], wet.inputs[1])
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (EVIL, i), out.location.x - 180, out.location.y + 520)
        nt.links.new(amount, mix.inputs[0])
        nt.links.new(wet.outputs[0], mix.inputs[2])
        _splice(nt, out, mix)
    mat[P_EVIL] = EVIL_REVISION


def update_evil_eyes(mat, eyes, light, evil, mask=None):
    """(1.37) Where a creature's own eyes are (`eyes`: [(middle, half extent)], object space: one or two), how bright
    its texture is there at least (`light`, linear) and how they turn (`evil`, evil.look)."""
    nodes = mat.node_tree.nodes if mat.node_tree else {}
    pair = list(eyes[:2]) if len(eyes) >= 2 else list(eyes[:1]) * 2
    for side, (middle, half) in zip((" L", " R"), pair):
        centre, extent = nodes.get(EVIL + " Centre" + side), nodes.get(EVIL + " Half" + side)
        if centre is not None and extent is not None:
            for i in range(3):
                centre.inputs[i].default_value = float(middle[i])
                extent.inputs[i].default_value = max(float(half[i]), 1e-4)
    if nodes.get(EVIL + " Light") is not None:
        nodes[EVIL + " Light"].outputs[0].default_value = float(light)
    _evil_clock(nodes, EVIL, evil, mask)


def remove_evil_eyes(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_EVIL):
        return
    _unsplice(nt, EVIL + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(EVIL)]:
        if node.bl_idname == "ShaderNodeValue":
            node.outputs[0].driver_remove("default_value")
        nt.nodes.remove(node)
    del mat[P_EVIL]


def remove_layer(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_LAYER):
        return
    _unsplice(nt, LAYER + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(LAYER)]:
        if node.bl_idname == "ShaderNodeValue":
            node.outputs[0].driver_remove("default_value")
        nt.nodes.remove(node)
    del mat[P_LAYER]


def _base_color(nt):
    """The material's own base colour (its texture), for drawings of it: the mmd_tools base texture, else whatever
    feeds a Principled BSDF's Base Color, else that colour itself."""
    tex = nt.nodes.get("mmd_base_tex")
    if tex is not None and tex.bl_idname == "ShaderNodeTexImage" and tex.image is not None:
        return tex.outputs["Color"]
    for node in nt.nodes:
        if node.bl_idname == "ShaderNodeBsdfPrincipled" and not node.name.startswith("MMDD"):
            sock = node.inputs["Base Color"]
            if sock.links:
                return sock.links[0].from_socket
            return tuple(sock.default_value)
    return (0.8, 0.8, 0.8, 1.0)


def _feed(nt, socket, value):
    if isinstance(value, bpy.types.NodeSocket):
        nt.links.new(value, socket)
    else:
        socket.default_value = value


def _math(nt, prefix, op, a, b=None, c=None, x=0, y=0, clamp=False):
    n = _new(nt, "ShaderNodeMath", "%s %s %d %d" % (prefix, op, x, y), x, y, operation=op, use_clamp=clamp)
    for sock, value in ((n.inputs[0], a), (n.inputs[1], b), (n.inputs[2], c)):
        if value is not None:
            _feed(nt, sock, value)
    return n.outputs[0]


def _drawing(nt, prefix, color, rest, x, y):
    """A drawing of the surface in `color` (its texture), unlit: (line art colour, ink wash colour). Line art: paper
    with ink lines along the silhouette and screentone dots where the colour is dark. Ink wash: the colour's darkness
    as shades of ink on paper, the forms modelled by the facing, in uneven blotches, the silhouette stroked. Paper and
    ink colours are the values `prefix` + " Paper" / " Ink"."""
    gray = _new(nt, "ShaderNodeRGBToBW", prefix + " Gray", x, y)
    _feed(nt, gray.inputs[0], color)
    lum = gray.outputs[0]
    paper = _new(nt, "ShaderNodeRGB", prefix + " Paper", x, y - 800).outputs[0]
    ink = _new(nt, "ShaderNodeRGB", prefix + " Ink", x, y - 1000).outputs[0]
    facing = _new(nt, "ShaderNodeLayerWeight", prefix + " Facing", x, y - 300)
    facing.inputs["Blend"].default_value = 0.45
    rim = _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "SUBTRACT", facing.outputs["Facing"], 0.5, x=x + 200,
                                               y=y - 300), 4.0, x=x + 400, y=y - 300, clamp=True)
    # screentone: dots on the body (cells of the rest position), bigger where the colour is darker
    dots = _new(nt, "ShaderNodeTexVoronoi", prefix + " Hatch", x, y - 500, voronoi_dimensions="3D", feature="F1")
    nt.links.new(rest, dots.inputs["Vector"])
    dots.inputs["Randomness"].default_value = 0.35
    dark = _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "SUBTRACT", 0.65, lum, x=x + 200, y=y - 650), 1.8,
                 x=x + 400, y=y - 650, clamp=True)
    size = _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "SQRT", dark, x=x + 600, y=y - 650), 0.42, x=x + 800,
                 y=y - 650)
    dot = _math(nt, prefix, "LESS_THAN", dots.outputs["Distance"], size, x=x + 600, y=y - 500)
    lines = _math(nt, prefix, "MAXIMUM", rim, dot, x=x + 800, y=y - 400)
    line_art = _lerp(nt, paper, ink, lines, prefix + " Line Art", x + 1000, y - 600)
    # ink wash: dark colour -> dense ink, the forms modelled by the facing (diluted where the surface faces the eye,
    # denser towards the silhouette, so dark clothes show washes too), in uneven blotches, the silhouette stroked
    wash = _new(nt, "ShaderNodeTexNoise", prefix + " Wash", x, y - 1200, noise_dimensions="3D")
    nt.links.new(rest, wash.inputs["Vector"])
    wash.inputs["Detail"].default_value = 3.0
    tone = _math(nt, prefix, "SUBTRACT", 1.0, lum, x=x + 200, y=y - 1100)
    soft = _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "SUBTRACT", facing.outputs["Facing"], 0.15, x=x + 200,
                                                y=y - 1400), 1.6, x=x + 400, y=y - 1400, clamp=True)
    uneven = _math(nt, prefix, "MULTIPLY_ADD", wash.outputs[0], 0.6, -0.3, x=x + 200, y=y - 1250)
    body = _math(nt, prefix, "MULTIPLY_ADD", tone, 0.7, _math(nt, prefix, "MULTIPLY_ADD", soft, 0.35, uneven,
                                                               x=x + 400, y=y - 1300), x=x + 600, y=y - 1150)
    density = _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "SUBTRACT", body, 0.05, x=x + 800, y=y - 1150), 1.25,
                    x=x + 1000, y=y - 1150, clamp=True)
    density = _math(nt, prefix, "MAXIMUM", _math(nt, prefix, "POWER", density, 0.9, x=x + 1200, y=y - 1150), rim,
                    x=x + 1400, y=y - 1150)
    ink_wash = _lerp(nt, paper, ink, _math(nt, prefix, "MULTIPLY", density, 0.94, x=x + 1600, y=y - 1150),
                     prefix + " Ink Wash", x + 1800, y - 1150)
    return line_art, ink_wash


def _code(nt, prefix, rest, frame, x, y):
    """The digital rain (The Matrix) on the body, as a colour: columns of glyphs on the rest position, a column a cell
    across and a glyph CODE_ROW cells tall (across a column runs x on faces looking to the front or the back, y on the
    sides). A bright head rains down each column at its own speed with a fading trail behind it, and every glyph is a
    random 5 x 7 dot pattern that changes now and then. The trail is in the value prefix + " Code Color", the heads
    white, bright enough to glow; a cell is 1 / prefix + " Code Scale" across. `frame` scrolls it."""
    scale = _new(nt, "ShaderNodeValue", prefix + " Code Scale", x, y + 200).outputs[0]
    cells = _new(nt, "ShaderNodeVectorMath", prefix + " Code Cells", x + 200, y, operation="SCALE")
    _feed(nt, cells.inputs[0], rest)
    nt.links.new(scale, cells.inputs[3])
    xyz = _new(nt, "ShaderNodeSeparateXYZ", prefix + " Code XYZ", x + 400, y)
    nt.links.new(cells.outputs[0], xyz.inputs[0])
    qx, qy, qz = xyz.outputs[0], xyz.outputs[1], xyz.outputs[2]
    looks = _new(nt, "ShaderNodeSeparateXYZ", prefix + " Code Normal", x + 400, y - 300)
    nt.links.new(_new(nt, "ShaderNodeTexCoord", prefix + " Code Coords", x + 200, y - 300).outputs["Normal"],
                 looks.inputs[0])
    side = _math(nt, prefix, "GREATER_THAN", _math(nt, prefix, "ABSOLUTE", looks.outputs[0], x=x + 600, y=y - 300),
                 _math(nt, prefix, "ABSOLUTE", looks.outputs[1], x=x + 600, y=y - 450), x=x + 800, y=y - 350)
    u = _math(nt, prefix, "MULTIPLY_ADD", _math(nt, prefix, "SUBTRACT", qy, qx, x=x + 800, y=y - 150), side, qx,
              x=x + 1000, y=y - 200)
    rows = _math(nt, prefix, "DIVIDE", qz, CODE_ROW, x=x + 600, y=y + 100)
    col_x = _math(nt, prefix, "FLOOR", qx, x=x + 600, y=y + 300)
    col_y = _math(nt, prefix, "FLOOR", qy, x=x + 600, y=y + 450)
    k = _math(nt, prefix, "FLOOR", rows, x=x + 800, y=y + 100)

    def noise(a, b_, c, name, xx, yy):
        combined = _new(nt, "ShaderNodeCombineXYZ", prefix + " Code " + name + " At", xx, yy)
        for sock, value in zip(combined.inputs, (a, b_, c)):
            _feed(nt, sock, value)
        n = _new(nt, "ShaderNodeTexWhiteNoise", prefix + " Code " + name, xx + 200, yy, noise_dimensions="3D")
        nt.links.new(combined.outputs[0], n.inputs["Vector"])
        return n

    column = noise(col_x, col_y, 0.5, "Column", x + 1000, y + 400)
    speeds = _new(nt, "ShaderNodeSeparateXYZ", prefix + " Code Speeds", x + 1400, y + 400)
    nt.links.new(column.outputs["Color"], speeds.inputs[0])
    r1, r2, r3 = speeds.outputs[0], speeds.outputs[1], speeds.outputs[2]
    speed = _math(nt, prefix, "MULTIPLY_ADD", r1, 0.5, 0.25, x=x + 1600, y=y + 500)
    head = _math(nt, prefix, "MULTIPLY_ADD", _math(nt, prefix, "MULTIPLY", frame, speed, x=x + 1800, y=y + 500), -1.0,
                 _math(nt, prefix, "MULTIPLY", r2, 97.0, x=x + 1800, y=y + 350), x=x + 2000, y=y + 450)
    period = _math(nt, prefix, "MULTIPLY_ADD", r3, 18.0, 18.0, x=x + 1600, y=y + 250)
    # rows above the head (0 at the head), the trail fading over 60% of the column's period
    behind = _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "FRACT", _math(
        nt, prefix, "DIVIDE", _math(nt, prefix, "SUBTRACT", k, head, x=x + 2200, y=y + 300), period, x=x + 2400,
        y=y + 300), x=x + 2600, y=y + 300), period, x=x + 2800, y=y + 300)
    trail = _math(nt, prefix, "SUBTRACT", 1.0, _math(nt, prefix, "DIVIDE", behind, _math(
        nt, prefix, "MULTIPLY", period, 0.6, x=x + 2800, y=y + 150), x=x + 3000, y=y + 200), x=x + 3200, y=y + 200,
        clamp=True)
    trail = _math(nt, prefix, "MULTIPLY", trail, trail, x=x + 3400, y=y + 200)
    at_head = _math(nt, prefix, "LESS_THAN", behind, 1.0, x=x + 3000, y=y + 400)
    # the glyph: a 5 x 7 dot pattern picked by the cell and changing every few frames
    flips = _math(nt, prefix, "FLOOR", _math(nt, prefix, "MULTIPLY", frame, _math(
        nt, prefix, "MULTIPLY_ADD", r1, 0.1, 0.06, x=x + 1600, y=y - 600), x=x + 1800, y=y - 600), x=x + 2000,
        y=y - 600)
    which = _math(nt, prefix, "ADD", _math(nt, prefix, "FLOOR", _math(nt, prefix, "MULTIPLY", noise(
        col_x, col_y, k, "Glyph", x + 1000, y - 800).outputs[0], 50.0, x=x + 1400, y=y - 800), x=x + 1600, y=y - 800),
        flips, x=x + 2200, y=y - 700)
    fu = _math(nt, prefix, "FRACT", u, x=x + 1200, y=y - 200)
    fv = _math(nt, prefix, "FRACT", rows, x=x + 1000, y=y + 100)
    ix = _math(nt, prefix, "FLOOR", _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "SUBTRACT", fu, 0.12, x=x + 1400,
                                                                          y=y - 1000), 6.25, x=x + 1600, y=y - 1000),
               x=x + 1800, y=y - 1000)
    iy = _math(nt, prefix, "FLOOR", _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "SUBTRACT", fv, 0.08, x=x + 1400,
                                                                          y=y - 1150), 8.33, x=x + 1600, y=y - 1150),
               x=x + 1800, y=y - 1150)
    dot = _math(nt, prefix, "GREATER_THAN", noise(ix, iy, which, "Dots", x + 2200, y - 1000).outputs[0], 0.45,
                x=x + 2600, y=y - 1000)
    # the dots stay off the cell's border, so the glyphs stand apart
    off_u = _math(nt, prefix, "ABSOLUTE", _math(nt, prefix, "SUBTRACT", fu, 0.5, x=x + 1400, y=y - 1300), x=x + 1600,
                  y=y - 1300)
    off_v = _math(nt, prefix, "ABSOLUTE", _math(nt, prefix, "SUBTRACT", fv, 0.5, x=x + 1400, y=y - 1450), x=x + 1600,
                  y=y - 1450)
    inside = _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "LESS_THAN", off_u, 0.38, x=x + 1800, y=y - 1300),
                   _math(nt, prefix, "LESS_THAN", off_v, 0.42, x=x + 1800, y=y - 1450), x=x + 2000, y=y - 1350)
    lit = _math(nt, prefix, "MULTIPLY", dot, inside, x=x + 2800, y=y - 1100)
    tint = _new(nt, "ShaderNodeRGB", prefix + " Code Color", x + 3000, y - 300).outputs[0]
    body = _new(nt, "ShaderNodeVectorMath", prefix + " Code Trail", x + 3600, y - 300, operation="SCALE")
    nt.links.new(tint, body.inputs[0])
    nt.links.new(_math(nt, prefix, "MULTIPLY", _math(nt, prefix, "MULTIPLY", lit, trail, x=x + 3400, y=y - 500), 4.0,
                       x=x + 3600, y=y - 500), body.inputs[3])
    heads = _new(nt, "ShaderNodeVectorMath", prefix + " Code Heads", x + 3800, y - 100, operation="ADD")
    nt.links.new(body.outputs[0], heads.inputs[0])
    white = _math(nt, prefix, "MULTIPLY", _math(nt, prefix, "MULTIPLY", lit, at_head, x=x + 3400, y=y + 100), 6.0,
                  x=x + 3600, y=y + 100)
    nt.links.new(white, heads.inputs[1])  # a value into a vector: white, as bright as the value
    return heads.outputs[0]


def add_paint(mat):
    """New outfit, line art / ink wash / digital rain: where `disperse_paint` is high the surface is a drawing of itself
    (line art, ink wash or the digital rain, by the value MMDD Paint Style: 0, 1, 2); the colour comes in where it
    falls, unevenly like watercolour, with a darker tide line at its edge."""
    nt = mat.node_tree
    if nt is None or mat.get(P_PAINT):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    x = min(n.location.x for n in outputs) - 250
    y = min(n.location.y for n in outputs) - 5000
    attr = _new(nt, "ShaderNodeAttribute", PAINT + " Attribute", x - 2600, y + 400,
                attribute_type="GEOMETRY", attribute_name=ATTR_PAINT)
    rest = _new(nt, "ShaderNodeAttribute", PAINT + " Rest", x - 2600, y - 200,
                attribute_type="GEOMETRY", attribute_name=ATTR_REST).outputs["Vector"]
    line_art, ink_wash = _drawing(nt, PAINT, _base_color(nt), rest, x - 2400, y)
    frame = _new(nt, "ShaderNodeAttribute", PAINT + " Frame", x - 2600, y - 2400, attribute_type="GEOMETRY",
                 attribute_name=ATTR_FRAME).outputs[2]
    code = _code(nt, PAINT, rest, frame, x - 6400, y - 2400)
    style = _new(nt, "ShaderNodeValue", PAINT + " Style", x - 800, y - 1400).outputs[0]
    drawn = _lerp(nt, line_art, ink_wash, _math(nt, PAINT, "MINIMUM", style, 1.0, x=x - 800, y=y - 1550),
                  PAINT + " Drawn", x - 600, y - 900)
    drawn = _lerp(nt, drawn, code, _math(nt, PAINT, "SUBTRACT", style, 1.0, x=x - 800, y=y - 1700, clamp=True),
                  PAINT + " Coded", x - 400, y - 1100)
    # watercolour: the paint value shifted by a noise on the body, a darker line where the colour stops
    bleed = _new(nt, "ShaderNodeTexNoise", PAINT + " Bleed", x - 1400, y + 200, noise_dimensions="3D")
    nt.links.new(rest, bleed.inputs["Vector"])
    bleed.inputs["Detail"].default_value = 4.0
    shifted = _math(nt, PAINT, "ADD", attr.outputs[2], _math(nt, PAINT, "MULTIPLY_ADD", bleed.outputs[0], 0.6, -0.3,
                                                             x=x - 1200, y=y + 200), x=x - 1000, y=y + 300)
    fac = _new(nt, "ShaderNodeMapRange", PAINT + " Fac", x - 800, y + 300, interpolation_type="SMOOTHSTEP")
    nt.links.new(shifted, fac.inputs[0])
    fac.inputs[1].default_value = 0.3
    fac.inputs[2].default_value = 0.7
    tide = _math(nt, PAINT, "SUBTRACT", 1.0, _math(nt, PAINT, "ABSOLUTE", _math(nt, PAINT, "MULTIPLY_ADD",
                                                                                fac.outputs[0], 2.0, -1.0, x=x - 600,
                                                                                y=y + 100), x=x - 400, y=y + 100),
                 x=x - 200, y=y + 100)
    edged = _new(nt, "ShaderNodeVectorMath", PAINT + " Tide", x - 300, y - 700, operation="SCALE")
    nt.links.new(drawn, edged.inputs[0])
    nt.links.new(_math(nt, PAINT, "MULTIPLY_ADD", tide, -0.45, 1.0, x=x - 300, y=y - 900), edged.inputs[3])
    emission = _new(nt, "ShaderNodeEmission", PAINT + " Emission", x - 100, y - 700)
    nt.links.new(edged.outputs[0], emission.inputs["Color"])
    shader = emission
    alpha = _alpha_source(nt)
    if alpha is not None:  # cut-outs stay see-through
        clear = _new(nt, "ShaderNodeBsdfTransparent", PAINT + " Clear", x - 100, y - 900)
        cover = _new(nt, "ShaderNodeMixShader", PAINT + " Cover", x + 50, y - 800)
        nt.links.new(alpha, cover.inputs[0])
        nt.links.new(clear.outputs[0], cover.inputs[1])
        nt.links.new(emission.outputs[0], cover.inputs[2])
        shader = cover
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (PAINT, i), out.location.x - 180, out.location.y + 900)
        nt.links.new(fac.outputs[0], mix.inputs[0])
        nt.links.new(shader.outputs[0], mix.inputs[2])
        _splice(nt, out, mix)
    mat[P_PAINT] = 1


def update_paint(mat, style, paper, ink, cell, glow=(0.2, 1.0, 0.4), code_cell=1.0):
    """Line art (0), ink wash (1) or the digital rain (2), paper and ink colours, the size of the washes / hatching in
    object units, the digital rain's colour and cell size (object units)."""
    nodes = mat.node_tree.nodes if mat.node_tree else {}
    for prefix in (PAINT, SURFACE):
        node = nodes.get(prefix + " Style")
        if node is not None:
            node.outputs[0].default_value = style
        for name, color in ((" Paper", paper), (" Ink", ink)):
            node = nodes.get(prefix + name)
            if node is not None:
                node.outputs[0].default_value = tuple(color) + (1.0,)
        for name, scale in ((" Hatch", 1.0), (" Wash", 0.25), (" Bleed", 0.2)):
            node = nodes.get(prefix + name)
            if node is not None:
                node.inputs["Scale"].default_value = scale / max(cell, 1e-6)
    _set_code(nodes, PAINT, glow, code_cell)


def _set_code(nodes, prefix, glow, cell):
    """Colour and cell size (object units) of the digital rain drawn with `prefix`."""
    tint = nodes.get(prefix + " Code Color")
    if tint is not None:
        tint.outputs[0].default_value = tuple(glow) + (1.0,)
    scale = nodes.get(prefix + " Code Scale")
    if scale is not None:
        scale.outputs[0].default_value = 1.0 / max(cell, 1e-6)


def remove_paint(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_PAINT):
        return
    _unsplice(nt, PAINT + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(PAINT)]:
        nt.nodes.remove(node)
    del mat[P_PAINT]


def ensure_outline_material():
    """The inverted hull of line art / ink wash: flat ink, only its back faces drawn (backface culling), so it shows as
    a line around the outfit; no shadow."""
    mat = bpy.data.materials.get(OUTLINE_MATERIAL)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(OUTLINE_MATERIAL)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 600, 0)
    emission = _new(nt, "ShaderNodeEmission", "MMDD_Emission", 100, 0)
    emission.inputs["Strength"].default_value = 1.0
    light_path = _new(nt, "ShaderNodeLightPath", "Light Path", 100, 300)
    clear = _new(nt, "ShaderNodeBsdfTransparent", "Shadow Clear", 100, 150)
    mix = _new(nt, "ShaderNodeMixShader", "No Shadow", 350, 0)
    nt.links.new(light_path.outputs["Is Shadow Ray"], mix.inputs[0])
    nt.links.new(emission.outputs[0], mix.inputs[1])
    nt.links.new(clear.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    mat.use_backface_culling = True
    _no_shadow(mat)
    return mat


def update_outline_material(color):
    mat = bpy.data.materials.get(OUTLINE_MATERIAL)
    emission = mat.node_tree.nodes.get("MMDD_Emission") if mat is not None and mat.node_tree else None
    if emission is not None:
        emission.inputs["Color"].default_value = tuple(color) + (1.0,)
        mat.diffuse_color = tuple(color) + (1.0,)


def _ink(nt, near, rest, x, y):
    """Ink wash creeps over the surface in patches (a drawing of the texture in shades of ink on paper); right at the
    edge the ink soaks it dark. Returns (factor, shader)."""
    fac = _creeping(nt, near, rest, 0.25, 0.7, x, y + 400)
    _line_art, wash = _drawing(nt, SURFACE, _base_color(nt), rest, x - 2200, y - 200)
    soak = _new(nt, "ShaderNodeMapRange", SURFACE + " Soak", x - 500, y - 600, interpolation_type="SMOOTHSTEP")
    nt.links.new(near, soak.inputs[0])
    soak.inputs[1].default_value = 0.82
    soak.inputs[4].default_value = 0.75
    ink = nt.nodes.get(SURFACE + " Ink").outputs[0]
    soaked = _lerp(nt, wash, ink, soak.outputs[0], SURFACE + " Soaked", x - 300, y - 500)
    emission = _new(nt, "ShaderNodeEmission", SURFACE + " Ink Emission", x - 100, y - 200)
    nt.links.new(soaked, emission.inputs["Color"])
    # (an Emission has no Alpha input: wrap it so the cut-outs can be kept)
    shader = _new(nt, "ShaderNodeMixShader", SURFACE + " Ink Shader", x + 100, y - 200)
    clear = _new(nt, "ShaderNodeBsdfTransparent", SURFACE + " Ink Clear", x - 100, y - 400)
    shader.inputs[0].default_value = 1.0
    nt.links.new(clear.outputs[0], shader.inputs[1])
    nt.links.new(emission.outputs[0], shader.inputs[2])
    return fac, shader


def add_shadow(mat):
    """Where `disperse_shadow` > 0 the surface turns into a flat black shadow (rising from the shadow)."""
    nt = mat.node_tree
    if nt is None or mat.get(P_SHADOW):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    x = min(n.location.x for n in outputs) - 250
    y = min(n.location.y for n in outputs) - 4300
    attr = _new(nt, "ShaderNodeAttribute", SHADOW + " Attribute", x - 500, y + 200,
                attribute_type="GEOMETRY", attribute_name=ATTR_SHADOW)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", SHADOW + " BSDF", x - 300, y - 100)
    _set_input(bsdf, ("Base Color",), (0.002, 0.002, 0.003, 1.0))
    _set_input(bsdf, ("Roughness",), 1.0)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.0)
    alpha = _alpha_source(nt)
    if alpha is not None:  # lace and other cut-outs keep their holes
        nt.links.new(alpha, bsdf.inputs["Alpha"])
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (SHADOW, i), out.location.x - 180, out.location.y + 750)
        nt.links.new(attr.outputs[2], mix.inputs[0])  # "Fac" / "Factor"
        nt.links.new(bsdf.outputs[0], mix.inputs[2])
        _splice(nt, out, mix)
    mat[P_SHADOW] = 1


def remove_shadow(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_SHADOW):
        return
    _unsplice(nt, SHADOW + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(SHADOW)]:
        nt.nodes.remove(node)
    del mat[P_SHADOW]


def add_swallow(mat):
    """(1.34) Where node_groups.ATTR_SWALLOW > 0 (the goo running up her hair as the symbiote swallows it) the surface
    turns into wet goo: the symbiote's colour, glossy under a clear coat; cut-outs (hair cards) keep their holes."""
    from .node_groups import ATTR_SWALLOW

    nt = mat.node_tree
    if nt is None or mat.get(P_SWALLOW):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    x = min(n.location.x for n in outputs) - 250
    y = min(n.location.y for n in outputs) - 4800
    attr = _new(nt, "ShaderNodeAttribute", SWALLOW + " Attribute", x - 500, y + 200, attribute_type="GEOMETRY",
                attribute_name=ATTR_SWALLOW)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", SWALLOW + " BSDF", x - 300, y - 100)
    _set_input(bsdf, ("Roughness",), SWALLOW_GLOSS[0])
    _set_input(bsdf, ("Specular IOR Level", "Specular"), SWALLOW_GLOSS[1])
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), 1.0)
    _set_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.03)
    alpha = _alpha_source(nt)
    if alpha is not None:  # (hair cards keep their holes)
        nt.links.new(alpha, bsdf.inputs["Alpha"])
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (SWALLOW, i), out.location.x - 180, out.location.y + 900)
        nt.links.new(attr.outputs[2], mix.inputs[0])  # "Fac" / "Factor"
        nt.links.new(bsdf.outputs[0], mix.inputs[2])
        _splice(nt, out, mix)
    mat[P_SWALLOW] = 1


def update_swallow(mat, color, metallic=0.0):
    """(1.34) The goo on her hair the symbiote's colour (and as metallic as its goo)."""
    bsdf = mat.node_tree.nodes.get(SWALLOW + " BSDF") if mat.node_tree is not None else None
    if bsdf is not None:
        _set_input(bsdf, ("Base Color",), tuple(color)[:3] + (1.0,))
        _set_input(bsdf, ("Metallic",), float(metallic))


def remove_swallow(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_SWALLOW):
        return
    _unsplice(nt, SWALLOW + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(SWALLOW)]:
        nt.nodes.remove(node)
    del mat[P_SWALLOW]


def ensure_smoke_material():
    """Smoke puff: soft, bright white cotton balls that fade as the smoke clears (ATTR_SMOKE on the instances, or on
    the mesh if they were realized)."""
    return _puffs(SMOKE_MATERIAL, (0.8, 0.81, 0.84, 1.0), (1.0, 1.0, 1.0, 1.0), 0.12)


STEAM_MATERIAL = "MMD Disperse Steam"  # 1.43: steam off the new model


def ensure_steam_material():
    """(1.43) Steam off the new model: the puff's soft cloudy white, a little grey, faintly lit, clearing as ATTR_SMOKE
    says."""
    return _puffs(STEAM_MATERIAL, (0.84, 0.85, 0.87, 1.0), (1.0, 0.97, 0.92, 1.0), 0.06, soft=True)


def ensure_puff_material():
    """The fumble's puff (fumble.py): the smoke's white, soft and cloudy like the dust (thinning out towards its
    outline and in patches), clearing as ATTR_SMOKE says."""
    return _puffs(PUFF_MATERIAL, (0.86, 0.87, 0.9, 1.0), (1.0, 1.0, 1.0, 1.0), 0.1, soft=True)


def ensure_dust_material():
    """The shockwave's dust: the smoke's puffs, dusty grey-brown, hardly glowing, soft and cloudy (thinning out towards
    their outline and in patches, or they look like pebbles)."""
    return _puffs(DUST_MATERIAL, (0.36, 0.33, 0.3, 1.0), (0.5, 0.45, 0.4, 1.0), 0.03, soft=True)


def _puffs(name, color, glow, strength, soft=False):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = _new(nt, "ShaderNodeOutputMaterial", "Output", 400, 0)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "MMDD_BSDF", 100, 0)
    _set_input(bsdf, ("Base Color",), color)
    _set_input(bsdf, ("Roughness",), 1.0)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.05)
    _set_input(bsdf, ("Emission Color", "Emission"), glow)
    _set_input(bsdf, ("Emission Strength",), strength)
    cleared = []
    for i, kind in enumerate(("GEOMETRY", "INSTANCER")):
        attr = _new(nt, "ShaderNodeAttribute", "Cleared " + kind.title(), -500, -300 - 200 * i, attribute_type=kind,
                    attribute_name=ATTR_SMOKE)
        cleared.append(attr.outputs["Fac"])
    clear = _new(nt, "ShaderNodeBsdfTransparent", "Clear", 100, -300)
    mix = _new(nt, "ShaderNodeMixShader", "Fade", 300, -100)
    gone = _new(nt, "ShaderNodeMath", "Gone", -300, -350, operation="MAXIMUM")
    nt.links.new(cleared[0], gone.inputs[0])
    nt.links.new(cleared[1], gone.inputs[1])
    if soft:  # see-through = 1 - (1 - gone) * (1 - facing)^2 * patches
        facing = _new(nt, "ShaderNodeLayerWeight", "Outline", -900, -700)
        facing.inputs["Blend"].default_value = 0.5
        dense = _new(nt, "ShaderNodeMath", "Dense", -700, -700, operation="POWER")
        inner = _new(nt, "ShaderNodeMath", "Inner", -800, -850, operation="SUBTRACT")
        inner.inputs[0].default_value = 1.0
        nt.links.new(facing.outputs["Facing"], inner.inputs[1])
        nt.links.new(inner.outputs[0], dense.inputs[0])
        dense.inputs[1].default_value = 2.0
        coords = _new(nt, "ShaderNodeTexCoord", "Coords", -1300, -1000)
        noise = _new(nt, "ShaderNodeTexNoise", "Patches", -1100, -1000, noise_dimensions="3D")
        noise.inputs["Scale"].default_value = 2.5
        nt.links.new(coords.outputs["Generated"], noise.inputs["Vector"])
        patches = _new(nt, "ShaderNodeMapRange", "Patchy", -900, -1000)
        nt.links.new(noise.outputs["Fac"], patches.inputs[0])
        patches.inputs[1].default_value = 0.35
        patches.inputs[2].default_value = 0.65
        patches.inputs[3].default_value = 0.15
        there = _new(nt, "ShaderNodeMath", "There", -500, -800, operation="MULTIPLY")
        nt.links.new(dense.outputs[0], there.inputs[0])
        nt.links.new(patches.outputs[0], there.inputs[1])
        kept = _new(nt, "ShaderNodeMath", "Kept", -500, -500, operation="SUBTRACT")
        kept.inputs[0].default_value = 1.0
        nt.links.new(gone.outputs[0], kept.inputs[1])
        opacity = _new(nt, "ShaderNodeMath", "Opacity", -300, -600, operation="MULTIPLY")
        nt.links.new(kept.outputs[0], opacity.inputs[0])
        nt.links.new(there.outputs[0], opacity.inputs[1])
        clear_by = _new(nt, "ShaderNodeMath", "See Through", -100, -500, operation="SUBTRACT")
        clear_by.inputs[0].default_value = 1.0
        nt.links.new(opacity.outputs[0], clear_by.inputs[1])
        nt.links.new(clear_by.outputs[0], mix.inputs[0])
    else:
        nt.links.new(gone.outputs[0], mix.inputs[0])
    nt.links.new(bsdf.outputs[0], mix.inputs[1])
    nt.links.new(clear.outputs[0], mix.inputs[2])
    out.location.x = 550
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    if bpy.app.version < (4, 2, 0):  # legacy EEVEE ignores transparency otherwise
        mat.blend_method = "HASHED"
        mat.shadow_method = "HASHED"
    mat.diffuse_color = color
    return mat


def _veins(nt, near, rest, x, y):
    """Black veins: two webs of warped cells on the rest position (so they stick to the body) that spread and thicken
    as the edge comes, until right at the edge all of it has turned to goo. Returns (factor, shader)."""
    warp = _new(nt, "ShaderNodeTexNoise", SURFACE + " Warp", x - 1700, y - 300, noise_dimensions="3D")
    nt.links.new(rest, warp.inputs["Vector"])
    centered = _new(nt, "ShaderNodeVectorMath", SURFACE + " Center", x - 1500, y - 300, operation="SUBTRACT")
    centered.inputs[1].default_value = (0.5, 0.5, 0.5)
    nt.links.new(warp.outputs["Color"], centered.inputs[0])
    amount = _new(nt, "ShaderNodeVectorMath", SURFACE + " Amount", x - 1300, y - 300, operation="SCALE")
    nt.links.new(centered.outputs[0], amount.inputs[0])
    coord = _new(nt, "ShaderNodeVectorMath", SURFACE + " Coord", x - 1100, y - 150, operation="ADD")
    nt.links.new(rest, coord.inputs[0])
    nt.links.new(amount.outputs[0], coord.inputs[1])

    # (1.27) the veins throb: their width pulses, a beat running towards the edge
    vtime = _camo_time(nt, SURFACE + " Veins Time", x - 1700, y - 900)
    throb = _math(nt, SURFACE, "MULTIPLY_ADD", _math(nt, SURFACE, "SINE", _math(
        nt, SURFACE, "MULTIPLY_ADD", vtime, 0.3, _math(nt, SURFACE, "MULTIPLY", near, -6.0, x=x - 1500, y=y - 1000),
        x=x - 1300, y=y - 1000), x=x - 1100, y=y - 1000), 0.25, 1.0, x=x - 900, y=y - 1000)

    def web(name, width, top, yy):
        cells = _new(nt, "ShaderNodeTexVoronoi", SURFACE + " " + name, x - 900, yy, voronoi_dimensions="3D",
                     feature="DISTANCE_TO_EDGE")
        nt.links.new(coord.outputs[0], cells.inputs["Vector"])
        wide = _new(nt, "ShaderNodeMath", SURFACE + " " + name + " Width", x - 900, yy - 250, operation="MULTIPLY")
        nt.links.new(near, wide.inputs[0])
        wide.inputs[1].default_value = width  # in cells, right at the edge
        throbbing = _new(nt, "ShaderNodeMath", SURFACE + " " + name + " Throb", x - 800, yy - 250,
                         operation="MULTIPLY")
        nt.links.new(wide.outputs[0], throbbing.inputs[0])
        nt.links.new(throb, throbbing.inputs[1])
        line = _new(nt, "ShaderNodeMapRange", SURFACE + " " + name + " Line", x - 700, yy)
        nt.links.new(cells.outputs["Distance"], line.inputs[0])
        nt.links.new(throbbing.outputs[0], line.inputs[2])
        line.inputs[3].default_value = top
        line.inputs[4].default_value = 0.0
        return line

    big = web("Cells", 0.14, 1.0, y)
    fine = web("Fine", 0.08, 0.8, y - 500)
    veins = _new(nt, "ShaderNodeMath", SURFACE + " Veins", x - 500, y - 200, operation="MAXIMUM")
    nt.links.new(big.outputs[0], veins.inputs[0])
    nt.links.new(fine.outputs[0], veins.inputs[1])
    # Only part of the cell walls are veins (a noise picks them), more of them as the edge comes, so they branch
    # and join up instead of drawing closed cells.
    patches = _new(nt, "ShaderNodeTexNoise", SURFACE + " Patches", x - 900, y + 700, noise_dimensions="3D")
    nt.links.new(rest, patches.inputs["Vector"])
    patches.inputs["Detail"].default_value = 2.0
    level = _new(nt, "ShaderNodeMapRange", SURFACE + " Level", x - 900, y + 450)
    nt.links.new(near, level.inputs[0])
    level.inputs[3].default_value = 0.6
    level.inputs[4].default_value = 0.25
    level_top = _new(nt, "ShaderNodeMath", SURFACE + " Level Top", x - 700, y + 450, operation="ADD")
    nt.links.new(level.outputs[0], level_top.inputs[0])
    level_top.inputs[1].default_value = 0.06
    picked = _new(nt, "ShaderNodeMapRange", SURFACE + " Picked", x - 500, y + 600)
    nt.links.new(patches.outputs[0], picked.inputs[0])  # "Fac" / "Factor"
    nt.links.new(level.outputs[0], picked.inputs[1])
    nt.links.new(level_top.outputs[0], picked.inputs[2])
    show = _new(nt, "ShaderNodeMapRange", SURFACE + " Show", x - 700, y + 300)
    nt.links.new(near, show.inputs[0])
    show.inputs[2].default_value = 0.3
    grown = _new(nt, "ShaderNodeMath", SURFACE + " Grown", x - 300, y + 400, operation="MULTIPLY")
    nt.links.new(show.outputs[0], grown.inputs[0])
    nt.links.new(picked.outputs[0], grown.inputs[1])
    shown = _new(nt, "ShaderNodeMath", SURFACE + " Shown", x - 300, y - 100, operation="MULTIPLY")
    nt.links.new(veins.outputs[0], shown.inputs[0])
    nt.links.new(grown.outputs[0], shown.inputs[1])
    # The last stretch before the edge turns black all over.
    dark = _new(nt, "ShaderNodeMath", SURFACE + " Dark", x - 500, y + 300, operation="POWER")
    nt.links.new(near, dark.inputs[0])
    dark.inputs[1].default_value = 6.0
    fac = _new(nt, "ShaderNodeMath", SURFACE + " Fac", x - 100, y + 100, operation="MAXIMUM", use_clamp=True)
    nt.links.new(shown.outputs[0], fac.inputs[0])
    nt.links.new(dark.outputs[0], fac.inputs[1])
    goo = _goo_shader(nt, SURFACE + " Goo", rest, x - 100, y - 900)
    return fac.outputs[0], goo


def _creeping(nt, near, rest, low, high, x, y):
    """A front that creeps in patches: 0 .. 1 as `near` rises from `low` to `high`, shifted by a noise on the rest
    position (the noise is SURFACE + " Noise")."""
    noise = _new(nt, "ShaderNodeTexNoise", SURFACE + " Noise", x - 900, y, noise_dimensions="3D")
    nt.links.new(rest, noise.inputs["Vector"])
    noise.inputs["Detail"].default_value = 4.0
    shifted = _new(nt, "ShaderNodeMath", SURFACE + " Shifted", x - 700, y, operation="MULTIPLY_ADD")
    nt.links.new(noise.outputs[0], shifted.inputs[0])  # "Fac" / "Factor"
    shifted.inputs[1].default_value = 0.6
    shifted.inputs[2].default_value = -0.3
    front = _new(nt, "ShaderNodeMath", SURFACE + " Front", x - 500, y, operation="ADD")
    nt.links.new(near, front.inputs[0])
    nt.links.new(shifted.outputs[0], front.inputs[1])
    fac = _new(nt, "ShaderNodeMapRange", SURFACE + " Fac", x - 300, y, interpolation_type="SMOOTHSTEP")
    nt.links.new(front.outputs[0], fac.inputs[0])
    fac.inputs[1].default_value = low
    fac.inputs[2].default_value = high
    return fac.outputs[0]


def _frost(nt, near, rest, x, y):
    """Frost creeps over the surface in patches and freezes it to ice: clear, glossy, deep-coloured ice with white
    frost grown over it in feathery patches (a fine noise on the rest position), a faint cold glow and a few sparkling
    facets. Between the frost the ice is as clear as SURFACE + " Clarity" says: glass that refracts what is under it.
    Returns (factor, shader)."""
    fac = _creeping(nt, near, rest, 0.35, 0.7, x, y + 400)
    feathers = _new(nt, "ShaderNodeTexNoise", SURFACE + " Feathers", x - 900, y + 100, noise_dimensions="3D")
    nt.links.new(rest, feathers.inputs["Vector"])
    feathers.inputs["Detail"].default_value = 8.0
    feathers.inputs["Roughness"].default_value = 0.65
    white = _new(nt, "ShaderNodeMapRange", SURFACE + " White", x - 700, y + 100, interpolation_type="SMOOTHSTEP")
    nt.links.new(feathers.outputs[0], white.inputs[0])  # "Fac" / "Factor"
    white.inputs[1].default_value = 0.47
    white.inputs[2].default_value = 0.62
    clarity = _new(nt, "ShaderNodeValue", SURFACE + " Clarity", x - 900, y - 650)
    # deep ice is the colour darkened to a quarter, frost the colour itself (the colour goes into Shade's vector); clear
    # ice lets the light through, so it takes the colour itself too
    lighter = _new(nt, "ShaderNodeMath", SURFACE + " Lighter", x - 700, y - 50, operation="MAXIMUM")
    nt.links.new(white.outputs[0], lighter.inputs[0])
    nt.links.new(clarity.outputs[0], lighter.inputs[1])
    tint = _new(nt, "ShaderNodeMath", SURFACE + " Tint", x - 500, y + 100, operation="MULTIPLY_ADD")
    nt.links.new(lighter.outputs[0], tint.inputs[0])
    tint.inputs[1].default_value = 0.75
    tint.inputs[2].default_value = 0.25
    # light goes through the ice between the frost
    open_ice = _new(nt, "ShaderNodeMath", SURFACE + " Open", x - 700, y - 650, operation="SUBTRACT")
    open_ice.inputs[0].default_value = 1.0
    nt.links.new(white.outputs[0], open_ice.inputs[1])
    through = _new(nt, "ShaderNodeMath", SURFACE + " Through", x - 500, y - 650, operation="MULTIPLY")
    nt.links.new(open_ice.outputs[0], through.inputs[0])
    nt.links.new(clarity.outputs[0], through.inputs[1])
    shade = _new(nt, "ShaderNodeVectorMath", SURFACE + " Shade", x - 300, y + 100, operation="SCALE")
    nt.links.new(tint.outputs[0], shade.inputs[3])
    rough = _new(nt, "ShaderNodeMapRange", SURFACE + " Rough", x - 500, y - 100)
    nt.links.new(white.outputs[0], rough.inputs[0])
    rough.inputs[3].default_value = 0.03
    rough.inputs[4].default_value = 0.55
    # one facet in forty sparkles
    facets = _new(nt, "ShaderNodeTexVoronoi", SURFACE + " Facets", x - 900, y - 300, voronoi_dimensions="3D",
                  feature="F1")
    nt.links.new(rest, facets.inputs["Vector"])
    lucky = _new(nt, "ShaderNodeSeparateColor" if bpy.app.version >= (3, 3, 0) else "ShaderNodeSeparateRGB",
                 SURFACE + " Lucky", x - 700, y - 450)
    nt.links.new(facets.outputs["Color"], lucky.inputs[0])
    sparkle = _new(nt, "ShaderNodeMath", SURFACE + " Sparkle", x - 500, y - 450, operation="GREATER_THAN")
    nt.links.new(lucky.outputs[0], sparkle.inputs[0])
    sparkle.inputs[1].default_value = 0.975
    glow = _new(nt, "ShaderNodeMath", SURFACE + " Glow", x - 300, y - 450, operation="MULTIPLY_ADD")
    nt.links.new(sparkle.outputs[0], glow.inputs[0])
    glow.inputs[1].default_value = 6.0
    glow.inputs[2].default_value = 0.06
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", SURFACE + " Ice BSDF", x - 100, y - 200)
    _set_input(bsdf, ("Metallic",), 0.0)
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), 1.0)
    _set_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.02)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.9)
    _set_input(bsdf, ("IOR",), ICE_IOR)
    nt.links.new(shade.outputs[0], bsdf.inputs["Base Color"])
    nt.links.new(rough.outputs[0], bsdf.inputs["Roughness"])
    nt.links.new(glow.outputs[0], bsdf.inputs["Emission Strength"])
    transmission = bsdf.inputs.get("Transmission Weight") or bsdf.inputs.get("Transmission")
    nt.links.new(through.outputs[0], transmission)
    return fac, bsdf


def _char(nt, near, rest, x, y):
    """The surface chars in patches (dark, dull) and right before the edge smoulders: glowing cracks (cell walls on the
    rest position) in the glow colour, then all of it glows. Returns (factor, shader)."""
    fac = _creeping(nt, near, rest, 0.2, 0.55, x, y + 400)
    cracks = _new(nt, "ShaderNodeTexVoronoi", SURFACE + " Cracks", x - 900, y - 200, voronoi_dimensions="3D",
                  feature="DISTANCE_TO_EDGE")
    nt.links.new(rest, cracks.inputs["Vector"])
    line = _new(nt, "ShaderNodeMapRange", SURFACE + " Crack Line", x - 700, y - 200)
    nt.links.new(cracks.outputs["Distance"], line.inputs[0])
    line.inputs[2].default_value = 0.07
    line.inputs[3].default_value = 1.0
    line.inputs[4].default_value = 0.0
    hot = _new(nt, "ShaderNodeMapRange", SURFACE + " Hot", x - 700, y - 450, interpolation_type="SMOOTHSTEP")
    nt.links.new(near, hot.inputs[0])
    hot.inputs[1].default_value = 0.7
    embers = _new(nt, "ShaderNodeMath", SURFACE + " Embers", x - 500, y - 300, operation="MULTIPLY")
    nt.links.new(line.outputs[0], embers.inputs[0])
    nt.links.new(hot.outputs[0], embers.inputs[1])
    burning = _new(nt, "ShaderNodeMapRange", SURFACE + " Burning", x - 500, y - 500, interpolation_type="SMOOTHSTEP")
    nt.links.new(near, burning.inputs[0])
    burning.inputs[1].default_value = 0.92
    burning.inputs[4].default_value = 0.4
    heat = _new(nt, "ShaderNodeMath", SURFACE + " Heat", x - 300, y - 400, operation="MAXIMUM")
    nt.links.new(embers.outputs[0], heat.inputs[0])
    nt.links.new(burning.outputs[0], heat.inputs[1])
    glow = _new(nt, "ShaderNodeMath", SURFACE + " Glow", x - 300, y - 600, operation="MULTIPLY")
    nt.links.new(heat.outputs[0], glow.inputs[0])
    glow.inputs[1].default_value = 6.0
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", SURFACE + " Char BSDF", x - 100, y - 200)
    _set_input(bsdf, ("Roughness",), 0.85)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.2)
    nt.links.new(glow.outputs[0], bsdf.inputs["Emission Strength"])
    return fac, bsdf


def _tinted(nt, name, factor, x, y):
    """The colour value `name` (set by update_surface) times `factor`: a vector for a colour input."""
    color = _new(nt, "ShaderNodeRGB", name, x, y).outputs[0]
    shade = _new(nt, "ShaderNodeVectorMath", name + " Shade", x + 200, y, operation="SCALE")
    nt.links.new(color, shade.inputs[0])
    _feed(nt, shade.inputs[3], factor)
    return shade.outputs[0]


def _stone(nt, near, rest, x, y):
    """The surface turns to stone in patches: grey, rough and grainy; as the edge comes cracks open in it (cell walls on
    the rest position), widest right before it. Returns (factor, shader)."""
    fac = _creeping(nt, near, rest, 0.3, 0.7, x, y + 400)
    grain = _new(nt, "ShaderNodeTexNoise", SURFACE + " Grain", x - 900, y - 100, noise_dimensions="3D")
    nt.links.new(rest, grain.inputs["Vector"])
    grain.inputs["Detail"].default_value = 8.0
    cracks = _new(nt, "ShaderNodeTexVoronoi", SURFACE + " Cracks", x - 900, y - 400, voronoi_dimensions="3D",
                  feature="DISTANCE_TO_EDGE")
    nt.links.new(rest, cracks.inputs["Vector"])
    opening = _new(nt, "ShaderNodeMapRange", SURFACE + " Opening", x - 900, y - 700, interpolation_type="SMOOTHSTEP")
    nt.links.new(near, opening.inputs[0])
    opening.inputs[1].default_value = 0.55
    opening.inputs[3].default_value = 0.004
    opening.inputs[4].default_value = 0.07  # crack width, in cells
    line = _new(nt, "ShaderNodeMapRange", SURFACE + " Crack Line", x - 700, y - 400)
    nt.links.new(cracks.outputs["Distance"], line.inputs[0])
    nt.links.new(opening.outputs[0], line.inputs[2])
    line.inputs[3].default_value = 1.0
    line.inputs[4].default_value = 0.0
    tone = _math(nt, SURFACE, "MULTIPLY", _math(nt, SURFACE, "MULTIPLY_ADD", grain.outputs[0], 0.5, 0.62, x=x - 700,
                                                y=y - 100),
                 _math(nt, SURFACE, "MULTIPLY_ADD", line.outputs[0], -0.9, 1.0, x=x - 500, y=y - 400), x=x - 500,
                 y=y - 150)
    bump = _new(nt, "ShaderNodeBump", SURFACE + " Stone Bump", x - 500, y - 650)
    bump.inputs["Strength"].default_value = 0.45
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(grain.outputs[0], bump.inputs["Height"])
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", SURFACE + " Stone BSDF", x - 100, y - 200)
    nt.links.new(_tinted(nt, SURFACE + " Stone Color", tone, x - 500, y + 100), bsdf.inputs["Base Color"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set_input(bsdf, ("Roughness",), 0.9)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.3)
    return fac, bsdf


def _gold(nt, near, rest, x, y):
    """Liquid gold spreads over the surface in patches, a bright molten line where it is spreading, and turns it to
    polished gold, a little hammered (the colour is the value SURFACE + " Gold BSDF"'s). Returns (factor, shader)."""
    fac = _creeping(nt, near, rest, 0.25, 0.6, x, y + 400)
    ripple = _new(nt, "ShaderNodeTexNoise", SURFACE + " Ripple", x - 900, y - 100, noise_dimensions="3D")
    nt.links.new(rest, ripple.inputs["Vector"])
    ripple.inputs["Detail"].default_value = 3.0
    rough = _new(nt, "ShaderNodeMapRange", SURFACE + " Gold Rough", x - 700, y - 100)
    nt.links.new(ripple.outputs[0], rough.inputs[0])
    for i, value in ((1, 0.3), (2, 0.7), (3, 0.12), (4, 0.32)):
        rough.inputs[i].default_value = value
    molten = _math(nt, SURFACE, "MULTIPLY", _math(nt, SURFACE, "MULTIPLY", fac, _math(nt, SURFACE, "SUBTRACT", 1.0, fac,
                                                                                      x=x - 700, y=y - 400),
                                                  x=x - 500, y=y - 400), 10.0, x=x - 300, y=y - 400)
    bump = _new(nt, "ShaderNodeBump", SURFACE + " Gold Bump", x - 500, y - 650)
    bump.inputs["Strength"].default_value = 0.15
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(ripple.outputs[0], bump.inputs["Height"])
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", SURFACE + " Gold BSDF", x - 100, y - 200)
    _set_input(bsdf, ("Metallic",), 1.0)
    nt.links.new(rough.outputs[0], bsdf.inputs["Roughness"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(molten, bsdf.inputs["Emission Strength"])
    return fac, bsdf


def _silk(nt, near, rest, x, y):
    """White silk spreads over the surface in patches: soft and sheeny, fine fibres wound round the body (wavy bands
    up the rest position), glowing faintly. Returns (factor, shader)."""
    fac = _creeping(nt, near, rest, 0.2, 0.6, x, y + 400)
    fibres = _new(nt, "ShaderNodeTexWave", SURFACE + " Fibres", x - 900, y - 100, wave_type="BANDS",
                  bands_direction="Z")
    nt.links.new(rest, fibres.inputs["Vector"])
    fibres.inputs["Distortion"].default_value = 6.0
    fibres.inputs["Detail"].default_value = 3.0
    tone = _math(nt, SURFACE, "MULTIPLY_ADD", fibres.outputs[1], 0.16, 0.84, x=x - 700, y=y - 100)
    color = _tinted(nt, SURFACE + " Silk Color", tone, x - 500, y + 100)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", SURFACE + " Silk BSDF", x - 100, y - 200)
    nt.links.new(color, bsdf.inputs["Base Color"])
    nt.links.new(color, bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission"))
    _set_input(bsdf, ("Roughness",), 0.45)
    _set_input(bsdf, ("Sheen Weight", "Sheen"), 1.0)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.4)
    _set_input(bsdf, ("Emission Strength",), 0.12)
    return fac, bsdf


def _papercut(nt, near, rest, x, y):
    """A paper cut (窗花, a paper window flower) spreads over the surface in patches: matte paper in the surface
    colour with eight-fold cut-outs in square tiles across the body (seen from the front: the rest position's x and
    z), see-through where they are cut: a hole in the middle, eight pointed petals round it, a ring of dots. Returns
    (factor, shader)."""
    fac = _creeping(nt, near, rest, 0.2, 0.6, x, y + 400)
    math = _shader_math(nt, SURFACE)
    split = _new(nt, "ShaderNodeSeparateXYZ", SURFACE + " Paper Rest", x - 1500, y - 100)
    nt.links.new(rest, split.inputs[0])
    rx, rz = split.outputs[0], split.outputs[2]
    flat = _new(nt, "ShaderNodeCombineXYZ", SURFACE + " Paper Flat", x - 1300, y - 100)
    nt.links.new(rx, flat.inputs[0])
    nt.links.new(rz, flat.inputs[1])
    tiles = _new(nt, "ShaderNodeVectorMath", SURFACE + " Paper Tiles", x - 1100, y - 100, operation="SCALE")
    nt.links.new(flat.outputs[0], tiles.inputs[0])
    tile = _new(nt, "ShaderNodeVectorMath", SURFACE + " Paper Tile", x - 900, y - 100, operation="FRACTION")
    nt.links.new(tiles.outputs[0], tile.inputs[0])
    local = _new(nt, "ShaderNodeVectorMath", SURFACE + " Paper Local", x - 700, y - 100, operation="SUBTRACT")
    nt.links.new(tile.outputs[0], local.inputs[0])
    local.inputs[1].default_value = (0.5, 0.5, 0.0)
    length = _new(nt, "ShaderNodeVectorMath", SURFACE + " Paper Radius", x - 500, y - 100, operation="LENGTH")
    nt.links.new(local.outputs[0], length.inputs[0])
    r = length.outputs["Value"]
    axes = _new(nt, "ShaderNodeSeparateXYZ", SURFACE + " Paper Axes", x - 500, y - 300)
    nt.links.new(local.outputs[0], axes.inputs[0])
    lx, ly = axes.outputs[0], axes.outputs[1]
    c8 = math("COSINE", math("MULTIPLY", math("ARCTAN2", ly, lx, x=x - 300, y=y - 300), 8.0, x=x - 100, y=y - 300),
              x=x + 100, y=y - 300)
    middle = math("LESS_THAN", r, 0.06, x=x - 300, y=y - 100)
    # pointed petals: wide halfway out, narrowing to their ends
    petals = math("GREATER_THAN", math("SUBTRACT", c8, math("MULTIPLY_ADD", math("ABSOLUTE", math(
        "SUBTRACT", r, 0.29, x=x - 300, y=y - 500), x=x - 100, y=y - 500), 3.2, 0.3, x=x + 100, y=y - 500), x=x + 300,
        y=y - 400), 0.0, x=x + 500, y=y - 400)
    petals = math("MULTIPLY", petals, math("LESS_THAN", r, 0.42, x=x + 300, y=y - 600), x=x + 700, y=y - 450)
    dots = math("MULTIPLY", math("LESS_THAN", c8, -0.85, x=x + 300, y=y - 700),
                math("LESS_THAN", math("ABSOLUTE", math("SUBTRACT", r, 0.45, x=x + 100, y=y - 800), x=x + 300,
                                       y=y - 800), 0.03, x=x + 500, y=y - 800), x=x + 700, y=y - 750)
    paper = math("SUBTRACT", 1.0, math("MAXIMUM", math("MAXIMUM", middle, petals, x=x + 900, y=y - 300), dots,
                                       x=x + 1100, y=y - 400), x=x + 1300, y=y - 400)
    color = _new(nt, "ShaderNodeRGB", SURFACE + " Paper Color", x - 300, y + 150)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", SURFACE + " Paper BSDF", x + 1500, y - 200)
    nt.links.new(color.outputs[0], bsdf.inputs["Base Color"])
    nt.links.new(color.outputs[0], bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission"))
    _set_input(bsdf, ("Roughness",), 0.9)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.2)
    _set_input(bsdf, ("Emission Strength",), 0.15)  # (paper in the light: it reads on a dark stage)
    nt.links.new(paper, bsdf.inputs["Alpha"])
    return fac, bsdf


def _code_rain(nt, near, rest, x, y):
    """The digital rain spreads over the surface in patches, brighter right at the edge (the frame comes from
    ATTR_FRAME, which the Base group stores). Returns (factor, shader)."""
    fac = _creeping(nt, near, rest, 0.25, 0.6, x, y + 400)
    frame = _new(nt, "ShaderNodeAttribute", SURFACE + " Frame", x - 1100, y - 800, attribute_type="GEOMETRY",
                 attribute_name=ATTR_FRAME).outputs[2]
    color = _code(nt, SURFACE, rest, frame, x - 4900, y - 300)
    boost = _new(nt, "ShaderNodeVectorMath", SURFACE + " Code Boost", x - 300, y - 300, operation="SCALE")
    nt.links.new(color, boost.inputs[0])
    nt.links.new(_math(nt, SURFACE, "MULTIPLY_ADD", near, 0.9, 0.5, x=x - 500, y=y - 450), boost.inputs[3])
    emission = _new(nt, "ShaderNodeEmission", SURFACE + " Code Emission", x - 100, y - 300)
    nt.links.new(boost.outputs[0], emission.inputs["Color"])
    # (an Emission has no Alpha input: wrap it so the cut-outs can be kept)
    shader = _new(nt, "ShaderNodeMixShader", SURFACE + " Code Shader", x + 100, y - 200)
    clear = _new(nt, "ShaderNodeBsdfTransparent", SURFACE + " Code Clear", x - 100, y - 500)
    shader.inputs[0].default_value = 1.0
    nt.links.new(clear.outputs[0], shader.inputs[1])
    nt.links.new(emission.outputs[0], shader.inputs[2])
    return fac, shader


def _tattoo(nt, near, rest, x, y):
    """Glowing tattoo patterns (KPop Demon Hunters' marks spreading over Rumi): swirling lines (a warped wave pattern)
    and the walls of warped cells on the rest position, drawn in light of the surface colour. They spread in patches
    ahead of the edge, thicken and brighten as it comes, brightest right at it. Returns (factor, shader)."""
    warp = _new(nt, "ShaderNodeTexNoise", SURFACE + " Warp", x - 1700, y - 300, noise_dimensions="3D")
    nt.links.new(rest, warp.inputs["Vector"])
    warp.inputs["Detail"].default_value = 2.0
    centered = _new(nt, "ShaderNodeVectorMath", SURFACE + " Center", x - 1500, y - 300, operation="SUBTRACT")
    centered.inputs[1].default_value = (0.5, 0.5, 0.5)
    nt.links.new(warp.outputs["Color"], centered.inputs[0])
    amount = _new(nt, "ShaderNodeVectorMath", SURFACE + " Amount", x - 1300, y - 300, operation="SCALE")
    nt.links.new(centered.outputs[0], amount.inputs[0])
    coord = _new(nt, "ShaderNodeVectorMath", SURFACE + " Coord", x - 1100, y - 150, operation="ADD")
    nt.links.new(rest, coord.inputs[0])
    nt.links.new(amount.outputs[0], coord.inputs[1])
    m = _shader_math(nt, SURFACE + " Tattoo")
    # swirls: thin bands of a distorted ring pattern
    rings = _new(nt, "ShaderNodeTexWave", SURFACE + " Tattoo Swirls", x - 900, y + 200, wave_type="RINGS")
    nt.links.new(coord.outputs[0], rings.inputs["Vector"])
    rings.inputs["Distortion"].default_value = 6.0
    rings.inputs["Detail"].default_value = 1.5
    width = m("MULTIPLY_ADD", near, 0.08, 0.03, x=x - 900, y=y - 100)
    swirl = m("SUBTRACT", 1.0, _smooth_node(nt, SURFACE + " Swirl", m("ABSOLUTE", m("SUBTRACT", rings.outputs[1], 0.5,
                                                                                  x=x - 700, y=y + 200),
                                                                         x=x - 500, y=y + 200), 0.0, width,
                                         x - 300, y + 200), x=x - 100, y=y + 200)
    # and the walls of cells, like a circuit
    cells = _new(nt, "ShaderNodeTexVoronoi", SURFACE + " Tattoo Cells", x - 900, y - 400, voronoi_dimensions="3D",
                 feature="DISTANCE_TO_EDGE")
    nt.links.new(coord.outputs[0], cells.inputs["Vector"])
    walls = m("SUBTRACT", 1.0, _smooth_node(nt, SURFACE + " Walls", cells.outputs["Distance"], 0.0,
                                            m("MULTIPLY", width, 0.8, x=x - 700, y=y - 600), x - 500, y - 400),
              x=x - 300, y=y - 400)
    lines = m("MAXIMUM", swirl, m("MULTIPLY", walls, 0.45, x=x - 100, y=y - 400), x=x + 100, y=y)
    # a soft glow round the swirls
    halo = m("SUBTRACT", 1.0, _smooth_node(nt, SURFACE + " Halo", m("ABSOLUTE", m("SUBTRACT", rings.outputs[1], 0.5,
                                                                                x=x - 700, y=y + 450),
                                                                       x=x - 500, y=y + 450), 0.0,
                                         m("MULTIPLY", width, 3.5, x=x - 500, y=y + 600), x - 300, y + 450),
             x=x - 100, y=y + 450)
    lines = m("MAXIMUM", lines, m("MULTIPLY", halo, 0.15, x=x + 100, y=y + 450), x=x + 200, y=y + 200)
    # they spread in patches as the edge comes
    patches = _new(nt, "ShaderNodeTexNoise", SURFACE + " Patches", x - 900, y + 700, noise_dimensions="3D")
    nt.links.new(rest, patches.inputs["Vector"])
    patches.inputs["Detail"].default_value = 2.0
    grown = _smooth_node(nt, SURFACE + " Grown", m("SUBTRACT", m("MULTIPLY", near, 1.3, x=x - 700, y=y + 700),
                                                   patches.outputs[0], x=x - 500, y=y + 700), -0.05, 0.1,
                         x - 300, y + 700)
    fac = m("MULTIPLY", lines, grown, x=x + 300, y=y + 200, clamp=True)
    tint = _new(nt, "ShaderNodeRGB", SURFACE + " Tattoo Color", x + 100, y - 900)
    glow = _new(nt, "ShaderNodeEmission", SURFACE + " Tattoo Glow", x + 400, y - 700)
    # (the colour squared: deeper, so the view transform does not wash the glow out to white; kept not too bright)
    deep = _new(nt, "ShaderNodeVectorMath", SURFACE + " Tattoo Deep", x + 250, y - 900, operation="MULTIPLY")
    nt.links.new(tint.outputs[0], deep.inputs[0])
    nt.links.new(tint.outputs[0], deep.inputs[1])
    nt.links.new(deep.outputs[0], glow.inputs["Color"])
    nt.links.new(m("MULTIPLY_ADD", m("POWER", near, 2.0, x=x + 100, y=y - 1100), 2.0, 0.8, x=x + 300, y=y - 1100),
                 glow.inputs["Strength"])
    # (an Emission has no Alpha input: wrap it so the cut-outs can be kept, or their alpha would take its colour)
    shader = _new(nt, "ShaderNodeMixShader", SURFACE + " Tattoo Shader", x + 650, y - 600)
    clear = _new(nt, "ShaderNodeBsdfTransparent", SURFACE + " Tattoo Clear", x + 400, y - 500)
    shader.inputs[0].default_value = 1.0
    nt.links.new(clear.outputs[0], shader.inputs[1])
    nt.links.new(glow.outputs[0], shader.inputs[2])
    return fac, shader


def _coral(nt, near, rest, x, y):
    """(1.41) Reaction-diffusion lines (pattern.py: a maze grown by the Gray-Scott model, box-projected on the rest
    position): thin lines come up in patches ahead of the edge, thicken and join into a sheet as it comes (the
    threshold falls as it nears), their rims glowing in the glow colour; the lines in the surface colour. Returns
    (factor, shader)."""
    from . import pattern

    m = _shader_math(nt, SURFACE + " Coral")
    coord = _new(nt, "ShaderNodeVectorMath", SURFACE + " Coral Scale", x - 1500, y, operation="SCALE")
    nt.links.new(rest, coord.inputs[0])
    coord.inputs[3].default_value = 1.0
    tex = _new(nt, "ShaderNodeTexImage", SURFACE + " Coral Pattern", x - 1300, y, projection="BOX",
               interpolation="Linear")
    tex.image = pattern.ensure_image()
    tex.projection_blend = 0.35
    nt.links.new(coord.outputs[0], tex.inputs["Vector"])
    value = m("ADD", tex.outputs["Color"], 0.0, x=x - 1100, y=y)  # (its grey value)
    patches = _new(nt, "ShaderNodeTexNoise", SURFACE + " Patches", x - 1300, y + 400, noise_dimensions="3D")
    nt.links.new(rest, patches.inputs["Vector"])
    patches.inputs["Detail"].default_value = 2.0
    reach = m("SUBTRACT", m("MULTIPLY", near, 1.25, x=x - 1100, y=y + 300),
              m("MULTIPLY", m("SUBTRACT", patches.outputs[0], 0.5, x=x - 1100, y=y + 500), 0.7, x=x - 900, y=y + 500),
              x=x - 700, y=y + 350)
    level = m("SUBTRACT", 1.0, reach, x=x - 500, y=y + 350)
    lines = _smooth_node(nt, SURFACE + " Coral Lines", value, m("SUBTRACT", level, 0.06, x=x - 300, y=y + 450),
                         m("ADD", level, 0.03, x=x - 300, y=y + 300), x - 100, y + 200)
    fac = m("MULTIPLY", lines, m("GREATER_THAN", near, 0.001, x=x - 100, y=y + 500), x=x + 100, y=y + 300,
            clamp=True)
    rim = m("MULTIPLY", m("MULTIPLY", lines, m("SUBTRACT", 1.0, lines, x=x + 100, y=y - 100), x=x + 300, y=y - 100),
            4.0, x=x + 500, y=y - 100)
    color = _new(nt, "ShaderNodeRGB", SURFACE + " Coral Color", x + 300, y - 400)
    glow = _new(nt, "ShaderNodeRGB", SURFACE + " Coral Glow", x + 300, y - 600)
    shader = _new(nt, "ShaderNodeBsdfPrincipled", SURFACE + " Coral BSDF", x + 700, y - 400)
    nt.links.new(color.outputs[0], shader.inputs["Base Color"])
    shader.inputs["Roughness"].default_value = 0.45
    emission = shader.inputs.get("Emission Color") or shader.inputs.get("Emission")
    nt.links.new(glow.outputs[0], emission)
    nt.links.new(m("MULTIPLY", rim, m("MULTIPLY_ADD", near, 3.0, 0.5, x=x + 500, y=y - 800), x=x + 700, y=y - 800),
                 shader.inputs["Emission Strength"])
    return fac, shader


LED_PATTERN_FRAMES = 12  # 1.13, the LED screen: frames each of its pictures shows for


def _flat_grid(nt, prefix, rest, x, y):
    """The rest position seen from the front (x across, z up), in grid units (`prefix` + " Grid": its scale set by
    update_surface): (u, v) sockets."""
    grid = _new(nt, "ShaderNodeVectorMath", prefix + " Grid", x, y, operation="SCALE")
    nt.links.new(rest, grid.inputs[0])
    grid.inputs[3].default_value = 1.0
    sep = _new(nt, "ShaderNodeSeparateXYZ", prefix + " Grid Split", x + 200, y)
    nt.links.new(grid.outputs[0], sep.inputs[0])
    return sep.outputs[0], sep.outputs[2]


def _led(nt, near, rest, x, y):
    """The old outfit turns into an LED screen ahead of the edge (Beyoncé's LED dress by ANREALAGE): round dots in a grid
    seen from the front, each three sub-pixels (red, green, blue), the screen black between them; it shows a new
    picture every LED_PATTERN_FRAMES (colour bars, stripes scrolling, rings from the middle, TV snow), spreading in
    patches as the edge comes and brightest right at it. Returns (factor, shader)."""
    m = _shader_math(nt, SURFACE + " LED")
    fac = _creeping(nt, near, rest, 0.15, 0.45, x, y + 400)
    u, v = _flat_grid(nt, SURFACE + " LED", rest, x - 2600, y - 300)
    cu, cv = m("FLOOR", u, x=x - 2200, y=y - 200), m("FLOOR", v, x=x - 2200, y=y - 350)
    fu = m("SUBTRACT", m("SUBTRACT", u, cu, x=x - 2000, y=y - 200), 0.5, x=x - 1800, y=y - 200)
    fv = m("SUBTRACT", m("SUBTRACT", v, cv, x=x - 2000, y=y - 350), 0.5, x=x - 1800, y=y - 350)
    frame = _new(nt, "ShaderNodeAttribute", SURFACE + " LED Frame", x - 2600, y - 900, attribute_type="GEOMETRY",
                 attribute_name=ATTR_FRAME).outputs[2]
    which = m("MODULO", m("FLOOR", m("DIVIDE", frame, float(LED_PATTERN_FRAMES), x=x - 2400, y=y - 900),
                          x=x - 2200, y=y - 900), 4.0, x=x - 2000, y=y - 900)
    # the four pictures: a hue for each cell (the snow a grey)
    bars = m("FRACT", m("MULTIPLY", cu, 0.045, x=x - 1800, y=y - 1100), x=x - 1600, y=y - 1100)
    stripes = m("FRACT", m("SUBTRACT", m("MULTIPLY", cv, 0.06, x=x - 1800, y=y - 1250),
                           m("MULTIPLY", frame, 0.04, x=x - 1800, y=y - 1400), x=x - 1600, y=y - 1300),
                x=x - 1400, y=y - 1300)
    ring = s_len = _new(nt, "ShaderNodeVectorMath", SURFACE + " LED Ring", x - 1800, y - 1600, operation="LENGTH")
    comb = _new(nt, "ShaderNodeCombineXYZ", SURFACE + " LED Ring Point", x - 2000, y - 1600)
    nt.links.new(cu, comb.inputs[0])
    nt.links.new(m("SUBTRACT", cv, 40.0, x=x - 2200, y=y - 1650), comb.inputs[1])
    nt.links.new(comb.outputs[0], ring.inputs[0])
    rings = m("FRACT", m("SUBTRACT", m("MULTIPLY", s_len.outputs["Value"], 0.05, x=x - 1600, y=y - 1600),
                         m("MULTIPLY", frame, 0.05, x=x - 1600, y=y - 1750), x=x - 1400, y=y - 1650),
              x=x - 1200, y=y - 1650)
    snow = _new(nt, "ShaderNodeTexWhiteNoise", SURFACE + " LED Snow", x - 1600, y - 1950, noise_dimensions="3D")
    point = _new(nt, "ShaderNodeCombineXYZ", SURFACE + " LED Snow Point", x - 1800, y - 1950)
    nt.links.new(cu, point.inputs[0])
    nt.links.new(cv, point.inputs[1])
    nt.links.new(m("FLOOR", m("DIVIDE", frame, 2.0, x=x - 2000, y=y - 2050), x=x - 1900, y=y - 2050), point.inputs[2])
    nt.links.new(point.outputs[0], snow.inputs["Vector"])
    hue = m("ADD", m("ADD", m("MULTIPLY", bars, m("COMPARE", which, 0.0, 0.5, x=x - 1400, y=y - 900), x=x - 1200,
                              y=y - 1000),
                     m("MULTIPLY", stripes, m("COMPARE", which, 1.0, 0.5, x=x - 1400, y=y - 1050), x=x - 1200,
                       y=y - 1200), x=x - 1000, y=y - 1100),
            m("MULTIPLY", rings, m("COMPARE", which, 2.0, 0.5, x=x - 1400, y=y - 1500), x=x - 1000, y=y - 1500),
            x=x - 800, y=y - 1200)
    is_snow = m("COMPARE", which, 3.0, 0.5, x=x - 1000, y=y - 1900)
    hsv = _new(nt, "ShaderNodeCombineColor", SURFACE + " LED Hue", x - 600, y - 1200)
    hsv.mode = "HSV"
    nt.links.new(hue, hsv.inputs[0])
    nt.links.new(m("SUBTRACT", 1.0, is_snow, x=x - 800, y=y - 1350), hsv.inputs[1])  # (no colour in the snow)
    nt.links.new(m("ADD", m("MULTIPLY", is_snow, m("MULTIPLY", snow.outputs[0], snow.outputs[0], x=x - 1200, y=y - 2000),
                            x=x - 1000, y=y - 2000), m("SUBTRACT", 1.0, is_snow, x=x - 1000, y=y - 2150),
                   x=x - 800, y=y - 2050), hsv.inputs[2])
    rgb = _new(nt, "ShaderNodeSeparateColor", SURFACE + " LED Channels", x - 400, y - 1200)
    nt.links.new(hsv.outputs[0], rgb.inputs[0])
    # a round dot, its three sub-pixels side by side
    dot = m("SUBTRACT", 1.0, _smooth_node(nt, SURFACE + " LED Dot", m("ADD", m("MULTIPLY", fu, fu, x=x - 1600, y=y),
                                                                     m("MULTIPLY", fv, fv, x=x - 1600, y=y - 150),
                                                                     x=x - 1400, y=y), 0.1, 0.15, x - 1200, y),
            x=x - 1000, y=y)
    third = m("FLOOR", m("MULTIPLY_ADD", fu, 3.0, 1.5, x=x - 1600, y=y + 200), x=x - 1400, y=y + 200)  # 0 1 2
    gap = m("SUBTRACT", 1.0, _smooth_node(nt, SURFACE + " LED Gap", m("ABSOLUTE", m(
        "SUBTRACT", m("FRACT", m("MULTIPLY_ADD", fu, 3.0, 1.5, x=x - 1600, y=y + 350), x=x - 1400, y=y + 350), 0.5,
        x=x - 1200, y=y + 350), x=x - 1000, y=y + 350), 0.32, 0.42, x - 800, y + 350), x=x - 600, y=y + 350)
    color = _new(nt, "ShaderNodeCombineXYZ", SURFACE + " LED Color", x - 200, y - 400)
    for k in range(3):
        on = m("MULTIPLY", m("MULTIPLY", m("COMPARE", third, float(k), 0.5, x=x - 600, y=y - 200 - 150 * k),
                             gap, x=x - 400, y=y - 200 - 150 * k), dot, x=x - 300, y=y - 200 - 150 * k)
        nt.links.new(m("MULTIPLY", on, rgb.outputs[k], x=x - 200, y=y - 900 - 150 * k), color.inputs[k])
    glow = _new(nt, "ShaderNodeEmission", SURFACE + " LED Glow", x, y - 400)
    nt.links.new(color.outputs[0], glow.inputs["Color"])
    nt.links.new(m("MULTIPLY_ADD", near, 3.0, 1.5, x=x - 200, y=y - 700), glow.inputs["Strength"])
    # (an Emission has no Alpha input: wrap it so the cut-outs can be kept)
    shader = _new(nt, "ShaderNodeMixShader", SURFACE + " LED Shader", x + 250, y - 300)
    clear = _new(nt, "ShaderNodeBsdfTransparent", SURFACE + " LED Clear", x, y - 100)
    shader.inputs[0].default_value = 1.0
    nt.links.new(clear.outputs[0], shader.inputs[1])
    nt.links.new(glow.outputs[0], shader.inputs[2])
    return fac, shader


def _epaper(nt, near, rest, x, y):
    """The old outfit turns into electronic paper scales ahead of the edge (ANREALAGE's SKIN): diamond scales seen from
    the front, each flashing white once as the edge nears (each at its own moment) and then one of four greys from
    near black to near white (a mosaic, a little of the outfit's own shade left), with thin dark seams between them;
    the new outfit then comes at the edge. Returns
    (factor, shader)."""
    m = _shader_math(nt, SURFACE + " Paper Scales")
    u, v = _flat_grid(nt, SURFACE + " Scales", rest, x - 2400, y - 300)
    # the diamond grid: the front view turned by 45 degrees
    a = m("MULTIPLY", m("ADD", u, v, x=x - 2000, y=y - 200), 0.7071, x=x - 1800, y=y - 200)
    b = m("MULTIPLY", m("SUBTRACT", u, v, x=x - 2000, y=y - 350), 0.7071, x=x - 1800, y=y - 350)
    ca, cb = m("FLOOR", a, x=x - 1600, y=y - 200), m("FLOOR", b, x=x - 1600, y=y - 350)
    seam_a = m("ABSOLUTE", m("SUBTRACT", m("SUBTRACT", a, ca, x=x - 1400, y=y - 200), 0.5, x=x - 1200, y=y - 200),
               x=x - 1000, y=y - 200)
    seam_b = m("ABSOLUTE", m("SUBTRACT", m("SUBTRACT", b, cb, x=x - 1400, y=y - 350), 0.5, x=x - 1200, y=y - 350),
               x=x - 1000, y=y - 350)
    seam = _smooth_node(nt, SURFACE + " Scales Seam", m("MAXIMUM", seam_a, seam_b, x=x - 800, y=y - 250), 0.42, 0.48,
                        x - 600, y - 250)
    cell = _new(nt, "ShaderNodeCombineXYZ", SURFACE + " Scales Cell", x - 1400, y - 600)
    nt.links.new(ca, cell.inputs[0])
    nt.links.new(cb, cell.inputs[1])
    rnd = _new(nt, "ShaderNodeTexWhiteNoise", SURFACE + " Scales Random", x - 1200, y - 600, noise_dimensions="3D")
    nt.links.new(cell.outputs[0], rnd.inputs["Vector"])
    r = rnd.outputs[0]
    # each scale's moment: from far ahead of the edge to just before it
    turn = m("SUBTRACT", near, m("MULTIPLY_ADD", r, 0.4, 0.2, x=x - 1000, y=y - 700), x=x - 800, y=y - 650)
    fac = m("GREATER_THAN", turn, 0.0, x=x - 600, y=y - 650)
    flash = m("MULTIPLY", fac, m("SUBTRACT", 1.0, _smooth_node(nt, SURFACE + " Scales Flash", turn, 0.0, 0.07,
                                                               x - 600, y - 850), x=x - 400, y=y - 850),
              x=x - 200, y=y - 750)
    base = _base_color(nt)
    grey = _new(nt, "ShaderNodeRGBToBW", SURFACE + " Scales Grey", x - 800, y + 200)
    _feed(nt, grey.inputs[0], base)
    # (a mosaic: each scale one of four greys from near black to near white, a little of the outfit's own shade)
    level = m("MULTIPLY_ADD", m("DIVIDE", m("FLOOR", m("MULTIPLY", r, 3.999, x=x - 800, y=y + 50), x=x - 600,
                                           y=y + 50), 3.0, x=x - 400, y=y + 50), 0.8, 0.06, x=x - 200, y=y + 50)
    own = m("MULTIPLY_ADD", grey.outputs[0], 0.6, 0.18, x=x - 600, y=y + 200)
    mosaic = m("ADD", m("MULTIPLY", own, 0.25, x=x - 400, y=y + 200), m("MULTIPLY", level, 0.75, x=x - 200,
                                                                         y=y + 150), x=x, y=y + 150)
    tone = m("MULTIPLY", mosaic, m("SUBTRACT", 1.0, m("MULTIPLY", seam, 0.75, x=x - 400, y=y - 250), x=x - 200,
                                   y=y - 250), x=x, y=y)
    shade = _new(nt, "ShaderNodeCombineXYZ", SURFACE + " Scales Tone", x + 200, y + 100)
    for k in range(3):
        nt.links.new(tone, shade.inputs[k])
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", SURFACE + " Scales BSDF", x + 400, y)
    nt.links.new(shade.outputs[0], bsdf.inputs["Base Color"])
    _set_input(bsdf, ("Roughness",), 0.55)
    _set_input(bsdf, ("Emission Color", "Emission"), (1.0, 1.0, 1.0, 1.0))
    nt.links.new(m("MULTIPLY", flash, 2.5, x=x + 200, y=y - 300), bsdf.inputs["Emission Strength"])
    return fac, bsdf


def _camo(nt, near, rest, x, y):
    """Optical camouflage (光学迷彩: the Predator's cloak, Ghost in the Shell's thermo-optic camouflage) creeps over the
    old outfit ahead of the edge in patches: clear glass that bends what is behind it (EEVEE's refraction), a web of
    hexagons round her glinting on it in the glow colour, a shimmer running through them, brighter right at the edge.
    Returns (factor, shader)."""
    m = _shader_math(nt, SURFACE + " Camo")
    fac = _creeping(nt, near, rest, 0.3, 0.7, x, y + 400)
    walls = _hex_walls(nt, SURFACE + " Camo", rest, x - 5400, y - 300)
    shimmer = _new(nt, "ShaderNodeTexNoise", SURFACE + " Camo Shimmer", x - 1500, y - 900, noise_dimensions="4D")
    nt.links.new(rest, shimmer.inputs["Vector"])
    nt.links.new(m("MULTIPLY", _camo_time(nt, SURFACE + " Camo Time", x - 1900, y - 1000), 0.05, x=x - 1700,
                   y=y - 1000), shimmer.inputs["W"])
    band = _smooth_node(nt, SURFACE + " Camo Band", shimmer.outputs[0], 0.5, 0.65, x - 1300, y - 900)
    glint = m("MULTIPLY", walls, m("ADD", m("MULTIPLY_ADD", band, 1.0, 0.15, x=x - 1100, y=y - 900),
                                   m("MULTIPLY", m("POWER", near, 4.0, x=x - 1300, y=y - 1100), 1.5, x=x - 1100,
                                     y=y - 1100), x=x - 900, y=y - 1000), x=x - 700, y=y - 800)
    return fac, _camo_glass(nt, SURFACE + " Camo", glint, None, x - 300, y - 600)


def _smooth_node(nt, name, value, low, high, x, y):
    """A smoothstep Map Range node of `value` from `low` .. `high` to 0 .. 1 (each a socket or a number)."""
    n = _new(nt, "ShaderNodeMapRange", name, x, y, interpolation_type="SMOOTHSTEP")
    for sock, v in zip(n.inputs, (value, low, high, 0.0, 1.0)):
        _feed(nt, sock, v)
    return n.outputs[0]


def add_surface(mat, style):
    """Ahead of the edge (`disperse_ahead`: 0 far ahead .. 1 at the edge, also behind it) the old outfit's surface
    changes: black veins spread under it (VEINS, the symbiote), frost creeps over it (FROST), it chars and smoulders
    (CHAR), turns into an ink wash painting (INK), to stone (STONE) or gold (GOLD), silk wraps it (SILK), the digital
    rain runs down it (CODE), it turns into a paper cut (PAPERCUT) or glowing tattoo patterns spread over it
    (TATTOO)."""
    nt = mat.node_tree
    if nt is None or mat.get(P_SURFACE) == style:
        return
    remove_surface(mat)
    outputs = _outputs(nt)
    if not outputs:
        return
    x = min(n.location.x for n in outputs) - 250
    y = min(n.location.y for n in outputs) - 3300
    attr = _new(nt, "ShaderNodeAttribute", SURFACE + " Attribute", x - 1100, y + 400,
                attribute_type="GEOMETRY", attribute_name=ATTR_AHEAD)
    near = attr.outputs[2]  # "Fac" / "Factor"
    rest = _new(nt, "ShaderNodeAttribute", SURFACE + " Rest", x - 1900, y - 100,
                attribute_type="GEOMETRY", attribute_name=ATTR_REST).outputs["Vector"]
    make = {"VEINS": _veins, "FROST": _frost, "CHAR": _char, "INK": _ink, "STONE": _stone, "GOLD": _gold,
            "SILK": _silk, "CODE": _code_rain, "PAPERCUT": _papercut, "TATTOO": _tattoo, "LED": _led,
            "EPAPER": _epaper, "CAMO": _camo, "GEM": _gem, "CORAL": _coral}[style]
    fac, shader = make(nt, near, rest, x, y)
    alpha = _alpha_source(nt)
    if alpha is not None:  # cut-outs stay see-through
        target = shader.inputs["Alpha"] if "Alpha" in shader.inputs else shader.inputs[0]
        if target.links:  # (the surface cuts holes of its own: both)
            alpha = _math(nt, SURFACE, "MULTIPLY", target.links[0].from_socket, alpha, x=x - 300, y=y - 900)
        nt.links.new(alpha, target)
    if style == "PAPERCUT" and bpy.app.version < (4, 2, 0) and mat.blend_method == "OPAQUE":
        mat[P_SURFACE_BLEND] = mat.blend_method  # (legacy EEVEE ignores transparency otherwise)
        mat.blend_method = "HASHED"
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (SURFACE, i), out.location.x - 180, out.location.y + 600)
        nt.links.new(fac, mix.inputs[0])
        nt.links.new(shader.outputs[0], mix.inputs[2])
        _splice(nt, out, mix)
    mat[P_SURFACE] = style


def update_surface(mat, color, glow_color, cell, metallic=0.0, clarity=0.0, code_cell=1.0, sheen=None, pulse=None):
    """Colour of the veins / ice / char / stone / gold / silk, the glow colour of the smouldering char and the digital
    rain, the cell size (object units), how metallic the veins' goo is, how clear the ice is (clear ice lets EEVEE
    refract through the material) and the digital rain's cell size (object units)."""
    nodes = mat.node_tree.nodes if mat.node_tree else {}
    clear = nodes.get(SURFACE + " Clarity")
    if clear is not None:
        clear.outputs[0].default_value = clarity
    _refraction(mat, _wants_refraction(mat))
    _size_hexes(nodes, SURFACE + " Camo", cell)  # 1.23: the camouflage's hexagons, glinting in the glow colour
    tint = nodes.get(SURFACE + " Camo Tint")
    if tint is not None:
        tint.outputs[0].default_value = tuple(glow_color) + (1.0,)
    for name, scale in ((" Cells", 1.0), (" Fine", 2.6), (" Warp", 0.8), (" Patches", 0.7), (" Noise", 0.5),
                        (" Facets", 2.0), (" Feathers", 1.2), (" Cracks", 1.5), (" Grain", 4.0), (" Ripple", 0.9),
                        (" Fibres", 1.3), (" Paper Tiles", 0.45), (" Tattoo Swirls", 0.45), (" Tattoo Cells", 0.5),
                        (" Gem Facets", 1.4), (" Gem Edges", 1.4), (" Gem Glints", 7.0)):
        node = nodes.get(SURFACE + name)
        if node is not None:
            node.inputs["Scale"].default_value = scale / max(cell, 1e-6)
    coral = nodes.get(SURFACE + " Coral Scale")  # 1.41
    if coral is not None:
        coral.inputs[3].default_value = 1.0 / max(CORAL_TILE * cell, 1e-6)
    coral_glow = nodes.get(SURFACE + " Coral Glow")
    if coral_glow is not None:
        coral_glow.outputs[0].default_value = tuple(glow_color) + (1.0,)
    for name in (" Stone Color", " Silk Color", " Paper Color", " Tattoo Color", " Gem Color", " Coral Color"):
        node = nodes.get(SURFACE + name)
        if node is not None:
            node.outputs[0].default_value = tuple(color) + (1.0,)
    gold = nodes.get(SURFACE + " Gold BSDF")
    if gold is not None:
        _set_input(gold, ("Base Color",), tuple(color) + (1.0,))
        _set_input(gold, ("Emission Color", "Emission"), tuple(color) + (1.0,))
    _set_code(nodes, SURFACE, glow_color, code_cell)
    for name, share in ((" LED Grid", 0.35), (" Scales Grid", 0.6)):  # 1.13: the LED dots' pitch, the paper scales
        grid = nodes.get(SURFACE + name)
        if grid is not None:
            grid.inputs[3].default_value = 1.0 / max(share * cell, 1e-6)
    amount = nodes.get(SURFACE + " Amount")
    if amount is not None:
        amount.inputs[3].default_value = 0.6 * cell
    _set_goo(nodes, SURFACE + " Goo", color, cell * 0.5, metallic, sheen, pulse)
    ice = nodes.get(SURFACE + " Ice BSDF")
    if ice is not None:
        _set_input(ice, ("Emission Color", "Emission"), tuple(color) + (1.0,))
    shade = nodes.get(SURFACE + " Shade")
    if shade is not None:  # (a vector: the Base Color socket takes it as RGB)
        shade.inputs[0].default_value = tuple(color)
    char = nodes.get(SURFACE + " Char BSDF")
    if char is not None:
        _set_input(char, ("Base Color",), tuple(color) + (1.0,))
        _set_input(char, ("Emission Color", "Emission"), tuple(glow_color) + (1.0,))


def remove_surface(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_SURFACE):
        if nt is not None:
            _refraction(mat, _wants_refraction(mat))
        return
    _unsplice(nt, SURFACE + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(SURFACE)]:
        if node.bl_idname == "ShaderNodeValue":
            node.outputs[0].driver_remove("default_value")
        nt.nodes.remove(node)
    del mat[P_SURFACE]
    _refraction(mat, _wants_refraction(mat))
    if P_SURFACE_BLEND in mat:
        mat.blend_method = mat[P_SURFACE_BLEND]
        del mat[P_SURFACE_BLEND]


# --------------------------------------------------------------------------- 1.10


def _shader_math(nt, prefix):
    """A math(op, a, b, c, x, y, clamp) helper that names its nodes after `prefix`."""
    def math(op, a, b=None, c=None, x=0, y=0, clamp=False):
        return _math(nt, prefix, op, a, b, c, x=x, y=y, clamp=clamp)
    return math


def _fresh(name):
    """A new material `name` with an empty node tree and an output node; None when it exists already."""
    if bpy.data.materials.get(name) is not None:
        return None, None, None
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    return mat, nt, _new(nt, "ShaderNodeOutputMaterial", "Output", 1800, 0)


def _blended(mat):
    """See-through by blending (a smooth haze, no dither): EEVEE Next's Blended render method, or Blend before 4.2."""
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    elif hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
        mat.show_transparent_back = True


def _ramp_stops(ramp, stops):
    """Set a colour ramp to `stops`: (position, (r, g, b, a)) in order (it keeps as many elements)."""
    elements = ramp.color_ramp.elements
    while len(elements) < len(stops):
        elements.new(0.5)
    while len(elements) > len(stops):
        elements.remove(elements[-1])
    for element, (position, color) in zip(elements, stops):
        element.position = position
        element.color = color


def ensure_flame_material():
    """Toon flames: the shell over the body (ATTR_FLAME, burning where it is high, in a noise rising through the world
    with the frame, strongest towards the outline) and the tongues of flame (ATTR_FLAME_CARD: a flame shape with a
    wavering outline, each its own by ATTR_FLAME_SEED on its instance), banded into three flat colours like a cartoon
    (deep, the flame colour, a white-hot core) by a constant colour ramp, blended, casting no shadow."""
    mat, nt, out = _fresh(FLAME_MATERIAL)
    if mat is None:
        return bpy.data.materials[FLAME_MATERIAL]
    math = _shader_math(nt, "Flame")
    amount = _new(nt, "ShaderNodeAttribute", "Burn", -1800, 400, attribute_type="GEOMETRY",
                  attribute_name=ATTR_FLAME).outputs[2]
    card = _new(nt, "ShaderNodeAttribute", "Card", -1800, 100, attribute_type="GEOMETRY",
                attribute_name=ATTR_FLAME_CARD)
    seed = _new(nt, "ShaderNodeAttribute", "Seed", -1800, -150, attribute_type="INSTANCER",
                attribute_name=ATTR_FLAME_SEED).outputs[2]
    frames = [_new(nt, "ShaderNodeAttribute", "Frame " + kind.title(), -1800, -350 - 200 * i, attribute_type=kind,
                   attribute_name=ATTR_FRAME).outputs[2] for i, kind in enumerate(("GEOMETRY", "INSTANCER"))]
    frame = math("MAXIMUM", frames[0], frames[1], x=-1600, y=-400)
    xyz = _new(nt, "ShaderNodeSeparateXYZ", "Card XYZ", -1600, 100)
    nt.links.new(card.outputs["Vector"], xyz.inputs[0])
    cx, cv, is_card = xyz.outputs[0], xyz.outputs[1], xyz.outputs[2]
    # a tongue: wide near its foot, narrowing to a tip, its outline wavering in a noise rising up it
    wobble_at = _new(nt, "ShaderNodeCombineXYZ", "Wobble At", -1300, 300)
    nt.links.new(math("MULTIPLY", cx, 1.3, x=-1450, y=350), wobble_at.inputs[0])
    nt.links.new(math("SUBTRACT", math("MULTIPLY", cv, 2.2, x=-1450, y=200), math("MULTIPLY", frame, 0.11, x=-1450,
                                                                                     y=50), x=-1350, y=150),
                 wobble_at.inputs[1])
    nt.links.new(math("MULTIPLY", seed, 7.0, x=-1450, y=-100), wobble_at.inputs[2])
    wobble = _new(nt, "ShaderNodeTexNoise", "Wobble", -1100, 300, noise_dimensions="3D")
    nt.links.new(wobble_at.outputs[0], wobble.inputs["Vector"])
    wobble.inputs["Scale"].default_value = 2.0
    wobble.inputs["Detail"].default_value = 2.0
    n = wobble.outputs[0]
    width = math("MULTIPLY", math("MINIMUM", math("MULTIPLY_ADD", math("POWER", cv, 0.35, x=-1100, y=0), 1.6, 0.25,
                                                  x=-900, y=0), 1.0, x=-700, y=0),
                 math("POWER", math("SUBTRACT", 1.0, cv, x=-1100, y=-150, clamp=True), 0.85, x=-900, y=-150), x=-500,
                 y=-50)
    sway = math("MULTIPLY", math("MULTIPLY", math("SUBTRACT", n, 0.5, x=-900, y=300), 0.9, x=-700, y=300), cv, x=-500,
                y=300)
    across = math("ABSOLUTE", math("ADD", cx, sway, x=-300, y=250), x=-100, y=250)
    shape = math("MULTIPLY", math("DIVIDE", math("SUBTRACT", width, across, x=-100, y=50),
                                  math("MAXIMUM", width, 0.01, x=-100, y=-100), x=100, y=0), 2.5, x=300, y=0,
                 clamp=True)
    # (mostly the flame colour; the white-hot core only in the hottest spots near its foot)
    tongue = math("MULTIPLY", math("MULTIPLY", shape, math("POWER", math("SUBTRACT", 1.0, cv, x=100, y=-250,
                                                                         clamp=True), 0.5, x=300, y=-250), x=500,
                                   y=-100),
                  math("MULTIPLY_ADD", n, 0.45, 0.4, x=300, y=-400), x=700, y=-150, clamp=True)
    # the shell: a noise in the world, stretched up and rising with the frame, burning where it is high, more towards
    # the outline (the body seen through the middle of it)
    where = _new(nt, "ShaderNodeNewGeometry", "Where", -1800, -800)
    scale = _new(nt, "ShaderNodeValue", "MMDD_Scale", -1800, -1050)
    speed = _new(nt, "ShaderNodeValue", "MMDD_Speed", -1800, -1200)
    stretch = _new(nt, "ShaderNodeVectorMath", "Stretch", -1600, -800, operation="MULTIPLY")
    nt.links.new(where.outputs["Position"], stretch.inputs[0])
    stretch.inputs[1].default_value = (1.0, 1.0, 0.55)
    scaled = _new(nt, "ShaderNodeVectorMath", "Scaled", -1400, -800, operation="SCALE")
    nt.links.new(stretch.outputs[0], scaled.inputs[0])
    nt.links.new(scale.outputs[0], scaled.inputs[3])
    rising = _new(nt, "ShaderNodeCombineXYZ", "Rising", -1400, -1100)
    nt.links.new(math("MULTIPLY", frame, speed.outputs[0], x=-1600, y=-1150), rising.inputs[2])
    moved = _new(nt, "ShaderNodeVectorMath", "Moved", -1200, -900, operation="SUBTRACT")
    nt.links.new(scaled.outputs[0], moved.inputs[0])
    nt.links.new(rising.outputs[0], moved.inputs[1])
    licks = _new(nt, "ShaderNodeTexNoise", "Licks", -1000, -900, noise_dimensions="3D")
    nt.links.new(moved.outputs[0], licks.inputs["Vector"])
    licks.inputs["Scale"].default_value = 1.0
    licks.inputs["Detail"].default_value = 3.0
    _set_input(licks, ("Roughness",), 0.55)
    outline = _new(nt, "ShaderNodeLayerWeight", "Outline", -1000, -1250)
    outline.inputs["Blend"].default_value = 0.4
    # burning towards the outline: over the middle of the body only a thin veil, so the body shows through
    rim = math("MULTIPLY_ADD", math("POWER", outline.outputs["Facing"], 1.3, x=-800, y=-1250), 0.8, 0.2, x=-600,
               y=-1200)
    shell = math("MULTIPLY", math("MULTIPLY", amount, math("MULTIPLY", math("SUBTRACT", licks.outputs[0], 0.42, x=-800,
                                                                             y=-900), 3.2, x=-600, y=-900,
                                                            clamp=True), x=-400, y=-900),
                 math("MULTIPLY", rim, 0.85, x=-400, y=-1100), x=-200, y=-1000)
    heat = math("ADD", shell, math("MULTIPLY", math("SUBTRACT", tongue, shell, x=900, y=-400), is_card, x=1000, y=-450),
                x=1100, y=-500)
    ramp = _new(nt, "ShaderNodeValToRGB", "MMDD_Bands", 1200, -500)
    ramp.color_ramp.interpolation = "CONSTANT"
    nt.links.new(heat, ramp.inputs[0])  # "Fac" / "Factor"
    strength = _new(nt, "ShaderNodeValue", "MMDD_Strength", 1200, -900)
    glow = _new(nt, "ShaderNodeEmission", "Glow", 1500, -500)
    nt.links.new(ramp.outputs["Color"], glow.inputs["Color"])
    # (not so bright that the colour washes out to white)
    nt.links.new(math("MULTIPLY", strength.outputs[0], math("MULTIPLY_ADD", heat, 0.55, 0.15, x=1300, y=-1000), x=1400,
                      y=-950), glow.inputs["Strength"])
    clear = _new(nt, "ShaderNodeBsdfTransparent", "Clear", 1500, -250)
    mix = _new(nt, "ShaderNodeMixShader", "Burn Mix", 1650, -350)
    nt.links.new(ramp.outputs["Alpha"], mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(glow.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    return mat


def update_flame_material(color, strength, height):
    """Flame colour (deep at the edges, a white-hot core), brightness, and the size of the shell's licks (a tenth of
    the model `height`), rising a fortieth of it a frame."""
    mat = bpy.data.materials.get(FLAME_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    c = tuple(color)
    deep = tuple(0.5 * v for v in c)
    core = tuple(v + (1.0 - v) * 0.6 for v in c)
    # flat bands like a cartoon: see-through deep colour at the fringe, the flame colour, a small hot core
    _ramp_stops(nodes["MMDD_Bands"], ((0.0, deep + (0.0,)), (0.16, deep + (0.6,)), (0.38, c + (0.92,)),
                                      (0.8, core + (1.0,))))
    nodes["MMDD_Strength"].outputs[0].default_value = strength
    nodes["MMDD_Scale"].outputs[0].default_value = 10.0 / max(height, 1e-4)
    nodes["MMDD_Speed"].outputs[0].default_value = 0.25
    mat.diffuse_color = c + (1.0,)


def ensure_lotus_material():
    """Lotus petals (ATTR_PETAL across and up a petal): the particle colour deepening towards the foot and paling to
    the tip, fine veins up it, a little light of its own so it reads on a dark stage; see-through, more opaque where it
    is seen edge-on and along its rim, which glows in the glow colour as ATTR_EDGE says (the flash at the moment)."""
    mat, nt, out = _fresh(LOTUS_MATERIAL)
    if mat is None:
        return bpy.data.materials[LOTUS_MATERIAL]
    math = _shader_math(nt, "Lotus")
    petal = _new(nt, "ShaderNodeAttribute", "Petal", -1600, 200, attribute_type="GEOMETRY", attribute_name=ATTR_PETAL)
    glow = _new(nt, "ShaderNodeAttribute", "Glow", -1600, -200, attribute_type="GEOMETRY",
                attribute_name=ATTR_EDGE).outputs[2]
    xyz = _new(nt, "ShaderNodeSeparateXYZ", "Across Up", -1400, 200)
    nt.links.new(petal.outputs["Vector"], xyz.inputs[0])
    u, v = xyz.outputs[0], xyz.outputs[1]
    tint = _new(nt, "ShaderNodeRGB", "MMDD_Color", -1400, 500)
    deep = _new(nt, "ShaderNodeVectorMath", "Deep", -1200, 500, operation="SCALE")
    nt.links.new(tint.outputs[0], deep.inputs[0])
    deep.inputs[3].default_value = 0.85
    pale = _new(nt, "ShaderNodeVectorMath", "Pale", -1200, 650, operation="MULTIPLY_ADD")  # 25% of the way to white
    nt.links.new(tint.outputs[0], pale.inputs[0])
    pale.inputs[1].default_value = (0.75, 0.75, 0.75)
    pale.inputs[2].default_value = (0.25, 0.24, 0.23)
    color = _lerp(nt, deep.outputs[0], pale.outputs[0], math("POWER", v, 1.3, x=-1200, y=300), "Up", -900, 500)
    veins = math("MULTIPLY_ADD", math("COSINE", math("MULTIPLY", u, 18.0, x=-1200, y=0), x=-1000, y=0), 0.07, 0.93,
                 x=-800, y=0)
    veined = _new(nt, "ShaderNodeVectorMath", "Veined", -600, 400, operation="SCALE")
    nt.links.new(color, veined.inputs[0])
    nt.links.new(veins, veined.inputs[3])
    side = math("MULTIPLY", math("SUBTRACT", math("ABSOLUTE", u, x=-1200, y=-400), 0.75, x=-1000, y=-400), 4.0,
                x=-800, y=-400, clamp=True)
    tip = math("MULTIPLY", math("SUBTRACT", v, 0.9, x=-1000, y=-600), 10.0, x=-800, y=-600, clamp=True)
    rim = math("MAXIMUM", side, tip, x=-600, y=-500)
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", "MMDD_BSDF", -200, 400)
    nt.links.new(veined.outputs[0], bsdf.inputs["Base Color"])
    _set_input(bsdf, ("Roughness",), 0.45)
    emit_in = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    nt.links.new(veined.outputs[0], emit_in)
    _set_input(bsdf, ("Emission Strength",), 0.12)
    shine = _new(nt, "ShaderNodeRGB", "MMDD_Glow", -400, -800)
    strength = _new(nt, "ShaderNodeValue", "MMDD_Strength", -400, -1000)
    light = _new(nt, "ShaderNodeEmission", "Rim Light", 0, -600)
    nt.links.new(shine.outputs[0], light.inputs["Color"])
    nt.links.new(math("MULTIPLY", math("MULTIPLY", glow, math("MULTIPLY", rim, 1.7, x=-200, y=-700), x=0,
                                       y=-800), strength.outputs[0], x=200, y=-850), light.inputs["Strength"])
    both = _new(nt, "ShaderNodeAddShader", "Lit", 400, 200)
    nt.links.new(bsdf.outputs[0], both.inputs[0])
    nt.links.new(light.outputs[0], both.inputs[1])
    facing = _new(nt, "ShaderNodeLayerWeight", "Edge On", -400, -1200)
    facing.inputs["Blend"].default_value = 0.5
    alpha = math("ADD", math("MULTIPLY_ADD", facing.outputs["Facing"], 0.4, 0.5, x=-200, y=-1200),
                 math("MULTIPLY", rim, 0.4, x=-200, y=-1350), x=0, y=-1250, clamp=True)
    clear = _new(nt, "ShaderNodeBsdfTransparent", "Clear", 400, -100)
    mix = _new(nt, "ShaderNodeMixShader", "See Through", 700, 0)
    nt.links.new(alpha, mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(both.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    if bpy.app.version < (4, 2, 0):  # legacy EEVEE ignores transparency otherwise
        mat.blend_method = "HASHED"
    _no_shadow(mat)
    return mat


def update_lotus_material(color, glow_color, strength):
    mat = bpy.data.materials.get(LOTUS_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Color"].outputs[0].default_value = tuple(color) + (1.0,)
    nodes["MMDD_Glow"].outputs[0].default_value = tuple(glow_color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = strength
    mat.diffuse_color = tuple(color) + (1.0,)


# The soul rings' colours by their age in Soul Land: yellow (a hundred years), purple (a thousand), black (ten
# thousand), red (a hundred thousand), in a strong order for nine rings.
SOUL_COLORS = ((1.0, 0.8, 0.12), (1.0, 0.8, 0.12), (0.62, 0.2, 1.0), (0.62, 0.2, 1.0), (0.12, 0.02, 0.22),
               (0.12, 0.02, 0.22), (0.12, 0.02, 0.22), (1.0, 0.08, 0.05), (1.0, 0.08, 0.05))


def ensure_soul_material():
    """Soul rings: bands of light (ATTR_BAND across a band), each ring in its colour by ATTR_SOUL.x (which ring) and as
    bright as ATTR_SOUL.y says (both on its instance); brightest along the middle of the band, black rings with a
    violet rim so they read on a dark stage. Blended, no shadow."""
    mat, nt, out = _fresh(SOUL_MATERIAL)
    if mat is None:
        return bpy.data.materials[SOUL_MATERIAL]
    math = _shader_math(nt, "Soul")
    soul = _new(nt, "ShaderNodeAttribute", "Soul", -1400, 200, attribute_type="INSTANCER", attribute_name=ATTR_SOUL)
    band = _new(nt, "ShaderNodeAttribute", "Band", -1400, -200, attribute_type="GEOMETRY",
                attribute_name=ATTR_BAND).outputs[2]
    xyz = _new(nt, "ShaderNodeSeparateXYZ", "Which", -1200, 200)
    nt.links.new(soul.outputs["Vector"], xyz.inputs[0])
    which, bright = xyz.outputs[0], xyz.outputs[1]
    ramp = _new(nt, "ShaderNodeValToRGB", "MMDD_Colors", -800, 300)
    ramp.color_ramp.interpolation = "CONSTANT"
    # (the black rings have alpha 0 in the ramp)
    _ramp_stops(ramp, [(k / 9.0, tuple(c) + (0.0 if max(c) < 0.3 else 1.0,)) for k, c in enumerate(SOUL_COLORS)])
    nt.links.new(math("DIVIDE", math("ADD", which, 0.5, x=-1000, y=300), 9.0, x=-900, y=300), ramp.inputs[0])
    across = math("SUBTRACT", 1.0, math("ABSOLUTE", band, x=-1200, y=-200), x=-1000, y=-200, clamp=True)
    rim = math("MULTIPLY", math("SUBTRACT", 1.0, across, x=-800, y=-400), 0.6, x=-600, y=-400)
    violet = _new(nt, "ShaderNodeVectorMath", "Rim", -600, 100, operation="MULTIPLY_ADD")
    violet.inputs[0].default_value = (0.5, 0.2, 0.9)
    nt.links.new(rim, violet.inputs[1])
    nt.links.new(ramp.outputs["Color"], violet.inputs[2])
    # a black ring stays dark along its middle and glows deep violet only along its edges
    black = math("SUBTRACT", 1.0, ramp.outputs["Alpha"], x=-600, y=500)
    dark_rim = _new(nt, "ShaderNodeRGB", "Dark Rim", -600, 700)
    dark_rim.outputs[0].default_value = (0.22, 0.03, 0.28, 1.0)
    color = _lerp(nt, violet.outputs[0], dark_rim.outputs[0], black, "Black Ring", -400, 300)
    lit = math("MULTIPLY_ADD", across, 0.8, 0.6, x=-600, y=-450)
    edge = math("MULTIPLY", rim, 1.5, x=-600, y=-550)
    level = math("ADD", lit, math("MULTIPLY", math("SUBTRACT", edge, lit, x=-500, y=-500), black, x=-400, y=-500),
                 x=-300, y=-450)
    strength = _new(nt, "ShaderNodeValue", "MMDD_Strength", -600, -700)
    glow = _new(nt, "ShaderNodeEmission", "Glow", -200, 0)
    nt.links.new(color, glow.inputs["Color"])
    nt.links.new(math("MULTIPLY", math("MULTIPLY", bright, strength.outputs[0], x=-400, y=-600), level, x=-200,
                      y=-500), glow.inputs["Strength"])
    alpha = math("MULTIPLY", math("POWER", across, 0.6, x=-400, y=-900),
                 math("MINIMUM", math("MULTIPLY", bright, 2.0, x=-400, y=-1050), 1.0, x=-200, y=-1050), x=0, y=-950)
    clear = _new(nt, "ShaderNodeBsdfTransparent", "Clear", 0, 200)
    mix = _new(nt, "ShaderNodeMixShader", "Band Mix", 300, 0)
    nt.links.new(alpha, mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(glow.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    return mat


def update_soul_material(strength):
    mat = bpy.data.materials.get(SOUL_MATERIAL)
    if mat is not None and mat.node_tree is not None:
        mat.node_tree.nodes["MMDD_Strength"].outputs[0].default_value = strength
        mat.diffuse_color = (1.0, 0.8, 0.12, 1.0)


def ensure_shock_material():
    """The shockwave on the floor: glow like the ring's, as bright as its disperse_edge says, brightest along the
    middle of the band (ATTR_BAND), added over the floor (a plain glow is opaque: where it is faint it would cover the
    shiny floor with a black band)."""
    mat = bpy.data.materials.get(SHOCK_MATERIAL)
    if mat is not None:
        return mat
    mat = _glow_material(SHOCK_MATERIAL)
    nt = mat.node_tree
    band = _new(nt, "ShaderNodeAttribute", "Band", -650, -500, attribute_type="GEOMETRY", attribute_name=ATTR_BAND)
    side = _new(nt, "ShaderNodeMath", "Band Side", -450, -500, operation="ABSOLUTE")
    nt.links.new(band.outputs[2], side.inputs[0])
    across = _new(nt, "ShaderNodeMath", "Across", -300, -500, operation="SUBTRACT")
    across.inputs[0].default_value = 1.0
    nt.links.new(side.outputs[0], across.inputs[1])
    profile = _new(nt, "ShaderNodeMath", "Profile", -150, -500, operation="POWER")
    nt.links.new(across.outputs[0], profile.inputs[0])
    profile.inputs[1].default_value = 1.7
    shaped = _new(nt, "ShaderNodeMath", "Shaped", 0, -350, operation="MULTIPLY")
    nt.links.new(nt.nodes["Amount"].outputs[0], shaped.inputs[0])
    nt.links.new(profile.outputs[0], shaped.inputs[1])
    nt.links.new(shaped.outputs[0], nt.nodes["MMDD_Emission"].inputs["Strength"])
    over = _new(nt, "ShaderNodeAddShader", "Over the Floor", 250, -200)
    floor = _new(nt, "ShaderNodeBsdfTransparent", "Floor Through", 100, -300)
    nt.links.new(nt.nodes["MMDD_Emission"].outputs[0], over.inputs[0])
    nt.links.new(floor.outputs[0], over.inputs[1])
    nt.links.new(over.outputs[0], nt.nodes["No Shadow"].inputs[1])
    _blended(mat)
    return mat


def update_shock_material(color, strength):
    mat = bpy.data.materials.get(SHOCK_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Emission"].inputs["Color"].default_value = tuple(color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = strength
    mat.diffuse_color = tuple(color) + (1.0,)


HUSK_STYLES = ("GHOST", "AMBER", "ASIS", "PVC")
STAND_MATERIAL = "MMD Disperse Figure Stand"


def add_husk(mat):
    """Where `disperse_husk` > 0 (the old outfit left behind as a husk) the surface turns into the husk: a see-through
    ghost of itself glowing in the glow colour towards its outline (style 0), a cicada's amber shell (1), or stays as
    it is (2); in all of them it fades out with disperse_husk (floating away). The style and the "as it is" link are
    set by update_husk."""
    nt = mat.node_tree
    if nt is None or mat.get(P_HUSK):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    x = min(n.location.x for n in outputs) - 300
    y = min(n.location.y for n in outputs) - 5600
    math = _shader_math(nt, HUSK)
    attr = _new(nt, "ShaderNodeAttribute", HUSK + " Attribute", x - 1400, y + 300, attribute_type="GEOMETRY",
                attribute_name=ATTR_HUSK).outputs[2]
    is_husk = math("GREATER_THAN", attr, 0.0001, x=x - 1200, y=y + 300)
    style = _new(nt, "ShaderNodeValue", HUSK + " Style", x - 1400, y + 100)
    amber_on = math("GREATER_THAN", style.outputs[0], 0.5, x=x - 1200, y=y + 100)
    as_is = math("GREATER_THAN", style.outputs[0], 1.5, x=x - 1200, y=y - 50)
    pvc = math("GREATER_THAN", style.outputs[0], 2.5, x=x - 1200, y=y - 1300)
    facing = _new(nt, "ShaderNodeLayerWeight", HUSK + " Outline", x - 1400, y - 200)
    facing.inputs["Blend"].default_value = 0.35
    edge = facing.outputs["Facing"]
    color = _new(nt, "ShaderNodeRGB", HUSK + " Color", x - 1400, y - 450)
    ghost = _new(nt, "ShaderNodeEmission", HUSK + " Ghost", x - 800, y - 300)
    nt.links.new(color.outputs[0], ghost.inputs["Color"])
    nt.links.new(math("MULTIPLY_ADD", math("MULTIPLY", edge, edge, x=x - 1200, y=y - 300), 2.2, 0.35, x=x - 1000,
                      y=y - 300), ghost.inputs["Strength"])
    shell = _new(nt, "ShaderNodeBsdfPrincipled", HUSK + " Shell", x - 800, y - 700)
    _set_input(shell, ("Base Color",), (0.62, 0.34, 0.07, 1.0))
    _set_input(shell, ("Roughness",), 0.22)
    _set_input(shell, ("Coat Weight", "Clearcoat"), 0.6)
    _set_input(shell, ("Emission Color", "Emission"), (0.75, 0.42, 0.1, 1.0))
    _set_input(shell, ("Emission Strength",), 0.25)
    # how solid each style is: the ghost mostly see-through, solid towards its outline; the shell half see-through
    ghost_alpha = math("MULTIPLY_ADD", math("POWER", edge, 1.5, x=x - 1200, y=y - 900), 0.6, 0.18, x=x - 1000,
                       y=y - 900)
    amber_alpha = math("MULTIPLY_ADD", edge, 0.35, 0.6, x=x - 1000, y=y - 1050)
    alpha = math("ADD", ghost_alpha, math("MULTIPLY", math("SUBTRACT", amber_alpha, ghost_alpha, x=x - 800, y=y - 1000),
                                          amber_on, x=x - 600, y=y - 1000), x=x - 400, y=y - 950)
    alpha = math("ADD", alpha, math("MULTIPLY", math("SUBTRACT", 1.0, alpha, x=x - 400, y=y - 1100), as_is, x=x - 200,
                                    y=y - 1100), x=x, y=y - 1000)
    alpha = math("MULTIPLY", alpha, attr, x=x + 200, y=y - 1000, clamp=True)
    texture_alpha = _alpha_source(nt)
    if texture_alpha is not None:
        alpha = math("MULTIPLY", alpha, texture_alpha, x=x + 400, y=y - 1000)
    clear = _new(nt, "ShaderNodeBsdfTransparent", HUSK + " Clear", x, y - 400)
    # the glossy figure: its own look under a clear coat that shines towards the outline
    sheen = _new(nt, "ShaderNodeLayerWeight", HUSK + " Sheen", x - 1400, y - 1450)
    sheen.inputs["Blend"].default_value = 0.3
    coat_amount = math("MULTIPLY", math("MULTIPLY_ADD", sheen.outputs["Fresnel"], 0.6, 0.15, x=x - 1200, y=y - 1450),
                       pvc, x=x - 1000, y=y - 1400)
    gloss = _new(nt, "ShaderNodeBsdfGlossy", HUSK + " Gloss", x - 800, y - 1500)
    _set_input(gloss, ("Roughness",), 0.12)
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (HUSK, i), out.location.x - 180, out.location.y + 900)
        nt.links.new(is_husk, mix.inputs[0])
        _splice(nt, out, mix)
        pick = _new(nt, "ShaderNodeMixShader", "%s Pick %d" % (HUSK, i), x + 200, y - 200 - 200 * i)
        nt.links.new(amber_on, pick.inputs[0])
        nt.links.new(ghost.outputs[0], pick.inputs[1])
        nt.links.new(shell.outputs[0], pick.inputs[2])
        keep = _new(nt, "ShaderNodeMixShader", "%s Keep %d" % (HUSK, i), x + 400, y - 200 - 200 * i)
        nt.links.new(as_is, keep.inputs[0])
        nt.links.new(pick.outputs[0], keep.inputs[1])
        coat = _new(nt, "ShaderNodeMixShader", "%s Coat %d" % (HUSK, i), x + 500, y - 300 - 200 * i)
        nt.links.new(coat_amount, coat.inputs[0])
        nt.links.new(keep.outputs[0], coat.inputs[1])
        nt.links.new(gloss.outputs[0], coat.inputs[2])
        fade = _new(nt, "ShaderNodeMixShader", "%s Fade %d" % (HUSK, i), x + 600, y - 200 - 200 * i)
        nt.links.new(alpha, fade.inputs[0])
        nt.links.new(clear.outputs[0], fade.inputs[1])
        nt.links.new(coat.outputs[0], fade.inputs[2])
        nt.links.new(fade.outputs[0], mix.inputs[2])
    if bpy.app.version < (4, 2, 0) and mat.blend_method == "OPAQUE":  # legacy EEVEE ignores transparency
        mat[P_HUSK_BLEND] = mat.blend_method
        mat.blend_method = "HASHED"
    mat[P_HUSK] = 1


def update_husk(mat, style, color):
    """The husk's style (HUSK_STYLES), the ghost's colour, and "as it is" linked to what reaches the husk (it keeps the
    surface ahead of the edge, the undersuit ... added after it)."""
    nt = mat.node_tree
    if nt is None or not mat.get(P_HUSK):
        return
    nodes = nt.nodes
    nodes[HUSK + " Style"].outputs[0].default_value = float(HUSK_STYLES.index(style))
    nodes[HUSK + " Color"].outputs[0].default_value = tuple(color) + (1.0,)
    for node in [n for n in nodes if n.name.startswith(HUSK + " Mix ")]:
        i = node.name.rsplit(" ", 1)[1]
        keep = nodes.get("%s Keep %s" % (HUSK, i))
        through = node.inputs[1]
        if keep is None:
            continue
        for link in list(keep.inputs[2].links):
            nt.links.remove(link)
        if through.links:
            nt.links.new(through.links[0].from_socket, keep.inputs[2])


def remove_husk(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_HUSK):
        return
    _unsplice(nt, HUSK + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(HUSK)]:
        nt.nodes.remove(node)
    if P_HUSK_BLEND in mat:
        mat.blend_method = mat[P_HUSK_BLEND]
        del mat[P_HUSK_BLEND]
    del mat[P_HUSK]


# --------------------------------------------------------------------------- the world change (domain.py)

DOMAIN_MATERIAL = "MMD Disperse World"  # + " Sky / Floor / Props / Rim " + the style
DOMAIN_STYLES = ("VOID", "CRIMSON", "FLOWERS", "WATER", "STAGE", "DREAM")
# the rim of the window onto each world, and its floor's glowing front
DOMAIN_ACCENTS = {"VOID": (0.45, 0.65, 1.0), "CRIMSON": (1.0, 0.3, 0.05), "FLOWERS": (1.0, 0.6, 0.8),
                  "WATER": (0.75, 0.92, 1.0), "STAGE": (0.85, 0.45, 1.0), "DREAM": (1.0, 0.12, 0.2)}


class _Nodes:
    """A small helper for the shader graphs of the world change (every node gets a name of its own)."""

    def __init__(self, nt):
        self.nt = nt
        self.count = 0

    def node(self, idname, x, y, **props):
        self.count += 1
        return _new(self.nt, idname, "%s %d" % (idname[10:], self.count), x, y, **props)

    def feed(self, socket, value):
        if value is None:
            return
        if isinstance(value, tuple) and len(value) == 3 and socket.type == "RGBA":
            value = value + (1.0,)
        _feed(self.nt, socket, value)

    def math(self, op, a, b=None, c=None, x=0, y=0, clamp=False):
        n = self.node("ShaderNodeMath", x, y, operation=op, use_clamp=clamp)
        for sock, value in zip(n.inputs, (a, b, c)):
            self.feed(sock, value)
        return n.outputs[0]

    def vmath(self, op, a, b=None, scale=None, x=0, y=0):
        n = self.node("ShaderNodeVectorMath", x, y, operation=op)
        self.feed(n.inputs[0], a)
        self.feed(n.inputs[1], b)
        if scale is not None:
            self.feed(n.inputs[3], scale)
        return n.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else "Vector"]

    def attribute(self, name, x, y, kind="GEOMETRY"):
        return self.node("ShaderNodeAttribute", x, y, attribute_type=kind, attribute_name=name)

    def split(self, vector, x, y):
        n = self.node("ShaderNodeSeparateXYZ", x, y)
        self.feed(n.inputs[0], vector)
        return n.outputs[0], n.outputs[1], n.outputs[2]

    def combine(self, a, b, c, x, y):
        n = self.node("ShaderNodeCombineXYZ", x, y)
        for sock, value in zip(n.inputs, (a, b, c)):
            self.feed(sock, value)
        return n.outputs[0]

    def lerp(self, a, b, fac, x, y):
        self.count += 1
        return _lerp(self.nt, a, b, fac, "Lerp %d" % self.count, x, y)

    def scaled(self, color, fac, x, y):
        return self.vmath("SCALE", color, scale=fac, x=x, y=y)

    def add(self, a, b, x, y):
        return self.vmath("ADD", a, b, x=x, y=y)

    def ramp(self, fac, stops, x, y, constant=False):
        n = self.node("ShaderNodeValToRGB", x, y)
        n.color_ramp.interpolation = "CONSTANT" if constant else "LINEAR"
        _ramp_stops(n, [(p, tuple(c) + (1.0,) if len(c) == 3 else c) for p, c in stops])
        self.feed(n.inputs[0], fac)
        return n.outputs[0]

    def noise(self, vector, scale, detail, x, y, w=None):
        n = self.node("ShaderNodeTexNoise", x, y, noise_dimensions="4D" if w is not None else "3D")
        self.feed(n.inputs["Vector"], vector)
        if w is not None:
            self.feed(n.inputs["W"], w)
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        return n.outputs["Fac"]

    def voronoi(self, vector, scale, x, y, feature="F1", dims="3D"):
        n = self.node("ShaderNodeTexVoronoi", x, y, voronoi_dimensions=dims, feature=feature)
        self.feed(n.inputs["Vector"], vector)
        self.feed(n.inputs["Scale"], scale)
        return n

    def smooth(self, value, low, high, x, y):
        n = self.node("ShaderNodeMapRange", x, y, interpolation_type="SMOOTHSTEP")
        for sock, v in zip(n.inputs, (value, low, high, 0.0, 1.0)):
            self.feed(sock, v)
        return n.outputs[0]

    def emission(self, color, strength, x, y):
        n = self.node("ShaderNodeEmission", x, y)
        self.feed(n.inputs["Color"], color)
        self.feed(n.inputs["Strength"], strength)
        return n.outputs[0]

    def principled(self, x, y, color=None, roughness=0.5, metallic=0.0, emission=None, strength=1.0, normal=None):
        n = self.node("ShaderNodeBsdfPrincipled", x, y)
        if isinstance(color, bpy.types.NodeSocket):
            self.feed(n.inputs["Base Color"], color)
        elif color is not None:
            n.inputs["Base Color"].default_value = tuple(color) + (1.0,)
        self.feed(n.inputs["Roughness"], roughness)
        self.feed(n.inputs["Metallic"], metallic)
        if emission is not None:
            sock = n.inputs.get("Emission Color") or n.inputs.get("Emission")
            if isinstance(emission, bpy.types.NodeSocket):
                self.feed(sock, emission)
            else:
                sock.default_value = tuple(emission) + (1.0,)
            self.feed(n.inputs["Emission Strength"], strength)
        if normal is not None:
            self.feed(n.inputs["Normal"], normal)
        return n.outputs[0]

    def mix_shader(self, fac, a, b, x, y):
        n = self.node("ShaderNodeMixShader", x, y)
        self.feed(n.inputs[0], fac)
        self.feed(n.inputs[1], a)
        self.feed(n.inputs[2], b)
        return n.outputs[0]


def _star_field(s, vector, scale, density, size, bright, frame, x, y):
    """Twinkling stars: a few of the cells of a Voronoi pattern of `vector`, a soft dot at each."""
    cells = s.voronoi(vector, scale, x, y)
    cr, cg, _cb = s.split(cells.outputs["Color"], x + 200, y - 200)
    picked = s.math("GREATER_THAN", cr, 1.0 - density, x=x + 400, y=y - 200)
    dot = s.math("POWER", s.math("SUBTRACT", 1.0, s.math("DIVIDE", cells.outputs["Distance"], size, x=x + 200, y=y,
                                                         clamp=True), x=x + 400, y=y), 3.0, x=x + 600, y=y)
    twinkle = s.math("MULTIPLY_ADD", s.math("SINE", s.math("MULTIPLY_ADD", frame, 0.15, s.math(
        "MULTIPLY", cg, 6.283, x=x + 400, y=y - 400), x=x + 600, y=y - 400), x=x + 800, y=y - 400), 0.35, 0.65,
                       x=x + 1000, y=y - 400)
    return s.math("MULTIPLY", s.math("MULTIPLY", dot, picked, x=x + 800, y=y), s.math("MULTIPLY", twinkle, bright,
                                                                                       x=x + 1200, y=y - 400),
                  x=x + 1400, y=y)


def _sky_color(s, style, d, frame, x, y):
    """The colour of the sky of `style` in the direction `d` (from the centre) at `frame`."""
    dx, dy, dz = s.split(d, x, y - 600)
    up = s.math("MULTIPLY_ADD", dz, 0.5, 0.5, x=x + 200, y=y - 600)  # 0 straight down .. 1 straight up
    if style == "VOID":
        stars = s.math("ADD", _star_field(s, d, 45.0, 0.35, 0.09, 4.0, frame, x, y),
                       _star_field(s, d, 140.0, 0.5, 0.1, 1.5, frame, x, y - 800), x=x + 1600, y=y)
        haze = s.noise(d, 1.6, 6.0, x, y - 1600, w=s.math("MULTIPLY", frame, 0.002, x=x - 200, y=y - 1700))
        nebula = s.ramp(haze, ((0.45, (0.0, 0.0, 0.0)), (0.6, (0.12, 0.02, 0.25)), (0.72, (0.03, 0.12, 0.45)),
                               (0.85, (0.1, 0.5, 0.8))), x + 200, y - 1600)
        twist = s.math("SUBTRACT", dz, s.math("MULTIPLY", s.math("SINE", s.math("ARCTAN2", dy, dx, x=x + 400,
                                                                                y=y - 2000), x=x + 600, y=y - 2000),
                                               0.25, x=x + 800, y=y - 2000), x=x + 1000, y=y - 2000)
        band = s.math("POWER", s.math("SUBTRACT", 1.0, s.math("DIVIDE", s.math("ABSOLUTE", twist, x=x + 1200,
                                                                               y=y - 2000), 0.18, x=x + 1400,
                                                              y=y - 2000, clamp=True), x=x + 1600, y=y - 2000), 2.0,
                       x=x + 1800, y=y - 2000)
        milky = s.scaled((0.35, 0.4, 0.6), s.math("MULTIPLY", band, s.math("MULTIPLY_ADD", haze, 0.6, 0.4, x=x + 1800,
                                                                             y=y - 2200), x=x + 2000, y=y - 2100),
                         x + 2200, y - 2000)
        color = s.add(s.add((0.002, 0.003, 0.012), s.scaled(nebula, 0.8, x + 2200, y - 1600), x + 2400, y - 1600),
                      milky, x + 2600, y - 1800)
        return s.add(color, s.combine(stars, stars, stars, x + 2400, y), x + 2800, y - 600)
    if style == "DREAM":  # a violet night and a great red moon, gouged and its rim twisting (Kamen Rider Zeztz)
        grad = s.ramp(up, ((0.45, (0.1, 0.01, 0.04)), (0.55, (0.07, 0.01, 0.09)), (0.8, (0.02, 0.0, 0.05)),
                           (1.0, (0.004, 0.0, 0.014))), x + 400, y)
        stars = _star_field(s, d, 90.0, 0.4, 0.09, 2.0, frame, x, y - 300)
        moon = s.node("ShaderNodeCombineXYZ", x, y - 900)
        moon.name = moon.label = "World Sun"  # (pointed behind the dancer and up, like the crimson world's sun)
        moon.inputs[1].default_value = 0.85
        moon.inputs[2].default_value = 0.5
        toward = s.vmath("NORMALIZE", moon.outputs[0], x=x + 200, y=y - 900)
        wobble = s.noise(d, 7.0, 3.0, x + 200, y - 1100, w=s.math("MULTIPLY", frame, 0.01, x=x, y=y - 1200))
        c = s.math("ADD", s.vmath("DOT_PRODUCT", d, toward, x=x + 400, y=y - 900),
                   s.math("MULTIPLY", s.math("SUBTRACT", wobble, 0.5, x=x + 400, y=y - 1100), 0.006, x=x + 600,
                          y=y - 1100), x=x + 800, y=y - 950)
        disk = s.smooth(c, 0.9925, 0.9930, x + 1000, y - 900)  # (about seven degrees across)
        # the gouge: a smaller disc to its upper side, its edge ragged, glowing where it bites into the moon
        side = s.vmath("NORMALIZE", s.vmath("CROSS_PRODUCT", toward, (0.0, 0.0, 1.0), x=x + 400, y=y - 1300),
                       x=x + 600, y=y - 1300)
        bitten = s.vmath("NORMALIZE", s.vmath("ADD", toward, s.vmath("ADD", s.vmath("SCALE", side, scale=0.075,
                                                                                    x=x + 800, y=y - 1300),
                                                                     (0.0, 0.0, 0.05), x=x + 1000, y=y - 1300),
                                              x=x + 1200, y=y - 1300), x=x + 1400, y=y - 1300)
        rag = s.math("MULTIPLY", s.math("SUBTRACT", s.noise(d, 90.0, 4.0, x + 1200, y - 1500), 0.5, x=x + 1400,
                                        y=y - 1500), 0.0016, x=x + 1600, y=y - 1500)
        cb = s.math("ADD", s.vmath("DOT_PRODUCT", d, bitten, x=x + 1600, y=y - 1300), rag, x=x + 1800, y=y - 1350)
        bite = s.smooth(cb, 0.9964, 0.9968, x + 2000, y - 1300)
        lava = s.math("MULTIPLY", s.math("SUBTRACT", s.smooth(cb, 0.9955, 0.9964, x + 2000, y - 1500), bite,
                                         x=x + 2200, y=y - 1500), disk, x=x + 2400, y=y - 1450)
        body = s.math("MULTIPLY", disk, s.math("SUBTRACT", 1.0, bite, x=x + 2200, y=y - 1300), x=x + 2400, y=y - 1250)
        craters = s.ramp(s.noise(d, 160.0, 5.0, x + 800, y - 1700), ((0.35, (0.18, 0.005, 0.01)),
                                                                      (0.55, (0.7, 0.04, 0.03)),
                                                                      (0.75, (1.0, 0.16, 0.06))), x + 1000, y - 1700)
        halo = s.math("SUBTRACT", s.smooth(c, 0.975, 0.9930, x + 1000, y - 1900), disk, x=x + 1200, y=y - 1900)
        color = s.add(s.scaled(grad, s.math("SUBTRACT", 1.0, disk, x=x + 1200, y=y - 900), x + 1400, y),
                      s.combine(stars, stars, stars, x + 1400, y - 300), x + 1600, y - 100)
        color = s.add(color, s.scaled(craters, s.math("MULTIPLY", body, 2.5, x=x + 1600, y=y - 1100), x + 1800,
                                      y - 1200), x + 2000, y - 400)
        color = s.add(color, s.scaled((3.0, 0.5, 0.1), lava, x + 2600, y - 1450), x + 2800, y - 500)
        return s.add(color, s.scaled((1.4, 0.06, 0.1), s.math("POWER", s.math("MAXIMUM", halo, 0.0, x=x + 1400,
                                                                               y=y - 2000), 1.6, x=x + 1600,
                                                              y=y - 2000), x + 1800, y - 2000), x + 3000, y - 600)
    if style == "CRIMSON":
        grad = s.ramp(up, ((0.45, (0.85, 0.12, 0.03)), (0.52, (0.5, 0.05, 0.02)), (0.68, (0.12, 0.01, 0.01)),
                           (0.9, (0.02, 0.0, 0.0))), x + 400, y)
        clouds = s.smooth(s.noise(d, 2.2, 8.0, x, y - 400, w=s.math("MULTIPLY", frame, 0.004, x=x - 200,
                                                                     y=y - 500)), 0.45, 0.7, x + 200, y - 400)
        color = s.scaled(grad, s.math("SUBTRACT", 1.0, s.math("MULTIPLY", clouds, 0.75, x=x + 400, y=y - 400),
                                      x=x + 600, y=y - 400), x + 800, y)
        sun = s.node("ShaderNodeCombineXYZ", x, y - 900)
        sun.name = sun.label = "World Sun"
        sun.inputs[1].default_value = 0.85
        sun.inputs[2].default_value = 0.5
        c = s.vmath("DOT_PRODUCT", d, s.vmath("NORMALIZE", sun.outputs[0], x=x + 200, y=y - 900), x=x + 400, y=y - 900)
        disk = s.smooth(c, 0.9800, 0.9815, x + 600, y - 900)
        corona = s.math("SUBTRACT", s.smooth(c, 0.962, 0.9815, x + 600, y - 1100), disk, x=x + 800, y=y - 1000)
        color = s.scaled(color, s.math("SUBTRACT", 1.0, disk, x=x + 1000, y=y - 900), x + 1200, y)
        return s.add(color, s.scaled((2.0, 0.55, 0.12), s.math("POWER", corona, 1.5, x=x + 1000, y=y - 1100),
                                     x + 1200, y - 1100), x + 1400, y)
    if style == "FLOWERS":
        grad = s.ramp(up, ((0.45, (0.55, 0.22, 0.32)), (0.52, (0.5, 0.3, 0.42)), (0.7, (0.2, 0.28, 0.55)),
                           (1.0, (0.08, 0.16, 0.45))), x + 400, y)
        clouds = s.smooth(s.noise(d, 2.5, 5.0, x, y - 400, w=s.math("MULTIPLY", frame, 0.001, x=x - 200, y=y - 500)),
                          0.5, 0.66, x + 200, y - 400)
        return s.lerp(grad, (0.75, 0.62, 0.68), s.math("MULTIPLY", clouds, 0.7, x=x + 400, y=y - 400), x + 800, y)
    if style == "WATER":
        grad = s.ramp(up, ((0.45, (0.3, 0.45, 0.7)), (0.52, (0.2, 0.36, 0.68)), (0.75, (0.04, 0.14, 0.5)),
                           (1.0, (0.01, 0.06, 0.32))), x + 400, y)
        clouds = s.smooth(s.noise(d, 2.0, 6.0, x, y - 400, w=s.math("MULTIPLY", frame, 0.0015, x=x - 200,
                                                                     y=y - 500)), 0.5, 0.62, x + 200, y - 400)
        above = s.smooth(dz, -0.15, 0.0, x + 200, y - 600)
        return s.lerp(grad, (0.9, 0.92, 0.95), s.math("MULTIPLY", s.math("MULTIPLY", clouds, above, x=x + 400,
                                                                          y=y - 500), 0.9, x=x + 600, y=y - 500),
                      x + 800, y)
    # STAGE: a dark hall, a crowd of light sticks waving round the horizon
    haze = s.ramp(up, ((0.45, (0.02, 0.015, 0.04)), (0.6, (0.006, 0.005, 0.012)), (1.0, (0.0, 0.0, 0.0))), x + 400, y)
    cells = s.voronoi(d, 320.0, x, y - 400)
    cr, _cg, _cb = s.split(cells.outputs["Color"], x + 200, y - 600)
    dot = s.math("SUBTRACT", 1.0, s.smooth(cells.outputs["Distance"], 0.06, 0.2, x + 200, y - 400), x=x + 400,
                 y=y - 400)
    wave = s.math("MULTIPLY_ADD", s.math("SINE", s.math("MULTIPLY_ADD", frame, 0.3, s.math("MULTIPLY", cr, 6.283,
                                                                                           x=x + 200, y=y - 800),
                                                        x=x + 400, y=y - 800), x=x + 600, y=y - 800), 0.5, 0.5,
                  x=x + 800, y=y - 800)
    band = s.math("MULTIPLY", s.smooth(up, 0.38, 0.4, x + 400, y - 1000),
                  s.math("SUBTRACT", 1.0, s.smooth(up, 0.44, 0.46, x + 400, y - 1150), x=x + 600, y=y - 1100),
                  x=x + 800, y=y - 1000)
    tint = s.ramp(cr, ((0.0, (1.0, 0.25, 0.6)), (0.34, (0.25, 0.85, 1.0)), (0.67, (1.0, 0.85, 0.3))), x + 600, y - 600,
                  constant=True)
    sticks = s.scaled(tint, s.math("MULTIPLY", s.math("MULTIPLY", dot, band, x=x + 1000, y=y - 900),
                                   s.math("MULTIPLY_ADD", wave, 2.0, 1.0, x=x + 1000, y=y - 1050), x=x + 1200,
                                   y=y - 950), x + 1400, y - 600)
    return s.add(haze, sticks, x + 1600, y)


def _floor_shader(s, style, g, frame, opened, accent, x, y):
    """The floor of `style` at `g` (ATTR_GROUND: x, y from the centre and the floor's radius now, in Reach), with a
    glowing line at its front while it spreads."""
    gx, gy, gr = s.split(g, x, y)
    flat = s.combine(gx, gy, 0.0, x + 200, y)
    rr = s.vmath("LENGTH", flat, x=x + 400, y=y)
    front = s.math("SUBTRACT", 1.0, s.smooth(s.math("ABSOLUTE", s.math("SUBTRACT", rr, gr, x=x + 600, y=y - 200),
                                                    x=x + 800, y=y - 200), 0.0, 0.012, x + 1000, y - 200),
                   x=x + 1200, y=y - 200)
    front = s.math("MULTIPLY", front, s.math("SUBTRACT", 1.0, opened, x=x + 1000, y=y - 400), x=x + 1400, y=y - 300)
    glow = s.scaled(accent, s.math("MULTIPLY", front, 4.0, x=x + 1600, y=y - 300), x + 1800, y - 300)
    if style == "VOID":
        stars = _star_field(s, s.vmath("SCALE", flat, scale=1.0, x=x + 600, y=y - 600), 400.0, 0.25, 0.12, 2.0, frame,
                            x + 800, y - 600)
        light = s.add(glow, s.combine(stars, stars, stars, x + 2400, y - 600), x + 2600, y - 400)
        return s.principled(x + 2800, y, (0.004, 0.004, 0.008), 0.08, emission=light)
    if style == "CRIMSON":
        cracks = s.voronoi(flat, 35.0, x + 600, y - 600, feature="DISTANCE_TO_EDGE")
        crack = s.math("SUBTRACT", 1.0, s.smooth(cracks.outputs["Distance"], 0.0, 0.035, x + 800, y - 600), x=x + 1000,
                       y=y - 600)
        burn = s.add(glow, s.scaled((1.0, 0.3, 0.05), s.math("MULTIPLY", crack, 4.0, x=x + 1200, y=y - 700),
                                    x + 1400, y - 600), x + 1600, y - 500)
        return s.principled(x + 2800, y, (0.08, 0.012, 0.008), 0.85, emission=burn)
    if style == "DREAM":  # a black mirror, a few dim stars in it and patches of red mist
        stars = _star_field(s, flat, 300.0, 0.2, 0.12, 1.0, frame, x + 800, y - 600)
        mist = s.math("MULTIPLY", s.smooth(s.noise(flat, 6.0, 4.0, x + 800, y - 900), 0.45, 0.8, x + 1000, y - 900), 0.3,
                      x=x + 1200, y=y - 900)
        light = s.add(s.add(glow, s.scaled((0.35, 0.2, 0.6), stars, x + 1400, y - 600), x + 1600, y - 500),
                      s.scaled((0.7, 0.03, 0.08), mist, x + 1400, y - 900), x + 1800, y - 600)
        return s.principled(x + 2800, y, (0.003, 0.0, 0.006), 0.06, emission=light)
    if style == "FLOWERS":
        cells = s.voronoi(flat, 70.0, x + 600, y - 600)
        cr, _cg, _cb = s.split(cells.outputs["Color"], x + 800, y - 800)
        dot = s.math("SUBTRACT", 1.0, s.smooth(cells.outputs["Distance"], 0.25, 0.4, x + 800, y - 600), x=x + 1000,
                     y=y - 600)
        petal = s.ramp(cr, ((0.0, (1.0, 0.45, 0.65)), (0.45, (1.0, 0.95, 0.95)), (0.8, (1.0, 0.88, 0.45))),
                       x + 1000, y - 800, constant=True)
        grass = s.lerp((0.03, 0.1, 0.025), (0.07, 0.18, 0.04), s.noise(flat, 40.0, 3.0, x + 800, y - 1100), x + 1000,
                       y - 1100)
        color = s.lerp(grass, petal, dot, x + 1400, y - 900)
        return s.principled(x + 2800, y, color, 0.8, emission=s.add(s.scaled(color, 0.15, x + 1600, y - 900), glow,
                                                                    x + 1800, y - 700))
    if style == "WATER":
        ripple = s.math("SINE", s.math("SUBTRACT", s.math("MULTIPLY", rr, 400.0, x=x + 600, y=y - 600),
                                       s.math("MULTIPLY", frame, 0.35, x=x + 600, y=y - 750), x=x + 800, y=y - 650),
                        x=x + 1000, y=y - 650)
        fade = s.math("SUBTRACT", 1.0, s.smooth(rr, 0.0, 0.35, x + 1000, y - 850), x=x + 1200, y=y - 850)
        bump = s.node("ShaderNodeBump", x + 1600, y - 700)
        bump.inputs["Strength"].default_value = 0.25
        s.feed(bump.inputs["Height"], s.math("MULTIPLY", ripple, fade, x=x + 1400, y=y - 700))
        sheen = s.node("ShaderNodeLayerWeight", x + 1600, y - 1000)
        sheen.inputs["Blend"].default_value = 0.35
        sky = s.lerp((0.02, 0.07, 0.22), (0.25, 0.4, 0.7), sheen.outputs["Fresnel"], x + 1800, y - 1000)
        return s.principled(x + 2800, y, (0.004, 0.012, 0.03), 0.02, emission=s.add(s.scaled(sky, 0.35, x + 2000,
                                                                                               y - 1000),
                                                                                      glow, x + 2200, y - 800),
                            normal=bump.outputs["Normal"])
    # STAGE: a black stage with a sheen (rough enough that the scene's own world, a studio HDRI say, does not glare
    # in it seen from high up), a pool of light under the spotlight, following the dancer (ATTR_AXIS: its middle from
    # the centre and its radius, in Reach)
    sx, sy, sr = s.split(s.attribute(ATTR_AXIS, x + 200, y - 900).outputs["Vector"], x + 400, y - 900)
    off = s.vmath("LENGTH", s.vmath("SUBTRACT", flat, s.combine(sx, sy, 0.0, x + 600, y - 900), x=x + 800, y=y - 800),
                  x=x + 1000, y=y - 800)
    pool = s.math("SUBTRACT", 1.0, s.smooth(off, s.math("MULTIPLY", sr, 0.45, x=x + 600, y=y - 1100),
                                            s.math("MULTIPLY", sr, 1.3, x=x + 600, y=y - 1250), x + 1200, y - 800),
                  x=x + 1400, y=y - 800)
    light = s.add(glow, s.scaled((1.0, 0.85, 0.6), s.math("MULTIPLY", pool, 1.5, x=x + 1000, y=y - 700), x + 1200,
                                 y - 600), x + 1400, y - 500)
    return s.principled(x + 2800, y, (0.006, 0.006, 0.008), 0.4, emission=light)


def _prop_shader(s, style, out, x, y):
    """What the props of `style` are made of (feathers have their own); returns True when it is see-through."""
    if style in ("VOID", "DREAM"):  # crystals of light (red in the dream)
        facing = s.node("ShaderNodeLayerWeight", x, y - 300)
        facing.inputs["Blend"].default_value = 0.4
        shader = s.principled(x + 400, y, (0.05, 0.08, 0.15) if style == "VOID" else (0.15, 0.02, 0.03), 0.1,
                              emission=(0.5, 0.8, 1.0) if style == "VOID" else (1.0, 0.12, 0.16),
                              strength=s.math("MULTIPLY_ADD", facing.outputs["Facing"], 4.0, 1.0, x=x + 200,
                                              y=y - 300))
    elif style == "CRIMSON":  # swords
        shader = s.principled(x + 400, y, (0.3, 0.27, 0.27), 0.28, metallic=1.0)
    elif style == "FLOWERS":  # petals by the flower, a yellow heart
        info = s.node("ShaderNodeObjectInfo", x, y)
        petal = s.ramp(info.outputs["Random"], ((0.0, (1.0, 0.42, 0.62)), (0.45, (1.0, 0.95, 0.96)),
                                                (0.8, (0.9, 0.55, 1.0))), x + 200, y, constant=True)
        coords = s.node("ShaderNodeTexCoord", x, y - 300)
        _cx, _cy, cz = s.split(coords.outputs["Object"], x + 200, y - 300)
        color = s.lerp(petal, (1.0, 0.85, 0.2), s.math("GREATER_THAN", cz, 0.01, x=x + 400, y=y - 300), x + 600, y)
        shader = s.principled(x + 800, y, color, 0.6, emission=color, strength=0.25)
    else:  # STAGE: beams of light, fading up their length and to their sides, and the spotlight round the dancer
        # (ATTR_EDGE 1 on its instance, a little dimmer); all of it glows only beyond the dancer, so it never veils her
        coords = s.node("ShaderNodeTexCoord", x, y)
        _gx, _gy, gz = s.split(coords.outputs["Generated"], x + 200, y)
        facing = s.node("ShaderNodeLayerWeight", x, y - 300)
        facing.inputs["Blend"].default_value = 0.5
        spot = s.attribute(ATTR_EDGE, x - 200, y - 600, kind="INSTANCER").outputs["Fac"]
        side = s.math("POWER", s.math("SUBTRACT", 1.0, facing.outputs["Facing"], x=x + 400, y=y - 300), 2.0, x=x + 600,
                      y=y - 300)
        # (far: farther from the camera, level, than where the dancer is now (ATTR_AXIS, the spotlight follows her),
        # so neither the spotlight's near wall nor a beam comes between them, not even when the camera is inside the
        # cone: a close-up riding on the head)
        geometry = s.node("ShaderNodeNewGeometry", x - 600, y - 800)
        view = s.node("ShaderNodeCameraData", x - 600, y - 1100)
        where = geometry.outputs["Position"]
        camera = s.vmath("ADD", where, s.vmath("SCALE", geometry.outputs["Incoming"], scale=view.outputs["View Distance"],
                                               x=x - 400, y=y - 950), x=x - 200, y=y - 900)
        axis = s.attribute(ATTR_AXIS, x - 600, y - 1300, kind="INSTANCER").outputs["Vector"]
        level = (1.0, 1.0, 0.0)
        to_wall = s.vmath("LENGTH", s.vmath("MULTIPLY", s.vmath("SUBTRACT", where, camera, x=x, y=y - 850), level,
                                            x=x + 200, y=y - 850), x=x + 400, y=y - 850)
        to_axis = s.vmath("LENGTH", s.vmath("MULTIPLY", s.vmath("SUBTRACT", axis, camera, x=x, y=y - 1100), level,
                                            x=x + 200, y=y - 1100), x=x + 400, y=y - 1100)
        far = s.smooth(to_wall, to_axis, s.math("MULTIPLY", to_axis, 1.05, x=x + 400, y=y - 1250), x + 600, y - 950)
        profile = s.math("MULTIPLY", s.math("MULTIPLY", side, far, x=x + 800, y=y - 800),
                         s.math("MULTIPLY_ADD", spot, -0.2, 1.0, x=x + 600, y=y - 650), x=x + 1000, y=y - 450)
        # (fading in from its tip too: the tips of beams seen one behind the other add up to a glaring spot)
        amount = s.math("MULTIPLY", s.math("POWER", s.math("SUBTRACT", 1.0, gz, x=x + 400, y=y), 1.5, x=x + 600, y=y),
                        s.math("MULTIPLY", profile, s.smooth(gz, 0.0, 0.06, x + 600, y + 200), x=x + 800, y=y + 200),
                        x=x + 1000, y=y)
        add = s.node("ShaderNodeAddShader", x + 1200, y)
        s.feed(add.inputs[0], s.emission((0.75, 0.85, 1.0), s.math("MULTIPLY", amount, 4.0, x=x + 1000, y=y),
                                         x + 1000, y + 200))
        s.feed(add.inputs[1], s.node("ShaderNodeBsdfTransparent", x + 1000, y - 200).outputs[0])
        s.nt.links.new(add.outputs[0], out.inputs["Surface"])
        return True
    s.nt.links.new(shader, out.inputs["Surface"])
    return False


def ensure_domain_materials(style):
    """{"sky", "floor", "props", "rim"}: the materials of the world change of `style`, made the first time."""
    title = style.title()
    made = {}
    for key in ("sky", "floor", "props", "rim"):
        name = "%s %s %s" % (DOMAIN_MATERIAL, key.title(), title)
        mat, nt, out = _fresh(name)
        if mat is None:
            made[key] = bpy.data.materials[name]
            continue
        s = _Nodes(nt)
        frame_state = s.attribute(ATTR_DOMAIN, -2400, 600).outputs["Vector"]
        opened, _closed, frame = s.split(frame_state, -2200, 600)
        accent = DOMAIN_ACCENTS[style]
        if key == "sky":
            # emission only; seen from outside only the far inner wall (EEVEE culls the back faces, Cycles needs the
            # mix). The direction is kept at the corners and runs straight across the faces: made whole again, it is
            # the true direction from the centre (the sun's and the moon's rims round, not cornered)
            way = s.vmath("NORMALIZE", s.attribute(ATTR_DIR, -2600, 0).outputs["Vector"], x=-2400, y=0)
            color = _sky_color(s, style, way, frame, -2200, 0)
            geometry = s.node("ShaderNodeNewGeometry", 1200, 300)
            shader = s.mix_shader(geometry.outputs["Backfacing"], s.emission(color, 1.0, 1200, 0),
                                  s.node("ShaderNodeBsdfTransparent", 1200, -200).outputs[0], 1500, 0)
            nt.links.new(shader, out.inputs["Surface"])
            mat.use_backface_culling = True
        elif key == "floor":
            shader = _floor_shader(s, style, s.attribute(ATTR_GROUND, -2400, 0).outputs["Vector"], frame, opened,
                                   accent, -2200, 0)
            nt.links.new(shader, out.inputs["Surface"])
        elif key == "props":
            if _prop_shader(s, style, out, -1200, 0):
                _blended(mat)
        else:  # the window's rim: brightest towards the outline, see-through elsewhere, only from outside
            facing = s.node("ShaderNodeLayerWeight", -800, 0)
            facing.inputs["Blend"].default_value = 0.3
            edge = s.math("POWER", facing.outputs["Facing"], 3.0, x=-600, y=0)
            add = s.node("ShaderNodeAddShader", 600, 0)
            s.feed(add.inputs[0], s.emission(accent, s.math("MULTIPLY", edge, 6.0, x=-400, y=0), 200, 200))
            s.feed(add.inputs[1], s.node("ShaderNodeBsdfTransparent", 200, -200).outputs[0])
            nt.links.new(add.outputs[0], out.inputs["Surface"])
            mat.use_backface_culling = True
            _blended(mat)
        _no_shadow(mat)
        mat.diffuse_color = tuple(accent) + (1.0,)
        made[key] = mat
    return made


def update_domain_materials(style, sun):
    """Point the crimson sky's dark sun the way of the world vector `sun` (from the centre)."""
    mat = bpy.data.materials.get("%s Sky %s" % (DOMAIN_MATERIAL, style.title()))
    node = mat.node_tree.nodes.get("World Sun") if mat is not None and mat.node_tree else None
    if node is not None:
        for i in range(3):
            node.inputs[i].default_value = sun[i]


def ensure_stand_material():
    """The figurine's stand: clear acrylic, a faint blue, catching the light towards its rim."""
    mat, nt, out = _fresh(STAND_MATERIAL)
    if mat is None:
        return bpy.data.materials[STAND_MATERIAL]
    s = _Nodes(nt)
    facing = s.node("ShaderNodeLayerWeight", -800, 0)
    facing.inputs["Blend"].default_value = 0.2
    gloss = s.node("ShaderNodeBsdfGlossy", -400, 200)
    _set_input(gloss, ("Roughness",), 0.04)
    rim = s.emission((0.7, 0.85, 1.0), s.math("MULTIPLY", facing.outputs["Facing"], 0.6, x=-600, y=-200), -400, -200)
    add = s.node("ShaderNodeAddShader", -200, 0)
    s.feed(add.inputs[0], gloss.outputs[0])
    s.feed(add.inputs[1], rim)
    shader = s.mix_shader(s.math("MULTIPLY_ADD", facing.outputs["Fresnel"], 0.5, 0.15, x=-400, y=-400),
                          s.node("ShaderNodeBsdfTransparent", -200, -300).outputs[0], add.outputs[0], 0, 0)
    nt.links.new(shader, out.inputs["Surface"])
    _blended(mat)
    mat.diffuse_color = (0.8, 0.9, 1.0, 0.3)
    return mat


TOON_CARD_MATERIAL = "MMD Disperse Toon Card"


def ensure_toon_card_material():
    """The card the dancer turns over on (cartoon physics, ATTR_CARD across it): a violet field, deeper towards its
    edges, a gold frame and an inner line, a gold ring with a four-pointed star in the middle and sparkles; the same
    on both sides, glowing a little."""
    mat, nt, out = _fresh(TOON_CARD_MATERIAL)
    if mat is None:
        return bpy.data.materials[TOON_CARD_MATERIAL]
    s = _Nodes(nt)
    u, v, _w = s.split(s.attribute(ATTR_CARD, -2400, 0).outputs["Vector"], -2200, 0)
    # across the card in its own units (0.62 wide, 1.15 tall)
    ax = s.math("MULTIPLY", s.math("SUBTRACT", u, 0.5, x=-2000, y=100), 0.62, x=-1800, y=100)
    ay = s.math("MULTIPLY", s.math("SUBTRACT", v, 0.5, x=-2000, y=-100), 1.15, x=-1800, y=-100)
    to_edge = s.math("MINIMUM", s.math("SUBTRACT", 0.31, s.math("ABSOLUTE", ax, x=-1600, y=200), x=-1400, y=200),
                     s.math("SUBTRACT", 0.575, s.math("ABSOLUTE", ay, x=-1600, y=0), x=-1400, y=0), x=-1200, y=100)
    frame = s.math("ADD", s.math("LESS_THAN", to_edge, 0.022, x=-1000, y=300),
                   s.math("MULTIPLY", s.math("GREATER_THAN", to_edge, 0.036, x=-1000, y=150),
                          s.math("LESS_THAN", to_edge, 0.042, x=-1000, y=0), x=-800, y=100), x=-600, y=200)
    r = s.math("SQRT", s.math("ADD", s.math("MULTIPLY", ax, ax, x=-1400, y=-300), s.math("MULTIPLY", ay, ay, x=-1400,
                                                                                          y=-450), x=-1200, y=-350),
               x=-1000, y=-350)
    ring = s.math("LESS_THAN", s.math("ABSOLUTE", s.math("SUBTRACT", r, 0.17, x=-800, y=-350), x=-600, y=-350), 0.008,
                  x=-400, y=-350)
    # a four-pointed star: |x|^0.5 + |y|^0.5 < its size
    star = s.math("LESS_THAN", s.math("ADD", s.math("POWER", s.math("ABSOLUTE", ax, x=-1200, y=-600), 0.5, x=-1000,
                                                    y=-600),
                                      s.math("POWER", s.math("ABSOLUTE", ay, x=-1200, y=-750), 0.5, x=-1000, y=-750),
                                      x=-800, y=-650), 0.33, x=-600, y=-650)
    gold = s.math("MINIMUM", s.math("ADD", s.math("ADD", frame, ring, x=-400, y=100), star, x=-200, y=0), 1.0, x=0,
                  y=0)
    deep = s.smooth(r, 0.05, 0.6, -800, -900)
    field = s.lerp((0.22, 0.06, 0.4), (0.05, 0.01, 0.12), deep, -600, -900)
    sparkle = _star_field(s, s.combine(ax, ay, 0.0, -1200, -1200), 40.0, 0.3, 0.12, 1.5, 0.0, -1000, -1200)
    field = s.add(field, s.combine(sparkle, sparkle, sparkle, 400, -1200), 600, -900)
    color = s.lerp(field, (1.0, 0.72, 0.25), gold, 800, -300)
    shader = s.principled(1200, 0, color, s.math("SUBTRACT", 0.45, s.math("MULTIPLY", gold, 0.3, x=800, y=-600),
                                                 x=1000, y=-600),
                          metallic=0.0, emission=color, strength=s.math("MULTIPLY_ADD", gold, 1.2, 0.35, x=1000,
                                                                        y=-750))
    nt.links.new(shader, out.inputs["Surface"])
    mat.diffuse_color = (0.22, 0.06, 0.4, 1.0)
    return mat


def remove_domain_materials():
    for mat in [m for m in bpy.data.materials if m.name.startswith(DOMAIN_MATERIAL + " ") and m.users == 0]:
        bpy.data.materials.remove(mat)


TRAIL_MATERIAL = "MMD Disperse Ribbons"  # + " " + the style
STEP_MATERIAL = "MMD Disperse Step Glow"


def ensure_trail_material(style):
    """The dance ribbons of `style` (ATTR_TRAIL: x how far back along the ribbon, 0 at the hand .. 1, y how far it is
    shown; ATTR_ACROSS across the silk): LIGHT a line of light in the glow colour, white-hot along its middle, fading
    towards its tail; SLEEVE white silk, half see-through, its hems a little denser; SASH red silk with gold hems."""
    name = "%s %s" % (TRAIL_MATERIAL, style.title())
    mat, nt, out = _fresh(name)
    if mat is None:
        return bpy.data.materials[name]
    s = _Nodes(nt)
    along, shown, _z = s.split(s.attribute(ATTR_TRAIL, -1800, 0).outputs["Vector"], -1600, 0)
    tint = s.node("ShaderNodeRGB", -1600, 400)
    tint.name = tint.label = "MMDD_Color"
    strength = s.node("ShaderNodeValue", -1600, 600)
    strength.name = strength.label = "MMDD_Strength"
    tail = s.math("SUBTRACT", 1.0, along, x=-1400, y=0)
    if style == "LIGHT":
        facing = s.node("ShaderNodeLayerWeight", -1400, -300)
        facing.inputs["Blend"].default_value = 0.3
        core = s.math("POWER", s.math("SUBTRACT", 1.0, facing.outputs["Facing"], x=-1200, y=-300), 2.0, x=-1000,
                      y=-300)
        color = s.lerp(tint.outputs[0], (1.0, 1.0, 1.0), s.math("MULTIPLY", core, 0.7, x=-800, y=-300), -600, 300)
        fade = s.math("MULTIPLY", s.math("POWER", tail, 1.5, x=-1200, y=0), shown, x=-1000, y=0)
        level = s.math("MULTIPLY", s.math("MULTIPLY", fade, s.math("MULTIPLY_ADD", core, 0.65, 0.35, x=-800, y=-150),
                                          x=-600, y=0), strength.outputs[0], x=-400, y=0)
        add = s.node("ShaderNodeAddShader", 0, 0)
        s.feed(add.inputs[0], s.emission(color, level, -200, 200))
        s.feed(add.inputs[1], s.node("ShaderNodeBsdfTransparent", -200, -200).outputs[0])
        nt.links.new(add.outputs[0], out.inputs["Surface"])
        mat.diffuse_color = (1.0, 1.0, 1.0, 1.0)
    else:
        across = s.attribute(ATTR_ACROSS, -1800, -600).outputs["Fac"]
        hem = s.smooth(s.math("ABSOLUTE", s.math("SUBTRACT", across, 0.5, x=-1600, y=-600), x=-1400, y=-600),
                       0.36, 0.42, -1200, -600)
        if style == "SLEEVE":
            color, gold, rough = (0.9, 0.9, 0.93), None, 0.4
            glow = s.scaled((1.0, 1.0, 1.0), s.math("MULTIPLY", strength.outputs[0], 0.03, x=-800, y=600), -600, 600)
            alpha = s.math("MULTIPLY", s.math("MULTIPLY_ADD", hem, 0.3, 0.55, x=-1000, y=-500), s.math(
                "MULTIPLY", shown, s.math("SUBTRACT", 1.0, s.math("MULTIPLY", s.math("MULTIPLY", along, along, x=-1200,
                                                                                     y=-800), 0.6, x=-1000, y=-800),
                                          x=-800, y=-800), x=-600, y=-700), x=-400, y=-600)
        else:  # SASH
            gold = hem
            color = s.lerp((0.62, 0.02, 0.02), (1.0, 0.7, 0.22), hem, -1000, 300)
            rough = s.math("SUBTRACT", 0.4, s.math("MULTIPLY", hem, 0.15, x=-1000, y=100), x=-800, y=100)
            glow = s.scaled(color, s.math("MULTIPLY", strength.outputs[0], s.math("MULTIPLY_ADD", hem, 0.06, 0.03,
                                                                                    x=-1000, y=700),
                                          x=-800, y=600), -600, 600)
            alpha = s.math("MULTIPLY", shown, s.math("SUBTRACT", 1.0, s.math("MULTIPLY", s.math(
                "MULTIPLY", along, along, x=-1200, y=-800), 0.3, x=-1000, y=-800), x=-800, y=-800), x=-600, y=-700)
        bsdf = s.principled(-200, 200, color, rough, metallic=s.math("MULTIPLY", gold, 0.8, x=-400, y=500)
                            if gold is not None else 0.0, emission=glow, strength=1.0)
        sheen = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
        _set_input(sheen, ("Sheen Weight", "Sheen"), 0.6)
        nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 0, -200).outputs[0], bsdf, 200, 0),
                     out.inputs["Surface"])
        mat.diffuse_color = (0.9, 0.9, 0.93, 1.0) if style == "SLEEVE" else (0.62, 0.02, 0.02, 1.0)
    _blended(mat)
    _no_shadow(mat)
    return mat


def update_trail_material(style, color, strength):
    mat = bpy.data.materials.get("%s %s" % (TRAIL_MATERIAL, style.title()))
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Color"].outputs[0].default_value = tuple(color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = strength
    if style == "LIGHT":
        mat.diffuse_color = tuple(color) + (1.0,)


def ensure_step_material():
    """The seals and ripples underfoot: light in the glow colour, as bright as ATTR_EDGE says."""
    mat, nt, out = _fresh(STEP_MATERIAL)
    if mat is None:
        return bpy.data.materials[STEP_MATERIAL]
    s = _Nodes(nt)
    edge = s.attribute(ATTR_EDGE, -1000, -200).outputs["Fac"]
    tint = s.node("ShaderNodeRGB", -1000, 200)
    tint.name = tint.label = "MMDD_Color"
    strength = s.node("ShaderNodeValue", -1000, 400)
    strength.name = strength.label = "MMDD_Strength"
    add = s.node("ShaderNodeAddShader", 0, 0)
    s.feed(add.inputs[0], s.emission(tint.outputs[0], s.math("MULTIPLY", edge, strength.outputs[0], x=-600, y=0),
                                     -300, 200))
    s.feed(add.inputs[1], s.node("ShaderNodeBsdfTransparent", -300, -200).outputs[0])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    return mat


def update_step_material(color, strength):
    mat = bpy.data.materials.get(STEP_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    mat.node_tree.nodes["MMDD_Color"].outputs[0].default_value = tuple(color) + (1.0,)
    mat.node_tree.nodes["MMDD_Strength"].outputs[0].default_value = strength
    mat.diffuse_color = tuple(color) + (1.0,)


WATER_RING_MATERIAL = "MMD Disperse Toon Water"


def ensure_water_ring_material():
    """The front's band of toon water (ATTR_WATER: along it from its head, across it, the frame; ATTR_EDGE how much
    it shows): flat colours like an ukiyo-e print, deep blue along its lower side to pale blue along the upper, white
    lines flowing along it, a scalloped white crest of foam, a white rim; it thins out towards its tail."""
    mat, nt, out = _fresh(WATER_RING_MATERIAL)
    if mat is None:
        return bpy.data.materials[WATER_RING_MATERIAL]
    s = _Nodes(nt)
    along, across, frame = s.split(s.attribute(ATTR_WATER, -2400, 0).outputs["Vector"], -2200, 0)
    shown = s.attribute(ATTR_EDGE, -2400, -900).outputs["Fac"]
    up = s.math("MULTIPLY_ADD", across, 0.5, 0.5, x=-2000, y=0)  # 0 its lower side .. 1 the upper
    base = s.ramp(up, ((0.0, (0.004, 0.03, 0.2)), (0.3, (0.01, 0.12, 0.45)), (0.62, (0.04, 0.35, 0.75)),
                       (0.85, (0.3, 0.7, 0.95))), -1800, 300, constant=True)
    flow = s.math("SUBTRACT", s.math("MULTIPLY", along, 26.0, x=-2000, y=-300), s.math("MULTIPLY", frame, 0.3,
                                                                                      x=-2000, y=-450),
                  x=-1800, y=-350)
    wave = s.math("MULTIPLY", s.math("SINE", flow, x=-1600, y=-350), 0.12, x=-1400, y=-350)
    lines = s.math("LESS_THAN", s.math("ABSOLUTE", s.math("SINE", s.math("MULTIPLY", s.math("ADD", up, wave, x=-1200,
                                                                                         y=-350),
                                                                     15.7, x=-1000, y=-350), x=-800, y=-350),
                                       x=-600, y=-350), 0.16, x=-400, y=-350)
    lines = s.math("MULTIPLY", lines, s.math("LESS_THAN", up, 0.8, x=-600, y=-500), x=-200, y=-400)
    crest = s.math("GREATER_THAN", up, s.math("MULTIPLY_ADD", s.math("ABSOLUTE", s.math("SINE", s.math(
        "MULTIPLY", flow, 2.3, x=-1600, y=-700), x=-1400, y=-700), x=-1200, y=-700), 0.09, 0.84, x=-1000, y=-700),
                   x=-800, y=-700)
    rim = s.math("GREATER_THAN", s.math("ABSOLUTE", across, x=-1200, y=-850), 0.96, x=-1000, y=-850)
    white = s.math("MINIMUM", s.math("ADD", s.math("ADD", lines, crest, x=-200, y=-600), rim, x=0, y=-700), 1.0,
                   x=200, y=-700)
    color = s.lerp(base, (0.92, 0.97, 1.0), white, 400, 0)
    # it thins out towards its tail: the white stays longer than the blue
    thin = s.math("SUBTRACT", 1.0, s.smooth(along, 0.55, 1.0, -1200, -1100), x=-1000, y=-1100)
    alpha = s.math("MULTIPLY", s.math("MINIMUM", s.math("ADD", thin, s.math("MULTIPLY", white, 0.35, x=-800, y=-1250),
                                                        x=-600, y=-1150), 1.0, x=-400, y=-1150),
                   s.math("MINIMUM", s.math("MULTIPLY", shown, 2.0, x=-600, y=-950), 1.0, x=-400, y=-950), x=-200,
                   y=-1050)
    strength = s.node("ShaderNodeValue", 200, -400)
    strength.name = strength.label = "MMDD_Strength"
    light = s.emission(color, s.math("MULTIPLY_ADD", strength.outputs[0], 0.08, 0.6, x=400, y=-400), 600, 0)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 600, -300).outputs[0], light, 900, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = (0.04, 0.35, 0.75, 1.0)
    return mat


def update_water_ring_material(strength):
    mat = bpy.data.materials.get(WATER_RING_MATERIAL)
    if mat is not None and mat.node_tree is not None:
        mat.node_tree.nodes["MMDD_Strength"].outputs[0].default_value = strength


# --------------------------------------------------------------------------- 1.12: the front on the picture

PICTURE_MATERIAL = "MMD Disperse Picture"  # + " " + the front (picture.py's sheet in front of the camera)
PAINT_MATERIAL = "MMD Disperse Paint"  # the paint smeared across the picture ...
BLOB_MATERIAL = "MMD Disperse Paint Blob"  # ... and the blobs of paint on the palms
# the sheet's object properties (picture.py)
FRONT_P = "mmdd_front_p"  # the front's progress (0 at the start .. 1 at the end), driven on the frame
FRONT_AT = "mmdd_front_at"  # x, y of the iris / burn centre on the picture (keyed as the dancer moves), z the direction
FRONT_ASPECT = "mmdd_front_aspect"  # the picture's width over its height
FRONT_TICK = "mmdd_tick"  # the frame, driven
FRONT_SPAN = "mmdd_front_span"  # where the front runs (sampling.front_span): its first three numbers ...
FRONT_SPAN4 = "mmdd_front_span4"  # ... and the fourth
FRONT_SHEET = 1.05  # the sheet is this much larger than the picture (its edges stay out of it)
PAINT_MIX = "mmdd_mix"  # on a blob: 0 its own colour .. 1 both colours marbled (keyed: they mix at the clap)
PAINT_SIDE = "mmdd_side"  # ... 0 the first colour, 1 the second


def _picture_xy(s, x, y):
    """(X, Y, aspect) of the sheet's point on the picture: X across it (its width is the aspect), Y up it (height 1),
    both 0 in its middle."""
    u, v, _w = s.split(s.node("ShaderNodeTexCoord", x, y).outputs["UV"], x + 200, y)
    aspect = s.attribute(FRONT_ASPECT, x, y - 300, "OBJECT").outputs[2]
    across = s.math("MULTIPLY", s.math("MULTIPLY", s.math("SUBTRACT", u, 0.5, x=x + 400, y=y), FRONT_SHEET,
                                       x=x + 600, y=y), aspect, x=x + 800, y=y)
    up = s.math("MULTIPLY", s.math("SUBTRACT", v, 0.5, x=x + 400, y=y - 150), FRONT_SHEET, x=x + 600, y=y - 150)
    return across, up, aspect


def _picture_field(s, shape, px, py, span, cx, cy, angle, x, y):
    """The time field of `shape` (sampling.time_field, the same maths): at what progress the front reaches the picture
    point (px, py), within its `span` (four sockets: sampling.front_span). Returns (field, row, along) (the big brush's
    stroke and how far along it the point is; None for the others)."""
    from .sampling import BURN_SPAN, BURN_WOBBLE, FAN_PIVOT, STROKE_WAVE, STROKES

    m = s.math
    s0, s1, s2, s3 = span
    if shape == "TAIJI":  # (no time field: drawn from where it is, see ensure_picture_material)
        return 0.0, None, None
    if shape == "CLOCK":  # how far round from twelve o'clock, clockwise (0 .. 1)
        theta = m("ARCTAN2", m("SUBTRACT", px, cx, x=x, y=y), m("SUBTRACT", py, cy, x=x, y=y - 150), x=x + 200, y=y)
        return m("DIVIDE", m("ADD", theta, m("MULTIPLY", m("LESS_THAN", theta, 0.0, x=x + 400, y=y - 150),
                                             2.0 * math.pi, x=x + 600, y=y - 150), x=x + 800, y=y),
                 2.0 * math.pi, x=x + 1000, y=y), None, None
    if shape == "WIPE":
        c, sn = m("COSINE", angle, x=x, y=y), m("SINE", angle, x=x, y=y - 150)
        d = m("ADD", m("MULTIPLY", px, c, x=x + 200, y=y - 300), m("MULTIPLY", py, sn, x=x + 200, y=y - 450),
              x=x + 400, y=y - 350)
        return m("DIVIDE", m("SUBTRACT", d, s0, x=x + 600, y=y - 300), m("MAXIMUM", m("SUBTRACT", s1, s0, x=x + 400,
                                                                                       y=y), 1e-6, x=x + 600, y=y),
                 x=x + 800, y=y - 100), None, None
    if shape in ("IRIS", "BURN"):
        dx, dy = m("SUBTRACT", px, cx, x=x, y=y - 500), m("SUBTRACT", py, cy, x=x, y=y - 650)
        r = m("DIVIDE", s.vmath("LENGTH", s.combine(dx, dy, 0.0, x + 200, y - 550), x=x + 400, y=y - 550),
              m("MAXIMUM", s0, 1e-6, x=x + 400, y=y - 400), x=x + 600, y=y - 500)
        if shape == "IRIS":
            return r, None, None
        theta = m("ARCTAN2", dy, dx, x=x + 200, y=y - 800)
        wobble = 1.0
        for k, (amount, waves, phase) in enumerate(BURN_WOBBLE):
            wave = m("MULTIPLY", m("SINE", m("MULTIPLY_ADD", theta, waves, phase, x=x + 400, y=y - 800 - 150 * k),
                                   x=x + 600, y=y - 800 - 150 * k), amount, x=x + 800, y=y - 800 - 150 * k)
            wobble = m("ADD", wobble, wave, x=x + 1000, y=y - 800 - 150 * k)
        return m("DIVIDE", r, m("MULTIPLY", wobble, BURN_SPAN, x=x + 1200, y=y - 500), x=x + 1400, y=y - 400), \
            None, None
    rightwards = m("GREATER_THAN", m("COSINE", angle, x=x, y=y + 300), -1e-6, x=x + 200, y=y + 300)
    if shape == "MARQUEE":  # a selection box dragged from its top corner: the larger share it has grown to either way
        wide = m("MAXIMUM", m("SUBTRACT", s1, s0, x=x + 400, y=y + 500), 1e-6, x=x + 600, y=y + 500)
        from_left = m("DIVIDE", m("SUBTRACT", px, s0, x=x + 400, y=y + 650), wide, x=x + 800, y=y + 600)
        across = m("ADD", m("MULTIPLY", from_left, rightwards, x=x + 1000, y=y + 600), m(
            "MULTIPLY", m("SUBTRACT", 1.0, from_left, x=x + 1000, y=y + 750), m("SUBTRACT", 1.0, rightwards, x=x + 1000,
                                                                               y=y + 900), x=x + 1200, y=y + 800),
            x=x + 1400, y=y + 700)
        down = m("DIVIDE", m("SUBTRACT", s2, py, x=x + 400, y=y + 1050), m("MAXIMUM", m("SUBTRACT", s2, s3, x=x + 400,
                                                                                         y=y + 1200), 1e-6, x=x + 600,
                                                                          y=y + 1200), x=x + 800, y=y + 1100)
        return m("MAXIMUM", across, down, x=x + 1600, y=y + 900), None, None
    if shape == "FAN":
        sx = m("MULTIPLY_ADD", rightwards, 2.0, -1.0, x=x + 400, y=y + 300)
        phi = m("ARCTAN2", m("SUBTRACT", py, FAN_PIVOT, x=x + 400, y=y), m("MULTIPLY", px, sx, x=x + 600, y=y + 150),
                x=x + 800, y=y)
        below = m("LESS_THAN", phi, 0.0, x=x + 1000, y=y + 150)
        low = m("LESS_THAN", phi, -0.5 * math.pi, x=x + 1000, y=y + 300)
        phi = m("ADD", m("MULTIPLY", phi, m("SUBTRACT", 1.0, below, x=x + 1200, y=y + 150), x=x + 1400, y=y),
                m("MULTIPLY", m("MULTIPLY", below, low, x=x + 1200, y=y + 300), math.pi, x=x + 1400, y=y + 300),
                x=x + 1600, y=y + 100)
        return m("DIVIDE", m("SUBTRACT", s0, phi, x=x + 1800, y=y), m("MAXIMUM", m("SUBTRACT", s0, s1, x=x + 1600,
                                                                                    y=y - 200), 1e-6, x=x + 1800,
                                                                       y=y - 200), x=x + 2000, y=y), None, None
    if shape == "BRUSH":
        height, waves, phase = STROKE_WAVE
        tall = m("SUBTRACT", s2, s3, x=x, y=y + 150)
        row = 0.0
        for j in range(1, STROKES):
            edge = m("ADD", m("MULTIPLY", m("SINE", m("MULTIPLY_ADD", px, waves, phase * j, x=x, y=y - 150 * j),
                                            x=x + 200, y=y - 150 * j), m("MULTIPLY", tall, height, x=x + 200,
                                                                         y=y - 150 * j - 75), x=x + 400,
                                y=y - 150 * j),
                     m("SUBTRACT", s2, m("MULTIPLY", tall, j / float(STROKES), x=x + 400, y=y - 150 * j - 75),
                       x=x + 600, y=y - 150 * j - 75), x=x + 800, y=y - 150 * j)
            row = m("ADD", row, m("LESS_THAN", py, edge, x=x + 1000, y=y - 150 * j), x=x + 1200, y=y - 150 * j)
        along = m("DIVIDE", m("SUBTRACT", px, s0, x=x, y=y - 600), m("MAXIMUM", m("SUBTRACT", s1, s0, x=x, y=y - 750),
                                                                      1e-6, x=x + 200, y=y - 750), x=x + 400, y=y - 650)
        even = m("SUBTRACT", 1.0, m("MODULO", row, 2.0, x=x + 1400, y=y - 300), x=x + 1600, y=y - 300)
        same = m("SUBTRACT", 1.0, m("ABSOLUTE", m("SUBTRACT", even, rightwards, x=x + 1800, y=y - 300),
                                    x=x + 2000, y=y - 300), x=x + 2200, y=y - 300)
        along = m("ADD", m("MULTIPLY", along, same, x=x + 2400, y=y - 500), m("MULTIPLY", m(
            "SUBTRACT", 1.0, along, x=x + 2200, y=y - 700), m("SUBTRACT", 1.0, same, x=x + 2200, y=y - 850),
            x=x + 2400, y=y - 750), x=x + 2600, y=y - 600)
        field = m("DIVIDE", m("ADD", row, along, x=x + 2800, y=y - 400), float(STROKES), x=x + 3000, y=y - 400)
        return field, row, along
    raise ValueError(shape)


def ensure_picture_material(shape):
    """The sheet that draws the front on the picture (picture.py) for `shape`, blended in front of everything, casting
    no shadow; its progress, centre, direction and the picture's shape come from the sheet's object properties:
    * WIPE: a line of light (the glow colour) crossing the picture, a soft glow trailing behind it;
    * IRIS: a ring of light opening from the dancer, a soft glow inside it;
    * FAN: a folding fan of paper (the paper colour) with bamboo ribs opening across the picture, its leading rib
      glowing, fading out behind it so the dancer shows;
    * BRUSH: three wet strokes of ink (the ink colour) with dry-brush streaks, fading as they dry;
    * BURN: a hole burning through the film from the dancer: a white-hot rim, glowing orange, a band of char ahead of
      it, a warm flicker first and grain and scratches over the picture meanwhile;
    * CLOCK: a clock face of light round the dancer (its rim, twelve ticks), its long hand ticking round
      (sampling.clock_progress), the short one creeping, the part it has gone round faintly lit;
    * TAIJI: a taiji of light turning and growing round the dancer (sampling.taiji_distance): the line between the
      fishes, their eyes and the circle glowing, the white fish faintly lit, the black one faintly darkened."""
    name = "%s %s" % (PICTURE_MATERIAL, shape.title())
    mat, nt, out = _fresh(name)
    if mat is None:
        return bpy.data.materials[name]
    s = _Nodes(nt)
    m = s.math
    px, py, aspect = _picture_xy(s, -4200, 0)
    at = s.attribute(FRONT_AT, -4200, -600, "OBJECT").outputs["Vector"]
    cx, cy, angle = s.split(at, -4000, -600)
    p = s.attribute(FRONT_P, -4200, -900, "OBJECT").outputs[2]
    tick = s.attribute(FRONT_TICK, -4200, -1100, "OBJECT").outputs[2]
    sa, sb, sc = s.split(s.attribute(FRONT_SPAN, -4200, -1300, "OBJECT").outputs["Vector"], -4000, -1300)
    sd = s.attribute(FRONT_SPAN4, -4200, -1500, "OBJECT").outputs[2]
    field, row, along = _picture_field(s, shape, px, py, (sa, sb, sc, sd), cx, cy, angle, -3600, 0)
    ahead = m("SUBTRACT", field, p, x=-800, y=0)  # > 0 still ahead of the front, < 0 behind it
    tint = s.node("ShaderNodeRGB", -800, 600)
    tint.name = tint.label = "MMDD_Color"
    strength = s.node("ShaderNodeValue", -800, 800)
    strength.name = strength.label = "MMDD_Strength"
    clear = s.node("ShaderNodeBsdfTransparent", 600, -400).outputs[0]
    # only while the front runs (a little before and after)
    running = m("MULTIPLY", s.smooth(p, -0.04, 0.0, -600, -1200), m("SUBTRACT", 1.0, s.smooth(p, 1.0, 1.08, -600,
                                                                                              -1400),
                                                                   x=-400, y=-1400), x=-200, y=-1300)
    if shape in ("WIPE", "IRIS"):
        line = m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", ahead, x=-600, y=0), 0.0, 0.012, -400, 0), x=-200, y=0)
        core = m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", ahead, x=-600, y=200), 0.0, 0.004, -400, 200), x=-200, y=200)
        trail = m("MULTIPLY", m("LESS_THAN", ahead, 0.0, x=-400, y=-200),
                  m("SUBTRACT", 1.0, s.smooth(m("MULTIPLY", ahead, -1.0, x=-600, y=-300), 0.0, 0.1, -400, -300),
                    x=-200, y=-300), x=0, y=-250)
        # sparkles strung along the line
        grain = s.node("ShaderNodeTexWhiteNoise", -600, -600, noise_dimensions="3D")
        s.feed(grain.inputs["Vector"], s.combine(m("FLOOR", m("MULTIPLY", px, 140.0, x=-1000, y=-600), x=-800, y=-600),
                                                 m("FLOOR", m("MULTIPLY", py, 140.0, x=-1000, y=-750), x=-800, y=-750),
                                                 m("FLOOR", m("MULTIPLY", tick, 0.5, x=-1000, y=-900), x=-800, y=-900),
                                                 -600, -750))
        sparks = m("MULTIPLY", m("GREATER_THAN", grain.outputs[0], 0.93, x=-400, y=-600), line, x=-200, y=-600)
        glow = m("ADD", m("ADD", m("MULTIPLY", line, 0.6, x=0, y=0), m("MULTIPLY", core, 1.6, x=0, y=200), x=200,
                          y=100),
                 m("ADD", m("MULTIPLY", trail, 0.18, x=0, y=-250), m("MULTIPLY", sparks, 1.2, x=0, y=-600),
                   x=200, y=-400), x=400, y=0)
        color = s.lerp(tint.outputs[0], (1.0, 1.0, 1.0), m("MULTIPLY", core, 0.8, x=200, y=400), 400, 400)
        light = s.emission(color, m("MULTIPLY", m("MULTIPLY", glow, strength.outputs[0], x=600, y=0), running,
                                    x=800, y=0), 1000, 200)
        add = s.node("ShaderNodeAddShader", 1300, 0)
        s.feed(add.inputs[0], clear)
        s.feed(add.inputs[1], light)
        surface = add.outputs[0]
    elif shape == "FAN":
        from .sampling import FAN_PIVOT
        dx, dy = px, m("SUBTRACT", py, FAN_PIVOT, x=-1000, y=-1800)
        radius = s.vmath("LENGTH", s.combine(dx, dy, 0.0, -800, -1800), x=-600, y=-1800)
        theta = m("MULTIPLY", field, 180.0, x=-1000, y=-2100)  # degrees round from where the fan starts
        rib = m("LESS_THAN", m("ABSOLUTE", m("SUBTRACT", m("FRACT", m("DIVIDE", theta, 12.0, x=-800, y=-2100),
                                                           x=-600, y=-2100), 0.5, x=-400, y=-2100), x=-200, y=-2100),
                m("DIVIDE", 0.01, m("MAXIMUM", radius, 0.05, x=-400, y=-2300), x=-200, y=-2300), x=0, y=-2100)
        pleat = m("MULTIPLY_ADD", m("SINE", m("MULTIPLY", theta, math.pi / 6.0, x=-800, y=-2500), x=-600, y=-2500),
                  0.08, 0.92, x=-400, y=-2500)
        inside = m("MULTIPLY", s.smooth(radius, 0.1, 0.13, -400, -1700), m("SUBTRACT", 1.0, s.smooth(
            radius, 1.0, 1.01, -400, -1900), x=-200, y=-1900), x=0, y=-1800)
        rim = m("MULTIPLY", m("LESS_THAN", m("ABSOLUTE", m("SUBTRACT", radius, 0.985, x=-400, y=-1500), x=-200,
                                                         y=-1500), 0.012, x=0, y=-1500), inside, x=200, y=-1500)
        behind = m("MULTIPLY", -1.0, ahead, x=-600, y=-300)
        shown = m("MULTIPLY", m("GREATER_THAN", behind, 0.0, x=-400, y=-300),
                  m("SUBTRACT", 1.0, s.smooth(behind, 0.0, 0.16, -400, -450), x=-200, y=-400), x=0, y=-300)
        paper_alpha = m("MULTIPLY", m("MULTIPLY", shown, inside, x=200, y=-300), 0.32, x=400, y=-300)
        rib_alpha = m("MULTIPLY", m("MULTIPLY", rib, m("GREATER_THAN", behind, 0.0, x=0, y=-2300), x=200, y=-2200),
                      m("MULTIPLY", inside, s.smooth(m("SUBTRACT", 0.3, behind, x=0, y=-2400), 0.0, 0.08, 200, -2400),
                        x=400, y=-2350), x=600, y=-2250)
        alpha = m("MINIMUM", m("MAXIMUM", m("MAXIMUM", paper_alpha, m("MULTIPLY", rib_alpha, 0.85, x=800, y=-2200),
                                            x=1000, y=-600), m("MULTIPLY", rim, m("MULTIPLY", shown, 0.9, x=800,
                                                                                    y=-1600), x=1000, y=-1500),
                                  x=1200, y=-800), 1.0, x=1400, y=-800)
        paper = s.node("ShaderNodeRGB", -800, 1000)
        paper.name = paper.label = "MMDD_Paper"
        bamboo = (0.22, 0.12, 0.05)
        shade = s.scaled(paper.outputs[0], pleat, 0, 1000)
        color = s.lerp(shade, bamboo, m("MULTIPLY", rib_alpha, 1.0, x=600, y=1200), 800, 1000)
        color = s.lerp(color, (0.9, 0.62, 0.18), m("MINIMUM", rim, 1.0, x=600, y=1400), 1200, 1000)
        flat = s.emission(color, 0.9, 1400, 600)
        mixed = s.mix_shader(m("MULTIPLY", alpha, running, x=1600, y=-800), clear, flat, 1600, 0)
        # the leading rib glows (the glow colour)
        lead = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", ahead, x=-600, y=400), 0.0, 0.006, -400, 400),
                               x=-200, y=400), inside, x=0, y=400)
        light = s.emission(tint.outputs[0], m("MULTIPLY", m("MULTIPLY", lead, strength.outputs[0], x=200, y=400),
                                              running, x=400, y=400), 1600, 400)
        add = s.node("ShaderNodeAddShader", 1800, 0)
        s.feed(add.inputs[0], mixed)
        s.feed(add.inputs[1], light)
        surface = add.outputs[0]
    elif shape == "BRUSH":
        from .sampling import STROKE_WAVE, STROKES
        height, waves, phase = STROKE_WAVE
        tall = m("SUBTRACT", sc, sd, x=-2200, y=-2400)

        def border(r, yy):
            """Where stroke `r` (a socket) meets the one above it: the wavy line of sampling.time_field."""
            wave = m("MULTIPLY", m("SINE", m("MULTIPLY_ADD", r, phase, m("MULTIPLY", px, waves, x=-2000, y=yy),
                                             x=-1800, y=yy), x=-1600, y=yy), m("MULTIPLY", tall, height, x=-1800,
                                                                               y=yy + 100), x=-1500, y=yy)
            return m("ADD", wave, m("SUBTRACT", sc, m("MULTIPLY", tall, m("DIVIDE", r, float(STROKES), x=-1800,
                                                                          y=yy - 150), x=-1600, y=yy - 150),
                                    x=-1500, y=yy - 150), x=-1400, y=yy)

        first = m("LESS_THAN", row, 0.5, x=-1400, y=-2500)
        last = m("GREATER_THAN", row, STROKES - 1.5, x=-1400, y=-2900)
        top = m("ADD", m("MULTIPLY", border(row, -2600), m("SUBTRACT", 1.0, first, x=-1200, y=-2450), x=-1000,
                         y=-2550), m("MULTIPLY", first, sc, x=-1000, y=-2400), x=-800, y=-2500)
        below = m("ADD", row, 1.0, x=-2000, y=-3000)
        bottom = m("ADD", m("MULTIPLY", border(below, -3000), m("SUBTRACT", 1.0, last, x=-1200, y=-2850),
                            x=-1000, y=-2950), m("MULTIPLY", last, sd, x=-1000, y=-3100), x=-800, y=-3000)
        mid = m("MULTIPLY", m("ADD", top, bottom, x=-800, y=-2800), 0.5, x=-600, y=-2800)
        half = m("MAXIMUM", m("MULTIPLY", m("SUBTRACT", top, bottom, x=-800, y=-2950), 0.5, x=-600, y=-2950), 1e-4,
                 x=-400, y=-2950)
        across = m("DIVIDE", m("SUBTRACT", py, mid, x=-400, y=-2800), half, x=-200, y=-2850)  # -1 .. 1 over the stroke
        side = m("ABSOLUTE", across, x=0, y=-2850)
        head = m("SUBTRACT", m("MULTIPLY", p, float(STROKES), x=-1000, y=-1800), row, x=-800, y=-1800)
        # how far behind the brush (a share of the stroke's length); the middle of the stroke leads (a round head)
        painted = m("ADD", m("SUBTRACT", head, along, x=-600, y=-1800),
                    m("MULTIPLY", m("SUBTRACT", 1.0, m("MULTIPLY", across, across, x=0, y=-3100), x=200, y=-3100),
                      0.025, x=400, y=-3100), x=600, y=-1800)
        # dry-brush streaks along the stroke: more of them towards its tail and its edges
        streaks = s.node("ShaderNodeTexNoise", 0, -2200, noise_dimensions="3D")
        s.feed(streaks.inputs["Vector"], s.combine(m("MULTIPLY", px, 1.2, x=-200, y=-2200),
                                                   m("MULTIPLY", across, 7.0, x=-200, y=-2350), row, 0, -2300))
        streaks.inputs["Scale"].default_value = 2.5
        streaks.inputs["Detail"].default_value = 6.0
        thirst = m("ADD", m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", painted, 0.12, x=200, y=-2400), 0.0, x=300,
                                            y=-2400), 1.6, x=400, y=-2400),
                   m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", side, 0.6, x=200, y=-2550), 0.0, x=400, y=-2550), 1.5,
                     x=600, y=-2550), x=800, y=-2450)
        dry = s.smooth(m("SUBTRACT", streaks.outputs[0], m("ADD", thirst, 0.18, x=1000, y=-2450), x=1200, y=-2300),
                       -0.03, 0.03, 1400, -2300)
        edge = m("SUBTRACT", 1.0, s.smooth(side, m("MULTIPLY_ADD", streaks.outputs[0], 0.25, 0.7, x=1000, y=-2700),
                                           1.0, 1200, -2700), x=1400, y=-2700)
        body = m("MULTIPLY", s.smooth(painted, -0.008, 0.0, 800, -1800), m(
            "SUBTRACT", 1.0, s.smooth(painted, 0.12, 0.55, 800, -2000), x=1000, y=-2000), x=1200, y=-1900)
        alpha = m("MULTIPLY", m("MULTIPLY", m("MULTIPLY", body, dry, x=1400, y=-1900), edge, x=1600, y=-1900), 0.96,
                  x=1800, y=-1900)
        ink = s.node("ShaderNodeRGB", 800, 1000)
        ink.name = ink.label = "MMDD_Ink"
        # wet ink shines a little by the head
        wet = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(painted, 0.0, 0.1, 1000, 800), x=1200, y=800), m(
            "SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("SUBTRACT", across, 0.35, x=1000, y=650), x=1200, y=650), 0.0,
                                      0.06, 1400, 650), x=1600, y=650), x=1800, y=750)
        shine = s.add(s.scaled(ink.outputs[0], 0.6, 1800, 1100), (0.3, 0.3, 0.3), 2000, 1100)  # (a paler ink)
        color = s.lerp(ink.outputs[0], shine, m("MULTIPLY", wet, 0.5, x=2000, y=750), 2200, 1000)
        flat = s.emission(color, 1.0, 2400, 600)
        surface = s.mix_shader(m("MULTIPLY", alpha, running, x=2200, y=-1900), clear, flat, 2600, 0)
    elif shape == "BURN":
        # a fine flicker on the edge (it only moves the drawing, not where the outfit changes)
        flicker = s.node("ShaderNodeTexNoise", -1200, -1800, noise_dimensions="4D")
        s.feed(flicker.inputs["Vector"], s.combine(px, py, 0.0, -1400, -1800))
        s.feed(flicker.inputs["W"], m("MULTIPLY", tick, 0.08, x=-1400, y=-2000))
        flicker.inputs["Scale"].default_value = 14.0
        flicker.inputs["Detail"].default_value = 3.0
        edge = m("ADD", ahead, m("MULTIPLY", m("SUBTRACT", flicker.outputs[0], 0.5, x=-1000, y=-1800), 0.03,
                                 x=-800, y=-1800), x=-600, y=-1700)
        hot = m("SUBTRACT", 1.0, s.smooth(edge, 0.0, 0.01, -400, -1600), x=-200, y=-1600)
        ember = m("SUBTRACT", 1.0, s.smooth(edge, 0.004, 0.035, -400, -1800), x=-200, y=-1800)
        alive = m("GREATER_THAN", edge, 0.0, x=-400, y=-2000)
        char = m("MULTIPLY", m("MULTIPLY", s.smooth(edge, 0.0, 0.03, -400, -2200), m(
            "SUBTRACT", 1.0, s.smooth(edge, 0.04, 0.12, -400, -2400), x=-200, y=-2400), x=0, y=-2300), alive,
                 x=200, y=-2200)
        glow_color = s.lerp((1.0, 0.32, 0.04), (1.0, 0.92, 0.7), hot, 0, -1000)
        glow = m("MULTIPLY", m("MAXIMUM", m("MULTIPLY", hot, 3.0, x=0, y=-1600), m("MULTIPLY", ember, 1.2, x=0,
                                                                                      y=-1800), x=200, y=-1700),
                 alive, x=400, y=-1700)
        # a warm flicker before it burns, grain and scratches over the picture while it does
        before = m("MULTIPLY", s.smooth(p, -0.06, -0.03, 0, -2800), m("SUBTRACT", 1.0, s.smooth(p, -0.005, 0.01, 0,
                                                                                               -3000),
                                                                     x=200, y=-3000), x=400, y=-2900)
        pulse = m("MAXIMUM", m("SINE", m("MULTIPLY", tick, 1.9, x=0, y=-3200), x=200, y=-3200), 0.0, x=400, y=-3200)
        warm = m("MULTIPLY", m("MULTIPLY", before, pulse, x=600, y=-3000), 0.35, x=800, y=-3000)
        grain = s.node("ShaderNodeTexWhiteNoise", 0, -3500, noise_dimensions="3D")
        s.feed(grain.inputs["Vector"], s.combine(m("FLOOR", m("MULTIPLY", px, 400.0, x=-400, y=-3500), x=-200,
                                                   y=-3500),
                                                 m("FLOOR", m("MULTIPLY", py, 400.0, x=-400, y=-3650), x=-200,
                                                   y=-3650), tick, -200, -3800))
        scratch = s.node("ShaderNodeTexWhiteNoise", 0, -4000, noise_dimensions="2D")
        s.feed(scratch.inputs["Vector"], s.combine(m("FLOOR", m("MULTIPLY", px, 260.0, x=-400, y=-4000), x=-200,
                                                     y=-4000), tick, 0.0, -200, -4100))
        film = m("MULTIPLY", s.smooth(p, -0.05, 0.0, 400, -3800), m("SUBTRACT", 1.0, s.smooth(p, 1.0, 1.1, 400, -4000),
                                                                    x=600, y=-4000), x=800, y=-3900)
        speckle = m("MULTIPLY", m("ADD", m("MULTIPLY", m("GREATER_THAN", grain.outputs[0], 0.985, x=200, y=-3500),
                                           0.25, x=400, y=-3500),
                                  m("MULTIPLY", m("GREATER_THAN", scratch.outputs[0], 0.996, x=200, y=-4000), 0.35,
                                    x=400, y=-4000), x=600, y=-3700), film, x=1000, y=-3800)
        flat = s.emission((0.11, 0.055, 0.02), 1.0, 800, 600)  # (scorched brown)
        mixed = s.mix_shader(m("MULTIPLY", m("MULTIPLY", char, 0.92, x=600, y=-2200), running, x=800, y=-2200), clear,
                             flat, 1200, 0)
        burning = m("MULTIPLY", m("MULTIPLY", glow, running, x=600, y=-1700), strength.outputs[0], x=800, y=-1700)
        light = s.emission(glow_color, burning, 1200, -1000)
        flash = s.emission((1.0, 0.75, 0.45), m("ADD", warm, speckle, x=1000, y=-3400), 1200, -1300)
        add = s.node("ShaderNodeAddShader", 1500, 0)
        s.feed(add.inputs[0], mixed)
        s.feed(add.inputs[1], light)
        add2 = s.node("ShaderNodeAddShader", 1700, 0)
        s.feed(add2.inputs[0], add.outputs[0])
        s.feed(add2.inputs[1], flash)
        surface = add2.outputs[0]
    elif shape == "CLOCK":
        from .sampling import CLOCK_BOUNCE, CLOCK_FACE, CLOCK_SETTLE, CLOCK_TICKS
        n = float(CLOCK_TICKS)
        dx, dy = m("SUBTRACT", px, cx, x=-1400, y=-1600), m("SUBTRACT", py, cy, x=-1400, y=-1750)
        r = m("DIVIDE", s.vmath("LENGTH", s.combine(dx, dy, 0.0, -1200, -1650), x=-1000, y=-1650),
              m("MAXIMUM", m("MULTIPLY", sa, CLOCK_FACE, x=-1200, y=-1800), 1e-6, x=-1000, y=-1800), x=-800,
              y=-1700)  # 1 at the face's rim
        # how far round the long hand is (sampling.clock_progress)
        pc = m("MINIMUM", m("MAXIMUM", p, 0.0, x=-1400, y=-2000), 1.0, x=-1200, y=-2000)
        k = m("MINIMUM", m("FLOOR", m("MULTIPLY_ADD", pc, n, 1e-6, x=-1000, y=-2000), x=-800, y=-2000), n,
              x=-600, y=-2000)
        u = m("SUBTRACT", m("MULTIPLY", pc, n, x=-800, y=-2150), k, x=-600, y=-2150)
        bounce = m("MULTIPLY", m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", 1.0, m("DIVIDE", u, CLOCK_SETTLE, x=-400,
                                                                               y=-2150), x=-200, y=-2150), 0.0,
                                               x=0, y=-2150), CLOCK_BOUNCE, x=200, y=-2150),
                   m("MULTIPLY", m("GREATER_THAN", k, 0.5, x=-400, y=-2300),
                     m("LESS_THAN", k, n - 0.5, x=-400, y=-2450), x=-200, y=-2350), x=400, y=-2200)
        q = m("MINIMUM", m("DIVIDE", m("ADD", k, bounce, x=600, y=-2100), n, x=800, y=-2100), 1.0, x=1000, y=-2100)

        def near(turns, yy):
            """How far (in face radii, along its circle) the picture point is from the way pointing `turns` round."""
            d = m("SUBTRACT", field, turns, x=-200, y=yy)
            d = m("SUBTRACT", d, m("FLOOR", m("ADD", d, 0.5, x=0, y=yy - 75), x=200, y=yy - 75), x=400, y=yy)
            return m("MULTIPLY", m("ABSOLUTE", d, x=600, y=yy), m("MULTIPLY", r, 2.0 * math.pi, x=600, y=yy - 75),
                     x=800, y=yy)

        def stroke(distance, width, yy):
            return m("SUBTRACT", 1.0, s.smooth(distance, 0.0, width, 1000, yy), x=1200, y=yy)

        minute = m("MULTIPLY", stroke(near(q, -2600), 0.014, -2600), m("LESS_THAN", r, 0.86, x=1000, y=-2700),
                   x=1400, y=-2650)
        hour = m("MULTIPLY", stroke(near(m("DIVIDE", q, n, x=1000, y=-2900), -3000), 0.026, -3000),
                 m("LESS_THAN", r, 0.55, x=1000, y=-3100), x=1400, y=-3050)
        tick_at = m("SUBTRACT", m("MULTIPLY", field, n, x=-200, y=-3300), m("FLOOR", m("MULTIPLY_ADD", field, n, 0.5,
                                                                                       x=-200, y=-3450),
                                                                         x=0, y=-3450), x=200, y=-3350)
        tick_off = m("MULTIPLY", m("ABSOLUTE", tick_at, x=400, y=-3350), m("MULTIPLY", r, 2.0 * math.pi / n, x=400,
                                                                            y=-3500), x=600, y=-3400)
        major = m("LESS_THAN", m("ABSOLUTE", m("SUBTRACT", m("FRACT", m("DIVIDE", m("FLOOR", m(
            "MULTIPLY_ADD", field, n, 0.5, x=-200, y=-3700), x=0, y=-3700), 3.0, x=200, y=-3700), x=400, y=-3700),
            0.0, x=600, y=-3700), x=800, y=-3700), 0.01, x=1000, y=-3700)
        inner = m("SUBTRACT", 0.9, m("MULTIPLY", major, 0.08, x=1000, y=-3850), x=1200, y=-3850)
        tick = m("MULTIPLY", stroke(tick_off, m("MULTIPLY_ADD", major, 0.01, 0.012, x=1000, y=-3550), -3400),
                 m("MULTIPLY", m("GREATER_THAN", r, inner, x=1400, y=-3850), m("LESS_THAN", r, 0.985, x=1400,
                                                                                 y=-4000), x=1600, y=-3900),
                 x=1800, y=-3500)
        rim = stroke(m("ABSOLUTE", m("SUBTRACT", r, 1.0, x=800, y=-1500), x=1000, y=-1500), 0.012, -1500)
        cap = stroke(r, 0.04, -1300)
        swept = m("MULTIPLY", m("LESS_THAN", field, q, x=1000, y=-1100), m("LESS_THAN", r, 1.0, x=1000, y=-1250),
                  x=1200, y=-1150)
        line = m("MAXIMUM", m("MAXIMUM", m("MAXIMUM", minute, hour, x=1600, y=-2800), m("MAXIMUM", tick, rim, x=1600,
                                                                                         y=-2000), x=1800, y=-2400),
                 cap, x=2000, y=-2000)
        glow = m("ADD", line, m("MULTIPLY", swept, 0.025, x=1400, y=-1150), x=2200, y=-1500)
        color = s.lerp(tint.outputs[0], (1.0, 1.0, 1.0), m("MULTIPLY", m("MAXIMUM", minute, cap, x=1800, y=600), 0.6,
                                                          x=2000, y=600), 2200, 500)
        light = s.emission(color, m("MULTIPLY", m("MULTIPLY", glow, strength.outputs[0], x=2400, y=-1500), running,
                                    x=2600, y=-1500), 2800, 200)
        add = s.node("ShaderNodeAddShader", 3000, 0)
        s.feed(add.inputs[0], clear)
        s.feed(add.inputs[1], light)
        surface = add.outputs[0]
    elif shape == "TAIJI":
        from .sampling import TAIJI_EYE, TAIJI_GROW, TAIJI_TURNS
        pc = m("MINIMUM", m("MAXIMUM", p, 0.0, x=-1400, y=-2000), 1.0, x=-1200, y=-2000)
        radius = m("MAXIMUM", m("MULTIPLY", sa, m("MINIMUM", m("DIVIDE", pc, TAIJI_GROW, x=-1000, y=-2200), 1.0,
                                                  x=-800, y=-2200), x=-600, y=-2200), 1e-5, x=-400, y=-2200)
        turn = m("MULTIPLY", pc, 2.0 * math.pi * TAIJI_TURNS, x=-1000, y=-2400)
        c, sn = m("COSINE", turn, x=-800, y=-2400), m("SINE", turn, x=-800, y=-2550)
        dx, dy = m("SUBTRACT", px, cx, x=-1400, y=-1600), m("SUBTRACT", py, cy, x=-1400, y=-1750)
        u = m("DIVIDE", m("ADD", m("MULTIPLY", dx, c, x=-600, y=-1600), m("MULTIPLY", dy, sn, x=-600, y=-1750),
                          x=-400, y=-1650), radius, x=-200, y=-1650)
        v = m("DIVIDE", m("SUBTRACT", m("MULTIPLY", dy, c, x=-600, y=-1900), m("MULTIPLY", dx, sn, x=-600, y=-2050),
                          x=-400, y=-1950), radius, x=-200, y=-1950)

        def dist(cy_, yy):
            return s.vmath("LENGTH", s.combine(u, m("SUBTRACT", v, cy_, x=0, y=yy), 0.0, 200, yy), x=400, y=yy)

        r, up, down = dist(0.0, -1300), dist(0.5, -1450), dist(-0.5, -1600)
        d = m("MAXIMUM", m("SUBTRACT", r, 1.0, x=600, y=-1300), m("MULTIPLY", u, -1.0, x=600, y=-1450), x=800, y=-1350)
        d = m("MAXIMUM", d, m("SUBTRACT", 0.5, down, x=800, y=-1600), x=1000, y=-1450)
        d = m("MINIMUM", d, m("SUBTRACT", up, 0.5, x=1000, y=-1600), x=1200, y=-1450)
        d = m("MAXIMUM", d, m("SUBTRACT", TAIJI_EYE, up, x=1200, y=-1600), x=1400, y=-1450)
        d = m("MINIMUM", d, m("SUBTRACT", down, TAIJI_EYE, x=1400, y=-1600), x=1600, y=-1450)
        width = 0.004  # (picture heights)
        inside = m("LESS_THAN", r, 1.0, x=800, y=-1100)
        s_line = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("MULTIPLY", d, radius, x=1800, y=-1450),
                                                             x=2000, y=-1450), 0.0, width, 2200, -1450), x=2400,
                                 y=-1450), m("LESS_THAN", r, 1.002, x=2200, y=-1250), x=2600, y=-1350)
        rim = m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("MULTIPLY", m("SUBTRACT", r, 1.0, x=1800, y=-1700), radius,
                                                          x=2000, y=-1700), x=2200, y=-1700), 0.0, width * 1.6,
                                          2400, -1700), x=2600, y=-1700)
        yang = m("MULTIPLY", m("LESS_THAN", d, 0.0, x=1800, y=-1000), inside, x=2000, y=-1000)
        yin = m("MULTIPLY", m("SUBTRACT", 1.0, yang, x=2200, y=-900), inside, x=2400, y=-900)
        glow = m("ADD", m("MAXIMUM", s_line, rim, x=2800, y=-1500), m("MULTIPLY", yang, 0.03, x=2600, y=-1000),
                 x=3000, y=-1300)
        light = s.emission(tint.outputs[0], m("MULTIPLY", m("MULTIPLY", glow, strength.outputs[0], x=3200, y=-1300),
                                              running, x=3400, y=-1300), 3600, 200)
        shade = s.mix_shader(m("MULTIPLY", m("MULTIPLY", yin, 0.12, x=2600, y=-800), running, x=2800, y=-800), clear,
                             s.emission((0.0, 0.0, 0.0), 0.0, 3400, 600), 3600, 0)
        add = s.node("ShaderNodeAddShader", 3800, 0)
        s.feed(add.inputs[0], shade)
        s.feed(add.inputs[1], light)
        surface = add.outputs[0]
    elif shape == "MARQUEE":
        surface = _marquee(s, px, py, p, tick, (sa, sb, sc, sd), angle, clear)
    else:
        raise ValueError(shape)
    nt.links.new(surface, out.inputs["Surface"])
    _blended(mat)
    if hasattr(mat, "show_transparent_back"):
        mat.show_transparent_back = False
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 1.0, 1.0, 0.2)
    return mat


MARQUEE_LINE = 0.0035  # 1.13, the editor cursor: half the width of the selection box's outline (picture heights) ...
MARQUEE_CURSOR = 0.06  # ... the mouse pointer's size ...
MARQUEE_IN = 0.2  # ... the share of the change's time it flies in for before it clicks


def _marquee(s, px, py, p, tick, span, angle, clear):
    """The editor cursor's drawing (MARQUEE): a mouse pointer flies in, clicks on the corner of the box round the
    dancer (span: its left, right, top, bottom) with a ripple, and drags a selection box from there to the far corner
    as the change runs (p 0 .. 1), marching ants round it and a faint blue over what it holds; then it flies off.
    Dragged to the right from the top left, or to the left from the top right when `angle` points left."""
    m = s.math
    sa, sb, sc, sd = span
    x0 = 0
    right = m("GREATER_THAN", m("COSINE", angle, x=x0, y=-1800), -1e-6, x=x0 + 200, y=-1800)
    way = m("MULTIPLY_ADD", right, 2.0, -1.0, x=x0 + 400, y=-1800)  # +1 dragged to the right, -1 to the left
    grown = m("MINIMUM", m("MAXIMUM", p, 0.0, x=x0, y=-2000), 1.0, x=x0 + 200, y=-2000)
    wide = m("SUBTRACT", sb, sa, x=x0, y=-2200)
    tall = m("SUBTRACT", sc, sd, x=x0, y=-2400)
    anchor = m("ADD", m("MULTIPLY", right, sa, x=x0 + 200, y=-2600),
               m("MULTIPLY", m("SUBTRACT", 1.0, right, x=x0, y=-2750), sb, x=x0 + 200, y=-2750), x=x0 + 400, y=-2650)
    reach = m("ADD", anchor, m("MULTIPLY", way, m("MULTIPLY", grown, wide, x=x0 + 400, y=-2200), x=x0 + 600,
                               y=-2000), x=x0 + 800, y=-2400)
    xa = m("MINIMUM", anchor, reach, x=x0 + 1000, y=-2500)
    xb = m("MAXIMUM", anchor, reach, x=x0 + 1000, y=-2650)
    yt = sc
    yb = m("SUBTRACT", sc, m("MULTIPLY", grown, tall, x=x0 + 400, y=-2400), x=x0 + 600, y=-2400)
    w = MARQUEE_LINE

    def inside(left, right_, top, bottom, yy):
        a = m("MULTIPLY", m("GREATER_THAN", px, left, x=x0 + 1400, y=yy), m("LESS_THAN", px, right_, x=x0 + 1400,
                                                                            y=yy - 150), x=x0 + 1600, y=yy)
        b = m("MULTIPLY", m("LESS_THAN", py, top, x=x0 + 1400, y=yy - 300), m("GREATER_THAN", py, bottom, x=x0 + 1400,
                                                                               y=yy - 450), x=x0 + 1600, y=yy - 300)
        return m("MULTIPLY", a, b, x=x0 + 1800, y=yy)

    outer = inside(m("SUBTRACT", xa, w, x=x0 + 1200, y=-3000), m("ADD", xb, w, x=x0 + 1200, y=-3150),
                   m("ADD", yt, w, x=x0 + 1200, y=-3300), m("SUBTRACT", yb, w, x=x0 + 1200, y=-3450), -3000)
    inner = inside(m("ADD", xa, w, x=x0 + 1200, y=-3700), m("SUBTRACT", xb, w, x=x0 + 1200, y=-3850),
                   m("SUBTRACT", yt, w, x=x0 + 1200, y=-4000), m("ADD", yb, w, x=x0 + 1200, y=-4150), -3700)
    selecting = m("MULTIPLY", m("GREATER_THAN", p, 0.0, x=x0 + 1800, y=-4400), m("LESS_THAN", p, 1.02, x=x0 + 1800,
                                                                                   y=-4550), x=x0 + 2000, y=-4400)
    line = m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", outer, inner, x=x0 + 2000, y=-3200), 0.0, x=x0 + 2200, y=-3200),
             selecting, x=x0 + 2400, y=-3200)
    ants = m("GREATER_THAN", m("FRACT", m("SUBTRACT", m("MULTIPLY", m("ADD", px, py, x=x0 + 1400, y=-4800), 45.0,
                                                        x=x0 + 1600, y=-4800),
                                         m("MULTIPLY", tick, 0.12, x=x0 + 1600, y=-4950), x=x0 + 1800, y=-4800),
                               x=x0 + 2000, y=-4800), 0.5, x=x0 + 2200, y=-4800)
    fill = m("MULTIPLY", m("MULTIPLY", inner, selecting, x=x0 + 2200, y=-3700), 0.08, x=x0 + 2400, y=-3700)
    # the pointer: in from off the picture to the anchor, then the dragged corner, then off again
    arrive = m("MULTIPLY_ADD", p, 1.0 / MARQUEE_IN, 1.0, x=x0, y=-5200, clamp=True)
    leave = m("MAXIMUM", m("SUBTRACT", p, 1.0, x=x0, y=-5400), 0.0, x=x0 + 200, y=-5400)
    start_x = m("SUBTRACT", anchor, m("MULTIPLY", way, 0.4, x=x0 + 200, y=-5600), x=x0 + 400, y=-5600)
    qx = m("ADD", m("ADD", m("ADD", start_x, m("MULTIPLY", m("SUBTRACT", anchor, start_x, x=x0 + 600, y=-5700), arrive,
                                                x=x0 + 800, y=-5700), x=x0 + 1000, y=-5600),
                    m("MULTIPLY", way, m("MULTIPLY", grown, wide, x=x0 + 800, y=-5900), x=x0 + 1000, y=-5900),
                    x=x0 + 1200, y=-5700),
           m("MULTIPLY", way, m("MULTIPLY", leave, 3.0, x=x0 + 1000, y=-6100), x=x0 + 1200, y=-6100), x=x0 + 1400,
           y=-5800)
    qy = m("SUBTRACT", m("SUBTRACT", m("ADD", sc, m("MULTIPLY", m("SUBTRACT", 1.0, arrive, x=x0 + 600, y=-6300), 0.35,
                                                    x=x0 + 800, y=-6300), x=x0 + 1000, y=-6300),
                         m("MULTIPLY", grown, tall, x=x0 + 1000, y=-6450), x=x0 + 1200, y=-6350),
           m("MULTIPLY", leave, 3.0, x=x0 + 1200, y=-6550), x=x0 + 1400, y=-6400)
    u = m("DIVIDE", m("SUBTRACT", px, qx, x=x0 + 1600, y=-5800), MARQUEE_CURSOR, x=x0 + 1800, y=-5800)
    v = m("DIVIDE", m("SUBTRACT", py, qy, x=x0 + 1600, y=-6400), MARQUEE_CURSOR, x=x0 + 1800, y=-6400)

    def arrow(margin, yy):
        """1 inside the pointer's arrowhead (its tip at (0, 0), pointing up and to the left), shrunk by `margin`."""
        a = m("MULTIPLY", m("GREATER_THAN", u, margin, x=x0 + 2000, y=yy), m("LESS_THAN", v, -1.6 * margin, x=x0 + 2000,
                                                                             y=yy - 150), x=x0 + 2200, y=yy)
        b = m("MULTIPLY", m("GREATER_THAN", v, -1.0 + margin, x=x0 + 2000, y=yy - 300),
              m("LESS_THAN", m("MULTIPLY_ADD", v, 0.62, u, x=x0 + 1800, y=yy - 450), -1.2 * margin, x=x0 + 2000,
                y=yy - 450), x=x0 + 2200, y=yy - 300)
        return m("MULTIPLY", a, b, x=x0 + 2400, y=yy)

    flying = m("MULTIPLY", m("GREATER_THAN", p, -MARQUEE_IN, x=x0 + 2200, y=-7000),
               m("LESS_THAN", p, 1.2, x=x0 + 2200, y=-7150), x=x0 + 2400, y=-7000)
    pointer = m("MULTIPLY", arrow(0.0, -6800), flying, x=x0 + 2600, y=-6800)
    white = arrow(0.11, -7400)
    # the click: a ring opening from the anchor for the first tenth of the change
    r = s.vmath("LENGTH", s.combine(m("SUBTRACT", px, anchor, x=x0 + 1600, y=-7800), m("SUBTRACT", py, sc, x=x0 + 1600,
                                                                                         y=-7950), 0.0, x0 + 1800,
                                    -7850), x=x0 + 2000, y=-7850)
    ring = m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("SUBTRACT", r, m("MULTIPLY_ADD", grown, 0.5, 0.01, x=x0 + 2000,
                                                                       y=-8100), x=x0 + 2200, y=-7900),
                                         x=x0 + 2400, y=-7900), 0.0, 0.004, x0 + 2600, -7900), x=x0 + 2800, y=-7900)
    ripple = m("MULTIPLY", ring, m("MULTIPLY", m("GREATER_THAN", p, 0.0, x=x0 + 2600, y=-8200),
                                   m("SUBTRACT", 1.0, m("DIVIDE", grown, 0.1, x=x0 + 2400, y=-8350, clamp=True),
                                     x=x0 + 2600, y=-8350), x=x0 + 2800, y=-8250), x=x0 + 3000, y=-8000)
    layer = s.mix_shader(fill, clear, s.emission((0.35, 0.6, 1.0), 1.0, x0 + 2800, -3600), x0 + 3200, -3400)
    layer = s.mix_shader(line, layer, s.emission(s.lerp((0.0, 0.0, 0.0), (1.0, 1.0, 1.0), ants, x0 + 2600, -4700),
                                                 1.2, x0 + 3000, -4600), x0 + 3400, -3800)
    layer = s.mix_shader(m("MULTIPLY", ripple, 0.85, x=x0 + 3200, y=-8000), layer,
                         s.emission((1.0, 1.0, 1.0), 1.5, x0 + 3200, -8200), x0 + 3600, -4200)
    return s.mix_shader(pointer, layer, s.emission(s.lerp((0.0, 0.0, 0.0), (1.0, 1.0, 1.0), white, x0 + 2800, -7400),
                                                   1.1, x0 + 3200, -7300), x0 + 3800, -4600)


def update_picture_material(shape, color, strength, paper=(0.95, 0.93, 0.88), ink=(0.02, 0.02, 0.025)):
    mat = bpy.data.materials.get("%s %s" % (PICTURE_MATERIAL, shape.title()))
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Color"].outputs[0].default_value = tuple(color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = strength
    for name, value in (("MMDD_Paper", paper), ("MMDD_Ink", ink)):
        if name in nodes:
            nodes[name].outputs[0].default_value = tuple(value) + (1.0,)


def _marbled(s, coord, x, y):
    """The two paint colours (nodes MMDD_PaintA / MMDD_PaintB) swirled together like paint mixed by hand, and those two
    nodes."""
    a = s.node("ShaderNodeRGB", x, y + 400)
    a.name = a.label = "MMDD_PaintA"
    b = s.node("ShaderNodeRGB", x, y + 200)
    b.name = b.label = "MMDD_PaintB"
    swirl = s.node("ShaderNodeTexNoise", x, y, noise_dimensions="3D")
    s.feed(swirl.inputs["Vector"], coord)
    swirl.inputs["Scale"].default_value = 2.5
    swirl.inputs["Detail"].default_value = 3.0
    _set_input(swirl, ("Distortion",), 2.0)
    mix = s.smooth(swirl.outputs[0], 0.42, 0.58, x + 200, y)
    return s.lerp(a.outputs[0], b.outputs[0], mix, x + 400, y + 200), a, b


def ensure_paint_material():
    """The wet paint the hands smear across the picture (picture.py): thick streaks of the two colours along each
    stroke, grooved by the bristles, a glossy ridge of light along it, ragged at the edges. It shows up to the frame
    (mmdd_t against the object's frame) and fades out a few frames after, so the dancer shows again."""
    mat, nt, out = _fresh(PAINT_MATERIAL)
    if mat is None:
        return bpy.data.materials[PAINT_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    t = s.attribute("mmdd_t", -2000, 0).outputs[2]
    across = s.attribute(ATTR_ACROSS, -2000, -200).outputs[2]
    along = s.attribute("mmdd_along", -2000, -400).outputs[2]
    tick = s.attribute(FRONT_TICK, -2000, -600, "OBJECT").outputs[2]
    age = m("SUBTRACT", tick, t, x=-1800, y=0)
    shown = m("MULTIPLY", m("GREATER_THAN", age, -1e-3, x=-1600, y=0), m("SUBTRACT", 1.0, s.smooth(age, 8.0, 20.0,
                                                                                                  -1600, -150),
                                                                         x=-1400, y=-150), x=-1200, y=0)
    side = m("ABSOLUTE", m("SUBTRACT", m("MULTIPLY", across, 2.0, x=-1800, y=-200), 1.0, x=-1600, y=-200), x=-1400,
             y=-200)  # 0 down the middle of a stroke .. 1 its edges
    grooves = s.node("ShaderNodeTexNoise", -1400, -500, noise_dimensions="3D")
    s.feed(grooves.inputs["Vector"], s.combine(m("MULTIPLY", along, 1.5, x=-1600, y=-500),
                                               m("MULTIPLY", across, 45.0, x=-1600, y=-650), 0.0, -1500, -550))
    grooves.inputs["Scale"].default_value = 1.0
    grooves.inputs["Detail"].default_value = 3.0
    ragged = s.smooth(side, m("MULTIPLY_ADD", grooves.outputs[0], 0.3, 0.62, x=-1200, y=-450), 1.0, -1000, -400)
    # the ends feathered over half a brush width (by how far along the stroke and how much of it is left)
    left = s.attribute("mmdd_left", -2000, -800).outputs[2]
    ends = s.smooth(m("MINIMUM", along, left, x=-1400, y=-800), 0.0, 0.5, -1200, -800)
    alpha = m("MULTIPLY", m("MULTIPLY", shown, m("SUBTRACT", 1.0, ragged, x=-800, y=-400), x=-600, y=-200), ends,
              x=-400, y=-650)
    # the colours in long streaks along the stroke
    streak = s.node("ShaderNodeTexNoise", -1400, 600, noise_dimensions="3D")
    s.feed(streak.inputs["Vector"], s.combine(m("MULTIPLY", along, 0.18, x=-1600, y=600),
                                              m("MULTIPLY", across, 0.9, x=-1600, y=450), 0.0, -1500, 500))
    streak.inputs["Scale"].default_value = 1.4
    streak.inputs["Detail"].default_value = 2.0
    a = s.node("ShaderNodeRGB", -1000, 1000)
    a.name = a.label = "MMDD_PaintA"
    b = s.node("ShaderNodeRGB", -1000, 800)
    b.name = b.label = "MMDD_PaintB"
    color = s.lerp(a.outputs[0], b.outputs[0], s.smooth(streak.outputs[0], 0.5, 0.64, -1000, 600), -800, 800)
    groove = m("MULTIPLY_ADD", grooves.outputs[0], 0.35, 0.82, x=-800, y=300)
    thick = m("SUBTRACT", groove, m("MULTIPLY", m("POWER", side, 4.0, x=-800, y=150), 0.35, x=-600, y=150), x=-400,
              y=250)
    color = s.scaled(color, thick, -400, 800)
    ridge = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("SUBTRACT", across, 0.3, x=-800, y=0),
                                                        x=-600, y=0), 0.0, 0.05, -400, 0), x=-200, y=0),
              s.smooth(grooves.outputs[0], 0.4, 0.6, -400, -150), x=0, y=0)
    shine = s.lerp(color, (1.0, 1.0, 1.0), m("MULTIPLY", ridge, 0.65, x=200, y=0), 200, 800)
    flat = s.emission(shine, 1.0, 600, 400)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 600, -200).outputs[0], flat, 900, 0),
                 out.inputs["Surface"])
    _blended(mat)
    if hasattr(mat, "show_transparent_back"):
        mat.show_transparent_back = False
    _no_shadow(mat)
    return mat


def ensure_blob_material():
    """The blobs of paint on the palms: glossy wet paint, each its own colour until they mix (the object's mmdd_mix,
    keyed at the clap), then both colours swirled together."""
    mat, nt, out = _fresh(BLOB_MATERIAL)
    if mat is None:
        return bpy.data.materials[BLOB_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    coord = s.node("ShaderNodeTexCoord", -1600, 600).outputs["Object"]
    swirled, a, b = _marbled(s, s.vmath("SCALE", coord, scale=3.0, x=-1400, y=600), -1200, 600)
    side = s.attribute(PAINT_SIDE, -1600, 0, "OBJECT").outputs[2]
    mix = s.attribute(PAINT_MIX, -1600, -200, "OBJECT").outputs[2]
    own = s.lerp(a.outputs[0], b.outputs[0], side, -600, 200)
    color = s.lerp(own, swirled, m("MINIMUM", mix, 1.0, x=-800, y=-200), -400, 200)
    bsdf = s.principled(0, 0, color, 0.12)
    _set_input(next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"),
               ("Coat Weight", "Clearcoat"), 1.0)
    nt.links.new(bsdf, out.inputs["Surface"])
    return mat


def update_paint_materials(color_a, color_b):
    for name in (PAINT_MATERIAL, BLOB_MATERIAL):
        mat = bpy.data.materials.get(name)
        if mat is None or mat.node_tree is None:
            continue
        nodes = mat.node_tree.nodes
        nodes["MMDD_PaintA"].outputs[0].default_value = tuple(color_a) + (1.0,)
        nodes["MMDD_PaintB"].outputs[0].default_value = tuple(color_b) + (1.0,)
        mat.diffuse_color = tuple(color_a) + (1.0,)


# --------------------------------------------------------------------------- 1.12: the spirit self

SPIRIT_MATERIAL = "MMD Disperse Spirit"


def ensure_spirit_material():
    """The spirit self (the Dharma form, three heads and six arms; node_groups._spirit): golden light, mostly
    see-through inside and glowing towards its outline, made of motes of light streaming up through it (Ne Zha 2's
    particle flow, not a solid skin), the line it forms behind glowing; blended (one layer: its own back faces hidden),
    casting no shadow. ATTR_SPIRIT x says how solid it is, y the forming line, z the flash at the moment."""
    mat, nt, out = _fresh(SPIRIT_MATERIAL)
    if mat is None:
        return bpy.data.materials[SPIRIT_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    solid, line, flash = s.split(s.attribute(ATTR_SPIRIT, -2200, 0).outputs["Vector"], -2000, 0)
    frame = s.attribute(ATTR_FRAME, -2200, -300).outputs[2]
    tint = s.node("ShaderNodeRGB", -800, 800)
    tint.name = tint.label = "MMDD_Color"
    strength = s.node("ShaderNodeValue", -800, 1000)
    strength.name = strength.label = "MMDD_Strength"
    facing = s.node("ShaderNodeLayerWeight", -2000, 400)
    facing.inputs["Blend"].default_value = 0.35
    rim = m("POWER", facing.outputs["Facing"], 2.5, x=-1600, y=400)  # Facing: 0 facing the camera .. 1 at the outline
    # streams of light rising through it, and motes of light in them
    coord = s.node("ShaderNodeTexCoord", -2200, -600).outputs["Object"]
    cx, cy, cz = s.split(coord, -2000, -600)
    rising = m("SUBTRACT", cz, m("MULTIPLY", frame, 0.06, x=-1800, y=-900), x=-1600, y=-800)
    streams = s.node("ShaderNodeTexNoise", -1200, -600, noise_dimensions="3D")
    s.feed(streams.inputs["Vector"], s.combine(m("MULTIPLY", cx, 2.5, x=-1600, y=-500),
                                               m("MULTIPLY", cy, 2.5, x=-1600, y=-650),
                                               m("MULTIPLY", rising, 0.6, x=-1400, y=-800), -1400, -600))
    streams.inputs["Scale"].default_value = 3.0
    streams.inputs["Detail"].default_value = 2.0
    stream = s.smooth(streams.outputs[0], 0.55, 0.7, -1000, -600)
    motes = s.voronoi(s.combine(cx, cy, m("MULTIPLY", rising, 1.4, x=-1400, y=-1100), -1200, -1000), 28.0, -1000,
                      -1000)
    mote = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(motes.outputs["Distance"], 0.05, 0.16, -800, -1000), x=-600,
                           y=-1000), m("MULTIPLY_ADD", stream, 0.8, 0.2, x=-800, y=-1200), x=-400, y=-1050)
    light = m("ADD", m("ADD", m("MULTIPLY_ADD", rim, 2.6, 0.35, x=-1200, y=300), m("MULTIPLY", stream, 1.2, x=-800,
                                                                                     y=-500), x=-600, y=0),
              m("ADD", m("MULTIPLY", mote, 3.5, x=-200, y=-1050), m("ADD", m("MULTIPLY", line, 4.0, x=-1600, y=150),
                                                                     m("MULTIPLY", flash, 2.5, x=-1600, y=0),
                                                                     x=-1400, y=100), x=0, y=-500), x=200, y=0)
    # the flash at the moment brightens it, whiter, a little more solid (never a flat white cut-out)
    flash_hot = m("MULTIPLY", flash, 0.5, x=-400, y=500)
    hot = m("MINIMUM", m("ADD", m("ADD", mote, flash_hot, x=-200, y=600), m("MULTIPLY", rim, 0.3, x=-400, y=650),
                         x=0, y=600), 1.0, x=200, y=600)
    color = s.lerp(tint.outputs[0], (1.0, 0.97, 0.88), hot, 400, 700)
    glow = s.emission(color, m("MULTIPLY", light, strength.outputs[0], x=400, y=0), 700, 200)
    flash_solid = m("MULTIPLY", flash, 0.35, x=-400, y=-1450)
    alpha = m("MINIMUM", m("ADD", m("MULTIPLY", solid, m("MULTIPLY_ADD", rim, 0.75, m(
        "MULTIPLY", stream, 0.25, x=-400, y=-300), x=-200, y=-300), x=0, y=-300), m("ADD", m(
        "MULTIPLY", mote, 0.8, x=-200, y=-1250), m("ADD", line, flash_solid, x=-200, y=-1400), x=0, y=-1300), x=200,
        y=-400), 1.0, x=400, y=-400)
    alpha = m("MAXIMUM", alpha, m("MULTIPLY", solid, 0.12, x=400, y=-600), x=600, y=-500)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 700, -300).outputs[0], glow, 1000, 0),
                 out.inputs["Surface"])
    _blended(mat)
    if hasattr(mat, "show_transparent_back"):
        mat.show_transparent_back = False
    if hasattr(mat, "use_transparency_overlap"):
        mat.use_transparency_overlap = False
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 0.68, 0.22, 0.5)
    return mat


def update_spirit_material(color, strength):
    mat = bpy.data.materials.get(SPIRIT_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Color"].outputs[0].default_value = tuple(color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = strength
    mat.diffuse_color = tuple(color) + (0.5,)


GLITTER_MATERIAL = "MMD Disperse Glitter"


def ensure_glitter_material():
    """Glitter (the sequins): shiny metal in the particle colour, a rainbow sheen sliding over each flake as it turns
    (each its own by the instance's random number), and a flash of its colour when it faces the camera square on."""
    mat, nt, out = _fresh(GLITTER_MATERIAL)
    if mat is None:
        return bpy.data.materials[GLITTER_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    facing = s.node("ShaderNodeLayerWeight", -1400, 200)
    facing.inputs["Blend"].default_value = 0.5
    rnd = s.node("ShaderNodeObjectInfo", -1400, -100).outputs["Random"]
    hue = m("FRACT", m("MULTIPLY_ADD", facing.outputs["Facing"], 1.7, rnd, x=-1200, y=100), x=-1000, y=100)
    rainbow = s.ramp(hue, ((0.0, (1.0, 0.25, 0.4)), (0.2, (1.0, 0.8, 0.2)), (0.4, (0.3, 1.0, 0.5)),
                           (0.6, (0.2, 0.7, 1.0)), (0.8, (0.7, 0.3, 1.0)), (1.0, (1.0, 0.25, 0.4))), -800, 100)
    tint = s.node("ShaderNodeRGB", -800, 500)
    tint.name = tint.label = "MMDD_Color"
    color = s.lerp(tint.outputs[0], rainbow, m("ADD", 0.0, 0.55, x=-600, y=300), -400, 400)
    square = s.smooth(m("SUBTRACT", 1.0, facing.outputs["Facing"], x=-1000, y=-300), 0.72, 1.0, -800, -300)
    strength = s.node("ShaderNodeValue", -800, -500)
    strength.name = strength.label = "MMDD_Strength"
    # a glint of its own colour all the time, flashing as it turns to face the camera
    flash = m("MULTIPLY", m("MULTIPLY_ADD", square, 3.0, 0.35, x=-600, y=-400), strength.outputs[0], x=-400, y=-400)
    bsdf = s.principled(0, 0, color, 0.18, metallic=0.9, emission=color, strength=flash)
    nt.links.new(bsdf, out.inputs["Surface"])
    mat.diffuse_color = (1.0, 0.8, 0.9, 1.0)
    return mat


# --------------------------------------------------------------------------- 1.12: the shell round the dancer

SHELL_MATERIAL = "MMD Disperse Shell"  # + " " + the style


def ensure_shell_material(style):
    """The shell round the dancer (shell.py) in `style`, blended light (it hides none of her), casting no shadow;
    ATTR_SHELL: x how much of it shows, y the glowing line where it forms, z the frame; ATTR_SHELL_DIR the direction
    from its centre (its patterns stick to it; 0 on the shield's tubes):
    * DOME: a barrier of light (the shell colour): the walls of cells over it, bands of light rippling up it;
    * BUBBLE: a soap film, a rainbow swirling over it, clear but for its rim and a highlight;
    * SHIELD: hexagons of light (the tubes), the cells between faintly filled;
    * CANDY: crinkled cellophane in the shell colour, glinting;
    * WATER: water in the shell colour, a web of light rippling over it."""
    name = "%s %s" % (SHELL_MATERIAL, style.title())
    mat, nt, out = _fresh(name)
    if mat is None:
        return bpy.data.materials[name]
    s = _Nodes(nt)
    m = s.math
    shown, line, frame = s.split(s.attribute(ATTR_SHELL, -2400, 0).outputs["Vector"], -2200, 0)
    d = s.attribute(ATTR_SHELL_DIR, -2400, -300).outputs["Vector"]
    tint = s.node("ShaderNodeRGB", -800, 900)
    tint.name = tint.label = "MMDD_Color"
    strength = s.node("ShaderNodeValue", -800, 1100)
    strength.name = strength.label = "MMDD_Strength"
    facing = s.node("ShaderNodeLayerWeight", -2200, 400)
    facing.inputs["Blend"].default_value = 0.4
    rim = m("POWER", facing.outputs["Facing"], 2.0, x=-1800, y=400)  # Facing: 0 facing the camera .. 1 at the outline
    _dx, _dy, dz = s.split(d, -2200, -300)
    if style in ("DOME", "SHIELD"):
        cells = s.voronoi(d, 7.0 if style == "DOME" else 9.0, -1800, -600, feature="DISTANCE_TO_EDGE")
        walls = m("SUBTRACT", 1.0, s.smooth(cells.outputs["Distance"], 0.0, 0.06, -1600, -600), x=-1400, y=-600)
        bands = m("POWER", m("MULTIPLY_ADD", m("SINE", m("SUBTRACT", m("MULTIPLY", dz, 28.0, x=-1800, y=-900),
                                                         m("MULTIPLY", frame, 0.18, x=-1800, y=-1050), x=-1600,
                                                         y=-950), x=-1400, y=-950), 0.5, 0.5, x=-1200, y=-950),
                      6.0, x=-1000, y=-950)
        tube = m("LESS_THAN", s.vmath("LENGTH", d, x=-1800, y=-1300), 0.5, x=-1600, y=-1300)
        if style == "DOME":  # (light enough to see her change inside it)
            amount = m("ADD", m("ADD", m("MULTIPLY", walls, 0.4, x=-1000, y=-600), m("MULTIPLY", bands, 0.1,
                                                                                   x=-800, y=-950), x=-600, y=-700),
                       m("MULTIPLY_ADD", rim, 0.35, 0.03, x=-1400, y=400), x=-400, y=-500)
            light = m("ADD", m("ADD", m("MULTIPLY", walls, 1.6, x=-1000, y=-450), m("MULTIPLY", bands, 0.6, x=-800,
                                                                                   y=-800), x=-600, y=-450),
                      m("MULTIPLY_ADD", rim, 1.2, 0.1, x=-1400, y=250), x=-400, y=-300)
        else:
            amount = m("MAXIMUM", m("MULTIPLY_ADD", rim, 0.35, 0.05, x=-1400, y=400), m("MULTIPLY", tube, 0.95,
                                                                                         x=-1400, y=-1300),
                       x=-400, y=-500)
            light = m("ADD", m("MULTIPLY_ADD", rim, 1.2, 0.2, x=-1400, y=250), m("MULTIPLY", tube, 4.0, x=-1400,
                                                                                    y=-1450), x=-400, y=-300)
        color = s.lerp(tint.outputs[0], (1.0, 1.0, 1.0), m("MULTIPLY", m("ADD", walls, tube, x=-600, y=900), 0.35,
                                                           x=-400, y=900), -200, 900)
    elif style == "BUBBLE":
        swirl = s.node("ShaderNodeTexNoise", -1800, -600, noise_dimensions="4D")
        s.feed(swirl.inputs["Vector"], d)
        s.feed(swirl.inputs["W"], m("MULTIPLY", frame, 0.02, x=-2000, y=-700))
        swirl.inputs["Scale"].default_value = 1.6
        swirl.inputs["Detail"].default_value = 2.0
        hue = m("FRACT", m("MULTIPLY_ADD", facing.outputs["Facing"], 1.4, m("MULTIPLY", swirl.outputs[0], 1.2,
                                                                            x=-1600, y=-600), x=-1400, y=-500),
                x=-1200, y=-500)
        color = s.ramp(hue, ((0.0, (1.0, 0.45, 0.75)), (0.25, (1.0, 0.85, 0.4)), (0.5, (0.45, 1.0, 0.7)),
                             (0.75, (0.45, 0.65, 1.0)), (1.0, (1.0, 0.45, 0.75))), -1000, -500)
        color = s.lerp(color, tint.outputs[0], m("ADD", 0.0, 0.25, x=-800, y=700), -600, 700)
        spot = m("POWER", m("MAXIMUM", s.vmath("DOT_PRODUCT", d, (-0.35, -0.55, 0.76), x=-1800, y=-1100), 0.0,
                            x=-1600, y=-1100), 60.0, x=-1400, y=-1100)
        amount = m("ADD", m("MULTIPLY_ADD", rim, 0.5, 0.05, x=-1400, y=400), spot, x=-400, y=-500)
        light = m("ADD", m("MULTIPLY_ADD", rim, 1.4, 0.25, x=-1400, y=250), m("MULTIPLY", spot, 6.0, x=-1200,
                                                                                y=-1100), x=-400, y=-300)
    elif style == "CANDY":
        crinkle = s.node("ShaderNodeTexVoronoi", -1800, -600, voronoi_dimensions="3D", feature="F1")
        s.feed(crinkle.inputs["Vector"], d)
        crinkle.inputs["Scale"].default_value = 14.0
        cr, _cg, _cb = s.split(crinkle.outputs["Color"], -1600, -600)
        glint = m("POWER", m("FRACT", m("ADD", m("MULTIPLY", cr, 9.0, x=-1400, y=-700),
                                        m("MULTIPLY", facing.outputs["Facing"], 3.0, x=-1400, y=-850), x=-1200,
                                        y=-750), x=-1000, y=-750), 14.0, x=-800, y=-750)
        amount = m("ADD", m("MULTIPLY_ADD", rim, 0.45, 0.18, x=-1400, y=400), m("MULTIPLY", glint, 0.6, x=-600,
                                                                                 y=-750), x=-400, y=-500)
        light = m("ADD", m("MULTIPLY_ADD", rim, 1.2, 0.5, x=-1400, y=250), m("MULTIPLY", glint, 4.0, x=-600,
                                                                               y=-900), x=-400, y=-300)
        color = s.lerp(tint.outputs[0], (1.0, 1.0, 1.0), m("MULTIPLY", glint, 0.8, x=-400, y=900), -200, 900)
    elif style == "WATER":
        web = s.voronoi(s.vmath("ADD", d, s.combine(0.0, 0.0, m("MULTIPLY", frame, 0.01, x=-2000, y=-800), -1900,
                                                    -800), x=-1900, y=-700), 5.0, -1700, -600,
                        feature="DISTANCE_TO_EDGE")
        caustic = m("SUBTRACT", 1.0, s.smooth(web.outputs["Distance"], 0.0, 0.05, -1500, -600), x=-1300, y=-600)
        amount = m("ADD", m("MULTIPLY_ADD", rim, 0.55, 0.2, x=-1400, y=400), m("MULTIPLY", caustic, 0.3, x=-1100,
                                                                                y=-600), x=-400, y=-500)
        light = m("ADD", m("MULTIPLY_ADD", rim, 1.3, 0.35, x=-1400, y=250), m("MULTIPLY", caustic, 1.8, x=-1100,
                                                                                y=-750), x=-400, y=-300)
        color = s.lerp(tint.outputs[0], (0.9, 0.97, 1.0), m("MULTIPLY", m("ADD", caustic, rim, x=-600, y=900), 0.4,
                                                            x=-400, y=900), -200, 900)
    else:
        raise ValueError(style)
    alpha = m("MINIMUM", m("ADD", m("MULTIPLY", amount, shown, x=-200, y=-500), line, x=0, y=-500), 1.0, x=200, y=-500)
    glow = s.emission(color, m("MULTIPLY", m("ADD", m("MULTIPLY", light, shown, x=-200, y=-300),
                                             m("MULTIPLY", line, 5.0, x=-200, y=-150), x=0, y=-250),
                               strength.outputs[0], x=200, y=-250), 400, 200)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 400, -400).outputs[0], glow, 700, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 0.8, 0.35, 0.3)
    return mat


def update_shell_material(style, color, strength):
    mat = bpy.data.materials.get("%s %s" % (SHELL_MATERIAL, style.title()))
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Color"].outputs[0].default_value = tuple(color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = strength
    mat.diffuse_color = tuple(color) + (0.3,)


# --------------------------------------------------------------------------- 1.12: the follow spot's beam, the mist

BEAM_GLOW_MATERIAL = "MMD Disperse Spot Beam"
MIST_MATERIAL = "MMD Disperse Mist"


def ensure_beam_glow_material():
    """The follow spot's beam (lights.py: a cone from the light, z 0 at its tip .. -1 where it falls on the dancer, in
    its own space): a faint haze of light, strongest along its middle (the longest way through it), there from the
    light and gone before it reaches her, fine dust drifting in it; added light (blended), no shadow. The object's
    mmdd_beam_on (keyed) turns it on and off."""
    mat, nt, out = _fresh(BEAM_GLOW_MATERIAL)
    if mat is None:
        return bpy.data.materials[BEAM_GLOW_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    coord = s.node("ShaderNodeTexCoord", -1600, 0).outputs["Object"]
    _x, _y, z = s.split(coord, -1400, 0)
    on = s.attribute("mmdd_beam_on", -1600, -300, "OBJECT").outputs[2]
    facing = s.node("ShaderNodeLayerWeight", -1400, 300)
    facing.inputs["Blend"].default_value = 0.5
    # strongest where the way through the cone is longest: facing the camera (Facing 0 there .. 1 at its outline)
    core = m("POWER", m("SUBTRACT", 1.0, facing.outputs["Facing"], x=-1300, y=300), 1.5, x=-1200, y=300)
    depth = m("MULTIPLY", z, -1.0, x=-1200, y=0)  # 0 at the light .. 1 at its far end
    fade = m("MULTIPLY", s.smooth(depth, 0.0, 0.1, -1000, 100), m("SUBTRACT", 1.0, s.smooth(depth, 0.3, 0.92,
                                                                                           -1000, -100),
                                                                    x=-800, y=-100), x=-600, y=0)
    dust = s.node("ShaderNodeTexNoise", -1200, -500, noise_dimensions="3D")
    s.feed(dust.inputs["Vector"], coord)
    dust.inputs["Scale"].default_value = 60.0
    dust.inputs["Detail"].default_value = 1.0
    motes = m("MULTIPLY_ADD", s.smooth(dust.outputs[0], 0.6, 0.8, -1000, -500), 0.3, 0.85, x=-800, y=-500)
    tint = s.node("ShaderNodeRGB", -600, 500)
    tint.name = tint.label = "MMDD_Color"
    strength = s.node("ShaderNodeValue", -600, 700)
    strength.name = strength.label = "MMDD_Strength"
    level = m("MULTIPLY", m("MULTIPLY", m("MULTIPLY", core, fade, x=-400, y=200), motes, x=-200, y=100),
              m("MULTIPLY", m("MULTIPLY", on, strength.outputs[0], x=-600, y=-200), 0.3, x=-400, y=-200), x=0, y=0)
    add = s.node("ShaderNodeAddShader", 400, 0)
    s.feed(add.inputs[0], s.node("ShaderNodeBsdfTransparent", 200, -200).outputs[0])
    s.feed(add.inputs[1], s.emission(tint.outputs[0], level, 200, 200))
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 0.95, 0.85, 0.1)
    return mat


def update_beam_glow_material(color, strength):
    mat = bpy.data.materials.get(BEAM_GLOW_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Color"].outputs[0].default_value = tuple(color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = strength


def ensure_mist_material():
    """The spray's mist (mist.py): soft specks of a fine spray in the mist colour, fading with their age (ATTR_EDGE,
    1 fresh .. 0 gone), added light (blended), no shadow."""
    mat, nt, out = _fresh(MIST_MATERIAL)
    if mat is None:
        return bpy.data.materials[MIST_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    fresh = s.attribute(ATTR_EDGE, -1200, 0).outputs[2]
    facing = s.node("ShaderNodeLayerWeight", -1200, 300)
    facing.inputs["Blend"].default_value = 0.5
    # a soft ball: thickest facing the camera (Facing 0 there .. 1 at its outline)
    soft = m("POWER", m("SUBTRACT", 1.0, facing.outputs["Facing"], x=-1100, y=300), 2.0, x=-1000, y=300)
    tint = s.node("ShaderNodeRGB", -800, 600)
    tint.name = tint.label = "MMDD_Color"
    strength = s.node("ShaderNodeValue", -800, 800)
    strength.name = strength.label = "MMDD_Strength"
    alpha = m("MULTIPLY", m("MULTIPLY", soft, fresh, x=-800, y=200), 0.35, x=-600, y=200)
    glow = s.emission(tint.outputs[0], m("MULTIPLY", m("MULTIPLY", soft, fresh, x=-800, y=0), strength.outputs[0],
                                         x=-600, y=0), -300, 200)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", -300, -100).outputs[0], glow, 0, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = (0.9, 0.95, 1.0, 0.3)
    return mat


def update_mist_material(color, strength):
    mat = bpy.data.materials.get(MIST_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Color"].outputs[0].default_value = tuple(color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = strength


# --------------------------------------------------------------------------- 1.12: the glint in the eyes

GLINT_MATERIAL = "MMD Disperse Eye Glint"


def ensure_glint_material():
    """The star glinting in the eyes (glint.py): light, white at its middle and in the glow colour out along its
    points, fading to nothing at their tips (ATTR_EDGE 1 .. 0); blended, no shadow."""
    mat, nt, out = _fresh(GLINT_MATERIAL)
    if mat is None:
        return bpy.data.materials[GLINT_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    edge = s.attribute(ATTR_EDGE, -1000, 0).outputs[2]
    tint = s.node("ShaderNodeRGB", -800, 400)
    tint.name = tint.label = "MMDD_Color"
    strength = s.node("ShaderNodeValue", -800, 600)
    strength.name = strength.label = "MMDD_Strength"
    color = s.lerp(tint.outputs[0], (1.0, 1.0, 1.0), m("POWER", edge, 3.0, x=-800, y=200), -500, 300)
    glow = s.emission(color, m("MULTIPLY", m("MULTIPLY_ADD", edge, 4.0, 1.0, x=-700, y=0), strength.outputs[0],
                               x=-500, y=0), -300, 100)
    nt.links.new(s.mix_shader(m("POWER", edge, 0.6, x=-500, y=-200), s.node("ShaderNodeBsdfTransparent", -300,
                                                                          -200).outputs[0], glow, 0, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 1.0, 1.0, 0.8)
    return mat


def update_glint_material(color, strength):
    mat = bpy.data.materials.get(GLINT_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Color"].outputs[0].default_value = tuple(color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = strength


# --------------------------------------------------------------------------- 1.12: the toon explosion

EXPLOSION_MATERIAL = "MMD Disperse Explosion"


def ensure_explosion_material():
    """The toon explosion (a style of the smoke puff): flat bands of fire on each ball, white-hot where it faces the
    camera, then yellow, orange and dark red towards its outline; as the smoke clears after the moment (ATTR_SMOKE on
    the instances, or on the mesh if they were realized) the fire burns out into black smoke that thins away."""
    mat, nt, out = _fresh(EXPLOSION_MATERIAL)
    if mat is None:
        return bpy.data.materials[EXPLOSION_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    cleared = m("MAXIMUM", s.attribute(ATTR_SMOKE, -1600, 0, "GEOMETRY").outputs[2],
                s.attribute(ATTR_SMOKE, -1600, -200, "INSTANCER").outputs[2], x=-1400, y=-100)
    facing = s.node("ShaderNodeLayerWeight", -1600, 300)
    facing.inputs["Blend"].default_value = 0.45
    core = m("SUBTRACT", 1.0, facing.outputs["Facing"], x=-1400, y=300)  # 1 facing the camera .. 0 at the outline
    # lumps in the fire, so the bands are not perfect rings
    lumps = s.node("ShaderNodeTexNoise", -1600, 600, noise_dimensions="3D")
    s.feed(lumps.inputs["Vector"], s.node("ShaderNodeTexCoord", -1800, 600).outputs["Object"])
    lumps.inputs["Scale"].default_value = 2.2
    lumps.inputs["Detail"].default_value = 1.0
    cooling = s.smooth(cleared, 0.0, 0.35, -1200, -100)  # 0 burning .. 1 burnt out
    # (the middle of a ball facing the camera is the hottest: a small white core, rings of yellow, orange, red)
    hot = m("POWER", core, 2.5, x=-1200, y=300)
    heat = m("MULTIPLY", m("ADD", hot, m("MULTIPLY", m("SUBTRACT", lumps.outputs[0], 0.5, x=-1400, y=600), 0.3,
                                         x=-1200, y=600), x=-1000, y=450),
             m("SUBTRACT", 1.0, cooling, x=-1000, y=-100), x=-800, y=300)
    # (gentle strengths: bright emission turns to white under AgX and the cartoon colours wash out)
    color = s.ramp(heat, ((0.0, (0.16, 0.15, 0.15)), (0.1, (0.5, 0.06, 0.02)), (0.25, (1.0, 0.3, 0.03)),
                          (0.5, (1.0, 0.66, 0.08)), (0.86, (1.0, 0.93, 0.6))), -600, 300, constant=True)
    glow = s.ramp(heat, ((0.0, (0.6, 0.6, 0.6)), (0.1, (0.9, 0.9, 0.9)), (0.25, (1.3, 1.3, 1.3)),
                         (0.5, (1.6, 1.6, 1.6)), (0.86, (2.2, 2.2, 2.2))), -600, 0, constant=True)
    strength = s.split(glow, -400, 0)[0]
    # it thins away as the smoke clears, its outline first
    there = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(cleared, 0.3, 0.85, -800, -400), x=-600, y=-400),
              s.smooth(core, 0.0, 0.18, -800, -600), x=-400, y=-500)
    flame = s.emission(color, strength, -100, 200)
    nt.links.new(s.mix_shader(there, s.node("ShaderNodeBsdfTransparent", -100, -300).outputs[0], flame, 200, 0),
                 out.inputs["Surface"])
    _blended(mat)
    if hasattr(mat, "show_transparent_back"):
        mat.show_transparent_back = False
    if hasattr(mat, "use_transparency_overlap"):
        mat.use_transparency_overlap = False
    mat.diffuse_color = (1.0, 0.5, 0.1, 1.0)
    return mat


# --------------------------------------------------------------------------- 1.12: the finishing poses (finish.py)

POLAROID_MATERIAL = "MMD Disperse Polaroid"
RAYS_MATERIAL = "MMD Disperse Reveal Rays"
FINISH_GLOW_MATERIAL = "MMD Disperse Finish Glow"
POLAROID = (0.2325, 0.31, 0.028, 0.028, 0.12, 0.02)  # the photo's half width and height, its frame's sides, top and
# chin (picture heights) and how far up from the middle it sits


def ensure_polaroid_material():
    """The finishing poses' sheet in front of the camera (finish.py): a polaroid's white frame closing in round the
    picture, tilted a little, with a soft shadow, the world round it dimmed (object property mmdd_photo: x how far it
    has closed in, y how far it has slid away to the right, z how dim it is round it), and a flash of white over all
    of it (mmdd_flash)."""
    mat, nt, out = _fresh(POLAROID_MATERIAL)
    if mat is None:
        return bpy.data.materials[POLAROID_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    w, h, side, top, chin, lift = POLAROID
    px, py, aspect = _picture_xy(s, -3200, 0)
    close, slide, dim = s.split(s.attribute("mmdd_photo", -3200, -600, "OBJECT").outputs["Vector"], -3000, -600)
    flash = s.attribute("mmdd_flash", -3200, -900, "OBJECT").outputs[2]
    # from just outside the picture (the photo's window round all of it) down to its own size
    k0 = m("MAXIMUM", m("DIVIDE", m("MULTIPLY_ADD", aspect, 0.5, 0.05, x=-2800, y=300), w, x=-2600, y=300),
           (0.55 + lift) / h, x=-2400, y=300)
    k = m("ADD", k0, m("MULTIPLY", m("SUBTRACT", 1.0, k0, x=-2200, y=300), close, x=-2000, y=300), x=-1800, y=300)
    tilt = m("ADD", m("MULTIPLY", close, math.radians(-3.0), x=-2600, y=-600), m("MULTIPLY", slide, math.radians(10.0),
                                                                                 x=-2600, y=-750), x=-2400, y=-650)
    off = m("MULTIPLY", slide, m("MULTIPLY_ADD", aspect, 0.6, 1.3 * (w + side), x=-2600, y=-900), x=-2400, y=-900)
    dx = m("SUBTRACT", px, off, x=-2200, y=0)
    dy = m("SUBTRACT", py, lift, x=-2200, y=-150)
    c, sn = m("COSINE", tilt, x=-2200, y=-650), m("SINE", tilt, x=-2200, y=-800)
    u = m("DIVIDE", m("ADD", m("MULTIPLY", dx, c, x=-2000, y=0), m("MULTIPLY", dy, sn, x=-2000, y=-150), x=-1800, y=0),
          k, x=-1600, y=0)
    v = m("DIVIDE", m("SUBTRACT", m("MULTIPLY", dy, c, x=-2000, y=-300), m("MULTIPLY", dx, sn, x=-2000, y=-450),
                      x=-1800, y=-300), k, x=-1600, y=-300)

    def box(uu, vv, left, right, low, high, soft, yy):
        """1 inside the box (soft edges), 0 outside."""
        out_u = m("MAXIMUM", m("SUBTRACT", uu, right, x=-1400, y=yy), m("SUBTRACT", left, uu, x=-1400, y=yy - 75),
                  x=-1200, y=yy)
        out_v = m("MAXIMUM", m("SUBTRACT", vv, high, x=-1400, y=yy - 150), m("SUBTRACT", low, vv, x=-1400,
                                                                            y=yy - 225), x=-1200, y=yy - 150)
        return m("SUBTRACT", 1.0, s.smooth(m("MAXIMUM", out_u, out_v, x=-1000, y=yy), -soft, soft, -800, yy),
                 x=-600, y=yy)

    window = box(u, v, -w, w, -h, h, 0.0012, 0)
    card = box(u, v, -w - side, w + side, -h - chin, h + top, 0.0012, -500)
    shadow = box(m("SUBTRACT", u, 0.012, x=-1600, y=-1000), m("ADD", v, 0.016, x=-1600, y=-1150), -w - side, w + side,
                 -h - chin, h + top, 0.02, -1000)
    paper = m("MULTIPLY", card, m("SUBTRACT", 1.0, window, x=-400, y=0), x=-200, y=-200)
    outside = m("SUBTRACT", 1.0, card, x=-400, y=-500)
    round_it = m("MULTIPLY", outside, m("ADD", m("MULTIPLY", dim, 0.6, x=-400, y=-700),
                                        m("MULTIPLY", m("MULTIPLY", shadow, close, x=-400, y=-1000), 0.35, x=-200,
                                          y=-1000), x=-200, y=-800), x=0, y=-600)
    alpha = m("MINIMUM", m("MAXIMUM", paper, round_it, x=200, y=-400), 1.0, x=400, y=-400)
    grain = s.node("ShaderNodeTexNoise", -400, 400, noise_dimensions="3D")
    s.feed(grain.inputs["Vector"], s.combine(m("MULTIPLY", u, 60.0, x=-600, y=400), m("MULTIPLY", v, 60.0, x=-600,
                                                                                       y=250), 0.0, -500, 300))
    white = s.lerp((0.93, 0.92, 0.88), (0.98, 0.97, 0.94), grain.outputs[0], -200, 400)
    color = s.lerp((0.0, 0.0, 0.0), white, paper, 0, 400)
    flat = s.emission(color, 1.0, 400, 300)
    framed = s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 400, -200).outputs[0], flat, 700, 0)
    light = s.emission((1.0, 1.0, 1.0), m("MULTIPLY", flash, 4.0, x=600, y=-600), 700, -400)
    add = s.node("ShaderNodeAddShader", 1000, 0)
    s.feed(add.inputs[0], framed)
    s.feed(add.inputs[1], light)
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    if hasattr(mat, "show_transparent_back"):
        mat.show_transparent_back = False
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 1.0, 1.0, 0.1)
    return mat


def ensure_rays_material():
    """The gacha reveal's rays (finish.py: a sheet behind the dancer): wedges of light in the rarity's colour (object
    property mmdd_color) turning slowly round the middle of the picture, white towards it, shown by mmdd_shown."""
    mat, nt, out = _fresh(RAYS_MATERIAL)
    if mat is None:
        return bpy.data.materials[RAYS_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    px, py, _aspect = _picture_xy(s, -2000, 0)
    shown = s.attribute("mmdd_shown", -2000, -400, "OBJECT").outputs[2]
    tick = s.attribute(FRONT_TICK, -2000, -600, "OBJECT").outputs[2]
    tint = s.attribute("mmdd_color", -2000, 400, "OBJECT").outputs["Color"]
    dy = m("SUBTRACT", py, 0.05, x=-1600, y=-150)
    theta = m("ARCTAN2", dy, px, x=-1400, y=0)
    r = s.vmath("LENGTH", s.combine(px, dy, 0.0, -1400, -300), x=-1200, y=-300)
    lane = m("ADD", m("MULTIPLY", theta, 18.0 / (2.0 * math.pi), x=-1200, y=0), m("MULTIPLY", tick, 0.01, x=-1200,
                                                                                    y=-150), x=-1000, y=0)
    band = m("ABSOLUTE", m("SUBTRACT", m("FRACT", lane, x=-800, y=0), 0.5, x=-600, y=0), x=-400, y=0)
    ray = m("SUBTRACT", 1.0, s.smooth(band, 0.16, 0.24, -200, 0), x=0, y=0)
    near = m("SUBTRACT", 1.0, s.smooth(r, 0.0, 0.9, -400, -300), x=-200, y=-300)
    alpha = m("MULTIPLY", m("MULTIPLY", ray, m("MULTIPLY_ADD", near, 0.6, 0.25, x=0, y=-300), x=200, y=-100), shown,
              x=400, y=-100)
    color = s.lerp(tint, (1.0, 1.0, 1.0), m("MULTIPLY", near, 0.6, x=200, y=300), 400, 300)
    glow = s.emission(color, 1.3, 600, 200)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 600, -200).outputs[0], glow, 900, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 0.8, 0.3, 0.3)
    return mat


def ensure_finish_glow_material():
    """The finishing poses' glowing things (finish.py: the meteor and its tail, the ring, the pillar, the name and the
    stars): light in the object's colour (mmdd_color; white where the geometry's mmdd_white is 1) at its strength
    (mmdd_glow), shown by mmdd_fade, fading along the geometry's mmdd_t (0 solid .. 1 gone) and towards its outline;
    only added to what is behind it, unless the object is solid (mmdd_solid 1: the name and the stars)."""
    mat, nt, out = _fresh(FINISH_GLOW_MATERIAL)
    if mat is None:
        return bpy.data.materials[FINISH_GLOW_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1400, 400, "OBJECT").outputs["Color"]
    glow = s.attribute("mmdd_glow", -1400, 200, "OBJECT").outputs[2]
    fade = m("MULTIPLY", s.attribute("mmdd_fade", -1600, 0, "OBJECT").outputs[2],
             s.attribute("mmdd_alpha", -1600, -100, "OBJECT").outputs[2], x=-1400, y=0)
    t = s.attribute("mmdd_t", -1400, -200).outputs[2]
    white = s.attribute("mmdd_white", -1400, -400).outputs[2]
    facing = s.node("ShaderNodeLayerWeight", -1400, -600)
    facing.inputs["Blend"].default_value = 0.5
    soft = m("POWER", m("SUBTRACT", 1.0, facing.outputs["Facing"], x=-1200, y=-600), 0.6, x=-1000, y=-600)
    along = m("POWER", m("SUBTRACT", 1.0, m("MINIMUM", t, 1.0, x=-1200, y=-200), x=-1000, y=-200), 1.6, x=-800,
              y=-200)
    alpha = m("MINIMUM", m("MULTIPLY", m("MULTIPLY", along, soft, x=-600, y=-300), fade, x=-400, y=-200), 1.0,
              x=-200, y=-200)
    color = s.lerp(tint, (1.0, 1.0, 1.0), white, -600, 400)
    solid = s.attribute("mmdd_solid", -1400, -800, "OBJECT").outputs[2]
    light = s.emission(color, m("MULTIPLY", m("MULTIPLY", glow, fade, x=-400, y=100), m(
        "MAXIMUM", alpha, solid, x=-400, y=250), x=-200, y=100), -100, 200)
    # (solid: blended over what is behind; else the light only adds to it)
    cover = s.mix_shader(m("MULTIPLY", alpha, solid, x=-100, y=-400), s.node("ShaderNodeBsdfTransparent", -100,
                                                                             -200).outputs[0],
                         s.emission((0.0, 0.0, 0.0), 0.0, -100, -600), 200, -200)
    add = s.node("ShaderNodeAddShader", 400, 0)
    s.feed(add.inputs[0], cover)
    s.feed(add.inputs[1], light)
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    if hasattr(mat, "show_transparent_back"):
        mat.show_transparent_back = False
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 0.85, 0.5, 0.6)  # (mmdd_alpha: the object's own opacity)
    return mat


# --------------------------------------------------------------------------- 1.12: the tape look of Rewind and Replay

TAPE_MATERIAL = "MMD Disperse Tape"


def _triangle(s, px, py, tip_x, tip_y, width, half, pointing_left, x, y):
    """1 inside a triangle with its tip at (tip_x, tip_y), `width` long and `half` high either side at its base."""
    m = s.math
    run = m("SUBTRACT", px, tip_x, x=x, y=y) if pointing_left else m("SUBTRACT", tip_x, px, x=x, y=y)
    inside = m("MULTIPLY", m("GREATER_THAN", run, 0.0, x=x + 200, y=y), m("LESS_THAN", run, width, x=x + 200,
                                                                         y=y - 150), x=x + 400, y=y)
    spread = m("MULTIPLY", run, half / width, x=x + 200, y=y - 300)
    return m("MULTIPLY", inside, m("LESS_THAN", m("ABSOLUTE", m("SUBTRACT", py, tip_y, x=x + 200, y=y - 450),
                                                  x=x + 400, y=y - 450), spread, x=x + 600, y=y - 350), x=x + 800,
             y=y - 200)


def ensure_tape_material():
    """The tape look of Rewind and Replay (replay.py): while it rewinds (object property mmdd_rewind) dark scan lines, a
    band of tracking noise rolling up the picture, a cold tint and a blinking rewind sign (◀◀) at the top left; while it
    replays (mmdd_replay) fainter scan lines and a play sign (▶)."""
    mat, nt, out = _fresh(TAPE_MATERIAL)
    if mat is None:
        return bpy.data.materials[TAPE_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    px, py, aspect = _picture_xy(s, -2600, 0)
    rew = s.attribute("mmdd_rewind", -2600, -600, "OBJECT").outputs[2]
    rep = s.attribute("mmdd_replay", -2600, -800, "OBJECT").outputs[2]
    tick = s.attribute(FRONT_TICK, -2600, -1000, "OBJECT").outputs[2]
    # scan lines
    scan = s.smooth(m("SINE", m("MULTIPLY", py, 2.0 * math.pi * 220.0, x=-2200, y=0), x=-2000, y=0), 0.2, 0.8, -1800,
                    0)
    dark = m("MULTIPLY", scan, m("MULTIPLY_ADD", rew, 0.3, m("MULTIPLY", rep, 0.12, x=-2000, y=-200), x=-1800,
                                 y=-200), x=-1600, y=0)
    # a band of tracking noise rolling up
    band_at = m("SUBTRACT", m("MULTIPLY", m("FRACT", m("MULTIPLY", tick, 0.045, x=-2200, y=-1200), x=-2000, y=-1200),
                                1.3, x=-1800, y=-1200), 0.65, x=-1600, y=-1200)
    band = m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("SUBTRACT", py, band_at, x=-1400, y=-1100), x=-1200, y=-1100),
                                       0.0, 0.045, -1000, -1100), x=-800, y=-1100)
    grain = s.node("ShaderNodeTexWhiteNoise", -1400, -1400, noise_dimensions="3D")
    s.feed(grain.inputs["Vector"], s.combine(m("FLOOR", m("MULTIPLY", px, 90.0, x=-1800, y=-1400), x=-1600, y=-1400),
                                             m("FLOOR", m("MULTIPLY", py, 500.0, x=-1800, y=-1550), x=-1600, y=-1550),
                                             tick, -1500, -1500))
    streaks = m("MULTIPLY", m("MULTIPLY", band, m("GREATER_THAN", grain.outputs[0], 0.55, x=-1200, y=-1400),
                              x=-1000, y=-1300), rew, x=-800, y=-1300)
    # the signs at the top left, blinking
    left = m("MULTIPLY_ADD", aspect, -0.5, 0.05, x=-2200, y=-1800)
    blink = m("LESS_THAN", m("FRACT", m("DIVIDE", tick, 16.0, x=-2200, y=-2000), x=-2000, y=-2000), 0.65, x=-1800,
              y=-2000)
    rewind = m("MAXIMUM", _triangle(s, px, py, left, 0.43, 0.03, 0.022, True, -1600, -1800),
               _triangle(s, px, py, m("ADD", left, 0.03, x=-1800, y=-2200), 0.43, 0.03, 0.022, True, -1600, -2300),
               x=-600, y=-2000)
    play = _triangle(s, px, py, m("ADD", left, 0.035, x=-1800, y=-2600), 0.43, 0.035, 0.025, False, -1600, -2600)
    signs = m("ADD", m("MULTIPLY", rewind, m("MULTIPLY", rew, blink, x=-400, y=-1900), x=-200, y=-2000),
              m("MULTIPLY", play, rep, x=-200, y=-2600), x=0, y=-2300)
    white = m("MINIMUM", m("ADD", streaks, signs, x=200, y=-1600), 1.0, x=400, y=-1600)
    clear = s.node("ShaderNodeBsdfTransparent", -400, 400).outputs[0]
    shaded = s.mix_shader(m("MINIMUM", dark, 1.0, x=-400, y=0), clear, s.emission((0.0, 0.0, 0.0), 0.0, -400, 200),
                          -100, 200)
    tinted = s.mix_shader(m("MULTIPLY", rew, 0.14, x=-200, y=600), shaded, s.emission((0.25, 0.4, 0.9), 0.6, -200,
                                                                                     800), 200, 400)
    light = s.emission((1.0, 1.0, 1.0), m("MULTIPLY", white, 2.0, x=600, y=-1600), 600, -400)
    add = s.node("ShaderNodeAddShader", 900, 0)
    s.feed(add.inputs[0], tinted)
    s.feed(add.inputs[1], light)
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    if hasattr(mat, "show_transparent_back"):
        mat.show_transparent_back = False
    _no_shadow(mat)
    mat.diffuse_color = (0.3, 0.4, 0.9, 0.1)
    return mat


# --------------------------------------------------------------------------- 1.13: the covers (cover.py)

COVER_MATERIAL = "MMD Disperse Cover"  # + " " + the kind
EMOJI_IMAGE = "MMDD Emoji Image"  # the emoji material's image node (a picture of the user's, or none: our smiley) ...
EMOJI_USE = "MMDD Emoji Use"  # ... and how much of it shows (1 with a picture)


def _cover_name(kind):
    return "%s %s" % (COVER_MATERIAL, kind.title())


def ensure_cover_material(kind):
    """The material of the cover's piece `kind` (cover.py), made on first use."""
    mat = bpy.data.materials.get(_cover_name(kind))
    if mat is not None:
        return mat
    return _COVER_MAKERS[kind](_cover_name(kind))


def _two_sided(mat):
    if hasattr(mat, "use_backface_culling"):
        mat.use_backface_culling = False


def _cover_glass(name):
    """The glass of the shattering picture (GLASS): the sword slash, a thin line of light drawn along mmdd_slash (x, y,
    angle, on the picture) as mmdd_cover.x goes 0 .. 1; the cracks, where a shard's mmdd_rim nears 1, running out from
    it as mmdd_cover.y does (a shard's mmdd_reveal says when it is reached); the cracked glass faintly white; a flash
    of white over all of it (mmdd_cover.z). The light is the glow colour (mmdd_color)."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    slash_x, crack_y, flash_z = s.split(s.attribute("mmdd_cover", -2600, 0, "OBJECT").outputs["Vector"], -2400, 0)
    sx, sy, angle = s.split(s.attribute("mmdd_slash", -2600, -300, "OBJECT").outputs["Vector"], -2400, -300)
    tint = s.attribute("mmdd_color", -2600, 400, "OBJECT").outputs["Color"]
    px, py, _pz = s.split(s.attribute("mmdd_pic", -2600, -600).outputs["Vector"], -2400, -600)
    rim = s.attribute("mmdd_rim", -2600, -900).outputs[2]
    reveal = s.attribute("mmdd_reveal", -2600, -1050).outputs[2]
    c, sn = m("COSINE", angle, x=-2200, y=-300), m("SINE", angle, x=-2200, y=-450)
    dx, dy = m("SUBTRACT", px, sx, x=-2200, y=-600), m("SUBTRACT", py, sy, x=-2200, y=-750)
    along = m("ADD", m("MULTIPLY", dx, c, x=-2000, y=-600), m("MULTIPLY", dy, sn, x=-2000, y=-750), x=-1800, y=-650)
    off = m("ABSOLUTE", m("SUBTRACT", m("MULTIPLY", dy, c, x=-2000, y=-900), m("MULTIPLY", dx, sn, x=-2000, y=-1050),
                          x=-1800, y=-950), x=-1600, y=-950)
    # the slash runs from far up its line to far down it as x goes 0 .. 1, and dims as the cracks take over
    head = m("SUBTRACT", m("MULTIPLY", slash_x, 2.8, x=-1800, y=-200), 1.4, x=-1600, y=-200)
    drawn = m("LESS_THAN", along, head, x=-1400, y=-400)
    thin = m("SUBTRACT", 1.0, s.smooth(off, 0.0015, 0.007, -1400, -950), x=-1200, y=-950)
    line = m("MULTIPLY", m("MULTIPLY", thin, drawn, x=-1000, y=-700), m(
        "MULTIPLY", m("GREATER_THAN", slash_x, 0.0, x=-1200, y=-1200), m("SUBTRACT", 1.0, m(
            "MULTIPLY", crack_y, 0.7, x=-1200, y=-1350), x=-1000, y=-1350), x=-800, y=-1250), x=-600, y=-900)
    reached = m("SUBTRACT", 1.0, s.smooth(reveal, m("SUBTRACT", crack_y, 0.08, x=-1400, y=-1500), crack_y, -1200,
                                          -1500), x=-1000, y=-1500)
    crack = m("MULTIPLY", s.smooth(rim, 0.935, 0.985, -1200, -1700), m("MULTIPLY", reached, m(
        "GREATER_THAN", crack_y, 0.0, x=-1200, y=-1900), x=-1000, y=-1800), x=-800, y=-1700)
    body = m("MULTIPLY", crack_y, 0.1, x=-800, y=-2000)
    alpha = m("MINIMUM", m("MAXIMUM", m("MAXIMUM", line, m("MULTIPLY", crack, 0.9, x=-600, y=-1700), x=-400,
                                        y=-1300), m("MAXIMUM", body, flash_z, x=-600, y=-2000), x=-200, y=-1500), 1.0,
              x=0, y=-1500)
    color = s.lerp(s.lerp(tint, (1.0, 1.0, 1.0), 0.55, -600, 300), (1.0, 1.0, 1.0), flash_z, -300, 300)
    strength = m("ADD", m("MULTIPLY", m("MAXIMUM", line, crack, x=-400, y=-600), 4.0, x=-200, y=-600),
                 m("ADD", m("MULTIPLY", flash_z, 6.0, x=-200, y=-800), m("MULTIPLY", body, 3.0, x=-200, y=-950),
                   x=0, y=-850), x=200, y=-700)
    glow = s.emission(color, strength, 300, 200)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 300, -200).outputs[0], glow, 600, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _two_sided(mat)
    _no_shadow(mat)
    mat.diffuse_color = (0.9, 0.95, 1.0, 0.15)
    return mat


def _cover_cloth(name):
    """The cloth flying at the lens (CLOTH): silk in mmdd_color, brighter where it turns away (its sheen), the back a
    little darker; a touch of its own light so it shows on a dark stage."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1400, 300, "OBJECT").outputs["Color"]
    back = s.node("ShaderNodeNewGeometry", -1400, -200).outputs["Backfacing"]
    facing = s.node("ShaderNodeLayerWeight", -1400, -500)
    facing.inputs["Blend"].default_value = 0.4
    shade = m("MULTIPLY_ADD", facing.outputs["Facing"], 0.45, 0.45, x=-1200, y=-500)
    dark = m("SUBTRACT", 1.0, m("MULTIPLY", back, 0.35, x=-1200, y=-200), x=-1000, y=-200)
    color = s.scaled(tint, m("MULTIPLY", shade, dark, x=-800, y=-300), -600, 200)
    nt.links.new(s.principled(-300, 200, color=color, roughness=0.4, emission=color, strength=0.06),
                 out.inputs["Surface"])
    _two_sided(mat)
    mat.diffuse_color = (0.8, 0.1, 0.2, 1.0)
    return mat


def _cover_umbrella(name):
    """The umbrella (UMBRELLA): its panels (mmdd_panel) in turn mmdd_color and a lighter one of it, darker towards the
    tip and in a band near the rim (mmdd_uv.y out from the tip), the ribs and the knob (mmdd_part 1) dark wood."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1600, 400, "OBJECT").outputs["Color"]
    panel = s.attribute("mmdd_panel", -1600, 100).outputs[2]
    part = s.attribute("mmdd_part", -1600, -100).outputs[2]
    _u, r, _w = s.split(s.attribute("mmdd_uv", -1600, -300).outputs["Vector"], -1400, -300)
    odd = m("MODULO", panel, 2.0, x=-1400, y=100)
    light = s.lerp(tint, (1.0, 0.97, 0.9), 0.45, -1200, 400)
    canopy = s.lerp(tint, light, odd, -1000, 300)
    band = m("MULTIPLY", s.smooth(r, 0.84, 0.88, -1200, -400), m("SUBTRACT", 1.0, s.smooth(r, 0.92, 0.96, -1200, -600),
                                                                   x=-1000, y=-600), x=-800, y=-500)
    shade = m("MULTIPLY", m("MULTIPLY_ADD", r, 0.35, 0.65, x=-1000, y=-300), m("SUBTRACT", 1.0, m(
        "MULTIPLY", band, 0.4, x=-800, y=-700), x=-600, y=-700), x=-400, y=-400)
    color = s.lerp(s.scaled(canopy, shade, -600, 200), (0.16, 0.08, 0.04), part, -300, 200)
    nt.links.new(s.principled(-100, 200, color=color, roughness=0.55, emission=color, strength=0.15),
                 out.inputs["Surface"])
    _two_sided(mat)
    mat.diffuse_color = (0.85, 0.2, 0.25, 1.0)
    return mat


def _cover_fan(name):
    """The fan's wooden blades (FAN): oak grain along them (mmdd_uv x along, y across), darker at their edges; the hub
    (mmdd_part 1) dark metal."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    u, v, _w = s.split(s.attribute("mmdd_uv", -1600, 0).outputs["Vector"], -1400, 0)
    part = s.attribute("mmdd_part", -1600, -300).outputs[2]
    # the grain runs along the blade: fine lines across it, wavering a little along it
    wobble = s.noise(s.combine(m("MULTIPLY", u, 3.0, x=-1200, y=200), m("MULTIPLY", v, 0.5, x=-1200, y=50), 0.0,
                               -1000, 100), 2.5, 2.0, -800, 100)
    rings = m("POWER", m("MULTIPLY_ADD", m("SINE", m("MULTIPLY_ADD", v, 22.0, m("MULTIPLY", wobble, 4.0, x=-600,
                                                                                y=100), x=-400, y=100), x=-200,
                                           y=100), 0.5, 0.5, x=0, y=100), 3.0, x=150, y=100)
    wood = s.lerp((0.36, 0.2, 0.09), (0.16, 0.08, 0.035), rings, 200, 200)
    edge = m("SUBTRACT", 1.0, m("MULTIPLY", s.smooth(m("ABSOLUTE", v, x=-600, y=-200), 0.75, 1.0, -400, -200), 0.45,
                                x=-200, y=-200), x=0, y=-200)
    color = s.lerp(s.scaled(wood, edge, 400, 200), (0.06, 0.06, 0.07), part, 600, 200)
    nt.links.new(s.principled(800, 200, color=color, roughness=0.45, emission=color, strength=0.1),
                 out.inputs["Surface"])
    _two_sided(mat)
    mat.diffuse_color = (0.5, 0.3, 0.15, 1.0)
    return mat


def _cover_emoji(name):
    """The emoji (EMOJI): a picture of the user's (EMOJI_IMAGE, shown by EMOJI_USE) or our own smiley: a yellow face
    darkening to orange at its edge, two eyes, a smile and rosy cheeks; flat like a sticker, see-through round it."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    uv = s.node("ShaderNodeTexCoord", -2400, 0).outputs["UV"]
    u, v, _w = s.split(uv, -2200, 0)
    x, y = m("SUBTRACT", u, 0.5, x=-2000, y=0), m("SUBTRACT", v, 0.5, x=-2000, y=-150)
    r = s.vmath("LENGTH", s.combine(x, y, 0.0, -1800, -100), x=-1600, y=-100)
    disc = m("SUBTRACT", 1.0, s.smooth(r, 0.455, 0.47, -1400, -100), x=-1200, y=-100)
    face = s.lerp((1.0, 0.8, 0.12), (1.0, 0.5, 0.05), s.smooth(r, 0.28, 0.47, -1400, 200), -1000, 300)

    def ellipse(cx, cy, rx, ry, yy):
        ex = m("DIVIDE", m("SUBTRACT", x, cx, x=-1800, y=yy), rx, x=-1600, y=yy)
        ey = m("DIVIDE", m("SUBTRACT", y, cy, x=-1800, y=yy - 150), ry, x=-1600, y=yy - 150)
        d = m("ADD", m("MULTIPLY", ex, ex, x=-1400, y=yy), m("MULTIPLY", ey, ey, x=-1400, y=yy - 150), x=-1200, y=yy)
        return m("SUBTRACT", 1.0, s.smooth(d, 0.8, 1.0, -1000, yy), x=-800, y=yy)

    eyes = m("MAXIMUM", ellipse(-0.15, 0.08, 0.055, 0.085, -500), ellipse(0.15, 0.08, 0.055, 0.085, -800),
             x=-600, y=-650)
    arc = m("ABSOLUTE", m("SUBTRACT", s.vmath("LENGTH", s.combine(x, m("ADD", y, 0.02, x=-1800, y=-1100), 0.0, -1600,
                                                                    -1100), x=-1400, y=-1100), 0.24, x=-1200,
                          y=-1100), x=-1000, y=-1100)
    smile = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(arc, 0.018, 0.03, -800, -1100), x=-600, y=-1100),
              m("LESS_THAN", y, -0.08, x=-800, y=-1300), x=-400, y=-1200)
    cheeks = m("MULTIPLY", m("MAXIMUM", ellipse(-0.27, -0.06, 0.075, 0.05, -1500), ellipse(0.27, -0.06, 0.075, 0.05,
                                                                                         -1800), x=-600, y=-1650),
               0.6, x=-400, y=-1650)
    features = m("MAXIMUM", eyes, smile, x=-200, y=-900)
    smiley = s.lerp(s.lerp(face, (1.0, 0.45, 0.45), cheeks, -200, 300), (0.09, 0.05, 0.02), features, 0, 300)
    image = s.node("ShaderNodeTexImage", -1400, 700)
    image.name = image.label = EMOJI_IMAGE
    image.extension = "CLIP"
    s.feed(image.inputs["Vector"], uv)
    use = s.node("ShaderNodeValue", -1400, 900)
    use.name = use.label = EMOJI_USE
    use.outputs[0].default_value = 0.0
    color = s.lerp(smiley, image.outputs["Color"], use.outputs[0], 200, 400)
    alpha = m("ADD", m("MULTIPLY", disc, m("SUBTRACT", 1.0, use.outputs[0], x=0, y=-300), x=200, y=-300),
              m("MULTIPLY", image.outputs["Alpha"], use.outputs[0], x=0, y=-450), x=400, y=-350)
    flat = s.emission(color, 1.0, 600, 300)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 600, -100).outputs[0], flat, 900, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _two_sided(mat)
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 0.8, 0.1, 1.0)
    return mat


def update_emoji_material(path):
    """The emoji shows the picture at `path` (none: our smiley)."""
    mat = bpy.data.materials.get(_cover_name("EMOJI"))
    if mat is None or mat.node_tree is None:
        return
    image_node = mat.node_tree.nodes.get(EMOJI_IMAGE)
    use = mat.node_tree.nodes.get(EMOJI_USE)
    image = None
    if path:
        try:
            image = bpy.data.images.load(path, check_existing=True)
        except (RuntimeError, OSError):
            image = None
    if image_node is not None:
        image_node.image = image
    if use is not None:
        use.outputs[0].default_value = 1.0 if image is not None else 0.0


def _cover_frame(name):
    """The gilded frame (FRAME): gold, darker in the grooves of its moulding (mmdd_uv.y across it), a little of its own
    light so it shows on a dark stage."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    _u, w, _z = s.split(s.attribute("mmdd_uv", -1400, 0).outputs["Vector"], -1200, 0)
    ridges = m("MULTIPLY_ADD", m("COSINE", m("MULTIPLY", w, 6.0 * math.pi, x=-1000, y=0), x=-800, y=0), 0.5, 0.5,
               x=-600, y=0)
    gold = s.scaled((1.0, 0.7, 0.28), m("MULTIPLY_ADD", ridges, 0.45, 0.55, x=-400, y=0), -200, 200)
    nt.links.new(s.principled(0, 200, color=gold, roughness=0.25, metallic=1.0, emission=gold, strength=0.15),
                 out.inputs["Surface"])
    mat.diffuse_color = (1.0, 0.72, 0.3, 1.0)
    return mat


def _cover_canvas(name):
    """The frame's canvas (CANVAS): paper white, as solid as mmdd_fade (0 clear .. 1 white)."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    fade = s.attribute("mmdd_fade", -800, -200, "OBJECT").outputs[2]
    paper = s.emission((0.96, 0.94, 0.9), 1.1, -400, 200)
    nt.links.new(s.mix_shader(fade, s.node("ShaderNodeBsdfTransparent", -400, 0).outputs[0], paper, -100, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _two_sided(mat)
    _no_shadow(mat)
    mat.diffuse_color = (0.96, 0.94, 0.9, 0.5)
    return mat


def _cover_pieces(name):
    """The petals and feathers in the air (PETALS): mmdd_color (the object's), glowing a little (mmdd_glow), brighter
    along their middle (the shape's UV x), fading at the end of their life (mmdd_age)."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1400, 300, "OBJECT").outputs["Color"]
    glow = s.attribute("mmdd_glow", -1400, 100, "OBJECT").outputs[2]
    age = s.attribute("mmdd_age", -1400, -200).outputs[2]
    u, _v, _w = s.split(s.node("ShaderNodeTexCoord", -1400, -400).outputs["UV"], -1200, -400)
    shade = m("MULTIPLY_ADD", u, 0.4, 0.7, x=-1000, y=-400)
    color = s.scaled(tint, shade, -800, 200)
    alpha = m("SUBTRACT", 1.0, s.smooth(age, 0.75, 1.0, -1000, -200), x=-800, y=-200)
    lit = s.principled(-500, 200, color=color, roughness=0.5, emission=color, strength=glow)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", -500, -100).outputs[0], lit, -200, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _two_sided(mat)
    mat.diffuse_color = (1.0, 0.75, 0.8, 1.0)
    return mat


def _cover_plumes(name):
    """The ostrich plumes of the feather fans (PLUMES): mmdd_color (the object's), a little paler toward the tips and
    sheened along the shaft, soft: toward its edges and tip the vane breaks up into wisps (the shape's UV: x 1 along
    the shaft, 0.3 at the rim; y from quill to tip; the wisps a noise in the fan's own space, so the plumes overlapping
    do not show a pattern), glowing a little (mmdd_glow). Dithered, so the many plumes overlap right."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1800, 400, "OBJECT").outputs["Color"]
    glow = s.attribute("mmdd_glow", -1800, 200, "OBJECT").outputs[2]
    coords = s.node("ShaderNodeTexCoord", -1800, -400)
    u, v, _w = s.split(coords.outputs["UV"], -1600, -400)
    edge = m("DIVIDE", m("SUBTRACT", 1.0, u, x=-1400, y=-400), 0.7, x=-1200, y=-400)  # 0 on the shaft, 1 at the rim
    size = s.attribute("mmdd_size", -1800, -600, "OBJECT").outputs[2]  # (the fan's reach: wisps as fine on any model)
    wisps = s.noise(s.vmath("SCALE", coords.outputs["Object"], scale=m("DIVIDE", 1.0, m("MAXIMUM", size, 1e-4, x=-1600,
                                                                                         y=-650), x=-1400, y=-650),
                            x=-1300, y=-600), 60.0, 6.0, -1200, -650)
    tip = s.smooth(v, 0.72, 1.0, -1000, -850)
    fray = m("ADD", m("ADD", edge, m("MULTIPLY", tip, 0.7, x=-800, y=-850), x=-600, y=-800),
             m("MULTIPLY", m("SUBTRACT", wisps, 0.5, x=-1000, y=-650), 0.9, x=-800, y=-650), x=-400, y=-700)
    alpha = m("SUBTRACT", 1.0, s.smooth(fray, 0.55, 1.0, -200, -700), x=0, y=-700)
    pale = s.lerp(tint, (1.0, 1.0, 1.0), m("MULTIPLY", v, 0.2, x=-1000, y=300), -800, 400)
    color = s.scaled(pale, m("MULTIPLY_ADD", u, 0.12, 0.88, x=-800, y=150), -600, 300)
    lit = s.principled(-300, 300, color=color, roughness=0.75, emission=color, strength=glow)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", -300, 0).outputs[0], lit, 600, 0),
                 out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    if bpy.app.version < (4, 2, 0):
        mat.blend_method = "HASHED"
    _two_sided(mat)
    mat.diffuse_color = (1.0, 0.75, 0.85, 1.0)
    return mat


def _cover_confetti(name):
    """The confetti (CONFETTI): foil strips, some gold, some silver, the rest in hues round mmdd_color (each its own
    mmdd_r), shiny, glowing a little (mmdd_glow), fading at the end (mmdd_age)."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1600, 400, "OBJECT").outputs["Color"]
    glow = s.attribute("mmdd_glow", -1600, 200, "OBJECT").outputs[2]
    r = s.attribute("mmdd_r", -1600, 0).outputs[2]
    age = s.attribute("mmdd_age", -1600, -200).outputs[2]
    hue = s.node("ShaderNodeHueSaturation", -1200, 400)
    s.feed(hue.inputs["Hue"], m("FRACT", m("MULTIPLY", r, 3.7, x=-1400, y=300), x=-1300, y=300))
    hue.inputs["Saturation"].default_value = 1.3
    s.feed(hue.inputs["Color"], tint)
    colour = s.lerp(s.lerp((1.0, 0.72, 0.25), (0.85, 0.87, 0.9), m("GREATER_THAN", r, 0.22, x=-1000, y=0), -800, 200),
                    hue.outputs[0], m("GREATER_THAN", r, 0.36, x=-1000, y=-150), -600, 300)
    alpha = m("SUBTRACT", 1.0, s.smooth(age, 0.85, 1.0, -1000, -300), x=-800, y=-300)
    lit = s.principled(-400, 200, color=colour, roughness=0.25, metallic=0.85, emission=colour, strength=glow)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", -400, -100).outputs[0], lit, -100, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _two_sided(mat)
    mat.diffuse_color = (1.0, 0.75, 0.3, 1.0)
    return mat


def _cover_cannon(name):
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    nt.links.new(s.principled(-300, 200, color=(0.05, 0.05, 0.06), roughness=0.35, metallic=0.6,
                              emission=(0.05, 0.05, 0.06), strength=0.2), out.inputs["Surface"])
    mat.diffuse_color = (0.05, 0.05, 0.06, 1.0)
    return mat


def _cover_balloon(name):
    """The balloons (BALLOON): shiny latex in hues round mmdd_color (each its own mmdd_r; black stays black, each a
    shade of its own), their strings (mmdd_part 1) white."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1600, 400, "OBJECT").outputs["Color"]
    r = s.attribute("mmdd_r", -1600, 100).outputs[2]
    part = s.attribute("mmdd_part", -1600, -100).outputs[2]
    hue = s.node("ShaderNodeHueSaturation", -1200, 400)
    s.feed(hue.inputs["Hue"], m("MULTIPLY_ADD", r, 0.3, 0.35, x=-1400, y=300))
    s.feed(hue.inputs["Value"], m("MULTIPLY_ADD", r, 0.5, 0.75, x=-1400, y=150))
    s.feed(hue.inputs["Color"], tint)
    color = s.lerp(hue.outputs[0], (0.9, 0.9, 0.88), part, -800, 300)
    bsdf = s.principled(-500, 200, color=color, roughness=0.12, emission=color, strength=0.08)
    node = bsdf.node
    _set_input(node, ("Coat Weight", "Clearcoat"), 1.0)
    nt.links.new(bsdf, out.inputs["Surface"])
    _two_sided(mat)
    mat.diffuse_color = (0.9, 0.2, 0.3, 1.0)
    return mat


def _cover_curtain(name):
    """The curtain (CURTAIN): velvet in mmdd_color, dark where it faces the camera and bright where it turns away (the
    pile catching the light), a gold fringe along its bottom edge (mmdd_uv.y), as solid as mmdd_fade."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1600, 400, "OBJECT").outputs["Color"]
    fade = s.attribute("mmdd_fade", -1600, -500, "OBJECT").outputs[2]
    _u, v, _w = s.split(s.attribute("mmdd_uv", -1600, -200).outputs["Vector"], -1400, -200)
    facing = s.node("ShaderNodeLayerWeight", -1600, 100)
    facing.inputs["Blend"].default_value = 0.5
    pile = m("MULTIPLY_ADD", m("POWER", facing.outputs["Facing"], 1.5, x=-1400, y=100), 0.9, 0.6, x=-1200, y=100)
    velvet = s.scaled(tint, pile, -1000, 300)
    fringe = m("SUBTRACT", 1.0, s.smooth(v, 0.025, 0.04, -1200, -200), x=-1000, y=-200)
    color = s.lerp(velvet, (1.0, 0.72, 0.25), fringe, -800, 300)
    lit = s.principled(-500, 200, color=color, roughness=0.8, metallic=m("MULTIPLY", fringe, 0.8, x=-700, y=-100),
                       emission=color, strength=0.22)
    nt.links.new(s.mix_shader(fade, s.node("ShaderNodeBsdfTransparent", -500, -200).outputs[0], lit, -200, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _two_sided(mat)
    mat.diffuse_color = (0.5, 0.03, 0.04, 1.0)
    return mat


def _cover_flame(name):
    """The stage flames' columns of fire (pyro.py, FLAME): cartoon fire in bands, white-hot in the core, then yellow,
    orange and red, ragged tongues rolling up it (a noise on its height, mmdd_t, and the frame, mmdd_tick), hottest at
    its foot and where it faces the camera; see-through where it is too cool."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    t = s.attribute("mmdd_t", -1800, 0).outputs[2]
    u, _v, _w = s.split(s.attribute("mmdd_uv", -1800, -200).outputs["Vector"], -1600, -200)
    tick = s.attribute(FRONT_TICK, -1800, -400, "OBJECT").outputs[2]
    seed = s.attribute("mmdd_seed", -1800, -600, "OBJECT").outputs[2]
    a = m("MULTIPLY", u, 2.0 * math.pi, x=-1400, y=-200)
    point = s.combine(m("MULTIPLY", m("COSINE", a, x=-1200, y=-150), 1.4, x=-1000, y=-150),
                      m("MULTIPLY", m("SINE", a, x=-1200, y=-300), 1.4, x=-1000, y=-300),
                      m("SUBTRACT", m("MULTIPLY", t, 3.0, x=-1200, y=-450), m("MULTIPLY", tick, 0.18, x=-1200,
                                                                               y=-600), x=-1000, y=-450),
                      -800, -300)
    tongues = s.noise(point, 2.2, 2.0, -600, -300, w=seed)
    facing = s.node("ShaderNodeLayerWeight", -800, 300)
    facing.inputs["Blend"].default_value = 0.45
    core = m("SUBTRACT", 1.0, facing.outputs["Facing"], x=-600, y=300)
    heat = m("MULTIPLY", m("MULTIPLY", m("POWER", m("SUBTRACT", 1.0, t, x=-600, y=0), 0.9, x=-400, y=0),
                           m("MULTIPLY_ADD", tongues, 1.0, 0.3, x=-400, y=-300), x=-200, y=-100),
             m("MULTIPLY_ADD", core, 0.55, 0.45, x=-200, y=300), x=0, y=0)
    color = s.ramp(heat, ((0.0, (0.75, 0.12, 0.02)), (0.42, (1.0, 0.42, 0.06)), (0.6, (1.0, 0.78, 0.18)),
                          (0.78, (1.0, 0.95, 0.72))), 200, 200, constant=True)
    alpha = m("GREATER_THAN", heat, 0.22, x=200, y=-200)
    glow = s.emission(color, 2.5, 500, 200)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 500, -100).outputs[0], glow, 800, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _two_sided(mat)
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 0.5, 0.1, 0.8)
    return mat


def _cover_mirrorball(name):
    """The mirror ball (lights.py, MIRRORBALL): mirror tiles (its flat faces) catching the light as it turns, glowing a
    little so it shows in the dark."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    nt.links.new(s.principled(-300, 200, color=(0.92, 0.92, 0.96), roughness=0.08, metallic=1.0,
                              emission=(0.85, 0.88, 1.0), strength=0.35), out.inputs["Surface"])
    mat.diffuse_color = (0.9, 0.9, 0.95, 1.0)
    return mat


def _cover_spark(name):
    """The sparks of the iron flowers (SPARK): white hot, cooling to orange as mmdd_age goes 0 .. 1 (the share of
    their life in the air, or the pop of one that has landed), glowing, gone at the very end."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    age = s.attribute("mmdd_age", -1200, 0).outputs[2]
    color = s.lerp((1.0, 0.9, 0.62), (1.0, 0.38, 0.06), age, -900, 200)
    glow = s.emission(color, m("MULTIPLY_ADD", age, -5.0, 8.0, x=-900, y=-100), -600, 100)
    alpha = m("SUBTRACT", 1.0, s.smooth(age, 0.8, 1.0, -900, -300), x=-600, y=-300)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", -600, -100).outputs[0], glow, -300, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 0.7, 0.3, 1.0)
    return mat


def _cover_splat(name):
    """The blobs of paint (SPLAT): mmdd_color (the object's), wet and glossy, a little darker toward the rim (UV x)."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1200, 300, "OBJECT").outputs["Color"]
    u, _v, _w = s.split(s.node("ShaderNodeTexCoord", -1200, 0).outputs["UV"], -1000, 0)
    color = s.scaled(tint, m("MULTIPLY_ADD", u, -0.3, 1.0, x=-800, y=0), -600, 200)
    nt.links.new(s.principled(-300, 200, color=color, roughness=0.15, emission=color, strength=0.25),
                 out.inputs["Surface"])
    _two_sided(mat)
    mat.diffuse_color = (0.9, 0.2, 0.5, 1.0)
    return mat


def _cover_token(name):
    """The tokens (TOKEN): mmdd_color (the object's), metallic, flashing as they land (mmdd_age: the pop)."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1200, 300, "OBJECT").outputs["Color"]
    age = s.attribute("mmdd_age", -1200, 0).outputs[2]
    flash = m("MULTIPLY", m("MULTIPLY", age, m("SUBTRACT", 1.0, age, x=-1000, y=-100), x=-800, y=0), 4.0, x=-600, y=0)
    nt.links.new(s.principled(-300, 200, color=tint, roughness=0.25, metallic=0.8, emission=tint,
                              strength=m("MULTIPLY_ADD", flash, 8.0, 0.6, x=-500, y=-200)), out.inputs["Surface"])
    _two_sided(mat)
    mat.diffuse_color = (1.0, 0.8, 0.3, 1.0)
    return mat


def _cover_cut(name):
    """The card in front of the camera at the cuts of the chain of outfits (CUT): mmdd_color (the object's: white
    glows, black stays black), shown as much as mmdd_fade says. As mmdd_look (the object's) says (1.25, the magic
    trick's covers, a different one at each cut): 0 all of it, 1 a puff of white smoke, 2 a burst of confetti, 3 a
    shower of sparkles over a soft white."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    color = s.attribute("mmdd_color", -800, 200, "OBJECT").outputs["Color"]
    fade = s.attribute("mmdd_fade", -800, 0, "OBJECT").outputs[2]
    look = s.attribute("mmdd_look", -1800, -400, "OBJECT").outputs[2]
    where = s.node("ShaderNodeTexCoord", -2200, -800).outputs["Object"]
    # the smoke: soft clouds over most of the picture, thinning as it clears
    clouds = s.noise(where, 3.0, 6.0, -1800, -800)
    smoke = s.smooth(m("ADD", clouds, m("MULTIPLY", fade, 0.25, x=-1600, y=-1000), x=-1400, y=-900), 0.42, 0.6,
                     -1200, -900)
    # the confetti: dots in cells, each in a hue of its own
    bits = s.voronoi(where, 14.0, -1800, -1300)
    dot = m("LESS_THAN", bits.outputs["Distance"], 0.32, x=-1600, y=-1300)
    hue = s.node("ShaderNodeSeparateColor" if bpy.app.version >= (3, 3, 0) else "ShaderNodeSeparateRGB", -1600, -1500)
    nt.links.new(bits.outputs["Color"], hue.inputs[0])
    tint = s.node("ShaderNodeCombineColor" if bpy.app.version >= (3, 3, 0) else "ShaderNodeCombineHSV", -1400, -1500)
    if hasattr(tint, "mode"):
        tint.mode = "HSV"
    nt.links.new(hue.outputs[0], tint.inputs[0])
    tint.inputs[1].default_value = 0.75
    tint.inputs[2].default_value = 1.0
    # the sparkles: small bright points over a soft white
    sparks = s.voronoi(where, 30.0, -1800, -1800)
    spark = m("LESS_THAN", sparks.outputs["Distance"], 0.12, x=-1600, y=-1800)
    cover = m("ADD", m("ADD", m("MULTIPLY", m("COMPARE", look, 0.0, 0.5, x=-1000, y=-500), 1.0, x=-800, y=-500),
                       m("MULTIPLY", m("COMPARE", look, 1.0, 0.5, x=-1000, y=-700), smoke, x=-800, y=-700),
                       x=-600, y=-600),
              m("ADD", m("MULTIPLY", m("COMPARE", look, 2.0, 0.5, x=-1000, y=-1300), dot, x=-800, y=-1300),
                m("MULTIPLY", m("COMPARE", look, 3.0, 0.5, x=-1000, y=-1800), m("MAXIMUM", spark, 0.45, x=-800,
                                                                                   y=-1900), x=-800, y=-1800),
                x=-600, y=-1500), x=-400, y=-1000)
    shade = s.lerp(color, tint.outputs[0], m("COMPARE", look, 2.0, 0.5, x=-600, y=-1200), -400, 300)
    nt.links.new(s.mix_shader(m("MULTIPLY", fade, cover, x=-300, y=0, clamp=True),
                              s.node("ShaderNodeBsdfTransparent", -500, 0).outputs[0],
                              s.emission(shade, 4.0, -500, 200), -200, 100), out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 1.0, 1.0, 0.5)
    return mat


def _cover_print_rod(name):
    """The supports of the print (PRINT_ROD, printer.py): pale resin, glowing in the glow colour (mmdd_color, the
    object's) as hot as mmdd_heat says (1 just printed .. 0 cooled down), white hot at the hottest."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    heat = s.attribute("mmdd_heat", -1400, 0).outputs[2]
    tint = s.attribute("mmdd_color", -1400, 300, "OBJECT").outputs["Color"]
    hot = s.lerp(tint, (1.0, 0.86, 0.62), m("POWER", heat, 6.0, x=-1200, y=150), -1000, 300)
    glow = s.emission(hot, m("MULTIPLY", m("MULTIPLY", heat, heat, x=-1200, y=-100), 9.0, x=-1000, y=-100), -700, 100)
    resin = s.principled(-700, -300, color=(0.8, 0.78, 0.74), roughness=0.38)
    add = s.node("ShaderNodeAddShader", -400, 0)
    nt.links.new(resin, add.inputs[0])
    nt.links.new(glow, add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    mat.diffuse_color = (0.8, 0.78, 0.74, 1.0)
    return mat


def _cover_print_plate(name):
    """The build plate of the print (PRINT_PLATE, printer.py, 1.25): dark brushed metal with a fine grid of lines
    glowing in the glow colour (mmdd_color, the object's) across its top (the shape's UV 0 .. 1), brighter toward its
    middle, where she stands."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1600, 300, "OBJECT").outputs["Color"]
    u, v, _w = s.split(s.node("ShaderNodeTexCoord", -1600, -200).outputs["UV"], -1400, -200)

    def line(c, y):
        """1 on a line of the grid (40 across), 0 between them."""
        frac = m("FRACT", m("MULTIPLY", c, 40.0, x=-1200, y=y), x=-1000, y=y)
        return m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("SUBTRACT", frac, 0.5, x=-800, y=y), x=-600, y=y),
                                           0.0, 0.06, -400, y), x=-200, y=y)

    grid = m("MAXIMUM", line(u, -200), line(v, -500), x=0, y=-350)
    mid = m("SUBTRACT", 1.0, m("MULTIPLY", m("ADD", m("ABSOLUTE", m("SUBTRACT", u, 0.5, x=-800, y=-800), x=-600,
                                                      y=-800),
                                               m("ABSOLUTE", m("SUBTRACT", v, 0.5, x=-800, y=-950), x=-600, y=-950),
                                               x=-400, y=-850), 1.1, x=-200, y=-850, clamp=True), x=0, y=-850)
    glow = s.emission(tint, m("MULTIPLY", grid, m("MULTIPLY_ADD", mid, 2.5, 0.4, x=200, y=-850), x=400, y=-500),
                      600, -300)
    metal = s.principled(200, 200, color=(0.05, 0.055, 0.06), roughness=0.32, metallic=0.85)
    add = s.node("ShaderNodeAddShader", 800, 0)
    nt.links.new(metal, add.inputs[0])
    nt.links.new(glow, add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    mat.diffuse_color = (0.05, 0.055, 0.06, 1.0)
    return mat


def _cover_laser(name):
    """The laser heads, their beams and the spots where they hit (LASER, printer.py; mmdd_part 0, 1, 2): dark metal
    heads with a lens glowing in the glow colour (mmdd_color, the object's; mmdd_lens 1 on the lens), beams of light
    in it and spots of it nearly white; they cast no shadows."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    part = s.attribute("mmdd_part", -1400, 0).outputs[2]
    lens = s.attribute("mmdd_lens", -1400, -200).outputs[2]
    tint = s.attribute("mmdd_color", -1400, 300, "OBJECT").outputs["Color"]
    metal = s.principled(-1000, -500, color=(0.05, 0.05, 0.055), roughness=0.3, metallic=0.8)
    head = s.mix_shader(lens, metal, s.emission(tint, 8.0, -1000, -300), -700, -400)
    beam = s.emission(tint, 18.0, -1000, 0)
    spot = s.emission(s.lerp(tint, (1.0, 1.0, 1.0), 0.55, -1200, 300), 45.0, -1000, 200)
    light = s.mix_shader(m("GREATER_THAN", part, 1.5, x=-1000, y=400), beam, spot, -700, 100)
    nt.links.new(s.mix_shader(m("GREATER_THAN", part, 0.5, x=-700, y=300), head, light, -400, 0),
                 out.inputs["Surface"])
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 0.1, 0.05, 1.0)
    return mat


def _cover_slot(name):
    """The slot machine's cabinet and lever (SLOT, slot.py): each face's colour (Col), how metallic (Metal) and how
    bright (Glow) it is; the bulbs (Phase 0 or 1) light in turns as the object's mmdd_blink goes 0, 1, 0 ... and all of
    them, the sign and the buttons flash brighter with mmdd_jackpot."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    color = s.attribute("Col", -1600, 300).outputs["Color"]
    metal = s.attribute("Metal", -1600, 0).outputs[2]
    glow = s.attribute("Glow", -1600, -150).outputs[2]
    phase = s.attribute("Phase", -1600, -300).outputs[2]
    blink = s.attribute("mmdd_blink", -1600, -450, "OBJECT").outputs[2]
    jackpot = s.attribute("mmdd_jackpot", -1600, -600, "OBJECT").outputs[2]
    bulb = m("GREATER_THAN", phase, -0.5, x=-1400, y=-300)
    turn = m("SUBTRACT", 1.0, m("ABSOLUTE", m("SUBTRACT", blink, phase, x=-1400, y=-450), x=-1200, y=-450),
             x=-1000, y=-450, clamp=True)
    lit = m("MAXIMUM", m("MULTIPLY_ADD", turn, 0.85, 0.15, x=-800, y=-450), jackpot, x=-600, y=-450)
    share = m("ADD", 1.0, m("MULTIPLY", bulb, m("SUBTRACT", lit, 1.0, x=-400, y=-450), x=-200, y=-400), x=0, y=-400)
    strength = m("MULTIPLY", m("MULTIPLY", glow, share, x=200, y=-300), m("MULTIPLY_ADD", jackpot, 1.2, 1.0, x=0,
                                                                         y=-600), x=400, y=-400)
    nt.links.new(s.principled(700, 200, color=color, roughness=m("SUBTRACT", 0.4, m("MULTIPLY", metal, 0.22, x=200,
                                                                                        y=0), x=400, y=0),
                              metallic=metal, emission=color, strength=strength), out.inputs["Surface"])
    mat.diffuse_color = (0.62, 0.02, 0.03, 1.0)
    return mat


def _cover_coin(name):
    """The slot machine's coins (COIN): polished gold, a little brighter where they turn their face to the light."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    facing = s.node("ShaderNodeLayerWeight", -600, -200)
    facing.inputs["Blend"].default_value = 0.3
    nt.links.new(s.principled(-200, 200, color=(1.0, 0.68, 0.16), roughness=0.18, metallic=1.0,
                              emission=(1.0, 0.6, 0.12), strength=s.math("MULTIPLY_ADD", facing.outputs["Facing"],
                                                                         0.25, 0.05, x=-400, y=-200)),
                 out.inputs["Surface"])
    _two_sided(mat)
    mat.diffuse_color = (1.0, 0.68, 0.16, 1.0)
    return mat


def _cover_mist(name):
    """The totem's mist (MIST, totem.py): soft puffs of light in mmdd_color (the object's), brightest in their middle
    and fading out to their rims, ragged with a noise (its size a share of mmdd_height, the object's), as bright as
    each puff's mmdd_fade. It adds light: a glowing mist that piles up into the shape, in any order."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1600, 300, "OBJECT").outputs["Color"]
    fade = s.attribute("mmdd_fade", -1600, -500).outputs[2]
    height = s.attribute("mmdd_height", -1600, -700, "OBJECT").outputs[2]
    facing = s.node("ShaderNodeLayerWeight", -1600, 0)
    facing.inputs["Blend"].default_value = 0.5
    core = m("POWER", m("SUBTRACT", 1.0, facing.outputs["Facing"], x=-1400, y=0), 2.5, x=-1200, y=0)
    where = s.vmath("SCALE", s.node("ShaderNodeTexCoord", -1600, -250).outputs["Object"],
                    scale=m("DIVIDE", 3.0, m("MAXIMUM", height, 1e-3, x=-1400, y=-700), x=-1200, y=-700), x=-1200,
                    y=-250)
    rag = s.noise(where, 1.0, 3.0, -1000, -250)
    density = m("MULTIPLY", m("MULTIPLY", core, m("MULTIPLY_ADD", rag, 0.9, 0.4, x=-800, y=-250), x=-600, y=-100),
                fade, x=-400, y=-200)
    glow = s.emission(tint, m("MULTIPLY", density, 0.3, x=-200, y=-200), 0, 100)
    add = s.node("ShaderNodeAddShader", 300, 0)
    nt.links.new(s.node("ShaderNodeBsdfTransparent", 0, -100).outputs[0], add.inputs[0])
    nt.links.new(glow, add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    if hasattr(mat, "use_backface_culling"):
        mat.use_backface_culling = True
    mat.diffuse_color = (0.55, 0.65, 1.0, 0.3)
    return mat


def _cover_ghost_mist(name):
    """The ghost's mist (GHOST_MIST, ghost.py, on the cover pieces group): soft puffs of light in mmdd_color (the
    object's), brightest in their middle, coming up and fading out over their life (mmdd_age); it adds light."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1400, 300, "OBJECT").outputs["Color"]
    age = s.attribute("mmdd_age", -1400, -400).outputs[2]
    life = m("MULTIPLY", m("MULTIPLY", age, m("SUBTRACT", 1.0, age, x=-1200, y=-500), x=-1000, y=-400), 4.0, x=-800,
             y=-400)
    facing = s.node("ShaderNodeLayerWeight", -1400, 0)
    facing.inputs["Blend"].default_value = 0.5
    core = m("POWER", m("SUBTRACT", 1.0, facing.outputs["Facing"], x=-1200, y=0), 2.5, x=-1000, y=0)
    glow = s.emission(tint, m("MULTIPLY", m("MULTIPLY", core, life, x=-800, y=-100), 0.12, x=-600, y=-100), -300, 100)
    add = s.node("ShaderNodeAddShader", 0, 0)
    nt.links.new(s.node("ShaderNodeBsdfTransparent", -300, -100).outputs[0], add.inputs[0])
    nt.links.new(glow, add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    if hasattr(mat, "use_backface_culling"):
        mat.use_backface_culling = True
    mat.diffuse_color = (0.6, 0.75, 1.0, 0.3)
    return mat


def _cover_puppet_bar(name):
    """The marionette's control bar (PUPPET_BAR): dark lacquered wood with gold caps where the strings hang
    (mmdd_gold: the mesh's own attribute, 1 on the caps)."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    gold = s.attribute("mmdd_gold", -1000, -200).outputs[2]
    grain = s.noise(s.combine(s.math("MULTIPLY", s.split(s.node("ShaderNodeTexCoord", -1400, 200).outputs["Object"],
                                                          -1200, 200)[0], 40.0, x=-1000, y=300), 0.0, 0.0, -800, 200),
                    1.0, 4.0, -600, 200)
    wood = s.lerp((0.12, 0.05, 0.025), (0.28, 0.12, 0.05), grain, -400, 300)
    color = s.lerp(wood, (1.0, 0.72, 0.3), gold, -200, 200)
    nt.links.new(s.principled(100, 200, color=color, roughness=s.math("MULTIPLY_ADD", gold, -0.3, 0.45, x=-200,
                                                                         y=-100),
                              metallic=gold), out.inputs["Surface"])
    mat.diffuse_color = (0.2, 0.09, 0.04, 1.0)
    return mat


def _cover_puppet_string(name):
    """The marionette's strings (PUPPET_STRING): fine threads of light in mmdd_color (the object's)."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    tint = s.attribute("mmdd_color", -600, 200, "OBJECT").outputs["Color"]
    nt.links.new(s.emission(s.lerp(tint, (1.0, 1.0, 1.0), 0.35, -400, 200), 6.0, -100, 200), out.inputs["Surface"])
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 0.9, 0.7, 1.0)
    return mat


def _cover_screen(name):
    """The shadow play's screen (SCREEN): a sheet glowing with the lamp behind it in mmdd_color (the object's),
    brightest in its middle, the cloth's weave faintly in it; a dark wooden border (mmdd_frame)."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1400, 300, "OBJECT").outputs["Color"]
    frame = s.attribute("mmdd_frame", -1400, -500).outputs[2]
    uv = s.node("ShaderNodeTexCoord", -1600, 0).outputs["UV"]
    u, v, _w = s.split(uv, -1400, 0)
    du, dv = m("SUBTRACT", u, 0.5, x=-1200, y=0), m("SUBTRACT", v, 0.45, x=-1200, y=-150)
    middle = m("SUBTRACT", 1.0, m("MULTIPLY", m("ADD", m("MULTIPLY", du, du, x=-1000, y=0), m("MULTIPLY", dv, dv,
                                                                                              x=-1000, y=-150),
                                                x=-800, y=-50), 1.6, x=-600, y=-50), x=-400, y=-50, clamp=True)
    weave = s.noise(s.vmath("MULTIPLY", uv, (120.0, 120.0, 1.0), x=-1200, y=-300), 1.0, 1.0, -1000, -300)
    light = m("MULTIPLY", m("MULTIPLY_ADD", middle, 2.2, 0.6, x=-200, y=-50), m("MULTIPLY_ADD", weave, 0.15, 0.92,
                                                                               x=-800, y=-300), x=0, y=-100)
    glow = s.emission(tint, light, 300, 100)
    wood = s.principled(300, -300, color=(0.09, 0.04, 0.02), roughness=0.6)
    nt.links.new(s.mix_shader(frame, glow, wood, 600, 0), out.inputs["Surface"])
    mat.diffuse_color = (1.0, 0.85, 0.6, 1.0)
    return mat


def _cover_rod(name):
    """The shadow play's rods (ROD): thin dark bamboo."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    nt.links.new(s.principled(-200, 100, color=(0.05, 0.035, 0.02), roughness=0.5), out.inputs["Surface"])
    mat.diffuse_color = (0.05, 0.035, 0.02, 1.0)
    return mat


def _cover_oil_canvas(name):
    """The painting's canvas behind her (OIL_CANVAS): a dark warm ground laid on in broad strokes, lighter in its
    middle, under varnish."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    uv = s.node("ShaderNodeTexCoord", -1600, 0).outputs["UV"]
    u, v, _w = s.split(uv, -1400, 0)
    strokes = s.noise(s.combine(m("MULTIPLY", u, 9.0, x=-1200, y=0), m("MULTIPLY", v, 2.5, x=-1200, y=-150), 0.0,
                                -1000, 0), 1.0, 6.0, -800, 0)
    du, dv = m("SUBTRACT", u, 0.5, x=-1200, y=-300), m("SUBTRACT", v, 0.55, x=-1200, y=-450)
    middle = m("SUBTRACT", 1.0, m("MULTIPLY", m("ADD", m("MULTIPLY", du, du, x=-1000, y=-300), m("MULTIPLY", dv, dv,
                                                                                                 x=-1000, y=-450),
                                                x=-800, y=-350), 2.2, x=-600, y=-350), x=-400, y=-350, clamp=True)
    ground = s.ramp(m("ADD", m("MULTIPLY", strokes, 0.6, x=-600, y=0), m("MULTIPLY", middle, 0.5, x=-400, y=-200),
                      x=-200, y=-100), ((0.0, (0.03, 0.035, 0.025)), (0.5, (0.12, 0.09, 0.05)),
                                        (1.0, (0.32, 0.22, 0.11))), 0, 0)
    nt.links.new(s.principled(300, 100, color=ground, roughness=0.4), out.inputs["Surface"])
    mat.diffuse_color = (0.12, 0.09, 0.05, 1.0)
    return mat


def _cover_mirror_glass(name):
    """The mirror's glass (MIRROR_GLASS): clear with a faint blue cast, catching the light at a glance (a sheen where it
    turns away), a soft bright streak across it, flashing white with mmdd_flash (the object's) as the reflection
    changes."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    flash = s.attribute("mmdd_flash", -1400, -400, "OBJECT").outputs[2]
    u, v, _w = s.split(s.node("ShaderNodeTexCoord", -1600, 0).outputs["UV"], -1400, 0)
    streak = m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("SUBTRACT", m("ADD", u, m("MULTIPLY", v, 0.6, x=-1200, y=-100),
                                                                      x=-1000, y=0), 0.75, x=-800, y=0), x=-600, y=0),
                                         0.0, 0.08, -400, 0), x=-200, y=0)
    sheen = s.node("ShaderNodeLayerWeight", -800, -250)
    sheen.inputs["Blend"].default_value = 0.2
    light = m("ADD", m("ADD", m("MULTIPLY", streak, 0.25, x=0, y=0), m("MULTIPLY", sheen.outputs["Facing"], 0.35,
                                                                        x=-600, y=-250), x=200, y=-100),
              m("MULTIPLY", flash, 3.0, x=0, y=-400), x=400, y=-200)
    glow = s.emission(s.lerp((0.75, 0.85, 1.0), (1.0, 1.0, 1.0), flash, 200, 200), light, 500, 200)
    add = s.node("ShaderNodeAddShader", 900, 0)  # (it adds light: the reflection behind it shows through)
    nt.links.new(s.node("ShaderNodeBsdfTransparent", 500, -100).outputs[0], add.inputs[0])
    nt.links.new(glow, add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = (0.75, 0.85, 1.0, 0.2)
    return mat


def _cover_polaroid(name):
    """The polaroid (POLAROID): a white card, faintly glossy, and on it the photo's ground (mmdd_photo 1): a soft sky,
    pale blue at the top to pink at the bottom, a little of its own light."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    photo = s.attribute("mmdd_photo", -1000, -300).outputs[2]
    _u, v, _w = s.split(s.node("ShaderNodeTexCoord", -1200, 0).outputs["UV"], -1000, 0)
    sky = s.lerp((1.0, 0.72, 0.8), (0.62, 0.8, 1.0), v, -800, 100)
    color = s.lerp((0.95, 0.94, 0.9), sky, photo, -600, 200)
    nt.links.new(s.principled(-300, 200, color=color, roughness=0.35, emission=color, strength=0.25),
                 out.inputs["Surface"])
    _two_sided(mat)
    mat.diffuse_color = (0.95, 0.94, 0.9, 1.0)
    return mat


def _cover_chip(name):
    """A chip of the colour card (CHIP, photo.py; 1.51): a block of the chip object's own colour, flat and by its own
    light, so that it shows the colour its code says whatever the stage's light (lit like the card it came out
    paler than its code), and the colour's code (mmdd_ink 1) in dark ink."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    ink = s.attribute("mmdd_ink", -1000, -300).outputs[2]
    block = s.node("ShaderNodeObjectInfo", -1000, 100).outputs["Color"]
    color = s.lerp(block, (0.05, 0.05, 0.06), ink, -600, 200)
    nt.links.new(s.emission(color, 1.0, -300, 200), out.inputs["Surface"])
    _two_sided(mat)
    mat.diffuse_color = (0.82, 0.82, 0.8, 1.0)
    return mat


def _cover_reel(name):
    """A reel of the slot machine (REEL, slot.py): its symbols (Col), a little lit from within; as the object's
    mmdd_blur nears 1 they smear into streaks along the turn (stripes across the reel in their colours)."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    color = s.attribute("Col", -1400, 300).outputs["Color"]
    blur = s.attribute("mmdd_blur", -1400, -400, "OBJECT").outputs[2]
    across, _y, _z = s.split(s.node("ShaderNodeTexCoord", -1600, 0).outputs["Object"], -1400, 0)
    stripes = s.node("ShaderNodeTexNoise", -1200, 0, noise_dimensions="1D")
    s.feed(stripes.inputs["W"], m("MULTIPLY", across, 26.0, x=-1300, y=-150))
    stripes.inputs["Scale"].default_value = 1.0
    stripes.inputs["Detail"].default_value = 2.0
    streak = s.ramp(stripes.outputs["Fac"], ((0.3, (0.9, 0.86, 0.76)), (0.45, (0.8, 0.12, 0.08)),
                                             (0.55, (0.95, 0.85, 0.5)), (0.68, (0.25, 0.2, 0.18)),
                                             (0.8, (0.9, 0.86, 0.76))), -1000, 0)
    seen = s.lerp(color, streak, m("MULTIPLY", blur, 0.9, x=-1000, y=-400), -700, 200)
    nt.links.new(s.principled(-300, 200, color=seen, roughness=0.35, emission=seen, strength=0.3),
                 out.inputs["Surface"])
    mat.diffuse_color = (0.92, 0.88, 0.78, 1.0)
    return mat


# --------------------------------------------------------------------------- 1.17: the journeys (voyage.py)

EARTH_SUN = (0.85, -0.35, 0.4)  # where the Earth's sun is, in its own space (its top, Z, is where she dances)
VOYAGE_KINDS = ("EARTH", "EARTH_CLOUDS", "EARTH_AIR", "SPACE", "CLOUD_SHEET", "IRIS")


def _earth_day(s, n, x, y):
    """How much sun the Earth gets in the direction `n` (its own space): 0 at night .. 1 at noon, a soft dusk line."""
    length = math.sqrt(sum(c * c for c in EARTH_SUN))
    sun = tuple(c / length for c in EARTH_SUN)
    return s.smooth(s.vmath("DOT_PRODUCT", n, sun, x=x, y=y), -0.08, 0.3, x + 200, y)


def _cover_earth(name):
    """The Earth seen from space (EARTH, voyage.py) in its own light: seas and continents (a noise), ice at its poles
    (along Y: its top, Z, is where she dances), lit by a sun in the shader (EARTH_SUN) with a soft line between day and
    night, and the lights of towns on the night side."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    p = s.node("ShaderNodeTexCoord", -2600, 0).outputs["Object"]
    n = s.vmath("NORMALIZE", p, x=-2400, y=0)
    land_noise = s.node("ShaderNodeTexNoise", -2200, 300)
    s.feed(land_noise.inputs["Vector"], n)
    land_noise.inputs["Scale"].default_value = 1.6
    land_noise.inputs["Detail"].default_value = 10.0
    land_noise.inputs["Roughness"].default_value = 0.62
    shape = land_noise.outputs["Fac"]
    land = s.smooth(shape, 0.52, 0.55, -1900, 300)
    ground = s.ramp(shape, ((0.55, (0.05, 0.16, 0.04)), (0.62, (0.12, 0.2, 0.06)), (0.7, (0.35, 0.28, 0.13))), -1900,
                    500)
    ocean = s.lerp((0.006, 0.03, 0.11), (0.015, 0.07, 0.2), s.noise(n, 4.0, 4.0, -2200, -200), -1900, -100)
    color = s.lerp(ocean, ground, land, -1600, 300)
    _nx, ny, _nz = s.split(n, -2200, -500)
    ice = s.smooth(m("ABSOLUTE", ny, x=-2000, y=-500), 0.8, 0.86, -1800, -500)
    color = s.lerp(color, (0.8, 0.84, 0.9), ice, -1300, 300)
    day = _earth_day(s, n, -1800, -800)
    lit = s.scaled(color, m("MULTIPLY_ADD", day, 1.5, 0.02, x=-1300, y=-800), -1000, 300)
    # towns at night: a few cells of a fine pattern on the land, warm
    towns = s.voronoi(n, 120.0, -2200, -1100)
    tr, _tg, _tb = s.split(towns.outputs["Color"], -2000, -1300)
    dots = m("SUBTRACT", 1.0, s.smooth(towns.outputs["Distance"], 0.05, 0.3, -1800, -1100), x=-1600, y=-1100)
    town = m("MULTIPLY", m("MULTIPLY", dots, m("GREATER_THAN", tr, 0.7, x=-1800, y=-1300), x=-1400, y=-1150),
             m("MULTIPLY", land, m("SUBTRACT", 1.0, s.smooth(day, 0.0, 0.2, -1600, -900), x=-1400, y=-900),
               x=-1200, y=-1000), x=-1000, y=-1100)
    town = m("MULTIPLY", town, m("SUBTRACT", 1.0, ice, x=-1000, y=-1300), x=-800, y=-1150)
    light = s.add(lit, s.scaled((1.0, 0.62, 0.28), m("MULTIPLY", town, 0.9, x=-600, y=-1150), -400, -1000), -200, 300)
    nt.links.new(s.emission(light, 1.0, 100, 300), out.inputs["Surface"])
    _no_shadow(mat)
    mat.diffuse_color = (0.05, 0.2, 0.45, 1.0)
    return mat


def _cover_earth_clouds(name):
    """The Earth's clouds (EARTH_CLOUDS): white where a noise says, clear elsewhere, swirled round her spot (the top)
    into a storm that closes right over it (no stage to be seen from up there); lit by the Earth's sun."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    n = s.vmath("NORMALIZE", s.node("ShaderNodeTexCoord", -2400, 0).outputs["Object"], x=-2200, y=0)
    nx, ny, nz = s.split(n, -2000, -300)
    off = s.vmath("LENGTH", s.combine(nx, ny, 0.0, -1800, -300), x=-1600, y=-300)
    swirl = m("MULTIPLY", m("POWER", m("MAXIMUM", m("SUBTRACT", 1.0, m("DIVIDE", off, 0.25, x=-1400, y=-300),
                                                    x=-1200, y=-300), 0.0, x=-1000, y=-300), 2.0, x=-800, y=-300),
              7.0, x=-600, y=-300)
    turn = s.node("ShaderNodeVectorRotate", -400, 0, rotation_type="Z_AXIS")
    s.feed(turn.inputs["Vector"], n)
    s.feed(turn.inputs["Angle"], swirl)
    raw = s.noise(turn.outputs["Vector"], 3.5, 8.0, -200, 0)
    puffs = s.smooth(raw, 0.5, 0.68, 0, 0)
    storm = s.smooth(nz, 0.999, 0.99985, 0, -300)  # (a small deck right over her spot: no stage seen from up there)
    cloud = m("MAXIMUM", puffs, storm, x=200, y=-100)
    day = _earth_day(s, n, 0, -600)
    # (not one flat white: brighter tops and greyer folds, as the swirled noise goes, and small puffs that show
    # when the camera is close above them)
    fine = s.noise(turn.outputs["Vector"], 900.0, 4.0, -200, -600)
    shade = m("MULTIPLY", m("MULTIPLY_ADD", raw, 0.6, 0.62, x=200, y=-400),
              m("MULTIPLY_ADD", fine, 0.5, 0.75, x=200, y=-600), x=400, y=-500)
    white = s.emission(s.scaled((0.95, 0.96, 1.0), shade, 400, -400), m("MULTIPLY_ADD", day, 1.2, 0.04, x=400, y=-600),
                       600, -400)
    nt.links.new(s.mix_shader(cloud, s.node("ShaderNodeBsdfTransparent", 600, -200).outputs[0], white, 900, 0),
                 out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    if hasattr(mat, "use_backface_culling"):
        mat.use_backface_culling = True
    mat.diffuse_color = (0.95, 0.96, 1.0, 0.5)
    return mat


def _cover_earth_air(name):
    """The glow of the Earth's air (EARTH_AIR): a rim of blue light round its edge, brighter on the day side."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    facing = s.node("ShaderNodeLayerWeight", -1200, 200)
    facing.inputs["Blend"].default_value = 0.2
    rim = m("POWER", facing.outputs["Facing"], 3.0, x=-1000, y=200)
    n = s.vmath("NORMALIZE", s.node("ShaderNodeTexCoord", -1400, -200).outputs["Object"], x=-1200, y=-200)
    day = _earth_day(s, n, -1000, -200)
    glow = s.emission((0.3, 0.55, 1.0), m("MULTIPLY", rim, m("MULTIPLY_ADD", day, 2.6, 0.4, x=-600, y=-200),
                                          x=-400, y=0), -200, 0)
    add = s.node("ShaderNodeAddShader", 200, 0)
    nt.links.new(s.node("ShaderNodeBsdfTransparent", 0, -200).outputs[0], add.inputs[0])
    nt.links.new(glow, add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    if hasattr(mat, "use_backface_culling"):
        mat.use_backface_culling = True
    mat.diffuse_color = (0.3, 0.55, 1.0, 0.3)
    return mat


def _cover_space(name):
    """The sky round the Earth (SPACE), seen from inside: black, stars, a faint band of the galaxy."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    d = s.vmath("NORMALIZE", s.node("ShaderNodeTexCoord", -2400, 0).outputs["Object"], x=-2200, y=0)
    stars = m("ADD", _star_field(s, d, 60.0, 0.35, 0.09, 3.0, 0.0, -2000, 0),
              _star_field(s, d, 180.0, 0.5, 0.1, 1.2, 0.0, -2000, -800), x=-400, y=0)
    dx, _dy, dz = s.split(d, -2000, -1600)
    band = m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("ADD", dz, m("MULTIPLY", dx, 0.4, x=-1800, y=-1700),
                                                       x=-1600, y=-1600), x=-1400, y=-1600), 0.0, 0.3, -1200, -1600),
                  x=-1000, y=-1600)
    haze = m("MULTIPLY", band, s.noise(d, 3.0, 6.0, -1200, -1900), x=-800, y=-1700)
    glow = s.add(s.combine(stars, stars, stars, -200, 0),
                 s.scaled((0.35, 0.3, 0.55), m("MULTIPLY", haze, 0.25, x=-600, y=-1700), -400, -1700), 0, -200)
    nt.links.new(s.emission(glow, 1.0, 200, 0), out.inputs["Surface"])
    _no_shadow(mat)
    mat.diffuse_color = (0.0, 0.0, 0.02, 1.0)
    return mat


def _cover_cloud_sheet(name):
    """The clouds' sheet in front of the lens (CLOUD_SHEET): as the object's mmdd_white goes 0 .. 1 billows of cloud
    close in until the picture is all white, and clear the other way; they swell out from the middle as its mmdd_zoom
    grows (the camera flying through them), drifting with its mmdd_drift."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    white = s.attribute("mmdd_white", -1600, 200, "OBJECT").outputs[2]
    drift = s.attribute("mmdd_drift", -1600, 0, "OBJECT").outputs[2]
    zoom = s.attribute("mmdd_zoom", -1600, -500, "OBJECT").outputs[2]
    u, v, _w = s.split(s.node("ShaderNodeTexCoord", -1800, -200).outputs["UV"], -1600, -200)
    scale = m("DIVIDE", 3.0, m("MAXIMUM", zoom, 0.05, x=-1400, y=-500), x=-1200, y=-500)
    where = s.combine(m("MULTIPLY", m("SUBTRACT", u, 0.5, x=-1400, y=-200), scale, x=-1200, y=-200),
                      m("MULTIPLY", m("SUBTRACT", v, 0.5, x=-1400, y=-350), scale, x=-1200, y=-350), 0.0, -1000,
                      -250)
    billow = s.noise(where, 2.0, 6.0, -800, -250, w=drift)
    cover = m("MULTIPLY_ADD", billow, 1.6, m("MULTIPLY_ADD", white, 2.6, -1.6, x=-800, y=200), x=-600, y=0,
              clamp=True)
    color = s.scaled((0.93, 0.95, 1.0), m("MULTIPLY_ADD", billow, 0.8, 0.55, x=-600, y=-300), -400, -300)
    nt.links.new(s.mix_shader(cover, s.node("ShaderNodeBsdfTransparent", -200, -100).outputs[0],
                              s.emission(color, 1.0, -200, -300), 0, 0), out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    _two_sided(mat)
    mat.diffuse_color = (0.93, 0.95, 1.0, 0.5)
    return mat


def _cover_iris(name):
    """The iris closing over the picture (IRIS): black outside a circle round the middle as big as the object's
    mmdd_iris says (1: the whole picture clear .. 0: all black), the picture as wide as its mmdd_aspect."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    iris = s.attribute("mmdd_iris", -1400, 200, "OBJECT").outputs[2]
    aspect = s.attribute("mmdd_aspect", -1400, 0, "OBJECT").outputs[2]
    u, v, _w = s.split(s.node("ShaderNodeTexCoord", -1600, -200).outputs["UV"], -1400, -200)
    x = m("MULTIPLY", m("SUBTRACT", u, 0.5, x=-1200, y=-200), aspect, x=-1000, y=-200)
    y = m("SUBTRACT", v, 0.5, x=-1200, y=-350)
    corner = m("MULTIPLY", m("SQRT", m("MULTIPLY_ADD", aspect, aspect, 1.0, x=-1200, y=0), x=-1000, y=0), 0.5,
               x=-800, y=0)
    r = m("DIVIDE", s.vmath("LENGTH", s.combine(x, y, 0.0, -800, -250), x=-600, y=-250), corner, x=-400, y=-150)
    black = s.smooth(r, m("SUBTRACT", iris, 0.04, x=-400, y=200), m("ADD", iris, 0.01, x=-400, y=50), -200, 0)
    nt.links.new(s.mix_shader(black, s.node("ShaderNodeBsdfTransparent", 0, -100).outputs[0],
                              s.emission((0.0, 0.0, 0.0), 1.0, 0, -300), 300, 0), out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    _two_sided(mat)
    mat.diffuse_color = (0.0, 0.0, 0.0, 0.5)
    return mat


def remove_voyage_materials():
    """The journeys' materials no object uses any more."""
    for kind in VOYAGE_KINDS:
        mat = bpy.data.materials.get(_cover_name(kind))
        if mat is not None and mat.users == 0:
            bpy.data.materials.remove(mat)


# --------------------------------------------------------------------------- 1.18: the multiple exposure (echo.py)

ECHO_PALETTE = ((0.0, (1.0, 0.08, 0.55)), (0.2, (1.0, 0.42, 0.04)), (0.38, (1.0, 0.88, 0.08)),
                (0.55, (0.35, 1.0, 0.18)), (0.72, (0.08, 0.82, 1.0)), (0.88, (0.55, 0.18, 1.0)))  # 1960s psychedelia
ECHO_TINT = "MMDD Echo Tint"  # the one colour (the glow colour) ...
ECHO_MONO = "MMDD Echo Mono"  # ... and how much it is used instead of the palette (1 with One Colour)
ECHO_OF = "mmd_disperse_echo_of"  # on the multiple exposure's materials: "image|UV map" of the texture whose alpha cuts
# them out ("" for the one without)


def _cover_echo(name, image=None, uv=""):
    """The multiple exposure's copies (ECHO, echo.py): light in a colour by the copy's number (mmdd_echo, an attribute
    of the instance) through the palette, or the one colour (ECHO_TINT, as much as ECHO_MONO), brighter towards its
    outline, as much as its mmdd_fade, and as much as the alpha of `image` (read through UV map `uv`, the active one
    when "") when there is one: the cut-out texture of the material it stands in for (hair cards, lace, lashes), so
    only what shows of her glows; it adds light, so where they overlap they glow brighter."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    number = s.attribute("mmdd_echo", -1600, 200, "INSTANCER").outputs[2]
    fade = s.attribute("mmdd_fade", -1600, -100, "INSTANCER").outputs[2]
    palette = s.ramp(number, ECHO_PALETTE, -1400, 300, constant=True)
    tint = s.node("ShaderNodeRGB", -1400, 0)
    tint.name = ECHO_TINT
    tint.outputs[0].default_value = (1.0, 0.6, 0.9, 1.0)
    mono = s.node("ShaderNodeValue", -1400, -150)
    mono.name = ECHO_MONO
    mono.outputs[0].default_value = 0.0
    color = s.lerp(palette, tint.outputs[0], mono.outputs[0], -1100, 200)
    facing = s.node("ShaderNodeLayerWeight", -1400, -400)
    facing.inputs["Blend"].default_value = 0.5
    rim = m("POWER", facing.outputs["Facing"], 3.0, x=-1200, y=-400)  # (light at the outline, the inside see-through)
    strength = m("MULTIPLY", fade, m("MULTIPLY_ADD", rim, 0.8, 0.03, x=-1000, y=-400), x=-900, y=-200)
    if image is not None:
        tex = s.node("ShaderNodeTexImage", -1400, -700, image=image)
        if uv:
            s.feed(tex.inputs["Vector"], s.node("ShaderNodeUVMap", -1600, -700, uv_map=uv).outputs[0])
        strength = m("MULTIPLY", strength, tex.outputs["Alpha"], x=-800, y=-400)
    add = s.node("ShaderNodeAddShader", -300, 0)
    nt.links.new(s.node("ShaderNodeBsdfTransparent", -600, -200).outputs[0], add.inputs[0])
    nt.links.new(s.emission(color, strength, -600, 100), add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    for flag in ("use_transparency_overlap", "show_transparent_back"):  # only the nearest layer of a copy shows (long
        if hasattr(mat, flag):  # hair is cards over cards: they would all add up to a blaze)
            setattr(mat, flag, False)
    _no_shadow(mat)
    _two_sided(mat)
    mat.diffuse_color = (1.0, 0.4, 0.8, 0.4)
    mat[ECHO_OF] = "%s|%s" % (image.name, uv) if image is not None else ""
    return mat


def _alpha_image(mat):
    """(image, UV map name or "") of the texture whose alpha cuts material `mat` out: the one behind its alpha
    (_alpha_source), followed back through what that runs through; (None, "") when there is none."""
    nt = mat.node_tree if mat is not None and mat.use_nodes else None
    socket = _alpha_source(nt) if nt is not None else None
    todo, seen = [socket.node] if socket is not None else [], set()
    while todo:
        node = todo.pop()
        if node.name in seen:
            continue
        seen.add(node.name)
        if node.bl_idname == "ShaderNodeTexImage" and node.image is not None:
            vector = node.inputs.get("Vector")
            source = vector.links[0].from_node if vector is not None and vector.links else None
            return node.image, source.uv_map if source is not None and source.bl_idname == "ShaderNodeUVMap" else ""
        todo.extend(link.from_node for sock in node.inputs for link in sock.links)
    return None, ""


def echo_material(source):
    """The material a copy of the multiple exposure shows where she shows `source` (one of her materials): the ECHO
    light, cut out as `source` is (one material for each cut-out texture, made on first use)."""
    image, uv = _alpha_image(source)
    if image is None:
        return ensure_cover_material("ECHO")
    key = "%s|%s" % (image.name, uv)
    found = next((m for m in bpy.data.materials if m.get(ECHO_OF) == key), None)
    if found is not None:
        return found
    base = "%s %s" % (_cover_name("ECHO"), image.name[:24])
    name, n = base, 1
    while bpy.data.materials.get(name) is not None:
        n += 1
        name = "%s %d" % (base, n)
    return _cover_echo(name, image, uv)


def echo_materials():
    """All the multiple exposure's materials."""
    return [m for m in bpy.data.materials if m.get(ECHO_OF) is not None]


def update_echo(style, tint):
    """The multiple exposure's colours, on all its materials: the palette (PSYCHEDELIC) or `tint` for all (MONO)."""
    for mat in echo_materials():
        nt = mat.node_tree
        if nt is None:
            continue
        if nt.nodes.get(ECHO_TINT) is not None:
            nt.nodes[ECHO_TINT].outputs[0].default_value = tuple(tint[:3]) + (1.0,)
        if nt.nodes.get(ECHO_MONO) is not None:
            nt.nodes[ECHO_MONO].outputs[0].default_value = 1.0 if style == "MONO" else 0.0


# --------------------------------------------------------------------------- 1.26: the rainbow afterimages (afterimage.py)

AFTER_TINT = "MMDD After Tint"  # the one colour (the glow colour) ...
AFTER_MONO = "MMDD After Mono"  # ... how much it is used instead of the rainbow ...
AFTER_GLOW = "MMDD After Glow"  # ... and how brightly they glow
AFTER_OF = "mmd_disperse_after_of"  # on the afterimages' materials: "image|UV map" of the texture whose alpha cuts
# them out ("" for the one without)
AFTER_FILL = 0.3  # how much an afterimage glows inside its outline ...
AFTER_RIM = 1.4  # ... and how much more at it
AFTER_SATURATION = 0.85


def _cover_after(name, image=None, uv=""):
    """The rainbow afterimages (AFTER, afterimage.py): light in the hue each one carries (mmdd_after_hue, a geometry
    attribute: round the colour wheel) or in the one colour (AFTER_TINT, as much as AFTER_MONO), faint inside and
    bright at its outline, as much as its mmdd_after_fade and AFTER_GLOW, and as much as the alpha of `image` (read
    through UV map `uv`, the active one when "") when there is one: the cut-out texture of the material it stands in
    for, so only what shows of her glows. It adds light: where they overlap they glow brighter."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    hue = s.attribute("mmdd_after_hue", -1600, 300).outputs[2]  # (cover_nodes.ATTR_AFTER_HUE, ATTR_AFTER_FADE)
    fade = s.attribute("mmdd_after_fade", -1600, -100).outputs[2]
    wheel = s.node("ShaderNodeCombineColor", -1400, 300, mode="HSV")
    s.feed(wheel.inputs[0], hue)
    wheel.inputs[1].default_value = AFTER_SATURATION
    wheel.inputs[2].default_value = 1.0
    tint = s.node("ShaderNodeRGB", -1400, 0)
    tint.name = AFTER_TINT
    tint.outputs[0].default_value = (0.3, 1.0, 0.8, 1.0)
    mono = s.node("ShaderNodeValue", -1400, -150)
    mono.name = AFTER_MONO
    mono.outputs[0].default_value = 0.0
    glow = s.node("ShaderNodeValue", -1400, -300)
    glow.name = AFTER_GLOW
    glow.outputs[0].default_value = 1.0
    color = s.lerp(wheel.outputs[0], tint.outputs[0], mono.outputs[0], -1100, 200)
    facing = s.node("ShaderNodeLayerWeight", -1400, -500)
    facing.inputs["Blend"].default_value = 0.5
    rim = m("POWER", facing.outputs["Facing"], 2.0, x=-1200, y=-500)
    strength = m("MULTIPLY", m("MULTIPLY", fade, glow.outputs[0], x=-1000, y=-200),
                 m("MULTIPLY_ADD", rim, AFTER_RIM, AFTER_FILL, x=-1000, y=-500), x=-800, y=-300)
    if image is not None:
        tex = s.node("ShaderNodeTexImage", -1400, -800, image=image)
        if uv:
            s.feed(tex.inputs["Vector"], s.node("ShaderNodeUVMap", -1600, -800, uv_map=uv).outputs[0])
        strength = m("MULTIPLY", strength, tex.outputs["Alpha"], x=-600, y=-500)
    add = s.node("ShaderNodeAddShader", -300, 0)
    nt.links.new(s.node("ShaderNodeBsdfTransparent", -600, -200).outputs[0], add.inputs[0])
    nt.links.new(s.emission(color, strength, -600, 100), add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    for flag in ("use_transparency_overlap", "show_transparent_back"):  # only the nearest layer of each shows (hair
        if hasattr(mat, flag):  # cards over cards would add up to a blaze)
            setattr(mat, flag, False)
    _no_shadow(mat)
    _two_sided(mat)
    mat.diffuse_color = (0.3, 1.0, 0.8, 0.4)
    mat[AFTER_OF] = "%s|%s" % (image.name, uv) if image is not None else ""
    return mat


def after_material(source):
    """The material an afterimage shows where she shows `source` (one of her materials): the AFTER light, cut out as
    `source` is (one material for each cut-out texture, made on first use)."""
    image, uv = _alpha_image(source)
    if image is None:
        return ensure_cover_material("AFTER")
    key = "%s|%s" % (image.name, uv)
    found = next((m for m in bpy.data.materials if m.get(AFTER_OF) == key), None)
    if found is not None:
        return found
    base = "%s %s" % (_cover_name("AFTER"), image.name[:24])
    name, n = base, 1
    while bpy.data.materials.get(name) is not None:
        n += 1
        name = "%s %d" % (base, n)
    return _cover_after(name, image, uv)


def after_materials():
    """All the afterimages' materials."""
    return [m for m in bpy.data.materials if m.get(AFTER_OF) is not None]


def update_after(style, tint, glow):
    """The afterimages' colours on all their materials: round the colour wheel (RAINBOW) or `tint` for all (MONO),
    as bright as `glow`."""
    for mat in after_materials():
        nodes = mat.node_tree.nodes if mat.node_tree else {}
        if nodes.get(AFTER_TINT) is not None:
            nodes[AFTER_TINT].outputs[0].default_value = tuple(tint[:3]) + (1.0,)
        if nodes.get(AFTER_MONO) is not None:
            nodes[AFTER_MONO].outputs[0].default_value = 1.0 if style == "MONO" else 0.0
        if nodes.get(AFTER_GLOW) is not None:
            nodes[AFTER_GLOW].outputs[0].default_value = glow


# --------------------------------------------------------------------------- 1.26: gems (the crown, the particles)

CROWN_COLOR = "MMDD Crown Color"
GEM_MATERIAL = "MMD Disperse Gem"


def _wheel(s, hue, saturation, x, y):
    """A colour round the colour wheel (hue 0 .. 1), full value."""
    n = s.node("ShaderNodeCombineColor", x, y, mode="HSV")
    s.feed(n.inputs[0], hue)
    n.inputs[1].default_value = saturation
    n.inputs[2].default_value = 1.0
    return n.outputs[0]


def _gem_bsdf(s, color, emission, normal, x, y):
    """A glossy gem: Principled BSDF in `color`, a glassy shine (high specular, a clear coat), lit by `emission`."""
    n = s.node("ShaderNodeBsdfPrincipled", x, y)
    s.feed(n.inputs["Base Color"], color)
    _set_input(n, ("Roughness",), 0.05)
    _set_input(n, ("Metallic",), 0.15)
    _set_input(n, ("Specular IOR Level", "Specular"), 1.0)
    _set_input(n, ("Coat Weight", "Clearcoat"), 1.0)
    _set_input(n, ("Coat Roughness", "Clearcoat Roughness"), 0.02)
    s.feed(n.inputs.get("Emission Color") or n.inputs.get("Emission"), emission)
    _set_input(n, ("Emission Strength",), 1.0)
    if normal is not None:
        s.feed(n.inputs["Normal"], normal)
    return n


def _cover_crown(name):
    """The gem crown (CROWN, crown.py): cut crystal in the crown colour (CROWN_COLOR, set by update_crown): glossy
    facets (its faces are flat), lit from inside and more at the facets turning away, rainbow fire there, flashing as
    the object's mmdd_crown_flash says and showing as much as its mmdd_crown_fade."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    color = s.node("ShaderNodeRGB", -1600, 400)
    color.name = CROWN_COLOR
    color.outputs[0].default_value = (0.55, 0.85, 1.0, 1.0)
    flash = s.attribute("mmdd_crown_flash", -1600, 100, "OBJECT").outputs[2]
    fade = s.attribute("mmdd_crown_fade", -1600, -100, "OBJECT").outputs[2]
    facing = s.node("ShaderNodeLayerWeight", -1600, -300)
    facing.inputs["Blend"].default_value = 0.3
    face = facing.outputs["Facing"]
    _px, _py, pz = s.split(s.node("ShaderNodeTexCoord", -1800, -600).outputs["Object"], -1600, -600)
    hue = m("FRACT", m("MULTIPLY_ADD", face, 1.6, m("MULTIPLY", pz, 2.5, x=-1400, y=-600), x=-1200, y=-400),
            x=-1000, y=-400)
    fire = s.scaled(_wheel(s, hue, 0.7, -800, -400), m("POWER", face, 1.5, x=-1000, y=-600), -600, -400)
    inside = m("MULTIPLY_ADD", flash, 6.0, m("MULTIPLY_ADD", face, 1.0, 0.22, x=-1200, y=0), x=-1000, y=100)
    glow = s.add(s.scaled(color.outputs[0], inside, -800, 200), fire, -400, 0)
    bsdf = _gem_bsdf(s, color.outputs[0], glow, None, -100, 100)
    nt.links.new(s.mix_shader(fade, s.node("ShaderNodeBsdfTransparent", -100, -300).outputs[0], bsdf.outputs[0], 400,
                              0), out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = (0.55, 0.85, 1.0, 1.0)
    return mat


def update_crown(color):
    mat = bpy.data.materials.get(_cover_name("CROWN"))
    node = mat.node_tree.nodes.get(CROWN_COLOR) if mat is not None and mat.node_tree else None
    if node is not None:
        node.outputs[0].default_value = tuple(color[:3]) + (1.0,)
        mat.diffuse_color = tuple(color[:3]) + (1.0,)


def ensure_gem_material():
    """Gems (the particle shape GEM): cut gems, each its own colour round the wheel (the instance's random number)
    leaning to the particle colour (MMDD_Color), glossy facets (its faces are flat), lit from inside, rainbow fire at
    its outline and a glint as a facet turns square to the camera, as bright as MMDD_Strength."""
    mat, nt, out = _fresh(GEM_MATERIAL)
    if mat is None:
        return bpy.data.materials[GEM_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    rnd = s.node("ShaderNodeObjectInfo", -1600, 0).outputs["Random"]
    tint = s.node("ShaderNodeRGB", -1600, 400)
    tint.name = tint.label = "MMDD_Color"
    strength = s.node("ShaderNodeValue", -1600, -200)
    strength.name = strength.label = "MMDD_Strength"
    color = s.lerp(tint.outputs[0], _wheel(s, rnd, 0.75, -1400, 100), 0.6, -1200, 300)
    facing = s.node("ShaderNodeLayerWeight", -1600, -400)
    facing.inputs["Blend"].default_value = 0.3
    face = facing.outputs["Facing"]
    square = s.smooth(m("SUBTRACT", 1.0, face, x=-1400, y=-500), 0.8, 1.0, -1200, -500)
    fire = s.scaled(_wheel(s, m("FRACT", m("MULTIPLY_ADD", face, 1.5, m("MULTIPLY", rnd, 3.0, x=-1400, y=-800),
                                           x=-1200, y=-700), x=-1000, y=-700), 0.7, -800, -700),
                    m("POWER", face, 2.0, x=-1000, y=-900), -600, -700)
    lit = m("MULTIPLY", m("MULTIPLY_ADD", square, 3.0, 0.4, x=-1000, y=-500), strength.outputs[0], x=-800, y=-400)
    glow = s.add(s.scaled(color, lit, -600, 0), s.scaled(fire, 0.8, -400, -700), -300, -200)
    nt.links.new(_gem_bsdf(s, color, glow, None, 0, 0).outputs[0], out.inputs["Surface"])
    mat.diffuse_color = (0.7, 0.85, 1.0, 1.0)
    return mat


GEM_TILT = 0.35  # turn to gem: how far each facet tilts the normal (its own way) ...
GEM_EDGE = 0.035  # ... how wide the light along the facets' edges is (a share of a facet) ...
GEM_GLINTS = 0.07  # ... and the share of the small cells that glint


def _gem(nt, near, rest, x, y):
    """The surface turns to cut gem in patches (Pokémon's Terastallization): flat facets (Voronoi cells of the rest
    position, each tilting the normal its own way), glossy, in the surface colour shading a little from facet to
    facet, lit from inside along the facets' edges, rainbow fire where the facets turn away from the camera and glints
    twinkling over it (SURFACE + " Gem Color" is the colour, " Gem Facets" / " Gem Edges" / " Gem Glints" the cells,
    sized by update_surface). Returns (factor, shader)."""
    fac = _creeping(nt, near, rest, 0.3, 0.65, x, y + 400)

    def n(idname, name, xx, yy, **props):
        return _new(nt, idname, "%s Gem %s" % (SURFACE, name), xx, yy, **props)

    def m(op, a, b=None, c=None, xx=0, yy=0, clamp=False):
        return _math(nt, SURFACE + " Gem", op, a, b, c, x=xx, y=yy, clamp=clamp)

    def v(op, a, b=None, scale=None, xx=0, yy=0):
        node = n("ShaderNodeVectorMath", "%s %d %d" % (op, xx, yy), xx, yy, operation=op)
        _feed(nt, node.inputs[0], a)
        if b is not None:
            _feed(nt, node.inputs[1], b)
        if scale is not None:
            _feed(nt, node.inputs[3], scale)
        return node.outputs["Vector"]

    facets = n("ShaderNodeTexVoronoi", "Facets", x - 2100, y - 100, voronoi_dimensions="3D", feature="F1")
    nt.links.new(rest, facets.inputs["Vector"])
    edges = n("ShaderNodeTexVoronoi", "Edges", x - 2100, y - 400, voronoi_dimensions="3D",
              feature="DISTANCE_TO_EDGE")
    nt.links.new(rest, edges.inputs["Vector"])
    glints = n("ShaderNodeTexVoronoi", "Glints", x - 2100, y - 1100, voronoi_dimensions="3D", feature="F1")
    nt.links.new(rest, glints.inputs["Vector"])
    cell = facets.outputs["Color"]
    split = n("ShaderNodeSeparateXYZ", "Cell", x - 1900, y - 100)
    nt.links.new(cell, split.inputs[0])
    cr, cg, cb = split.outputs[0], split.outputs[1], split.outputs[2]
    # each facet tilts the normal its own way
    geometry = n("ShaderNodeNewGeometry", "Geometry", x - 1900, y - 700)
    tilt = v("SCALE", v("SUBTRACT", cell, (0.5, 0.5, 0.5), xx=x - 1700, yy=y - 600), scale=2.0 * GEM_TILT,
             xx=x - 1500, yy=y - 600)
    normal = v("NORMALIZE", v("ADD", geometry.outputs["Normal"], tilt, xx=x - 1300, yy=y - 700), xx=x - 1100,
               yy=y - 700)
    # the colour, a little different from facet to facet
    color = n("ShaderNodeRGB", "Color", x - 1500, y + 200)
    color.outputs[0].default_value = (0.55, 0.85, 1.0, 1.0)
    shade = n("ShaderNodeHueSaturation", "Shade", x - 1100, y + 100)
    _feed(nt, shade.inputs["Hue"], m("MULTIPLY_ADD", cg, 0.3, 0.35, xx=x - 1300, yy=y + 50))
    shade.inputs["Saturation"].default_value = 1.5
    _feed(nt, shade.inputs["Value"], m("MULTIPLY_ADD", cr, 0.75, 0.4, xx=x - 1300, yy=y - 100))
    nt.links.new(color.outputs[0], shade.inputs["Color"])
    # rainbow fire where a facet turns away from the camera
    facing = n("ShaderNodeLayerWeight", "Facing", x - 900, y - 700)
    facing.inputs["Blend"].default_value = 0.35
    nt.links.new(normal, facing.inputs["Normal"])
    face = facing.outputs["Facing"]
    wheel = n("ShaderNodeCombineColor", "Fire Color", x - 500, y - 800, mode="HSV")
    _feed(nt, wheel.inputs[0], m("FRACT", m("MULTIPLY_ADD", face, 1.8, cb, xx=x - 900, yy=y - 900),
                                 xx=x - 700, yy=y - 900))
    wheel.inputs[1].default_value = 0.65
    wheel.inputs[2].default_value = 1.0
    fire = v("SCALE", wheel.outputs[0], scale=m("MULTIPLY", m("POWER", face, 2.0, xx=x - 700, yy=y - 1000), 1.4,
                                                xx=x - 500, yy=y - 1000), xx=x - 300, yy=y - 800)
    # light inside, brighter along the facets' edges
    line = m("SUBTRACT", 1.0, _smooth_node(nt, SURFACE + " Gem Line", edges.outputs["Distance"], 0.0, GEM_EDGE,
                                           x - 1700, y - 400), xx=x - 1500, yy=y - 400)
    inside = v("SCALE", shade.outputs[0], scale=m("MULTIPLY_ADD", line, 0.35, 0.05, xx=x - 1100, yy=y - 400),
               xx=x - 900, yy=y - 300)
    # glints twinkling: a few of the small cells, a sharp dot each, each on its own beat
    gr = n("ShaderNodeSeparateXYZ", "Glint Cell", x - 1900, y - 1200)
    nt.links.new(glints.outputs["Color"], gr.inputs[0])
    picked = m("GREATER_THAN", gr.outputs[0], 1.0 - GEM_GLINTS, xx=x - 1700, yy=y - 1200)
    dot = m("POWER", m("SUBTRACT", 1.0, m("DIVIDE", glints.outputs["Distance"], 0.22, xx=x - 1900, yy=y - 1000,
                                          clamp=True), xx=x - 1700, yy=y - 1000), 4.0, xx=x - 1500, yy=y - 1000)
    time = _camo_time(nt, SURFACE + " Gem Time", x - 1900, y - 1400)
    beat = m("POWER", m("MULTIPLY_ADD", m("SINE", m("MULTIPLY_ADD", time, 0.3, m(
        "MULTIPLY", gr.outputs[1], 6.283, xx=x - 1700, yy=y - 1400), xx=x - 1500, yy=y - 1400), xx=x - 1300,
        yy=y - 1400), 0.5, 0.5, xx=x - 1100, yy=y - 1400), 3.0, xx=x - 900, yy=y - 1400)
    glint = m("MULTIPLY", m("MULTIPLY", dot, picked, xx=x - 1300, yy=y - 1100), m("MULTIPLY", beat, 8.0, xx=x - 700,
                                                                                yy=y - 1400), xx=x - 500, yy=y - 1200)
    # a facet turned square to the camera flashes white, as a cut gem's facets catch the light one by one
    square = _smooth_node(nt, SURFACE + " Gem Square", m("SUBTRACT", 1.0, face, xx=x - 700, yy=y - 1600), 0.975,
                          0.995, x - 500, y - 1600)  # (1 - Facing = |cos|^0.7: within about 12 degrees)
    white = m("ADD", glint, m("MULTIPLY", square, 1.1, xx=x - 300, yy=y - 1600), xx=x - 300, yy=y - 1400)
    glow = v("ADD", v("ADD", inside, fire, xx=x - 100, yy=y - 500), v("SCALE", (1.0, 1.0, 1.0), scale=white,
                                                                       xx=x - 100, yy=y - 1200), xx=x + 100,
             yy=y - 700)
    bsdf = n("ShaderNodeBsdfPrincipled", "BSDF", x - 100, y - 200)
    nt.links.new(shade.outputs[0], bsdf.inputs["Base Color"])
    _set_input(bsdf, ("Roughness",), 0.04)
    _set_input(bsdf, ("Metallic",), 0.15)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.7)
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), 0.6)
    _set_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.02)
    nt.links.new(normal, bsdf.inputs["Normal"])
    coat = bsdf.inputs.get("Coat Normal") or bsdf.inputs.get("Clearcoat Normal")
    if coat is not None:  # (the coat's highlights on the facets too)
        nt.links.new(normal, coat)
    nt.links.new(glow, bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission"))
    _set_input(bsdf, ("Emission Strength",), 1.0)
    return fac, bsdf


def _cover_eyelid(name):
    """Eyelids closing over the picture (EYELID, domain.py's blink): black from the top and the bottom down to an
    edge that bows in the middle, as far as the object's mmdd_lid says (0 open .. 1 shut), on a sheet across the
    picture (UVs 0 .. 1)."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    lid = s.attribute("mmdd_lid", -1400, 200, "OBJECT").outputs[2]
    u, v, _w = s.split(s.node("ShaderNodeTexCoord", -1600, -200).outputs["UV"], -1400, -200)
    across = m("MULTIPLY", m("SUBTRACT", u, 0.5, x=-1200, y=-200), 2.0, x=-1000, y=-200)
    up = m("ABSOLUTE", m("MULTIPLY", m("SUBTRACT", v, 0.5, x=-1200, y=-350), 2.0, x=-1000, y=-350), x=-800, y=-350)
    bow = m("SUBTRACT", 1.0, m("MULTIPLY", across, across, x=-800, y=-200), x=-600, y=-200)
    edge = m("SUBTRACT", 1.12, m("MULTIPLY", lid, m("MULTIPLY_ADD", bow, 0.3, 1.12, x=-600, y=0), x=-400, y=100),
             x=-200, y=100)
    black = s.smooth(m("SUBTRACT", up, edge, x=0, y=0), -0.02, 0.02, 200, 0)
    nt.links.new(s.mix_shader(black, s.node("ShaderNodeBsdfTransparent", 200, -200).outputs[0],
                              s.emission((0.0, 0.0, 0.0), 1.0, 200, -350), 500, 0), out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    _two_sided(mat)
    mat.diffuse_color = (0.0, 0.0, 0.0, 0.5)
    return mat


# --------------------------------------------------------------------------- 1.18: the big title (title.py)

def _cover_title(name):
    """The big title's words (TITLE, title.py): ink, gold or white (the object's mmdd_style: 0, 0.5, 1; the gold and
    the white glow), brushed in along their own X (down their Y when set upright: mmdd_upright) as mmdd_reveal goes
    0 .. 1, with a ragged edge and the streaks of a dry brush; turned seal red as mmdd_seal does and blown to specks as
    mmdd_blow does. mmdd_span_x and mmdd_span_y are their extent in their own space."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    reveal = s.attribute("mmdd_reveal", -2400, 400, "OBJECT").outputs[2]
    blow = s.attribute("mmdd_blow", -2400, 250, "OBJECT").outputs[2]
    seal = s.attribute("mmdd_seal", -2400, 100, "OBJECT").outputs[2]
    style = s.attribute("mmdd_style", -2400, -50, "OBJECT").outputs[2]
    upright = s.attribute("mmdd_upright", -2400, -200, "OBJECT").outputs[2]
    x0, x1, _z = s.split(s.attribute("mmdd_span_x", -2400, -350, "OBJECT").outputs["Vector"], -2200, -350)
    y0, y1, _z2 = s.split(s.attribute("mmdd_span_y", -2400, -500, "OBJECT").outputs["Vector"], -2200, -500)
    p = s.node("ShaderNodeTexCoord", -2400, -700).outputs["Object"]
    px, py, _pz = s.split(p, -2200, -700)
    across = m("DIVIDE", m("SUBTRACT", px, x0, x=-2000, y=-400), m("MAXIMUM", m("SUBTRACT", x1, x0, x=-2000, y=-550),
                                                                  1e-6, x=-1800, y=-550), x=-1600, y=-450)
    down = m("DIVIDE", m("SUBTRACT", y1, py, x=-2000, y=-700), m("MAXIMUM", m("SUBTRACT", y1, y0, x=-2000, y=-850),
                                                                1e-6, x=-1800, y=-850), x=-1600, y=-750)
    t = s.lerp(across, down, upright, -1400, -600)
    rag = s.noise(p, 6.0, 4.0, -1600, -1000)
    edge = m("MULTIPLY_ADD", m("SUBTRACT", rag, 0.5, x=-1400, y=-1000), 0.14, t, x=-1200, y=-800)
    brushed = m("DIVIDE", m("SUBTRACT", m("MULTIPLY", reveal, 1.25, x=-1200, y=400), edge, x=-1000, y=-200), 0.05,
                x=-800, y=-200, clamp=True)
    # the streaks of a dry brush, along the stroke
    along = s.lerp(px, py, upright, -1400, -1300)
    athwart = s.lerp(py, px, upright, -1400, -1450)
    streak = s.noise(s.combine(m("MULTIPLY", along, 2.0, x=-1200, y=-1300), m("MULTIPLY", athwart, 45.0, x=-1200,
                                                                             y=-1450), 0.0, -1000, -1350), 1.0, 3.0,
                     -800, -1350)
    dry = m("MULTIPLY_ADD", s.smooth(streak, 0.3, 0.55, -600, -1350), 0.35, 0.65, x=-400, y=-1300)
    specks = s.noise(p, 28.0, 2.0, -1000, -1700)
    left = s.smooth(m("SUBTRACT", specks, m("MULTIPLY", blow, 1.15, x=-800, y=-1600), x=-600, y=-1650), -0.04, 0.02,
                    -400, -1650)
    alpha = m("MULTIPLY", m("MULTIPLY", brushed, dry, x=-200, y=-800), left, x=0, y=-1000)
    tint = s.ramp(style, ((0.0, (0.015, 0.015, 0.02)), (0.25, (1.0, 0.72, 0.22)), (0.75, (1.0, 0.97, 0.92))), -1000,
                  200, constant=True)
    color = s.lerp(tint, (0.78, 0.05, 0.04), seal, -600, 200)
    strength = m("ADD", m("MULTIPLY", m("GREATER_THAN", style, 0.25, x=-600, y=0), 1.4, x=-400, y=0), 0.6, x=-200, y=0)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 200, -200).outputs[0],
                              s.emission(color, strength, 200, 100), 500, 0), out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    _two_sided(mat)
    mat.diffuse_color = (1.0, 0.75, 0.25, 1.0)
    return mat


def _cover_seal_frame(name):
    """The seal's frame (SEAL_FRAME, title.py): a red square border, worn at its edges, as much as the object's
    mmdd_seal says, on a square of UVs 0 .. 1."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    shown = s.attribute("mmdd_seal", -1400, 200, "OBJECT").outputs[2]
    u, v, _w = s.split(s.node("ShaderNodeTexCoord", -1600, -200).outputs["UV"], -1400, -200)
    du = m("ABSOLUTE", m("SUBTRACT", u, 0.5, x=-1200, y=-200), x=-1000, y=-200)
    dv = m("ABSOLUTE", m("SUBTRACT", v, 0.5, x=-1200, y=-350), x=-1000, y=-350)
    out_ = m("MAXIMUM", du, dv, x=-800, y=-250)
    wear = s.noise(s.node("ShaderNodeTexCoord", -1600, -500).outputs["UV"], 18.0, 4.0, -1200, -500)
    band = m("MULTIPLY", s.smooth(out_, 0.4, 0.42, -600, -250),
             m("SUBTRACT", 1.0, s.smooth(out_, 0.48, 0.5, -600, -400), x=-400, y=-400), x=-200, y=-300)
    alpha = m("MULTIPLY", m("MULTIPLY", band, s.smooth(wear, 0.25, 0.4, -400, -600), x=0, y=-400), shown, x=200,
              y=-200)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", 200, -500).outputs[0],
                              s.emission((0.78, 0.05, 0.04), 1.0, 200, -700), 500, 0), out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    _two_sided(mat)
    mat.diffuse_color = (0.78, 0.05, 0.04, 1.0)
    return mat



# --------------------------------------------------------------------------- 1.21: the talismans (talisman.py)

def _cut_out(mat):
    """See-through in hard-edged holes (no sorting trouble where many cards overlap): dithered in EEVEE Next, hashed
    before."""
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    elif hasattr(mat, "blend_method"):
        mat.blend_method = "HASHED"
        if hasattr(mat, "shadow_method"):
            mat.shadow_method = "HASHED"


def _cover_talisman(name):
    """The talismans' paper (TALISMAN, talisman.py): yellow paper with fibres, a double frame and a column of strokes
    in vermilion (mmdd_card across the card, mmdd_seed its own pattern), the strokes glowing red as mmdd_glow says;
    as mmdd_burn goes 0 .. 1 the fire runs up it from its foot along a ragged front, charring the paper ahead of it, a
    thin band of glowing embers at the front, nothing behind it."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    ux, uy, _uz = s.split(s.attribute("mmdd_card", -2600, 300).outputs["Vector"], -2400, 300)
    burn = s.attribute("mmdd_burn", -2600, 0).outputs[2]
    glow = s.attribute("mmdd_glow", -2600, -150).outputs[2]
    seed = s.attribute("mmdd_seed", -2600, -300).outputs[2]
    fibres = s.noise(s.combine(m("MULTIPLY", ux, 6.0, x=-2200, y=600), m("MULTIPLY", uy, 14.0, x=-2200, y=450),
                               m("MULTIPLY", seed, 10.0, x=-2200, y=300), -2000, 500), 9.0, 6.0, -1800, 500)
    paper = s.lerp((0.84, 0.62, 0.18), (0.99, 0.85, 0.38), fibres, -1600, 500)
    # the frame: a line at 7 .. 9% in from each side (across the width and the height alike)
    near_x = m("MINIMUM", ux, m("SUBTRACT", 1.0, ux, x=-2200, y=150), x=-2000, y=150)
    near_y = m("MULTIPLY", m("MINIMUM", uy, m("SUBTRACT", 1.0, uy, x=-2200, y=0), x=-2000, y=0), 0.45, x=-1800,
               y=0)
    inset = m("MINIMUM", near_x, near_y, x=-1600, y=100)
    frame_line = m("MULTIPLY", s.smooth(inset, 0.055, 0.065, -1400, 200),
                   m("SUBTRACT", 1.0, s.smooth(inset, 0.085, 0.095, -1400, 50), x=-1200, y=50), x=-1000, y=150)
    # the strokes: a column in the middle, a noise of the card cut into blots
    column = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("SUBTRACT", ux, 0.5, x=-2200, y=-450),
                                                          x=-2000, y=-450), 0.18, 0.22, -1800, -450), x=-1600,
                             y=-450),
                 m("MULTIPLY", s.smooth(uy, 0.12, 0.15, -1800, -600),
                   m("SUBTRACT", 1.0, s.smooth(uy, 0.86, 0.89, -1800, -750), x=-1600, y=-750), x=-1400, y=-650),
                 x=-1200, y=-550)
    blots = s.smooth(s.noise(s.combine(m("MULTIPLY", ux, 4.0, x=-2200, y=-900), m("MULTIPLY", uy, 11.0, x=-2200,
                                                                                    y=-1050),
                                       m("MULTIPLY", seed, 31.0, x=-2200, y=-1200), -2000, -1000), 3.0, 1.0,
                             -1800, -1000), 0.56, 0.6, -1600, -1000)
    rune = m("MAXIMUM", frame_line, m("MULTIPLY", column, blots, x=-1200, y=-900), x=-1000, y=-600)
    colour = s.lerp(paper, (0.72, 0.03, 0.02), rune, -800, 300)
    # the fire: a ragged front running up from the foot
    rag = s.noise(s.combine(m("MULTIPLY", ux, 5.0, x=-2200, y=-1400), m("MULTIPLY", uy, 5.0, x=-2200, y=-1550),
                            seed, -2000, -1450), 4.0, 3.0, -1800, -1450)
    f = m("ADD", uy, m("MULTIPLY", m("SUBTRACT", rag, 0.5, x=-1600, y=-1450), 0.3, x=-1400, y=-1450), x=-1200,
          y=-1400)
    front = m("SUBTRACT", m("MULTIPLY", burn, 1.4, x=-1600, y=-1700), 0.2, x=-1400, y=-1700)
    lit = m("GREATER_THAN", burn, 0.0, x=-1400, y=-1850)
    gone = m("MULTIPLY", m("LESS_THAN", f, front, x=-1000, y=-1500), lit, x=-800, y=-1600)
    char = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(f, front, m("ADD", front, 0.14, x=-1200, y=-1800), -1000,
                                                     -1800), x=-800, y=-1800), lit, x=-600, y=-1800)
    ember = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(f, front, m("ADD", front, 0.035, x=-1200, y=-2000), -1000,
                                                      -2000), x=-800, y=-2000), lit, x=-600, y=-2000)
    surface = s.principled(-400, 300, color=s.scaled(colour, m("SUBTRACT", 1.0, m("MULTIPLY", char, 0.85, x=-600,
                                                                                   y=-200), x=-400, y=-200),
                                                     -400, 0),
                           roughness=0.85)
    light = s.add(s.scaled((1.0, 0.16, 0.04), m("MULTIPLY", m("MULTIPLY", rune, glow, x=-600, y=-2300), 4.0, x=-400,
                                                                     y=-2300), -200, -2300),
                  s.scaled((1.0, 0.45, 0.1), m("MULTIPLY", ember, 14.0, x=-400, y=-2100), -200, -2100), 0, -2200)
    shine = s.node("ShaderNodeAddShader", 200, 0)
    nt.links.new(surface, shine.inputs[0])
    nt.links.new(s.emission(light, 1.0, 0, -500), shine.inputs[1])
    shader = s.mix_shader(gone, shine.outputs[0], s.node("ShaderNodeBsdfTransparent", 200, -300).outputs[0], 400, 0)
    nt.links.new(shader, out.inputs["Surface"])
    _cut_out(mat)
    _two_sided(mat)
    mat.diffuse_color = (0.95, 0.8, 0.3, 1.0)
    return mat


def _cover_ash(name):
    """The talismans' ashes (ASH, talisman.py): glowing specks, orange, fading as mmdd_fade goes to 0."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    fade = s.attribute("mmdd_fade", -800, 0).outputs[2]
    add = s.node("ShaderNodeAddShader", 200, 0)
    nt.links.new(s.node("ShaderNodeBsdfTransparent", 0, -200).outputs[0], add.inputs[0])
    nt.links.new(s.emission((1.0, 0.42, 0.1), s.math("MULTIPLY", fade, 8.0, x=-600, y=-100), 0, 100), add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    _no_shadow(mat)
    mat.diffuse_color = (1.0, 0.45, 0.1, 0.6)
    return mat


def _cover_plumage(name):
    """The feathers growing on her (PLUMAGE, plumage.py; the Black Swan): sleek, mmdd_color (the object's) darkest at
    the quill and a little lighter along the shaft (the shape's UV: x 1 along the shaft, 0.3 at the rim; y from quill to
    tip), a coat that catches the light and a faint sheen of blue and violet as they turn (iridescence, by how much
    they face away); the vane frays a little at its rim and tip; fading as they blow away (mmdd_age 0.75 .. 1).
    Dithered, so the many feathers overlap right."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1800, 400, "OBJECT").outputs["Color"]
    age = s.attribute("mmdd_age", -1800, 200).outputs[2]
    coords = s.node("ShaderNodeTexCoord", -1800, -400)
    u, v, _w = s.split(coords.outputs["UV"], -1600, -400)
    edge = m("DIVIDE", m("SUBTRACT", 1.0, u, x=-1400, y=-400), 0.7, x=-1200, y=-400)  # 0 on the shaft, 1 at the rim
    wisps = s.noise(coords.outputs["Object"], 18.0, 4.0, -1200, -650)
    fray = m("ADD", m("ADD", edge, m("MULTIPLY", s.smooth(v, 0.85, 1.0, -1000, -850), 0.6, x=-800, y=-850),
                      x=-600, y=-800), m("MULTIPLY", m("SUBTRACT", wisps, 0.5, x=-1000, y=-650), 0.5, x=-800,
                                         y=-650), x=-400, y=-700)
    alpha = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(fray, 0.8, 1.05, -200, -700), x=0, y=-700),
              m("SUBTRACT", 1.0, s.smooth(age, 0.75, 1.0, -200, -900), x=0, y=-900), x=200, y=-800)
    shaft = s.smooth(u, 0.88, 1.0, -1000, 300)
    color = s.lerp(s.scaled(tint, m("MULTIPLY_ADD", v, 0.6, 0.4, x=-1000, y=100), -800, 200), (0.55, 0.52, 0.5),
                   m("MULTIPLY", shaft, 0.35, x=-800, y=0), -600, 300)
    facing = s.node("ShaderNodeLayerWeight", -1000, 600)
    facing.inputs["Blend"].default_value = 0.3
    sheen = s.ramp(facing.outputs["Facing"], ((0.0, (0.0, 0.0, 0.0, 1.0)), (0.55, (0.012, 0.024, 0.03, 1.0)),
                                              (0.8, (0.028, 0.016, 0.034, 1.0)), (1.0, (0.04, 0.04, 0.045, 1.0))),
                   -800, 600)  # (faint: the feathers stay black, not blue)
    lit = s.principled(-300, 300, color=color, roughness=0.32, emission=sheen, strength=1.0)
    for names, value in ((("Coat Weight", "Clearcoat"), 0.6), (("Coat Roughness", "Clearcoat Roughness"), 0.15),
                         (("Specular IOR Level", "Specular"), 0.6)):
        _set_input(lit.node, names, value)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", -300, 0).outputs[0], lit, 600, 0),
                 out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    if bpy.app.version < (4, 2, 0):
        mat.blend_method = "HASHED"
    _two_sided(mat)
    mat.diffuse_color = (0.03, 0.03, 0.035, 1.0)
    return mat


def _cover_blossom(name):
    """The flowers blooming on her (BLOSSOM, plumage.py): mmdd_color (the object's), deep at the heart and lighter to
    the tips (the shape's UV y: 0 at the heart, 1 at a tip), a pale line down the middle of each petal (UV x 0.5),
    glowing a little (mmdd_glow) as light comes through petals; fading as they blow away (mmdd_age 0.75 .. 1).
    Dithered, so the many flowers overlap right."""
    mat, nt, out = _fresh(name)
    s = _Nodes(nt)
    m = s.math
    tint = s.attribute("mmdd_color", -1600, 400, "OBJECT").outputs["Color"]
    glow = s.attribute("mmdd_glow", -1600, 200, "OBJECT").outputs[2]
    age = s.attribute("mmdd_age", -1600, 0).outputs[2]
    u, v, _w = s.split(s.node("ShaderNodeTexCoord", -1600, -300).outputs["UV"], -1400, -300)
    heart = s.scaled(tint, m("MULTIPLY_ADD", s.smooth(v, 0.0, 0.5, -1200, -100), 0.75, 0.25, x=-1000, y=-100),
                     -800, 300)
    middle = m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("SUBTRACT", u, 0.5, x=-1200, y=-450), x=-1000, y=-450),
                                         0.0, 0.18, -800, -450), x=-600, y=-450)
    color = s.lerp(heart, (1.0, 0.9, 0.85), m("MULTIPLY", m("MULTIPLY", middle, v, x=-600, y=-300), 0.25, x=-400,
                                              y=-300), -400, 300)
    alpha = m("SUBTRACT", 1.0, s.smooth(age, 0.75, 1.0, -600, -700), x=-400, y=-700)
    lit = s.principled(-100, 300, color=color, roughness=0.45, emission=color, strength=glow)
    nt.links.new(s.mix_shader(alpha, s.node("ShaderNodeBsdfTransparent", -100, 0).outputs[0], lit, 300, 0),
                 out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    if bpy.app.version < (4, 2, 0):
        mat.blend_method = "HASHED"
    _two_sided(mat)
    mat.diffuse_color = (0.75, 0.05, 0.08, 1.0)
    return mat


_COVER_MAKERS = {"TALISMAN": _cover_talisman, "ASH": _cover_ash, "PLUMAGE": _cover_plumage, "BLOSSOM": _cover_blossom, "MIRRORBALL": _cover_mirrorball, "FLAME": _cover_flame, "GLASS": _cover_glass,
                 "CLOTH": _cover_cloth, "UMBRELLA": _cover_umbrella, "FAN": _cover_fan, "EMOJI": _cover_emoji,
                 "FRAME": _cover_frame, "CANVAS": _cover_canvas, "PETALS": _cover_pieces, "PLUMES": _cover_plumes,
                 "CONFETTI": _cover_confetti, "CANNON": _cover_cannon, "BALLOON": _cover_balloon,
                 "CURTAIN": _cover_curtain, "SPARK": _cover_spark, "SPLAT": _cover_splat, "TOKEN": _cover_token,
                 "CUT": _cover_cut, "PRINT_ROD": _cover_print_rod, "PRINT_PLATE": _cover_print_plate, "LASER": _cover_laser, "SLOT": _cover_slot,
                 "REEL": _cover_reel, "COIN": _cover_coin, "MIST": _cover_mist,
                 "GHOST_MIST": _cover_ghost_mist, "PUPPET_BAR": _cover_puppet_bar,
                 "PUPPET_STRING": _cover_puppet_string, "SCREEN": _cover_screen, "ROD": _cover_rod,
                 "OIL_CANVAS": _cover_oil_canvas, "MIRROR_GLASS": _cover_mirror_glass,
                 "POLAROID": _cover_polaroid, "CHIP": _cover_chip, "EARTH": _cover_earth,
                 "EARTH_CLOUDS": _cover_earth_clouds,
                 "EARTH_AIR": _cover_earth_air, "SPACE": _cover_space, "CLOUD_SHEET": _cover_cloud_sheet,
                 "IRIS": _cover_iris, "ECHO": _cover_echo,
                 "EYELID": _cover_eyelid, "TITLE": _cover_title, "SEAL_FRAME": _cover_seal_frame,
                 "AFTER": _cover_after, "CROWN": _cover_crown}


# --------------------------------------------------------------------------- 1.14: the print (printer.py)

def add_print(mat):
    """Splice the print's glow in front of every material output (PRINT + " Add", added on top): the newest layers
    glowing in the colour of PRINT + " Color", white hot at the very front, as disperse_edge says (1 at the front .. 0
    Edge Width behind it), with dark lines between the layers (rest position z in object space: one every PRINT +
    " Layer", from PRINT + " Offset"), as bright as PRINT + " Strength"; cut-out texels do not glow."""
    nt = mat.node_tree
    if nt is None or mat.get(P_PRINT):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    m = _shader_math(nt, PRINT)
    x = min(n.location.x for n in outputs) - 400
    y = min(n.location.y for n in outputs) - 8200
    edge = _new(nt, "ShaderNodeAttribute", PRINT + " Edge", x - 2000, y, attribute_type="GEOMETRY",
                attribute_name=ATTR_EDGE).outputs[2]
    rest = _new(nt, "ShaderNodeAttribute", PRINT + " Rest", x - 2000, y - 300, attribute_type="GEOMETRY",
                attribute_name=ATTR_REST).outputs["Vector"]
    split = _new(nt, "ShaderNodeSeparateXYZ", PRINT + " Rest Split", x - 1800, y - 300)
    nt.links.new(rest, split.inputs[0])
    values = {}
    for k, (name, value) in enumerate((("Layer", 1.0), ("Offset", 0.0), ("Strength", 1.0))):
        node = _new(nt, "ShaderNodeValue", "%s %s" % (PRINT, name), x - 2000, y - 500 - 150 * k)
        node.outputs[0].default_value = value
        values[name] = node.outputs[0]
    color = _new(nt, "ShaderNodeRGB", PRINT + " Color", x - 2000, y - 1000)
    color.outputs[0].default_value = (1.0, 0.1, 0.04, 1.0)
    f = m("FRACT", m("DIVIDE", m("SUBTRACT", split.outputs[2], values["Offset"], x=x - 1600, y=y - 300),
                     m("MAXIMUM", values["Layer"], 1e-6, x=x - 1600, y=y - 450), x=x - 1400, y=y - 300),
          x=x - 1200, y=y - 300)
    body = m("MULTIPLY", _smooth_node(nt, PRINT + " Body In", f, 0.0, 0.16, x - 1000, y - 250),
             m("SUBTRACT", 1.0, _smooth_node(nt, PRINT + " Body Out", f, 0.84, 1.0, x - 1000, y - 450),
               x=x - 800, y=y - 450), x=x - 600, y=y - 300)
    lines = m("MULTIPLY_ADD", body, 0.85, 0.15, x=x - 400, y=y - 300)
    hot = _lerp(nt, color.outputs[0], (1.0, 0.86, 0.62), m("POWER", edge, 6.0, x=x - 1200, y=y + 200), PRINT + " Hot",
                x - 1000, y + 200)
    amount = m("MULTIPLY", m("MULTIPLY", m("MULTIPLY", edge, edge, x=x - 800, y=y), lines, x=x - 600, y=y),
               values["Strength"], x=x - 400, y=y)
    alpha = _alpha_source(nt)
    if alpha is not None:
        amount = m("MULTIPLY", amount, alpha, x=x - 250, y=y)
    emission = _new(nt, "ShaderNodeEmission", PRINT + " Emission", x - 50, y)
    nt.links.new(hot, emission.inputs["Color"])
    nt.links.new(amount, emission.inputs["Strength"])
    for i, out in enumerate(outputs):
        add = _new(nt, "ShaderNodeAddShader", "%s Add %d" % (PRINT, i), out.location.x - 180, out.location.y - 260)
        nt.links.new(emission.outputs[0], add.inputs[1])
        _splice(nt, out, add)
    mat[P_PRINT] = 1


def update_print(mat, color, strength, layer, offset):
    """The print's glow colour and strength, and its layers in object space (their height, where the first starts)."""
    nodes = mat.node_tree.nodes if mat.node_tree else {}
    node = nodes.get(PRINT + " Color")
    if node is not None:
        node.outputs[0].default_value = tuple(color) + (1.0,)
    for name, value in (("Strength", strength), ("Layer", layer), ("Offset", offset)):
        node = nodes.get("%s %s" % (PRINT, name))
        if node is not None:
            node.outputs[0].default_value = value


def remove_print(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_PRINT):
        return
    _unsplice(nt, PRINT + " Add")
    for node in [n for n in nt.nodes if n.name.startswith(PRINT)]:
        nt.nodes.remove(node)
    del mat[P_PRINT]


# --------------------------------------------------------------------------- 1.14: the dimension switch (dimension.py)

# what a Principled BSDF looks like for each kind of material: roughness, specular, metallic, coat, sheen,
# subsurface scattering, how much darker the colour (hair cards read grey under studio light)
REAL_KINDS = {
    "skin": (0.5, 0.5, 0.0, 0.0, 0.0, 0.15, 1.0),
    "hair": (0.45, 0.3, 0.0, 0.0, 0.0, 0.0, 0.62),
    "eye": (0.05, 0.5, 0.0, 0.8, 0.0, 0.0, 1.0),
    "lash": (0.6, 0.1, 0.0, 0.0, 0.0, 0.0, 1.0),
    "mouth": (0.3, 0.5, 0.0, 0.0, 0.0, 0.0, 1.0),
    "metal": (0.25, 0.5, 0.9, 0.0, 0.0, 0.0, 1.0),
    "leather": (0.24, 0.5, 0.0, 0.8, 0.0, 0.0, 1.0),
    "cloth": (0.62, 0.35, 0.0, 0.0, 0.15, 0.0, 1.0),
}
FILM_MATERIAL = "MMD Disperse Film"
# 1.25, the cel look of the toon side: the key light (the way to it in camera space: from the upper left, in front),
# where the shadow tone begins (the light's cosine there), the shadow tone of each kind and the line colour (both
# times her colour), the rim of light, the kinds drawn without an outline (thin cards and small parts)
CEL_LIGHT = (-0.45, 0.55, 0.7)
CEL_EDGE = 0.3
CEL_SHADE = {"skin": (0.8, 0.6, 0.66), "hair": (0.55, 0.52, 0.72), "cloth": (0.58, 0.56, 0.74)}
CEL_LIT = 0.92  # (the lit tone: her colour a little darker and more saturated, as anime colours are)
CEL_SATURATION = 1.18
CEL_LINE = (0.2, 0.15, 0.18)
CEL_RIM = 0.22
CEL_UNLINED = {"lash", "eye", "mouth"}


def cel_unlined(mat, kind):
    """No outline from a material that is blended (it writes no depth: the shell's far side would show through her;
    and a blended decal must stay layered as it is) or of a kind too thin or small for one (1.25)."""
    if bpy.app.version >= (4, 2, 0):
        blended = getattr(mat, "surface_render_method", None) == "BLENDED"
    else:
        blended = mat.blend_method == "BLEND"
    return blended or kind in CEL_UNLINED


def add_real(mat, kind, unit):
    """Splice the realistic look in at the surface itself (REAL + " Mix", before every other node of ours, so what
    they add stays on top): a Principled BSDF made from the material's own base texture (mmd_base_tex; else the MMD
    shader's diffuse colour) and alpha, set for its `kind` (REAL_KINDS; skin scatters light under it, `unit` the
    distance in object space), as much of it as REAL + " On" says (dimension.py drives it).
    1.25: and in front of it (REAL + " Cel Mix") the cel look of the toon side, in place of the material's own look
    as much as REAL + " Cel" says (update_cel): her colour in two flat tones from a key light at the camera's upper
    left (fixed to the camera: no light of the scene needed) and a thin rim of light, unlit; on the outline shell (the
    faces marked CEL_OUTLINE, dimension.py's modifier) a dark line of her colour where the shell faces the camera (its
    far side: it is turned inside out), nothing on its near side, in shadows or on the realistic side. A splice from
    before 1.25 is made anew."""
    nt = mat.node_tree
    if nt is None:
        return
    if mat.get(P_REAL) and nt.nodes.get(REAL + " Cel") is None:
        remove_real(mat)
    if mat.get(P_REAL):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    m = _shader_math(nt, REAL)
    x = min(n.location.x for n in outputs) - 400
    y = min(n.location.y for n in outputs) - 10000
    rough, spec, metal, coat, sheen, scatter, value = REAL_KINDS.get(kind, REAL_KINDS["cloth"])
    on = _new(nt, "ShaderNodeValue", REAL + " On", x - 1200, y + 300)
    on.outputs[0].default_value = 0.0
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", REAL + " BSDF", x - 600, y)
    shader = nt.nodes.get("mmd_shader")
    base = nt.nodes.get("mmd_base_tex")
    if base is not None and base.bl_idname == "ShaderNodeTexImage" and base.image is not None:
        color = base.outputs["Color"]
    else:
        diffuse = shader.inputs.get("Diffuse Color") if shader is not None else None
        rgb = _new(nt, "ShaderNodeRGB", REAL + " Color", x - 1200, y)
        rgb.outputs[0].default_value = tuple(diffuse.default_value) if diffuse is not None and \
            not diffuse.is_linked else tuple(mat.diffuse_color)
        color = rgb.outputs[0]
    plain = color
    if value < 1.0:
        color = _new(nt, "ShaderNodeVectorMath", REAL + " Darker", x - 900, y, operation="SCALE")
        nt.links.new(base.outputs["Color"] if base is not None and base.image is not None else rgb.outputs[0],
                     color.inputs[0])
        color.inputs[3].default_value = value
        color = color.outputs[0]
    nt.links.new(color, bsdf.inputs["Base Color"])
    alpha = _alpha_source(nt)
    own = shader.inputs.get("Alpha") if shader is not None else None
    if own is not None and own.is_linked:
        alpha = m("MULTIPLY", alpha, own.links[0].from_socket, x=x - 900, y=y - 300) if alpha is not None else \
            own.links[0].from_socket
    elif own is not None and own.default_value < 1.0:
        alpha = m("MULTIPLY", alpha if alpha is not None else 1.0, own.default_value, x=x - 900, y=y - 300)
    if alpha is not None:
        nt.links.new(alpha, bsdf.inputs["Alpha"])
    _set_input(bsdf, ("Roughness",), rough)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), spec)
    _set_input(bsdf, ("Metallic",), metal)
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), coat)
    _set_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.05)
    _set_input(bsdf, ("Sheen Weight", "Sheen"), sheen)
    if scatter > 0.0:
        _set_input(bsdf, ("Subsurface Weight", "Subsurface"), scatter)
        if bsdf.inputs.get("Subsurface Scale") is not None:  # 4.0+: the radius is scaled
            bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
            bsdf.inputs["Subsurface Scale"].default_value = unit
        else:
            bsdf.inputs["Subsurface Radius"].default_value = (unit, 0.35 * unit, 0.2 * unit)
            if bsdf.inputs.get("Subsurface Color") is not None:
                nt.links.new(color, bsdf.inputs["Subsurface Color"])
    # (1.25) the cel look: two tones by the key light (a narrow smooth step between them), the rim on the lit side
    cel = _new(nt, "ShaderNodeValue", REAL + " Cel", x - 1200, y + 450)
    cel.outputs[0].default_value = 0.0
    cy = y + 2600
    geometry = _new(nt, "ShaderNodeNewGeometry", REAL + " Cel Geometry", x - 2600, cy)
    view = _new(nt, "ShaderNodeVectorTransform", REAL + " Cel View", x - 2400, cy, vector_type="NORMAL",
                convert_from="WORLD", convert_to="CAMERA")
    nt.links.new(geometry.outputs["Normal"], view.inputs[0])
    toward = _new(nt, "ShaderNodeVectorMath", REAL + " Cel Light", x - 2200, cy, operation="DOT_PRODUCT")
    nt.links.new(view.outputs[0], toward.inputs[0])
    toward.inputs[1].default_value = CEL_LIGHT
    lit = _smooth_node(nt, REAL + " Cel Band", toward.outputs["Value"], CEL_EDGE - 0.025, CEL_EDGE + 0.025,
                       x - 2000, cy)
    vivid = _new(nt, "ShaderNodeHueSaturation", REAL + " Cel Vivid", x - 2200, cy - 300)
    nt.links.new(plain, vivid.inputs["Color"])
    vivid.inputs["Saturation"].default_value = CEL_SATURATION
    vivid.inputs["Value"].default_value = CEL_LIT
    shadow = _new(nt, "ShaderNodeMixRGB", REAL + " Cel Shadow", x - 2000, cy - 300, blend_type="MULTIPLY")
    shadow.inputs[0].default_value = 1.0
    nt.links.new(vivid.outputs[0], shadow.inputs[1])
    shadow.inputs[2].default_value = tuple(CEL_SHADE.get(kind, CEL_SHADE["cloth"])) + (1.0,)
    toned = _new(nt, "ShaderNodeMixRGB", REAL + " Cel Tone", x - 1800, cy, blend_type="MIX")
    nt.links.new(lit, toned.inputs[0])
    nt.links.new(shadow.outputs[0], toned.inputs[1])
    nt.links.new(vivid.outputs[0], toned.inputs[2])
    facing = _new(nt, "ShaderNodeSeparateXYZ", REAL + " Cel Facing", x - 2200, cy - 500)
    nt.links.new(view.outputs[0], facing.inputs[0])
    rim = m("MULTIPLY", m("MULTIPLY", _smooth_node(nt, REAL + " Cel Rim", facing.outputs["Z"], 0.3, 0.24, x - 2000,
                                                   cy - 500), lit, x=x - 1800, y=cy - 500), CEL_RIM,
            x=x - 1600, y=cy - 500)
    rimmed = _new(nt, "ShaderNodeMixRGB", REAL + " Cel Rimmed", x - 1600, cy, blend_type="ADD")
    nt.links.new(rim, rimmed.inputs[0])
    nt.links.new(toned.outputs[0], rimmed.inputs[1])
    rimmed.inputs[2].default_value = (1.0, 1.0, 1.0, 1.0)
    flat = _new(nt, "ShaderNodeEmission", REAL + " Cel Flat", x - 1400, cy)
    nt.links.new(rimmed.outputs[0], flat.inputs["Color"])
    flat.inputs["Strength"].default_value = 1.0
    clear = _new(nt, "ShaderNodeBsdfTransparent", REAL + " Cel Clear", x - 1400, cy - 250)
    drawn = flat.outputs[0]
    if alpha is not None:
        cut = _new(nt, "ShaderNodeMixShader", REAL + " Cel Drawn", x - 1200, cy)
        nt.links.new(alpha, cut.inputs[0])
        nt.links.new(clear.outputs[0], cut.inputs[1])
        nt.links.new(flat.outputs[0], cut.inputs[2])
        drawn = cut.outputs[0]
    # the outline shell: the line where it faces the camera, of her colour darkened
    shell = _new(nt, "ShaderNodeAttribute", REAL + " Cel Shell", x - 1600, cy - 800, attribute_type="GEOMETRY",
                 attribute_name=CEL_OUTLINE)
    shell_fac = shell.outputs[2]  # ("Fac", "Factor" from 5.0)
    if cel_unlined(mat, kind):  # (no shell from it: dimension.py leaves its faces out)
        line = clear.outputs[0]
    else:
        ink = _new(nt, "ShaderNodeMixRGB", REAL + " Cel Ink", x - 1600, cy - 1000, blend_type="MULTIPLY")
        ink.inputs[0].default_value = 1.0
        nt.links.new(plain, ink.inputs[1])
        ink.inputs[2].default_value = CEL_LINE + (1.0,)
        inked = _new(nt, "ShaderNodeEmission", REAL + " Cel Inked", x - 1400, cy - 1000)
        nt.links.new(ink.outputs[0], inked.inputs["Color"])
        inked.inputs["Strength"].default_value = 1.0
        path = _new(nt, "ShaderNodeLightPath", REAL + " Cel Path", x - 1800, cy - 1200)
        seen = m("MULTIPLY", m("SUBTRACT", 1.0, geometry.outputs["Backfacing"], x=x - 1600, y=cy - 1200),
                 m("SUBTRACT", 1.0, path.outputs["Is Shadow Ray"], x=x - 1600, y=cy - 1350), x=x - 1400,
                 y=cy - 1250)
        if alpha is not None:
            seen = m("MULTIPLY", seen, alpha, x=x - 1300, y=cy - 1250)
        drawn_line = _new(nt, "ShaderNodeMixShader", REAL + " Cel Line", x - 1200, cy - 1000)
        nt.links.new(seen, drawn_line.inputs[0])
        nt.links.new(clear.outputs[0], drawn_line.inputs[1])
        nt.links.new(inked.outputs[0], drawn_line.inputs[2])
        line = drawn_line.outputs[0]
    toon = _new(nt, "ShaderNodeMixShader", REAL + " Cel Toon", x - 1000, cy - 400)
    nt.links.new(shell_fac, toon.inputs[0])
    nt.links.new(drawn, toon.inputs[1])
    nt.links.new(line, toon.inputs[2])
    real_side = _new(nt, "ShaderNodeMixShader", REAL + " Cel Real", x - 300, y)  # (no shell on the realistic side)
    nt.links.new(shell_fac, real_side.inputs[0])
    nt.links.new(bsdf.outputs[0], real_side.inputs[1])
    nt.links.new(clear.outputs[0], real_side.inputs[2])
    shown = m("MAXIMUM", cel.outputs[0], shell_fac, x=x - 1000, y=y + 450)
    for i, out in enumerate(outputs):
        cel_mix = _new(nt, "ShaderNodeMixShader", "%s Cel Mix %d" % (REAL, i), out.location.x - 360,
                       out.location.y + 1200)
        _splice(nt, out, cel_mix)
        nt.links.new(shown, cel_mix.inputs[0])
        nt.links.new(toon.outputs[0], cel_mix.inputs[2])
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (REAL, i), out.location.x - 180, out.location.y + 1200)
        _splice(nt, out, mix)
        nt.links.new(on.outputs[0], mix.inputs[0])
        nt.links.new(real_side.outputs[0], mix.inputs[2])
    mat[P_REAL] = kind


def update_cel(mat, on):
    """The cel look in place of the material's own on the toon side (1.25), or not. With it the material lets its
    outline shell's near side vanish: Alpha Hashed (from Opaque) with hashed shadows before 4.2, transparent shadows
    from 4.2; put back without it. (A blended material makes no shell: cel_unlined.)"""
    node = mat.node_tree.nodes.get(REAL + " Cel") if mat.node_tree else None
    if node is None:
        return
    node.outputs[0].default_value = 1.0 if on else 0.0
    _cel_modes(mat, on)


def _cel_modes(mat, on):
    if not on:
        saved = mat.get(P_REAL_SAVED)
        if saved is not None:
            for key, value in saved.to_dict().items():
                if hasattr(mat, key):
                    setattr(mat, key, bool(value) if key == "use_transparent_shadow" else value)
            del mat[P_REAL_SAVED]
        return
    if bpy.app.version < (4, 2, 0):
        if mat.get(P_REAL_SAVED) is None:
            mat[P_REAL_SAVED] = {"blend_method": mat.blend_method, "shadow_method": mat.shadow_method}
        if mat.blend_method == "OPAQUE":  # (legacy EEVEE ignores transparency)
            mat.blend_method = "HASHED"
        if mat.shadow_method == "OPAQUE":
            mat.shadow_method = "HASHED"
    elif hasattr(mat, "use_transparent_shadow"):
        if mat.get(P_REAL_SAVED) is None:
            mat[P_REAL_SAVED] = {"use_transparent_shadow": int(mat.use_transparent_shadow)}
        mat.use_transparent_shadow = True


def update_real(mat, expression):
    """How much of the realistic look shows: a driver expression on the frame (or a number)."""
    node = mat.node_tree.nodes.get(REAL + " On") if mat.node_tree else None
    if node is None:
        return
    sock = node.outputs[0]
    sock.driver_remove("default_value")
    if isinstance(expression, str) and expression not in ("0", "1"):
        driver = sock.driver_add("default_value").driver
        driver.type = "SCRIPTED"
        driver.expression = expression
    else:
        sock.default_value = float(expression)


def remove_real(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_REAL):
        return
    node = nt.nodes.get(REAL + " On")
    if node is not None:
        node.outputs[0].driver_remove("default_value")
    _unsplice(nt, REAL + " Cel Mix")
    _unsplice(nt, REAL + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(REAL)]:
        nt.nodes.remove(node)
    del mat[P_REAL]
    _cel_modes(mat, False)


def ensure_film_material():
    """The film look of the dimension switch (dimension.py): a camera's grain (fine specks, lighter and darker, new
    every frame) and a vignette darkening the corners of the picture, as much as the sheet's mmdd_film says."""
    mat, nt, out = _fresh(FILM_MATERIAL)
    if mat is None:
        return bpy.data.materials[FILM_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    px, py, aspect = _picture_xy(s, -2400, 0)
    film = s.attribute("mmdd_film", -2400, -400, "OBJECT").outputs[2]
    tick = s.attribute(FRONT_TICK, -2400, -600, "OBJECT").outputs[2]
    # the vignette: from the middle out to the corners
    reach = m("SQRT", m("ADD", m("MULTIPLY", m("DIVIDE", px, aspect, x=-2000, y=0), m("DIVIDE", px, aspect,
                                                                                       x=-2000, y=-150),
                                 x=-1800, y=0), m("MULTIPLY", py, py, x=-1800, y=-200), x=-1600, y=0), x=-1400, y=0)
    vignette = m("MULTIPLY", s.smooth(reach, 0.38, 0.85, -1200, 0), 0.55, x=-1000, y=0)
    # the grain: a speck every few pixels, new every frame
    noise = s.node("ShaderNodeTexWhiteNoise", -1400, -500, noise_dimensions="3D")
    s.feed(noise.inputs["Vector"], s.combine(m("FLOOR", m("MULTIPLY", px, 700.0, x=-1800, y=-500), x=-1600, y=-500),
                                             m("FLOOR", m("MULTIPLY", py, 700.0, x=-1800, y=-650), x=-1600, y=-650),
                                             tick, -1500, -600))
    speck = m("SUBTRACT", noise.outputs[0], 0.5, x=-1200, y=-500)
    darker = m("MULTIPLY", m("MAXIMUM", m("MULTIPLY", speck, -1.0, x=-1000, y=-500), 0.0, x=-800, y=-500), 0.09,
               x=-600, y=-500)
    lighter = m("MULTIPLY", m("MAXIMUM", speck, 0.0, x=-1000, y=-700), 0.025, x=-800, y=-700)
    shade = m("MULTIPLY", m("MINIMUM", m("ADD", vignette, darker, x=-400, y=-200), 1.0, x=-200, y=-200), film,
              x=0, y=-200)
    clear = s.node("ShaderNodeBsdfTransparent", 0, 200).outputs[0]
    dark = s.mix_shader(shade, clear, s.emission((0.0, 0.0, 0.0), 0.0, 0, 400), 300, 200)
    light = s.emission((1.0, 0.97, 0.92), m("MULTIPLY", lighter, film, x=0, y=-600), 300, -400)
    add = s.node("ShaderNodeAddShader", 600, 0)
    s.feed(add.inputs[0], dark)
    s.feed(add.inputs[1], light)
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _blended(mat)
    if hasattr(mat, "show_transparent_back"):
        mat.show_transparent_back = False
    _no_shadow(mat)
    mat.diffuse_color = (0.0, 0.0, 0.0, 0.1)
    return mat


# --------------------------------------------------------------------------- 1.13: the tint (tint.py)

def add_tint(mat):
    """Splice the tint in front of every material output (TINT + " Mix"): the material as it is lit (Shader to RGB,
    EEVEE) turned into a colour of the palette (TINT + " Palette": TINT_SLOTS colours, a constant ramp), keeping a
    little of its own detail, flat after that (emission), see-through where it was. Two colours of the palette, A
    behind a front running across the body (rest position x, its middle and half width the values TINT + " Middle" /
    " Half"; " Front" -1 .. 1, beyond it all A; " Side" +1 running to the right, -1 to the left) and B ahead of it,
    shown as much as " On" says (tint.py drives these). The copies of the dancers of every era (geometry attribute
    mmdd_era: 1 .. TINT_SLOTS, 0 the dancer herself) take their own colour of the palette, as much of them showing
    as mmdd_era_fade says."""
    nt = mat.node_tree
    if nt is None or mat.get(P_TINT):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    m = _shader_math(nt, TINT)
    x = min(n.location.x for n in outputs) - 400
    y = min(n.location.y for n in outputs) - 6600
    values = {}
    for k, name in enumerate(("On", "A", "B", "Front", "Side", "Middle", "Half")):
        node = _new(nt, "ShaderNodeValue", "%s %s" % (TINT, name), x - 2400, y - 200 * k)
        node.outputs[0].default_value = {"Half": 1.0, "Side": 1.0, "Front": 2.0}.get(name, 0.0)
        values[name] = node.outputs[0]
    palette = _new(nt, "ShaderNodeValToRGB", TINT + " Palette", x - 1200, y + 600)
    palette.color_ramp.interpolation = "CONSTANT"
    _ramp_stops(palette, [(k / float(TINT_SLOTS), (1.0, 1.0, 1.0, 1.0)) for k in range(TINT_SLOTS)])
    palette_b = _new(nt, "ShaderNodeValToRGB", TINT + " Palette B", x - 1200, y + 300)
    palette_b.color_ramp.interpolation = "CONSTANT"
    _ramp_stops(palette_b, [(k / float(TINT_SLOTS), (1.0, 1.0, 1.0, 1.0)) for k in range(TINT_SLOTS)])
    era = _new(nt, "ShaderNodeAttribute", TINT + " Era", x - 2400, y + 400, attribute_type="GEOMETRY",
               attribute_name="mmdd_era").outputs[2]
    fade = _new(nt, "ShaderNodeAttribute", TINT + " Era Fade", x - 2400, y + 600, attribute_type="GEOMETRY",
                attribute_name="mmdd_era_fade").outputs[2]
    is_copy = m("GREATER_THAN", era, 0.5, x=x - 2100, y=y + 400)
    # which colour: a copy its own, else A behind the front and B ahead of it
    rest = _new(nt, "ShaderNodeAttribute", TINT + " Rest", x - 2400, y - 1600, attribute_type="GEOMETRY",
                attribute_name=ATTR_REST).outputs["Vector"]
    sep = _new(nt, "ShaderNodeSeparateXYZ", TINT + " Rest Split", x - 2200, y - 1600)
    nt.links.new(rest, sep.inputs[0])
    across = m("DIVIDE", m("SUBTRACT", sep.outputs[0], values["Middle"], x=x - 2000, y=y - 1600),
               m("MAXIMUM", values["Half"], 1e-6, x=x - 2000, y=y - 1750), x=x - 1800, y=y - 1600)
    ahead = m("SUBTRACT", m("MULTIPLY", across, values["Side"], x=x - 1600, y=y - 1600), values["Front"],
              x=x - 1400, y=y - 1600)
    to_b = _smooth_node(nt, TINT + " Edge", ahead, 0.0, 0.06, x - 1200, y - 1600)
    slot_a = m("DIVIDE", m("ADD", m("SUBTRACT", m("MULTIPLY", era, is_copy, x=x - 1800, y=y + 200), is_copy,
                                    x=x - 1600, y=y + 200),
                           m("MULTIPLY", values["A"], m("SUBTRACT", 1.0, is_copy, x=x - 1800, y=y + 50), x=x - 1600,
                             y=y + 50), x=x - 1400, y=y + 100), float(TINT_SLOTS), x=x - 1200, y=y + 100)
    nt.links.new(m("ADD", slot_a, 0.5 / TINT_SLOTS, x=x - 1100, y=y + 100), palette.inputs[0])
    nt.links.new(m("ADD", m("DIVIDE", values["B"], float(TINT_SLOTS), x=x - 1300, y=y + 250), 0.5 / TINT_SLOTS,
                   x=x - 1100, y=y + 250), palette_b.inputs[0])
    b_side = m("MULTIPLY", to_b, m("SUBTRACT", 1.0, is_copy, x=x - 1000, y=y - 1700), x=x - 800, y=y - 1600)
    color = _lerp(nt, palette.outputs[0], palette_b.outputs[0], b_side, TINT + " Pick", x - 800, y + 300)
    on = m("MINIMUM", m("ADD", values["On"], is_copy, x=x - 1000, y=y - 2000), 1.0, x=x - 800, y=y - 2000)
    alpha_src = _alpha_source(nt)
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (TINT, i), out.location.x - 180, out.location.y + 900)
        _splice(nt, out, mix)
        source = mix.inputs[1].links[0].from_socket if mix.inputs[1].links else None
        nt.links.new(on, mix.inputs[0])
        if source is None:
            continue
        lit = _new(nt, "ShaderNodeShaderToRGB", "%s Lit %d" % (TINT, i), x - 600, y - 400 * i)
        nt.links.new(source, lit.inputs[0])
        grey = _new(nt, "ShaderNodeRGBToBW", "%s Grey %d" % (TINT, i), x - 400, y - 400 * i)
        nt.links.new(lit.outputs["Color"], grey.inputs[0])
        washed = _new(nt, "ShaderNodeVectorMath", "%s Wash %d" % (TINT, i), x - 200, y - 400 * i, operation="SCALE")
        nt.links.new(color, washed.inputs[0])
        # (dark cloth takes on the colour too, darker)
        nt.links.new(m("MULTIPLY_ADD", grey.outputs[0], 1.6, 0.35, x=x - 300, y=y - 400 * i - 150), washed.inputs[3])
        keep = _lerp(nt, lit.outputs["Color"], washed.outputs[0], 0.8, "%s Keep %d" % (TINT, i), x, y - 400 * i)
        flat = _new(nt, "ShaderNodeEmission", "%s Flat %d" % (TINT, i), x + 300, y - 400 * i)
        nt.links.new(keep, flat.inputs["Color"])
        # see-through where the material was (and the copies as they fade in and out)
        alpha = lit.outputs["Alpha"]
        if alpha_src is not None:
            alpha = m("MINIMUM", alpha, alpha_src, x=x + 100, y=y - 400 * i - 250)
        ghost = m("ADD", m("MULTIPLY", fade, is_copy, x=x - 100, y=y - 400 * i - 550),
                  m("SUBTRACT", 1.0, is_copy, x=x - 100, y=y - 400 * i - 700), x=x + 300, y=y - 400 * i - 450)
        alpha = m("MULTIPLY", alpha, ghost, x=x + 450, y=y - 400 * i - 300)
        clear = _new(nt, "ShaderNodeBsdfTransparent", "%s Clear %d" % (TINT, i), x + 300, y - 400 * i - 150)
        shown = _new(nt, "ShaderNodeMixShader", "%s Shown %d" % (TINT, i), x + 600, y - 400 * i)
        nt.links.new(alpha, shown.inputs[0])
        nt.links.new(clear.outputs[0], shown.inputs[1])
        nt.links.new(flat.outputs[0], shown.inputs[2])
        nt.links.new(shown.outputs[0], mix.inputs[2])
    if bpy.app.version < (4, 2, 0) and mat.blend_method == "OPAQUE":
        mat["mmd_disperse_tint_blend"] = mat.blend_method  # (the copies are see-through: legacy EEVEE needs it)
        mat.blend_method = "HASHED"
    mat[P_TINT] = 1


def update_tint(mat, palette, middle, half, drivers):
    """The tint's palette (up to TINT_SLOTS colours), the body's middle and half width across (object space), and its
    timing: `drivers` maps "On", "A", "B", "Front", "Side" to driver expressions on the frame (or numbers)."""
    nt = mat.node_tree
    nodes = nt.nodes if nt is not None else {}
    for name in (" Palette", " Palette B"):
        ramp = nodes.get(TINT + name)
        if ramp is not None:
            colors = list(palette)[:TINT_SLOTS] or [(1.0, 1.0, 1.0)]
            colors += [colors[-1]] * (TINT_SLOTS - len(colors))
            _ramp_stops(ramp, [(k / float(TINT_SLOTS), tuple(c) + (1.0,)) for k, c in enumerate(colors)])
    for name, value in (("Middle", middle), ("Half", half)):
        node = nodes.get("%s %s" % (TINT, name))
        if node is not None:
            node.outputs[0].default_value = value
    for name, expression in drivers.items():
        node = nodes.get("%s %s" % (TINT, name))
        if node is None:
            continue
        sock = node.outputs[0]
        sock.driver_remove("default_value")
        if isinstance(expression, str):
            driver = sock.driver_add("default_value").driver
            driver.type = "SCRIPTED"
            driver.expression = expression
        else:
            sock.default_value = float(expression)


def remove_tint(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_TINT):
        return
    for node in [n for n in nt.nodes if n.name.startswith(TINT) and n.bl_idname == "ShaderNodeValue"]:
        node.outputs[0].driver_remove("default_value")
    _unsplice(nt, TINT + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(TINT)]:
        nt.nodes.remove(node)
    if "mmd_disperse_tint_blend" in mat:
        mat.blend_method = mat["mmd_disperse_tint_blend"]
        del mat["mmd_disperse_tint_blend"]
    del mat[P_TINT]


# --------------------------------------------------------------------------- 1.16: the ghost (ghost.py)

def add_ghost(mat):
    """Splice the spirit look in front of every material output (GHOST + " Mix", nearly last: it fades what all of
    ours added too). As GHOST + " On" goes 0 .. 1 she turns see-through: nothing at all at the world height GHOST +
    " Feet" (her feet) and below, as solid as GHOST + " Alpha" from GHOST + " Fade" above it on; a rim of light in
    GHOST + " Color" round her outline, a glow flowing up her (a noise on the world position, rising with GHOST +
    " Tick", the frame), as bright as GHOST + " Strength". What reaches the mix is linked again by update_ghost."""
    nt = mat.node_tree
    if nt is None or mat.get(P_GHOST):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    m = _shader_math(nt, GHOST)
    x = min(n.location.x for n in outputs) - 400
    y = min(n.location.y for n in outputs) - 9600
    values = {}
    for k, (name, value) in enumerate((("On", 0.0), ("Feet", 0.0), ("Fade", 1.0), ("Alpha", 0.5), ("Tick", 0.0),
                                       ("Strength", 1.0))):
        node = _new(nt, "ShaderNodeValue", "%s %s" % (GHOST, name), x - 2400, y - 150 * k)
        node.outputs[0].default_value = value
        values[name] = node.outputs[0]
    color = _new(nt, "ShaderNodeRGB", GHOST + " Color", x - 2400, y - 1000)
    color.outputs[0].default_value = (0.6, 0.75, 1.0, 1.0)
    where = _new(nt, "ShaderNodeNewGeometry", GHOST + " Where", x - 2400, y + 400)
    split = _new(nt, "ShaderNodeSeparateXYZ", GHOST + " Split", x - 2200, y + 400)
    nt.links.new(where.outputs["Position"], split.inputs[0])
    fade = m("MAXIMUM", values["Fade"], 1e-5, x=x - 2000, y=y - 300)
    up = m("DIVIDE", m("SUBTRACT", split.outputs[2], values["Feet"], x=x - 2000, y=y + 300), fade, x=x - 1800,
           y=y + 300)
    rise = _smooth_node(nt, GHOST + " Rise", up, 0.0, 1.0, x - 1600, y + 300)
    solid = m("MULTIPLY", rise, values["Alpha"], x=x - 1400, y=y + 300)
    alpha = _alpha_source(nt)
    if alpha is not None:
        solid = m("MULTIPLY", solid, alpha, x=x - 1250, y=y + 300)
    # the glow: a rim round her outline and a noise flowing up her, faintest where she has faded out
    rim = _new(nt, "ShaderNodeLayerWeight", GHOST + " Rim", x - 1800, y - 300)
    rim.inputs["Blend"].default_value = 0.35
    flow_at = _new(nt, "ShaderNodeVectorMath", GHOST + " Flow At", x - 1800, y - 500, operation="SUBTRACT")
    nt.links.new(where.outputs["Position"], flow_at.inputs[0])
    lift = _new(nt, "ShaderNodeCombineXYZ", GHOST + " Lift", x - 2000, y - 600)
    nt.links.new(m("MULTIPLY", m("MULTIPLY", values["Tick"], fade, x=x - 2200, y=y - 700), 0.02, x=x - 2100,
                   y=y - 700), lift.inputs[2])
    nt.links.new(lift.outputs[0], flow_at.inputs[1])
    scaled = _new(nt, "ShaderNodeVectorMath", GHOST + " Flow Scale", x - 1600, y - 500, operation="DIVIDE")
    nt.links.new(flow_at.outputs[0], scaled.inputs[0])
    span = _new(nt, "ShaderNodeCombineXYZ", GHOST + " Flow Span", x - 1800, y - 700)
    for i in range(3):
        nt.links.new(m("MULTIPLY", fade, 0.6, x=x - 2000, y=y - 800 - 60 * i), span.inputs[i])
    nt.links.new(span.outputs[0], scaled.inputs[1])
    flow = _new(nt, "ShaderNodeTexNoise", GHOST + " Flow", x - 1400, y - 500)
    nt.links.new(scaled.outputs[0], flow.inputs["Vector"])
    flow.inputs["Scale"].default_value = 1.0
    flow.inputs["Detail"].default_value = 3.0
    wisps = _smooth_node(nt, GHOST + " Wisps", flow.outputs["Fac"], 0.45, 0.75, x - 1200, y - 500)
    glow = m("MULTIPLY", m("MULTIPLY", m("ADD", m("MULTIPLY", m("POWER", rim.outputs["Fresnel"], 1.5, x=x - 1400,
                                                                    y=y - 250), 1.2, x=x - 1200, y=y - 250),
                                             m("MULTIPLY", m("MULTIPLY", wisps, 0.5, x=x - 1100, y=y - 600),
                                               m("MULTIPLY_ADD", rise, -0.5, 1.0, x=x - 1200, y=y - 700), x=x - 1000,
                                               y=y - 600),
                                             x=x - 800, y=y - 400),
                               values["Strength"], x=x - 600, y=y - 400), values["On"], x=x - 400, y=y - 400)
    emission = _new(nt, "ShaderNodeEmission", GHOST + " Emission", x - 200, y - 400)
    nt.links.new(color.outputs[0], emission.inputs["Color"])
    nt.links.new(glow, emission.inputs["Strength"])
    clear = _new(nt, "ShaderNodeBsdfTransparent", GHOST + " Clear", x - 200, y - 100)
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (GHOST, i), out.location.x - 180, out.location.y + 1000)
        nt.links.new(values["On"], mix.inputs[0])
        _splice(nt, out, mix)
        lit = _new(nt, "ShaderNodeAddShader", "%s Lit %d" % (GHOST, i), x, y - 200 - 200 * i)
        nt.links.new(emission.outputs[0], lit.inputs[1])
        thin = _new(nt, "ShaderNodeMixShader", "%s Thin %d" % (GHOST, i), x + 200, y - 200 - 200 * i)
        nt.links.new(solid, thin.inputs[0])
        nt.links.new(clear.outputs[0], thin.inputs[1])
        nt.links.new(lit.outputs[0], thin.inputs[2])
        nt.links.new(thin.outputs[0], mix.inputs[2])
    if bpy.app.version < (4, 2, 0) and mat.blend_method == "OPAQUE":  # legacy EEVEE ignores transparency
        mat[P_GHOST_BLEND] = mat.blend_method
        mat.blend_method = "HASHED"
    mat[P_GHOST] = 1
    update_ghost(mat, (0.6, 0.75, 1.0), 1.0, 0.5)


def update_ghost(mat, color, strength, alpha):
    """The spirit's glow colour and strength, how solid she stays, and what reaches the ghost's mix linked again into
    the spirit look (it keeps what was added before it)."""
    nt = mat.node_tree
    if nt is None or not mat.get(P_GHOST):
        return
    nodes = nt.nodes
    nodes[GHOST + " Color"].outputs[0].default_value = tuple(color) + (1.0,)
    nodes[GHOST + " Strength"].outputs[0].default_value = strength
    nodes[GHOST + " Alpha"].outputs[0].default_value = alpha
    for node in [n for n in nodes if n.name.startswith(GHOST + " Mix ")]:
        i = node.name.rsplit(" ", 1)[1]
        lit = nodes.get("%s Lit %s" % (GHOST, i))
        if lit is None:
            continue
        for link in list(lit.inputs[0].links):
            nt.links.remove(link)
        if node.inputs[1].links:
            nt.links.new(node.inputs[1].links[0].from_socket, lit.inputs[0])


def remove_ghost(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_GHOST):
        return
    for node in [n for n in nt.nodes if n.name.startswith(GHOST)]:
        for fc in list(getattr(mat.node_tree.animation_data, "drivers", []) or []):
            if fc.data_path.startswith('nodes["%s"]' % node.name):
                mat.node_tree.driver_remove(fc.data_path, fc.array_index)
    _unsplice(nt, GHOST + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(GHOST)]:
        nt.nodes.remove(node)
    if P_GHOST_BLEND in mat:
        mat.blend_method = mat[P_GHOST_BLEND]
        del mat[P_GHOST_BLEND]
    del mat[P_GHOST]


# --------------------------------------------------------------------------- 1.16: the marionette's porcelain (puppet.py)

def add_porcelain(mat):
    """Splice white porcelain in at the surface (PORCELAIN + " Mix", right after the realistic look: what our other
    nodes add stays on top): ivory glaze with a hint of the material's own texture (its shading shows through, as a
    painted doll's), glossy under a clear coat, keeping the material's alpha; as much of it as PORCELAIN + " On" says
    (puppet.py drives it)."""
    nt = mat.node_tree
    if nt is None or mat.get(P_PORCELAIN):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    m = _shader_math(nt, PORCELAIN)
    x = min(n.location.x for n in outputs) - 400
    y = min(n.location.y for n in outputs) - 11200
    on = _new(nt, "ShaderNodeValue", PORCELAIN + " On", x - 1200, y + 300)
    on.outputs[0].default_value = 0.0
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", PORCELAIN + " BSDF", x - 600, y)
    shader = nt.nodes.get("mmd_shader")
    base = nt.nodes.get("mmd_base_tex")
    ivory = _new(nt, "ShaderNodeRGB", PORCELAIN + " Ivory", x - 1200, y)
    ivory.outputs[0].default_value = (0.92, 0.9, 0.86, 1.0)
    color = ivory.outputs[0]
    if base is not None and base.bl_idname == "ShaderNodeTexImage" and base.image is not None:
        bw = _new(nt, "ShaderNodeRGBToBW", PORCELAIN + " Shade", x - 1200, y - 150)
        nt.links.new(base.outputs["Color"], bw.inputs[0])
        painted = _new(nt, "ShaderNodeVectorMath", PORCELAIN + " Painted", x - 900, y - 100, operation="SCALE")
        nt.links.new(ivory.outputs[0], painted.inputs[0])
        nt.links.new(m("MULTIPLY_ADD", bw.outputs[0], 0.35, 0.7, x=x - 1000, y=y - 250), painted.inputs[3])
        color = painted.outputs[0]
    nt.links.new(color, bsdf.inputs["Base Color"])
    alpha = _alpha_source(nt)
    own = shader.inputs.get("Alpha") if shader is not None else None
    if own is not None and own.is_linked:
        alpha = m("MULTIPLY", alpha, own.links[0].from_socket, x=x - 900, y=y - 400) if alpha is not None else \
            own.links[0].from_socket
    elif own is not None and own.default_value < 1.0:
        alpha = m("MULTIPLY", alpha if alpha is not None else 1.0, own.default_value, x=x - 900, y=y - 400)
    if alpha is not None:
        nt.links.new(alpha, bsdf.inputs["Alpha"])
    _set_input(bsdf, ("Roughness",), 0.12)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.6)
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), 1.0)
    _set_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.03)
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (PORCELAIN, i), out.location.x - 180,
                   out.location.y + 1100)
        _splice(nt, out, mix)
        nt.links.new(on.outputs[0], mix.inputs[0])
        nt.links.new(bsdf.outputs[0], mix.inputs[2])
    mat[P_PORCELAIN] = 1


def remove_porcelain(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_PORCELAIN):
        return
    node = nt.nodes.get(PORCELAIN + " On")
    if node is not None:
        node.outputs[0].driver_remove("default_value")
    _unsplice(nt, PORCELAIN + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(PORCELAIN)]:
        nt.nodes.remove(node)
    del mat[P_PORCELAIN]


# --------------------------------------------------------------------------- 1.18: the sweat (sweat.py)

def add_sweat(mat):
    """Splice a sheen of sweat on top of the surface (SWEAT + " Add", after the glow): a wet film catching the light at
    grazing angles and small beads of sweat glinting (a Voronoi of the object's own coordinates, so they stay put on
    the body), added as glossy reflection as much as SWEAT + " On" says (sweat.py drives it), none where the material
    is see-through."""
    nt = mat.node_tree
    if nt is None or mat.get(P_SWEAT):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    m = _shader_math(nt, SWEAT)
    x = min(n.location.x for n in outputs) - 400
    y = min(n.location.y for n in outputs) - 12400
    on = _new(nt, "ShaderNodeValue", SWEAT + " On", x - 1400, y + 300)
    on.outputs[0].default_value = 0.0
    shine = _new(nt, "ShaderNodeValue", SWEAT + " Shine", x - 1400, y + 150)
    shine.outputs[0].default_value = 1.0
    coords = _new(nt, "ShaderNodeTexCoord", SWEAT + " Coords", x - 1600, y - 200)
    beads = _new(nt, "ShaderNodeTexVoronoi", SWEAT + " Beads", x - 1400, y - 200)
    nt.links.new(coords.outputs["Object"], beads.inputs["Vector"])
    beads.inputs["Scale"].default_value = 90.0
    bead = m("SUBTRACT", 1.0, m("DIVIDE", beads.outputs["Distance"], 0.16, x=x - 1200, y=y - 200, clamp=True),
             x=x - 1000, y=y - 200)
    bead = m("POWER", bead, 3.0, x=x - 800, y=y - 200)
    film = _new(nt, "ShaderNodeLayerWeight", SWEAT + " Film", x - 1200, y - 450)
    film.inputs["Blend"].default_value = 0.3
    wet = m("MULTIPLY", m("MULTIPLY", m("MULTIPLY_ADD", film.outputs["Fresnel"], 0.5, bead, x=x - 600, y=y - 300), on.outputs[0],
                          x=x - 400, y=y - 200), shine.outputs[0], x=x - 200, y=y - 200)
    alpha = _alpha_source(nt)
    if alpha is not None:
        wet = m("MULTIPLY", wet, alpha, x=x - 200, y=y - 400)
    gloss = _new(nt, "ShaderNodeBsdfGlossy", SWEAT + " Gloss", x - 400, y + 200)
    _set_input(gloss, ("Roughness",), 0.06)
    dark = _new(nt, "ShaderNodeEmission", SWEAT + " Dark", x - 400, y + 400)
    dark.inputs["Strength"].default_value = 0.0
    scaled = _new(nt, "ShaderNodeMixShader", SWEAT + " Scaled", x - 150, y + 300)
    nt.links.new(wet, scaled.inputs[0])
    nt.links.new(dark.outputs[0], scaled.inputs[1])
    nt.links.new(gloss.outputs[0], scaled.inputs[2])
    for i, out in enumerate(outputs):
        add = _new(nt, "ShaderNodeAddShader", "%s Add %d" % (SWEAT, i), out.location.x - 180, out.location.y + 1300)
        _splice(nt, out, add)
        nt.links.new(scaled.outputs[0], add.inputs[1])
    mat[P_SWEAT] = 1


def remove_sweat(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_SWEAT):
        return
    node = nt.nodes.get(SWEAT + " On")
    if node is not None:
        node.outputs[0].driver_remove("default_value")
    _unsplice(nt, SWEAT + " Add")
    for node in [n for n in nt.nodes if n.name.startswith(SWEAT)]:
        nt.nodes.remove(node)
    del mat[P_SWEAT]


# --------------------------------------------------------------------------- 1.16: the shadow play's leather (shadowplay.py)

def add_leather(mat):
    """Splice dyed leather in at the surface (LEATHER + " Mix", after the porcelain): the material's own colours,
    richer and lit from behind (the screen's light coming through: emission), with flowers cut out of it in rows
    across the screen (world X and Z times LEATHER + " Scale": holes, see-through); as much of it as LEATHER + " On"
    says (shadowplay.py drives it with how flat she is)."""
    nt = mat.node_tree
    if nt is None or mat.get(P_LEATHER):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    m = _shader_math(nt, LEATHER)
    x = min(n.location.x for n in outputs) - 400
    y = min(n.location.y for n in outputs) - 12400
    on = _new(nt, "ShaderNodeValue", LEATHER + " On", x - 1600, y + 300)
    scale = _new(nt, "ShaderNodeValue", LEATHER + " Scale", x - 1600, y + 150)
    scale.outputs[0].default_value = 1.0
    shader = nt.nodes.get("mmd_shader")
    base = nt.nodes.get("mmd_base_tex")
    if base is not None and base.bl_idname == "ShaderNodeTexImage" and base.image is not None:
        color = base.outputs["Color"]
    else:
        rgb = _new(nt, "ShaderNodeRGB", LEATHER + " Color", x - 1600, y)
        diffuse = shader.inputs.get("Diffuse Color") if shader is not None else None
        rgb.outputs[0].default_value = tuple(diffuse.default_value) if diffuse is not None and \
            not diffuse.is_linked else tuple(mat.diffuse_color)
        color = rgb.outputs[0]
    dyed = _new(nt, "ShaderNodeHueSaturation", LEATHER + " Dye", x - 1300, y)
    dyed.inputs["Saturation"].default_value = 1.9
    dyed.inputs["Value"].default_value = 1.0
    nt.links.new(color, dyed.inputs["Color"])
    hide = _new(nt, "ShaderNodeMixRGB", LEATHER + " Hide", x - 1200, y - 150, blend_type="ADD")  # (dark: red-brown)
    hide.inputs[0].default_value = 1.0
    nt.links.new(dyed.outputs[0], hide.inputs[1])
    hide.inputs[2].default_value = (0.3, 0.07, 0.02, 1.0)
    warm = _new(nt, "ShaderNodeMixRGB", LEATHER + " Warm", x - 1100, y, blend_type="MULTIPLY")
    warm.inputs[0].default_value = 0.6
    nt.links.new(hide.outputs[0], warm.inputs[1])
    warm.inputs[2].default_value = (1.0, 0.72, 0.42, 1.0)
    glow = _new(nt, "ShaderNodeEmission", LEATHER + " Glow", x - 700, y)
    nt.links.new(warm.outputs[0], glow.inputs["Color"])
    glow.inputs["Strength"].default_value = 1.15
    # the flowers cut out: in rows across the screen, a ring of petals round each middle
    where = _new(nt, "ShaderNodeNewGeometry", LEATHER + " Where", x - 1600, y - 300)
    split = _new(nt, "ShaderNodeSeparateXYZ", LEATHER + " Split", x - 1400, y - 300)
    nt.links.new(where.outputs["Position"], split.inputs[0])
    u = m("FRACT", m("MULTIPLY", split.outputs[0], scale.outputs[0], x=x - 1200, y=y - 250), x=x - 1000, y=y - 250)
    v = m("FRACT", m("MULTIPLY", split.outputs[2], scale.outputs[0], x=x - 1200, y=y - 400), x=x - 1000, y=y - 400)
    du, dv = m("SUBTRACT", u, 0.5, x=x - 800, y=y - 250), m("SUBTRACT", v, 0.5, x=x - 800, y=y - 400)
    r = m("SQRT", m("ADD", m("MULTIPLY", du, du, x=x - 600, y=y - 250), m("MULTIPLY", dv, dv, x=x - 600, y=y - 400),
                    x=x - 400, y=y - 300), x=x - 200, y=y - 300)
    a = m("ARCTAN2", dv, du, x=x - 600, y=y - 550)
    petal = m("MULTIPLY_ADD", m("COSINE", m("MULTIPLY", a, 6.0, x=x - 400, y=y - 550), x=x - 200, y=y - 550), 0.07,
              0.25, x=0, y=y - 550)
    ring = m("MULTIPLY", m("GREATER_THAN", r, m("MULTIPLY", petal, 0.55, x=200, y=y - 450), x=400, y=y - 400),
             m("LESS_THAN", r, petal, x=400, y=y - 550), x=600, y=y - 450)
    hole = m("MAXIMUM", ring, m("LESS_THAN", r, 0.035, x=400, y=y - 700), x=800, y=y - 500)
    alpha = _alpha_source(nt)
    own = shader.inputs.get("Alpha") if shader is not None else None
    if own is not None and own.is_linked:
        alpha = m("MULTIPLY", alpha, own.links[0].from_socket, x=x - 900, y=y - 800) if alpha is not None else \
            own.links[0].from_socket
    solid = m("SUBTRACT", 1.0, hole, x=1000, y=y - 500)
    if alpha is not None:
        solid = m("MULTIPLY", solid, alpha, x=1100, y=y - 600)
    clear = _new(nt, "ShaderNodeBsdfTransparent", LEATHER + " Clear", x - 700, y - 200)
    for i, out in enumerate(outputs):
        cut = _new(nt, "ShaderNodeMixShader", "%s Cut %d" % (LEATHER, i), x + 1200, y - 200 * i)
        nt.links.new(solid, cut.inputs[0])
        nt.links.new(clear.outputs[0], cut.inputs[1])
        nt.links.new(glow.outputs[0], cut.inputs[2])
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (LEATHER, i), out.location.x - 180,
                   out.location.y + 1000)
        _splice(nt, out, mix)
        nt.links.new(on.outputs[0], mix.inputs[0])
        nt.links.new(cut.outputs[0], mix.inputs[2])
    if bpy.app.version < (4, 2, 0) and mat.blend_method == "OPAQUE":  # legacy EEVEE ignores transparency
        mat[P_LEATHER_BLEND] = mat.blend_method
        mat.blend_method = "HASHED"
    mat[P_LEATHER] = 1


def update_leather(mat, expression, scale):
    """How flat she is (a driver expression on the frame) and how many flowers a world unit."""
    nt = mat.node_tree
    if nt is None or not mat.get(P_LEATHER):
        return
    nt.nodes[LEATHER + " Scale"].outputs[0].default_value = scale
    sock = nt.nodes[LEATHER + " On"].outputs[0]
    sock.driver_remove("default_value")
    driver = sock.driver_add("default_value").driver
    driver.type = "SCRIPTED"
    driver.expression = expression


def remove_leather(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_LEATHER):
        return
    node = nt.nodes.get(LEATHER + " On")
    if node is not None:
        node.outputs[0].driver_remove("default_value")
    _unsplice(nt, LEATHER + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(LEATHER)]:
        nt.nodes.remove(node)
    if P_LEATHER_BLEND in mat:
        mat.blend_method = mat[P_LEATHER_BLEND]
        del mat[P_LEATHER_BLEND]
    del mat[P_LEATHER]


# --------------------------------------------------------------------------- 1.16: into the painting (shadowplay.py)

def add_oil(mat):
    """Splice oil paint in at the surface (OIL + " Mix", after the leather): the material's own colours laid on in
    strokes (a noise stretched along the canvas, world X and Z times OIL + " Scale"), a little richer and warmer under
    varnish, with the fine cracks of old paint; lit as it is. As much of it as OIL + " On" says."""
    nt = mat.node_tree
    if nt is None or mat.get(P_OIL):
        return
    outputs = _outputs(nt)
    if not outputs:
        return
    m = _shader_math(nt, OIL)
    x = min(n.location.x for n in outputs) - 400
    y = min(n.location.y for n in outputs) - 13600
    on = _new(nt, "ShaderNodeValue", OIL + " On", x - 1600, y + 300)
    scale = _new(nt, "ShaderNodeValue", OIL + " Scale", x - 1600, y + 150)
    scale.outputs[0].default_value = 1.0
    shader = nt.nodes.get("mmd_shader")
    base = nt.nodes.get("mmd_base_tex")
    if base is not None and base.bl_idname == "ShaderNodeTexImage" and base.image is not None:
        color = base.outputs["Color"]
    else:
        rgb = _new(nt, "ShaderNodeRGB", OIL + " Color", x - 1600, y)
        diffuse = shader.inputs.get("Diffuse Color") if shader is not None else None
        rgb.outputs[0].default_value = tuple(diffuse.default_value) if diffuse is not None and \
            not diffuse.is_linked else tuple(mat.diffuse_color)
        color = rgb.outputs[0]
    where = _new(nt, "ShaderNodeNewGeometry", OIL + " Where", x - 1600, y - 300)
    split = _new(nt, "ShaderNodeSeparateXYZ", OIL + " Split", x - 1400, y - 300)
    nt.links.new(where.outputs["Position"], split.inputs[0])
    strokes_at = _new(nt, "ShaderNodeCombineXYZ", OIL + " Strokes At", x - 1200, y - 300)
    nt.links.new(m("MULTIPLY", split.outputs[0], m("MULTIPLY", scale.outputs[0], 3.0, x=x - 1400, y=y - 450),
                   x=x - 1300, y=y - 350), strokes_at.inputs[0])
    nt.links.new(m("MULTIPLY", split.outputs[2], m("MULTIPLY", scale.outputs[0], 0.8, x=x - 1400, y=y - 550),
                   x=x - 1300, y=y - 500), strokes_at.inputs[1])
    strokes = _new(nt, "ShaderNodeTexNoise", OIL + " Strokes", x - 1000, y - 300)
    nt.links.new(strokes_at.outputs[0], strokes.inputs["Vector"])
    strokes.inputs["Scale"].default_value = 1.0
    strokes.inputs["Detail"].default_value = 6.0
    rich = _new(nt, "ShaderNodeHueSaturation", OIL + " Rich", x - 1200, y)
    rich.inputs["Saturation"].default_value = 1.3
    nt.links.new(color, rich.inputs["Color"])
    nt.links.new(m("MULTIPLY_ADD", strokes.outputs["Fac"], 0.9, 0.55, x=x - 800, y=y - 300), rich.inputs["Value"])
    nt.links.new(m("MULTIPLY_ADD", strokes.outputs["Fac"], 0.08, 0.46, x=x - 800, y=y - 150), rich.inputs["Hue"])
    warm = _new(nt, "ShaderNodeMixRGB", OIL + " Varnish", x - 900, y, blend_type="MULTIPLY")
    warm.inputs[0].default_value = 0.35
    nt.links.new(rich.outputs[0], warm.inputs[1])
    warm.inputs[2].default_value = (1.0, 0.82, 0.55, 1.0)
    cracks = _new(nt, "ShaderNodeTexVoronoi", OIL + " Cracks", x - 1000, y - 600, feature="DISTANCE_TO_EDGE")
    nt.links.new(where.outputs["Position"], cracks.inputs["Vector"])
    nt.links.new(m("MULTIPLY", scale.outputs[0], 9.0, x=x - 1200, y=y - 700), cracks.inputs["Scale"])
    line = m("SUBTRACT", 1.0, m("MULTIPLY", m("LESS_THAN", cracks.outputs["Distance"], 0.03, x=x - 800, y=y - 600),
                                0.45, x=x - 600, y=y - 600), x=x - 400, y=y - 600)
    painted = _new(nt, "ShaderNodeVectorMath", OIL + " Painted", x - 600, y, operation="SCALE")
    nt.links.new(warm.outputs[0], painted.inputs[0])
    nt.links.new(line, painted.inputs[3])
    bsdf = _new(nt, "ShaderNodeBsdfPrincipled", OIL + " BSDF", x - 300, y)
    nt.links.new(painted.outputs[0], bsdf.inputs["Base Color"])
    _set_input(bsdf, ("Roughness",), 0.58)
    _set_input(bsdf, ("Coat Weight", "Clearcoat"), 0.12)
    impasto = _new(nt, "ShaderNodeBump", OIL + " Impasto", x - 600, y - 400)  # (the paint laid on thick)
    impasto.inputs["Strength"].default_value = 0.45
    nt.links.new(strokes.outputs["Fac"], impasto.inputs["Height"])
    nt.links.new(impasto.outputs["Normal"], bsdf.inputs["Normal"])
    alpha = _alpha_source(nt)
    own = shader.inputs.get("Alpha") if shader is not None else None
    if own is not None and own.is_linked:
        alpha = m("MULTIPLY", alpha, own.links[0].from_socket, x=x - 600, y=y - 800) if alpha is not None else \
            own.links[0].from_socket
    if alpha is not None:
        nt.links.new(alpha, bsdf.inputs["Alpha"])
    for i, out in enumerate(outputs):
        mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (OIL, i), out.location.x - 180, out.location.y + 900)
        _splice(nt, out, mix)
        nt.links.new(on.outputs[0], mix.inputs[0])
        nt.links.new(bsdf.outputs[0], mix.inputs[2])
    mat[P_OIL] = 1


def update_oil(mat, expression, scale):
    nt = mat.node_tree
    if nt is None or not mat.get(P_OIL):
        return
    nt.nodes[OIL + " Scale"].outputs[0].default_value = scale
    sock = nt.nodes[OIL + " On"].outputs[0]
    sock.driver_remove("default_value")
    driver = sock.driver_add("default_value").driver
    driver.type = "SCRIPTED"
    driver.expression = expression


def remove_oil(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_OIL):
        return
    node = nt.nodes.get(OIL + " On")
    if node is not None:
        node.outputs[0].driver_remove("default_value")
    _unsplice(nt, OIL + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(OIL)]:
        nt.nodes.remove(node)
    del mat[P_OIL]


# --------------------------------------------------------------------------- 1.19: the lining of the torn cloth (peel.py)

def add_lining(mat, colour, fire=(1.0, 0.45, 0.1)):
    """Splice the lining in (LINING + " Mix", after the sweat): where the cloth of one of peel.py's twins (the object
    attribute LINING_ON) is seen from its inside, a satin of `colour` strewn with small gold crests (a Voronoi of the
    object's own coordinates, LINING_SCALE cells a unit); everywhere else, and on her, it is as it was. Cut-outs stay
    cut out. On a layer of the layered tearing (1.21) its outside takes the colour of its age, as much as the object
    attribute LINING_ERA says: the material as it is lit (Shader to RGB, EEVEE), its brightness (shadows lifted) in
    LINING_ERA_COLOR. Where the twin's geometry says it is glossy (LINING_GLOSS, 1.22: the balloon, the wax) it
    shines (a Glossy BSDF added), and its inside is as its outside rather than the lining. Where it says it is hot
    (LINING_HEAT, 1.23: the chunks of Shatter and Fuse) the cracks between the chunks (the walls of the cells it is cut
    in, LINING_CELLS) glow in `fire`, and so does its inside.
    Called again, it only sets the colours (a splice from before 1.23 is made anew)."""
    nt = mat.node_tree
    if nt is None:
        return
    if mat.get(P_LINING) and mat.get(P_LINING) < 3:
        remove_lining(mat)
    if not mat.get(P_LINING):
        outputs = _outputs(nt)
        if not outputs:
            return
        m = _shader_math(nt, LINING)
        x = min(n.location.x for n in outputs) - 400
        y = min(n.location.y for n in outputs) - 13600
        on = _new(nt, "ShaderNodeAttribute", LINING + " On", x - 1600, y + 300, attribute_type="OBJECT",
                  attribute_name=LINING_ON)
        inside = _new(nt, "ShaderNodeNewGeometry", LINING + " Inside", x - 1600, y + 100)
        era = _new(nt, "ShaderNodeAttribute", LINING + " Era", x - 1800, y + 500, attribute_type="OBJECT",
                   attribute_name=LINING_ERA)
        era_colour = _new(nt, "ShaderNodeAttribute", LINING + " Era Colour", x - 1800, y + 700,
                          attribute_type="OBJECT", attribute_name=LINING_ERA_COLOR)
        gloss = _new(nt, "ShaderNodeAttribute", LINING + " Gloss", x - 1800, y + 900, attribute_type="GEOMETRY",
                     attribute_name=LINING_GLOSS)
        heat = _new(nt, "ShaderNodeAttribute", LINING + " Heat", x - 2200, y + 1500, attribute_type="GEOMETRY",
                    attribute_name=LINING_HEAT)
        hot = m("MAXIMUM", heat.outputs[2], 0.0, x=x - 2000, y=y + 1500)
        fac = m("MULTIPLY", on.outputs["Fac"], m("MAXIMUM", inside.outputs["Backfacing"], m(
            "MAXIMUM", era.outputs["Fac"], m("MAXIMUM", gloss.outputs["Fac"], m("MULTIPLY", hot, 50.0, x=x - 2000,
                                                                                y=y + 300, clamp=True),
                                             x=x - 1900, y=y + 300), x=x - 1800, y=y + 300), x=x - 1600, y=y + 300),
            x=x - 1400, y=y + 200)
        # (1.23) the cracks between the chunks: the walls of the cells they are cut in, glowing as hot as they are,
        # and the inside of them glowing too
        cells = _new(nt, "ShaderNodeAttribute", LINING + " Cells", x - 2200, y + 1800, attribute_type="GEOMETRY",
                     attribute_name=LINING_CELLS)
        walls = _new(nt, "ShaderNodeTexVoronoi", LINING + " Walls", x - 2000, y + 1800, feature="DISTANCE_TO_EDGE")
        nt.links.new(cells.outputs["Vector"], walls.inputs["Vector"])
        walls.inputs["Scale"].default_value = 1.0
        crack = m("SUBTRACT", 1.0, _smooth_node(nt, LINING + " Crack", walls.outputs["Distance"], 0.0, 0.022,
                                                x - 1800, y + 1800), x=x - 1600, y=y + 1800)
        halo = m("SUBTRACT", 1.0, _smooth_node(nt, LINING + " Halo", walls.outputs["Distance"], 0.0, 0.07,
                                               x - 1800, y + 2000), x=x - 1600, y=y + 2000)
        burn = m("MULTIPLY", hot, m("ADD", m("MULTIPLY_ADD", crack, 5.0, m("MULTIPLY", halo, 0.3, x=x - 1400,
                                                                            y=y + 2000), x=x - 1200, y=y + 1900),
                                    m("MULTIPLY", inside.outputs["Backfacing"], 1.0, x=x - 1400, y=y + 2150),
                                    x=x - 1000, y=y + 2000), x=x - 800, y=y + 1900)
        fire_colour = _new(nt, "ShaderNodeRGB", LINING + " Fire", x - 1000, y + 2300)
        fire_light = _new(nt, "ShaderNodeEmission", LINING + " Fire Light", x - 600, y + 2000)
        nt.links.new(fire_colour.outputs[0], fire_light.inputs["Color"])
        nt.links.new(burn, fire_light.inputs["Strength"])
        alpha = _alpha_source(nt)
        if alpha is not None:
            fac = m("MULTIPLY", fac, alpha, x=x - 1200, y=y + 200)
        colour_node = _new(nt, "ShaderNodeRGB", LINING + " Colour", x - 1600, y - 100)
        scale = _new(nt, "ShaderNodeAttribute", LINING + " Scale", x - 1800, y - 300, attribute_type="OBJECT",
                     attribute_name=LINING_SCALE)
        coords = _new(nt, "ShaderNodeTexCoord", LINING + " Coords", x - 1800, y - 500)
        crests = _new(nt, "ShaderNodeTexVoronoi", LINING + " Crests", x - 1400, y - 400)
        nt.links.new(coords.outputs["Object"], crests.inputs["Vector"])
        nt.links.new(scale.outputs["Fac"], crests.inputs["Scale"])
        crest = m("SUBTRACT", 1.0, m("DIVIDE", m("MAXIMUM", m("SUBTRACT", crests.outputs["Distance"], 0.16,
                                                               x=x - 1200, y=y - 400), 0.0, x=x - 1000, y=y - 400),
                                     0.06, x=x - 800, y=y - 400, clamp=True), x=x - 600, y=y - 400)
        gold = _lerp(nt, colour_node.outputs[0], (1.0, 0.72, 0.28), crest, LINING + " Gold", x - 600, y - 200)
        satin = _new(nt, "ShaderNodeBsdfPrincipled", LINING + " Satin", x - 200, y - 100)
        nt.links.new(gold, satin.inputs["Base Color"])
        _set_input(satin, ("Roughness",), 0.35)
        nt.links.new(m("MULTIPLY", crest, 0.9, x=x - 400, y=y - 500), satin.inputs["Metallic"])
        shine = _new(nt, "ShaderNodeBsdfGlossy", LINING + " Shine", x - 400, y + 1100)
        nt.links.new(m("MULTIPLY", gloss.outputs["Fac"], 0.75, x=x - 600, y=y + 1100), shine.inputs["Color"])
        _set_input(shine, ("Roughness",), 0.15)
        # (the inside of a balloon or of wax is the same stuff: the lining is gone once it is a third glossy)
        back = m("MULTIPLY", inside.outputs["Backfacing"], m("SUBTRACT", 1.0, m("MULTIPLY", gloss.outputs["Fac"], 3.0,
                                                                                x=x - 800, y=y + 1300, clamp=True),
                                                              x=x - 600, y=y + 1300), x=x - 400, y=y + 1300)
        for i, out in enumerate(outputs):
            mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (LINING, i), out.location.x - 180,
                       out.location.y + 1500)
            _splice(nt, out, mix)
            nt.links.new(fac, mix.inputs[0])
            # the outside of a layer of an age: the material as lit, its brightness in the age's colour
            side = _new(nt, "ShaderNodeMixShader", "%s Side %d" % (LINING, i), x, y + 400 + 300 * i)
            nt.links.new(back, side.inputs[0])
            nt.links.new(satin.outputs[0], side.inputs[2])
            if mix.inputs[1].links:
                lit = _new(nt, "ShaderNodeShaderToRGB", "%s Lit %d" % (LINING, i), x - 800, y + 900 + 300 * i)
                nt.links.new(mix.inputs[1].links[0].from_socket, lit.inputs[0])
                grey = _new(nt, "ShaderNodeRGBToBW", "%s Grey %d" % (LINING, i), x - 600, y + 900 + 300 * i)
                nt.links.new(lit.outputs["Color"], grey.inputs[0])
                aged = _new(nt, "ShaderNodeVectorMath", "%s Aged %d" % (LINING, i), x - 400, y + 900 + 300 * i,
                            operation="SCALE")
                nt.links.new(era_colour.outputs["Color"], aged.inputs[0])
                # (its shadows lifted: a black suit takes the colour of its age too)
                nt.links.new(m("MULTIPLY_ADD", grey.outputs[0], 1.4, 0.2, x=x - 400, y=y + 750 + 300 * i),
                             aged.inputs[3])
                glow = _new(nt, "ShaderNodeEmission", "%s Aged Light %d" % (LINING, i), x - 200, y + 900 + 300 * i)
                nt.links.new(aged.outputs[0], glow.inputs["Color"])
                # (as it is, or in the colour of its age; shining where it is glossy)
                aged_or_not = _new(nt, "ShaderNodeMixShader", "%s Age %d" % (LINING, i), x - 100, y + 1100 + 300 * i)
                nt.links.new(era.outputs["Fac"], aged_or_not.inputs[0])
                nt.links.new(mix.inputs[1].links[0].from_socket, aged_or_not.inputs[1])
                nt.links.new(glow.outputs[0], aged_or_not.inputs[2])
                shining = _new(nt, "ShaderNodeAddShader", "%s Shining %d" % (LINING, i), x, y + 1300 + 300 * i)
                nt.links.new(aged_or_not.outputs[0], shining.inputs[0])
                nt.links.new(shine.outputs[0], shining.inputs[1])
                nt.links.new(shining.outputs[0], side.inputs[1])
            burning = _new(nt, "ShaderNodeAddShader", "%s Burning %d" % (LINING, i), x + 200, y + 400 + 300 * i)
            nt.links.new(side.outputs[0], burning.inputs[0])
            nt.links.new(fire_light.outputs[0], burning.inputs[1])
            nt.links.new(burning.outputs[0], mix.inputs[2])
        mat[P_LINING] = 3
    for name, value in ((" Colour", colour), (" Fire", fire)):
        node = nt.nodes.get(LINING + name)
        if node is not None:
            node.outputs[0].default_value = tuple(value[:3]) + (1.0,)


def remove_lining(mat):
    nt = mat.node_tree
    if nt is None or not mat.get(P_LINING):
        return
    _unsplice(nt, LINING + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(LINING)]:
        nt.nodes.remove(node)
    del mat[P_LINING]


# --- 1.39, mini armour (pack.py): the pack's shell, its rings, the awakening's light in the seams
PACK_MATERIAL = "MMD Disperse Pack"  # + " " + the shell's style (Case, Fruit, Egg)
PACK_RING_MATERIAL = "MMD Disperse Pack Ring"
SEAM_MATERIAL = "MMD Disperse Seam"


def ensure_pack_material(style):
    """Mini armour's pack shell (pack.py) in `style`, glowing in the glow colour towards its outline as it is about to
    open (ATTR_PACK x how brightly; the material's MMDD_Color / MMDD_Strength the colour and strength):
    * CASE: dark gunmetal, glossy, glowing towards its outline;
    * FRUIT: a glossy orange fruit with ridges down it, glowing from inside;
    * EGG: a white shell, glowing through where it is thin."""
    from .node_groups import ATTR_PACK

    name = "%s %s" % (PACK_MATERIAL, style.title())
    mat, nt, out = _fresh(name)
    if mat is None:
        return bpy.data.materials[name]
    s = _Nodes(nt)
    m = s.math
    glow, _opened, _frame = s.split(s.attribute(ATTR_PACK, -1800, 0).outputs["Vector"], -1600, 0)
    tint = s.node("ShaderNodeRGB", -800, 800)
    tint.name = tint.label = "MMDD_Color"
    strength = s.node("ShaderNodeValue", -800, 1000)
    strength.name = strength.label = "MMDD_Strength"
    facing = s.node("ShaderNodeLayerWeight", -1600, 400)
    facing.inputs["Blend"].default_value = 0.3
    rim = m("POWER", facing.outputs["Facing"], 2.0, x=-1400, y=400)
    coord = s.node("ShaderNodeTexCoord", -1800, -400).outputs["Object"]
    if style == "CASE":
        base, roughness, metallic = (0.045, 0.05, 0.06), 0.28, 0.9
        light = m("MULTIPLY", glow, m("MULTIPLY_ADD", rim, 1.4, 0.15, x=-1000, y=200), x=-400, y=0)
    elif style == "FRUIT":
        cx, cy, _cz = s.split(coord, -1600, -400)
        ridges = m("POWER", m("ABSOLUTE", m("SINE", m("MULTIPLY", m("ARCTAN2", cy, cx, x=-1400, y=-400), 6.0,
                                                    x=-1200, y=-400), x=-1000, y=-400), x=-800, y=-400), 8.0,
                   x=-600, y=-400)
        base, roughness, metallic = (1.0, 0.42, 0.04), 0.22, 0.0
        light = m("MULTIPLY", glow, m("ADD", m("MULTIPLY_ADD", rim, 1.2, 0.35, x=-1000, y=200),
                                      m("MULTIPLY", ridges, 0.8, x=-400, y=-500), x=-200, y=0), x=0, y=-100)
    else:
        base, roughness, metallic = (0.93, 0.91, 0.86), 0.45, 0.0
        light = m("MULTIPLY", glow, m("MULTIPLY_ADD", rim, 1.3, 0.12, x=-1000, y=200), x=-400, y=0)
    shader = s.principled(400, 0, color=base, roughness=roughness, metallic=metallic, emission=tint.outputs[0],
                          strength=m("MULTIPLY", light, strength.outputs[0], x=200, y=-200))
    nt.links.new(shader, out.inputs["Surface"])
    mat.diffuse_color = tuple(base) + (1.0,)
    return mat


def update_pack_material(style, color, strength):
    mat = bpy.data.materials.get("%s %s" % (PACK_MATERIAL, style.title()))
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Color"].outputs[0].default_value = tuple(color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = strength


def _plain_glow(name):
    """Pure light in MMDD_Color at MMDD_Strength, casting no shadow."""
    mat, nt, out = _fresh(name)
    if mat is None:
        return bpy.data.materials[name]
    s = _Nodes(nt)
    tint = s.node("ShaderNodeRGB", -400, 200)
    tint.name = tint.label = "MMDD_Color"
    strength = s.node("ShaderNodeValue", -400, 0)
    strength.name = strength.label = "MMDD_Strength"
    nt.links.new(s.emission(tint.outputs[0], strength.outputs[0], 0, 0), out.inputs["Surface"])
    _no_shadow(mat)
    return mat


def ensure_pack_ring_material():
    """The pack's glowing rings (the glow colour)."""
    return _plain_glow(PACK_RING_MATERIAL)


def ensure_seam_material():
    """The awakening's light in the seams (Seam Color)."""
    return _plain_glow(SEAM_MATERIAL)


def update_plain_glow(name, color, strength):
    mat = bpy.data.materials.get(name)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Color"].outputs[0].default_value = tuple(color) + (1.0,)
    nodes["MMDD_Strength"].outputs[0].default_value = strength
    mat.diffuse_color = tuple(color) + (1.0,)


# --- 1.40, what grows out from under the skin (growth.py)
GROWTH_MATERIAL = "MMD Disperse Growth"


def ensure_growth_material():
    """What grows out from under the skin (growth.py), by its kind (ATTR_GROW x: GROWTH_KINDS by index, -1 an eye's
    lid): horns, blades and the tail in the horn colour (bone: waxy, a little sheen), the chainsaws' steel, the dorsal
    plates glowing from their edges in the glow colour (ATTR_GROW y), the eyes white with a glowing iris (the eye
    colour) and a black pupil facing out (ATTR_GROW_LOCAL: +z from its middle at z 0.2), the lids dark skin."""
    from .node_groups import ATTR_GROW, ATTR_GROW_LOCAL

    mat, nt, out = _fresh(GROWTH_MATERIAL)
    if mat is None:
        return bpy.data.materials[GROWTH_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    kind, glow, _grown = s.split(s.attribute(ATTR_GROW, -2400, 0).outputs["Vector"], -2200, 0)
    lp = s.attribute(ATTR_GROW_LOCAL, -2400, -400).outputs["Vector"]
    bone = s.node("ShaderNodeRGB", -1200, 900)
    bone.name = bone.label = "MMDD_Bone"
    tint = s.node("ShaderNodeRGB", -1200, 700)
    tint.name = tint.label = "MMDD_Glow"
    iris_c = s.node("ShaderNodeRGB", -1200, 500)
    iris_c.name = iris_c.label = "MMDD_Eye"

    def is_kind(k, y):
        return m("COMPARE", kind, float(k), 0.5 if k < 0 else 0.1, x=-1800, y=y)

    saw, plate, eye, lid = is_kind(2, 300), is_kind(3, 150), is_kind(4, 0), is_kind(-1, -150)
    # the eye: from its middle (z 0.2) the way it faces
    ex, ey, ez = s.split(lp, -2200, -400)
    look = s.vmath("NORMALIZE", s.combine(ex, ey, m("SUBTRACT", ez, 0.2, x=-2000, y=-550), -1800, -450), x=-1600,
                   y=-450)
    _lx, _ly, front = s.split(look, -1400, -450)
    iris = s.smooth(front, 0.82, 0.86, -1200, -400)
    pupil = s.smooth(front, 0.95, 0.965, -1200, -600)
    eye_color = s.lerp(s.lerp((0.95, 0.93, 0.88), iris_c.outputs[0], iris, -1000, -350), (0.0, 0.0, 0.0), pupil,
                       -800, -400)
    color = s.lerp(bone.outputs[0], (0.32, 0.33, 0.35), saw, -1000, 300)
    color = s.lerp(color, eye_color, eye, -600, 200)
    color = s.lerp(color, (0.05, 0.04, 0.04), lid, -400, 100)
    metallic = m("MULTIPLY", saw, 0.9, x=-600, y=-800)
    roughness = m("SUBTRACT", 0.45, m("ADD", m("MULTIPLY", saw, 0.15, x=-800, y=-950),
                                      m("MULTIPLY", eye, 0.3, x=-800, y=-1100), x=-600, y=-1000), x=-400, y=-1000)
    # the plates glow towards their edges (the outline as the camera sees it), the irises glow
    facing = s.node("ShaderNodeLayerWeight", -1600, 800)
    facing.inputs["Blend"].default_value = 0.35
    rim = m("POWER", facing.outputs["Facing"], 1.5, x=-1400, y=800)
    plate_light = m("MULTIPLY", plate, m("MULTIPLY", glow, m("MULTIPLY_ADD", rim, 1.5, 0.35, x=-1000, y=800),
                                         x=-800, y=800), x=-600, y=800)
    eye_light = m("MULTIPLY", eye, m("MULTIPLY", glow, m("SUBTRACT", iris, pupil, x=-1000, y=-250), x=-800, y=-200),
                  x=-600, y=-200)
    emit_color = s.lerp(tint.outputs[0], iris_c.outputs[0], eye, -400, 600)
    shader = s.principled(200, 0, color=color, roughness=roughness, metallic=metallic, emission=emit_color,
                          strength=m("ADD", plate_light, eye_light, x=0, y=400))
    nt.links.new(shader, out.inputs["Surface"])
    mat.diffuse_color = (0.82, 0.77, 0.66, 1.0)
    return mat


def update_growth_material(bone, glow, eye):
    mat = bpy.data.materials.get(GROWTH_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Bone"].outputs[0].default_value = tuple(bone) + (1.0,)
    nodes["MMDD_Glow"].outputs[0].default_value = tuple(glow) + (1.0,)
    nodes["MMDD_Eye"].outputs[0].default_value = tuple(eye) + (1.0,)
    mat.diffuse_color = tuple(bone) + (1.0,)


# --- 1.49, the belt wrapping round her (belt.py)
BELT_MATERIAL = "MMD Disperse Belt"


def ensure_belt_material():
    """(1.49) The belt: dark metal glowing in the glow colour, the buckle flashing as it closes (ATTR_BELT_FLASH)."""
    from .node_groups import ATTR_BELT_FLASH

    mat, nt, out = _fresh(BELT_MATERIAL)
    if mat is None:
        return bpy.data.materials[BELT_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    flash = s.attribute(ATTR_BELT_FLASH, -900, -300).outputs["Fac"]
    light = s.node("ShaderNodeRGB", -900, 200)
    light.name = light.label = "MMDD_Belt"
    power = s.node("ShaderNodeValue", -900, 0)
    power.name = power.label = "MMDD_Belt_Glow"
    bsdf = s.node("ShaderNodeBsdfPrincipled", -300, 300)
    _set_input(bsdf, ("Base Color",), (0.08, 0.08, 0.09, 1.0))
    _set_input(bsdf, ("Metallic",), 1.0)
    _set_input(bsdf, ("Roughness",), 0.3)
    glow = s.node("ShaderNodeEmission", -300, -100)
    nt.links.new(light.outputs[0], glow.inputs["Color"])
    nt.links.new(m("MULTIPLY", power.outputs[0], m("MULTIPLY_ADD", flash, 5.0, 1.0, x=-600, y=-300), x=-500, y=-150),
                 glow.inputs["Strength"])
    both = s.node("ShaderNodeAddShader", 0, 100)
    nt.links.new(bsdf.outputs[0], both.inputs[0])
    nt.links.new(glow.outputs[0], both.inputs[1])
    nt.links.new(both.outputs[0], out.inputs["Surface"])
    return mat


def update_belt_material(color, glow):
    mat = bpy.data.materials.get(BELT_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Belt"].outputs[0].default_value = tuple(color)[:3] + (1.0,)
    nodes["MMDD_Belt_Glow"].outputs[0].default_value = float(glow)


# --- 1.47, her shadow changes first (umbra.py)
UMBRA_MATERIAL = "MMD Disperse Shadow Only"
WALL_MATERIAL = "MMD Disperse Shadow Wall"


def _hashed_shadows(mat):
    """Make `mat` throw shadows by its see-through-ness (legacy EEVEE: hashed shadows; EEVEE Next: transparent ones),
    returning what to put back."""
    if hasattr(mat, "shadow_method"):
        was = mat.shadow_method
        mat.shadow_method = "HASHED"
        return was
    if hasattr(mat, "use_transparent_shadow"):
        was = mat.use_transparent_shadow
        mat.use_transparent_shadow = True
        return was
    return None


def _put_back_shadows(mat, was):
    if was is None:
        return
    if hasattr(mat, "shadow_method") and isinstance(was, str):
        mat.shadow_method = was
    elif hasattr(mat, "use_transparent_shadow"):
        mat.use_transparent_shadow = bool(was)


def ensure_umbra_material():
    """(1.47) Seen by shadow rays only: clear to the camera (and everything else), solid where shadows are cast."""
    mat, nt, out = _fresh(UMBRA_MATERIAL)
    if mat is None:
        return bpy.data.materials[UMBRA_MATERIAL]
    s = _Nodes(nt)
    path = s.node("ShaderNodeLightPath", -600, 200)
    clear = s.node("ShaderNodeBsdfTransparent", -400, 0)
    solid = s.node("ShaderNodeBsdfDiffuse", -400, -200)
    mix = s.node("ShaderNodeMixShader", -100, 0)
    nt.links.new(path.outputs["Is Shadow Ray"], mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(solid.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    if hasattr(mat, "blend_method"):
        mat.blend_method = "HASHED"
    elif hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    _hashed_shadows(mat)
    mat.diffuse_color = (0.0, 0.0, 0.0, 0.0)
    return mat


def ensure_wall_material():
    """(1.47) The wall the shadows fall on: plain matte off-white."""
    mat, nt, out = _fresh(WALL_MATERIAL)
    if mat is None:
        return bpy.data.materials[WALL_MATERIAL]
    s = _Nodes(nt)
    bsdf = s.node("ShaderNodeBsdfPrincipled", -300, 0)
    _set_input(bsdf, ("Base Color",), (0.78, 0.76, 0.72, 1.0))
    _set_input(bsdf, ("Roughness",), 0.9)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.1)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return mat


def add_umbra(mat, start, end):
    """(1.47) Let shadow rays through `mat` from frame `start` to frame `end` (spliced last before its outputs; its
    shadows hashed meanwhile, put back by remove_umbra)."""
    nt = mat.node_tree
    if nt is None:
        return
    if mat.get(P_UMBRA) is None:
        outputs = _outputs(nt)
        if not outputs:
            return
        x = min(n.location.x for n in outputs) - 250
        y = min(n.location.y for n in outputs) - 1600
        path = _new(nt, "ShaderNodeLightPath", UMBRA + " Path", x - 600, y)
        window = _new(nt, "ShaderNodeValue", UMBRA + " Window", x - 600, y - 300)
        through = _new(nt, "ShaderNodeMath", UMBRA + " Through", x - 400, y - 100, operation="MULTIPLY")
        nt.links.new(path.outputs["Is Shadow Ray"], through.inputs[0])
        nt.links.new(window.outputs[0], through.inputs[1])
        clear = _new(nt, "ShaderNodeBsdfTransparent", UMBRA + " Clear", x - 200, y - 300)
        for i, out in enumerate(outputs):
            mix = _new(nt, "ShaderNodeMixShader", "%s Mix %d" % (UMBRA, i), out.location.x - 180, out.location.y + 300)
            nt.links.new(through.outputs[0], mix.inputs[0])
            nt.links.new(clear.outputs[0], mix.inputs[2])
            _splice(nt, out, mix)
        was = _hashed_shadows(mat)
        mat[P_UMBRA] = "" if was is None else (was if isinstance(was, str) else int(bool(was)))
    window = nt.nodes.get(UMBRA + " Window")
    if window is not None:
        sock = window.outputs[0]
        sock.driver_remove("default_value")
        driver = sock.driver_add("default_value").driver
        driver.type = "SCRIPTED"
        driver.expression = "(frame >= %.2f) * (frame < %.2f)" % (start, end)


def remove_umbra(mat):
    nt = mat.node_tree
    if nt is None or mat.get(P_UMBRA) is None:
        return
    _unsplice(nt, UMBRA + " Mix")
    for node in [n for n in nt.nodes if n.name.startswith(UMBRA)]:
        if node.bl_idname == "ShaderNodeValue":
            node.outputs[0].driver_remove("default_value")
        nt.nodes.remove(node)
    was = mat[P_UMBRA]
    del mat[P_UMBRA]
    if was != "":
        _put_back_shadows(mat, was if isinstance(was, str) else bool(was))


# --- 1.46, wings (wings.py)
WINGS_MATERIAL = "MMD Disperse Wings"
WING_LOOKS = (  # by style (node_groups.WING_STYLES): colour (None: Wing Color), metallic, roughness
    (None, 0.0, 0.6),  # feathers
    ((1.0, 0.55, 0.7), 0.0, 0.45),  # petals
    ((0.85, 0.87, 0.92), 1.0, 0.12),  # sequins
    ((1.0, 0.74, 0.28), 1.0, 0.22),  # gold leaf
    ((0.035, 0.02, 0.028), 0.0, 0.5),  # a bat's webs
)


def ensure_wings_material():
    """(1.46) The wings (wings.py), by their style (ATTR_WING x) and where on a feather (ATTR_WING_LOCAL: x across,
    z along, z -1 the bone along the leading edge): feathers in the wing colour with a darker quill down their middle
    and paler tips, petals pink going white at their tips, sequins glittering silver, gold leaf, a bat's dark webs
    with darker veins; a soft glow in the glow colour (ATTR_WING z) at their rims (update_wings_material)."""
    from .node_groups import ATTR_WING, ATTR_WING_LOCAL

    mat, nt, out = _fresh(WINGS_MATERIAL)
    if mat is None:
        return bpy.data.materials[WINGS_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    style, _along, glow = s.split(s.attribute(ATTR_WING, -2400, 0).outputs["Vector"], -2200, 0)
    lx, _ly, lz = s.split(s.attribute(ATTR_WING_LOCAL, -2400, -400).outputs["Vector"], -2200, -400)
    tint = s.node("ShaderNodeRGB", -1600, 600)
    tint.name = tint.label = "MMDD_Wing"
    light = s.node("ShaderNodeRGB", -1600, 400)
    light.name = light.label = "MMDD_Wing_Glow"
    quill = s.smooth(m("ABSOLUTE", lx, x=-2000, y=-600), 0.0, 0.035, -1800, -600)  # (0 on the quill .. 1 off it)
    tip = s.smooth(lz, 0.55, 1.0, -1800, -800)
    is_bone = m("LESS_THAN", lz, -0.5, x=-1800, y=-1000)
    # each style's colour, then picked by the style
    feather = s.lerp(s.scaled(tint.outputs[0], 0.72, -1400, 600), tint.outputs[0], quill, -1200, 600)
    feather = s.lerp(feather, (1.0, 1.0, 1.0), m("MULTIPLY", tip, 0.35, x=-1400, y=300), -1000, 600)
    colour = feather
    metal = 0.0
    rough = WING_LOOKS[0][2]
    for k, (c, mt, rg) in enumerate(WING_LOOKS[1:], start=1):
        pick = m("COMPARE", style, float(k), 0.1, x=-1400, y=-1200 - 200 * k)
        base = tuple(c)
        if k == 1:  # petals: white towards their tips
            look = s.lerp(base, (1.0, 0.95, 0.97), tip, -1200, -1200)
        elif k == 4:  # webs: darker veins along them
            veins = m("POWER", m("SUBTRACT", 1.0, s.smooth(m("ABSOLUTE", m("SUBTRACT", m("FRACT", m(
                "MULTIPLY", lx, 4.0, x=-1800, y=-2200), x=-1600, y=-2200), 0.5, x=-1400, y=-2200), x=-1200, y=-2200),
                0.0, 0.08, -1000, -2200), x=-800, y=-2200), 2.0, x=-600, y=-2200)
            look = s.lerp(base, (0.0, 0.0, 0.0), m("MULTIPLY", veins, 0.7, x=-400, y=-2200), -200, -2200)
        else:
            look = s.node("ShaderNodeRGB", -1200, -1200 - 200 * k)
            look.outputs[0].default_value = base + (1.0,)
            look = look.outputs[0]
        colour = s.lerp(colour, look, pick, -600, -1200 - 200 * k)
        metal = m("ADD", m("MULTIPLY", pick, mt, x=-800, y=-2600 - 150 * k), metal, x=-600, y=-2600 - 150 * k)
        rough = m("ADD", m("MULTIPLY", pick, rg - WING_LOOKS[0][2], x=-800, y=-3300 - 150 * k), rough, x=-600,
                  y=-3300 - 150 * k)
    # (the bone along the leading edge: pale ivory, or black for a bat)
    bat = m("COMPARE", style, 4.0, 0.1, x=-600, y=-1000)
    bone = s.lerp((0.92, 0.88, 0.8), (0.02, 0.01, 0.015), bat, -400, -1000)
    colour = s.lerp(colour, bone, is_bone, -200, -800)
    # sequins glitter: bright cells
    cells = s.node("ShaderNodeTexVoronoi", -1400, -3900)
    nt.links.new(s.node("ShaderNodeTexCoord", -1600, -3900).outputs["Object"], cells.inputs["Vector"])
    cells.inputs["Scale"].default_value = 400.0
    sparkle = m("MULTIPLY", m("COMPARE", style, 2.0, 0.1, x=-1200, y=-4100),
                m("GREATER_THAN", cells.outputs["Color"], 0.85, x=-1200, y=-3900), x=-1000, y=-4000)
    bsdf = s.node("ShaderNodeBsdfPrincipled", 0, 200)
    nt.links.new(colour, bsdf.inputs["Base Color"])
    _feed(nt, bsdf.inputs["Metallic"], metal)
    _feed(nt, bsdf.inputs["Roughness"], rough)
    rim = s.node("ShaderNodeLayerWeight", -400, -1600)
    rim.inputs["Blend"].default_value = 0.35
    shine = m("MULTIPLY", glow, m("ADD", m("MULTIPLY", rim.outputs["Facing"], 1.5, x=-200, y=-1600),
                                  m("MULTIPLY", sparkle, 6.0, x=-200, y=-1750), x=0, y=-1650), x=200, y=-1600)
    light_ = s.node("ShaderNodeEmission", 200, -200)
    nt.links.new(light.outputs[0], light_.inputs["Color"])
    nt.links.new(shine, light_.inputs["Strength"])
    both = s.node("ShaderNodeAddShader", 500, 0)
    nt.links.new(bsdf.outputs[0], both.inputs[0])
    nt.links.new(light_.outputs[0], both.inputs[1])
    nt.links.new(both.outputs[0], out.inputs["Surface"])
    return mat


def update_wings_material(color, glow):
    mat = bpy.data.materials.get(WINGS_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Wing"].outputs[0].default_value = tuple(color)[:3] + (1.0,)
    nodes["MMDD_Wing_Glow"].outputs[0].default_value = tuple(glow)[:3] + (1.0,)
    mat.diffuse_color = tuple(color)[:3] + (1.0,)


# --- 1.45, the clouds parting over her (clouds.py)
CLOUD_MATERIAL = "MMD Disperse Clouds"
CLOUD_HOLE = 1.6  # the hole is this many of her heights across when open ...
CLOUD_SOFT = (0.8, 2.2)  # ... its rim this soft, lit this far out
CLOUD_NOISE = (0.32, 6.0, 0.62)  # the clouds: noise scale (per height), detail, roughness


def ensure_cloud_material():
    """(1.45) The clouds (clouds.py; object coordinates are her heights): a noise turning with the object's mmdd_cloud_turn
    makes them dark and thick or thin, a hole as wide as its mmdd_cloud_hole says is cut over her head, its rim lit in
    the light colour, the far edge fading out (update_cloud_material: colours, light)."""
    mat, nt, out = _fresh(CLOUD_MATERIAL)
    if mat is None:
        return bpy.data.materials[CLOUD_MATERIAL]
    _blended(mat)
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "NONE"
    s = _Nodes(nt)
    m = s.math
    coord = s.node("ShaderNodeTexCoord", -2200, 0).outputs["Object"]
    turn = s.attribute("mmdd_cloud_turn", -2200, -300, kind="OBJECT").outputs["Fac"]
    hole = s.attribute("mmdd_cloud_hole", -2200, -500, kind="OBJECT").outputs["Fac"]
    turned = s.node("ShaderNodeVectorRotate", -1900, 0, rotation_type="Z_AXIS")
    nt.links.new(coord, turned.inputs["Vector"])
    nt.links.new(turn, turned.inputs["Angle"])
    noise = s.node("ShaderNodeTexNoise", -1600, 0, noise_dimensions="4D")
    nt.links.new(turned.outputs[0], noise.inputs["Vector"])
    nt.links.new(m("MULTIPLY", turn, 3.0, x=-1800, y=-200), noise.inputs["W"])
    noise.inputs["Scale"].default_value = CLOUD_NOISE[0]
    noise.inputs["Detail"].default_value = CLOUD_NOISE[1]
    noise.inputs["Roughness"].default_value = CLOUD_NOISE[2]
    dense = s.smooth(noise.outputs["Fac"], 0.38, 0.68, -1300, 0)
    cx, cy, _cz = s.split(coord, -1900, -700)
    r = m("SQRT", m("ADD", m("MULTIPLY", cx, cx, x=-1700, y=-700), m("MULTIPLY", cy, cy, x=-1700, y=-850),
                    x=-1500, y=-750), x=-1300, y=-750)
    hole_r = m("MULTIPLY", hole, 0.5 * CLOUD_HOLE, x=-1500, y=-500)
    opened = s.smooth(r, hole_r, m("ADD", hole_r, CLOUD_SOFT[0], x=-1300, y=-550), -1100, -600)
    far = m("SUBTRACT", 1.0, s.smooth(r, 6.0, 9.0, -1100, -900), x=-900, y=-900)
    alpha = m("MULTIPLY", m("MULTIPLY", m("MULTIPLY_ADD", dense, 0.65, 0.35, x=-1000, y=0), opened, x=-800, y=-300),
              far, x=-600, y=-400)
    lit = m("MULTIPLY", m("SUBTRACT", 1.0, s.smooth(r, hole_r, m("ADD", hole_r, CLOUD_SOFT[1], x=-1300, y=-1100),
                                                    -1100, -1100), x=-900, y=-1100), hole, x=-700, y=-1100)
    dark = s.node("ShaderNodeRGB", -1000, 400)
    dark.name = dark.label = "MMDD_Cloud"
    light = s.node("ShaderNodeRGB", -1000, 200)
    light.name = light.label = "MMDD_Cloud_Light"
    power = s.node("ShaderNodeValue", -1000, -1300)
    power.name = power.label = "MMDD_Cloud_Power"
    colour = s.lerp(dark.outputs[0], light.outputs[0], m("MULTIPLY", lit, 0.8, x=-700, y=200), -500, 300)
    bsdf = s.node("ShaderNodeBsdfPrincipled", -200, 200)
    _set_input(bsdf, ("Roughness",), 1.0)
    _set_input(bsdf, ("Specular IOR Level", "Specular"), 0.0)
    nt.links.new(colour, bsdf.inputs["Base Color"])
    glow = s.node("ShaderNodeEmission", -200, -200)
    nt.links.new(light.outputs[0], glow.inputs["Color"])
    nt.links.new(m("MULTIPLY", m("MULTIPLY", lit, lit, x=-500, y=-1200), power.outputs[0], x=-300, y=-1200),
                 glow.inputs["Strength"])
    both = s.node("ShaderNodeAddShader", 100, 0)
    nt.links.new(bsdf.outputs[0], both.inputs[0])
    nt.links.new(glow.outputs[0], both.inputs[1])
    clear = s.node("ShaderNodeBsdfTransparent", 100, -300)
    mix = s.node("ShaderNodeMixShader", 400, 0)
    nt.links.new(alpha, mix.inputs["Fac"])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(both.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return mat


def update_cloud_material(cloud, light, power):
    mat = bpy.data.materials.get(CLOUD_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Cloud"].outputs[0].default_value = tuple(cloud)[:3] + (1.0,)
    nodes["MMDD_Cloud_Light"].outputs[0].default_value = tuple(light)[:3] + (1.0,)
    nodes["MMDD_Cloud_Power"].outputs[0].default_value = 6.0 * float(power)
    mat.diffuse_color = tuple(cloud)[:3] + (1.0,)


# --- 1.42, the bones forming before the flesh (bones.py)
BONES_MATERIAL = "MMD Disperse Bones"
BONE_FRESH_GLOW = 2.5  # a bone just formed glows this many times as brightly ...
BONE_RIM_GLOW = 1.5  # ... and its rims (turned away from the camera) this much more, like an X-ray


def ensure_bones_material():
    """(1.42) The bones (bones.py): ivory, glowing in their colour (update_bones_material: Bone Color, Bone Glow),
    brighter just as they form (ATTR_BONE_FRESH) and at their rims."""
    from .node_groups import ATTR_BONE_FRESH

    mat, nt, out = _fresh(BONES_MATERIAL)
    if mat is None:
        return bpy.data.materials[BONES_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    colour = s.node("ShaderNodeRGB", -1200, 400)
    colour.name = colour.label = "MMDD_Bone"
    glow = s.node("ShaderNodeValue", -1200, 200)
    glow.name = glow.label = "MMDD_Bone_Glow"
    fresh = s.attribute(ATTR_BONE_FRESH, -1200, 0).outputs["Fac"]
    rim = s.node("ShaderNodeLayerWeight", -1200, -250)
    rim.inputs["Blend"].default_value = 0.4
    strength = m("MULTIPLY", glow.outputs[0], m("ADD", m("MULTIPLY_ADD", fresh, BONE_FRESH_GLOW - 1.0, 1.0, x=-900,
                                                         y=0),
                                                m("MULTIPLY", rim.outputs["Facing"], BONE_RIM_GLOW, x=-900, y=-250),
                                                x=-700, y=-100), x=-500, y=0)
    bsdf = s.node("ShaderNodeBsdfPrincipled", -200, 300)
    _set_input(bsdf, ("Roughness",), 0.45)
    nt.links.new(colour.outputs[0], bsdf.inputs["Base Color"])
    light = s.node("ShaderNodeEmission", -200, -100)
    nt.links.new(colour.outputs[0], light.inputs["Color"])
    nt.links.new(strength, light.inputs["Strength"])
    both = s.node("ShaderNodeAddShader", 200, 100)
    nt.links.new(bsdf.outputs[0], both.inputs[0])
    nt.links.new(light.outputs[0], both.inputs[1])
    nt.links.new(both.outputs[0], out.inputs["Surface"])
    return mat


def update_bones_material(color, glow):
    mat = bpy.data.materials.get(BONES_MATERIAL)
    if mat is None or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    nodes["MMDD_Bone"].outputs[0].default_value = tuple(color)[:3] + (1.0,)
    nodes["MMDD_Bone_Glow"].outputs[0].default_value = float(glow)
    mat.diffuse_color = tuple(color)[:3] + (1.0,)


# --- 1.41, the splat storm's dots and the blocks (node_groups._dots)
SPLAT_MATERIAL = "MMD Disperse Splat"
BLOCK_MATERIAL = "MMD Disperse Block"
SPLAT_SOFT = 5.0  # how soft a dot is: its light falls off as exp(-SPLAT_SOFT r^2) from its middle (r 1 at the rim)


def ensure_splat_material():
    """A splat: the outfit's colour there (ATTR_RGB on the instance), unlit as a splat's light is baked in, see-through
    towards its rim (a gaussian on the square's own coordinates, ATTR_DOT_UV) and as it fades (ATTR_DOT x)."""
    from .node_groups import ATTR_DOT, ATTR_DOT_UV, ATTR_RGB

    mat, nt, out = _fresh(SPLAT_MATERIAL)
    if mat is None:
        return bpy.data.materials[SPLAT_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    uv = s.attribute(ATTR_DOT_UV, -1400, 0).outputs["Vector"]
    soft = m("EXPONENT", m("MULTIPLY", s.vmath("DOT_PRODUCT", uv, uv, x=-1200, y=0), -SPLAT_SOFT, x=-1000, y=0),
             x=-800, y=0)
    show = s.split(s.attribute(ATTR_DOT, -1400, -300, kind="INSTANCER").outputs["Vector"], -1200, -300)[0]
    alpha = m("MULTIPLY", soft, show, x=-600, y=-100)
    color = s.attribute(ATTR_RGB, -1400, 300, kind="INSTANCER").outputs["Color"]
    emit = s.emission(color, 1.0, -400, 300)
    clear = s.node("ShaderNodeBsdfTransparent", -400, 100)
    nt.links.new(s.mix_shader(alpha, clear.outputs[0], emit, 0, 200), out.inputs["Surface"])
    _blended(mat)
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "NONE"
    mat.use_backface_culling = False
    mat.diffuse_color = (0.8, 0.8, 0.8, 0.5)
    return mat


def ensure_block_material():
    """A toy brick: the outfit's colour there (ATTR_RGB on the instance), glossy plastic."""
    from .node_groups import ATTR_RGB

    mat, nt, out = _fresh(BLOCK_MATERIAL)
    if mat is None:
        return bpy.data.materials[BLOCK_MATERIAL]
    s = _Nodes(nt)
    color = s.attribute(ATTR_RGB, -800, 200, kind="INSTANCER").outputs["Color"]
    nt.links.new(s.principled(0, 0, color=color, roughness=0.28), out.inputs["Surface"])
    mat.diffuse_color = (0.8, 0.2, 0.2, 1.0)
    return mat


GLASS_MATERIAL = "MMD Disperse Glass"


def ensure_glass_material():
    """(1.41) The liquid glass lens: thick clear glass (fully transmissive, IOR 1.45, smooth) that EEVEE refracts
    through as it does the clear ice (_refraction), a thin rainbow glowing round its rim where it is seen edge-on (3.6
    has no dispersion: this stands in for it)."""
    mat, nt, out = _fresh(GLASS_MATERIAL)
    if mat is None:
        return bpy.data.materials[GLASS_MATERIAL]
    s = _Nodes(nt)
    m = s.math
    facing = s.node("ShaderNodeLayerWeight", -1200, 300)
    facing.inputs["Blend"].default_value = 0.2
    rim = m("POWER", facing.outputs["Facing"], 3.0, x=-1000, y=300)
    rainbow = s.ramp(m("FRACT", m("MULTIPLY", facing.outputs["Facing"], 1.7, x=-1000, y=100), x=-800, y=100),
                     [(0.0, (1.0, 0.2, 0.2)), (0.2, (1.0, 0.9, 0.2)), (0.4, (0.2, 1.0, 0.4)), (0.6, (0.2, 0.7, 1.0)),
                      (0.8, (0.6, 0.3, 1.0)), (1.0, (1.0, 0.2, 0.6))], -600, 100)
    bsdf = s.node("ShaderNodeBsdfPrincipled", -200, 0)
    bsdf.inputs["Base Color"].default_value = (0.95, 0.98, 1.0, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.0
    bsdf.inputs["IOR"].default_value = 1.45
    _set_input(bsdf, ("Transmission Weight", "Transmission"), 1.0)
    emission = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    nt.links.new(rainbow, emission)
    nt.links.new(m("MULTIPLY", rim, 0.8, x=-600, y=-200), bsdf.inputs["Emission Strength"])
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    _refraction(mat, True)
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "NONE"
    mat.diffuse_color = (0.8, 0.9, 1.0, 0.3)
    return mat
