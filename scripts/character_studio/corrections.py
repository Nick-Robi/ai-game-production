import json
from pathlib import Path
import time

import bpy

from bpy_extras.view3d_utils import region_2d_to_location_3d

import guided_rig
import review


class STUDIO_OT_trace(bpy.types.Operator):
    bl_idname = "studio.trace_limb"
    bl_label = "Trace joint path"
    bl_options = {"REGISTER", "UNDO"}
    chain: bpy.props.StringProperty()

    def invoke(self, context, event):
        if context.mode != "OBJECT" or context.area.type != "VIEW_3D":
            return {"CANCELLED"}
        arm = bpy.data.objects.get(rig_name)
        self.markers = {obj.get("studio_joint"): obj for obj in context.scene.objects
                        if obj.get("studio_rig") == arm and "studio_joint" in obj}
        self.names = self.chain.split()
        if not self.names or any(name not in self.markers for name in self.names):
            self.report({"ERROR"}, "Select a chain present on this rig")
            return {"CANCELLED"}
        self.old = {name: self.markers[name].location.copy() for name in self.names}
        self.area = context.area
        self.region = next(region for region in self.area.regions if region.type == "WINDOW")
        self.index = 0
        self.hint()
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def hint(self):
        self.area.header_text_set(f"Click {self.names[self.index]} in the viewport. Esc cancels the path")

    def cancel(self, context):
        for name, location in self.old.items():
            self.markers[name].location = location
        self.area.header_text_set(None)

    def modal(self, context, event):
        if event.type in {"ESC", "RIGHTMOUSE"}:
            self.cancel(context)
            return {"CANCELLED"}
        if event.type != "LEFTMOUSE" or event.value != "PRESS":
            return {"RUNNING_MODAL"}
        x, y = event.mouse_x - self.region.x, event.mouse_y - self.region.y
        if not (0 <= x < self.region.width and 0 <= y < self.region.height):
            return {"RUNNING_MODAL"}
        marker = self.markers[self.names[self.index]]
        marker.location = region_2d_to_location_3d(self.region, self.area.spaces.active.region_3d,
                                                 (x, y), marker.location)
        self.index += 1
        if self.index < len(self.names):
            self.hint()
            return {"RUNNING_MODAL"}
        self.area.header_text_set(None)
        return {"FINISHED"}


class STUDIO_OT_checkpoint(bpy.types.Operator):
    bl_idname = "studio.save_correction"
    bl_label = "Rebind and save markers"
    bl_description = "Use current pivot markers, rebuild skin weights, replay the selected pose and save a new revision"
    requested: bpy.props.BoolProperty(default=False)

    def execute(self, context):
        try:
            arm = bpy.data.objects.get(rig_name)
            if arm is None or arm.type != "ARMATURE":
                raise ValueError("Review armature missing or renamed")
            pose = review.read(folder / "requested-pose.json") if self.requested else json.loads(arm["studio_pose"])
            coords = guided_rig.read_joints(arm)
            result = guided_rig.apply(arm, coords, requested_pose=pose)
            if result["status"] != "PASS":
                raise ValueError(str(result["errors"]))
            out = folder / f"revision-{time.time_ns()}"
            out.mkdir()
            review.write(out / "joints.json", coords)
            if pose:
                review.write(out / "pose.json", pose)
            review.write(out / "review.json", {**result, "artistic_review": "HOLD"})
            if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(out / "rig.blend"), copy=True):
                raise RuntimeError("Failed to save Blender copy")
            review.write(folder / "latest.json", {"revision": out.name})
            self.report({"INFO"}, f"Saved {out.name}")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class STUDIO_PT_checkpoint(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Studio"
    bl_label = "Send correction to agent"

    def draw(self, context):
        layout = self.layout
        layout.label(text="Move joint markers in Object Mode")
        for label, names in (("Arm", ("shoulder", "elbow", "wrist")), ("Leg", ("hip", "knee", "ankle"))):
            row = layout.row(align=True)
            for side in ("L", "R"):
                op = row.operator("studio.trace_limb", text=f"Trace {label} {side}")
                op.chain = " ".join(f"{name}.{side}" for name in names)
        layout.operator("studio.save_correction")
        if (folder / "requested-pose.json").is_file():
            layout.operator("studio.save_correction", text="Test agent pose and save").requested = True
        layout.label(text="Original scene stays unchanged")


def register(arm, output):
    global folder, rig_name
    folder = Path(output)
    rig_name = arm.name
    for cls in (STUDIO_OT_trace, STUDIO_OT_checkpoint, STUDIO_PT_checkpoint):
        bpy.utils.register_class(cls)
