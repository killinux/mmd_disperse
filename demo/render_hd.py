"""HD showcase render of the suit-up effect (Tifa Gantz V2 -> V1).

Rebuilds the MMD toon materials as PBR (Principled BSDF) using the full texture set that ships with
the model (normal / roughness / metallic maps the PMX materials cannot use), lights the scene and renders
a 1080x1920 sequence.

blender -b "Tifa Gantz 18 V2.blend" --factory-startup --python demo/render_hd.py -- \
    --target-blend "Tifa Gantz 18 V1.blend" --target-root "Tifa Gantz 18 V1" \
    --base-root "Tifa Gantz 18 V2" --out test_output/hd --frames 1,100,200

Add --vmd dance.vmd to let the model dance (mmd_tools must be installed), --spin 720 to turn the whole model
while it transforms (object animation), --white-flash for the finale's compositor flash, --no-base to let the
new outfit materialise from nothing and --music song.mp3 to find the beats of the song (starting at frame 1) for the
effect to follow (mux the song into the video afterwards).
"""

import argparse
import math
import os
import re
import sys
import time

import bpy
from mathutils import Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "tests"))

import mmd_disperse  # noqa: E402
from mmd_disperse import beats, compositor, effect, presets  # noqa: E402
from mmd_disperse.model import resolve, rest_bounds  # noqa: E402
from scene_setup import (_fix_shared_toons, add_model_args, apply_settings, ensure_physics,  # noqa: E402
                         load_dance, load_models)

TIFA_LOCK = "Face*;Hair*;Eye*;*Brows*;Eyelashes*;Mouth*;*Teeth*;Inners*"
NORMAL_NAME = re.compile(r"n(or)?m|nrm|[ _]n[ _.]|n_ao|mapn")  # CSuit_Body_norm, Arms_N, Tifa Head N_AO ...

# Per-surface Principled settings; maps found next to the base texture override roughness/metallic.
SURFACES = {
    "skin": dict(roughness=0.45, subsurface=0.12, normal=0.8),
    "hair": dict(roughness=0.6, specular=0.2, value=0.55, normal=0.5),
    "eye": dict(roughness=0.05, coat=1.0, normal=0.5),
    "mouth": dict(roughness=0.3, normal=0.6),
    "latex": dict(roughness=0.22, coat=0.6, coat_roughness=0.08, normal=0.25),
    "suit": dict(roughness=0.4, normal=1.0),
}


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    add_model_args(p)
    p.add_argument("--out", required=True)
    p.add_argument("--frames", default="", help="stills, e.g. 1,100,200")
    p.add_argument("--anim", default="", help="sequence a:b")
    p.add_argument("--length", type=int, default=200)
    p.add_argument("--wave", default="10:185", help="first:last frame of the transformation")
    p.add_argument("--res", type=int, default=1920)
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--orbit", type=float, default=12.0, help="camera orbit half-angle in degrees")
    p.add_argument("--lens", type=float, default=85.0, help="camera focal length in mm (wider shows more world)")
    p.add_argument("--view", type=float, default=1.1, help="picture height in model heights (the split self needs ~2)")
    p.add_argument("--aim", type=float, default=0.5,
                   help="height the camera looks at, in model heights (a giant behind the dancer needs ~1.4)")
    p.add_argument("--aim-x", type=float, default=0.0,
                   help="(1.51) the picture's middle this far to the right of the model, in model heights (a twin "
                        "beside her: half the Twin Distance, 0.4, with --view 2.5)")
    p.add_argument("--angle", type=float, default=0.0,
                   help="camera angle around the model in degrees (0 = from the front, 90 = from its left)")
    p.add_argument("--save", default="")
    p.add_argument("--target-vmd", action="store_true",
                   help="(1.36) the new outfit has a skeleton of its own: load the dance on its armature too")
    p.add_argument("--target-fit", type=float, default=0.0,
                   help="(1.36) size the new outfit to this many times the old model's height before building (its "
                        "armature's delta scale; 0: as it is)")
    p.add_argument("--physics-reach", type=float, default=None,
                   help="when the physics is built here: non-collision pairs found this far apart, in the bodies' "
                        "sizes (mmd_tools' default 1.5; more calms a sash that fights its neighbours)")
    p.add_argument("--set", action="append", default=[], help="override a setting, e.g. path=SURFACE")
    p.add_argument("--glitch-fx", action="store_true", help="add the compositor RGB split")
    p.add_argument("--white-flash", action="store_true", help="add the compositor white flash of the finale")
    p.add_argument("--spin", type=float, default=0.0,
                   help="turn the old model this many degrees about Z during the transformation (object animation)")
    p.add_argument("--spin-frames", default="", help="first:last frame of the turn (default: the transformation)")
    p.add_argument("--preset", default="", help="apply a preset first, e.g. MAGICAL")
    p.add_argument("--backdrop", default="", help="STRIPES: a stage LED wall of glowing bars behind her (1.23: "
                                                  "what bends through the optical camouflage)")
    p.add_argument("--chain", action="append", default=[],
                   help="an outfit worn before the old one: BLEND::ROOT (appended; repeat in order)")
    p.add_argument("--no-base", action="store_true",
                   help="the new outfit materialises from nothing (the old model is hidden)")
    p.add_argument("--music", default="", help="find the beats of this song (from frame 1) for the effect")
    p.add_argument("--keep-toon", action="store_true",
                   help="keep the MMD toon materials (no PBR), e.g. for the dimension switch (--toon-dir: their toons)")
    return p.parse_args(argv)


def spin_model(root, start, end, degrees):
    """Object animation: the old model turns about its vertical axis while it transforms (eased in and out)."""
    prefs = bpy.context.preferences.edit
    old = prefs.keyframe_new_interpolation_type
    prefs.keyframe_new_interpolation_type = "BEZIER"
    try:
        z = root.rotation_euler.z
        for frame, angle in ((start, z), (end, z + math.radians(degrees))):
            root.rotation_euler.z = angle
            root.keyframe_insert("rotation_euler", index=2, frame=frame)
    finally:
        prefs.keyframe_new_interpolation_type = old


# --------------------------------------------------------------------------- HD materials

def surface_kind(base_name):
    n = base_name.lower()
    if "hair" in n:
        return "hair"
    if "eye" in n:
        return "eye"
    if "mouth" in n:
        return "mouth"
    if "leather" in n or "venom" in n or "symbiote" in n:
        return "latex"
    if n.startswith(("tifa", "gens")):
        return "skin"
    return "suit"


def sibling_image(image, suffixes):
    """Find e.g. CSuit_Body_rough.jpg next to CSuit_Body_tex.jpg."""
    path = bpy.path.abspath(image.filepath)
    folder, name = os.path.split(path)
    stem = name.rsplit(".", 1)[0]
    for cut in ("_tex", "_metallic", "_metal", "_basecolor", "_base", "_C", "_D"):
        if stem.endswith(cut):
            stem = stem[: -len(cut)]
            break
    for suffix in suffixes:
        for ext in (".jpg", ".png"):
            candidate = os.path.join(folder, stem + suffix + ext)
            if os.path.exists(candidate):
                return bpy.data.images.load(candidate, check_existing=True)
    return None


def data_image(image):
    image.colorspace_settings.name = "Non-Color"
    return image


def hd_material(mat):
    """Turn an mmd_tools material into a Principled BSDF using every map we can find."""
    nt = mat.node_tree
    base_node = nt.nodes.get("mmd_base_tex")
    sphere_node = nt.nodes.get("mmd_sphere_tex")
    if base_node is None or base_node.image is None:
        return None
    base = base_node.image
    normal = sphere_node.image if sphere_node is not None else None
    if normal is not None and not NORMAL_NAME.search(normal.name.lower()):
        normal = None
    png = os.path.splitext(bpy.path.abspath(base.filepath))[0] + ".png"
    if base.name.lower().endswith(".jpg") and os.path.exists(png):  # eyelashes: lossless PNG with alpha
        base = bpy.data.images.load(png, check_existing=True)
    kind = surface_kind(base.name)
    cfg = SURFACES[kind]
    # Latex keeps a constant gloss; the leather roughness map is far too matte for it.
    rough = None if kind == "latex" else sibling_image(base, ("_rough", "_roughness"))
    metal = None if "met" in base.name.lower() else sibling_image(base, ("_met", "_metal", "_metallic"))

    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (700, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (350, 0)
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.location = (-700, 0)
    uv.uv_map = "UVMap"

    def tex(image, y, name=None):
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = image
        node.location = (-400, y)
        if name:
            node.name = name
        nt.links.new(uv.outputs["UV"], node.inputs["Vector"])
        return node

    color = tex(base, 300, "mmd_base_tex")  # name kept: the add-on masks its rim glow with this alpha
    if "value" in cfg:  # hair cards read silver under studio light; darken to the MMD look
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.location = (-100, 400)
        hsv.inputs["Value"].default_value = cfg["value"]
        nt.links.new(color.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(color.outputs["Color"], bsdf.inputs["Base Color"])
    if "specular" in cfg:  # (Blender 3.6 calls it Specular)
        spec = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
        if spec is not None:
            spec.default_value = cfg["specular"]
    if kind in ("hair", "eye") or base.name.lower().endswith(".png"):
        nt.links.new(color.outputs["Alpha"], bsdf.inputs["Alpha"])
    if rough is not None:
        nt.links.new(tex(data_image(rough), 0).outputs["Color"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = cfg["roughness"]
    if metal is not None:
        nt.links.new(tex(data_image(metal), -300).outputs["Color"], bsdf.inputs["Metallic"])
    if normal is not None:
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (100, -400)
        nmap.uv_map = "UVMap"
        nmap.inputs["Strength"].default_value = cfg["normal"]
        nt.links.new(tex(data_image(normal), -600).outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    if kind == "skin":
        bsdf.inputs["Subsurface Weight"].default_value = cfg["subsurface"]
        bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
        bsdf.inputs["Subsurface Scale"].default_value = 0.12  # ~1 cm on this 20.7-unit model
    if "coat" in cfg:
        bsdf.inputs["Coat Weight"].default_value = cfg["coat"]
        bsdf.inputs["Coat Roughness"].default_value = cfg.get("coat_roughness", 0.03)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return kind


def upgrade_materials(meshes):
    done = {}
    for ob in meshes:
        for slot in ob.material_slots:
            mat = slot.material
            if mat is not None and mat.name not in done and mat.node_tree is not None:
                done[mat.name] = hd_material(mat)
    return done


# --------------------------------------------------------------------------- stage

def setup_stage(scene, bounds, args):
    lo, hi = bounds
    center = (lo + hi) / 2
    height = hi.z - lo.z

    engines = scene.render.bl_rna.properties["engine"].enum_items.keys()
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    ee = scene.eevee
    ee.taa_render_samples = args.samples
    if hasattr(ee, "use_raytracing"):
        ee.use_raytracing = True
    scene.render.resolution_x = args.res * 9 // 16
    scene.render.resolution_y = args.res
    scene.render.film_transparent = False
    if hasattr(scene.render.image_settings, "media_type"):
        scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "PNG"
    try:  # (Blender 3.6 has no AgX: Filmic, high contrast)
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        scene.view_settings.view_transform = "Filmic"
        try:
            scene.view_settings.look = "Medium High Contrast"
        except TypeError:
            pass
    scene.frame_start, scene.frame_end = 1, args.length

    # World: studio HDRI for reflections, near-black background for the camera.
    world = bpy.data.worlds.new("HD World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    hdri = os.path.join(bpy.utils.system_resource("DATAFILES", path="studiolights/world"), "studio.exr")
    env.image = bpy.data.images.load(hdri, check_existing=True)
    light_bg = nt.nodes.new("ShaderNodeBackground")
    light_bg.inputs["Strength"].default_value = 0.35
    dark_bg = nt.nodes.new("ShaderNodeBackground")
    dark_bg.inputs["Color"].default_value = (0.006, 0.007, 0.01, 1.0)
    path = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(env.outputs["Color"], light_bg.inputs["Color"])
    nt.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(light_bg.outputs[0], mix.inputs[1])
    nt.links.new(dark_bg.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])

    def sun(name, energy, color, rot, angle=4.0):
        light = bpy.data.objects.new(name, bpy.data.lights.new(name, "SUN"))
        light.data.energy = energy
        light.data.color = color
        light.data.angle = math.radians(angle)
        light.rotation_euler = tuple(math.radians(a) for a in rot)
        scene.collection.objects.link(light)

    sun("Key", 3.2, (1.0, 0.96, 0.92), (52, 0, -28), 6.0)
    sun("Rim Left", 4.0, (0.45, 0.8, 1.0), (75, 0, -150))
    sun("Rim Right", 3.0, (0.6, 0.75, 1.0), (75, 0, 150))

    # Dark glossy floor that picks up the glow.
    bpy.ops.mesh.primitive_plane_add(size=height * 8, location=(center.x, center.y, lo.z))
    floor = bpy.context.active_object
    floor.name = "Floor"
    fmat = bpy.data.materials.new("Floor")
    if fmat.node_tree is None:
        fmat.use_nodes = True
    fbsdf = fmat.node_tree.nodes.get("Principled BSDF")
    fbsdf.inputs["Base Color"].default_value = (0.015, 0.016, 0.02, 1.0)
    fbsdf.inputs["Roughness"].default_value = 0.28
    floor.data.materials.append(fmat)

    if args.backdrop == "STRIPES":  # a stage LED wall of glowing bars behind her (what bends through camouflage)
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(center.x, hi.y + 1.0 * height, lo.z + 0.9 * height))
        wall = bpy.context.active_object
        wall.name = "Backdrop"
        wall.scale = (3.2 * height, 2.0 * height, 1.0)
        wall.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        wmat = bpy.data.materials.new("Backdrop")
        if wmat.node_tree is None:
            wmat.use_nodes = True
        wnt = wmat.node_tree
        wnt.nodes.clear()
        coords = wnt.nodes.new("ShaderNodeTexCoord")
        bars = wnt.nodes.new("ShaderNodeTexWave")
        bars.wave_type, bars.bands_direction = "BANDS", "X"
        bars.inputs["Scale"].default_value = 11.0
        wnt.links.new(coords.outputs["Generated"], bars.inputs["Vector"])
        lit = wnt.nodes.new("ShaderNodeMath")
        lit.operation = "GREATER_THAN"
        lit.inputs[1].default_value = 0.55
        wnt.links.new(bars.outputs[1], lit.inputs[0])
        across = wnt.nodes.new("ShaderNodeSeparateXYZ")
        wnt.links.new(coords.outputs["Generated"], across.inputs[0])
        hue = wnt.nodes.new("ShaderNodeValToRGB")
        hue.color_ramp.elements[0].color = (0.1, 0.75, 1.0, 1.0)
        hue.color_ramp.elements[1].color = (1.0, 0.25, 0.75, 1.0)
        wnt.links.new(across.outputs[0], hue.inputs[0])
        glow = wnt.nodes.new("ShaderNodeEmission")
        wnt.links.new(hue.outputs[0], glow.inputs["Color"])
        strength = wnt.nodes.new("ShaderNodeMath")
        strength.operation = "MULTIPLY_ADD"
        strength.inputs[1].default_value = 0.7  # (brighter washes the colours out to white)
        strength.inputs[2].default_value = 0.03
        wnt.links.new(lit.outputs[0], strength.inputs[0])
        wnt.links.new(strength.outputs[0], glow.inputs["Strength"])
        out = wnt.nodes.new("ShaderNodeOutputMaterial")
        wnt.links.new(glow.outputs[0], out.inputs["Surface"])
        wall.data.materials.append(wmat)

    # Camera on a slow orbit around the character.
    pivot = bpy.data.objects.new("Camera Pivot", None)
    pivot.location = (center.x, center.y, lo.z)
    scene.collection.objects.link(pivot)
    cam = bpy.data.objects.new("HD Camera", bpy.data.cameras.new("HD Camera"))
    cam.data.lens = args.lens
    cam.data.sensor_fit = "VERTICAL"
    view_h = height * args.view
    dist = view_h / (cam.data.sensor_height / cam.data.lens)
    aim = Vector((height * args.aim_x, 0.0, height * args.aim))
    cam.location = Vector((height * args.aim_x, -dist, height * (args.aim + 0.02)))
    cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.parent = pivot
    scene.collection.objects.link(cam)
    scene.camera = cam
    prefs = bpy.context.preferences.edit
    old = prefs.keyframe_new_interpolation_type
    prefs.keyframe_new_interpolation_type = "BEZIER"
    for frame, angle in ((1, args.angle - args.orbit), (args.length, args.angle + args.orbit)):
        pivot.rotation_euler = (0.0, 0.0, math.radians(angle))
        pivot.keyframe_insert("rotation_euler", index=2, frame=frame)
    prefs.keyframe_new_interpolation_type = old


def main():
    args = parse_args()
    args.out = os.path.abspath(args.out)
    os.makedirs(args.out, exist_ok=True)
    mmd_disperse.register()
    scene = bpy.context.scene

    base_root, target_root = load_models(args)
    base, target = resolve(base_root), resolve(target_root)
    if args.vmd:
        load_dance(base.armature, args.vmd, args.vmd_scale)
        # (1.27) her physics must be BUILT for the rigid bodies to move her bones (a PMX comes with rigid bodies, but
        # mmd_tools' build makes the bones follow them); before this the demos' hair and skirts only rode the bones.
        # Built at the dance's first frame, where the simulation then starts (pre-rolled up to the clip), with MMD's
        # gravity for the model's units
        action = base.armature.animation_data.action if base.armature.animation_data else None
        physics_start = int(action.frame_range[0]) if action is not None else 1
        print("PHYSICS built at %d: rigid bodies move %s bones, gravity %.2f"
              % (physics_start, ensure_physics(base_root, physics_start, args.physics_reach), scene.gravity[2]))
    if args.target_vmd and args.vmd and target.armature is not None and target.armature is not base.armature:
        # (1.36) another creature with its own skeleton and proportions: it dances the same dance on its own bones
        # (its leg IK plants its own feet)
        load_dance(target.armature, args.vmd, args.vmd_scale)
        print("TARGET DANCE on", target.armature.name)
    if args.target_fit > 0.0 and target.armature is not None:
        lo_b, hi_b = rest_bounds(base.meshes)
        lo_t, hi_t = rest_bounds(target.meshes)
        fit = args.target_fit * (hi_b.z - lo_b.z) / max(hi_t.z - lo_t.z, 1e-6)
        target.armature.delta_scale = (fit, fit, fit)
        bpy.context.view_layer.update()
        print("TARGET FIT x%.3f (old %.2f tall, new %.2f)" % (fit, hi_b.z - lo_b.z, hi_t.z - lo_t.z))
    chained = []
    for item in args.chain:  # the outfits worn before the old one (chain.py), appended from their own files
        blend, root = item.split("::")
        with bpy.data.libraries.load(blend, link=False) as (src, dst):
            dst.objects = [n for n in src.objects if n.startswith(root)]
        coll = bpy.data.collections.new("Chain " + root)
        scene.collection.children.link(coll)
        for ob in dst.objects:
            if ob is not None:
                coll.objects.link(ob)
        chained.append(resolve(bpy.data.objects[root]))
    if args.keep_toon:  # the MMD look stays (the dimension switch turns it realistic itself)
        if args.toon_dir:
            _fix_shared_toons(args.toon_dir)
        print("HD MATERIALS kept toon")
    else:
        kinds = upgrade_materials(base.meshes + target.meshes + [ob for m in chained for ob in m.meshes])
        print("HD MATERIALS", kinds)

    s = scene.mmd_disperse
    s.base, s.target = base_root, target_root
    for m in chained:
        s.chain.add().outfit = m.root
    if args.no_base:  # the new outfit stays where it is, the old model is only used to place the camera
        s.base = None
        for ob in [base_root] + list(base_root.children_recursive):
            ob.hide_render = ob.hide_viewport = True
    s.frame_start, s.frame_end = (int(v) for v in args.wave.split(":"))
    if args.spin:
        first, last = (int(v) for v in args.spin_frames.split(":")) if args.spin_frames else (s.frame_start, s.frame_end)
        spin_model(base_root, first, last, args.spin)
    s.use_lock = True
    s.lock_patterns = TIFA_LOCK
    if args.preset:
        presets.apply(s, args.preset)
    apply_settings(s, args.set)
    # (the stage and its camera first: the fronts on the picture, the follow spot and the finishing poses are made for
    # the camera when the effect is built)
    setup_stage(scene, rest_bounds(base.meshes), args)
    print("BUILD", bpy.ops.mmd_disperse.build())
    apply_settings(s, args.set)
    if args.music:
        scene.frame_start = 1
        s.beat_audio = os.path.abspath(args.music)
        print("BEATS", bpy.ops.mmd_disperse.find_beats())
    effect.sync(s)
    compositor.add_bloom(scene)
    if args.glitch_fx:  # (on the beat when the beats were found)
        compositor.add_glitch(scene, s.frame_start, s.frame_end, s.glitch_rate,
                              beat=beats.beat_object() if s.beat_sync else None)
    if args.white_flash:
        print("WHITE FLASH", bpy.ops.mmd_disperse.add_white_flash())
    if s.impact_enable:
        print("IMPACT", bpy.ops.mmd_disperse.add_impact())

    print("FPS", scene.render.fps / scene.render.fps_base)
    frames = [int(f) for f in args.frames.split(",") if f]
    if args.anim:
        a, b = (int(v) for v in args.anim.split(":"))
        frames += list(range(a, b + 1))
        rbw = scene.rigidbody_world
        cache = rbw.point_cache if rbw is not None else None
        if cache is not None and not cache.is_baked:
            # (1.25) the model's physics (hair, skirt) must run: a simulation only ever steps on from the frame before,
            # so a clip starting part-way into the cache's range never ran it at all. (1.27) It starts at the dance's
            # first frame, where the rig was built (starting at the clip's first frame, mid-dance, every body snaps
            # from where it was built to where its bone is), and is played on up to the clip before rendering
            start = min(a, physics_start) if args.vmd else a
            cache.frame_start = start
            cache.frame_end = max(cache.frame_end, b)
            print("PHYSICS from", start, "to", cache.frame_end, "(pre-roll %d frames)" % (a - start), flush=True)
            for f in range(start, a):
                scene.frame_set(f)
    for f in frames:
        scene.frame_set(f)
        scene.render.filepath = os.path.join(args.out, "%04d.png" % f)
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print("RENDER %d %.1fs" % (f, time.time() - t0), flush=True)

    if args.save:
        scene.frame_set(s.frame_start + (s.frame_end - s.frame_start) // 3)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save), copy=True)
        print("SAVED", args.save)


main()
