import fnmatch

import bpy
from bpy.app.translations import pgettext_iface as iface_

from . import beats, chain, effect, motion
from .model import find_armature


class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MMD Disperse"


def _model_row(layout, settings, prop, role):
    row = layout.row(align=True)
    row.prop(settings, prop)
    row.operator("mmd_disperse.assign", text="", icon="EYEDROPPER").role = role
    if role == "TARGET":  # (1.31: a second copy of the old outfit as the new one)
        row.operator("mmd_disperse.copy_outfit", text="", icon="DUPLICATE")


class MMDDISPERSE_PT_main(_Panel, bpy.types.Panel):
    bl_label = "MMD Disperse"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse

        layout.operator_menu_enum("mmd_disperse.apply_preset", "preset", icon="PRESET")
        col = layout.column()
        _model_row(col, s, "base", "BASE")
        _model_row(col, s, "target", "TARGET")
        col.prop(s, "follow_base")

        col = layout.column()
        col.prop(s, "path")
        if s.path == "SURFACE":
            col.prop(s, "seeds")
        if s.path == "SPHERE" or (s.path == "SURFACE" and s.seeds != "LIMBS"):
            col.prop(s, "origin_mode")
            if s.origin_mode == "BONE":
                arm = find_armature(s.base or s.target)
                if arm is not None:
                    col.prop_search(s, "origin_bone", arm.data, "bones")
        if s.path == "SPHERE":
            col.prop(s, "space")
        if s.path == "SPIRAL":
            col.prop(s, "spiral_pitch")
        elif s.path in ("GARMENTS", "SLICES"):
            col.prop(s, "garment_order")
        elif s.path == "PARTS":  # 1.39
            col.prop(s, "part_order")
        elif s.path == "HAND":
            col.prop(s, "hand_side")
            col.prop(s, "hand_reach")
        elif s.path == "PICTURE":
            col.prop(s, "picture_front")
            if s.picture_front in ("WIPE", "FAN", "BRUSH"):
                col.prop(s, "picture_angle")
            elif s.picture_front in ("IRIS", "BURN", "CLOCK", "TAIJI"):
                col.prop(s, "picture_follow")
            else:
                col.prop(s, "hand_side")
                col.prop(s, "picture_brush")
            if context.scene.camera is None:
                col.label(text="Needs a scene camera", icon="ERROR")
        elif s.path == "SPOTLIGHT":
            col.prop(s, "spot_side")
        elif s.path == "SPRAY":
            col.prop(s, "hand_side")
            col.prop(s, "spray_reach")
        elif s.path == "MOTION":
            col.prop(s, "motion_amount")
        elif s.path == "ORIGINS":
            col.prop(s, "origins_style")
            col.prop(s, "origins_count")
            if s.origins_style != "SPARKS":
                col.prop(s, "origins_color")
            if s.origins_style == "TOKENS":
                col.prop(s, "origins_object")
        elif s.path == "PRINT":
            col.prop(s, "print_layers")
            col.prop(s, "print_supports")
            col.prop(s, "print_lasers")
        if s.path == "PARTS":  # (1.50)
            col.prop(s, "part_beats")
            if s.part_beats and not (s.beat_sync and beats.beat_object() is not None):
                col.label(text="Find the beats first", icon="INFO")
        col.prop(s, "trigger")
        if s.trigger in motion.MOMENTS:
            col.prop(s, "trigger_at")  # (1.50)
        if s.trigger != "NONE" and s.mask is not None and "mmd_disperse_trigger" in s.mask:
            found = float(s.mask["mmd_disperse_trigger"])
            if found >= 0.0:
                col.label(text=iface_("Found at frame %d") % round(found), translate=False, icon="CHECKMARK")
            else:
                col.label(text="Not found before the scene's end frame: starts at the start frame",
                          icon="INFO")

        col = layout.column(align=True)
        col.prop(s, "frame_start")
        col.prop(s, "frame_end")
        col = layout.column()
        col.prop(s, "direction")
        col.prop(s, "easing")
        col.prop(s, "leave_behind")
        if effect.missing_recording(s):
            col.label(text="Rebuild to record the motion", icon="INFO")

        layout.separator()
        row = layout.row(align=True)
        row.scale_y = 1.4
        row.operator("mmd_disperse.build", icon="MOD_PARTICLES")
        if s.mask is not None:
            row.operator("mmd_disperse.remove", text="", icon="TRASH")
            layout.prop(s, "mask")


class MMDDISPERSE_UL_chain(bpy.types.UIList):
    """The outfits worn before the old one, in order."""

    def draw_item(self, _context, layout, _data, item, _icon, _active_data, _active_propname, index=0):
        row = layout.row(align=True)
        row.label(text="%d" % (index + 1), translate=False)
        row.prop(item, "outfit", text="")


class MMDDISPERSE_PT_chain(_Panel, bpy.types.Panel):
    bl_label = "Outfits Before"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        s = context.scene.mmd_disperse
        row = layout.row()
        row.template_list("MMDDISPERSE_UL_chain", "", s, "chain", s, "chain_index", rows=3)
        col = row.column(align=True)
        col.operator("mmd_disperse.chain_add", icon="ADD", text="")
        col.operator("mmd_disperse.chain_remove", icon="REMOVE", text="")
        col.separator()
        col.operator("mmd_disperse.chain_move", icon="TRIA_UP", text="").way = "UP"
        col.operator("mmd_disperse.chain_move", icon="TRIA_DOWN", text="").way = "DOWN"
        layout.use_property_split = True
        layout.use_property_decorate = False
        col = layout.column()
        col.active = len(s.chain) > 0
        col.prop(s, "chain_pace")
        col.prop(s, "chain_cut")
        col = layout.column()
        col.prop(s, "chain_variant")
        sub = col.column()
        sub.active = bool(s.chain_variant.strip())
        sub.prop(s, "chain_variant_after")
        if s.chain and s.mask is not None:
            built = list(s.mask.get("mmd_disperse_chain_models", []))
            wanted = [m.root.name for m in chain.models(s)]
            if built != wanted:
                layout.label(text="Build again to wear the list", icon="INFO")
        if s.chain and not s.base:
            layout.label(text="Needs the old outfit", icon="ERROR")


class MMDDISPERSE_PT_edge(_Panel, bpy.types.Panel):
    bl_label = "Edge"
    bl_parent_id = "MMDDISPERSE_PT_main"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        row = layout.row(align=True)
        row.prop(s, "auto_size")
        row.operator("mmd_disperse.fit_size", text="", icon="FULLSCREEN_ENTER")
        col = layout.column(align=True)
        col.prop(s, "noise_scale")
        col.prop(s, "noise_detail")
        col.prop(s, "noise_amount")
        col = layout.column(align=True)
        col.prop(s, "edge_width")
        col.prop(s, "edge_push")
        col = layout.column(align=True)
        col.prop(s, "edge_glow")
        sub = col.column()
        sub.active = s.edge_glow
        sub.prop(s, "edge_glow_strength")
        col = layout.column(align=True)
        col.prop(s, "inner_glow")
        sub = col.column(align=True)
        sub.active = s.inner_glow
        sub.prop(s, "inner_glow_strength")
        sub.prop(s, "inner_depth")
        layout.prop(s, "subdivide")


class MMDDISPERSE_PT_wire(_Panel, bpy.types.Panel):
    bl_label = "Wire Layer"
    bl_parent_id = "MMDDISPERSE_PT_main"

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "wire_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.wire_enable
        layout.prop(s, "wire_hex")
        col = layout.column(align=True)
        col.prop(s, "wire_inner")
        col.prop(s, "wire_outer")
        col = layout.column(align=True)
        col.prop(s, "wire_radius")
        col.prop(s, "wire_lift")
        col.prop(s, "wire_resolution")
        col = layout.column()
        col.prop(s, "wire_color")
        col.prop(s, "glow_color")
        col.prop(s, "glow_strength")
        layout.operator("mmd_disperse.add_bloom", icon="LIGHT_SUN")


class MMDDISPERSE_PT_ring(_Panel, bpy.types.Panel):
    bl_label = "Front Ring"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "ring_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.ring_enable
        layout.prop(s, "ring_style")
        col = layout.column(align=True)
        col.prop(s, "ring_size")
        col.prop(s, "ring_strength")
        if s.path in ("SPHERE", "SURFACE", "GARMENTS", "HAND", "PICTURE", "SPOTLIGHT", "SPRAY", "MOTION", "SLICES",
                      "ORIGINS"):
            layout.label(text="Only with the sweeps, Spiral Up or Split from the Waist", icon="INFO")
        elif s.ring_style != "WATER":
            layout.label(text="Uses the glow color of the wire layer", icon="INFO")


class MMDDISPERSE_PT_picture(_Panel, bpy.types.Panel):
    bl_label = "Picture Front"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return context.scene.mmd_disperse.path == "PICTURE"

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "picture_show", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.picture_show
        front = s.picture_front
        if front != "SMEAR" and front != "BRUSH":
            layout.prop(s, "picture_glow")
        if front == "FAN":
            layout.prop(s, "paper_color")
        elif front == "BRUSH":
            layout.prop(s, "ink_color")
        elif front == "SMEAR":
            layout.prop(s, "paint_auto")
            col = layout.column()
            col.active = not s.paint_auto
            col.prop(s, "paint_color_a")
            col.prop(s, "paint_color_b")
        if front in ("WIPE", "IRIS", "FAN", "CLOCK", "TAIJI"):
            layout.label(text="Uses the glow color of the wire layer", icon="INFO")


class MMDDISPERSE_PT_lightning(_Panel, bpy.types.Panel):
    bl_label = "Lightning Arcs"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "arc_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.arc_enable
        col = layout.column(align=True)
        col.prop(s, "arc_count")
        col.prop(s, "arc_length")
        col.prop(s, "arc_reach")
        col.prop(s, "arc_thickness")
        col.prop(s, "arc_strength")
        col = layout.column()
        col.prop(s, "arc_strike")
        if s.arc_strike:
            col.prop(s, "finale_white")
            col.operator("mmd_disperse.add_white_flash", icon="NODE_COMPOSITING")
        layout.label(text="Uses the glow color of the wire layer", icon="INFO")


class MMDDISPERSE_PT_flames(_Panel, bpy.types.Panel):
    bl_label = "Toon Flames"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "flame_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.flame_enable
        layout.prop(s, "flame_mode")
        col = layout.column()
        col.prop(s, "flame_color")
        col.prop(s, "flame_strength")
        col = layout.column(align=True)
        col.prop(s, "flame_height")
        if s.flame_mode == "EDGE":
            col.prop(s, "flame_width")
        col.prop(s, "flame_count")
        if s.flame_mode == "AURA" and s.entrance not in effect.AT_ONCE:
            layout.label(text="Strongest when the new outfit is complete", icon="INFO")


class MMDDISPERSE_PT_impact(_Panel, bpy.types.Panel):
    bl_label = "Impact Frames"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "impact_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.impact_enable
        layout.prop(s, "impact_frames")
        layout.prop(s, "impact_shake")  # (1.50)
        layout.operator("mmd_disperse.add_impact", icon="NODE_COMPOSITING")
        col = layout.column()
        col.prop(s, "speed_lines")
        if s.speed_lines and context.scene.camera is None:
            col.label(text="Speed lines need a scene camera", icon="INFO")
        col.prop(s, "shockwave")
        sub = col.column()
        sub.active = s.shockwave
        sub.prop(s, "shock_size")


class MMDDISPERSE_PT_soul(_Panel, bpy.types.Panel):
    bl_label = "Soul Rings"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "soul_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.soul_enable
        col = layout.column(align=True)
        col.prop(s, "soul_count")
        col.prop(s, "soul_strength")
        layout.label(text="Yellow, purple, black and red by age", icon="INFO")


class MMDDISPERSE_PT_domain(_Panel, bpy.types.Panel):
    bl_label = "World Change"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "domain_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.domain_enable
        layout.prop(s, "domain_style")
        layout.prop(s, "domain_arrive")
        col = layout.column(align=True)
        col.prop(s, "domain_open")
        col.prop(s, "domain_hold")
        if s.domain_arrive != "BLINK":
            layout.prop(s, "domain_close")
        if s.domain_style != "STAGE":
            layout.prop(s, "domain_props")
        if context.scene.camera is None:
            layout.label(text="It opens out past the scene camera", icon="INFO")


class MMDDISPERSE_PT_shell(_Panel, bpy.types.Panel):
    bl_label = "Shell"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "shell_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.shell_enable
        layout.prop(s, "shell_style")
        col = layout.column(align=True)
        col.prop(s, "shell_size")
        col.prop(s, "shell_form")
        col = layout.column(align=True)
        col.prop(s, "shell_color")
        col.prop(s, "shell_glow")


class MMDDISPERSE_PT_lit(_Panel, bpy.types.Panel):
    bl_label = "Follow Spot and Spray"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return context.scene.mmd_disperse.path in ("SPOTLIGHT", "SPRAY")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        if s.path == "SPOTLIGHT":
            col = layout.column(align=True)
            col.prop(s, "spot_energy")
            col.prop(s, "spot_beam")
            layout.prop(s, "spot_color")
        else:
            layout.prop(s, "picture_show", text="Show the Mist")
            layout.prop(s, "spray_color")


class MMDDISPERSE_PT_lights(_Panel, bpy.types.Panel):
    bl_label = "Lights and Flash"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "lights_out")
        row = layout.row()
        row.active = s.lights_out
        row.prop(s, "lights_level")
        layout.prop(s, "flash_enable")
        col = layout.column(align=True)
        col.active = s.flash_enable
        col.prop(s, "flash_count")
        col.prop(s, "flash_power")
        col.prop(s, "flash_steps")
        layout.prop(s, "streaks")
        layout.prop(s, "cloud_enable")  # (1.45)
        col = layout.column(align=True)
        col.active = s.cloud_enable
        col.prop(s, "cloud_color")
        col.prop(s, "cloud_light")
        layout.prop(s, "belt_enable")  # (1.49)
        row = layout.row()
        row.active = s.belt_enable
        row.prop(s, "belt_glow")


class MMDDISPERSE_PT_finish(_Panel, bpy.types.Panel):
    bl_label = "Finishing Pose"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "finish_style")
        col = layout.column(align=True)
        col.active = s.finish_style != "NONE"
        col.prop(s, "finish_delay")
        col.prop(s, "finish_hold")
        if s.finish_style == "GACHA":
            layout.prop(s, "finish_rarity")
            layout.prop(s, "finish_title")
        if s.finish_style != "NONE" and context.scene.camera is None:
            layout.label(text="Needs a scene camera", icon="ERROR")


class MMDDISPERSE_PT_cover(_Panel, bpy.types.Panel):
    bl_label = "Cover the Dancer"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "cover_style")
        col = layout.column(align=True)
        col.active = s.cover_style != "NONE"
        if s.cover_style in ("CLOTH", "UMBRELLA", "CONFETTI", "BALLOONS", "FEATHERS", "CURTAIN", "SLOT"):
            col.prop(s, "cover_color")
        if s.cover_style == "EMOJI":
            col.prop(s, "cover_image")
        if s.cover_style == "SLOT":
            col.prop(s, "slot_tease")
            machine = next((o for o in bpy.data.objects if s.mask is not None
                            and o.get("mmd_disperse_cover") == s.mask and o.get("mmd_disperse_cover_kind") == "SLOT"),
                           None)
            first = machine.get("mmdd_slot_start") if machine is not None else None
            if first is not None and first < context.scene.frame_start:
                layout.label(text="The machine comes in before the scene starts: start the effect later",
                             icon="ERROR")
        if s.cover_style == "SWATCH":  # (1.51) the colour card
            col.prop(s, "swatch_pace")
            col.prop(s, "swatch_end")
            col.prop(s, "swatch_auto")
            col.prop(s, "swatch_color_a")
            col.prop(s, "swatch_color_b")
            col.prop(s, "swatch_color_c")
            if s.swatch_end != "HAND" and s.entrance != "SWAP":
                layout.label(text="Pair it with New Outfit Entrance: All at Once", icon="INFO")
        layout.prop(s, "stage_flames")
        if s.cover_style != "NONE":
            if context.scene.camera is None:
                layout.label(text="Needs a scene camera", icon="ERROR")
            elif s.mask is not None and s.mask.get("mmd_disperse_cover_seen") is None:
                layout.label(text="Build again to fit the cover", icon="INFO")


class MMDDISPERSE_PT_camera(_Panel, bpy.types.Panel):
    bl_label = "Camera and Time"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "moment_at")
        mask = s.mask
        at = mask.get("mmd_disperse_moment", -1) if mask is not None else -1
        if at is not None and at >= 0:
            if s.moment_at == "FACE" and not mask.get("mmd_disperse_at_face", False):
                layout.label(text=iface_("Her face is not reached (locked, or no eye bones): frame %d, the swap") % at,
                             translate=False, icon="INFO")
            else:
                layout.label(text=iface_("Big moment at frame %d") % at, translate=False, icon="TIME")
        layout.prop(s, "cue_markers")  # (1.50)
        layout.prop(s, "shot_enable")
        col = layout.column()
        col.active = s.shot_enable
        col.prop(s, "shot_style")
        if s.shot_style in ("DOLLY", "ORBIT", "CUTS", "EARTH", "PUPIL", "CLOSEUP"):
            col.prop(s, "shot_length")
        if s.shot_style == "ORBIT":
            col.prop(s, "shot_angle")
        if s.shot_enable and context.scene.camera is None:
            col.label(text="Needs a scene camera", icon="INFO")
        layout.prop(s, "time_warp")
        if s.time_warp != "NONE":
            layout.prop(s, "warp_length")
            if s.time_warp in ("SLOW", "FREEZE", "TWOS"):
                layout.prop(s, "warp_effect")
            layout.label(text="Removing the effect puts the dance back", icon="INFO")
        layout.separator()
        layout.prop(s, "toon_style")
        row = layout.row(heading="Float Up")
        row.prop(s, "float_up", text="")
        sub = row.row()
        sub.active = s.float_up
        sub.prop(s, "float_height", text="")
        layout.prop(s, "body_grow")
        if s.toon_style != "NONE" and s.entrance not in effect.AT_ONCE:
            layout.label(text="Pair it with All at Once", icon="INFO")


class MMDDISPERSE_PT_look(_Panel, bpy.types.Panel):
    bl_label = "Picture Look"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "look_style")
        col = layout.column()
        col.active = s.look_style != "NONE"
        col.prop(s, "look_length")
        if s.look_style == "SILHOUETTE":
            col.prop(s, "look_color")
        if s.look_style != "NONE":
            layout.label(text="Made in the compositor", icon="NODE_COMPOSITING")


class MMDDISPERSE_PT_trails(_Panel, bpy.types.Panel):
    bl_label = "Dance Ribbons and Steps"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "trail_enable")
        col = layout.column()
        col.active = s.trail_enable
        col.prop(s, "trail_style")
        col.prop(s, "trail_feet")
        sub = col.column(align=True)
        sub.prop(s, "trail_length")
        if s.trail_style != "PETALS":
            sub.prop(s, "trail_width")
            sub.prop(s, "trail_strength")
        layout.prop(s, "step_flowers")
        col = layout.column()
        col.active = s.step_flowers
        col.prop(s, "step_style")
        if s.trail_enable or s.step_flowers:
            layout.label(text="Build again after moving the model", icon="INFO")


class MMDDISPERSE_PT_entrance(_Panel, bpy.types.Panel):
    bl_label = "New Outfit Entrance"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "entrance")
        col = layout.column(align=True)
        col.prop(s, "reactor")
        sub = col.column(align=True)
        sub.active = s.reactor
        sub.prop(s, "reactor_size")
        col = layout.column(align=True)
        col.prop(s, "plates")
        sub = col.column(align=True)
        sub.active = s.plates
        sub.prop(s, "plate_size")
        sub.prop(s, "plate_lift")
        sub.prop(s, "plate_width")
        sub.prop(s, "plate_awaken")  # 1.39: the awakening
        if s.plates and s.plate_awaken:
            sub.prop(s, "seam_glow")
            row = sub.row(align=True)
            row.active = s.seam_glow > 0.0
            row.prop(s, "seam_color", text="")
            row.prop(s, "seam_depth")
        if s.entrance == "ASSEMBLE":
            col = layout.column(align=True)
            col.prop(s, "piece_size")
            col.prop(s, "fly_from")  # 1.39: mini armour
            if s.fly_from == "AROUND":
                col.prop(s, "fly_distance")
            col.prop(s, "fly_range")
            if s.fly_from == "AROUND":
                col.prop(s, "frag_spin")
            elif s.fly_from != "HINGE":  # (1.44: hinged pieces need nothing more)
                col.prop(s, "pack_place")
                if s.fly_from == "PACK":
                    col.prop(s, "pack_shell")
                    col.prop(s, "pack_scale")
                else:
                    col.prop(s, "ring_count")
                col.prop(s, "pack_size")
                col.prop(s, "pack_fold")
            col.prop(s, "lock_flash")
            col.prop(s, "lock_sparks")  # (1.44)
            col.prop(s, "lock_shake")
            col.prop(s, "lock_steam")  # (1.50)
            sub = col.column(align=True)
            sub.active = s.lock_steam > 0
            sub.prop(s, "lock_steam_size")
            sub = col.column(align=True)
            sub.active = s.fly_from != "HINGE"
            sub.prop(s, "land_moves")
            if s.fly_from not in ("AROUND", "HINGE") and s.path != "PARTS":
                layout.label(text="Path Part by Part puts the pieces on in turns", icon="INFO")
            if s.leave_behind and s.subdivide > 0:
                layout.label(text="Pieces fly in from fixed points only without Subdivide", icon="INFO")
        elif s.entrance == "CLAMP":
            layout.prop(s, "clamp_distance")
            layout.label(text="The frames use the wire layer's colors", icon="INFO")
        elif s.entrance == "GHOSTS":
            col = layout.column(align=True)
            col.prop(s, "ghost_count")
            col.prop(s, "ghost_distance")
            if not s.holo_enable:
                layout.label(text="Turn on the hologram for see-through ghosts", icon="INFO")
        elif s.entrance == "SCALES":
            col = layout.column(align=True)
            col.prop(s, "scale_size")
            col.prop(s, "flip_width")
            layout.label(text="The old outfit turns away on the other side", icon="INFO")
        elif s.entrance == "EVOLVE":
            layout.label(text="Uses the glow color and the edge glow strength", icon="INFO")
        elif s.entrance == "POOF":
            layout.prop(s, "smoke_style")
            col = layout.column(align=True)
            col.prop(s, "smoke_count")
            col.prop(s, "smoke_size")
        elif s.entrance == "SHADOW":
            layout.prop(s, "shadow_dir")
        elif s.entrance == "BEAM":
            col = layout.column(align=True)
            col.prop(s, "beam_sparkles")
            col.prop(s, "beam_strength")
            col.prop(s, "particle_size")
            layout.prop(s, "particle_color")
            layout.label(text="The column uses the glow color", icon="INFO")
        elif s.entrance in ("GIANT", "ARMS"):
            col = layout.column(align=True)
            if s.entrance == "GIANT":
                col.prop(s, "spirit_scale")
                col.prop(s, "spirit_distance")
            else:
                col.prop(s, "arm_pairs")
                col.prop(s, "arm_spread")
                col.prop(s, "arm_heads")
            col = layout.column(align=True)
            col.prop(s, "spirit_color")
            col.prop(s, "spirit_glow")
        elif s.entrance == "LOTUS":
            layout.prop(s, "lotus_petals")
            layout.prop(s, "particle_color")
            layout.label(text="The petals' rim uses the glow color", icon="INFO")


class MMDDISPERSE_PT_paint(_Panel, bpy.types.Panel):
    bl_label = "Line Art and Ink"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "paint_style")
        if s.paint_style == "CODE":
            layout.prop(s, "paint_width")
            layout.label(text="Uses the glow color of the wire layer", icon="INFO")
            return
        if s.paint_style == "NONE" and s.old_surface != "INK":
            return
        col = layout.column(align=True)
        col.prop(s, "paint_width")
        if s.paint_style == "LINEART":
            col.prop(s, "sketch_width")
        col.prop(s, "outline_width")
        col = layout.column()
        col.prop(s, "paper_color")
        col.prop(s, "ink_color")


class MMDDISPERSE_PT_undersuit(_Panel, bpy.types.Panel):
    bl_label = "Dark Undersuit"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "layer_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.layer_enable
        layout.prop(s, "layer_style")
        col = layout.column(align=True)
        col.prop(s, "layer_width")
        col.prop(s, "layer_wait")  # (1.50)
        if s.layer_style == "GOO":
            layout.label(text="Uses the goo color of the symbiote", icon="INFO")
            return
        col.prop(s, "layer_color")
        col.prop(s, "layer_lines")
        layout.label(text="The seam glows with the edge glow", icon="INFO")


class MMDDISPERSE_PT_venom(_Panel, bpy.types.Panel):
    bl_label = "Symbiote"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "venom_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        # (1.30) the two whole-film presets one click away: they are hard to find among all the presets
        row = layout.row(align=True)
        for key, label in (("VENOM_CLASSIC", "Symbiote, the Classic Beats"),
                           ("VENOM_SNAP", "Symbiote, Then It Snaps Back")):
            op = row.operator("mmd_disperse.apply_preset", text=iface_(label), translate=False, icon="PRESET")
            op.preset = key
        # (1.36) and the one that turns her into another model altogether
        op = layout.operator("mmd_disperse.apply_preset", text=iface_("Symbiote, Becoming It"), translate=False,
                             icon="PRESET")
        op.preset = "VENOM_BECOME"
        layout = layout.column()
        layout.active = s.venom_enable
        layout.prop(s, "venom_look")  # (1.42)
        col = layout.column(align=True)
        col.prop(s, "venom_tendrils")
        col.prop(s, "venom_length")
        col.prop(s, "venom_thickness")
        col.prop(s, "venom_speed")
        col.prop(s, "venom_coil")
        layout.prop(s, "venom_feelers")
        layout.prop(s, "venom_webs")
        col = layout.column(align=True)
        col.prop(s, "venom_strands")
        col.prop(s, "venom_drips")
        col = layout.column(align=True)
        col.prop(s, "venom_color")
        col.prop(s, "venom_metallic")
        col.prop(s, "venom_sheen")
        col.prop(s, "venom_pulse")
        col = layout.column(align=True)
        col.prop(s, "venom_eyes")
        col.prop(s, "layer_stay")
        sub = col.column(align=True)
        sub.active = s.venom_eyes
        sub.prop(s, "venom_teeth")
        sub_f = sub.column(align=True)
        sub_f.active = s.venom_eyes and s.venom_teeth
        sub_f.prop(s, "venom_fangs")
        sub.prop(s, "venom_hair")
        sub.prop(s, "venom_split")
        sub2 = sub.column(align=True)
        sub2.active = s.venom_eyes and s.venom_split
        sub2.prop(s, "venom_split_after")
        sub2.prop(s, "venom_split_hold")
        sub.prop(s, "venom_mask_only")  # (1.51) the hollow mask
        sub.prop(s, "venom_mask_stripes")
        sub.prop(s, "venom_roar")
        # (1.37) the eyes turning evil: the drawn ones, or a new model's own
        evil_col = layout.column(align=True)
        evil_col.prop(s, "venom_evil_eyes")
        evil_sub = evil_col.column(align=True)
        evil_sub.active = s.venom_evil_eyes
        evil_sub.prop(s, "venom_evil_color")
        evil_sub.prop(s, "venom_evil_glow")
        evil_sub.prop(s, "venom_evil_light")
        sub3 = sub.column(align=True)
        sub3.active = s.venom_eyes and s.venom_roar
        sub3.prop(s, "venom_roar_time")
        sub3.prop(s, "venom_slime")
        col = layout.column(align=True)
        col.prop(s, "venom_back")
        sub = col.column(align=True)
        sub.active = s.venom_back > 0
        sub.prop(s, "venom_back_length")
        col = layout.column(align=True)
        col.prop(s, "venom_retract")
        sub = col.column(align=True)
        sub.active = s.venom_retract
        sub.prop(s, "venom_retract_after")
        sub = layout.column()
        sub.active = s.venom_roar or s.venom_back > 0
        sub.prop(s, "venom_inertia")
        sub = layout.column()  # (1.50)
        sub.active = s.venom_back > 0
        sub.prop(s, "venom_whip")
        if s.venom_back > 0 and s.venom_whip > 0.0 and not (s.beat_sync and beats.beat_object() is not None):
            sub.label(text="Find the beats first", icon="INFO")
        # (1.30: the patterns are wildcards - the default "*face*" locks her face too)
        if s.venom_eyes and s.use_lock and any(fnmatch.fnmatchcase(name, p.strip().lower())
                                               for p in s.lock_patterns.split(";") if p.strip()
                                               for name in ("face", "eye", "顔", "目")):
            layout.label(text="Eyes need the goo on her face: unlock Face* and Eye*", icon="INFO")
        if not (s.layer_enable and s.layer_style == "GOO"):
            layout.label(text="Goo coat: Dark Undersuit, Symbiote Goo style", icon="INFO")
        if s.old_surface != "VEINS":
            layout.label(text="Black veins: Old Outfit Surface", icon="INFO")


class MMDDISPERSE_PT_surface(_Panel, bpy.types.Panel):
    bl_label = "Old Outfit Surface"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "old_surface")
        if s.old_surface == "NONE":
            return
        col = layout.column(align=True)
        col.prop(s, "surface_width")
        col.prop(s, "surface_prelude")
        if s.old_surface == "CODE":
            layout.label(text="Uses the glow color of the wire layer", icon="INFO")
        elif s.old_surface != "INK":
            col.prop(s, "surface_color")
        if s.old_surface == "FROST":
            col = layout.column(align=True)
            col.prop(s, "ice_clarity")
            col.prop(s, "ice_crystals")
            col.prop(s, "crystal_size")
        elif s.old_surface == "SILK":
            col = layout.column(align=True)
            col.prop(s, "silk_swell")
            col.prop(s, "silk_threads")
            sub = col.column(align=True)
            sub.active = s.silk_threads
            sub.prop(s, "thread_turns")
        elif s.old_surface == "GEM":  # (1.26)
            col = layout.column(align=True)
            col.prop(s, "crown_enable")
            sub = col.column(align=True)
            sub.active = s.crown_enable
            sub.prop(s, "crown_time")


class MMDDISPERSE_PT_tint(_Panel, bpy.types.Panel):
    bl_label = "Recolour"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        col = layout.column(align=True)  # (1.51) the new outfit's bare skin in another colour
        col.prop(s, "skin_tint")
        sub = col.column(align=True)
        sub.active = s.skin_tint
        sub.prop(s, "skin_tint_color")
        layout.prop(s, "tint_style")
        if s.tint_style == "NONE":
            if s.skin_tint and context.scene.render.engine == "CYCLES":
                layout.label(text="Shows in EEVEE only", icon="ERROR")
            return
        col = layout.column(align=True)
        col.prop(s, "tint_count")
        col.prop(s, "tint_length")
        if s.tint_style == "TUG":
            col = layout.column(align=True)
            col.prop(s, "tint_color_a")
            col.prop(s, "tint_color_b")
        if context.scene.render.engine == "CYCLES":
            layout.label(text="Shows in EEVEE only", icon="ERROR")
        elif not s.beat_sync:
            layout.label(text="On the beats: Sync to Beat (Music Beats)", icon="INFO")


class MMDDISPERSE_PT_dimension(_Panel, bpy.types.Panel):
    bl_label = "Dimension Switch"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "dim_style")
        if s.dim_style == "NONE":
            return
        col = layout.column(align=True)
        col.prop(s, "dim_reverse")
        if s.dim_style == "BEATS":
            col.prop(s, "dim_length")
        col = layout.column(align=True)
        col.prop(s, "dim_cel")
        if s.dim_cel:
            col.prop(s, "dim_outline")
        col = layout.column(align=True)
        col.prop(s, "dim_film")
        col.prop(s, "dim_lights")
        if s.dim_style == "BEATS" and not s.beat_sync:
            layout.label(text="On the beats: Sync to Beat (Music Beats)", icon="INFO")


class MMDDISPERSE_PT_totem(_Panel, bpy.types.Panel):
    bl_label = "Totem in the Mist"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "totem_enable")
        if not s.totem_enable:
            return
        col = layout.column(align=True)
        col.prop(s, "totem_shape")
        if s.totem_shape == "TEXT":
            col.prop(s, "totem_text")
            col.prop(s, "totem_font")
        elif s.totem_shape == "OBJECT":
            col.prop(s, "totem_object")
        col = layout.column(align=True)
        col.prop(s, "totem_color")
        col.prop(s, "totem_size")
        col.prop(s, "totem_lead")
        if s.trigger != "RAISE":
            layout.label(text="Best with Start On: Hand to the Sky", icon="INFO")
        if s.totem_shape == "OBJECT" and s.totem_object is None:
            layout.label(text="Pick a mesh", icon="ERROR")


class MMDDISPERSE_PT_ghost(_Panel, bpy.types.Panel):
    bl_label = "Ghost"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "ghost_enable")
        if not s.ghost_enable:
            return
        col = layout.column(align=True)
        col.prop(s, "ghost_color")
        col.prop(s, "ghost_alpha")
        col.prop(s, "ghost_glow")
        col = layout.column(align=True)
        col.prop(s, "ghost_mist")
        col.prop(s, "ghost_light")
        col.prop(s, "float_up")
        if s.float_up:
            col.prop(s, "float_height")


class MMDDISPERSE_PT_puppet(_Panel, bpy.types.Panel):
    bl_label = "Marionette"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "puppet_enable")
        if not s.puppet_enable:
            return
        col = layout.column(align=True)
        col.prop(s, "puppet_color")
        col.prop(s, "float_up")
        col.prop(s, "time_warp")
        if s.time_warp == "TWOS":
            col.prop(s, "warp_length")
        if not s.beat_sync:
            layout.label(text="On the beats: Sync to Beat (Music Beats)", icon="INFO")


class MMDDISPERSE_PT_shadowplay(_Panel, bpy.types.Panel):
    bl_label = "Shadow Play / Painting"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "shadow_enable")
        if not s.shadow_enable:
            return
        layout.prop(s, "shadow_style")
        col = layout.column(align=True)
        if s.shadow_style == "SHADOW":
            col.prop(s, "shadow_color")
        col.prop(s, "shadow_length")
        col.prop(s, "time_warp")
        if s.time_warp == "TWOS":
            col.prop(s, "warp_length")


class MMDDISPERSE_PT_mirror(_Panel, bpy.types.Panel):
    bl_label = "Mirror First"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "mirror_enable")
        if not s.mirror_enable:
            return
        col = layout.column(align=True)
        col.prop(s, "mirror_length")
        col.prop(s, "mirror_first")
        if context.scene.camera is None:
            layout.label(text="Needs a scene camera", icon="ERROR")


class MMDDISPERSE_PT_twin(_Panel, bpy.types.Panel):
    bl_label = "Twin Beside Her"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "twin_style")
        if s.twin_style == "NONE":
            return
        col = layout.column(align=True)
        col.prop(s, "twin_side")
        col.prop(s, "twin_distance")
        col.prop(s, "twin_lead")
        if s.twin_style == "SHADOW":
            col.prop(s, "twin_color")
            if s.path not in effect.twin.SIDEWAYS:
                layout.label(text="Give the path a sweep across her", icon="INFO")
        else:
            col.prop(s, "twin_embers")
        layout.label(text="Build again after changing these", icon="INFO")


class MMDDISPERSE_PT_talisman(_Panel, bpy.types.Panel):
    bl_label = "Talismans"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "talisman_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.talisman_enable
        col = layout.column(align=True)
        col.prop(s, "talisman_count")
        col.prop(s, "talisman_time")
        col.prop(s, "talisman_burn")


class MMDDISPERSE_PT_plumage(_Panel, bpy.types.Panel):
    bl_label = "Feathers and Flowers"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "plume_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.plume_enable
        col = layout.column(align=True)
        col.prop(s, "plume_style")
        col.prop(s, "plume_count")
        col.prop(s, "plume_time")
        layout.prop(s, "plume_color")


class MMDDISPERSE_PT_morph(_Panel, bpy.types.Panel):
    bl_label = "Morph"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "morph_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.morph_enable
        col = layout.column(align=True)
        col.prop(s, "morph_style")
        col.prop(s, "morph_time")
        if s.morph_style == "SKIRT":
            layout.prop(s, "morph_parts")


class MMDDISPERSE_PT_become(_Panel, bpy.types.Panel):
    bl_label = "Becomes Another Model"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "become_fit")
        col = layout.column(align=True)
        col.prop(s, "become_rise")
        sub = col.column(align=True)
        sub.active = abs(s.become_rise - 1.0) > 1e-4
        sub.prop(s, "become_rise_time")
        col = layout.column(align=True)
        col.prop(s, "become_roar")
        sub = col.column(align=True)
        sub.active = s.become_roar
        sub.prop(s, "venom_roar_time")
        col = layout.column(align=True)  # (1.38)
        col.prop(s, "become_swell")
        sub = col.column(align=True)
        sub.active = s.become_swell
        sub.prop(s, "become_swell_width")
        col = layout.column(align=True)  # (1.47)
        col.prop(s, "umbra_enable")
        sub = col.column(align=True)
        sub.active = s.umbra_enable
        sub.prop(s, "umbra_lead")
        sub.prop(s, "umbra_wall")
        col = layout.column(align=True)  # (1.43)
        col.prop(s, "become_from")
        sub = col.column(align=True)
        sub.active = s.become_from == "SKY"
        sub.prop(s, "drop_height")
        sub.prop(s, "drop_time")
        col = layout.column(align=True)  # (1.42)
        col.prop(s, "become_back")
        sub = col.column(align=True)
        sub.active = s.become_back
        sub.prop(s, "become_back_after")
        sub.prop(s, "become_back_time")
        mask = s.mask
        if mask is not None and not mask.get("mmd_disperse_own_skeleton"):
            layout.label(text="The new outfit follows the old skeleton: these do nothing", icon="INFO")
        else:
            layout.label(text="Give the new model the same dance (its own skeleton)", icon="INFO")


class MMDDISPERSE_PT_monster(_Panel, bpy.types.Panel):
    bl_label = "Monster Signs"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        col = layout.column(align=True)
        col.prop(s, "grow_horns")
        col.prop(s, "grow_blades")
        col.prop(s, "grow_plates")
        col.prop(s, "grow_eyes")
        col.prop(s, "grow_palm_eye")  # (1.42)
        col.prop(s, "grow_tail")
        col = layout.column(align=True)
        col.active = (s.grow_horns or s.grow_blades != "NONE" or s.grow_plates or s.grow_eyes > 0 or s.grow_tail
                      or s.grow_palm_eye)
        col.prop(s, "grow_on")
        col.prop(s, "grow_size")
        sub = col.column(align=True)
        sub.active = s.grow_on == "OLD"
        sub.prop(s, "grow_ahead")
        col.prop(s, "grow_color")
        col.prop(s, "grow_eye_color")
        col.prop(s, "grow_glow")
        col = layout.column(align=True)
        col.prop(s, "old_bulges")
        sub = col.column(align=True)
        sub.active = s.old_bulges > 0.0
        sub.prop(s, "bulge_size")
        layout.prop(s, "first_limb")
        col = layout.column(align=True)  # (1.46)
        col.prop(s, "wings_enable")
        sub = col.column(align=True)
        sub.active = s.wings_enable
        sub.prop(s, "wings_style")
        sub.prop(s, "wings_span")
        sub.prop(s, "wings_color")
        sub.prop(s, "wings_glow")
        sub.prop(s, "wings_fall")
        col = layout.column(align=True)  # (1.43)
        col.prop(s, "steam_enable")
        sub = col.column(align=True)
        sub.active = s.steam_enable
        sub.prop(s, "steam_time")
        sub.prop(s, "steam_amount")
        sub.prop(s, "steam_size")
        col = layout.column(align=True)  # (1.42)
        col.prop(s, "bones_first")
        sub = col.column(align=True)
        sub.active = s.bones_first
        sub.prop(s, "flesh_width")
        sub.prop(s, "bone_glow")
        sub.prop(s, "bone_color")


class MMDDISPERSE_PT_dots(_Panel, bpy.types.Panel):
    bl_label = "Splat Storm and Blocks"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        dots = ("SPLATS", "BLOCKS")
        used = s.exit_style in dots or s.entrance in dots
        col = layout.column(align=True)
        col.active = used
        col.prop(s, "dot_chance")
        col.prop(s, "dot_size")
        col.prop(s, "dot_flight")
        col = layout.column(align=True)
        col.active = "SPLATS" in (s.exit_style, s.entrance)
        col.prop(s, "splat_motion")
        col.prop(s, "splat_spin")
        sub = layout.column(align=True)
        sub.active = used
        sub.prop(s, "splat_rise")
        if not used:
            layout.label(text="Old Outfit Exit or New Outfit Entrance: Splat Storm or Toy Blocks", icon="INFO")


class MMDDISPERSE_PT_glass(_Panel, bpy.types.Panel):
    bl_label = "Liquid Glass"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "glass_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.glass_enable
        col = layout.column(align=True)
        col.prop(s, "glass_drops")
        col.prop(s, "glass_size")
        if s.path not in ("UP", "DOWN", "LEFT_RIGHT", "RIGHT_LEFT", "FRONT_BACK", "BACK_FRONT"):
            layout.label(text="Needs a sweeping path (up, down, across ...)", icon="INFO")


class MMDDISPERSE_PT_wind(_Panel, bpy.types.Panel):
    bl_label = "Wind at the Change"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        from . import gust

        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "wind_style")
        if s.wind_style == "NONE":
            return
        col = layout.column(align=True)
        col.prop(s, "wind_strength")
        col.prop(s, "wind_time")
        if not gust.bodies(context.scene):
            layout.label(text="Blows the model's physics: build it with mmd_tools", icon="INFO")


class MMDDISPERSE_PT_fumble(_Panel, bpy.types.Panel):
    bl_label = "Fumble"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "fumble_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.fumble_enable
        layout.prop(s, "fumble_parts")
        col = layout.column(align=True)
        col.prop(s, "fumble_delay")
        col.prop(s, "fumble_smoke")


class MMDDISPERSE_PT_peel(_Panel, bpy.types.Panel):
    bl_label = "Tear Off"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "peel_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.peel_enable
        col = layout.column(align=True)
        col.prop(s, "peel_style")
        col.prop(s, "peel_time")
        if s.peel_style == "FLIP":
            col.prop(s, "peel_hold")
        if s.peel_style == "STRIPS":
            col.prop(s, "peel_strips")
        if s.peel_style == "SHATTER":  # (1.23: one layer; the fire in the glow colour)
            col.prop(s, "peel_chunks")
            layout.prop(s, "glow_color", text="Fire")
        else:
            col = layout.column(align=True)
            col.prop(s, "peel_layers")
            if s.peel_layers > 1:
                col.prop(s, "peel_layer_gap")
        layout.prop(s, "peel_lining")
        row = layout.row(align=True)
        row.prop(s, "peel_threads")
        sub = row.row(align=True)
        sub.active = s.peel_threads > 0.0
        sub.prop(s, "peel_thread_color", text="")
        layout.prop(s, "peel_keep")


class MMDDISPERSE_PT_sweat(_Panel, bpy.types.Panel):
    bl_label = "Sweat"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "sweat_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.sweat_enable
        col = layout.column(align=True)
        col.prop(s, "sweat_amount")
        col.prop(s, "sweat_time")


class MMDDISPERSE_PT_title(_Panel, bpy.types.Panel):
    bl_label = "Big Title"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "title_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.title_enable
        col = layout.column(align=True)
        col.prop(s, "title_text")
        col.prop(s, "title_font")
        layout.prop(s, "title_upright")
        layout.prop(s, "title_style")
        layout.prop(s, "title_end")
        layout.prop(s, "title_time")
        if bpy.app.version < (4, 0, 0) and not s.title_font and any(ord(c) > 0x2E7F for c in s.title_text):
            layout.label(text="Pick a font with these characters", icon="INFO")
        if context.scene.camera is None:
            layout.label(text="Needs a scene camera", icon="ERROR")


class MMDDISPERSE_PT_echo(_Panel, bpy.types.Panel):
    bl_label = "Multiple Exposure"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "echo_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.echo_enable
        layout.prop(s, "echo_style")
        col = layout.column(align=True)
        col.prop(s, "echo_count")
        col.prop(s, "echo_spread")
        col.prop(s, "echo_length")


class MMDDISPERSE_PT_afterimage(_Panel, bpy.types.Panel):
    bl_label = "Rainbow Afterimages"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "after_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.after_enable
        layout.prop(s, "after_style")
        col = layout.column(align=True)
        col.prop(s, "after_count")
        col.prop(s, "after_gap")
        col = layout.column(align=True)
        col.prop(s, "after_lead")
        col.prop(s, "after_tail")
        col = layout.column(align=True)
        col.prop(s, "after_drift")
        col.prop(s, "after_glow")


class MMDDISPERSE_PT_hologram(_Panel, bpy.types.Panel):
    bl_label = "Hologram / Veil"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "holo_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.holo_enable
        layout.prop(s, "holo_style")
        col = layout.column(align=True)
        col.prop(s, "holo_width")
        col.prop(s, "holo_opacity")
        col.prop(s, "holo_strength")
        layout.label(text="Uses the glow color of the wire layer", icon="INFO")


class MMDDISPERSE_PT_glitch(_Panel, bpy.types.Panel):
    bl_label = "Glitch"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "glitch_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.glitch_enable
        col = layout.column(align=True)
        col.prop(s, "glitch_width")
        col.prop(s, "glitch_slice")
        col.prop(s, "glitch_rate")
        col.prop(s, "glitch_shift")
        layout.prop(s, "glitch_flash")
        layout.operator("mmd_disperse.add_glitch_fx", icon="SEQ_CHROMA_SCOPE")


class MMDDISPERSE_PT_beats(_Panel, bpy.types.Panel):
    bl_label = "Music Beats"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "beat_sync", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        col = layout.column()
        col.prop(s, "beat_audio")
        row = col.row(align=True)
        row.prop(s, "beat_sensitivity")
        row.operator("mmd_disperse.find_beats", text="", icon="SOUND")
        found = beats.beat_object()
        if found is not None:
            col.label(text="{} beats".format(found.get(beats.P_BEATS, 0)), icon="CHECKMARK")
        elif s.beat_sync:
            col.label(text="Find the beats first", icon="INFO")
        layout.label(text="Glitch, wires, rim, finale and particles follow them", icon="INFO")
        col = layout.column()
        col.prop(s, "music_pace")
        col.operator_menu_enum("mmd_disperse.suggest_moment", "where", text="Suggest the Moment", icon="TIME")


class MMDDISPERSE_PT_ribbons(_Panel, bpy.types.Panel):
    bl_label = "Light Ribbons"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "ribbon_enable", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.ribbon_enable
        col = layout.column(align=True)
        col.prop(s, "ribbon_turns")
        col.prop(s, "ribbon_width")
        col.prop(s, "ribbon_linger")
        col.prop(s, "ribbon_strength")
        layout.label(text="Uses the glow color of the wire layer", icon="INFO")


class MMDDISPERSE_PT_finale(_Panel, bpy.types.Panel):
    bl_label = "Finale Flash"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.mmd_disperse, "finale", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.active = s.finale
        layout.prop(s, "finale_style")
        col = layout.column(align=True)
        col.prop(s, "finale_length")
        col.prop(s, "finale_glow")
        if s.finale_style == "SWEEP":
            col.prop(s, "finale_width")
        col = layout.column(align=True)
        col.prop(s, "finale_sparkles")
        col.prop(s, "finale_distance")
        col.prop(s, "particle_size")
        col = layout.column()
        col.prop(s, "particle_color")
        col.prop(s, "particle_glow")
        col = layout.column()
        col.prop(s, "finale_white")
        col.operator("mmd_disperse.add_white_flash", icon="NODE_COMPOSITING")


class MMDDISPERSE_PT_old(_Panel, bpy.types.Panel):
    bl_label = "Old Outfit Cleanup"
    bl_parent_id = "MMDDISPERSE_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        if s.entrance == "SCALES":
            layout.label(text="The old outfit turns over with the scales", icon="INFO")
        col = layout.column()
        col.active = s.entrance != "SCALES"
        col.prop(s, "exit_style")
        col.prop(s, "exit_timing")
        if s.exit_style == "SHRINK":
            col = layout.column(align=True)
            col.prop(s, "base_shrink")
            col.prop(s, "base_delete_offset")
        elif s.exit_style == "CHUNKS":
            col = layout.column(align=True)
            col.prop(s, "piece_size")
            col.prop(s, "chunk_force")
            col.prop(s, "frag_life")
            col.prop(s, "frag_spin")
        elif s.exit_style == "SUCK":
            col = layout.column(align=True)
            col.prop(s, "frag_size")
            col.prop(s, "frag_subdivide")
            col.prop(s, "frag_life")
            col.prop(s, "suck_turns")
            col.prop(s, "frag_spin")
        elif s.exit_style == "HUSK":
            col = layout.column(align=True)
            col.prop(s, "husk_motion")
            if s.husk_motion == "DANCE":
                col.prop(s, "split_side")
                col.prop(s, "split_distance")
                col.prop(s, "split_mirror")
            col = layout.column(align=True)
            col.prop(s, "husk_style")
            col.prop(s, "husk_away")
            col.prop(s, "husk_hold")
            col.prop(s, "husk_time")
            if s.husk_away == "CRUMBLE":
                col = layout.column(align=True)
                col.prop(s, "frag_burst")
                col.prop(s, "frag_wind")
                col.prop(s, "frag_wind_dir")
                col.prop(s, "frag_turbulence")
            if s.husk_motion == "STILL":
                layout.label(text="Building records where it is left behind", icon="INFO")
        else:
            col = layout.column(align=True)
            col.prop(s, "frag_size")
            col.prop(s, "frag_subdivide")
            col.prop(s, "frag_life")
            col = layout.column(align=True)
            col.prop(s, "frag_burst")
            col.prop(s, "frag_wind")
            col.prop(s, "frag_wind_dir")
            col.prop(s, "frag_turbulence")
            col.prop(s, "frag_spin")
        col = layout.column(align=True)
        if s.exit_style != "SHRINK":
            col.prop(s, "frag_glow")
        col.prop(s, "silhouette")
        sub = col.column(align=True)
        sub.active = s.silhouette
        sub.prop(s, "silhouette_width")
        sub = col.column()
        sub.active = s.silhouette or (s.frag_glow and s.exit_style != "SHRINK")
        sub.prop(s, "frag_glow_strength")
        layout.prop(s, "use_lock")
        col = layout.column()
        col.active = s.use_lock
        col.prop(s, "lock_patterns")
        col.label(text="Rebuild to apply the patterns", icon="INFO")


class MMDDISPERSE_PT_particles(_Panel, bpy.types.Panel):
    bl_label = "Particles"
    bl_parent_id = "MMDDISPERSE_PT_old"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = context.scene.mmd_disperse
        layout.prop(s, "particles")
        if s.particles == "NONE":
            return
        col = layout.column(align=True)
        if s.particles == "OBJECT":
            col.prop(s, "particle_object")
        col.prop(s, "particle_count")
        col.prop(s, "particle_size")
        col.prop(s, "particle_life")
        if s.particles in ("BUTTERFLY", "BAT"):
            col.prop(s, "flap_speed")
        if s.particles not in ("OBJECT", "CARD", "BAT", "INK"):  # those have colours of their own
            col = layout.column()
            col.prop(s, "particle_color")
            col.prop(s, "particle_glow")


classes = (
    MMDDISPERSE_UL_chain,
    MMDDISPERSE_PT_main,
    MMDDISPERSE_PT_chain,
    MMDDISPERSE_PT_edge,
    MMDDISPERSE_PT_wire,
    MMDDISPERSE_PT_ring,
    MMDDISPERSE_PT_picture,
    MMDDISPERSE_PT_lightning,
    MMDDISPERSE_PT_flames,
    MMDDISPERSE_PT_impact,
    MMDDISPERSE_PT_soul,
    MMDDISPERSE_PT_domain,
    MMDDISPERSE_PT_shell,
    MMDDISPERSE_PT_lit,
    MMDDISPERSE_PT_lights,
    MMDDISPERSE_PT_finish,
    MMDDISPERSE_PT_cover,
    MMDDISPERSE_PT_camera,
    MMDDISPERSE_PT_look,
    MMDDISPERSE_PT_trails,
    MMDDISPERSE_PT_entrance,
    MMDDISPERSE_PT_paint,
    MMDDISPERSE_PT_undersuit,
    MMDDISPERSE_PT_venom,
    MMDDISPERSE_PT_surface,
    MMDDISPERSE_PT_tint,
    MMDDISPERSE_PT_dimension,
    MMDDISPERSE_PT_totem,
    MMDDISPERSE_PT_ghost,
    MMDDISPERSE_PT_puppet,
    MMDDISPERSE_PT_shadowplay,
    MMDDISPERSE_PT_mirror,
    MMDDISPERSE_PT_twin,
    MMDDISPERSE_PT_echo,
    MMDDISPERSE_PT_afterimage,
    MMDDISPERSE_PT_title,
    MMDDISPERSE_PT_sweat,
    MMDDISPERSE_PT_peel,
    MMDDISPERSE_PT_fumble,
    MMDDISPERSE_PT_talisman,
    MMDDISPERSE_PT_plumage,
    MMDDISPERSE_PT_morph,
    MMDDISPERSE_PT_wind,
    MMDDISPERSE_PT_become,
    MMDDISPERSE_PT_monster,
    MMDDISPERSE_PT_dots,
    MMDDISPERSE_PT_glass,
    MMDDISPERSE_PT_hologram,
    MMDDISPERSE_PT_glitch,
    MMDDISPERSE_PT_beats,
    MMDDISPERSE_PT_ribbons,
    MMDDISPERSE_PT_finale,
    MMDDISPERSE_PT_old,
    MMDDISPERSE_PT_particles,
)
