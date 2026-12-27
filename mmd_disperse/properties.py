import math

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

from . import effect
from .model import DEFAULT_KEEP, DEFAULT_LOCK_PATTERNS, DEFAULT_LOOSE


def _sync(self, _context):
    effect.sync(self)


def _not_effect_object(_self, ob):
    return ob.type in {"EMPTY", "ARMATURE", "MESH"} and not ob.name.startswith(effect.MASK_NAME)


def _mesh_object(_self, ob):
    return ob.type == "MESH"


def _distance(name, description, default, soft_max=10.0, min_value=0.0):
    return FloatProperty(name=name, description=description, default=default, min=min_value,
                         soft_max=soft_max, subtype="DISTANCE", precision=3, update=_sync)


class MMDDisperseChainOutfit(bpy.types.PropertyGroup):
    """One outfit of the chain worn before the old one (chain.py)."""

    outfit: PointerProperty(name="Outfit", type=bpy.types.Object, poll=_not_effect_object,
                            description="Any part of a model (its root, armature or a mesh) worn before the old "
                                        "outfit")


class MMDDisperseSettings(bpy.types.PropertyGroup):
    # --- models
    base: PointerProperty(
        name="Old Outfit", type=bpy.types.Object, poll=_not_effect_object,
        description="Model shown before the transformation (root, armature or mesh). Optional")
    target: PointerProperty(
        name="New Outfit", type=bpy.types.Object, poll=_not_effect_object,
        description="Model revealed by the transformation (root, armature or mesh). "
                    "Leave empty to make the old outfit vanish")
    follow_base: BoolProperty(
        name="Follow Old Armature", default=True,
        description="Bind the new outfit to the old model's armature so both move together "
                    "(needs the same MMD skeleton)")

    # --- mask / timing (used when building)
    path: EnumProperty(
        name="Wave Path",
        items=(("SPHERE", "Sphere Growth", "A noisy sphere grows from the start point (the tutorial's method)"),
               ("SURFACE", "Along the Body",
                "The wave flows over the body from the start point(s), like a nanotech suit"),
               ("UP", "Sweep Up", "Scan from the feet up to the head"),
               ("DOWN", "Sweep Down", "Scan from the head down to the feet"),
               ("LEFT_RIGHT", "Sweep Left to Right",
                "A flat front crosses the body from the left of the picture to the right, seen from the front (like a "
                "magic circle passing through it)"),
               ("RIGHT_LEFT", "Sweep Right to Left", "A flat front crosses the body from the right of the picture "
                                                     "to the left, seen from the front"),
               ("FRONT_BACK", "Sweep Front to Back", "A flat front passes through the body from the front to the back "
                                                     "(like walking through a barrier)"),
               ("BACK_FRONT", "Sweep Back to Front", "A flat front passes through the body from the back to the "
                                                     "front"),
               ("SPIRAL", "Spiral Up", "The change winds up around the body from the feet, a turn per Spiral Pitch, "
                                       "as if something circling it changes what it passes over (Cinderella)"),
               ("MIDDLE", "Split from the Waist", "Two flat fronts set off from the waist, one up the body and one "
                                                  "down (Danny Phantom's two rings)"),
               ("GARMENTS", "Garment by Garment",
                "One garment of the new outfit after the other (each of its materials), each swept over in its own "
                "turn, like an idol anime's card-by-card outfit change; the old outfit goes where the garment over it "
                "comes"),
               ("HAND", "Where the Hands Sweep",
                "The outfit changes where the dancing hands sweep over the body, then from there over the rest of it "
                "(the hand-swipe outfit change of short videos). Building plays the dance to find where they go; the "
                "front keeps their pace (linear), so the end frame follows"),
               ("PICTURE", "Across the Picture",
                "A front moves across the picture as the scene camera sees it (a wipe, an iris, a folding fan, strokes "
                "of a big brush, a hole burning through the film, or paint smeared by the hands) and the outfit "
                "changes wherever it passes over the dancer, front and back alike. Building plays the dance to see "
                "where she is on the picture every frame; the front keeps its pace (linear), so the end frame "
                "follows. Rebuild after moving the camera"),
               ("SPOTLIGHT", "Under the Spotlight",
                "A follow spot finds the dancer and the outfit changes wherever its light falls, front and back "
                "alike: the narrow beam slides onto her chest, then opens up until it takes all of her in (the idol "
                "stage's reveal; pair it with Lights Out). Building plays the dance to see where the light falls; "
                "the front keeps its pace (linear), so the end frame follows"),
               ("SPRAY", "Sprayed On",
                "The palms spray the new outfit on: wherever the spray from a hand has given the body coat enough, in "
                "patches, the outfit changes, and a fine mist flies from the palms (Coperni's spray-on dress). "
                "Building plays the dance to see where the hands spray; the end frame follows"),
               ("MOTION", "Moving Parts First",
                "What moves lights up first: each part of the body changes once it has moved far enough (the dancer's "
                "own travel aside), in patches, so the dancing arms and legs change first and the still parts last "
                "(Iris van Herpen's living dress). Building plays the dance; the end frame follows"),
               ("MIRROR", "Under the Mirror Ball",
                "A mirror ball turns high in front of the dancer and the outfit changes wherever its spots of light "
                "sweep over her, front and back alike (Kimi to Idol Precure's mirror ball; pair it with Lights Out). "
                "Building plays the dance to see where the spots fall; the end frame follows"),
               ("SLICES", "Sliced",
                "The body is cut into bands at the neck, the waist and the knees and changed band by band, in a random "
                "order (Garment Order): a quick wipe across a band takes the old outfit away and the new one comes "
                "half a turn later, so the background shows between them (切片拼装)"),
               ("ORIGINS", "From Many Points",
                "Things land on the body one after another (sparks of molten iron, blobs of paint, tokens) and the new "
                "outfit spreads out from each where it lands, each from its own moment (多点开花). The front keeps "
                "its pace (linear), so the end frame follows"),
               ("PRINT", "Printed Layer by Layer",
                "The new outfit is printed from the feet up one layer after another, the newest layers glowing hot "
                "with the lines between them; laser heads round her shoot beams at the layer being printed, and thin "
                "supports hold up what hangs over, snapping off and crumbling once the print is done (激光打印, "
                "Tron: Ares)"),
               ("PARTS", "Part by Part",
                "Body part by body part, in turns with a pause between: the feet, the shins, the thighs, the hips, the "
                "belly, the chest, the arms, the hands, the neck and the head (Part Order), each vertex with the part "
                "of the bone that moves it most; with Fly In the pieces of armour click on in turns (迷你装甲展开)")),
        default="SPHERE")
    picture_front: EnumProperty(
        name="Picture Front",
        items=(("WIPE", "Wipe", "A line of light wipes across the picture (the direction below)"),
               ("IRIS", "Iris", "A ring of light opens from the dancer's chest until it has filled the picture"),
               ("FAN", "Folding Fan", "A paper fan opens across the picture from the bottom, its ribs sweeping over "
                                      "the dancer (国风)"),
               ("BRUSH", "Big Brush", "Three strokes of a giant brush in ink sweep across the picture from the top "
                                      "down, each the other way, and dry away (巨笔)"),
               ("BURN", "Film Burn", "The film burns through from the dancer: a hole with a glowing, charred edge "
                                     "spreads over the picture after a warm flicker, grain and scratches over it"),
               ("SMEAR", "Paint Smear", "Paint in the new outfit's two main colours on the palms, mixed as the change "
                                        "starts (pair it with Start On: Clap); wherever the hands then smear it across "
                                        "the picture the outfit changes (手搓颜料)"),
               ("CLOCK", "Clock Hand", "A clock face round the dancer, its hand ticking round from twelve o'clock in "
                                       "twelve jumps; the outfit changes wherever it has gone round (表盘跳针)"),
               ("TAIJI", "Taiji", "A taiji turning and growing round the dancer: wherever its white fish comes over "
                                  "her the outfit changes, until it has swallowed all of her (太极阴阳)"),
               ("MARQUEE", "Editor Cursor", "A mouse pointer flies in, clicks by the dancer's head and drags a "
                                            "selection box over her, marching ants round it; the outfit changes inside "
                                            "it, as if someone were editing her (编辑器光标; to the left with the "
                                            "direction pointing left)")),
        default="WIPE",
        description="The front on the picture (building time)")
    picture_angle: FloatProperty(name="Wipe Direction", default=0.0, min=-2.0 * 3.14159265, max=2.0 * 3.14159265,
                                 subtype="ANGLE",
                                 description="Which way the wipe moves across the picture (0: to the right, 90°: up); "
                                             "pointing left the fan and the brush start from the right")
    picture_follow: BoolProperty(name="Follow the Dancer", default=True,
                                 description="The iris, the burn, the clock and the taiji are round the dancer's chest "
                                             "as she moves, not round the middle of the picture")
    picture_brush: FloatProperty(name="Brush Size", default=0.05, min=0.01, max=0.5, subtype="FACTOR",
                                 description="How far round each hand the paint is smeared, a share of the picture's "
                                             "height")
    picture_show: BoolProperty(name="Show the Front", default=True, update=_sync,
                               description="Draw the front on the picture (a sheet in front of the camera): the line, "
                                           "the ring, the fan, the ink, the burn, the paint")
    picture_glow: FloatProperty(name="Front Glow", default=4.0, min=0.0, soft_max=30.0, update=_sync,
                                description="How brightly the line, the ring, the fan's rib and the burning edge shine "
                                            "(glow color)")
    paint_auto: BoolProperty(name="Colours of the New Outfit", default=True, update=_sync,
                             description="The paint takes the new outfit's two main colours (found in its textures "
                                         "when building)")
    paint_color_a: FloatVectorProperty(name="Paint", subtype="COLOR", size=3, min=0.0, max=1.0,
                                       default=(0.9, 0.15, 0.3), update=_sync)
    paint_color_b: FloatVectorProperty(name="Second Paint", subtype="COLOR", size=3, min=0.0, max=1.0,
                                       default=(0.1, 0.35, 0.95), update=_sync)
    # --- 1.12: lit, sprayed, moved (the paths Under the Spotlight, Sprayed On, Moving Parts First)
    spot_side: EnumProperty(
        name="Spot From",
        items=(("LEFT", "Left", "The beam slides onto the dancer from the left of the picture"),
               ("RIGHT", "Right", "The beam slides onto the dancer from the right of the picture")),
        default="LEFT",
        description="Where the follow spot's beam comes from as it finds the dancer (building time)")
    spot_energy: FloatProperty(name="Spot Brightness", default=1.0, min=0.0, soft_max=5.0, update=_sync,
                               description="How brightly the follow spot lights the dancer (0: no light, only the "
                                           "change)")
    spot_color: FloatVectorProperty(name="Spot Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                    default=(1.0, 0.94, 0.82), update=_sync,
                                    description="Colour of the follow spot's light and its beam")
    spot_beam: FloatProperty(name="Beam Haze", default=0.6, min=0.0, soft_max=5.0, update=_sync,
                             description="How brightly the beam shows in the air between the spot and the dancer (0: "
                                         "no beam)")
    spray_reach: _distance("Spray Reach", "How far the spray from a palm reaches (building time)", 7.0)
    spray_color: FloatVectorProperty(name="Mist Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(0.85, 0.93, 1.0), update=_sync,
                                     description="Colour of the mist flying from the palms")
    motion_amount: FloatProperty(name="Movement Needed", default=0.6, min=0.02, soft_max=4.0,
                                 description="How far a part of the body has to move before it lights up, in model "
                                             "heights (about; each part needs its own share of it, so the change comes "
                                             "in patches) (building time)")
    spiral_pitch: _distance("Spiral Pitch", "How far up the body the change climbs per turn around it", 2.0)
    # --- 1.13: from many points (origins.py)
    origins_style: EnumProperty(
        name="What Lands",
        items=(("SPARKS", "Iron Sparks", "On the beat a smith strikes molten iron behind her and a fountain of golden "
                                         "sparks rains down; the few that land on her are where the new outfit "
                                         "starts (打铁花; pair it with Lights Out)"),
               ("SPLATS", "Paint Splats", "Blobs of paint fly at her from the camera's side and splat on her, the new "
                                          "outfit spreading out from each splat (随机斑点)"),
               ("TOKENS", "Tokens", "Small tokens fly onto her chest, wrists, waist and ankles one after another on "
                                    "the beat and stay there, the new outfit spreading out from each (信物上身; She-Ra, "
                                    "Miraculous)")),
        default="SPARKS", update=_sync,
        description="What lands on the body where the new outfit starts (building time)")
    origins_count: IntProperty(name="Starting Points", default=6, min=1, max=16, update=_sync,
                               description="How many points the new outfit starts from (building time)")
    origins_color: FloatVectorProperty(name="Paint / Token Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                       default=(1.0, 0.78, 0.25), update=_sync,
                                       description="Colour of the paint splats and of the tokens")
    origins_object: PointerProperty(name="Token Object", type=bpy.types.Object, poll=_mesh_object, update=_sync,
                                    description="A small mesh of your own to use as the tokens, with its own material "
                                                "(empty: a gold star of ours)")
    print_layers: IntProperty(name="Layers", default=48, min=4, max=400,
                              description="How many layers the body is printed in, from the feet to the top of the "
                                          "head (building time)")
    print_supports: BoolProperty(name="Supports", default=True,
                                 description="Thin supports hold up what hangs over (the hem of a skirt, the chin "
                                             "...), printed with the layers and snapping off once the print is done "
                                             "(building time)")
    print_lasers: IntProperty(name="Laser Heads", default=4, min=0, max=8, update=_sync,
                              description="Laser heads round the dancer shooting at the layer being printed (0: none)")
    garment_order: EnumProperty(
        name="Garment Order",
        items=(("DOWN", "From the Top", "From the garments at the top of the body down to the shoes"),
               ("UP", "From the Feet", "From the shoes up to the garments at the top"),
               ("RANDOM", "Random", "In a random order (the same every build)")),
        default="DOWN")
    part_order: EnumProperty(
        name="Part Order",
        items=(("UP", "From the Feet Up", "The feet first, then up the body to the head (Iron Man's suitcase suit)"),
               ("DOWN", "From the Head Down", "The head first, then down the body to the feet (Kamen Rider Gaim's "
                                              "fruit armour)"),
               ("LIMBS", "Hands and Feet First", "The hands and feet, then the forearms and shins, the upper arms and "
                                                 "thighs, the hips, the body, the head last (a Symphogear's armour)")),
        default="UP")
    part_beats: BoolProperty(name="Parts on the Beat", default=False,
                             description="Each body part's pieces click on right on a beat of the music, one part a "
                                         "beat (every other beat when they come very fast), and the finale comes with "
                                         "the beat after the last: the change lasts as long as that takes (Sync to "
                                         "Beat with the beats found; building time)")
    hand_side: EnumProperty(
        name="Hands",
        items=(("BOTH", "Both Hands", "Wherever either hand sweeps"),
               ("LEFT", "Left Hand", "Only the model's left hand"),
               ("RIGHT", "Right Hand", "Only the model's right hand")),
        default="BOTH")
    hand_reach: _distance("Hand Reach", "How close a hand has to come to change a spot", 1.4)
    trigger: EnumProperty(
        name="Start On",
        items=(("NONE", "Start Frame", "Start at the start frame"),
               ("CLAP", "Clap", "Start on the first clap of the dance from the start frame on, from both hands "
                                "(#拍手变装)"),
               ("KISS", "Blown Kiss", "Start when a hand blows a kiss (from the lips, then away), from that hand"),
               ("SALUTE", "Salute", "Start when a hand is held to the brow, from that hand"),
               ("FLIP", "Hair Flip", "Start on a quick toss of the head, from the head"),
               ("TURN", "Turn Away", "Swap as the dancer's back is turned to the camera (Wonder Woman's spin): the "
                                     "moment the outfits swap all at once, or the middle of the wave, comes then"),
               ("SQUAT", "Squat", "Swap at the bottom of the first squat (the Buss It change: down in the old outfit, "
                                  "up in the new one)"),
               ("JUMP", "Jump", "Swap at the top of the first jump, both feet off the floor"),
               ("LAND", "Landing", "Swap as the feet land after a jump or a high kick (pair it with the shockwave)"),
               ("STEP", "Footfall", "Start from the foot that first comes down (with Flowers Underfoot every step "
                                    "blooms)"),
               ("RAISE", "Hand to the Sky", "Start from a hand thrown up over the head (I have the power!)"),
               ("HEART", "Finger Heart", "Start when the thumb and forefinger make a heart (one hand, or both "
                                         "together)"),
               ("WINK", "Wink", "Start from the eye that winks (read off the facial expressions of the dance)"),
               ("PULL", "Pull the Cord", "Start when a hand pulls at the chest or the neck and snaps away (Chainsaw "
                                         "Man)"),
               ("GAZE", "Eye Contact", "Start when the dancer turns to look straight into the camera, from the eyes, "
                                       "a star glinting in them (#对视变装)"),
               ("OPEN", "Arms Open", "Swap as both arms fly open wide (a drag queen's reveal, flinging her cape "
                                     "open); with the Balloons cover the cloud bursts out as they open and the outfits "
                                     "swap once it covers her"),
               ("TOUCH", "Touch Ear or Glasses", "Start when a fingertip touches an ear, the corner of an eye or the "
                                                 "bridge of the nose and stays a moment (touching an earring, pushing "
                                                 "up one's glasses: VRChat's outfit gimmicks), from that side of the "
                                                 "head"),
               ("BEAT", "Chest Beat", "Start once the fists have drummed on the chest three times within a second or "
                                      "so (Donkey Kong Bananza's ritual), from the chest"),
               ("DASH", "Flash Step", "Swap as the dancer slides and brakes hard with a twist of the waist (闪身步, "
                                      "the autumn 2026 dance meme): the hips stop dead from a quick slide, the upper "
                                      "body twisting against the legs at once"),
               ("GUN", "Finger Gun", "Start when a hand makes a finger gun, the forefinger straight and the other "
                                     "fingers curled, the arm held out (IVE's Looks Can Kill), from the fingertip"),
               ("BELT", "Pull the Belt", "Swap as both hands at the hips pull out and away at once (a belt pulled: "
                                         "the 芮豆变装摇 change)"),
               ("TWIN", "Twin's Touch", "Start when a hand is held out to the side her twin stands on, as far as it "
                                        "goes: the mirror between the two is put there, so their hands meet, and "
                                        "the front sets off from that hand (for the Fire Twin)"),
               ("WRIST", "Touch the Wrist", "Start when a fingertip presses the other wrist and stays a moment (a "
                                            "bracelet, a watch), from that wrist; with One Arm First it is that "
                                            "arm")),
        default="NONE",
        description="Start the transformation on a move of the dance: building looks for it in the old model's motion "
                    "from the start frame on and moves the transformation there (the start and end frames follow; with "
                    "beat sync onto the nearest beat)")
    trigger_at: EnumProperty(
        name="Move Comes At",
        items=(("SWAP", "The Swap", "The move comes as the outfits swap, or half way through the wave"),
               ("DONE", "All of It On", "The move comes as all of the change is done and the finale starts: the armour "
                                        "goes on in the air and she lands in it (the first such move the change has "
                                        "the time to come before; when there is none it runs faster)")),
        default="SWAP",
        description="What the move of the dance is put on (Turn Away, Squat, Jump, Landing, Arms Open, Flash Step, Pull "
                    "the Belt)")
    seeds: EnumProperty(
        name="Flow From",
        items=(("ORIGIN", "Start Point Only", "Flow from the start point only"),
               ("ORIGIN_LIMBS", "Start + Hands & Feet",
                "Flow from the start point and both wrists and ankles at the same time"),
               ("LIMBS", "Hands & Feet Only", "Flow from both wrists and ankles; the chest and face change last")),
        default="ORIGIN")
    origin_mode: EnumProperty(
        name="Start From",
        items=(("BONE", "Bone", "Start at a bone of the old model (upper body by default)"),
               ("CURSOR", "3D Cursor", "Start at the 3D cursor"),
               ("CENTER", "Model Center", "Start at the center of the model")),
        default="BONE")
    origin_bone: StringProperty(name="Bone", description="Leave empty to pick the upper body automatically")
    space: EnumProperty(
        name="Space",
        items=(("REST", "Rest Pose", "Measure on the undeformed body: the wave sticks to the skin while dancing"),
               ("POSED", "Posed", "Measure on the animated body; the sphere follows the start bone")),
        default="REST")
    frame_start: IntProperty(name="Start", default=1)
    frame_end: IntProperty(name="End", default=100)
    direction: EnumProperty(
        name="Direction",
        items=(("GROW", "Suit Up", "Old outfit turns into the new one"),
               ("SHRINK", "Suit Down", "New outfit retracts back to the old one")),
        default="GROW")
    easing: EnumProperty(
        name="Easing",
        items=(("EASE", "Ease In/Out", ""), ("LINEAR", "Linear", "")),
        default="EASE")

    # --- sizes
    auto_size: BoolProperty(
        name="Auto Size", default=True,
        description="Scale all sizes to the model height when a new model is built")
    size_reference: FloatProperty(name="Size Reference", default=0.0, options={"HIDDEN"})
    last_preset: StringProperty(name="Last Preset", default="", options={"HIDDEN"},
                                description="The preset applied last (1.31: its sizes made right at build time)")

    # --- edge (tutorial: "Displacing Edge")
    noise_scale: FloatProperty(name="Noise Scale", default=0.3, min=0.0, soft_max=10.0, precision=3,
                               update=_sync, description="Frequency of the noise that breaks up the boundary")
    noise_detail: FloatProperty(name="Noise Detail", default=2.0, min=0.0, max=15.0, update=_sync)
    noise_amount: _distance("Noise Amount", "How far the noise pushes the boundary in and out", 1.0)
    edge_width: _distance("Edge Width", "Width of the gradient behind the boundary", 1.0)
    edge_push: _distance("Edge Push", "How far the new outfit's edge bulges out along the normals", 0.2,
                         min_value=-100.0)
    edge_glow: BoolProperty(name="Edge Glow", default=True, update=_sync,
                            description="Add a glowing rim to the new outfit's materials at the boundary")
    edge_glow_strength: FloatProperty(name="Edge Glow Strength", default=4.0, min=0.0, soft_max=50.0,
                                      update=_sync)
    subdivide: IntProperty(name="Subdivide", default=0, min=0, max=3, update=_sync,
                           description="Subdivide low-poly outfits for a smoother edge (slow)")
    inner_glow: BoolProperty(name="Inner Glow", default=False, update=_sync,
                             description="Back faces near the edge glow, so where an outfit is cut open its inside "
                                         "looks lit and solid instead of hollow (uses the glow color)")
    inner_glow_strength: FloatProperty(name="Inner Glow Strength", default=2.0, min=0.0, soft_max=20.0,
                                       update=_sync)
    inner_depth: _distance("Inner Glow Depth", "How far from the edge the inside glows", 2.0)

    # --- wire layer
    wire_enable: BoolProperty(name="Wire Layer", default=True, update=_sync)
    wire_hex: BoolProperty(name="Hexagons", default=True, update=_sync,
                           description="Triangulate + Dual Mesh to turn the wires into hexagons")
    wire_inner: _distance("Behind Edge", "How far the wires reach back over the new outfit", 0.6)
    wire_outer: _distance("Ahead of Edge", "How far the wires crawl ahead over the old outfit", 0.3)
    wire_radius: _distance("Wire Radius", "Thickness of the wire tubes", 0.017, soft_max=0.5)
    wire_lift: _distance("Wire Lift", "Offset of the wires above the surface", 0.03, soft_max=1.0,
                         min_value=-10.0)
    wire_resolution: IntProperty(name="Wire Sides", default=4, min=3, max=16, update=_sync)
    wire_color: FloatVectorProperty(name="Wire Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                    default=(0.03, 0.03, 0.035), update=_sync)
    glow_color: FloatVectorProperty(name="Glow Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                    default=(0.1, 0.75, 1.0), update=_sync)
    glow_strength: FloatProperty(name="Glow Strength", default=4.0, min=0.0, soft_max=50.0, update=_sync)

    # --- the front's decoration (sweeps and the spiral)
    ring_enable: BoolProperty(name="Front Ring", default=False, update=_sync,
                              description="Something you can see moves with the front of a sweep or the spiral: a "
                                          "magic circle, a ring of sparks, a glowing panel, a sheet of TV static, or a "
                                          "comet of sparkles circling the body (uses the glow color)")
    ring_style: EnumProperty(
        name="Ring Style",
        items=(("MAGIC", "Magic Circle", "A glowing magic circle with runes, turning as it passes through the body "
                                         "(Kamen Rider Wizard)"),
               ("SPARKS", "Spark Ring", "A fiery ring throwing off sparks as it spins (Doctor Strange's portal)"),
               ("PANEL", "Glowing Panel", "A glowing frame around a see-through screen with a grid (Kamen Rider "
                                          "Ex-Aid)"),
               ("STATIC", "TV Static", "A sheet of TV static the body passes through (WandaVision)"),
               ("COMET", "Sparkle Comet", "A comet of sparkles circling the body at the front, a turn per Spiral "
                                          "Pitch (with Spiral Up or the up / down sweeps: Cinderella)"),
               ("HALO", "Ring of Light", "A plain ring of light (with Split from the Waist: Danny Phantom's two "
                                         "rings)"),
               ("WATER", "Toon Water", "A band of cartoon water winds round the body at the front, flowing lines and "
                                       "white foam like an ukiyo-e print, a turn per Spiral Pitch (Demon Slayer's "
                                       "Water Breathing; with Spiral Up or the up / down sweeps)")),
        default="MAGIC", update=_sync)
    ring_size: FloatProperty(name="Ring Size", default=1.0, min=0.1, soft_max=3.0, update=_sync,
                             description="Size of the ring (1 fits around the body); the comet's distance from it")
    ring_strength: FloatProperty(name="Ring Glow", default=6.0, min=0.0, soft_max=50.0, update=_sync)

    # --- toon flames
    flame_enable: BoolProperty(name="Toon Flames", default=False, update=_sync,
                               description="Cartoon flames, no simulation: a shell of flame over the body and tongues "
                                           "of flame licking up from it (Persona 5's blue flames, Kamen Rider Hibiki, "
                                           "a Super Saiyan's aura)")
    flame_mode: EnumProperty(
        name="Flames",
        items=(("EDGE", "Along the Edge", "A band of fire runs over the body with the edge"),
               ("AURA", "Whole Body", "The whole body is wreathed in flames, strongest at the big moment (the swap, or "
                                      "the new outfit complete), then they die down")),
        default="EDGE", update=_sync)
    flame_color: FloatVectorProperty(name="Flame Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(1.0, 0.35, 0.05), update=_sync,
                                     description="Colour of the flames (deeper at the edges, a white-hot core)")
    flame_strength: FloatProperty(name="Flame Glow", default=4.0, min=0.0, soft_max=50.0, update=_sync)
    flame_height: _distance("Flame Height", "How tall the tongues of flame are", 2.5)
    flame_width: _distance("Flame Width", "How far to either side of the edge the band of fire burns", 2.0)
    flame_count: IntProperty(name="Tongues", default=500, min=0, soft_max=3000, update=_sync,
                             description="About how many tongues of flame when the whole outfit burns")

    # --- impact frames
    impact_enable: BoolProperty(name="Impact Frames", default=False, update=_sync,
                                description="Anime impact frames at the big moment (or as a move of the dance starts "
                                            "it): a few frames drained of colour, every other one inverted (needs the "
                                            "compositor nodes: Add Impact Frames)")
    impact_frames: IntProperty(name="Frames", default=3, min=1, max=12, update=_sync,
                               description="How many impact frames")
    impact_shake: FloatProperty(name="Impact Shake", default=0.0, min=0.0, soft_max=30.0, update=_sync,
                                description="The picture shakes by up to this many pixels at the big moment, as the "
                                            "symbiote (or a new creature) roars, as the goo snaps back in and as the "
                                            "creature turns back into her (0: none; the compositor: seen in the "
                                            "render)")
    speed_lines: BoolProperty(name="Speed Lines", default=True, update=_sync,
                              description="Lines rush in from the edges of the picture towards the character during "
                                          "the impact frames (a sheet in front of the scene camera)")
    shockwave: BoolProperty(name="Shockwave", default=True, update=_sync,
                            description="A ring of light spreads over the floor from the feet with puffs of dust (uses "
                                        "the glow color)")
    shock_size: _distance("Shockwave Size", "How far the shockwave spreads", 12.0, soft_max=100.0)

    # --- soul rings
    soul_enable: BoolProperty(name="Soul Rings", default=False, update=_sync,
                              description="Rings of light rise from the floor one after another and float round the "
                                          "body, coloured by their age as in Soul Land (斗罗大陆): yellow, purple, "
                                          "black, red")
    soul_count: IntProperty(name="Ring Count", default=7, min=1, max=9, update=_sync, description="How many soul rings")
    soul_strength: FloatProperty(name="Ring Brightness", default=5.0, min=0.0, soft_max=50.0, update=_sync)

    # --- 1.11: the world change
    domain_enable: BoolProperty(name="World Change", default=False, update=_sync,
                                description="Another world opens out from the dancer (Jujutsu Kaisen's domain "
                                            "expansion): first a round window onto it behind the body, then, once it "
                                            "has swallowed the camera, the whole picture; it stays a while after the "
                                            "big moment and then shatters or closes back")
    domain_style: EnumProperty(
        name="World",
        items=(("VOID", "Starry Void", "Deep space full of stars and nebulae over a dark mirror floor (Infinite Void); "
                                       "crystals of light float in it"),
               ("CRIMSON", "Crimson Wasteland", "A red sky with a dark sun and black clouds over cracked, glowing "
                                                "ground, swords rising out of it (Honkai: Star Rail's Phainon, "
                                                "Malevolent Shrine)"),
               ("FLOWERS", "Flower Field", "A pastel sky over a meadow full of flowers that open as it spreads"),
               ("WATER", "Sky Mirror", "A blue sky with white clouds over still water that ripples, white feathers "
                                       "falling (Precure, Wuthering Waves)"),
               ("DREAM", "Dream", "A violet night over a black mirror, a great red moon, gouged and its rim "
                                  "twisting, crystals of red light floating (Kamen Rider Zeztz's dream world; best "
                                  "with Comes: Blink)"),
               ("STAGE", "Concert", "A dark concert hall: beams of light sweep from the stage, a crowd of light "
                                    "sticks waves all round, a pool of light where the dancer stands")),
        default="VOID", update=_sync)
    domain_arrive: EnumProperty(
        name="Comes",
        items=(("OPEN", "Opens Out", "A sphere opens out from the dancer: first a round window onto the new world "
                                     "behind her, then, once it has swallowed the camera, the whole picture"),
               ("FOLD", "Folds Round Her", "The new world's ground rises all round at the horizon and rolls in, "
                                           "curling up over her head into a closed ball at the big moment, then "
                                           "opens out from the top and lies flat, the new world all round (world "
                                           "morphing, Inception)"),
               ("BLINK", "Blink", "Eyelids close over the picture and open on the world, all of it there at once; "
                                  "when it is over they close again and open on the stage (a dream: Kamen Rider "
                                  "Zeztz)")),
        default="OPEN", update=_sync)
    domain_open: FloatProperty(name="Opens Over", default=0.35, min=0.02, max=1.0, subtype="FACTOR", update=_sync,
                               description="How long the world takes to open round the dancer (or to roll in round "
                                           "her), as a share of the time to the big moment (the swap, or the new "
                                           "outfit complete)")
    domain_hold: FloatProperty(name="Stays For", default=0.35, min=0.0, max=3.0, subtype="FACTOR", update=_sync,
                               description="How long the world stays after the big moment, as a share of the "
                                           "transformation")
    domain_close: EnumProperty(
        name="Then",
        items=(("SHATTER", "Shatter", "The world breaks into pieces that fly off, its floor drawing in"),
               ("SHRINK", "Close Back", "The world closes back into the dancer the way it opened")),
        default="SHATTER", update=_sync)
    domain_props: IntProperty(name="Props", default=60, min=0, soft_max=400, update=_sync,
                              description="How many crystals, swords, flowers or feathers (the concert has its ten "
                                          "beams of light)")

    # --- 1.12: a shell round the dancer for the big moment
    shell_enable: BoolProperty(name="Shell", default=False, update=_sync,
                               description="A shell of light forms round the dancer on the way to the big moment (the "
                                           "swap, or the new outfit complete) and goes then: a barrier dome, a bubble, "
                                           "a shield, a candy wrapper or a ball of water")
    shell_style: EnumProperty(
        name="Shell Style",
        items=(("DOME", "Barrier Dome", "A dome of light rises over her from the floor and shatters at the moment "
                                        "(结界; KPop Demon Hunters' Honmoon)"),
               ("BUBBLE", "Bubble", "A soap bubble swells round her, a rainbow swirling over it, and pops at the "
                                    "moment (Glinda's bubble)"),
               ("SHIELD", "Shield", "A sphere of hexagons forms round her and shrinks into her body just before the "
                                    "moment"),
               ("CANDY", "Candy Wrapper", "Cellophane twisted shut above her head and under her feet, which untwists "
                                          "and falls open at the moment"),
               ("WATER", "Water Shell", "A ball of rippling water round her that bursts into drops at the moment")),
        default="DOME", update=_sync)
    shell_size: FloatProperty(name="Shell Size", default=1.0, min=0.3, soft_max=3.0, update=_sync,
                              description="How big the shell is (1 fits round the dancer)")
    shell_form: FloatProperty(name="Forms Over", default=0.45, min=0.02, max=1.0, subtype="FACTOR", update=_sync,
                              description="How long the shell takes to form, as a share of the time to the big moment")
    shell_color: FloatVectorProperty(name="Shell Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(1.0, 0.78, 0.35), update=_sync,
                                     description="Colour of the shell's light (the bubble keeps its rainbow)")
    shell_glow: FloatProperty(name="Shell Glow", default=2.0, min=0.0, soft_max=20.0, update=_sync,
                              description="How brightly the shell shines")

    # --- 1.12: the lights round the transformation
    lights_out: BoolProperty(name="Lights Out", default=False, update=_sync,
                             description="The scene's own lights and its world go down round the transformation and "
                                         "come back up after the big moment (drivers on their strength, taken off "
                                         "again when the effect is removed)")
    lights_level: FloatProperty(name="Lights Level", default=0.08, min=0.0, max=1.0, subtype="FACTOR", update=_sync,
                                description="How bright the scene's lights stay meanwhile (0: dark)")
    flash_enable: BoolProperty(name="Camera Flash", default=False, update=_sync,
                               description="A flash on the camera fires at the big moment (the swap, or the new outfit "
                                           "complete), and on the beats before it (with beat sync), like a photo "
                                           "shoot")
    flash_count: IntProperty(name="Flashes", default=3, min=1, max=12, update=_sync,
                             description="How many times the camera flashes, the last at the big moment")
    flash_steps: BoolProperty(name="Change on the Flashes", default=False, update=_sync,
                              description="The change only moves on with each flash: between flashes it stands still, "
                                          "so every flash shows the next stage of it")
    flash_power: FloatProperty(name="Flash Brightness", default=1.0, min=0.0, soft_max=5.0, update=_sync,
                               description="How bright the camera flash is")
    streaks: BoolProperty(name="Lens Streaks", default=False, update=_sync,
                          description="Star-shaped streaks of light from the brightest spots of the picture round the "
                                      "big moment (a Glare node before the compositor's output)")

    # --- 1.12: the finishing pose (收尾亮相)
    finish_style: EnumProperty(
        name="Finishing Pose",
        items=(("NONE", "None", "No finishing pose"),
               ("PHOTO", "Photo Pose", "A little after the big moment, where the dancer moves least, the camera's "
                                       "shutter flashes, everything freezes and a polaroid's white frame closes in "
                                       "round the picture, a warm light behind her; then it slides away and the dance "
                                       "catches up with the music (写真定格)"),
               ("GACHA", "Gacha Pull", "A meteor in the rarity's colour falls onto her just before the big moment, a "
                                       "ring of light runs out over the floor and a pillar of light rises; then the "
                                       "reveal: everything freezes, rays of light behind her, her name and the stars "
                                       "appear, and the dance catches up with the music (抽卡出金)")),
        default="NONE", update=_sync)
    finish_delay: FloatProperty(name="After", default=0.5, min=0.0, soft_max=4.0, update=_sync,
                                description="Seconds after the big moment the pose comes (the photo waits for the "
                                            "moment the dancer moves least within a second after that)")
    finish_hold: FloatProperty(name="Hold", default=1.2, min=0.2, soft_max=5.0, update=_sync,
                               description="Seconds everything stands still for the pose")
    finish_rarity: EnumProperty(
        name="Rarity",
        items=(("BLUE", "Rare", "A blue meteor and three stars"),
               ("PURPLE", "Epic", "A purple meteor and four stars"),
               ("GOLD", "Legendary", "A golden meteor and five stars")),
        default="GOLD", update=_sync)
    finish_title: StringProperty(name="Name", default="", update=_sync,
                                 description="The name written on the reveal (empty: the name of the new outfit's "
                                             "model)")

    # --- 1.13: what covers the dancer at the big moment (遮挡)
    cover_style: EnumProperty(
        name="Covered By",
        items=(("NONE", "None", "Nothing covers the dancer"),
               ("SHATTER", "Shattered Picture", "A sword slash streaks across the picture, cracks run out from it, "
                                                "the glass flashes white as the outfits swap and bursts into shards "
                                                "flying at the camera (打碎画面; Honkai: Star Rail's Seele)"),
               ("CLOTH", "Cloth over the Lens", "A cloth flies from her hand at the camera, unfolding, covers the lens "
                                                "as the outfits swap and slides down (飞布盖镜头)"),
               ("UMBRELLA", "Umbrella", "An umbrella spins past the lens, its canopy filling the picture as the "
                                        "outfits swap, and lifts away shedding petals (雨伞变装)"),
               ("FAN", "Fan Blades", "The wooden blades of a fan turn in front of the camera; the outfits swap as a "
                                     "blade sweeps over her (风扇变装)"),
               ("CEILING", "Ceiling Fan", "From above: a ceiling fan's wide blades turn round its lamp between the "
                                          "camera and her, the outfits swapping as a blade sweeps over her (吊扇俯拍; "
                                          "with Camera and Time: Overhead)"),
               ("EMOJI", "Emoji", "An emoji on her face pops up over all of her for a few frames while the outfits "
                                  "swap, and shrinks back (表情包转场; a picture of your own below)"),
               ("FRAME", "Picture Frame", "A gilded frame stands in front of her; its canvas turns paper white as the "
                                          "outfits swap and bursts into feathers, and the frame falls away (画框爆羽)"),
               ("CONFETTI", "Confetti Cannons", "Cannons at the front of the stage fire foil streamers over her as "
                                                "the outfits swap (彩带炮)"),
               ("BALLOONS", "Balloons", "A cloud of balloons bursts out in front of her and rises as the outfits swap "
                                        "(Drag Race's balloon reveal); the moment moves to where they cover most of "
                                        "her"),
               ("FEATHERS", "Feather Fans", "A great feather fan opens on each hand in front of her body as the outfits "
                                            "swap (羽扇遮身, a burlesque fan dance); the moment moves to where they "
                                            "cover most of her"),
               ("CURTAIN", "Curtain Drop", "A red curtain comes down in front of her, the outfits swap behind it, and "
                                           "it drops to the floor (落幕, the kabuki drop)"),
               ("SLOT", "Slot Machine", "A slot machine drops in front of her, its lever is pulled and the reels stop "
                                        "one by one on the beats: 7 7 7 as the outfits swap behind it, coins gush "
                                        "out and it rises away (老虎机开奖)"),
               ("POLAROID", "Polaroid", "A polaroid shows up in her hand with her in it dancing in the new outfit "
                                        "already; it flies at the camera, the outfits swap behind it and it tumbles "
                                        "away: the girl in the photo comes to life (拍立得)"),
               ("SWATCH", "Colour Card", "A colour card shows up in her hand and flips over on the beats: three times "
                                         "it shows a block of one of the new outfit's main colours with its code, "
                                         "and all her clothes turn that colour; the fourth time the photo of her in "
                                         "the new outfit, as the new outfit comes (色卡变装, 「给点颜色瞧瞧」; it takes "
                                         "the place of Recolour)")),
        default="NONE", update=_sync,
        description="Something covers the dancer at the big moment (the swap, or the new outfit complete) and the "
                    "change happens behind it. Building watches where she is on the picture round the moment, so "
                    "build again after moving the camera or picking another cover")
    cover_color: FloatVectorProperty(name="Cover Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(0.85, 0.12, 0.2), update=_sync,
                                     description="Colour of the cloth, the umbrella, the confetti, the balloons, the "
                                                 "feather fans, the curtain and the slot machine")
    slot_tease: BoolProperty(name="Cherries First", default=False, update=_sync,
                             description="The first pull of the slot machine is a miss (cherry, cherry, bell) and the "
                                         "lever is pulled again (it stands in front of her about two seconds longer)")
    cover_image: StringProperty(name="Emoji Picture", subtype="FILE_PATH", default="", update=_sync,
                                description="A picture to use as the emoji (empty: a smiley of our own)")
    # (1.51) the colour card
    swatch_pace: EnumProperty(
        name="Card Flips",
        items=(("BEAT", "On Every Beat", "On each of the beats before the new outfit comes (with Sync to Beat and "
                                         "the beats found; else twice a second)"),
               ("TWO", "On Every Other Beat", "On every other beat (else once a second)")),
        default="BEAT", update=_sync,
        description="How fast the colour card flips through its three colours")
    swatch_end: EnumProperty(
        name="Card Ends",
        items=(("HAND", "From Her Hand", "The change sets off as the card flips to the photo: with Wave Path: Sphere "
                                         "Growth it spreads from the hand that holds the card (set at Build)"),
               ("SNAP", "Snap Change", "The card flips to the photo at the big moment: with New Outfit Entrance: All "
                                       "at Once the whole new outfit is there on that frame"),
               ("POLAROID", "Fills the Picture", "After flipping to the photo the card flies at the camera like the "
                                                 "polaroid, the outfits swap behind it and it tumbles away")),
        default="HAND", update=_sync,
        description="What comes with the colour card's last flip, to the photo of her in the new outfit")
    swatch_auto: BoolProperty(name="Outfit's Colours", default=True, update=_sync,
                              description="The card's three colours are the new outfit's main ones (found at Build); "
                                          "a grey among them (a black outfit gives three) is replaced by one of the "
                                          "three below. Off: the three below")
    swatch_color_a: FloatVectorProperty(name="Card Colour 1", subtype="COLOR", size=3, min=0.0, max=1.0,
                                        default=(0.9, 0.12, 0.3), update=_sync,
                                        description="The colour card's first colour of its own")
    swatch_color_b: FloatVectorProperty(name="Card Colour 2", subtype="COLOR", size=3, min=0.0, max=1.0,
                                        default=(1.0, 0.72, 0.12), update=_sync,
                                        description="The colour card's second colour of its own")
    swatch_color_c: FloatVectorProperty(name="Card Colour 3", subtype="COLOR", size=3, min=0.0, max=1.0,
                                        default=(0.12, 0.45, 0.95), update=_sync,
                                        description="The colour card's third colour of its own")
    stage_flames: BoolProperty(name="Stage Flames", default=False, update=_sync,
                               description="A row of flame jets along the front of the stage shoots up columns of "
                                           "cartoon fire at the big moment, lighting her warm from below (台口火柱; "
                                           "pair it with Start On: Jump)")

    # --- 1.13: the old outfit recoloured on the way to the big moment (换色)
    tint_style: EnumProperty(
        name="Recolour",
        items=(("NONE", "None", "The old outfit keeps its colours"),
               ("FACE", "Face Change", "The whole of her flips to another colour of the opera masks again and "
                                       "again, faster and faster, until the outfits swap (变脸, Sichuan opera's "
                                       "face changing)"),
               ("TUG", "Colour Tug", "Two colours chase each other across the outfit, a sweep from one side and "
                                     "then from the other (on the beats with Sync to Beat), until the outfits swap "
                                     "(颜色拉锯, the fairies fighting over the dress in Sleeping Beauty)"),
               ("ERAS", "Dancers of Every Era", "Copies of her in the looks of other ages (an old photo, black and "
                                                "white, neon, gold, ...) come beside and behind her one after "
                                                "another and dance along; just before the swap they fly into her "
                                                "(历代舞伴, the juke joint of Sinners)")),
        default="NONE", update=_sync,
        description="The old outfit takes on other colours in the Tint Time before the big moment (the swap, or the "
                    "new outfit complete), its own shading kept (EEVEE)")
    tint_count: IntProperty(name="Changes", default=6, min=2, max=8, update=_sync,
                            description="How many colours the face change goes through, how many sweeps the tug "
                                        "makes, how many copies of her come")
    tint_length: FloatProperty(name="Tint Time", default=3.0, min=0.2, soft_max=10.0, update=_sync,
                               description="Seconds before the big moment the recolouring starts")
    tint_color_a: FloatVectorProperty(name="Colour A", subtype="COLOR", size=3, min=0.0, max=1.0,
                                      default=(1.0, 0.35, 0.65), update=_sync,
                                      description="The first colour of the tug (it sweeps in first)")
    tint_color_b: FloatVectorProperty(name="Colour B", subtype="COLOR", size=3, min=0.0, max=1.0,
                                      default=(0.2, 0.45, 1.0), update=_sync,
                                      description="The other colour of the tug")
    # (1.51) the new outfit's bare skin in another colour
    skin_tint: BoolProperty(name="New Skin Colour", default=False, update=_sync,
                            description="The new outfit's bare skin (her body and face; not her hair, eyes, brows and "
                                        "mouth) takes another colour, flat and stylised: a zombie's grey-green, a "
                                        "vampire's white (EEVEE). Her face is the new outfit's only when it is not "
                                        "among the shared parts kept from the old one")
    skin_tint_color: FloatVectorProperty(name="Skin Colour", subtype="COLOR", size=3, min=0.0, max=1.0,
                                         default=(0.42, 0.5, 0.4), update=_sync,
                                         description="The colour her new skin takes")

    # --- 1.14: the dimension switch (dimension.py)
    dim_style: EnumProperty(
        name="Dimension Switch",
        items=(("NONE", "None", "She keeps the look of her materials"),
               ("FRONT", "Along the Front", "The new outfit comes in realistic (its own textures under realistic "
                                            "shading: skin, hair, latex, cloth) while the old one stays as it is "
                                            "until it goes; her head and hair turn realistic as the front passes "
                                            "them (次元切换, naevis' \"Done\")"),
               ("BEATS", "On the Beats", "The whole of her flips between her own look and the realistic one on every "
                                         "beat (with Sync to Beat; else a few times a second) in the Dimension Time "
                                         "before the big moment, and stays realistic from then on")),
        default="NONE", update=_sync,
        description="From the MMD look to a realistic one (EEVEE): her own textures under realistic shading")
    dim_reverse: BoolProperty(name="Reverse", default=False, update=_sync,
                              description="The other way: from the realistic look to her own")
    dim_length: FloatProperty(name="Dimension Time", default=2.5, min=0.2, soft_max=10.0, update=_sync,
                              description="Seconds before the big moment she starts flipping (On the Beats)")
    dim_film: BoolProperty(name="Film Look", default=True, update=_sync,
                           description="A camera's grain and a vignette over the picture as she turns realistic")
    dim_lights: BoolProperty(name="Studio Lights", default=True, update=_sync,
                             description="A key light and two rim lights come up as she turns realistic (turn off "
                                         "when the scene is lit already)")
    dim_cel: BoolProperty(name="Cel Look", default=False, update=_sync,
                          description="Her toon side as an anime drawing rather than her materials as they are: her "
                                      "colours in two flat tones (a key light at the camera's upper left), a thin rim "
                                      "of light and dark outlines (二次元; EEVEE)")
    dim_outline: FloatProperty(name="Line Weight", default=1.0, min=0.0, soft_max=4.0, update=_sync,
                               description="How thick the cel look's outlines are (0: none)")

    # --- 1.15: the totem in the mist (totem.py)
    totem_enable: BoolProperty(name="Totem in the Mist", default=False, update=_sync,
                               description="Mist swirls round and behind her; when the transformation starts (best "
                                           "with Start On: Hand to the Sky) it is drawn into a great shape behind her, "
                                           "holds it while she changes and blows away once the new outfit is complete "
                                           "(雾中图腾, the castle in the storm behind He-Man)")
    totem_shape: EnumProperty(
        name="Shape",
        items=(("STAR", "Star", "A five-pointed star"),
               ("HEART", "Heart", "A heart"),
               ("TEXT", "Words", "The words below"),
               ("OBJECT", "Mesh", "A mesh object of yours (a castle, an emblem, a logo), its front at -Y like a "
                                  "model's")),
        default="STAR", update=_sync)
    totem_text: StringProperty(name="Words", default="POWER", update=_sync,
                               description="The words the mist writes behind her")
    totem_font: StringProperty(name="Font", subtype="FILE_PATH", default="", update=_sync,
                               description="A font file for the words (empty: Blender's own, which has Latin letters "
                                           "only on Blender 3.6; for Chinese pick one such as C:\\Windows\\Fonts"
                                           "\\msyh.ttc)")
    totem_object: PointerProperty(name="Mesh", type=bpy.types.Object, poll=_mesh_object, update=_sync,
                                  description="The mesh whose shape the mist takes (its own proportions, as big as "
                                              "Totem Size says)")
    totem_color: FloatVectorProperty(name="Totem Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(0.45, 0.6, 1.0), update=_sync,
                                     description="Colour of the mist's light")
    totem_size: FloatProperty(name="Totem Size", default=1.0, min=0.2, soft_max=4.0, update=_sync,
                              description="How big the shape is (its height or width, whichever is more), in model "
                                          "heights")
    totem_lead: FloatProperty(name="Swirl Time", default=2.0, min=0.0, soft_max=6.0, update=_sync,
                              description="Seconds the mist swirls round her before it gathers into the shape")

    # --- 1.16: the ghost (ghost.py)
    ghost_enable: BoolProperty(name="Ghost", default=False, update=_sync,
                               description="She turns into a spirit while she changes: see-through from the feet up, "
                                           "a rim of pale light flowing up her, mist sinking from under her feet and "
                                           "a candle flickering by her; once the new outfit is complete her feet come "
                                           "back solid (幽灵化; with Float Up she floats meanwhile and lands)")
    ghost_color: FloatVectorProperty(name="Ghost Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(0.6, 0.78, 1.0), update=_sync,
                                     description="Colour of the spirit's glow and of the mist")
    ghost_alpha: FloatProperty(name="Solid", default=0.45, min=0.0, max=1.0, subtype="FACTOR", update=_sync,
                               description="How solid she stays above the feet while she is a spirit")
    ghost_glow: FloatProperty(name="Ghost Glow", default=1.0, min=0.0, soft_max=4.0, update=_sync,
                              description="How bright the rim of light and the wisps flowing up her are")
    ghost_mist: BoolProperty(name="Mist", default=True, update=_sync,
                             description="Mist sinks and spreads from under her feet while she is a spirit")
    ghost_light: BoolProperty(name="Candle", default=True, update=_sync,
                              description="A candle-warm light flickers by her while she is a spirit")

    # --- 1.16: the marionette (puppet.py)
    puppet_enable: BoolProperty(name="Marionette", default=False, update=_sync,
                                description="A wooden control bar comes down above her head and threads of light hook "
                                            "her head, wrists and knees; the old outfit turns to porcelain, and on the "
                                            "beats before the big moment the strings snap one by one, the last as the "
                                            "outfits swap (人偶; with Float Up she hangs on them, with Time: On Twos "
                                            "she dances like stop motion till the moment)")
    puppet_color: FloatVectorProperty(name="String Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                      default=(1.0, 0.82, 0.55), update=_sync,
                                      description="Colour of the strings' light")

    # --- 1.16: the shadow play (shadowplay.py)
    shadow_enable: BoolProperty(name="Flat Figure", default=False, update=_sync,
                                description="A glowing screen stands behind her and she is pressed flat onto it as a "
                                            "shadow-play figure (dyed leather lit from behind, flowers cut out of it, "
                                            "rods on her hands); the outfits swap in that state, then the screen rises "
                                            "and she steps out of it (皮影; with Time: On Twos she moves like a puppet)")
    shadow_style: EnumProperty(
        name="Figure",
        items=(("SHADOW", "Shadow Play", "Dyed leather lit from behind a glowing screen, flowers cut out of it, rods on "
                                         "her hands (皮影)"),
               ("PAINTING", "Into the Painting", "Oil paint on a canvas in a gilded frame, then she steps out of it "
                                                 "(画中人活过来)")),
        default="SHADOW", update=_sync,
        description="What she is pressed into")
    shadow_color: FloatVectorProperty(name="Lamp Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                      default=(1.0, 0.82, 0.55), update=_sync,
                                      description="Colour of the lamp behind the screen")
    # --- 1.16: the mirror first (mirror.py)
    mirror_enable: BoolProperty(name="Mirror First", default=False, update=_sync,
                                description="A tall mirror in a gilded frame stands beside her and her reflection "
                                            "dances along; a little before the big moment the glass flashes and the "
                                            "reflection wears the new outfit already, then she changes to match "
                                            "(倒影先换, The Little Mermaid's mirror)")
    mirror_length: FloatProperty(name="Mirror Time", default=2.8, min=0.5, soft_max=10.0, update=_sync,
                                 description="Seconds before the big moment the mirror stands up beside her")
    mirror_first: FloatProperty(name="Reflection Ahead", default=0.9, min=0.0, soft_max=4.0, update=_sync,
                                description="Seconds before the big moment the reflection changes")
    # --- 1.51: her twin beside her (twin.py)
    twin_style: EnumProperty(
        name="Twin",
        items=(("NONE", "None", "No twin"),
               ("SHADOW", "Shadow Twin", "Her mirror image steps out of her in the new outfit and her old outfit "
                                         "goes dark, a shadow of itself; the two dance side by side, then the front "
                                         "sets off between them and they swap outfits from the middle out, and the "
                                         "shadow twin steps back into her (黑白双版同框; give the path a sweep across "
                                         "her)"),
               ("FIRE", "Fire Twin", "A twin in the new outfit, wrapped in flames, flares up beside her; as she "
                                     "changes the twin goes where she does, embers rising off it, and is gone as "
                                     "she is done (火焰分身; with Start On: Twin's Touch the front sets off from her "
                                     "hand as it meets the twin's)")),
        default="NONE", update=_sync,
        description="Her mirror image beside her, dancing along in the outfit she is not wearing (set at Build)")
    twin_side: EnumProperty(
        name="Twin Stands",
        items=(("RIGHT", "To the Right", "To the right of the picture"),
               ("LEFT", "To the Left", "To the left of the picture")),
        default="RIGHT", update=_sync,
        description="Which side of her the twin stands on, as the scene camera sees it (set at Build)")
    twin_distance: _distance("Twin Distance", "How far beside her the twin stands, middle to middle (set at Build)",
                             16.0, soft_max=60.0)
    twin_lead: FloatProperty(name="Twin Ahead", default=2.5, min=0.2, soft_max=10.0, update=_sync,
                             description="Seconds before the front sets off that the twin steps out of her (the "
                                         "fire twin: flares up)")
    twin_color: FloatVectorProperty(name="Shadow Colour", subtype="COLOR", size=3, min=0.0, max=1.0,
                                    default=(0.04, 0.035, 0.05), update=_sync,
                                    description="The colour her old outfit's clothes go while the shadow twin is "
                                                "out (their own shading kept; EEVEE)")
    twin_embers: IntProperty(name="Twin Embers", default=500, min=0, soft_max=3000, update=_sync,
                             description="How many embers come off the fire twin as it goes, about (0: none)")
    # --- 1.21: the talismans (talisman.py)
    talisman_enable: BoolProperty(name="Talismans", default=False, update=_sync,
                                  description="Paper talismans fly from her fingertip one after another, swirl round "
                                              "her and stick to her all over, their vermilion runes glowing; at the "
                                              "big moment they catch fire, curl and burn away, ashes rising (符箓燃尽; "
                                              "pair it with All at Once)")
    talisman_count: IntProperty(name="Talisman Count", default=60, min=4, soft_max=200, update=_sync,
                                description="How many talismans")
    talisman_time: FloatProperty(name="Talisman Time", default=2.5, min=0.8, soft_max=10.0, update=_sync,
                                 description="Seconds before the big moment the first talisman leaves her hand")
    talisman_burn: FloatProperty(name="Burn Time", default=0.6, min=0.1, soft_max=3.0, update=_sync,
                                 description="Seconds a talisman takes to burn away")
    # --- 1.24: feathers and flowers (plumage.py), the morph (morph.py)
    plume_enable: BoolProperty(name="Feathers and Flowers", default=False, update=_sync,
                               description="On the way to the big moment something grows out of her old outfit and "
                                           "covers it, then blows off her at the moment (长出羽毛和花; pair it with "
                                           "All at Once)")
    plume_style: EnumProperty(
        name="Grows",
        items=(("FEATHERS", "Feathers", "Goosebumps run over her and black feathers push out and grow, lying down "
                                        "along her body and her arms (the Black Swan)"),
               ("FLOWERS", "Flowers", "Flowers open all over her (a field of red spider lilies)")),
        default="FEATHERS", update=_sync)
    plume_count: IntProperty(name="Feather Count", default=2400, min=50, soft_max=6000, update=_sync,
                             description="How many feathers (flowers: about a third as many, they are wider)")
    plume_time: FloatProperty(name="Growing Time", default=2.0, min=0.5, soft_max=8.0, update=_sync,
                              description="Seconds before the big moment they start to grow")
    plume_color: FloatVectorProperty(name="Feather Colour", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(0.02, 0.02, 0.025), update=_sync,
                                     description="Colour of the feathers or the flowers")
    morph_enable: BoolProperty(name="Morph", default=False, update=_sync,
                               description="At the big moment the new outfit comes in the old outfit's shape and "
                                           "settles into its own, or its skirt drops from her waist and flares out "
                                           "(形变; pair it with All at Once)")
    morph_style: EnumProperty(
        name="Morph From",
        items=(("SHAPE", "The Old Shape", "Each point of the new outfit starts on the old outfit's nearest surface and "
                                          "slides to its own place, a little past it and back (Willow, Black or "
                                          "White)"),
               ("SKIRT", "Skirt Drop", "Its skirt comes gathered up at her waist and drops, flaring out and settling "
                                       "(Cinderella; the skirt is found by its material name)")),
        default="SHAPE", update=_sync)
    morph_time: FloatProperty(name="Morph Time", default=0.8, min=0.1, soft_max=3.0, update=_sync,
                              description="Seconds the morph takes from the big moment")
    morph_parts: StringProperty(name="Skirt", default="*skirt*;*スカート*;*裙*;*dress*;*ドレス*;*frill*;*フリル*",
                                update=_sync, description="Skirt Drop: material name patterns of the skirt")
    # --- 1.25: the wind at the change (gust.py)
    wind_style: EnumProperty(
        name="Wind at the Change",
        items=(("NONE", "None", "No wind"),
               ("FRONT", "From the Front", "A gust from the camera's side, a little from her left, as the outfits "
                                           "change: her hair streams back and out to her right"),
               ("UP", "Updraft", "A gust from under her: hair and skirt lift (the magical girl's updraft)"),
               ("WHIRL", "Whirlwind", "A whirlwind round her: hair and skirt swirl about her")),
        default="NONE", update=_sync,
        description="A gust of wind rising to the big moment and dying away blows her hair and skirt about (换装吹风; "
                    "it blows the model's rigid bodies: build its physics with mmd_tools)")
    wind_strength: FloatProperty(name="Wind Strength", default=1.0, min=0.0, soft_max=5.0, update=_sync,
                                 description="How hard the gust blows")
    wind_time: FloatProperty(name="Wind Time", default=2.0, min=0.2, soft_max=8.0, update=_sync,
                             description="Seconds the gust takes to die away after the big moment")
    # --- 1.26: the rainbow afterimages (afterimage.py)
    after_enable: BoolProperty(name="Rainbow Afterimages", default=False, update=_sync,
                               description="Round the big moment she leaves a trail of afterimages behind her: one "
                                           "every few frames stays where she was, glowing in a colour a step further "
                                           "round the colour wheel than the one before, and fades as it drifts back; "
                                           "the old outfit's before the moment, the new outfit's after it (彩虹残影: "
                                           "Cyberpunk: Edgerunners' Sandevistan)")
    after_style: EnumProperty(
        name="Afterimage Colors",
        items=(("RAINBOW", "Rainbow", "Each afterimage a step further round the colour wheel"),
               ("MONO", "Glow Color", "All of them in the glow colour")),
        default="RAINBOW", update=_sync)
    after_count: IntProperty(name="Afterimages", default=8, min=2, max=24, update=_sync,
                             description="How many afterimages show at once (the oldest is gone as a new one comes)")
    after_gap: IntProperty(name="Every", default=2, min=1, max=12, update=_sync,
                           description="Frames from one afterimage to the next")
    after_lead: FloatProperty(name="Trail Before", default=1.0, min=0.0, soft_max=6.0, update=_sync,
                              description="Seconds before the big moment the trail starts")
    after_tail: FloatProperty(name="Trail After", default=0.6, min=0.0, soft_max=6.0, update=_sync,
                              description="Seconds after the big moment it goes on (in the new outfit)")
    after_drift: FloatProperty(name="Drift", default=0.5, min=0.0, soft_max=3.0, update=_sync,
                               description="How fast the afterimages drift back from the camera and to the side she "
                                           "came from as they age, in her heights a second (0: each stays just where "
                                           "she was)")
    after_glow: FloatProperty(name="Afterimage Glow", default=1.0, min=0.0, soft_max=5.0, update=_sync,
                              description="How brightly the afterimages glow")
    # --- 1.26: the gem crown (crown.py)
    crown_enable: BoolProperty(name="Gem Crown", default=False, update=_sync,
                               description="A crown of crystal grows over her head on the way to the big moment, "
                                           "flashes at it and floats over the new outfit for Crown Time, then bursts "
                                           "(宝石冠: Pokémon's Tera Jewel; in the surface color with Turn to Gem, "
                                           "else the glow color)")
    crown_time: FloatProperty(name="Crown Time", default=2.0, min=0.0, soft_max=10.0, update=_sync,
                              description="Seconds the crown floats over her after the big moment")
    # --- 1.20: the fumble (fumble.py)
    fumble_enable: BoolProperty(name="Fumble", default=False, update=_sync,
                                description="A little after she has changed, a few loose parts of the new outfit come "
                                            "off, tumble to the floor, bounce and go in a puff of smoke (变身翻车: "
                                            "the paper armour of a home-made tokusatsu skit)")
    fumble_parts: StringProperty(name="Loose Parts", default=DEFAULT_LOOSE, update=_sync,
                                 description="Material name patterns of the parts that come off (pick parts that sit "
                                             "on top: under gloves or boots a model may have no hands or feet)")
    fumble_delay: FloatProperty(name="Fumble Delay", default=0.8, min=0.0, soft_max=5.0, update=_sync,
                                description="Seconds after the big moment the parts come off")
    fumble_smoke: BoolProperty(name="Puff of Smoke", default=True, update=_sync,
                               description="Where a part lands it goes in a puff of smoke")
    # --- 1.19: tearing the old outfit off (peel.py)
    peel_enable: BoolProperty(name="Tear Off", default=False, update=_sync,
                              description="At the big moment the old outfit does not just vanish: its clothes come "
                                          "apart round the new outfit, which is already on (pair it with All at "
                                          "Once)")
    peel_style: EnumProperty(
        name="Tear",
        items=(("RIP", "Rip Open", "Split down the middle, the halves swing open round her sides like the flaps of a "
                                   "coat and fly off (撕开: Superman's shirt)"),
               ("FLIP", "Flip Down", "Everything above the waist turns down over it inside out, its lining showing, "
                                     "hangs a while and drops (ぶっ返り: kabuki)"),
               ("YANK", "Yank Off", "The top is pulled up and away and the bottom drops, in a few frames (引抜き: "
                                    "kabuki's instant change)"),
               ("STRIPS", "Peel Off", "It comes off in strips that curl down from the top one after another (剥落卷起: "
                                      "a sticker peeled off)"),
               ("INFLATE", "Inflate and Pop", "It swells up like a shiny balloon before the big moment, its wrinkles "
                                              "gone, jerks twice, trembles and pops at the moment into rubber scraps "
                                              "and confetti (充气爆开)"),
               ("MELT", "Melt Away", "It slumps down like wax, dripping, the sleeves dropping off her arms, into a "
                                     "shiny pool round her feet that shrinks back under her (融化滴落)"),
               ("SHATTER", "Shatter and Fuse", "Before the big moment it cracks into big chunks, fire in the cracks; "
                                               "they drift out and hang round her over a glowing core, each turns "
                                               "into the new outfit's chunk there, and at the moment they all slam "
                                               "back onto her, the seams glowing and cooling (碎开再熔合: Ne Zha "
                                               "reborn in the cauldron; the fire in the glow colour)"),
               ("BACK", "Split Down the Back", "Split down the middle of her back, the halves swing forward round "
                                               "her sides and fly off (后背裂开: The Substance; pair it with Start "
                                               "On: Turn Away)")),
        default="RIP", update=_sync)
    peel_time: FloatProperty(name="Tear Time", default=0.6, min=0.05, soft_max=3.0, update=_sync,
                             description="Seconds the tearing takes from the big moment (Inflate and Pop: "
                                         "three quarters of it swelling up before the moment, the rest the pop; "
                                         "Shatter and Fuse: three quarters of it before the moment)")
    peel_hold: FloatProperty(name="Hang", default=1.0, min=0.0, soft_max=5.0, update=_sync,
                             description="Flip Down: seconds the turned-down top hangs at her waist before it drops")
    peel_strips: IntProperty(name="Strips", default=12, min=3, soft_max=40, update=_sync,
                             description="Peel Off: how many strips round her")
    peel_chunks: IntProperty(name="Chunks", default=7, min=2, soft_max=20, update=_sync,
                             description="Shatter and Fuse: how many chunks from her head to her feet (the more, the "
                                         "smaller)")
    peel_lining: FloatVectorProperty(name="Lining", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(0.7, 0.04, 0.06), update=_sync,
                                     description="Colour of the inside of the torn cloth (small gold crests on it)")
    peel_threads: FloatProperty(name="Sticky Threads", default=0.0, min=0.0, soft_max=3.0, update=_sync,
                                description="Sticky threads stretch from the torn cloth back to her, thinner and "
                                            "thinner until they snap (藕断丝连: Ne Zha's lotus-root body); how many "
                                            "(0: none)")
    peel_thread_color: FloatVectorProperty(name="Thread Colour", subtype="COLOR", size=3, min=0.0, max=1.0,
                                           default=(1.0, 0.62, 0.74), update=_sync,
                                           description="Colour of the sticky threads (lotus-root pink)")
    peel_layers: IntProperty(name="Layers", default=1, min=1, max=4, update=_sync,
                             description="Layer by layer (层层撕回): this many layers of the old outfit, torn off one "
                                         "after another, the last at the big moment; under the outer one each is in "
                                         "the colour of an earlier age (the 70s, black and white, an old photo ...)")
    peel_layer_gap: FloatProperty(name="Layer Gap", default=0.5, min=0.1, soft_max=3.0, update=_sync,
                                  description="Seconds from one layer torn off to the next")
    peel_keep: StringProperty(name="Keep On", default=DEFAULT_KEEP, update=_sync,
                              description="Material name patterns that are not torn (skin and the like; face, hair, "
                                          "eyes and mouth never are): they go with the old outfit as before")
    # --- 1.18: the sweat (sweat.py)
    sweat_enable: BoolProperty(name="Sweat", default=False, update=_sync,
                               description="As she dances towards the big moment she glistens more and more, a wet "
                                           "sheen on her skin and the old outfit and beads of sweat catching the light; "
                                           "the new outfit comes on dry (汗光: Gakumas' live shows)")
    sweat_amount: FloatProperty(name="Shine", default=1.0, min=0.0, soft_max=3.0, update=_sync,
                                description="How strongly the sweat catches the light")
    sweat_time: FloatProperty(name="Sweat Time", default=4.0, min=0.2, soft_max=20.0, update=_sync,
                              description="Seconds before the big moment she starts to glisten (not before the "
                                          "transformation starts)")
    # --- 1.18: the big calligraphy title (title.py)
    title_enable: BoolProperty(name="Big Title", default=False, update=_sync,
                               description="A little before the big moment the name of the move is brushed onto the "
                                           "picture in great strokes, holds as the outfits swap and then blows away "
                                           "in specks or shrinks into a red seal in a corner (书法大字幕: the titles "
                                           "of a drama's finishing moves)")
    title_text: StringProperty(name="Words", default="变身", update=_sync,
                               description="What is written (one character under another when set upright)")
    title_font: StringProperty(name="Font", subtype="FILE_PATH", default="", update=_sync,
                               description="A font file for the words (a brush script looks best, if its licence lets "
                                           "you); Blender's own has no Chinese on Blender 3.6: Windows' 楷体 is "
                                           "C:/Windows/Fonts/simkai.ttf")
    title_style: EnumProperty(
        name="Ink",
        items=(("GOLD", "Gold", "Glowing gold"), ("WHITE", "White", "Glowing white"),
               ("INK", "Black Ink", "Black ink (for a light picture)")),
        default="GOLD", update=_sync)
    title_end: EnumProperty(
        name="Then",
        items=(("BLOW", "Blow Away", "It blows away in specks of ink, drifting up"),
               ("SEAL", "Seal", "It shrinks into a red seal in a corner of the picture and stays a while")),
        default="BLOW", update=_sync)
    title_time: FloatProperty(name="Title Time", default=1.0, min=0.2, soft_max=5.0, update=_sync,
                              description="Seconds before the big moment the brush starts (it takes seven tenths of "
                                          "that, then the words hold)")
    title_upright: BoolProperty(name="Upright", default=False, update=_sync,
                                description="Set the words upright, one character under another, brushed downwards")
    # --- 1.18: the multiple exposure (echo.py)
    echo_enable: BoolProperty(name="Multiple Exposure", default=False, update=_sync,
                              description="On the way to the big moment copies of her in the old outfit swell out of "
                                          "her one after another, larger and turned a little, each in its own colour, "
                                          "like a print exposed again and again; at the moment they are copies in the "
                                          "new outfit, far out, and they gather back into her (迷幻多重曝光, The "
                                          "Fantastic Four: First Steps)")
    echo_style: EnumProperty(
        name="Echo Colors",
        items=(("PSYCHEDELIC", "Psychedelic", "1960s colours: magenta, orange, yellow, lime, cyan, violet"),
               ("MONO", "Glow Color", "All of them in the glow colour")),
        default="PSYCHEDELIC", update=_sync)
    echo_count: IntProperty(name="Copies", default=5, min=2, max=8, update=_sync,
                            description="How many copies swell out of her")
    echo_spread: FloatProperty(name="Spread", default=0.6, min=0.1, soft_max=2.0, update=_sync,
                               description="How much larger than her the outermost copy grows (0.6: 1.6 times as "
                                           "large)")
    echo_length: FloatProperty(name="Echo Time", default=1.5, min=0.2, soft_max=6.0, update=_sync,
                               description="Seconds before the big moment the copies start to swell out of her (they "
                                           "gather back into her over seven tenths of that after it)")
    shadow_length: FloatProperty(name="Shadow Time", default=2.5, min=0.2, soft_max=10.0, update=_sync,
                                 description="Seconds before the big moment she is pressed onto the screen (or from "
                                             "the start of the transformation, when that is later)")

    # --- 1.11: the camera and time at the big moment
    moment_at: EnumProperty(
        name="Moment At",
        items=(("SWAP", "The Swap", "The camera move, the time warp, the impact frames and the picture's look come at "
                                    "the swap, or the new outfit complete (or as a move of the dance sets the front "
                                    "off)"),
               ("FACE", "Her Face", "They come as the front reaches her face instead (1.28): the goo covers it and the "
                                    "symbiote's eyes open (found by her eye bones; the front must get there: Face* and "
                                    "Eye* out of the lock patterns). Back to the swap when it never does")),
        default="SWAP", update=_sync,
        description="Where the big moment the picture is cut on falls")
    cue_markers: BoolProperty(name="Timeline Markers", default=True, update=_sync,
                              description="Mark the moments on the timeline: the front setting off, the big moment, "
                                          "the roar, the mask splitting, the goo snapping back, the creature turning "
                                          "back, each body part of the armour clicking on (to put sounds and cuts on; "
                                          "they switch no camera)")
    shot_enable: BoolProperty(name="Camera Move", default=False, update=_sync,
                              description="The camera moves at the big moment (the swap, or the new outfit complete): "
                                          "a camera of the add-on rides on the scene camera or circles the dancer and "
                                          "timeline markers switch to it just for the move; the scene camera's own "
                                          "animation is not touched")
    shot_style: EnumProperty(
        name="Move",
        items=(("WHIP", "Whip Pan", "The camera swings away fast, the picture smears and swings back in: the outfits "
                                    "swap in the blur (the whip pan of outfit change videos)"),
               ("ROLL", "Roll", "The picture spins away round its middle and back in, the outfits swapping in the "
                                "spin"),
               ("PUNCH", "Zoom Punch", "A sudden zoom in on the dancer at the moment, smeared outwards, then back"),
               ("CLOSEUP", "Push In on Her Face", "The camera pushes in on her face over the half second before the "
                                                  "moment (her head a third of the picture), stays on it for Move "
                                                  "Time, following her head, and eases back out (1.28; the "
                                                  "symbiote's eyes, grin and the mask splitting: Moment At her face)"),
               ("DOLLY", "Dolly Zoom", "The camera backs away while it zooms in, so the dancer stays the same size and "
                                       "the world behind stretches away, then comes back (Vertigo)"),
               ("ORBIT", "Orbit", "The camera circles the dancer round the moment and comes back where it was (with "
                                  "Freeze: bullet time)"),
               ("CUTS", "Ultimate Cuts", "Quick cuts round the moment, like a game's ultimate: a low angle pushing in, "
                                         "the eyes close up (riding on the head), then a wide shot from above as the "
                                         "outfits swap, and back to the scene camera"),
               ("RISE", "Rising Reveal", "Close up on the front, the camera tilts up the body with it from the feet "
                                         "to the head (pausing where the front pauses), then pulls back to show all "
                                         "of her (a VTuber's new outfit shown part by part; pair it with Sweep Up)"),
               ("EARTH", "Out to the Earth", "The camera rises over the dancer faster and faster, looking down, bursts "
                                             "through the clouds and out into space, where the whole Earth lies "
                                             "below; the outfits swap out there and it dives back down to her (the "
                                             "Earth zoom of short videos)"),
               ("PUPIL", "Into the Eye", "The camera flies at her face and into the eye nearer to it, a black iris "
                                         "closing over the picture; the outfits swap in the dark and it comes back "
                                         "out (Eyes In)"),
               ("OVERHEAD", "Overhead", "The camera rises over her head and looks straight down for the change, then "
                                        "comes back down (the ceiling-fan shot; Move Time)")),
        default="WHIP", update=_sync)
    shot_length: FloatProperty(name="Move Time", default=2.0, min=0.2, soft_max=10.0, update=_sync,
                               description="How long the dolly zoom, the orbit, the cuts and the journeys out to the "
                                           "Earth and into the eye take, and how long the push-in stays on her face, "
                                           "in seconds")
    shot_angle: FloatProperty(name="Orbit Angle", default=360.0, min=-1080.0, max=1080.0, update=_sync,
                              description="How far the camera goes round the dancer, in degrees (a whole turn comes "
                                          "back to where it started)")
    time_warp: EnumProperty(
        name="Time",
        items=(("NONE", "As It Is", "The dance goes on as it is"),
               ("FREEZE", "Freeze", "The dance stands still round the moment (hair and skirts hang in the air) while "
                                    "the transformation goes on, then catches up with the music (bullet time)"),
               ("SLOW", "Slow Motion", "The dance slows to a quarter round the moment, then speeds up to catch up with "
                                       "the music (the velocity edit of short videos)"),
               ("TWOS", "On Twos", "Round the moment every pose is held for two frames, like stop motion"),
               ("REWIND", "Rewind and Replay", "A beat after the moment the picture rewinds like a tape, the "
                                               "transformation flying back off her, then plays it again slowly (over "
                                               "Time Span) and fast-forwards to catch up with the music (the replay "
                                               "of Space Sheriff Gavan's 0.05-second suit-up: a short transformation "
                                               "suits it)")),
        default="NONE", update=_sync,
        description="Freeze or slow the dance round the big moment: its motion is put into an NLA strip whose time is "
                    "keyed (removing the effect puts it back); the rigid bodies are slowed with it")
    warp_length: FloatProperty(name="Time Span", default=1.2, min=0.1, soft_max=6.0, update=_sync,
                               description="How long the dance stands still, slows or goes on twos, in seconds")
    warp_effect: BoolProperty(name="Transformation Slows Too", default=False, update=_sync,
                              description="The transformation stands still, slows down or goes on twos with the dance "
                                          "(1.30): its front, the symbiote's goo, eyes, grin and roar crawl through "
                                          "the moment and reach it on the same frame (the camera move and the impact "
                                          "frames stay on it), a little faster just before; after it they stay that "
                                          "much behind instead of rushing to catch up. Not with a finishing pose")

    # --- 1.11: cartoon physics
    toon_style: EnumProperty(
        name="Cartoon Physics",
        items=(("NONE", "None", "The body keeps its shape"),
               ("SQUASH", "Squash and Bounce", "At the big moment the body squashes flat as if pressed from above, the "
                                               "outfits swap when it is flattest, and it bounces back up, wobbling "
                                               "(Pika's Squish; pair it with All at Once)"),
               ("PAPER", "Paper Flip", "The body presses into a sheet of paper facing the camera that turns over, the "
                                       "old outfit on one side and the new one on the other, and puffs back out "
                                       "(Paper Mario; pair it with All at Once)"),
               ("CARD", "Card Flip", "The same on a magic card, which turns over with the dancer (a tarot or trading "
                                     "card; pair it with All at Once)")),
        default="NONE", update=_sync)
    float_up: BoolProperty(name="Float Up", default=False, update=_sync,
                           description="The dancer floats up off the floor while the transformation runs, bobbing, "
                                       "and lands at the big moment (a magical girl's transformation; a driver lifts "
                                       "the old model's armature, removed with the effect)")
    float_height: FloatProperty(name="Float Height", default=0.12, min=0.0, soft_max=1.0, subtype="FACTOR",
                                update=_sync, description="How high the dancer floats, a share of the model height")
    body_grow: FloatProperty(name="Taller and Stronger", default=0.0, min=0.0, soft_max=2.0, update=_sync,
                             description="At the big moment the dancer grows a little taller (3% at 1) and broader "
                                         "in the chest and shoulders (6% at 1) over half a second (He-Man's first "
                                         "change); 0 is off. Removing the effect puts her back")

    # --- 1.11: the picture's look round the big moment
    look_style: EnumProperty(
        name="Picture Look",
        items=(("NONE", "None", "The picture stays as it is"),
               ("SILHOUETTE", "Silhouette", "The dancer turns into a black silhouette with a bright rim against a flat "
                                            "colour, and the outfits swap inside it (as in magical girl anime)"),
               ("ACCENT", "Only the Dancer in Colour", "The picture drains to black and white, all but the dancer "
                                                       "(a colour splash on the drop; Honkai: Star Rail's Acheron)"),
               ("SONG", "Old Painting", "The picture turns into an old Chinese painting: the dancer painted in ink on "
                                        "blank yellowed silk, ink lines round her, a mounting and a red seal (pair "
                                        "it with On Twos)"),
               ("PIXEL", "Pixelated", "The dancer breaks up into big blocks of colour, biggest at the moment the "
                                      "outfits swap behind them, then sharp again (像素打码; pair it with All at "
                                      "Once)"),
               ("PLAIN", "Plain Before", "The picture flat, washed out and a little cold for Look Time before the "
                                         "big moment, then it cuts to its full colour as the outfits swap (反差 A/B "
                                         "side: plain face and flat light, a wave of the hand, glamour)"),
               ("DITHER", "1-Bit Dither", "A band sweeps across the picture from corner to corner while the wave "
                                          "crosses her (Look Time is not used): in it the picture turns to 1-bit "
                                          "dots, two tones in an ordered dither, as on an old screen (pair it with "
                                          "an edge that sweeps across too)"),
               ("ASCII", "ASCII Characters", "A band sweeps across the picture from corner to corner while the wave "
                                             "crosses her (Look Time is not used): in it the picture turns into "
                                             "green characters on black, denser where it is brighter")),
        default="NONE", update=_sync,
        description="A look the picture takes round the big moment, made in the compositor (each turns on Cryptomatte "
                    "for the view layer to find the dancer); removing the effect takes it out")
    look_length: FloatProperty(name="Look Time", default=1.0, min=0.1, soft_max=6.0, update=_sync,
                               description="How long the look lasts, in seconds (a little of it before the moment)")
    look_color: FloatVectorProperty(name="Backdrop", subtype="COLOR", size=3, min=0.0, max=1.0,
                                    default=(1.0, 0.08, 0.03), update=_sync,
                                    description="The flat colour behind the silhouette")

    # --- 1.11: the dance drawn in the air
    trail_enable: BoolProperty(name="Dance Ribbons", default=False, update=_sync,
                               description="Ribbons trail from the dancing hands while the transformation runs. Building "
                                           "plays the dance and records where the hands go, so the ribbons follow every "
                                           "move (build again after moving the model). With the path Where the Hands "
                                           "Sweep, silk changes the outfit wherever it sweeps")
    trail_style: EnumProperty(
        name="Ribbons",
        items=(("LIGHT", "Trails of Light", "Thin lines of light in the glow color, like light sticks in a long "
                                            "exposure"),
               ("SLEEVE", "Water Sleeves", "Long white silk sleeves of Chinese opera (水袖) that hang, sway and "
                                           "flutter"),
               ("SASH", "Red Silk Sash", "Red silk with gold hems, like Ne Zha's sash (混天绫)"),
               ("PETALS", "Petals", "Petals strewn along the way the hands go, drifting down")),
        default="LIGHT", update=_sync)
    trail_feet: BoolProperty(name="Feet Too", default=False, update=_sync,
                             description="Ribbons trail from the feet as well")
    trail_length: FloatProperty(name="Ribbon Length", default=0.6, min=0.05, soft_max=3.0, update=_sync,
                                description="How much of the way the hands went the ribbons show, in seconds")
    trail_width: _distance("Trail Width", "How wide the silk is at the hand, from its middle to a hem (a trail of "
                                           "light is far thinner)", 1.0)
    trail_strength: FloatProperty(name="Ribbon Brightness", default=4.0, min=0.0, soft_max=30.0, update=_sync,
                                  description="How brightly the trails of light shine (the silk glows a little with "
                                              "it)")
    step_flowers: BoolProperty(name="Flowers Underfoot", default=False, update=_sync,
                               description="Wherever a foot comes down while the transformation runs, a lotus opens on "
                                           "the floor and a ripple spreads (步步生莲)")
    step_style: EnumProperty(
        name="Underfoot",
        items=(("LOTUS", "Lotus", "A lotus opens at every step and closes again after a while"),
               ("SEAL", "Seal of Light", "A star in two rings of light lights up at every step")),
        default="LOTUS", update=_sync)

    # --- lightning
    arc_enable: BoolProperty(name="Lightning Arcs", default=False, update=_sync,
                             description="Jagged arcs of electricity crackle along the edge, new ones every frame "
                                         "(Thor, Shazam; uses the glow color)")
    arc_count: IntProperty(name="Arc Count", default=40, min=0, soft_max=300, update=_sync,
                           description="About how many arcs crackle at a time where the edge crosses the body")
    arc_length: _distance("Arc Length", "How long an arc is", 1.0)
    arc_reach: _distance("Arc Reach", "How far to either side of the edge the arcs crackle", 0.6)
    arc_thickness: _distance("Arc Thickness", "Radius of the arcs", 0.015, soft_max=0.2)
    arc_strength: FloatProperty(name="Arc Glow", default=12.0, min=0.0, soft_max=100.0, update=_sync)
    arc_strike: BoolProperty(name="Lightning Bolt", default=True, update=_sync,
                             description="A bolt of lightning comes down on the start point as the transformation "
                                         "begins; with the compositor's white flash the picture flashes white then "
                                         "(as bright as the finale's White Flash)")

    # --- how the new outfit arrives
    entrance: EnumProperty(
        name="New Outfit Entrance",
        items=(("GROW", "Grow at the Edge", "The new outfit grows where the edge passes (the tutorial's method)"),
               ("ASSEMBLE", "Fly In", "The new outfit arrives in pieces that fly in and click into place"),
               ("CLAMP", "Front and Back Halves",
                "The new outfit forms in two halves in glowing frames in front of and behind the body, which slide in "
                "and clamp shut with a flash; the old outfit goes at that moment (Kamen Rider Build)"),
               ("GHOSTS", "Converging Ghosts",
                "Copies of the new outfit stand around the body and converge into it; where they meet the outfit is "
                "there and the old one goes (Kamen Rider Decade; see-through with the hologram on)"),
               ("SCALES", "Flipping Scales",
                "Both outfits break into scales that turn over in a wave where the edge passes, the old outfit on one "
                "side of every scale and the new one on the other (Mystique); the old outfit leaves this way too"),
               ("EVOLVE", "Evolution Flash",
                "No edge: the body glows up and the two outfits show in turn, faster and faster and brighter and "
                "brighter until they are pure light, then the new one stays (Pokemon's evolution; uses the glow color "
                "and the edge glow strength)"),
               ("POOF", "Smoke Puff", "No edge: a puff of white smoke bursts out of the body and hides it while the "
                                      "outfits swap, then drifts up and thins out (a ninja's transformation)"),
               ("SHADOW", "Rise from the Shadow",
                "No edge: the body sinks into its own black shadow on the floor, head first, and the new outfit stands "
                "up out of it, feet first"),
               ("BEAM", "Transporter Beam",
                "No edge: a column of light comes down round the body with sparkles drifting up and down in it; the "
                "old outfit shimmers away and the new one shimmers in (Star Trek; uses the glow color, the sparkles "
                "the particle color)"),
               ("SWAP", "All at Once", "No edge: the outfits swap all at once at the moment (pair it with a flash, "
                                       "flames, impact frames or Start On: Turn Away)"),
               ("LOTUS", "Lotus Bud",
                "No edge: big petals grow up from the floor and close into a bud round the body, the outfits swap "
                "inside it with a flash, then it opens out and sinks away (Ne Zha 2's lotus; the petals use the "
                "particle color, their rim the glow color)"),
               ("GIANT", "Dharma Form",
                "No edge: a giant golden copy of the dancer in the new outfit forms behind her from the floor up and "
                "dances along; at the moment it shrinks and dives into her and the outfits swap (法相, the Investiture "
                "of the Gods' 法天象地; frame wide enough to see it)"),
               ("SPLATS", "Out of the Splat Storm", "The new outfit comes down out of a storm of soft dots of its own "
                                                    "colours (Storm), big and blurred to small and sharp, and is "
                                                    "there where they land"),
               ("BLOCKS", "Blocks Fall into Place", "The new outfit's toy bricks fall straight down into place on a "
                                                    "grid, and it is there where they land"),
               ("ARMS", "Three Heads, Six Arms",
                "No edge: golden copies of the dancer's arms open out about her shoulders one pair after another like "
                "a peacock's tail, heads turn out to either side; the outfits swap with a flash when all are open, "
                "then they fold back (三头六臂·千手开屏, Ne Zha 2; needs an MMD skeleton)")),
        default="GROW", update=_sync)
    spirit_scale: FloatProperty(name="Giant Size", default=2.5, min=1.0, soft_max=6.0, update=_sync,
                                description="How many times the dancer's size the Dharma form stands")
    spirit_distance: FloatProperty(name="Giant Distance", default=0.6, min=0.0, soft_max=3.0, subtype="FACTOR",
                                   update=_sync,
                                   description="How far behind the dancer it stands (away from the camera), a share of "
                                               "her height")
    arm_pairs: IntProperty(name="Arm Pairs", default=2, min=1, max=8, update=_sync,
                           description="How many pairs of arms open out (2: six arms; 8: a thousand hands fanning out)")
    arm_spread: FloatProperty(name="Arm Spread", default=0.6, min=0.05, max=1.6, subtype="ANGLE", update=_sync,
                              description="The angle between neighbouring arms (they open up and down in turn)")
    arm_heads: BoolProperty(name="Three Heads", default=True, update=_sync,
                            description="A head turns out to either side of the dancer's own")
    spirit_color: FloatVectorProperty(name="Spirit Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                      default=(1.0, 0.68, 0.22), update=_sync,
                                      description="Colour of the spirit self (golden light)")
    spirit_glow: FloatProperty(name="Spirit Glow", default=2.0, min=0.0, soft_max=20.0, update=_sync,
                               description="How brightly the spirit self shines")
    lotus_petals: IntProperty(name="Petal Count", default=8, min=3, max=32, update=_sync,
                              description="How many petals in each of the lotus's two rings")
    beam_sparkles: IntProperty(name="Beam Sparkles", default=250, min=0, soft_max=2000, update=_sync,
                               description="How many sparkles drift up and down in the column of light")
    beam_strength: FloatProperty(name="Beam Glow", default=2.0, min=0.0, soft_max=20.0, update=_sync,
                                 description="Brightness of the column of light")
    smoke_count: IntProperty(name="Smoke Puffs", default=120, min=1, soft_max=2000, update=_sync,
                             description="About how many balls of smoke the puff is made of")
    smoke_style: EnumProperty(
        name="Smoke Style",
        items=(("WHITE", "White Smoke", "Soft white smoke (the ninja's puff)"),
               ("BOOM", "Toon Explosion", "A cartoon explosion: balls of fire, white-hot in the middle, yellow and "
                                          "orange round it, which burn out into black smoke after the moment, a "
                                          "flash of orange light from inside (卡通爆炸)")),
        default="WHITE", update=_sync)
    smoke_size: _distance("Smoke Size", "How big the balls of smoke are", 1.8)
    shadow_dir: FloatVectorProperty(name="Light Direction", subtype="XYZ", size=3, default=(0.35, 0.55, -1.0),
                                    update=_sync,
                                    description="World direction the light falls in, which casts the shadow the body "
                                                "sinks into (it must point down)")
    reactor: BoolProperty(name="Reactor Start", default=False, update=_sync,
                          description="The suit around the start point(s) is there first, glowing and pulsing like an "
                                      "arc reactor, and the rest flows out of it (Mark 50; uses the glow color)")
    reactor_size: _distance("Reactor Size", "How big the glowing patch at each start point is", 0.6)
    plates: BoolProperty(name="Armor Plates", default=False, update=_sync,
                         description="Behind the edge the new outfit's plates rise off the body one by one and settle "
                                     "back into place (Mark 50)")
    plate_size: _distance("Plate Size", "How big the plates are", 0.7)
    plate_lift: _distance("Plate Lift", "How far a plate rises", 0.25, min_value=-10.0)
    plate_width: _distance("Plate Width", "How far the edge moves on while a plate rises and settles", 1.6)
    # 1.39: awakening (the Unicorn Gundam's Destroy Mode): the plates stay up, light in the seams between them
    plate_awaken: BoolProperty(name="Awakening", default=False, update=_sync,
                               description="At the big moment every armor plate pushes out a little and stays up, the "
                                           "armour opening up (the Unicorn Gundam's Destroy Mode); with Seam Glow "
                                           "light shines from the seams between")
    seam_glow: FloatProperty(name="Seam Glow", default=0.0, min=0.0, soft_max=50.0, update=_sync,
                             description="Light shining through the seams of the new outfit from the big moment on, "
                                         "seen between raised plates (the Unicorn Gundam's red light; 0: none)")
    seam_color: FloatVectorProperty(name="Seam Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                    default=(1.0, 0.06, 0.04), update=_sync,
                                    description="Colour of the light in the seams")
    seam_depth: _distance("Seam Depth", "How far under the new outfit the light in its seams is", 0.04, soft_max=1.0)
    scale_size: _distance("Scale Size", "How big the scales are", 0.5)
    flip_width: _distance("Flip Width", "How far the edge moves while one scale turns over: wider means slower, "
                                        "with more scales turning at once", 1.5)
    clamp_distance: _distance("Slide Distance", "How far in front of and behind the body the halves form", 5.0,
                              soft_max=50.0)
    ghost_count: IntProperty(name="Ghost Count", default=6, min=1, max=32, update=_sync,
                             description="How many copies of the new outfit converge")
    ghost_distance: _distance("Ghost Distance", "How far from the body the copies stand", 5.0, soft_max=50.0)
    piece_size: _distance("Piece Size", "Size of the pieces the outfits break into (fly in / cast off)", 1.2)
    fly_distance: _distance("Fly Distance", "How far away the pieces start", 5.0, soft_max=50.0)
    fly_range: _distance("Fly Range",
                         "How far ahead of the edge a piece takes off: larger means a longer flight", 1.6)
    # 1.39: mini armour (迷你装甲展开): the pieces come out of a pack (a case, a fruit, an egg) or through glowing rings
    fly_from: EnumProperty(
        name="Fly From",
        items=(("AROUND", "All Around", "Each piece from out beyond the body along its own way (the pieces gather "
                                        "like iron filings to a magnet)"),
               ("PACK", "A Pack", "All the pieces come out of a small pack (Pack Place): the new outfit folded up "
                                  "small in it, each piece flying out folded and small and unfolding to its full size "
                                  "just before it clicks on (Iron Man's suitcase suit, mini armour)"),
               ("RING", "Glowing Rings", "The pieces come out through glowing rings (Pack Place: a halo above the "
                                         "head, ripples in the air behind her, a circle on the floor), full size, as "
                                         "if out of another world (Garo's armour, the Gate of Babylon)"),
               ("HINGE", "Flip On", "No flight: each piece swings onto her about its edge nearest where the edge "
                                    "comes from, from far over, like the panels of a Transformer (bigger pieces look "
                                    "best)")),
        default="AROUND", update=_sync)
    pack_place: EnumProperty(
        name="Pack Place",
        items=(("BACK", "Behind Her", "Behind her back, going with her (a backpack; ripples in the air behind her)"),
               ("ABOVE", "Above the Head", "Over her head, going with her (Gaim's fruit; Garo's halo)"),
               ("CASE", "By the Feet", "On the floor beside her feet where she stands at the start, staying there (a "
                                       "suitcase)"),
               ("HAND", "In the Hand", "In her right palm, going with the hand (a summoned weapon or bracelet)"),
               ("CHEST", "On the Chest", "On her chest, going with her (a pendant, a brooch: Symphogear)"),
               ("FLOOR", "Under the Feet", "On the floor under her, going with her (a magic circle)")),
        default="BACK", update=_sync)
    pack_shell: EnumProperty(
        name="Pack Shell",
        items=(("NONE", "None", "No shell: the folded pieces show where they are"),
               ("CASE", "Metal Case", "A metal case that glows and bursts open as the first pieces fly out"),
               ("FRUIT", "Fruit", "A glowing fruit that splits open in segments (Gaim's Lockseeds)"),
               ("EGG", "Egg", "A shell that cracks and falls apart (Kamen Rider MY-TH's egg)")),
        default="CASE", update=_sync)
    pack_scale: FloatProperty(name="Pack Scale", default=0.15, min=0.02, max=1.0, subtype="FACTOR", update=_sync,
                              description="How small the new outfit is folded up in the pack (a share of its size)")
    pack_fold: FloatProperty(name="Fold Angle", default=math.radians(90.0), min=0.0, max=math.radians(180.0),
                             subtype="ANGLE", update=_sync,
                             description="How far the pieces are folded while they fly; they unfold just before they "
                                         "click on")
    pack_size: _distance("Pack Size", "How big the pack's shell is (or the rings)", 3.0, soft_max=20.0)
    ring_count: IntProperty(name="Portal Rings", default=1, min=1, max=12, update=_sync,
                            description="How many rings the pieces come through (more: ripples spread over a wall of "
                                        "air)")
    lock_flash: FloatProperty(name="Lock Flash", default=0.0, min=0.0, soft_max=10.0, update=_sync,
                              description="Each piece flashes as it clicks into place, fading fast (0: none)")
    # 1.49: a belt wrapping round her first
    belt_enable: BoolProperty(name="Belt Wraps First", default=False, update=_sync,
                              description="Just before the change sets off a band of light grows out of a buckle at "
                                          "the front of her waist both ways round her and closes at her back, the "
                                          "buckle flashes (a transformation belt; start the front at her waist: Start "
                                          "Point on a bone, the lower body)")
    belt_glow: FloatProperty(name="Belt Glow", default=4.0, min=0.0, soft_max=30.0, update=_sync,
                             description="How brightly the belt glows (the glow colour)")
    # 1.44: how the pieces land, sparks and the picture shaking as they lock
    land_moves: BoolProperty(name="Landing Moves", default=False, update=_sync,
                             description="Over the last part of their flight the pieces go on as armour does: those "
                                         "of her chest, belly and hips close in from her sides, those of her arms "
                                         "and legs slide on along the limb from beyond its end, those of her head "
                                         "and neck click down onto it from a tilt (Saint Seiya's cloth)")
    lock_sparks: IntProperty(name="Lock Sparks", default=0, min=0, max=12, update=_sync,
                             description="Sparks fly off each piece as it clicks into place: how many (0: none)")
    lock_shake: FloatProperty(name="Lock Shake", default=0.0, min=0.0, soft_max=12.0, update=_sync,
                              description="The picture shakes by up to this many pixels as the pieces click into "
                                          "place, harder when many land together (0: none; the compositor)")
    lock_steam: IntProperty(name="Lock Steam", default=0, min=0, max=6, update=_sync,
                            description="A hiss of white steam comes out of the bigger pieces just after they click "
                                        "into place, clearing fast: how many puffs each (0: none)")
    lock_steam_size: _distance("Steam Puff Size", "How big a puff of the lock steam grows", 0.6)
    chunk_force: _distance("Chunk Force", "How hard the old outfit's chunks are thrown off", 3.0, soft_max=50.0)

    # --- dark undersuit under the new outfit's final look
    layer_enable: BoolProperty(name="Dark Undersuit", default=False, update=_sync,
                               description="The new outfit first forms as a dark undersuit at the edge and takes on "
                                           "its own look a little behind it, along a second glowing seam "
                                           "(Mark 50 style)")
    layer_width: _distance("Undersuit Width", "How far the final look trails behind the edge", 2.0)
    layer_stay: BoolProperty(name="Undersuit Stays", default=False, update=_sync,
                             description="The undersuit never turns into the final look: the new outfit stays the "
                                         "dark undersuit, or the symbiote's goo (she becomes the symbiote: a copy of "
                                         "the same model makes a new outfit)")
    layer_wait: BoolProperty(name="Final Look Waits", default=False, update=_sync,
                             description="The final look waits until all of the undersuit is on, then runs over her "
                                         "from where the change set off along the glowing seam, as if power came on "
                                         "(Gundam SEED's phase shift armour); Undersuit Width counts only when it is "
                                         "wider still")
    layer_color: FloatVectorProperty(name="Undersuit Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(0.02, 0.022, 0.026), update=_sync)
    layer_lines: FloatProperty(name="Undersuit Lines", default=1.5, min=0.0, soft_max=20.0, update=_sync,
                               description="Glow of the fine web of lines on the undersuit (glow color; 0 = none)")
    layer_style: EnumProperty(
        name="Undersuit Style",
        items=(("NANO", "Nanotech", "Dark metal with a fine web of glowing lines"),
               ("GOO", "Symbiote Goo", "Wet black goo (the symbiote's goo color); the edge bulges out in lumps"),
               ("MUSCLE", "Muscle", "Wet red muscle, its fibres running up and down the body, a few pale tendons: "
                                    "the flesh that grows before the skin (a titan's body forming, synthetic "
                                    "muscles)")),
        default="NANO", update=_sync)

    # --- symbiote (Venom)
    venom_enable: BoolProperty(name="Symbiote", default=False, update=_sync,
                               description="Black goo takes the outfit over (Venom): tendrils crawl ahead of the edge "
                                           "and sticky strands stretch across gaps. They stick to the body while it "
                                           "dances. Pair it with the undersuit's Symbiote Goo style")
    # 1.42: the same tendrils as muscle fibres
    venom_look: EnumProperty(
        name="Tendril Look",
        items=(("GOO", "Goo", "Tendrils and strands of wet goo"),
               ("FIBRES", "Muscle Fibres", "Thin red-and-white muscle fibres lying on her instead: they shoot along "
                                           "her limbs and wind round them (Coiling Tendrils), and the new outfit "
                                           "closes over them (a body built of synthetic muscle). Best without strands, "
                                           "webbing, feelers and pulse; Goo Color is their red")),
        default="GOO", update=_sync)
    venom_tendrils: IntProperty(name="Tendril Count", default=160, min=0, soft_max=600, update=_sync,
                                description="About how many tendrils grow over the outfit (each may branch); on a "
                                            "model in many pieces, over its biggest piece and as densely over the "
                                            "others (1.34)")
    venom_length: _distance("Tendril Length", "How long a tendril grows", 2.0)
    venom_thickness: _distance("Tendril Thickness", "Radius of the tendrils (strands are thinner)", 0.06,
                               soft_max=0.5)
    venom_speed: FloatProperty(name="Tendril Speed", default=3.0, min=0.5, soft_max=5.0, update=_sync,
                               description="How many times faster than the edge the tendrils crawl, so they run "
                                           "ahead of it")
    venom_strands: IntProperty(name="Strand Count", default=60, min=0, soft_max=400, update=_sync,
                               description="About how many sticky strands stretch across gaps (armpits, between the "
                                           "legs, skirt and legs ...); they sag, thin out and snap (on a model in "
                                           "many pieces: on its biggest piece, as many for their size on the others)")
    venom_webs: BoolProperty(name="Webbing", default=True, update=_sync,
                             description="A web of goo fills the fork where a tendril branches")
    venom_color: FloatVectorProperty(name="Goo Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(0.006, 0.006, 0.009), update=_sync,
                                     description="Color of the tendrils, strands and the goo undersuit")
    venom_metallic: FloatProperty(name="Goo Metallic", default=0.0, min=0.0, max=1.0, subtype="FACTOR", update=_sync,
                                  description="Turns the goo (tendrils, strands, goo undersuit, black veins) into "
                                              "liquid metal: 1 with a silver color is the T-1000")
    # (1.27)
    venom_coil: FloatProperty(name="Coiling Tendrils", default=0.35, min=0.0, max=1.0, subtype="FACTOR", update=_sync,
                              description="Share of the tendrils that corkscrew round the limbs and the body instead "
                                          "of crawling straight ahead (the tendrils are traced again)")
    venom_feelers: BoolProperty(name="Feelers", default=True, update=_sync,
                                description="Short thin feelers branch off each tendril near its tip (the tendrils "
                                            "are traced again)")
    venom_pulse: FloatProperty(name="Goo Pulse", default=1.0, min=0.0, soft_max=2.0, update=_sync,
                               description="How alive the goo is: bulges are pumped along the tendrils towards their "
                                           "tips, the tips flick about, veins throb under the goo coat (0: still)")
    venom_sheen: FloatProperty(name="Oily Sheen", default=0.6, min=0.0, soft_max=1.0, subtype="FACTOR", update=_sync,
                               description="A thin oily rainbow (deep blue, violet, teal) on the goo where it turns "
                                           "away from the camera, like oil on wet tar (0 for liquid metal)")
    venom_drips: BoolProperty(name="Drips", default=True, update=_sync,
                              description="A drop of goo falls when a strand snaps")
    venom_eyes: BoolProperty(name="Symbiote Eyes", default=False, update=_sync,
                             description="While the goo coat covers her head two big white eyes open on it, tilted "
                                         "up and out like Venom's (the goo must reach her face: take Face* and Eye* "
                                         "out of the lock patterns; needs eye bones)")
    # (1.37) Evil Eyes (evil.py)
    venom_evil_eyes: BoolProperty(name="Evil Eyes", default=False, update=_sync,
                                  description="At the big moment the symbiote's eyes turn Evil Eye Color, "
                                              "spreading from their middle out, hotter there, glowing, then throb: "
                                              "the white eyes drawn on the goo (Symbiote Eyes), or a new model's own "
                                              "white eyes (found in its texture: a bright, colourless pair high on its "
                                              "head)")
    venom_evil_color: FloatVectorProperty(name="Evil Eye Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                          default=(1.0, 0.03, 0.015), update=_sync,
                                          description="The colour the eyes turn (their middle a little hotter)")
    venom_evil_glow: FloatProperty(name="Evil Eye Glow", default=3.5, min=0.0, soft_max=30.0, update=_sync,
                                   description="How brightly the eyes glow once they have turned")
    venom_evil_light: FloatProperty(name="Evil Eye Light", default=1.0, min=0.0, soft_max=5.0, update=_sync,
                                    description="The eyes light what is round them in their colour, her face, the "
                                                "teeth, the tongue: a small lamp in front of each, throbbing with it "
                                                "(0: none; 1.38)")
    venom_teeth: BoolProperty(name="Grin of Teeth", default=True, update=_sync,
                              description="With the eyes: a wide grin of white teeth opens under them a moment later")
    venom_fangs: BoolProperty(name="3D Fangs", default=True, update=_sync,
                              description="The grin's teeth as real fangs standing out of her face, interlocking, "
                                          "catching the light and parting with the jaws (the drawn ones become gums; "
                                          "1.33)")
    venom_hair: BoolProperty(name="Swallows Her Hair", default=True, update=_sync,
                             description="With the eyes: the goo runs up her hair and reels it into her head, a "
                                         "smooth black head like Venom's (a dome of goo rounds it off where the "
                                         "model has no skull under its hair); it comes out again as the goo snaps "
                                         "back. Her hair: materials with hair, 髪 or 发 in their names (1.34)")
    # (1.36) the new outfit is another model with a skeleton of its own (become.py)
    become_fit: BoolProperty(name="Fit to Old Model", default=False, update=_sync,
                             description="The new outfit is another model with a skeleton of its own (a creature she "
                                         "turns into: give it the same dance): while it transforms it is sized to "
                                         "the old model, its head as high as hers, and stands where she stands")
    become_rise: FloatProperty(name="Rises To", default=1.0, min=0.3, soft_max=2.0, update=_sync,
                               description="At the big moment the new model grows to this many times that size, its "
                                           "feet on the floor (1: it stays as it is; it needs a skeleton of its own)")
    become_rise_time: FloatProperty(name="Rise Time", default=0.8, min=0.05, soft_max=5.0, update=_sync,
                                    description="Seconds the new model takes to rise")
    become_roar: BoolProperty(name="New Model Roars", default=False, update=_sync,
                              description="At the big moment the new model throws its head back and its tongue "
                                          "lashes, for Roar Time seconds (its own tongue: bones with tongue or 舌 in "
                                          "their names)")
    become_swell: BoolProperty(name="Swells Out of Her", default=False, update=_sync,
                               description="The new model comes out of the old one where the front passes: each part "
                                           "of it starts where the same part of her is, as thick as she is, and "
                                           "swells out to its own place and size behind the edge (Swell Width), some "
                                           "parts sooner, a little past it and back; all of it by the big moment (its "
                                           "bones named as hers, as MMD models' are; 1.38)")
    become_swell_width: _distance("Swell Width", "How far behind the edge the new model has swollen out to its own "
                                                 "shape (wide: its body bulks up as the goo climbs it)", 7.0)
    # 1.47: her shadow changes first
    umbra_enable: BoolProperty(name="Shadow Changes First", default=False, update=_sync,
                               description="For a few seconds before the big moment the shadow she throws is already "
                                           "the new model's while she still dances as herself (Werewolf by Night; a "
                                           "new model with a skeleton of its own and the same dance)")
    umbra_lead: FloatProperty(name="Shadow Lead", default=2.5, min=0.1, soft_max=10.0, update=_sync,
                              description="Seconds before the big moment her shadow changes")
    umbra_wall: BoolProperty(name="Wall and Light", default=False, update=_sync,
                             description="A wall behind her and a hard spot light in front of her, so the shadows fall "
                                         "on the wall")
    # 1.43: it drops from the sky
    become_from: EnumProperty(
        name="Comes",
        items=(("HER", "Out of Her", "Where the edge passes her (with Swells Out of Her: out of her body)"),
               ("SKY", "From the Sky", "It drops from the sky whole and lands where she stands at the big moment: she "
                                       "is gone that frame (a mech from the sky; give her old outfit Together at the "
                                       "End)")),
        default="HER", update=_sync)
    drop_height: FloatProperty(name="Drop Height", default=4.0, min=0.5, soft_max=10.0, update=_sync,
                               description="How high above her it starts falling (times her height)")
    drop_time: FloatProperty(name="Drop Time", default=0.9, min=0.1, soft_max=3.0, update=_sync,
                             description="Seconds it takes to fall, landing at the big moment")
    # 1.42: and back into her
    become_back: BoolProperty(name="Turns Back Into Her", default=False, update=_sync,
                              description="A while after the big moment the new model turns back into her: it "
                                          "shrinks back to her size and shape (her shape with Swells Out of Her), "
                                          "then it is gone from its hands, feet and head in to its chest while she "
                                          "comes back there, strands stretched between the two (Eren coming out of "
                                          "his titan)")
    become_back_after: FloatProperty(name="Turns Back After", default=3.0, min=0.0, soft_max=20.0, update=_sync,
                                     description="Seconds after the big moment it starts turning back")
    become_back_time: FloatProperty(name="Turning Back Time", default=1.2, min=0.2, soft_max=5.0, update=_sync,
                                    description="Seconds it takes to turn back into her")
    # 1.40: what grows out from under the skin before she changes (growth.py), lumps moving under her skin
    grow_horns: BoolProperty(name="Horns", default=False, update=_sync,
                             description="Two horns grow out of her head, curving back (a demon, Nezuko awakened)")
    grow_blades: EnumProperty(
        name="Out of the Forearms",
        items=(("NONE", "Nothing", "Nothing out of the forearms"),
               ("BLADE", "Bone Blades", "A blade of bone out of each forearm (Tokyo Ghoul)"),
               ("SAW", "Chainsaws", "A chainsaw out of each forearm, its teeth running, and one out of the forehead "
                                    "(Chainsaw Man)")),
        default="NONE", update=_sync)
    grow_plates: BoolProperty(name="Dorsal Plates", default=False, update=_sync,
                              description="Plates come up out of her back one after another up the spine, glowing in "
                                          "the glow colour and throbbing (Godzilla Minus One's atomic breath)")
    grow_eyes: IntProperty(name="Eyes", default=0, min=0, max=120, update=_sync,
                           description="Eyes opening all over her body and limbs, their irises glowing (Black Myth's "
                                       "Hundred-Eyed Daoist; 0: none)")
    grow_tail: BoolProperty(name="Grow a Tail", default=False, update=_sync,
                            description="A tail grows out of her lower back, swaying")
    grow_on: EnumProperty(
        name="Grow On",
        items=(("OLD", "On Her First", "They grow out of her a little ahead of the edge and go with her (the first "
                                       "signs of the monster)"),
               ("NEW", "On the New Outfit", "They grow out of the new outfit as the edge passes and stay")),
        default="OLD", update=_sync)
    grow_size: FloatProperty(name="Growth Size", default=1.0, min=0.2, soft_max=3.0, update=_sync,
                             description="How big what grows out is")
    grow_ahead: _distance("Grow Ahead", "How far ahead of the edge they have grown out (on her)", 2.0)
    grow_color: FloatVectorProperty(name="Horn Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                    default=(0.82, 0.77, 0.66), update=_sync,
                                    description="Colour of the horns, blades, plates and tail (bone)")
    grow_eye_color: FloatVectorProperty(name="Eye Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                        default=(1.0, 0.72, 0.12), update=_sync,
                                        description="Colour of the eyes' glowing irises")
    grow_glow: FloatProperty(name="Growth Glow", default=3.0, min=0.0, soft_max=30.0, update=_sync,
                             description="How brightly the plates and the irises glow")
    old_bulges: FloatProperty(name="Skin Bulges", default=0.0, min=0.0, soft_max=3.0, update=_sync,
                              description="Lumps move under the old outfit ahead of the edge, more and bigger the "
                                          "nearer it comes, before she swells (The Substance, The Howling; 0: none)")
    bulge_size: _distance("Bulge Size", "How big the lumps under the skin are", 1.6)
    # 1.45: the clouds part over her
    cloud_enable: BoolProperty(name="Clouds Part", default=False, update=_sync,
                               description="A ceiling of dark cloud over her turns slowly and opens a hole right over "
                                           "her head as the big moment comes, light pouring down through it onto her "
                                           "(Dragon Ball Super's god form)")
    cloud_color: FloatVectorProperty(name="Cloud Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(0.1, 0.11, 0.14), update=_sync)
    cloud_light: FloatProperty(name="Light From Above", default=1.0, min=0.0, soft_max=5.0, update=_sync,
                               description="How bright the light pouring through the hole is (the glow colour; 0: "
                                           "none)")
    # 1.46: wings unfolding from her back
    wings_enable: BoolProperty(name="Wings", default=False, update=_sync,
                               description="As the change reaches her shoulder blades two wings unfold from her back, "
                                           "their feathers growing out one after another from root to tip; once open "
                                           "they beat once (on the new outfit)")
    wings_style: EnumProperty(
        name="Wing Style",
        items=(("FEATHER", "Feathers", "White feathers (Wing Color), pale at their tips"),
               ("PETAL", "Petals", "Pink petals going white at their tips"),
               ("SEQUIN", "Sequins", "Glittering silver sequins"),
               ("GOLD", "Gold Leaf", "Gilded wings (Victoria's Secret 2026)"),
               ("BAT", "Bat Wings", "A bat's black webs")),
        default="FEATHER", update=_sync)
    wings_span: _distance("Wing Span", "How far each wing reaches out from her back", 11.0)
    wings_color: FloatVectorProperty(name="Wing Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(0.97, 0.96, 0.93), update=_sync)
    wings_glow: FloatProperty(name="Wing Glow", default=0.5, min=0.0, soft_max=10.0, update=_sync,
                              description="How brightly their rims glow (the glow colour)")
    wings_fall: BoolProperty(name="Fallen Angel", default=False, update=_sync,
                             description="Just before the big moment the wings fold up and open again after it as "
                                         "black bat wings (an angel turning into a little devil: give her horns and a "
                                         "tail in Monster Signs too)")
    # 1.43: steam off the new model
    steam_enable: BoolProperty(name="Body Steam", default=False, update=_sync,
                               description="Steam rises off the new model after the big moment for Steam Time "
                                           "seconds, and while it turns back into her (a titan's body steaming)")
    steam_time: FloatProperty(name="Steam Time", default=2.5, min=0.2, soft_max=10.0, update=_sync,
                              description="Seconds the steam rises after the big moment")
    steam_amount: IntProperty(name="Steam Puffs", default=150, min=1, soft_max=1000, update=_sync,
                              description="About how many puffs of steam rise off it in all")
    steam_size: _distance("Steam Size", "How big a puff of steam grows", 1.0)
    # 1.42: an eye in her palm; bones first, then the flesh (bones.py)
    grow_palm_eye: BoolProperty(name="Palm Eye", default=False, update=_sync,
                                description="A big eye opens in her right palm (Parasyte's Migi)")
    bones_first: BoolProperty(name="Bones First", default=False, update=_sync,
                              description="Glowing bones form inside her where the edge comes (spine, ribs, pelvis, "
                                          "the bones of her arms and legs, the skull: on the new outfit's skeleton) "
                                          "and the new outfit grows out over them as flesh (with the muscle "
                                          "undersuit: bone, then muscle, then skin; a titan's body forming)")
    flesh_width: _distance("Flesh Width", "How far behind the edge the flesh has grown out from the bones to the new "
                                          "outfit's full shape", 3.0)
    bone_glow: FloatProperty(name="Bone Glow", default=3.0, min=0.0, soft_max=20.0, update=_sync,
                             description="How brightly the bones glow (brighter as they form)")
    bone_color: FloatVectorProperty(name="Bone Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                    default=(1.0, 0.86, 0.62), update=_sync,
                                    description="Color of the bones and their glow")
    # 1.41: the splat storm and the blocks (Old Outfit Exit / New Outfit Entrance)
    dot_chance: FloatProperty(name="Dot Amount", default=0.5, min=0.02, max=1.0, subtype="FACTOR", update=_sync,
                              description="How many of the faces turn into a dot or a brick (a share of them)")
    dot_size: _distance("Dot Size", "How big the splat storm's dots and the bricks are", 0.35)
    dot_flight: _distance("Dot Flight", "How far the edge moves on while a dot or brick is on its way (longer: a "
                                        "longer storm)", 8.0)
    splat_motion: EnumProperty(
        name="Storm",
        items=(("TORNADO", "Tornado", "The dots swirl up round her, faster and wider as they go"),
               ("RAIN", "Rain", "The dots fall like rain"),
               ("BURST", "Burst Out", "The dots burst out from her")),
        default="TORNADO", update=_sync)
    splat_spin: FloatProperty(name="Storm Spin", default=6.0, min=0.0, soft_max=20.0, update=_sync,
                              description="How far round the tornado carries the dots (radians over a dot's flight)")
    splat_rise: _distance("Storm Height", "How high the tornado carries the dots, how far the rain falls and the "
                                          "burst throws them, how far the bricks fall", 8.0)
    # 1.41: the liquid glass lens (glass.py)
    glass_enable: BoolProperty(name="Liquid Glass", default=False, update=_sync,
                               description="Drops of thick clear glass slide along the edge as it sweeps over her, "
                                           "magnifying and bending her behind them, running together and splitting "
                                           "again (Apple's Liquid Glass on a body; a sweeping path: up, down, across "
                                           "...; EEVEE's refraction on)")
    glass_drops: IntProperty(name="Drops", default=3, min=1, max=12, update=_sync,
                             description="How many drops ride on the edge")
    glass_size: _distance("Drop Size", "How big the drops are at their biggest", 3.0)
    first_limb: EnumProperty(
        name="One Arm First",
        items=(("NONE", "No", "All of her in the edge's turn"),
               ("LEFT", "Left Arm", "Her left arm changes first, then a pause, then the rest of her (Parasyte)"),
               ("RIGHT", "Right Arm", "Her right arm changes first, then a pause, then the rest of her")),
        default="NONE",
        description="One arm changes first and stays changed while the rest of her waits (building time; not with "
                    "Sphere Growth)")
    venom_split: BoolProperty(name="Mask Splits Open", default=False, update=_sync,
                              description="With the eyes: the goo mask splits down the middle of her face and shows "
                                          "her own face through the gap (\"We are Venom\"); it closes again when the "
                                          "goo coat stays on")
    venom_split_after: FloatProperty(name="Splits After", default=1.2, min=0.0, soft_max=10.0, update=_sync,
                                     description="Seconds after the goo covers her eyes the mask splits open")
    venom_split_hold: FloatProperty(name="Stays Open", default=1.0, min=0.0, soft_max=10.0, update=_sync,
                                    description="Seconds the gap stays open before the mask closes again (0: for "
                                                "good); when the goo coat leaves anyway it just stays open")
    # (1.51) the hollow mask
    venom_mask_only: BoolProperty(name="Mask Only", default=False, update=_sync,
                                  description="With the eyes and Undersuit Stays: the goo stays on her face alone, a "
                                              "mask; over the rest of her it passes with the edge and the final look "
                                              "comes (Bleach's hollow mask: goo in bone white)")
    venom_mask_stripes: BoolProperty(name="Red Stripes", default=False, update=_sync,
                                     description="With the eyes: two red stripes down one cheek of the goo over her "
                                                 "face")
    # (1.29)
    venom_back: IntProperty(name="Back Tendrils", default=0, min=0, max=8, update=_sync,
                            description="Big tendrils grow out of her upper back once the goo has covered it, up and "
                                        "out, and lash about (Venom's back tentacles; 0: none; the tendrils are "
                                        "traced again)")
    venom_back_length: FloatProperty(name="Back Tendril Length", default=0.45, min=0.05, soft_max=1.0, update=_sync,
                                     description="How long the big tendrils off her back grow, a share of her height")
    venom_roar: BoolProperty(name="Roar", default=False, update=_sync,
                             description="With the eyes: after the grin the jaws part wide (two rows of teeth, dark "
                                         "red inside), a long tongue lolls out over her chin and sways and her head "
                                         "tilts back; the mask splits only after it (needs a head bone)")
    venom_roar_time: FloatProperty(name="Roar Time", default=1.4, min=0.3, soft_max=5.0, update=_sync,
                                   description="Seconds the roar lasts")
    venom_slime: BoolProperty(name="Slime Strands", default=True, update=_sync,
                              description="While it roars, strands of slime stretch between its jaws, thinner the "
                                          "more they stretch; some snap and pull back to the teeth (1.31); its tongue "
                                          "drools, and strands stretch across the mask as it splits open (1.33)")
    venom_retract: BoolProperty(name="Snaps Back", default=False, update=_sync,
                                description="The goo snaps back into her chest: in less than half a second it is "
                                            "gone, from her hands, feet and head inwards, the big tendrils whip back "
                                            "in and the growth goes; what is under the coat shows again (the coat "
                                            "stays on until then)")
    venom_retract_after: FloatProperty(name="Snaps Back After", default=4.0, min=0.0, soft_max=20.0, update=_sync,
                                       description="Seconds after the big moment the goo snaps back in")
    venom_inertia: FloatProperty(name="Inertia", default=1.0, min=0.0, soft_max=3.0, update=_sync,
                                 description="The tongue and the big tendrils off her back swing behind the way her "
                                             "head and her back move (1.30): her dance is played through once and a "
                                             "spring follows them, so any frame shows the same; 0: no swing")
    venom_whip: FloatProperty(name="Whip on the Beat", default=0.0, min=0.0, max=1.0, subtype="FACTOR", update=_sync,
                              description="The big tendrils off her back lash out on the first beat of every bar of "
                                          "the music, swing past and settle (Sync to Beat with the beats found)")

    # --- the old outfit's surface ahead of the edge
    old_surface: EnumProperty(
        name="Surface Ahead",
        items=(("NONE", "None", "The old outfit stays as it is until the edge reaches it"),
               ("VEINS", "Black Veins", "Black veins spread under the old outfit, which turns black just before the "
                                        "edge reaches it (symbiote)"),
               ("FROST", "Frost", "Frost creeps over the old outfit and freezes it to ice; ice crystals grow out of "
                                  "it"),
               ("CHAR", "Char", "The old outfit chars and smoulders, glowing cracks open just before it burns away "
                                "(uses the glow color)"),
               ("INK", "Ink Wash", "Ink spreads over the old outfit in patches and turns it into an ink wash painting "
                                   "of itself, soaking it dark right at the edge (uses the drawing's paper and ink "
                                   "colors)"),
               ("STONE", "Turn to Stone", "The old outfit turns to grey stone in patches and cracks open just before "
                                          "the edge reaches it (Medusa; with Cast Off and Together at the End the "
                                          "statue crumbles)"),
               ("GOLD", "Turn to Gold", "Liquid gold spreads over the old outfit and turns it into polished gold, a "
                                        "molten line where it spreads (King Midas; the surface color is the gold)"),
               ("SILK", "Silk Cocoon", "White silk spreads over the old outfit and swells it into a cocoon, threads "
                                       "of silk winding round the body (with Cast Off and Together at the End the "
                                       "cocoon breaks open)"),
               ("CODE", "Digital Rain", "Columns of glowing code rain down the old outfit (The Matrix; uses the glow "
                                        "color)"),
               ("PAPERCUT", "Paper Cut", "The old outfit turns into a paper cut in patches, see-through where flowers "
                                         "are cut out of it (Chinese paper window flowers, 窗花; a red surface color "
                                         "for the red paper; pair it with Paper Birds)"),
               ("TATTOO", "Glowing Tattoos", "Swirling patterns of light like tattoos spread over the old outfit in "
                                             "patches and brighten as the edge comes (KPop Demon Hunters; the surface "
                                             "color is their light: gold or purple)"),
               ("LED", "LED Screen", "The old outfit turns into an LED screen ahead of the edge, dots of red, green and "
                                     "blue showing a new picture every few beats: colour bars, scrolling stripes, "
                                     "rings, TV snow (Beyoncé's LED dress by ANREALAGE)"),
               ("EPAPER", "Electronic Paper", "The old outfit turns into scales of electronic paper ahead of the "
                                              "edge, each flashing white once and turning grey, before the new outfit "
                                              "comes (ANREALAGE's SKIN collection)"),
               ("CAMO", "Optical Camouflage", "The old outfit turns invisible in patches ahead of the edge: clear "
                                              "glass bending what is behind it, a web of hexagons glinting on it in "
                                              "the glow color (光学迷彩: the Predator, Ghost in the Shell; pair it "
                                              "with the Optical Camouflage veil)"),
               ("GEM", "Turn to Gem", "The old outfit turns to cut gem in patches ahead of the edge: flat facets "
                                      "in the surface color, lit from inside along their edges, rainbow fire and "
                                      "glints twinkling on it (宝石化: Pokémon's Terastallization; pair it with "
                                      "Gems, All at Once and the Gem Crown)"),
               ("CORAL", "Coral Pattern", "Fine lines of a reaction-diffusion pattern (coral, a maze) come up on the "
                                          "old outfit in patches ahead of the edge, thicken and join into a sheet as "
                                          "it comes, their rims glowing in the glow colour, the lines in the surface "
                                          "colour (Gray-Scott, grown once when the effect is built)")),
        default="NONE", update=_sync)
    surface_width: _distance("Surface Reach", "How far ahead of the edge the old outfit starts to change", 3.0)
    surface_prelude: FloatProperty(name="Prelude", default=0.0, min=0.0, soft_max=5.0, update=_sync,
                                   description="Seconds before the front sets off the change already creeps out from "
                                               "the start points, weak at first; black veins throb with a heartbeat "
                                               "that quickens (1.29; 0: none)")
    surface_color: FloatVectorProperty(name="Surface Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                       default=(0.006, 0.006, 0.009), update=_sync,
                                       description="Color of the veins, the ice, the char, the stone, the gold or the "
                                                   "silk")
    silk_swell: _distance("Silk Swell", "With the silk cocoon: how far the silk swells the old outfit out", 0.15,
                          min_value=-10.0)
    silk_threads: BoolProperty(name="Silk Threads", default=True, update=_sync,
                               description="With the silk cocoon: threads of silk wind round the body, arms and legs "
                                           "as the silk spreads, and snap when the old outfit goes (needs an MMD "
                                           "skeleton)")
    thread_turns: FloatProperty(name="Thread Turns", default=9.0, min=0.5, soft_max=20.0, update=_sync,
                                description="Turns of the silk threads round each part of the body")
    ice_crystals: IntProperty(name="Ice Crystals", default=600, min=0, soft_max=3000, update=_sync,
                              description="With frost: about how many ice crystals grow out of the old outfit before "
                                          "the edge shatters it (0 = none; they use the particle color)")
    crystal_size: _distance("Crystal Size", "How tall the ice crystals grow", 0.6)
    ice_clarity: FloatProperty(name="Ice Clarity", default=0.5, min=0.0, max=1.0, subtype="FACTOR", update=_sync,
                               description="With frost: how clear the ice is between the white frost, like glass that "
                                           "shows what is under it (EEVEE needs raytracing or screen space refraction)")

    # --- line art / ink wash
    paint_style: EnumProperty(
        name="Drawing Style",
        items=(("NONE", "None", "The new outfit appears in its own colours"),
               ("LINEART", "Sketch Then Color", "The new outfit first shows ahead of the edge as a line drawing on "
                                                      "paper (outlined, screentone where it is dark), then its colours "
                                                      "flood in behind the edge like watercolour"),
               ("INK", "Ink Wash", "The new outfit appears at the edge as an ink wash painting, then its colours bloom "
                                   "behind it (pair it with the old outfit's Ink Wash surface and ink drops)"),
               ("CODE", "Digital Rain", "The new outfit appears at the edge as columns of glowing code raining down "
                                        "it, then its colours come in behind it (The Matrix; uses the glow color)")),
        default="NONE", update=_sync)
    paint_width: _distance("Color Bleed", "How far behind the edge the colours have filled in", 2.5)
    sketch_width: _distance("Sketch Ahead", "Line art: how far ahead of the edge the drawing shows", 3.0)
    outline_width: _distance("Outline Width", "Thickness of the drawing's outline (0 = none)", 0.025, soft_max=0.3)
    paper_color: FloatVectorProperty(name="Paper Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                     default=(0.95, 0.93, 0.88), update=_sync)
    ink_color: FloatVectorProperty(name="Ink Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                   default=(0.02, 0.02, 0.025), update=_sync)

    # --- hologram ahead of the edge
    holo_enable: BoolProperty(name="Hologram", default=False, update=_sync,
                              description="The new outfit first shows up ahead of the edge as a see-through veil "
                                          "(a hologram, a starry veil, a black silhouette or ice), then turns solid")
    holo_style: EnumProperty(
        name="Veil",
        items=(("SCAN", "Hologram", "A see-through glowing hologram with scan lines"),
               ("STARS", "Starry Veil", "A dark veil of night sky full of stars: the outfit shows as a starry sky "
                                        "first (a magical girl's starry dress before it is real)"),
               ("SHADOW", "Black Silhouette", "A black shape with a thin glowing rim, which then turns into the outfit"),
               ("ICE", "Ice", "Pale clear ice with frost, which then turns into the outfit"),
               ("CAMO", "Optical Camouflage", "Invisible: clear glass bending what is behind it, a web of hexagons "
                                              "glinting on it, which decloaks into the outfit as the edge comes "
                                              "(光学迷彩)"),
               ("LIGHT", "Shell of Light", "A solid shell of white light in the new outfit's shape, cracking all over "
                                           "as the edge comes and turning into the outfit there (光凝成壳: Dragon "
                                           "Ball Super's dragon forming out of light)")),
        default="SCAN", update=_sync)
    holo_width: _distance("Hologram Width", "How far ahead of the edge the hologram reaches", 2.5)
    holo_opacity: FloatProperty(name="Hologram Opacity", default=0.35, min=0.0, max=1.0, subtype="FACTOR",
                                update=_sync)
    holo_strength: FloatProperty(name="Hologram Glow", default=2.0, min=0.0, soft_max=20.0, update=_sync,
                                 description="Brightness of the scan lines, the rim and the scan ring")

    # --- glitch at the edge
    glitch_enable: BoolProperty(name="Glitch", default=False, update=_sync,
                                description="Near the edge, horizontal slices flicker between the old and the "
                                            "new outfit")
    glitch_width: _distance("Glitch Width", "Width of the flickering zone around the edge", 3.0)
    glitch_slice: _distance("Slice Height", "Height of the flickering slices", 0.25, soft_max=2.0)
    glitch_rate: FloatProperty(name="Flicker Rate", default=0.5, min=0.0, soft_max=2.0, update=_sync,
                               description="How often the slices change, per frame")
    glitch_shift: _distance("Slice Shift", "How far a slice jumps sideways", 0.4)
    glitch_flash: BoolProperty(name="Flashes", default=True, update=_sync,
                               description="Some slices flash in the glow color")
    music_pace: BoolProperty(name="Pace to the Music", default=False,
                             description="The front runs with the music instead of at an even pace: on through the "
                                         "loud parts, slow in the quiet ones, from the same start to the same end "
                                         "(Find Beats first; building time; not for the paths found by playing the "
                                         "dance)")
    beat_sync: BoolProperty(name="Sync to Beat", default=False, update=_sync,
                            description="Follow the beats of the music (Find Beats first): the glitch slices "
                                        "reshuffle, jump and flash on them, the wires and the rim flare, the particles "
                                        "pop, and the finale, the halves clamping shut, the ghosts meeting and the old "
                                        "outfit shattering all at once land on a beat")
    beat_audio: StringProperty(name="Music", subtype="FILE_PATH",
                               description="Music to find the beats in, starting with the scene; leave empty to use "
                                           "the first sound strip of the Video Sequencer")
    beat_sensitivity: FloatProperty(name="Sensitivity", default=0.3, min=0.0, max=1.0, subtype="FACTOR",
                                    description="Higher finds more (weaker) beats")

    # --- old outfit
    base_shrink: _distance("Shrink", "Pull the old outfit inwards where the new one has formed", 0.08,
                           soft_max=1.0, min_value=-10.0)
    base_delete_offset: _distance("Delete Behind", "Delete the old outfit this far behind the boundary", 0.6)
    exit_style: EnumProperty(
        name="Old Outfit Exit",
        items=(("SHRINK", "Shrink Away", "Sink under the new outfit and disappear (the tutorial's method)"),
               ("FRAGMENTS", "Disintegrate", "Break into flakes that blow away"),
               ("CHUNKS", "Cast Off", "Break into armour-like chunks that are thrown off and fall"),
               ("SUCK", "Sucked In", "Break into flakes that spiral into the start point on the chest, like a magical "
                                     "girl's brooch taking the old clothes in; the particles follow them"),
               ("HUSK", "Leave a Husk",
                "The whole old model is left behind at the moment as a husk, holding still while the dancer goes on "
                "in the new outfit, then it crumbles away or floats off (Black Myth's 聚形散气, a cicada's shell). "
                "Building plays the animation once to record it"),
               ("SPLATS", "Splat Storm", "Break into soft round dots of the outfit's own colours where the edge "
                                         "passes, swept up in a storm (Storm: a tornado, rain or a burst), fading as "
                                         "they go (Gaussian splats, A$AP Rocky's HELICOPTER)"),
               ("BLOCKS", "Toy Blocks", "Turn into toy bricks of its own colours on a grid where the edge passes, "
                                    "tumbling down to the floor and bouncing; a little ahead of the edge it goes "
                                    "coarse, snapped to the grid (a game of the 1990s, Minecraft)")),
        default="SHRINK", update=_sync)
    husk_style: EnumProperty(
        name="Husk",
        items=(("AMBER", "Cicada Shell", "A see-through amber shell, like a cicada's"),
               ("PVC", "Glossy Figure", "Its own colours under a glossy coat, like a painted figure (for the "
                                        "figurine)"),
               ("GHOST", "Ghostly", "A see-through ghost of the old self, glowing towards its outline (uses the glow "
                                  "color)"),
               ("ASIS", "As It Is", "It looks just like the old outfit (with the surface on it: stone, gold, "
                                    "ice ...)")),
        default="AMBER", update=_sync)
    husk_away: EnumProperty(
        name="Then",
        items=(("CRUMBLE", "Crumble", "It crumbles away from the top, the pieces blowing off with the wind"),
               ("FLOAT", "Float Away", "It floats up and fades out (the soul leaving the body)"),
               ("FIGURINE", "Becomes a Figurine", "It shrinks to a figurine a seventh as tall on a clear stand beside "
                                                  "the dancer and stays there (the AI figurine craze of 2025)"),
               ("COLLAPSE", "Falls Empty", "Her skin and hair are gone the moment she leaves it, and the empty clothes "
                                           "drop to the floor and pile up there in folds (Higgsfield's Vanish; her "
                                           "skin: materials named skin, hair, face, eye, 肌, 髪, 顔 ...)")),
        default="CRUMBLE", update=_sync)
    husk_motion: EnumProperty(
        name="Husk Pose",
        items=(("STILL", "Holds Still", "It stands still where it was at the moment (building records it there)"),
               ("DANCE", "Dances Beside", "It steps out beside the dancer and dances on, the old self and the new one "
                                          "side by side (Lady Gaga's Abracadabra), until it goes")),
        default="STILL", update=_sync)
    split_side: EnumProperty(
        name="Steps Out",
        items=(("RIGHT", "To the Right", "To the right of the picture"),
               ("LEFT", "To the Left", "To the left of the picture")),
        default="RIGHT", update=_sync)
    split_mirror: BoolProperty(name="Mirror Image", default=True, update=_sync,
                               description="It dances as the dancer's mirror image, so the two face each other's way")
    split_distance: _distance("Step Out", "How far beside the dancer it dances", 8.0, soft_max=50.0)
    husk_hold: FloatProperty(name="Husk Holds", default=0.35, min=0.0, max=2.0, subtype="FACTOR", update=_sync,
                             description="How long the husk stands still before it goes, as a share of the "
                                         "transformation")
    husk_time: FloatProperty(name="Husk Goes", default=0.3, min=0.02, max=2.0, subtype="FACTOR", update=_sync,
                             description="How long it takes to crumble or float away, as a share of the "
                                         "transformation")
    suck_turns: FloatProperty(name="Spiral Turns", default=1.5, min=-10.0, max=10.0, update=_sync,
                              description="How many times the flakes circle the brooch on their way in")
    exit_timing: EnumProperty(
        name="Exit Timing",
        items=(("EDGE", "With the Edge", "Each part of the old outfit goes where the edge passes"),
               ("AT_ONCE", "Together at the End",
                "The old outfit stays while the wave crosses it and goes all at once when the wave is done: freeze, "
                "then shatter. Under clear ice the new outfit forms as the wave passes; under a surface you cannot see "
                "through (stone, gold, silk ...) it is there when the old outfit goes")),
        default="EDGE", update=_sync)
    frag_size: FloatProperty(name="Flake Size", default=0.85, min=0.05, max=1.0, subtype="FACTOR", update=_sync,
                             description="Size of each flake relative to the face it breaks from")
    frag_subdivide: IntProperty(name="Flake Subdivide", default=0, min=0, max=2, update=_sync,
                                description="Cut big faces into smaller flakes (slower)")
    frag_life: FloatProperty(name="Flight Time", default=0.2, min=0.01, max=1.0, subtype="FACTOR", update=_sync,
                             description="How long a flake stays in the air, as a share of the transformation")
    frag_burst: _distance("Burst", "How far the flakes pop out from the surface", 0.25, min_value=-10.0)
    frag_wind_dir: FloatVectorProperty(name="Wind Direction", subtype="XYZ", size=3, default=(0.0, 0.4, 1.0),
                                       update=_sync,
                                       description="World direction the flakes drift in (MMD models face -Y)")
    frag_wind: _distance("Wind", "How far the wind carries the flakes", 6.0, soft_max=50.0)
    frag_turbulence: _distance("Turbulence", "How much the flakes swirl around", 1.0)
    frag_spin: FloatProperty(name="Spin", default=4.0, min=0.0, soft_max=20.0, subtype="ANGLE", update=_sync,
                             description="How far the flakes tumble during their flight")
    frag_glow: BoolProperty(name="Glowing Flakes", default=True, update=_sync,
                            description="Flakes light up in the glow color as they break off")
    frag_glow_strength: FloatProperty(name="Flake Glow Strength", default=3.0, min=0.0, soft_max=50.0,
                                      update=_sync)

    leave_behind: BoolProperty(name="Leave Behind", default=False, update=_sync,
                               description="Flakes, chunks and particles fly on from where they broke off, the new "
                                           "outfit's pieces fly in from fixed points and the finale stars stay where "
                                           "they burst out, instead of moving with the body (dancing, or the whole "
                                           "model moving or turning). Building plays the animation once to record "
                                           "it: rebuild after changing the motion or the timing")

    silhouette: BoolProperty(name="Glowing Silhouette", default=False, update=_sync,
                             description="The old outfit lights up just before the edge reaches it, so the body "
                                         "turns into light before it changes (uses the flake glow strength)")
    silhouette_width: _distance("Silhouette Width", "How far ahead of the edge the old outfit starts to glow", 3.0)

    # --- light ribbons around the limbs
    ribbon_enable: BoolProperty(name="Light Ribbons", default=False, update=_sync,
                                description="Glowing ribbons spiral around the arms and legs as they transform "
                                            "(needs an MMD skeleton; uses the glow color)")
    ribbon_turns: FloatProperty(name="Ribbon Turns", default=2.5, min=0.5, soft_max=8.0, update=_sync,
                                description="Turns of the helix around each arm or leg segment")
    ribbon_width: _distance("Ribbon Width", "Width of the ribbons", 0.12, soft_max=1.0)
    ribbon_linger: _distance("Ribbon Linger", "How far the wave moves on before a ribbon fades", 2.5)
    ribbon_strength: FloatProperty(name="Ribbon Glow", default=2.5, min=0.0, soft_max=50.0, update=_sync)

    # --- finale: flash and sparkle burst once the new outfit is complete
    finale: BoolProperty(name="Finale Flash", default=False, update=_sync,
                         description="When the new outfit is complete it flashes with light and stars burst out "
                                     "of it (uses the glow color; the stars use the particle color)")
    finale_style: EnumProperty(
        name="Flash Style",
        items=(("PULSE", "Whole Outfit Flash", "All of the new outfit lights up at once and fades"),
               ("SWEEP", "Light Sweep", "A band of light runs from the start point over the new outfit, along "
                                        "the transformation's path; stars burst out where it passes")),
        default="PULSE", update=_sync)
    finale_length: FloatProperty(name="Flash Time", default=0.15, min=0.02, max=1.0, subtype="FACTOR",
                                 update=_sync,
                                 description="How long the flash and the sparkles last, as a share of the "
                                             "transformation")
    finale_glow: FloatProperty(name="Flash Glow", default=2.0, min=0.0, soft_max=20.0, update=_sync,
                               description="Brightness of the flash")
    finale_width: _distance("Sweep Width", "Half width of the band of light", 0.8, soft_max=5.0)
    finale_white: FloatProperty(name="White Flash", default=0.8, min=0.0, max=1.0, subtype="FACTOR", update=_sync,
                                description="How far the whole picture flashes to white as the finale starts, and as "
                                            "the lightning bolt strikes (needs the compositor node: Add White Flash)")
    finale_sparkles: IntProperty(name="Sparkle Count", default=300, min=0, soft_max=3000, update=_sync,
                                 description="About how many stars burst out of the new outfit (0 = none)")
    finale_distance: _distance("Sparkle Distance", "How far the stars fly out", 3.5, soft_max=20.0)

    # --- particles released by the old outfit
    particles: EnumProperty(
        name="Particles",
        items=(("NONE", "None", "No particles"),
               ("PETAL", "Petals", "Cherry-blossom petals"),
               ("BUTTERFLY", "Butterflies", "Butterflies flapping their wings"),
               ("STAR", "Sparkles", "Four-pointed glowing stars"),
               ("CUBE", "Cubes", "Glowing cubes (Tron's derez)"),
               ("COIN", "Coins", "Spinning metal coins (Ready Player One; gold with a gold particle color)"),
               ("SHARD", "Ice Shards", "Splinters of ice"),
               ("EMBER", "Embers", "Small glowing embers (let the wind blow up to make them rise)"),
               ("NOTE", "Music Notes", "Glowing music notes that stand facing the front and sway as they float off "
                                       "(for dancing)"),
               ("CARD", "Playing Cards", "Playing cards that tumble in the wind (X-Men's Gambit)"),
               ("FEATHER", "Feathers", "Feathers that drift off (the particle color tints them: white for an angel, "
                                       "black for a black swan)"),
               ("BAT", "Bats", "Black bats flapping their wings (vampire)"),
               ("INK", "Ink Drops", "Splashes of black ink (ink wash)"),
               ("GLYPH", "Code Glyphs", "Glowing glyphs of code that fall and change as they go (The Matrix; let the "
                                        "wind blow down)"),
               ("PEBBLE", "Pebbles", "Small stones that tumble down (crumbling stone; the particle color tints them)"),
               ("PAPER_BIRD", "Paper Birds", "Red folded paper birds that flap away (with the paper cut)"),
               # (numbered: files saved before keep Custom Object, which came after Paper Birds)
               ("GLITTER", "Glitter", "Flat sequins that tumble and flash in a rainbow sheen as they turn to the "
                                      "camera (KPop Demon Hunters' glitter)", 17),
               ("OBJECT", "Custom Object", "Copies of any mesh object", 16),
               ("GEM", "Gems", "Cut gems, each its own colour round the wheel leaning to the particle color, that "
                               "glint as they tumble (with Turn to Gem)", 18)),
        default="NONE", update=_sync)
    particle_object: PointerProperty(name="Particle Object", type=bpy.types.Object, poll=_mesh_object,
                                     update=_sync, description="Mesh used for every particle")
    particle_count: IntProperty(name="Count", default=600, min=0, soft_max=5000, update=_sync,
                                description="About how many particles the whole old outfit releases")
    particle_size: _distance("Particle Size", "Size of the particles", 0.35)
    particle_life: FloatProperty(name="Particle Flight Time", default=0.35, min=0.01, max=1.0, subtype="FACTOR",
                                 update=_sync,
                                 description="How long a particle stays in the air, as a share of the transformation")
    particle_color: FloatVectorProperty(name="Particle Color", subtype="COLOR", size=3, min=0.0, max=1.0,
                                        default=(1.0, 0.62, 0.78), update=_sync)
    particle_glow: FloatProperty(name="Particle Glow", default=1.0, min=0.0, soft_max=20.0, update=_sync)
    flap_speed: FloatProperty(name="Flap Speed", default=1.5, min=0.0, soft_max=6.0, update=_sync,
                              description="Wing poses per frame")

    # --- shared parts
    use_lock: BoolProperty(
        name="Keep Shared Parts", default=False,
        description="Parts whose material matches the patterns always come from the old model "
                    "(e.g. face and hair that both models share)")
    lock_released: BoolProperty(name="Lock Released by a Preset", default=False, options={"HIDDEN"},
                                description="A preset turned the shared parts' lock off (the next one puts it back)")
    lock_patterns: StringProperty(
        name="Materials", default=DEFAULT_LOCK_PATTERNS,
        description="Material name patterns separated by ';' (wildcards allowed, case-insensitive)")

    mask: PointerProperty(name="Mask", type=bpy.types.Object,
                          description="Sphere empty of the current effect; its scale is the reveal radius")

    # --- 1.13: outfits worn before the old one (chain.py)
    chain: CollectionProperty(type=MMDDisperseChainOutfit, name="Outfits Before",
                              description="Outfits the dancer wears one after another before the old outfit, each "
                                          "following the old model's dance (building time)")
    chain_index: IntProperty(name="Active Outfit", default=0, min=0)
    chain_pace: EnumProperty(
        name="Pace",
        items=(("BEAT", "Every Beat", "A new outfit on every beat (a carousel; 0.45 s apart without beats)"),
               ("BAR", "Every Bar", "A new outfit every bar of four beats (1.8 s without beats)"),
               ("TWO_BARS", "Every Two Bars", "A new outfit every two bars (3.6 s without beats): the magic trick's "
                                              "pace with the Magic Trick cuts"),
               ("PHRASE", "Every Phrase", "A new outfit every four bars (7.2 s without beats)")),
        default="BAR", update=_sync,
        description="How far apart the cuts come; the last one (to the old outfit) half a second before the start, "
                    "on the beats with Sync to Beat")
    chain_cut: EnumProperty(
        name="Cut",
        items=(("FLASH", "Flash of White", "The picture flashes white at each cut and clears over a few frames"),
               ("BLACK", "Black Frame", "A frame or two of black at each cut, like a magic trick's blackout"),
               ("MAGIC", "Magic Trick", "A different cover at each cut, in turn: a puff of smoke, a burst of "
                                        "confetti, a flash of white, a shower of sparkles (魔术)")),
        default="FLASH", update=_sync, description="What hides each cut from one outfit to the next")
    chain_variant: StringProperty(name="Variant Parts", default="", update=_sync,
                                  description="The main change and then its variant (主换加差分): the parts of the new "
                                              "outfit whose materials match these patterns (a jacket, gloves ...) go "
                                              "a while after the big moment, at a cut of their own; empty: none")
    chain_variant_after: FloatProperty(name="Variant After", default=4.0, min=0.2, soft_max=30.0, update=_sync,
                                       description="Seconds after the big moment the variant comes")


def register():
    bpy.utils.register_class(MMDDisperseChainOutfit)
    bpy.utils.register_class(MMDDisperseSettings)
    bpy.types.Scene.mmd_disperse = PointerProperty(type=MMDDisperseSettings)


def unregister():
    del bpy.types.Scene.mmd_disperse
    bpy.utils.unregister_class(MMDDisperseSettings)
    bpy.utils.unregister_class(MMDDisperseChainOutfit)
