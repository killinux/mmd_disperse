"""Procedural Geometry Nodes trees for the suit-up effect.

Mirrors the Hell FX "Spider-Man suit-up" tutorial:

* a sphere mask (an empty) whose scale is the reveal radius,
* the boundary is broken up with a noise texture,
* the new outfit is deleted outside the sphere and its edge is pushed out
  along the normals with a Map Range gradient,
* a hexagonal wire layer (Triangulate -> Dual Mesh -> Mesh to Curve ->
  Curve to Mesh) crawls along the boundary,
* the old outfit is shrunk inwards and then deleted behind the boundary.

Beyond the tutorial, the distance can come from a precomputed arrival field (the wave flows over the body
or sweeps up / down, see arrival.py), the old outfit can break into flakes and particles instead, the new
outfit can show up as a hologram ahead of the edge, and the edge can glitch: horizontal slices flicker
between the two outfits. Once the new outfit is complete it can flash (all at once, or a band of light sweeps
over it) and burst into sparkles (finale). The new outfit can first form as a dark undersuit with its final look
trailing behind, and both outfits mark how close each vertex is to the cut so materials can light up the inside
seen through it. Both outfits can also break into scales that turn over as the edge passes, the old outfit on one
side of every scale and the new one on the other (Mystique), and the wires, the rim, the finale and the particles
can pulse on the beats of the music. Arcs of lightning can crackle along the edge after a bolt strikes the start
point, and a transporter beam can shimmer one outfit away and the other in inside a column of light.
"""

import hashlib
import math
import os

import bpy

VERSION = 39  # (1.50: the steam as pieces lock, the magic circle, the drops of drool; the islands worked out twice)
CACHE_PREFIX = "mmd_disperse_node_groups_"  # the main groups, once built, are kept in the user's config folder

FIELD_GROUP = "MMDDisperse Field"
TARGET_GROUP = "MMDDisperse Target"
BASE_GROUP = "MMDDisperse Base"
RIBBON_GROUP = "MMDDisperse Ribbon"
PROBE_GROUP = "MMDDisperse Probe"
VENOM_GROUP = "MMDDisperse Venom"
RING_GROUP = "MMDDisperse Ring"
DOMAIN_GROUP = "MMDDisperse Domain"
TRAIL_GROUP = "MMDDisperse Trail"
STEPS_GROUP = "MMDDisperse Steps"
SHELL_GROUP = "MMDDisperse Shell"
MIST_GROUP = "MMDDisperse Mist"
TITLE_GROUP = "MMDDisperse Finish Title"
TITLE_TEXT = "MMDD Title Text"  # its String to Curves node (finish.py sets its font)
TONGUE_GROUP = "MMDDisperse Tongue"  # 1.29 (roar.py): the symbiote's tongue
SLIME_GROUP = "MMDDisperse Slime"  # 1.31 (roar.py): strands of slime between its jaws
FANGS_GROUP = "MMDDisperse Fangs"  # 1.33 (roar.py): the symbiote's 3D fangs
SWALLOW_GROUP = "MMDDisperse Swallow"  # 1.34 (swallow.py): the goo swallows her hair
PACK_GROUP = "MMDDisperse Pack"  # 1.39 (pack.py): mini armour's case, fruit or egg, or its glowing rings
GROWTH_GROUP = "MMDDisperse Growth"  # 1.40 (growth.py): horns, blades, plates, eyes, a tail out from under the skin
BONES_GROUP = "MMDDisperse Bones"  # 1.42 (bones.py): glowing bones forming before the flesh grows over them
WINGS_GROUP = "MMDDisperse Wings"  # 1.46 (wings.py): wings unfolding from her back
BELT_GROUP = "MMDDisperse Belt"  # 1.49 (belt.py): the belt wrapping round her waist
ATTR_BELT = "mmdd_belt"  # on the belt's points: x how far round from the buckle (0 .. 1), y the radius the edge reaches
# them at, z 1 on the buckle
ATTR_BELT_FLASH = "mmdd_belt_flash"  # on what is drawn: how brightly it flashes (the buckle as it closes)
BELT_INPUTS = (
    ("Mask", "NodeSocketObject", None, None, None, None),
    ("Wrap From", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Wrap Frames", "NodeSocketFloat", 18.0, 0.0, 1e6, None),
    ("Fade", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Thickness", "NodeSocketFloat", 0.2, 0.0, 1e9, None),
    ("Buckle", "NodeSocketFloat", 0.8, 0.0, 1e9, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
)

ATTR_EDGE = "disperse_edge"
ATTR_LOCK = "disperse_lock"
ATTR_REST = "rest_position"
ATTR_ARRIVAL = "disperse_arrival"
ATTR_HOLO = "disperse_holo"
# Leave behind (see launch.py): world position of each vertex at its moment, when it broke off (old outfit) or when
# its finale star was born (new outfit) ...
ATTR_LAUNCH = "disperse_launch"
# ... and per face corner when its whole piece broke off (old outfit) or took off to fly in (new outfit).
ATTR_CHUNK_LAUNCH = "disperse_chunk_launch"
ATTR_CUT = "disperse_cut"  # 1 at the edge, fading with the distance from it: back faces there glow (inner glow)
ATTR_LAYER = "disperse_layer"  # new outfit: 1 where it still shows the dark undersuit
# Old outfit: 0 far ahead of the edge .. 1 at it (and behind): materials draw black veins, frost or char there.
ATTR_AHEAD = "disperse_ahead"
ATTR_AGE = "mmdd_age"  # mask radius minus the noisy distance; scratch attribute of the Base group and the probe
ATTR_PIECE_AGE = "mmdd_piece_age"  # probe: the age a whole piece is timed by
ATTR_VERTEX = "mmdd_vertex"  # probe: original vertex index of a vertex of the cut mesh
ATTR_CORNER = "mmdd_corner"  # probe: original face corner index
ATTR_ISLAND = "mmdd_island"  # probe: chunk of a vertex of the cut mesh
ATTR_NORMAL = "mmdd_normal"  # scratch attribute of the particle emitters, removed again
ATTR_PICK = "mmdd_pick"  # scratch: faces that release a finale star
ATTR_HELD = "mmdd_held"  # scratch: positions put aside while the recorded spots of the fly-in pieces are measured
ATTR_START = "mmdd_start"  # scratch: centre of a fly-in piece where it took off ...
ATTR_START_NORMAL = "mmdd_start_normal"  # ... and its normal there
ATTR_FLIP = "mmdd_flip"  # scratch: how far the scale of a face has turned over (0 .. 1)
ATTR_CELL = "mmdd_cell"  # scratch: the scale a face belongs to
ATTR_PAINT = "disperse_paint"  # new outfit, line art / ink wash: 1 still a drawing .. 0 in its own colours
ATTR_SHADOW = "disperse_shadow"  # rising from the shadow: 1 where the outfit is (flattened into) its black shadow
ATTR_SCREEN = "mmdd_screen"  # the front's panel / TV static (rings.py): x, y across it (-1 .. 1), z the frame
ATTR_SCREEN_STYLE = "mmdd_screen_style"  # ... 0 the glowing panel, 1 the static
ATTR_WATER = "mmdd_water"  # ... the toon water: x along it (0 at its head .. 1), y across it (-1 .. 1), z the frame
ATTR_SMOKE = "mmdd_smoke_clear"  # smoke puff (on its instances): 0 dense .. 1 cleared (0 when missing: still dense)
ATTR_FRAME = "mmdd_frame"  # the frame, on what the materials animate: the digital rain, the transporter beam's column
ATTR_BEAM = "mmdd_beam"  # the beam's column: x, y round it (cosine, sine), z up it (0 at the bottom .. 1 at the top)
ATTR_VARIANT = "mmdd_variant"  # particle shapes made of several (the code glyphs): which one a face belongs to
ATTR_FLAME = "mmdd_flame"  # flames: how strongly the shell round the body burns (0 .. 1)
ATTR_FLAME_CARD = "mmdd_flame_card"  # ... a tongue of flame: x across it (-1 .. 1), y up it (0 .. 1), z 1
ATTR_FLAME_SEED = "mmdd_flame_seed"  # ... each tongue's own random number (on the instances)
ATTR_PETAL = "mmdd_petal"  # the lotus: x across a petal (-1 .. 1), y up it (0 .. 1), z 0 outer / 1 inner petals
ATTR_BAND = "mmdd_band"  # rings drawn as bands (soul rings, the shockwave): across the band, -1 .. 1
ATTR_SOUL = "mmdd_soul"  # soul rings (on the instances): x which ring (its colour), y how bright
ATTR_HUSK = "disperse_husk"  # the old outfit's husk left behind: 1 solid .. 0 gone (0 elsewhere)
ATTR_DIR = "mmdd_dir"  # the world change's sky: the direction from its centre (a unit vector)
ATTR_GROUND = "mmdd_ground"  # ... its floor: x, y from the centre and z the floor's radius now, all in Reach
ATTR_DOMAIN = "mmdd_domain"  # ... all of it: x how far it has opened (0 .. 1), y how far it has closed, z the frame
ATTR_AXIS = "mmdd_axis"  # ... the stage: on its lights' instances where the dancer is (they light up only beyond her),
# on its floor the spotlight's pool (x, y its middle from the centre, z its radius, in Reach)
ATTR_CARD = "mmdd_card"  # the card of the cartoon physics: x, y across it (0 .. 1)
ATTR_T = "mmdd_t"  # the dance ribbons and the flowers underfoot (trails.py): the frame a recorded point is from
ATTR_TRAIL = "mmdd_trail"  # ... a ribbon: x how far back along it (0 at the hand .. 1), y how far it is shown
ATTR_ACROSS = "mmdd_across"  # ... across the silk (0 .. 1)
ATTR_LIMB = "mmdd_limb"  # 1.12, spirit.py: how much a vertex belongs to the left arm (x), the right (y), the head (z)
ATTR_SPIRIT = "mmdd_spirit"  # ... the spirit self: x how solid, y the glowing line it forms behind, z the flash
ATTR_SHELL = "mmdd_shell"  # 1.12, shell.py: x how much of the shell shows, y the line where it forms, z the frame
ATTR_SHELL_DIR = "mmdd_shell_dir"  # ... the direction from its centre (its patterns)
ATTR_WAY = "mmdd_way"  # 1.12, mist.py: the way a speck of the spray flies (world units a frame)
STEP_GLOW = 0.7  # how bright the seal underfoot is
_ARC_DIR = "mmdd_arc_dir"  # scratch: the way the distance grows over the surface, where the arcs crackle
_ARC_ATTRS = ("mmdd_arc_normal", "mmdd_arc_side", "mmdd_arc_len", "mmdd_arc_rnd")  # scratch: each arc's own values

# Wing angles (degrees) of the poses a butterfly cycles through.
FLAP_ANGLES = (70.0, 45.0, 15.0, -10.0, 15.0, 45.0)
# Share of the finale the light sweep takes to cross the outfit; the last sparkles fade in the rest.
SWEEP_SHARE = 0.7
GLYPHS = 12  # code glyphs in the glyph particle shape (particles.py)
ARC_POINTS = 14  # points along an arc of lightning
STRIKE_POINTS = 120  # ... and along the bolt of the strike

# (name, socket type, default, min, max, subtype)
FIELD_INPUTS = (
    ("Mask", "NodeSocketObject", None, None, None, None),
    ("Use Rest Position", "NodeSocketBool", True, None, None, None),
    ("Use Arrival", "NodeSocketBool", False, None, None, None),
    ("Noise Scale", "NodeSocketFloat", 0.3, 0.0, 10000.0, None),
    ("Noise Detail", "NodeSocketFloat", 2.0, 0.0, 15.0, None),
    ("Noise Amount", "NodeSocketFloat", 1.0, 0.0, 10000.0, "DISTANCE"),
    ("Reach", "NodeSocketFloat", 1000.0, 0.0, 1e9, "DISTANCE"),
    ("Glitch", "NodeSocketBool", False, None, None, None),
    ("Glitch Width", "NodeSocketFloat", 3.0, 0.0, 10000.0, "DISTANCE"),
    ("Slice Height", "NodeSocketFloat", 0.25, 0.0, 10000.0, "DISTANCE"),
    ("Glitch Rate", "NodeSocketFloat", 0.5, 0.0, 100.0, None),
    ("Glitch Shift", "NodeSocketFloat", 0.4, 0.0, 10000.0, "DISTANCE"),
    ("Glitch Flash", "NodeSocketBool", True, None, None, None),
    ("Beat Sync", "NodeSocketBool", False, None, None, None),
    ("Beat Object", "NodeSocketObject", None, None, None, None),
)

# Symbiote (venom.py): tendrils and strands of the outfit carrying the skeleton (the old one, or the new one alone).
VENOM_INPUTS = (
    ("Venom", "NodeSocketBool", False, None, None, None),
    ("Venom Skeleton", "NodeSocketObject", None, None, None, None),
    ("Tendril Radius", "NodeSocketFloat", 0.06, 0.0, 10000.0, "DISTANCE"),
    ("Tendril Speed", "NodeSocketFloat", 2.0, 0.0, 100.0, None),
    ("Tendril Absorb", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    ("Strand Life", "NodeSocketFloat", 3.0, 0.0, 1e9, "DISTANCE"),
    ("Venom Material", "NodeSocketMaterial", None, None, None, None),
    ("Tendril Pulse", "NodeSocketFloat", 1.0, 0.0, 10.0, None),
    ("Goo Drips", "NodeSocketBool", True, None, None, None),
    # (1.29) the big tendrils off her back come out once the edge is Back Emerge past their root and grow over Back
    # Grow; all of the goo's tubes snap back in from frame Retract At over Retract Frames (0: never)
    ("Back Emerge", "NodeSocketFloat", 0.5, 0.0, 1e9, "DISTANCE"),
    ("Back Grow", "NodeSocketFloat", 2.0, 0.0, 1e9, "DISTANCE"),
    ("Retract At", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Retract Frames", "NodeSocketFloat", 0.0, 0.0, 1e6, None),
    # (1.30) with Effect Clock the goo (and the prelude) moves by Effect Time instead of the scene's frame: the
    # transformation's own time when it slows down with the dance (clock.py drives it); the big tendrils off her back
    # swing out by Back Lag at their tips (inertia.py keys it: how far a spring following her upper back lags behind,
    # object space)
    ("Effect Clock", "NodeSocketBool", False, None, None, None),
    ("Effect Time", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Back Lag", "NodeSocketVector", (0.0, 0.0, 0.0), None, None, None),
    # (1.42) the tendrils as muscle fibres: they lie on her (no tip rising off her, as thick at the root as along)
    ("Fibres", "NodeSocketBool", False, None, None, None),
)

# Entrances without a front, timed by the mask radius against Clamp Distance (the moment): the evolution flash
# (the outfits flash in turn, faster and faster), rising from the shadow (the body sinks into its shadow, the new
# outfit stands up out of it) and the transporter beam (the outfits shimmer out and in inside a column of light).
TIMELINE_INPUTS = (
    ("Evolve", "NodeSocketBool", False, None, None, None),
    ("Shadow", "NodeSocketBool", False, None, None, None),
    ("Shadow Direction", "NodeSocketVector", (0.35, 0.55, -1.0), None, None, None),
    ("Beam", "NodeSocketBool", False, None, None, None),
)

# Both outfits. Lightning: arcs crackling along the edge over the new outfit (over the old one when there is no new
# one) and the bolt that strikes the start point first. One mesh of the effect (Main) draws what there is once: the
# strike and the transporter beam's column with its sparkles. Code: store the frame for the digital rain.
EXTRA_INPUTS = (
    ("Main", "NodeSocketBool", False, None, None, None),
    ("Arcs", "NodeSocketBool", False, None, None, None),
    ("Arc Density", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Arc Length", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    ("Arc Reach", "NodeSocketFloat", 0.8, 0.0, 1e9, "DISTANCE"),
    ("Arc Thickness", "NodeSocketFloat", 0.015, 0.0, 1e9, "DISTANCE"),
    ("Arc Material", "NodeSocketMaterial", None, None, None, None),
    ("Strike", "NodeSocketBool", False, None, None, None),
    ("Strike Until", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
    ("Strike Height", "NodeSocketFloat", 30.0, 0.0, 1e9, "DISTANCE"),
    ("Beam Count", "NodeSocketInt", 250, 0, 100000, None),
    ("Beam Material", "NodeSocketMaterial", None, None, None, None),
    ("Star Object", "NodeSocketObject", None, None, None, None),
    ("Star Size", "NodeSocketFloat", 0.35, 0.0, 1e9, "DISTANCE"),
    ("Code", "NodeSocketBool", False, None, None, None),
    # 1.10: the new outfit is there all at once (Swap), or inside a lotus bud that closes and opens again (Lotus)
    ("Swap", "NodeSocketBool", False, None, None, None),
    ("Lotus", "NodeSocketBool", False, None, None, None),
    ("Lotus Petals", "NodeSocketInt", 8, 3, 32, None),
    ("Lotus Material", "NodeSocketMaterial", None, None, None, None),
    # flames along the edge or round the whole body (Flame Aura: up from Start to Peak, down by End)
    ("Flames", "NodeSocketBool", False, None, None, None),
    ("Flame Aura", "NodeSocketBool", False, None, None, None),
    ("Flame Width", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    ("Flame Height", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    ("Flame Density", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Flame Start", "NodeSocketFloat", 0.0, -1e9, 1e9, "DISTANCE"),
    ("Flame Peak", "NodeSocketFloat", 1.0, -1e9, 1e9, "DISTANCE"),
    ("Flame End", "NodeSocketFloat", 2.0, -1e9, 1e9, "DISTANCE"),
    ("Flame Material", "NodeSocketMaterial", None, None, None, None),
    ("Camera", "NodeSocketObject", None, None, None, None),
    # a shockwave on the floor (from Shock Start to Shock End of the mask radius) and soul rings rising round the body
    ("Shock", "NodeSocketBool", False, None, None, None),
    ("Shock Start", "NodeSocketFloat", 0.0, -1e9, 1e9, "DISTANCE"),
    ("Shock End", "NodeSocketFloat", 1.0, -1e9, 1e9, "DISTANCE"),
    ("Shock Size", "NodeSocketFloat", 10.0, 0.0, 1e9, "DISTANCE"),
    ("Shock Material", "NodeSocketMaterial", None, None, None, None),
    ("Dust Material", "NodeSocketMaterial", None, None, None, None),
    ("Soul Rings", "NodeSocketInt", 0, 0, 9, None),
    ("Soul Start", "NodeSocketFloat", 0.0, -1e9, 1e9, "DISTANCE"),
    ("Soul Peak", "NodeSocketFloat", 1.0, -1e9, 1e9, "DISTANCE"),
    ("Soul End", "NodeSocketFloat", 2.0, -1e9, 1e9, "DISTANCE"),
    ("Soul Material", "NodeSocketMaterial", None, None, None, None),
    # 1.11: cartoon physics round Toon Frame about Toon Anchor (on the floor under the hips): 1 squash and bounce, 2
    # pressed into paper turning over, 3 the same on a card (Card Material, drawn by the main mesh); Toon Rate makes
    # the timing (in frames at 30 a second) frame rate free; Toon Gap keeps the paper off the card
    ("Toon", "NodeSocketInt", 0, 0, 3, None),
    ("Toon Frame", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Toon Rate", "NodeSocketFloat", 1.0, 0.0, 100.0, None),
    ("Toon Anchor", "NodeSocketObject", None, None, None, None),
    ("Toon Gap", "NodeSocketFloat", 0.05, 0.0, 1e9, "DISTANCE"),
    ("Card Material", "NodeSocketMaterial", None, None, None, None),
)

# 1.12: the dancer's spirit self (spirit.py, node groups' _spirit): 1 the Dharma form, 2 three heads and six arms
SPIRIT_INPUTS = (
    ("Spirit", "NodeSocketInt", 0, 0, 2, None),
    ("Spirit Scale", "NodeSocketFloat", 2.5, 0.1, 100.0, None),
    ("Spirit Offset", "NodeSocketVector", (0.0, 10.0, 0.0), None, None, "TRANSLATION"),
    ("Spirit Height", "NodeSocketFloat", 20.0, 0.0, 1e9, "DISTANCE"),
    ("Spirit Pairs", "NodeSocketInt", 2, 1, 8, None),
    ("Spirit Spread", "NodeSocketFloat", 0.55, 0.0, 3.2, "ANGLE"),
    ("Spirit Heads", "NodeSocketBool", True, None, None, None),
    ("Spirit Anchor", "NodeSocketObject", None, None, None, None),
    ("Shoulder L", "NodeSocketObject", None, None, None, None),
    ("Shoulder R", "NodeSocketObject", None, None, None, None),
    ("Neck Object", "NodeSocketObject", None, None, None, None),
    ("Hips Object", "NodeSocketObject", None, None, None, None),
    ("Spirit Material", "NodeSocketMaterial", None, None, None, None),
)

# Scales (Mystique): both outfits break into scales that turn over where the edge passes.
SCALE_INPUTS = (
    ("Scales", "NodeSocketBool", False, None, None, None),
    ("Scale Size", "NodeSocketFloat", 0.5, 0.0, 10000.0, "DISTANCE"),
    ("Flip Width", "NodeSocketFloat", 1.5, 0.0, 1e9, "DISTANCE"),
)

# 1.31, the new outfit: the goo bunching up in a ridge at the edge it snaps back from. The ball the coat is left in,
# round Retract Centre (object space), shrinks from Retract Reach to nothing as the material's does (Retract At over
# Retract Frames, slowly then fast); just inside its soft edge (Retract Width) the surface stands out, Retract Ridge
RIDGE_INPUTS = (
    ("Retract Centre", "NodeSocketVector", (0.0, 0.0, 0.0), None, None, None),
    ("Retract Reach", "NodeSocketFloat", 0.0, 0.0, 1e9, None),
    ("Retract Width", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Retract Ridge", "NodeSocketFloat", 0.0, 0.0, 1e9, None),
    # (1.32) drops of goo flung off that edge: this many on each unit of the outfit's area (0: none), this big
    # (radius), flying this far in their life (object units), of this material
    ("Retract Drops", "NodeSocketFloat", 0.0, 0.0, 1e9, None),
    ("Drop Size", "NodeSocketFloat", 0.0, 0.0, 1e9, None),
    ("Drop Fling", "NodeSocketFloat", 0.0, 0.0, 1e9, None),
    ("Drop Material", "NodeSocketMaterial", None, None, None, None),
    # (1.35) strands of goo it leaves stretched between her limbs' far ends and that edge: this many on each unit of
    # the outfit's area out there (0: none), this thick (radius), snapping at about this long (object units)
    ("Retract Strands", "NodeSocketFloat", 0.0, 0.0, 1e9, None),
    ("Strand Width", "NodeSocketFloat", 0.0, 0.0, 1e9, None),
    ("Strand Snap", "NodeSocketFloat", 0.0, 0.0, 1e9, None),
    # (1.42) the creature turning back into her: what is outside the ball is gone (the ridge, drops and strands as
    # above)
    ("Retract Hide", "NodeSocketBool", False, None, None, None),
)
SNAP_STRANDS = (0.55, 10, 0.12, 4.0, 0.3)  # (1.35) the strands: from points this share of the ball's reach or farther
# out, this many points along each, sagging this share of their length, the free end flying back in this many frames,
# bowing out of her surface this share of their length (straight, from a point of a limb to another, they ran through
# it)
DROP_LIFE = 1.6  # (1.32) a drop flies for this many times the frames the goo takes to snap back
DROP_STRETCH = (0.3, 3.0)  # (1.33) ... stretched the way it flies: 1 + this times its speed (in Drop Flings over its
# life), at most this
RIDGE_SHAPE = (4.0, 1.2, 0.2)  # the ridge rises from this many widths inside the ball's edge, is highest this many in,
# gone this many in

# 1.38 (swell.py): a new creature swells out of her: each of its points from where the same part of her is (the point
# of the same index of the copy Swell Object, deformed by her armature) to its own place within Swell Width behind
# the edge (0: not at all), and all of them there once the mask has grown to Swell Done (the big moment)
SWELL_INPUTS = (
    ("Swell Object", "NodeSocketObject", None, None, None, None),
    ("Swell Width", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
    ("Swell Done", "NodeSocketFloat", 1e9, 0.0, 1e9, "DISTANCE"),
    # (1.42) turning back into her: from frame Swell Back over Swell Back Frames (0: never) every point goes back to
    # where the same part of her is
    ("Swell Back", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Swell Back Frames", "NodeSocketFloat", 0.0, 0.0, 1e6, None),
)
SWELL_PAST = 0.3  # (1.38) its points swell out slowly at first and a little past their places, then back:
# s^2 (a - b s), a = 3 + 4 SWELL_PAST, b = 2 + 4 SWELL_PAST (at 0.3: 7 % past at seven eighths of the way) ...
SWELL_LUMPS = (3.0, 0.5, 1.5)  # ... some sooner, some later: a noise this many times the edge's (Noise Scale) on the
# rest position gives each this many Swell Widths to that many

# 1.42 (bones.py): bones first, then the flesh. On the bones' mesh: chains of points, each carried by its bone
ATTR_BONE_AT = "mmdd_bone_at"  # the mask's radius the edge reaches it at
ATTR_BONE_ALONG = "mmdd_bone_along"  # how far along its bone (0 .. 1; round a rib or the pelvis)
ATTR_BONE_SIZE = "mmdd_bone_size"  # how thick there (radius; the skull's radius)
ATTR_BONE_KIND = "mmdd_bone_kind"  # 0 a long bone (knobs at its ends), 1 a rib, 2 the skull, 3 the pelvis
ATTR_BONE_FRESH = "mmdd_bone_fresh"  # on what is drawn: 1 just formed .. 0 (its material glows brighter when fresh)
ATTR_BONE_POINT = "mmdd_bone_point"  # on the new outfit's points: the index of their nearest bone point at rest
BONE_KNOB = 1.7  # a long bone is this many times as thick at its ends (the knobs at the joints) ...
BONE_END = 0.12  # ... over this share of its length
BONES_INPUTS = (
    ("Mask", "NodeSocketObject", None, None, None, None),
    ("Lead", "NodeSocketFloat", 1.0, -1e9, 1e9, None),
    ("Span", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Linger", "NodeSocketFloat", 1e9, 0.0, 1e9, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
)
# ... and on the new outfit: each of its points starts at its nearest bone point (ATTR_BONE_POINT into the point cloud
# the bones' object leaves: Bone Object) and swells out to its own place within Flesh Width behind the edge (0: not at
# all)
FLESH_INPUTS = (
    ("Bone Object", "NodeSocketObject", None, None, None, None),
    ("Flesh Width", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
)

# 1.43: steam off the new model (身上冒蒸汽): from frame Steam From over Steam Frames (0: none) puffs rise off it
# (Steam Density on each unit of its area), each born at its own time, living STEAM_LIFE of the window: rising Steam
# Rise, swelling to Steam Size, clearing (ATTR_SMOKE) in Steam Material. And a new model dropping from the sky shows
# whole from frame Whole From on (1e9: never; it shows where the edge has passed)
STEAM_INPUTS = (
    ("Steam From", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Steam Frames", "NodeSocketFloat", 0.0, 0.0, 1e6, None),
    ("Steam Density", "NodeSocketFloat", 0.0, 0.0, 1e9, None),
    ("Steam Size", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    ("Steam Rise", "NodeSocketFloat", 3.0, 0.0, 1e9, "DISTANCE"),
    ("Steam Material", "NodeSocketMaterial", None, None, None, None),
    ("Whole From", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
)
STEAM_LIFE = 0.45  # a puff lives this share of the steam's time (at least STEAM_SHORTEST frames)
# 1.44 (landing.py): the pieces flying in land as armour goes on (Land Moves: each point marked ATTR_MOVE 0 closing in
# from her side, 1 sliding on along its limb from Land Reach beyond (ATTR_LIMB_WAY), 2 clicking down from Land Tilt)
# over the last LAND_SHARE of their flight; or swing on about an edge (Hinge); Lock Sparks sparks fly as each locks,
# Spark Reach far
LANDING_INPUTS = (
    ("Land Moves", "NodeSocketBool", False, None, None, None),
    ("Land Reach", "NodeSocketFloat", 3.0, 0.0, 1e9, "DISTANCE"),
    ("Land Tilt", "NodeSocketFloat", 0.44, -10.0, 10.0, None),
    ("Hinge", "NodeSocketBool", False, None, None, None),
    ("Lock Sparks", "NodeSocketFloat", 0.0, 0.0, 64.0, None),
    ("Spark Reach", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    # 1.50: a hiss of steam as each of the bigger pieces locks: this many puffs (0: none), this big
    ("Lock Steam", "NodeSocketFloat", 0.0, 0.0, 16.0, None),
    ("Lock Steam Size", "NodeSocketFloat", 0.6, 0.0, 1e9, "DISTANCE"),
    ("Lock Steam Life", "NodeSocketFloat", 4.8, 0.0, 1e9, "DISTANCE"),  # ... gone once the front has moved this far on
)
ATTR_MOVE = "mmdd_move"  # (landing.py writes them)
ATTR_LIMB_WAY = "mmdd_limb_way"
LAND_SHARE = 0.3  # the landing move takes the last this share of a piece's flight ...
LAND_BLEND = 0.15  # ... blending in from its flight over this share before
HINGE_ANGLE = math.radians(120.0)  # a hinged piece swings on from this far over ...
HINGE_EDGE = 0.5  # ... about its edge this many Piece Sizes from its middle, where the front comes from
SPARK_LIFE = 3.0  # sparks fly while the front moves this many Lock Times on
LOCK_STEAM = (0.5, 8.0)  # (1.50) the steam comes out of a piece once the front has moved this many Lock Times on from
# it (after the flash) and is gone Lock Steam Life later (this many Lock Times at an even pace) ...
LOCK_STEAM_SHARE = 0.5  # ... off this share of the pieces ...
LOCK_STEAM_POINTS = 12.0  # ... with this many points at least (not off every button) ...
LOCK_STEAM_JET = (1.4, 1.7)  # ... a puff shooting out this many puff sizes and drifting up this many
STEAM_SHORTEST = 8.0

# 1.39 (pack.py): mini armour (迷你装甲展开). With Pack the fly-in pieces come out of a pack (Pack Object: where it is,
# in this object's space): the new outfit folded up small there (Pack Scale of its size about its middle), each piece
# flying out folded (Pack Fold) and small and unfolding to its full size just before it lands; with Pack Ring too they
# come through glowing rings in the pack's XY plane instead (Ring Count rings, a sunflower Ring Spread across, each
# Ring Radius), full size, only what has come through the plane showing. Every piece flashes as it lands (Lock Flash,
# fading over Lock Time of the front's way). The awakening (Unicorn Gundam): with the plates on, every plate pushes
# out from Awake At over Awake Span and stays up; with Seam Glow light shows in the seams then (a copy of the outfit
# Seam Depth inside it in Seam Material).
PACK_INPUTS = (
    ("Pack", "NodeSocketBool", False, None, None, None),
    ("Pack Ring", "NodeSocketBool", False, None, None, None),
    ("Pack Object", "NodeSocketObject", None, None, None, None),
    ("Pack Scale", "NodeSocketFloat", 0.15, 0.0, 1.0, None),
    ("Pack Fold", "NodeSocketFloat", 1.5708, 0.0, 3.1416, "ANGLE"),
    ("Ring Count", "NodeSocketInt", 1, 1, 64, None),
    ("Ring Radius", "NodeSocketFloat", 1.5, 0.0, 1e9, "DISTANCE"),
    ("Ring Spread", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
    ("Ring Rise", "NodeSocketBool", False, None, None, None),  # (1.50: up out of a circle on the floor, near its rim)
    ("Lock Flash", "NodeSocketFloat", 0.0, 0.0, 1e6, None),
    ("Lock Time", "NodeSocketFloat", 0.5, 0.0, 1e9, "DISTANCE"),
    ("Awake At", "NodeSocketFloat", 1e9, 0.0, 1e9, "DISTANCE"),
    ("Awake Span", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    ("Seam Glow", "NodeSocketBool", False, None, None, None),
    ("Seam Depth", "NodeSocketFloat", 0.04, 0.0, 1e9, "DISTANCE"),
    ("Seam Material", "NodeSocketMaterial", None, None, None, None),
)
PACK_STYLES = ("NONE", "CASE", "FRUIT", "EGG", "RING", "MAGIC")  # what the pack group draws (pack.py; 1.50: MAGIC)
MAGIC_LINE = 0.006  # (1.50) the magic circle's lines are this thick (radius, a share of its size)
RING_RIM = 0.8  # ... and the pieces come up through it this far out from its middle (a share of its radius)
AWAKE_LIFT = 0.5  # awake, the plates stay up this share of a rising plate's lift and tilt
GOLDEN_ANGLE = 2.39996323  # (the rings' sunflower)

# (1.41) The splat storm and the blocks: where the edge passes, the outfit's faces turn into soft round dots of their
# own colours swept up in a storm (the new outfit's come down out of it), or into blocks that tumble down and bounce
# (the new outfit's fall into place)
ATTR_SKIN = "mmdd_skin"  # 1.45, on the old outfit's faces: 1 where it is her skin, hair, face (vanish.py)
COLLAPSE_PILE = 0.06  # a falling husk's points end this share of their height above the floor ...
COLLAPSE_SPREAD = 0.35  # ... spread out from her middle by up to this share of it ...
COLLAPSE_FOLD = (0.012, 7.0, 9.0)  # ... in folds this high (a share of her height), this many round, this many up
COLLAPSE_STAY = 2.5  # ... and the pile stays for this many Husk Spans after the hold
ATTR_RGB = "mmdd_rgb"  # on an outfit's faces: its colour (colors.py)
ATTR_DOT = "mmdd_dot"  # on the dots and blocks: x how much it shows, y its random number, z how far on its way
ATTR_DOT_UV = "mmdd_dot_uv"  # on a dot's square: where on it (-1 .. 1)
ATTR_DOT_PICK = "mmdd_dot_pick"  # scratch: the faces that make dots now
SPLAT_MOTIONS = ("TORNADO", "RAIN", "BURST")
DOT_INPUTS = (
    ("Splats", "NodeSocketBool", False, None, None, None),
    ("Blocks", "NodeSocketBool", False, None, None, None),
    ("Dot Chance", "NodeSocketFloat", 0.5, 0.0, 1.0, None),
    ("Dot Size", "NodeSocketFloat", 0.25, 0.0, 1e9, "DISTANCE"),
    ("Dot Flight", "NodeSocketFloat", 8.0, 0.0, 1e9, "DISTANCE"),
    ("Splat Motion", "NodeSocketInt", 0, 0, 2, None),
    ("Splat Spin", "NodeSocketFloat", 6.0, -100.0, 100.0, None),
    ("Splat Rise", "NodeSocketFloat", 8.0, -1e9, 1e9, "DISTANCE"),
    ("Dot Camera", "NodeSocketObject", None, None, None, None),
    ("Splat Material", "NodeSocketMaterial", None, None, None, None),
    ("Block Material", "NodeSocketMaterial", None, None, None, None),
)
TARGET_INPUTS = FIELD_INPUTS + (
    ("Subdivide", "NodeSocketInt", 0, 0, 3, None),
    ("Edge Width", "NodeSocketFloat", 1.0, 0.0, 10000.0, "DISTANCE"),
    ("Edge Push", "NodeSocketFloat", 0.4, -10000.0, 10000.0, "DISTANCE"),
    ("Wire", "NodeSocketBool", True, None, None, None),
    ("Hex Wire", "NodeSocketBool", True, None, None, None),
    ("Wire Inner", "NodeSocketFloat", 1.0, 0.0, 10000.0, "DISTANCE"),
    ("Wire Outer", "NodeSocketFloat", 0.5, 0.0, 10000.0, "DISTANCE"),
    ("Wire Radius", "NodeSocketFloat", 0.03, 0.0, 10000.0, "DISTANCE"),
    ("Wire Lift", "NodeSocketFloat", 0.04, -10000.0, 10000.0, "DISTANCE"),
    ("Wire Resolution", "NodeSocketInt", 4, 3, 32, None),
    ("Wire Material", "NodeSocketMaterial", None, None, None, None),
    ("Edge Glow", "NodeSocketBool", True, None, None, None),
    ("Hologram", "NodeSocketBool", False, None, None, None),
    ("Hologram Width", "NodeSocketFloat", 2.5, 0.0, 10000.0, "DISTANCE"),
    ("Assemble", "NodeSocketBool", False, None, None, None),
    ("Piece Size", "NodeSocketFloat", 1.2, 0.0, 10000.0, "DISTANCE"),
    ("Fly Distance", "NodeSocketFloat", 5.0, 0.0, 10000.0, "DISTANCE"),
    ("Fly Range", "NodeSocketFloat", 1.6, 0.0, 10000.0, "DISTANCE"),
    ("Spin", "NodeSocketFloat", 4.0, -1000.0, 1000.0, "ANGLE"),
    ("Finale", "NodeSocketBool", False, None, None, None),
    ("Finale Start", "NodeSocketFloat", 1000.0, 0.0, 1e9, "DISTANCE"),
    ("Finale Length", "NodeSocketFloat", 3.0, 0.0, 1e9, "DISTANCE"),
    ("Finale Glow", "NodeSocketFloat", 0.5, 0.0, 1000.0, None),
    ("Sparkles", "NodeSocketBool", False, None, None, None),
    ("Sparkle Object", "NodeSocketObject", None, None, None, None),
    ("Sparkle Density", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Sparkle Size", "NodeSocketFloat", 0.35, 0.0, 10000.0, "DISTANCE"),
    ("Sparkle Distance", "NodeSocketFloat", 3.0, 0.0, 10000.0, "DISTANCE"),
    ("Finale Sweep", "NodeSocketBool", False, None, None, None),
    ("Sweep Width", "NodeSocketFloat", 0.8, 0.0, 10000.0, "DISTANCE"),
    ("Undersuit", "NodeSocketBool", False, None, None, None),
    ("Undersuit Width", "NodeSocketFloat", 2.0, 0.0, 1e9, "DISTANCE"),
    # (1.50) the final look comes in over at most this far ahead of its seam (a wide undersuit's 0.3 was too soft)
    ("Undersuit Soft", "NodeSocketFloat", 1e6, 0.0, 1e9, "DISTANCE"),
    ("Inner Glow", "NodeSocketBool", False, None, None, None),
    ("Inner Depth", "NodeSocketFloat", 2.0, 0.0, 1e9, "DISTANCE"),
    ("Leave Behind", "NodeSocketBool", False, None, None, None),
    ("Launch Space", "NodeSocketObject", None, None, None, None),
    ("Goo", "NodeSocketBool", False, None, None, None),
    ("Clamp", "NodeSocketBool", False, None, None, None),
    ("Clamp Distance", "NodeSocketFloat", 1000.0, 0.0, 1e9, "DISTANCE"),
    ("Clamp Offset", "NodeSocketFloat", 5.0, 0.0, 1e9, "DISTANCE"),
    ("Ghosts", "NodeSocketBool", False, None, None, None),
    ("Ghost Count", "NodeSocketInt", 6, 1, 64, None),
    ("Ghost Distance", "NodeSocketFloat", 5.0, 0.0, 1e9, "DISTANCE"),
    ("Reactor", "NodeSocketBool", False, None, None, None),
    ("Reactor Size", "NodeSocketFloat", 0.6, 0.0, 1e9, "DISTANCE"),
    ("Plates", "NodeSocketBool", False, None, None, None),
    ("Plate Size", "NodeSocketFloat", 0.7, 0.0, 1e9, "DISTANCE"),
    ("Plate Lift", "NodeSocketFloat", 0.25, -1e9, 1e9, "DISTANCE"),
    ("Plate Width", "NodeSocketFloat", 1.6, 0.0, 1e9, "DISTANCE"),
    ("Paint Style", "NodeSocketInt", 0, 0, 3, None),
    ("Paint Width", "NodeSocketFloat", 2.0, 0.0, 1e9, "DISTANCE"),
    ("Sketch Width", "NodeSocketFloat", 3.0, 0.0, 1e9, "DISTANCE"),
    ("Outline Width", "NodeSocketFloat", 0.03, 0.0, 1e9, "DISTANCE"),
    ("Outline Material", "NodeSocketMaterial", None, None, None, None),
    ("Hold Until", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
    ("Poof", "NodeSocketBool", False, None, None, None),
    ("Smoke Density", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Smoke Size", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    ("Smoke Material", "NodeSocketMaterial", None, None, None, None),
) + VENOM_INPUTS + SCALE_INPUTS + TIMELINE_INPUTS + EXTRA_INPUTS + SPIRIT_INPUTS + RIDGE_INPUTS + SWELL_INPUTS + \
    PACK_INPUTS + DOT_INPUTS + FLESH_INPUTS + STEAM_INPUTS + LANDING_INPUTS

BASE_INPUTS = FIELD_INPUTS + (
    ("Shrink", "NodeSocketFloat", 0.08, -10000.0, 10000.0, "DISTANCE"),
    ("Delete Offset", "NodeSocketFloat", 0.6, 0.0, 10000.0, "DISTANCE"),
    ("Fragments", "NodeSocketBool", False, None, None, None),
    ("Chunks", "NodeSocketBool", False, None, None, None),
    ("Piece Size", "NodeSocketFloat", 1.2, 0.0, 10000.0, "DISTANCE"),
    ("Chunk Force", "NodeSocketFloat", 3.0, 0.0, 10000.0, "DISTANCE"),
    ("Silhouette", "NodeSocketBool", False, None, None, None),
    ("Silhouette Width", "NodeSocketFloat", 3.0, 0.0, 10000.0, "DISTANCE"),
    ("Flake Size", "NodeSocketFloat", 0.85, 0.0, 1.0, "FACTOR"),
    ("Flake Subdivide", "NodeSocketInt", 0, 0, 2, None),
    ("Flight", "NodeSocketFloat", 2.5, 0.0, 10000.0, "DISTANCE"),
    ("Burst", "NodeSocketFloat", 0.25, -10000.0, 10000.0, "DISTANCE"),
    ("Wind", "NodeSocketVector", (0.0, 2.0, 5.0), None, None, "TRANSLATION"),
    ("Turbulence", "NodeSocketFloat", 1.0, 0.0, 10000.0, "DISTANCE"),
    ("Spin", "NodeSocketFloat", 4.0, -1000.0, 1000.0, "ANGLE"),
    ("Flake Glow", "NodeSocketBool", True, None, None, None),
    ("Particles", "NodeSocketBool", False, None, None, None),
    ("Particle Object", "NodeSocketObject", None, None, None, None),
    ("Flap", "NodeSocketBool", False, None, None, None),
    ("Upright", "NodeSocketBool", False, None, None, None),
    ("Flap Speed", "NodeSocketFloat", 1.5, 0.0, 100.0, None),
    ("Particle Density", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Particle Size", "NodeSocketFloat", 0.35, 0.0, 10000.0, "DISTANCE"),
    ("Particle Flight", "NodeSocketFloat", 5.0, 0.0, 10000.0, "DISTANCE"),
    ("Leave Behind", "NodeSocketBool", False, None, None, None),
    ("Launch Space", "NodeSocketObject", None, None, None, None),
    ("Inner Glow", "NodeSocketBool", False, None, None, None),
    ("Inner Depth", "NodeSocketFloat", 2.0, 0.0, 1e9, "DISTANCE"),
    ("Surface Ahead", "NodeSocketBool", False, None, None, None),
    ("Surface Reach", "NodeSocketFloat", 3.0, 0.0, 1e9, "DISTANCE"),
    # (1.29) the surface's prelude: from frame Prelude From it grows in from the start points over Prelude Frames,
    # before the front sets off (0: no prelude), pulsing with Prelude Beats heartbeats, faster and faster (0: none)
    ("Prelude From", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Prelude Frames", "NodeSocketFloat", 0.0, 0.0, 1e6, None),
    ("Prelude Beats", "NodeSocketFloat", 0.0, 0.0, 100.0, None),
    ("Crystals", "NodeSocketBool", False, None, None, None),
    ("Crystal Object", "NodeSocketObject", None, None, None, None),
    ("Crystal Density", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Crystal Size", "NodeSocketFloat", 0.6, 0.0, 10000.0, "DISTANCE"),
    ("Clamp", "NodeSocketBool", False, None, None, None),
    ("Clamp Distance", "NodeSocketFloat", 1000.0, 0.0, 1e9, "DISTANCE"),
    ("Edge Glow", "NodeSocketBool", True, None, None, None),
    ("Suck", "NodeSocketBool", False, None, None, None),
    ("Suck Target", "NodeSocketVector", (0.0, 0.0, 0.0), None, None, None),
    ("Suck Turns", "NodeSocketFloat", 1.5, -100.0, 100.0, None),
    ("Brooch Object", "NodeSocketObject", None, None, None, None),
    ("Swell", "NodeSocketFloat", 0.0, -1e9, 1e9, "DISTANCE"),
    ("Glyphs", "NodeSocketBool", False, None, None, None),
    # 1.10: the old outfit left behind as a husk at the moment it goes (recorded where it was then), which holds for
    # Husk Hold and then crumbles away (or floats up, fading) over Husk Span
    ("Husk", "NodeSocketBool", False, None, None, None),
    ("Husk Hold", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    ("Husk Span", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    ("Husk Float", "NodeSocketBool", False, None, None, None),
    ("Husk Rise", "NodeSocketFloat", 3.0, -1e9, 1e9, "DISTANCE"),
    # 1.11: the husk dances on beside the dancer (Husk Dance: the live old self, slid out by Split Offset, a world
    # vector, over Split Slide of the mask radius, mirrored with Split Mirror), and turns into a figurine (shrunk on a
    # stand of Stand Material by Figurine Offset, also a world vector)
    ("Husk Dance", "NodeSocketBool", False, None, None, None),
    ("Split Offset", "NodeSocketVector", (5.0, 0.0, 0.0), None, None, "TRANSLATION"),
    ("Split Slide", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    ("Split Mirror", "NodeSocketBool", True, None, None, None),
    ("Husk Figurine", "NodeSocketBool", False, None, None, None),
    ("Figurine Offset", "NodeSocketVector", (4.0, -2.0, 0.0), None, None, "TRANSLATION"),
    ("Stand Material", "NodeSocketMaterial", None, None, None, None),
    ("Clamp Jitter", "NodeSocketFloat", 0.04, 0.0, 1.0, None),
    # 1.45: the husk falling empty (Husk Collapse: dropping to the floor over Husk Span and piling up there), her skin
    # and hair left out of it (Husk Skinless: the faces marked ATTR_SKIN)
    ("Husk Collapse", "NodeSocketBool", False, None, None, None),
    ("Husk Skinless", "NodeSocketBool", False, None, None, None),
    # 1.40: lumps crawling under the old outfit ahead of the edge
    ("Bulges", "NodeSocketFloat", 0.0, 0.0, 100.0, None),
    ("Bulge Size", "NodeSocketFloat", 1.6, 0.0, 1e9, "DISTANCE"),
    ("Bulge Reach", "NodeSocketFloat", 6.0, 0.0, 1e9, "DISTANCE"),
    # 1.42: the creature turning back into her: from frame Return At over Return Frames (0: never) a ball round Return
    # Centre (object space) shrinks from Return Reach to nothing as the creature's does (slowly then fast), and the old
    # outfit is back outside it
    ("Return At", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Return Frames", "NodeSocketFloat", 0.0, 0.0, 1e6, None),
    ("Return Centre", "NodeSocketVector", (0.0, 0.0, 0.0), None, None, None),
    ("Return Reach", "NodeSocketFloat", 0.0, 0.0, 1e9, None),
) + VENOM_INPUTS + SCALE_INPUTS + TIMELINE_INPUTS + EXTRA_INPUTS + SPIRIT_INPUTS + DOT_INPUTS

# The probe takes these from the modifier it stands in for (the new outfit's finale and fly-in settings are
# missing on the old outfit's, which does not use them).
PROBE_INPUTS = FIELD_INPUTS + (
    ("Pieces", "NodeSocketBool", False, None, None, None),
    ("Piece Size", "NodeSocketFloat", 1.2, 0.0, 10000.0, "DISTANCE"),
    ("Target", "NodeSocketBool", False, None, None, None),
    ("Finale Start", "NodeSocketFloat", 1000.0, 0.0, 1e9, "DISTANCE"),
    ("Finale Length", "NodeSocketFloat", 3.0, 0.0, 1e9, "DISTANCE"),
    ("Finale Sweep", "NodeSocketBool", False, None, None, None),
    ("Sweep Width", "NodeSocketFloat", 0.8, 0.0, 10000.0, "DISTANCE"),
    ("Fly Range", "NodeSocketFloat", 1.6, 0.0, 10000.0, "DISTANCE"),
    ("Clamp", "NodeSocketBool", False, None, None, None),
    ("Clamp Distance", "NodeSocketFloat", 1000.0, 0.0, 1e9, "DISTANCE"),
    ("Clamp Jitter", "NodeSocketFloat", 0.04, 0.0, 1.0, None),
)

RING_STYLES = ("MAGIC", "SPARKS", "PANEL", "STATIC", "COMET", "HALO", "WATER")
# The front's decoration (rings.py), in world units: the ring object is not scaled.
RING_INPUTS = (
    ("Mask", "NodeSocketObject", None, None, None, None),
    ("Style", "NodeSocketInt", 0, 0, len(RING_STYLES) - 1, None),
    ("Start", "NodeSocketVector", (0.0, 0.0, 0.0), None, None, None),
    ("Axis", "NodeSocketVector", (0.0, 0.0, 1.0), None, None, None),
    ("U", "NodeSocketVector", (1.0, 0.0, 0.0), None, None, None),
    ("V", "NodeSocketVector", (0.0, 1.0, 0.0), None, None, None),
    ("Half U", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Half V", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Span", "NodeSocketFloat", 10.0, 0.0, 1e9, None),
    ("Lead", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Size", "NodeSocketFloat", 1.0, 0.0, 100.0, None),
    ("Pitch", "NodeSocketFloat", 2.0, 0.0, 1e9, None),
    ("Line Width", "NodeSocketFloat", 0.05, 0.0, 1e9, None),
    ("Star Size", "NodeSocketFloat", 0.35, 0.0, 1e9, None),
    ("Beat Sync", "NodeSocketBool", False, None, None, None),
    ("Beat Object", "NodeSocketObject", None, None, None, None),
    ("Ring Material", "NodeSocketMaterial", None, None, None, None),
    ("Screen Material", "NodeSocketMaterial", None, None, None, None),
    ("Star Object", "NodeSocketObject", None, None, None, None),
    ("Mirror", "NodeSocketBool", False, None, None, None),
    ("Span Back", "NodeSocketFloat", 0.0, 0.0, 1e9, None),  # how far the mirrored front goes (0: as far as Span)
    ("Water Material", "NodeSocketMaterial", None, None, None, None),
)

RIBBON_INPUTS = (
    ("Mask", "NodeSocketObject", None, None, None, None),
    ("Start", "NodeSocketFloat", 0.0, -1e9, 1e9, "DISTANCE"),
    ("End", "NodeSocketFloat", 1.0, -1e9, 1e9, "DISTANCE"),
    ("Lead", "NodeSocketFloat", 1.0, 0.0, 10000.0, "DISTANCE"),
    ("Fade From", "NodeSocketFloat", 1.0, -1e9, 1e9, "DISTANCE"),
    ("Linger", "NodeSocketFloat", 2.0, 0.0, 10000.0, "DISTANCE"),
    ("Width", "NodeSocketFloat", 0.15, 0.0, 10000.0, "DISTANCE"),
    ("Material", "NodeSocketMaterial", None, None, None, None),
)

TRAIL_STYLES = ("LIGHT", "SLEEVE", "SASH", "PETALS")
# The dance ribbons (trails.py), in world units: the trail object stands at the origin, unscaled; its points are the
# recorded hands (and feet), ATTR_T on each, joined along each limb. Length and Fade are frames.
TRAIL_INPUTS = (
    ("Style", "NodeSocketInt", 0, 0, len(TRAIL_STYLES) - 1, None),
    ("Length", "NodeSocketFloat", 18.0, 0.0, 1e9, None),
    ("Width", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Sag", "NodeSocketFloat", 2.0, 0.0, 1e9, None),
    ("Height", "NodeSocketFloat", 20.0, 0.0, 1e9, None),
    ("Start", "NodeSocketFloat", 1.0, -1e9, 1e9, None),
    ("End", "NodeSocketFloat", 100.0, -1e9, 1e9, None),
    ("Fade", "NodeSocketFloat", 10.0, 0.0, 1e9, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
    ("Petal Object", "NodeSocketObject", None, None, None, None),
)
# The flowers underfoot: a point on the floor for each footfall, ATTR_T its frame. Rate turns frames into frames at
# 30 a second.
STEPS_INPUTS = (
    ("Seal", "NodeSocketBool", False, None, None, None),
    ("Height", "NodeSocketFloat", 20.0, 0.0, 1e9, None),
    ("Floor", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Rate", "NodeSocketFloat", 1.0, 0.0, 100.0, None),
    ("Petal Material", "NodeSocketMaterial", None, None, None, None),
    ("Glow Material", "NodeSocketMaterial", None, None, None, None),
)

DOMAIN_STYLES = ("VOID", "CRIMSON", "FLOWERS", "WATER", "STAGE", "DREAM")  # (the dream's crystals: the void's)
# The world change (domain.py), in world units: the domain object stands at the origin, unscaled. Open End, Close Start
# and Close End are mask radii.
DOMAIN_INPUTS = (
    ("Mask", "NodeSocketObject", None, None, None, None),
    ("Center", "NodeSocketVector", (0.0, 0.0, 0.0), None, None, None),
    ("Back", "NodeSocketVector", (0.0, 1.0, 0.0), None, None, None),  # level, from the camera through the centre
    ("Floor", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Reach", "NodeSocketFloat", 100.0, 0.0, 1e9, None),
    ("Height", "NodeSocketFloat", 20.0, 0.0, 1e9, None),
    ("Open End", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Close Start", "NodeSocketFloat", 10.0, 0.0, 1e9, None),
    ("Close End", "NodeSocketFloat", 11.0, 0.0, 1e9, None),
    ("Shatter", "NodeSocketBool", True, None, None, None),
    ("Style", "NodeSocketInt", 0, 0, len(DOMAIN_STYLES) - 1, None),
    ("Prop Count", "NodeSocketInt", 60, 0, 10000, None),
    ("Prop Object", "NodeSocketObject", None, None, None, None),
    ("Sky Material", "NodeSocketMaterial", None, None, None, None),
    ("Ground Material", "NodeSocketMaterial", None, None, None, None),
    ("Prop Material", "NodeSocketMaterial", None, None, None, None),
    ("Rim Material", "NodeSocketMaterial", None, None, None, None),
    ("Follow", "NodeSocketObject", None, None, None, None),  # the stage's spotlight follows it (the dancer's hips)
)

SHELL_STYLES = ("DOME", "BUBBLE", "SHIELD", "CANDY", "WATER")
# The shell round the dancer (shell.py), in world units: the shell object stands at the origin, unscaled. Form End,
# Moment and Go End are mask radii.
SHELL_INPUTS = (
    ("Mask", "NodeSocketObject", None, None, None, None),
    ("Follow", "NodeSocketObject", None, None, None, None),
    ("Style", "NodeSocketInt", 0, 0, len(SHELL_STYLES) - 1, None),
    ("Height", "NodeSocketFloat", 20.0, 0.0, 1e9, None),
    ("Floor", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Size", "NodeSocketFloat", 1.0, 0.1, 10.0, None),
    ("Form End", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Moment", "NodeSocketFloat", 2.0, 0.0, 1e9, None),
    ("Go End", "NodeSocketFloat", 3.0, 0.0, 1e9, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
)
# The spray's mist (mist.py), in world units: Size the radius of a speck as it leaves the nozzle, Life the frames it
# flies.
MIST_INPUTS = (
    ("Size", "NodeSocketFloat", 0.01, 0.0, 1e9, None),
    ("Life", "NodeSocketFloat", 18.0, 1.0, 1e9, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
)
# The finishing pose's name and stars (finish.py), in the object's own space.
TITLE_INPUTS = (
    ("Text", "NodeSocketString", "", None, None, None),
    ("Size", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Stars", "NodeSocketInt", 5, 0, 12, None),
    ("Star Size", "NodeSocketFloat", 0.6, 0.0, 1e9, None),
    ("Reveal", "NodeSocketFloat", 0.0, 0.0, 1.0, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
)

# Inputs measured in object space: the add-on's sizes are world units, divided by the object's scale.
# 1.29, roar.py: the symbiote's tongue, in its object's space (+Y out of her mouth, +Z up): Length long and Width
# wide (half) at its root, Flat as thick as wide; out of her mouth from frame Start over Out Frames, back in by End.
TONGUE_INPUTS = (
    ("Length", "NodeSocketFloat", 1.0, 0.0, 1e9, "DISTANCE"),
    ("Width", "NodeSocketFloat", 0.05, 0.0, 1e9, "DISTANCE"),
    ("Flat", "NodeSocketFloat", 0.45, 0.05, 1.0, None),
    ("Start", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("End", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Out Frames", "NodeSocketFloat", 9.0, 0.0, 1e6, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
    # (1.30) its own clock (as the venom group's) and the lag of inertia at its tip (its object's space, keyed)
    ("Effect Clock", "NodeSocketBool", False, None, None, None),
    ("Effect Time", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Lag", "NodeSocketVector", (0.0, 0.0, 0.0), None, None, None),
    ("Drool Material", "NodeSocketMaterial", None, None, None, None),  # (1.33) the drool off its tip ...
    ("Drool", "NodeSocketBool", False, None, None, None),  # ... when on (with Slime Strands)
)
TONGUE_POINTS = 28  # points along the tongue
TONGUE_DROOL = (34.0, 0.04, 0.3, 0.07)  # (1.33) drool off its tip: a drop lets go every this many frames, the strand
# growing from this share of the tongue's length to about this (give or take a quarter), this thick (a share of its
# width) ...
DROOL_FALL = (0.3, 2.5)  # ... the drop let go falling for this share of the next while, this many tongue lengths
# times (that share) squared
SLIME_INPUTS = (  # 1.31 (roar.py): the jaws parting as the face's Mouth Open, the face's up and front in its space
    ("Start", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("End", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Open Frames", "NodeSocketFloat", 6.0, 0.0, 1e6, None),
    ("Close Frames", "NodeSocketFloat", 7.5, 0.0, 1e6, None),
    ("Pull Frames", "NodeSocketFloat", 5.0, 0.0, 1e6, None),
    ("Up", "NodeSocketVector", (0.0, 0.0, 1.0), None, None, None),
    ("Out", "NodeSocketVector", (0.0, 1.0, 0.0), None, None, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
    ("Effect Clock", "NodeSocketBool", False, None, None, None),
    ("Effect Time", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    # (1.33) the jaw drops: the strands' middles go down this share of how far the jaws part (half), as the lower
    # teeth go further than the upper (1 - 2 * materials.MOUTH_UPPER; 0: half each, as before)
    ("Jaw Drop", "NodeSocketFloat", 0.0, -1.0, 1.0, None),
)
SLIME_KEEP = (0.24, 0.1)  # a snapped strand's upper half keeps this share of its length (a hanging drop), the lower
SLIME_FALL = (0.6, 2.0, 2.2, 14.0, 1.5)  # (1.50) the drop hanging there lets go this many Pull Frames after it has
# pulled back at the least, at the most (each its own), falls for this many, this many times as far as the jaws part
# there, this many times as thick as the strand was at the teeth
ATTR_FALL = "mmdd_fall"  # ... 1 on the drops falling
SLIME_REST = 6.0  # a strand this many times as long as it is thick (radius) is as thick as at rest; longer, thinner ...
SLIME_THINNEST = 0.36  # ... down to this share, and in its middle this much less again (1.33: 0.42, 0.35)
SLIME_NECK = 0.5
SLIME_FOOT = (0.7, 0.3)  # (1.32) the smear at each root: this many times the strand's radius across, this deep (1.33:
# smaller, the root widens itself; bigger ones read as pins' heads)
FANGS_INPUTS = (  # 1.33 (roar.py): the grin opening and shutting, the jaws parting (the face's Mouth Open), the mask
    # splitting (the face's Split Open), as the face's drivers time them; sizes in its object's space
    ("Grin From", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Grin To", "NodeSocketFloat", 1.0, -1e9, 1e9, None),
    ("Shut From", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Shut To", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Mouth Start", "NodeSocketFloat", -1e6, -1e9, 1e9, None),
    ("Mouth End", "NodeSocketFloat", -1e6, -1e9, 1e9, None),
    ("Open Frames", "NodeSocketFloat", 6.0, 0.0, 1e6, None),
    ("Close Frames", "NodeSocketFloat", 7.5, 0.0, 1e6, None),
    ("Gap", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
    ("Upper", "NodeSocketFloat", 0.5, 0.0, 1.0, None),
    ("Split At", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Split Frames", "NodeSocketFloat", 5.0, 0.0, 1e6, None),
    ("Split Close", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Split Width", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
    ("Up", "NodeSocketVector", (0.0, 0.0, 1.0), None, None, None),
    ("Out", "NodeSocketVector", (0.0, 1.0, 0.0), None, None, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
    ("Effect Clock", "NodeSocketBool", False, None, None, None),
    ("Effect Time", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
)
SWALLOW_INPUTS = (  # 1.34 (swallow.py): the hair's points to swallow marked ATTR_HAIR; times in frames, sizes in the
    # hair mesh's object space
    ("Skull", "NodeSocketObject", None, None, None, None),
    ("Inside", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
    ("Near", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
    ("Reach", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
    ("Soft", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
    ("Grab", "NodeSocketFloat", 0.0, 0.0, 1e9, "DISTANCE"),
    ("From", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Frames", "NodeSocketFloat", 20.0, 0.0, 1e6, None),
    ("Back From", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Back Frames", "NodeSocketFloat", 10.0, 0.0, 1e6, None),
    ("Effect Clock", "NodeSocketBool", False, None, None, None),
    ("Effect Time", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
)
ATTR_HAIR = "mmdd_hair"  # (1.34) 1 on the points of her hair the goo swallows (swallow.py writes it)
ATTR_SWALLOW = "mmdd_swallow"  # (1.34) how far the goo coats her hair there (0 .. 1), for its material
SWALLOW_REEL = 0.22  # (1.34) the goo grabs her hair at its roots in this share of the swallow (the top of her head is
# covered by then), then reels it in, slowly, fast, slowly (smoothstep: fast at first, it was all gone in three frames
# before the slow motion of the big moment set in)
FANG_POINTS = 6  # points along a fang ...
FANG_TILT = 0.35  # ... pointing this much out of her face too (along her face they lie in it: they stand out) ...
FANG_CURVE = 0.06  # ... its tip bent back this share of its length ...
FANG_TAPER = 0.8  # ... thinning to its tip as (1 - along) to this power
SLIME_SHORT = 0.75  # (1.33) a short-kept strand (mmdd_short) keeps this much less of its halves once it snaps
SLIME_FLARE = (1.3, 0.22)  # (1.33) a strand widens to its roots, pulled out of the goo: this much thicker there,
# from this far along it (a share of its half); the round smears alone read as balls on rods
SLIME_BEADS = (1.4, 1.5)  # stretched, beads of slime along it (a viscous thread breaking up): this much thicker at
# most (times how stretched it is), about this many along each half
SLIME_DRIP = (0.5, 1.1, 0.72, 0.2)  # snapped, the upper half a drop: this thick at the teeth, a bulb this much
# thicker this far along it and this wide, closing round at its end

DISTANCE_INPUTS = frozenset(spec[0] for spec in FIELD_INPUTS + TARGET_INPUTS + BASE_INPUTS if spec[5] == "DISTANCE")

# Blender 3.x has no socket subtypes on group interfaces; the subtype is part of the socket type.
_TYPED_3X = {
    ("NodeSocketFloat", "DISTANCE"): "NodeSocketFloatDistance",
    ("NodeSocketFloat", "FACTOR"): "NodeSocketFloatFactor",
    ("NodeSocketFloat", "ANGLE"): "NodeSocketFloatAngle",
    ("NodeSocketVector", "TRANSLATION"): "NodeSocketVectorTranslation",
}


def _add_socket(ng, name, in_out, socket_type, default=None, min_value=None, max_value=None, subtype=None):
    if hasattr(ng, "interface"):  # Blender 4.0+
        sock = ng.interface.new_socket(name=name, in_out=in_out, socket_type=socket_type)
        if subtype is not None:
            sock.subtype = subtype
    else:
        socket_type = _TYPED_3X.get((socket_type, subtype), socket_type)
        sock = (ng.inputs if in_out == "INPUT" else ng.outputs).new(socket_type, name)
    if default is not None:
        sock.default_value = default
    if min_value is not None:
        sock.min_value = min_value
    if max_value is not None:
        sock.max_value = max_value
    return sock


def _new_group(name, is_modifier):
    ng = bpy.data.node_groups.get(name)
    if ng is None or ng.bl_idname != "GeometryNodeTree":
        ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    else:
        ng.nodes.clear()
        if hasattr(ng, "interface"):
            ng.interface.clear()
        else:
            ng.inputs.clear()
            ng.outputs.clear()
    if hasattr(ng, "is_modifier"):
        ng.is_modifier = is_modifier
    ng["mmd_disperse_version"] = VERSION
    return ng


def _enabled(sockets, name=None):
    """Sockets in use. Blender 3.x nodes keep one hidden socket per data type (Switch, Store ...)."""
    return [s for s in sockets if s.enabled and (name is None or s.name == name)]


class _Builder:
    """Tiny helper so the trees below read like the node graphs in the video."""

    def __init__(self, ng):
        self.ng = ng

    def node(self, idname, x, y, **props):
        n = self.ng.nodes.new(idname)
        n.location = (x, y)
        for key, value in props.items():
            setattr(n, key, value)
        return n

    def feed(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.ng.links.new(value, socket)
        elif value is not None:
            socket.default_value = value

    def math(self, op, a, b=None, c=None, x=0, y=0, clamp=False):
        n = self.node("ShaderNodeMath", x, y, operation=op, use_clamp=clamp)
        self.feed(n.inputs[0], a)
        self.feed(n.inputs[1], b)
        self.feed(n.inputs[2], c)
        return n.outputs[0]

    def vmath(self, op, a, b=None, scale=None, x=0, y=0):
        n = self.node("ShaderNodeVectorMath", x, y, operation=op)
        self.feed(n.inputs[0], a)
        self.feed(n.inputs[1], b)
        if scale is not None:
            self.feed(n.inputs[3], scale)
        out = "Value" if op in {"DOT_PRODUCT", "DISTANCE", "LENGTH"} else "Vector"
        return n.outputs[out]

    def compare(self, op, a, b, x=0, y=0):
        n = self.node("FunctionNodeCompare", x, y, data_type="FLOAT", operation=op)
        self.feed(n.inputs[0], a)
        self.feed(n.inputs[1], b)
        return n.outputs[0]

    def boolean(self, op, a, b=None, x=0, y=0):
        n = self.node("FunctionNodeBooleanMath", x, y, operation=op)
        self.feed(n.inputs[0], a)
        self.feed(n.inputs[1], b)
        return n.outputs[0]

    def map_range(self, value, from_min, from_max, to_min=0.0, to_max=1.0, x=0, y=0, smooth=False):
        n = self.node("ShaderNodeMapRange", x, y, data_type="FLOAT", clamp=True,
                      interpolation_type="SMOOTHSTEP" if smooth else "LINEAR")
        for i, v in enumerate((value, from_min, from_max, to_min, to_max)):
            self.feed(n.inputs[i], v)
        return n.outputs[0]

    def switch(self, input_type, cond, false, true, x=0, y=0):
        n = self.node("GeometryNodeSwitch", x, y, input_type=input_type)
        switch, if_false, if_true = _enabled(n.inputs)
        self.feed(switch, cond)
        self.feed(if_false, false)
        self.feed(if_true, true)
        return _enabled(n.outputs)[0]

    def named_attribute(self, name, data_type, x=0, y=0):
        """(attribute, exists) sockets of a Named Attribute node."""
        n = self.node("GeometryNodeInputNamedAttribute", x, y, data_type=data_type)
        n.inputs["Name"].default_value = name
        return _enabled(n.outputs, "Attribute")[0], n.outputs["Exists"]

    def store(self, geometry, name, value, data_type="FLOAT", domain="POINT", x=0, y=0):
        n = self.node("GeometryNodeStoreNamedAttribute", x, y, data_type=data_type, domain=domain)
        self.feed(n.inputs["Geometry"], geometry)
        n.inputs["Name"].default_value = name
        self.feed(_enabled(n.inputs, "Value")[0], value)
        return n.outputs["Geometry"]

    def capture(self, geometry, value, data_type="INT", domain="POINT", x=0, y=0):
        """(1.50) (geometry, attribute) of a Capture Attribute node: `value` worked out once, there, and kept on the
        geometry for what comes after."""
        n = self.node("GeometryNodeCaptureAttribute", x, y, domain=domain)
        self.feed(n.inputs["Geometry"], geometry)
        if hasattr(n, "capture_items"):  # (Blender 4.2 on: any number of them, each added by name)
            n.capture_items.new({"FLOAT_VECTOR": "VECTOR"}.get(data_type, data_type), "Value")
            self.feed(n.inputs[1], value)
            return n.outputs["Geometry"], n.outputs[1]
        n.data_type = data_type
        self.feed(_enabled(n.inputs, "Value")[0], value)
        return n.outputs["Geometry"], _enabled(n.outputs, "Attribute")[0]

    def delete(self, geometry, selection, domain, x=0, y=0):
        n = self.node("GeometryNodeDeleteGeometry", x, y, domain=domain, mode="ALL")
        self.feed(n.inputs["Geometry"], geometry)
        self.feed(n.inputs["Selection"], selection)
        return n.outputs["Geometry"]

    def set_position(self, geometry, offset=None, selection=None, position=None, x=0, y=0):
        n = self.node("GeometryNodeSetPosition", x, y)
        self.feed(n.inputs["Geometry"], geometry)
        self.feed(n.inputs["Selection"], selection)
        self.feed(n.inputs["Position"], position)
        self.feed(n.inputs["Offset"], offset)
        return n.outputs["Geometry"]

    def on_domain(self, value, domain, data_type="FLOAT", x=0, y=0):
        """Evaluate a field on another domain, e.g. the average of a point field over each face."""
        n = self.node("GeometryNodeFieldOnDomain", x, y, domain=domain, data_type=data_type)
        self.feed(_enabled(n.inputs)[0], value)
        return _enabled(n.outputs)[0]

    def separate(self, geometry, selection, domain, x=0, y=0):
        """(selected, inverted) geometry of a Separate Geometry node."""
        n = self.node("GeometryNodeSeparateGeometry", x, y, domain=domain)
        self.feed(n.inputs["Geometry"], geometry)
        self.feed(n.inputs["Selection"], selection)
        return n.outputs["Selection"], n.outputs["Inverted"]

    def join(self, geometries, x=0, y=0):
        n = self.node("GeometryNodeJoinGeometry", x, y)
        for geometry in geometries:
            self.ng.links.new(geometry, n.inputs["Geometry"])
        return n.outputs["Geometry"]

    def combine(self, vx, vy, vz, x=0, y=0):
        n = self.node("ShaderNodeCombineXYZ", x, y)
        for sock, value in zip(n.inputs, (vx, vy, vz)):
            self.feed(sock, value)
        return n.outputs[0]

    def split_xyz(self, vector, x=0, y=0):
        n = self.node("ShaderNodeSeparateXYZ", x, y)
        self.feed(n.inputs[0], vector)
        return n.outputs[0], n.outputs[1], n.outputs[2]

    def white_noise(self, vector, x=0, y=0):
        """(value, color) of a White Noise texture: stable pseudo-random numbers for a position."""
        n = self.node("ShaderNodeTexWhiteNoise", x, y, noise_dimensions="3D")
        self.feed(n.inputs["Vector"], vector)
        return n.outputs[0], n.outputs[1]

    def accumulate(self, value, group, data_type="FLOAT", x=0, y=0, domain="POINT", output="Total"):
        """Per-group total of a point (or `domain`) field (Accumulate Field); `output` "Leading" for the running total
        up to and including each element."""
        n = self.node("GeometryNodeAccumulateField", x, y, data_type=data_type, domain=domain)
        self.feed(_enabled(n.inputs, "Value")[0], value)
        self.feed(n.inputs["Group ID"], group)
        return _enabled(n.outputs, output)[0]

    def curve_to_mesh(self, curve, profile, x=0, y=0):
        """Curve to Mesh scaled by the curve radius. Blender 4.2+ has a Scale input and no longer uses the
        radius by itself; 3.x always does."""
        n = self.node("GeometryNodeCurveToMesh", x, y)
        self.feed(n.inputs["Curve"], curve)
        self.feed(n.inputs["Profile Curve"], profile)
        scale = n.inputs.get("Scale")
        if scale is not None:
            self.feed(scale, self.node("GeometryNodeInputRadius", x - 200, y - 250).outputs[0])
        return n.outputs["Mesh"]

    def rotate(self, vector, center, axis, angle, x=0, y=0):
        n = self.node("ShaderNodeVectorRotate", x, y, rotation_type="AXIS_ANGLE")
        for name, value in (("Vector", vector), ("Center", center), ("Axis", axis), ("Angle", angle)):
            self.feed(n.inputs[name], value)
        return n.outputs[0]


def build_field_group():
    """Distance to the (noisy) sphere mask - or the precomputed arrival distance - and the mask radius,
    plus the glitch fields both outfits share (so a slice shows exactly one of them), the clean distance
    along the path (Path, without the edge noise) and the beat (1 on a beat of the music, fading; 0 without beat
    sync)."""
    ng = _new_group(FIELD_GROUP, is_modifier=False)
    for spec in FIELD_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    # Probe: the distance at a given point of the rest pose (with the arrival distance there) instead of the
    # element's own (the scales time a whole scale by its site).
    _add_socket(ng, "Probe", "INPUT", "NodeSocketBool", False)
    _add_socket(ng, "Probe Point", "INPUT", "NodeSocketVector", (0.0, 0.0, 0.0))
    _add_socket(ng, "Probe Arrival", "INPUT", "NodeSocketFloat", 0.0)
    _add_socket(ng, "Distance", "OUTPUT", "NodeSocketFloat")
    _add_socket(ng, "Radius", "OUTPUT", "NodeSocketFloat")
    _add_socket(ng, "Glitching", "OUTPUT", "NodeSocketBool")
    _add_socket(ng, "New Side", "OUTPUT", "NodeSocketBool")
    _add_socket(ng, "Glitch Offset", "OUTPUT", "NodeSocketVector")
    _add_socket(ng, "Flash", "OUTPUT", "NodeSocketFloat")
    _add_socket(ng, "Path", "OUTPUT", "NodeSocketFloat")
    _add_socket(ng, "Beat", "OUTPUT", "NodeSocketFloat")

    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -1100, 0)
    go = b.node("NodeGroupOutput", 900, 0)

    # Object Info (Relative) of the mask empty: location = sphere centre, scale = radius.
    info = b.node("GeometryNodeObjectInfo", -800, 300, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    radius = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-550, y=300)

    # Measure in rest space when available so the reveal sticks to the body while it dances.
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-1100, y=-250)
    position = b.node("GeometryNodeInputPosition", -1100, -420).outputs[0]
    use_rest = b.boolean("AND", gi.outputs["Use Rest Position"], has_rest, x=-850, y=-150)
    coord = b.switch("VECTOR", use_rest, position, rest, x=-600, y=-150)
    noise_coord = b.switch("VECTOR", has_rest, position, rest, x=-600, y=-400)
    coord = b.switch("VECTOR", gi.outputs["Probe"], coord, gi.outputs["Probe Point"], x=-500, y=-150)
    noise_coord = b.switch("VECTOR", gi.outputs["Probe"], noise_coord, gi.outputs["Probe Point"], x=-500, y=-400)
    sphere = b.vmath("DISTANCE", coord, info.outputs["Location"], x=-350, y=-50)

    # Other paths (along the body, sweeps): distance precomputed per vertex at build time.
    arrival, has_arrival = b.named_attribute(ATTR_ARRIVAL, "FLOAT", x=-600, y=150)
    arrival = b.switch("FLOAT", gi.outputs["Probe"], arrival, gi.outputs["Probe Arrival"], x=-500, y=250)
    use_arrival = b.boolean("AND", gi.outputs["Use Arrival"], has_arrival, x=-350, y=150)
    dist = b.switch("FLOAT", use_arrival, sphere, arrival, x=-150, y=0)

    # "Displacing Edge": noise texture breaks up the sphere boundary.
    noise = b.node("ShaderNodeTexNoise", -350, -350, noise_dimensions="3D")
    b.feed(noise.inputs["Vector"], noise_coord)
    b.feed(noise.inputs["Scale"], gi.outputs["Noise Scale"])
    b.feed(noise.inputs["Detail"], gi.outputs["Noise Detail"])
    noise.inputs["Roughness"].default_value = 0.5
    # outputs[0] is "Fac" before Blender 5.0 and "Factor" after.
    signed = b.math("MULTIPLY_ADD", noise.outputs[0], 2.0, -1.0, x=-100, y=-350)
    # Fade the noise in while the sphere is still small, otherwise points near the
    # centre would already be revealed at radius 0.
    amount = gi.outputs["Noise Amount"]
    ramp = b.math("DIVIDE", radius, b.math("MULTIPLY", amount, 2.0, x=-100, y=-550), x=150, y=-500, clamp=True)
    amp = b.math("MULTIPLY", amount, ramp, x=350, y=-450)
    distance = b.math("MULTIPLY_ADD", signed, amp, dist, x=600, y=-150)

    # --- Glitch: in a band around the front, horizontal slices flicker between the outfits. The band
    # opens after the start and closes before the mask stops, so nothing flickers at either end.
    half = b.math("MINIMUM", b.math("MULTIPLY", gi.outputs["Glitch Width"], 0.5, x=-100, y=-800),
                  b.math("MAXIMUM", radius, 0.0, x=-100, y=-950), x=100, y=-850)
    left = b.math("MAXIMUM", b.math("SUBTRACT", gi.outputs["Reach"], radius, x=-100, y=-1100), 0.0,
                  x=100, y=-1100)
    half = b.math("MINIMUM", half, left, x=300, y=-950)
    ahead = b.math("SUBTRACT", distance, radius, x=300, y=-750)
    in_band = b.compare("LESS_THAN", b.math("ABSOLUTE", ahead, x=500, y=-750), half, x=700, y=-800)
    glitching = b.boolean("AND", gi.outputs["Glitch"], in_band, x=900, y=-800)
    # Chance that a slice shows the new outfit: 1 at the inner side of the band, 0 at the outer side.
    share = b.math("DIVIDE", b.math("SUBTRACT", half, ahead, x=500, y=-950),
                   b.math("MAXIMUM", b.math("MULTIPLY", half, 2.0, x=500, y=-1100), 1e-4, x=700, y=-1100),
                   x=900, y=-1000, clamp=True)
    height = b.split_xyz(position, x=-100, y=-1300)[2]
    row = b.math("FLOOR", b.math("DIVIDE", height, b.math("MAXIMUM", gi.outputs["Slice Height"], 1e-4,
                                                           x=-100, y=-1450), x=100, y=-1350), x=300, y=-1350)
    frame = b.node("GeometryNodeInputSceneTime", -100, -1600).outputs["Frame"]
    tick = b.math("FLOOR", b.math("MULTIPLY", frame, gi.outputs["Glitch Rate"], x=100, y=-1550), x=300, y=-1550)
    # On the beat (beats.py: the empty's X is a pulse, 1 on a beat; its Y counts the beats): the slices reshuffle on
    # every beat instead of at the rate, and jump, shift and flash most right on it.
    beat = b.node("GeometryNodeObjectInfo", -100, -1900, transform_space="ORIGINAL")
    b.feed(beat.inputs["Object"], gi.outputs["Beat Object"])
    pulse, beat_count, _beat_z = b.split_xyz(beat.outputs["Location"], x=100, y=-1900)
    on_beat = b.boolean("AND", gi.outputs["Beat Sync"],
                        b.compare("GREATER_THAN", b.vmath("LENGTH", beat.outputs["Scale"], x=100, y=-2100), 0.0,
                                  x=300, y=-2100), x=500, y=-2050)
    tick = b.switch("FLOAT", on_beat, tick, beat_count, x=500, y=-1600)
    dice, dice_color = b.white_noise(b.combine(row, tick, 0.37, x=500, y=-1400), x=700, y=-1400)
    new_side = b.compare("LESS_THAN", dice, share, x=1100, y=-1000)
    jump_x, jump_y, glow_z = b.split_xyz(dice_color, x=900, y=-1400)
    jump_chance = b.switch("FLOAT", on_beat, 0.35, b.math("MULTIPLY_ADD", pulse, 0.8, 0.08, x=700, y=-2200),
                           x=900, y=-2150)
    jumping = b.boolean("AND", glitching, b.compare("LESS_THAN", jump_x, jump_chance, x=1100, y=-1350),
                        x=1300, y=-1300)
    shift_scale = b.switch("FLOAT", on_beat, 1.0, b.math("ADD", pulse, 0.5, x=700, y=-2350), x=900, y=-2300)
    shift = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY_ADD", jump_y, 2.0, -1.0, x=1100, y=-1500),
                                      gi.outputs["Glitch Shift"], x=1300, y=-1500), shift_scale, x=1400, y=-1550)
    offset = b.combine(b.switch("FLOAT", jumping, 0.0, shift, x=1500, y=-1400), 0.0, 0.0, x=1700, y=-1400)
    flash_level = b.switch("FLOAT", on_beat, 0.85, b.math("MULTIPLY_ADD", pulse, -0.4, 0.97, x=700, y=-2500),
                           x=900, y=-2450)
    flashing = b.boolean("AND", glitching, b.compare("GREATER_THAN", glow_z, flash_level, x=1100, y=-1650),
                         x=1300, y=-1650)
    flashing = b.boolean("AND", flashing, gi.outputs["Glitch Flash"], x=1400, y=-1700)
    flash = b.switch("FLOAT", flashing, 0.0, 1.0, x=1500, y=-1650)

    b.feed(go.inputs["Distance"], distance)
    b.feed(go.inputs["Radius"], radius)
    b.feed(go.inputs["Glitching"], glitching)
    b.feed(go.inputs["New Side"], new_side)
    b.feed(go.inputs["Glitch Offset"], offset)
    b.feed(go.inputs["Flash"], flash)
    b.feed(go.inputs["Path"], dist)
    b.feed(go.inputs["Beat"], b.switch("FLOAT", on_beat, 0.0, pulse, x=700, y=-2700))
    return ng


def _field_node(b, field_group, gi, x, y):
    """Outputs of the shared Field group: Distance, Radius, Glitching, New Side, Glitch Offset, Flash, Path, Beat."""
    n = b.node("GeometryNodeGroup", x, y)
    n.node_tree = field_group
    for spec in FIELD_INPUTS:
        b.feed(n.inputs[spec[0]], gi.outputs[spec[0]])
    return n.outputs


def _self_info(b, x, y):
    """Object Info of the modified object itself: its world rotation and scale, to work with world directions."""
    info = b.node("GeometryNodeObjectInfo", x, y, transform_space="ORIGINAL")
    b.feed(info.inputs["Object"], b.node("GeometryNodeSelfObject", x - 200, y).outputs[0])
    return info


def _unrotate(b, info, vector, x, y):
    """A world direction in the object space of `info`'s object: its rotation undone (the length stays)."""
    turn = b.node("ShaderNodeVectorRotate", x, y, rotation_type="EULER_XYZ", invert=True)
    b.feed(turn.inputs["Vector"], vector)
    b.feed(turn.inputs["Rotation"], info.outputs["Rotation"])
    return turn.outputs[0]


def _launch_space(b, gi, x, y):
    """(Object Info of the Launch Space empty, whether one is set). The empty replays the object's motion as it was
    recorded (launch.py), which brings recorded world positions back into object space."""
    space = b.node("GeometryNodeObjectInfo", x, y, transform_space="ORIGINAL")
    b.feed(space.inputs["Object"], gi.outputs["Launch Space"])
    has_space = b.compare("GREATER_THAN", b.vmath("LENGTH", space.outputs["Scale"], x=x + 200, y=y - 150), 0.0,
                          x=x + 400, y=y - 150)
    return space, has_space


def _recorded(b, space, has_space, name, x, y):
    """(object-space position, exists) of a recorded world position attribute."""
    world, exists = b.named_attribute(name, "FLOAT_VECTOR", x=x, y=y)
    turned = _unrotate(b, space, b.vmath("SUBTRACT", world, space.outputs["Location"], x=x + 200, y=y), x + 400, y)
    local = b.vmath("DIVIDE", turned, space.outputs["Scale"], x=x + 600, y=y)
    return local, b.boolean("AND", exists, has_space, x=x + 600, y=y - 150)


def _world_instances(b, instances, info, x, y):
    """Instances turned back by the object's own rotation (Z, then Y, then X: the inverse of its XYZ Euler), each
    about its own position, so they keep their orientation in the world when the whole model turns."""
    angles = b.split_xyz(info.outputs["Rotation"], x, y - 250)
    for i, axis in enumerate((2, 1, 0)):
        turn = [0.0, 0.0, 0.0]
        turn[axis] = b.math("MULTIPLY", angles[axis], -1.0, x=x + 200 + 200 * i, y=y - 400)
        n = b.node("GeometryNodeRotateInstances", x + 200 + 200 * i, y)
        b.feed(n.inputs["Instances"], instances)
        b.feed(n.inputs["Rotation"], b.combine(*turn, x=x + 200 + 200 * i, y=y - 250))
        b.feed(n.inputs["Pivot Point"], b.node("GeometryNodeInputPosition", x + 200 * i, y - 550).outputs[0])
        n.inputs["Local Space"].default_value = False
        instances = n.outputs["Instances"]
    return instances


def _remove_attributes(b, geometry, names, x, y):
    for i, name in enumerate(names):
        n = b.node("GeometryNodeRemoveAttribute", x + 200 * i, y)
        b.feed(n.inputs["Geometry"], geometry)
        n.inputs["Name"].default_value = name
        geometry = n.outputs["Geometry"]
    return geometry


# Point attributes of the symbiote's skeleton (venom.py). End A, end B: three vertex indices and their weights.
VENOM_ENDS = (("mmdd_a0", "mmdd_a1", "mmdd_a2", "mmdd_aw"), ("mmdd_b0", "mmdd_b1", "mmdd_b2", "mmdd_bw"))
VENOM_ATTRS = tuple(name for end in VENOM_ENDS for name in end) + (
    "mmdd_t", "mmdd_kind", "mmdd_s", "mmdd_len", "mmdd_root", "mmdd_rnd", "mmdd_thick", "mmdd_fan")
BACK_THICK = 4.5  # 1.29: the big tendrils off her back are this many times as thick as the others at their root ...
BACK_LASH = 0.32  # ... lash about this far at their tips (a share of their length) ...
BACK_SAG = 0.18  # ... and sag this far under their weight
_VENOM_AGE = "mmdd_venom_age"  # scratch: age of the bound point
_VENOM_RADIUS = "mmdd_venom_radius"  # tube radius (kept on the tubes for the goo material, 1.27)
_VENOM_S = "mmdd_goo_s"  # 1.27, on the goo's tubes for its material: length along the tendril or strand ...
_VENOM_V = "mmdd_goo_v"  # ... and the way round it (0 .. 1, from the profile): the smears stay put on a tendril
_VENOM_RND = "mmdd_goo_rnd"  # 1.42, on the tubes for the fibres' material: each tendril's random number


def build_venom_group():
    """Tendrils and strands of the symbiote, rebuilt every frame from the skeleton (venom.py) on the deformed outfit
    `Mesh`, which carries the age of every vertex (ATTR_AGE: mask radius minus its noisy distance).

    A tendril grows out of its root once the edge has passed the root, faster than the edge (Tendril Speed), so it
    runs ahead; once the edge is Tendril Absorb past the root the goo swallows it again from the root on. A strand
    forms where the edge has passed both its ends, sags, thins as the body pulls it longer, snaps at three times its
    length and is gone after Strand Life. 1.27: bulges are pumped along a tendril towards its tip and its tip flicks
    about (Tendril Pulse), a drop of goo falls off a strand as it snaps (Goo Drips), the feelers are thin (the
    skeleton's thickness factor), and the tubes carry coordinates for their material (_VENOM_S, _VENOM_V)."""
    ng = _new_group(VENOM_GROUP, is_modifier=False)
    _add_socket(ng, "Mesh", "INPUT", "NodeSocketGeometry")
    for spec in VENOM_INPUTS[1:]:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")

    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -2200, 0)
    go = b.node("NodeGroupOutput", 4200, 0)
    info = b.node("GeometryNodeObjectInfo", -2000, 600, transform_space="ORIGINAL")
    b.feed(info.inputs["Object"], gi.outputs["Venom Skeleton"])
    skel = info.outputs["Geometry"]
    position = b.node("GeometryNodeInputPosition", -2000, -100).outputs[0]
    normal = b.node("GeometryNodeInputNormal", -2000, -250).outputs[0]
    age = b.named_attribute(ATTR_AGE, "FLOAT", x=-2000, y=-400)[0]

    def sample(geometry, value, data_type, index, x, y):
        n = b.node("GeometryNodeSampleIndex", x, y, data_type=data_type, domain="POINT")
        b.feed(n.inputs["Geometry"], geometry)
        b.feed(_enabled(n.inputs, "Value")[0], value)
        b.feed(n.inputs["Index"], index)
        return _enabled(n.outputs, "Value")[0]

    def end(names, x, y):
        """Position, normal and age of a bound point: the corners of its triangle, weighted."""
        weights = b.split_xyz(b.named_attribute(names[3], "FLOAT_VECTOR", x=x, y=y + 200)[0], x=x + 200, y=y + 200)
        pos = nor = ag = None
        for i in range(3):
            index = b.named_attribute(names[i], "INT", x=x, y=y - 500 * i)[0]
            p = b.vmath("SCALE", sample(gi.outputs["Mesh"], position, "FLOAT_VECTOR", index, x + 300, y - 500 * i),
                        scale=weights[i], x=x + 500, y=y - 500 * i)
            q = b.vmath("SCALE", sample(gi.outputs["Mesh"], normal, "FLOAT_VECTOR", index, x + 300, y - 500 * i - 150),
                        scale=weights[i], x=x + 500, y=y - 500 * i - 150)
            a = b.math("MULTIPLY", sample(gi.outputs["Mesh"], age, "FLOAT", index, x + 300, y - 500 * i - 300),
                       weights[i], x=x + 500, y=y - 500 * i - 300)
            pos = p if pos is None else b.vmath("ADD", pos, p, x=x + 700, y=y - 500 * i)
            nor = q if nor is None else b.vmath("ADD", nor, q, x=x + 700, y=y - 500 * i - 150)
            ag = a if ag is None else b.math("ADD", ag, a, x=x + 700, y=y - 500 * i - 300)
        return pos, nor, ag

    # (1.30) the clock everything below moves by: the scene's frame, or the transformation's own time
    clock = b.switch("FLOAT", gi.outputs["Effect Clock"], b.node("GeometryNodeInputSceneTime", -2200, -700).outputs[
        "Frame"], gi.outputs["Effect Time"], x=-2000, y=-700)
    pa, na, age_a = end(VENOM_ENDS[0], -1800, 2400)
    pb, nb, age_b = end(VENOM_ENDS[1], -1800, 800)
    t = b.named_attribute("mmdd_t", "FLOAT", x=-900, y=-500)[0]
    kind = b.named_attribute("mmdd_kind", "FLOAT", x=-900, y=-650)[0]
    s = b.named_attribute("mmdd_s", "FLOAT", x=-900, y=-800)[0]
    length = b.named_attribute("mmdd_len", "FLOAT", x=-900, y=-950)[0]
    rnd = b.named_attribute("mmdd_rnd", "FLOAT", x=-900, y=-1100)[0]
    root = b.named_attribute("mmdd_root", "INT", x=-900, y=-1250)[0]
    point = b.vmath("ADD", pa, b.vmath("SCALE", b.vmath("SUBTRACT", pb, pa, x=-700, y=1400), scale=t, x=-500, y=1400),
                    x=-300, y=1400)
    up = b.vmath("NORMALIZE", b.vmath("ADD", na, b.vmath("SCALE", b.vmath("SUBTRACT", nb, na, x=-700, y=1200),
                                                         scale=t, x=-500, y=1200), x=-300, y=1200), x=-100, y=1200)
    # kind: 0 tendril, 1 strand, 2 web (a membrane of goo in the fork of a tendril, timed like the tendril), 3 a big
    # tendril off her back (1.29)
    big = b.compare("GREATER_THAN", kind, 2.5, x=-700, y=-350)
    web = b.boolean("AND", b.compare("GREATER_THAN", kind, 1.5, x=-700, y=-500), b.boolean("NOT", big, x=-500,
                                                                                           y=-450), x=-500, y=-500)
    strand = b.boolean("AND", b.compare("GREATER_THAN", kind, 0.5, x=-700, y=-650),
                       b.compare("LESS_THAN", kind, 1.5, x=-700, y=-800), x=-500, y=-700)
    thick_attr, has_thick = b.named_attribute("mmdd_thick", "FLOAT", x=-900, y=-1400)
    thick_f = b.switch("FLOAT", has_thick, 1.0, thick_attr, x=-700, y=-1400)
    thick = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Tendril Radius"], thick_f, x=-700, y=-1250),
                   b.math("MULTIPLY_ADD", rnd, 0.8, 0.6, x=-700, y=-1100), x=-500, y=-1100)

    # --- Tendrils: the whole tendril is timed by the age at its root.
    aged = b.store(skel, _VENOM_AGE, age_a, x=-700, y=600)
    root_age = sample(aged, b.named_attribute(_VENOM_AGE, "FLOAT", x=-700, y=300)[0], "FLOAT", root, -500, 300)
    speed = b.math("MULTIPLY", gi.outputs["Tendril Speed"], b.math("MULTIPLY_ADD", rnd, 0.5, 0.75, x=-300, y=150),
                   x=-100, y=150)
    tip = b.math("MINIMUM", b.math("MULTIPLY", root_age, speed, x=100, y=300), length, x=300, y=300)
    absorb = b.math("MULTIPLY", gi.outputs["Tendril Absorb"], b.math("MULTIPLY_ADD", rnd, 0.6, 0.7, x=-300, y=0),
                    x=-100, y=0)
    tail = b.math("SUBTRACT", root_age, absorb, x=100, y=50)
    taper = b.math("MAXIMUM", b.math("MULTIPLY", length, 0.3, x=100, y=-150), 1e-4, x=300, y=-150)
    to_tip = b.math("SUBTRACT", tip, s, x=500, y=300)
    from_tail = b.math("SUBTRACT", s, tail, x=500, y=50)
    tip_fade = b.map_range(to_tip, 0.0, taper, x=700, y=300, smooth=True)
    fade = b.math("MULTIPLY", tip_fade,
                  b.map_range(from_tail, 0.0, b.math("MULTIPLY", taper, 0.5, x=500, y=-150), x=700, y=50, smooth=True),
                  x=900, y=200)
    # thickest where it comes out of the goo, 1.8 times as thick as from halfway on
    swell = b.math("MULTIPLY_ADD", b.math("SUBTRACT", 1.0, b.math("DIVIDE", s, b.math("MULTIPLY", length, 0.5, x=700,
                                                                                         y=-300), x=900, y=-300),
                                          x=1100, y=-300, clamp=True), 0.8, 1.0, x=1300, y=-300)
    swell = b.switch("FLOAT", gi.outputs["Fibres"], swell, 1.0, x=1400, y=-200)  # (1.42: fibres: even)
    # 1.27: bulges pumped along the tendril towards its tip (Tendril Pulse), each tendril on its own beat
    frame0 = clock
    pulse = b.math("MINIMUM", gi.outputs["Tendril Pulse"], 1.0, x=500, y=-650)
    phase = b.math("SUBTRACT", b.math("MULTIPLY_ADD", b.math("DIVIDE", s, b.math("MAXIMUM", b.math(
        "MULTIPLY", length, 0.3, x=500, y=-850), 1e-4, x=700, y=-850), x=900, y=-850), 6.2832,
        b.math("MULTIPLY", rnd, 6.2832, x=700, y=-1000), x=1100, y=-850),
        b.math("MULTIPLY", frame0, 0.3, x=900, y=-1000), x=1300, y=-850)
    bulge = b.math("POWER", b.math("MAXIMUM", b.math("SINE", phase, x=1500, y=-850), 0.0, x=1700, y=-850), 2.0,
                   x=1900, y=-850)
    pumped = b.math("MULTIPLY_ADD", b.math("MULTIPLY", bulge, pulse, x=2100, y=-850), 0.45, 1.0, x=2300, y=-850)
    tendril_radius = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", thick, fade, x=1100, y=200), swell,
                                               x=1300, y=200), pumped, x=1500, y=200)
    tendril_shown = b.boolean("AND", b.compare("GREATER_EQUAL", to_tip, 0.0, x=700, y=500),
                              b.compare("GREATER_EQUAL", from_tail, 0.0, x=700, y=650), x=900, y=550)
    # The tip rises off the body and sways, feeling its way.
    frame = clock
    sway = b.math("MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY_ADD", frame, 0.22,
                                                         b.math("MULTIPLY", rnd, 2.0 * math.pi, x=700, y=1050),
                                                         x=900, y=950), x=1100, y=950), 0.5, 0.5, x=1300, y=950)
    tipness = b.math("SUBTRACT", 1.0, tip_fade, x=900, y=750)
    # (1.27: a quicker flick on top of the sway, as much as the pulse)
    flick = b.math("MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY_ADD", frame, 0.9, b.math(
        "MULTIPLY", rnd, 7.0, x=700, y=1250), x=900, y=1150), x=1100, y=1150), 0.5, 0.5, x=1300, y=1150)
    swaying = b.math("MULTIPLY_ADD", b.math("MULTIPLY", flick, pulse, x=1500, y=1150), 0.5, sway, x=1700, y=1150)
    rise = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", tipness, tipness, x=1100, y=750), swaying,
                                     x=1300, y=750), b.math("MULTIPLY", length, 0.14, x=1300, y=600), x=1500, y=700)
    rise = b.switch("FLOAT", gi.outputs["Fibres"], rise, 0.0, x=1600, y=800)  # (1.42: fibres lie on her)

    # --- Strands: timed by the later of their two ends.
    strand_age = b.math("MINIMUM", age_a, age_b, x=-300, y=-1500)
    life = b.math("MAXIMUM", gi.outputs["Strand Life"], 1e-4, x=-300, y=-1650)
    span = b.vmath("DISTANCE", pa, pb, x=-300, y=-1800)
    stretch = b.math("DIVIDE", span, b.math("MAXIMUM", length, 1e-6, x=-300, y=-1950), x=-100, y=-1850)
    form = b.map_range(strand_age, 0.0, b.math("MULTIPLY", life, 0.12, x=-100, y=-1650), x=100, y=-1550, smooth=True)
    snap = b.map_range(strand_age, b.math("MULTIPLY", life, 0.6, x=-100, y=-2100), life, 1.0, 0.0, x=100, y=-1750,
                       smooth=True)
    thin = b.math("MINIMUM", b.math("POWER", b.math("MAXIMUM", stretch, 1e-3, x=100, y=-1950), -0.5, x=300, y=-1950),
                  1.0, x=500, y=-1950)
    # thick where it clings, thin in the middle
    neck = b.math("MULTIPLY_ADD", b.math("ABSOLUTE", b.math("MULTIPLY_ADD", t, 2.0, -1.0, x=100, y=-2150),
                                         x=300, y=-2150), 0.55, 0.45, x=500, y=-2150)
    strand_radius = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", thick, 0.5, x=300, y=-1400),
                                              b.math("MULTIPLY", form, snap, x=300, y=-1600), x=500, y=-1500),
                           b.math("MULTIPLY", thin, neck, x=700, y=-2000), x=900, y=-1700)
    strand_shown = b.boolean("AND", b.boolean("AND", b.compare("GREATER_THAN", strand_age, 0.0, x=300, y=-2350),
                                              b.compare("LESS_THAN", strand_age, life, x=300, y=-2500), x=500, y=-2400),
                             b.compare("LESS_THAN", stretch, 3.0, x=500, y=-2550), x=700, y=-2450)
    # It sags down in the world, deepest in the middle and more as it ages.
    me = _self_info(b, -300, -2800)
    down = b.vmath("NORMALIZE", _unrotate(b, me, (0.0, 0.0, -1.0), -100, -2800), x=100, y=-2800)
    middle = b.math("MULTIPLY", b.math("MULTIPLY", t, b.math("SUBTRACT", 1.0, t, x=100, y=-3000), x=300, y=-3000), 4.0,
                    x=500, y=-3000)
    droop = b.math("MULTIPLY_ADD", b.math("DIVIDE", strand_age, life, x=300, y=-3150, clamp=True), 0.2, 0.08,
                   x=500, y=-3150)
    sag = b.vmath("SCALE", down, scale=b.math("MULTIPLY", b.math("MULTIPLY", span, droop, x=700, y=-3100), middle,
                                                x=900, y=-3050), x=1100, y=-2900)

    # 1.27: a drop of goo falls off a strand as it snaps (Goo Drips): from its middle, straight down, gone by Strand
    # Life (a small ball, as big as the strand was thick)
    frac = b.math("DIVIDE", b.math("SUBTRACT", strand_age, b.math("MULTIPLY", life, 0.6, x=-100, y=-3400), x=100,
                                   y=-3400), b.math("MULTIPLY", life, 0.4, x=-100, y=-3550), x=300, y=-3400)
    dropping = b.boolean("AND", b.boolean("AND", strand, gi.outputs["Goo Drips"], x=500, y=-3300), b.boolean(
        "AND", b.boolean("AND", b.compare("GREATER_THAN", frac, 0.0, x=500, y=-3450),
                         b.compare("LESS_THAN", frac, 1.0, x=500, y=-3600), x=700, y=-3500),
        b.boolean("AND", b.compare("GREATER_THAN", t, 0.5, x=500, y=-3750),
                  b.compare("LESS_THAN", t, 0.6, x=500, y=-3900), x=700, y=-3800), x=900, y=-3600), x=1100, y=-3500)
    fall = b.math("MULTIPLY", b.math("MULTIPLY", frac, frac, x=1100, y=-3700), b.math("MULTIPLY", thick, 40.0, x=1100,
                                                                                      y=-3850), x=1300, y=-3750)
    drop_at = b.vmath("ADD", b.vmath("ADD", point, sag, x=1300, y=-3950), b.vmath("SCALE", down, scale=fall, x=1300,
                                                                                   y=-4100), x=1500, y=-4000)
    drop_size = b.math("MULTIPLY", thick, b.math("MULTIPLY_ADD", frac, -0.5, 1.6, x=1300, y=-4250), x=1500, y=-4250)
    ico = b.node("GeometryNodeMeshIcoSphere", 1700, -4300)
    ico.inputs["Subdivisions"].default_value = 1
    ico.inputs["Radius"].default_value = 1.0
    drop_on = b.node("GeometryNodeInstanceOnPoints", 1900, -4000)
    b.feed(drop_on.inputs["Points"], b.set_position(aged, position=drop_at, x=1700, y=-4000))
    b.feed(drop_on.inputs["Selection"], dropping)
    b.feed(drop_on.inputs["Instance"], ico.outputs["Mesh"])
    b.feed(drop_on.inputs["Scale"], b.combine(drop_size, drop_size, drop_size, x=1700, y=-4450))
    drops_real = b.node("GeometryNodeRealizeInstances", 2100, -4000)
    b.feed(drops_real.inputs["Geometry"], drop_on.outputs["Instances"])
    drops = _remove_attributes(b, drops_real.outputs["Geometry"], VENOM_ATTRS + (_VENOM_AGE,), 2300, -4000)

    # --- 1.29: the goo snaps back in from Retract At over Retract Frames (slowly, then fast); the big tendrils off
    # her back first, in the first 60% of it
    r_frame = clock
    r_on = b.compare("GREATER_THAN", gi.outputs["Retract Frames"], 0.5, x=300, y=-5150)
    r_u = b.math("DIVIDE", b.math("SUBTRACT", r_frame, gi.outputs["Retract At"], x=500, y=-5000),
                 b.math("MAXIMUM", gi.outputs["Retract Frames"], 1e-3, x=500, y=-5150), x=700, y=-5050, clamp=True)
    r_u = b.switch("FLOAT", r_on, 0.0, r_u, x=900, y=-5050)
    retracted = b.math("MULTIPLY", r_u, r_u, x=1100, y=-5050)
    back_u = b.math("MULTIPLY", r_u, 1.0 / 0.6, x=1100, y=-5200, clamp=True)
    back_in = b.math("MULTIPLY", back_u, back_u, x=1300, y=-5200)
    # --- 1.29: a big tendril off her back: out of the goo once the edge is Back Emerge past its root, grown over Back
    # Grow (the whole tendril stretching out), up and out from her back (fanned out to the side the skeleton says),
    # lashing about with a wave running along it (bigger towards the tip) and sagging under its weight
    grow_b = b.math("MULTIPLY", b.map_range(age_a, gi.outputs["Back Emerge"], b.math(
        "ADD", gi.outputs["Back Emerge"], b.math("MAXIMUM", gi.outputs["Back Grow"], 1e-6, x=300, y=-5500), x=500,
        y=-5450), x=700, y=-5400, smooth=True), b.math("SUBTRACT", 1.0, back_in, x=700, y=-5550), x=900, y=-5450)
    u_b = b.math("DIVIDE", s, b.math("MAXIMUM", length, 1e-6, x=300, y=-5700), x=500, y=-5700, clamp=True)
    s_b = b.math("MULTIPLY", s, grow_b, x=1100, y=-5600)
    fan = b.named_attribute("mmdd_fan", "FLOAT", x=300, y=-5850)[0]
    me_b = _self_info(b, 300, -6100)
    up_w = b.vmath("NORMALIZE", _unrotate(b, me_b, (0.0, 0.0, 1.0), 500, -6100), x=700, y=-6100)
    out_b = b.vmath("NORMALIZE", na, x=500, y=-6250)
    side_b = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", up_w, out_b, x=700, y=-6250), x=900, y=-6250)
    aim_b = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("ADD", b.vmath("SCALE", out_b, scale=0.75, x=900, y=-6400),
                                                         b.vmath("SCALE", up_w, scale=0.8, x=900, y=-6550),
                                                         x=1100, y=-6450),
                                         b.vmath("SCALE", side_b, scale=b.math("MULTIPLY", fan, 0.6, x=900, y=-6700),
                                                 x=1100, y=-6650), x=1300, y=-6500), x=1500, y=-6500)
    across_b = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", aim_b, side_b, x=1500, y=-6650), x=1700, y=-6650)
    t_frame = clock  # (1.50: both waves run out from the root to the tip, as a whip's; they ran in from the tip)
    pace = b.math("MULTIPLY_ADD", rnd, 0.4, 0.8, x=500, y=-6900)
    lash1 = b.math("SINE", b.math("ADD", b.math("MULTIPLY", b.math("MULTIPLY", t_frame, 0.11, x=700, y=-6900), pace,
                                                x=900, y=-6900),
                                  b.math("MULTIPLY_ADD", u_b, -7.0, b.math("MULTIPLY", rnd, 6.2832, x=700, y=-7050),
                                         x=900, y=-7050), x=1100, y=-6950), x=1300, y=-6950)
    # (the lash out of her back's way only goes back: forwards it would sweep in front of her face)
    lash2 = b.math("MULTIPLY_ADD", b.math("COSINE", b.math("ADD", b.math("MULTIPLY", b.math(
        "MULTIPLY", t_frame, 0.085, x=700, y=-7200), pace, x=900, y=-7200), b.math(
        "MULTIPLY_ADD", u_b, -5.5, b.math("MULTIPLY", rnd, 10.7, x=700, y=-7350), x=900, y=-7350), x=1100, y=-7250),
        x=1300, y=-7250), 0.5, -0.5, x=1350, y=-7250)
    reach_b = b.math("MULTIPLY", b.math("MULTIPLY", length, grow_b, x=1300, y=-7450),
                     b.math("POWER", u_b, 1.6, x=1300, y=-7600), x=1500, y=-7500)
    lash_amp = b.math("MULTIPLY", reach_b, BACK_LASH, x=1700, y=-7500)
    me_down = b.vmath("SCALE", up_w, scale=-1.0, x=1700, y=-7650)
    sag_b = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", length, grow_b, x=1700, y=-7800),
                                      b.math("MULTIPLY", u_b, u_b, x=1700, y=-7950), x=1900, y=-7850), BACK_SAG,
                   x=2100, y=-7850)
    big_pos = b.vmath("ADD", b.vmath("ADD", b.vmath("ADD", pa, b.vmath("SCALE", aim_b, scale=s_b, x=1700, y=-6800),
                                                    x=1900, y=-6800),
                                     b.vmath("ADD", b.vmath("SCALE", side_b, scale=b.math("MULTIPLY", lash1, lash_amp,
                                                                                          x=1500, y=-7050),
                                                            x=1700, y=-7050),
                                             b.vmath("SCALE", across_b, scale=b.math("MULTIPLY", lash2, b.math(
                                                 "MULTIPLY", lash_amp, 0.8, x=1500, y=-7350), x=1700, y=-7300),
                                                     x=1900, y=-7300), x=2100, y=-7100), x=2300, y=-6900),
                      b.vmath("SCALE", me_down, scale=sag_b, x=2300, y=-7700), x=2500, y=-7000)
    # (1.30) inertia: the tips swing out the way the spring following her upper back lags (Back Lag), more towards
    # the tip, as much as the tendril has grown
    big_pos = b.vmath("ADD", big_pos, b.vmath("SCALE", gi.outputs["Back Lag"], scale=b.math(
        "MULTIPLY", b.math("POWER", u_b, 1.5, x=2300, y=-7900), grow_b, x=2500, y=-7900), x=2700, y=-7900),
        x=2900, y=-7000)
    flare = b.math("MULTIPLY_ADD", b.math("SUBTRACT", 1.0, b.math("DIVIDE", u_b, 0.12, x=1100, y=-8100), x=1300,
                                          y=-8100, clamp=True), 0.7, 1.0, x=1500, y=-8100)
    taper_b = b.math("POWER", b.math("MAXIMUM", b.math("MULTIPLY_ADD", u_b, -0.88, 1.0, x=1100, y=-8250), 0.05,
                                     x=1300, y=-8250), 0.9, x=1500, y=-8250)
    big_radius = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", b.math(
        "MULTIPLY", gi.outputs["Tendril Radius"], BACK_THICK, x=1500, y=-8400), taper_b, x=1700, y=-8300), flare,
        x=1900, y=-8200), b.math("MULTIPLY", pumped, b.math("MULTIPLY", grow_b, 4.0, x=1700, y=-8550, clamp=True),
                                  x=1900, y=-8500), x=2100, y=-8350)
    big_shown = b.compare("GREATER_THAN", grow_b, 0.005, x=2100, y=-8550)

    radius = b.switch("FLOAT", strand, tendril_radius, strand_radius, x=1300, y=-500)
    # (everything else snaps back with the coat)
    radius = b.switch("FLOAT", big, b.math("MULTIPLY", radius, b.math("SUBTRACT", 1.0, retracted, x=1300, y=-400),
                                           x=1400, y=-450), big_radius, x=1500, y=-450)
    shown = b.switch("BOOLEAN", strand, tendril_shown, strand_shown, x=1300, y=-700)
    shown = b.switch("BOOLEAN", big, b.boolean("AND", shown, b.compare("LESS_THAN", retracted, 0.999, x=1300, y=-650),
                                               x=1400, y=-650), big_shown, x=1500, y=-650)
    # Tendrils lie on the surface, mostly above it; webs lie under their middle.
    lift = b.math("MULTIPLY_ADD", radius, 0.7, rise, x=1300, y=-900)
    offset = b.switch("VECTOR", strand, b.vmath("SCALE", up, scale=lift, x=1500, y=-900), sag, x=1700, y=-800)
    offset = b.switch("VECTOR", web, offset, b.vmath("SCALE", up, scale=b.math("MULTIPLY", thick, 0.45, x=1500,
                                                                               y=-1100), x=1700, y=-1100),
                      x=1900, y=-900)
    placed = b.set_position(aged, position=b.switch("VECTOR", big, b.vmath("ADD", point, offset, x=1700, y=-600),
                                                    big_pos, x=1800, y=-600), x=1900, y=600)
    placed = b.store(placed, _VENOM_RADIUS, radius, x=2100, y=600)
    placed = b.store(placed, _VENOM_S, b.switch("FLOAT", big, b.switch("FLOAT", strand, s, b.math(
        "MULTIPLY", t, length, x=2000, y=300), x=2100, y=300), s_b, x=2150, y=300), x=2200, y=600)
    placed = b.delete(placed, b.boolean("NOT", shown, x=2100, y=400), "POINT", x=2300, y=600)
    placed = b.store(placed, _VENOM_RND, rnd, x=2350, y=700)  # (1.42: for the fibres' material)
    webs, placed = b.separate(placed, web, "POINT", x=2400, y=800)
    placed = _remove_attributes(b, placed, VENOM_ATTRS + (_VENOM_AGE,), 2500, 600)
    webs = _remove_attributes(b, webs, VENOM_ATTRS + (_VENOM_AGE, _VENOM_RADIUS), 2600, 1000)

    curve = b.node("GeometryNodeMeshToCurve", 2500, 200)
    b.feed(curve.inputs["Mesh"], placed)
    smooth = b.node("GeometryNodeCurveSplineType", 2700, 200, spline_type="CATMULL_ROM")
    b.feed(smooth.inputs["Curve"], curve.outputs["Curve"])
    res = b.node("GeometryNodeSetSplineResolution", 2900, 200)
    b.feed(res.inputs["Geometry"], smooth.outputs["Curve"])
    res.inputs["Resolution"].default_value = 3
    width = b.node("GeometryNodeSetCurveRadius", 3100, 200)
    b.feed(width.inputs["Curve"], res.outputs["Geometry"])
    b.feed(width.inputs["Radius"], b.named_attribute(_VENOM_RADIUS, "FLOAT", x=2900, y=0)[0])
    curves = width.outputs["Curve"]  # (the radius stays on the tubes for their material)
    profile = b.node("GeometryNodeCurvePrimitiveCircle", 3300, -100, mode="RADIUS")
    profile.inputs["Resolution"].default_value = 8
    profile.inputs["Radius"].default_value = 1.0
    ring = b.store(profile.outputs["Curve"], _VENOM_V, b.node("GeometryNodeSplineParameter", 3300, -300).outputs[
        "Factor"], x=3450, y=-100)
    tube = b.curve_to_mesh(curves, ring, x=3500, y=200)
    shade = b.node("GeometryNodeSetShadeSmooth", 3700, 200)
    b.feed(shade.inputs["Geometry"], b.join([tube, webs, drops], x=3600, y=400))
    mat = b.node("GeometryNodeSetMaterial", 3900, 200)
    b.feed(mat.inputs["Geometry"], shade.outputs["Geometry"])
    b.feed(mat.inputs["Material"], gi.outputs["Venom Material"])
    b.feed(go.inputs["Geometry"], mat.outputs["Geometry"])
    return ng


def _venom(b, gi, venom_group, mesh, x, y):
    """The symbiote's tendrils and strands on `mesh` (which carries ATTR_AGE) when Venom is on; lazily evaluated."""
    n = b.node("GeometryNodeGroup", x, y)
    n.node_tree = venom_group
    b.feed(n.inputs["Mesh"], mesh)
    for spec in VENOM_INPUTS[1:]:
        b.feed(n.inputs[spec[0]], gi.outputs[spec[0]])
    return b.switch("GEOMETRY", gi.outputs["Venom"], None, n.outputs["Geometry"], x=x + 200, y=y)


def _swell(b, gi, d, radius, x, y):
    """(1.38, swell.py) A new creature's points coming out of her: each from where the same part of her is (the point
    of the same index of the copy Swell Object) to its own place as the edge leaves it behind, within Swell Width
    (some sooner, some later: SWELL_LUMPS), a little past it and back (SWELL_PAST); all of them there once the mask
    has grown to Swell Done (the big moment: its face forms under the goo and shows as it should), the last Swell
    Width before it bringing the stragglers along. The geometry as it is when Swell Width is 0 or the copy does not
    match it."""
    geometry = gi.outputs["Geometry"]
    info = b.node("GeometryNodeObjectInfo", x, y, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Swell Object"])
    counts = []
    for k, geo in enumerate((info.outputs["Geometry"], geometry)):
        size = b.node("GeometryNodeAttributeDomainSize", x + 200, y - 200 * k, component="MESH")
        b.feed(size.inputs["Geometry"], geo)
        counts.append(size.outputs["Point Count"])
    width = gi.outputs["Swell Width"]
    ok = b.boolean("AND", b.compare("EQUAL", counts[0], counts[1], x=x + 400, y=y),
                   b.compare("GREATER_THAN", counts[0], 0.5, x=x + 400, y=y - 200), x=x + 600, y=y)
    ok = b.boolean("AND", ok, b.compare("GREATER_THAN", width, 0.0, x=x + 600, y=y - 200), x=x + 800, y=y)
    sample = b.node("GeometryNodeSampleIndex", x + 400, y - 500, data_type="FLOAT_VECTOR", domain="POINT")
    b.feed(sample.inputs["Geometry"], info.outputs["Geometry"])
    b.feed(_enabled(sample.inputs, "Value")[0], b.node("GeometryNodeInputPosition", x + 200, y - 600).outputs[0])
    b.feed(sample.inputs["Index"], b.node("GeometryNodeInputIndex", x + 200, y - 700).outputs[0])
    hers = _enabled(sample.outputs, "Value")[0]
    # each point's own width: a noise on its rest position (lumps swell sooner or later)
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=x, y=y - 900)
    lumps = b.node("ShaderNodeTexNoise", x + 400, y - 900, noise_dimensions="3D")
    b.feed(lumps.inputs["Vector"], b.switch("VECTOR", has_rest, b.node("GeometryNodeInputPosition", x, y - 1050)
                                            .outputs[0], rest, x=x + 200, y=y - 950))
    b.feed(lumps.inputs["Scale"], b.math("MULTIPLY", gi.outputs["Noise Scale"], SWELL_LUMPS[0], x=x + 200,
                                         y=y - 1150))
    lumps.inputs["Detail"].default_value = 1.0
    each = b.math("MULTIPLY", width, b.map_range(lumps.outputs[0], 0.3, 0.7, SWELL_LUMPS[1], SWELL_LUMPS[2],
                                                 x=x + 600, y=y - 900), x=x + 800, y=y - 900)
    s = b.math("DIVIDE", b.math("SUBTRACT", radius, d, x=x + 800, y=y - 1100),
               b.math("MAXIMUM", each, 1e-6, x=x + 1000, y=y - 950), x=x + 1200, y=y - 1000, clamp=True)
    # (all of them there by the big moment: the last Swell Width before it brings those still on their way along)
    full = gi.outputs["Swell Done"]
    s = b.math("MAXIMUM", s, b.map_range(radius, b.math("SUBTRACT", full, width, x=x + 1000, y=y - 1300), full,
                                         x=x + 1200, y=y - 1250), x=x + 1400, y=y - 1100)
    # slowly at first, a little past its place and back: s^2 (a - b s) (0 at s = 0, 1 at s = 1)
    ease = b.math("MULTIPLY", b.math("MULTIPLY", s, s, x=x + 1600, y=y - 1150),
                  b.math("MULTIPLY_ADD", s, -(2.0 + 4.0 * SWELL_PAST), 3.0 + 4.0 * SWELL_PAST, x=x + 1600, y=y - 1000),
                  x=x + 1800, y=y - 1050)
    # (1.42) turning back into her: from Swell Back over Swell Back Frames all of them go back to where the same part
    # of her is
    frame = b.switch("FLOAT", gi.outputs["Effect Clock"], b.node("GeometryNodeInputSceneTime", x + 1000, y - 1500)
                     .outputs["Frame"], gi.outputs["Effect Time"], x=x + 1200, y=y - 1500)
    back = b.map_range(frame, gi.outputs["Swell Back"], b.math("ADD", gi.outputs["Swell Back"], b.math(
        "MAXIMUM", gi.outputs["Swell Back Frames"], 1e-3, x=x + 1000, y=y - 1700), x=x + 1200, y=y - 1650),
        x=x + 1400, y=y - 1550, smooth=True)
    back = b.math("MULTIPLY", back, b.compare("GREATER_THAN", gi.outputs["Swell Back Frames"], 0.5, x=x + 1400,
                                              y=y - 1750), x=x + 1600, y=y - 1600)
    ease = b.math("MULTIPLY", ease, b.math("SUBTRACT", 1.0, back, x=x + 1800, y=y - 1450), x=x + 2000, y=y - 1300)
    own = b.node("GeometryNodeInputPosition", x + 1400, y - 700).outputs[0]
    place = b.vmath("ADD", hers, b.vmath("SCALE", b.vmath("SUBTRACT", own, hers, x=x + 1600, y=y - 700),
                                         scale=ease, x=x + 1800, y=y - 700), x=x + 2000, y=y - 600)
    # (those there already are left as they are: to the last bit, their normals too; not once it turns back)
    moving = b.boolean("AND", ok, b.boolean("OR", b.compare("LESS_THAN", s, 1.0, x=x + 1600, y=y - 1300),
                                            b.compare("GREATER_THAN", back, 0.0, x=x + 1800, y=y - 1750),
                                            x=x + 1900, y=y - 1300), x=x + 2000, y=y - 200)
    return b.set_position(geometry, selection=moving, position=place, x=x + 2200, y=y)


def _flesh(b, gi, geometry, d, radius, x, y):
    """(1.42, bones.py) The new outfit's flesh growing out over the bones: each point from its nearest bone point (its
    ATTR_BONE_POINT into the point cloud Bone Object leaves: where the bones are now) to its own place within Flesh
    Width behind the edge, slowly at first, a little past it and back (as the swell). The geometry as it is without a
    Bone Object, the attribute or a Flesh Width."""
    info = b.node("GeometryNodeObjectInfo", x, y, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Bone Object"])
    parts = b.node("GeometryNodeSeparateComponents", x + 200, y)
    b.feed(parts.inputs["Geometry"], info.outputs["Geometry"])
    cloud = parts.outputs["Point Cloud"]
    size = b.node("GeometryNodeAttributeDomainSize", x + 400, y, component="POINTCLOUD")
    b.feed(size.inputs["Geometry"], cloud)
    index, has_index = b.named_attribute(ATTR_BONE_POINT, "INT", x=x, y=y - 300)
    width = gi.outputs["Flesh Width"]
    ok = b.boolean("AND", b.boolean("AND", has_index, b.compare("GREATER_THAN", size.outputs["Point Count"], 0.5,
                                                                x=x + 600, y=y), x=x + 800, y=y),
                   b.compare("GREATER_THAN", width, 0.0, x=x + 600, y=y - 200), x=x + 1000, y=y)
    sample = b.node("GeometryNodeSampleIndex", x + 400, y - 500, data_type="FLOAT_VECTOR", domain="POINT")
    b.feed(sample.inputs["Geometry"], cloud)
    b.feed(_enabled(sample.inputs, "Value")[0], b.node("GeometryNodeInputPosition", x + 200, y - 600).outputs[0])
    b.feed(sample.inputs["Index"], index)
    bone = _enabled(sample.outputs, "Value")[0]
    s = b.math("DIVIDE", b.math("SUBTRACT", radius, d, x=x + 600, y=y - 800),
               b.math("MAXIMUM", width, 1e-6, x=x + 600, y=y - 950), x=x + 800, y=y - 850, clamp=True)
    ease = b.math("MULTIPLY", b.math("MULTIPLY", s, s, x=x + 1000, y=y - 900),
                  b.math("MULTIPLY_ADD", s, -(2.0 + 4.0 * SWELL_PAST), 3.0 + 4.0 * SWELL_PAST, x=x + 1000, y=y - 750),
                  x=x + 1200, y=y - 850)
    own = b.node("GeometryNodeInputPosition", x + 1000, y - 600).outputs[0]
    place = b.vmath("ADD", bone, b.vmath("SCALE", b.vmath("SUBTRACT", own, bone, x=x + 1200, y=y - 600), scale=ease,
                                         x=x + 1400, y=y - 600), x=x + 1600, y=y - 550)
    moving = b.boolean("AND", ok, b.compare("LESS_THAN", s, 1.0, x=x + 1200, y=y - 1050), x=x + 1600, y=y - 200)
    return b.set_position(geometry, selection=moving, position=place, x=x + 1800, y=y)


def _dots(b, gi, mesh, age, anchor, incoming, x, y):
    """(1.41) The outfit's faces as dots where the front passes: a share of them (Dot Chance), each from the middle of
    its face, in the face's own colour (ATTR_RGB, colors.py, carried along to the instances):

    * Splats: soft round dots (a square facing the camera, see-through towards its rim:
      materials.ensure_splat_material) swept up in a storm round the upright axis through the mask (Splat Motion 0),
      falling like rain (1) or bursting out (2) over Dot Flight of the front's way, fading as they go; the new outfit's
      come in along the same path backwards, big and blurred to small and sharp, and land as the front reaches them.
    * Blocks: toy bricks (a cube with a stud on top, Dot Size across) on a grid, tumbling down to the floor (the
      outfit's lowest point at rest) and bouncing; the new outfit's fall straight down into place.

    `mesh`: the faces that may go (the locked parts left out); `age`: the front's radius minus a point's distance, a
    field on it. Returns the instances (none when both are off)."""
    mask_info = b.node("GeometryNodeObjectInfo", x + 1600, y - 700, transform_space="RELATIVE")
    b.feed(mask_info.inputs["Object"], gi.outputs["Mask"])
    flight = gi.outputs["Dot Flight"]
    if incoming:  # (the new outfit's come from no further ahead than twice the radius: none at the very start)
        flight = b.math("MINIMUM", flight, b.math("MULTIPLY", b.math("MAXIMUM", b.vmath(
            "DOT_PRODUCT", mask_info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=x - 400, y=y - 100), 0.0, x=x - 200,
            y=y - 100), 2.0, x=x - 200, y=y - 250), x=x - 200, y=y - 200)
    flight = b.math("MAXIMUM", flight, 1e-4, x=x, y=y - 200)
    face_age = b.on_domain(age, "FACE", x=x, y=y - 400)
    way = b.math("MULTIPLY", face_age, -1.0 if incoming else 1.0, x=x + 200, y=y - 400)
    seed = b.on_domain(anchor, "FACE", "FLOAT_VECTOR", x=x, y=y - 600)
    rnd = b.white_noise(b.vmath("ADD", b.vmath("SCALE", seed, scale=9.17, x=x + 200, y=y - 600), (5.0, 1.0, 3.0),
                                x=x + 400, y=y - 600), x=x + 600, y=y - 600)[0]
    pick = b.boolean("AND", b.boolean("AND", b.compare("GREATER_THAN", way, 0.0, x=x + 400, y=y - 300),
                                      b.compare("LESS_THAN", way, flight, x=x + 400, y=y - 450), x=x + 600, y=y - 350),
                     b.compare("LESS_THAN", rnd, gi.outputs["Dot Chance"], x=x + 800, y=y - 600), x=x + 1000,
                     y=y - 400)
    src = b.store(mesh, ATTR_DOT_PICK, pick, "BOOLEAN", "FACE", x=x + 1000, y=y)
    src = b.store(src, ATTR_DOT, b.combine(0.0, rnd, b.math("DIVIDE", way, flight, x=x + 1000, y=y - 800, clamp=True),
                                           x=x + 1200, y=y - 700), "FLOAT_VECTOR", "FACE", x=x + 1200, y=y)
    to_points = b.node("GeometryNodeMeshToPoints", x + 1400, y, mode="FACES")
    b.feed(to_points.inputs["Mesh"], src)
    b.feed(to_points.inputs["Selection"], b.named_attribute(ATTR_DOT_PICK, "BOOLEAN", x=x + 1200, y=y - 200)[0])
    pts = _remove_attributes(b, to_points.outputs["Points"], (ATTR_DOT_PICK,), x + 1600, y)
    _a, prnd, t = b.split_xyz(b.named_attribute(ATTR_DOT, "FLOAT_VECTOR", x=x + 1600, y=y - 300)[0], x=x + 1800,
                              y=y - 300)
    # (the new outfit's come in along the last three quarters of the way the old outfit's go: not as wide a storm)
    way_t = b.math("MULTIPLY", t, 0.75, x=x + 1800, y=y - 450) if incoming else t
    p = b.node("GeometryNodeInputPosition", x + 1600, y - 500).outputs[0]
    centre = mask_info.outputs["Location"]
    rise = gi.outputs["Splat Rise"]
    size = gi.outputs["Dot Size"]
    m = b.math

    # --- splats: round the upright axis through the mask, up and out, spinning faster as they go
    rel = b.vmath("SUBTRACT", p, centre, x=x + 1800, y=y - 600)
    rx, ry, rz = b.split_xyz(rel, x=x + 2000, y=y - 600)
    r0 = b.vmath("LENGTH", b.combine(rx, ry, 0.0, x=x + 2200, y=y - 600), x=x + 2400, y=y - 600)
    th = m("ADD", m("ARCTAN2", ry, rx, x=x + 2200, y=y - 800),
           m("MULTIPLY", m("MULTIPLY", gi.outputs["Splat Spin"], m("MULTIPLY", way_t, m("ADD", way_t, 0.5, x=x + 2000,
                                                                                    y=y - 1000),
                                                                  x=x + 2200, y=y - 1000), x=x + 2400, y=y - 1000),
             m("MULTIPLY_ADD", prnd, 0.6, 0.7, x=x + 2400, y=y - 1150), x=x + 2600, y=y - 1000), x=x + 2800, y=y - 900)
    # (each dot a little further out than the next, at random: the bands break up into a cloud)
    jitter = m("FRACT", m("MULTIPLY", prnd, 7.31, x=x + 2400, y=y - 900), x=x + 2600, y=y - 900)
    r = m("ADD", m("MULTIPLY", r0, m("MULTIPLY_ADD", way_t, 1.2, 1.0, x=x + 2600, y=y - 600), x=x + 2800, y=y - 600),
          m("MULTIPLY", rise, m("MULTIPLY", way_t, m("MULTIPLY_ADD", jitter, 0.3, 0.06, x=x + 2600, y=y - 850),
                                x=x + 2600, y=y - 750), x=x + 2800, y=y - 750), x=x + 3000, y=y - 650)
    z = m("ADD", rz, m("MULTIPLY", m("MULTIPLY", rise, m("POWER", way_t, 1.5, x=x + 2600, y=y - 1300), x=x + 2800,
                                     y=y - 1300), m("MULTIPLY_ADD", prnd, 0.8, 0.6, x=x + 2800, y=y - 1450), x=x + 3000,
                     y=y - 1350), x=x + 3200, y=y - 1300)
    tornado = b.vmath("ADD", centre, b.combine(m("MULTIPLY", r, m("COSINE", th, x=x + 3000, y=y - 850), x=x + 3200,
                                                 y=y - 800),
                                               m("MULTIPLY", r, m("SINE", th, x=x + 3000, y=y - 1000), x=x + 3200,
                                                 y=y - 950), z, x=x + 3400, y=y - 900), x=x + 3600, y=y - 800)
    rain = b.vmath("ADD", p, b.combine(0.0, 0.0, m("MULTIPLY", m("MULTIPLY", rise, -1.0, x=x + 2800, y=y - 1600),
                                                   m("MULTIPLY", m("MULTIPLY", way_t, way_t, x=x + 2800, y=y - 1750),
                                                     m("ADD", prnd, 0.5, x=x + 2800, y=y - 1900), x=x + 3000,
                                                     y=y - 1800), x=x + 3200, y=y - 1700), x=x + 3400, y=y - 1650),
                   x=x + 3600, y=y - 1600)
    out_t = m("SUBTRACT", 1.0, m("POWER", m("SUBTRACT", 1.0, way_t, x=x + 2800, y=y - 2100), 2.0, x=x + 3000,
                                 y=y - 2100),
              x=x + 3200, y=y - 2100)
    burst = b.vmath("ADD", b.vmath("ADD", p, b.vmath("SCALE", b.vmath("NORMALIZE", rel, x=x + 3000, y=y - 2300),
                                                     scale=m("MULTIPLY", rise, m("MULTIPLY", out_t, 0.8, x=x + 3200,
                                                                                 y=y - 2450), x=x + 3400, y=y - 2400),
                                                     x=x + 3600, y=y - 2300), x=x + 3800, y=y - 2200),
                    b.combine(0.0, 0.0, m("MULTIPLY", rise, m("MULTIPLY", m("MULTIPLY", way_t, way_t, x=x + 3200,
                                                                            y=y - 2600),
                                                              -0.25, x=x + 3400, y=y - 2600), x=x + 3600, y=y - 2600),
                              x=x + 3800, y=y - 2600), x=x + 4000, y=y - 2300)
    motion = gi.outputs["Splat Motion"]
    flown = b.switch("VECTOR", b.compare("EQUAL", motion, 1.0, x=x + 3800, y=y - 1500),
                     b.switch("VECTOR", b.compare("EQUAL", motion, 2.0, x=x + 3800, y=y - 1100), tornado, burst,
                              x=x + 4000, y=y - 1000), rain, x=x + 4200, y=y - 1200)
    splat_pts = b.set_position(pts, position=flown, x=x + 4400, y=y)
    if incoming:  # (in from nothing as they come out of the storm)
        show = b.map_range(t, 1.0, 0.35, x=x + 4200, y=y - 300, smooth=True)
    else:  # (at once as it breaks off, fading in the second half of its flight)
        show = m("MINIMUM", b.map_range(t, 0.0, 0.04, x=x + 4000, y=y - 300),
                 m("SUBTRACT", 1.0, b.map_range(t, 0.5, 1.0, x=x + 4000, y=y - 450, smooth=True), x=x + 4200,
                   y=y - 450), x=x + 4400, y=y - 350)
    splat_pts = b.store(splat_pts, ATTR_DOT, b.combine(show, prnd, t, x=x + 4600, y=y - 300), "FLOAT_VECTOR",
                        x=x + 4600, y=y)
    cam = b.node("GeometryNodeObjectInfo", x + 4400, y - 700, transform_space="RELATIVE")
    b.feed(cam.inputs["Object"], gi.outputs["Dot Camera"])
    has_cam = b.compare("GREATER_THAN", b.vmath("LENGTH", cam.outputs["Scale"], x=x + 4600, y=y - 850), 0.0,
                        x=x + 4800, y=y - 850)
    toward = b.switch("VECTOR", has_cam, (0.0, -1.0, 0.0),
                      b.vmath("SUBTRACT", cam.outputs["Location"], b.node("GeometryNodeInputPosition", x + 4600,
                                                                          y - 1000).outputs[0], x=x + 4800, y=y - 1000),
                      x=x + 5000, y=y - 900)
    facing = b.node("FunctionNodeAlignEulerToVector", x + 5200, y - 900, axis="Z")
    b.feed(facing.inputs["Vector"], toward)
    quad = b.node("GeometryNodeMeshGrid", x + 4600, y - 1300)
    quad.inputs["Size X"].default_value = 2.0
    quad.inputs["Size Y"].default_value = 2.0
    quad.inputs["Vertices X"].default_value = 2
    quad.inputs["Vertices Y"].default_value = 2
    quad_uv = b.store(quad.outputs["Mesh"], ATTR_DOT_UV, b.node("GeometryNodeInputPosition", x + 4600, y - 1500)
                      .outputs[0], "FLOAT_VECTOR", x=x + 4800, y=y - 1300)
    quad_mat = b.node("GeometryNodeSetMaterial", x + 5000, y - 1300)
    b.feed(quad_mat.inputs["Geometry"], quad_uv)
    b.feed(quad_mat.inputs["Material"], gi.outputs["Splat Material"])
    splat_size = m("MULTIPLY", m("MULTIPLY", size, m("MULTIPLY_ADD", prnd, 0.6, 0.7, x=x + 5000, y=y - 1600),
                                 x=x + 5200, y=y - 1600), m("MULTIPLY_ADD", t, 0.5, 1.0, x=x + 5200, y=y - 1750),
                   x=x + 5400, y=y - 1650)
    splats = b.node("GeometryNodeInstanceOnPoints", x + 5600, y)
    b.feed(splats.inputs["Points"], splat_pts)
    b.feed(splats.inputs["Instance"], quad_mat.outputs["Geometry"])
    b.feed(splats.inputs["Rotation"], facing.outputs["Rotation"])
    b.feed(splats.inputs["Scale"], splat_size)

    # --- blocks: on a grid of Dot Size; tumbling down to the floor and bouncing (the new outfit's: straight down
    # into place from Splat Rise above)
    cell = m("MAXIMUM", size, 1e-4, x=x + 1800, y=y - 3000)
    cells = b.combine(cell, cell, cell, x=x + 2000, y=y - 3000)
    snapped = b.vmath("MULTIPLY", b.vmath("ADD", b.vmath("FLOOR", b.vmath("DIVIDE", p, cells, x=x + 2200, y=y - 3000),
                                                        x=x + 2400, y=y - 3000), (0.5, 0.5, 0.5), x=x + 2600,
                                          y=y - 3000), cells, x=x + 2800, y=y - 3000)
    sx, sy, sz = b.split_xyz(snapped, x=x + 3000, y=y - 3000)
    stat = b.node("GeometryNodeAttributeStatistic", x + 2200, y - 3400, data_type="FLOAT", domain="POINT")
    b.feed(stat.inputs["Geometry"], mesh)
    b.feed(_enabled(stat.inputs, "Attribute")[0], b.split_xyz(anchor, x=x + 2000, y=y - 3500)[2])
    floor = m("ADD", stat.outputs["Min"], m("MULTIPLY", cell, 0.5, x=x + 2400, y=y - 3600), x=x + 2600, y=y - 3500)
    if incoming:
        drop = m("MULTIPLY", m("MULTIPLY", rise, m("MULTIPLY", t, t, x=x + 3200, y=y - 3300), x=x + 3400, y=y - 3300),
                 m("MULTIPLY_ADD", prnd, 0.4, 0.8, x=x + 3400, y=y - 3450), x=x + 3600, y=y - 3350)
        block_pos = b.combine(sx, sy, m("ADD", sz, drop, x=x + 3800, y=y - 3300), x=x + 4000, y=y - 3100)
        tumble = (0.0, 0.0, 0.0)
        block_scale = m("MULTIPLY", cell, b.map_range(t, 1.0, 0.92, x=x + 4000, y=y - 3600), x=x + 4200, y=y - 3600)
    else:
        g = m("MULTIPLY", m("ABSOLUTE", rise, x=x + 3200, y=y - 3700), 3.0, x=x + 3400, y=y - 3700)
        h0 = m("MAXIMUM", m("SUBTRACT", sz, floor, x=x + 3200, y=y - 3850), 0.0, x=x + 3400, y=y - 3850)
        t_hit = m("SQRT", m("DIVIDE", h0, m("MAXIMUM", g, 1e-6, x=x + 3400, y=y - 4000), x=x + 3600, y=y - 3900),
                  x=x + 3800, y=y - 3900)
        falling = m("SUBTRACT", sz, m("MULTIPLY", g, m("MULTIPLY", t, t, x=x + 3600, y=y - 3600), x=x + 3800,
                                      y=y - 3650), x=x + 4000, y=y - 3600)
        after = m("MAXIMUM", m("SUBTRACT", t, t_hit, x=x + 4000, y=y - 3900), 0.0, x=x + 4200, y=y - 3900)
        bounce = m("MULTIPLY", m("MULTIPLY", m("ABSOLUTE", m("SINE", m("MULTIPLY", after, math.pi / 0.22, x=x + 4400,
                                                                       y=y - 4100), x=x + 4600, y=y - 4100),
                                               x=x + 4800, y=y - 4100), m("MULTIPLY", h0, 0.3, x=x + 4800, y=y - 4250),
                                 x=x + 5000, y=y - 4150),
                   m("EXPONENT", m("MULTIPLY", after, -5.0, x=x + 4800, y=y - 4400), x=x + 5000, y=y - 4400),
                   x=x + 5200, y=y - 4250)
        landed = b.compare("GREATER_THAN", t, t_hit, x=x + 4400, y=y - 3800)
        bz = b.switch("FLOAT", landed, falling, m("ADD", floor, bounce, x=x + 5200, y=y - 3950), x=x + 5400,
                      y=y - 3800)
        spread = m("MULTIPLY", m("MULTIPLY", rise, 0.4, x=x + 4400, y=y - 4600), t, x=x + 4600, y=y - 4600)
        sway_x = m("MULTIPLY", m("SUBTRACT", m("FRACT", m("MULTIPLY", prnd, 7.13, x=x + 4600, y=y - 4750),
                                               x=x + 4800, y=y - 4750), 0.5, x=x + 5000, y=y - 4750), spread,
                   x=x + 5200, y=y - 4700)
        sway_y = m("MULTIPLY", m("SUBTRACT", m("FRACT", m("MULTIPLY", prnd, 3.91, x=x + 4600, y=y - 4900),
                                               x=x + 4800, y=y - 4900), 0.5, x=x + 5000, y=y - 4900), spread,
                   x=x + 5200, y=y - 4850)
        block_pos = b.combine(m("ADD", sx, sway_x, x=x + 5400, y=y - 4700), m("ADD", sy, sway_y, x=x + 5400,
                                                                               y=y - 4850), bz, x=x + 5600, y=y - 4300)
        turn = m("MULTIPLY", m("MINIMUM", t, t_hit, x=x + 5400, y=y - 5000), 9.0, x=x + 5600, y=y - 5000)
        tumble = b.combine(m("MULTIPLY", turn, prnd, x=x + 5800, y=y - 5000),
                           m("MULTIPLY", turn, m("SUBTRACT", 1.0, prnd, x=x + 5800, y=y - 5150), x=x + 6000,
                             y=y - 5100), 0.0, x=x + 6200, y=y - 5000)
        block_scale = m("MULTIPLY", cell, m("SUBTRACT", 1.0, b.map_range(t, 0.85, 1.0, x=x + 5800, y=y - 5300),
                                            x=x + 6000, y=y - 5300), x=x + 6200, y=y - 5300)
    block_pts = b.set_position(pts, position=block_pos, x=x + 6400, y=y - 3000)
    merged = b.node("GeometryNodeMergeByDistance", x + 6600, y - 3000)
    b.feed(merged.inputs["Geometry"], block_pts)
    b.feed(merged.inputs["Distance"], m("MULTIPLY", cell, 0.45, x=x + 6400, y=y - 3200))
    cube = b.node("GeometryNodeMeshCube", x + 6200, y - 3500)
    b.feed(cube.inputs["Size"], (0.92, 0.92, 0.92))
    stud = b.node("GeometryNodeMeshCylinder", x + 6200, y - 3800)
    stud.inputs["Vertices"].default_value = 12
    stud.inputs["Radius"].default_value = 0.28
    stud.inputs["Depth"].default_value = 0.14
    stud_up = b.node("GeometryNodeTransform", x + 6400, y - 3800)
    b.feed(stud_up.inputs["Geometry"], stud.outputs["Mesh"])
    b.feed(stud_up.inputs["Translation"], (0.0, 0.0, 0.53))
    brick = b.node("GeometryNodeSetMaterial", x + 6800, y - 3600)
    b.feed(brick.inputs["Geometry"], b.join([cube.outputs["Mesh"], stud_up.outputs["Geometry"]], x=x + 6600,
                                            y=y - 3600))
    b.feed(brick.inputs["Material"], gi.outputs["Block Material"])
    blocks = b.node("GeometryNodeInstanceOnPoints", x + 7000, y - 3000)
    b.feed(blocks.inputs["Points"], merged.outputs["Geometry"])
    b.feed(blocks.inputs["Instance"], brick.outputs["Geometry"])
    b.feed(blocks.inputs["Rotation"], tumble)
    b.feed(blocks.inputs["Scale"], block_scale)
    return b.join([b.switch("GEOMETRY", gi.outputs["Splats"], None, splats.outputs["Instances"], x=x + 7200, y=y),
                   b.switch("GEOMETRY", gi.outputs["Blocks"], None, blocks.outputs["Instances"], x=x + 7200,
                            y=y - 3000)], x=x + 7400, y=y)


def build_target_group(field_group, venom_group):
    """Modifier for the NEW outfit: reveal inside the sphere + glowing hex wire at the edge."""
    ng = _new_group(TARGET_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in TARGET_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")

    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -1600, 0)
    go = b.node("NodeGroupOutput", 2200, 0)

    field = _field_node(b, field_group, gi, -1300, -300)
    d, radius, beat = field["Distance"], field["Radius"], field["Beat"]
    # (1.38) a new creature swells out of her: all below takes its points where they are on their way
    source = _swell(b, gi, d, radius, -4600, 2600)
    source = _flesh(b, gi, source, d, radius, -4600, 4800)  # (1.42: the flesh growing out over the bones)

    sub = b.node("GeometryNodeSubdivideMesh", -1300, 300)
    b.feed(sub.inputs["Mesh"], source)
    b.feed(sub.inputs["Level"], gi.outputs["Subdivide"])

    # Parts locked to the old model (face, hair ...) never come from the new one.
    lock = b.named_attribute(ATTR_LOCK, "BOOLEAN", x=-1300, y=500)[0]
    geo = b.delete(sub.outputs["Mesh"], lock, "FACE", x=-1000, y=300)
    # The object's own rotation (world directions) and, with leave behind, the motion it was recorded with.
    me = _self_info(b, -1300, -5000)
    space, has_space = _launch_space(b, gi, -1300, -5300)

    # --- Suit: 0 keep / 1 delete, then push the edge out along the normals.
    # With the hologram on, the new outfit already shows this far ahead of the edge (growing in from
    # nothing, so it is not there at radius 0).
    holo_width = b.math("MINIMUM", gi.outputs["Hologram Width"],
                        b.math("MULTIPLY", b.math("MAXIMUM", radius, 0.0, x=-1000, y=-550), 2.0, x=-850, y=-550),
                        x=-700, y=-500)
    holo_width = b.switch("FLOAT", gi.outputs["Hologram"], 0.0, holo_width, x=-550, y=-500)
    # ... and as a line drawing with line art
    sketch_width = b.math("MINIMUM", gi.outputs["Sketch Width"],
                          b.math("MULTIPLY", b.math("MAXIMUM", radius, 0.0, x=-1000, y=-750), 2.0, x=-850, y=-750),
                          x=-700, y=-700)
    line_art = b.compare("EQUAL", gi.outputs["Paint Style"], 1.0, x=-700, y=-850)
    sketch_width = b.switch("FLOAT", line_art, 0.0, sketch_width, x=-550, y=-700)
    front = b.math("ADD", radius, b.math("MAXIMUM", holo_width, sketch_width, x=-450, y=-600), x=-400, y=-500)
    shown = b.compare("LESS_EQUAL", d, front, x=-700, y=150)
    # (1.43) a new model dropping from the sky: all of it from frame Whole From on, whatever the edge
    w_frame = b.switch("FLOAT", gi.outputs["Effect Clock"], b.node("GeometryNodeInputSceneTime", -1100, 900)
                       .outputs["Frame"], gi.outputs["Effect Time"], x=-900, y=900)
    shown = b.switch("BOOLEAN", b.compare("LESS_THAN", gi.outputs["Whole From"], 1e8, x=-900, y=750), shown,
                     b.compare("GREATER_EQUAL", w_frame, gi.outputs["Whole From"], x=-900, y=600), x=-750, y=300)
    # Under an opaque shell of the old outfit that goes all at once (stone, gold, silk ...) the new outfit waits for
    # that moment instead of showing through it as it grows (Hold Until: 0 = no waiting).
    shown = b.boolean("AND", shown, b.compare("GREATER_EQUAL", radius, gi.outputs["Hold Until"], x=-700, y=300),
                      x=-650, y=200)
    # Reactor (Mark 50): the patch of the suit around the start point(s) is there first, glowing and pulsing, and the
    # suit flows out of it. Its glow fades once the wave is a few patch sizes on.
    reactor_stat = b.node("GeometryNodeAttributeStatistic", -1300, 1800, data_type="FLOAT", domain="POINT")
    b.feed(reactor_stat.inputs["Geometry"], geo)
    b.feed(_enabled(reactor_stat.inputs, "Attribute")[0], field["Path"])
    core = b.boolean("AND", gi.outputs["Reactor"], b.compare("LESS_THAN", b.math("SUBTRACT", field["Path"],
                                                                                 reactor_stat.outputs["Min"], x=-1100,
                                                                                 y=1800),
                                                             gi.outputs["Reactor Size"], x=-900, y=1800), x=-700,
                     y=1800)
    core = b.boolean("AND", core, b.compare("GREATER_THAN", radius, 0.0, x=-900, y=1650), x=-700, y=1650)
    shown = b.boolean("OR", shown, core, x=-600, y=250)
    reactor_frame = b.node("GeometryNodeInputSceneTime", -1300, 1500).outputs["Frame"]
    throb = b.math("MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY", reactor_frame, 0.8, x=-1100, y=1500), x=-900,
                                          y=1500), 0.45, 0.55, x=-700, y=1500)
    reactor_on = b.math("MULTIPLY", b.map_range(radius, 0.0, b.math("MULTIPLY", gi.outputs["Reactor Size"], 0.15,
                                                                    x=-1100, y=1350), x=-900, y=1350, smooth=True),
                        b.map_range(radius, b.math("MULTIPLY", gi.outputs["Reactor Size"], 4.0, x=-1100, y=1200),
                                    b.math("MULTIPLY", gi.outputs["Reactor Size"], 8.0, x=-1100, y=1050), 1.0, 0.0,
                                    x=-900, y=1150, smooth=True), x=-700, y=1300)
    reactor_glow = b.switch("FLOAT", core, 0.0, b.math("POWER", b.math("MULTIPLY", throb, reactor_on, x=-500, y=1400),
                                                       0.125, x=-300, y=1400), x=-100, y=1400)
    # Glitching slices show whichever outfit the dice picked.
    shown = b.switch("BOOLEAN", field["Glitching"], shown, field["New Side"], x=-550, y=150)
    suit = b.delete(geo, b.boolean("NOT", shown, x=-450, y=150), "POINT", x=-450, y=350)
    edge_start = b.math("SUBTRACT", radius, gi.outputs["Edge Width"], x=-700, y=-50)
    edge = b.map_range(d, edge_start, radius, x=-450, y=-50)
    grad = b.map_range(edge, 0.0, 1.0, x=-450, y=-200, smooth=True)
    normal = b.node("GeometryNodeInputNormal", -450, -350).outputs[0]
    push = b.vmath("SCALE", normal, scale=b.math("MULTIPLY", grad, gi.outputs["Edge Push"], x=-250, y=-150),
                   x=-50, y=-150)
    push = b.vmath("ADD", push, field["Glitch Offset"], x=50, y=-250)
    suit = b.set_position(suit, push, x=150, y=350)
    # Linear 0..1 towards the boundary; materials turn it into a thin glowing rim. Nothing glows ahead of
    # the edge (hologram) except the glitch flashes.
    rim = b.switch("FLOAT", b.compare("GREATER_THAN", d, radius, x=150, y=-50), edge, 0.0, x=300, y=-50)
    rim = b.switch("FLOAT", gi.outputs["Edge Glow"], 0.0, rim, x=450, y=-50)
    rim = b.math("MAXIMUM", rim, field["Flash"], x=600, y=-50)
    rim = b.math("MAXIMUM", rim, reactor_glow, x=650, y=50)
    # Finale: once the outfit is complete all of it flashes (quick rise, slow fade). finale_t runs 0 -> 1
    # while the mask grows from Finale Start over Finale Length. Stored as flash^(1/8) like the silhouette.
    finale_t = b.math("DIVIDE", b.math("SUBTRACT", radius, gi.outputs["Finale Start"], x=-700, y=-1900),
                      b.math("MAXIMUM", gi.outputs["Finale Length"], 1e-4, x=-700, y=-2050), x=-500, y=-1950)
    attack = b.math("DIVIDE", finale_t, 0.1, x=-300, y=-1900, clamp=True)
    decay = b.math("POWER", b.math("SUBTRACT", 1.0, finale_t, x=-300, y=-2050, clamp=True), 2.0, x=-100, y=-2050)
    pulse = b.math("MULTIPLY", attack, decay, x=100, y=-1950)
    # ... and on the beat it flashes again, less as the finale goes on
    again = b.math("MULTIPLY", b.math("MULTIPLY", beat, 0.8, x=-100, y=-1750), decay, x=100, y=-1750)
    again = b.switch("FLOAT", b.compare("GREATER_THAN", finale_t, 0.0, x=100, y=-1600), 0.0, again, x=300, y=-1700)
    pulse = b.math("MAXIMUM", pulse, again, x=300, y=-1900)
    # ... or a band of light runs out from the start point along the wave's own path (the clean distance, no
    # edge noise) and has crossed the whole outfit after SWEEP_SHARE of the finale.
    sweep_span = b.math("ADD", gi.outputs["Finale Start"], gi.outputs["Sweep Width"], x=-700, y=-2250)
    front = b.math("MULTIPLY", b.math("DIVIDE", finale_t, SWEEP_SHARE, x=-500, y=-2200), sweep_span,
                   x=-300, y=-2250)
    off_band = b.math("ABSOLUTE", b.math("SUBTRACT", field["Path"], front, x=-100, y=-2250), x=100, y=-2250)
    band = b.map_range(off_band, 0.0, b.math("MAXIMUM", gi.outputs["Sweep Width"], 1e-4, x=100, y=-2400), 1.0, 0.0,
                       x=300, y=-2250, smooth=True)
    band = b.math("MULTIPLY", band, b.math("DIVIDE", finale_t, 0.03, x=300, y=-2450, clamp=True), x=500, y=-2300)
    band = b.math("MULTIPLY", band, b.math("ADD", beat, 1.0, x=500, y=-2450), x=600, y=-2350)  # brighter on a beat
    flash = b.math("MULTIPLY", b.switch("FLOAT", gi.outputs["Finale Sweep"], pulse, band, x=500, y=-2050),
                   gi.outputs["Finale Glow"], x=700, y=-2000)
    flash = b.switch("FLOAT", gi.outputs["Finale"], 0.0, b.math("POWER", flash, 0.125, x=900, y=-2000),
                     x=1100, y=-2000)
    rim = b.math("MAXIMUM", rim, flash, x=750, y=-50)
    # Dark undersuit (Mark 50 style): within Undersuit Width behind the edge the new outfit still shows as a dark
    # undersuit (materials draw it from disperse_layer), its final look forms behind that along a second glowing seam.
    layer_front = b.math("SUBTRACT", radius, gi.outputs["Undersuit Width"], x=-700, y=-2700)
    soft = b.math("MAXIMUM", b.math("MINIMUM", b.math("MULTIPLY", gi.outputs["Undersuit Width"], 0.3, x=-900, y=-2850),
                                    gi.outputs["Undersuit Soft"], x=-700, y=-2850), 1e-4, x=-500, y=-2850)
    under = b.map_range(d, layer_front, b.math("ADD", layer_front, soft, x=-300, y=-2800), x=-100, y=-2750,
                        smooth=True)
    under = b.switch("FLOAT", gi.outputs["Undersuit"], 0.0, under, x=100, y=-2750)
    # nothing ahead of the edge (the hologram shows there)
    suit_layer = b.switch("FLOAT", b.compare("GREATER_THAN", d, radius, x=100, y=-2900), under, 0.0, x=300, y=-2800)
    seam = b.map_range(d, b.math("SUBTRACT", layer_front, gi.outputs["Edge Width"], x=-300, y=-3000), layer_front,
                       x=-100, y=-3000)
    seam = b.switch("FLOAT", b.compare("GREATER_THAN", d, layer_front, x=-100, y=-3150), seam, 0.0, x=100, y=-3050)
    seam_on = b.boolean("AND", gi.outputs["Undersuit"], gi.outputs["Edge Glow"], x=100, y=-3200)
    rim = b.math("MAXIMUM", rim, b.switch("FLOAT", seam_on, 0.0, seam, x=300, y=-3050), x=850, y=-50)
    # on a beat of the music the rim flares (2.5 times as bright once the material raises it to the 8th power)
    rim = b.math("MULTIPLY", rim, b.math("MULTIPLY_ADD", beat, 0.12, 1.0, x=850, y=-250), x=1000, y=-100)
    suit = b.store(suit, ATTR_EDGE, rim, x=400, y=350)
    # 0 at the edge .. 1 at the front of the hologram (materials draw a scan ring there).
    holo = b.math("DIVIDE", b.math("SUBTRACT", d, radius, x=150, y=-650),
                  b.math("MAXIMUM", holo_width, 1e-4, x=150, y=-800), x=350, y=-700, clamp=True)
    holo = b.switch("FLOAT", gi.outputs["Hologram"], 0.0, holo, x=550, y=-700)
    suit = b.store(suit, ATTR_HOLO, holo, x=600, y=350)
    suit = b.switch("GEOMETRY", gi.outputs["Undersuit"], suit, b.store(suit, ATTR_LAYER, suit_layer, x=700, y=500),
                    x=800, y=350)
    # Symbiote goo: the edge bulges out in lumps and the goo coat (the undersuit) stands a little proud of the suit.
    goo_rest, goo_has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-100, y=-3700)
    lumps = b.node("ShaderNodeTexNoise", 300, -3700, noise_dimensions="3D")
    b.feed(lumps.inputs["Vector"], b.switch("VECTOR", goo_has_rest,
                                            b.node("GeometryNodeInputPosition", -100, -3850).outputs[0], goo_rest,
                                            x=100, y=-3750))
    b.feed(lumps.inputs["Scale"], b.math("MULTIPLY", gi.outputs["Noise Scale"], 4.0, x=100, y=-3900))
    lumps.inputs["Detail"].default_value = 1.0
    lumpy = b.map_range(lumps.outputs[0], 0.3, 0.7, 0.2, 2.2, x=500, y=-3700)
    swell = b.math("ADD", b.math("MULTIPLY", grad, b.math("SUBTRACT", lumpy, 1.0, x=700, y=-3700), x=900, y=-3650),
                   b.math("MULTIPLY", suit_layer, 0.4, x=700, y=-3850), x=1100, y=-3700)
    goo = b.set_position(suit, b.vmath("SCALE", normal, scale=b.math("MULTIPLY", swell, gi.outputs["Edge Push"],
                                                                     x=1300, y=-3700), x=1500, y=-3600),
                         x=1000, y=500)
    suit = b.switch("GEOMETRY", gi.outputs["Goo"], suit, goo, x=1100, y=350)
    # (1.31) the ridge of goo at the edge it snaps back from (RIDGE_INPUTS), along the normal, as soon as it starts
    r_frame = b.switch("FLOAT", gi.outputs["Effect Clock"], b.node("GeometryNodeInputSceneTime", 300, -4300).outputs[
        "Frame"], gi.outputs["Effect Time"], x=500, y=-4300)
    r_u = b.math("DIVIDE", b.math("SUBTRACT", r_frame, gi.outputs["Retract At"], x=700, y=-4250),
                 b.math("MAXIMUM", gi.outputs["Retract Frames"], 1e-3, x=700, y=-4400), x=900, y=-4300, clamp=True)
    r_ball = b.math("MULTIPLY", gi.outputs["Retract Reach"], b.math("SUBTRACT", 1.0, b.math(
        "MULTIPLY", r_u, r_u, x=1100, y=-4300), x=1300, y=-4300), x=1500, y=-4250)
    r_w = b.math("MAXIMUM", gi.outputs["Retract Width"], 1e-5, x=1300, y=-4450)
    r_far = b.vmath("DISTANCE", b.switch("VECTOR", goo_has_rest, b.node("GeometryNodeInputPosition", 900, -4600)
                                         .outputs[0], goo_rest, x=1100, y=-4600), gi.outputs["Retract Centre"],
                    x=1300, y=-4600)
    r_edges = [b.math("MULTIPLY_ADD", r_w, -k, r_ball, x=1500, y=-4400 - 100 * i) for i, k in enumerate(RIDGE_SHAPE)]
    r_rise = b.map_range(r_far, r_edges[0], r_edges[1], x=1700, y=-4450, smooth=True)
    r_fall = b.map_range(r_far, r_edges[1], r_edges[2], x=1700, y=-4600, smooth=True)
    r_hump = b.math("MULTIPLY", b.math("MULTIPLY", r_rise, b.math("SUBTRACT", 1.0, r_fall, x=1900, y=-4600),
                                       x=2100, y=-4500), b.map_range(r_u, 0.0, 0.08, x=1900, y=-4300), x=2300,
                    y=-4400)
    ridged = b.set_position(suit, b.vmath("SCALE", normal, scale=b.math("MULTIPLY", r_hump, gi.outputs[
        "Retract Ridge"], x=2500, y=-4400), x=2700, y=-4400), x=1200, y=500)
    suit = b.switch("GEOMETRY", b.compare("GREATER_THAN", gi.outputs["Retract Ridge"], 0.0, x=1100, y=650), suit,
                    ridged, x=1300, y=350)
    # (1.32) drops of goo flung off that edge: points spread over the coat, each set free the frame the edge passes it
    # (where the ball's radius reaches its rest distance from the centre), flying out from the centre and off the
    # surface, falling, shrinking away; only from the edge setting off until the last drop is gone
    d_life = b.math("MAXIMUM", b.math("MULTIPLY", gi.outputs["Retract Frames"], DROP_LIFE, x=700, y=-4900), 1e-3,
                    x=900, y=-4900)
    d_window = b.boolean("AND", b.compare("GREATER_THAN", r_frame, gi.outputs["Retract At"], x=900, y=-5000),
                         b.compare("LESS_THAN", r_frame, b.math("ADD", b.math(
                             "ADD", gi.outputs["Retract At"], gi.outputs["Retract Frames"], x=700, y=-5150), d_life,
                             x=900, y=-5150), x=1100, y=-5100), x=1300, y=-5050)
    d_on = b.boolean("AND", b.boolean("AND", b.compare("GREATER_THAN", gi.outputs["Retract Drops"], 0.0, x=1100,
                                                       y=-5250),
                                      b.compare("GREATER_THAN", gi.outputs["Retract Frames"], 0.5, x=1100,
                                                y=-5350), x=1300, y=-5300), d_window, x=1500, y=-5150)
    d_spread = b.node("GeometryNodeDistributePointsOnFaces", 1300, -5500, distribute_method="RANDOM")
    b.feed(d_spread.inputs["Mesh"], suit)
    b.feed(d_spread.inputs["Density"], gi.outputs["Retract Drops"])
    d_spread.inputs["Seed"].default_value = 31
    d_rest, d_has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=1300, y=-5800)
    d_here = b.node("GeometryNodeInputPosition", 1300, -5950).outputs[0]
    d_rest = b.switch("VECTOR", d_has_rest, d_here, d_rest, x=1500, y=-5850)
    d_from = b.vmath("SUBTRACT", d_rest, gi.outputs["Retract Centre"], x=1700, y=-5850)
    d_born = b.math("MULTIPLY_ADD", b.math("SQRT", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math(
        "DIVIDE", b.vmath("LENGTH", d_from, x=1900, y=-5900), b.math("MAXIMUM", gi.outputs["Retract Reach"], 1e-6,
                                                                       x=1900, y=-6050), x=2100, y=-5950), x=2300,
        y=-5950), 0.0, x=2500, y=-5950), x=2700, y=-5950), gi.outputs["Retract Frames"], gi.outputs["Retract At"],
        x=2900, y=-5950)
    d_age = b.math("DIVIDE", b.math("SUBTRACT", r_frame, d_born, x=3100, y=-5900), d_life, x=3300, y=-5900)
    d_alive = b.boolean("AND", b.compare("GREATER_THAN", d_age, 0.0, x=3500, y=-5850),
                        b.compare("LESS_THAN", d_age, 1.0, x=3500, y=-6000), x=3700, y=-5900)
    d_live = b.delete(d_spread.outputs["Points"], b.boolean("NOT", d_alive, x=3900, y=-5900), "POINT", x=4100,
                      y=-5500)
    d_rnd = b.white_noise(b.vmath("SCALE", d_rest, scale=13.1, x=1700, y=-6150), x=1900, y=-6150)[0]
    d_fling = b.math("MULTIPLY", gi.outputs["Drop Fling"], b.math("MULTIPLY_ADD", d_rnd, 0.8, 0.6, x=2100, y=-6200),
                     x=2300, y=-6200)
    d_t = b.math("MAXIMUM", d_age, 0.0, x=3700, y=-6150)
    d_down = _unrotate(b, me, (0.0, 0.0, -1.0), 3500, -6400)
    d_move = b.vmath("ADD", b.vmath("ADD", b.vmath("SCALE", b.vmath("NORMALIZE", d_from, x=3700, y=-6300), scale=b.math(
        "MULTIPLY", d_fling, b.math("SQRT", d_t, x=3900, y=-6250), x=4100, y=-6250), x=4300, y=-6300), b.vmath(
        "SCALE", d_spread.outputs["Normal"], scale=b.math("MULTIPLY", b.math("MULTIPLY", d_fling, 0.5, x=3900,
                                                                             y=-6450), d_t, x=4100, y=-6450),
        x=4300, y=-6450), x=4500, y=-6350), b.vmath("SCALE", d_down, scale=b.math("MULTIPLY", b.math(
            "MULTIPLY", d_fling, 1.6, x=3900, y=-6600), b.math("MULTIPLY", d_t, d_t, x=3900, y=-6750), x=4100,
            y=-6650), x=4300, y=-6600), x=4700, y=-6450)
    d_flown = b.set_position(d_live, offset=d_move, x=4300, y=-5500)
    d_bead = b.node("GeometryNodeMeshIcoSphere", 4300, -5700)
    d_bead.inputs["Subdivisions"].default_value = 2
    d_bead.inputs["Radius"].default_value = 1.0
    d_size = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Drop Size"], b.math("MULTIPLY_ADD", d_rnd, 0.9, 0.5,
                                                                                  x=4300, y=-6900), x=4500, y=-6850),
                    b.math("POWER", b.math("SUBTRACT", 1.0, d_t, x=4300, y=-7050), 0.7, x=4500, y=-7050), x=4700,
                    y=-6950)
    # (1.33) stretched the way it flies, as much thinner across (round beads read as pearls): its velocity is the
    # derivative of the move above
    d_vel = b.vmath("ADD", b.vmath("ADD", b.vmath("SCALE", b.vmath("NORMALIZE", d_from, x=3700, y=-7300), scale=b.math(
        "DIVIDE", b.math("MULTIPLY", d_fling, 0.5, x=3700, y=-7450), b.math("SQRT", b.math(
            "MAXIMUM", d_t, 0.002, x=3500, y=-7600), x=3700, y=-7600), x=3900, y=-7500), x=4100, y=-7400), b.vmath(
        "SCALE", d_spread.outputs["Normal"], scale=b.math("MULTIPLY", d_fling, 0.5, x=3900, y=-7700), x=4100,
        y=-7700), x=4300, y=-7500), b.vmath("SCALE", d_down, scale=b.math("MULTIPLY", b.math(
            "MULTIPLY", d_fling, 3.2, x=3900, y=-7850), d_t, x=4100, y=-7850), x=4300, y=-7850), x=4500, y=-7650)
    d_stretch = b.math("MULTIPLY_ADD", b.math("MINIMUM", b.math("DIVIDE", b.vmath("LENGTH", d_vel, x=4500, y=-7800),
                                                                b.math("MAXIMUM", d_fling, 1e-6, x=4500, y=-7950),
                                                                x=4700, y=-7850), DROP_STRETCH[1], x=4900, y=-7850),
                       DROP_STRETCH[0], 1.0, x=5100, y=-7850)
    d_thin = b.math("DIVIDE", d_size, b.math("SQRT", d_stretch, x=5100, y=-8000), x=5300, y=-7950)
    d_turn = b.node("FunctionNodeAlignEulerToVector", 4700, -7500, axis="Z")
    b.feed(d_turn.inputs["Vector"], d_vel)
    d_beads = b.node("GeometryNodeInstanceOnPoints", 4500, -5500)
    b.feed(d_beads.inputs["Points"], d_flown)
    b.feed(d_beads.inputs["Instance"], d_bead.outputs["Mesh"])
    b.feed(d_beads.inputs["Rotation"], d_turn.outputs["Rotation"])
    b.feed(d_beads.inputs["Scale"], b.combine(d_thin, d_thin, b.math("MULTIPLY", d_size, d_stretch, x=5300,
                                                                     y=-8100), x=5500, y=-8000))
    d_real = b.node("GeometryNodeRealizeInstances", 4700, -5500)
    b.feed(d_real.inputs["Geometry"], d_beads.outputs["Instances"])
    d_smooth = b.node("GeometryNodeSetShadeSmooth", 4900, -5500)
    b.feed(d_smooth.inputs["Geometry"], d_real.outputs["Geometry"])
    d_mat = b.node("GeometryNodeSetMaterial", 5100, -5500)
    b.feed(d_mat.inputs["Geometry"], d_smooth.outputs["Geometry"])
    b.feed(d_mat.inputs["Material"], gi.outputs["Drop Material"])
    retract_drops = b.switch("GEOMETRY", d_on, None, d_mat.outputs["Geometry"], x=5300, y=-5300)
    retract_strands = _snap_strands(b, gi, suit, me, r_frame, r_ball, 1100, -9000)
    # Inner glow: 1 at the edge, fading over Inner Depth; materials light up the back faces there, the inside of the
    # outfit seen through the cut.
    cut = b.math("SUBTRACT", 1.0, b.math("DIVIDE", b.math("ABSOLUTE", b.math("SUBTRACT", d, radius, x=-700, y=-3400),
                                                          x=-500, y=-3400),
                                         b.math("MAXIMUM", gi.outputs["Inner Depth"], 1e-4, x=-500, y=-3550),
                                         x=-300, y=-3450, clamp=True), x=-100, y=-3450)

    def mark_cut(geometry, x, y):
        return b.switch("GEOMETRY", gi.outputs["Inner Glow"], geometry, b.store(geometry, ATTR_CUT, cut, x=x, y=y + 150),
                        x=x + 200, y=y)

    suit = mark_cut(suit, 900, 350)

    # --- Assemble: the new outfit arrives in pieces that fly in from around the body and click into
    # place where the front passes (instead of growing at the front).
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-1300, y=1200)
    position = b.node("GeometryNodeInputPosition", -1300, 1050).outputs[0]
    anchor = b.switch("VECTOR", has_rest, position, rest, x=-1100, y=1100)
    pieces, island, count, center, rest_center, piece_normal = _pieces(
        b, geo, anchor, gi.outputs["Piece Size"], 0.0, -1000, 1500)
    piece_d = b.math("DIVIDE", b.accumulate(d, island, x=1200, y=1200), count, x=1400, y=1200)
    lead = b.math("MINIMUM", gi.outputs["Fly Range"], b.math("MAXIMUM", radius, 0.0, x=1200, y=1050),
                  x=1400, y=1050)
    # 0 when a piece shows up (lead ahead of the front) .. 1 once it is in place
    landed = b.math("DIVIDE", b.math("ADD", b.math("SUBTRACT", radius, piece_d, x=1600, y=1200), lead,
                                     x=1800, y=1200),
                    b.math("MAXIMUM", lead, 1e-4, x=1600, y=1050), x=2000, y=1150, clamp=True)
    # (1.39: out of a pack the pieces whose turn has not come wait in it, folded up small, from the start on)
    waiting = b.boolean("AND", b.boolean("AND", gi.outputs["Pack"], b.boolean("NOT", gi.outputs["Pack Ring"],
                                                                              x=1800, y=1700), x=2000, y=1700),
                        b.compare("GREATER_THAN", radius, 0.0, x=2000, y=1850), x=2200, y=1750)
    pieces = b.delete(pieces, b.boolean("AND", b.compare("LESS_EQUAL", landed, 0.0, x=2000, y=1350),
                                        b.boolean("NOT", waiting, x=2200, y=1650), x=2400, y=1400),
                      "POINT", x=2200, y=1500)
    # Leave behind: a piece takes off from a fixed point in the world, given by where the body was when it showed up
    # (recorded per face corner, launch.py). Put the piece there for a moment to measure its centre and normal, then
    # back; on a still model that is where it is anyway.
    chunk_launch, has_chunk_launch = _recorded(b, space, has_space, ATTR_CHUNK_LAUNCH, 1200, 2700)
    held = b.store(pieces, ATTR_HELD, position, "FLOAT_VECTOR", x=2400, y=2000)
    moved = b.set_position(held, selection=has_chunk_launch, position=chunk_launch, x=2600, y=2000)
    moved = b.store(moved, ATTR_START, b.vmath("DIVIDE", b.accumulate(position, island, "FLOAT_VECTOR", x=2600, y=2300),
                                              count, x=2800, y=2300), "FLOAT_VECTOR", x=2800, y=2000)
    piece_normal_now = b.node("GeometryNodeInputNormal", 2800, 2600).outputs[0]
    moved = b.store(moved, ATTR_START_NORMAL,
                    b.vmath("NORMALIZE", b.accumulate(piece_normal_now, island, "FLOAT_VECTOR", x=3000, y=2600),
                            x=3200, y=2600), "FLOAT_VECTOR", x=3000, y=2000)
    back = b.set_position(moved, position=b.named_attribute(ATTR_HELD, "FLOAT_VECTOR", x=3000, y=2300)[0],
                          x=3200, y=2000)
    pieces = b.switch("GEOMETRY", gi.outputs["Leave Behind"], pieces, back, x=3400, y=2000)
    start_center = b.switch("VECTOR", gi.outputs["Leave Behind"], center,
                            b.named_attribute(ATTR_START, "FLOAT_VECTOR", x=3200, y=2800)[0], x=3400, y=2800)
    start_normal = b.switch("VECTOR", gi.outputs["Leave Behind"], piece_normal,
                            b.named_attribute(ATTR_START_NORMAL, "FLOAT_VECTOR", x=3200, y=3000)[0], x=3400, y=3000)
    flying = b.math("SUBTRACT", 1.0, landed, x=2200, y=1150)
    rnd, rnd_color = b.white_noise(b.vmath("SCALE", rest_center, scale=5.31, x=2200, y=900), x=2400, y=900)
    jitter = b.vmath("SCALE", b.vmath("SUBTRACT", rnd_color, (0.5, 0.5, 0.5), x=2600, y=900), scale=1.2,
                     x=2800, y=900)
    # Random spread and the lift are world directions, so a piece in the air does not swing round with a turning model.
    lift = _unrotate(b, me, b.vmath("ADD", jitter, (0.0, 0.0, 0.5), x=3000, y=900), 3200, 900)
    heading = b.vmath("NORMALIZE", b.vmath("ADD", start_normal, lift, x=3400, y=950), x=3600, y=950)
    # It flies from its starting point (centre + heading * distance) to its place on the body, which moves along.
    start = b.vmath("ADD", start_center, b.vmath("SCALE", heading, scale=gi.outputs["Fly Distance"], x=3800, y=950),
                    x=4000, y=950)
    # 1.39, mini armour: out of a pack, the new outfit folded up small there (its middle at the pack), or through
    # glowing rings in the pack's plane (ring k of Ring Count on a sunflower, a spot within it), full size
    pack_info = b.node("GeometryNodeObjectInfo", 3000, -2400, transform_space="RELATIVE")
    b.feed(pack_info.inputs["Object"], gi.outputs["Pack Object"])
    pack_at, pack_rot = pack_info.outputs["Location"], pack_info.outputs["Rotation"]
    body_stat = b.node("GeometryNodeAttributeStatistic", 3000, -2700, data_type="FLOAT_VECTOR", domain="POINT")
    b.feed(body_stat.inputs["Geometry"], geo)
    b.feed(_enabled(body_stat.inputs, "Attribute")[0], b.node("GeometryNodeInputPosition", 2800, -2800).outputs[0])
    body_mean = _enabled(body_stat.outputs, "Mean")[0]
    folded = b.vmath("ADD", pack_at, b.vmath("SCALE", b.vmath("SUBTRACT", center, body_mean, x=3200, y=-2600),
                                             scale=gi.outputs["Pack Scale"], x=3400, y=-2600), x=3600, y=-2500)
    ring_rnd = b.white_noise(b.vmath("SCALE", rest_center, scale=7.77, x=2800, y=-3100), x=3000, y=-3100)
    ring_count = b.math("MAXIMUM", gi.outputs["Ring Count"], 1.0, x=3000, y=-3300)
    ring_k = b.math("FLOOR", b.math("MULTIPLY", b.math("MINIMUM", ring_rnd[0], 0.9999, x=3200, y=-3100), ring_count,
                                    x=3400, y=-3100), x=3600, y=-3100)
    ring_r = b.math("MULTIPLY", gi.outputs["Ring Spread"], b.math("SQRT", b.math("DIVIDE", b.math(
        "ADD", ring_k, 0.5, x=3800, y=-3200), ring_count, x=4000, y=-3200), x=4200, y=-3200), x=4400, y=-3150)
    ring_r = b.math("MULTIPLY", ring_r, b.compare("GREATER_THAN", ring_count, 1.5, x=4400, y=-3300), x=4600, y=-3200)
    ring_t = b.math("MULTIPLY", ring_k, GOLDEN_ANGLE, x=3800, y=-3400)
    _sr, spot_a, spot_b = b.split_xyz(ring_rnd[1], x=3200, y=-3500)
    spot_r = b.math("MULTIPLY", b.math("MULTIPLY", b.math("SQRT", spot_a, x=3400, y=-3500), gi.outputs["Ring Radius"],
                                       x=3600, y=-3500), 0.75, x=3800, y=-3550)
    spot_t = b.math("MULTIPLY", spot_b, 2.0 * math.pi, x=3400, y=-3650)
    ring_local = b.combine(
        b.math("ADD", b.math("MULTIPLY", ring_r, b.math("COSINE", ring_t, x=4600, y=-3400), x=4800, y=-3400),
               b.math("MULTIPLY", spot_r, b.math("COSINE", spot_t, x=4000, y=-3700), x=4200, y=-3700), x=5000,
               y=-3450),
        b.math("ADD", b.math("MULTIPLY", ring_r, b.math("SINE", ring_t, x=4600, y=-3550), x=4800, y=-3550),
               b.math("MULTIPLY", spot_r, b.math("SINE", spot_t, x=4000, y=-3850), x=4200, y=-3850), x=5000,
               y=-3600), 0.0, x=5200, y=-3500)
    ring_turn = b.node("ShaderNodeVectorRotate", 5400, -3500, rotation_type="EULER_XYZ")
    b.feed(ring_turn.inputs["Vector"], ring_local)
    b.feed(ring_turn.inputs["Rotation"], pack_rot)
    ringed = b.vmath("ADD", pack_at, ring_turn.outputs[0], x=5600, y=-3500)
    # (1.50) Ring Rise, out of a magic circle on the floor: a piece comes up through it near its rim, on the side its
    # place on her is, from just under the floor (a random spot is mostly hidden between her legs)
    rise_in = b.node("ShaderNodeVectorRotate", 4600, -4000, rotation_type="EULER_XYZ", invert=True)
    b.feed(rise_in.inputs["Vector"], b.vmath("SUBTRACT", center, pack_at, x=4400, y=-4000))
    b.feed(rise_in.inputs["Rotation"], pack_rot)
    rise_x, rise_y, _rise_z = b.split_xyz(rise_in.outputs[0], x=4800, y=-4000)
    rise_way = b.vmath("NORMALIZE", b.combine(rise_x, rise_y, 0.0, x=5000, y=-4000), x=5200, y=-4000)
    rise_out = b.node("ShaderNodeVectorRotate", 5600, -4000, rotation_type="EULER_XYZ")
    b.feed(rise_out.inputs["Vector"], b.vmath("ADD", b.vmath("SCALE", rise_way, scale=b.math(
        "MULTIPLY", gi.outputs["Ring Radius"], RING_RIM, x=5200, y=-4200), x=5400, y=-4050), b.combine(
        0.0, 0.0, b.math("MULTIPLY", gi.outputs["Piece Size"], -0.5, x=5200, y=-4350), x=5400, y=-4300), x=5500, y=-4150))
    b.feed(rise_out.inputs["Rotation"], pack_rot)
    ringed = b.switch("VECTOR", gi.outputs["Ring Rise"], ringed, b.vmath("ADD", pack_at, rise_out.outputs[0], x=5800,
                                                                         y=-4000), x=5900, y=-3700)
    start = b.switch("VECTOR", gi.outputs["Pack"], start, b.switch("VECTOR", gi.outputs["Pack Ring"], folded, ringed,
                                                                   x=5800, y=-3000), x=6000, y=-2000)
    away = b.vmath("SCALE", b.vmath("SUBTRACT", start, center, x=4000, y=1100),
                   scale=b.math("MULTIPLY", flying, flying, x=2400, y=1100), x=4200, y=1000)
    away = b.switch("VECTOR", gi.outputs["Hinge"], away, (0.0, 0.0, 0.0), x=4300, y=1050)  # (1.44: hinged: no flight)
    turn = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Spin"], flying, x=2600, y=750),
                  b.math("MULTIPLY_ADD", rnd, 2.0, -1.0, x=2600, y=600), x=2800, y=700)
    # (out of a pack or a ring a piece folds up as it takes off and unfolds again just before it lands: none while
    # it waits in the pack, the new outfit standing there small)
    fold = b.math("SINE", b.math("MULTIPLY", b.map_range(landed, 0.0, 0.95, x=2600, y=-200), math.pi, x=2800, y=-200),
                  x=3000, y=-200)
    turn = b.switch("FLOAT", gi.outputs["Pack"], turn, b.math("MULTIPLY", gi.outputs["Pack Fold"], fold, x=3000,
                                                              y=-300), x=3200, y=-100)
    turn = b.switch("FLOAT", gi.outputs["Hinge"], turn, 0.0, x=3300, y=-100)
    # Leave behind: in the air a piece keeps the shape and the orientation it had in the world when it took off (the
    # recorded spots, brought into object space the way the object has moved since), so it does not bend and turn with
    # a dancing, turning body; over the last part of its flight it takes on the body's current shape.
    here = b.vmath("SUBTRACT", position, center, x=2600, y=450)
    then = b.vmath("SUBTRACT", chunk_launch, start_center, x=2600, y=300)
    settle = b.map_range(landed, 0.6, 1.0, x=2600, y=150, smooth=True)
    kept = b.vmath("ADD", then, b.vmath("SCALE", b.vmath("SUBTRACT", here, then, x=2800, y=300), scale=settle,
                                        x=3000, y=300), x=3200, y=300)
    keep = b.boolean("AND", gi.outputs["Leave Behind"], has_chunk_launch, x=2800, y=150)
    shape = b.vmath("ADD", center, b.switch("VECTOR", keep, here, kept, x=3400, y=350), x=3600, y=400)
    turned = b.rotate(shape, center, b.vmath("SUBTRACT", rnd_color, (0.5, 0.5, 0.5), x=2800, y=550), turn,
                      x=3000, y=650)
    grow = b.math("MULTIPLY_ADD", landed, 0.75, 0.25, x=3000, y=500)
    # (small all the way out of a pack, its full size over the last part; full size through a ring)
    pack_grow = b.math("ADD", gi.outputs["Pack Scale"], b.math("MULTIPLY", b.math(
        "SUBTRACT", 1.0, gi.outputs["Pack Scale"], x=2800, y=-450), b.map_range(landed, 0.2, 0.9, x=2800, y=-600,
                                                                                smooth=True), x=3000, y=-500),
        x=3200, y=-450)
    grow = b.switch("FLOAT", gi.outputs["Pack"], grow, b.switch("FLOAT", gi.outputs["Pack Ring"], pack_grow, 1.0,
                                                                x=3400, y=-450), x=3600, y=-350)
    grow = b.switch("FLOAT", gi.outputs["Hinge"], grow, 1.0, x=3700, y=-350)
    placed = b.vmath("ADD", center, b.vmath("SCALE", b.vmath("SUBTRACT", turned, center, x=3200, y=650),
                                            scale=grow, x=3400, y=650), x=3600, y=650)
    # (1.44) Hinge (Transformers): each piece swings onto her about its edge nearest where the front comes from, from
    # HINGE_ANGLE out; the way the front crosses it is the slope of the distance over it (least squares), laid flat on it
    slope = b.accumulate(b.vmath("SCALE", b.vmath("SUBTRACT", position, center, x=4400, y=-4400), scale=b.math(
        "SUBTRACT", d, piece_d, x=4400, y=-4550), x=4600, y=-4450), island, "FLOAT_VECTOR", x=4800, y=-4450)
    flat = b.vmath("NORMALIZE", b.vmath("SUBTRACT", slope, b.vmath("SCALE", piece_normal, scale=b.vmath(
        "DOT_PRODUCT", slope, piece_normal, x=5000, y=-4600), x=5200, y=-4550), x=5400, y=-4500), x=5600, y=-4500)
    pivot = b.vmath("SUBTRACT", center, b.vmath("SCALE", flat, scale=b.math("MULTIPLY", gi.outputs["Piece Size"],
                                                                         HINGE_EDGE, x=5600, y=-4700),
                                                 x=5800, y=-4650), x=6000, y=-4600)
    swing = b.math("MULTIPLY", b.math("SUBTRACT", 1.0, b.map_range(landed, 0.0, 1.0, x=5600, y=-4850, smooth=True),
                                      x=5800, y=-4850), HINGE_ANGLE, x=6000, y=-4850)
    hinged = b.rotate(position, pivot, b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", flat, piece_normal, x=5800,
                                                                     y=-4750), x=6000, y=-4750), swing, x=6200,
                      y=-4600)
    placed = b.switch("VECTOR", gi.outputs["Hinge"], placed, hinged, x=6400, y=-4500)
    # (1.44) Land Moves: over the last LAND_SHARE of its flight a piece of her chest, belly or hips closes in from her
    # side, one of a limb slides on along it from Land Reach beyond its far end, one of her head or neck clicks down
    # from Land Tilt about its top edge (blending in from its flight over LAND_BLEND before)
    mv, mv_has = b.named_attribute(ATTR_MOVE, "FLOAT", x=4400, y=-5200)
    piece_mv = b.math("ROUND", b.math("DIVIDE", b.accumulate(mv, island, x=4600, y=-5200), count, x=4800, y=-5200),
                      x=5000, y=-5200)
    piece_way = b.vmath("NORMALIZE", b.accumulate(b.named_attribute(ATTR_LIMB_WAY, "FLOAT_VECTOR", x=4400,
                                                                    y=-5400)[0], island, "FLOAT_VECTOR", x=4600,
                                                  y=-5400), x=4800, y=-5400)
    s_land = b.map_range(landed, 1.0 - LAND_SHARE, 1.0, x=4600, y=-5600, smooth=True)
    blend = b.map_range(landed, 1.0 - LAND_SHARE - LAND_BLEND, 1.0 - LAND_SHARE, x=4600, y=-5800, smooth=True)
    left = b.math("MULTIPLY", gi.outputs["Land Reach"], b.math("SUBTRACT", 1.0, s_land, x=4800, y=-5650), x=5000,
                  y=-5650)
    mid_stat = b.node("GeometryNodeAttributeStatistic", 4400, -6000, data_type="FLOAT", domain="POINT")
    b.feed(mid_stat.inputs["Geometry"], geo)
    b.feed(_enabled(mid_stat.inputs, "Attribute")[0], b.split_xyz(anchor, x=4200, y=-6100)[0])
    side = b.math("SIGN", b.math("SUBTRACT", b.split_xyz(rest_center, x=4400, y=-6250)[0],
                                 _enabled(mid_stat.outputs, "Mean")[0], x=4600, y=-6200), x=4800, y=-6200)
    side = b.switch("FLOAT", b.compare("EQUAL", side, 0.0, x=5000, y=-6300), side, 1.0, x=5200, y=-6250)
    wrap_off = b.combine(b.math("MULTIPLY", side, left, x=5400, y=-6200), 0.0, 0.0, x=5600, y=-6200)
    slide_off = b.vmath("SCALE", piece_way, scale=left, x=5400, y=-5400)
    is_wrap = b.compare("LESS_THAN", piece_mv, 0.5, x=5200, y=-5100)
    is_clip = b.compare("GREATER_THAN", piece_mv, 1.5, x=5200, y=-5000)
    off = b.switch("VECTOR", is_wrap, b.switch("VECTOR", is_clip, slide_off, (0.0, 0.0, 0.0), x=5600, y=-5300),
                   wrap_off, x=5800, y=-5300)
    up_obj = (0.0, 0.0, 1.0)
    clip_axis = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", piece_normal, up_obj, x=5400, y=-6500), x=5600, y=-6500)
    clip_pivot = b.vmath("ADD", center, b.vmath("SCALE", up_obj, scale=b.math(
        "MULTIPLY", gi.outputs["Piece Size"], 0.5, x=5400, y=-6700), x=5600, y=-6650), x=5800, y=-6600)
    tilt = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Land Tilt"], b.math("SUBTRACT", 1.0, s_land, x=5600,
                                                                                 y=-6850), x=5800, y=-6850),
                  is_clip, x=6000, y=-6800)
    clipped = b.rotate(placed, clip_pivot, clip_axis, tilt, x=6200, y=-6600)
    landing = b.vmath("ADD", clipped, off, x=6400, y=-6000)
    land_on = b.boolean("AND", gi.outputs["Land Moves"], mv_has, x=6200, y=-5800)
    blend = b.math("MULTIPLY", blend, land_on, x=6400, y=-5800)
    moved_to = b.vmath("ADD", b.vmath("ADD", placed, b.vmath("SCALE", b.vmath("SUBTRACT", landing, placed, x=6600,
                                                                              y=-6000), scale=blend, x=6800, y=-6000),
                                      x=7000, y=-5950),
                       b.vmath("SCALE", away, scale=b.math("SUBTRACT", 1.0, blend, x=6800, y=-5800), x=7000, y=-5800),
                       x=7200, y=-5900)
    pieces = b.set_position(pieces, position=moved_to, x=4000, y=1500)
    # (through a ring: what has not come through its plane yet does not show)
    plane_turn = b.node("ShaderNodeVectorRotate", 3800, -1000, rotation_type="EULER_XYZ")
    b.feed(plane_turn.inputs["Vector"], (0.0, 0.0, 1.0))
    b.feed(plane_turn.inputs["Rotation"], pack_rot)
    body_side = b.math("SIGN", b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", body_mean, pack_at, x=3800, y=-1300),
                                       plane_turn.outputs[0], x=4000, y=-1250), x=4200, y=-1250)
    through = b.math("MULTIPLY", b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", b.node(
        "GeometryNodeInputPosition", 3800, -1500).outputs[0], pack_at, x=4000, y=-1450), plane_turn.outputs[0],
        x=4200, y=-1450), body_side, x=4400, y=-1400)
    unseen = b.boolean("AND", b.boolean("AND", gi.outputs["Pack"], gi.outputs["Pack Ring"], x=4400, y=-1000),
                       b.boolean("AND", b.compare("GREATER_THAN", flying, 0.001, x=4400, y=-1150),
                                 b.compare("LESS_THAN", through, 0.0, x=4600, y=-1400), x=4800, y=-1200),
                       x=5000, y=-1100)
    pieces = b.delete(pieces, unseen, "POINT", x=5200, y=1500)
    # Pieces glow softly while flying (0.9^8 in the material, the texture still shows); landed ones get
    # the usual rim at the front.
    piece_rim = b.math("MAXIMUM", rim, b.switch("FLOAT", b.compare("GREATER_THAN", flying, 0.001,
                                                                     x=3800, y=400), 0.0, 0.9, x=4000, y=400),
                       x=4200, y=400)
    # (1.39) a flash as it clicks into place, fading as the front moves Lock Time on (glows store value^(1/8))
    since = b.math("SUBTRACT", radius, piece_d, x=3800, y=200)
    lock = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Lock Flash"], b.math("EXPONENT", b.math(
        "DIVIDE", b.math("MULTIPLY", b.math("MAXIMUM", since, 0.0, x=4000, y=250), -1.0, x=4200, y=250),
        b.math("MAXIMUM", gi.outputs["Lock Time"], 1e-4, x=4200, y=100), x=4400, y=200), x=4600, y=200),
        x=4800, y=250), b.compare("GREATER_EQUAL", since, 0.0, x=4600, y=50), x=5000, y=200)
    piece_rim = b.math("MAXIMUM", piece_rim, b.math("POWER", lock, 0.125, x=5200, y=200), x=5400, y=300)
    pieces = b.store(pieces, ATTR_EDGE, piece_rim, x=5600, y=1500)
    # (1.44) sparks as a piece locks: Lock Sparks from its middle, out along its normal and spreading, flying Spark
    # Reach while the front moves SPARK_LIFE Lock Times on, shrinking away (the sparkles' star)
    sp_first = b.compare("EQUAL", b.accumulate(1.0, island, x=5600, y=-7400, output="Leading"), 1.0, x=5800, y=-7400)
    sp_t = b.math("DIVIDE", since, b.math("MULTIPLY", b.math("MAXIMUM", gi.outputs["Lock Time"], 1e-4, x=5600,
                                                             y=-7600), SPARK_LIFE, x=5800, y=-7600), x=6000, y=-7550)
    sp_pick = b.boolean("AND", sp_first, b.boolean("AND", b.compare("GREATER_EQUAL", since, 0.0, x=6000, y=-7700),
                                                   b.compare("LESS_THAN", sp_t, 1.0, x=6000, y=-7850), x=6200,
                                                   y=-7750), x=6400, y=-7600)
    sp_src = b.store(b.store(b.store(pieces, "mmdd_sp_at", center, "FLOAT_VECTOR", x=6200, y=-7200), "mmdd_sp_n",
                             piece_normal, "FLOAT_VECTOR", x=6400, y=-7200), "mmdd_sp_t", sp_t, x=6600, y=-7200)
    sp_src = b.store(sp_src, "mmdd_sp_id", rest_center, "FLOAT_VECTOR", x=6700, y=-7050)  # (1.50: which piece it is)
    sp_points = b.node("GeometryNodeMeshToPoints", 6800, -7200, mode="VERTICES")
    b.feed(sp_points.inputs["Mesh"], sp_src)
    b.feed(sp_points.inputs["Selection"], sp_pick)
    sp_many = b.node("GeometryNodeDuplicateElements", 7000, -7200, domain="POINT")
    b.feed(sp_many.inputs["Geometry"], sp_points.outputs["Points"])
    b.feed(sp_many.inputs["Amount"], b.math("ROUND", gi.outputs["Lock Sparks"], x=6800, y=-7400))
    sp_at = b.named_attribute("mmdd_sp_at", "FLOAT_VECTOR", x=7000, y=-7500)[0]
    sp_n = b.named_attribute("mmdd_sp_n", "FLOAT_VECTOR", x=7000, y=-7650)[0]
    sp_tt = b.named_attribute("mmdd_sp_t", "FLOAT", x=7000, y=-7800)[0]
    sp_id = b.named_attribute("mmdd_sp_id", "FLOAT_VECTOR", x=7000, y=-7950)[0]
    sp_rnd = b.white_noise(b.vmath("ADD", b.vmath("SCALE", sp_id, scale=11.7, x=7200, y=-7500), b.combine(
        b.math("MULTIPLY", sp_many.outputs["Duplicate Index"], 0.731, x=7200, y=-7700), 0.0, 0.0, x=7400, y=-7700),
        x=7400, y=-7550), x=7600, y=-7550)[1]
    sp_dir = b.vmath("NORMALIZE", b.vmath("ADD", sp_n, b.vmath("SCALE", b.vmath("SUBTRACT", sp_rnd, (0.5, 0.5, 0.5),
                                                                                x=7800, y=-7600), scale=1.6,
                                                               x=8000, y=-7600), x=8200, y=-7550), x=8400, y=-7550)
    sp_pos = b.vmath("ADD", sp_at, b.vmath("SCALE", sp_dir, scale=b.math("MULTIPLY", gi.outputs["Spark Reach"], b.math(
        "SQRT", b.math("MAXIMUM", sp_tt, 0.0, x=8200, y=-7900), x=8400, y=-7900), x=8600, y=-7850), x=8800, y=-7700),
        x=9000, y=-7600)
    sp_moved = b.set_position(sp_many.outputs["Geometry"], position=sp_pos, x=9200, y=-7200)
    sp_star = b.node("GeometryNodeObjectInfo", 9000, -6900, transform_space="ORIGINAL")
    b.feed(sp_star.inputs["Object"], gi.outputs["Sparkle Object"])
    sp_size = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Sparkle Size"], 0.5, x=9200, y=-7900), b.math(
        "SUBTRACT", 1.0, sp_tt, x=9200, y=-8050), x=9400, y=-7950)
    sp_on = b.node("GeometryNodeInstanceOnPoints", 9400, -7200)
    b.feed(sp_on.inputs["Points"], sp_moved)
    b.feed(sp_on.inputs["Instance"], sp_star.outputs["Geometry"])
    b.feed(sp_on.inputs["Scale"], sp_size)
    lock_sparks = b.switch("GEOMETRY", b.boolean("AND", gi.outputs["Assemble"], b.compare(
        "GREATER_THAN", gi.outputs["Lock Sparks"], 0.5, x=9400, y=-6800), x=9600, y=-6800), None,
        _world_instances(b, sp_on.outputs["Instances"], me, 9600, -7200), x=9800, y=-7000)
    # (1.50) a hiss of steam as a piece locks (落位白汽): Lock Steam puffs off half of the bigger pieces, from a point on
    # the piece (its first one, mostly on its cut edge), shooting out along its normal and up, slowing down, swelling to
    # Lock Steam Size and clearing while the front moves Lock Steam Life on (the body steam's puffs)
    st_lock = b.math("MAXIMUM", gi.outputs["Lock Time"], 1e-4, x=5600, y=-9000)
    st_t = b.math("DIVIDE", b.math("SUBTRACT", since, b.math("MULTIPLY", st_lock, LOCK_STEAM[0], x=5800, y=-9000),
                                   x=6000, y=-9000), b.math("MAXIMUM", gi.outputs["Lock Steam Life"], 1e-4, x=6000,
                                                            y=-9150), x=6200, y=-9050)
    st_some = b.boolean("AND", b.compare("GREATER_EQUAL", count, LOCK_STEAM_POINTS, x=6000, y=-9300), b.compare(
        "LESS_THAN", b.white_noise(b.vmath("SCALE", rest_center, scale=3.33, x=5600, y=-9450), x=5800, y=-9450)[0],
        LOCK_STEAM_SHARE, x=6000, y=-9450), x=6200, y=-9350)
    st_pick = b.boolean("AND", b.boolean("AND", sp_first, st_some, x=6400, y=-9300), b.boolean(
        "AND", b.compare("GREATER_THAN", st_t, 0.0, x=6400, y=-9050), b.compare("LESS_THAN", st_t, 1.0, x=6400,
                                                                                y=-9180), x=6600, y=-9100), x=6800,
        y=-9200)
    st_points = b.node("GeometryNodeMeshToPoints", 7000, -9000, mode="VERTICES")
    b.feed(st_points.inputs["Mesh"], b.store(sp_src, "mmdd_st_t", st_t, x=6800, y=-8900))
    b.feed(st_points.inputs["Selection"], st_pick)
    st_many = b.node("GeometryNodeDuplicateElements", 7200, -9000, domain="POINT")
    b.feed(st_many.inputs["Geometry"], st_points.outputs["Points"])
    b.feed(st_many.inputs["Amount"], b.math("ROUND", gi.outputs["Lock Steam"], x=7000, y=-9200))
    st_n = b.named_attribute("mmdd_sp_n", "FLOAT_VECTOR", x=7200, y=-9300)[0]
    st_id = b.named_attribute("mmdd_sp_id", "FLOAT_VECTOR", x=7200, y=-9450)[0]
    st_tt = b.named_attribute("mmdd_st_t", "FLOAT", x=7200, y=-9600)[0]
    st_rnd, st_rnd3 = b.white_noise(b.vmath("ADD", b.vmath("SCALE", st_id, scale=6.13, x=7400, y=-9450), b.combine(
        b.math("MULTIPLY", st_many.outputs["Duplicate Index"], 0.917, x=7400, y=-9650), 0.0, 0.0, x=7600, y=-9650),
        x=7600, y=-9500), x=7800, y=-9500)
    st_kept = b.store(st_many.outputs["Geometry"], "mmdd_st_big", st_rnd, x=7900, y=-9000)
    st_up = _unrotate(b, me, (0.0, 0.0, 1.0), 7800, -9800)
    st_dir = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("ADD", b.vmath("SCALE", st_n, scale=0.7, x=8000, y=-9300),
                                                         b.vmath("SCALE", st_up, scale=0.5, x=8000, y=-9800), x=8200,
                                                         y=-9500),
                                          b.vmath("SCALE", b.vmath("SUBTRACT", st_rnd3, (0.5, 0.5, 0.5), x=8000,
                                                                   y=-9550), scale=0.8, x=8200, y=-9650), x=8400,
                                          y=-9550), x=8600, y=-9550)
    st_big = gi.outputs["Lock Steam Size"]
    st_jet = b.math("MULTIPLY", b.math("MULTIPLY", st_big, LOCK_STEAM_JET[0], x=8200, y=-10000), b.math(
        "SUBTRACT", 1.0, b.math("POWER", b.math("SUBTRACT", 1.0, st_tt, x=7800, y=-10150), 3.0, x=8000, y=-10150),
        x=8200, y=-10150), x=8400, y=-10050)
    st_lift = b.math("MULTIPLY", b.math("MULTIPLY", st_big, LOCK_STEAM_JET[1], x=8200, y=-10350), b.math(
        "MULTIPLY", st_tt, st_tt, x=8200, y=-10500), x=8400, y=-10400)
    st_moved = b.set_position(st_kept, offset=b.vmath("ADD", b.vmath("SCALE", st_dir, scale=st_jet, x=8800, y=-9600),
                                                      b.vmath("SCALE", st_up, scale=st_lift, x=8800, y=-9800), x=9000,
                                                      y=-9700), x=9200, y=-9000)
    st_size = b.math("MULTIPLY", b.math("MULTIPLY", st_big, b.math("MULTIPLY_ADD", b.named_attribute(
        "mmdd_st_big", "FLOAT", x=8600, y=-10700)[0], 0.6, 0.7, x=8800, y=-10700), x=9000, y=-10600), b.math(
        "MULTIPLY_ADD", b.math("SQRT", b.math("MAXIMUM", st_tt, 0.0, x=8600, y=-10900), x=8800, y=-10900), 0.65, 0.35,
        x=9000, y=-10850), x=9200, y=-10700)
    st_ball = b.node("GeometryNodeMeshIcoSphere", 8800, -8600)
    st_ball.inputs["Radius"].default_value = 1.0
    st_ball.inputs["Subdivisions"].default_value = 2
    st_smooth = b.node("GeometryNodeSetShadeSmooth", 9000, -8600)
    b.feed(st_smooth.inputs[0], st_ball.outputs["Mesh"])
    st_mat = b.node("GeometryNodeSetMaterial", 9200, -8600)
    b.feed(st_mat.inputs["Geometry"], st_smooth.outputs[0])
    b.feed(st_mat.inputs["Material"], gi.outputs["Steam Material"])
    st_cloud = b.node("GeometryNodeInstanceOnPoints", 9400, -9000)
    b.feed(st_cloud.inputs["Points"], st_moved)
    b.feed(st_cloud.inputs["Instance"], st_mat.outputs["Geometry"])
    b.feed(st_cloud.inputs["Scale"], st_size)
    lock_steam = b.switch("GEOMETRY", b.boolean("AND", gi.outputs["Assemble"], b.compare(
        "GREATER_THAN", gi.outputs["Lock Steam"], 0.5, x=9400, y=-8700), x=9600, y=-8700), None,
        b.store(st_cloud.outputs["Instances"], ATTR_SMOKE, b.map_range(st_tt, 0.25, 1.0, x=9400, y=-9300, smooth=True),
                domain="INSTANCE", x=9600, y=-9000), x=9800, y=-8900)
    # With the undersuit the pieces come in dark too and take on the final look behind the edge.
    pieces = b.switch("GEOMETRY", gi.outputs["Undersuit"], pieces, b.store(pieces, ATTR_LAYER, under, x=4400, y=1700),
                      x=4600, y=1500)
    pieces = mark_cut(pieces, 4800, 1500)
    pieces = _remove_attributes(b, pieces, (ATTR_HELD, ATTR_START, ATTR_START_NORMAL), 5200, 1500)
    suit = b.switch("GEOMETRY", gi.outputs["Assemble"], suit, pieces, x=5800, y=1000)

    # --- Clamp (Kamen Rider Build): the new outfit forms in two halves, front and back, printed from the feet up in
    # glowing frames out in front of and behind the body; they slide in and clamp shut with a flash. Progress p runs
    # 0 -> 1 while the mask grows to Clamp Distance (MMD models face -Y).
    p = b.math("DIVIDE", radius, b.math("MAXIMUM", gi.outputs["Clamp Distance"], 1e-4, x=-1000, y=6250), x=-800, y=6200)
    _rx, ry, rz = b.split_xyz(anchor, x=-1000, y=6000)

    def statistic(value, x, y):
        n = b.node("GeometryNodeAttributeStatistic", x, y, data_type="FLOAT", domain="POINT")
        b.feed(n.inputs["Geometry"], geo)
        b.feed(_enabled(n.inputs, "Attribute")[0], value)
        return n.outputs

    plane = statistic(ry, -800, 5800)["Mean"]
    heights = statistic(rz, -800, 5500)
    # Faces behind the plane through the middle (by their centre) make the back half; the mesh is cut between them.
    back = b.on_domain(b.switch("FLOAT", b.compare("GREATER_THAN", b.on_domain(ry, "FACE", x=-600, y=6000), plane,
                                                   x=-400, y=6000), 0.0, 1.0, x=-200, y=6000), "FACE", x=0, y=6000)
    border = b.on_domain(back, "EDGE", x=200, y=6100)
    split = b.node("GeometryNodeSplitEdges", 400, 6400)
    b.feed(split.inputs["Mesh"], geo)
    b.feed(split.inputs["Selection"], b.boolean("AND", b.compare("GREATER_THAN", border, 0.001, x=400, y=6150),
                                                b.compare("LESS_THAN", border, 0.999, x=400, y=6000), x=600, y=6100))
    # printed from the feet up over the first 30%, sliding in over the rest
    scan = b.map_range(p, 0.0, 0.3, x=-600, y=5300)
    slide = b.map_range(p, 0.35, 1.0, x=-600, y=5100)
    gap = b.math("MULTIPLY", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", slide, slide, x=-400, y=5100), x=-200, y=5100),
                 gi.outputs["Clamp Offset"], x=0, y=5100)
    rise = b.math("DIVIDE", b.math("SUBTRACT", rz, heights["Min"], x=-600, y=5600),
                  b.math("MAXIMUM", heights["Range"], 1e-4, x=-600, y=5450), x=-400, y=5550)
    halves = b.delete(split.outputs["Mesh"], b.boolean("OR", b.compare("GREATER_THAN", rise, scan, x=600, y=5700),
                                                       b.compare("LESS_EQUAL", p, 0.0, x=600, y=5550), x=800, y=5650),
                      "POINT", x=800, y=6400)
    sign = b.math("MULTIPLY_ADD", back, 2.0, -1.0, x=200, y=5300)
    halves = b.set_position(halves, b.combine(0.0, b.math("MULTIPLY", sign, gap, x=400, y=5200), 0.0, x=600, y=5200),
                            x=1000, y=6400)
    # The printing line and, while they slide, the cut through the middle glow; it flares up as they close (the
    # finale, when it is on, flashes the whole outfit and bursts into stars at that moment).
    printing = b.math("MULTIPLY", b.map_range(rise, b.math("SUBTRACT", scan, 0.04, x=600, y=5000), scan, 0.0, 0.92,
                                               x=800, y=5000),
                      b.switch("FLOAT", b.compare("LESS_THAN", scan, 1.0, x=800, y=4850), 0.0, 1.0, x=1000, y=4850),
                      x=1200, y=4950)
    sliding = b.boolean("AND", b.compare("GREATER_THAN", p, 0.35, x=800, y=4700),
                        b.compare("LESS_THAN", p, 1.0, x=800, y=4550), x=1000, y=4650)
    seam = b.map_range(b.math("ABSOLUTE", b.math("SUBTRACT", ry, plane, x=600, y=4400), x=800, y=4400),
                       b.math("MULTIPLY", gi.outputs["Edge Width"], 0.3, x=800, y=4250), 0.0, x=1000, y=4400)
    after = b.math("DIVIDE", b.math("SUBTRACT", p, 1.0, x=600, y=4100), 0.1, x=800, y=4100)
    flare = b.math("MULTIPLY", b.math("DIVIDE", after, 0.1, x=1000, y=4150, clamp=True),
                   b.math("SUBTRACT", 1.0, after, x=1000, y=4000, clamp=True), x=1200, y=4100)
    seam = b.math("MULTIPLY", seam, b.math("MAXIMUM", b.switch("FLOAT", sliding, 0.0, 0.92, x=1200, y=4600),
                                           b.math("POWER", flare, 0.125, x=1400, y=4100), x=1400, y=4500),
                  x=1600, y=4450)
    clamp_rim = b.math("MAXIMUM", printing, seam, x=1800, y=4500)
    clamp_rim = b.switch("FLOAT", gi.outputs["Edge Glow"], 0.0, clamp_rim, x=2000, y=4500)
    halves = b.store(halves, ATTR_EDGE, b.math("MAXIMUM", clamp_rim, flash, x=2200, y=4500), x=1200, y=6400)
    # With the hologram on, the halves are holograms until they close.
    halves = b.store(halves, ATTR_HOLO, b.switch("FLOAT", gi.outputs["Hologram"], 0.0,
                                                 b.math("MULTIPLY", b.math("SUBTRACT", 1.0, slide, x=1200, y=6700),
                                                        0.6, x=1400, y=6700), x=1600, y=6700), x=1400, y=6400)
    suit = b.switch("GEOMETRY", gi.outputs["Clamp"], suit, halves, x=6000, y=1000)

    # The frames: a glowing rectangle around each half, sliding in with it and fading after the clamp.
    box = b.node("GeometryNodeBoundBox", 1000, 7200)
    b.feed(box.inputs["Geometry"], geo)
    lo, hi = box.outputs["Min"], box.outputs["Max"]
    lo_x, lo_y, lo_z = b.split_xyz(lo, x=1200, y=7300)
    hi_x, hi_y, hi_z = b.split_xyz(hi, x=1200, y=7100)
    margin = b.math("MULTIPLY", b.math("SUBTRACT", hi_z, lo_z, x=1400, y=7400), 0.04, x=1600, y=7400)
    quad = b.node("GeometryNodeCurvePrimitiveQuadrilateral", 1800, 7400, mode="RECTANGLE")
    b.feed(quad.inputs["Width"], b.math("MULTIPLY_ADD", margin, 2.0, b.math("SUBTRACT", hi_x, lo_x, x=1600, y=7600),
                                         x=1800, y=7600))
    # (standing on the floor rather than through it)
    b.feed(quad.inputs["Height"], b.math("MULTIPLY_ADD", margin, 0.9, b.math("SUBTRACT", hi_z, lo_z, x=1600, y=7800),
                                          x=1800, y=7800))
    mid_x = b.math("MULTIPLY", b.math("ADD", lo_x, hi_x, x=1400, y=7000), 0.5, x=1600, y=7000)
    mid_z = b.math("MULTIPLY_ADD", margin, 0.55, b.math("MULTIPLY", b.math("ADD", lo_z, hi_z, x=1400, y=6850), 0.5,
                                                        x=1600, y=6850), x=1800, y=6850)
    away = b.math("ADD", gap, margin, x=1600, y=6700)
    frames = []
    for i, (edge_y, sign_y) in enumerate(((lo_y, -1.0), (hi_y, 1.0))):
        n = b.node("GeometryNodeTransform", 2200, 7400 - 300 * i)
        b.feed(n.inputs["Geometry"], quad.outputs["Curve"])
        b.feed(n.inputs["Translation"], b.combine(mid_x, b.math("MULTIPLY_ADD", away, sign_y, edge_y,
                                                                x=2000, y=7000 - 300 * i), mid_z,
                                                  x=2200, y=7000 - 300 * i))
        n.inputs["Rotation"].default_value = (math.pi / 2, 0.0, 0.0)
        frames.append(n.outputs["Geometry"])
    shown_frame = b.math("MULTIPLY", b.map_range(p, 0.0, 0.05, x=2200, y=6500),
                         b.map_range(p, 0.97, 1.05, 1.0, 0.0, x=2200, y=6300), x=2400, y=6400)
    frame_curve = b.node("GeometryNodeSetCurveRadius", 2400, 7300)
    b.feed(frame_curve.inputs["Curve"], b.join(frames, x=2400, y=7500))
    b.feed(frame_curve.inputs["Radius"], b.math("MULTIPLY", shown_frame, 2.0, x=2600, y=6400))
    frame_profile = b.node("GeometryNodeCurvePrimitiveCircle", 2600, 7600, mode="RADIUS")
    b.feed(frame_profile.inputs["Resolution"], gi.outputs["Wire Resolution"])
    b.feed(frame_profile.inputs["Radius"], gi.outputs["Wire Radius"])
    frame_tube = b.curve_to_mesh(b.store(frame_curve.outputs["Curve"], ATTR_EDGE, 0.85, x=2600, y=7300),
                                 frame_profile.outputs["Curve"], x=2800, y=7300)
    frame_mat = b.node("GeometryNodeSetMaterial", 3000, 7300)
    b.feed(frame_mat.inputs["Geometry"], frame_tube)
    b.feed(frame_mat.inputs["Material"], gi.outputs["Wire Material"])
    framing = b.boolean("AND", gi.outputs["Clamp"], b.boolean("AND", b.compare("GREATER_THAN", p, 0.0, x=3000, y=7000),
                                                             b.compare("LESS_THAN", p, 1.05, x=3000, y=6850),
                                                             x=3200, y=6950), x=3400, y=7000)
    frames = b.switch("GEOMETRY", framing, None, frame_mat.outputs["Geometry"], x=3600, y=7300)

    # --- Ghosts (Kamen Rider Decade): see-through copies of the new outfit stand around the body, printed from the feet
    # up, and converge into it, each turning a little; where they meet (p = 1) the outfit is there with a flash.
    whole = b.store(geo, ATTR_EDGE, b.math("MAXIMUM", b.switch("FLOAT", gi.outputs["Edge Glow"], 0.0,
                                                                b.math("POWER", flare, 0.125, x=1400, y=8600),
                                                                x=1600, y=8600), flash, x=1800, y=8600),
                    x=1800, y=8800)
    merged = b.compare("GREATER_EQUAL", p, 1.0, x=1600, y=8400)
    real = b.switch("GEOMETRY", merged, None, whole, x=2000, y=8800)
    ghost = b.delete(geo, b.compare("GREATER_THAN", rise, scan, x=1400, y=9200), "POINT", x=1600, y=9400)
    ghost = b.store(ghost, ATTR_EDGE, printing, x=1800, y=9400)
    ghost = b.store(ghost, ATTR_HOLO, b.switch("FLOAT", gi.outputs["Hologram"], 0.0, 0.5, x=1800, y=9200),
                    x=2000, y=9400)
    index = b.node("GeometryNodeInputIndex", 1400, 10000).outputs[0]
    g_rnd, g_color = b.white_noise(b.combine(index, 0.37, 0.71, x=1600, y=10000), x=1800, y=10000)
    count = gi.outputs["Ghost Count"]
    # spread around the sides and the back: the 70 degrees in front of the model (-Y) stay clear
    gap = math.radians(70.0)
    angle = b.math("MULTIPLY_ADD", b.math("DIVIDE", b.math("ADD", index, 0.5, x=1600, y=10400),
                                          b.math("MAXIMUM", count, 1.0, x=1600, y=10300), x=1800, y=10300),
                   2.0 * math.pi - gap, -0.5 * math.pi + 0.5 * gap, x=2000, y=10300)
    # converging over the last 80%, faster and faster
    gather = b.map_range(p, 0.2, 1.0, x=1800, y=10600)
    out = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", gather, gather, x=2000, y=10600), x=2200, y=10600)
    reach_out = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Ghost Distance"],
                                          b.math("MULTIPLY_ADD", g_rnd, 0.5, 0.75, x=2000, y=10800), x=2200, y=10800),
                       out, x=2400, y=10700)
    _gx, _gy, g_lift = b.split_xyz(g_color, x=1800, y=10450)
    spot = b.vmath("SCALE", b.combine(b.math("COSINE", angle, x=2200, y=10350), b.math("SINE", angle, x=2200, y=10200),
                                      b.math("MULTIPLY_ADD", g_lift, 0.3, -0.15, x=2200, y=10050), x=2400, y=10300),
                   scale=reach_out, x=2600, y=10400)
    points = b.node("GeometryNodePoints", 2600, 10000)
    b.feed(points.inputs["Count"], count)
    b.feed(points.inputs["Position"], spot)
    copies = b.node("GeometryNodeInstanceOnPoints", 2800, 9600)
    b.feed(copies.inputs["Points"], points.outputs["Geometry"])
    b.feed(copies.inputs["Instance"], ghost)
    # each turns about its own middle (the body's middle, carried out with it), back to facing the front as it arrives
    centre = b.vmath("SCALE", b.vmath("ADD", lo, hi, x=2600, y=9200), scale=0.5, x=2800, y=9200)
    turn = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY_ADD", g_rnd, 1.2, -0.6, x=2800, y=9000), out,
                                     x=3000, y=9000), 1.0, x=3200, y=9000)
    spun = b.node("GeometryNodeRotateInstances", 3000, 9600)
    b.feed(spun.inputs["Instances"], copies.outputs["Instances"])
    b.feed(spun.inputs["Rotation"], b.combine(0.0, 0.0, turn, x=3200, y=9200))
    b.feed(spun.inputs["Pivot Point"], b.vmath("ADD", centre, b.node("GeometryNodeInputPosition", 2800, 8900).outputs[0],
                                               x=3000, y=8900))
    spun.inputs["Local Space"].default_value = False
    gathering = b.boolean("AND", b.compare("GREATER_THAN", p, 0.0, x=3000, y=8700),
                          b.compare("LESS_THAN", p, 1.0, x=3000, y=8550), x=3200, y=8650)
    ghosts = b.switch("GEOMETRY", gathering, None, spun.outputs["Instances"], x=3400, y=9600)
    suit = b.switch("GEOMETRY", gi.outputs["Ghosts"], suit, b.join([real, ghosts], x=3600, y=9000), x=6200, y=1000)

    # --- Evolution flash: no front; the outfits show in turn (the old one by the Base group), faster and faster,
    # glowing brighter until they are pure light, and from the moment the new one stays.
    evolve_new, evolve_glow = _evolve(b, p, 4000, 10600)
    evolved = b.switch("GEOMETRY", evolve_new, None, b.store(geo, ATTR_EDGE, evolve_glow, x=5800, y=10400),
                       x=6000, y=10400)
    suit = b.switch("GEOMETRY", gi.outputs["Evolve"], suit, evolved, x=6250, y=1000)
    # --- Smoke puff: the new outfit is there at the moment, hidden by a puff of smoke.
    suit = b.switch("GEOMETRY", gi.outputs["Poof"], suit, real, x=6300, y=1000)
    # --- Swap (all at once at the moment) and the lotus (inside the shut bud): the same.
    suit = b.switch("GEOMETRY", b.boolean("OR", gi.outputs["Swap"], gi.outputs["Lotus"], x=6200, y=1300), suit, real,
                    x=6325, y=1000)
    smoke = _smoke(b, gi, geo, p, me, 4000, 11400)
    # --- Rising from the shadow: the new outfit stands up out of the black shadow the old one sank into.
    risen = b.delete(geo, b.compare("LESS_THAN", p, 0.5, x=4000, y=12600), "POINT", x=4200, y=12800)
    risen = _shadow_place(b, gi, me, risen, geo, anchor, _shadow_amount(b, geo, anchor, p, True, 4000, 13200), 4400,
                          12800)
    suit = b.switch("GEOMETRY", gi.outputs["Shadow"], suit, risen, x=6350, y=1000)
    # --- Transporter beam: the new outfit shimmers in a few faces at a time, glowing, inside a column of light.
    beam_shown, beam_glow = _beam_faces(b, gi, anchor, p, 4000, 22000)[1]
    beamed = b.delete(geo, b.boolean("NOT", beam_shown, x=6400, y=22000), "FACE", x=6600, y=22000)
    beamed = b.store(beamed, ATTR_EDGE, b.math("MAXIMUM", b.on_domain(beam_glow, "FACE", x=6600, y=21800), flash,
                                               x=6800, y=21800), x=6800, y=22000)
    suit = b.switch("GEOMETRY", gi.outputs["Beam"], suit, beamed, x=6375, y=1000)
    column = _beam_column(b, gi, geo, p, me, 4000, 24000)

    # --- Scales (Mystique): the new outfit turns in scale by scale, each scale the second half of its turn (the old
    # outfit shows the first): edge-on to flat, glinting as it goes.
    scales = _flip(b, gi, field_group, geo, d, field["Path"], radius, None, True, gi.outputs["Edge Glow"], -1000,
                   12000)
    scales = b.store(scales, ATTR_EDGE, b.math("MAXIMUM", b.named_attribute(ATTR_EDGE, "FLOAT", x=6200, y=11700)[0],
                                               flash, x=6400, y=11700), x=6600, y=12000)
    scales = b.switch("GEOMETRY", gi.outputs["Undersuit"], scales, b.store(scales, ATTR_LAYER, under, x=6800,
                                                                          y=12200), x=7000, y=12000)
    scales = mark_cut(scales, 7200, 12000)
    suit = b.switch("GEOMETRY", gi.outputs["Scales"], suit, scales, x=6400, y=1000)

    # --- Armour plates (Mark 50): behind the edge the suit's plates rise and settle back one by one.
    plated = _flip(b, gi, field_group, suit, d, field["Path"], radius, None, True, gi.outputs["Edge Glow"], 6000,
                   16000, plates=True)
    # (1.39) the awakening's light in the seams: a copy of the outfit a little inside it, glowing, from Awake At on
    seam = b.node("GeometryNodeSetMaterial", 6200, 20000)
    b.feed(seam.inputs["Geometry"], b.set_position(suit, b.vmath("SCALE", b.node(
        "GeometryNodeInputNormal", 5800, 20200).outputs[0], scale=b.math("MULTIPLY", gi.outputs["Seam Depth"], -1.0,
                                                                        x=5800, y=20400), x=6000, y=20300),
        x=6000, y=20000))
    b.feed(seam.inputs["Material"], gi.outputs["Seam Material"])
    seam_on = b.boolean("AND", gi.outputs["Seam Glow"], b.compare("GREATER_THAN", radius, gi.outputs["Awake At"],
                                                                   x=6200, y=20400), x=6400, y=20300)
    plated = b.join([plated, b.switch("GEOMETRY", seam_on, None, _remove_attributes(
        b, seam.outputs["Geometry"], (ATTR_EDGE,), 6400, 20000), x=6800, y=20000)], x=7000, y=16000)
    suit = b.switch("GEOMETRY", gi.outputs["Plates"], suit, plated, x=6450, y=1000)

    # --- Line art / ink wash: the new outfit shows as a drawing (with line art also ahead of the edge) and takes on its
    # colours behind the edge like watercolour (materials draw it from disperse_paint: 1 a drawing .. 0 its colours),
    # outlined by an inverted hull (a copy pushed out along the normals, faces flipped; its material hides front faces)
    # that thins out as the colour comes.
    paint = b.map_range(d, b.math("SUBTRACT", radius, gi.outputs["Paint Width"], x=6400, y=13800), radius, x=6600,
                        y=13800)
    painted = b.store(suit, ATTR_PAINT, paint, x=6800, y=13600)
    hull = b.separate(painted, b.compare("GREATER_THAN", b.on_domain(paint, "FACE", x=6800, y=14000), 0.02, x=7000,
                                         y=14000), "FACE", x=7000, y=13800)[0]
    hull = b.set_position(hull, b.vmath("SCALE", normal, scale=b.math(
        "MULTIPLY", gi.outputs["Outline Width"], b.math("MULTIPLY", paint, 3.0, x=7000, y=14400, clamp=True), x=7200,
        y=14300), x=7400, y=14200), x=7600, y=13800)
    flip = b.node("GeometryNodeFlipFaces", 7800, 13800)
    b.feed(flip.inputs["Mesh"], hull)
    inked = b.node("GeometryNodeSetMaterial", 8000, 13800)
    b.feed(inked.inputs["Geometry"], flip.outputs["Mesh"])
    b.feed(inked.inputs["Material"], gi.outputs["Outline Material"])
    # (drawings only: the digital rain has no outline)
    drawn = b.boolean("AND", b.compare("GREATER_THAN", gi.outputs["Outline Width"], 0.0, x=8000, y=14100),
                      b.compare("LESS_THAN", gi.outputs["Paint Style"], 2.5, x=8000, y=14250), x=8200, y=14150)
    outlined = b.switch("GEOMETRY", drawn, painted, b.join([painted, inked.outputs["Geometry"]], x=8200, y=13700),
                        x=8400, y=13600)
    suit = b.switch("GEOMETRY", b.compare("GREATER_THAN", gi.outputs["Paint Style"], 0.5, x=6400, y=1300), suit,
                    outlined, x=6500, y=1000)
    # The digital rain scrolls with the frame (the material reads it).
    suit = b.switch("GEOMETRY", gi.outputs["Code"], suit, b.store(suit, ATTR_FRAME, b.node(
        "GeometryNodeInputSceneTime", 6400, 1500).outputs["Frame"], x=6500, y=1500), x=6550, y=1000)
    # (1.42) the creature turning back into her: gone outside the shrinking ball (from its hands, feet and head in;
    # the drops and strands above are made from it as it was)
    h_rest, h_has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=6400, y=1800)
    h_far = b.vmath("DISTANCE", b.switch("VECTOR", h_has_rest, b.node("GeometryNodeInputPosition", 6400, 1950)
                                         .outputs[0], h_rest, x=6600, y=1850), gi.outputs["Retract Centre"], x=6800,
                    y=1850)
    h_out = b.boolean("AND", b.compare("GREATER_THAN", h_far, r_ball, x=7000, y=1850),
                      b.compare("GREATER_THAN", r_u, 0.0, x=7000, y=2000), x=7200, y=1900)
    suit = b.switch("GEOMETRY", b.boolean("AND", gi.outputs["Retract Hide"], b.compare(
        "GREATER_THAN", gi.outputs["Retract Frames"], 0.5, x=7000, y=2150), x=7200, y=2100), suit,
        b.delete(suit, h_out, "POINT", x=7400, y=1900), x=7600, y=1000)

    # --- Wire layer: keep a band around the boundary.
    t = b.math("SUBTRACT", d, radius, x=-700, y=-500)
    too_deep = b.compare("LESS_THAN", t, b.math("MULTIPLY", gi.outputs["Wire Inner"], -1.0, x=-700, y=-700),
                         x=-450, y=-550)
    too_far = b.compare("GREATER_THAN", t, gi.outputs["Wire Outer"], x=-450, y=-750)
    band = b.delete(geo, b.boolean("OR", too_deep, too_far, x=-250, y=-600), "FACE", x=-50, y=-450)
    tri = b.node("GeometryNodeTriangulate", 150, -350)
    b.feed(tri.inputs["Mesh"], band)
    dual = b.node("GeometryNodeDualMesh", 350, -350)
    b.feed(dual.inputs["Mesh"], tri.outputs["Mesh"])
    band = b.switch("GEOMETRY", gi.outputs["Hex Wire"], band, dual.outputs["Dual Mesh"], x=550, y=-450)

    # Thickest at the boundary, tapering to both ends of the band.
    bump_in = b.map_range(t, b.math("MULTIPLY", gi.outputs["Wire Inner"], -1.0, x=150, y=-900), 0.0,
                          x=350, y=-850)
    bump_out = b.map_range(t, 0.0, gi.outputs["Wire Outer"], 1.0, 0.0, x=350, y=-1100)
    bump = b.math("MINIMUM", bump_in, bump_out, x=550, y=-950)
    # Ride on top of the suit lip, then fall back onto the old outfit ahead of it.
    flare = b.math("MINIMUM", grad, bump_out, x=550, y=-1150)
    lift = b.math("MULTIPLY_ADD", flare, gi.outputs["Edge Push"], gi.outputs["Wire Lift"], x=750, y=-1100)
    band = b.set_position(band, b.vmath("SCALE", normal, scale=lift, x=950, y=-1000), x=950, y=-450)

    curve = b.node("GeometryNodeMeshToCurve", 1150, -450)
    b.feed(curve.inputs["Mesh"], band)
    radius_node = b.node("GeometryNodeSetCurveRadius", 1350, -450)
    b.feed(radius_node.inputs["Curve"], curve.outputs["Curve"])
    # On a beat the wires swell and flare.
    b.feed(radius_node.inputs["Radius"], b.math("MULTIPLY", bump, b.math("MULTIPLY_ADD", beat, 0.6, 1.0, x=1150,
                                                                         y=-650), x=1350, y=-650))
    curve_out = b.store(radius_node.outputs["Curve"], ATTR_EDGE,
                        b.math("MULTIPLY", bump, b.math("MULTIPLY_ADD", beat, 0.5, 1.0, x=1350, y=-800),
                               x=1550, y=-800), x=1550, y=-450)
    profile = b.node("GeometryNodeCurvePrimitiveCircle", 1550, -750, mode="RADIUS")
    b.feed(profile.inputs["Resolution"], gi.outputs["Wire Resolution"])
    b.feed(profile.inputs["Radius"], gi.outputs["Wire Radius"])
    tube = b.curve_to_mesh(curve_out, profile.outputs["Curve"], x=1750, y=-450)
    mat = b.node("GeometryNodeSetMaterial", 1950, -450)
    b.feed(mat.inputs["Geometry"], tube)
    b.feed(mat.inputs["Material"], gi.outputs["Wire Material"])
    timeline = b.boolean("OR", b.boolean("OR", gi.outputs["Evolve"], gi.outputs["Poof"], x=1150, y=100),
                         b.boolean("OR", gi.outputs["Shadow"], gi.outputs["Beam"], x=1150, y=250), x=1350, y=100)
    timeline = b.boolean("OR", timeline, b.boolean("OR", gi.outputs["Swap"], gi.outputs["Lotus"], x=1150, y=400),
                         x=1400, y=250)
    wire_on = b.boolean("AND", gi.outputs["Wire"], b.boolean("NOT", timeline, x=1550, y=100), x=1750, y=150)
    wire_on = b.boolean("AND", wire_on, b.boolean("NOT", b.boolean("OR", gi.outputs["Clamp"],
                                                                                gi.outputs["Ghosts"], x=1550, y=-50),
                                                             x=1750, y=-50), x=1950, y=-50)
    wire = b.switch("GEOMETRY", wire_on, None, mat.outputs["Geometry"], x=1950, y=-150)
    # (1.43: none on a new model dropping from the sky, whole: no edge runs over it)
    wire = b.switch("GEOMETRY", b.compare("LESS_THAN", gi.outputs["Whole From"], 1e8, x=1950, y=-300), wire, None,
                    x=2050, y=-200)

    # --- Sparkle burst with the finale: stars shoot out of the whole outfit (or where the light sweep passes),
    # twinkle and fade. The switch condition is a single value, so none of this is evaluated outside the finale.
    window = b.boolean("AND", b.compare("GREATER_THAN", finale_t, 0.0, x=900, y=-2450),
                       b.compare("LESS_THAN", finale_t, 1.0, x=900, y=-2600), x=1100, y=-2500)
    bursting = b.boolean("AND", b.boolean("AND", gi.outputs["Finale"], gi.outputs["Sparkles"], x=1100, y=-2350),
                         window, x=1300, y=-2400)
    chance = b.math("MULTIPLY", b.node("GeometryNodeInputMeshFaceArea", 900, -2800).outputs[0],
                    gi.outputs["Sparkle Density"], x=1100, y=-2800)
    face_seed = b.on_domain(anchor, "FACE", "FLOAT_VECTOR", x=900, y=-3000)
    lottery = b.white_noise(b.vmath("ADD", b.vmath("SCALE", face_seed, scale=2.93, x=1100, y=-3000),
                                    (5.0, 11.0, 23.0), x=1300, y=-3000), x=1500, y=-3000)[0]
    src = b.store(geo, ATTR_PICK, b.compare("LESS_THAN", lottery, chance, x=1500, y=-2850), "BOOLEAN", "FACE",
                  x=1100, y=-2600)
    # Leave behind: a star bursts out of where the body was when it was born (recorded per vertex, launch.py), along
    # the normal it had there; the faces are picked before they move, so the same stars come out.
    star_launch, has_star_launch = _recorded(b, space, has_space, ATTR_LAUNCH, 300, -5600)
    src = b.switch("GEOMETRY", gi.outputs["Leave Behind"], src,
                   b.set_position(src, selection=has_star_launch, position=star_launch, x=1200, y=-2450),
                   x=1300, y=-2550)
    src = b.store(src, ATTR_NORMAL, normal, "FLOAT_VECTOR", "FACE", x=1500, y=-2600)
    to_points = b.node("GeometryNodeMeshToPoints", 1700, -2700, mode="FACES")
    b.feed(to_points.inputs["Mesh"], src)
    b.feed(to_points.inputs["Selection"], b.named_attribute(ATTR_PICK, "BOOLEAN", x=1500, y=-3150)[0])
    # Each star's own time: all of them start with the flash; with the sweep a star starts when the light
    # reaches it and lives for the rest of the finale.
    birth = b.math("MULTIPLY", b.math("DIVIDE", field["Path"], sweep_span, x=1700, y=-2400, clamp=True), SWEEP_SHARE,
                   x=1900, y=-2400)
    birth = b.switch("FLOAT", gi.outputs["Finale Sweep"], 0.0, birth, x=2100, y=-2400)
    life = b.switch("FLOAT", gi.outputs["Finale Sweep"], 1.0, 1.0 - SWEEP_SHARE, x=2100, y=-2550)
    star_t = b.math("DIVIDE", b.math("SUBTRACT", finale_t, birth, x=2300, y=-2400), life, x=2500, y=-2450)
    unborn = b.boolean("OR", b.compare("LESS_EQUAL", star_t, 0.0, x=2700, y=-2350),
                       b.compare("GREATER_EQUAL", star_t, 1.0, x=2700, y=-2500), x=2900, y=-2400)
    born = b.delete(to_points.outputs["Points"], unborn, "POINT", x=2000, y=-2700)
    burst_t = b.math("MULTIPLY", star_t, 1.0, x=2700, y=-2650, clamp=True)
    # On the points: rest position and the stored normal came along from the faces.
    point_normal = b.named_attribute(ATTR_NORMAL, "FLOAT_VECTOR", x=1700, y=-3200)[0]
    srnd, srnd_color = b.white_noise(b.vmath("SCALE", anchor, scale=4.17, x=1700, y=-3400), x=1900, y=-3400)
    spread = b.vmath("SCALE", b.vmath("SUBTRACT", srnd_color, (0.5, 0.5, 0.5), x=2100, y=-3400), scale=1.4,
                     x=2300, y=-3400)
    # spread and lift are world directions (a turning model does not swing the stars round)
    lift = _unrotate(b, me, b.vmath("ADD", spread, (0.0, 0.0, 0.35), x=2500, y=-3450), 2700, -3450)
    heading = b.vmath("NORMALIZE", b.vmath("ADD", point_normal, lift, x=2700, y=-3300), x=2900, y=-3300)
    shot = b.math("SUBTRACT", 1.0, b.math("POWER", b.math("SUBTRACT", 1.0, burst_t, x=2100, y=-3600), 3.0,
                                          x=2300, y=-3600), x=2500, y=-3600)
    travel = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Sparkle Distance"], shot, x=2700, y=-3600),
                    b.math("ADD", srnd, 0.5, x=2700, y=-3750), x=2900, y=-3650)
    pts = b.set_position(born, b.vmath("SCALE", heading, scale=travel, x=3100, y=-3400), x=3300, y=-2700)
    stars = _remove_attributes(b, pts, (ATTR_NORMAL, ATTR_PICK), 3500, -2700)
    # Stars face the front (MMD models and cameras look along Y; the world's, also when the model turns), each spun on
    # its own.
    cx, cy, _cz = b.split_xyz(srnd_color, x=2900, y=-3900)
    rotation = b.combine(b.math("MULTIPLY_ADD", cx, 0.6, math.pi / 2 - 0.3, x=3100, y=-3850),
                         b.math("MULTIPLY_ADD", srnd, 2.0 * math.pi, b.math("MULTIPLY", burst_t, 3.0, x=2900, y=-4100),
                                x=3100, y=-4000),
                         b.math("MULTIPLY_ADD", cy, 0.6, -0.3, x=3100, y=-4150), x=3300, y=-3950)
    frame = b.node("GeometryNodeInputSceneTime", 2900, -4300).outputs["Frame"]
    phase = b.math("MULTIPLY_ADD", frame, 1.1, b.math("MULTIPLY", srnd, 2.0 * math.pi, x=2900, y=-4450),
                   x=3100, y=-4350)
    twinkle = b.math("MULTIPLY_ADD", b.math("SINE", phase, x=3300, y=-4350), 0.3, 0.7, x=3500, y=-4350)
    grow = b.math("MULTIPLY", b.map_range(burst_t, 0.0, 0.06, x=3300, y=-4550),
                  b.math("POWER", b.math("SUBTRACT", 1.0, burst_t, x=3300, y=-4750), 1.5, x=3500, y=-4750),
                  x=3700, y=-4600)
    size = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Sparkle Size"], grow, x=3700, y=-4400), twinkle,
                  x=3900, y=-4400)
    size = b.math("MULTIPLY", size, b.math("MULTIPLY_ADD", srnd, 0.8, 0.6, x=3900, y=-4600), x=4100, y=-4450)
    size = b.math("MULTIPLY", size, b.math("MULTIPLY_ADD", beat, 0.5, 1.0, x=4100, y=-4650), x=4300, y=-4500)
    info = b.node("GeometryNodeObjectInfo", 3500, -3000, transform_space="ORIGINAL")
    b.feed(info.inputs["Object"], gi.outputs["Sparkle Object"])
    on_points = b.node("GeometryNodeInstanceOnPoints", 3800, -2700)
    b.feed(on_points.inputs["Points"], stars)
    b.feed(on_points.inputs["Instance"], info.outputs["Geometry"])
    b.feed(on_points.inputs["Rotation"], rotation)
    b.feed(on_points.inputs["Scale"], size)
    sparkles = b.switch("GEOMETRY", bursting, None, _world_instances(b, on_points.outputs["Instances"], me, 4000, -2700),
                        x=4900, y=-2500)

    # Symbiote: with no old outfit the tendrils run over the new one (the skeleton is bound to its original vertices).
    aged = b.store(source, ATTR_AGE, b.math("SUBTRACT", radius, d, x=1300, y=-4300), x=1500, y=-4200)
    venom = _venom(b, gi, venom_group, aged, 1700, -4200)
    # Lightning: arcs crackling along the edge, the strike at the start.
    arcs = _arcs(b, gi, geo, d, radius, beat, 4000, 27000)
    strike = _strike(b, gi, radius, me, 4000, 30000)
    # 1.10: the lotus round the body, flames on the new outfit, the shockwave on the floor, the soul rings (the lotus,
    # the shockwave and the rings are sized by the whole model at rest, its locked parts too: head to toe)
    lotus = _lotus(b, gi, source, p, beat, 4000, 34000)
    flames = _flames(b, gi, suit, d, radius, me, 4000, 42000)
    shock = _shockwave(b, gi, source, radius, 4000, 46000)
    soul = _soul_rings(b, gi, source, radius, beat, 4000, 50000)

    # 1.41: the splat storm's dots coming down onto her, the blocks falling into place (_dots)
    dots_new = _dots(b, gi, geo, b.math("SUBTRACT", radius, d, x=3800, y=60000), anchor, True, 4000, 60000)

    join = b.node("GeometryNodeJoinGeometry", 2000, 250)
    for part in (wire, suit, sparkles, venom, frames, smoke, column, arcs, strike, lotus, flames, shock, soul,
                 dots_new):
        b.feed(join.inputs["Geometry"], part)
    # 1.12: the spirit self (the Dharma form, three heads and six arms) of what the new outfit shows
    spirit = _spirit(b, gi, geo, me, radius, 4000, 56000)
    steam = _steam(b, gi, source, me, 4000, 64000)  # (1.43: steam off the new model)
    b.feed(go.inputs["Geometry"], b.join([_toon(b, gi, join.outputs["Geometry"], True, 2200, 4000), spirit,
                                          retract_drops, retract_strands, steam, lock_sparks, lock_steam], x=2400,
                                         y=250))
    return ng


def _steam(b, gi, geometry, me, x, y):
    """(1.43) Steam off the new model (身上冒蒸汽, STEAM_INPUTS): points spread over all of it (Steam Density), each a
    puff born at its own time in the window from Steam From over Steam Frames and living STEAM_LIFE of it: it rises
    off the surface and up the world (Steam Rise), swells to Steam Size and clears (ATTR_SMOKE on the instances, the
    smoke's materials read it). Nothing outside the window or without Steam Density."""
    frame = b.switch("FLOAT", gi.outputs["Effect Clock"], b.node("GeometryNodeInputSceneTime", x, y + 300)
                     .outputs["Frame"], gi.outputs["Effect Time"], x=x + 200, y=y + 300)
    spread = b.node("GeometryNodeDistributePointsOnFaces", x, y, distribute_method="RANDOM")
    b.feed(spread.inputs["Mesh"], geometry)
    b.feed(spread.inputs["Density"], gi.outputs["Steam Density"])
    spread.inputs["Seed"].default_value = 41
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=x, y=y - 300)
    here = b.node("GeometryNodeInputPosition", x, y - 450).outputs[0]
    still = b.switch("VECTOR", has_rest, here, rest, x=x + 200, y=y - 350)
    when = b.white_noise(b.vmath("SCALE", still, scale=5.3, x=x + 400, y=y - 350), x=x + 600, y=y - 350)[0]
    big = b.white_noise(b.vmath("SCALE", still, scale=9.1, x=x + 400, y=y - 500), x=x + 600, y=y - 500)[0]
    frames = gi.outputs["Steam Frames"]
    life = b.math("MAXIMUM", b.math("MULTIPLY", frames, STEAM_LIFE, x=x + 400, y=y - 700), STEAM_SHORTEST, x=x + 600,
                  y=y - 700)
    born = b.math("MULTIPLY_ADD", when, b.math("MAXIMUM", b.math("SUBTRACT", frames, life, x=x + 800, y=y - 750), 0.0,
                                               x=x + 1000, y=y - 750), gi.outputs["Steam From"], x=x + 1200, y=y - 700)
    age = b.math("DIVIDE", b.math("SUBTRACT", frame, born, x=x + 1400, y=y - 600), life, x=x + 1600, y=y - 650)
    alive = b.boolean("AND", b.compare("GREATER_THAN", age, 0.0, x=x + 1800, y=y - 550),
                      b.compare("LESS_THAN", age, 1.0, x=x + 1800, y=y - 700), x=x + 2000, y=y - 600)
    live = b.delete(spread.outputs["Points"], b.boolean("NOT", alive, x=x + 2200, y=y - 600), "POINT", x=x + 2400, y=y)
    t = b.math("MINIMUM", b.math("MAXIMUM", age, 0.0, x=x + 1800, y=y - 900), 1.0, x=x + 2000, y=y - 900)
    size = gi.outputs["Steam Size"]
    up = _unrotate(b, me, (0.0, 0.0, 1.0), x + 1800, y - 1100)
    off = b.vmath("ADD", b.vmath("SCALE", spread.outputs["Normal"], scale=b.math("MULTIPLY", size, b.math(
        "MULTIPLY_ADD", t, 0.8, 0.3, x=x + 2000, y=y - 1250), x=x + 2200, y=y - 1250), x=x + 2400, y=y - 1250),
        b.vmath("SCALE", up, scale=b.math("MULTIPLY", gi.outputs["Steam Rise"], b.math("POWER", t, 0.8, x=x + 2000,
                                                                                         y=y - 1400),
                                         x=x + 2200, y=y - 1400), x=x + 2400, y=y - 1400), x=x + 2600, y=y - 1300)
    puffs = b.set_position(live, offset=off, x=x + 2600, y=y)
    scale = b.math("MULTIPLY", b.math("MULTIPLY", size, b.math("MULTIPLY_ADD", big, 0.8, 0.6, x=x + 2400, y=y - 1600),
                                      x=x + 2600, y=y - 1600),
                   b.math("MULTIPLY_ADD", b.math("SQRT", t, x=x + 2400, y=y - 1750), 0.7, 0.3, x=x + 2600,
                          y=y - 1750), x=x + 2800, y=y - 1650)
    ball = b.node("GeometryNodeMeshIcoSphere", x + 2600, y + 300)
    ball.inputs["Radius"].default_value = 1.0
    ball.inputs["Subdivisions"].default_value = 2
    smooth = b.node("GeometryNodeSetShadeSmooth", x + 2800, y + 300)
    b.feed(smooth.inputs[0], ball.outputs["Mesh"])
    material = b.node("GeometryNodeSetMaterial", x + 3000, y + 300)
    b.feed(material.inputs["Geometry"], smooth.outputs[0])
    b.feed(material.inputs["Material"], gi.outputs["Steam Material"])
    cloud = b.node("GeometryNodeInstanceOnPoints", x + 3200, y)
    b.feed(cloud.inputs["Points"], puffs)
    b.feed(cloud.inputs["Instance"], material.outputs["Geometry"])
    b.feed(cloud.inputs["Scale"], scale)
    clearing = b.store(cloud.outputs["Instances"], ATTR_SMOKE, b.map_range(t, 0.35, 1.0, x=x + 3000, y=y - 300,
                                                                           smooth=True),
                       domain="INSTANCE", x=x + 3400, y=y)
    on = b.boolean("AND", b.compare("GREATER_THAN", frames, 0.5, x=x + 3200, y=y + 500),
                   b.compare("GREATER_THAN", gi.outputs["Steam Density"], 0.0, x=x + 3200, y=y + 350), x=x + 3400,
                   y=y + 450)
    window = b.boolean("AND", b.compare("GREATER_THAN", frame, gi.outputs["Steam From"], x=x + 3400, y=y + 700),
                       b.compare("LESS_THAN", frame, b.math("ADD", gi.outputs["Steam From"], frames, x=x + 3200,
                                                             y=y + 850), x=x + 3400, y=y + 850), x=x + 3600, y=y + 750)
    return b.switch("GEOMETRY", b.boolean("AND", on, window, x=x + 3800, y=y + 600), None, clearing, x=x + 4000, y=y)


def _snap_strands(b, gi, suit, me, frame, ball, x, y):
    """(1.35) Strands of goo left stretched between her limbs' far ends and the edge as the goo snaps back
    (RIDGE_INPUTS: the ball the coat is left in shrinks to nothing; `ball` its radius now, `frame` the effect's frame):
    points spread over the coat out at its far ends (SNAP_STRANDS[0] of the ball's reach from the centre or farther),
    each from the frame the edge passes it a strand from where it is to where the edge is on its way in (in her rest
    pose on the line to the centre as far out as the ball's radius: the coat's point nearest to that, where it is
    now), thinning as the edge rushes in, sagging, snapping once as long as Strand Snap (give or take) - or when the
    goo is all in - its free end flying back to the edge in SNAP_STRANDS[3] frames. Nothing without Retract Strands
    or outside that time."""
    recoil = SNAP_STRANDS[3]
    on = b.boolean("AND", b.compare("GREATER_THAN", gi.outputs["Retract Strands"], 0.0, x=x, y=y),
                   b.compare("GREATER_THAN", gi.outputs["Retract Frames"], 0.5, x=x, y=y - 150), x=x + 200, y=y - 50)
    window = b.boolean("AND", b.compare("GREATER_THAN", frame, gi.outputs["Retract At"], x=x, y=y - 300),
                       b.compare("LESS_THAN", frame, b.math("ADD", b.math(
                           "ADD", gi.outputs["Retract At"], gi.outputs["Retract Frames"], x=x - 200, y=y - 450),
                           recoil, x=x, y=y - 450), x=x + 200, y=y - 400), x=x + 400, y=y - 350)
    on = b.boolean("AND", on, window, x=x + 600, y=y - 200)
    reach = b.math("MAXIMUM", gi.outputs["Retract Reach"], 1e-6, x=x, y=y - 600)
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=x, y=y - 750)
    rest = b.switch("VECTOR", has_rest, b.node("GeometryNodeInputPosition", x, y - 900).outputs[0], rest, x=x + 200,
                    y=y - 800)
    far = b.compare("GREATER_THAN", b.vmath("DISTANCE", rest, gi.outputs["Retract Centre"], x=x + 400, y=y - 800),
                    b.math("MULTIPLY", reach, SNAP_STRANDS[0], x=x + 400, y=y - 950), x=x + 600, y=y - 850)
    spread = b.node("GeometryNodeDistributePointsOnFaces", x + 800, y - 600, distribute_method="RANDOM")
    b.feed(spread.inputs["Mesh"], suit)
    b.feed(spread.inputs["Selection"], far)
    b.feed(spread.inputs["Density"], gi.outputs["Retract Strands"])
    spread.inputs["Seed"].default_value = 53
    # each point: when the edge passes it, when its strand snaps (rest lengths: as far in as the edge has come), how far
    # its free end has flown back
    away = b.vmath("SUBTRACT", rest, gi.outputs["Retract Centre"], x=x + 1000, y=y - 800)
    dist = b.math("MAXIMUM", b.vmath("LENGTH", away, x=x + 1200, y=y - 800), 1e-6, x=x + 1400, y=y - 800)
    rnd = b.white_noise(b.vmath("SCALE", rest, scale=17.3, x=x + 1000, y=y - 1000), x=x + 1200, y=y - 1000)[0]
    snap = b.math("MULTIPLY", gi.outputs["Strand Snap"], b.math("MULTIPLY_ADD", rnd, 0.8, 0.6, x=x + 1400, y=y - 1050),
                  x=x + 1600, y=y - 1050)

    def at_radius(left, xx, yy):  # (the frame the ball's radius is down to `left`: Reach (1 - u^2) = left)
        u = b.math("SQRT", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("DIVIDE", left, reach, x=xx, y=yy),
                                                    x=xx + 200, y=yy), 0.0, x=xx + 400, y=yy), x=xx + 600, y=yy)
        return b.math("MULTIPLY_ADD", b.math("MINIMUM", u, 1.0, x=xx + 800, y=yy), gi.outputs["Retract Frames"],
                      gi.outputs["Retract At"], x=xx + 1000, y=yy)

    born = at_radius(dist, x + 1600, y - 1200)
    snapped = at_radius(b.math("SUBTRACT", dist, snap, x=x + 1400, y=y - 1350), x + 1600, y - 1350)
    flown = b.map_range(frame, snapped, b.math("ADD", snapped, recoil, x=x + 2800, y=y - 1400), x=x + 3000,
                        y=y - 1350, smooth=True)
    live = b.delete(spread.outputs["Points"], b.boolean("NOT", b.boolean(
        "AND", b.compare("GREATER_THAN", frame, born, x=x + 3000, y=y - 1100),
        b.compare("LESS_THAN", flown, 1.0, x=x + 3000, y=y - 1250), x=x + 3200, y=y - 1150), x=x + 3400, y=y - 1150),
        "POINT", x=x + 3600, y=y - 600)
    # where the edge is on its way in, where it is now: the coat's point nearest to it in her rest pose
    posed = b.store(suit, "mmdd_posed", b.node("GeometryNodeInputPosition", x + 1000, y - 1600).outputs[0],
                    data_type="FLOAT_VECTOR", x=x + 1200, y=y - 1550)
    at_rest = b.set_position(posed, position=rest, x=x + 1400, y=y - 1550)
    edge_rest = b.vmath("ADD", gi.outputs["Retract Centre"], b.vmath("SCALE", away, scale=b.math(
        "DIVIDE", b.math("MAXIMUM", ball, 0.0, x=x + 3200, y=y - 1800), dist, x=x + 3400, y=y - 1800),
        x=x + 3600, y=y - 1750), x=x + 3800, y=y - 1700)
    nearest = b.node("GeometryNodeSampleNearestSurface", x + 4000, y - 1600, data_type="FLOAT_VECTOR")
    b.feed(nearest.inputs["Mesh"], at_rest)
    b.feed(_enabled(nearest.inputs, "Value")[0], b.named_attribute("mmdd_posed", "FLOAT_VECTOR", x=x + 3800,
                                                                    y=y - 1950)[0])
    b.feed(nearest.inputs["Sample Position"], edge_rest)
    root = _enabled(nearest.outputs, "Value")[0]
    here = b.node("GeometryNodeInputPosition", x + 4000, y - 1350).outputs[0]
    free = b.vmath("ADD", here, b.vmath("SCALE", b.vmath("SUBTRACT", root, here, x=x + 4200, y=y - 1400), scale=flown,
                                        x=x + 4400, y=y - 1400), x=x + 4600, y=y - 1350)
    ends = b.store(b.store(live, "mmdd_sf", free, data_type="FLOAT_VECTOR", x=x + 3800, y=y - 600), "mmdd_sr", root,
                   data_type="FLOAT_VECTOR", x=x + 4000, y=y - 600)
    ends = b.store(ends, "mmdd_sn", spread.outputs["Normal"], data_type="FLOAT_VECTOR", x=x + 4100, y=y - 450)
    ends = b.store(ends, "mmdd_sk", b.math("SUBTRACT", 1.0, flown, x=x + 4200, y=y - 1200), x=x + 4200, y=y - 600)
    line = b.node("GeometryNodeCurvePrimitiveLine", x + 4000, y - 300, mode="POINTS")
    line.inputs["Start"].default_value = (0.0, 0.0, 0.0)
    line.inputs["End"].default_value = (0.0, 0.0, 1.0)
    res = b.node("GeometryNodeResampleCurve", x + 4200, y - 300)
    b.feed(res.inputs["Curve"], line.outputs["Curve"])
    res.inputs["Count"].default_value = SNAP_STRANDS[1]
    inst = b.node("GeometryNodeInstanceOnPoints", x + 4400, y - 600)
    b.feed(inst.inputs["Points"], ends)
    b.feed(inst.inputs["Instance"], res.outputs["Curve"])
    real = b.node("GeometryNodeRealizeInstances", x + 4600, y - 600)
    b.feed(real.inputs["Geometry"], inst.outputs["Instances"])
    w = b.node("GeometryNodeSplineParameter", x + 4600, y - 900).outputs["Factor"]
    end_a = b.named_attribute("mmdd_sf", "FLOAT_VECTOR", x=x + 4600, y=y - 1050)[0]
    end_b = b.named_attribute("mmdd_sr", "FLOAT_VECTOR", x=x + 4600, y=y - 1200)[0]
    kept = b.named_attribute("mmdd_sk", "FLOAT", x=x + 4600, y=y - 1350)[0]
    span = b.vmath("SUBTRACT", end_b, end_a, x=x + 4800, y=y - 1100)
    length = b.vmath("LENGTH", span, x=x + 5000, y=y - 1100)
    arch = b.math("SINE", b.math("MULTIPLY", w, math.pi, x=x + 4800, y=y - 1400), x=x + 5000, y=y - 1400)
    sag = b.vmath("SCALE", _unrotate(b, me, (0.0, 0.0, -1.0), x + 4800, y - 1600), scale=b.math("MULTIPLY", b.math(
        "MULTIPLY", length, SNAP_STRANDS[2], x=x + 5000, y=y - 1650), b.math("MULTIPLY", arch, kept, x=x + 5000,
                                                                             y=y - 1800), x=x + 5200, y=y - 1700),
        x=x + 5400, y=y - 1650)
    bow = b.vmath("SCALE", b.named_attribute("mmdd_sn", "FLOAT_VECTOR", x=x + 4800, y=y - 1900)[0], scale=b.math(
        "MULTIPLY", b.math("MULTIPLY", length, SNAP_STRANDS[4], x=x + 5000, y=y - 1950), arch, x=x + 5200, y=y - 1950),
        x=x + 5400, y=y - 1900)
    pos = b.vmath("ADD", b.vmath("ADD", b.vmath("ADD", end_a, b.vmath("SCALE", span, scale=w, x=x + 5200, y=y - 1200),
                                              x=x + 5400, y=y - 1200), sag, x=x + 5600, y=y - 1300), bow, x=x + 5800,
                  y=y - 1400)
    shaped = b.set_position(real.outputs["Geometry"], position=pos, x=x + 5000, y=y - 600)
    # thinner the longer it is stretched (down to a half), a little thinner still in its middle
    thin = b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", b.math("DIVIDE", length, b.math(
        "MAXIMUM", gi.outputs["Strand Snap"], 1e-6, x=x + 5200, y=y - 2000), x=x + 5400, y=y - 2000), 0.6, x=x + 5500,
        y=y - 2000), x=x + 5600, y=y - 2000), 0.5, x=x + 5800, y=y - 2000)
    radius = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Strand Width"], thin, x=x + 6000, y=y - 2000), b.math(
        "SUBTRACT", 1.0, b.math("MULTIPLY", arch, 0.3, x=x + 5800, y=y - 2150), x=x + 6000, y=y - 2150),
        x=x + 6200, y=y - 2050)
    sized = b.node("GeometryNodeSetCurveRadius", x + 5200, y - 600)
    b.feed(sized.inputs["Curve"], shaped)
    b.feed(sized.inputs["Radius"], radius)
    circle = b.node("GeometryNodeCurvePrimitiveCircle", x + 5200, y - 900, mode="RADIUS")
    circle.inputs["Resolution"].default_value = 6
    circle.inputs["Radius"].default_value = 1.0
    tube = b.curve_to_mesh(sized.outputs["Curve"], circle.outputs["Curve"], x=x + 5400, y=y - 600)
    smooth = b.node("GeometryNodeSetShadeSmooth", x + 5600, y - 600)
    b.feed(smooth.inputs["Geometry"], tube)
    mat = b.node("GeometryNodeSetMaterial", x + 5800, y - 600)
    b.feed(mat.inputs["Geometry"], smooth.outputs["Geometry"])
    b.feed(mat.inputs["Material"], gi.outputs["Drop Material"])
    return b.switch("GEOMETRY", on, None, mat.outputs["Geometry"], x=x + 6000, y=y - 300)


SQUASH = 0.35  # how flat the body is squashed (its height)
FLATTEN = 8.0  # frames (at 30 a second) the body takes to press into paper before the turn ...
TURN = 10.0  # ... the turn over (half of it before the moment, when it is edge-on) ...
PUFF = 8.0  # ... and puffing back out after it


def _toon(b, gi, geometry, new, x, y):
    """Cartoon physics round Toon Frame, about Toon Anchor (on the floor under the hips) and the world's up. Squash
    (Toon 1): the body squashes down to SQUASH of its height over five frames, keeping its volume, holds two and
    bounces back up, wobbling. Paper (2, 3): it presses into a sheet facing the camera, turns over about the up (the
    old outfit on one side, edge-on at the moment, the new one on the other: `new` turns half a turn behind) and puffs
    back out (on paper the old outfit, all but its locked parts, is gone once the sheet is edge-on); with 3 the main
    mesh draws a card in the plane of the sheet, the paper a little off it on either side."""
    me = _self_info(b, x, y)
    anchor = b.node("GeometryNodeObjectInfo", x, y - 200, transform_space="RELATIVE")
    b.feed(anchor.inputs["Object"], gi.outputs["Toon Anchor"])
    c = anchor.outputs["Location"]
    up = b.vmath("NORMALIZE", _unrotate(b, me, (0.0, 0.0, 1.0), x, y - 400), x=x + 200, y=y - 400)
    frame = b.node("GeometryNodeInputSceneTime", x, y - 600).outputs["Frame"]
    tau = b.math("MULTIPLY", b.math("SUBTRACT", frame, gi.outputs["Toon Frame"], x=x + 200, y=y - 600),
                 gi.outputs["Toon Rate"], x=x + 400, y=y - 600)
    pos = b.node("GeometryNodeInputPosition", x, y - 800).outputs[0]
    v = b.vmath("SUBTRACT", pos, c, x=x + 200, y=y - 800)
    v_up = b.vmath("SCALE", up, scale=b.vmath("DOT_PRODUCT", up, v, x=x + 400, y=y - 900), x=x + 600, y=y - 850)
    v_side = b.vmath("SUBTRACT", v, v_up, x=x + 800, y=y - 850)
    # --- squash and bounce
    down = b.math("DIVIDE", b.math("ADD", tau, 5.0, x=x + 400, y=y - 1100), 5.0, x=x + 600, y=y - 1100, clamp=True)
    s_down = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", b.math("MULTIPLY", down, down, x=x + 800, y=y - 1100),
                                            1.0 - SQUASH, x=x + 1000, y=y - 1100), x=x + 1200, y=y - 1100)
    u = b.math("MAXIMUM", b.math("SUBTRACT", tau, 2.0, x=x + 400, y=y - 1300), 0.0, x=x + 600, y=y - 1300)
    wobble = b.math("MULTIPLY", b.math("EXPONENT", b.math("MULTIPLY", u, -0.18, x=x + 800, y=y - 1300), x=x + 1000,
                                       y=y - 1300),
                    b.math("COSINE", b.math("MULTIPLY", u, 0.6, x=x + 800, y=y - 1450), x=x + 1000, y=y - 1450),
                    x=x + 1200, y=y - 1350)
    s_up = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", wobble, 1.0 - SQUASH, x=x + 1400, y=y - 1350), x=x + 1600,
                  y=y - 1350)
    s = b.switch("FLOAT", b.compare("LESS_THAN", tau, 0.0, x=x + 1400, y=y - 1000),
                 b.switch("FLOAT", b.compare("LESS_THAN", tau, 2.0, x=x + 1600, y=y - 1200), s_up, SQUASH, x=x + 1800,
                          y=y - 1250), s_down, x=x + 2000, y=y - 1100)
    squashed = b.vmath("ADD", c, b.vmath("ADD", b.vmath("SCALE", v_up, scale=s, x=x + 2200, y=y - 900),
                                         b.vmath("SCALE", v_side, scale=b.math("DIVIDE", 1.0, b.math(
                                             "SQRT", s, x=x + 2000, y=y - 1300), x=x + 2200, y=y - 1300),
                                                 x=x + 2400, y=y - 1100), x=x + 2600, y=y - 1000), x=x + 2800,
                       y=y - 900)
    # --- paper: pressed flat towards the camera, turned over about the up through the anchor
    cam = b.node("GeometryNodeObjectInfo", x, y - 1700, transform_space="RELATIVE")
    b.feed(cam.inputs["Object"], gi.outputs["Camera"])
    view = b.vmath("SUBTRACT", cam.outputs["Location"], c, x=x + 200, y=y - 1700)
    level = b.vmath("SUBTRACT", view, b.vmath("SCALE", up, scale=b.vmath("DOT_PRODUCT", up, view, x=x + 400,
                                                                         y=y - 1850), x=x + 600, y=y - 1800),
                    x=x + 800, y=y - 1750)
    n = b.vmath("NORMALIZE", level, x=x + 1000, y=y - 1750)
    pressing = b.map_range(tau, -TURN / 2 - FLATTEN, -TURN / 2, x=x + 400, y=y - 2000, smooth=True)
    out = b.map_range(tau, TURN / 2, TURN / 2 + PUFF, x=x + 400, y=y - 2300, smooth=True)
    flat = b.math("SUBTRACT", pressing, out, x=x + 800, y=y - 2150, clamp=True)
    depth = b.vmath("DOT_PRODUCT", n, v, x=x + 1200, y=y - 1900)
    keep = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", flat, 0.96, x=x + 1000, y=y - 2150), x=x + 1200, y=y - 2150)
    lift = b.math("MULTIPLY", flat, gi.outputs["Toon Gap"], x=x + 1200, y=y - 2300)  # off the card, on its own side
    v_flat = b.vmath("ADD", b.vmath("SUBTRACT", v, b.vmath("SCALE", n, scale=depth, x=x + 1400, y=y - 1900),
                                    x=x + 1600, y=y - 1850),
                     b.vmath("SCALE", n, scale=b.math("ADD", b.math("MULTIPLY", depth, keep, x=x + 1400, y=y - 2100),
                                                      lift, x=x + 1600, y=y - 2150), x=x + 1800, y=y - 2050),
                     x=x + 2000, y=y - 1950)
    turn = b.math("MULTIPLY", b.map_range(tau, -TURN / 2, TURN / 2, x=x + 1400, y=y - 2500, smooth=True), math.pi,
                  x=x + 1600, y=y - 2500)
    behind = b.math("SUBTRACT", turn, math.pi, x=x + 1800, y=y - 2500)
    after = b.compare("GREATER_EQUAL", tau, 0.0, x=x + 1600, y=y - 2800)
    if new:
        turn_own = behind
    else:  # the old model's locked parts (head, hair) stay with the dancer: on the new outfit's side after the moment
        locked = b.named_attribute(ATTR_LOCK, "BOOLEAN", x=x + 1400, y=y - 2700)[0]
        swapped = b.boolean("AND", locked, after, x=x + 1800, y=y - 2700)
        turn_own = b.switch("FLOAT", swapped, turn, behind, x=x + 2000, y=y - 2600)
    turned = b.vmath("ADD", c, b.rotate(v_flat, (0.0, 0.0, 0.0), up, turn_own, x=x + 2200, y=y - 2000), x=x + 2400,
                     y=y - 2000)
    moved = b.switch("VECTOR", b.compare("EQUAL", gi.outputs["Toon"], 1.0, x=x + 2800, y=y - 1200), turned, squashed,
                     x=x + 3000, y=y - 1300)
    shaped = b.set_position(geometry, position=moved, x=x + 3200, y=y)
    if not new:
        # on paper the rest of the old outfit is gone once the sheet is edge-on: on its back what is left of it while
        # it goes would show round the new outfit and poke through it as that puffs out (off a card it bursts away)
        on_back = b.boolean("AND", b.boolean("AND", b.boolean("NOT", locked, x=x + 2200, y=y - 2900), after,
                                             x=x + 2400, y=y - 2900),
                            b.compare("EQUAL", gi.outputs["Toon"], 2.0, x=x + 2400, y=y - 3050), x=x + 2600,
                            y=y - 2950)
        shaped = b.delete(shaped, on_back, "POINT", x=x + 3400, y=y)
    # --- the card in the plane of the sheet (drawn once, by the main mesh): a little taller than the body and three
    # fifths as wide, coming in as the body presses flat
    _mid_x, _mid_y, _floor, tall, _half = _body_box(b, gi.outputs["Geometry"], x, y - 3000)
    quad = b.node("GeometryNodeMeshGrid", x + 1200, y - 2900)
    for name, value in (("Size X", 1.0), ("Size Y", 1.0), ("Vertices X", 2), ("Vertices Y", 2)):
        quad.inputs[name].default_value = value
    qx, qy, _qz = b.split_xyz(b.node("GeometryNodeInputPosition", x + 1200, y - 3100).outputs[0], x=x + 1400,
                              y=y - 3100)
    card = b.store(quad.outputs["Mesh"], ATTR_CARD, b.combine(b.math("ADD", qx, 0.5, x=x + 1600, y=y - 3050),
                                                               b.math("ADD", qy, 0.5, x=x + 1600, y=y - 3200), 0.0,
                                                               x=x + 1800, y=y - 3100), "FLOAT_VECTOR", x=x + 1800,
                   y=y - 2900)
    side = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", up, n, x=x + 1400, y=y - 3400), x=x + 1600, y=y - 3400)
    grow = b.math("MULTIPLY", b.math("SQRT", flat, x=x + 1200, y=y - 3600), tall, x=x + 1400, y=y - 3600)
    across = b.vmath("SCALE", side, scale=b.math("MULTIPLY", qx, b.math("MULTIPLY", grow, 0.62, x=x + 1800,
                                                                        y=y - 3600), x=x + 2000, y=y - 3500),
                     x=x + 2200, y=y - 3450)
    upward = b.vmath("SCALE", up, scale=b.math("MULTIPLY_ADD", qy, b.math("MULTIPLY", grow, 1.15, x=x + 1800,
                                                                          y=y - 3750),
                                              b.math("MULTIPLY", tall, 0.5, x=x + 1800, y=y - 3900), x=x + 2000,
                                              y=y - 3750), x=x + 2200, y=y - 3700)
    spot = b.vmath("ADD", across, upward, x=x + 2400, y=y - 3550)
    card = b.set_position(card, position=b.vmath("ADD", c, b.rotate(spot, (0.0, 0.0, 0.0), up, turn, x=x + 2600,
                                                                   y=y - 3550), x=x + 2800, y=y - 3550),
                          x=x + 3000, y=y - 2900)
    card_mat = b.node("GeometryNodeSetMaterial", x + 3200, y - 2900)
    b.feed(card_mat.inputs["Geometry"], card)
    b.feed(card_mat.inputs["Material"], gi.outputs["Card Material"])
    drawn = b.boolean("AND", b.boolean("AND", gi.outputs["Main"], b.compare("EQUAL", gi.outputs["Toon"], 3.0,
                                                                              x=x + 3000, y=y - 3200), x=x + 3200,
                                       y=y - 3200), b.compare("GREATER_THAN", flat, 0.001, x=x + 3000, y=y - 3350),
                      x=x + 3400, y=y - 3250)
    shaped = b.join([shaped, b.switch("GEOMETRY", drawn, None, card_mat.outputs["Geometry"], x=x + 3600,
                                      y=y - 2900)], x=x + 3800, y=y)
    return b.switch("GEOMETRY", b.compare("GREATER_THAN", gi.outputs["Toon"], 0.0, x=x + 3800, y=y + 200), geometry,
                    shaped, x=x + 4000, y=y)


SPIRIT_FORM = 0.25  # share of the time to the moment the giant takes to form, from the floor up ...
SPIRIT_DIVE = 0.28  # ... and the share before the moment over which it shrinks and dives into the dancer
SPIRIT_PAIRS = 8  # the most pairs of arms
ARM_OPEN = (0.08, 0.6, 0.22)  # the arms open one pair after another: the first at, the last at (p), each over
ARM_FOLD = (1.04, 1.24)  # ... and fold back together after the moment (p)
HEAD_TURN = math.radians(70.0)  # the heads on either side are turned this far ...
HEAD_SHIFT = 0.075  # ... and moved out this far (a share of the model height)


def _spirit(b, gi, geometry, me, radius, x, y):
    """The dancer's spirit self (spirit.py), made of `geometry` (what this outfit gives of the new self: the new one
    what it shows, the old one its locked parts), timed by p (the mask radius over Clamp Distance, 1 at the moment):

    * Spirit 1, the Dharma form (法相): a copy Spirit Scale times her size stands Spirit Offset behind her (a world
      vector), about the floor under her hips (Spirit Anchor), dancing along. It forms from the floor up, a glowing
      line rising through it, and over the last SPIRIT_DIVE before the moment shrinks and dives into her;
    * Spirit 2, three heads and six arms (三头六臂·千手开屏): copies of her arms (ATTR_LIMB: x the left, y the right) open
      out about the shoulders in her frontal plane, Spirit Pairs pairs one after another, Spirit Spread apart (up and
      down in turn), a little behind her; with Spirit Heads a copy of her head (ATTR_LIMB z) turns out to either side.
      They fold back together after the moment.

    ATTR_SPIRIT tells the material how solid each part is (x), the forming line (y) and the flash at the moment (z);
    ATTR_FRAME the frame (it flows)."""
    p = b.math("DIVIDE", radius, b.math("MAXIMUM", gi.outputs["Clamp Distance"], 1e-4, x=x, y=y + 300), x=x + 200,
               y=y + 300)
    tall = b.math("MAXIMUM", gi.outputs["Spirit Height"], 1e-4, x=x, y=y + 450)
    mode = gi.outputs["Spirit"]

    def info(name, yy):
        n = b.node("GeometryNodeObjectInfo", x, yy, transform_space="RELATIVE")
        b.feed(n.inputs["Object"], gi.outputs[name])
        return n.outputs["Location"]

    pos = b.node("GeometryNodeInputPosition", x, y).outputs[0]
    up = b.vmath("NORMALIZE", _unrotate(b, me, (0.0, 0.0, 1.0), x, y - 200), x=x + 200, y=y - 200)
    # --- the Dharma form
    anchor = info("Spirit Anchor", y - 400)
    form = b.map_range(p, 0.0, SPIRIT_FORM, x=x + 200, y=y - 600, smooth=True)
    dive = b.map_range(p, 1.0 - SPIRIT_DIVE, 1.0, x=x + 200, y=y - 800, smooth=True)
    d2 = b.math("MULTIPLY", dive, dive, x=x + 400, y=y - 800)
    size = b.math("MULTIPLY_ADD", b.math("SUBTRACT", 1.0, gi.outputs["Spirit Scale"], x=x + 400, y=y - 1000), d2,
                  gi.outputs["Spirit Scale"], x=x + 600, y=y - 900)
    away = b.vmath("DIVIDE", _unrotate(b, me, gi.outputs["Spirit Offset"], x + 200, y - 1200), me.outputs["Scale"],
                   x=x + 400, y=y - 1200)
    away = b.vmath("SCALE", away, scale=b.math("SUBTRACT", 1.0, d2, x=x + 600, y=y - 1300), x=x + 800, y=y - 1200)
    rel = b.vmath("SUBTRACT", pos, anchor, x=x + 400, y=y - 400)
    big = b.vmath("ADD", b.vmath("ADD", anchor, b.vmath("SCALE", rel, scale=size, x=x + 800, y=y - 500), x=x + 1000,
                                 y=y - 450), away, x=x + 1200, y=y - 600)
    h = b.math("DIVIDE", b.vmath("DOT_PRODUCT", rel, up, x=x + 600, y=y - 1500), tall, x=x + 800, y=y - 1500)
    line = b.math("MULTIPLY", form, 1.12, x=x + 600, y=y - 1700)
    giant = b.delete(geometry, b.compare("GREATER_THAN", h, line, x=x + 1000, y=y - 1600), "POINT", x=x + 1200, y=y)
    giant = b.set_position(giant, position=big, x=x + 1400, y=y)
    rising = b.math("SUBTRACT", 1.0, b.map_range(b.math("ABSOLUTE", b.math("SUBTRACT", h, line, x=x + 1000,
                                                                             y=y - 1800), x=x + 1200, y=y - 1800),
                                                   0.0, 0.05, x=x + 1400, y=y - 1800), x=x + 1600, y=y - 1800)
    rising = b.math("MULTIPLY", rising, b.math("SUBTRACT", 1.0, form, x=x + 1400, y=y - 2000), x=x + 1800, y=y - 1900)
    giant = b.store(giant, ATTR_SPIRIT, b.combine(b.math("MULTIPLY_ADD", d2, 0.4, 0.55, x=x + 1600, y=y - 2100),
                                                  rising, b.math("MULTIPLY", d2, d2, x=x + 1600, y=y - 2300),
                                                  x=x + 1800, y=y - 2100), "FLOAT_VECTOR", x=x + 1600, y=y)
    giant_on = b.boolean("AND", b.compare("EQUAL", mode, 1.0, x=x + 1600, y=y + 300),
                         b.boolean("AND", b.compare("GREATER_THAN", p, 0.0, x=x + 1600, y=y + 450),
                                   b.compare("LESS_THAN", p, 1.0, x=x + 1600, y=y + 600), x=x + 1800, y=y + 500),
                         x=x + 2000, y=y + 400)
    giant = b.switch("GEOMETRY", giant_on, None, giant, x=x + 2200, y=y)
    # --- three heads and six arms
    limb, _has_limb = b.named_attribute(ATTR_LIMB, "FLOAT_VECTOR", x=x, y=y - 2600)
    left, right, head_w = b.split_xyz(limb, x=x + 200, y=y - 2600)
    left_s, right_s = info("Shoulder L", y - 3000), info("Shoulder R", y - 3200)
    neck, hips = info("Neck Object", y - 3400), info("Hips Object", y - 3600)
    body_up = b.vmath("NORMALIZE", b.vmath("SUBTRACT", neck, hips, x=x + 200, y=y - 3500), x=x + 400, y=y - 3500)
    across = b.vmath("SUBTRACT", left_s, right_s, x=x + 200, y=y - 3100)
    forward = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", across, body_up, x=x + 600, y=y - 3200), x=x + 800,
                      y=y - 3200)
    pairs = gi.outputs["Spirit Pairs"]
    fold = b.map_range(p, ARM_FOLD[0], ARM_FOLD[1], x=x + 400, y=y - 3800, smooth=True)
    unfold = b.math("SUBTRACT", 1.0, fold, x=x + 600, y=y - 3800)
    flash = b.math("SUBTRACT", 1.0, b.map_range(b.math("ABSOLUTE", b.math("SUBTRACT", p, 1.0, x=x + 400, y=y - 4000),
                                                         x=x + 600, y=y - 4000), 0.0, 0.06, x=x + 800, y=y - 4000),
                   x=x + 1000, y=y - 4000)
    last = b.math("MAXIMUM", b.math("SUBTRACT", pairs, 1.0, x=x + 400, y=y - 4200), 1.0, x=x + 600, y=y - 4200)
    behind = b.vmath("SCALE", forward, scale=b.math("MULTIPLY", tall, -0.012, x=x + 800, y=y - 4400), x=x + 1000,
                     y=y - 4400)
    copies = []
    for k, (weight, pivot, sign) in enumerate(((left, left_s, 1.0), (right, right_s, -1.0))):
        yy = y - 4800 - 2600 * k
        arm = b.delete(geometry, b.compare("LESS_THAN", b.on_domain(weight, "FACE", x=x + 1000, y=yy), 0.5,
                                           x=x + 1200, y=yy), "FACE", x=x + 1400, y=yy)
        for i in range(SPIRIT_PAIRS):
            yi = yy - 300 * i
            step, up_down = i // 2 + 1, (1.0 if i % 2 == 0 else -1.0)
            start = b.math("MULTIPLY_ADD", b.math("DIVIDE", float(i), last, x=x + 1600, y=yi),
                           ARM_OPEN[1] - ARM_OPEN[0], ARM_OPEN[0], x=x + 1800, y=yi)
            opened = b.map_range(p, start, b.math("ADD", start, ARM_OPEN[2], x=x + 2000, y=yi - 100), x=x + 2200,
                                 y=yi, smooth=True)
            amount = b.math("MULTIPLY", opened, unfold, x=x + 2400, y=yi)
            angle = b.math("MULTIPLY", gi.outputs["Spirit Spread"], b.math("MULTIPLY", amount, sign * up_down * step,
                                                                            x=x + 2600, y=yi - 100),
                           x=x + 2800, y=yi)
            turned = b.vmath("ADD", b.rotate(pos, pivot, forward, angle, x=x + 3000, y=yi),
                             b.vmath("SCALE", behind, scale=b.math("MULTIPLY", amount, float(step), x=x + 3000,
                                                                     y=yi - 150), x=x + 3200, y=yi - 150),
                             x=x + 3400, y=yi)
            copy = b.set_position(arm, position=turned, x=x + 3600, y=yi)
            copy = b.store(copy, ATTR_SPIRIT, b.combine(b.math("MULTIPLY", amount, 0.7, x=x + 3600, y=yi - 150), 0.0,
                                                        flash, x=x + 3800, y=yi - 150), "FLOAT_VECTOR", x=x + 3800,
                           y=yi)
            used = b.compare("LESS_THAN", float(i), pairs, x=x + 3800, y=yi + 150)
            copies.append(b.switch("GEOMETRY", used, None, copy, x=x + 4000, y=yi))
    head = b.delete(geometry, b.compare("LESS_THAN", b.on_domain(head_w, "FACE", x=x + 1000, y=y - 10200), 0.5,
                                        x=x + 1200, y=y - 10200), "FACE", x=x + 1400, y=y - 10200)
    head_open = b.math("MULTIPLY", b.map_range(p, 0.05, 0.3, x=x + 1400, y=y - 10400, smooth=True), unfold,
                       x=x + 1600, y=y - 10400)
    out = b.vmath("SCALE", b.vmath("NORMALIZE", across, x=x + 1400, y=y - 10600),
                  scale=b.math("MULTIPLY", b.math("MULTIPLY", tall, HEAD_SHIFT, x=x + 1400, y=y - 10800), head_open,
                               x=x + 1600, y=y - 10800), x=x + 1800, y=y - 10700)
    for k, sign in enumerate((1.0, -1.0)):
        yh = y - 10200 - 400 * k
        turned = b.vmath("ADD", b.rotate(pos, neck, body_up, b.math("MULTIPLY", head_open, sign * HEAD_TURN,
                                                                    x=x + 2000, y=yh - 100), x=x + 2200, y=yh),
                         b.vmath("SCALE", out, scale=sign, x=x + 2200, y=yh - 200), x=x + 2400, y=yh)
        copy = b.set_position(head, position=turned, x=x + 2600, y=yh)
        copy = b.store(copy, ATTR_SPIRIT, b.combine(b.math("MULTIPLY", head_open, 0.7, x=x + 2600, y=yh - 150), 0.0,
                                                    flash, x=x + 2800, y=yh - 150), "FLOAT_VECTOR", x=x + 2800, y=yh)
        copies.append(b.switch("GEOMETRY", gi.outputs["Spirit Heads"], None, copy, x=x + 3000, y=yh))
    arms_on = b.boolean("AND", b.compare("EQUAL", mode, 2.0, x=x + 4000, y=y + 300),
                        b.boolean("AND", b.compare("GREATER_THAN", p, 0.0, x=x + 4000, y=y + 450),
                                  b.compare("LESS_THAN", p, ARM_FOLD[1], x=x + 4000, y=y + 600), x=x + 4200, y=y + 500),
                        x=x + 4400, y=y + 400)
    arms = b.switch("GEOMETRY", arms_on, None, b.join(copies, x=x + 4200, y=y - 4800), x=x + 4600, y=y - 4800)
    spirit = b.join([giant, arms], x=x + 4800, y=y)
    spirit = b.store(spirit, ATTR_FRAME, b.node("GeometryNodeInputSceneTime", x + 4800, y - 300).outputs["Frame"],
                     x=x + 5000, y=y)
    shaded = b.node("GeometryNodeSetMaterial", x + 5200, y)
    b.feed(shaded.inputs["Geometry"], spirit)
    b.feed(shaded.inputs["Material"], gi.outputs["Spirit Material"])
    return b.switch("GEOMETRY", b.compare("GREATER_THAN", mode, 0.0, x=x + 5200, y=y + 300), None,
                    shaded.outputs["Geometry"], x=x + 5400, y=y)


def _evolve(b, p, x, y):
    """Evolution flash, p running 0 -> 1 up to the moment: (whether the new outfit shows, the glow stored as
    glow^(1/8)). After glowing up the outfits show in turn, faster and faster (eleven times), brighter and brighter
    until both are pure light; from the moment the new one stays and its glow fades. The glow stays soft while the
    first turns come, so that the outfits' own looks flicker, and only near the end becomes pure light."""
    u = b.map_range(p, 0.05, 1.0, x=x, y=y)
    phase = b.math("MULTIPLY_ADD", u, 4.0, b.math("MULTIPLY", b.math("POWER", u, 3.0, x=x, y=y - 300), 7.0, x=x + 200,
                                                  y=y - 300), x=x + 400, y=y - 150)
    flips = b.math("FLOOR", phase, x=x + 600, y=y - 150)
    odd = b.compare("GREATER_THAN", b.math("FRACT", b.math("MULTIPLY", flips, 0.5, x=x + 800, y=y - 150), x=x + 1000,
                                           y=y - 150), 0.25, x=x + 1200, y=y - 150)
    turn = b.boolean("AND", b.compare("GREATER_THAN", u, 0.0, x=x + 1000, y=y), odd, x=x + 1400, y=y)
    new = b.boolean("OR", b.compare("GREATER_EQUAL", p, 1.0, x=x + 1400, y=y + 150), turn, x=x + 1600, y=y)
    rising = b.math("MULTIPLY_ADD", b.math("POWER", b.map_range(p, 0.1, 1.0, x=x, y=y - 500, smooth=True), 3.0,
                                           x=x + 200, y=y - 500), 0.97, 0.03, x=x + 400, y=y - 500)
    glow = b.math("MINIMUM", b.math("MINIMUM", rising, b.map_range(p, 0.0, 0.12, x=x + 400, y=y - 700, smooth=True),
                                    x=x + 600, y=y - 600),
                  b.map_range(p, 1.0, 1.15, 1.0, 0.0, x=x + 600, y=y - 800, smooth=True), x=x + 800, y=y - 650)
    return new, b.math("POWER", glow, 0.125, x=x + 1000, y=y - 650)


def _shadow_amount(b, geometry, anchor, p, new, x, y):
    """Rising from the shadow: how far a vertex is in its shadow (0 standing .. 1 flat on the floor). The old outfit
    sinks in over the first half of the timeline, the head first; the new one stands up over the second half, the feet
    first."""
    rest_z = b.split_xyz(anchor, x=x, y=y)[2]
    stat = b.node("GeometryNodeAttributeStatistic", x, y - 300, data_type="FLOAT", domain="POINT")
    b.feed(stat.inputs["Geometry"], geometry)
    b.feed(_enabled(stat.inputs, "Attribute")[0], rest_z)
    h = b.math("DIVIDE", b.math("SUBTRACT", rest_z, stat.outputs["Min"], x=x + 200, y=y),
               b.math("MAXIMUM", stat.outputs["Range"], 1e-4, x=x + 200, y=y - 150), x=x + 400, y=y)
    if new:
        start = b.math("MULTIPLY_ADD", h, 0.3, 0.5, x=x + 600, y=y)
    else:
        start = b.math("MULTIPLY", b.math("SUBTRACT", 1.0, h, x=x + 600, y=y - 150), 0.3, x=x + 800, y=y - 150)
    t_ = b.map_range(b.math("DIVIDE", b.math("SUBTRACT", p, start, x=x + 1000, y=y), 0.2, x=x + 1200, y=y), 0.0, 1.0,
                     x=x + 1400, y=y, smooth=True)
    return b.math("SUBTRACT", 1.0, t_, x=x + 1600, y=y) if new else t_


def _shadow_place(b, gi, me, geometry, whole, anchor, amount, x, y):
    """`geometry` moved `amount` of the way into its shadow: each vertex slides along the light (Shadow Direction, in
    the world) down onto the floor (the lowest point of the whole outfit `whole` on the rest pose), and turns black
    (ATTR_SHADOW)."""
    rest_z = b.split_xyz(anchor, x=x, y=y)[2]
    stat = b.node("GeometryNodeAttributeStatistic", x, y - 300, data_type="FLOAT", domain="POINT")
    b.feed(stat.inputs["Geometry"], whole)
    b.feed(_enabled(stat.inputs, "Attribute")[0], rest_z)
    floor = b.math("MULTIPLY_ADD", stat.outputs["Range"], 0.0015, stat.outputs["Min"], x=x + 200, y=y - 300)
    light = b.vmath("NORMALIZE", _unrotate(b, me, gi.outputs["Shadow Direction"], x, y - 600), x=x + 200, y=y - 600)
    lx, ly, lz = b.split_xyz(light, x=x + 400, y=y - 600)
    lz = b.math("MINIMUM", lz, -0.05, x=x + 600, y=y - 700)
    position = b.node("GeometryNodeInputPosition", x, y - 900).outputs[0]
    px, py, pz = b.split_xyz(position, x=x + 200, y=y - 900)
    along = b.math("DIVIDE", b.math("SUBTRACT", floor, pz, x=x + 600, y=y - 900), lz, x=x + 800, y=y - 900)
    shadow = b.combine(b.math("MULTIPLY_ADD", lx, along, px, x=x + 1000, y=y - 800),
                       b.math("MULTIPLY_ADD", ly, along, py, x=x + 1000, y=y - 950), floor, x=x + 1200, y=y - 900)
    spot = b.vmath("ADD", position, b.vmath("SCALE", b.vmath("SUBTRACT", shadow, position, x=x + 1400, y=y - 900),
                                            scale=amount, x=x + 1600, y=y - 900), x=x + 1800, y=y - 900)
    moved = b.set_position(geometry, position=spot, x=x + 2000, y=y)
    moved = b.store(moved, ATTR_SHADOW, amount, x=x + 2200, y=y)
    sliding = b.math("POWER", b.math("SINE", b.math("MULTIPLY", amount, math.pi, x=x + 2000, y=y - 1200), x=x + 2200,
                                     y=y - 1200), 0.25, x=x + 2400, y=y - 1200)
    return b.store(moved, ATTR_EDGE, b.math("MAXIMUM", sliding, b.named_attribute(ATTR_EDGE, "FLOAT", x=x + 2200,
                                                                                   y=y - 1400)[0], x=x + 2600,
                                           y=y - 1300), x=x + 2400, y=y)


def _smoke(b, gi, geometry, p, me, x, y):
    """Smoke puff (the ninja transformation): balls of white smoke burst out of the body from the feet up, each by its
    height on the rest pose, so the cloud has wrapped the body by the moment, when the outfits swap; then it drifts up
    and spreads out, fading away (the material reads ATTR_SMOKE). Each puff's start and size come from the rest
    position (an attribute the points carry along), so they stay put while the body dances."""
    spread = b.node("GeometryNodeDistributePointsOnFaces", x, y, distribute_method="RANDOM")
    b.feed(spread.inputs["Mesh"], geometry)
    b.feed(spread.inputs["Density"], gi.outputs["Smoke Density"])
    spread.inputs["Seed"].default_value = 7
    size = gi.outputs["Smoke Size"]
    up = _unrotate(b, me, (0.0, 0.0, 1.0), x + 400, y - 800)
    box = b.node("GeometryNodeBoundBox", x, y + 300)
    b.feed(box.inputs["Geometry"], geometry)
    middle = b.vmath("SCALE", b.vmath("ADD", box.outputs["Min"], box.outputs["Max"], x=x + 200, y=y + 300), scale=0.5,
                     x=x + 400, y=y + 300)
    here = b.node("GeometryNodeInputPosition", x + 400, y + 150).outputs[0]
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=x, y=y - 1100)
    still = b.switch("VECTOR", has_rest, here, rest, x=x + 200, y=y - 1100)
    rnd = b.white_noise(b.vmath("SCALE", still, scale=3.1, x=x + 400, y=y - 1250), x=x + 600, y=y - 1250)[0]
    late = b.white_noise(b.vmath("SCALE", still, scale=7.7, x=x + 400, y=y - 1400), x=x + 600, y=y - 1400)[0]
    height = b.math("DIVIDE", b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", still, box.outputs["Min"], x=x + 400,
                                                             y=y - 1550), up, x=x + 600, y=y - 1550),
                    b.math("MAXIMUM", b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", box.outputs["Max"], box.outputs["Min"],
                                                                     x=x + 400, y=y - 1700), up, x=x + 600,
                                              y=y - 1700), 1e-4, x=x + 800, y=y - 1700), x=x + 1000, y=y - 1600,
                    clamp=True)
    birth = b.math("MULTIPLY_ADD", height, 0.5, b.math("MULTIPLY_ADD", late, 0.15, 0.1, x=x + 1000, y=y - 1400),
                   x=x + 1200, y=y - 1500)
    grow = b.map_range(p, birth, b.math("ADD", birth, 0.22, x=x + 1400, y=y - 1550), x=x + 1600, y=y - 1450,
                       smooth=True)
    fade = b.map_range(p, 1.02, 1.32, x=x + 400, y=y - 450, smooth=True)
    rise = b.map_range(p, 0.99, 1.32, x=x + 400, y=y - 600, smooth=True)
    away = b.vmath("SCALE", b.vmath("SUBTRACT", here, middle, x=x + 600, y=y + 200),
                   scale=b.math("MULTIPLY_ADD", fade, 0.3, b.math("MULTIPLY", grow, 0.35, x=x + 400, y=y + 50),
                                x=x + 600, y=y + 50), x=x + 800, y=y + 150)
    out = b.vmath("ADD", b.vmath("SCALE", spread.outputs["Normal"], scale=b.math(
        "MULTIPLY", b.math("MULTIPLY", size, 1.1, x=x + 600, y=y - 300), grow, x=x + 800, y=y - 300), x=x + 1000,
        y=y - 300), b.vmath("SCALE", up, scale=b.math("MULTIPLY", size, rise, x=x + 800, y=y - 600), x=x + 1000,
                            y=y - 600), x=x + 1200, y=y - 450)
    out = b.vmath("ADD", out, away, x=x + 1300, y=y - 300)
    puffs = b.set_position(spread.outputs["Points"], out, x=x + 1400, y=y)
    scale = b.math("MULTIPLY", b.math("MULTIPLY", size, b.math("MULTIPLY_ADD", rnd, 1.0, 0.6, x=x + 1600, y=y - 900),
                                      x=x + 1800, y=y - 800),
                   b.math("MULTIPLY", grow, b.math("MULTIPLY_ADD", fade, 0.5, 1.0, x=x + 1400, y=y - 650), x=x + 1600,
                          y=y - 600), x=x + 2000, y=y - 700)
    ball = b.node("GeometryNodeMeshIcoSphere", x + 1400, y + 300)
    ball.inputs["Radius"].default_value = 1.0
    ball.inputs["Subdivisions"].default_value = 2
    smooth = b.node("GeometryNodeSetShadeSmooth", x + 1600, y + 300)
    b.feed(smooth.inputs[0], ball.outputs["Mesh"])
    material = b.node("GeometryNodeSetMaterial", x + 1800, y + 300)
    b.feed(material.inputs["Geometry"], smooth.outputs[0])
    b.feed(material.inputs["Material"], gi.outputs["Smoke Material"])
    cloud = b.node("GeometryNodeInstanceOnPoints", x + 2200, y)
    b.feed(cloud.inputs["Points"], puffs)
    b.feed(cloud.inputs["Instance"], material.outputs["Geometry"])
    b.feed(cloud.inputs["Scale"], scale)
    puffing = b.boolean("AND", gi.outputs["Poof"], b.boolean("AND", b.compare("GREATER_THAN", p, 0.1, x=x + 2000,
                                                                              y=y + 300),
                                                             b.compare("LESS_THAN", p, 1.32, x=x + 2000, y=y + 150),
                                                             x=x + 2200, y=y + 250), x=x + 2400, y=y + 250)
    clearing = b.store(cloud.outputs["Instances"], ATTR_SMOKE, fade, domain="INSTANCE", x=x + 2400, y=y)
    return b.switch("GEOMETRY", puffing, None, clearing, x=x + 2600, y=y)


def _beam_faces(b, gi, anchor, p, x, y):
    """Transporter beam (Star Trek), face fields ((old shown, old glow), (new shown, new glow)), p running 0 -> 1 up
    to the moment: a flickering noise on each face (its rest position, changing with the frame) against a threshold
    that sweeps through, so an outfit shimmers away or in a few faces at a time. The old outfit goes over 0.08 .. 0.5
    of the timeline, the new one comes over 0.45 .. 0.95. Faces about to go or just come glow (stored as
    glow^(1/8))."""
    face = b.on_domain(anchor, "FACE", "FLOAT_VECTOR", x=x, y=y)
    frame = b.node("GeometryNodeInputSceneTime", x, y - 200).outputs["Frame"]
    shimmer = b.node("ShaderNodeTexNoise", x + 200, y, noise_dimensions="4D")
    b.feed(shimmer.inputs["Vector"], face)
    b.feed(shimmer.inputs["W"], b.math("MULTIPLY", frame, 0.07, x=x + 200, y=y - 300))
    b.feed(shimmer.inputs["Scale"], b.math("MULTIPLY", gi.outputs["Noise Scale"], 3.0, x=x, y=y - 400))
    shimmer.inputs["Detail"].default_value = 2.0
    # the noise sits around 0.5: spread it out, half of it each face's own
    spread = b.math("MULTIPLY_ADD", shimmer.outputs[0], 2.2, -0.6, x=x + 400, y=y, clamp=True)
    own = b.white_noise(b.vmath("SCALE", face, scale=11.3, x=x + 200, y=y - 550), x=x + 400, y=y - 550)[0]
    n = b.math("MULTIPLY_ADD", spread, 0.55, b.math("MULTIPLY", own, 0.45, x=x + 600, y=y - 550), x=x + 800, y=y)
    sides = []
    for i, (lo, hi, gone_at, there) in enumerate(((0.08, 0.5, -0.05, 1.05), (0.45, 0.95, 1.05, -0.05))):
        yy = y - 800 - 700 * i
        threshold = b.map_range(p, lo, hi, gone_at, there, x=x + 600, y=yy, smooth=True)
        shown = b.compare("GREATER_THAN", n, threshold, x=x + 1000, y=yy)
        edge = b.math("SUBTRACT", 1.0, b.math("DIVIDE", b.math("ABSOLUTE", b.math("SUBTRACT", n, threshold, x=x + 800,
                                                                               y=yy - 150), x=x + 1000, y=yy - 150),
                                                0.07, x=x + 1200, y=yy - 150), x=x + 1400, y=yy - 150, clamp=True)
        # (no glow over the rest of it: on dark clothes even a faint one washes them out)
        glow = b.math("MULTIPLY", edge, 0.9, x=x + 1600, y=yy - 150)
        sides.append((shown, b.math("POWER", glow, 0.125, x=x + 2000, y=yy - 250)))
    return sides


def _beam_column(b, gi, geometry, p, me, x, y):
    """Transporter beam: a column of light round the body (from its rest pose, so it stays put while the body moves)
    with sparkles drifting up and down in it (Star Object, in the particle colour), there from just before the old
    outfit starts to shimmer away until a little after the new one is in. The column carries ATTR_BEAM (round it and
    up it), ATTR_FRAME and how bright it is (ATTR_EDGE) for its material."""
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=x, y=y)
    still = b.switch("VECTOR", has_rest, b.node("GeometryNodeInputPosition", x, y - 150).outputs[0], rest, x=x + 200,
                     y=y)
    stat = b.node("GeometryNodeAttributeStatistic", x + 400, y, data_type="FLOAT_VECTOR", domain="POINT")
    b.feed(stat.inputs["Geometry"], geometry)
    b.feed(_enabled(stat.inputs, "Attribute")[0], still)
    lo, hi = _enabled(stat.outputs, "Min")[0], _enabled(stat.outputs, "Max")[0]
    lo_x, lo_y, lo_z = b.split_xyz(lo, x=x + 600, y=y)
    hi_x, hi_y, hi_z = b.split_xyz(hi, x=x + 600, y=y - 200)
    # round the body, but no wider than a quarter of its height (arms held out reach through it)
    tall = b.math("MULTIPLY", b.math("SUBTRACT", hi_z, lo_z, x=x + 800, y=y - 300), 1.08, x=x + 1000, y=y - 300)
    radius = b.math("MINIMUM", b.math("MULTIPLY", b.math("MAXIMUM", b.math("SUBTRACT", hi_x, lo_x, x=x + 800, y=y),
                                                         b.math("SUBTRACT", hi_y, lo_y, x=x + 800, y=y - 150),
                                                         x=x + 1000, y=y), 0.62, x=x + 1100, y=y),
                    b.math("MULTIPLY", tall, 0.22, x=x + 1100, y=y - 150), x=x + 1200, y=y)
    bottom = b.math("MULTIPLY_ADD", tall, -0.02, lo_z, x=x + 1200, y=y - 300)
    mid_x = b.math("MULTIPLY", b.math("ADD", lo_x, hi_x, x=x + 800, y=y - 450), 0.5, x=x + 1000, y=y - 450)
    mid_y = b.math("MULTIPLY", b.math("ADD", lo_y, hi_y, x=x + 800, y=y - 600), 0.5, x=x + 1000, y=y - 600)
    # fades in as the outfit starts to shimmer, out after the new one is there
    vis = b.math("MINIMUM", b.map_range(p, 0.0, 0.08, x=x + 1200, y=y - 750, smooth=True),
                 b.map_range(p, 1.0, 1.15, 1.0, 0.0, x=x + 1200, y=y - 900, smooth=True), x=x + 1400, y=y - 800)
    frame = b.node("GeometryNodeInputSceneTime", x + 1200, y - 1050).outputs["Frame"]

    tube = b.node("GeometryNodeMeshCylinder", x + 1400, y, fill_type="NONE")
    tube.inputs["Vertices"].default_value = 48
    tube.inputs["Side Segments"].default_value = 1
    b.feed(tube.inputs["Radius"], radius)
    b.feed(tube.inputs["Depth"], tall)
    centre = b.combine(mid_x, mid_y, b.math("MULTIPLY_ADD", tall, 0.5, bottom, x=x + 1400, y=y - 300), x=x + 1600,
                       y=y - 300)
    column = b.set_position(tube.outputs["Mesh"], centre, x=x + 1600, y=y)
    cx, cy, cz = b.split_xyz(b.node("GeometryNodeInputPosition", x + 1600, y - 500).outputs[0], x=x + 1800, y=y - 500)
    across = b.combine(b.math("DIVIDE", b.math("SUBTRACT", cx, mid_x, x=x + 2000, y=y - 450), radius, x=x + 2200,
                              y=y - 450),
                       b.math("DIVIDE", b.math("SUBTRACT", cy, mid_y, x=x + 2000, y=y - 600), radius, x=x + 2200,
                              y=y - 600),
                       b.math("DIVIDE", b.math("SUBTRACT", cz, bottom, x=x + 2000, y=y - 750), tall, x=x + 2200,
                              y=y - 750), x=x + 2400, y=y - 600)
    column = b.store(column, ATTR_BEAM, across, "FLOAT_VECTOR", x=x + 1800, y=y)
    column = b.store(column, ATTR_FRAME, frame, x=x + 2000, y=y)
    column = b.store(column, ATTR_EDGE, vis, x=x + 2200, y=y)
    shaded = b.node("GeometryNodeSetMaterial", x + 2400, y)
    b.feed(shaded.inputs["Geometry"], column)
    b.feed(shaded.inputs["Material"], gi.outputs["Beam Material"])

    # sparkles inside it, each rising or falling at its own speed, wrapping round at the top / bottom
    dots = b.node("GeometryNodePoints", x + 1400, y - 1300)
    b.feed(dots.inputs["Count"], gi.outputs["Beam Count"])
    index = b.node("GeometryNodeInputIndex", x + 1000, y - 1500).outputs[0]
    rnd, rnd_color = b.white_noise(b.combine(index, 0.61, 0.23, x=x + 1200, y=y - 1500), x=x + 1400, y=y - 1500)
    r1, r2, r3 = b.split_xyz(rnd_color, x=x + 1600, y=y - 1500)
    angle = b.math("MULTIPLY", r1, 2.0 * math.pi, x=x + 1800, y=y - 1400)
    out = b.math("MULTIPLY", radius, b.math("MULTIPLY", b.math("SQRT", r2, x=x + 1800, y=y - 1550), 0.9, x=x + 2000,
                                            y=y - 1550), x=x + 2200, y=y - 1550)
    way = b.math("MULTIPLY_ADD", b.math("GREATER_THAN", r3, 0.5, x=x + 1800, y=y - 1700), 2.0, -1.0, x=x + 2000,
                 y=y - 1700)
    speed = b.math("MULTIPLY", way, b.math("MULTIPLY_ADD", rnd, 0.012, 0.004, x=x + 2000, y=y - 1850), x=x + 2200,
                   y=y - 1750)
    climb = b.math("FRACT", b.math("MULTIPLY_ADD", frame, speed, b.math("MULTIPLY", rnd, 7.13, x=x + 2200, y=y - 1950),
                                   x=x + 2400, y=y - 1850), x=x + 2600, y=y - 1850)
    spot = b.combine(b.math("MULTIPLY_ADD", b.math("COSINE", angle, x=x + 2000, y=y - 1300), out, mid_x, x=x + 2400,
                            y=y - 1300),
                     b.math("MULTIPLY_ADD", b.math("SINE", angle, x=x + 2000, y=y - 1450), out, mid_y, x=x + 2400,
                            y=y - 1450),
                     b.math("MULTIPLY_ADD", climb, tall, bottom, x=x + 2800, y=y - 1700), x=x + 3000, y=y - 1400)
    b.feed(dots.inputs["Position"], spot)
    twinkle = b.math("MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY_ADD", frame, 0.9, b.math(
        "MULTIPLY", rnd, 2.0 * math.pi, x=x + 2600, y=y - 2150), x=x + 2800, y=y - 2100), x=x + 3000, y=y - 2100),
                         0.4, 0.6, x=x + 3200, y=y - 2100)
    # (thinner near the top and the bottom, where the column fades)
    ends = b.math("MULTIPLY", b.map_range(climb, 0.0, 0.1, x=x + 3000, y=y - 1950),
                  b.map_range(climb, 0.85, 1.0, 1.0, 0.0, x=x + 3000, y=y - 2250), x=x + 3200, y=y - 2250)
    size = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Star Size"], b.math("MULTIPLY_ADD", r2, 0.5, 0.25,
                                                                                     x=x + 3200, y=y - 2400),
                                     x=x + 3400, y=y - 2350),
                  b.math("MULTIPLY", b.math("MULTIPLY", twinkle, vis, x=x + 3400, y=y - 2100), ends, x=x + 3600,
                         y=y - 2200), x=x + 3800, y=y - 2300)
    star = b.node("GeometryNodeObjectInfo", x + 3000, y - 900, transform_space="ORIGINAL")
    b.feed(star.inputs["Object"], gi.outputs["Star Object"])
    stars = b.node("GeometryNodeInstanceOnPoints", x + 3400, y - 1300)
    b.feed(stars.inputs["Points"], dots.outputs["Geometry"])
    b.feed(stars.inputs["Instance"], star.outputs["Geometry"])
    b.feed(stars.inputs["Rotation"], b.combine(math.pi / 2, b.math("MULTIPLY", r3, 2.0 * math.pi, x=x + 3200,
                                                                   y=y - 1100), 0.0, x=x + 3400, y=y - 1100))
    b.feed(stars.inputs["Scale"], size)
    sparkles = _world_instances(b, stars.outputs["Instances"], me, x + 3600, y - 1300)
    there = b.boolean("AND", b.boolean("AND", gi.outputs["Beam"], gi.outputs["Main"], x=x + 3800, y=y + 300),
                      b.boolean("AND", b.compare("GREATER_THAN", p, 0.0, x=x + 3800, y=y + 150),
                                b.compare("LESS_THAN", p, 1.15, x=x + 3800, y=y), x=x + 4000, y=y + 100),
                      x=x + 4200, y=y + 200)
    return b.switch("GEOMETRY", there, None, b.join([shaded.outputs["Geometry"], sparkles], x=x + 4200, y=y),
                    x=x + 4400, y=y)


def _arcs(b, gi, geometry, d, radius, beat, x, y):
    """Lightning: jagged arcs of electricity crackle along the edge, new ones every frame (Arc Density per area of
    the faces within Arc Reach of it, a new seed every frame). An arc lies along the edge, across the way the wave
    runs: the gradient of the distance `d`, estimated per vertex from its edges (the mean of (d2 - d1)(p2 - p1) /
    |p2 - p1|^2). It bows out of the surface and is broken into a zigzag: a big bend and small kinks, its ends on the
    surface. In the arc material; ATTR_EDGE carries how bright each arc is (flaring on a beat)."""
    reach = b.math("MAXIMUM", gi.outputs["Arc Reach"], 1e-4, x=x, y=y - 200)
    off = b.on_domain(b.math("ABSOLUTE", b.math("SUBTRACT", d, radius, x=x, y=y), x=x + 200, y=y), "FACE", x=x + 400,
                      y=y)
    band = b.separate(geometry, b.compare("LESS_THAN", off, reach, x=x + 600, y=y), "FACE", x=x + 800, y=y)[0]
    ends = b.node("GeometryNodeInputMeshEdgeVertices", x, y - 400)

    def d_at(index, yy):
        n = b.node("GeometryNodeFieldAtIndex", x + 200, yy, data_type="FLOAT", domain="POINT")
        b.feed(n.inputs["Index"], index)
        b.feed(_enabled(n.inputs, "Value")[0], d)
        return _enabled(n.outputs, "Value")[0]

    step = b.vmath("SUBTRACT", ends.outputs["Position 2"], ends.outputs["Position 1"], x=x + 200, y=y - 300)
    rise = b.math("SUBTRACT", d_at(ends.outputs["Vertex Index 2"], y - 500),
                  d_at(ends.outputs["Vertex Index 1"], y - 650), x=x + 400, y=y - 550)
    slope = b.vmath("SCALE", step, scale=b.math("DIVIDE", rise, b.math(
        "MAXIMUM", b.vmath("DOT_PRODUCT", step, step, x=x + 400, y=y - 750), 1e-12, x=x + 600, y=y - 750), x=x + 800,
        y=y - 650), x=x + 1000, y=y - 400)
    band = b.store(band, _ARC_DIR, b.on_domain(slope, "EDGE", "FLOAT_VECTOR", x=x + 1200, y=y - 400), "FLOAT_VECTOR",
                   x=x + 1000, y=y)
    frame = b.node("GeometryNodeInputSceneTime", x + 1000, y + 300).outputs["Frame"]
    spots = b.node("GeometryNodeDistributePointsOnFaces", x + 1200, y, distribute_method="RANDOM")
    b.feed(spots.inputs["Mesh"], band)
    b.feed(spots.inputs["Density"], gi.outputs["Arc Density"])
    b.feed(spots.inputs["Seed"], frame)
    normal = spots.outputs["Normal"]
    index = b.node("GeometryNodeInputIndex", x + 1200, y - 1000).outputs[0]
    rnd, rnd_color = b.white_noise(b.combine(index, frame, 0.37, x=x + 1400, y=y - 1000), x=x + 1600, y=y - 1000)
    twist = b.split_xyz(rnd_color, x=x + 1800, y=y - 1000)[0]
    across = b.vmath("CROSS_PRODUCT", normal, b.named_attribute(_ARC_DIR, "FLOAT_VECTOR", x=x + 1400, y=y - 700)[0],
                     x=x + 1600, y=y - 700)
    # (where the distance does not change along the surface any way will do)
    flat = b.compare("LESS_THAN", b.vmath("LENGTH", across, x=x + 1800, y=y - 800), 1e-9, x=x + 2000, y=y - 800)
    across = b.switch("VECTOR", flat, across, b.vmath("CROSS_PRODUCT", normal, (0.31, 0.53, 0.79), x=x + 1800,
                                                      y=y - 650), x=x + 2000, y=y - 700)
    # along the edge, give or take 25 degrees
    along = b.rotate(b.vmath("NORMALIZE", across, x=x + 2200, y=y - 700), (0.0, 0.0, 0.0), normal,
                     b.math("MULTIPLY_ADD", twist, 0.9, -0.45, x=x + 2000, y=y - 1000), x=x + 2400, y=y - 700)
    side = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", along, normal, x=x + 2600, y=y - 850), x=x + 2800, y=y - 850)
    length = b.math("MULTIPLY", gi.outputs["Arc Length"], b.math("ADD", rnd, 0.5, x=x + 1800, y=y - 1150), x=x + 2000,
                    y=y - 1150)
    spots_out = b.set_position(spots.outputs["Points"], b.vmath("SCALE", normal, scale=b.math(
        "MULTIPLY", gi.outputs["Arc Thickness"], 2.0, x=x + 1400, y=y + 200), x=x + 1600, y=y + 200), x=x + 1800, y=y)
    for name, value, kind in zip(_ARC_ATTRS, (normal, side, length, rnd),
                                 ("FLOAT_VECTOR", "FLOAT_VECTOR", "FLOAT", "FLOAT")):
        spots_out = b.store(spots_out, name, value, kind, x=x + 2000, y=y)
    first = b.node("FunctionNodeAlignEulerToVector", x + 2600, y - 400, axis="X")
    b.feed(first.inputs["Vector"], along)
    turned = b.node("FunctionNodeAlignEulerToVector", x + 2800, y - 400, axis="Z", pivot_axis="X")
    b.feed(turned.inputs["Rotation"], first.outputs[0])
    b.feed(turned.inputs["Vector"], normal)
    line = b.node("GeometryNodeCurvePrimitiveLine", x + 2400, y + 400)
    line.inputs["Start"].default_value = (-0.5, 0.0, 0.0)
    line.inputs["End"].default_value = (0.5, 0.0, 0.0)
    points = b.node("GeometryNodeResampleCurve", x + 2600, y + 400)
    b.feed(points.inputs["Curve"], line.outputs["Curve"])
    points.inputs["Count"].default_value = ARC_POINTS
    laid = b.node("GeometryNodeInstanceOnPoints", x + 3000, y)
    b.feed(laid.inputs["Points"], spots_out)
    b.feed(laid.inputs["Instance"], points.outputs["Curve"])
    b.feed(laid.inputs["Rotation"], turned.outputs[0])
    b.feed(laid.inputs["Scale"], b.named_attribute("mmdd_arc_len", "FLOAT", x=x + 2800, y=y - 200)[0])
    curves = b.node("GeometryNodeRealizeInstances", x + 3200, y)
    b.feed(curves.inputs["Geometry"], laid.outputs["Instances"])
    # each arc's own values, by the curve it is (the n-th point became the n-th curve)
    which = b.on_domain(b.node("GeometryNodeInputIndex", x + 3200, y - 300).outputs[0], "CURVE", "INT", x=x + 3400,
                        y=y - 300)

    def own(name, data_type, yy):
        n = b.node("GeometryNodeSampleIndex", x + 3600, yy, data_type=data_type, domain="POINT")
        b.feed(n.inputs["Geometry"], spots_out)
        b.feed(_enabled(n.inputs, "Value")[0], b.named_attribute(name, data_type, x=x + 3400, y=yy)[0])
        b.feed(n.inputs["Index"], which)
        return _enabled(n.outputs, "Value")[0]

    arc_normal = own("mmdd_arc_normal", "FLOAT_VECTOR", y - 500)
    arc_side = own("mmdd_arc_side", "FLOAT_VECTOR", y - 700)
    arc_len = own("mmdd_arc_len", "FLOAT", y - 900)
    arc_rnd = own("mmdd_arc_rnd", "FLOAT", y - 1100)
    t = b.node("GeometryNodeSplineParameter", x + 3600, y - 1300).outputs["Factor"]
    bump = b.math("SINE", b.math("MULTIPLY", t, math.pi, x=x + 3800, y=y - 1300), x=x + 4000, y=y - 1300)
    kink = b.white_noise(b.combine(b.node("GeometryNodeInputIndex", x + 3600, y - 1500).outputs[0],
                                   b.math("MULTIPLY", frame, 1.37, x=x + 3600, y=y - 1650), 0.71, x=x + 3800,
                                   y=y - 1550), x=x + 4000, y=y - 1550)[1]
    bend = b.node("ShaderNodeTexNoise", x + 4000, y - 1800, noise_dimensions="3D")
    b.feed(bend.inputs["Vector"], b.combine(b.math("MULTIPLY_ADD", t, 1.8, b.math("MULTIPLY", arc_rnd, 17.0, x=x + 3600,
                                                                                    y=y - 1850), x=x + 3800,
                                                   y=y - 1800),
                                            b.math("MULTIPLY", arc_rnd, 31.0, x=x + 3600, y=y - 2000),
                                            b.math("MULTIPLY", frame, 0.43, x=x + 3600, y=y - 2150), x=x + 3800,
                                            y=y - 2000))
    bend.inputs["Scale"].default_value = 1.0
    bend.inputs["Detail"].default_value = 1.0
    kx, ky, _kz = b.split_xyz(kink, x=x + 4200, y=y - 1550)
    bx, by, _bz = b.split_xyz(bend.outputs[1], x=x + 4200, y=y - 1800)
    sideways = b.math("ADD", b.math("MULTIPLY_ADD", bx, 2.0, -1.0, x=x + 4400, y=y - 1800),
                      b.math("MULTIPLY_ADD", kx, 0.7, -0.35, x=x + 4400, y=y - 1550), x=x + 4600, y=y - 1700)
    outward = b.math("ADD", b.math("MULTIPLY_ADD", by, 1.0, -0.2, x=x + 4400, y=y - 2000),
                     b.math("MULTIPLY_ADD", ky, 0.5, -0.25, x=x + 4400, y=y - 2150), x=x + 4600, y=y - 2050)
    amount = b.math("MULTIPLY", b.math("MULTIPLY", arc_len, bump, x=x + 4600, y=y - 1300), 0.3, x=x + 4800, y=y - 1300)
    zigzag = b.vmath("ADD", b.vmath("SCALE", arc_side, scale=sideways, x=x + 4800, y=y - 1700),
                     b.vmath("SCALE", arc_normal, scale=outward, x=x + 4800, y=y - 2000), x=x + 5000, y=y - 1850)
    curves = b.set_position(curves.outputs["Geometry"], b.vmath("SCALE", zigzag, scale=amount, x=x + 5200, y=y - 1600),
                            x=x + 5200, y=y)
    width = b.node("GeometryNodeSetCurveRadius", x + 5400, y)
    b.feed(width.inputs["Curve"], curves)
    b.feed(width.inputs["Radius"], b.math("MULTIPLY", b.math("MULTIPLY_ADD", b.math("POWER", bump, 0.6, x=x + 5200,
                                                                                    y=y - 200), 0.7, 0.3,
                                                             x=x + 5400, y=y - 200),
                                          b.math("MULTIPLY_ADD", beat, 0.4, 1.0, x=x + 5400, y=y - 350), x=x + 5600,
                                          y=y - 250))
    bright = b.math("MULTIPLY", b.math("MULTIPLY_ADD", arc_rnd, 0.9, 0.55, x=x + 5400, y=y - 500),
                    b.math("MULTIPLY_ADD", beat, 0.8, 1.0, x=x + 5400, y=y - 650), x=x + 5600, y=y - 550)
    lit = b.store(width.outputs["Curve"], ATTR_EDGE, bright, x=x + 5600, y=y)
    lit = _remove_attributes(b, lit, _ARC_ATTRS + (_ARC_DIR,), x + 5800, y)
    tube = b.curve_to_mesh(lit, _circle(b, gi.outputs["Arc Thickness"], 4, x + 6400, y - 300), x=x + 6600, y=y)
    shaded = b.node("GeometryNodeSetMaterial", x + 6800, y)
    b.feed(shaded.inputs["Geometry"], tube)
    b.feed(shaded.inputs["Material"], gi.outputs["Arc Material"])
    on = b.boolean("AND", gi.outputs["Arcs"], b.compare("GREATER_THAN", radius, 0.0, x=x + 6800, y=y + 300),
                   x=x + 7000, y=y + 300)
    return b.switch("GEOMETRY", on, None, shaded.outputs["Geometry"], x=x + 7200, y=y)


def _strike(b, gi, radius, me, x, y):
    """The lightning strike: while the mask grows to Strike Until (the first few frames) a bolt comes down from Strike
    Height above the start point (the mask's centre) onto it, with three forks, a new shape every other frame and
    flickering like lightning does; in the arc material."""
    info = b.node("GeometryNodeObjectInfo", x, y, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    hit = info.outputs["Location"]
    up = b.vmath("NORMALIZE", _unrotate(b, me, (0.0, 0.0, 1.0), x, y - 200), x=x + 200, y=y - 200)
    frame = b.node("GeometryNodeInputSceneTime", x, y - 400).outputs["Frame"]
    shape = b.math("FLOOR", b.math("MULTIPLY", frame, 0.5, x=x + 200, y=y - 400), x=x + 400, y=y - 400)
    height = gi.outputs["Strike Height"]

    def level(vector, xx, yy):
        """`vector` without its part along up (sideways)."""
        along = b.vmath("DOT_PRODUCT", vector, up, x=xx, y=yy - 150)
        return b.vmath("SUBTRACT", vector, b.vmath("SCALE", up, scale=along, x=xx + 200, y=yy - 150), x=xx + 400,
                       y=yy)

    lean = b.vmath("SUBTRACT", b.white_noise(b.combine(shape, 0.53, 0.29, x=x + 600, y=y - 600), x=x + 800,
                                             y=y - 600)[1], (0.5, 0.5, 0.5), x=x + 1000, y=y - 600)
    top = b.vmath("ADD", b.vmath("ADD", hit, b.vmath("SCALE", up, scale=height, x=x + 1000, y=y - 200), x=x + 1200,
                                 y=y - 200),
                  b.vmath("SCALE", level(lean, x + 1200, y - 600), scale=b.math("MULTIPLY", height, 0.5, x=x + 1400,
                                                                                    y=y - 750), x=x + 1800, y=y - 600),
                  x=x + 2000, y=y - 300)

    def jagged(start, end, size, pin_start, pin_end, count, salt, xx, yy):
        """A line from `start` to `end` broken into a zigzag `size` wide (a big bend and small kinks, sideways), held
        still at the pinned ends."""
        line = b.node("GeometryNodeCurvePrimitiveLine", xx, yy)
        points = b.node("GeometryNodeResampleCurve", xx + 200, yy)
        b.feed(points.inputs["Curve"], line.outputs["Curve"])
        points.inputs["Count"].default_value = count
        t = b.node("GeometryNodeSplineParameter", xx, yy - 200).outputs["Factor"]
        straight = b.vmath("ADD", start, b.vmath("SCALE", b.vmath("SUBTRACT", end, start, x=xx + 200, y=yy - 300),
                                                 scale=t, x=xx + 400, y=yy - 300), x=xx + 600, y=yy - 300)
        kink = b.white_noise(b.combine(b.node("GeometryNodeInputIndex", xx, yy - 500).outputs[0], shape, salt,
                                       x=xx + 200, y=yy - 500), x=xx + 400, y=yy - 500)[1]
        # a few big bends, finer crackle on them and a small kink at every point, like a real bolt
        wiggle = b.vmath("SCALE", b.vmath("SUBTRACT", kink, (0.5, 0.5, 0.5), x=xx + 600, y=yy - 500), scale=0.35,
                         x=xx + 800, y=yy - 500)
        for i, (often, how_far) in enumerate(((2.2, 2.4), (11.0, 1.2))):
            bend = b.node("ShaderNodeTexNoise", xx + 400, yy - 700 - 300 * i, noise_dimensions="3D")
            b.feed(bend.inputs["Vector"], b.combine(b.math("MULTIPLY", t, often, x=xx + 200, y=yy - 700 - 300 * i),
                                                    b.math("MULTIPLY_ADD", shape, 0.37, salt + 5.0 * i, x=xx + 200,
                                                           y=yy - 850 - 300 * i),
                                                    salt * 3.1 + 7.0 * i, x=xx + 400, y=yy - 850 - 300 * i))
            bend.inputs["Detail"].default_value = 2.0
            wiggle = b.vmath("ADD", wiggle, b.vmath("SCALE", b.vmath("SUBTRACT", bend.outputs[1], (0.5, 0.5, 0.5),
                                                                     x=xx + 600, y=yy - 700 - 300 * i),
                                                    scale=how_far, x=xx + 800, y=yy - 700 - 300 * i),
                             x=xx + 1000, y=yy - 600 - 300 * i)
        hold = 1.0
        if pin_start:
            hold = b.math("MULTIPLY", t, 6.0, x=xx + 600, y=yy - 1000, clamp=True)
        if pin_end:
            hold = b.math("MULTIPLY", hold, b.math("MULTIPLY", b.math("SUBTRACT", 1.0, t, x=xx + 600, y=yy - 1150), 6.0,
                                                   x=xx + 800, y=yy - 1150, clamp=True), x=xx + 1000, y=yy - 1100)
        moved = b.vmath("SCALE", level(wiggle, xx + 1200, yy - 600), scale=b.math("MULTIPLY", size, hold, x=xx + 1200,
                                                                                   y=yy - 1000), x=xx + 1600,
                        y=yy - 700)
        return b.set_position(points.outputs["Curve"], position=b.vmath("ADD", straight, moved, x=xx + 1800,
                                                                          y=yy - 400), x=xx + 1800, y=yy)

    main = jagged(top, hit, b.math("MULTIPLY", height, 0.06, x=x + 2000, y=y - 1000), False, True, STRIKE_POINTS, 0.11,
                  x + 2200, y)
    bolts = [main]
    for k, (at, salt) in enumerate(((0.3, 1.7), (0.5, 2.9), (0.68, 4.3))):
        yy = y - 1500 - 1500 * k
        start = b.node("GeometryNodeSampleCurve", x + 2200, yy)
        b.feed(start.inputs["Curves"], main)
        start.inputs["Factor"].default_value = at
        way = b.vmath("SUBTRACT", b.white_noise(b.combine(shape, k + 0.5, 0.77, x=x + 2000, y=yy - 300),
                                                x=x + 2200, y=yy - 300)[1], (0.5, 0.5, 0.5), x=x + 2400, y=yy - 300)
        way = b.vmath("SUBTRACT", b.vmath("NORMALIZE", level(way, x + 2600, yy - 300), x=x + 3000, y=yy - 300),
                      b.vmath("SCALE", up, scale=0.7, x=x + 3000, y=yy - 450), x=x + 3200, y=yy - 350)
        reach = b.math("MULTIPLY", height, 0.1 + 0.03 * k, x=x + 3200, y=yy - 550)
        end = b.vmath("ADD", start.outputs["Position"], b.vmath("SCALE", way, scale=reach, x=x + 3400, y=yy - 450),
                      x=x + 3600, y=yy - 350)
        fork = jagged(start.outputs["Position"], end, b.math("MULTIPLY", height, 0.025, x=x + 3600, y=yy - 600), True,
                      False, 30, salt, x + 3800, yy)
        taper = b.node("GeometryNodeSetCurveRadius", x + 5800, yy)
        b.feed(taper.inputs["Curve"], fork)
        b.feed(taper.inputs["Radius"], b.math("MULTIPLY_ADD", b.node("GeometryNodeSplineParameter", x + 5600,
                                                                     yy - 200).outputs["Factor"], -0.35, 0.55,
                                              x=x + 5800, y=yy - 200))
        bolts.append(taper.outputs["Curve"])
    thick = b.node("GeometryNodeSetCurveRadius", x + 5800, y)
    b.feed(thick.inputs["Curve"], main)
    thick.inputs["Radius"].default_value = 1.0
    bolts[0] = thick.outputs["Curve"]
    # lightning flickers: bright on most frames, dim on some
    flicker = b.white_noise(b.combine(frame, 0.91, 0.17, x=x + 5800, y=y + 300), x=x + 6000, y=y + 300)[0]
    bright = b.math("MULTIPLY_ADD", b.math("GREATER_THAN", flicker, 0.3, x=x + 6200, y=y + 300), 1.4, 0.4, x=x + 6400,
                    y=y + 300)
    lit = b.store(b.join(bolts, x=x + 6000, y=y), ATTR_EDGE, bright, x=x + 6400, y=y)
    tube = b.curve_to_mesh(lit, _circle(b, b.math("MULTIPLY", gi.outputs["Arc Thickness"], 2.5, x=x + 6400, y=y - 300),
                                        5, x + 6600, y - 300), x=x + 6800, y=y)
    shaded = b.node("GeometryNodeSetMaterial", x + 7000, y)
    b.feed(shaded.inputs["Geometry"], tube)
    b.feed(shaded.inputs["Material"], gi.outputs["Arc Material"])
    striking = b.boolean("AND", b.boolean("AND", gi.outputs["Strike"], gi.outputs["Main"], x=x + 7000, y=y + 400),
                         b.boolean("AND", b.compare("GREATER_THAN", radius, 0.0, x=x + 7000, y=y + 250),
                                   b.compare("LESS_THAN", radius, gi.outputs["Strike Until"], x=x + 7000, y=y + 100),
                                   x=x + 7200, y=y + 200), x=x + 7400, y=y + 300)
    return b.switch("GEOMETRY", striking, None, shaded.outputs["Geometry"], x=x + 7400, y=y)


def _body_box(b, geometry, x, y):
    """Rest-pose bounds of `geometry`, so what is set up by them stays put while the body dances: (centre x, centre y,
    the floor (its lowest point), its height, its half width (the larger of its half sizes across, no more than a fifth
    of its height: round the body, not the arms held out))."""
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=x, y=y)
    still = b.switch("VECTOR", has_rest, b.node("GeometryNodeInputPosition", x, y - 150).outputs[0], rest, x=x + 200,
                     y=y)
    stat = b.node("GeometryNodeAttributeStatistic", x + 400, y, data_type="FLOAT_VECTOR", domain="POINT")
    b.feed(stat.inputs["Geometry"], geometry)
    b.feed(_enabled(stat.inputs, "Attribute")[0], still)
    lo, hi = _enabled(stat.outputs, "Min")[0], _enabled(stat.outputs, "Max")[0]
    lo_x, lo_y, lo_z = b.split_xyz(lo, x=x + 600, y=y)
    hi_x, hi_y, hi_z = b.split_xyz(hi, x=x + 600, y=y - 200)
    mid_x = b.math("MULTIPLY", b.math("ADD", lo_x, hi_x, x=x + 800, y=y), 0.5, x=x + 1000, y=y)
    mid_y = b.math("MULTIPLY", b.math("ADD", lo_y, hi_y, x=x + 800, y=y - 150), 0.5, x=x + 1000, y=y - 150)
    tall = b.math("SUBTRACT", hi_z, lo_z, x=x + 800, y=y - 300)
    half = b.math("MULTIPLY", b.math("MAXIMUM", b.math("SUBTRACT", hi_x, lo_x, x=x + 800, y=y - 450),
                                     b.math("SUBTRACT", hi_y, lo_y, x=x + 800, y=y - 600), x=x + 1000, y=y - 500),
                  0.5, x=x + 1200, y=y - 500)
    half = b.math("MINIMUM", half, b.math("MULTIPLY", tall, 0.2, x=x + 1200, y=y - 650), x=x + 1400, y=y - 550)
    return mid_x, mid_y, lo_z, tall, half


def _unit_band(b, segments, width, x, y):
    """A flat ring of radius 1 in the XY plane, `width` across, with ATTR_BAND running -1 .. 1 across it."""
    grid = b.node("GeometryNodeMeshGrid", x, y)
    for name, value in (("Size X", 1.0), ("Size Y", 1.0), ("Vertices X", segments + 1), ("Vertices Y", 2)):
        grid.inputs[name].default_value = value
    gx, gy, _gz = b.split_xyz(b.node("GeometryNodeInputPosition", x, y - 200).outputs[0], x=x + 200, y=y - 200)
    band = b.store(grid.outputs["Mesh"], ATTR_BAND, b.math("MULTIPLY", gy, 2.0, x=x + 400, y=y - 300), x=x + 400, y=y)
    angle = b.math("MULTIPLY", b.math("ADD", gx, 0.5, x=x + 400, y=y - 450), 2.0 * math.pi, x=x + 600, y=y - 450)
    r = b.math("MULTIPLY_ADD", gy, width, 1.0, x=x + 600, y=y - 600)
    spot = b.combine(b.math("MULTIPLY", b.math("COSINE", angle, x=x + 800, y=y - 400), r, x=x + 1000, y=y - 400),
                     b.math("MULTIPLY", b.math("SINE", angle, x=x + 800, y=y - 550), r, x=x + 1000, y=y - 550), 0.0,
                     x=x + 1200, y=y - 450)
    return b.set_position(band, position=spot, x=x + 1200, y=y)


def _petal(b, length, half_width, layer, x, y):
    """One lotus petal standing up from the origin along Z, its inside facing -Y: narrow at the foot, widest a third
    of the way up, pointed at the tip, cupped and bowed out a little. ATTR_PETAL: across it, up it, `layer`."""
    grid = b.node("GeometryNodeMeshGrid", x, y)
    for name, value in (("Size X", 1.0), ("Size Y", 1.0), ("Vertices X", 9), ("Vertices Y", 18)):
        grid.inputs[name].default_value = value
    gx, gy, _gz = b.split_xyz(b.node("GeometryNodeInputPosition", x, y - 200).outputs[0], x=x + 200, y=y - 200)
    u = b.math("MULTIPLY", gx, 2.0, x=x + 400, y=y - 200)
    v = b.math("ADD", gy, 0.5, x=x + 400, y=y - 350)
    leaf = b.store(grid.outputs["Mesh"], ATTR_PETAL, b.combine(u, v, float(layer), x=x + 600, y=y - 250),
                   "FLOAT_VECTOR", x=x + 600, y=y)
    swell = b.math("POWER", b.math("SINE", b.math("MULTIPLY", b.math("POWER", v, 0.85, x=x + 600, y=y - 450),
                                                  math.pi, x=x + 800, y=y - 450), x=x + 1000, y=y - 450), 0.8,
                   x=x + 1200, y=y - 450)
    w = b.math("MULTIPLY", b.math("MULTIPLY_ADD", swell, 0.78, 0.22, x=x + 1400, y=y - 450),
               b.math("SUBTRACT", 1.0, b.math("POWER", v, 6.0, x=x + 1200, y=y - 600), x=x + 1400, y=y - 600),
               x=x + 1600, y=y - 500)
    across = b.math("MULTIPLY", b.math("MULTIPLY", u, w, x=x + 1800, y=y - 400), half_width, x=x + 2000, y=y - 400)
    cup = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", u, u, x=x + 1800, y=y - 600), w, x=x + 2000,
                                    y=y - 600), b.math("MULTIPLY", half_width, -0.4, x=x + 1800, y=y - 750),
                 x=x + 2200, y=y - 650)
    arch = b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY", v, math.pi, x=x + 1600, y=y - 900), x=x + 1800,
                                     y=y - 900), 0.12, x=x + 2000, y=y - 900)
    tip_in = b.math("MULTIPLY", b.math("POWER", v, 3.0, x=x + 1800, y=y - 1050), 0.07, x=x + 2000, y=y - 1050)
    bow = b.math("MULTIPLY", b.math("SUBTRACT", arch, tip_in, x=x + 2200, y=y - 950), length, x=x + 2400, y=y - 950)
    spot = b.combine(across, b.math("ADD", cup, bow, x=x + 2400, y=y - 700),
                     b.math("MULTIPLY", v, length, x=x + 2400, y=y - 1150), x=x + 2600, y=y - 700)
    return b.set_position(leaf, position=spot, x=x + 2600, y=y)


def _lotus(b, gi, geometry, p, beat, x, y):
    """The lotus (Ne Zha 2's seven-colour lotus, Malenia's bloom): two rings of big petals grow up from the floor round
    the body, p running 0 -> 1 up to the moment, close into a bud over the first half (see-through, it glows), stay shut
    (and breathe on a beat) while the outfits swap inside at the moment with a flash, open out after it and sink down
    flat and shrink away. Each petal leans about the tangent at its foot, each on its own a little late. In Lotus
    Material (the particle colour); ATTR_EDGE carries the glow of the flash."""
    mid_x, mid_y, floor, tall, half = _body_box(b, geometry, x, y)
    frame = b.node("GeometryNodeInputSceneTime", x, y - 900).outputs["Frame"]
    count = gi.outputs["Lotus Petals"]
    grow = b.map_range(p, 0.0, 0.25, x=x + 1400, y=y + 300, smooth=True)
    fade = b.map_range(p, 1.38, 1.62, 1.0, 0.0, x=x + 1400, y=y + 150, smooth=True)
    off = b.math("ABSOLUTE", b.math("SUBTRACT", p, 1.0, x=x + 1400, y=y + 600), x=x + 1600, y=y + 600)
    flash = b.math("SUBTRACT", 1.0, b.math("DIVIDE", off, 0.08, x=x + 1800, y=y + 600), x=x + 2000, y=y + 600,
                   clamp=True)
    glow = b.math("MULTIPLY_ADD", flash, 0.65, 0.35, x=x + 2200, y=y + 600)
    foot = b.math("MULTIPLY", half, 1.15, x=x + 1600, y=y - 500)
    layers = []
    for layer, (length_k, width_k, out_k, shut, offset) in enumerate(((1.18, 0.3, 1.0, 0.16, 0.0),
                                                                     (1.06, 0.26, 0.82, 0.08, 0.5))):
        yy = y - 1500 - 3600 * layer
        length = b.math("MULTIPLY", tall, length_k, x=x + 1600, y=yy)
        leaf = _petal(b, length, b.math("MULTIPLY", length, width_k * 0.5, x=x + 1600, y=yy - 150), layer, x + 1800,
                      yy)
        leaf = b.store(leaf, ATTR_EDGE, glow, x=x + 4600, y=yy)
        shaded = b.node("GeometryNodeSetMaterial", x + 4800, yy)
        b.feed(shaded.inputs["Geometry"], leaf)
        b.feed(shaded.inputs["Material"], gi.outputs["Lotus Material"])
        pts = b.node("GeometryNodePoints", x + 1800, yy - 1300)
        b.feed(pts.inputs["Count"], count)
        k = b.node("GeometryNodeInputIndex", x + 1400, yy - 1500).outputs[0]
        angle = b.math("MULTIPLY", b.math("DIVIDE", b.math("ADD", k, offset, x=x + 1600, y=yy - 1500),
                                          b.math("MAXIMUM", count, 1.0, x=x + 1600, y=yy - 1650), x=x + 1800,
                                          y=yy - 1550), 2.0 * math.pi, x=x + 2000, y=yy - 1550)
        out = b.math("MULTIPLY", foot, out_k, x=x + 2000, y=yy - 1700)
        b.feed(pts.inputs["Position"], b.combine(
            b.math("MULTIPLY_ADD", b.math("COSINE", angle, x=x + 2200, y=yy - 1450), out, mid_x, x=x + 2400,
                   y=yy - 1450),
            b.math("MULTIPLY_ADD", b.math("SINE", angle, x=x + 2200, y=yy - 1600), out, mid_y, x=x + 2400, y=yy - 1600),
            floor, x=x + 2600, y=yy - 1500))
        rnd = b.white_noise(b.combine(k, 0.37 + layer, 0.71, x=x + 1600, y=yy - 1900), x=x + 1800, y=yy - 1900)[0]
        late = b.math("MULTIPLY_ADD", rnd, 0.08, 0.05 * layer, x=x + 2000, y=yy - 1900)
        close = b.map_range(p, b.math("ADD", late, 0.1, x=x + 2200, y=yy - 2000),
                            b.math("ADD", late, 0.5, x=x + 2200, y=yy - 2150), x=x + 2400, y=yy - 2050, smooth=True)
        bloom = b.map_range(p, b.math("ADD", late, 1.02, x=x + 2200, y=yy - 2300),
                            b.math("ADD", late, 1.3, x=x + 2200, y=yy - 2450), x=x + 2400, y=yy - 2350, smooth=True)
        # lying open (leaning out) -> shut (leaning in a little) -> flat on the floor; while shut it breathes
        lean = b.math("MULTIPLY_ADD", close, shut + 1.2, -1.2, x=x + 2600, y=yy - 2100)
        lean = b.math("ADD", lean, b.math("MULTIPLY", bloom, b.math("SUBTRACT", -1.5, lean, x=x + 2600, y=yy - 2400),
                                          x=x + 2800, y=yy - 2350), x=x + 3000, y=yy - 2200)
        wave = b.math("SINE", b.math("MULTIPLY_ADD", frame, 0.2, k, x=x + 2600, y=yy - 2800), x=x + 2800, y=yy - 2800)
        breath = b.math("ADD", b.math("MULTIPLY", beat, -0.06, x=x + 2800, y=yy - 2600),
                        b.math("MULTIPLY", wave, -0.015, x=x + 3000, y=yy - 2800), x=x + 3200, y=yy - 2700)
        shut_now = b.math("MULTIPLY", close, b.math("SUBTRACT", 1.0, bloom, x=x + 3000, y=yy - 2950), x=x + 3200,
                          y=yy - 2900)
        lean = b.math("ADD", lean, b.math("MULTIPLY", breath, shut_now, x=x + 3400, y=yy - 2800), x=x + 3600,
                      y=yy - 2300)
        petals = b.node("GeometryNodeInstanceOnPoints", x + 5000, yy - 1300)
        b.feed(petals.inputs["Points"], pts.outputs["Geometry"])
        b.feed(petals.inputs["Instance"], shaded.outputs["Geometry"])
        b.feed(petals.inputs["Rotation"], b.combine(lean, 0.0, b.math("SUBTRACT", angle, math.pi / 2, x=x + 3600,
                                                                      y=yy - 1700), x=x + 3800, y=yy - 1800))
        b.feed(petals.inputs["Scale"], b.math("MULTIPLY", grow, fade, x=x + 3800, y=yy - 1300))
        layers.append(petals.outputs["Instances"])
    there = b.boolean("AND", b.boolean("AND", gi.outputs["Lotus"], gi.outputs["Main"], x=x + 5200, y=y + 300),
                      b.boolean("AND", b.compare("GREATER_THAN", p, 0.0, x=x + 5200, y=y + 150),
                                b.compare("LESS_THAN", p, 1.62, x=x + 5200, y=y), x=x + 5400, y=y + 100),
                      x=x + 5600, y=y + 200)
    return b.switch("GEOMETRY", there, None, b.join(layers, x=x + 5400, y=y - 1500), x=x + 5800, y=y)


def _flames(b, gi, geometry, d, radius, me, x, y):
    """Toon flames (no simulation): a shell of flame just over the surface of `geometry`, burning in a band round the
    edge (`d` is the distance the front measures) or, with Flame Aura, all over the body as the mask passes from Flame
    Start (up) to Flame Peak (strongest) and Flame End (gone); and tongues of flame on it: cards standing up, turned to
    the camera, flickering. In Flame Material: the shell carries ATTR_FLAME (how strongly it burns) and ATTR_FRAME, the
    tongues ATTR_FLAME_CARD and, on their instances, ATTR_FLAME_SEED and ATTR_FRAME."""
    width = b.math("MINIMUM", gi.outputs["Flame Width"], b.math("MULTIPLY", b.math("MAXIMUM", radius, 0.0, x=x, y=y),
                                                                 2.0, x=x + 200, y=y), x=x + 400, y=y)
    off = b.math("ABSOLUTE", b.math("SUBTRACT", d, radius, x=x, y=y - 200), x=x + 200, y=y - 200)
    band = b.math("SUBTRACT", 1.0, b.math("DIVIDE", off, b.math("MAXIMUM", width, 1e-4, x=x + 400, y=y - 300),
                                          x=x + 600, y=y - 200), x=x + 800, y=y - 200, clamp=True)
    aura = b.math("MULTIPLY", b.map_range(radius, gi.outputs["Flame Start"], gi.outputs["Flame Peak"], x=x, y=y - 500,
                                          smooth=True),
                  b.map_range(radius, gi.outputs["Flame Peak"], gi.outputs["Flame End"], 1.0, 0.0, x=x, y=y - 700,
                              smooth=True), x=x + 200, y=y - 600)
    amount = b.switch("FLOAT", gi.outputs["Flame Aura"], band, aura, x=x + 1000, y=y - 300)
    frame = b.node("GeometryNodeInputSceneTime", x, y - 900).outputs["Frame"]
    burning = b.separate(geometry, b.compare("GREATER_THAN", b.on_domain(amount, "FACE", x=x + 1000, y=y - 500), 0.02,
                                             x=x + 1200, y=y - 500), "FACE", x=x + 1400, y=y)[0]
    shell = b.store(burning, ATTR_FLAME, amount, x=x + 1600, y=y)
    normal = b.node("GeometryNodeInputNormal", x + 1400, y - 300).outputs[0]
    lift = b.math("MULTIPLY", gi.outputs["Flame Height"], 0.05, x=x + 1600, y=y - 400)
    shell = b.set_position(shell, b.vmath("SCALE", normal, scale=lift, x=x + 1800, y=y - 300), x=x + 1800, y=y)
    shell = b.store(shell, ATTR_FRAME, frame, x=x + 2000, y=y)
    shell_mat = b.node("GeometryNodeSetMaterial", x + 2200, y)
    b.feed(shell_mat.inputs["Geometry"], shell)
    b.feed(shell_mat.inputs["Material"], gi.outputs["Flame Material"])

    # the camera (the front of the scene without one)
    cam = b.node("GeometryNodeObjectInfo", x + 1400, y - 1900, transform_space="RELATIVE")
    b.feed(cam.inputs["Object"], gi.outputs["Camera"])
    has_cam = b.compare("GREATER_THAN", b.vmath("LENGTH", cam.outputs["Scale"], x=x + 1600, y=y - 2100), 0.0,
                        x=x + 1800, y=y - 2100)
    # tongues of flame on the shell, as many as the density says where it burns, most of them along the outline as the
    # camera sees it (there they stand out of the body; over the middle they would only hide it)
    spot = b.node("GeometryNodeInputPosition", x + 1400, y - 1100).outputs[0]
    to_cam = b.switch("VECTOR", has_cam, _unrotate(b, me, (0.0, -1.0, 0.0), x + 1600, y - 1300),
                      b.vmath("SUBTRACT", cam.outputs["Location"], spot, x=x + 1600, y=y - 1100), x=x + 1800,
                      y=y - 1200)
    facing = b.math("ABSOLUTE", b.vmath("DOT_PRODUCT", b.vmath("NORMALIZE", to_cam, x=x + 2000, y=y - 1200),
                                        b.node("GeometryNodeInputNormal", x + 1800, y - 1400).outputs[0],
                                        x=x + 2200, y=y - 1300), x=x + 2400, y=y - 1300)
    side = b.math("SUBTRACT", 1.0, facing, x=x + 2600, y=y - 1300, clamp=True)
    outline = b.math("MULTIPLY_ADD", b.math("POWER", side, 2.0, x=x + 2800, y=y - 1300), 1.9, 0.1, x=x + 3000,
                     y=y - 1300)  # (twice as dense as the panel says at the outline, a twentieth of that in the middle)
    spread = b.node("GeometryNodeDistributePointsOnFaces", x + 2200, y - 600, distribute_method="RANDOM")
    b.feed(spread.inputs["Mesh"], shell)
    b.feed(spread.inputs["Density"], b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Flame Density"],
                                                               b.named_attribute(ATTR_FLAME, "FLOAT", x=x + 2000,
                                                                                 y=y - 800)[0], x=x + 2200,
                                                               y=y - 800), outline, x=x + 3200, y=y - 900))
    spread.inputs["Seed"].default_value = 11
    pts = spread.outputs["Points"]
    on_pt = b.named_attribute(ATTR_FLAME, "FLOAT", x=x + 2400, y=y - 1000)[0]
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=x + 2400, y=y - 1150)
    here = b.node("GeometryNodeInputPosition", x + 2400, y - 1300).outputs[0]
    still = b.switch("VECTOR", has_rest, here, rest, x=x + 2600, y=y - 1200)
    rnd = b.white_noise(b.vmath("SCALE", still, scale=3.7, x=x + 2800, y=y - 1200), x=x + 3000, y=y - 1200)[0]
    phase = b.math("MULTIPLY_ADD", frame, 0.9, b.math("MULTIPLY", rnd, 2.0 * math.pi, x=x + 2800, y=y - 1500),
                   x=x + 3000, y=y - 1500)
    flicker = b.math("MULTIPLY_ADD", b.math("SINE", phase, x=x + 3200, y=y - 1500), 0.15, 0.85, x=x + 3400, y=y - 1500)
    size = b.math("MULTIPLY", gi.outputs["Flame Height"], b.math("MULTIPLY_ADD", rnd, 0.9, 0.55, x=x + 3200,
                                                                  y=y - 1300), x=x + 3400, y=y - 1300)
    tall = b.math("MULTIPLY", size, b.math("MULTIPLY", b.math("MULTIPLY_ADD", on_pt, 0.65, 0.35, x=x + 3200,
                                                               y=y - 1700), flicker, x=x + 3600, y=y - 1600),
                  x=x + 3800, y=y - 1400)
    # turned to face the camera about the upright (the front of the scene without a camera)
    cx, cy, _cz = b.split_xyz(b.vmath("SUBTRACT", cam.outputs["Location"], here, x=x + 2600, y=y - 1900), x=x + 2800,
                              y=y - 1900)
    yaw = b.math("ADD", b.math("ARCTAN2", cy, cx, x=x + 3000, y=y - 1900), math.pi / 2, x=x + 3200, y=y - 1900)
    yaw = b.switch("FLOAT", has_cam, 0.0, yaw, x=x + 3400, y=y - 2000)
    pts = b.store(pts, ATTR_FLAME_SEED, rnd, x=x + 3600, y=y - 600)
    pts = b.store(pts, ATTR_FRAME, frame, x=x + 3800, y=y - 600)
    card = b.node("GeometryNodeMeshGrid", x + 3400, y - 2400)
    for name, value in (("Size X", 1.0), ("Size Y", 1.0), ("Vertices X", 2), ("Vertices Y", 6)):
        card.inputs[name].default_value = value
    gx, gy, _gz = b.split_xyz(b.node("GeometryNodeInputPosition", x + 3400, y - 2600).outputs[0], x=x + 3600,
                              y=y - 2600)
    across_up = b.combine(b.math("MULTIPLY", gx, 2.0, x=x + 3800, y=y - 2600), b.math("ADD", gy, 0.5, x=x + 3800,
                                                                                     y=y - 2750), 1.0, x=x + 4000,
                          y=y - 2650)
    card_mesh = b.store(card.outputs["Mesh"], ATTR_FLAME_CARD, across_up, "FLOAT_VECTOR", x=x + 3800, y=y - 2400)
    stand = b.node("GeometryNodeTransform", x + 4000, y - 2400)
    b.feed(stand.inputs["Geometry"], card_mesh)
    stand.inputs["Rotation"].default_value = (math.pi / 2, 0.0, 0.0)
    stand.inputs["Translation"].default_value = (0.0, 0.0, 0.5)
    card_mat = b.node("GeometryNodeSetMaterial", x + 4200, y - 2400)
    b.feed(card_mat.inputs["Geometry"], stand.outputs["Geometry"])
    b.feed(card_mat.inputs["Material"], gi.outputs["Flame Material"])
    tongues = b.node("GeometryNodeInstanceOnPoints", x + 4400, y - 600)
    b.feed(tongues.inputs["Points"], pts)
    b.feed(tongues.inputs["Instance"], card_mat.outputs["Geometry"])
    b.feed(tongues.inputs["Rotation"], b.combine(0.0, 0.0, yaw, x=x + 3600, y=y - 2000))
    b.feed(tongues.inputs["Scale"], b.combine(b.math("MULTIPLY", tall, 0.45, x=x + 4000, y=y - 1400), 1.0, tall,
                                              x=x + 4200, y=y - 1400))
    flames = b.join([shell_mat.outputs["Geometry"], tongues.outputs["Instances"]], x=x + 4600, y=y)
    lit = b.switch("BOOLEAN", gi.outputs["Flame Aura"], b.compare("GREATER_THAN", radius, 0.0, x=x + 4400, y=y + 300),
                   b.compare("GREATER_THAN", aura, 0.001, x=x + 4400, y=y + 150), x=x + 4600, y=y + 250)
    return b.switch("GEOMETRY", b.boolean("AND", gi.outputs["Flames"], lit, x=x + 4800, y=y + 300), None, flames,
                    x=x + 5000, y=y)


def _shockwave(b, gi, geometry, radius, x, y):
    """A shockwave on the floor at the big moment (the mask passing from Shock Start to Shock End): a bright ring
    spreads from the feet out to Shock Size, a fainter wide one behind it, and puffs of dust are kicked up along it
    (Dust Material, fading with ATTR_SMOKE). The rings glow by ATTR_EDGE in Shock Material, which fades them out
    across the band by ATTR_BAND."""
    mid_x, mid_y, floor, tall, half = _body_box(b, geometry, x, y)
    length = b.math("MAXIMUM", b.math("SUBTRACT", gi.outputs["Shock End"], gi.outputs["Shock Start"], x=x, y=y + 150),
                    1e-4, x=x + 200, y=y + 150)
    u = b.math("DIVIDE", b.math("SUBTRACT", radius, gi.outputs["Shock Start"], x=x, y=y + 300), length, x=x + 400,
               y=y + 250)
    t = b.math("MINIMUM", b.math("MAXIMUM", u, 0.0, x=x + 600, y=y + 300), 1.0, x=x + 800, y=y + 300)
    left = b.math("SUBTRACT", 1.0, t, x=x + 1000, y=y + 300)
    ease = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", left, left, x=x + 1200, y=y + 300), x=x + 1400, y=y + 300)
    strength = b.math("MULTIPLY", b.math("POWER", left, 1.3, x=x + 1200, y=y + 500),
                      b.map_range(t, 0.0, 0.04, x=x + 1200, y=y + 650), x=x + 1400, y=y + 500)
    reach = b.math("MULTIPLY_ADD", gi.outputs["Shock Size"], ease, b.math("MULTIPLY", half, 1.2, x=x + 1400, y=y + 100),
                   x=x + 1600, y=y + 200)
    rings = []
    for i, (width, shrink, level) in enumerate(((0.06, 1.0, 1.0), (0.3, 0.85, 0.35))):
        yy = y - 600 - 900 * i
        ring = _unit_band(b, 128, width, x + 1600, yy)
        # (the glow falls off across the band in Shock Material, by ATTR_BAND: the band has vertices only on its rims)
        ring = b.store(ring, ATTR_EDGE, b.math("MULTIPLY", strength, level, x=x + 2800, y=yy - 300), x=x + 3000, y=yy)
        px, py, _pz = b.split_xyz(b.node("GeometryNodeInputPosition", x + 3000, yy - 600).outputs[0], x=x + 3200,
                                  y=yy - 600)
        r = b.math("MULTIPLY", reach, shrink, x=x + 3200, y=yy - 750)
        spot = b.combine(b.math("MULTIPLY_ADD", px, r, mid_x, x=x + 3400, y=yy - 600),
                         b.math("MULTIPLY_ADD", py, r, mid_y, x=x + 3400, y=yy - 750),
                         b.math("MULTIPLY_ADD", tall, 0.003 * (i + 1), floor, x=x + 3400, y=yy - 900), x=x + 3600,
                         y=yy - 700)
        rings.append(b.set_position(ring, position=spot, x=x + 3800, y=yy))
    shaded = b.node("GeometryNodeSetMaterial", x + 4000, y - 600)
    b.feed(shaded.inputs["Geometry"], b.join(rings, x=x + 3900, y=y - 600))
    b.feed(shaded.inputs["Material"], gi.outputs["Shock Material"])
    # dust kicked up along the ring
    dust = b.node("GeometryNodePoints", x + 1600, y - 2400)
    dust.inputs["Count"].default_value = 28
    k = b.node("GeometryNodeInputIndex", x + 1200, y - 2600).outputs[0]
    rnd, rnd_color = b.white_noise(b.combine(k, 0.53, 0.19, x=x + 1400, y=y - 2600), x=x + 1600, y=y - 2600)
    r1, r2, r3 = b.split_xyz(rnd_color, x=x + 1800, y=y - 2600)
    angle = b.math("MULTIPLY_ADD", k, 2.0 * math.pi / 28.0, b.math("MULTIPLY", r1, 0.3, x=x + 1800, y=y - 2800),
                   x=x + 2000, y=y - 2700)
    out = b.math("MULTIPLY", reach, b.math("MULTIPLY_ADD", r2, 0.15, 0.9, x=x + 2000, y=y - 2900), x=x + 2200,
                 y=y - 2900)
    up = b.math("MULTIPLY", r3, b.math("SQRT", t, x=x + 2000, y=y - 3100), x=x + 2200, y=y - 3100)
    lift = b.math("MULTIPLY", tall, b.math("MULTIPLY_ADD", up, 0.07, 0.01, x=x + 2400, y=y - 3100), x=x + 2600,
                  y=y - 3100)
    b.feed(dust.inputs["Position"], b.combine(
        b.math("MULTIPLY_ADD", b.math("COSINE", angle, x=x + 2200, y=y - 2600), out, mid_x, x=x + 2400, y=y - 2600),
        b.math("MULTIPLY_ADD", b.math("SINE", angle, x=x + 2200, y=y - 2750), out, mid_y, x=x + 2400, y=y - 2750),
        b.math("ADD", floor, lift, x=x + 2800, y=y - 3000), x=x + 3000, y=y - 2700))
    ball = b.node("GeometryNodeMeshIcoSphere", x + 2800, y - 2200)
    ball.inputs["Radius"].default_value = 1.0
    ball.inputs["Subdivisions"].default_value = 3  # (round puffs of dust, not faceted stones)
    smooth = b.node("GeometryNodeSetShadeSmooth", x + 3000, y - 2200)
    b.feed(smooth.inputs[0], ball.outputs["Mesh"])
    puff = b.node("GeometryNodeSetMaterial", x + 3200, y - 2200)
    b.feed(puff.inputs["Geometry"], smooth.outputs[0])
    b.feed(puff.inputs["Material"], gi.outputs["Dust Material"])
    puffs = b.node("GeometryNodeInstanceOnPoints", x + 3400, y - 2400)
    b.feed(puffs.inputs["Points"], dust.outputs["Geometry"])
    b.feed(puffs.inputs["Instance"], puff.outputs["Geometry"])
    # kicked up as the ring passes, then shrinking away as they clear (puffs, not stones lying about)
    grown = b.math("MULTIPLY", b.math("ADD", rnd, 0.5, x=x + 3000, y=y - 3450),
                   b.math("MULTIPLY", b.map_range(t, 0.0, 0.15, 0.3, 1.0, x=x + 2800, y=y - 3600),
                          b.math("SUBTRACT", 1.0, b.math("POWER", t, 1.5, x=x + 2800, y=y - 3750), x=x + 3000,
                                 y=y - 3750), x=x + 3200, y=y - 3650), x=x + 3200, y=y - 3500)
    puff_size = b.math("MULTIPLY", b.math("MULTIPLY", tall, 0.02, x=x + 3000, y=y - 3300), grown, x=x + 3400,
                       y=y - 3400)
    b.feed(puffs.inputs["Scale"], b.combine(b.math("MULTIPLY", puff_size, 1.3, x=x + 3600, y=y - 3300),
                                            b.math("MULTIPLY", puff_size, 1.3, x=x + 3600, y=y - 3450),
                                            b.math("MULTIPLY", puff_size, 0.75, x=x + 3600, y=y - 3600),
                                            x=x + 3800, y=y - 3400))
    clearing = b.store(puffs.outputs["Instances"], ATTR_SMOKE, b.math("POWER", t, 1.2, x=x + 3400, y=y - 2700),
                       domain="INSTANCE", x=x + 3600, y=y - 2400)
    there = b.boolean("AND", b.boolean("AND", gi.outputs["Shock"], gi.outputs["Main"], x=x + 3800, y=y + 300),
                      b.boolean("AND", b.compare("GREATER_THAN", u, 0.0, x=x + 3800, y=y + 150),
                                b.compare("LESS_THAN", u, 1.0, x=x + 3800, y=y), x=x + 4000, y=y + 100),
                      x=x + 4200, y=y + 200)
    return b.switch("GEOMETRY", there, None, b.join([shaded.outputs["Geometry"], clearing], x=x + 4200, y=y - 600),
                    x=x + 4400, y=y)


def _soul_rings(b, gi, geometry, radius, beat, x, y):
    """Soul rings (Soul Land, 斗罗大陆): rings of light rise from the floor one after another as the mask grows from Soul
    Start to Soul Peak, each to its own height (from the knees up to above the head), and float round the body, tilting
    and bobbing, until they fade by Soul End. The instances carry ATTR_SOUL: which ring (its colour by the Soul Land
    code: yellow, yellow, purple, purple, black, black, black, red, red) and how bright (flaring on a beat)."""
    mid_x, mid_y, floor, tall, half = _body_box(b, geometry, x, y)
    count = gi.outputs["Soul Rings"]
    frame = b.node("GeometryNodeInputSceneTime", x, y - 900).outputs["Frame"]
    rings = b.node("GeometryNodePoints", x + 1600, y)
    b.feed(rings.inputs["Count"], count)
    k = b.node("GeometryNodeInputIndex", x + 1200, y - 200).outputs[0]
    many = b.math("MAXIMUM", count, 1.0, x=x + 1200, y=y - 400)
    span = b.math("SUBTRACT", gi.outputs["Soul Peak"], gi.outputs["Soul Start"], x=x + 1200, y=y - 550)
    start = b.math("MULTIPLY_ADD", b.math("DIVIDE", k, many, x=x + 1400, y=y - 450), span, gi.outputs["Soul Start"],
                   x=x + 1600, y=y - 500)
    rise_len = b.math("DIVIDE", b.math("MULTIPLY", span, 1.6, x=x + 1600, y=y - 700), many, x=x + 1800, y=y - 700)
    rise = b.map_range(radius, start, b.math("ADD", start, rise_len, x=x + 2000, y=y - 650), x=x + 2200, y=y - 550,
                       smooth=True)
    late = b.math("MULTIPLY", b.math("SUBTRACT", gi.outputs["Soul End"], gi.outputs["Soul Peak"], x=x + 1600,
                                     y=y - 900), 0.35, x=x + 1800, y=y - 900)
    fade = b.map_range(radius, b.math("SUBTRACT", gi.outputs["Soul End"], late, x=x + 2000, y=y - 850),
                       gi.outputs["Soul End"], 1.0, 0.0, x=x + 2200, y=y - 850, smooth=True)
    order = b.math("DIVIDE", k, b.math("MAXIMUM", b.math("SUBTRACT", count, 1.0, x=x + 1400, y=y - 1100), 1.0,
                                       x=x + 1600, y=y - 1100), x=x + 1800, y=y - 1050)
    level = b.math("MULTIPLY_ADD", order, 0.76, 0.12, x=x + 2000, y=y - 1050)
    swing = b.math("MULTIPLY_ADD", frame, 0.07, b.math("MULTIPLY", k, 1.9, x=x + 1800, y=y - 1350), x=x + 2000,
                   y=y - 1300)
    bob = b.math("MULTIPLY", b.math("SINE", swing, x=x + 2200, y=y - 1300), 0.012, x=x + 2400, y=y - 1300)
    climb = b.math("MULTIPLY", b.math("ADD", level, bob, x=x + 2600, y=y - 1150), rise, x=x + 2800, y=y - 1100)
    height = b.math("MULTIPLY_ADD", tall, climb, floor, x=x + 3000, y=y - 1000)
    b.feed(rings.inputs["Position"], b.combine(mid_x, mid_y, height, x=x + 3400, y=y - 900))
    glow = b.math("MULTIPLY", b.math("MULTIPLY", rise, fade, x=x + 2400, y=y - 700),
                  b.math("MULTIPLY_ADD", beat, 0.6, 1.0, x=x + 2400, y=y - 850), x=x + 2600, y=y - 750)
    pts = b.store(rings.outputs["Geometry"], ATTR_SOUL, b.combine(k, glow, 0.0, x=x + 2800, y=y - 750),
                  "FLOAT_VECTOR", x=x + 3600, y=y)
    ring = _unit_band(b, 128, 0.07, x + 1600, y - 1800)
    shaded = b.node("GeometryNodeSetMaterial", x + 2800, y - 1800)
    b.feed(shaded.inputs["Geometry"], ring)
    b.feed(shaded.inputs["Material"], gi.outputs["Soul Material"])
    tip_a = b.math("MULTIPLY_ADD", frame, 0.031, b.math("MULTIPLY", k, 2.3, x=x + 3000, y=y - 2300), x=x + 3200,
                   y=y - 2200)
    tip_b = b.math("MULTIPLY_ADD", frame, 0.027, b.math("MULTIPLY", k, 1.3, x=x + 3000, y=y - 2550), x=x + 3200,
                   y=y - 2450)
    tilt = b.combine(b.math("MULTIPLY", b.math("SINE", tip_a, x=x + 3400, y=y - 2200), 0.1, x=x + 3600, y=y - 2200),
                     b.math("MULTIPLY", b.math("COSINE", tip_b, x=x + 3400, y=y - 2450), 0.1, x=x + 3600, y=y - 2450),
                     b.math("MULTIPLY", frame, 0.01, x=x + 3600, y=y - 2700), x=x + 3800, y=y - 2400)
    size = b.math("MULTIPLY", b.math("MULTIPLY", half, b.math("MULTIPLY_ADD", k, 0.04, 1.35, x=x + 3400, y=y - 2900),
                                     x=x + 3600, y=y - 2900),
                  b.math("MULTIPLY_ADD", rise, 0.2, 0.8, x=x + 3600, y=y - 3050), x=x + 3800, y=y - 2950)
    circling = b.node("GeometryNodeInstanceOnPoints", x + 4000, y)
    b.feed(circling.inputs["Points"], pts)
    b.feed(circling.inputs["Instance"], shaded.outputs["Geometry"])
    b.feed(circling.inputs["Rotation"], tilt)
    b.feed(circling.inputs["Scale"], b.combine(size, size, 1.0, x=x + 4000, y=y - 2950))
    some = b.boolean("AND", b.compare("GREATER_THAN", count, 0.5, x=x + 4000, y=y + 450), gi.outputs["Main"],
                     x=x + 4200, y=y + 400)
    window = b.boolean("AND", b.compare("GREATER_THAN", radius, gi.outputs["Soul Start"], x=x + 4200, y=y + 250),
                       b.compare("LESS_THAN", radius, gi.outputs["Soul End"], x=x + 4200, y=y + 100), x=x + 4400,
                       y=y + 150)
    return b.switch("GEOMETRY", b.boolean("AND", some, window, x=x + 4600, y=y + 300), None,
                    circling.outputs["Instances"], x=x + 4800, y=y)


def _husk(b, gi, geometry, launch, has_launch, radius, anchor, wind, me, x, y):
    """The husk (Black Myth's 聚形散气, a cicada's shell): from the moment the old outfit goes (Clamp Distance), all of
    the old model, its locked parts too, stays behind where it was then (the recorded positions, so it holds still
    while the body dances on), holds for Husk Hold and then over Husk Span either crumbles away from the top, its faces
    breaking off and blowing away like flakes, or with Husk Float rises by Husk Rise and fades out. ATTR_HUSK tells the
    materials it is the husk (1 solid .. 0 gone). Nothing without a recording."""
    age = b.math("SUBTRACT", radius, gi.outputs["Clamp Distance"], x=x, y=y + 300)
    hold, span = gi.outputs["Husk Hold"], gi.outputs["Husk Span"]
    frozen = b.set_position(geometry, selection=has_launch, position=launch, x=x + 200, y=y)
    frozen = b.delete(frozen, b.boolean("NOT", has_launch, x=x + 200, y=y - 200), "POINT", x=x + 400, y=y)
    # ... or dancing on beside the dancer: the live old self slid out sideways (Split Offset, turned into object
    # space), or its mirror image across a plane half way out (Split Mirror: they dance facing each other's way)
    out = b.vmath("DIVIDE", _unrotate(b, me, gi.outputs["Split Offset"], x - 800, y + 900), me.outputs["Scale"],
                  x=x - 600, y=y + 900)
    slid = b.vmath("SCALE", out, scale=b.map_range(age, 0.0, gi.outputs["Split Slide"], x=x - 600, y=y + 1100,
                                                   smooth=True), x=x - 400, y=y + 1000)
    beside = b.set_position(geometry, slid, x=x - 200, y=y + 700)
    mid_x, mid_y, _floor, _tall, _half = _body_box(b, geometry, x - 1400, y + 1400)
    normal = b.vmath("NORMALIZE", out, x=x - 400, y=y + 1300)
    plane = b.vmath("ADD", b.combine(mid_x, mid_y, 0.0, x=x - 600, y=y + 1500), b.vmath("SCALE", slid, scale=0.5,
                                                                                      x=x - 400, y=y + 1500),
                    x=x - 200, y=y + 1450)
    pos = b.node("GeometryNodeInputPosition", x - 600, y + 1700).outputs[0]
    across = b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", pos, plane, x=x - 200, y=y + 1650), normal, x=x, y=y + 1600)
    flipped = b.node("GeometryNodeFlipFaces", x + 200, y + 1300)
    b.feed(flipped.inputs["Mesh"], b.set_position(geometry, position=b.vmath(
        "SUBTRACT", pos, b.vmath("SCALE", normal, scale=b.math("MULTIPLY", across, 2.0, x=x, y=y + 1800), x=x + 200,
                                 y=y + 1750), x=x + 400, y=y + 1700), x=x, y=y + 1300))
    beside = b.switch("GEOMETRY", gi.outputs["Split Mirror"], beside, flipped.outputs["Mesh"], x=x + 400, y=y + 700)
    frozen = b.switch("GEOMETRY", gi.outputs["Husk Dance"], frozen, beside, x=x + 500, y=y)
    frozen = b.store(frozen, ATTR_EDGE, 0.0, x=x + 600, y=y)
    frozen = b.store(frozen, ATTR_AHEAD, 1.0, x=x + 800, y=y)
    # (1.45) her skin and hair gone the moment she leaves it (the faces marked ATTR_SKIN)
    skin = b.named_attribute(ATTR_SKIN, "FLOAT", x=x + 600, y=y + 2300)[0]
    frozen = b.switch("GEOMETRY", gi.outputs["Husk Skinless"], frozen, b.delete(
        frozen, b.compare("GREATER_THAN", skin, 0.5, x=x + 800, y=y + 2300), "FACE", x=x + 1000, y=y + 2300),
        x=x + 1100, y=y + 2200)
    # (1.45) falling empty: after Husk Hold it drops straight down over Husk Span, faster and faster, every point
    # stopping where it lands on the pile (its height there a share of how high it was) and spreading out from her
    # middle as the rest comes down on it, in folds
    c_stat = b.node("GeometryNodeAttributeStatistic", x + 1200, y + 2600, data_type="FLOAT_VECTOR", domain="POINT")
    b.feed(c_stat.inputs["Geometry"], frozen)
    b.feed(_enabled(c_stat.inputs, "Attribute")[0], b.node("GeometryNodeInputPosition", x + 1000, y + 2700)
           .outputs[0])
    c_lo_x, c_lo_y, c_floor = b.split_xyz(_enabled(c_stat.outputs, "Min")[0], x=x + 1400, y=y + 2600)
    c_hi_x, c_hi_y, c_top = b.split_xyz(_enabled(c_stat.outputs, "Max")[0], x=x + 1400, y=y + 2400)
    c_tall = b.math("MAXIMUM", b.math("SUBTRACT", c_top, c_floor, x=x + 1600, y=y + 2500), 1e-4, x=x + 1800,
                    y=y + 2500)
    c_mid_x = b.math("MULTIPLY", b.math("ADD", c_lo_x, c_hi_x, x=x + 1600, y=y + 2700), 0.5, x=x + 1800, y=y + 2700)
    c_mid_y = b.math("MULTIPLY", b.math("ADD", c_lo_y, c_hi_y, x=x + 1600, y=y + 2850), 0.5, x=x + 1800, y=y + 2850)
    c_t = b.math("DIVIDE", b.math("SUBTRACT", age, hold, x=x + 1400, y=y + 3000),
                 b.math("MAXIMUM", span, 1e-4, x=x + 1400, y=y + 3150), x=x + 1600, y=y + 3050, clamp=True)
    c_fall = b.math("MULTIPLY", b.math("MULTIPLY", c_t, c_t, x=x + 1800, y=y + 3050), c_tall, x=x + 2000, y=y + 3050)
    c_pos = b.node("GeometryNodeInputPosition", x + 1800, y + 3300).outputs[0]
    c_x, c_y, c_z = b.split_xyz(c_pos, x=x + 2000, y=y + 3300)
    c_z0 = b.math("SUBTRACT", c_z, c_floor, x=x + 2200, y=y + 3300)
    c_dx = b.math("SUBTRACT", c_x, c_mid_x, x=x + 2200, y=y + 3450)
    c_dy = b.math("SUBTRACT", c_y, c_mid_y, x=x + 2200, y=y + 3600)
    c_round = b.math("ARCTAN2", c_dy, c_dx, x=x + 2400, y=y + 3500)
    c_folds = b.math("MULTIPLY", b.math("MULTIPLY_ADD", b.math("SINE", b.math("ADD", b.math(
        "MULTIPLY", c_round, COLLAPSE_FOLD[1], x=x + 2600, y=y + 3600), b.math(
        "MULTIPLY", b.math("DIVIDE", c_z0, c_tall, x=x + 2400, y=y + 3750), COLLAPSE_FOLD[2], x=x + 2600, y=y + 3750),
        x=x + 2800, y=y + 3650), x=x + 3000, y=y + 3650), 0.5, 0.5, x=x + 3200, y=y + 3650),
        b.math("MULTIPLY", c_tall, COLLAPSE_FOLD[0], x=x + 3000, y=y + 3800), x=x + 3400, y=y + 3700)
    c_final = b.math("ADD", b.math("MULTIPLY", c_z0, COLLAPSE_PILE, x=x + 2400, y=y + 3900), c_folds, x=x + 3600,
                     y=y + 3800)
    c_now = b.math("MAXIMUM", b.math("SUBTRACT", c_z0, c_fall, x=x + 2400, y=y + 3200), c_final, x=x + 3800,
                   y=y + 3300)
    c_past = b.math("MAXIMUM", b.math("SUBTRACT", c_fall, b.math("SUBTRACT", c_z0, c_final, x=x + 3800, y=y + 4000),
                                      x=x + 4000, y=y + 4000), 0.0, x=x + 4200, y=y + 4000)
    c_spread = b.math("MINIMUM", c_past, b.math("MULTIPLY", c_z0, COLLAPSE_SPREAD, x=x + 4000, y=y + 4150),
                      x=x + 4400, y=y + 4050)
    c_away = b.vmath("NORMALIZE", b.combine(c_dx, c_dy, 0.0, x=x + 2400, y=y + 4200), x=x + 2600, y=y + 4200)
    c_place = b.vmath("ADD", b.combine(c_x, c_y, b.math("ADD", c_floor, c_now, x=x + 4000, y=y + 3300), x=x + 4200,
                                       y=y + 3300),
                      b.vmath("SCALE", c_away, scale=c_spread, x=x + 4600, y=y + 4100), x=x + 4800, y=y + 3500)
    fallen = b.store(b.set_position(frozen, position=c_place, x=x + 5000, y=y + 3300), ATTR_HUSK, 1.0, x=x + 5100,
                     y=y + 3300)
    # floating up and fading
    gone = b.map_range(age, hold, b.math("ADD", hold, span, x=x + 600, y=y - 300), x=x + 800, y=y - 300, smooth=True)
    up = _unrotate(b, me, (0.0, 0.0, 1.0), x + 800, y - 500)
    rise = b.math("MULTIPLY", gi.outputs["Husk Rise"], b.math("MULTIPLY", gone, gone, x=x + 1000, y=y - 650),
                  x=x + 1200, y=y - 600)
    floated = b.set_position(frozen, b.vmath("SCALE", up, scale=rise, x=x + 1400, y=y - 500), x=x + 1400, y=y - 200)
    floated = b.store(floated, ATTR_HUSK, b.math("SUBTRACT", 1.0, gone, x=x + 1400, y=y - 800), x=x + 1600, y=y - 200)
    # crumbling from the top: faces break off one after another and blow away
    rest_z = b.split_xyz(anchor, x=x, y=y - 1100)[2]
    stat = b.node("GeometryNodeAttributeStatistic", x + 200, y - 1300, data_type="FLOAT", domain="POINT")
    b.feed(stat.inputs["Geometry"], frozen)
    b.feed(_enabled(stat.inputs, "Attribute")[0], rest_z)
    up_body = b.math("DIVIDE", b.math("SUBTRACT", rest_z, stat.outputs["Min"], x=x + 400, y=y - 1100),
                     b.math("MAXIMUM", stat.outputs["Range"], 1e-4, x=x + 400, y=y - 1250), x=x + 600, y=y - 1150)
    face_up = b.on_domain(up_body, "FACE", x=x + 800, y=y - 1150)
    seed = b.on_domain(anchor, "FACE", "FLOAT_VECTOR", x=x + 800, y=y - 1350)
    rnd = b.white_noise(b.vmath("SCALE", seed, scale=5.7, x=x + 1000, y=y - 1350), x=x + 1200, y=y - 1350)[0]
    order = b.math("MULTIPLY_ADD", b.math("SUBTRACT", 1.0, face_up, x=x + 1000, y=y - 1150), 0.65,
                   b.math("MULTIPLY", rnd, 0.1, x=x + 1200, y=y - 1500), x=x + 1400, y=y - 1200)
    start = b.math("MULTIPLY_ADD", span, order, hold, x=x + 1800, y=y - 1150)
    tf = b.math("DIVIDE", b.math("SUBTRACT", age, start, x=x + 2000, y=y - 1150),
                b.math("MAXIMUM", b.math("MULTIPLY", span, 0.3, x=x + 1800, y=y - 1350), 1e-4, x=x + 2000, y=y - 1350),
                x=x + 2200, y=y - 1200, clamp=True)
    face_t = b.on_domain(tf, "FACE", x=x + 2400, y=y - 1200)
    intact = b.delete(frozen, b.compare("GREATER_THAN", face_t, 0.0, x=x + 2600, y=y - 1000), "FACE", x=x + 2800,
                      y=y - 900)
    breaking = b.boolean("AND", b.compare("GREATER_THAN", face_t, 0.0, x=x + 2600, y=y - 1300),
                         b.compare("LESS_THAN", face_t, 0.999, x=x + 2600, y=y - 1450), x=x + 2800, y=y - 1350)
    moving = b.separate(frozen, breaking, "FACE", x=x + 3000, y=y - 1200)[0]
    split = b.node("GeometryNodeSplitEdges", x + 3200, y - 1200)
    b.feed(split.inputs["Mesh"], moving)
    flake_t = b.on_domain(tf, "FACE", x=x + 3000, y=y - 1600)
    centre = b.on_domain(b.node("GeometryNodeInputPosition", x + 2800, y - 1800).outputs[0], "FACE", "FLOAT_VECTOR",
                         x=x + 3000, y=y - 1800)
    face_normal = b.on_domain(b.node("GeometryNodeInputNormal", x + 2800, y - 2000).outputs[0], "FACE",
                              "FLOAT_VECTOR", x=x + 3000, y=y - 2000)
    scaled = b.node("GeometryNodeScaleElements", x + 3400, y - 1200, domain="FACE")
    b.feed(scaled.inputs["Geometry"], split.outputs["Mesh"])
    b.feed(scaled.inputs["Scale"], b.math("POWER", b.math("SUBTRACT", 1.0, flake_t, x=x + 3200, y=y - 1600), 0.6,
                                          x=x + 3400, y=y - 1600))
    b.feed(scaled.inputs["Center"], centre)
    fly = _fly(b, gi, flake_t, face_normal, seed, rnd, wind, me, x + 3400, y - 2200)
    flown = b.set_position(scaled.outputs["Geometry"], fly, x=x + 4600, y=y - 1200)
    crumbled = b.store(b.join([intact, flown], x=x + 4800, y=y - 1000), ATTR_HUSK, 1.0, x=x + 5000, y=y - 1000)
    husk = b.switch("GEOMETRY", gi.outputs["Husk Float"], crumbled, floated, x=x + 5200, y=y - 500)
    # ... or shrinking to a figurine on a clear stand beside the dancer, there to stay: about its own feet (it may be
    # dancing), hopping over in an arc and landing with a little bounce
    shrink = b.map_range(age, hold, b.math("ADD", hold, span, x=x + 600, y=y - 2600), x=x + 800, y=y - 2600,
                         smooth=True)
    stat = b.node("GeometryNodeAttributeStatistic", x + 800, y - 2800, data_type="FLOAT_VECTOR", domain="POINT")
    b.feed(stat.inputs["Geometry"], frozen)
    b.feed(_enabled(stat.inputs, "Attribute")[0], b.node("GeometryNodeInputPosition", x + 600, y - 3000).outputs[0])
    lo_x, lo_y, lo_z = b.split_xyz(_enabled(stat.outputs, "Min")[0], x=x + 1000, y=y - 2800)
    hi_x, hi_y, hi_z = b.split_xyz(_enabled(stat.outputs, "Max")[0], x=x + 1000, y=y - 3000)
    feet = b.combine(b.math("MULTIPLY", b.math("ADD", lo_x, hi_x, x=x + 1200, y=y - 2800), 0.5, x=x + 1400,
                            y=y - 2800),
                     b.math("MULTIPLY", b.math("ADD", lo_y, hi_y, x=x + 1200, y=y - 2950), 0.5, x=x + 1400,
                            y=y - 2950), lo_z, x=x + 1600, y=y - 2850)
    size = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", shrink, 6.0 / 7.0, x=x + 1200, y=y - 3200), x=x + 1400,
                  y=y - 3200)
    away = b.vmath("DIVIDE", _unrotate(b, me, gi.outputs["Figurine Offset"], x + 1200, y - 3400), me.outputs["Scale"],
                   x=x + 1400, y=y - 3400)
    hop = b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY", shrink, math.pi, x=x + 1200, y=y - 3600), x=x + 1400,
                                    y=y - 3600), b.math("MULTIPLY", b.math("SUBTRACT", hi_z, lo_z, x=x + 1200,
                                                                           y=y - 3800), 0.3, x=x + 1400, y=y - 3800),
                 x=x + 1600, y=y - 3700)
    landed = b.vmath("ADD", b.vmath("ADD", feet, b.vmath("SCALE", away, scale=shrink, x=x + 1600, y=y - 3400),
                                    x=x + 1800, y=y - 3300),
                     b.vmath("SCALE", up, scale=hop, x=x + 1800, y=y - 3600), x=x + 2000, y=y - 3400)
    here = b.node("GeometryNodeInputPosition", x + 1800, y - 3000).outputs[0]
    figure = b.set_position(frozen, position=b.vmath("ADD", landed, b.vmath("SCALE", b.vmath(
        "SUBTRACT", here, feet, x=x + 2000, y=y - 3000), scale=size, x=x + 2200, y=y - 3000), x=x + 2400, y=y - 3000),
                            x=x + 2600, y=y - 2700)
    figure = b.store(figure, ATTR_HUSK, 1.0, x=x + 2800, y=y - 2700)
    # the stand: a clear disc under its feet, coming in as it lands
    tall_now = b.math("SUBTRACT", hi_z, lo_z, x=x + 1800, y=y - 4000)
    disc = b.node("GeometryNodeMeshCylinder", x + 2000, y - 4200, fill_type="NGON")
    disc.inputs["Vertices"].default_value = 48
    disc.inputs["Radius"].default_value = 1.0
    disc.inputs["Depth"].default_value = 1.0
    grown = b.map_range(shrink, 0.6, 1.0, x=x + 2000, y=y - 4400, smooth=True)
    stand_r = b.math("MULTIPLY", b.math("MULTIPLY", tall_now, 0.06, x=x + 2200, y=y - 4400), grown, x=x + 2400,
                     y=y - 4400)
    stand_h = b.math("MULTIPLY", tall_now, 0.012, x=x + 2200, y=y - 4550)
    stand = b.node("GeometryNodeTransform", x + 2600, y - 4200)
    b.feed(stand.inputs["Geometry"], disc.outputs["Mesh"])
    b.feed(stand.inputs["Translation"], b.vmath("ADD", b.vmath("ADD", feet, b.vmath("SCALE", away, scale=shrink,
                                                                                     x=x + 2200, y=y - 4700),
                                                               x=x + 2400, y=y - 4700),
                                                b.vmath("SCALE", up, scale=b.math("MULTIPLY", stand_h, -0.5, x=x + 2400,
                                                                                  y=y - 4850), x=x + 2600, y=y - 4850),
                                                x=x + 2800, y=y - 4750))
    b.feed(stand.inputs["Scale"], b.combine(stand_r, stand_r, stand_h, x=x + 2600, y=y - 4500))
    stand_mat = b.node("GeometryNodeSetMaterial", x + 2800, y - 4200)
    b.feed(stand_mat.inputs["Geometry"], stand.outputs["Geometry"])
    b.feed(stand_mat.inputs["Material"], gi.outputs["Stand Material"])
    figure = b.join([figure, b.switch("GEOMETRY", b.compare("GREATER_THAN", grown, 0.0, x=x + 2800, y=y - 4400), None,
                                      stand_mat.outputs["Geometry"], x=x + 3000, y=y - 4300)], x=x + 3200, y=y - 2700)
    husk = b.switch("GEOMETRY", gi.outputs["Husk Figurine"], husk, figure, x=x + 5300, y=y - 500)
    husk = b.switch("GEOMETRY", gi.outputs["Husk Collapse"], husk, fallen, x=x + 5350, y=y - 400)  # (1.45)
    stays = b.math("MULTIPLY_ADD", span, b.switch("FLOAT", gi.outputs["Husk Collapse"], 1.0, COLLAPSE_STAY,
                                                  x=x + 4600, y=y + 100), hold, x=x + 4800, y=y + 50)
    lasting = b.boolean("OR", b.compare("LESS_THAN", age, stays, x=x + 5000, y=y + 50), gi.outputs["Husk Figurine"],
                        x=x + 5100, y=y + 50)
    there = b.boolean("AND", gi.outputs["Husk"], b.boolean("AND", b.compare("GREATER_EQUAL", age, 0.0, x=x + 5000,
                                                                            y=y + 200), lasting, x=x + 5200,
                                                           y=y + 150), x=x + 5400, y=y + 200)
    return b.switch("GEOMETRY", there, None, husk, x=x + 5600, y=y)


def _fly(b, gi, t, normal, seed, rnd, wind, me, x, y):
    """Offset of a piece that has left the surface, t going 0 -> 1 over its flight: it pops out along
    the normal, drifts with the wind (accelerating, each piece at its own speed) and swirls in a noise.
    `wind` is in object space; the swirl is turned by the object's rotation `me`, so it stays put in the world."""
    inv = b.math("SUBTRACT", 1.0, t, x=x, y=y)
    pop = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", inv, inv, x=x + 150, y=y), x=x + 300, y=y)
    burst = b.vmath("SCALE", normal, scale=b.math("MULTIPLY", pop, gi.outputs["Burst"], x=x + 450, y=y),
                    x=x + 600, y=y)
    speed = b.math("ADD", rnd, 0.5, x=x, y=y - 200)
    drift = b.math("MULTIPLY", b.math("MULTIPLY", t, t, x=x + 150, y=y - 200), speed, x=x + 300, y=y - 200)
    gust = b.vmath("SCALE", wind, scale=drift, x=x + 600, y=y - 200)
    noise = b.node("ShaderNodeTexNoise", x, y - 400, noise_dimensions="4D")
    b.feed(noise.inputs["Vector"], seed)
    b.feed(noise.inputs["W"], b.math("MULTIPLY", t, 1.5, x=x - 200, y=y - 450))
    b.feed(noise.inputs["Scale"], b.math("MULTIPLY", gi.outputs["Noise Scale"], 0.6, x=x - 200, y=y - 600))
    noise.inputs["Detail"].default_value = 1.0
    # Noise colour channels wander around 0.5; recentre and amplify to roughly -1..1.
    swirl = b.vmath("SUBTRACT", noise.outputs[1], (0.5, 0.5, 0.5), x=x + 200, y=y - 400)
    amount = b.math("MULTIPLY", gi.outputs["Turbulence"], b.math("MULTIPLY", t, 4.0, x=x + 200, y=y - 600),
                    x=x + 400, y=y - 600)
    swirl = _unrotate(b, me, b.vmath("SCALE", swirl, scale=amount, x=x + 600, y=y - 400), x + 800, y - 400)
    return b.vmath("ADD", b.vmath("ADD", burst, gust, x=x + 800, y=y - 100), swirl, x=x + 1000, y=y - 250)


def _islands(b, geometry, x, y):
    """(1.50) (`geometry`, the island each of its points is in), the same every time. Blender 3.6's Mesh Island node
    joins the points along the edges on many threads at once, and now and then a join is lost: one island comes out
    as two (never two as one), about once in a hundred evaluations of a mesh of 150 000 points. Every field that asked
    for the islands worked them out again, so for a frame a piece had another middle, another count, another random
    number, now here, now there. So they are worked out twice here (each captured on the geometry: two evaluations,
    not one shared), an island is named by the index of its first point, and the smaller name under the two is taken:
    the coarser of the two partitions, wrong only if both lose a join in the same island at the same time. The names
    are on the geometry that comes back: go on from that one."""
    firsts = []
    for k in range(2):
        found = b.node("GeometryNodeInputMeshIsland", x + 400 * k, y - 300).outputs["Island Index"]
        geometry, held = b.capture(geometry, found, x=x + 400 * k, y=y)
        lead = b.accumulate(1.0, held, x=x + 400 * k, y=y - 450, output="Leading")
        index = b.node("GeometryNodeInputIndex", x + 400 * k, y - 600).outputs[0]
        mine = b.switch("FLOAT", b.compare("EQUAL", lead, 1.0, x=x + 400 * k, y=y - 750), 0.0, index,
                        x=x + 400 * k + 200, y=y - 700)
        firsts.append(b.accumulate(mine, held, x=x + 400 * k + 200, y=y - 450))
    return b.capture(geometry, b.math("MINIMUM", firsts[0], firsts[1], x=x + 800, y=y - 450), x=x + 1000, y=y)


def _pieces(b, geometry, anchor, size, extra_key, x, y):
    """Cut a mesh into chunks about `size` across: 3D Voronoi cells in rest space (so the cuts stick to
    the body) plus the mesh's own islands. Returns the split mesh and per-piece fields
    (island, count, centre, rest centre, normal); pieces never mix faces with a different `extra_key`.
    (1.50: the island is the index of its first point, kept on the mesh that comes back: _islands.)"""
    cell = b.node("ShaderNodeTexVoronoi", x, y, voronoi_dimensions="3D", feature="F1")
    b.feed(cell.inputs["Vector"], anchor)
    b.feed(cell.inputs["Scale"], b.math("DIVIDE", 1.0, b.math("MAXIMUM", size, 1e-4, x=x - 200, y=y - 200),
                                        x=x - 100, y=y - 150))
    key = b.vmath("DOT_PRODUCT", cell.outputs["Color"], (1.0, 0.618, 0.381), x=x + 200, y=y)
    key = b.math("MULTIPLY_ADD", extra_key, 3.0, key, x=x + 400, y=y)
    face_key = b.on_domain(key, "FACE", x=x + 600, y=y)
    face_sq = b.on_domain(b.math("MULTIPLY", key, key, x=x + 600, y=y - 150), "FACE", x=x + 800, y=y - 150)
    # An edge is a cut when its faces disagree: mean(key^2) - mean(key)^2 > 0 over the faces of the edge.
    mean = b.on_domain(face_key, "EDGE", x=x + 800, y=y)
    spread = b.math("SUBTRACT", b.on_domain(face_sq, "EDGE", x=x + 1000, y=y - 150),
                    b.math("MULTIPLY", mean, mean, x=x + 1000, y=y), x=x + 1200, y=y)
    split = b.node("GeometryNodeSplitEdges", x + 1400, y)
    b.feed(split.inputs["Mesh"], geometry)
    b.feed(split.inputs["Selection"], b.compare("GREATER_THAN", spread, 1e-7, x=x + 1400, y=y - 200))
    pieces_mesh, island = _islands(b, split.outputs["Mesh"], x + 1400, y - 400)
    count = b.accumulate(1.0, island, x=x + 1600, y=y - 300)
    center = b.vmath("SCALE", b.accumulate(b.node("GeometryNodeInputPosition", x + 1400, y - 600).outputs[0],
                                           island, "FLOAT_VECTOR", x=x + 1600, y=y - 500),
                     scale=b.math("DIVIDE", 1.0, count, x=x + 1800, y=y - 300), x=x + 2000, y=y - 500)
    rest_center = b.vmath("SCALE", b.accumulate(anchor, island, "FLOAT_VECTOR", x=x + 1600, y=y - 700),
                          scale=b.math("DIVIDE", 1.0, count, x=x + 1800, y=y - 750), x=x + 2000, y=y - 700)
    normal = b.vmath("NORMALIZE", b.accumulate(b.node("GeometryNodeInputNormal", x + 1400, y - 900).outputs[0],
                                               island, "FLOAT_VECTOR", x=x + 1600, y=y - 900),
                     x=x + 2000, y=y - 900)
    return pieces_mesh, island, count, center, rest_center, normal


def _scale_cells(b, anchor, size, x, y):
    """Scales: 3D Voronoi cells about `size` across on the rest position, each face in the cell of its centre, so both
    outfits are cut into the same scales where they overlap. Returns face fields (key, cell, site): a number that tells
    cells apart on a cut (the Voronoi colour), an integer naming the cell (the unit cube of the scaled space its site
    lies in, 8 bits an axis: exact as a float) and the cell's site (rest space)."""
    scale = b.math("DIVIDE", 1.0, b.math("MAXIMUM", size, 1e-4, x=x - 200, y=y - 250), x=x, y=y - 250)
    voronoi = b.node("ShaderNodeTexVoronoi", x + 200, y, voronoi_dimensions="3D", feature="F1")
    b.feed(voronoi.inputs["Vector"], b.on_domain(anchor, "FACE", "FLOAT_VECTOR", x=x, y=y))
    b.feed(voronoi.inputs["Scale"], scale)
    key = b.on_domain(b.vmath("DOT_PRODUCT", voronoi.outputs["Color"], (1.0, 0.618, 0.381), x=x + 400, y=y),
                      "FACE", x=x + 600, y=y)
    site = b.on_domain(voronoi.outputs["Position"], "FACE", "FLOAT_VECTOR", x=x + 400, y=y - 200)
    lattice = b.vmath("FLOOR", b.vmath("SCALE", site, scale=scale, x=x + 600, y=y - 250), x=x + 800, y=y - 250)
    wrapped = b.vmath("MODULO", b.vmath("ADD", lattice, (1024.0, 1024.0, 1024.0), x=x + 1000, y=y - 250),
                      (256.0, 256.0, 256.0), x=x + 1200, y=y - 250)
    cell = b.vmath("DOT_PRODUCT", wrapped, (1.0, 256.0, 65536.0), x=x + 1400, y=y - 250)
    return key, cell, site


def _flip(b, gi, field_group, geometry, d, path, radius, keep, new, glow, x, y, plates=False):
    """Scales (Mystique): `geometry` cut into scales (_scale_cells) that turn over where the edge passes, while it moves
    Flip Width on, about an axis across the way the wave runs (`path`, the clean distance along it), popping up off
    the surface so they clear it. The old outfit shows the first half of the turn (flat to edge-on, then it is gone),
    the new outfit (`new`) the second half (edge-on to flat), so together a scale turns over with the old outfit on
    one side and the new one on the other. `d` is the distance timing a vertex, `keep` (old outfit) faces that never
    turn. Turning scales glint (ATTR_EDGE) when `glow` is on.

    A scale is timed by its site: the Field group probed there (the sphere's distance and the edge noise at the site,
    or the arrival distance of the vertex nearest to it), the same in both outfits whatever else the scale holds.
    Measured on the posed body (Use Rest Position off) it is the mean distance of its faces instead. Scales are only
    timed in a band around the edge (on a copy of it; farther away a face is simply before or behind the edge) and
    only the turning ones are cut out of the mesh.

    With `plates` (armour plates, Mark 50) nothing turns over: behind the edge each plate (Plate Size) rises off the
    surface by Plate Lift, tilting a little, and settles back while the edge moves Plate Width on; nothing goes."""
    size = gi.outputs["Plate Size" if plates else "Scale Size"]
    # (the width grows in with the radius, so nothing turns before the edge sets off)
    width = b.math("MAXIMUM", b.math("MINIMUM", gi.outputs["Plate Width" if plates else "Flip Width"],
                                     b.math("MULTIPLY", b.math("MAXIMUM", radius, 0.0, x=x - 400, y=y - 1300), 2.0,
                                            x=x - 200, y=y - 1300), x=x, y=y - 1250), 1e-4, x=x + 200, y=y - 1250)
    # The band: a scale reaches about one and a half scale sizes from its site, so a face farther than this from the
    # edge belongs to a scale that is all before or all behind it. The scales are timed on a copy of the band only.
    face_d = b.on_domain(d, "FACE", x=x, y=y - 400)
    margin = b.math("MULTIPLY_ADD", size, 3.5, b.math("MULTIPLY", width, 0.5, x=x, y=y - 600), x=x + 200, y=y - 550)
    near = b.compare("LESS_THAN", b.math("ABSOLUTE", b.math("SUBTRACT", radius, face_d, x=x + 200, y=y - 400),
                                         x=x + 400, y=y - 400), margin, x=x + 600, y=y - 450)
    band = b.separate(geometry, near, "FACE", x=x + 800, y=y)[0]

    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=x + 800, y=y - 1000)
    anchor = b.switch("VECTOR", has_rest, b.node("GeometryNodeInputPosition", x + 800, y - 1150).outputs[0], rest,
                      x=x + 1000, y=y - 1000)
    key, cell, site = _scale_cells(b, anchor, size, x + 1200, y - 1000)
    # Timing at the site: the arrival distance there is the one of the band's vertex nearest to it on the rest pose.
    on_rest = b.set_position(band, position=anchor, x=x + 1200, y=y - 1600)
    nearest = b.node("GeometryNodeSampleNearest", x + 1400, y - 1600, domain="POINT")
    b.feed(nearest.inputs["Geometry"], on_rest)
    b.feed(nearest.inputs["Sample Position"], site)
    sampled = b.node("GeometryNodeSampleIndex", x + 1600, y - 1600, data_type="FLOAT", domain="POINT")
    b.feed(sampled.inputs["Geometry"], on_rest)
    b.feed(_enabled(sampled.inputs, "Value")[0], b.named_attribute(ATTR_ARRIVAL, "FLOAT", x=x + 1400, y=y - 1800)[0])
    b.feed(sampled.inputs["Index"], nearest.outputs["Index"])
    site_arrival = b.switch("FLOAT", gi.outputs["Use Arrival"], 0.0, _enabled(sampled.outputs, "Value")[0],
                            x=x + 1800, y=y - 1600)
    probe = b.node("GeometryNodeGroup", x + 2000, y - 1400)
    probe.node_tree = field_group
    for spec in FIELD_INPUTS:
        b.feed(probe.inputs[spec[0]], gi.outputs[spec[0]])
    b.feed(probe.inputs["Probe"], True)
    b.feed(probe.inputs["Probe Point"], site)
    b.feed(probe.inputs["Probe Arrival"], site_arrival)
    # ... on the posed body, the mean distance of the scale's faces
    total = b.accumulate(face_d, cell, x=x + 2000, y=y - 1900, domain="FACE")
    faces = b.accumulate(1.0, cell, x=x + 2000, y=y - 2100, domain="FACE")
    timing = b.switch("FLOAT", gi.outputs["Use Rest Position"], b.math("DIVIDE", total, faces, x=x + 2200, y=y - 2000),
                      probe.outputs["Distance"], x=x + 2400, y=y - 1600)
    # a little earlier or later at random, the same in both outfits: random by the site
    jitter = b.math("MULTIPLY", b.math("SUBTRACT", b.white_noise(b.vmath("SCALE", site, scale=1.37, x=x + 2000,
                                                                         y=y - 2300), x=x + 2200, y=y - 2300)[0],
                                       0.5, x=x + 2400, y=y - 2300), b.math("MULTIPLY", size, 0.5, x=x + 2400,
                                                                             y=y - 2450), x=x + 2600, y=y - 2300)
    turned = b.math("MULTIPLY_ADD", b.math("SUBTRACT", radius, b.math("ADD", timing, jitter, x=x + 2600, y=y - 1700),
                                           x=x + 2800, y=y - 1700),
                    b.math("DIVIDE", 1.0, width, x=x + 2800, y=y - 1900), 0.0 if plates else 0.5, x=x + 3000,
                    y=y - 1750, clamp=True)
    timed = b.store(band, ATTR_FLIP, turned, "FLOAT", "FACE", x=x + 3000, y=y + 300)
    # Back on the whole mesh (never cut here: no seams on the faces that do not turn): a band face is the how-manieth
    # band face it is in the copy; the others are wholly before (0) or behind (1) the edge.
    band_index = b.math("SUBTRACT", b.accumulate(b.switch("FLOAT", near, 0.0, 1.0, x=x + 2800, y=y + 600), None,
                                                 x=x + 3000, y=y + 600, domain="FACE", output="Leading"), 1.0,
                        x=x + 3200, y=y + 600)
    from_band = b.node("GeometryNodeSampleIndex", x + 3200, y + 300, data_type="FLOAT", domain="FACE")
    b.feed(from_band.inputs["Geometry"], timed)
    b.feed(_enabled(from_band.inputs, "Value")[0], b.named_attribute(ATTR_FLIP, "FLOAT", x=x + 3000, y=y + 450)[0])
    b.feed(from_band.inputs["Index"], band_index)
    elsewhere = b.switch("FLOAT", b.compare("GREATER_THAN", radius, face_d, x=x + 3000, y=y + 800), 0.0, 1.0,
                         x=x + 3200, y=y + 800)
    staged = b.store(geometry, ATTR_FLIP, b.switch("FLOAT", near, elsewhere, _enabled(from_band.outputs, "Value")[0],
                                                   x=x + 3400, y=y + 500), "FLOAT", "FACE", x=x + 3600, y=y + 200)
    turn = b.named_attribute(ATTR_FLIP, "FLOAT", x=x + 3200, y=y - 300)[0]
    awake = 0.0
    if plates:  # nothing goes; the plates in the band rise and settle
        gone = False
        moving = b.boolean("AND", b.compare("GREATER_THAN", turn, 0.0, x=x + 3400, y=y - 300),
                           b.compare("LESS_THAN", turn, 1.0, x=x + 3400, y=y - 450), x=x + 3600, y=y - 400)
        # (1.39) the awakening: from Awake At every plate pushes out over Awake Span and stays up
        awake = b.map_range(radius, gi.outputs["Awake At"], b.math("ADD", gi.outputs["Awake At"], b.math(
            "MAXIMUM", gi.outputs["Awake Span"], 1e-4, x=x + 3000, y=y - 2700), x=x + 3200, y=y - 2700), x=x + 3400,
                            y=y - 2650, smooth=True)
        moving = b.boolean("OR", moving, b.compare("GREATER_THAN", awake, 0.0, x=x + 3600, y=y - 2650), x=x + 3800,
                           y=y - 500)
    elif new:  # the second half: edge-on to flat
        gone = b.compare("LESS_EQUAL", turn, 0.5, x=x + 3400, y=y - 300)
        moving = b.compare("LESS_THAN", turn, 1.0, x=x + 3400, y=y - 450)
    else:  # the first half: flat to edge-on
        loose = b.boolean("NOT", keep, x=x + 3200, y=y - 600)
        gone = b.boolean("AND", b.compare("GREATER_EQUAL", turn, 0.5, x=x + 3400, y=y - 300), loose,
                         x=x + 3600, y=y - 300)
        moving = b.boolean("AND", b.compare("GREATER_THAN", turn, 0.0, x=x + 3400, y=y - 450), loose,
                           x=x + 3600, y=y - 450)
    if plates:
        left = staged
    else:
        left = b.delete(staged, gone, "FACE", x=x + 3600, y=y)
        # (loose vertices and edges, without faces, come and go with the edge like the grown outfit's)
        loose = b.compare("LESS_THAN", b.node("GeometryNodeInputMeshVertexNeighbors", x + 3400, y + 500).outputs[
            "Face Count"], 0.5, x=x + 3600, y=y + 500)
        behind = b.compare("GREATER_THAN", radius, d, x=x + 3600, y=y + 650)
        left = b.delete(left, b.boolean("AND", loose, b.boolean("NOT", behind, x=x + 3800, y=y + 650) if new else
                                        behind, x=x + 4000, y=y + 550), "POINT", x=x + 3800, y=y + 300)
    turning, still = b.separate(left, moving, "FACE", x=x + 3800, y=y)
    # The mesh's own seams (PMX splits it at every UV seam) are welded first, so a scale turns as one plate, then the
    # turning part is cut into its scales: an edge is a cut where its faces belong to different cells. Parts that only
    # share a cell (an arm and the side of the body) stay apart and turn on their own.
    weld = b.node("GeometryNodeMergeByDistance", x + 4000, y + 200)
    b.feed(weld.inputs["Geometry"], turning)
    b.feed(weld.inputs["Distance"], b.math("MULTIPLY", size, 0.001, x=x + 3800, y=y + 300))
    face_sq = b.on_domain(b.math("MULTIPLY", key, key, x=x + 3600, y=y - 700), "FACE", x=x + 3800, y=y - 700)
    mean_key = b.on_domain(key, "EDGE", x=x + 3800, y=y - 550)
    spread = b.math("SUBTRACT", b.on_domain(face_sq, "EDGE", x=x + 4000, y=y - 700),
                    b.math("MULTIPLY", mean_key, mean_key, x=x + 4000, y=y - 550), x=x + 4200, y=y - 600)
    split = b.node("GeometryNodeSplitEdges", x + 4200, y)
    b.feed(split.inputs["Mesh"], weld.outputs["Geometry"])
    b.feed(split.inputs["Selection"], b.compare("GREATER_THAN", spread, 1e-7, x=x + 4400, y=y - 600))
    # Each piece turns about its own middle.
    plates_mesh, island = _islands(b, split.outputs["Mesh"], x + 4400, y - 900)
    position = b.node("GeometryNodeInputPosition", x + 4400, y - 1050).outputs[0]
    normal = b.node("GeometryNodeInputNormal", x + 4400, y - 1200).outputs[0]
    count = b.accumulate(1.0, island, x=x + 4600, y=y - 900)
    center = b.vmath("SCALE", b.accumulate(position, island, "FLOAT_VECTOR", x=x + 4600, y=y - 1050),
                     scale=b.math("DIVIDE", 1.0, count, x=x + 4800, y=y - 900), x=x + 5000, y=y - 1000)
    up = b.vmath("NORMALIZE", b.accumulate(normal, island, "FLOAT_VECTOR", x=x + 4600, y=y - 1200),
                 x=x + 4800, y=y - 1200)
    # the way the wave runs over the piece: the path distance against the positions (sum of (d - mean) * (p - mean))
    run = b.vmath("SUBTRACT", b.accumulate(b.vmath("SCALE", position, scale=path, x=x + 4400, y=y - 1400), island,
                                           "FLOAT_VECTOR", x=x + 4600, y=y - 1400),
                  b.vmath("SCALE", center, scale=b.accumulate(path, island, x=x + 4600, y=y - 1550),
                          x=x + 4800, y=y - 1550), x=x + 5000, y=y - 1450)
    along = b.vmath("SUBTRACT", run, b.vmath("SCALE", up, scale=b.vmath("DOT_PRODUCT", run, up, x=x + 5000,
                                                                         y=y - 1650), x=x + 5200, y=y - 1650),
                    x=x + 5400, y=y - 1500)
    flat = b.compare("LESS_THAN", b.vmath("LENGTH", along, x=x + 5600, y=y - 1650), 1e-12, x=x + 5800, y=y - 1650)
    along = b.switch("VECTOR", flat, along, b.vmath("CROSS_PRODUCT", up, (0.31, 0.53, 0.79), x=x + 5600,
                                                    y=y - 1800), x=x + 6000, y=y - 1550)
    axis = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", up, along, x=x + 6200, y=y - 1500), x=x + 6400, y=y - 1500)
    # (the trailing side comes up and the scale tips over forwards)
    part = b.named_attribute(ATTR_FLIP, "FLOAT", x=x + 5000, y=y - 1900)[0]
    half_turn = b.math("MULTIPLY", part, math.pi, x=x + 5200, y=y - 1900)
    angle = b.math("SUBTRACT", half_turn, math.pi, x=x + 5400, y=y - 2000) if new else half_turn
    rise = b.math("SINE", half_turn, x=x + 5400, y=y - 1850)
    band_rise = rise  # (what the glint goes by)
    height = b.math("MULTIPLY", size, 0.5, x=x + 5600, y=y - 2100)
    if plates:  # a slight tilt this way or that and a lift, each plate its own
        # (1.39: up for good once awake, a little: the armour opens at its seams)
        rise = b.math("MAXIMUM", rise, b.math("MULTIPLY", awake, AWAKE_LIFT, x=x + 5400, y=y - 1700), x=x + 5600,
                      y=y - 1750)
        plate_rnd = b.white_noise(b.vmath("SCALE", center, scale=2.17, x=x + 5000, y=y - 2300), x=x + 5200,
                                  y=y - 2300)[0]
        angle = b.math("MULTIPLY", rise, b.math("MULTIPLY_ADD", plate_rnd, 0.6, -0.3, x=x + 5400, y=y - 2300),
                       x=x + 5600, y=y - 2250)
        height = b.math("MULTIPLY", gi.outputs["Plate Lift"], b.math("MULTIPLY_ADD", plate_rnd, 0.6, 0.7, x=x + 5400,
                                                                     y=y - 2450), x=x + 5600, y=y - 2400)
    turned_pos = b.rotate(position, center, axis, angle, x=x + 6600, y=y - 1200)
    lift = b.vmath("SCALE", up, scale=b.math("MULTIPLY", rise, height, x=x + 5800, y=y - 2000), x=x + 6000, y=y - 2000)
    moved_plates = b.set_position(plates_mesh, position=b.vmath("ADD", turned_pos, lift, x=x + 6800, y=y - 1300),
                                  x=x + 7000, y=y)
    # a glint as it stands edge-on
    glint = b.math("MULTIPLY", b.math("POWER", band_rise, 4.0, x=x + 6600, y=y - 2000), 0.82, x=x + 6800, y=y - 2000)
    glint = b.switch("FLOAT", glow, 0.0, glint, x=x + 7000, y=y - 2000)
    if plates:  # (on top of the rim the outfit already has)
        glint = b.math("MAXIMUM", glint, b.named_attribute(ATTR_EDGE, "FLOAT", x=x + 7000, y=y - 2200)[0], x=x + 7200,
                       y=y - 2100)
    moved = b.store(moved_plates, ATTR_EDGE, glint, x=x + 7200, y=y)
    joined = b.join([still, moved], x=x + 7400, y=y)
    return _remove_attributes(b, joined, (ATTR_FLIP,), x + 7600, y)


def _old_distance(b, gi, field, x, y):
    """The distance that times the old outfit: the edge's, or with the new outfit clamping shut (Clamp) the same for
    all of it, so it all goes when the halves close (within Clamp Jitter: a few percent, none for the husk)."""
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=x, y=y)
    seed = b.switch("VECTOR", has_rest, b.node("GeometryNodeInputPosition", x, y - 150).outputs[0], rest,
                    x=x + 200, y=y - 50)
    jitter = b.math("MULTIPLY_ADD", b.white_noise(b.vmath("SCALE", seed, scale=3.3, x=x + 400, y=y - 50),
                                                  x=x + 600, y=y - 50)[0], gi.outputs["Clamp Jitter"], 1.0, x=x + 800,
                    y=y - 50)
    return b.switch("FLOAT", gi.outputs["Clamp"], field["Distance"],
                    b.math("MULTIPLY", gi.outputs["Clamp Distance"], jitter, x=x + 800, y=y - 200), x=x + 1000, y=y)


def build_base_group(field_group, venom_group):
    """Modifier for the OLD outfit: shrink away under the new one, or break into flakes, chunks and particles."""
    ng = _new_group(BASE_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in BASE_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")

    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -2000, 0)
    go = b.node("NodeGroupOutput", 4800, 0)

    field = _field_node(b, field_group, gi, -1900, -300)
    radius, beat = field["Radius"], field["Beat"]
    distance = _old_distance(b, gi, field, -2300, 500)
    # The age (how far the edge has moved on since it passed) is measured on the body and stored, so pieces that
    # leave behind moves away keep the timing of the vertex they came from (a posed distance would change).
    # (1.42) the creature turning back into her: outside a ball shrinking from Return Reach to nothing she is back, as
    # if the edge had never come (her pieces long gone)
    ret_frame = b.switch("FLOAT", gi.outputs["Effect Clock"], b.node("GeometryNodeInputSceneTime", -2900, 900)
                         .outputs["Frame"], gi.outputs["Effect Time"], x=-2700, y=900)
    ret_u = b.math("DIVIDE", b.math("SUBTRACT", ret_frame, gi.outputs["Return At"], x=-2500, y=900),
                   b.math("MAXIMUM", gi.outputs["Return Frames"], 1e-3, x=-2500, y=750), x=-2300, y=850, clamp=True)
    ret_ball = b.math("MULTIPLY", gi.outputs["Return Reach"], b.math("SUBTRACT", 1.0, b.math(
        "MULTIPLY", ret_u, ret_u, x=-2100, y=850), x=-1900, y=850), x=-1700, y=850)
    ret_rest, ret_has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-2500, y=1150)
    ret_far = b.vmath("DISTANCE", b.switch("VECTOR", ret_has_rest, b.node("GeometryNodeInputPosition", -2500, 1300)
                                           .outputs[0], ret_rest, x=-2300, y=1200), gi.outputs["Return Centre"],
                      x=-2100, y=1150)
    returned = b.boolean("AND", b.boolean("AND", b.compare("GREATER_THAN", gi.outputs["Return Frames"], 0.5, x=-1900,
                                                           y=1300),
                                          b.compare("GREATER_THAN", ret_u, 0.0, x=-1900, y=1150), x=-1700, y=1250),
                         b.compare("GREATER_THAN", ret_far, ret_ball, x=-1700, y=1100), x=-1500, y=1150)
    geometry = b.store(gi.outputs["Geometry"], ATTR_AGE,
                       b.switch("FLOAT", returned, b.math("SUBTRACT", radius, distance, x=-1700, y=-150), -1e6,
                                x=-1600, y=-100), x=-1500, y=0)
    age = b.named_attribute(ATTR_AGE, "FLOAT", x=-1700, y=-450)[0]
    d = b.math("SUBTRACT", radius, age, x=-1500, y=-450)
    lock = b.named_attribute(ATTR_LOCK, "BOOLEAN", x=-1700, y=-600)[0]
    free = b.boolean("NOT", lock, x=-1500, y=-600)
    normal = b.node("GeometryNodeInputNormal", -1500, -800).outputs[0]
    position = b.node("GeometryNodeInputPosition", -1500, -950).outputs[0]
    # Rest position seeds the per-piece random numbers, so they do not flicker while the body moves.
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-1700, y=-1100)
    anchor = b.switch("VECTOR", has_rest, position, rest, x=-1500, y=-1100)
    # The surface ahead of the edge (black veins, frost, char, stone, gold, silk, code: materials draw it from
    # disperse_ahead, 0 far ahead .. 1 at the edge). The zone grows in with the radius, so nothing shows at the very
    # start. It follows the wave also when the old outfit goes all at once (Clamp): it freezes over, then shatters.
    reach = b.math("MINIMUM", gi.outputs["Surface Reach"],
                   b.math("MULTIPLY", b.math("MAXIMUM", radius, 0.0, x=-2000, y=-2900), 2.0, x=-1800, y=-2900),
                   x=-1600, y=-2850)
    # (1.29) The prelude: before the front sets off the zone grows in from the start points over Prelude Frames,
    # pulsing with a heartbeat that quickens (the veins throb under her skin before the goo comes out: the tips of her
    # fingers and toes go dark on each beat)
    pre_frame = b.switch("FLOAT", gi.outputs["Effect Clock"], b.node("GeometryNodeInputSceneTime", -2600, -3300)
                         .outputs["Frame"], gi.outputs["Effect Time"], x=-2400, y=-3300)  # (1.30: its own clock)
    pre_on = b.compare("GREATER_THAN", gi.outputs["Prelude Frames"], 0.5, x=-2200, y=-3450)
    pre_u = b.math("DIVIDE", b.math("SUBTRACT", pre_frame, gi.outputs["Prelude From"], x=-2200, y=-3300),
                   b.math("MAXIMUM", gi.outputs["Prelude Frames"], 1e-3, x=-2200, y=-3600), x=-2000, y=-3300,
                   clamp=True)
    pre_reach = b.math("MULTIPLY", gi.outputs["Surface Reach"], b.map_range(pre_u, 0.0, 1.0, x=-1800, y=-3450,
                                                                           smooth=True), x=-1600, y=-3450)
    reach = b.switch("FLOAT", pre_on, reach, b.math("MAXIMUM", reach, pre_reach, x=-1400, y=-3450), x=-1200,
                     y=-3450)
    wave_d = b.switch("FLOAT", gi.outputs["Clamp"], d, field["Distance"], x=-1600, y=-3100)
    ahead = b.map_range(wave_d, b.math("ADD", radius, reach, x=-1400, y=-2950), radius, x=-1200, y=-2950,
                        smooth=True)
    # (the beats: a lub and a softer dub, Prelude Beats of them over the prelude and as many again by its end)
    beats_n = gi.outputs["Prelude Beats"]
    pre_phase = b.math("MULTIPLY", b.math("MULTIPLY", beats_n, 6.2832, x=-2000, y=-3800),
                       b.math("MULTIPLY_ADD", b.math("MULTIPLY", pre_u, pre_u, x=-2000, y=-3950), 0.6, pre_u,
                              x=-1800, y=-3950), x=-1600, y=-3850)
    lub = b.math("POWER", b.math("MAXIMUM", b.math("SINE", pre_phase, x=-1400, y=-3800), 0.0, x=-1200, y=-3800),
                 8.0, x=-1000, y=-3800)
    dub = b.math("MULTIPLY", b.math("POWER", b.math("MAXIMUM", b.math("SINE", b.math(
        "SUBTRACT", pre_phase, 1.1, x=-1400, y=-4000), x=-1200, y=-4000), 0.0, x=-1000, y=-4000), 8.0, x=-800,
        y=-4000), 0.6, x=-600, y=-4000)
    heart = b.math("MAXIMUM", lub, dub, x=-400, y=-3900)
    weak = b.math("MULTIPLY_ADD", heart, 0.3, 0.7, x=-200, y=-3900)  # (0.7 .. 1 on the beats while it builds up)
    grown_in = b.math("POWER", pre_u, 3.0, x=-200, y=-4050)
    strength = b.math("ADD", weak, b.math("MULTIPLY", grown_in, b.math("SUBTRACT", 1.0, weak, x=0, y=-4000), x=200,
                                          y=-4000), x=400, y=-3950)
    # (and fuller while it runs, so the veins are thick enough to see on her hands and feet: the zone's values raised
    # to a power that goes from 0.55 back to 1 by the end)
    fuller = b.math("POWER", ahead, b.math("MULTIPLY_ADD", grown_in, 0.45, 0.55, x=400, y=-4150), x=600, y=-4100)
    ahead = b.switch("FLOAT", pre_on, ahead, b.math("MULTIPLY", fuller, strength, x=600, y=-3950), x=800, y=-3950)
    # Silk cocoon: where the silk spreads it swells the old outfit out (locked parts stay).
    puff = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Swell"], ahead, x=-1000, y=-3100),
                  b.switch("FLOAT", free, 0.0, 1.0, x=-1000, y=-3250), x=-800, y=-3150)
    swollen = b.set_position(geometry, b.vmath("SCALE", normal, scale=puff, x=-600, y=-3150), x=-600, y=-2900)
    geometry = b.switch("GEOMETRY", b.compare("NOT_EQUAL", gi.outputs["Swell"], 0.0, x=-600, y=-2700), geometry,
                        swollen, x=-400, y=-2800)
    # (1.40) Skin bulges: lumps crawl under the old outfit ahead of the edge (a 4D noise on the rest shape, moving on
    # with the frame), more and bigger the nearer the edge comes; none where it has passed, none on locked parts
    bulge_size = b.math("MAXIMUM", gi.outputs["Bulge Size"], 1e-4, x=-1000, y=-5000)
    b_reach = b.math("MINIMUM", gi.outputs["Bulge Reach"], b.math("MULTIPLY", b.math("MAXIMUM", radius, 0.0, x=-1200,
                                                                                    y=-5200), 2.0, x=-1000, y=-5200),
                     x=-800, y=-5150)
    near = b.map_range(wave_d, b.math("ADD", radius, b_reach, x=-600, y=-5150), radius, x=-400, y=-5150, smooth=True)
    near = b.math("MULTIPLY", near, b.compare("GREATER_THAN", wave_d, radius, x=-400, y=-5350), x=-200, y=-5200)
    b_noise = b.node("ShaderNodeTexNoise", -600, -5500, noise_dimensions="4D")
    b.feed(b_noise.inputs["Vector"], b.vmath("DIVIDE", anchor, b.combine(bulge_size, bulge_size, bulge_size,
                                                                         x=-1000, y=-5600), x=-800, y=-5500))
    b.feed(b_noise.inputs["W"], b.math("MULTIPLY", b.node("GeometryNodeInputSceneTime", -1000, -5800)
                                       .outputs["Frame"], 0.05, x=-800, y=-5800))
    b_noise.inputs["Scale"].default_value = 1.0
    b_noise.inputs["Detail"].default_value = 0.0
    lump = b.map_range(b_noise.outputs["Fac"], b.math("MULTIPLY_ADD", near, -0.14, 0.62, x=-400, y=-5650),
                       b.math("MULTIPLY_ADD", near, -0.1, 0.75, x=-400, y=-5800), x=-200, y=-5600, smooth=True)
    lift = b.math("MULTIPLY", b.math("MULTIPLY", lump, b.math("POWER", near, 0.7, x=-200, y=-5850), x=0, y=-5700),
                  b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Bulges"], bulge_size, x=0, y=-5950), 0.35, x=200,
                         y=-5950), x=200, y=-5750)
    lift = b.math("MULTIPLY", lift, b.switch("FLOAT", free, 0.0, 1.0, x=200, y=-6100), x=400, y=-5800)
    bulged = b.set_position(geometry, b.vmath("SCALE", normal, scale=lift, x=600, y=-5800), x=600, y=-5500)
    geometry = b.switch("GEOMETRY", b.compare("GREATER_THAN", gi.outputs["Bulges"], 0.0, x=600, y=-5300), geometry,
                        bulged, x=800, y=-5400)
    # Leave behind: flakes, chunks and particles start from where the body was when they broke off (recorded
    # in world space at build time, see launch.py) instead of riding along with the dancing body.
    space, has_space = _launch_space(b, gi, -1700, -1500)
    launch, has_launch = _recorded(b, space, has_space, ATTR_LAUNCH, -1700, -1300)
    # The wind blows in the world: undo the object's own rotation and scale, also while the whole model turns.
    me = _self_info(b, -1700, -1900)
    wind = b.vmath("DIVIDE", _unrotate(b, me, gi.outputs["Wind"], -1500, -1900), me.outputs["Scale"],
                   x=-1300, y=-1900)

    def left_behind(geo, x, y):
        moved = b.set_position(geo, selection=has_launch, position=launch, x=x, y=y - 150)
        return b.switch("GEOMETRY", gi.outputs["Leave Behind"], geo, moved, x=x + 200, y=y)

    # Sucked in (a magical girl's brooch): the target is the body's vertex nearest to Suck Target on the rest pose,
    # where it is now (it moves with the dance). Pieces spiral into it about the world's up, closing in faster and
    # faster.
    on_rest = b.set_position(gi.outputs["Geometry"], position=anchor, x=-1500, y=-2400)
    nearest = b.node("GeometryNodeSampleNearest", -1300, -2400, domain="POINT")
    b.feed(nearest.inputs["Geometry"], on_rest)
    b.feed(nearest.inputs["Sample Position"], gi.outputs["Suck Target"])
    target_now = b.node("GeometryNodeSampleIndex", -1100, -2400, data_type="FLOAT_VECTOR", domain="POINT")
    b.feed(target_now.inputs["Geometry"], gi.outputs["Geometry"])
    b.feed(_enabled(target_now.inputs, "Value")[0], position)
    b.feed(target_now.inputs["Index"], nearest.outputs["Index"])
    target = _enabled(target_now.outputs, "Value")[0]
    up = _unrotate(b, me, (0.0, 0.0, 1.0), -1100, -2650)

    def sucked(start, t, x, y):
        """Where something that set off from `start` is after `t` (0 .. 1) of its flight into the target."""
        close = b.math("MULTIPLY", t, t, x=x, y=y - 150)
        spun = b.rotate(start, target, up, b.math("MULTIPLY", gi.outputs["Suck Turns"],
                                                  b.math("MULTIPLY", close, 2.0 * math.pi, x=x, y=y - 300),
                                                  x=x + 200, y=y - 300), x=x + 400, y=y)
        toward = b.vmath("ADD", target, b.vmath("SCALE", b.vmath("SUBTRACT", spun, target, x=x + 600, y=y),
                                                scale=b.math("SUBTRACT", 1.0, close, x=x + 600, y=y - 150),
                                                x=x + 800, y=y), x=x + 1000, y=y)
        arc = b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY", t, math.pi, x=x + 600, y=y - 300), x=x + 800,
                                        y=y - 300),
                     b.math("MULTIPLY", b.vmath("LENGTH", b.vmath("SUBTRACT", start, target, x=x + 600, y=y - 450),
                                                x=x + 800, y=y - 450), 0.15, x=x + 1000, y=y - 450),
                     x=x + 1000, y=y - 300)
        return b.vmath("ADD", toward, b.vmath("SCALE", up, scale=arc, x=x + 1200, y=y - 300), x=x + 1200, y=y)

    # --- Shrink away (tutorial): sink under the new outfit, then delete behind the edge.
    inside = b.compare("LESS_EQUAL", d, radius, x=-1200, y=600)
    shrink = b.vmath("SCALE", normal, scale=b.math("MULTIPLY", gi.outputs["Shrink"], -1.0, x=-1200, y=450),
                     x=-1000, y=450)
    shrunk = b.set_position(geometry, shrink, b.boolean("AND", inside, free, x=-1000, y=600), x=-800, y=700)
    deep = b.compare("LESS_THAN", d, b.math("SUBTRACT", radius, gi.outputs["Delete Offset"], x=-1000, y=300),
                     x=-800, y=350)
    shrunk = b.delete(shrunk, b.boolean("AND", deep, free, x=-600, y=350), "POINT", x=-400, y=700)

    # --- Disintegrate: behind the front, faces break into flakes that fly off and shrink to nothing.
    room =b.math("MAXIMUM", b.math("SUBTRACT", gi.outputs["Reach"], d, x=-1200, y=-150), 1e-4, x=-1000, y=-150)

    def lifetime(flight, y):
        # 0 at the front, 1 once the piece is gone. Pieces that break off late get a shorter flight so
        # they are gone when the mask stops growing.
        span = b.math("MINIMUM", flight, room, x=-800, y=y)
        return b.math("DIVIDE", age, span, x=-600, y=y, clamp=True)

    t = lifetime(gi.outputs["Flight"], -100)
    started = b.boolean("AND", b.compare("GREATER_THAN", b.on_domain(age, "FACE", x=-1000, y=-400), 0.0,
                                         x=-800, y=-400), free, x=-600, y=-400)
    gone = b.compare("GREATER_EQUAL", b.on_domain(t, "FACE", x=-400, y=-250), 0.999, x=-200, y=-250)
    intact = b.delete(geometry, started, "FACE", x=-200, y=200)
    flakes = b.separate(geometry, b.boolean("AND", started, b.boolean("NOT", gone, x=0, y=-300), x=200, y=-300),
                        "FACE", x=400, y=0)[0]
    sub = b.node("GeometryNodeSubdivideMesh", 600, 0)
    b.feed(sub.inputs["Mesh"], flakes)
    b.feed(sub.inputs["Level"], gi.outputs["Flake Subdivide"])
    split = b.node("GeometryNodeSplitEdges", 800, 0)
    b.feed(split.inputs["Mesh"], sub.outputs["Mesh"])
    split_mesh = left_behind(split.outputs["Mesh"], 800, 250)

    # Everything below is per flake: face averages on the split mesh.
    tf = b.on_domain(t, "FACE", x=600, y=-500)
    center = b.on_domain(position, "FACE", "FLOAT_VECTOR", x=600, y=-650)
    face_normal = b.on_domain(normal, "FACE", "FLOAT_VECTOR", x=600, y=-800)
    seed = b.on_domain(anchor, "FACE", "FLOAT_VECTOR", x=600, y=-950)
    rnd, rnd_color = b.white_noise(b.vmath("SCALE", seed, scale=7.31, x=800, y=-950), x=1000, y=-950)

    scale = b.node("GeometryNodeScaleElements", 1000, 0, domain="FACE")
    b.feed(scale.inputs["Geometry"], split_mesh)
    shrinking = b.math("POWER", b.math("SUBTRACT", 1.0, tf, x=800, y=-300), 0.6, x=1000, y=-300)
    b.feed(scale.inputs["Scale"], b.math("MULTIPLY", gi.outputs["Flake Size"], shrinking, x=1200, y=-300))
    b.feed(scale.inputs["Center"], center)

    axis = b.vmath("SUBTRACT", rnd_color, (0.5, 0.5, 0.5), x=1200, y=-1100)
    turn = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Spin"], tf, x=1200, y=-1250),
                  b.math("MULTIPLY_ADD", rnd, 2.0, -1.0, x=1200, y=-1400), x=1400, y=-1300)
    turned = b.rotate(position, center, axis, turn, x=1600, y=-1100)
    flown = b.vmath("ADD", turned, _fly(b, gi, tf, face_normal, seed, rnd, wind, me, x=1200, y=-1600),
                    x=2600, y=-1100)
    # ... or spiralling into the brooch, each flake tumbling about its centre on the way
    into = b.vmath("ADD", sucked(center, tf, 1200, -2400), b.vmath("SUBTRACT", turned, center, x=2400, y=-2200),
                   x=2600, y=-2300)
    flown = b.switch("VECTOR", gi.outputs["Suck"], flown, into, x=2700, y=-1200)
    flakes = b.set_position(scale.outputs["Geometry"], position=flown, x=2800, y=0)
    # Bright as they break off, fading out; the injected material glow raises this to the 8th power.
    fade = b.math("POWER", b.math("SUBTRACT", 1.0, tf, x=2600, y=-300), 0.25, x=2800, y=-300)
    pop = b.math("MULTIPLY_ADD", beat, 0.1, 1.0, x=2800, y=-450)  # twice as bright on a beat (to the 8th power)
    fade = b.math("MULTIPLY", fade, pop, x=2900, y=-350)
    flakes = b.store(flakes, ATTR_EDGE, b.switch("FLOAT", gi.outputs["Flake Glow"], 0.0, fade, x=3000, y=-300),
                     x=3000, y=0)
    broken = b.join([intact, flakes], x=3200, y=200)
    old = b.switch("GEOMETRY", gi.outputs["Fragments"], shrunk, broken, x=3400, y=400)

    # --- Cast off: behind the front the old outfit breaks into armour-like chunks that are thrown out
    # along their normals, tumble, fall and shrink away (locked parts never break).
    chunks, c_island, c_count, c_center, c_rest, c_normal = _pieces(b, geometry, anchor, gi.outputs["Piece Size"],
                                                                     lock, -1200, 2200)
    chunk_d = b.math("DIVIDE", b.accumulate(d, c_island, x=1000, y=2000), c_count, x=1200, y=2000)
    chunk_age = b.math("SUBTRACT", radius, chunk_d, x=1400, y=2000)
    chunk_span = b.math("MINIMUM", gi.outputs["Flight"],
                        b.math("MAXIMUM", b.math("SUBTRACT", gi.outputs["Reach"], chunk_d, x=1400, y=1850), 1e-4,
                               x=1600, y=1850), x=1800, y=1850)
    ct = b.math("DIVIDE", chunk_age, chunk_span, x=2000, y=1950, clamp=True)
    moving = b.boolean("AND", b.compare("GREATER_THAN", chunk_age, 0.0, x=1600, y=2150), free, x=1800, y=2150)
    # Leave behind: a chunk is thrown from where the body was when it broke off, all of it at that moment. That
    # is recorded per face corner (a vertex on a cut belongs to two chunks that break at different times); on
    # the cut mesh the corners of a vertex agree. Centre and normal below then come from the frozen chunk.
    chunk_launch, has_chunk_launch = _recorded(b, space, has_space, ATTR_CHUNK_LAUNCH, 1000, 3300)
    frozen = b.set_position(chunks, selection=b.boolean("AND", moving, has_chunk_launch, x=1800, y=3150),
                            position=chunk_launch, x=2000, y=3300)
    chunks = b.switch("GEOMETRY", gi.outputs["Leave Behind"], chunks, frozen, x=2200, y=3300)
    crnd, crnd_color = b.white_noise(b.vmath("SCALE", c_rest, scale=4.77, x=1600, y=2350), x=1800, y=2350)
    thrown = b.math("SUBTRACT", 1.0, b.math("POWER", b.math("SUBTRACT", 1.0, ct, x=2000, y=2300), 2.0,
                                            x=2200, y=2300), x=2400, y=2300)
    blast = b.vmath("SCALE", c_normal, scale=b.math("MULTIPLY", gi.outputs["Chunk Force"], thrown, x=2600, y=2300),
                    x=2800, y=2300)
    drop = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Chunk Force"], -1.5, x=2600, y=2500),
                  b.math("MULTIPLY", ct, ct, x=2600, y=2650), x=2800, y=2550)
    chunk_turn = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Spin"], ct, x=2400, y=2700),
                        b.math("MULTIPLY_ADD", crnd, 2.0, -1.0, x=2400, y=2850), x=2600, y=2800)
    chunk_turned = b.rotate(position, c_center, b.vmath("SUBTRACT", crnd_color, (0.5, 0.5, 0.5), x=2600, y=2950),
                            chunk_turn, x=2800, y=2800)
    shrinking = b.math("SUBTRACT", 1.0, b.math("POWER", ct, 3.0, x=2800, y=3000), x=3000, y=3000)
    chunk_pos = b.vmath("ADD", c_center, b.vmath("SCALE", b.vmath("SUBTRACT", chunk_turned, c_center, x=3000, y=2850),
                                                 scale=shrinking, x=3200, y=2850), x=3400, y=2850)
    # they fall down in the world
    fall = _unrotate(b, me, b.combine(0.0, 0.0, drop, x=3400, y=2500), 3600, 2450)
    chunk_pos = b.vmath("ADD", b.vmath("ADD", chunk_pos, blast, x=3600, y=2600), fall, x=3800, y=2600)
    chunks = b.set_position(chunks, selection=moving, position=chunk_pos, x=4000, y=2200)
    chunks = b.delete(chunks, b.boolean("AND", b.compare("GREATER_EQUAL", ct, 0.999, x=3800, y=2100), free,
                                        x=4000, y=2050), "POINT", x=4200, y=2200)
    chunk_glow = b.math("POWER", b.math("SUBTRACT", 1.0, ct, x=3800, y=1900), 0.25, x=4000, y=1900)
    chunk_glow = b.switch("FLOAT", moving, 0.0, b.math("MULTIPLY", chunk_glow, pop, x=4100, y=1750), x=4200, y=1900)
    chunks = b.store(chunks, ATTR_EDGE, b.switch("FLOAT", gi.outputs["Flake Glow"], 0.0, chunk_glow, x=4400, y=1900),
                     x=4400, y=2200)
    old = b.switch("GEOMETRY", gi.outputs["Chunks"], old, chunks, x=4600, y=600)

    # --- Scales (Mystique): the old outfit turns away scale by scale, the first half of each scale's turn (flat to
    # edge-on); the new outfit turns in on the other side.
    scales = _flip(b, gi, field_group, geometry, d, field["Path"], radius, lock, False, gi.outputs["Edge Glow"],
                   -1200, 5000)
    old = b.switch("GEOMETRY", gi.outputs["Scales"], old, scales, x=4700, y=700)

    # --- (1.41) The splat storm / the blocks: the faces that broke off go as dots or bricks (_dots); the rest of her
    # stays, the blocks' a little ahead of the edge snapped to their grid (coarse, like a game of the 1990s)
    dots_old = _dots(b, gi, b.delete(geometry, lock, "FACE", x=-1400, y=60000), age, anchor, False, -1200, 60000)
    snap_cell = b.math("MAXIMUM", gi.outputs["Dot Size"], 1e-4, x=3800, y=60500)
    snap_cells = b.combine(snap_cell, snap_cell, snap_cell, x=4000, y=60500)
    snapped_old = b.vmath("MULTIPLY", b.vmath("FLOOR", b.vmath("ADD", b.vmath("DIVIDE", position, snap_cells, x=4200,
                                                                              y=60500), (0.5, 0.5, 0.5), x=4400,
                                                               y=60500), x=4600, y=60500), snap_cells, x=4800, y=60500)
    near_snap = b.boolean("AND", b.boolean("AND", gi.outputs["Blocks"], free, x=4600, y=60700),
                          b.compare("GREATER_THAN", age, b.math("MULTIPLY", gi.outputs["Dot Flight"], -0.3, x=4600,
                                                                y=60900), x=4800, y=60800), x=5000, y=60700)
    kept = b.set_position(intact, selection=near_snap, position=snapped_old, x=5000, y=60500)
    as_dots = b.boolean("OR", gi.outputs["Splats"], gi.outputs["Blocks"], x=4600, y=850)
    old = b.switch("GEOMETRY", as_dots, old, b.join([kept, dots_old], x=5200, y=60300), x=4750, y=800)

    # --- Glitch: outside the band the old outfit is simply gone behind the edge; inside it, a slice
    # shows the old outfit whenever the dice did not pick the new one. Slices jump and flash together.
    hidden = b.switch("BOOLEAN", field["Glitching"], b.compare("LESS_EQUAL", d, radius, x=2800, y=900),
                      field["New Side"], x=3000, y=900)
    glitched = b.delete(geometry, b.boolean("AND", hidden, free, x=3000, y=750), "POINT", x=3200, y=900)
    glitched = b.set_position(glitched, field["Glitch Offset"], x=3400, y=900)
    glitched = b.store(glitched, ATTR_EDGE, field["Flash"], x=3600, y=900)
    old = b.switch("GEOMETRY", gi.outputs["Glitch"], old, glitched, x=3600, y=500)

    # --- Timeline entrances. Evolution flash: the old outfit shows whenever the new one does not, glowing (locked parts
    # stay). Rising from the shadow: it sinks into its shadow over the first half; the locked parts (head, hair) stand
    # up again with the new outfit over the second half (the new outfit has none).
    t_p = b.math("DIVIDE", radius, b.math("MAXIMUM", gi.outputs["Clamp Distance"], 1e-4, x=3400, y=6800), x=3600,
                 y=6800)
    evolve_new, evolve_glow = _evolve(b, t_p, 3800, 7000)
    evolved = b.delete(geometry, b.boolean("AND", evolve_new, free, x=5600, y=6800), "FACE", x=5800, y=6800)
    evolved = b.store(evolved, ATTR_EDGE, evolve_glow, x=6000, y=6800)
    old = b.switch("GEOMETRY", gi.outputs["Evolve"], old, evolved, x=4650, y=650)
    sinking = _shadow_amount(b, geometry, anchor, t_p, False, 3800, 7800)
    rising = _shadow_amount(b, geometry, anchor, t_p, True, 3800, 8400)
    late = b.compare("GREATER_EQUAL", t_p, 0.5, x=5600, y=8000)
    amount = b.switch("FLOAT", b.boolean("AND", late, lock, x=5800, y=8100), sinking, rising, x=6000, y=8000)
    sunk = b.delete(geometry, b.boolean("AND", b.compare("GREATER_EQUAL", t_p, 0.55, x=5600, y=8300), free, x=5800,
                                        y=8300), "FACE", x=6000, y=8300)
    sunk = _shadow_place(b, gi, me, sunk, geometry, anchor, amount, 6200, 8000)
    old = b.switch("GEOMETRY", gi.outputs["Shadow"], old, sunk, x=4660, y=600)
    # Transporter beam: it shimmers away a few faces at a time, glowing; the locked parts shimmer away with it and back
    # in with the new outfit.
    (old_shown, old_glow), (new_shown, new_glow) = _beam_faces(b, gi, anchor, t_p, 3800, 9200)
    back_in = b.boolean("AND", b.compare("GREATER_EQUAL", t_p, 0.5, x=5600, y=9200), lock, x=5800, y=9200)
    beam_shown = b.switch("BOOLEAN", back_in, old_shown, new_shown, x=6000, y=9200)
    beamed = b.delete(geometry, b.boolean("NOT", beam_shown, x=6200, y=9200), "FACE", x=6400, y=9200)
    beamed = b.store(beamed, ATTR_EDGE, b.on_domain(b.switch("FLOAT", back_in, old_glow, new_glow, x=6200, y=9000),
                                                     "FACE", x=6400, y=9000), x=6600, y=9200)
    old = b.switch("GEOMETRY", gi.outputs["Beam"], old, beamed, x=4670, y=550)

    # --- Particles: some faces release a petal / butterfly / custom object where the front passes.
    tp = lifetime(gi.outputs["Particle Flight"], -1800)
    chance = b.math("MULTIPLY", b.node("GeometryNodeInputMeshFaceArea", -800, -2000).outputs[0],
                    gi.outputs["Particle Density"], x=-600, y=-2000)
    face_seed = b.on_domain(anchor, "FACE", "FLOAT_VECTOR", x=-800, y=-2200)
    shifted = b.vmath("ADD", b.vmath("SCALE", face_seed, scale=3.7, x=-600, y=-2200), (17.0, 3.0, 5.0),
                      x=-400, y=-2200)
    lottery = b.white_noise(shifted, x=-200, y=-2200)[0]
    alive = b.compare("LESS_THAN", b.on_domain(tp, "FACE", x=-400, y=-1800), 0.999, x=-200, y=-1800)
    emit = b.boolean("AND", b.boolean("AND", started, alive, x=0, y=-1900),
                     b.compare("LESS_THAN", lottery, chance, x=0, y=-2100), x=200, y=-2000)
    # Picked before leave behind moves the faces (their areas change a little), so the same faces release.
    src = b.store(geometry, ATTR_PICK, emit, "BOOLEAN", "FACE", x=-600, y=-1500)
    src = b.store(left_behind(src, -400, -1500), ATTR_NORMAL, normal, "FLOAT_VECTOR", "FACE", x=0, y=-1600)
    to_points = b.node("GeometryNodeMeshToPoints", 400, -1600, mode="FACES")
    b.feed(to_points.inputs["Mesh"], src)
    b.feed(to_points.inputs["Selection"], b.named_attribute(ATTR_PICK, "BOOLEAN", x=200, y=-1750)[0])

    # On the points: rest position, arrival and the stored normal came along from the faces.
    point_normal = b.named_attribute(ATTR_NORMAL, "FLOAT_VECTOR", x=400, y=-1900)[0]
    prnd, prnd_color = b.white_noise(b.vmath("SCALE", anchor, scale=5.13, x=400, y=-2400), x=600, y=-2400)
    p_here = b.node("GeometryNodeInputPosition", 1400, -3400).outputs[0]
    p_flown = b.vmath("ADD", p_here, _fly(b, gi, tp, point_normal, anchor, prnd, wind, me, x=600, y=-2700),
                      x=1600, y=-3400)
    pts = b.set_position(to_points.outputs["Points"], position=b.switch(
        "VECTOR", gi.outputs["Suck"], p_flown, sucked(p_here, tp, 200, -3700), x=1700, y=-3500), x=1800, y=-1600)
    pts = _remove_attributes(b, pts, (ATTR_NORMAL, ATTR_PICK), 2000, -1600)

    # Petals tumble; butterflies stay roughly upright and turn slowly.
    two_pi = 2.0 * math.pi
    tumble = b.vmath("ADD", b.vmath("SCALE", prnd_color, scale=two_pi, x=1800, y=-2000),
                     b.combine(0.0, 0.0, b.math("MULTIPLY", gi.outputs["Spin"], tp, x=1600, y=-2200),
                               x=1800, y=-2200), x=2000, y=-2000)
    cx, cy, _cz = b.split_xyz(prnd_color, x=1600, y=-2400)
    # Tilted up to ~50 degrees so the wings face the camera more often than edge-on.
    upright = b.combine(b.math("MULTIPLY_ADD", cx, 1.8, -0.9, x=1800, y=-2400),
                        b.math("MULTIPLY_ADD", cy, 1.8, -0.9, x=1800, y=-2550),
                        b.math("MULTIPLY_ADD", prnd, two_pi,
                               b.math("MULTIPLY", gi.outputs["Spin"],
                                      b.math("MULTIPLY", tp, 0.3, x=1600, y=-2750), x=1700, y=-2700),
                               x=1800, y=-2700), x=2000, y=-2500)
    # Notes stand facing the front and only sway a little (each at its own pace).
    sway_frame = b.node("GeometryNodeInputSceneTime", 1400, -2900).outputs["Frame"]
    sway = b.combine(b.math("MULTIPLY_ADD", cx, 0.5, -0.25, x=1800, y=-2850),
                     b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY_ADD", sway_frame, 0.15,
                                                              b.math("MULTIPLY", prnd, two_pi, x=1400, y=-3050),
                                                              x=1600, y=-3000), x=1700, y=-3000), 0.25,
                            x=1800, y=-3000),
                     b.math("MULTIPLY_ADD", cy, 1.2, -0.6, x=1800, y=-3150), x=2000, y=-2850)
    rotation = b.switch("VECTOR", gi.outputs["Upright"], tumble, sway, x=2100, y=-2050)
    rotation = b.switch("VECTOR", gi.outputs["Flap"], rotation, upright, x=2200, y=-2200)
    grow = b.math("MINIMUM", b.map_range(tp, 0.0, 0.05, 0.2, 1.0, x=1800, y=-2900),
                  b.map_range(tp, 0.7, 1.0, 1.0, 0.0, x=1800, y=-3100), x=2000, y=-3000)
    size = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Particle Size"], grow, x=2200, y=-3000),
                  b.math("MULTIPLY_ADD", prnd, 0.6, 0.7, x=2200, y=-3200), x=2400, y=-3000)
    # they all pop on a beat
    size = b.math("MULTIPLY", size, b.math("MULTIPLY_ADD", beat, 0.5, 1.0, x=2400, y=-3200), x=2600, y=-3100)

    info = b.node("GeometryNodeObjectInfo", 1800, -3400, transform_space="ORIGINAL")
    b.feed(info.inputs["Object"], gi.outputs["Particle Object"])
    shape = info.outputs["Geometry"]
    # Butterflies: one instance per wing pose, picked per point and frame, so each flaps on its own.
    wing_x = b.split_xyz(position, x=1800, y=-3700)[0]
    right, rest_of = b.separate(shape, b.compare("GREATER_THAN", wing_x, 0.02, x=2000, y=-3700), "FACE",
                                x=2200, y=-3500)
    left, body = b.separate(rest_of, b.compare("LESS_THAN", wing_x, -0.02, x=2200, y=-3800), "FACE",
                            x=2400, y=-3600)
    poses = b.node("GeometryNodeGeometryToInstance", 3000, -3500)
    for i, angle in enumerate(FLAP_ANGLES):
        lifted = []
        for wing, sign in ((right, -1.0), (left, 1.0)):
            tr = b.node("GeometryNodeTransform", 2600, -3300 - 300 * i - (150 if sign > 0 else 0))
            b.feed(tr.inputs["Geometry"], wing)
            tr.inputs["Rotation"].default_value = (0.0, sign * math.radians(angle), 0.0)
            lifted.append(tr.outputs["Geometry"])
        b.ng.links.new(b.join(lifted + [body], x=2800, y=-3300 - 300 * i), poses.inputs["Geometry"])
    instance = b.switch("GEOMETRY", gi.outputs["Flap"], shape, poses.outputs["Instances"], x=3200, y=-3400)
    frame = b.node("GeometryNodeInputSceneTime", 2400, -2600).outputs["Frame"]
    pose_index = b.math("MULTIPLY_ADD", frame, gi.outputs["Flap Speed"],
                        b.math("MULTIPLY", prnd, float(len(FLAP_ANGLES)), x=2400, y=-2800), x=2600, y=-2700)
    # Code glyphs: one instance per glyph (its faces carry its number); each particle shows one at a time and changes
    # to another every few frames as it falls.
    variant = b.named_attribute(ATTR_VARIANT, "INT", x=2000, y=-4400)[0]
    glyphs = b.node("GeometryNodeGeometryToInstance", 2800, -4400)
    for k in range(GLYPHS):
        piece = b.separate(shape, b.compare("EQUAL", variant, float(k), x=2200, y=-4400 - 150 * k), "FACE",
                           x=2400, y=-4400 - 150 * k)[0]
        b.ng.links.new(piece, glyphs.inputs["Geometry"])
    instance = b.switch("GEOMETRY", gi.outputs["Glyphs"], instance, glyphs.outputs["Instances"], x=3300, y=-3500)
    glyph_index = b.math("FLOOR", b.math("MULTIPLY_ADD", frame, b.math("MULTIPLY_ADD", prnd, 0.2, 0.15, x=2400,
                                                                       y=-4100),
                                         b.math("MULTIPLY", prnd, float(GLYPHS), x=2400, y=-4250), x=2600, y=-4150),
                         x=2800, y=-4150)

    on_points = b.node("GeometryNodeInstanceOnPoints", 3200, -1600)
    b.feed(on_points.inputs["Points"], pts)
    b.feed(on_points.inputs["Instance"], instance)
    b.feed(on_points.inputs["Pick Instance"], b.boolean("OR", gi.outputs["Flap"], gi.outputs["Glyphs"], x=3000,
                                                        y=-1900))
    b.feed(on_points.inputs["Instance Index"], b.switch("FLOAT", gi.outputs["Glyphs"], pose_index, glyph_index,
                                                        x=3000, y=-2050))
    b.feed(on_points.inputs["Rotation"], rotation)
    b.feed(on_points.inputs["Scale"], size)
    # Upright in the world, also when the model turns.
    particles = b.switch("GEOMETRY", gi.outputs["Particles"], None,
                         _world_instances(b, on_points.outputs["Instances"], me, 3400, -1600), x=4200, y=-1400)

    # --- Silhouette: ahead of the edge the old outfit turns into glowing light (magical-girl style);
    # brightest right at the edge. Stored as glow^(1/8) because the material raises it to the 8th power.
    # The zone grows in with the radius (like the hologram), so nothing glows at the very start.
    sil_width = b.math("MINIMUM", gi.outputs["Silhouette Width"],
                       b.math("MULTIPLY", b.math("MAXIMUM", radius, 0.0, x=3200, y=-150), 2.0, x=3400, y=-150),
                       x=3600, y=-150)
    lit = b.map_range(d, b.math("ADD", radius, sil_width, x=3600, y=-300), radius,
                      x=3800, y=-300, smooth=True)
    lit = b.switch("FLOAT", gi.outputs["Silhouette"], 0.0, b.math("POWER", lit, 0.125, x=4000, y=-300),
                   x=4200, y=-300)
    current = b.named_attribute(ATTR_EDGE, "FLOAT", x=3800, y=-500)[0]
    old = b.store(old, ATTR_EDGE, b.math("MAXIMUM", current, lit, x=4200, y=-500), x=4400, y=0)
    # Inner glow: 1 at the edge, fading over Inner Depth; materials light up the back faces there (the inside seen
    # where the outfit is cut open).
    cut = b.math("SUBTRACT", 1.0, b.math("DIVIDE", b.math("ABSOLUTE", age, x=4000, y=-700),
                                         b.math("MAXIMUM", gi.outputs["Inner Depth"], 1e-4, x=4000, y=-850),
                                         x=4200, y=-750, clamp=True), x=4400, y=-750)
    old = b.switch("GEOMETRY", gi.outputs["Inner Glow"], old, b.store(old, ATTR_CUT, cut, x=4500, y=200),
                   x=4600, y=150)
    # The surface ahead of the edge (computed above).
    old = b.switch("GEOMETRY", gi.outputs["Surface Ahead"], old, b.store(old, ATTR_AHEAD, ahead, x=4700, y=350),
                   x=4800, y=150)
    # The digital rain scrolls with the frame (the material reads it).
    old = b.switch("GEOMETRY", gi.outputs["Code"], old, b.store(old, ATTR_FRAME, b.node(
        "GeometryNodeInputSceneTime", 4700, 700).outputs["Frame"], x=4800, y=550), x=4850, y=150)
    venom = _venom(b, gi, venom_group, geometry, 4200, -600)

    # --- Ice crystals (with frost): they grow out of the old outfit ahead of the edge, along the normals, and are gone
    # where the edge has passed (the outfit shatters there).
    c_chance = b.math("MULTIPLY", b.node("GeometryNodeInputMeshFaceArea", 3800, -4000).outputs[0],
                      gi.outputs["Crystal Density"], x=4000, y=-4000)
    c_lottery = b.white_noise(b.vmath("ADD", b.vmath("SCALE", b.on_domain(anchor, "FACE", "FLOAT_VECTOR", x=3800,
                                                                            y=-4200), scale=2.71, x=4000, y=-4200),
                                      (3.0, 7.0, 11.0), x=4200, y=-4200), x=4400, y=-4200)[0]
    c_pick = b.boolean("AND", b.boolean("AND", b.compare("LESS_THAN", c_lottery, c_chance, x=4600, y=-4100),
                                        b.compare("GREATER_THAN", b.on_domain(ahead, "FACE", x=4400, y=-4400), 0.2,
                                                  x=4600, y=-4300), x=4800, y=-4200),
                       b.boolean("AND", b.compare("LESS_THAN", b.on_domain(age, "FACE", x=4400, y=-4600), 0.0,
                                                  x=4600, y=-4500), free, x=4800, y=-4400), x=5000, y=-4300)
    c_src = b.store(geometry, ATTR_PICK, c_pick, "BOOLEAN", "FACE", x=4800, y=-3800)
    c_src = b.store(c_src, ATTR_NORMAL, normal, "FLOAT_VECTOR", "FACE", x=5000, y=-3800)
    c_points = b.node("GeometryNodeMeshToPoints", 5200, -3800, mode="FACES")
    b.feed(c_points.inputs["Mesh"], c_src)
    b.feed(c_points.inputs["Selection"], b.named_attribute(ATTR_PICK, "BOOLEAN", x=5000, y=-4000)[0])
    c_rnd = b.white_noise(b.vmath("SCALE", anchor, scale=6.1, x=5000, y=-4600), x=5200, y=-4600)[0]
    c_size = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Crystal Size"],
                                       b.map_range(ahead, 0.2, 0.9, x=5200, y=-4800, smooth=True), x=5400, y=-4800),
                    b.math("ADD", c_rnd, 0.5, x=5400, y=-4650), x=5600, y=-4700)
    # standing along the normal, each turned about it at random
    c_align = b.node("FunctionNodeAlignEulerToVector", 5400, -4400, axis="Z")
    b.feed(c_align.inputs["Rotation"], b.combine(0.0, 0.0, b.math("MULTIPLY", c_rnd, 2.0 * math.pi, x=5200, y=-4450),
                                                 x=5300, y=-4450))
    b.feed(c_align.inputs["Vector"], b.named_attribute(ATTR_NORMAL, "FLOAT_VECTOR", x=5200, y=-4300)[0])
    c_shape = b.node("GeometryNodeObjectInfo", 5400, -3600, transform_space="ORIGINAL")
    b.feed(c_shape.inputs["Object"], gi.outputs["Crystal Object"])
    c_on = b.node("GeometryNodeInstanceOnPoints", 5800, -3800)
    b.feed(c_on.inputs["Points"], c_points.outputs["Points"])
    b.feed(c_on.inputs["Instance"], c_shape.outputs["Geometry"])
    b.feed(c_on.inputs["Rotation"], c_align.outputs[0])
    b.feed(c_on.inputs["Scale"], b.combine(b.math("MULTIPLY", c_size, 0.6, x=5600, y=-4900),
                                           b.math("MULTIPLY", c_size, 0.6, x=5600, y=-5050), c_size, x=5800, y=-4900))
    crystals = _remove_attributes(b, c_on.outputs["Instances"], (ATTR_PICK, ATTR_NORMAL), 6000, -3800)
    crystals = b.switch("GEOMETRY", gi.outputs["Crystals"], None, crystals, x=6400, y=-3800)
    tidy = b.node("GeometryNodeRemoveAttribute", 4600, 0)
    # The brooch twinkles while the old outfit flies into it.
    brooch_pt = b.node("GeometryNodePoints", 5200, -5400)
    brooch_pt.inputs["Count"].default_value = 1
    b.feed(brooch_pt.inputs["Position"], target)
    brooch_shape = b.node("GeometryNodeObjectInfo", 5200, -5700, transform_space="ORIGINAL")
    b.feed(brooch_shape.inputs["Object"], gi.outputs["Brooch Object"])
    twinkle_frame = b.node("GeometryNodeInputSceneTime", 5000, -6000).outputs["Frame"]
    shine = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Particle Size"], 2.5, x=5200, y=-6000),
                   b.math("MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY", twinkle_frame, 0.7, x=5200, y=-6150),
                                                 x=5400, y=-6150), 0.3, 0.8, x=5600, y=-6150), x=5800, y=-6050)
    shine = b.math("MULTIPLY", shine, b.math("MULTIPLY_ADD", beat, 0.5, 1.0, x=5800, y=-6250), x=6000, y=-6100)
    brooch = b.node("GeometryNodeInstanceOnPoints", 5600, -5400)
    b.feed(brooch.inputs["Points"], brooch_pt.outputs["Geometry"])
    b.feed(brooch.inputs["Instance"], brooch_shape.outputs["Geometry"])
    b.feed(brooch.inputs["Rotation"], b.combine(math.pi / 2, 0.0, 0.0, x=5400, y=-5600))
    b.feed(brooch.inputs["Scale"], shine)
    shining = b.boolean("AND", gi.outputs["Suck"], b.boolean("AND", b.compare("GREATER_THAN", radius, 0.0, x=5600,
                                                                              y=-5900),
                                                             b.compare("LESS_THAN", radius, gi.outputs["Reach"],
                                                                       x=5600, y=-6050), x=5800, y=-5950),
                        x=6000, y=-5900)
    brooch = b.switch("GEOMETRY", shining, None, _world_instances(b, brooch.outputs["Instances"], me, 5800, -5400),
                      x=6800, y=-5400)
    # With no new outfit: the transporter beam's column, the lightning over the old outfit (not its locked parts).
    column = _beam_column(b, gi, geometry, t_p, me, 3800, 10600)
    arcs = _arcs(b, gi, b.delete(geometry, lock, "FACE", x=3600, y=13000), field["Distance"], radius, beat, 3800,
                 13000)
    strike = _strike(b, gi, radius, me, 3800, 16000)
    # 1.10: the husk (it keeps the old outfit's look and materials), flames on the old outfit along the real front (also
    # while it waits to go all at once), and with no new outfit the lotus, the shockwave and the soul rings
    husk = _husk(b, gi, geometry, launch, has_launch, radius, anchor, wind, me, 3800, 19000)
    flames = _flames(b, gi, old, wave_d, radius, me, 3800, 23000)
    lotus = _lotus(b, gi, geometry, t_p, beat, 3800, 27000)
    shock = _shockwave(b, gi, geometry, radius, 3800, 35000)
    soul = _soul_rings(b, gi, geometry, radius, beat, 3800, 39000)
    b.feed(tidy.inputs["Geometry"], b.join([old, particles, venom, crystals, brooch, column, arcs, strike, husk, flames,
                                            lotus, shock, soul], x=4400, y=-150))
    tidy.inputs["Name"].default_value = ATTR_AGE
    # 1.12: the spirit self's locked parts (the head and hair the dancer keeps are the old model's)
    spirit = _spirit(b, gi, b.delete(gi.outputs["Geometry"], free, "FACE", x=3600, y=43000), me, radius, 3800, 43000)
    b.feed(go.inputs["Geometry"], b.join([_toon(b, gi, tidy.outputs["Geometry"], False, 4800, 4000), spirit],
                                         x=5000, y=0))
    return ng


def build_ribbon_group():
    """Modifier for a ribbon curve (a helix around one limb, or a silk thread): draw it along the limb as the
    transformation passes from Start to End (mask radius, Lead ahead of it), then once the mask is past Fade From let it
    thin out and vanish over Linger."""
    ng = _new_group(RIBBON_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in RIBBON_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")

    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -1200, 0)
    go = b.node("NodeGroupOutput", 1400, 0)
    info = b.node("GeometryNodeObjectInfo", -1000, 300, transform_space="ORIGINAL")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    radius = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-800, y=300)
    span = b.math("MAXIMUM", b.math("SUBTRACT", gi.outputs["End"], gi.outputs["Start"], x=-800, y=100), 1e-4,
                  x=-600, y=100)
    grow = b.math("DIVIDE", b.math("SUBTRACT", b.math("ADD", radius, gi.outputs["Lead"], x=-600, y=300),
                                   gi.outputs["Start"], x=-400, y=300), span, x=-200, y=250, clamp=True)
    gone = b.math("DIVIDE", b.math("SUBTRACT", radius, gi.outputs["Fade From"], x=-600, y=-100),
                  b.math("MAXIMUM", gi.outputs["Linger"], 1e-4, x=-600, y=-250), x=-400, y=-150, clamp=True)
    fade = b.math("SUBTRACT", 1.0, gone, x=-200, y=-150)

    trim = b.node("GeometryNodeTrimCurve", -200, 0, mode="FACTOR")
    b.feed(trim.inputs["Curve"], gi.outputs["Geometry"])
    b.feed(_enabled(trim.inputs, "Start")[0], 0.0)
    b.feed(_enabled(trim.inputs, "End")[0], grow)
    # Soft ends along the drawn part.
    along = b.node("GeometryNodeSplineParameter", 0, -300).outputs["Factor"]
    taper = b.math("MINIMUM", b.map_range(along, 0.0, 0.12, x=200, y=-250),
                   b.map_range(along, 0.88, 1.0, 1.0, 0.0, x=200, y=-450), x=400, y=-350)
    width = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Width"], fade, x=400, y=-150), taper, x=600, y=-200)
    set_radius = b.node("GeometryNodeSetCurveRadius", 200, 0)
    b.feed(set_radius.inputs["Curve"], trim.outputs["Curve"])
    b.feed(set_radius.inputs["Radius"], width)
    profile = b.node("GeometryNodeCurvePrimitiveLine", 400, 250)
    profile.inputs["Start"].default_value = (-0.5, 0.0, 0.0)
    profile.inputs["End"].default_value = (0.5, 0.0, 0.0)
    strip = b.curve_to_mesh(set_radius.outputs["Curve"], profile.outputs["Curve"], x=600, y=0)
    material = b.node("GeometryNodeSetMaterial", 800, 0)
    b.feed(material.inputs["Geometry"], strip)
    b.feed(material.inputs["Material"], gi.outputs["Material"])
    shown = b.boolean("AND", b.compare("GREATER_THAN", grow, 0.001, x=800, y=300),
                      b.compare("GREATER_THAN", fade, 0.001, x=800, y=450), x=1000, y=350)
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", shown, None, material.outputs["Geometry"], x=1200, y=0))
    return ng


def ensure_ribbon_group():
    if not _is_current(RIBBON_GROUP):
        build_ribbon_group()
    return bpy.data.node_groups[RIBBON_GROUP]


def _circle(b, radius, resolution, x, y):
    n = b.node("GeometryNodeCurvePrimitiveCircle", x, y, mode="RADIUS")
    n.inputs["Resolution"].default_value = resolution
    b.feed(n.inputs["Radius"], radius)
    return n.outputs["Curve"]


def _star(b, points, inner, outer, x, y):
    n = b.node("GeometryNodeCurveStar", x, y)
    n.inputs["Points"].default_value = points
    b.feed(n.inputs["Inner Radius"], inner)
    b.feed(n.inputs["Outer Radius"], outer)
    return n.outputs["Curve"]


def _tube(b, curve, radius, material, x, y):
    """A curve as a thin square tube of `radius` with `material`. (The curve's own radius is set to 1 first: curve
    primitives have none, and Blender 4 sweeps a missing radius as a tiny one.)"""
    unit = b.node("GeometryNodeSetCurveRadius", x - 200, y)
    b.feed(unit.inputs["Curve"], curve)
    unit.inputs["Radius"].default_value = 1.0
    profile = _circle(b, radius, 4, x - 200, y - 200)
    n = b.node("GeometryNodeSetMaterial", x + 200, y)
    b.feed(n.inputs["Geometry"], b.curve_to_mesh(unit.outputs["Curve"], profile, x=x, y=y))
    b.feed(n.inputs["Material"], material)
    return n.outputs["Geometry"]


def _magic_circle(b, ring_r, frame, width, material, x=0, y=0):
    """A magic circle `ring_r` round in the XY plane, in thin tubes (radius `width`): four circles, a hexagram, runes
    between the outer circles, all turning slowly; the inner star the other way. (1.50: a function of its own, for the
    circle on the floor the armour comes up through too.)"""
    z_axis = (0.0, 0.0, 1.0)
    circles = [_circle(b, b.math("MULTIPLY", ring_r, f, x=x - 800, y=y + 1600 - 200 * i), 128, x - 600,
                       y + 1600 - 200 * i) for i, f in enumerate((1.0, 0.94, 0.66, 0.6))]
    hexagram = _star(b, 6, b.math("MULTIPLY", ring_r, 0.94 * 0.5774, x=x - 800, y=y + 800),
                     b.math("MULTIPLY", ring_r, 0.94, x=x - 800, y=y + 650), x - 600, y + 800)
    octagram = _star(b, 8, b.math("MULTIPLY", ring_r, 0.45, x=x - 800, y=y + 450),
                     b.math("MULTIPLY", ring_r, 0.6, x=x - 800, y=y + 300), x - 600, y + 450)
    ticks = b.node("GeometryNodeMeshCircle", x - 600, y + 2400)
    ticks.inputs["Vertices"].default_value = 36
    b.feed(ticks.inputs["Radius"], b.math("MULTIPLY", ring_r, 0.97, x=x - 800, y=y + 2400))
    glyph_size = b.math("MULTIPLY", ring_r, 0.022, x=x - 800, y=y + 2200)
    glyph = _star(b, 3, b.math("MULTIPLY", glyph_size, 0.35, x=x - 600, y=y + 2200), glyph_size, x - 400, y + 2200)
    runes = b.node("GeometryNodeInstanceOnPoints", x - 200, y + 2400)
    b.feed(runes.inputs["Points"], ticks.outputs["Mesh"])
    b.feed(runes.inputs["Instance"], glyph)
    b.feed(runes.inputs["Rotation"], b.combine(0.0, 0.0, b.math(
        "MULTIPLY", b.node("GeometryNodeInputIndex", x - 600, y + 2000).outputs[0], 2.39996, x=x - 400, y=y + 2000),
        x=x - 200, y=y + 2000))
    realized = b.node("GeometryNodeRealizeInstances", x, y + 2400)
    b.feed(realized.inputs["Geometry"], runes.outputs["Instances"])
    position = b.node("GeometryNodeInputPosition", x, y + 1300).outputs[0]
    outer = b.set_position(b.join(circles + [hexagram, realized.outputs["Geometry"]], x=x + 200, y=y + 1600),
                           position=b.rotate(position, (0.0, 0.0, 0.0), z_axis,
                                             b.math("MULTIPLY", frame, 0.012, x=x, y=y + 1150), x=x + 200, y=y + 1300),
                           x=x + 400, y=y + 1600)
    inner = b.set_position(octagram, position=b.rotate(position, (0.0, 0.0, 0.0), z_axis,
                                                        b.math("MULTIPLY", frame, -0.02, x=x, y=y + 1000), x=x + 200,
                                                        y=y + 1000), x=x + 400, y=y + 800)
    return _tube(b, b.join([outer, inner], x=x + 600, y=y + 1200), width, material, x + 800, y + 1200)


def build_ring_group():
    """Modifier of the front's decoration (rings.py), drawn at the front of a sweep as it crosses the body: a magic
    circle with runes (Kamen Rider Wizard), a ring of spinning sparks (Doctor Strange's portal), a glowing panel
    (Kamen Rider Ex-Aid), a sheet of TV static (WandaVision), or a comet of sparkles circling the body at the front of
    the spiral (Cinderella). Drawn in the plane of the front (u, v) and set at Start + Axis * (mask radius - Lead); it
    comes in as the front sets off and goes once it has crossed the body (Span). Glows in the glow colour (ATTR_EDGE
    carries how much), brighter on a beat."""
    ng = _new_group(RING_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in RING_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -2600, 0)
    go = b.node("NodeGroupOutput", 4600, 0)

    info = b.node("GeometryNodeObjectInfo", -2400, 800, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    radius = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-2200, y=800)
    s = b.math("SUBTRACT", radius, gi.outputs["Lead"], x=-2000, y=800)
    span = b.math("MAXIMUM", gi.outputs["Span"], 1e-4, x=-2000, y=650)
    fade_in = b.map_range(s, 0.0, b.math("MULTIPLY", span, 0.04, x=-1800, y=600), x=-1600, y=800, smooth=True)
    end = b.math("MULTIPLY", span, 1.06, x=-1800, y=450)
    fade_out = b.map_range(s, span, end, 1.0, 0.0, x=-1600, y=600, smooth=True)
    vis = b.math("MULTIPLY", fade_in, fade_out, x=-1400, y=700)
    # the mirrored ring (split from the waist) goes as far as its own front
    back_span = b.switch("FLOAT", b.compare("GREATER_THAN", gi.outputs["Span Back"], 0.0, x=-2200, y=1100), span,
                         gi.outputs["Span Back"], x=-2000, y=1100)
    back_end = b.math("MULTIPLY", back_span, 1.06, x=-1800, y=1100)
    back_vis = b.math("MULTIPLY", fade_in, b.map_range(s, back_span, back_end, 1.0, 0.0, x=-1600, y=1100, smooth=True),
                      x=-1400, y=1100)
    last = b.switch("FLOAT", gi.outputs["Mirror"], end, b.math("MAXIMUM", end, back_end, x=-1600, y=1300), x=-1400,
                    y=1300)
    on = b.boolean("AND", b.compare("GREATER_THAN", s, 0.0, x=-1400, y=450),
                   b.compare("LESS_THAN", s, last, x=-1400, y=300), x=-1200, y=400)
    beat = b.node("GeometryNodeObjectInfo", -2400, 300, transform_space="ORIGINAL")
    b.feed(beat.inputs["Object"], gi.outputs["Beat Object"])
    pulse = b.switch("FLOAT", gi.outputs["Beat Sync"], 0.0, b.split_xyz(beat.outputs["Location"], x=-2200, y=300)[0],
                     x=-2000, y=300)
    on_beat = b.math("MULTIPLY_ADD", pulse, 0.6, 1.0, x=-1400, y=150)
    glow = b.math("MULTIPLY", vis, on_beat, x=-1200, y=200)
    back_glow = b.math("MULTIPLY", back_vis, on_beat, x=-1200, y=1000)
    big = b.math("MAXIMUM", gi.outputs["Half U"], gi.outputs["Half V"], x=-2200, y=0)
    margin = b.math("MULTIPLY", big, 0.08, x=-2000, y=0)
    size = gi.outputs["Size"]
    grow = b.math("MULTIPLY_ADD", fade_in, 0.3, 0.7, x=-1400, y=0)  # it opens up as it appears
    ring_r = b.math("MULTIPLY", b.math("MULTIPLY", b.math("ADD", big, margin, x=-1800, y=0), size, x=-1600, y=0),
                    grow, x=-1200, y=0)
    hu = b.math("MULTIPLY", b.math("MULTIPLY", b.math("ADD", gi.outputs["Half U"], margin, x=-1800, y=-200), size,
                                   x=-1600, y=-200), grow, x=-1200, y=-200)
    hv = b.math("MULTIPLY", b.math("MULTIPLY", b.math("ADD", gi.outputs["Half V"], margin, x=-1800, y=-400), size,
                                   x=-1600, y=-400), grow, x=-1200, y=-400)
    frame = b.node("GeometryNodeInputSceneTime", -2400, -600).outputs["Frame"]
    width = gi.outputs["Line Width"]
    ring_mat, screen_mat = gi.outputs["Ring Material"], gi.outputs["Screen Material"]

    # --- Magic circle: four circles, a hexagram, runes between the outer circles; the inner star turns the other way.
    magic = _magic_circle(b, ring_r, frame, width, ring_mat)

    # --- Spark ring: a fiery rim and sparks thrown off along it as it spins.
    rim = _tube(b, _circle(b, ring_r, 96, -600, -800), b.math("MULTIPLY", width, 1.3, x=-800, y=-1000), ring_mat,
                -400, -800)
    sparks = b.node("GeometryNodePoints", -600, -1400)
    sparks.inputs["Count"].default_value = 320
    k = b.node("GeometryNodeInputIndex", -1200, -1500).outputs[0]
    rnd, rnd_color = b.white_noise(b.combine(k, 0.71, 0.13, x=-1000, y=-1500), x=-800, y=-1500)
    r1, r2, r3 = b.split_xyz(rnd_color, x=-600, y=-1700)
    theta = b.math("MULTIPLY_ADD", k, 2.0 * math.pi / 320.0, b.math("MULTIPLY", frame, 0.05, x=-1000, y=-1800),
                   x=-800, y=-1800)
    age = b.math("FRACT", b.math("MULTIPLY_ADD", frame, 0.07, rnd, x=-1000, y=-2000), x=-800, y=-2000)
    cos_t, sin_t = b.math("COSINE", theta, x=-600, y=-1900), b.math("SINE", theta, x=-600, y=-2050)
    out = b.math("MULTIPLY", ring_r, b.math("ADD", b.math("MULTIPLY_ADD", r1, 0.04, 0.98, x=-600, y=-2200),
                                            b.math("MULTIPLY", age, 0.05, x=-600, y=-2350), x=-400, y=-2250),
                 x=-200, y=-2250)
    travel = b.math("MULTIPLY", b.math("MULTIPLY", age, ring_r, x=-400, y=-2450),
                    b.math("MULTIPLY_ADD", r2, 0.1, 0.05, x=-400, y=-2600), x=-200, y=-2500)
    spot = b.vmath("ADD", b.combine(b.math("MULTIPLY", cos_t, out, x=0, y=-1900), b.math("MULTIPLY", sin_t, out, x=0,
                                                                                         y=-2050),
                                    b.math("MULTIPLY", b.math("SUBTRACT", r3, 0.5, x=-200, y=-2700),
                                           b.math("MULTIPLY", ring_r, 0.03, x=-200, y=-2850), x=0, y=-2750),
                                    x=200, y=-2000),
                   b.vmath("SCALE", b.combine(b.math("MULTIPLY", sin_t, -1.0, x=0, y=-2300), cos_t, 0.0, x=200,
                                              y=-2300), scale=travel, x=400, y=-2300), x=600, y=-2100)
    b.feed(sparks.inputs["Position"], spot)
    streak = b.node("GeometryNodeMeshGrid", -200, -1100)
    for name, value in (("Size X", 1.0), ("Size Y", 1.0), ("Vertices X", 2), ("Vertices Y", 2)):
        streak.inputs[name].default_value = value
    left = b.math("SUBTRACT", 1.0, age, x=200, y=-2600)
    streaks = b.node("GeometryNodeInstanceOnPoints", 800, -1400)
    b.feed(streaks.inputs["Points"], sparks.outputs["Geometry"])
    b.feed(streaks.inputs["Instance"], streak.outputs["Mesh"])
    b.feed(streaks.inputs["Rotation"], b.combine(0.0, 0.0, b.math("ADD", theta, math.pi / 2, x=600, y=-2500),
                                                 x=800, y=-2500))
    b.feed(streaks.inputs["Scale"], b.combine(
        b.math("MULTIPLY", b.math("MULTIPLY", ring_r, 0.05, x=400, y=-2700), b.math("MULTIPLY", left,
                                                                                     b.math("ADD", r2, 0.5, x=400,
                                                                                            y=-2950), x=600, y=-2900),
               x=800, y=-2750),
        b.math("MULTIPLY", b.math("MULTIPLY", width, 1.6, x=600, y=-3100), left, x=800, y=-3050), 1.0,
        x=1000, y=-2800))
    flying = b.node("GeometryNodeRealizeInstances", 1000, -1400)
    b.feed(flying.inputs["Geometry"], streaks.outputs["Instances"])
    spark_mat = b.node("GeometryNodeSetMaterial", 1200, -1400)
    b.feed(spark_mat.inputs["Geometry"], flying.outputs["Geometry"])
    b.feed(spark_mat.inputs["Material"], ring_mat)
    spark_ring = b.join([rim, spark_mat.outputs["Geometry"]], x=1400, y=-1000)

    def sheet(scale, style, x, y):
        """A filled rectangle across the front (the screen material draws on it from ATTR_SCREEN: x and y across it in
        -1 .. 1, z the frame) with its outline."""
        quad = b.node("GeometryNodeCurvePrimitiveQuadrilateral", x, y, mode="RECTANGLE")
        half_u, half_v = (b.math("MULTIPLY", h, scale, x=x - 200, y=y - 200 * i) for i, h in enumerate((hu, hv)))
        b.feed(quad.inputs["Width"], b.math("MULTIPLY", half_u, 2.0, x=x - 100, y=y + 100))
        b.feed(quad.inputs["Height"], b.math("MULTIPLY", half_v, 2.0, x=x - 100, y=y - 100))
        fill = b.node("GeometryNodeFillCurve", x + 200, y)
        b.feed(fill.inputs["Curve"], quad.outputs["Curve"])
        px, py, _pz = b.split_xyz(b.node("GeometryNodeInputPosition", x + 200, y - 300).outputs[0], x=x + 400,
                                  y=y - 300)
        across = b.combine(b.math("DIVIDE", px, b.math("MAXIMUM", half_u, 1e-4, x=x + 400, y=y - 500), x=x + 600,
                                  y=y - 400),
                           b.math("DIVIDE", py, b.math("MAXIMUM", half_v, 1e-4, x=x + 400, y=y - 650), x=x + 600,
                                  y=y - 550), frame, x=x + 800, y=y - 450)
        screen = b.store(fill.outputs["Mesh"], ATTR_SCREEN, across, "FLOAT_VECTOR", x=x + 600, y=y)
        screen = b.store(screen, ATTR_SCREEN_STYLE, style, x=x + 800, y=y)
        mat = b.node("GeometryNodeSetMaterial", x + 1000, y)
        b.feed(mat.inputs["Geometry"], screen)
        b.feed(mat.inputs["Material"], screen_mat)
        return quad.outputs["Curve"], mat.outputs["Geometry"]

    # --- Glowing panel: a frame and a see-through screen with a grid and a scan band.
    outline, screen = sheet(1.0, 0.0, -600, -3600)
    panel = b.join([_tube(b, outline, width, ring_mat, 600, -3400), screen], x=1000, y=-3600)
    # --- TV static: a sheet of static a little larger than the body, no frame.
    _outline, static = sheet(1.12, 1.0, -600, -4400)

    def is_style(k_, y):
        return b.compare("EQUAL", gi.outputs["Style"], float(k_), x=1600, y=y)

    # --- Halo: a plain ring of light, a thin bright line in a soft wider one (Danny Phantom's rings).
    halo = b.join([_tube(b, _circle(b, ring_r, 128, -600, -6400), b.math("MULTIPLY", width, 1.2, x=-800, y=-6600),
                         ring_mat, -400, -6400),
                   _tube(b, _circle(b, b.math("MULTIPLY", ring_r, 1.015, x=-800, y=-6900), 128, -600, -6900),
                         b.math("MULTIPLY", width, 3.0, x=-800, y=-7100), ring_mat, -400, -6900)], x=600, y=-6600)
    flat = b.switch("GEOMETRY", is_style(1, -200), magic, spark_ring, x=1800, y=0)
    flat = b.switch("GEOMETRY", is_style(2, -400), flat, panel, x=2000, y=0)
    flat = b.switch("GEOMETRY", is_style(3, -600), flat, static, x=2200, y=0)
    flat = b.switch("GEOMETRY", is_style(5, -1000), flat, halo, x=2300, y=0)
    # drawn in the plane (x along u, y along v, z along the axis), moved to the front
    centre = b.vmath("ADD", gi.outputs["Start"], b.vmath("SCALE", gi.outputs["Axis"], scale=s, x=1800, y=600),
                     x=2000, y=600)

    def placed(local, x, y, at=None):
        lx, ly, lz = b.split_xyz(local, x=x, y=y)
        spot_ = b.vmath("ADD", b.vmath("SCALE", gi.outputs["U"], scale=lx, x=x + 200, y=y),
                        b.vmath("SCALE", gi.outputs["V"], scale=ly, x=x + 200, y=y - 150), x=x + 400, y=y)
        spot_ = b.vmath("ADD", spot_, b.vmath("SCALE", gi.outputs["Axis"], scale=lz, x=x + 400, y=y - 150), x=x + 600,
                        y=y)
        return b.vmath("ADD", centre if at is None else at, spot_, x=x + 800, y=y)

    here = b.node("GeometryNodeInputPosition", 2000, 300).outputs[0]
    ahead = b.set_position(flat, position=placed(here, 2200, 300), x=2600, y=0)
    ahead = b.store(ahead, ATTR_EDGE, glow, x=2700, y=0)
    ahead_on = b.switch("GEOMETRY", b.compare("LESS_THAN", s, end, x=2600, y=200), None, ahead, x=2800, y=100)
    # ... and with Mirror a second one the other way from the start
    back = b.vmath("SUBTRACT", gi.outputs["Start"], b.vmath("SCALE", gi.outputs["Axis"], scale=s, x=1800, y=900),
                   x=2000, y=900)
    behind = b.set_position(flat, position=placed(here, 2200, 1100, back), x=2600, y=-200)
    behind = b.store(behind, ATTR_EDGE, back_glow, x=2700, y=-200)
    behind_on = b.switch("GEOMETRY", b.compare("LESS_THAN", s, back_end, x=2600, y=-400), None, behind, x=2800,
                         y=-300)
    flat = b.switch("GEOMETRY", gi.outputs["Mirror"], ahead, b.join([ahead_on, behind_on], x=2900, y=-100), x=3000,
                    y=0)

    # --- Comet: a big head and a tight trail of sparkles on the last two thirds of the turn it has just come round (the
    # spiral's front: once round per pitch, starting in front of the body), standing to face the front.
    count = 72
    trail = b.node("GeometryNodePoints", 1600, -5200)
    trail.inputs["Count"].default_value = count
    k = b.node("GeometryNodeInputIndex", 1000, -5400).outputs[0]
    pitch = b.math("MAXIMUM", gi.outputs["Pitch"], 1e-4, x=1000, y=-5600)
    behind = b.math("SUBTRACT", s, b.math("MULTIPLY", k, b.math("DIVIDE", pitch, 110.0, x=1000, y=-5800), x=1200,
                                          y=-5700), x=1400, y=-5600)
    angle = b.math("MULTIPLY", b.math("DIVIDE", behind, pitch, x=1400, y=-5800), 2.0 * math.pi, x=1600, y=-5800)
    c_rnd, c_color = b.white_noise(b.combine(k, 0.29, 0.61, x=1200, y=-6000), x=1400, y=-6000)
    scatter = b.vmath("SCALE", b.vmath("SUBTRACT", c_color, (0.5, 0.5, 0.5), x=1600, y=-6100),
                      scale=b.math("MULTIPLY", b.math("DIVIDE", k, float(count), x=1600, y=-6250),
                                   b.math("MULTIPLY", ring_r, 0.06, x=1600, y=-6400), x=1800, y=-6300), x=1800, y=-6100)
    local = b.vmath("ADD", b.combine(b.math("MULTIPLY", b.math("COSINE", angle, x=1800, y=-5800), ring_r, x=2000,
                                            y=-5800),
                                     b.math("MULTIPLY", b.math("SINE", angle, x=1800, y=-5950), ring_r, x=2000,
                                            y=-5950),
                                     b.math("SUBTRACT", behind, s, x=2000, y=-6100), x=2200, y=-5900),
                    scatter, x=2400, y=-6000)
    b.feed(trail.inputs["Position"], placed(local, 2400, -5400))
    trail_pts = b.delete(trail.outputs["Geometry"], b.compare("LESS_THAN", behind, 0.0, x=2600, y=-5600), "POINT",
                         x=2800, y=-5200)
    twinkle = b.math("MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY_ADD", frame, 1.3, b.math("MULTIPLY", c_rnd,
                                                                                               2.0 * math.pi, x=2400,
                                                                                               y=-6500),
                                                           x=2600, y=-6500), x=2800, y=-6500), 0.45, 0.55, x=3000,
                         y=-6500)
    tail = b.math("POWER", b.math("SUBTRACT", 1.0, b.math("DIVIDE", k, float(count), x=2600, y=-6700), x=2800,
                                  y=-6700), 1.3, x=3000, y=-6700)
    star_size = b.math("MULTIPLY", gi.outputs["Star Size"], b.switch("FLOAT", b.compare("LESS_THAN", k, 0.5, x=3000,
                                                                                         y=-6900),
                                                                     b.math("MULTIPLY", tail, twinkle, x=3200,
                                                                            y=-6600), 3.0, x=3400, y=-6700),
                       x=3600, y=-6700)
    star = b.node("GeometryNodeObjectInfo", 2800, -4900, transform_space="ORIGINAL")
    b.feed(star.inputs["Object"], gi.outputs["Star Object"])
    stars = b.node("GeometryNodeInstanceOnPoints", 3200, -5200)
    b.feed(stars.inputs["Points"], trail_pts)
    b.feed(stars.inputs["Instance"], star.outputs["Geometry"])
    b.feed(stars.inputs["Rotation"], b.combine(math.pi / 2, b.math("MULTIPLY", c_rnd, 2.0 * math.pi, x=3000, y=-5500),
                                               0.0, x=3200, y=-5500))
    b.feed(stars.inputs["Scale"], b.math("MULTIPLY", star_size, b.math("MAXIMUM", vis, 0.0, x=3400, y=-6900),
                                         x=3600, y=-6850))
    comet = b.node("GeometryNodeRealizeInstances", 3400, -5200)
    b.feed(comet.inputs["Geometry"], stars.outputs["Instances"])
    comet_mat = b.node("GeometryNodeSetMaterial", 3600, -5200)
    b.feed(comet_mat.inputs["Geometry"], comet.outputs["Geometry"])
    b.feed(comet_mat.inputs["Material"], ring_mat)

    comet_lit = b.store(comet_mat.outputs["Geometry"], ATTR_EDGE, glow, x=3700, y=-5200)
    drawn = b.switch("GEOMETRY", is_style(4, -800), flat, comet_lit, x=3800, y=0)  # (the flat rings carry their glow)

    # --- Toon water (Demon Slayer's Water Breathing, ukiyo-e waves): a band of water on the comet's way, over the last
    # two thirds of the turn it has just come round, widest at its head, its sides rippling, bulging out a little in
    # the middle; the material draws the waves from ATTR_WATER.
    sheet_w = b.node("GeometryNodeMeshGrid", 1600, -7600)
    for name, value in (("Size X", 1.0), ("Size Y", 2.0), ("Vertices X", 120), ("Vertices Y", 7)):
        sheet_w.inputs[name].default_value = value
    wx, wy, _wz = b.split_xyz(b.node("GeometryNodeInputPosition", 1400, -7900).outputs[0], x=1600, y=-7900)
    along = b.math("ADD", wx, 0.5, x=1800, y=-7900)  # 0 at the head .. 1 at the tail
    behind_w = b.math("SUBTRACT", s, b.math("MULTIPLY", along, b.math("MULTIPLY", pitch, 0.66, x=1800, y=-8100),
                                            x=2000, y=-8000), x=2200, y=-7900)
    angle_w = b.math("MULTIPLY", b.math("DIVIDE", behind_w, pitch, x=2400, y=-7900), 2.0 * math.pi, x=2600, y=-7900)
    head = b.math("SUBTRACT", 1.0, b.map_range(along, 0.0, 0.08, x=1800, y=-8300, smooth=True), x=2000, y=-8300)
    half_w = b.math("MULTIPLY", b.math("MULTIPLY", ring_r, 0.13, x=2000, y=-8500), b.math(
        "MULTIPLY", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", b.math("POWER", along, 1.5, x=1800, y=-8700), 0.75,
                                                   x=2000, y=-8700), x=2200, y=-8700),
        b.math("MULTIPLY_ADD", head, 0.5, 1.0, x=2200, y=-8850), x=2400, y=-8750), x=2600, y=-8600)
    ripple = b.math("MULTIPLY_ADD", b.math("SINE", b.math("SUBTRACT", b.math("MULTIPLY", along, 31.0, x=2000, y=-9050),
                                                          b.math("MULTIPLY", frame, 0.35, x=2000, y=-9200), x=2200,
                                                          y=-9100), x=2400, y=-9100),
                    b.math("MULTIPLY", b.math("ABSOLUTE", wy, x=2400, y=-9300), 0.18, x=2600, y=-9300), 1.0, x=2800,
                    y=-9100)
    swell = b.math("MULTIPLY", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", wy, wy, x=2400, y=-9500), x=2600, y=-9500),
                   b.math("MULTIPLY", half_w, 0.35, x=2600, y=-9650), x=2800, y=-9550)
    out_r = b.math("ADD", ring_r, swell, x=3000, y=-9500)
    water_local = b.combine(b.math("MULTIPLY", b.math("COSINE", angle_w, x=2800, y=-7900), out_r, x=3200, y=-7900),
                            b.math("MULTIPLY", b.math("SINE", angle_w, x=2800, y=-8050), out_r, x=3200, y=-8050),
                            b.math("ADD", b.math("ADD", b.math("SUBTRACT", behind_w, s, x=2800, y=-8250), b.math(
                                "MULTIPLY", b.math("SINE", b.math("MULTIPLY_ADD", along, 9.0, b.math(
                                    "MULTIPLY", frame, 0.12, x=2400, y=-8650), x=2600, y=-8650), x=2800, y=-8650),
                                b.math("MULTIPLY", half_w, 0.45, x=2800, y=-8800), x=3000, y=-8700), x=3000,
                                y=-8250),
                                   b.math("MULTIPLY", b.math("MULTIPLY", wy, half_w, x=2800, y=-8400), ripple, x=3000,
                                          y=-8400), x=3200, y=-8300), x=3400, y=-8000)
    # (stored and trimmed while the grid is still flat: the fields read its positions)
    water = b.store(sheet_w.outputs["Mesh"], ATTR_WATER, b.combine(along, wy, frame, x=3600, y=-8900), "FLOAT_VECTOR",
                    x=3800, y=-7600)
    water = b.delete(water, b.compare("LESS_THAN", behind_w, 0.0, x=3800, y=-9000), "POINT", x=4000, y=-7600)
    water = b.set_position(water, position=placed(water_local, 3400, -8600), x=4200, y=-7600)
    water_mat = b.node("GeometryNodeSetMaterial", 4400, -7600)
    b.feed(water_mat.inputs["Geometry"], water)
    b.feed(water_mat.inputs["Material"], gi.outputs["Water Material"])
    water = b.store(water_mat.outputs["Geometry"], ATTR_EDGE, glow, x=4600, y=-7600)
    drawn = b.switch("GEOMETRY", is_style(6, -1200), drawn, water, x=3900, y=0)
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", on, None, drawn, x=4200, y=0))
    return ng


def ensure_ring_group():
    if not _is_current(RING_GROUP):
        build_ring_group()
    return bpy.data.node_groups[RING_GROUP]


def build_trail_group():
    """Modifier of the dance ribbons (trails.py): of the recorded hands (and feet) only the last Length frames are
    shown, as a tapering tube of light (Style 0), a hanging silk sleeve that sags and flutters (1), a silk sash (2, red
    with gold edges in its material) or a trail of petals (3, Petal Object); they come in at Start and fade out after
    End. ATTR_TRAIL tells the material where along (and across) a ribbon it is."""
    ng = _new_group(TRAIL_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in TRAIL_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -2400, 0)
    go = b.node("NodeGroupOutput", 3600, 0)
    frame = b.node("GeometryNodeInputSceneTime", -2400, 400).outputs["Frame"]
    t = b.named_attribute(ATTR_T, "FLOAT", x=-2400, y=-300)[0]
    age = b.math("SUBTRACT", frame, t, x=-2200, y=-300)
    length = b.math("MAXIMUM", gi.outputs["Length"], 1.0, x=-2200, y=-450)
    gone = b.boolean("OR", b.compare("LESS_THAN", age, -0.01, x=-2000, y=-300),
                     b.compare("GREATER_THAN", age, length, x=-2000, y=-450), x=-1800, y=-350)
    kept = b.delete(gi.outputs["Geometry"], gone, "POINT", x=-1600, y=0)
    u = b.math("DIVIDE", age, length, x=-1800, y=-600, clamp=True)
    shown = b.math("MULTIPLY", b.map_range(frame, b.math("SUBTRACT", gi.outputs["Start"], 4.0, x=-2000, y=600),
                                           b.math("ADD", gi.outputs["Start"], 4.0, x=-2000, y=750), x=-1800, y=650,
                                           smooth=True),
                   b.map_range(frame, gi.outputs["End"], b.math("ADD", gi.outputs["End"], gi.outputs["Fade"],
                                                                 x=-2000, y=900), 1.0, 0.0, x=-1800, y=850,
                               smooth=True), x=-1600, y=750)
    tall = gi.outputs["Height"]
    silk = b.compare("GREATER_THAN", gi.outputs["Style"], 0.5, x=-1400, y=500)
    # silk hangs back and down the further back it is, and flutters in the air it moves through
    flutter = b.math("MULTIPLY_ADD", frame, 0.25, b.math("MULTIPLY", t, 0.15, x=-1600, y=-900), x=-1400, y=-900)
    wobble = b.vmath("SCALE", b.combine(b.math("SINE", flutter, x=-1200, y=-900), b.math("COSINE", flutter, x=-1200,
                                                                                         y=-1050), 0.0, x=-1000,
                                        y=-950), scale=b.math("MULTIPLY", b.math("MULTIPLY", tall, 0.02, x=-1200,
                                                                                  y=-1200), u, x=-1000, y=-1150),
                     x=-800, y=-1000)
    sag = b.combine(0.0, 0.0, b.math("MULTIPLY", b.math("MULTIPLY", u, u, x=-1200, y=-1350),
                                     b.math("MULTIPLY", gi.outputs["Sag"], -1.0, x=-1200, y=-1500), x=-1000, y=-1400),
                    x=-800, y=-1350)
    drifted = b.set_position(kept, b.switch("VECTOR", silk, (0.0, 0.0, 0.0), b.vmath("ADD", wobble, sag, x=-600,
                                                                                    y=-1100), x=-400, y=-1000),
                             x=-200, y=0)
    drifted = b.store(drifted, ATTR_TRAIL, b.combine(u, shown, 0.0, x=-400, y=-600), "FLOAT_VECTOR", x=0, y=0)
    curve = b.node("GeometryNodeMeshToCurve", 200, 0)
    b.feed(curve.inputs["Mesh"], drifted)
    # light: a tube, thinning towards its tail
    fine = b.node("GeometryNodeSetCurveRadius", 400, 300)
    b.feed(fine.inputs["Curve"], curve.outputs["Curve"])
    b.feed(fine.inputs["Radius"], b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Width"], b.math(
        "POWER", b.math("SUBTRACT", 1.0, u, x=0, y=500), 0.7, x=200, y=500), x=400, y=500), shown, x=600, y=500))
    tube = b.curve_to_mesh(fine.outputs["Curve"], _circle(b, 1.0, 6, 400, 700), x=800, y=300)
    # silk: a band across the way it moves, its width up and down (the normal turned up), the profile marking across
    upright = b.node("GeometryNodeSetCurveNormal", 400, -300)
    if hasattr(upright, "mode"):
        upright.mode = "Z_UP"
    else:  # Blender 5.0+: a menu socket
        upright.inputs["Mode"].default_value = "Z Up"
    b.feed(upright.inputs["Curve"], curve.outputs["Curve"])
    wide = b.node("GeometryNodeSetCurveRadius", 600, -300)
    b.feed(wide.inputs["Curve"], upright.outputs["Curve"])
    b.feed(wide.inputs["Radius"], b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Width"], b.math(
        "MULTIPLY_ADD", b.math("SUBTRACT", 1.0, u, x=200, y=-500), 0.45, 0.55, x=400, y=-500), x=600, y=-500), shown,
        x=800, y=-500))
    line = b.node("GeometryNodeCurvePrimitiveLine", 400, -700, mode="POINTS")
    line.inputs["Start"].default_value = (-1.0, 0.0, 0.0)
    line.inputs["End"].default_value = (1.0, 0.0, 0.0)
    band = b.node("GeometryNodeResampleCurve", 600, -700)  # (by count, as it comes)
    b.feed(band.inputs["Curve"], line.outputs["Curve"])
    band.inputs["Count"].default_value = 5
    profile = b.store(band.outputs["Curve"], ATTR_ACROSS, b.node("GeometryNodeSplineParameter", 600, -900).outputs[
        "Factor"], x=800, y=-700)
    ribbon = b.curve_to_mesh(wide.outputs["Curve"], profile, x=1000, y=-300)
    # petals strewn along the way (every other recorded point), shrinking and sinking as they fall behind
    every = b.compare("GREATER_THAN", b.math("MODULO", b.math("FLOOR", b.math("MULTIPLY", t, 2.0, x=200, y=-1300),
                                                               x=400, y=-1300), 3.0, x=600, y=-1300), 0.5, x=800,
                      y=-1300)
    strewn = b.delete(drifted, every, "POINT", x=1000, y=-1200)
    petal = b.node("GeometryNodeObjectInfo", 1000, -1500, transform_space="ORIGINAL")
    b.feed(petal.inputs["Object"], gi.outputs["Petal Object"])
    rnd, rnd_color = b.white_noise(b.combine(t, 0.37, 0.71, x=1000, y=-1700), x=1200, y=-1700)
    sinking = b.set_position(strewn, b.combine(0.0, 0.0, b.math("MULTIPLY", b.math("MULTIPLY", u, u, x=1000,
                                                                                    y=-1900),
                                                               b.math("MULTIPLY", tall, -0.15, x=1000, y=-2050),
                                                               x=1200, y=-1950), x=1400, y=-1950), x=1400, y=-1200)
    petals = b.node("GeometryNodeInstanceOnPoints", 1600, -1200)
    b.feed(petals.inputs["Points"], sinking)
    b.feed(petals.inputs["Instance"], petal.outputs["Geometry"])
    b.feed(petals.inputs["Rotation"], b.vmath("SCALE", rnd_color, scale=2.0 * math.pi, x=1400, y=-1700))
    b.feed(petals.inputs["Scale"], b.math("MULTIPLY", b.math("MULTIPLY", tall, 0.018, x=1400, y=-2100), b.math(
        "MULTIPLY", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", u, 0.6, x=1200, y=-2300), x=1400, y=-2300), b.math(
            "MULTIPLY", shown, b.math("MULTIPLY_ADD", rnd, 0.6, 0.7, x=1400, y=-2450), x=1600, y=-2400), x=1800,
        y=-2300), x=2000, y=-2200))

    def is_style(k_, y):
        return b.compare("EQUAL", gi.outputs["Style"], float(k_), x=2000, y=y)

    drawn = b.switch("GEOMETRY", is_style(0, 200), ribbon, tube, x=2200, y=0)
    painted = b.node("GeometryNodeSetMaterial", 2400, 0)
    b.feed(painted.inputs["Geometry"], drawn)
    b.feed(painted.inputs["Material"], gi.outputs["Material"])
    drawn = b.switch("GEOMETRY", is_style(3, -200), painted.outputs["Geometry"], petals.outputs["Instances"], x=2600,
                     y=0)
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", b.compare("GREATER_THAN", shown, 0.0, x=2800, y=200), None,
                                           drawn, x=3000, y=0))
    return ng


def ensure_trail_group():
    if not _is_current(TRAIL_GROUP):
        build_trail_group()
    return bpy.data.node_groups[TRAIL_GROUP]


def build_steps_group():
    """Modifier of the flowers underfoot (trails.py, 步步生莲): where a foot comes down a lotus opens on the floor (or
    with Seal a golden seal lights up), a ripple spreads from it, and after a while it closes and is gone."""
    ng = _new_group(STEPS_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in STEPS_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -2400, 0)
    go = b.node("NodeGroupOutput", 3600, 0)
    frame = b.node("GeometryNodeInputSceneTime", -2400, 400).outputs["Frame"]
    t = b.named_attribute(ATTR_T, "FLOAT", x=-2400, y=-300)[0]
    age = b.math("MULTIPLY", b.math("SUBTRACT", frame, t, x=-2200, y=-300), gi.outputs["Rate"], x=-2000, y=-300)
    # opens over 8 frames (at 30 a second), stays, closes from 50 to 65
    bloom = b.math("MULTIPLY", b.map_range(age, 0.0, 8.0, x=-1800, y=-200, smooth=True),
                   b.map_range(age, 50.0, 65.0, 1.0, 0.0, x=-1800, y=-400, smooth=True), x=-1600, y=-300)
    there = b.boolean("AND", b.compare("GREATER_EQUAL", age, 0.0, x=-1800, y=-600),
                      b.compare("LESS_THAN", age, 65.0, x=-1800, y=-750), x=-1600, y=-650)
    tall = gi.outputs["Height"]
    pos = b.node("GeometryNodeInputPosition", -2000, 0).outputs[0]
    px, py, _pz = b.split_xyz(pos, x=-1800, y=0)
    on_floor = b.set_position(b.delete(gi.outputs["Geometry"], b.boolean("NOT", there, x=-1400, y=-650), "POINT",
                                       x=-1200, y=0),
                              position=b.combine(px, py, b.math("MULTIPLY_ADD", tall, 0.002, gi.outputs["Floor"],
                                                                x=-1600, y=200), x=-1400, y=150), x=-1000, y=0)
    rnd = b.white_noise(b.combine(t, 0.13, 0.57, x=-1200, y=-900), x=-1000, y=-900)[0]
    # a lotus: eight petals round, leaning out
    ring = b.node("GeometryNodeMeshCircle", -600, -1400)
    ring.inputs["Vertices"].default_value = 8
    ring.inputs["Radius"].default_value = 0.06
    k = b.node("GeometryNodeInputIndex", -800, -1600).outputs[0]
    petals = b.node("GeometryNodeInstanceOnPoints", -200, -1400)
    b.feed(petals.inputs["Points"], ring.outputs["Mesh"])
    b.feed(petals.inputs["Instance"], _petal(b, 1.0, 0.32, 0, -1400, -2000))
    b.feed(petals.inputs["Rotation"], b.combine(0.95, 0.0, b.math("MULTIPLY_ADD", k, 2.0 * math.pi / 8.0, math.pi / 2,
                                                                  x=-400, y=-1600), x=-200, y=-1600))
    flower = b.node("GeometryNodeRealizeInstances", 0, -1400)
    b.feed(flower.inputs["Geometry"], petals.outputs["Instances"])
    lotus_mat = b.node("GeometryNodeSetMaterial", 200, -1400)
    b.feed(lotus_mat.inputs["Geometry"], flower.outputs["Geometry"])
    b.feed(lotus_mat.inputs["Material"], gi.outputs["Petal Material"])
    # ... or a seal: a star in two rings of light, lying on the floor
    seal = b.join([_circle(b, 1.0, 48, -600, -2600), _circle(b, 0.82, 48, -600, -2800),
                   _star(b, 5, 0.38, 0.8, -600, -3000)], x=-400, y=-2800)
    seal = _tube(b, seal, 0.025, gi.outputs["Glow Material"], -200, -2800)
    seal = b.store(seal, ATTR_EDGE, STEP_GLOW, x=0, y=-2800)
    shape = b.switch("GEOMETRY", gi.outputs["Seal"], lotus_mat.outputs["Geometry"], seal, x=400, y=-1800)
    size = b.math("MULTIPLY", b.math("MULTIPLY", tall, b.switch("FLOAT", gi.outputs["Seal"], 0.085, 0.07, x=-200,
                                                                y=-1100), x=0, y=-1100),
                  b.math("MULTIPLY", bloom, b.math("MULTIPLY_ADD", rnd, 0.3, 0.85, x=0, y=-1250), x=200, y=-1200),
                  x=400, y=-1150)
    flowers = b.node("GeometryNodeInstanceOnPoints", 600, 0)
    b.feed(flowers.inputs["Points"], on_floor)
    b.feed(flowers.inputs["Instance"], shape)
    b.feed(flowers.inputs["Rotation"], b.combine(0.0, 0.0, b.math("MULTIPLY", rnd, 2.0 * math.pi, x=400, y=-300),
                                                 x=600, y=-300))
    b.feed(flowers.inputs["Scale"], size)
    # a ripple spreading from each
    wave = _unit_band(b, 64, 0.06, -600, -3600)
    ripple_t = b.map_range(age, 0.0, 20.0, x=-200, y=-3400)
    ripples = b.node("GeometryNodeInstanceOnPoints", 600, -3600)
    b.feed(ripples.inputs["Points"], on_floor)
    ripple_mat = b.node("GeometryNodeSetMaterial", 400, -3600)
    b.feed(ripple_mat.inputs["Geometry"], wave)
    b.feed(ripple_mat.inputs["Material"], gi.outputs["Glow Material"])
    b.feed(ripples.inputs["Instance"], ripple_mat.outputs["Geometry"])
    b.feed(ripples.inputs["Scale"], b.math("MULTIPLY", tall, b.math("MULTIPLY_ADD", ripple_t, 0.1, 0.02, x=0,
                                                                      y=-3800), x=200, y=-3800))
    rippling = b.delete(ripples.outputs["Instances"], b.compare("GREATER_EQUAL", ripple_t, 1.0, x=400, y=-4000),
                        "INSTANCE", x=800, y=-3600)
    # (the ripple fades as it spreads: its glow stored on each instance, realized onto its points)
    rippling = b.store(rippling, ATTR_EDGE, b.math("SUBTRACT", 1.0, ripple_t, x=800, y=-3800), domain="INSTANCE",
                       x=1000, y=-3600)
    real = b.node("GeometryNodeRealizeInstances", 1200, -3600)
    b.feed(real.inputs["Geometry"], rippling)
    rippling = real.outputs["Geometry"]
    b.feed(go.inputs["Geometry"], b.join([flowers.outputs["Instances"], rippling], x=1400, y=0))
    return ng


def ensure_steps_group():
    if not _is_current(STEPS_GROUP):
        build_steps_group()
    return bpy.data.node_groups[STEPS_GROUP]


def build_domain_group():
    """Modifier of the world change (domain.py, Jujutsu Kaisen's domain expansion): from Center a sphere opens out to
    Reach as the mask grows to Open End (eased). Its faces are turned inwards, so from outside only its far inner wall
    shows, a round window onto the new world behind the body, and once it has swallowed the camera all of the picture
    is the new world. A thin shell just outside it lights up the window's rim. A floor (a disc where the sphere meets
    the floor) covers the stage inside it, and props of the style rise out of it where it has reached (crystals, swords
    in the ground, flowers, falling feathers, beams of light). From Close Start to Close End of the mask radius it
    shatters into pieces flying off (or with Shatter off shrinks back), the floor drawing in. ATTR_DIR, ATTR_GROUND and
    ATTR_DOMAIN (opened, closed, frame) tell the materials what to draw."""
    ng = _new_group(DOMAIN_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in DOMAIN_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -3400, 0)
    go = b.node("NodeGroupOutput", 6400, 0)

    info = b.node("GeometryNodeObjectInfo", -3200, 1000, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    r = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-3000, y=1000)
    opened = b.map_range(r, 0.0, b.math("MAXIMUM", gi.outputs["Open End"], 1e-4, x=-3000, y=850), x=-2800, y=1000,
                         smooth=True)
    closed = b.map_range(r, gi.outputs["Close Start"], gi.outputs["Close End"], x=-2800, y=800)
    shrink = b.switch("FLOAT", gi.outputs["Shatter"], b.map_range(closed, 0.0, 1.0, 1.0, 0.0, x=-2600, y=700,
                                                                   smooth=True), 1.0, x=-2400, y=700)
    reach = b.math("MAXIMUM", gi.outputs["Reach"], 1e-4, x=-2800, y=1150)
    size = b.math("MULTIPLY", b.math("MULTIPLY", reach, opened, x=-2400, y=950), shrink, x=-2200, y=900)
    frame = b.node("GeometryNodeInputSceneTime", -3200, 600).outputs["Frame"]
    state = b.combine(opened, closed, frame, x=-2200, y=600)
    cx, cy, cz = b.split_xyz(gi.outputs["Center"], x=-3200, y=300)
    tall = gi.outputs["Height"]
    floor = gi.outputs["Floor"]
    position = b.node("GeometryNodeInputPosition", -3200, 100).outputs[0]
    follow = b.node("GeometryNodeObjectInfo", -3200, 1400, transform_space="RELATIVE")  # (where the dancer is now)
    b.feed(follow.inputs["Object"], gi.outputs["Follow"])
    fx, fy, _fz = b.split_xyz(follow.outputs["Location"], x=-3000, y=1400)
    spot_r = b.math("MULTIPLY", tall, 0.28, x=-3000, y=1250)  # the spotlight's radius on the floor

    def placed(geometry, scale, x, y):
        tr = b.node("GeometryNodeTransform", x, y)
        b.feed(tr.inputs["Geometry"], geometry)
        b.feed(tr.inputs["Translation"], gi.outputs["Center"])
        b.feed(tr.inputs["Scale"], b.combine(scale, scale, scale, x=x - 200, y=y - 200))
        return tr.outputs["Geometry"]

    def shaded(geometry, material, x, y):
        n = b.node("GeometryNodeSetMaterial", x, y)
        b.feed(n.inputs["Geometry"], geometry)
        b.feed(n.inputs["Material"], gi.outputs[material])
        return n.outputs["Geometry"]

    def sphere(segments, x, y):
        n = b.node("GeometryNodeMeshUVSphere", x, y)
        n.inputs["Segments"].default_value = segments
        n.inputs["Rings"].default_value = segments // 2
        n.inputs["Radius"].default_value = 1.0
        return b.store(n.outputs["Mesh"], ATTR_DIR, position, "FLOAT_VECTOR", x=x + 200, y=y)

    # --- the sky: a sphere turned inside out; shattering, every face is a piece that breaks off at its own time,
    # flies out and shrinks away
    flip = b.node("GeometryNodeFlipFaces", -2400, -200)
    b.feed(flip.inputs["Mesh"], sphere(64, -2800, -200))
    inward = flip.outputs["Mesh"]
    split = b.node("GeometryNodeSplitEdges", -2200, -500)
    b.feed(split.inputs["Mesh"], inward)
    centre = b.on_domain(position, "FACE", "FLOAT_VECTOR", x=-2200, y=-700)
    rnd = b.white_noise(b.vmath("SCALE", centre, scale=7.31, x=-2000, y=-800), x=-1800, y=-800)[0]
    t = b.math("DIVIDE", b.math("SUBTRACT", closed, b.math("MULTIPLY", rnd, 0.55, x=-1600, y=-900), x=-1400, y=-850),
               0.45, x=-1200, y=-850, clamp=True)
    face_t = b.on_domain(t, "FACE", x=-1000, y=-850)
    pieces = b.node("GeometryNodeScaleElements", -1000, -500, domain="FACE")
    b.feed(pieces.inputs["Geometry"], split.outputs["Mesh"])
    b.feed(pieces.inputs["Scale"], b.math("SUBTRACT", 1.0, face_t, x=-1200, y=-650))
    b.feed(pieces.inputs["Center"], centre)
    out = b.math("MULTIPLY", b.math("MULTIPLY", face_t, face_t, x=-1000, y=-1000), 0.6, x=-800, y=-1000)
    flown = b.set_position(pieces.outputs["Geometry"], b.vmath("SCALE", centre, scale=out, x=-600, y=-950),
                           x=-600, y=-500)
    broken = b.delete(flown, b.compare("GREATER_EQUAL", face_t, 0.999, x=-600, y=-1150), "FACE", x=-400, y=-500)
    sky = b.switch("GEOMETRY", gi.outputs["Shatter"], inward, broken, x=-200, y=-200)
    sky = b.store(placed(sky, size, 0, -200), ATTR_DOMAIN, state, "FLOAT_VECTOR", x=200, y=-200)
    sky = shaded(sky, "Sky Material", 400, -200)
    # --- the window's rim: a shell just outside, glowing towards its outline (gone once it closes)
    rim = b.store(placed(sphere(48, -1000, 300), b.math("MULTIPLY", size, 1.01, x=-400, y=200), -200, 300),
                  ATTR_DOMAIN, state, "FLOAT_VECTOR", x=200, y=300)
    rim = b.switch("GEOMETRY", b.compare("GREATER_THAN", closed, 0.0, x=200, y=500), shaded(rim, "Rim Material", 400,
                                                                                            300), None, x=600, y=300)

    # --- the floor: a disc where the sphere meets the floor, drawing in as it closes
    rise_c = b.math("MAXIMUM", b.math("SUBTRACT", cz, floor, x=-2000, y=-1600), 0.0, x=-1800, y=-1600)
    disc_r = b.math("SQRT", b.math("MAXIMUM", b.math("SUBTRACT", b.math("MULTIPLY", size, size, x=-1800, y=-1400),
                                                     b.math("MULTIPLY", rise_c, rise_c, x=-1600, y=-1600), x=-1400,
                                                     y=-1500), 0.0, x=-1200, y=-1500), x=-1000, y=-1500)
    ground_r = b.math("MULTIPLY", disc_r, b.math("SUBTRACT", 1.0, closed, x=-1000, y=-1700), x=-800, y=-1600)
    disc = b.node("GeometryNodeMeshCircle", -1000, -1900, fill_type="TRIANGLE_FAN")
    disc.inputs["Vertices"].default_value = 128
    disc.inputs["Radius"].default_value = 1.0
    gx, gy, _gz = b.split_xyz(position, x=-800, y=-2100)
    across = b.math("DIVIDE", ground_r, reach, x=-800, y=-2300)
    ground = b.store(disc.outputs["Mesh"], ATTR_GROUND,
                     b.combine(b.math("MULTIPLY", gx, across, x=-600, y=-2100),
                               b.math("MULTIPLY", gy, across, x=-600, y=-2250), across, x=-400, y=-2150),
                     "FLOAT_VECTOR", x=-400, y=-1900)
    ground = b.set_position(ground, position=b.combine(
        b.math("MULTIPLY_ADD", gx, ground_r, cx, x=-200, y=-2100), b.math("MULTIPLY_ADD", gy, ground_r, cy, x=-200,
                                                                            y=-2250),
        b.math("MULTIPLY_ADD", tall, 0.0015, floor, x=-200, y=-2400), x=0, y=-2200), x=200, y=-1900)
    # (the pool of light under the spotlight, ATTR_AXIS: its middle from the centre and its radius, in Reach)
    pool = b.combine(b.math("DIVIDE", b.math("SUBTRACT", fx, cx, x=-200, y=-2600), reach, x=0, y=-2600),
                     b.math("DIVIDE", b.math("SUBTRACT", fy, cy, x=-200, y=-2750), reach, x=0, y=-2750),
                     b.math("DIVIDE", spot_r, reach, x=0, y=-2900), x=200, y=-2700)
    ground = b.store(b.store(ground, ATTR_DOMAIN, state, "FLOAT_VECTOR", x=400, y=-1900), ATTR_AXIS, pool,
                     "FLOAT_VECTOR", x=400, y=-2100)
    ground = shaded(ground, "Ground Material", 600, -1900)

    # --- props: scattered over the floor, each coming once the floor has spread over its spot
    pts = b.node("GeometryNodePoints", 600, -3200)
    b.feed(pts.inputs["Count"], gi.outputs["Prop Count"])
    k = b.node("GeometryNodeInputIndex", 0, -3400).outputs[0]
    _rnd, col = b.white_noise(b.combine(k, 0.31, 0.77, x=200, y=-3400), x=400, y=-3400)
    r1, r2, r3 = b.split_xyz(col, x=600, y=-3500)
    back_x, back_y, _back_z = b.split_xyz(gi.outputs["Back"], x=200, y=-3000)
    back_angle = b.math("ARCTAN2", back_y, back_x, x=400, y=-3000)
    theta = b.math("MULTIPLY", r1, 2.0 * math.pi, x=800, y=-3400)
    # (none in front of the dancer, between the camera and the body: those go round to the back)
    clear = b.compare("GREATER_THAN", b.math("COSINE", b.math("SUBTRACT", theta, back_angle, x=1000, y=-3200),
                                             x=1200, y=-3200), -0.9, x=1400, y=-3200)
    theta = b.switch("FLOAT", clear, b.math("ADD", theta, math.pi, x=1400, y=-3050), theta, x=1600, y=-3100)
    rho = b.math("MULTIPLY", reach, b.math("MULTIPLY_ADD", b.math("SQRT", r2, x=800, y=-3600), 0.75, 0.1, x=1000,
                                           y=-3600), x=1200, y=-3600)
    rise = b.map_range(b.math("SUBTRACT", ground_r, rho, x=1400, y=-3700), 0.0,
                       b.math("MULTIPLY", reach, 0.08, x=1400, y=-3850), x=1600, y=-3700, smooth=True)
    left = b.math("MULTIPLY", rise, b.math("SUBTRACT", 1.0, closed, x=1600, y=-3900), x=1800, y=-3800)
    px = b.math("MULTIPLY_ADD", b.math("COSINE", theta, x=1000, y=-3300), rho, cx, x=1400, y=-3300)
    py = b.math("MULTIPLY_ADD", b.math("SINE", theta, x=1000, y=-3450), rho, cy, x=1400, y=-3450)
    two_pi = 2.0 * math.pi

    def scattered(z, rotation, scale, shape, x, y):
        # (none is deleted: the indices, and so each prop's own random numbers, stay put; the scale hides them)
        spot = b.set_position(pts.outputs["Geometry"], position=b.combine(px, py, z, x=x - 200, y=y - 200), x=x,
                              y=y)
        on = b.node("GeometryNodeInstanceOnPoints", x + 400, y)
        b.feed(on.inputs["Points"], spot)
        b.feed(on.inputs["Instance"], shape)
        b.feed(on.inputs["Rotation"], rotation)
        b.feed(on.inputs["Scale"], scale)
        return on.outputs["Instances"]

    def box(size_xyz, z, x, y):
        cube = b.node("GeometryNodeMeshCube", x, y)
        cube.inputs["Size"].default_value = size_xyz
        tr = b.node("GeometryNodeTransform", x + 200, y)
        b.feed(tr.inputs["Geometry"], cube.outputs["Mesh"])
        tr.inputs["Translation"].default_value = (0.0, 0.0, z)
        return tr.outputs["Geometry"]

    # floating crystals (the void)
    ico = b.node("GeometryNodeMeshIcoSphere", 2400, -3000)
    ico.inputs["Radius"].default_value = 1.0
    ico.inputs["Subdivisions"].default_value = 1
    hover = b.math("ADD", b.math("MULTIPLY_ADD", tall, b.math("MULTIPLY_ADD", r3, 1.3, 0.2, x=2000, y=-3100), floor,
                                 x=2200, y=-3100),
                   b.math("MULTIPLY", b.math("MULTIPLY", tall, 0.04, x=2000, y=-3300), b.math(
                       "SINE", b.math("MULTIPLY_ADD", frame, 0.05, b.math("MULTIPLY", r1, two_pi, x=1800, y=-3450),
                                      x=2000, y=-3450), x=2200, y=-3450), x=2400, y=-3350), x=2600, y=-3200)
    c_size = b.math("MULTIPLY", b.math("MULTIPLY", tall, b.math("MULTIPLY_ADD", r3, 0.035, 0.0175, x=2400, y=-3600),
                                       x=2600, y=-3600), left, x=2800, y=-3600)
    crystals = scattered(hover, b.combine(b.math("MULTIPLY_ADD", r3, 0.8, -0.4, x=2600, y=-3800),
                                          b.math("MULTIPLY_ADD", r2, 0.8, -0.4, x=2600, y=-3950),
                                          b.math("MULTIPLY_ADD", frame, 0.01, b.math("MULTIPLY", r2, two_pi, x=2400,
                                                                                     y=-4100), x=2600, y=-4100),
                                          x=2800, y=-3900),
                         b.combine(b.math("MULTIPLY", c_size, 0.35, x=3000, y=-3600),
                                   b.math("MULTIPLY", c_size, 0.35, x=3000, y=-3750), c_size, x=3200, y=-3650),
                         shaded(ico.outputs["Mesh"], "Prop Material", 2600, -3000), 3400, -3000)
    # swords stuck in the ground, rising out of it (a blade, its guard, grip and pommel; one sword length tall)
    sword = shaded(b.join([box((0.07, 0.018, 1.0), 0.15, 2400, -4400), box((0.3, 0.06, 0.045), 0.665, 2400, -4600),
                           box((0.045, 0.045, 0.2), 0.78, 2400, -4800), box((0.08, 0.08, 0.05), 0.9, 2400, -5000)],
                          x=2800, y=-4600), "Prop Material", 3000, -4600)
    blade = b.math("MULTIPLY", tall, b.math("MULTIPLY_ADD", r3, 0.13, 0.15, x=2600, y=-5200), x=2800, y=-5200)
    # (all of it under the floor before it rises: the hilt's top is 0.925 sword lengths up)
    sunk = b.math("SUBTRACT", floor, b.math("MULTIPLY", b.math("MULTIPLY", b.math("SUBTRACT", 1.0, rise, x=2600,
                                                                                    y=-5400), 0.95, x=2800,
                                                               y=-5400), blade, x=3000, y=-5350), x=3200, y=-5300)
    there_s = b.math("MULTIPLY", b.math("MINIMUM", b.math("MULTIPLY", rise, 10.0, x=3000, y=-6050), 1.0, x=3200,
                                        y=-6050), b.math("SUBTRACT", 1.0, closed, x=3200, y=-5950), x=3400, y=-6000)
    swords = scattered(sunk, b.combine(b.math("MULTIPLY_ADD", r1, 0.5, -0.25, x=3000, y=-5600),
                                       b.math("MULTIPLY_ADD", r2, 0.5, -0.25, x=3000, y=-5750),
                                       b.math("MULTIPLY", r3, two_pi, x=3000, y=-5900), x=3200, y=-5700),
                       b.math("MULTIPLY", blade, there_s, x=3600, y=-5900), sword, 3600, -4600)
    # flowers opening on the ground (a five-petalled star and its heart)
    star = _star(b, 5, 0.42, 1.0, 2400, -6400)
    filled = b.node("GeometryNodeFillCurve", 2600, -6400)
    b.feed(filled.inputs["Curve"], star)
    heart = b.node("GeometryNodeMeshCircle", 2400, -6700, fill_type="NGON")
    heart.inputs["Vertices"].default_value = 12
    heart.inputs["Radius"].default_value = 0.28
    lifted = b.node("GeometryNodeTransform", 2600, -6700)
    b.feed(lifted.inputs["Geometry"], heart.outputs["Mesh"])
    lifted.inputs["Translation"].default_value = (0.0, 0.0, 0.02)
    flower = shaded(b.join([filled.outputs["Mesh"], lifted.outputs["Geometry"]], x=2800, y=-6500), "Prop Material",
                    3000, -6500)
    bloom = b.math("MULTIPLY", b.math("MULTIPLY", tall, b.math("MULTIPLY_ADD", r3, 0.05, 0.05, x=2800, y=-6900),
                                      x=3000, y=-6900), left, x=3200, y=-6900)
    facing_camera = b.math("SUBTRACT", back_angle, math.pi / 2, x=3000, y=-7300)  # (the flower's face turned to the camera)
    flowers = scattered(b.math("MULTIPLY_ADD", bloom, 0.6, floor, x=3200, y=-7100),
                        b.combine(b.math("MULTIPLY_ADD", r1, 0.4, 0.9, x=3200, y=-7450), 0.0,
                                  b.math("ADD", facing_camera, b.math("MULTIPLY_ADD", r3, 0.8, -0.4, x=3200, y=-7600),
                                         x=3400, y=-7500), x=3600, y=-7400),
                        bloom, flower, 3600, -6500)
    # white feathers drifting down (the particle feather), each falling over and over through the sky's height
    fall = b.math("MULTIPLY", tall, 1.8, x=2400, y=-7900)
    drop = b.math("MODULO", b.math("MULTIPLY_ADD", b.math("MULTIPLY", frame, b.math(
        "MULTIPLY", tall, b.math("MULTIPLY_ADD", r1, 0.0024, 0.0028, x=2200, y=-8100), x=2400, y=-8100), x=2600,
                                                          y=-8100), 1.0, b.math("MULTIPLY", r3, fall, x=2600, y=-8250),
                                    x=2800, y=-8150), fall, x=3000, y=-8100)
    feather_z = b.math("SUBTRACT", b.math("ADD", floor, fall, x=3000, y=-7900), drop, x=3200, y=-8000)
    feather_obj = b.node("GeometryNodeObjectInfo", 2800, -7600, transform_space="ORIGINAL")
    b.feed(feather_obj.inputs["Object"], gi.outputs["Prop Object"])
    sway = b.math("SINE", b.math("MULTIPLY_ADD", frame, 0.05, b.math("MULTIPLY", r1, two_pi, x=2800, y=-8500), x=3000,
                                 y=-8500), x=3200, y=-8500)
    feathers = scattered(feather_z, b.combine(b.math("MULTIPLY", sway, 0.5, x=3400, y=-8500),
                                              b.math("MULTIPLY_ADD", r2, 1.0, -0.5, x=3400, y=-8650),
                                              b.math("MULTIPLY_ADD", frame, 0.02, b.math("MULTIPLY", r2, two_pi, x=3200,
                                                                                         y=-8800), x=3400, y=-8800),
                                              x=3600, y=-8650),
                         b.math("MULTIPLY", b.math("MULTIPLY", tall, b.math("MULTIPLY_ADD", r2, 0.025, 0.03, x=3400,
                                                                            y=-9000), x=3600, y=-9000), left, x=3800,
                                y=-9000),
                         feather_obj.outputs["Geometry"], 3800, -7600)
    # beams of light from the back of the stage, fanning out behind the dancer and swinging from side to side (a cone
    # standing on its tip; each leans along the arc it stands on and a little back, never in over her)
    beam_pts = b.node("GeometryNodePoints", 2400, -9600)
    beam_pts.inputs["Count"].default_value = 10
    j = b.node("GeometryNodeInputIndex", 2000, -9800).outputs[0]
    angle = b.math("ADD", back_angle, b.math("MULTIPLY_ADD", j, 1.8 / 9.0, -0.9, x=2000, y=-9650), x=2200, y=-9800)
    ring_r = b.math("MULTIPLY", reach, 0.16, x=2200, y=-9950)
    cos_a = b.math("COSINE", angle, x=2400, y=-9800)
    sin_a = b.math("SINE", angle, x=2400, y=-9950)
    bx = b.math("MULTIPLY_ADD", cos_a, ring_r, cx, x=2600, y=-9800)
    by = b.math("MULTIPLY_ADD", sin_a, ring_r, cy, x=2600, y=-9950)
    beam_pts_at = b.set_position(beam_pts.outputs["Geometry"], position=b.combine(bx, by, floor, x=2800, y=-9850),
                                 x=3000, y=-9600)
    swing = b.math("MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY_ADD", frame, 0.06, b.math(
        "MULTIPLY", j, 0.9, x=2600, y=-10300), x=2800, y=-10200), x=3000, y=-10200), 0.35,
                   b.math("MULTIPLY_ADD", j, 0.9 / 9.0, -0.45, x=3000, y=-10350), x=3200, y=-10200)
    along = b.combine(b.math("MULTIPLY", sin_a, -1.0, x=3000, y=-10550), cos_a, 0.0, x=3200, y=-10500)
    away = b.vmath("SCALE", b.combine(cos_a, sin_a, 0.0, x=3200, y=-10700), scale=0.15, x=3400, y=-10700)
    aim = b.vmath("ADD", b.vmath("SCALE", along, scale=b.math("SINE", swing, x=3400, y=-10250), x=3600, y=-10350),
                  b.vmath("ADD", away, b.combine(0.0, 0.0, b.math("COSINE", swing, x=3400, y=-10850), x=3600,
                                                 y=-10850), x=3600, y=-10700), x=3800, y=-10450)
    align = b.node("FunctionNodeAlignEulerToVector", 4000, -10450, axis="Z")
    b.feed(align.inputs["Vector"], aim)
    cone = b.node("GeometryNodeMeshCone", 2400, -9300, fill_type="NONE")
    cone.inputs["Vertices"].default_value = 48
    cone.inputs["Radius Top"].default_value = 1.0
    cone.inputs["Radius Bottom"].default_value = 0.03
    cone.inputs["Depth"].default_value = 1.0
    smooth = b.node("GeometryNodeSetShadeSmooth", 2600, -9300)  # (its light varies with the facing: no facets)
    b.feed(smooth.inputs[0], cone.outputs["Mesh"])
    stood = smooth.outputs[0]  # (Geometry Nodes' cone has its base at the origin: here its tip)
    lit = b.map_range(b.math("SUBTRACT", ground_r, ring_r, x=3400, y=-10900), 0.0,
                      b.math("MULTIPLY", reach, 0.05, x=3400, y=-11050), x=3600, y=-10900, smooth=True)
    lit = b.math("MULTIPLY", lit, b.math("SUBTRACT", 1.0, closed, x=3600, y=-11100), x=3800, y=-11000)
    beams = b.node("GeometryNodeInstanceOnPoints", 4200, -9600)
    b.feed(beams.inputs["Points"], beam_pts_at)
    b.feed(beams.inputs["Instance"], shaded(stood, "Prop Material", 2800, -9300))
    b.feed(beams.inputs["Rotation"], align.outputs[0])
    b.feed(beams.inputs["Scale"], b.vmath("SCALE", b.combine(b.math("MULTIPLY", tall, 0.12, x=4000, y=-11200),
                                                             b.math("MULTIPLY", tall, 0.12, x=4000, y=-11350),
                                                             b.math("MULTIPLY", tall, 3.0, x=4000, y=-11500),
                                                             x=4200, y=-11350), scale=lit, x=4400, y=-11200))
    # ... and a spotlight from high above following the dancer (Follow; the cone upside down: brightest at its narrow
    # end, the lamp)
    spot_pt = b.node("GeometryNodePoints", 4000, -11800)
    spot_pt.inputs["Count"].default_value = 1
    b.feed(spot_pt.inputs["Position"], b.combine(fx, fy, b.math("MULTIPLY_ADD", tall, 3.2, floor, x=3800, y=-12000),
                                                 x=4000, y=-12000))
    spotlight = b.node("GeometryNodeInstanceOnPoints", 4200, -11800)
    b.feed(spotlight.inputs["Points"], spot_pt.outputs["Geometry"])
    b.feed(spotlight.inputs["Instance"], shaded(stood, "Prop Material", 3800, -12200))
    spotlight.inputs["Rotation"].default_value = (math.pi, 0.0, 0.0)
    b.feed(spotlight.inputs["Scale"], b.vmath("SCALE", b.combine(spot_r, spot_r, b.math(
        "MULTIPLY", tall, 3.2, x=3800, y=-12700), x=4000, y=-12550), scale=lit, x=4200, y=-12400))

    def is_style(k_, y):
        return b.compare("EQUAL", gi.outputs["Style"], float(k_), x=4600, y=y)

    props = b.switch("GEOMETRY", is_style(1, -3200), crystals, swords, x=4800, y=-3000)
    props = b.switch("GEOMETRY", is_style(2, -3400), props, b.join([flowers, feathers], x=4800, y=-3400), x=5000,
                     y=-3000)
    props = b.switch("GEOMETRY", is_style(3, -3600), props, feathers, x=5200, y=-3000)
    # (the material lights them only beyond where the dancer is now, ATTR_AXIS, so neither the spotlight's near wall
    # nor a beam ever veils her; the spotlight, ATTR_EDGE 1, a little dimmer)
    spot_lit = b.store(spotlight.outputs["Instances"], ATTR_EDGE, 1.0, domain="INSTANCE", x=4400, y=-11800)
    beams_lit = b.store(beams.outputs["Instances"], ATTR_EDGE, 0.0, domain="INSTANCE", x=4400, y=-9600)
    lights = b.store(b.join([beams_lit, spot_lit], x=4800, y=-3600), ATTR_AXIS, b.combine(fx, fy, cz, x=4800, y=-3800),
                     "FLOAT_VECTOR", domain="INSTANCE", x=5000, y=-3600)
    props = b.switch("GEOMETRY", is_style(4, -3800), props, lights, x=5400, y=-3000)

    there = b.boolean("AND", b.compare("GREATER_THAN", opened, 0.0, x=5600, y=400),
                      b.compare("LESS_THAN", closed, 1.0, x=5600, y=250), x=5800, y=300)
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", there, None, b.join([sky, rim, ground, props], x=5800, y=0),
                                           x=6000, y=0))
    return ng


def ensure_domain_group():
    if not _is_current(DOMAIN_GROUP):
        build_domain_group()
    return bpy.data.node_groups[DOMAIN_GROUP]


def build_shell_group():
    """The shell round the dancer (shell.py), in world units: the object stands at the origin, unscaled; Follow is on
    the floor under her hips. Its timing is in mask radii: it forms up to Form End, the big moment is at Moment (the
    swap, or the new outfit complete) and it is gone by Go End.

    * DOME, the barrier (结界, KPop Demon Hunters' Honmoon): a dome rises over her from the floor, a glowing line at its
      rim; at the moment it shatters, its pieces flying out and falling;
    * BUBBLE (Glinda's): a soap bubble swells round her from her chest, wobbling; at the moment it pops into droplets;
    * SHIELD: a sphere of hexagons forms round her and, just before the moment, shrinks into her body;
    * CANDY, the wrapper: cellophane twisted shut above her head and under her feet; at the moment it untwists and
      falls open in two halves;
    * WATER, the water shell: a ball of rippling water round her that bursts into drops at the moment.

    ATTR_SHELL: x how much of it shows (0 .. 1), y the glowing line where it forms, z the frame; ATTR_SHELL_DIR: the
    direction from its centre (its patterns)."""
    ng = _new_group(SHELL_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in SHELL_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -3200, 0)
    go = b.node("NodeGroupOutput", 5200, 0)
    info = b.node("GeometryNodeObjectInfo", -3000, 600, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    radius = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-2800, y=600)
    follow = b.node("GeometryNodeObjectInfo", -3000, 300, transform_space="RELATIVE")
    b.feed(follow.inputs["Object"], gi.outputs["Follow"])
    fx, fy, _fz = b.split_xyz(follow.outputs["Location"], x=-2800, y=300)
    tall, style = gi.outputs["Height"], gi.outputs["Style"]
    floor = gi.outputs["Floor"]
    frame = b.node("GeometryNodeInputSceneTime", -3000, 0).outputs["Frame"]
    form = b.map_range(radius, 0.0, b.math("MAXIMUM", gi.outputs["Form End"], 1e-4, x=-2800, y=-200), x=-2600,
                       y=-150)
    gone = b.map_range(radius, gi.outputs["Moment"], b.math("MAXIMUM", gi.outputs["Go End"], b.math(
        "ADD", gi.outputs["Moment"], 1e-4, x=-3000, y=-500), x=-2800, y=-450), x=-2600, y=-400)
    size = gi.outputs["Size"]
    waist = b.math("MULTIPLY_ADD", tall, 0.52, floor, x=-2600, y=-650)
    middle = b.combine(fx, fy, waist, x=-2400, y=-650)
    ground = b.combine(fx, fy, floor, x=-2400, y=-800)
    sphere = b.node("GeometryNodeMeshUVSphere", -2600, -1000)
    sphere.inputs["Segments"].default_value = 64
    sphere.inputs["Rings"].default_value = 32
    sphere.inputs["Radius"].default_value = 1.0
    unit = b.store(sphere.outputs["Mesh"], ATTR_SHELL_DIR, b.node("GeometryNodeInputPosition", -2600, -1200).outputs[0],
                   "FLOAT_VECTOR", x=-2400, y=-1000)
    pos = b.node("GeometryNodeInputPosition", -2400, -1400).outputs[0]
    ux, uy, uz = b.split_xyz(pos, x=-2200, y=-1400)

    def shown_line(geometry, shown, line, x, y):
        return b.store(geometry, ATTR_SHELL, b.combine(shown, line, frame, x=x, y=y - 150), "FLOAT_VECTOR", x=x, y=y)

    # --- the barrier dome: rising from the floor, shattering; taller than wide, so it closes over her head
    r_wide = b.math("MULTIPLY", b.math("MULTIPLY", tall, 0.75, x=-2000, y=-1600), size, x=-1800, y=-1600)
    r_tall = b.math("MULTIPLY", b.math("MULTIPLY", tall, 1.18, x=-2000, y=-1700), size, x=-1800, y=-1700)
    dome = b.delete(unit, b.compare("LESS_THAN", uz, -0.02, x=-2000, y=-1800), "POINT", x=-1800, y=-1800)
    level = b.math("MULTIPLY", form, 1.04, x=-1800, y=-2000)
    dome = b.delete(dome, b.compare("GREATER_THAN", uz, level, x=-1600, y=-2000), "POINT", x=-1600, y=-1800)
    split = b.node("GeometryNodeSplitEdges", -1400, -1800)
    b.feed(split.inputs["Mesh"], dome)
    face_c = b.on_domain(pos, "FACE", "FLOAT_VECTOR", x=-1400, y=-2100)
    burst = b.math("MULTIPLY", gone, gone, x=-1400, y=-2300)
    flung = b.vmath("ADD", b.vmath("SCALE", face_c, scale=b.math("MULTIPLY", gone, 0.55, x=-1200, y=-2300),
                                   x=-1000, y=-2200),
                    b.combine(0.0, 0.0, b.math("MULTIPLY", burst, -0.9, x=-1200, y=-2450), x=-1000, y=-2400),
                    x=-800, y=-2300)
    shrunk = b.node("GeometryNodeScaleElements", -1200, -1800, domain="FACE")
    b.feed(shrunk.inputs["Geometry"], split.outputs["Mesh"])
    b.feed(shrunk.inputs["Scale"], b.math("SUBTRACT", 1.0, b.math("MULTIPLY", gone, 0.7, x=-1400, y=-2600),
                                          x=-1200, y=-2600))
    dome = b.set_position(shrunk.outputs["Geometry"], flung, x=-1000, y=-1800)
    dome = b.set_position(dome, position=b.vmath("ADD", ground, b.vmath("MULTIPLY", b.node(
        "GeometryNodeInputPosition", -1000, -2000).outputs[0], b.combine(r_wide, r_wide, r_tall, x=-1000, y=-2150),
        x=-800, y=-2000), x=-600, y=-1900), x=-800, y=-1800)
    dz = b.split_xyz(b.named_attribute(ATTR_SHELL_DIR, "FLOAT_VECTOR", x=-2200, y=-2700)[0], x=-2000, y=-2700)[2]
    rim = b.math("SUBTRACT", 1.0, b.map_range(b.math("ABSOLUTE", b.math("SUBTRACT", dz, level, x=-1800, y=-2700),
                                                       x=-1600, y=-2700), 0.0, 0.05, x=-1400, y=-2700), x=-1200,
                 y=-2700)
    rim = b.math("MULTIPLY", rim, b.math("SUBTRACT", 1.0, form, x=-1400, y=-2900), x=-1000, y=-2800)
    dome = shown_line(dome, b.math("SUBTRACT", 1.0, gone, x=-800, y=-2600), rim, -600, -1800)

    # --- round her: the bubble, the shield, the water (and the candy wrapper's start)
    r_round = b.math("MULTIPLY", b.math("MULTIPLY", tall, 0.62, x=-2000, y=-3200), size, x=-1800, y=-3200)
    swell = b.math("POWER", form, 0.5, x=-1800, y=-3400)
    wobble = b.math("MULTIPLY_ADD", b.math("MULTIPLY", b.math("SINE", b.math("ADD", b.math(
        "MULTIPLY", frame, 0.45, x=-2000, y=-3600), b.math("MULTIPLY", uz, 5.0, x=-2000, y=-3750), x=-1800, y=-3650),
        x=-1600, y=-3650), b.math("SUBTRACT", 1.0, form, x=-1600, y=-3800), x=-1400, y=-3700), 0.05, 1.0,
                       x=-1200, y=-3700)
    # the water ripples all the time
    ripple = b.node("ShaderNodeTexNoise", -2000, -4000, noise_dimensions="4D")
    b.feed(ripple.inputs["Vector"], pos)
    b.feed(ripple.inputs["W"], b.math("MULTIPLY", frame, 0.06, x=-2200, y=-4100))
    ripple.inputs["Scale"].default_value = 2.5
    ripple.inputs["Detail"].default_value = 2.0
    is_water = b.compare("EQUAL", style, 4.0, x=-1800, y=-4200)
    ripples = b.switch("FLOAT", is_water, 1.0, b.math("MULTIPLY_ADD", ripple.outputs[0], 0.08, 0.96, x=-1600,
                                                      y=-4000), x=-1400, y=-4050)
    # the shield shrinks into her just before the moment
    into = b.map_range(radius, b.math("MULTIPLY", gi.outputs["Moment"], 0.85, x=-2000, y=-4400),
                       gi.outputs["Moment"], x=-1800, y=-4400, smooth=True)
    is_shield = b.compare("EQUAL", style, 2.0, x=-1800, y=-4600)
    contract = b.switch("FLOAT", is_shield, 1.0, b.math("SUBTRACT", 1.0, b.math("MULTIPLY", b.math(
        "MULTIPLY", into, into, x=-1600, y=-4500), 0.78, x=-1400, y=-4500), x=-1200, y=-4500), x=-1000, y=-4550)
    scale = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", r_round, swell, x=-1000, y=-3300), wobble,
                                      x=-800, y=-3400), b.math("MULTIPLY", ripples, contract, x=-800, y=-4200),
                   x=-600, y=-3600)
    round_ = b.set_position(unit, position=b.vmath("ADD", middle, b.vmath("SCALE", pos, scale=scale, x=-400,
                                                                            y=-3500), x=-200, y=-3500), x=-200,
                            y=-3200)
    # the bubble and the water burst at the moment: gone at once, drops flying out
    popped = b.boolean("AND", b.compare("GREATER_THAN", gone, 0.0, x=-200, y=-3800),
                       b.boolean("OR", is_water, b.compare("EQUAL", style, 1.0, x=-200, y=-4000), x=0, y=-3900),
                       x=200, y=-3850)
    after_shield = b.boolean("AND", is_shield, b.compare("GREATER_EQUAL", radius, gi.outputs["Moment"], x=0,
                                                         y=-4300), x=200, y=-4300)
    round_ = b.switch("GEOMETRY", b.boolean("OR", popped, after_shield, x=400, y=-3900), round_, None, x=600, y=-3200)
    round_ = shown_line(round_, b.math("SUBTRACT", 1.0, b.math("MULTIPLY", into, b.switch(
        "FLOAT", is_shield, 0.0, 0.5, x=600, y=-4500), x=800, y=-4400), x=1000, y=-4400), 0.0, 1200, -3200)
    drops_at = b.node("GeometryNodeDistributePointsOnFaces", -200, -5000, distribute_method="RANDOM")
    b.feed(drops_at.inputs["Mesh"], unit)
    b.feed(drops_at.inputs["Density"], b.switch("FLOAT", is_water, 40.0, 90.0, x=-400, y=-5200))
    drop_dir = b.node("GeometryNodeInputPosition", -200, -5300).outputs[0]
    drop_rnd = b.white_noise(b.vmath("SCALE", drop_dir, scale=7.3, x=0, y=-5400), x=200, y=-5400)[0]
    flight = b.math("MULTIPLY", gone, b.math("MULTIPLY_ADD", drop_rnd, 0.8, 0.6, x=400, y=-5400), x=600, y=-5350)
    fly_out = b.vmath("SCALE", drop_dir, scale=b.math("MULTIPLY", r_round, b.math("ADD", 1.0, b.math(
        "MULTIPLY", flight, 1.1, x=600, y=-5550), x=800, y=-5550), x=1000, y=-5500), x=1200, y=-5400)
    fall = b.combine(0.0, 0.0, b.math("MULTIPLY", b.math("MULTIPLY", gone, gone, x=800, y=-5800), b.math(
        "MULTIPLY", tall, b.switch("FLOAT", is_water, -0.25, -0.7, x=800, y=-6000), x=1000, y=-5950), x=1200,
        y=-5850), x=1400, y=-5850)
    drops = b.set_position(drops_at.outputs["Points"], position=b.vmath("ADD", b.vmath("ADD", middle, fly_out,
                                                                                       x=1400, y=-5400),
                                                                         fall, x=1600, y=-5500), x=1600, y=-5000)
    bead = b.node("GeometryNodeMeshIcoSphere", 1400, -6200)
    bead.inputs["Subdivisions"].default_value = 1
    b.feed(bead.inputs["Radius"], b.math("MULTIPLY", tall, b.switch("FLOAT", is_water, 0.004, 0.008, x=1200,
                                                                    y=-6400), x=1400, y=-6400))
    beads = b.node("GeometryNodeInstanceOnPoints", 1800, -5000)
    b.feed(beads.inputs["Points"], drops)
    b.feed(beads.inputs["Instance"], b.store(bead.outputs["Mesh"], ATTR_SHELL_DIR, (0.0, 0.0, 1.0), "FLOAT_VECTOR",
                                             x=1600, y=-6200))
    b.feed(beads.inputs["Scale"], b.math("SUBTRACT", 1.0, gone, x=1600, y=-5200))
    real = b.node("GeometryNodeRealizeInstances", 2000, -5000)
    b.feed(real.inputs["Geometry"], beads.outputs["Instances"])
    drops = shown_line(real.outputs["Geometry"], b.math("SUBTRACT", 1.0, gone, x=2000, y=-5300), 0.0, 2200, -5000)
    drops = b.switch("GEOMETRY", b.boolean("AND", popped, b.compare("LESS_THAN", gone, 1.0, x=2000, y=-4700),
                                           x=2200, y=-4700), None, drops, x=2400, y=-5000)
    # the shield's hexagons: the edges of a ball of hexagons, as glowing tubes, over the see-through ball
    hexes = b.node("GeometryNodeMeshIcoSphere", -200, -6600)
    hexes.inputs["Radius"].default_value = 1.0
    hexes.inputs["Subdivisions"].default_value = 3
    dual = b.node("GeometryNodeDualMesh", 0, -6600)
    b.feed(dual.inputs["Mesh"], hexes.outputs["Mesh"])
    ball = b.set_position(dual.outputs["Dual Mesh"], position=b.vmath("ADD", middle, b.vmath(
        "SCALE", b.vmath("NORMALIZE", b.node("GeometryNodeInputPosition", 0, -6800).outputs[0], x=200, y=-6800),
        scale=b.math("MULTIPLY", scale, 1.003, x=200, y=-7000), x=400, y=-6900), x=600, y=-6900), x=600, y=-6600)
    lines = b.node("GeometryNodeMeshToCurve", 800, -6600)
    b.feed(lines.inputs["Mesh"], ball)
    thick = b.node("GeometryNodeSetCurveRadius", 1000, -6600)
    b.feed(thick.inputs["Curve"], lines.outputs["Curve"])
    b.feed(thick.inputs["Radius"], b.math("MULTIPLY", tall, 0.0018, x=800, y=-6800))
    profile = b.node("GeometryNodeCurvePrimitiveCircle", 1000, -6900, mode="RADIUS")
    profile.inputs["Resolution"].default_value = 4
    profile.inputs["Radius"].default_value = 1.0
    tubes = b.curve_to_mesh(thick.outputs["Curve"], profile.outputs["Curve"], x=1200, y=-6600)
    tubes = shown_line(b.store(tubes, ATTR_SHELL_DIR, (0.0, 0.0, 0.0), "FLOAT_VECTOR", x=1400, y=-6600), 1.0, 1.0,
                       1600, -6600)
    shield = b.switch("GEOMETRY", b.boolean("AND", is_shield, b.compare("LESS_THAN", radius, gi.outputs["Moment"],
                                                                        x=1600, y=-6400), x=1800, y=-6400),
                      None, tubes, x=2000, y=-6600)

    # --- the candy wrapper: twisted shut at both ends, crinkled; untwists and falls open in two halves
    rx = b.math("MULTIPLY", b.math("MULTIPLY", tall, 0.42, x=-2000, y=-7600), size, x=-1800, y=-7600)
    rz = b.math("MULTIPLY", b.math("MULTIPLY", tall, 0.62, x=-2000, y=-7750), size, x=-1800, y=-7750)
    end = b.map_range(b.math("ABSOLUTE", uz, x=-2000, y=-7900), 0.55, 0.98, x=-1800, y=-7900, smooth=True)
    pinch = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", end, 0.9, x=-1600, y=-8000), x=-1400, y=-8000)
    sign_z = b.math("SIGN", uz, x=-1800, y=-8100)
    unwound = b.math("SUBTRACT", 1.0, gone, x=-1600, y=-8200)
    twist = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", end, sign_z, x=-1600, y=-8300), 2.6,
                                      x=-1400, y=-8300), unwound, x=-1200, y=-8300)
    turned = b.rotate(b.combine(b.math("MULTIPLY", ux, pinch, x=-1200, y=-7900), b.math(
        "MULTIPLY", uy, pinch, x=-1200, y=-8050), 0.0, x=-1000, y=-8000), (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), twist,
        x=-800, y=-8000)
    tx, ty, _tz = b.split_xyz(turned, x=-600, y=-8000)
    stretch = b.math("MULTIPLY", uz, b.math("ADD", 1.0, b.math("MULTIPLY", end, 0.4, x=-1000, y=-8450), x=-800,
                                            y=-8450), x=-600, y=-8400)
    crinkle = b.node("ShaderNodeTexNoise", -1200, -8700, noise_dimensions="3D")
    b.feed(crinkle.inputs["Vector"], pos)
    crinkle.inputs["Scale"].default_value = 9.0
    crinkle.inputs["Detail"].default_value = 3.0
    crinkly = b.math("MULTIPLY_ADD", crinkle.outputs[0], 0.06, 0.97, x=-1000, y=-8700)
    # wrapped up from loose round her: the wrap closes in
    loose = b.math("ADD", 1.0, b.math("MULTIPLY", b.math("SUBTRACT", 1.0, form, x=-1000, y=-8900), 0.35, x=-800,
                                      y=-8900), x=-600, y=-8900)
    side = b.math("SIGN", ux, x=-600, y=-9100)
    apart = b.math("MULTIPLY", b.math("MULTIPLY", gone, rx, x=-400, y=-9100), 1.6, x=-200, y=-9100)
    candy_pos = b.combine(b.math("ADD", b.math("MULTIPLY", b.math("MULTIPLY", tx, rx, x=-400, y=-8000), b.math(
        "MULTIPLY", crinkly, loose, x=-400, y=-8800), x=-200, y=-8000), b.math("MULTIPLY", side, apart, x=0, y=-9100),
        x=200, y=-8000),
                          b.math("MULTIPLY", b.math("MULTIPLY", ty, rx, x=-400, y=-8150), b.math(
                              "MULTIPLY", crinkly, loose, x=-400, y=-8950), x=-200, y=-8150),
                          b.math("MULTIPLY", stretch, rz, x=-400, y=-8400), x=400, y=-8100)
    candy = b.set_position(unit, position=b.vmath("ADD", middle, candy_pos, x=600, y=-8000), x=800, y=-7800)
    candy = shown_line(candy, b.math("MULTIPLY", form, b.math("SUBTRACT", 1.0, gone, x=800, y=-8200), x=1000,
                                     y=-8150), 0.0, 1200, -7800)

    def is_style(k, yy):
        return b.compare("EQUAL", style, float(k), x=2600, y=yy)

    shell = b.switch("GEOMETRY", is_style(0, 600), None, dome, x=2800, y=600)
    shell = b.join([shell, b.switch("GEOMETRY", b.boolean("OR", b.boolean("OR", is_style(1, 300), is_style(2, 150),
                                                                         x=2800, y=200), is_style(4, 0), x=3000,
                                                          y=150), None, b.join([round_, drops, shield], x=2800,
                                                                                y=-3200), x=3200, y=-3200),
                    b.switch("GEOMETRY", is_style(3, -300), None, candy, x=3200, y=-7800)], x=3400, y=0)
    shaded = b.node("GeometryNodeSetMaterial", 3600, 0)
    b.feed(shaded.inputs["Geometry"], shell)
    b.feed(shaded.inputs["Material"], gi.outputs["Material"])
    smooth = b.node("GeometryNodeSetShadeSmooth", 3800, 0)
    b.feed(smooth.inputs[0], shaded.outputs["Geometry"])
    on = b.boolean("AND", b.compare("GREATER_THAN", radius, 0.0, x=3800, y=300),
                   b.compare("LESS_THAN", radius, gi.outputs["Go End"], x=3800, y=450), x=4000, y=350)
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", on, None, smooth.outputs[0], x=4200, y=0))
    return ng


def ensure_shell_group():
    if not _is_current(SHELL_GROUP):
        build_shell_group()
    return bpy.data.node_groups[SHELL_GROUP]


# (1.39, pack.py) what mini armour's pack draws, in the pack object's own space (unscaled; its XY plane the rings'
# plane): Style (PACK_STYLES); its size; it pops in by Start Frame over Lead Frames; the shell bursts open while the
# mask's radius goes from Open At on over Open Span; the rings shrink away by Until; Glow lights it (ATTR_PACK x)
PACK_GROUP_INPUTS = (
    ("Mask", "NodeSocketObject", None, None, None, None),
    ("Style", "NodeSocketInt", 1, 0, len(PACK_STYLES) - 1, None),
    ("Size", "NodeSocketFloat", 3.0, 0.0, 1e9, None),
    ("Ring Count", "NodeSocketInt", 1, 1, 64, None),
    ("Ring Spread", "NodeSocketFloat", 0.0, 0.0, 1e9, None),
    ("Start Frame", "NodeSocketFloat", 1.0, -1e9, 1e9, None),
    ("Lead Frames", "NodeSocketFloat", 15.0, 0.0, 1e9, None),
    ("Open At", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Open Span", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Until", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Glow", "NodeSocketFloat", 1.0, 0.0, 1e6, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
    ("Ring Material", "NodeSocketMaterial", None, None, None, None),
)
ATTR_PACK = "mmdd_pack"  # on what the pack draws: x how brightly it glows, y how far it has burst open, z the frame

# (1.40, growth.py) what grows out from under the skin: on the spots' mesh three points each (its root, its tip, a point
# the way it bends), carried by the model's armature; GROWTH_KINDS by index
GROWTH_KINDS = ("HORN", "BLADE", "SAW", "PLATE", "EYE", "TAIL")
ATTR_GROW_KIND = "mmdd_grow_kind"  # on the spots: which kind
ATTR_GROW_SIZE = "mmdd_grow_size"  # ... how long (world units)
ATTR_GROW_AT = "mmdd_grow_at"  # ... the mask's radius the edge reaches it at
ATTR_GROW_END = "mmdd_grow_end"  # ... 0 its root, 1 its tip, 2 the point it bends towards
ATTR_GROW_ORDER = "mmdd_grow_order"  # ... how-manieth in a row (the plates up the spine)
ATTR_GROW_WAY = "mmdd_grow_way"  # scratch, on the roots: the way it grows ...
ATTR_GROW_SIDE = "mmdd_grow_side"  # ... and the way it bends
ATTR_GROW = "mmdd_grow"  # on what is drawn: x the kind, y how brightly it glows, z how far it has grown out
ATTR_GROW_LOCAL = "mmdd_grow_local"  # ... where on its shape (along it z 0 .. 1; the eye's front is +z)
GROWTH_INPUTS = (
    ("Mask", "NodeSocketObject", None, None, None, None),
    ("Lead", "NodeSocketFloat", 1.0, -1e9, 1e9, None),
    ("Span", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Linger", "NodeSocketFloat", 1e9, 0.0, 1e9, None),
    ("Size", "NodeSocketFloat", 1.0, 0.0, 100.0, None),
    ("Glow", "NodeSocketFloat", 1.0, 0.0, 1e6, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
)


def build_pack_group():
    """Mini armour's pack (pack.py), drawn about the pack object's origin:

    * CASE: a metal case (wide, flat, upright) that unfolds on the floor as it opens, its side panels falling open
      about their bottom edges, its lid flipping over to the back;
    * FRUIT: a fruit in six segments that open out from its bottom like petals (Kamen Rider Gaim's Lockseeds);
    * EGG: an egg whose upper half cracks into pieces that fall away, the lower half left a cup (Kamen Rider MY-TH);
    * RING: glowing rings in the XY plane (Ring Count of them on a sunflower Ring Spread across, each Size / 2 round),
      ripples running in them, that the pieces come through (Garo's halo, the Gate of Babylon);
    * MAGIC (1.50): a magic circle Size / 2 round in the XY plane, on the floor under her, that they come up out of.

    It pops in (grows from nothing) by Start Frame over Lead Frames, glowing brighter until it opens; a shell lies
    open while the pieces come out of it; all of it shrinks away by Until."""
    ng = _new_group(PACK_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in PACK_GROUP_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -3200, 0)
    go = b.node("NodeGroupOutput", 4600, 0)
    info = b.node("GeometryNodeObjectInfo", -3000, 600, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    radius = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-2800, y=600)
    frame = b.node("GeometryNodeInputSceneTime", -3000, 300).outputs["Frame"]
    size, style = gi.outputs["Size"], gi.outputs["Style"]
    appear = b.map_range(frame, b.math("SUBTRACT", gi.outputs["Start Frame"], gi.outputs["Lead Frames"], x=-2800,
                                       y=200), gi.outputs["Start Frame"], x=-2600, y=200, smooth=True)
    opened = b.map_range(radius, gi.outputs["Open At"], b.math("ADD", gi.outputs["Open At"], b.math(
        "MAXIMUM", gi.outputs["Open Span"], 1e-4, x=-2800, y=-100), x=-2600, y=-100), x=-2400, y=-50)
    # brighter and brighter as it is about to open, then a flash as it does
    glow = b.math("MULTIPLY", gi.outputs["Glow"], b.math("ADD", b.math("MULTIPLY", appear, 0.15, x=-2200, y=200),
                                                         b.math("MULTIPLY", b.math("SINE", b.math(
                                                             "MULTIPLY", opened, math.pi, x=-2400, y=-250),
                                                             x=-2200, y=-250), 1.5, x=-2000, y=-250),
                                                         x=-1800, y=0), x=-1600, y=0)
    pos = b.node("GeometryNodeInputPosition", -2400, -600).outputs[0]
    # (shown: popped in, until it shrinks away by Until)
    shown = b.math("MULTIPLY", appear, b.math("SUBTRACT", 1.0, b.map_range(radius, b.math(
        "SUBTRACT", gi.outputs["Until"], gi.outputs["Open Span"], x=-1000, y=-7800), gi.outputs["Until"], x=-800,
        y=-7800, smooth=True), x=-600, y=-7800), x=-400, y=-7700)

    def mark(geometry, open_amount, x, y):
        return b.store(geometry, ATTR_PACK, b.combine(glow, open_amount, frame, x=x, y=y - 150), "FLOAT_VECTOR",
                       x=x, y=y)

    def split_by(geometry, key, x, y):
        """`geometry` cut apart where `key` (a face field) changes between neighbouring faces."""
        face_key = b.on_domain(key, "FACE", x=x, y=y - 300)
        face_sq = b.on_domain(b.math("MULTIPLY", key, key, x=x, y=y - 450), "FACE", x=x + 200, y=y - 450)
        mean = b.on_domain(face_key, "EDGE", x=x + 200, y=y - 300)
        spread = b.math("SUBTRACT", b.on_domain(face_sq, "EDGE", x=x + 400, y=y - 450),
                        b.math("MULTIPLY", mean, mean, x=x + 400, y=y - 300), x=x + 600, y=y - 400)
        cut = b.node("GeometryNodeSplitEdges", x + 800, y)
        b.feed(cut.inputs["Mesh"], geometry)
        b.feed(cut.inputs["Selection"], b.compare("GREATER_THAN", spread, 1e-6, x=x + 600, y=y - 600))
        return cut.outputs["Mesh"]

    def pieces_of(geometry, x, y):
        """(`geometry` to go on from, the middle of each of its pieces)."""
        geometry, island = _islands(b, geometry, x - 1200, y - 1600)
        count = b.accumulate(1.0, island, x=x + 200, y=y)
        middle = b.vmath("SCALE", b.accumulate(b.node("GeometryNodeInputPosition", x, y - 150).outputs[0], island,
                                               "FLOAT_VECTOR", x=x + 200, y=y - 150),
                         scale=b.math("DIVIDE", 1.0, count, x=x + 400, y=y), x=x + 600, y=y - 100)
        return geometry, middle

    # --- the case: its side panels fall open outwards about their bottom edges (it unfolds on the floor), the lid flips
    # up and over to the back; it lies open until the end
    cube = b.node("GeometryNodeMeshCube", -2200, -1000)
    tall_case = b.math("MULTIPLY", size, 0.75, x=-2400, y=-1250)
    b.feed(cube.inputs["Size"], b.combine(size, b.math("MULTIPLY", size, 0.3, x=-2400, y=-1100), tall_case,
                                          x=-2400, y=-1000))
    case = b.node("GeometryNodeSplitEdges", -2000, -1000)
    b.feed(case.inputs["Mesh"], cube.outputs["Mesh"])
    case_cut, middle = pieces_of(case.outputs["Mesh"], -2000, -1300)
    cx, cy, cz = b.split_xyz(middle, x=-1400, y=-1300)
    half = b.math("MULTIPLY", tall_case, 0.5, x=-1400, y=-1450)
    side = b.vmath("NORMALIZE", b.combine(cx, cy, 0.0, x=-1200, y=-1300), x=-1000, y=-1300)
    is_top = b.compare("GREATER_THAN", cz, b.math("MULTIPLY", half, 0.9, x=-1200, y=-1550), x=-1000, y=-1550)
    is_bottom = b.compare("LESS_THAN", cz, b.math("MULTIPLY", half, -0.9, x=-1200, y=-1650), x=-1000, y=-1650)
    # a side panel about its bottom edge, outwards (axis: up x its way out)
    hinge = b.combine(cx, cy, b.math("MULTIPLY", half, -1.0, x=-1000, y=-1800), x=-800, y=-1800)
    fallen = b.rotate(pos, hinge, b.vmath("CROSS_PRODUCT", (0.0, 0.0, 1.0), side, x=-800, y=-1950),
                      b.math("MULTIPLY", opened, 0.5 * math.pi, x=-800, y=-2100), x=-600, y=-1900)
    # the lid swings up about the top of the back panel and goes down with it, flat on the floor beyond it
    lid_hinge = b.combine(0.0, b.math("MULTIPLY", size, 0.15, x=-1000, y=-2250), half, x=-800, y=-2250)
    lifted = b.rotate(pos, lid_hinge, (1.0, 0.0, 0.0), b.math("MULTIPLY", opened, -0.5 * math.pi, x=-800,
                                                               y=-2400), x=-600, y=-2300)
    back_hinge = b.combine(0.0, b.math("MULTIPLY", size, 0.15, x=-800, y=-2550),
                           b.math("MULTIPLY", half, -1.0, x=-800, y=-2700), x=-600, y=-2600)
    flipped = b.rotate(lifted, back_hinge, (-1.0, 0.0, 0.0), b.math("MULTIPLY", opened, 0.5 * math.pi, x=-600,
                                                                     y=-2750), x=-400, y=-2500)
    case_pos = b.switch("VECTOR", is_top, b.switch("VECTOR", is_bottom, fallen, pos, x=-400, y=-1900), flipped,
                        x=-200, y=-2000)
    case_geo = b.set_position(case_cut, position=case_pos, x=0, y=-1000)
    case_geo = mark(case_geo, opened, 200, -1000)

    # --- the fruit: six segments opening out from its bottom like petals
    ball = b.node("GeometryNodeMeshUVSphere", -2200, -2600)
    ball.inputs["Segments"].default_value = 36
    ball.inputs["Rings"].default_value = 18
    b.feed(ball.inputs["Radius"], b.math("MULTIPLY", size, 0.5, x=-2400, y=-2700))
    fx, fy, fz = b.split_xyz(pos, x=-2200, y=-2900)
    wedge = b.math("FLOOR", b.math("MULTIPLY", b.math("ADD", b.math("DIVIDE", b.math("ARCTAN2", fy, fx, x=-2000,
                                                                                     y=-2900), 2.0 * math.pi,
                                                                    x=-1800, y=-2900), 0.5, x=-1600, y=-2900),
                                   6.0, x=-1400, y=-2900), x=-1200, y=-2900)
    fruit = b.set_position(ball.outputs["Mesh"], position=b.combine(fx, fy, b.math("MULTIPLY", fz, 1.12, x=-2000,
                                                                                    y=-3100), x=-1800, y=-3100),
                           x=-1800, y=-2600)
    fruit = split_by(fruit, wedge, -1600, -2600)
    fruit, f_middle = pieces_of(fruit, -800, -2900)
    mx, my, _mz = b.split_xyz(f_middle, x=-200, y=-2900)
    radial = b.vmath("NORMALIZE", b.combine(mx, my, 0.0, x=0, y=-2900), x=200, y=-2900)
    bottom = b.combine(0.0, 0.0, b.math("MULTIPLY", size, -0.56, x=0, y=-3100), x=200, y=-3100)
    petal = b.rotate(pos, bottom, b.vmath("CROSS_PRODUCT", (0.0, 0.0, 1.0), radial, x=400, y=-3000),
                     b.math("MULTIPLY", opened, 1.9, x=400, y=-3150), x=600, y=-3000)
    fruit = mark(b.set_position(fruit, position=petal, x=1400, y=-2600), opened, 1600, -2600)

    # --- the egg: its shell cracks into pieces that fall away
    egg_ball = b.node("GeometryNodeMeshUVSphere", -2200, -4200)
    egg_ball.inputs["Segments"].default_value = 32
    egg_ball.inputs["Rings"].default_value = 20
    egg_ball.inputs["Radius"].default_value = 1.0
    ex, ey, ez = b.split_xyz(pos, x=-2200, y=-4500)
    # (pointier at the top)
    taper = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", b.math("MAXIMUM", ez, 0.0, x=-2000, y=-4700), 0.22,
                                           x=-1800, y=-4700), x=-1600, y=-4700)
    egg = b.set_position(egg_ball.outputs["Mesh"], position=b.combine(
        b.math("MULTIPLY", b.math("MULTIPLY", ex, taper, x=-1600, y=-4400), b.math("MULTIPLY", size, 0.4, x=-1800,
                                                                                    y=-4850), x=-1400, y=-4400),
        b.math("MULTIPLY", b.math("MULTIPLY", ey, taper, x=-1600, y=-4550), b.math("MULTIPLY", size, 0.4, x=-1800,
                                                                                    y=-4950), x=-1400, y=-4550),
        b.math("MULTIPLY", ez, b.math("MULTIPLY", size, 0.55, x=-1800, y=-5050), x=-1400, y=-4700), x=-1200,
        y=-4500), x=-1000, y=-4200)
    crack = b.node("ShaderNodeTexVoronoi", -1000, -4700, voronoi_dimensions="3D", feature="F1")
    b.feed(crack.inputs["Vector"], pos)
    b.feed(crack.inputs["Scale"], b.math("DIVIDE", 3.2, b.math("MAXIMUM", size, 1e-4, x=-1200, y=-4900),
                                         x=-1000, y=-4900))
    cell = b.math("FLOOR", b.math("MULTIPLY", b.split_xyz(crack.outputs["Color"], x=-800, y=-4700)[0], 997.0,
                                  x=-600, y=-4700), x=-400, y=-4700)
    egg = split_by(egg, cell, -800, -4200)
    egg, e_middle = pieces_of(egg, 0, -4500)
    e_rnd = b.white_noise(b.vmath("SCALE", e_middle, scale=3.7, x=600, y=-4700), x=800, y=-4700)[1]
    # each piece from its own moment (from the top down) a little before it opens all the way
    _ex2, _ey2, emz = b.split_xyz(e_middle, x=600, y=-4900)
    own = b.map_range(opened, b.math("MULTIPLY", b.math("SUBTRACT", 0.6, b.math("DIVIDE", emz, b.math(
        "MAXIMUM", size, 1e-4, x=600, y=-5100), x=800, y=-5100), x=1000, y=-5100), 0.5, x=1200, y=-5100), 1.0,
        x=1400, y=-5000)
    e_out = b.vmath("NORMALIZE", e_middle, x=1000, y=-4500)
    e_burst = b.vmath("ADD", b.vmath("SCALE", e_out, scale=b.math("MULTIPLY", own, b.math("MULTIPLY", size, 0.7,
                                                                                         x=1400, y=-4700),
                                                                  x=1600, y=-4650), x=1800, y=-4600),
                      b.combine(0.0, 0.0, b.math("MULTIPLY", b.math("MULTIPLY", own, own, x=1600, y=-4850),
                                                 b.math("MULTIPLY", size, -1.4, x=1600, y=-5000), x=1800, y=-4900),
                                x=2000, y=-4900), x=2200, y=-4700)
    e_spun = b.rotate(pos, e_middle, b.vmath("SUBTRACT", e_rnd, (0.5, 0.5, 0.5), x=1800, y=-5200),
                      b.math("MULTIPLY", own, 3.0, x=1800, y=-5350), x=2000, y=-5200)
    upper = b.compare("GREATER_THAN", emz, b.math("MULTIPLY", size, 0.05, x=2200, y=-5300), x=2400, y=-5300)
    egg = b.set_position(egg, selection=upper, position=b.vmath("ADD", e_spun, e_burst, x=2400, y=-4900),
                         x=2600, y=-4200)
    egg = b.delete(egg, b.boolean("AND", upper, b.compare("GREATER_EQUAL", own, 1.0, x=2600, y=-5400),
                                  x=2800, y=-5400), "POINT", x=2800, y=-4200)
    egg = mark(egg, own, 3000, -4200)

    # --- the rings: on a sunflower in the XY plane, each Size / 2 round, ripples running in them
    count = b.math("MAXIMUM", gi.outputs["Ring Count"], 1.0, x=-2200, y=-6000)
    points = b.node("GeometryNodePoints", -1600, -6000)
    b.feed(points.inputs["Count"], gi.outputs["Ring Count"])
    index = b.node("GeometryNodeInputIndex", -2200, -6200).outputs[0]
    r_k = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Ring Spread"], b.math("SQRT", b.math(
        "DIVIDE", b.math("ADD", index, 0.5, x=-2200, y=-6400), count, x=-2000, y=-6400), x=-1800, y=-6400),
        x=-1600, y=-6400), b.compare("GREATER_THAN", count, 1.5, x=-1800, y=-6550), x=-1400, y=-6450)
    t_k = b.math("MULTIPLY", index, GOLDEN_ANGLE, x=-1800, y=-6700)
    b.feed(points.inputs["Position"], b.combine(b.math("MULTIPLY", r_k, b.math("COSINE", t_k, x=-1600, y=-6700),
                                                       x=-1400, y=-6650),
                                                b.math("MULTIPLY", r_k, b.math("SINE", t_k, x=-1600, y=-6850),
                                                       x=-1400, y=-6800), 0.0, x=-1200, y=-6700))
    ring_r = b.math("MULTIPLY", size, 0.5, x=-1600, y=-7100)
    tubes = []
    for k, (share, thick) in enumerate(((1.0, 0.035), (0.7, 0.018), (0.42, 0.012))):
        circle = b.node("GeometryNodeCurvePrimitiveCircle", -1400, -7200 - 300 * k, mode="RADIUS")
        circle.inputs["Resolution"].default_value = 64
        if k == 0:
            b.feed(circle.inputs["Radius"], ring_r)
        else:  # (the ripples run out from the middle and fade, over and over)
            ripple = b.math("FRACT", b.math("ADD", b.math("MULTIPLY", frame, 0.04, x=-1800, y=-7300 - 300 * k),
                                            share, x=-1600, y=-7300 - 300 * k), x=-1600, y=-7400 - 300 * k)
            b.feed(circle.inputs["Radius"], b.math("MULTIPLY", ring_r, b.math("MAXIMUM", ripple, 0.05, x=-1500,
                                                                              y=-7450 - 300 * k),
                                                   x=-1400, y=-7400 - 300 * k))
        thin = b.node("GeometryNodeSetCurveRadius", -1200, -7200 - 300 * k)
        b.feed(thin.inputs["Curve"], circle.outputs["Curve"])
        b.feed(thin.inputs["Radius"], b.math("MULTIPLY", ring_r, thick, x=-1400, y=-7300 - 300 * k))
        profile = b.node("GeometryNodeCurvePrimitiveCircle", -1200, -7350 - 300 * k, mode="RADIUS")
        profile.inputs["Resolution"].default_value = 6
        profile.inputs["Radius"].default_value = 1.0
        tubes.append(b.curve_to_mesh(thin.outputs["Curve"], profile.outputs["Curve"], x=-1000, y=-7200 - 300 * k))
    ring_mesh = b.join(tubes, x=-800, y=-7200)
    rings = b.node("GeometryNodeInstanceOnPoints", -400, -6000)
    b.feed(rings.inputs["Points"], points.outputs[0])
    b.feed(rings.inputs["Instance"], ring_mesh)
    b.feed(rings.inputs["Scale"], shown)
    ring_geo = b.node("GeometryNodeRealizeInstances", -200, -6000)
    b.feed(ring_geo.inputs["Geometry"], rings.outputs["Instances"])
    ring_geo = mark(ring_geo.outputs["Geometry"], 0.0, 0, -6000)
    ring_set = b.node("GeometryNodeSetMaterial", 200, -6000)
    b.feed(ring_set.inputs["Geometry"], ring_geo)
    b.feed(ring_set.inputs["Material"], gi.outputs["Ring Material"])
    ring_geo = b.switch("GEOMETRY", b.compare("GREATER_THAN", shown, 0.0, x=200, y=-6300), None,
                        ring_set.outputs["Geometry"], x=400, y=-6000)

    # --- (1.50) the magic circle: it opens up from its middle and closes again as the rings do
    circle_grown = b.node("GeometryNodeTransform", 1200, -9000)
    b.feed(circle_grown.inputs["Geometry"], _magic_circle(b, ring_r, frame, b.math(
        "MULTIPLY", size, MAGIC_LINE, x=-1200, y=-9000), gi.outputs["Ring Material"], 0, -11000))
    b.feed(circle_grown.inputs["Scale"], b.combine(shown, shown, 1.0, x=1000, y=-9200))
    circle_geo = b.switch("GEOMETRY", b.compare("GREATER_THAN", shown, 0.0, x=1200, y=-9300), None, mark(
        circle_grown.outputs["Geometry"], 0.0, 1400, -9000), x=1600, y=-9000)

    def is_style(k, yy):
        return b.compare("EQUAL", style, float(k), x=3000, y=yy)

    shell = b.join([b.switch("GEOMETRY", is_style(1, 600), None, case_geo, x=3200, y=600),
                    b.switch("GEOMETRY", is_style(2, 300), None, fruit, x=3200, y=300),
                    b.switch("GEOMETRY", is_style(3, 0), None, egg, x=3200, y=0)], x=3400, y=300)
    # (a shell pops in growing from its middle, lies open, and shrinks away as the rings do, by Until)
    grown = b.node("GeometryNodeTransform", 3600, 300)
    b.feed(grown.inputs["Geometry"], shell)
    b.feed(grown.inputs["Scale"], b.combine(shown, shown, shown, x=3400, y=100))
    shaded = b.node("GeometryNodeSetMaterial", 3800, 300)
    b.feed(shaded.inputs["Geometry"], grown.outputs["Geometry"])
    b.feed(shaded.inputs["Material"], gi.outputs["Material"])
    there = b.compare("GREATER_THAN", shown, 0.0, x=3800, y=600)
    shell = b.switch("GEOMETRY", there, None, shaded.outputs["Geometry"], x=4200, y=300)
    b.feed(go.inputs["Geometry"], b.join([shell, b.switch("GEOMETRY", is_style(4, -300), None, ring_geo, x=4200,
                                                          y=-300),
                                          b.switch("GEOMETRY", is_style(5, -600), None, circle_geo, x=4200, y=-600)],
                                         x=4400, y=0))
    return ng


def ensure_pack_group():
    if not _is_current(PACK_GROUP):
        build_pack_group()
    return bpy.data.node_groups[PACK_GROUP]


def build_growth_group():
    """What grows out from under the skin (growth.py), on the spots' mesh (three points a spot: root, tip, the way it
    bends; moved by the model's armature): each spot grows out of its root towards its tip as the mask's radius goes
    from its At - Lead - Span to At - Lead, a little past and back (as the swell), and is gone once the radius is
    Linger past At (the old model swallowed there). Its shape (GROWTH_KINDS):

    * HORN: a cone curving back; BLADE: a flat blade of bone; SAW: a chainsaw's bar, its teeth running round it;
    * PLATE: a flat triangular plate (Godzilla's dorsal plates), glowing; EYE: an eyeball under a lid that opens;
    * TAIL: a tapering tail swaying from side to side.

    ATTR_GROW on what is drawn: (kind, glow, how far grown); ATTR_GROW_LOCAL: where on its shape."""
    ng = _new_group(GROWTH_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in GROWTH_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -3400, 0)
    go = b.node("NodeGroupOutput", 5200, 0)
    info = b.node("GeometryNodeObjectInfo", -3200, 600, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    radius = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-3000, y=600)
    frame = b.node("GeometryNodeInputSceneTime", -3200, 400).outputs["Frame"]
    geo = gi.outputs["Geometry"]
    pos = b.node("GeometryNodeInputPosition", -3200, 0).outputs[0]
    index = b.node("GeometryNodeInputIndex", -3200, -150).outputs[0]

    def at_index(offset, y):
        n = b.node("GeometryNodeSampleIndex", -2800, y, data_type="FLOAT_VECTOR", domain="POINT")
        b.feed(n.inputs["Geometry"], geo)
        b.feed(_enabled(n.inputs, "Value")[0], pos)
        b.feed(n.inputs["Index"], b.math("ADD", index, float(offset), x=-3000, y=y - 100))
        return _enabled(n.outputs, "Value")[0]

    # (the way each grows and bends, worked out on the spots' mesh as it is numbered before the tips go: kept on the
    # roots, which are numbered afresh after)
    way = b.vmath("NORMALIZE", b.vmath("SUBTRACT", at_index(1, -300), pos, x=-2600, y=-300), x=-2400, y=-300)
    side = b.vmath("NORMALIZE", b.vmath("SUBTRACT", at_index(2, -600), pos, x=-2600, y=-600), x=-2400, y=-600)
    kept = b.store(b.store(geo, ATTR_GROW_WAY, way, "FLOAT_VECTOR", x=-2400, y=200), ATTR_GROW_SIDE, side,
                   "FLOAT_VECTOR", x=-2300, y=200)
    end = b.named_attribute(ATTR_GROW_END, "FLOAT", x=-2800, y=-900)[0]
    roots = b.delete(kept, b.compare("GREATER_THAN", end, 0.5, x=-2600, y=-900), "POINT", x=-2200, y=0)
    way = b.named_attribute(ATTR_GROW_WAY, "FLOAT_VECTOR", x=-2400, y=-400)[0]
    side = b.named_attribute(ATTR_GROW_SIDE, "FLOAT_VECTOR", x=-2400, y=-700)[0]
    kind = b.named_attribute(ATTR_GROW_KIND, "FLOAT", x=-2400, y=-1100)[0]
    size = b.named_attribute(ATTR_GROW_SIZE, "FLOAT", x=-2400, y=-1250)[0]
    at = b.named_attribute(ATTR_GROW_AT, "FLOAT", x=-2400, y=-1400)[0]
    order = b.named_attribute(ATTR_GROW_ORDER, "FLOAT", x=-2400, y=-1550)[0]
    # how far it has grown: over Span of the radius before At - Lead, a little past and back
    full = b.math("SUBTRACT", at, gi.outputs["Lead"], x=-2200, y=-1400)
    g = b.map_range(radius, b.math("SUBTRACT", full, b.math("MAXIMUM", gi.outputs["Span"], 1e-4, x=-2200, y=-1700),
                                   x=-2000, y=-1600), full, x=-1800, y=-1500)
    grown = b.math("MULTIPLY", b.math("MULTIPLY", g, g, x=-1600, y=-1500), b.math(
        "SUBTRACT", 3.0 + 4.0 * SWELL_PAST, b.math("MULTIPLY", g, 2.0 + 4.0 * SWELL_PAST, x=-1800, y=-1700),
        x=-1600, y=-1700), x=-1400, y=-1550)
    # (and back in over Span once the radius is Linger past At: swallowed with the rest of her)
    gone_at = b.math("ADD", at, gi.outputs["Linger"], x=-1600, y=-1800)
    going = b.map_range(radius, b.math("SUBTRACT", gone_at, gi.outputs["Span"], x=-1400, y=-1850), gone_at,
                        x=-1200, y=-1800, smooth=True)
    grown = b.math("MULTIPLY", grown, b.math("SUBTRACT", 1.0, going, x=-1000, y=-1800), x=-1000, y=-1550)
    there = b.boolean("AND", b.boolean("AND", b.compare("GREATER_THAN", radius, 0.0, x=-1600, y=-1900),
                                       b.compare("GREATER_THAN", g, 0.0, x=-1600, y=-2050), x=-1400, y=-1950),
                      b.compare("LESS_THAN", radius, b.math("ADD", at, gi.outputs["Linger"], x=-1600, y=-2200),
                                x=-1400, y=-2150), x=-1200, y=-2000)
    # (the plates glow one after another up the spine, throbbing; the eyes' irises glow once open)
    throb = b.math("MULTIPLY_ADD", b.math("SINE", b.math("SUBTRACT", b.math("MULTIPLY", frame, 0.25, x=-1600, y=-2400),
                                                        b.math("MULTIPLY", order, 0.7, x=-1600, y=-2550), x=-1400,
                                                        y=-2450), x=-1200, y=-2450), 0.3, 0.7, x=-1000, y=-2450)
    glow = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Glow"], g, x=-1000, y=-2250), throb, x=-800, y=-2300)
    roots = b.store(roots, ATTR_GROW, b.combine(kind, glow, grown, x=-800, y=-1100), "FLOAT_VECTOR", x=-1800, y=0)
    rot = b.node("FunctionNodeAlignEulerToVector", -1000, -600, axis="Z")
    b.feed(rot.inputs["Vector"], way)
    rot2 = b.node("FunctionNodeAlignEulerToVector", -800, -600, axis="Y", pivot_axis="Z")
    b.feed(rot2.inputs["Rotation"], rot.outputs["Rotation"])
    b.feed(rot2.inputs["Vector"], side)
    scale = b.math("MULTIPLY", b.math("MULTIPLY", size, gi.outputs["Size"], x=-1000, y=-900), grown, x=-800, y=-900)

    def local(geometry, x, y):
        return b.store(geometry, ATTR_GROW_LOCAL, b.node("GeometryNodeInputPosition", x - 200, y - 150).outputs[0],
                       "FLOAT_VECTOR", x=x, y=y)

    def lifted(geometry, x, y):
        """`geometry` (made about its middle) moved up so that it starts at the origin, length 1 along z."""
        n = b.node("GeometryNodeTransform", x, y)
        b.feed(n.inputs["Geometry"], geometry)
        b.feed(n.inputs["Translation"], (0.0, 0.0, 0.5))
        return n.outputs["Geometry"]

    def bent(geometry, amount, x, y):
        """Curving towards +y (the way it bends) the more the further out along z."""
        p_ = b.node("GeometryNodeInputPosition", x - 400, y - 200).outputs[0]
        _px, _py, pz = b.split_xyz(p_, x=x - 200, y=y - 200)
        return b.set_position(geometry, b.combine(0.0, b.math("MULTIPLY", b.math("MULTIPLY", pz, pz, x=x - 200,
                                                                                 y=y - 350), amount, x=x, y=y - 350),
                                                  0.0, x=x, y=y - 250), x=x + 200, y=y)

    shapes = []
    # horn: a cone curving back
    cone = b.node("GeometryNodeMeshCone", 0, 400)
    cone.inputs["Vertices"].default_value = 16
    cone.inputs["Side Segments"].default_value = 8
    cone.inputs["Radius Top"].default_value = 0.0
    cone.inputs["Radius Bottom"].default_value = 0.16
    cone.inputs["Depth"].default_value = 1.0
    shapes.append(bent(local(lifted(cone.outputs["Mesh"], 200, 400), 400, 400), 0.35, 800, 400))
    # blade: a flat blade of bone
    blade = b.node("GeometryNodeMeshCone", 0, 0)
    blade.inputs["Vertices"].default_value = 4
    blade.inputs["Side Segments"].default_value = 4
    blade.inputs["Radius Top"].default_value = 0.0
    blade.inputs["Radius Bottom"].default_value = 0.2
    blade.inputs["Depth"].default_value = 1.0
    flat = b.node("GeometryNodeTransform", 200, 0)
    b.feed(flat.inputs["Geometry"], blade.outputs["Mesh"])
    b.feed(flat.inputs["Scale"], (0.18, 1.0, 1.0))
    shapes.append(bent(local(lifted(flat.outputs["Geometry"], 400, 0), 600, 0), 0.12, 1000, 0))
    # saw: a bar, teeth running round its edge
    bar = b.node("GeometryNodeMeshCube", 0, -400)
    b.feed(bar.inputs["Size"], (0.07, 0.24, 1.0))
    teeth_at = b.node("GeometryNodeMeshLine", 0, -700, mode="OFFSET")
    teeth_at.inputs["Count"].default_value = 22
    b.feed(teeth_at.inputs["Start Location"], (0.0, 0.0, 0.0))
    b.feed(teeth_at.inputs["Offset"], (0.0, 0.0, 1.0 / 21.0))
    run = b.math("MULTIPLY", b.math("FRACT", b.math("MULTIPLY", frame, 0.5, x=-200, y=-900), x=0, y=-900),
                 1.0 / 21.0, x=200, y=-900)
    teeth_pos = b.node("GeometryNodeInputPosition", 0, -1000).outputs[0]
    _tx, _ty, tz = b.split_xyz(teeth_pos, x=200, y=-1000)
    # (the chain runs out along one edge and back along the other)
    teeth_lines = [b.set_position(teeth_at.outputs["Mesh"], position=b.combine(0.0, 0.0, b.math(
        "FRACT", b.math("ADD", tz, b.math("MULTIPLY", run, sign, x=400, y=-1100 - 100 * k_), x=400,
                        y=-950 - 100 * k_), x=600, y=-950 - 100 * k_), x=800, y=-950 - 100 * k_), x=800,
        y=-700 - 100 * k_) for k_, sign in enumerate((1.0, -1.0))]
    tooth = b.node("GeometryNodeMeshCone", 400, -1200)
    tooth.inputs["Vertices"].default_value = 3
    tooth.inputs["Radius Top"].default_value = 0.0
    tooth.inputs["Radius Bottom"].default_value = 0.03
    tooth.inputs["Depth"].default_value = 0.07
    toothed = []
    for k_, (sign, y_) in enumerate(((1.0, -1400), (-1.0, -1600))):
        put = b.node("GeometryNodeInstanceOnPoints", 1000, y_)
        b.feed(put.inputs["Points"], b.set_position(teeth_lines[k_], (0.0, 0.13 * sign, 0.0), x=900, y=y_))
        b.feed(put.inputs["Instance"], tooth.outputs["Mesh"])
        b.feed(put.inputs["Rotation"], (-sign * 0.5 * math.pi, 0.0, 0.0))
        real = b.node("GeometryNodeRealizeInstances", 1200, y_)
        b.feed(real.inputs["Geometry"], put.outputs["Instances"])
        toothed.append(real.outputs["Geometry"])
    saw = b.join([lifted(bar.outputs["Mesh"], 200, -400)] + toothed, x=1400, y=-400)
    shapes.append(local(saw, 1600, -400))
    # plate: a flat triangle
    plate = b.node("GeometryNodeMeshCone", 0, -1900)
    plate.inputs["Vertices"].default_value = 3
    plate.inputs["Radius Top"].default_value = 0.0
    plate.inputs["Radius Bottom"].default_value = 0.5
    plate.inputs["Depth"].default_value = 1.0
    flat_p = b.node("GeometryNodeTransform", 200, -1900)
    b.feed(flat_p.inputs["Geometry"], plate.outputs["Mesh"])
    b.feed(flat_p.inputs["Scale"], (0.1, 1.0, 1.0))
    shapes.append(bent(local(lifted(flat_p.outputs["Geometry"], 400, -1900), 600, -1900), 0.15, 1000, -1900))
    # eye: an eyeball half in the skin (its front +z) under a lid that opens from the front as it grows (made per
    # instance below: the lid needs the eye's own opening)
    ball = b.node("GeometryNodeMeshUVSphere", 0, -2400)
    ball.inputs["Segments"].default_value = 20
    ball.inputs["Rings"].default_value = 12
    ball.inputs["Radius"].default_value = 0.5
    eyeball = b.node("GeometryNodeTransform", 200, -2400)
    b.feed(eyeball.inputs["Geometry"], ball.outputs["Mesh"])
    b.feed(eyeball.inputs["Translation"], (0.0, 0.0, 0.2))
    shapes.append(local(eyeball.outputs["Geometry"], 400, -2400))
    # tail: a tapering curve swaying from side to side, curling back
    line = b.node("GeometryNodeCurvePrimitiveLine", 0, -2900)
    b.feed(line.inputs["Start"], (0.0, 0.0, 0.0))
    b.feed(line.inputs["End"], (0.0, 0.0, 1.0))
    many = b.node("GeometryNodeResampleCurve", 200, -2900)
    b.feed(many.inputs["Curve"], line.outputs["Curve"])
    many.inputs["Count"].default_value = 24
    t_pos = b.node("GeometryNodeInputPosition", 200, -3100).outputs[0]
    _cx, _cy, cz = b.split_xyz(t_pos, x=400, y=-3100)
    sway = b.math("MULTIPLY", b.math("MULTIPLY", b.math("SINE", b.math("SUBTRACT", b.math(
        "MULTIPLY", cz, 4.0, x=400, y=-3300), b.math("MULTIPLY", frame, 0.12, x=400, y=-3450), x=600, y=-3350),
        x=800, y=-3350), cz, x=1000, y=-3350), 0.22, x=1200, y=-3300)
    swayed = b.set_position(many.outputs["Curve"], position=b.combine(sway, b.math(
        "MULTIPLY", b.math("MULTIPLY", cz, cz, x=800, y=-3600), 0.3, x=1000, y=-3600), cz, x=1400, y=-3400),
        x=1400, y=-2900)
    thick = b.node("GeometryNodeSetCurveRadius", 1600, -2900)
    b.feed(thick.inputs["Curve"], swayed)
    b.feed(thick.inputs["Radius"], b.math("MULTIPLY_ADD", b.math("SUBTRACT", 1.0, cz, x=1400, y=-3700), 0.09, 0.008,
                                          x=1600, y=-3700))
    ring = b.node("GeometryNodeCurvePrimitiveCircle", 1600, -3200, mode="RADIUS")
    ring.inputs["Resolution"].default_value = 10
    ring.inputs["Radius"].default_value = 1.0
    tail = b.curve_to_mesh(thick.outputs["Curve"], ring.outputs["Curve"], x=1800, y=-2900)
    shapes.append(local(tail, 2000, -2900))

    drawn = []
    for k_, shape in enumerate(shapes):
        put = b.node("GeometryNodeInstanceOnPoints", 2600, -500 * k_)
        b.feed(put.inputs["Points"], roots)
        b.feed(put.inputs["Selection"], b.boolean("AND", there, b.compare("EQUAL", kind, float(k_), x=2400,
                                                                          y=-500 * k_ - 150), x=2400, y=-500 * k_))
        b.feed(put.inputs["Instance"], shape)
        b.feed(put.inputs["Rotation"], rot2.outputs["Rotation"])
        b.feed(put.inputs["Scale"], scale)
        real = b.node("GeometryNodeRealizeInstances", 2800, -500 * k_)
        b.feed(real.inputs["Geometry"], put.outputs["Instances"])
        drawn.append(real.outputs["Geometry"])
    # the eyes' lids: a dark shell over each eye, cut away from the front as it opens
    lid_ball = b.node("GeometryNodeMeshUVSphere", 2000, -3800)
    lid_ball.inputs["Segments"].default_value = 20
    lid_ball.inputs["Rings"].default_value = 12
    lid_ball.inputs["Radius"].default_value = 0.56
    lid = b.node("GeometryNodeTransform", 2200, -3800)
    b.feed(lid.inputs["Geometry"], lid_ball.outputs["Mesh"])
    b.feed(lid.inputs["Translation"], (0.0, 0.0, 0.2))
    put = b.node("GeometryNodeInstanceOnPoints", 2600, -3800)
    b.feed(put.inputs["Points"], roots)
    b.feed(put.inputs["Selection"], b.boolean("AND", there, b.compare("EQUAL", kind, 4.0, x=2400, y=-3950),
                                              x=2400, y=-3800))
    b.feed(put.inputs["Instance"], local(lid.outputs["Geometry"], 2400, -3800))
    b.feed(put.inputs["Rotation"], rot2.outputs["Rotation"])
    b.feed(put.inputs["Scale"], scale)
    real = b.node("GeometryNodeRealizeInstances", 2800, -3800)
    b.feed(real.inputs["Geometry"], put.outputs["Instances"])
    lp = b.named_attribute(ATTR_GROW_LOCAL, "FLOAT_VECTOR", x=2800, y=-4100)[0]
    _lx, _ly, lz = b.split_xyz(lp, x=3000, y=-4100)
    opened = b.split_xyz(b.named_attribute(ATTR_GROW, "FLOAT_VECTOR", x=2800, y=-4300)[0], x=3000, y=-4300)[2]
    # (the front of the lid, z over 0.2 + 0.56 (1 - 1.6 opened), is cut away: closed it covers the eye)
    cut = b.compare("GREATER_THAN", lz, b.math("ADD", 0.2, b.math("MULTIPLY", 0.56, b.math(
        "SUBTRACT", 1.0, b.math("MULTIPLY", opened, 1.6, x=3000, y=-4500), x=3200, y=-4500), x=3400, y=-4500),
        x=3600, y=-4450), x=3800, y=-4200)
    lids = b.delete(real.outputs["Geometry"], cut, "POINT", x=4000, y=-3800)
    lids = b.store(lids, ATTR_GROW, b.combine(-1.0, 0.0, 1.0, x=4000, y=-4100), "FLOAT_VECTOR", x=4200, y=-3800)
    drawn.append(lids)
    all_ = b.join(drawn, x=4200, y=0)
    shaded = b.node("GeometryNodeSetMaterial", 4400, 0)
    b.feed(shaded.inputs["Geometry"], all_)
    b.feed(shaded.inputs["Material"], gi.outputs["Material"])
    smooth = b.node("GeometryNodeSetShadeSmooth", 4600, 0)
    b.feed(smooth.inputs[0], shaded.outputs["Geometry"])
    b.feed(go.inputs["Geometry"], smooth.outputs[0])
    return ng


GLASS_GROUP = "MMDDisperse Glass"  # 1.41 (glass.py): the liquid glass lens
GLASS_INPUTS = (
    ("Mask", "NodeSocketObject", None, None, None, None),
    ("U", "NodeSocketVector", (1.0, 0.0, 0.0), None, None, None),
    ("V", "NodeSocketVector", (0.0, 1.0, 0.0), None, None, None),
    ("Half U", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Half V", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Count", "NodeSocketInt", 3, 1, 32, None),
    ("Size", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Voxel", "NodeSocketFloat", 0.1, 1e-4, 1e9, None),
    ("Wave", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
)


def build_glass_group():
    """The liquid glass lens (glass.py), on an object at the world's origin: Count drops on the front's plane (the
    mask's position plus its radius along its own Z axis: a sweep's front), spread across the body (U, Half U), each
    wandering in the plane (and across it, V) and swelling and shrinking at its own pace, Size across at their
    biggest; made a volume and a mesh again, so they melt together where they meet and split again. Only while the
    front is on its way (the radius from 0 to Wave), coming and going smoothly."""
    ng = _new_group(GLASS_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in GLASS_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    m = b.math
    gi = b.node("NodeGroupInput", -2400, 0)
    go = b.node("NodeGroupOutput", 1800, 0)
    info = b.node("GeometryNodeObjectInfo", -2200, 600, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    radius = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-2000, y=600)
    axis = b.node("ShaderNodeVectorRotate", -2000, 400, rotation_type="EULER_XYZ")
    b.feed(axis.inputs["Vector"], (0.0, 0.0, 1.0))
    b.feed(axis.inputs["Rotation"], info.outputs["Rotation"])
    front = b.vmath("ADD", info.outputs["Location"], b.vmath("SCALE", axis.outputs[0], scale=radius, x=-1800, y=400),
                    x=-1600, y=500)
    frame = b.node("GeometryNodeInputSceneTime", -2200, 200).outputs["Frame"]
    line = b.node("GeometryNodeMeshLine", -2000, 0, mode="OFFSET")
    b.feed(line.inputs["Count"], gi.outputs["Count"])
    b.feed(line.inputs["Start Location"], (0.0, 0.0, 0.0))
    b.feed(line.inputs["Offset"], (0.0, 0.0, 0.0))
    index = b.node("GeometryNodeInputIndex", -2000, -300).outputs[0]
    count = m("MAXIMUM", gi.outputs["Count"], 1.0, x=-1800, y=-400)
    across = m("SUBTRACT", m("MULTIPLY", m("DIVIDE", m("ADD", index, 0.5, x=-1800, y=-300), count, x=-1600, y=-300),
                             2.0, x=-1400, y=-300), 1.0, x=-1200, y=-300)  # (-1 .. 1 across the body)
    wander_u = m("MULTIPLY", m("SINE", m("ADD", m("MULTIPLY", frame, 0.061, x=-1600, y=-600),
                                         m("MULTIPLY", index, 2.17, x=-1600, y=-750), x=-1400, y=-650), x=-1200,
                               y=-650), 0.25, x=-1000, y=-650)
    wander_v = m("MULTIPLY", m("SINE", m("ADD", m("MULTIPLY", frame, 0.047, x=-1600, y=-900),
                                         m("MULTIPLY", index, 1.31, x=-1600, y=-1050), x=-1400, y=-950), x=-1200,
                               y=-950), 0.35, x=-1000, y=-950)
    spot_u = b.vmath("SCALE", gi.outputs["U"], scale=m("MULTIPLY", m("ADD", m("MULTIPLY", across, 0.65, x=-1000,
                                                                              y=-300), wander_u, x=-800, y=-400),
                                                       gi.outputs["Half U"], x=-600, y=-400), x=-400, y=-300)
    spot_v = b.vmath("SCALE", gi.outputs["V"], scale=m("MULTIPLY", wander_v, gi.outputs["Half V"], x=-800, y=-900),
                     x=-400, y=-600)
    placed = b.set_position(line.outputs["Mesh"], position=b.vmath("ADD", front, b.vmath("ADD", spot_u, spot_v,
                                                                                          x=-200, y=-400),
                                                                   x=0, y=-300), x=200, y=0)
    pts = b.node("GeometryNodeMeshToPoints", 400, 0, mode="VERTICES")
    b.feed(pts.inputs["Mesh"], placed)
    wave = m("MAXIMUM", gi.outputs["Wave"], 1e-4, x=-1200, y=800)
    on = m("MULTIPLY", b.map_range(radius, 0.0, m("MULTIPLY", wave, 0.12, x=-1000, y=900), x=-800, y=850,
                                   smooth=True),
           m("SUBTRACT", 1.0, b.map_range(radius, m("MULTIPLY", wave, 0.88, x=-1000, y=700), wave, x=-800, y=700,
                                          smooth=True), x=-600, y=700), x=-400, y=800)
    swell = m("MULTIPLY_ADD", m("SINE", m("ADD", m("MULTIPLY", frame, 0.09, x=-600, y=-1300),
                                          m("MULTIPLY", index, 2.9, x=-600, y=-1450), x=-400, y=-1350), x=-200,
                                y=-1350), 0.25, 0.85, x=0, y=-1300)
    size = m("MULTIPLY", m("MULTIPLY", gi.outputs["Size"], swell, x=200, y=-1200), on, x=400, y=-1100)
    sized = b.node("GeometryNodeSetPointRadius", 600, 0)
    b.feed(sized.inputs["Points"], pts.outputs["Points"])
    b.feed(sized.inputs["Radius"], size)
    vol = b.node("GeometryNodePointsToVolume", 800, 0, resolution_mode="VOXEL_SIZE")
    b.feed(vol.inputs["Points"], sized.outputs["Points"])
    b.feed(vol.inputs["Density"], 1.0)
    b.feed(vol.inputs["Voxel Size"], gi.outputs["Voxel"])
    b.feed(vol.inputs["Radius"], b.node("GeometryNodeInputRadius", 600, -200).outputs[0])
    mesh = b.node("GeometryNodeVolumeToMesh", 1000, 0, resolution_mode="GRID")
    b.feed(mesh.inputs["Volume"], vol.outputs["Volume"])
    b.feed(mesh.inputs["Threshold"], 0.3)
    shaded = b.node("GeometryNodeSetMaterial", 1200, 0)
    b.feed(shaded.inputs["Geometry"], mesh.outputs["Mesh"])
    b.feed(shaded.inputs["Material"], gi.outputs["Material"])
    smooth = b.node("GeometryNodeSetShadeSmooth", 1400, 0)
    b.feed(smooth.inputs[0], shaded.outputs["Geometry"])
    shown = b.switch("GEOMETRY", b.compare("GREATER_THAN", on, 0.001, x=1400, y=300), None, smooth.outputs[0],
                     x=1600, y=0)
    b.feed(go.inputs["Geometry"], shown)
    return ng


def ensure_glass_group():
    if not _is_current(GLASS_GROUP):
        build_glass_group()
    return bpy.data.node_groups[GLASS_GROUP]


def ensure_growth_group():
    if not _is_current(GROWTH_GROUP):
        build_growth_group()
    return bpy.data.node_groups[GROWTH_GROUP]


def build_bones_group():
    """The bones (bones.py), on the bones' mesh (chains of points, each moved by its bone): each point forms as the
    mask's radius goes from its At - Lead on over Span, its chain growing from its start to its end (along), and is gone
    once the radius is Linger past At (the flesh over it). A tube along each chain, thicker at a long bone's ends, a
    knob at each joint, a ball for the skull; ATTR_BONE_FRESH on them (1 just formed, for the glow). Also, never drawn,
    all the points where they are now as a point cloud (radius 0): what the new outfit's flesh grows out from."""
    ng = _new_group(BONES_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in BONES_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -2400, 0)
    go = b.node("NodeGroupOutput", 2600, 0)
    info = b.node("GeometryNodeObjectInfo", -2200, 600, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    radius = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-2000, y=600)
    geo = gi.outputs["Geometry"]
    at = b.named_attribute(ATTR_BONE_AT, "FLOAT", x=-2200, y=0)[0]
    along = b.named_attribute(ATTR_BONE_ALONG, "FLOAT", x=-2200, y=-150)[0]
    size = b.named_attribute(ATTR_BONE_SIZE, "FLOAT", x=-2200, y=-300)[0]
    kind = b.named_attribute(ATTR_BONE_KIND, "FLOAT", x=-2200, y=-450)[0]
    span = b.math("MAXIMUM", gi.outputs["Span"], 1e-6, x=-2000, y=-600)
    since = b.math("SUBTRACT", radius, b.math("SUBTRACT", at, gi.outputs["Lead"], x=-2000, y=0), x=-1800, y=0)
    g = b.math("DIVIDE", since, span, x=-1600, y=0, clamp=True)
    # (a chain grows from its start to its end)
    grown = b.math("DIVIDE", b.math("SUBTRACT", b.math("MULTIPLY", g, 1.15, x=-1400, y=0), along, x=-1200, y=0), 0.15,
                   x=-1000, y=0, clamp=True)
    gone = b.math("SUBTRACT", 1.0, b.math("DIVIDE", b.math("SUBTRACT", b.math("SUBTRACT", radius, at, x=-1800, y=-800),
                                                           gi.outputs["Linger"], x=-1600, y=-800), span, x=-1400,
                                          y=-800, clamp=True), x=-1200, y=-800)
    f = b.math("MULTIPLY", b.math("MULTIPLY", grown, gone, x=-800, y=-200),
               b.compare("GREATER_THAN", radius, 0.0, x=-1000, y=-350), x=-700, y=-250)  # (none before it sets off)
    fresh = b.math("SUBTRACT", 1.0, b.math("DIVIDE", since, b.math("MULTIPLY", span, 4.0, x=-1400, y=-1000),
                                           x=-1200, y=-1000, clamp=True), x=-1000, y=-1000)
    geo = b.store(geo, ATTR_BONE_FRESH, fresh, x=-800, y=300)
    # all the points, never drawn: what the flesh grows out from
    cloud = b.node("GeometryNodeMeshToPoints", -600, 1000, mode="VERTICES")
    b.feed(cloud.inputs["Mesh"], gi.outputs["Geometry"])
    cloud.inputs["Radius"].default_value = 0.0
    # thicker at a long bone's ends: 1 + (KNOB - 1) (e^-(along / END)^2 + e^-((1 - along) / END)^2)
    long_bone = b.compare("LESS_THAN", kind, 0.5, x=-1000, y=-1300)
    ends = b.math("ADD", b.math("EXPONENT", b.math("MULTIPLY", b.math("POWER", b.math("DIVIDE", along, BONE_END,
                                                                                      x=-1400, y=-1500), 2.0,
                                                                      x=-1200, y=-1500), -1.0, x=-1000, y=-1500),
                                x=-800, y=-1500),
                 b.math("EXPONENT", b.math("MULTIPLY", b.math("POWER", b.math("DIVIDE", b.math(
                     "SUBTRACT", 1.0, along, x=-1600, y=-1700), BONE_END, x=-1400, y=-1700), 2.0, x=-1200, y=-1700),
                     -1.0, x=-1000, y=-1700), x=-800, y=-1700), x=-600, y=-1600)
    shape = b.switch("FLOAT", long_bone, 1.0, b.math("MULTIPLY_ADD", ends, BONE_KNOB - 1.0, 1.0, x=-400, y=-1600),
                     x=-200, y=-1500)
    r = b.math("MULTIPLY", b.math("MULTIPLY", size, shape, x=0, y=-1400), f, x=200, y=-1300)
    shown = b.compare("GREATER_THAN", f, 0.001, x=-600, y=-300)
    skull = b.compare("GREATER_THAN", b.math("ABSOLUTE", b.math("SUBTRACT", kind, 2.0, x=-800, y=-500), x=-600,
                                             y=-500), 0.5, x=-400, y=-500)  # (true: not the skull)
    chains = b.delete(geo, b.boolean("NOT", b.boolean("AND", shown, skull, x=-200, y=-300), x=0, y=-300), "POINT",
                      x=200, y=200)
    curve = b.node("GeometryNodeMeshToCurve", 400, 200)
    b.feed(curve.inputs["Mesh"], chains)
    width = b.node("GeometryNodeSetCurveRadius", 600, 200)
    b.feed(width.inputs["Curve"], curve.outputs["Curve"])
    b.feed(width.inputs["Radius"], r)
    profile = b.node("GeometryNodeCurvePrimitiveCircle", 600, -100, mode="RADIUS")
    profile.inputs["Resolution"].default_value = 8
    profile.inputs["Radius"].default_value = 1.0
    tubes = b.curve_to_mesh(width.outputs["Curve"], profile.outputs["Curve"], x=800, y=200)
    # a knob at each end of a long bone, a ball for the skull
    end_point = b.boolean("OR", b.compare("LESS_THAN", along, 0.01, x=-400, y=-1900),
                          b.compare("GREATER_THAN", along, 0.99, x=-400, y=-2050), x=-200, y=-1950)
    knob_at = b.boolean("AND", shown, b.boolean("OR", b.boolean("NOT", skull, x=-200, y=-2200),
                                                b.boolean("AND", long_bone, end_point, x=0, y=-2000), x=200, y=-2100),
                        x=400, y=-2000)
    knob_r = b.switch("FLOAT", skull, b.math("MULTIPLY", size, f, x=200, y=-2400),
                      b.math("MULTIPLY", r, 1.05, x=200, y=-2550), x=400, y=-2450)
    dots = b.node("GeometryNodeMeshToPoints", 600, -1800, mode="VERTICES")
    b.feed(dots.inputs["Mesh"], geo)
    b.feed(dots.inputs["Selection"], knob_at)
    ball = b.node("GeometryNodeMeshIcoSphere", 600, -2100)
    ball.inputs["Subdivisions"].default_value = 2
    ball.inputs["Radius"].default_value = 1.0
    on = b.node("GeometryNodeInstanceOnPoints", 800, -1800)
    b.feed(on.inputs["Points"], dots.outputs["Points"])
    b.feed(on.inputs["Instance"], ball.outputs["Mesh"])
    b.feed(on.inputs["Scale"], b.combine(knob_r, knob_r, knob_r, x=600, y=-2400))
    knobs = b.node("GeometryNodeRealizeInstances", 1000, -1800)
    b.feed(knobs.inputs["Geometry"], on.outputs["Instances"])
    drawn = b.join([tubes, knobs.outputs["Geometry"]], x=1200, y=0)
    smooth = b.node("GeometryNodeSetShadeSmooth", 1400, 0)
    b.feed(smooth.inputs[0], drawn)
    shaded = b.node("GeometryNodeSetMaterial", 1600, 0)
    b.feed(shaded.inputs["Geometry"], smooth.outputs["Geometry"])
    b.feed(shaded.inputs["Material"], gi.outputs["Material"])
    b.feed(go.inputs["Geometry"], b.join([shaded.outputs["Geometry"], cloud.outputs["Points"]], x=2000, y=0))
    return ng


def ensure_bones_group():
    if not _is_current(BONES_GROUP):
        build_bones_group()
    return bpy.data.node_groups[BONES_GROUP]


# 1.46 (wings.py): on the wings' mesh three points a wing (its root on her back, a point the way it spreads out, a point
# up), carried by her chest; WING_STYLES by index
WING_STYLES = ("FEATHER", "PETAL", "SEQUIN", "GOLD", "BAT")
ATTR_WING_AT = "mmdd_wing_at"  # on the roots: the mask's radius the edge reaches them at ...
ATTR_WING_END = "mmdd_wing_end"  # ... 0 the root, 1 the way out, 2 up ...
ATTR_WING_SIDE = "mmdd_wing_side"  # ... 1 her left wing, -1 her right
ATTR_WING = "mmdd_wing"  # on what is drawn: x its style, y how far out along the wing (0 .. 1), z the glow
ATTR_WING_LOCAL = "mmdd_wing_local"  # ... where on its feather (x across -0.5 .. 0.5, z along 0 .. 1; -1: the bone)
WINGS_INPUTS = (
    ("Mask", "NodeSocketObject", None, None, None, None),
    ("Lead", "NodeSocketFloat", 0.0, -1e9, 1e9, None),
    ("Span", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Wing Span", "NodeSocketFloat", 1.0, 0.0, 1e9, None),
    ("Wing Chord", "NodeSocketFloat", 0.4, 0.0, 1e9, None),
    ("Feather Width", "NodeSocketFloat", 0.22, 0.0, 10.0, None),
    ("Feathers", "NodeSocketInt", 18, 2, 64, None),
    ("Style", "NodeSocketInt", 0, 0, 4, None),
    ("Fall At", "NodeSocketFloat", 1e9, -1e9, 1e9, None),
    ("Fall Frames", "NodeSocketFloat", 12.0, 0.0, 1e6, None),
    ("Fall Style", "NodeSocketInt", 4, 0, 4, None),
    ("Glow", "NodeSocketFloat", 0.5, 0.0, 1e6, None),
    ("Material", "NodeSocketMaterial", None, None, None, None),
)
WING_FLAP = (0.55, 0.6)  # once open it beats once: up by this much (of the way it spreads), over this many Spans
WING_IDLE = (0.06, 0.12)  # ... then sways a little: this much, this fast (radians a frame)
WING_BEND = 0.14  # its leading edge arches up this share of its span when open


def build_wings_group():
    """Wings (wings.py), on the wings' mesh (three points a wing, carried by her chest): each wing unfolds from lying
    down along her back to spread out and up as the mask's radius goes from its At - Lead over Span, its feathers
    growing out one after another from the root to the tip, beats once, then sways a little. With Fall At (a frame:
    the fallen angel) it folds up again over Fall Frames before that frame and opens again after it in Fall Style
    (black bat wings). A tube along each wing's leading edge, a feather card hanging from it every Feathers-th of its
    span (longer towards the tip, Wing Chord, Feather Width of that across; a bat's: wide webs); ATTR_WING and
    ATTR_WING_LOCAL on them for the material."""
    ng = _new_group(WINGS_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in WINGS_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -3400, 0)
    go = b.node("NodeGroupOutput", 4600, 0)
    info = b.node("GeometryNodeObjectInfo", -3200, 600, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    radius = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-3000, y=600)
    frame = b.node("GeometryNodeInputSceneTime", -3200, 400).outputs["Frame"]
    geo = gi.outputs["Geometry"]
    pos = b.node("GeometryNodeInputPosition", -3200, 0).outputs[0]
    index = b.node("GeometryNodeInputIndex", -3200, -150).outputs[0]

    def at_index(offset, y):
        n = b.node("GeometryNodeSampleIndex", -2800, y, data_type="FLOAT_VECTOR", domain="POINT")
        b.feed(n.inputs["Geometry"], geo)
        b.feed(_enabled(n.inputs, "Value")[0], pos)
        b.feed(n.inputs["Index"], b.math("ADD", index, float(offset), x=-3000, y=y - 100))
        return _enabled(n.outputs, "Value")[0]

    way = b.vmath("NORMALIZE", b.vmath("SUBTRACT", at_index(1, -300), pos, x=-2600, y=-300), x=-2400, y=-300)
    up = b.vmath("NORMALIZE", b.vmath("SUBTRACT", at_index(2, -600), pos, x=-2600, y=-600), x=-2400, y=-600)
    kept = b.store(b.store(b.store(geo, "mmdd_wing_way", way, "FLOAT_VECTOR", x=-2300, y=200), "mmdd_wing_up", up,
                           "FLOAT_VECTOR", x=-2200, y=200), "mmdd_wing_root", pos, "FLOAT_VECTOR", x=-2100, y=200)
    end = b.named_attribute(ATTR_WING_END, "FLOAT", x=-2400, y=-900)[0]
    roots = b.delete(kept, b.compare("GREATER_THAN", end, 0.5, x=-2200, y=-900), "POINT", x=-2000, y=0)
    at = b.named_attribute(ATTR_WING_AT, "FLOAT", x=-2000, y=-1100)[0]
    span = b.math("MAXIMUM", gi.outputs["Span"], 1e-6, x=-2000, y=-1250)
    since = b.math("SUBTRACT", radius, b.math("SUBTRACT", at, gi.outputs["Lead"], x=-1800, y=-1150), x=-1600,
                   y=-1100)
    g = b.math("DIVIDE", since, span, x=-1400, y=-1100, clamp=True)
    there = b.boolean("AND", b.compare("GREATER_THAN", radius, 0.0, x=-1400, y=-1300),
                      b.compare("GREATER_THAN", g, 0.0, x=-1400, y=-1450), x=-1200, y=-1350)
    # (the fallen angel: folding up before Fall At, opening again after it in Fall Style)
    fall_at, fall_n = gi.outputs["Fall At"], b.math("MAXIMUM", gi.outputs["Fall Frames"], 1e-3, x=-1600, y=-1700)
    folding = b.map_range(frame, b.math("SUBTRACT", fall_at, fall_n, x=-1400, y=-1650), fall_at, x=-1200, y=-1650,
                          smooth=True)
    reopening = b.map_range(frame, fall_at, b.math("ADD", fall_at, b.math("MULTIPLY", fall_n, 1.5, x=-1400,
                                                                          y=-1900), x=-1200, y=-1850),
                            x=-1000, y=-1800, smooth=True)
    shut = b.math("MULTIPLY", b.math("MULTIPLY", folding, b.math("SUBTRACT", 1.0, reopening, x=-800, y=-1800),
                                     x=-600, y=-1750), 0.85, x=-400, y=-1750)
    e = b.math("MULTIPLY", b.map_range(g, 0.0, 1.0, x=-1200, y=-1100, smooth=True), b.math(
        "SUBTRACT", 1.0, shut, x=-200, y=-1700), x=0, y=-1200)
    fallen = b.compare("GREATER_EQUAL", frame, fall_at, x=-800, y=-2000)
    style = b.switch("INT", fallen, gi.outputs["Style"], gi.outputs["Fall Style"], x=-600, y=-2000)
    # (once open it beats once, then sways a little)
    beat = b.math("SINE", b.math("MULTIPLY", b.math("DIVIDE", b.math("SUBTRACT", since, span, x=-1400, y=-2300),
                                                    b.math("MULTIPLY", span, WING_FLAP[1], x=-1400, y=-2450),
                                                    x=-1200, y=-2350, clamp=True), math.pi, x=-1000, y=-2350),
                  x=-800, y=-2350)
    flap = b.math("ADD", b.math("MULTIPLY", beat, WING_FLAP[0], x=-600, y=-2350), b.math(
        "MULTIPLY", b.math("SINE", b.math("MULTIPLY", frame, WING_IDLE[1], x=-800, y=-2550), x=-600, y=-2550),
        WING_IDLE[0], x=-400, y=-2550), x=-200, y=-2450)
    roots = b.store(b.store(b.store(roots, "mmdd_wing_e", e, x=-1000, y=200), "mmdd_wing_flap", flap, x=-900,
                            y=200), "mmdd_wing_style", style, x=-800, y=200)
    roots = b.delete(roots, b.boolean("NOT", there, x=-800, y=-100), "POINT", x=-600, y=0)
    # every wing: a line of Feathers points out from its root, each knowing how far out it is (t) and its wing's own
    # values (carried by the instancing)
    line = b.node("GeometryNodeMeshLine", -600, -600, mode="END_POINTS")
    b.feed(line.inputs["Count"], gi.outputs["Feathers"])
    b.feed(line.inputs["Start Location"], (0.0, 0.0, 0.0))
    b.feed(line.inputs["Offset"], (1.0, 0.0, 0.0))  # (in End Points mode the end point)
    t_line = b.store(line.outputs["Mesh"], "mmdd_wing_t", b.split_xyz(b.node(
        "GeometryNodeInputPosition", -600, -800).outputs[0], x=-400, y=-800)[0], x=-200, y=-600)
    put = b.node("GeometryNodeInstanceOnPoints", 0, 0)
    b.feed(put.inputs["Points"], roots)
    b.feed(put.inputs["Instance"], t_line)
    rows = b.node("GeometryNodeRealizeInstances", 200, 0)
    b.feed(rows.inputs["Geometry"], put.outputs["Instances"])
    rows = rows.outputs["Geometry"]

    def attr(name, kind="FLOAT_VECTOR", y=0):
        return b.named_attribute(name, kind, x=200, y=y)[0]

    t = attr("mmdd_wing_t", "FLOAT", -300)
    root_at, w_way, w_up = attr("mmdd_wing_root", y=-450), attr("mmdd_wing_way", y=-600), attr("mmdd_wing_up", y=-750)
    w_e, w_flap = attr("mmdd_wing_e", "FLOAT", -900), attr("mmdd_wing_flap", "FLOAT", -1050)
    w_side = attr(ATTR_WING_SIDE, "FLOAT", -1200)
    w_style = attr("mmdd_wing_style", "INT", -1350)
    back = b.vmath("SCALE", b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", w_up, w_way, x=400, y=-700), x=600,
                                    y=-700), scale=w_side, x=800, y=-700)
    # its leading edge: folded down along her back, open out and up (and up a little more as it beats)
    d_fold = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("ADD", b.vmath("SCALE", w_up, scale=-0.85, x=1000, y=-900),
                                                         b.vmath("SCALE", back, scale=0.45, x=1000, y=-1050),
                                                         x=1200, y=-950),
                                          b.vmath("SCALE", w_way, scale=0.15, x=1000, y=-1200), x=1400, y=-1000),
                     x=1600, y=-1000)
    d_open = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("ADD", b.vmath("SCALE", w_way, scale=0.85, x=1000, y=-1400),
                                                         b.vmath("SCALE", w_up, scale=b.math(
                                                             "ADD", 0.45, w_flap, x=800, y=-1600), x=1000, y=-1550),
                                                         x=1200, y=-1450),
                                          b.vmath("SCALE", back, scale=0.2, x=1000, y=-1700), x=1400, y=-1500),
                     x=1600, y=-1500)
    d = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("SCALE", d_fold, scale=b.math("SUBTRACT", 1.0, w_e, x=1600,
                                                                                  y=-1200), x=1800, y=-1100),
                                     b.vmath("SCALE", d_open, scale=w_e, x=1800, y=-1400), x=2000, y=-1250),
                     x=2200, y=-1250)
    wing_len = gi.outputs["Wing Span"]
    arch = b.math("MULTIPLY", b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY", t, math.pi, x=1800, y=-1900),
                                                        x=2000, y=-1900), WING_BEND, x=2200, y=-1900),
                  b.math("MULTIPLY", wing_len, w_e, x=2200, y=-2050), x=2400, y=-1950)
    base = b.vmath("ADD", b.vmath("ADD", root_at, b.vmath("SCALE", d, scale=b.math("MULTIPLY", wing_len, t, x=2200,
                                                                                    y=-1600), x=2400, y=-1550),
                                  x=2600, y=-1500), b.vmath("SCALE", w_up, scale=arch, x=2600, y=-1900), x=2800,
                   y=-1600)
    rows = b.set_position(rows, position=base, x=2800, y=0)
    # the bone along the leading edge
    edge = b.node("GeometryNodeMeshToCurve", 3000, 400)
    b.feed(edge.inputs["Mesh"], rows)
    thick = b.node("GeometryNodeSetCurveRadius", 3200, 400)
    b.feed(thick.inputs["Curve"], edge.outputs["Curve"])
    b.feed(thick.inputs["Radius"], b.math("MULTIPLY", b.math("MULTIPLY", wing_len, 0.018, x=3000, y=600), b.math(
        "SUBTRACT", 1.0, b.math("MULTIPLY", t, 0.7, x=2800, y=750), x=3000, y=750), x=3200, y=650))
    ring = b.node("GeometryNodeCurvePrimitiveCircle", 3200, 200, mode="RADIUS")
    ring.inputs["Resolution"].default_value = 8
    ring.inputs["Radius"].default_value = 1.0
    bone = b.curve_to_mesh(thick.outputs["Curve"], ring.outputs["Curve"], x=3400, y=400)
    bone = b.store(bone, ATTR_WING_LOCAL, (0.0, 0.0, -1.0), "FLOAT_VECTOR", x=3600, y=400)
    # the feathers: hanging off it the way the wing trails (down along her back folded; down, back and, towards the
    # tip, out when open), longer towards the tip, each growing out once the wing has opened as far as it is out
    tr_fold = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("SCALE", w_up, scale=-1.0, x=1800, y=-2300),
                                           b.vmath("SCALE", back, scale=0.2, x=1800, y=-2450), x=2000, y=-2350),
                      x=2200, y=-2350)
    tr_open = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("ADD", b.vmath("SCALE", w_up, scale=-0.7, x=1800, y=-2600),
                                                          b.vmath("SCALE", back, scale=0.35, x=1800, y=-2750),
                                                          x=2000, y=-2650),
                                           b.vmath("SCALE", w_way, scale=b.math("MULTIPLY", t, 0.7, x=1600, y=-2900),
                                                   x=1800, y=-2900), x=2000, y=-2800), x=2200, y=-2750)
    trail = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("SCALE", tr_fold, scale=b.math("SUBTRACT", 1.0, w_e, x=2200,
                                                                                       y=-2500), x=2400, y=-2400),
                                         b.vmath("SCALE", tr_open, scale=w_e, x=2400, y=-2700), x=2600, y=-2550),
                    x=2800, y=-2550)
    appear = b.map_range(w_e, b.math("MULTIPLY", t, 0.6, x=2400, y=-3000), b.math("ADD", b.math(
        "MULTIPLY", t, 0.6, x=2200, y=-3150), 0.4, x=2400, y=-3150), x=2600, y=-3050, smooth=True)
    bat = b.compare("EQUAL", w_style, 4.0, x=2400, y=-3300)
    long_ = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Wing Chord"], b.math(
        "MULTIPLY_ADD", b.math("POWER", t, 1.5, x=2400, y=-3500), 0.9, 0.55, x=2600, y=-3500), x=2800, y=-3450),
        appear, x=3000, y=-3400)
    wide = b.math("MULTIPLY", long_, b.switch("FLOAT", bat, gi.outputs["Feather Width"], 0.75, x=2800, y=-3650),
                  x=3000, y=-3600)
    rot = b.node("FunctionNodeAlignEulerToVector", 3000, -2600, axis="Z")
    b.feed(rot.inputs["Vector"], trail)
    rot2 = b.node("FunctionNodeAlignEulerToVector", 3200, -2600, axis="X", pivot_axis="Z")
    b.feed(rot2.inputs["Rotation"], rot.outputs["Rotation"])
    b.feed(rot2.inputs["Vector"], d)
    # a feather: a flat diamond along +z, 1 long, 1 across at its widest (x)
    card = b.node("GeometryNodeMeshCone", 2800, -4000)
    card.inputs["Vertices"].default_value = 4
    card.inputs["Side Segments"].default_value = 1
    card.inputs["Radius Top"].default_value = 0.0
    card.inputs["Radius Bottom"].default_value = 0.5
    card.inputs["Depth"].default_value = 1.0
    flat = b.node("GeometryNodeTransform", 3000, -4000)
    b.feed(flat.inputs["Geometry"], card.outputs["Mesh"])
    b.feed(flat.inputs["Translation"], (0.0, 0.0, 0.5))
    b.feed(flat.inputs["Scale"], (1.0, 0.06, 1.0))
    card_geo = b.store(flat.outputs["Geometry"], ATTR_WING_LOCAL, b.node("GeometryNodeInputPosition", 3000, -4200)
                       .outputs[0], "FLOAT_VECTOR", x=3200, y=-4000)
    feathers = b.store(rows, ATTR_WING, b.combine(w_style, t, gi.outputs["Glow"], x=3200, y=-3000), "FLOAT_VECTOR",
                       x=3300, y=-2400)
    hang = b.node("GeometryNodeInstanceOnPoints", 3400, -2600)
    b.feed(hang.inputs["Points"], feathers)
    b.feed(hang.inputs["Selection"], b.compare("GREATER_THAN", appear, 0.001, x=3200, y=-2800))
    b.feed(hang.inputs["Instance"], card_geo)
    b.feed(hang.inputs["Rotation"], rot2.outputs["Rotation"])
    b.feed(hang.inputs["Scale"], b.combine(wide, wide, long_, x=3200, y=-3300))
    real = b.node("GeometryNodeRealizeInstances", 3600, -2600)
    b.feed(real.inputs["Geometry"], hang.outputs["Instances"])
    bone = b.store(bone, ATTR_WING, b.combine(w_style, t, gi.outputs["Glow"], x=3400, y=700), "FLOAT_VECTOR",
                   x=3700, y=400)
    drawn = b.join([real.outputs["Geometry"], bone], x=3800, y=0)
    shaded = b.node("GeometryNodeSetMaterial", 4000, 0)
    b.feed(shaded.inputs["Geometry"], drawn)
    b.feed(shaded.inputs["Material"], gi.outputs["Material"])
    smooth = b.node("GeometryNodeSetShadeSmooth", 4200, 0)
    b.feed(smooth.inputs[0], shaded.outputs["Geometry"])
    b.feed(go.inputs["Geometry"], smooth.outputs[0])
    return ng


def ensure_wings_group():
    if not _is_current(WINGS_GROUP):
        build_wings_group()
    return bpy.data.node_groups[WINGS_GROUP]


def build_belt_group():
    """The belt (belt.py), on its ring of points round her waist (moved by her armature): from Wrap From over Wrap
    Frames it grows out of the buckle both ways round her (as far round as ATTR_BELT x), meeting at her back; a tube
    Thickness thick, the buckle a plate Buckle across; it flashes as it closes (ATTR_BELT_FLASH) and fades out as the
    mask's radius goes on Fade past where the edge reaches each point."""
    ng = _new_group(BELT_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in BELT_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -1800, 0)
    go = b.node("NodeGroupOutput", 1800, 0)
    info = b.node("GeometryNodeObjectInfo", -1600, 600, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Mask"])
    radius = b.vmath("DOT_PRODUCT", info.outputs["Scale"], (1 / 3, 1 / 3, 1 / 3), x=-1400, y=600)
    frame = b.node("GeometryNodeInputSceneTime", -1600, 400).outputs["Frame"]
    n_ = b.math("MAXIMUM", gi.outputs["Wrap Frames"], 1e-3, x=-1400, y=300)
    wrapped = b.map_range(frame, gi.outputs["Wrap From"], b.math("ADD", gi.outputs["Wrap From"], n_, x=-1200, y=350),
                          x=-1000, y=400, smooth=True)
    closed_at = b.math("ADD", gi.outputs["Wrap From"], n_, x=-1200, y=200)
    flash = b.math("SUBTRACT", 1.0, b.map_range(frame, closed_at, b.math("ADD", closed_at, b.math(
        "MULTIPLY", n_, 0.8, x=-1200, y=50), x=-1000, y=100), x=-800, y=150), x=-600, y=150)
    flash = b.math("MULTIPLY", flash, b.compare("GREATER_EQUAL", frame, closed_at, x=-800, y=0), x=-400, y=100)
    round_, at, is_buckle = b.split_xyz(b.named_attribute(ATTR_BELT, "FLOAT_VECTOR", x=-1600, y=-200)[0], x=-1400,
                                        y=-200)
    fade = b.math("SUBTRACT", 1.0, b.map_range(radius, at, b.math("ADD", at, gi.outputs["Fade"], x=-1200, y=-400),
                                               x=-1000, y=-400, smooth=True), x=-800, y=-400)
    shown = b.boolean("AND", b.compare("LESS_EQUAL", round_, wrapped, x=-1000, y=-600),
                      b.compare("GREATER_THAN", b.math("MULTIPLY", wrapped, fade, x=-1000, y=-800), 0.001, x=-800,
                                y=-800), x=-600, y=-650)
    geo = b.store(gi.outputs["Geometry"], ATTR_BELT_FLASH, flash, x=-600, y=200)
    band = b.delete(geo, b.boolean("NOT", shown, x=-400, y=-650), "POINT", x=-200, y=0)
    curve = b.node("GeometryNodeMeshToCurve", 0, 0)
    b.feed(curve.inputs["Mesh"], band)
    thick = b.node("GeometryNodeSetCurveRadius", 200, 0)
    b.feed(thick.inputs["Curve"], curve.outputs["Curve"])
    b.feed(thick.inputs["Radius"], b.math("MULTIPLY", gi.outputs["Thickness"], fade, x=0, y=-200))
    ring = b.node("GeometryNodeCurvePrimitiveCircle", 200, -300, mode="RADIUS")
    ring.inputs["Resolution"].default_value = 6
    ring.inputs["Radius"].default_value = 1.0
    tube = b.curve_to_mesh(thick.outputs["Curve"], ring.outputs["Curve"], x=400, y=0)
    # the buckle: a small plate at the front point, as soon as the belt starts to grow
    points = b.node("GeometryNodeMeshToPoints", 0, -600, mode="VERTICES")
    b.feed(points.inputs["Mesh"], geo)
    b.feed(points.inputs["Selection"], b.boolean("AND", b.compare("GREATER_THAN", is_buckle, 0.5, x=-200, y=-750),
                                                 b.compare("GREATER_THAN", b.math("MULTIPLY", wrapped, fade, x=-400,
                                                                                  y=-900), 0.001, x=-200, y=-900),
                                                 x=0, y=-800))
    plate = b.node("GeometryNodeMeshCube", 0, -1100)
    b.feed(plate.inputs["Size"], (1.0, 0.35, 0.7))
    size = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Buckle"], fade, x=200, y=-1200), b.math(
        "MULTIPLY_ADD", flash, 0.4, 1.0, x=200, y=-1350), x=400, y=-1250)
    put = b.node("GeometryNodeInstanceOnPoints", 400, -600)
    b.feed(put.inputs["Points"], points.outputs["Points"])
    b.feed(put.inputs["Instance"], plate.outputs["Mesh"])
    b.feed(put.inputs["Scale"], b.combine(size, size, size, x=400, y=-1400))
    real = b.node("GeometryNodeRealizeInstances", 600, -600)
    b.feed(real.inputs["Geometry"], put.outputs["Instances"])
    drawn = b.join([tube, real.outputs["Geometry"]], x=800, y=0)
    shaded = b.node("GeometryNodeSetMaterial", 1000, 0)
    b.feed(shaded.inputs["Geometry"], drawn)
    b.feed(shaded.inputs["Material"], gi.outputs["Material"])
    smooth = b.node("GeometryNodeSetShadeSmooth", 1200, 0)
    b.feed(smooth.inputs[0], shaded.outputs["Geometry"])
    b.feed(go.inputs["Geometry"], smooth.outputs[0])
    return ng


def ensure_belt_group():
    if not _is_current(BELT_GROUP):
        build_belt_group()
    return bpy.data.node_groups[BELT_GROUP]


def build_mist_group():
    """The spray's mist (mist.py), in world units (the mist object stands at the origin, unscaled): each point is a
    speck sprayed from a nozzle at its frame (ATTR_T) along ATTR_WAY (world units a frame); at every frame those of the
    last Life frames fly on, slowing and spreading, a soft ball each growing as it goes; ATTR_EDGE how fresh it is."""
    ng = _new_group(MIST_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in MIST_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -1600, 0)
    go = b.node("NodeGroupOutput", 2000, 0)
    frame = b.node("GeometryNodeInputSceneTime", -1600, -300).outputs["Frame"]
    born = b.named_attribute(ATTR_T, "FLOAT", x=-1600, y=-450)[0]
    way = b.named_attribute(ATTR_WAY, "FLOAT_VECTOR", x=-1600, y=-600)[0]
    life = b.math("MAXIMUM", gi.outputs["Life"], 1.0, x=-1400, y=-750)
    age = b.math("SUBTRACT", frame, born, x=-1400, y=-300)
    gone = b.boolean("OR", b.compare("LESS_THAN", age, 0.0, x=-1200, y=-300),
                     b.compare("GREATER_THAN", age, life, x=-1200, y=-450), x=-1000, y=-350)
    alive = b.delete(gi.outputs["Geometry"], gone, "POINT", x=-1000, y=0)
    t = b.math("DIVIDE", age, life, x=-1200, y=-900, clamp=True)
    # it slows as it goes (the distance flown eases off), drifting down a little
    flown = b.math("MULTIPLY", life, b.math("MULTIPLY", t, b.math("SUBTRACT", 1.0, b.math("MULTIPLY", t, 0.5,
                                                                                          x=-1000, y=-1100),
                                                                  x=-800, y=-1100), x=-600, y=-1000), x=-400,
                   y=-1000)
    drift = b.combine(0.0, 0.0, b.math("MULTIPLY", b.math("MULTIPLY", t, t, x=-600, y=-1300),
                                       b.math("MULTIPLY", gi.outputs["Size"], -6.0, x=-600, y=-1450), x=-400,
                                       y=-1350), x=-200, y=-1300)
    moved = b.set_position(alive, b.vmath("ADD", b.vmath("SCALE", way, scale=flown, x=-200, y=-1000), drift,
                                          x=0, y=-1100), x=0, y=0)
    moved = b.store(moved, ATTR_EDGE, b.math("SUBTRACT", 1.0, t, x=0, y=-300), x=200, y=0)
    ball = b.node("GeometryNodeMeshIcoSphere", 200, -500)
    ball.inputs["Subdivisions"].default_value = 1
    b.feed(ball.inputs["Radius"], gi.outputs["Size"])
    specks = b.node("GeometryNodeInstanceOnPoints", 400, 0)
    b.feed(specks.inputs["Points"], moved)
    b.feed(specks.inputs["Instance"], ball.outputs["Mesh"])
    b.feed(specks.inputs["Scale"], b.math("MULTIPLY_ADD", t, 1.6, 0.6, x=200, y=-300))
    real = b.node("GeometryNodeRealizeInstances", 600, 0)
    b.feed(real.inputs["Geometry"], specks.outputs["Instances"])
    shaded = b.node("GeometryNodeSetMaterial", 800, 0)
    b.feed(shaded.inputs["Geometry"], real.outputs["Geometry"])
    b.feed(shaded.inputs["Material"], gi.outputs["Material"])
    b.feed(go.inputs["Geometry"], shaded.outputs["Geometry"])
    return ng


def ensure_mist_group():
    if not _is_current(MIST_GROUP):
        build_mist_group()
    return bpy.data.node_groups[MIST_GROUP]


def build_probe_group(field_group):
    """Modifier used while the launch positions are recorded (leave behind): stores on every vertex the ages
    whose sign change is the moment to record, so Python can tell when it comes. On the old outfit both are the age
    the Base group sees (mask radius minus the noisy distance: a vertex, or on average a chunk, breaks off). On the
    new outfit (Target) the vertex age turns positive when its finale star is born, the piece age (averaged over a
    piece) when the piece takes off to fly in, its lead ahead of the edge.
    With Pieces on it outputs the mesh cut into chunks the way the Base group cuts it instead, every vertex
    and face corner tagged with its original index and every vertex with its chunk."""
    ng = _new_group(PROBE_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in PROBE_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -600, 0)
    go = b.node("NodeGroupOutput", 2600, 0)
    field = _field_node(b, field_group, gi, -300, -200)
    radius = field["Radius"]
    age = b.math("SUBTRACT", radius, _old_distance(b, gi, field, -300, 300), x=0, y=-200)
    # The Target group's timing: star birth (finale_t past the star's own start) and the fly-in lead.
    finale_t = b.math("DIVIDE", b.math("SUBTRACT", radius, gi.outputs["Finale Start"], x=0, y=-500),
                      b.math("MAXIMUM", gi.outputs["Finale Length"], 1e-4, x=0, y=-650), x=200, y=-550)
    span = b.math("ADD", gi.outputs["Finale Start"], gi.outputs["Sweep Width"], x=0, y=-800)
    birth = b.math("MULTIPLY", b.math("DIVIDE", field["Path"], span, x=200, y=-800, clamp=True), SWEEP_SHARE,
                   x=400, y=-800)
    birth = b.switch("FLOAT", gi.outputs["Finale Sweep"], 0.0, birth, x=600, y=-800)
    star_age = b.math("SUBTRACT", finale_t, birth, x=800, y=-600)
    lead = b.math("MINIMUM", gi.outputs["Fly Range"], b.math("MAXIMUM", radius, 0.0, x=0, y=-1000), x=200, y=-1000)
    vertex_age = b.switch("FLOAT", gi.outputs["Target"], age, star_age, x=1000, y=-300)
    piece_age = b.switch("FLOAT", gi.outputs["Target"], age, b.math("ADD", age, lead, x=400, y=-1000),
                         x=1000, y=-500)
    aged = b.store(gi.outputs["Geometry"], ATTR_AGE, vertex_age, x=1200, y=0)
    aged = b.store(aged, ATTR_PIECE_AGE, piece_age, x=1400, y=0)

    index = b.node("GeometryNodeInputIndex", -300, 500).outputs[0]
    tagged = b.store(gi.outputs["Geometry"], ATTR_VERTEX, index, "INT", "POINT", x=0, y=400)
    tagged = b.store(tagged, ATTR_CORNER, index, "INT", "CORNER", x=200, y=400)
    rest, has_rest = b.named_attribute(ATTR_REST, "FLOAT_VECTOR", x=-300, y=900)
    position = b.node("GeometryNodeInputPosition", -300, 750).outputs[0]
    anchor = b.switch("VECTOR", has_rest, position, rest, x=-100, y=850)
    lock = b.named_attribute(ATTR_LOCK, "BOOLEAN", x=-300, y=1050)[0]
    pieces, island = _pieces(b, tagged, anchor, gi.outputs["Piece Size"], lock, 300, 900)[:2]
    pieces = b.store(pieces, ATTR_ISLAND, island, "INT", "POINT", x=2200, y=400)
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", gi.outputs["Pieces"], aged, pieces, x=2400, y=0))
    return ng


def ensure_probe_group():
    ensure_node_groups()
    if not _is_current(PROBE_GROUP):
        build_probe_group(bpy.data.node_groups[FIELD_GROUP])
    return bpy.data.node_groups[PROBE_GROUP]


def _is_current(name):
    ng = bpy.data.node_groups.get(name)
    return ng is not None and ng.get("mmd_disperse_version") == VERSION


MAIN_GROUPS = (FIELD_GROUP, VENOM_GROUP, TARGET_GROUP, BASE_GROUP)


def _cache_file():
    """Where the main groups built by this very code in this Blender are kept for the next file (the user's config
    folder, the extension's own user folder in Blender 4.2+, or MMD_DISPERSE_CACHE's; None without one). Building them
    takes a minute or two: every node and link added makes Blender update all of a tree that has thousands."""
    try:
        folder = os.environ.get("MMD_DISPERSE_CACHE")
        if not folder:
            try:  # Blender 4.2+, installed as an extension: its own folder for user data
                folder = bpy.utils.extension_path_user(__package__, create=True)
            except Exception:  # (an add-on, or before 4.2)
                folder = bpy.utils.user_resource("CONFIG", path="mmd_disperse", create=True)
        os.makedirs(folder, exist_ok=True)
        with open(__file__, "rb") as f:
            digest = hashlib.md5(f.read()).hexdigest()[:12]
    except (OSError, TypeError, ValueError):
        return None
    if not folder:
        return None
    version = bpy.app.version_string.split()[0]
    return os.path.join(folder, "%s%d_%s_%s.blend" % (CACHE_PREFIX, VERSION, version, digest))


def _load_cached(path):
    """Append the main groups from the cache file `path` in the place of any outdated ones (their users moved over to
    them). False when there is no such file or it lacks them."""
    if path is None or not os.path.exists(path):
        return False
    try:
        with bpy.data.libraries.load(path, link=False) as (data_from, data_to):
            if not all(name in data_from.node_groups for name in MAIN_GROUPS):
                return False
            data_to.node_groups = list(MAIN_GROUPS)
    except (OSError, RuntimeError, ValueError):
        return False
    loaded = list(data_to.node_groups)
    if len(loaded) != len(MAIN_GROUPS) or any(ng is None for ng in loaded):
        for ng in loaded:
            if ng is not None and ng.users == 0:
                bpy.data.node_groups.remove(ng)
        return False
    for name, ng in zip(MAIN_GROUPS, loaded):
        old = bpy.data.node_groups.get(name)
        if old is not None and old != ng:
            old.user_remap(ng)
            bpy.data.node_groups.remove(old)
        ng.name = name
        ng.use_fake_user = False
    return all(_is_current(name) for name in MAIN_GROUPS)


def _save_cache(path):
    """Keep the main groups in the cache file `path` (removing the ones other code left there for this Blender)."""
    if path is None:
        return
    try:
        bpy.data.libraries.write(path, {bpy.data.node_groups[name] for name in MAIN_GROUPS}, fake_user=True,
                                 compress=True)
    except (OSError, RuntimeError, TypeError, KeyError):
        return
    folder = os.path.dirname(path)
    mine = "%s%d_%s_" % (CACHE_PREFIX, VERSION, bpy.app.version_string.split()[0])
    for name in os.listdir(folder):
        if name.startswith(CACHE_PREFIX) and os.path.join(folder, name) != path and (
                name.startswith(mine) or not name.startswith("%s%d_" % (CACHE_PREFIX, VERSION))):
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass


def _shipped_cache(path):
    """(1.32) The cache file of the same name shipped with the add-on (its cache folder: made by the same code in the
    same Blender when the package was built), or None: the first build after an upgrade needs not make the groups."""
    if path is None:
        return None
    shipped = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache", os.path.basename(path))
    return shipped if os.path.exists(shipped) else None


def ensure_node_groups():
    """Return (target_group, base_group), (re)building them if missing or outdated (or appending them from the cache
    file, when this code built them before in this Blender, or from the one shipped with the add-on)."""
    if not all(_is_current(name) for name in MAIN_GROUPS):
        path = _cache_file()
        if not _load_cached(path) and not _load_cached(_shipped_cache(path)):
            field = build_field_group()
            venom = build_venom_group()
            build_target_group(field, venom)
            build_base_group(field, venom)
            _save_cache(path)
    return bpy.data.node_groups[TARGET_GROUP], bpy.data.node_groups[BASE_GROUP]


def input_identifiers(ng):
    """Map interface input names to the identifiers used as modifier keys."""
    if not hasattr(ng, "interface"):  # Blender 3.x
        return {sock.name: sock.identifier for sock in ng.inputs}
    return {
        item.name: item.identifier
        for item in ng.interface.items_tree
        if getattr(item, "item_type", "SOCKET") == "SOCKET" and item.in_out == "INPUT"
    }


def build_title_group():
    """The finishing pose's name and stars (finish.py), in the object's own space (it hangs in front of the camera):
    the Text in letters Size high, centred, a letter more of it shown as Reveal goes from 0 to 0.6; under it Stars
    stars (Star Size round) popping in one after another from 0.5 on. The letters carry mmdd_white 1 (the material draws
    them white), the stars 0 (they glow in the object's colour)."""
    ng = _new_group(TITLE_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in TITLE_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -1800, 0)
    go = b.node("NodeGroupOutput", 1800, 0)
    reveal = gi.outputs["Reveal"]
    size, star_size = gi.outputs["Size"], gi.outputs["Star Size"]
    # the letters, one more at a time
    text = b.node("GeometryNodeStringToCurves", -1400, 400)
    text.name = TITLE_TEXT
    for prop, value, socket, item in (("align_x", "CENTER", "Align X", "Center"),
                                      ("align_y", "MIDDLE", "Align Y", "Middle")):
        if hasattr(text, prop):  # (properties before Blender 5.0, menu sockets after)
            setattr(text, prop, value)
        elif text.inputs.get(socket) is not None:
            text.inputs[socket].default_value = item
    b.feed(text.inputs["String"], gi.outputs["Text"])
    b.feed(text.inputs["Size"], size)
    length = b.node("FunctionNodeStringLength", -1400, 700)
    b.feed(length.inputs["String"], gi.outputs["Text"])
    shown = b.math("CEIL", b.math("MULTIPLY", b.math("DIVIDE", reveal, 0.6, x=-1200, y=700, clamp=True),
                                  length.outputs["Length"], x=-1000, y=700), x=-800, y=700)
    index = b.node("GeometryNodeInputIndex", -1000, 550).outputs[0]
    letters = b.delete(text.outputs["Curve Instances"], b.compare("GREATER_EQUAL", index, shown, x=-600, y=550),
                       "INSTANCE", x=-400, y=400)
    real = b.node("GeometryNodeRealizeInstances", -200, 400)
    b.feed(real.inputs["Geometry"], letters)
    fill = b.node("GeometryNodeFillCurve", 0, 400)
    b.feed(fill.inputs["Curve"], real.outputs["Geometry"])
    words = b.store(fill.outputs["Mesh"], "mmdd_white", 1.0, x=200, y=400)
    # the stars, popping in one by one
    star = b.node("GeometryNodeCurveStar", -1400, -300)
    star.inputs["Points"].default_value = 5
    star.inputs["Inner Radius"].default_value = 0.42
    star.inputs["Outer Radius"].default_value = 1.0
    star_fill = b.node("GeometryNodeFillCurve", -1200, -300)
    b.feed(star_fill.inputs["Curve"], star.outputs["Curve"])
    count = gi.outputs["Stars"]
    spacing = b.math("MULTIPLY", star_size, 2.4, x=-1400, y=-700)
    line = b.node("GeometryNodeMeshLine", -1000, -600)
    b.feed(line.inputs["Count"], count)
    first = b.math("MULTIPLY", b.math("MULTIPLY", b.math("SUBTRACT", count, 1.0, x=-1400, y=-850), -0.5, x=-1200,
                                      y=-850), spacing, x=-1100, y=-850)
    b.feed(line.inputs["Start Location"], b.combine(first, b.math("MULTIPLY", size, -1.3, x=-1200, y=-1000), 0.0,
                                                    x=-1000, y=-900))
    b.feed(line.inputs["Offset"], b.combine(spacing, 0.0, 0.0, x=-1200, y=-700))
    at = b.node("GeometryNodeInputIndex", -1000, -1100).outputs[0]
    start = b.math("MULTIPLY_ADD", at, 0.09, 0.5, x=-800, y=-1100)
    pop = b.map_range(reveal, start, b.math("ADD", start, 0.05, x=-600, y=-1200), x=-400, y=-1100, smooth=True)
    swell = b.math("MULTIPLY_ADD", b.math("SINE", b.math("MULTIPLY", pop, math.pi, x=-400, y=-1300), x=-200,
                                          y=-1300), 0.35, 1.0, x=0, y=-1300)
    stars = b.node("GeometryNodeInstanceOnPoints", -200, -600)
    b.feed(stars.inputs["Points"], line.outputs["Mesh"])
    b.feed(stars.inputs["Instance"], star_fill.outputs["Mesh"])
    b.feed(stars.inputs["Scale"], b.math("MULTIPLY", b.math("MULTIPLY", pop, swell, x=0, y=-1100), star_size, x=200,
                                         y=-1100))
    star_real = b.node("GeometryNodeRealizeInstances", 200, -600)
    b.feed(star_real.inputs["Geometry"], stars.outputs["Instances"])
    lit = b.store(star_real.outputs["Geometry"], "mmdd_white", 0.0, x=400, y=-600)
    both = b.join([words, lit], x=800, y=0)
    shaded = b.node("GeometryNodeSetMaterial", 1200, 0)
    b.feed(shaded.inputs["Geometry"], both)
    b.feed(shaded.inputs["Material"], gi.outputs["Material"])
    b.feed(go.inputs["Geometry"], shaded.outputs["Geometry"])
    return ng


def build_tongue_group():
    """The symbiote's tongue (1.29, roar.py), made from nothing every frame in its object's space: a curve out of her
    mouth (+Y) whose heading bends down over her chin more and more towards the tip and sways from side to side and up
    and down (waves running along it), a flat tube round it (Flat: thickness / width) tapering to a round tip, as long
    as it is out: from Start over Out Frames, back in over as many before End (nothing outside that)."""
    ng = _new_group(TONGUE_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in TONGUE_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -2400, 0)
    go = b.node("NodeGroupOutput", 2400, 0)
    frame = b.switch("FLOAT", gi.outputs["Effect Clock"], b.node("GeometryNodeInputSceneTime", -2600, 600).outputs[
        "Frame"], gi.outputs["Effect Time"], x=-2400, y=600)  # (1.30: its own clock)
    out_f = b.math("MAXIMUM", gi.outputs["Out Frames"], 1e-3, x=-2200, y=400)
    out = b.math("MULTIPLY", b.map_range(frame, gi.outputs["Start"], b.math("ADD", gi.outputs["Start"], out_f,
                                                                            x=-2000, y=500), x=-1800, y=500,
                                         smooth=True),
                 b.math("SUBTRACT", 1.0, b.map_range(frame, b.math("SUBTRACT", gi.outputs["End"], out_f, x=-2000,
                                                                    y=300), gi.outputs["End"], x=-1800, y=300,
                                                     smooth=True), x=-1600, y=300), x=-1400, y=400)
    line = b.node("GeometryNodeCurvePrimitiveLine", -2200, -200, mode="POINTS")
    line.inputs["Start"].default_value = (0.0, 0.0, 0.0)
    line.inputs["End"].default_value = (0.0, 1.0, 0.0)
    resample = b.node("GeometryNodeResampleCurve", -2000, -200)
    b.feed(resample.inputs["Curve"], line.outputs["Curve"])
    resample.inputs["Count"].default_value = TONGUE_POINTS
    u = b.node("GeometryNodeSplineParameter", -2000, -500).outputs["Factor"]
    ds = b.math("DIVIDE", b.math("MULTIPLY", gi.outputs["Length"], out, x=-1600, y=-400), float(TONGUE_POINTS - 1),
                x=-1400, y=-400)
    # its heading: out of her mouth (+Y), then hanging down in the world more and more towards the tip (less while it
    # comes out; also when her head tilts back), waves running along it from side to side and up and down
    me = _self_info(b, -1800, -1800)
    down = b.vmath("NORMALIZE", _unrotate(b, me, (0.0, 0.0, -1.0), -1600, -1800), x=-1400, y=-1800)
    hang = b.math("MULTIPLY", b.math("MULTIPLY", b.math("POWER", u, 1.15, x=-1600, y=-700), 0.9, x=-1400, y=-700),
                  b.math("MULTIPLY_ADD", out, 0.6, 0.4, x=-1400, y=-850), x=-1200, y=-750, clamp=True)
    along = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("SCALE", (0.0, 1.0, 0.0), scale=b.math(
        "SUBTRACT", 1.0, hang, x=-1000, y=-700), x=-800, y=-700), b.vmath("SCALE", down, scale=hang, x=-800, y=-850),
        x=-600, y=-750), x=-400, y=-750)
    lift = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", (1.0, 0.0, 0.0), along, x=-400, y=-900), x=-200, y=-900)
    bob = b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY_ADD", u, 5.5, b.math("MULTIPLY", frame, 0.21, x=-1600,
                                                                                    y=-1000), x=-1400, y=-1000),
                                    x=-1200, y=-1000), b.math("MULTIPLY", u, 0.22, x=-1200, y=-1150), x=-1000, y=-1050)
    sway = b.math("MULTIPLY", b.math("SINE", b.math("ADD", b.math("MULTIPLY_ADD", u, 4.0, 1.0, x=-1600, y=-1300),
                                                    b.math("MULTIPLY", frame, 0.15, x=-1600, y=-1450), x=-1400,
                                                    y=-1350), x=-1200, y=-1350),
                  b.math("MULTIPLY", u, 0.35, x=-1200, y=-1500), x=-1000, y=-1400)
    heading = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("ADD", along, b.vmath("SCALE", (1.0, 0.0, 0.0), scale=sway,
                                                                                x=-400, y=-1300), x=-200, y=-1200),
                                           b.vmath("SCALE", lift, scale=bob, x=-200, y=-1050), x=0, y=-1100),
                      x=-100, y=-1100)
    pos = b.accumulate(b.vmath("SCALE", heading, scale=ds, x=0, y=-1100), 0, "FLOAT_VECTOR", x=200, y=-1100,
                       output="Trailing")
    # (1.30) inertia: the tip swings out the way her head moved (Lag), more towards the tip, as far as it is out
    pos = b.vmath("ADD", pos, b.vmath("SCALE", gi.outputs["Lag"], scale=b.math(
        "MULTIPLY", b.math("POWER", u, 1.5, x=200, y=-1300), out, x=300, y=-1300), x=300, y=-1200), x=350, y=-1100)
    shaped = b.set_position(resample.outputs["Curve"], position=pos, x=400, y=-200)
    # a round tip, as thick as it is out
    radius = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Width"], b.math("MULTIPLY", out, 3.0, x=200, y=-1500,
                                                                               clamp=True), x=400, y=-1500),
                    b.math("SQRT", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("POWER", u, 4.0, x=0, y=-1700),
                                                            x=200, y=-1700), 0.0004, x=400, y=-1700), x=600, y=-1700),
                    x=800, y=-1600)
    sized = b.node("GeometryNodeSetCurveRadius", 600, -200)
    b.feed(sized.inputs["Curve"], shaped)
    b.feed(sized.inputs["Radius"], radius)
    # flat side to side: tilt the curve so the profile's wide side lies along +X (its normal's side of it)
    normal = b.node("GeometryNodeInputNormal", 600, -500).outputs[0]
    tangent = b.node("GeometryNodeInputTangent", 600, -650).outputs[0]
    binormal = b.vmath("CROSS_PRODUCT", tangent, normal, x=800, y=-600)
    tilt = b.math("ARCTAN2", b.vmath("DOT_PRODUCT", (1.0, 0.0, 0.0), binormal, x=1000, y=-650),
                  b.vmath("DOT_PRODUCT", (1.0, 0.0, 0.0), normal, x=1000, y=-500), x=1200, y=-550)
    tilted = b.node("GeometryNodeSetCurveTilt", 1000, -200)
    b.feed(tilted.inputs["Curve"], sized.outputs["Curve"])
    b.feed(tilted.inputs["Tilt"], tilt)
    circle = b.node("GeometryNodeCurvePrimitiveCircle", 1000, -900, mode="RADIUS")
    circle.inputs["Resolution"].default_value = 14
    circle.inputs["Radius"].default_value = 1.0
    flat = b.node("GeometryNodeTransform", 1200, -900)
    b.feed(flat.inputs["Geometry"], circle.outputs["Curve"])
    b.feed(flat.inputs["Scale"], b.combine(1.0, gi.outputs["Flat"], 1.0, x=1000, y=-1100))
    # (1.33) its material's coordinates: along it (mmdd_tongue_u) and round it (mmdd_tongue_v, from its profile)
    along_it = b.store(tilted.outputs["Curve"], "mmdd_tongue_u", u, x=1200, y=-100)
    ring = b.store(flat.outputs["Geometry"], "mmdd_tongue_v", b.node("GeometryNodeSplineParameter", 1200, -1100)
                   .outputs["Factor"], x=1300, y=-1000)
    tube_node = b.curve_to_mesh(along_it, ring, x=1400, y=-200)
    caps = tube_node.node.inputs.get("Fill Caps")
    if caps is not None:
        caps.default_value = True
    smooth = b.node("GeometryNodeSetShadeSmooth", 1600, -200)
    b.feed(smooth.inputs["Geometry"], tube_node)
    mat = b.node("GeometryNodeSetMaterial", 1800, -200)
    b.feed(mat.inputs["Geometry"], smooth.outputs["Geometry"])
    b.feed(mat.inputs["Material"], gi.outputs["Material"])
    drool = _tongue_drool(b, gi, frame, out, out_f, shaped, down, 1800, -2600)
    whole = b.join([mat.outputs["Geometry"], drool], x=2000, y=-300)
    shown = b.switch("GEOMETRY", b.compare("GREATER_THAN", out, 0.01, x=1800, y=200), None, whole, x=2100, y=0)
    b.feed(go.inputs["Geometry"], shown)
    return ng


def _tongue_drool(b, gi, frame, out, out_f, tongue, down, x, y):
    """(1.33) Drool off the tongue's tip (the curve `tongue`'s last point) once it is all the way out: a strand of
    slime hanging from it the world's way `down` (its object's space), growing longer and thinner over TONGUE_DROOL[0]
    frames, a drop swelling at its end that lets go and falls (DROOL_FALL) as the next one starts; its own material
    (Drool Material). Nothing before the tongue is out (`out` 1 at full length)."""
    index = b.node("GeometryNodeInputIndex", x - 600, y + 200).outputs[0]
    stat = b.node("GeometryNodeAttributeStatistic", x - 400, y + 200, data_type="FLOAT_VECTOR", domain="POINT")
    b.feed(stat.inputs["Geometry"], tongue)
    b.feed(stat.inputs["Selection"], b.compare("GREATER_THAN", index, TONGUE_POINTS - 1.5, x=x - 600, y=y + 50))
    b.feed(_enabled(stat.inputs, "Attribute")[0], b.node("GeometryNodeInputPosition", x - 600, y - 100).outputs[0])
    tip = _enabled(stat.outputs, "Mean")[0]
    length = gi.outputs["Length"]
    since = b.math("SUBTRACT", frame, b.math("ADD", gi.outputs["Start"], out_f, x=x - 600, y=y - 250), x=x - 400,
                   y=y - 250)
    cycle = b.math("DIVIDE", since, TONGUE_DROOL[0], x=x - 200, y=y - 250)
    phase = b.math("FRACT", cycle, x=x, y=y - 250)
    count = b.math("FLOOR", cycle, x=x, y=y - 400)

    def longest(n, yy):  # (the strand's full length in its while `n`: give or take a quarter)
        rnd = b.white_noise(b.combine(n, 7.0, 0.0, x=x + 200, y=yy), x=x + 400, y=yy)[0]
        return b.math("MULTIPLY", length, b.math("MULTIPLY_ADD", rnd, 0.5 * TONGUE_DROOL[2], 0.75 * TONGUE_DROOL[2],
                                                 x=x + 600, y=yy), x=x + 800, y=yy)

    grow = b.math("POWER", phase, 1.7, x=x + 200, y=y - 250)
    least = b.math("MULTIPLY", length, TONGUE_DROOL[1], x=x + 200, y=y - 550)
    reach = b.math("MULTIPLY_ADD", b.math("SUBTRACT", longest(count, y - 700), least, x=x + 1000, y=y - 600), grow,
                   least, x=x + 1200, y=y - 550)
    line = b.node("GeometryNodeCurvePrimitiveLine", x + 1400, y, mode="POINTS")
    b.feed(line.inputs["Start"], tip)
    b.feed(line.inputs["End"], b.vmath("ADD", tip, b.vmath("SCALE", down, scale=reach, x=x + 1300, y=y - 200),
                                       x=x + 1400, y=y - 200))
    res = b.node("GeometryNodeResampleCurve", x + 1600, y)
    b.feed(res.inputs["Curve"], line.outputs["Curve"])
    res.inputs["Count"].default_value = 12
    w = b.node("GeometryNodeSplineParameter", x + 1400, y - 400).outputs["Factor"]
    w2 = b.math("MULTIPLY", w, w, x=x + 1600, y=y - 400)
    swing = b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY_ADD", frame, 0.21, 1.7, x=x + 1400, y=y - 550),
                                      x=x + 1600, y=y - 550), b.math("MULTIPLY", reach, 0.16, x=x + 1600, y=y - 700),
                   x=x + 1800, y=y - 600)
    swung = b.set_position(res.outputs["Curve"], offset=b.vmath("SCALE", (1.0, 0.0, 0.0), scale=b.math(
        "MULTIPLY", swing, w2, x=x + 1800, y=y - 450), x=x + 2000, y=y - 450), x=x + 1800, y=y)
    # thinner as it stretches, most in its middle; wider where it leaves the tongue; a swelling drop at its end
    thin = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", b.math("MULTIPLY", grow, 0.55, x=x + 1600, y=y - 900), b.math(
        "POWER", b.math("SINE", b.math("MULTIPLY", w, math.pi, x=x + 1400, y=y - 1000), x=x + 1600, y=y - 1000), 0.8,
        x=x + 1800, y=y - 1000), x=x + 2000, y=y - 950), x=x + 2200, y=y - 950)
    w8 = b.math("MULTIPLY", b.math("MULTIPLY", w2, w2, x=x + 1800, y=y - 1150), b.math("MULTIPLY", w2, w2, x=x + 1800,
                                                                                       y=y - 1250), x=x + 2000,
                y=y - 1200)
    rounded = b.math("SQRT", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, w8, x=x + 2200, y=y - 1200), 0.0004, x=x + 2400,
                                    y=y - 1200), x=x + 2600, y=y - 1200)
    off = b.math("DIVIDE", b.math("SUBTRACT", w, 0.9, x=x + 1800, y=y - 1350), 0.08, x=x + 2000, y=y - 1350)
    bulb = b.math("MULTIPLY_ADD", b.math("MULTIPLY", b.math("EXPONENT", b.math("MULTIPLY", b.math(
        "MULTIPLY", off, off, x=x + 2200, y=y - 1350), -1.0, x=x + 2400, y=y - 1350), x=x + 2600, y=y - 1350),
        b.math("MULTIPLY_ADD", grow, 0.6, 0.4, x=x + 2600, y=y - 1500), x=x + 2800, y=y - 1400), 1.6, 1.0, x=x + 3000,
        y=y - 1400)
    root = b.math("MULTIPLY_ADD", b.math("POWER", b.math("SUBTRACT", 1.0, w, x=x + 2200, y=y - 1650), 6.0, x=x + 2400,
                                         y=y - 1650), 0.9, 1.0, x=x + 2600, y=y - 1650)
    thick = b.math("MULTIPLY", gi.outputs["Width"], TONGUE_DROOL[3], x=x + 2200, y=y - 800)
    radius = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", thick, thin, x=x + 2400, y=y - 900), rounded,
                                       x=x + 2800, y=y - 1000), b.math("MULTIPLY", bulb, root, x=x + 3000, y=y - 1550),
                    x=x + 3200, y=y - 1000)
    sized = b.node("GeometryNodeSetCurveRadius", x + 2200, y)
    b.feed(sized.inputs["Curve"], swung)
    b.feed(sized.inputs["Radius"], radius)
    circle = b.node("GeometryNodeCurvePrimitiveCircle", x + 2200, y - 300, mode="RADIUS")
    circle.inputs["Resolution"].default_value = 6
    circle.inputs["Radius"].default_value = 1.0
    strand = b.curve_to_mesh(sized.outputs["Curve"], circle.outputs["Curve"], x=x + 2400, y=y)
    caps = strand.node.inputs.get("Fill Caps")
    if caps is not None:
        caps.default_value = True
    # the drop of the while before, falling (stretched the way it falls)
    fall = b.math("MULTIPLY", b.math("MULTIPLY", length, DROOL_FALL[1], x=x + 1400, y=y - 1900), b.math(
        "MULTIPLY", phase, phase, x=x + 1400, y=y - 2050), x=x + 1600, y=y - 1950)
    gone = b.math("ADD", longest(b.math("SUBTRACT", count, 1.0, x=x, y=y - 2200), y - 2200), fall, x=x + 1800,
                  y=y - 2000)
    drop_at = b.vmath("ADD", tip, b.vmath("SCALE", down, scale=gone, x=x + 2000, y=y - 2000), x=x + 2200, y=y - 2000)
    ball = b.node("GeometryNodeMeshIcoSphere", x + 2000, y - 2300)
    ball.inputs["Subdivisions"].default_value = 2
    ball.inputs["Radius"].default_value = 1.0
    size = b.math("MULTIPLY", b.math("MULTIPLY", thick, 2.2, x=x + 2000, y=y - 2500), b.math("SQRT", b.math(
        "MAXIMUM", b.math("SUBTRACT", 1.0, b.math("DIVIDE", phase, DROOL_FALL[0], x=x + 1800, y=y - 2650), x=x + 2000,
                          y=y - 2650), 0.0, x=x + 2200, y=y - 2650), x=x + 2400, y=y - 2650), x=x + 2600, y=y - 2550)
    turn = b.node("FunctionNodeAlignEulerToVector", x + 2200, y - 2800, axis="Z")
    b.feed(turn.inputs["Vector"], down)
    drop = b.node("GeometryNodeTransform", x + 2600, y - 2300)
    b.feed(drop.inputs["Geometry"], ball.outputs["Mesh"])
    b.feed(drop.inputs["Translation"], drop_at)
    b.feed(drop.inputs["Rotation"], turn.outputs["Rotation"])
    b.feed(drop.inputs["Scale"], b.combine(size, size, b.math("MULTIPLY", size, 1.4, x=x + 2600, y=y - 2700),
                                           x=x + 2800, y=y - 2600))
    falling = b.boolean("AND", b.compare("LESS_THAN", phase, DROOL_FALL[0], x=x + 2600, y=y - 2900),
                        b.compare("GREATER_THAN", count, 0.5, x=x + 2600, y=y - 3050), x=x + 2800, y=y - 2950)
    dropped = b.switch("GEOMETRY", falling, None, drop.outputs["Geometry"], x=x + 3000, y=y - 2300)
    smooth = b.node("GeometryNodeSetShadeSmooth", x + 3200, y)
    b.feed(smooth.inputs["Geometry"], b.join([strand, dropped], x=x + 3000, y=y))
    mat = b.node("GeometryNodeSetMaterial", x + 3400, y)
    b.feed(mat.inputs["Geometry"], smooth.outputs["Geometry"])
    b.feed(mat.inputs["Material"], gi.outputs["Drool Material"])
    drooling = b.boolean("AND", b.boolean("AND", b.compare("GREATER_THAN", since, 0.0, x=x + 3200, y=y + 200),
                                          b.compare("GREATER_THAN", out, 0.6, x=x + 3200, y=y + 350), x=x + 3400,
                                          y=y + 250), gi.outputs["Drool"], x=x + 3500, y=y + 300)
    return b.switch("GEOMETRY", drooling, None, mat.outputs["Geometry"], x=x + 3600, y=y)


def ensure_tongue_group():
    if not _is_current(TONGUE_GROUP):
        build_tongue_group()
    return bpy.data.node_groups[TONGUE_GROUP]


def build_slime_group():
    """Strands of slime between the symbiote's jaws while it roars (1.31, roar.py), from its object's mesh: each strand
    two halves of points at its middle on her face (their position), mmdd_upper 1 on the half off the upper teeth, 0 the
    lower, mmdd_w 0 at its teeth .. 1 at the middle; mmdd_gap how far the jaws part there (half, wide open), mmdd_teeth
    how far into that its roots are (up the teeth), mmdd_thick its radius there, mmdd_snap the frame it snaps (its halves
    then pull back in Pull Frames: a drop hanging off the upper teeth, a stub on the lower; 1.50: the drop lets go a
    little later and falls), mmdd_seed. The jaws part
    as the face's Mouth Open (Start over Open Frames, shut over Close Frames by End) along Up; stretched, a strand is
    thinner, most in its middle, bows out a little (Out) and sways. Nothing while the jaws are shut (but a drop still
    falling)."""
    ng = _new_group(SLIME_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in SLIME_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -2800, 0)
    go = b.node("NodeGroupOutput", 2400, 0)
    frame = b.switch("FLOAT", gi.outputs["Effect Clock"], b.node("GeometryNodeInputSceneTime", -2800, 700).outputs[
        "Frame"], gi.outputs["Effect Time"], x=-2600, y=700)
    opened = b.map_range(frame, gi.outputs["Start"], b.math("ADD", gi.outputs["Start"], b.math(
        "MAXIMUM", gi.outputs["Open Frames"], 1e-3, x=-2600, y=500), x=-2400, y=500), x=-2200, y=550, smooth=True)
    closed = b.map_range(frame, b.math("SUBTRACT", gi.outputs["End"], b.math(
        "MAXIMUM", gi.outputs["Close Frames"], 1e-3, x=-2600, y=350), x=-2400, y=350), gi.outputs["End"], x=-2200,
        y=400, smooth=True)
    jaws = b.math("MULTIPLY", opened, b.math("SUBTRACT", 1.0, closed, x=-2000, y=400), x=-1800, y=450)
    curve = b.node("GeometryNodeMeshToCurve", -2400, 0)
    b.feed(curve.inputs["Mesh"], gi.outputs["Geometry"])
    w, upper, gap, teeth, snap, seed, thick = (b.named_attribute(name, "FLOAT", x=-2400, y=-300 - 150 * i)[0]
                                               for i, name in enumerate(("mmdd_w", "mmdd_upper", "mmdd_gap",
                                                                         "mmdd_teeth", "mmdd_snap", "mmdd_seed",
                                                                         "mmdd_thick")))
    up = gi.outputs["Up"]
    # the jaws apart there past the teeth (half of it): the strand is twice that long
    half = b.math("MAXIMUM", b.math("SUBTRACT", b.math("MULTIPLY", jaws, gap, x=-2000, y=-600), teeth, x=-1800,
                                    y=-650), 0.0, x=-1600, y=-650)
    length = b.math("MULTIPLY", half, 2.0, x=-1400, y=-650)
    sign = b.math("MULTIPLY_ADD", upper, 2.0, -1.0, x=-2000, y=-450)  # (+1 off the upper teeth, -1 the lower)
    # (1.33: the middle of the open mouth lower by Jaw Drop of how far the jaws part there)
    dropped = b.math("MULTIPLY", b.math("MULTIPLY", jaws, gap, x=-1800, y=-500), gi.outputs["Jaw Drop"], x=-1600,
                     y=-500)
    anchor = b.vmath("ADD", b.node("GeometryNodeInputPosition", -1600, -200).outputs[0], b.vmath(
        "SCALE", up, scale=b.math("SUBTRACT", b.math("MULTIPLY", sign, half, x=-1400, y=-450), dropped, x=-1300,
                                  y=-450), x=-1200, y=-400), x=-1000, y=-300)
    # (1.33) on a curved face (the mask splitting across it) the roots sit back by mmdd_recede times how far out they
    # are, squared; the strand runs from there to its middle in front
    recede = b.named_attribute("mmdd_recede", "FLOAT", x=-2400, y=-1400)[0]
    anchor = b.vmath("SUBTRACT", anchor, b.vmath("SCALE", gi.outputs["Out"], scale=b.math(
        "MULTIPLY", b.math("MULTIPLY", recede, half, x=-1400, y=-150), half, x=-1200, y=-150), x=-1000, y=-150),
        x=-900, y=-250)
    # snapped: its halves pull back to their teeth
    pull = b.math("MAXIMUM", gi.outputs["Pull Frames"], 1e-3, x=-2000, y=-1350)
    pulled = b.map_range(frame, snap, b.math("ADD", snap, pull, x=-1800, y=-1300), x=-1600, y=-1250, smooth=True)
    # (1.33) mmdd_short 1 (across the splitting mask): both halves pull back almost all the way, no hanging drop
    short = b.named_attribute("mmdd_short", "FLOAT", x=-2400, y=-1550)[0]
    # (1.50) the drop hanging off the upper teeth lets go a little later: what is left of that half pulls in after it
    let_go = b.math("MULTIPLY_ADD", b.math("MULTIPLY_ADD", seed, SLIME_FALL[1] - SLIME_FALL[0], SLIME_FALL[0] + 1.0,
                                           x=-2200, y=-1750), pull, snap, x=-2000, y=-1750)
    hangs = b.math("MULTIPLY", upper, b.math("SUBTRACT", 1.0, short, x=-2200, y=-1900), x=-2000, y=-1900)
    dropped_off = b.math("MULTIPLY", b.map_range(frame, let_go, b.math("MULTIPLY_ADD", pull, 0.6, let_go, x=-1800,
                                                                      y=-1850), x=-1600, y=-1750, smooth=True), hangs,
                         x=-1400, y=-1800)
    keep = b.math("MULTIPLY_ADD", b.math("MULTIPLY", upper, b.math("SUBTRACT", 1.0, dropped_off, x=-1200, y=-1700),
                                         x=-1700, y=-1400), SLIME_KEEP[0] - SLIME_KEEP[1], SLIME_KEEP[1], x=-1600,
                  y=-1450)
    keep = b.math("MULTIPLY", keep, b.math("MULTIPLY_ADD", short, -SLIME_SHORT, 1.0, x=-1800, y=-1550), x=-1700,
                  y=-1500)
    reach = b.math("MULTIPLY", length, b.math("MULTIPLY_ADD", pulled, b.math("SUBTRACT", keep, 0.5, x=-1400, y=-1450),
                                              0.5, x=-1200, y=-1400), x=-1000, y=-1350)
    along = b.vmath("SCALE", up, scale=b.math("MULTIPLY", b.math("MULTIPLY", sign, -1.0, x=-1000, y=-1500), b.math(
        "MULTIPLY", w, reach, x=-800, y=-1400), x=-600, y=-1450), x=-400, y=-1400)
    along = b.vmath("ADD", along, b.vmath("SCALE", gi.outputs["Out"], scale=b.math("MULTIPLY", b.math(
        "MULTIPLY", recede, half, x=-800, y=-1550), b.math("MULTIPLY", w, reach, x=-800, y=-1650), x=-600, y=-1600),
        x=-400, y=-1550), x=-300, y=-1450)
    # stretched it bows out a little and sways, most in its middle; a snapped drop swings at its end
    neck = b.math("SINE", b.math("MULTIPLY", w, math.pi / 2.0, x=-1400, y=-1650), x=-1200, y=-1650)
    loose = b.math("MULTIPLY", neck, b.math("SUBTRACT", 1.0, pulled, x=-1200, y=-1800), x=-1000, y=-1750)
    bow = b.math("MULTIPLY", b.math("MULTIPLY", length, b.math("MULTIPLY_ADD", seed, 0.07, 0.06, x=-1000, y=-1900),
                                    x=-800, y=-1850), loose, x=-600, y=-1850)
    swing = b.math("SINE", b.math("MULTIPLY_ADD", frame, 0.45, b.math("MULTIPLY", seed, 6.283, x=-1200, y=-2050),
                                  x=-1000, y=-2050), x=-800, y=-2050)
    dangle = b.math("ADD", loose, b.math("MULTIPLY", b.math("MULTIPLY", pulled, w, x=-1000, y=-2200), 0.6, x=-800,
                                         y=-2200), x=-600, y=-2150)
    sway = b.math("MULTIPLY", b.math("MULTIPLY", length, 0.07, x=-600, y=-2000), b.math("MULTIPLY", swing, dangle,
                                                                                         x=-400, y=-2100),
                  x=-200, y=-2050)
    side = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", up, gi.outputs["Out"], x=-400, y=-2300), x=-200, y=-2300)
    pos = b.vmath("ADD", b.vmath("ADD", anchor, along, x=-200, y=-800), b.vmath("ADD", b.vmath(
        "SCALE", gi.outputs["Out"], scale=bow, x=-200, y=-1900), b.vmath("SCALE", side, scale=sway, x=0, y=-2150),
        x=200, y=-2000), x=400, y=-900)
    # (1.33) a strand across (the mask splitting) sags in the world, mmdd_sag of its length at its middle
    sag = b.named_attribute("mmdd_sag", "FLOAT", x=-400, y=-2450)[0]
    down = _unrotate(b, _self_info(b, -600, -2600), (0.0, 0.0, -1.0), -400, -2600)
    pos = b.vmath("ADD", pos, b.vmath("SCALE", b.vmath("NORMALIZE", down, x=-200, y=-2600), scale=b.math(
        "MULTIPLY", b.math("MULTIPLY", sag, length, x=0, y=-2450), loose, x=200, y=-2450), x=200, y=-2600), x=500,
        y=-1000)
    shaped = b.set_position(curve.outputs["Curve"], position=pos, x=600, y=0)
    # thinner the more it stretches, fast away from the teeth and most in its middle, beads of slime along it
    stretched = b.math("MAXIMUM", b.math("SQRT", b.math("MINIMUM", b.math("DIVIDE", b.math(
        "MULTIPLY", thick, SLIME_REST, x=-400, y=-2500), b.math("MAXIMUM", length, 1e-6, x=-400, y=-2650), x=-200,
        y=-2550), 1.0, x=0, y=-2550), x=200, y=-2550), SLIME_THINNEST, x=400, y=-2550)
    thin = b.math("MULTIPLY_ADD", b.math("SUBTRACT", 1.0, stretched, x=600, y=-2650), pulled, stretched, x=800,
                  y=-2600)
    held = b.math("SUBTRACT", 1.0, pulled, x=400, y=-2750)
    necked = b.math("MULTIPLY_ADD", b.math("MULTIPLY", b.math("POWER", neck, 0.6, x=400, y=-2850), held, x=600,
                                           y=-2850), -SLIME_NECK, 1.0, x=800, y=-2800)
    bead = b.math("POWER", b.math("MAXIMUM", b.math("SINE", b.math("MULTIPLY", b.math(
        "MULTIPLY_ADD", w, SLIME_BEADS[1], b.math("MULTIPLY", seed, 2.0, x=200, y=-3050), x=400, y=-3000), math.pi,
        x=600, y=-3000), x=800, y=-3000), 0.0, x=1000, y=-3000), 6.0, x=1200, y=-3000)
    beads = b.math("MULTIPLY_ADD", b.math("MULTIPLY", b.math("MULTIPLY", b.math(
        "SUBTRACT", 1.0, stretched, x=1000, y=-3150), held, x=1200, y=-3150), bead, x=1400, y=-3100),
        SLIME_BEADS[0], 1.0, x=1600, y=-3050)
    # snapped: the upper half a hanging drop (a neck at the teeth, a round bulb at its end), the lower a stub rounding
    # off, both closing round
    off = b.math("MULTIPLY", b.math("SUBTRACT", w, SLIME_DRIP[2], x=200, y=-3350), 1.0 / SLIME_DRIP[3], x=400,
                 y=-3350)
    bulb = b.math("EXPONENT", b.math("MULTIPLY", b.math("MULTIPLY", off, off, x=600, y=-3350), -1.0, x=800, y=-3350),
                  x=1000, y=-3350)
    w2 = b.math("MULTIPLY", w, w, x=200, y=-3500)
    w4 = b.math("MULTIPLY", w2, w2, x=400, y=-3500)
    drip = b.math("MULTIPLY", b.math("MULTIPLY_ADD", bulb, SLIME_DRIP[1], SLIME_DRIP[0], x=1200, y=-3350), b.math(
        "SQRT", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", w4, w4, x=600, y=-3500), x=800,
                                         y=-3500), 0.0, x=1000, y=-3500), x=1200, y=-3500), x=1400, y=-3400)
    stub = b.math("MULTIPLY", b.math("SQRT", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, w4, x=600, y=-3650), 0.0,
                                                    x=800, y=-3650), x=1000, y=-3650),
                  b.math("MULTIPLY_ADD", w, -0.4, 1.0, x=1000, y=-3800), x=1200, y=-3700)
    end = b.math("MULTIPLY_ADD", b.math("SUBTRACT", drip, stub, x=1400, y=-3550), b.math(
        "MULTIPLY", hangs, b.math("SUBTRACT", 1.0, dropped_off, x=1400, y=-3700), x=1500, y=-3650), stub, x=1600,
        y=-3550)
    shape = b.math("MULTIPLY_ADD", b.math("SUBTRACT", end, 1.0, x=1800, y=-3550), pulled, 1.0, x=2000, y=-3500)
    showing = b.map_range(half, 0.0, b.math("MAXIMUM", thick, 1e-6, x=600, y=-3200), x=800, y=-3200)
    # (1.33) wider to its roots, as if pulled out of the goo there (while it holds)
    root = b.math("SUBTRACT", 1.0, b.map_range(w, 0.0, SLIME_FLARE[1], x=1600, y=-3900, smooth=True), x=1800,
                  y=-3900)
    flare = b.math("MULTIPLY_ADD", b.math("MULTIPLY", b.math("MULTIPLY", root, root, x=2000, y=-3900), held, x=2200,
                                          y=-3900), SLIME_FLARE[0], 1.0, x=2400, y=-3900)
    radius = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", thick, thin, x=1000, y=-2600), b.math(
        "MULTIPLY", b.math("MULTIPLY", necked, beads, x=1800, y=-2900), flare, x=1900, y=-2800), x=2000, y=-2700),
                    b.math("MULTIPLY", shape, showing, x=2200, y=-3300), x=2400, y=-2800)
    sized = b.node("GeometryNodeSetCurveRadius", 800, 0)
    b.feed(sized.inputs["Curve"], shaped)
    b.feed(sized.inputs["Radius"], radius)
    circle = b.node("GeometryNodeCurvePrimitiveCircle", 800, -400, mode="RADIUS")
    circle.inputs["Resolution"].default_value = 8
    circle.inputs["Radius"].default_value = 1.0
    tube = b.curve_to_mesh(sized.outputs["Curve"], circle.outputs["Curve"], x=1100, y=0)
    caps = tube.node.inputs.get("Fill Caps")
    if caps is not None:
        caps.default_value = True
    # (1.32) a smear of slime where each half meets the teeth: a ball flattened onto her face (along Out), wider than
    # the strand there, so the strand grows out of it and no flat end shows
    ends = b.node("GeometryNodeCurveToPoints", 1100, -600, mode="EVALUATED")
    b.feed(ends.inputs["Curve"], sized.outputs["Curve"])
    feet = b.node("GeometryNodeInstanceOnPoints", 1300, -600)
    b.feed(feet.inputs["Points"], ends.outputs["Points"])
    b.feed(feet.inputs["Selection"], b.compare("LESS_THAN", w, 1e-3, x=1100, y=-800))
    blob = b.node("GeometryNodeMeshIcoSphere", 1100, -950)
    blob.inputs["Subdivisions"].default_value = 2
    blob.inputs["Radius"].default_value = 1.0
    b.feed(feet.inputs["Instance"], blob.outputs["Mesh"])
    flat = b.node("FunctionNodeAlignEulerToVector", 1100, -1100, axis="Z")
    b.feed(flat.inputs["Vector"], gi.outputs["Out"])
    b.feed(feet.inputs["Rotation"], flat.outputs["Rotation"])
    r_end = b.node("GeometryNodeInputRadius", 900, -1250).outputs[0]
    wide = b.math("MULTIPLY", r_end, SLIME_FOOT[0], x=1100, y=-1250)
    b.feed(feet.inputs["Scale"], b.combine(wide, wide, b.math("MULTIPLY", r_end, SLIME_FOOT[1], x=1100, y=-1400),
                                           x=1300, y=-1300))
    feet_real = b.node("GeometryNodeRealizeInstances", 1500, -600)
    b.feed(feet_real.inputs["Geometry"], feet.outputs["Instances"])
    # (1.50) the drops that have let go: from where the drop hung (the bulb near the half's end, before what is left of
    # it pulled in), falling the world's way faster and faster, longish, gone by SLIME_FALL[2] Pull Frames
    fall = b.math("DIVIDE", b.math("SUBTRACT", frame, let_go, x=900, y=-4300), b.math("MULTIPLY", pull, SLIME_FALL[2],
                                                                                    x=900, y=-4450), x=1100, y=-4350)
    falling = b.boolean("AND", b.boolean("AND", b.compare("GREATER_THAN", hangs, 0.5, x=1100, y=-4500),
                                         b.compare("GREATER_THAN", w, 0.99, x=1100, y=-4650), x=1300, y=-4550),
                        b.boolean("AND", b.compare("GREATER_THAN", fall, 0.0, x=1100, y=-4800),
                                  b.compare("LESS_THAN", fall, 1.0, x=1100, y=-4950), x=1300, y=-4850), x=1500, y=-4700)
    down_n = b.vmath("NORMALIZE", down, x=900, y=-5100)
    # (along the strand: up from the half's end to its bulb, down by as much as that half has pulled in since)
    hung = b.math("MULTIPLY", length, b.math("MULTIPLY_ADD", dropped_off, SLIME_KEEP[1] - SLIME_KEEP[0],
                                             (1.0 - SLIME_DRIP[2]) * SLIME_KEEP[0], x=900, y=-5250), x=1100, y=-5200)
    fallen = b.math("MULTIPLY", b.math("MULTIPLY", gap, SLIME_FALL[3], x=900, y=-5400), b.math(
        "MULTIPLY", fall, fall, x=900, y=-5550), x=1100, y=-5450)
    drops_at = b.set_position(ends.outputs["Points"], selection=falling, offset=b.vmath("ADD", b.vmath(
        "SCALE", up, scale=hung, x=1300, y=-5200), b.vmath("SCALE", down_n, scale=fallen, x=1300, y=-5400), x=1500,
        y=-5300), x=1700, y=-4300)
    drop_ball = b.node("GeometryNodeMeshIcoSphere", 1500, -4000)
    drop_ball.inputs["Subdivisions"].default_value = 2
    drop_ball.inputs["Radius"].default_value = 1.0
    drop_on = b.node("GeometryNodeInstanceOnPoints", 1900, -4300)
    b.feed(drop_on.inputs["Points"], drops_at)
    b.feed(drop_on.inputs["Selection"], falling)
    b.feed(drop_on.inputs["Instance"], b.store(drop_ball.outputs["Mesh"], ATTR_FALL, 1.0, x=1700, y=-4000))
    drop_turn = b.node("FunctionNodeAlignEulerToVector", 1700, -4600, axis="Z")
    b.feed(drop_turn.inputs["Vector"], down_n)
    b.feed(drop_on.inputs["Rotation"], drop_turn.outputs["Rotation"])
    drop_r = b.math("MULTIPLY", b.math("MULTIPLY", thick, SLIME_FALL[4], x=1500, y=-5000), b.math("SQRT", b.math(
        "MAXIMUM", b.math("SUBTRACT", 1.0, fall, x=1300, y=-5050), 0.0, x=1500, y=-5150), x=1700, y=-5100), x=1900,
        y=-5000)
    b.feed(drop_on.inputs["Scale"], b.combine(drop_r, drop_r, b.math("MULTIPLY", drop_r, 1.4, x=2000, y=-5150), x=2100,
                                              y=-5000))
    drop_real = b.node("GeometryNodeRealizeInstances", 2100, -4300)
    b.feed(drop_real.inputs["Geometry"], drop_on.outputs["Instances"])
    drop_smooth = b.node("GeometryNodeSetShadeSmooth", 2300, -4300)
    b.feed(drop_smooth.inputs["Geometry"], drop_real.outputs["Geometry"])
    drop_mat = b.node("GeometryNodeSetMaterial", 2500, -4300)
    b.feed(drop_mat.inputs["Geometry"], drop_smooth.outputs["Geometry"])
    b.feed(drop_mat.inputs["Material"], gi.outputs["Material"])
    smooth = b.node("GeometryNodeSetShadeSmooth", 1400, 0)
    b.feed(smooth.inputs["Geometry"], b.join([tube, feet_real.outputs["Geometry"]], x=1300, y=0))
    mat = b.node("GeometryNodeSetMaterial", 1700, 0)
    b.feed(mat.inputs["Geometry"], smooth.outputs["Geometry"])
    b.feed(mat.inputs["Material"], gi.outputs["Material"])
    shown = b.switch("GEOMETRY", b.compare("GREATER_THAN", jaws, 0.01, x=1700, y=300), None, mat.outputs["Geometry"],
                     x=2100, y=0)
    # (1.50: a drop that has let go falls on after the jaws have shut)
    b.feed(go.inputs["Geometry"], b.join([shown, drop_mat.outputs["Geometry"]], x=2250, y=0))
    return ng


def ensure_slime_group():
    if not _is_current(SLIME_GROUP):
        build_slime_group()
    return bpy.data.node_groups[SLIME_GROUP]


def build_fangs_group():
    """The symbiote's 3D fangs (1.33, roar.py), from its object's mesh: a point for each fang where it stands on the
    grin's middle line on her face, mmdd_upper 1 for an upper tooth (pointing down, -Up), 0 a lower one; mmdd_x how far
    across her mouth it stands, mmdd_taper how much the jaws part there (as the face's grin narrowing to its corners),
    mmdd_len its length and mmdd_wide its radius at the gums. Each a curved horn (a curve's tube, mmdd_fang_w along it
    for its material): out of the gums as the grin opens (Grin From .. To) and gone as the goo leaves her eyes (Shut),
    the upper ones going up Upper of how far the jaws part (Gap at the middle, less to the corners) and the lower ones
    down the rest, as the face's Mouth Open; gone inside the mask's split (Split Width wide open, as its Split Open).
    Nothing while the grin is shut."""
    ng = _new_group(FANGS_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in FANGS_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -2800, 0)
    go = b.node("NodeGroupOutput", 2600, 0)
    frame = b.switch("FLOAT", gi.outputs["Effect Clock"], b.node("GeometryNodeInputSceneTime", -2800, 700).outputs[
        "Frame"], gi.outputs["Effect Time"], x=-2600, y=700)

    def window(start, frames, x, y):  # (smoothstep from start over frames)
        return b.map_range(frame, start, b.math("ADD", start, b.math("MAXIMUM", frames, 1e-3, x=x - 200, y=y - 100),
                                                 x=x - 100, y=y - 100), x=x, y=y, smooth=True)

    grin = b.math("MULTIPLY", b.map_range(frame, gi.outputs["Grin From"], gi.outputs["Grin To"], x=-2400, y=600,
                                          smooth=True),
                  b.math("SUBTRACT", 1.0, b.map_range(frame, gi.outputs["Shut From"], gi.outputs["Shut To"], x=-2400,
                                                      y=450, smooth=True), x=-2200, y=450), x=-2000, y=550)
    mouth = b.math("MULTIPLY", window(gi.outputs["Mouth Start"], gi.outputs["Open Frames"], -2400, 300),
                   b.math("SUBTRACT", 1.0, b.map_range(frame, b.math("SUBTRACT", gi.outputs["Mouth End"], b.math(
                       "MAXIMUM", gi.outputs["Close Frames"], 1e-3, x=-2600, y=100), x=-2500, y=100),
                       gi.outputs["Mouth End"], x=-2400, y=150, smooth=True), x=-2200, y=150), x=-2000, y=250)
    split = b.math("MULTIPLY", window(gi.outputs["Split At"], gi.outputs["Split Frames"], -2400, -50),
                   b.math("SUBTRACT", 1.0, window(gi.outputs["Split Close"], gi.outputs["Split Frames"], -2400, -250),
                          x=-2200, y=-250), x=-2000, y=-150)
    # a short line on each point (where it stands kept on it), made one curve each
    based = b.store(gi.outputs["Geometry"], "mmdd_base", b.node("GeometryNodeInputPosition", -2400, -450).outputs[0],
                    data_type="FLOAT_VECTOR", x=-2200, y=-400)
    line = b.node("GeometryNodeCurvePrimitiveLine", -2400, -700, mode="POINTS")
    line.inputs["Start"].default_value = (0.0, 0.0, 0.0)
    line.inputs["End"].default_value = (0.0, 0.0, 1.0)
    res = b.node("GeometryNodeResampleCurve", -2200, -700)
    b.feed(res.inputs["Curve"], line.outputs["Curve"])
    res.inputs["Count"].default_value = FANG_POINTS
    inst = b.node("GeometryNodeInstanceOnPoints", -2000, -500)
    b.feed(inst.inputs["Points"], based)
    b.feed(inst.inputs["Instance"], res.outputs["Curve"])
    real = b.node("GeometryNodeRealizeInstances", -1800, -500)
    b.feed(real.inputs["Geometry"], inst.outputs["Instances"])
    w = b.node("GeometryNodeSplineParameter", -1800, -800).outputs["Factor"]
    base = b.named_attribute("mmdd_base", "FLOAT_VECTOR", x=-1800, y=-950)[0]
    upper, across, taper, length, wide = (b.named_attribute(name, "FLOAT", x=-1800, y=-1100 - 150 * i)[0]
                                          for i, name in enumerate(("mmdd_upper", "mmdd_x", "mmdd_taper", "mmdd_len",
                                                                    "mmdd_wide")))
    up, out = gi.outputs["Up"], gi.outputs["Out"]
    # the jaws apart: the upper teeth up Upper of it, the lower ones down the rest
    gap = b.math("MULTIPLY", b.math("MULTIPLY", gi.outputs["Gap"], mouth, x=-1600, y=-1700), b.math(
        "SQRT", b.math("MAXIMUM", taper, 0.0, x=-1800, y=-1850), x=-1600, y=-1850), x=-1400, y=-1750)
    lift = b.math("MULTIPLY", gap, b.math("SUBTRACT", b.math("ADD", gi.outputs["Upper"], upper, x=-1400, y=-1900),
                                          1.0, x=-1200, y=-1900), x=-1000, y=-1800)
    # gone inside the mask's split, and with the grin
    gone_to = b.math("MULTIPLY", gi.outputs["Split Width"], split, x=-1600, y=-2100)
    beside = b.map_range(b.math("ABSOLUTE", across, x=-1600, y=-2250), gone_to, b.math(
        "ADD", gone_to, b.math("MULTIPLY", wide, 2.0, x=-1600, y=-2400), x=-1400, y=-2350), x=-1200, y=-2250)
    shown = b.math("MULTIPLY", grin, b.math("MAXIMUM", beside, b.compare("LESS_THAN", gone_to, 1e-9, x=-1400,
                                                                         y=-2500), x=-1000, y=-2350),
                   x=-800, y=-2300)
    sign = b.math("MULTIPLY_ADD", upper, -2.0, 1.0, x=-1400, y=-2650)  # (-1 upper: down; +1 lower: up)
    heading = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("SCALE", up, scale=sign, x=-1200, y=-2650), b.vmath(
        "SCALE", out, scale=FANG_TILT, x=-1200, y=-2800), x=-1000, y=-2700), x=-800, y=-2700)
    reach = b.math("MULTIPLY", length, shown, x=-800, y=-2900)
    pos = b.vmath("ADD", b.vmath("ADD", base, b.vmath("SCALE", up, scale=lift, x=-600, y=-1800), x=-400, y=-1700),
                  b.vmath("SUBTRACT", b.vmath("SCALE", heading, scale=b.math("MULTIPLY", reach, w, x=-600, y=-2950),
                                              x=-400, y=-2800),
                          b.vmath("SCALE", out, scale=b.math("MULTIPLY", b.math("MULTIPLY", reach, FANG_CURVE,
                                                                                x=-600, y=-3100),
                                                             b.math("MULTIPLY", w, w, x=-600, y=-3250), x=-400,
                                                             y=-3150), x=-200, y=-3100), x=-100, y=-2900),
                  x=0, y=-2000)
    shaped = b.set_position(real.outputs["Geometry"], position=pos, x=200, y=-500)
    radius = b.math("MULTIPLY", b.math("MULTIPLY", wide, shown, x=0, y=-3400), b.math(
        "POWER", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, w, x=-200, y=-3550), 0.0, x=0, y=-3550), FANG_TAPER,
        x=200, y=-3550), x=400, y=-3450)
    sized = b.node("GeometryNodeSetCurveRadius", 400, -500)
    b.feed(sized.inputs["Curve"], shaped)
    b.feed(sized.inputs["Radius"], radius)
    marked = b.store(sized.outputs["Curve"], "mmdd_fang_w", w, x=600, y=-500)
    circle = b.node("GeometryNodeCurvePrimitiveCircle", 600, -800, mode="RADIUS")
    circle.inputs["Resolution"].default_value = 6
    circle.inputs["Radius"].default_value = 1.0
    tube = b.curve_to_mesh(marked, circle.outputs["Curve"], x=800, y=-500)
    caps = tube.node.inputs.get("Fill Caps")
    if caps is not None:
        caps.default_value = True
    smooth = b.node("GeometryNodeSetShadeSmooth", 1000, -500)
    b.feed(smooth.inputs["Geometry"], tube)
    mat = b.node("GeometryNodeSetMaterial", 1200, -500)
    b.feed(mat.inputs["Geometry"], smooth.outputs["Geometry"])
    b.feed(mat.inputs["Material"], gi.outputs["Material"])
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", b.compare("GREATER_THAN", grin, 0.01, x=1200, y=-200), None,
                                           mat.outputs["Geometry"], x=1600, y=-300))
    return ng


def ensure_fangs_group():
    if not _is_current(FANGS_GROUP):
        build_fangs_group()
    return bpy.data.node_groups[FANGS_GROUP]


def build_swallow_group():
    """(1.34, swallow.py) The goo swallows her hair, on the points of the mesh marked ATTR_HAIR (1): from From over
    Frames the goo grabs it at its roots (ATTR_SWALLOW 0 -> 1 on it, for its material: an edge Soft wide going out
    Grab from Near, about where its roots are, in SWALLOW_REEL of the time), then reels it in towards the middle of her
    head (the Skull object's origin, riding on her head): every point the same way nearer (Reach in all: then all of it
    is Inside that far from the middle, under the goo of her head), slowly, fast, slowly, the roots gone in first, the
    tips last; the goo's edge goes out along it as much, so the hair streams in as it was and turns to goo
    just before it goes in. From Back From over Back Frames the other way round: out again, then the goo leaves it."""
    ng = _new_group(SWALLOW_GROUP, is_modifier=True)
    _add_socket(ng, "Geometry", "INPUT", "NodeSocketGeometry")
    for spec in SWALLOW_INPUTS:
        _add_socket(ng, spec[0], "INPUT", *spec[1:])
    _add_socket(ng, "Geometry", "OUTPUT", "NodeSocketGeometry")
    b = _Builder(ng)
    gi = b.node("NodeGroupInput", -2200, 0)
    go = b.node("NodeGroupOutput", 1200, 0)
    frame = b.switch("FLOAT", gi.outputs["Effect Clock"], b.node("GeometryNodeInputSceneTime", -2200, 600).outputs[
        "Frame"], gi.outputs["Effect Time"], x=-2000, y=600)

    def window(start, frames, x, y):  # (0 -> 1 from start over frames)
        return b.map_range(frame, start, b.math("ADD", start, b.math("MAXIMUM", frames, 1e-3, x=x - 200, y=y - 100),
                                                 x=x - 100, y=y - 100), x=x, y=y)

    took = b.math("MULTIPLY", window(gi.outputs["From"], gi.outputs["Frames"], -1700, 600),
                  b.math("SUBTRACT", 1.0, window(gi.outputs["Back From"], gi.outputs["Back Frames"], -1700, 400),
                         x=-1500, y=400), x=-1300, y=500)
    info = b.node("GeometryNodeObjectInfo", -1900, -100, transform_space="RELATIVE")
    b.feed(info.inputs["Object"], gi.outputs["Skull"])
    centre = info.outputs["Location"]
    rel = b.vmath("SUBTRACT", b.node("GeometryNodeInputPosition", -1900, -400).outputs[0], centre, x=-1700, y=-300)
    d0 = b.vmath("LENGTH", rel, x=-1500, y=-300)
    hair = b.named_attribute(ATTR_HAIR, "FLOAT", x=-1900, y=-700)[0]
    # reeled in: every point the same way nearer the middle, but none nearer than Inside (nor any already nearer)
    reel = b.map_range(took, SWALLOW_REEL, 1.0, x=-1100, y=-600, smooth=True)
    pulled = b.math("MULTIPLY", gi.outputs["Reach"], reel, x=-900, y=-500)
    # the goo on it (on where it is before it is reeled in): its edge Grab out from the roots, then as far again as
    # the hair has gone in
    soft = gi.outputs["Soft"]
    edge = b.math("ADD", b.math("ADD", b.math("SUBTRACT", gi.outputs["Near"], soft, x=-1300, y=200), b.math(
        "MULTIPLY", gi.outputs["Grab"], b.map_range(took, 0.0, SWALLOW_REEL, x=-1300, y=400), x=-1100, y=300),
        x=-900, y=250), pulled, x=-700, y=200)
    coat = b.math("MULTIPLY", b.map_range(d0, b.math("SUBTRACT", edge, soft, x=-700, y=100), edge, 1.0, 0.0,
                                          x=-500, y=0, smooth=True),
                  b.math("MULTIPLY", hair, b.compare("GREATER_THAN", took, 1e-4, x=-700, y=-200), x=-500, y=-200),
                  x=-300, y=-100)
    coated = b.store(gi.outputs["Geometry"], ATTR_SWALLOW, coat, x=-100, y=0)
    nearer = b.math("SUBTRACT", d0, pulled, x=-700, y=-450)
    d = b.math("MINIMUM", d0, b.math("MAXIMUM", nearer, gi.outputs["Inside"], x=-500, y=-450), x=-300, y=-450)
    moved = b.vmath("ADD", centre, b.vmath("SCALE", rel, scale=b.math("DIVIDE", d, b.math(
        "MAXIMUM", d0, 1e-6, x=-300, y=-650), x=-100, y=-600), x=100, y=-500), x=300, y=-450)
    shaped = b.set_position(coated, selection=b.compare("GREATER_THAN", hair, 0.5, x=300, y=-700), position=moved,
                            x=500, y=0)
    # (nothing to do before the goo comes or after it has gone)
    b.feed(go.inputs["Geometry"], b.switch("GEOMETRY", b.compare("GREATER_THAN", took, 1e-4, x=700, y=200),
                                           gi.outputs["Geometry"], shaped, x=900, y=0))
    return ng


def ensure_swallow_group():
    if not _is_current(SWALLOW_GROUP):
        build_swallow_group()
    return bpy.data.node_groups[SWALLOW_GROUP]


def ensure_title_group():
    if not _is_current(TITLE_GROUP):
        build_title_group()
    return bpy.data.node_groups[TITLE_GROUP]
