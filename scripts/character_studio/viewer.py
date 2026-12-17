from pathlib import Path

import bpy

import frames


def focus(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    for area in bpy.context.screen.areas:
        if area.type != "VIEW_3D":
            continue
        area.spaces.active.show_region_ui = True
        area.spaces.active.shading.color_type = "SINGLE"
        area.spaces.active.shading.show_cavity = True
        area.spaces.active.shading.cavity_type = "WORLD"
        area.spaces.active.overlay.show_floor = False
        region = next(r for r in area.regions if r.type == "WINDOW")
        with bpy.context.temp_override(area=area, region=region):
            bpy.ops.view3d.view_selected(use_all_regions=False)


class History:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.seen = set()
        self.frames = []
        self.index = -1
        self.status = "Waiting for a mesh"

    def show(self, index):
        if not 0 <= index < len(self.frames):
            return
        for i, obj in enumerate(self.frames):
            obj.hide_set(i != index)
            obj.hide_render = i != index
        self.index = index
        obj = self.frames[index]
        obj.show_wire = bpy.context.scene.studio_wire
        obj.show_all_edges = True
        self.status = obj.name
        if index == 0:
            focus(obj)
        else:
            bpy.context.view_layer.objects.active = obj
        for area in bpy.context.screen.areas:
            area.tag_redraw()

    def tick(self):
        scene = bpy.context.scene
        if not scene.studio_follow or bpy.context.mode != "OBJECT":
            return 0.4
        path = frames.pending(self.folder, self.seen)
        if path is None:
            return 0.4
        try:
            result = bpy.ops.wm.ply_import(filepath=str(path), merge_verts=False)
            if "FINISHED" not in result:
                raise ValueError("Invalid PLY")
            obj = bpy.context.active_object
            obj.name = f"{len(self.frames)+1:03}  {path.stem.split('-', 1)[1].rsplit('-', 1)[0]}"
            self.frames.append(obj)
            self.seen.add(path.name)
            self.show(len(self.frames) - 1)
        except Exception as error:
            scene.studio_follow = False
            self.status = str(error)
            print("Review paused:", error)
        return 0.65


class STUDIO_OT_history(bpy.types.Operator):
    bl_idname = "studio.history"
    bl_label = "Inspect revision"
    step: bpy.props.IntProperty()

    def execute(self, context):
        context.scene.studio_follow = False
        history.show(history.index + self.step)
        return {"FINISHED"}


class STUDIO_PT_history(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Studio"
    bl_label = "Geometry review"

    def draw(self, context):
        layout = self.layout
        layout.label(text=history.status[:50])
        layout.prop(context.scene, "studio_follow")
        layout.prop(context.scene, "studio_wire")
        if history.frames:
            row = layout.row(align=True)
            for step, label in ((-history.index, "Source"), (-1, "Back"), (1, "Next"), (len(history.frames)-1-history.index, "Latest")):
                row.operator("studio.history", text=label).step = step
        layout.label(text="Viewing copies only")


def wire(scene, context):
    if history.frames:
        history.frames[history.index].show_wire = scene.studio_wire


def watch(folder):
    global history
    folder.mkdir(parents=True, exist_ok=True)
    history = History(folder)
    if bpy.data.filepath:
        raise ValueError("Start the viewer in an empty Blender instance")
    for obj in bpy.context.scene.objects:
        obj.hide_set(True)
        obj.hide_render = True
    bpy.types.Scene.studio_follow = bpy.props.BoolProperty(name="Follow published stages", default=True)
    bpy.types.Scene.studio_wire = bpy.props.BoolProperty(name="Wire overlay", default=False, update=wire)
    for cls in (STUDIO_OT_history, STUDIO_PT_history):
        bpy.utils.register_class(cls)
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.show_region_ui = True
    bpy.app.timers.register(history.tick, first_interval=0.4)
