import bpy
from bpy.props import EnumProperty

from . import beats, compositor, effect, materials, model, presets


class MMDDISPERSE_OT_assign(bpy.types.Operator):
    """Use the active object's model"""

    bl_idname = "mmd_disperse.assign"
    bl_label = "Use Active"
    bl_options = {"REGISTER", "UNDO"}

    role: EnumProperty(items=(("BASE", "Old Outfit", ""), ("TARGET", "New Outfit", "")))

    @classmethod
    def poll(cls, context):
        return context.active_object is not None

    def execute(self, context):
        settings = context.scene.mmd_disperse
        ob = context.active_object
        if self.role == "BASE":
            settings.base = ob
        else:
            settings.target = ob
        return {"FINISHED"}


class MMDDISPERSE_OT_copy_outfit(bpy.types.Operator):
    """Copy the old outfit's model as the new one (own materials; it follows the old armature and physics)"""

    bl_idname = "mmd_disperse.copy_outfit"
    bl_label = "Copy the Old Outfit as the New One"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.scene.mmd_disperse.base is not None

    def execute(self, context):
        settings = context.scene.mmd_disperse
        found = model.resolve(settings.base)
        if not found:
            self.report({"ERROR"}, "The outfit has no meshes")
            return {"CANCELLED"}
        if any(ob.get(effect.P_ROLE) is not None for ob in found.meshes):
            self.report({"ERROR"}, "Remove the effect first: the old outfit carries it")
            return {"CANCELLED"}
        settings.target = model.copy_model(found.root)
        settings.follow_base = True
        self.report({"INFO"}, "Copied the old outfit as the new one")
        return {"FINISHED"}


class MMDDISPERSE_OT_build(bpy.types.Operator):
    """Create the mask, the Geometry Nodes modifiers and the wire material"""

    bl_idname = "mmd_disperse.build"
    bl_label = "Build Transformation"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        settings = context.scene.mmd_disperse
        return settings.target is not None or settings.base is not None

    def execute(self, context):
        settings = context.scene.mmd_disperse
        try:
            info = effect.build(context, settings)
        except effect.EffectError as err:
            self.report({"ERROR"}, str(err))
            return {"CANCELLED"}
        meant = settings.become_fit or settings.become_roar or abs(settings.become_rise - 1.0) > 1e-4
        if info["unbound"] and not meant:  # (1.36: meant to keep its own skeleton when it becomes another model)
            self.report({"WARNING"}, "Bone names differ, not following the old armature: "
                        + ", ".join(info["unbound"]))
        else:
            text = "Built: {} new / {} old meshes, radius {:.2f}, path computed in {:.1f}s".format(
                info["target_meshes"], info["base_meshes"], info["radius"], info["arrival_seconds"])
            if info["record_seconds"]:
                text += ", motion recorded in {:.1f}s".format(info["record_seconds"])
            self.report({"INFO"}, text)
        return {"FINISHED"}


class MMDDISPERSE_OT_remove(bpy.types.Operator):
    """Remove the effect and restore the models"""

    bl_idname = "mmd_disperse.remove"
    bl_label = "Remove"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.scene.mmd_disperse.mask is not None

    def execute(self, context):
        effect.remove_effect(context.scene.mmd_disperse.mask)
        return {"FINISHED"}


class MMDDISPERSE_OT_fit(bpy.types.Operator):
    """Scale all sizes to the height of the new (or else the old) outfit"""

    bl_idname = "mmd_disperse.fit_size"
    bl_label = "Fit Sizes to Model"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        settings = context.scene.mmd_disperse
        return settings.target is not None or settings.base is not None

    def execute(self, context):
        settings = context.scene.mmd_disperse
        height = effect.model_height(settings.target or settings.base)
        if height <= 0.0:
            self.report({"ERROR"}, "The outfit has no meshes")
            return {"CANCELLED"}
        effect.fit_sizes(settings, height)
        return {"FINISHED"}


class MMDDISPERSE_OT_bloom(bpy.types.Operator):
    """Turn on bloom so the wires glow (EEVEE bloom before 4.2, otherwise a compositor Glare node)"""

    bl_idname = "mmd_disperse.add_bloom"
    bl_label = "Add Bloom"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            how = compositor.add_bloom(context.scene)
        except RuntimeError as err:
            self.report({"ERROR"}, str(err))
            return {"CANCELLED"}
        self.report({"INFO"}, "EEVEE bloom enabled" if how == "EEVEE" else "Glare node added to the compositor")
        return {"FINISHED"}


class MMDDISPERSE_OT_preset(bpy.types.Operator):
    """Set all options for a style (rebuilds the effect when one is already built)"""

    bl_idname = "mmd_disperse.apply_preset"
    bl_label = "Apply Preset"
    bl_options = {"REGISTER", "UNDO"}

    preset: EnumProperty(name="Preset", items=presets.ITEMS)

    def execute(self, context):
        settings = context.scene.mmd_disperse
        presets.apply(settings, self.preset)
        if settings.mask is not None:
            try:
                effect.build(context, settings)
            except effect.EffectError as err:
                self.report({"ERROR"}, str(err))
                return {"CANCELLED"}
        if self.preset in presets.WHITE_FLASH:
            try:
                compositor.add_white_flash(context.scene)
            except RuntimeError as err:
                self.report({"WARNING"}, str(err))
            effect.update_white_flash(settings)
        if self.preset in presets.REFRACTION and materials.enable_refraction(context.scene):
            self.report({"INFO"}, "EEVEE refraction turned on for the clear ice")
        if settings.impact_enable:
            try:
                compositor.add_impact(context.scene)
            except RuntimeError as err:
                self.report({"WARNING"}, str(err))
            effect.update_impact(settings)
        return {"FINISHED"}


class MMDDISPERSE_OT_glitch_fx(bpy.types.Operator):
    """RGB split that flickers in the compositor while the transformation runs (Lens Distortion dispersion)"""

    bl_idname = "mmd_disperse.add_glitch_fx"
    bl_label = "Add RGB Split"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.mmd_disperse
        beat = beats.beat_object() if settings.beat_sync else None
        try:
            compositor.add_glitch(context.scene, settings.frame_start, settings.frame_end, settings.glitch_rate,
                                  beat=beat)
        except RuntimeError as err:
            self.report({"ERROR"}, str(err))
            return {"CANCELLED"}
        self.report({"INFO"}, "Lens Distortion added to the compositor")
        return {"FINISHED"}


class MMDDISPERSE_OT_find_beats(bpy.types.Operator):
    """Find the beats of the music (the file, or the first sound strip of the Video Sequencer) for the effect to
    follow"""

    bl_idname = "mmd_disperse.find_beats"
    bl_label = "Find Beats"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.mmd_disperse
        scene = context.scene
        fps = scene.render.fps / scene.render.fps_base
        try:
            path, start = beats.music_source(scene, settings.beat_audio)
            times, loudness = beats.analyse(path, fps, settings.beat_sensitivity)
        except beats.BeatError as err:
            self.report({"ERROR"}, str(err))
            return {"CANCELLED"}
        if not times:
            self.report({"WARNING"}, "No beats found; try a higher sensitivity")
            return {"CANCELLED"}
        beats.write(scene, times, start, path, loudness)
        settings.beat_sync = True
        # the front's pace follows the music (1.50: or the parts click on with the beats): build again
        parts = settings.part_beats and settings.path == "PARTS"
        if (settings.music_pace or parts) and settings.mask is not None:
            try:
                effect.build(context, settings)
            except effect.EffectError as err:
                self.report({"ERROR"}, str(err))
                return {"CANCELLED"}
        effect.sync(settings)
        if len(times) > 1:
            bpm = 60.0 * (len(times) - 1) / max(times[-1] - times[0], 1e-6)
            self.report({"INFO"}, "Found {} beats (about {:.0f} per minute)".format(len(times), bpm))
        else:
            self.report({"INFO"}, "Found 1 beat")
        return {"FINISHED"}


class MMDDISPERSE_OT_chain_add(bpy.types.Operator):
    """Add an outfit worn before the old one: the selected model (when it is not the old or the new outfit), or an
    empty slot to pick it in"""

    bl_idname = "mmd_disperse.chain_add"
    bl_label = "Add Outfit"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        s = context.scene.mmd_disperse
        item = s.chain.add()
        ob = context.active_object
        if ob is not None and ob.type in {"EMPTY", "ARMATURE", "MESH"} and not ob.name.startswith(effect.MASK_NAME):
            root = model.find_root(ob)
            taken = {model.find_root(o) for o in (s.base, s.target) if o is not None}
            if root not in taken:
                item.outfit = root
        s.chain_index = len(s.chain) - 1
        return {"FINISHED"}


class MMDDISPERSE_OT_chain_remove(bpy.types.Operator):
    """Take the outfit off the list (build again to undress it)"""

    bl_idname = "mmd_disperse.chain_remove"
    bl_label = "Remove Outfit"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        s = context.scene.mmd_disperse
        if 0 <= s.chain_index < len(s.chain):
            s.chain.remove(s.chain_index)
            s.chain_index = max(0, min(s.chain_index, len(s.chain) - 1))
        return {"FINISHED"}


class MMDDISPERSE_OT_chain_move(bpy.types.Operator):
    """Wear the outfit earlier or later in the chain"""

    bl_idname = "mmd_disperse.chain_move"
    bl_label = "Move Outfit"
    bl_options = {"REGISTER", "UNDO"}

    way: bpy.props.EnumProperty(items=(("UP", "Up", "Earlier"), ("DOWN", "Down", "Later")), default="UP")

    def execute(self, context):
        s = context.scene.mmd_disperse
        k = s.chain_index
        to = k - 1 if self.way == "UP" else k + 1
        if 0 <= k < len(s.chain) and 0 <= to < len(s.chain):
            s.chain.move(k, to)
            s.chain_index = to
        return {"FINISHED"}


class MMDDISPERSE_OT_suggest_moment(bpy.types.Operator):
    """Move the start of the change to a moment the music suggests (from the beats and the loudness found with Find
    Beats): in the middle of the song, near its start or near its end"""

    bl_idname = "mmd_disperse.suggest_moment"
    bl_label = "Suggest the Moment"
    bl_options = {"REGISTER", "UNDO"}

    where: bpy.props.EnumProperty(
        name="Where",
        items=(("MIDDLE", "Mid-Song", "55-80% into the song (where idol games change): the first strong beat after "
                                      "the quietest two bars there, as the music surges"),
               ("START", "Near the Start", "The first surge of the song, after the intro"),
               ("END", "Near the End", "The biggest surge of the last part of the song")),
        default="MIDDLE")

    def execute(self, context):
        settings = context.scene.mmd_disperse
        found = beats.suggest(self.where)
        if found is None:
            self.report({"ERROR"}, "Find Beats first (the music has to be long enough)")
            return {"CANCELLED"}
        frame, share = found
        scene = context.scene
        fps = scene.render.fps / scene.render.fps_base
        length = settings.frame_end - settings.frame_start
        settings.frame_start = int(round(frame))
        settings.frame_end = settings.frame_start + length
        if settings.mask is not None:
            try:
                effect.build(context, settings)
            except effect.EffectError as err:
                self.report({"ERROR"}, str(err))
                return {"CANCELLED"}
        seconds = (frame - scene.frame_start) / fps
        self.report({"INFO"}, "Starts at frame {} ({}:{:04.1f}, {:.0%} into the song)".format(
            settings.frame_start, int(seconds // 60), seconds % 60, share))
        return {"FINISHED"}


class MMDDISPERSE_OT_impact(bpy.types.Operator):
    """Turn a few frames at the big moment into anime impact frames: stark black and white, every other one inverted
    (three nodes in the compositor, switched on for those frames)"""

    bl_idname = "mmd_disperse.add_impact"
    bl_label = "Add Impact Frames"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.mmd_disperse
        try:
            compositor.add_impact(context.scene)
        except RuntimeError as err:
            self.report({"ERROR"}, str(err))
            return {"CANCELLED"}
        effect.update_impact(settings)
        if settings.mask is None or not settings.impact_enable:
            self.report({"WARNING"}, "Impact frames added; they show once the effect is built with them on")
        else:
            self.report({"INFO"}, "Impact frames added to the compositor")
        return {"FINISHED"}


class MMDDISPERSE_OT_white_flash(bpy.types.Operator):
    """Flash the whole picture white as the finale starts (a Mix node in the compositor, driven by the mask)"""

    bl_idname = "mmd_disperse.add_white_flash"
    bl_label = "Add White Flash"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.mmd_disperse
        try:
            compositor.add_white_flash(context.scene)
        except RuntimeError as err:
            self.report({"ERROR"}, str(err))
            return {"CANCELLED"}
        effect.update_white_flash(settings)
        if settings.mask is None or not settings.finale:
            self.report({"WARNING"}, "White flash added; it shows once the effect is built with the finale on")
        else:
            self.report({"INFO"}, "White flash added to the compositor")
        return {"FINISHED"}


classes = (
    MMDDISPERSE_OT_assign,
    MMDDISPERSE_OT_copy_outfit,
    MMDDISPERSE_OT_build,
    MMDDISPERSE_OT_remove,
    MMDDISPERSE_OT_fit,
    MMDDISPERSE_OT_bloom,
    MMDDISPERSE_OT_glitch_fx,
    MMDDISPERSE_OT_find_beats,
    MMDDISPERSE_OT_suggest_moment,
    MMDDISPERSE_OT_chain_add,
    MMDDISPERSE_OT_chain_remove,
    MMDDISPERSE_OT_chain_move,
    MMDDISPERSE_OT_white_flash,
    MMDDISPERSE_OT_impact,
    MMDDISPERSE_OT_preset,
)
