import json
import math
from typing import ClassVar

import bpy
import skinning
from mathutils import Matrix, Vector


def default_joints(mesh):
    bpy.context.view_layer.update()
    low, high = (Vector(mesh.bound_box[i]) for i in (0, 6))
    size = high - low
    joints = {}

    def add(name, parent, x, z):
        point = low + Vector(((0.5 + x) * size.x, 0.5 * size.y, z * size.z))
        joints[name] = {"parent": parent, "position": list(mesh.matrix_world @ point)}

    add("pelvis", None, 0, 0.48)
    add("chest", "pelvis", 0, 0.77)
    add("neck", "chest", 0, 0.85)
    add("head", "neck", 0, 0.98)
    for side, sign in ((".L", 1), (".R", -1)):
        add("shoulder" + side, "chest", sign * 0.11, 0.77)
        add("elbow" + side, "shoulder" + side, sign * 0.29, 0.77)
        add("wrist" + side, "elbow" + side, sign * 0.46, 0.77)
        add("hip" + side, "pelvis", sign * 0.06, 0.48)
        add("knee" + side, "hip" + side, sign * 0.06, 0.26)
        add("ankle" + side, "knee" + side, sign * 0.06, 0.04)
    return joints


def _vector(value):
    if (
        not isinstance(value, (list, tuple, Vector))
        or len(value) != 3
        or not all(math.isfinite(x) for x in value)
    ):
        raise ValueError("Expected three finite coordinates")
    return list(Vector(value))


def _parents(joints):
    return {name: item["parent"] for name, item in joints.items()}


def _validate(joints, previous=None):
    if not isinstance(joints, dict) or len(joints) < 2:
        raise ValueError("Supply a connected joint tree")
    parents = _parents(joints)
    if list(parents.values()).count(None) != 1 or previous and parents != _parents(previous):
        raise ValueError("Expected one root and fixed hierarchy")
    ordered = {}
    while len(ordered) < len(joints):
        count = len(ordered)
        for name, parent in parents.items():
            if not isinstance(name, str) or not name.strip() or len(name.encode()) > 63 or "\x00" in name:
                raise ValueError("Invalid joint name")
            if name in ordered or parent is not None and parent not in ordered:
                continue
            point = _vector(joints[name]["position"])
            if parent and (Vector(point) - Vector(ordered[parent]["position"])).length < 1e-5:
                raise ValueError("Zero length bone " + name)
            ordered[name] = {"parent": parent, "position": point}
        if count == len(ordered):
            raise ValueError("Cycle or missing parent")
    json.dumps(ordered, allow_nan=False)
    return ordered


def _object(name, data, rig=None):
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    if rig:
        obj["studio_rig"] = rig
    return obj


def _markers(rig):
    return {
        obj["studio_joint"]: obj
        for obj in bpy.context.scene.objects
        if obj.get("studio_rig") == rig and "studio_joint" in obj
    }


def _guides(rig, joints, radius):
    path = bpy.data.curves.new("Joint paths", "CURVE")
    path.dimensions = "3D"
    path.bevel_depth = radius * 0.12
    lines = _object("Joint paths", path, rig)
    lines.hide_select = True
    lines.show_in_front = True
    lines.hide_render = True
    indices = {name: [] for name in joints}
    index = 0
    for name, parent in _parents(joints).items():
        if parent:
            spline = path.splines.new("POLY")
            spline.points.add(1)
            for point, key in zip(spline.points, (parent, name)):
                point.co = (0, 0, 0, 1)
                indices[key].append(index)
                index += 1
    for name, item in joints.items():
        marker = _object("Joint " + name, None, rig)
        marker["studio_joint"] = name
        marker.empty_display_type = "SPHERE"
        marker.empty_display_size = radius
        marker.show_in_front = True
        marker.location = item["position"]
        for start in range(0, len(indices[name]), 32):
            hook = lines.modifiers.new(name, "HOOK")
            hook.object = marker
            hook.matrix_inverse = Matrix.Identity(4)
            hook.vertex_indices_set(indices[name][start : start + 32])


def read_joints(armature):
    bpy.context.view_layer.update()
    markers = _markers(armature)
    return {
        name: {"parent": parent, "position": list(markers[name].matrix_world.translation)}
        for name, parent in _parents(json.loads(armature["studio_rest"])).items()
    }


def bound_mesh(armature):
    return armature["studio_mesh"]


def _activate(obj):
    for other in bpy.context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def _edit(rig, joints):
    active = bpy.context.view_layer.objects.active
    selected = bpy.context.selected_objects
    _activate(rig)
    try:
        bpy.ops.object.mode_set(mode="EDIT")
        bones = rig.data.edit_bones
        for name, parent in _parents(joints).items():
            if parent:
                bone = bones.get(name) or bones.new(name)
                bone.use_connect = False
                bone.head = joints[parent]["position"]
                bone.tail = joints[name]["position"]
                bone.parent = bones.get(parent)
                bone.use_connect = bone.parent is not None
                bone.roll = 0
    finally:
        if rig.mode == "EDIT":
            bpy.ops.object.mode_set(mode="OBJECT")
        rig.select_set(False)
        for obj in selected:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = active


def _pose(rig, pose):
    for bone in rig.pose.bones:
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = pose.get(bone.name, (0, 0, 0))
    bpy.context.view_layer.update()


def _failure(exc):
    return {"status": "FAIL", "errors": [str(exc)], "metrics": {}}


def preview(armature, pose):
    old = json.loads(armature["studio_pose"])
    try:
        if not isinstance(pose, dict) or set(pose) - set(armature.pose.bones.keys()):
            raise ValueError("Expected rotations keyed by bone name")
        angles = {name: _vector(value) for name, value in pose.items()}
        encoded = json.dumps(angles, allow_nan=False)
        _pose(armature, angles)
        report = skinning.evaluate(bound_mesh(armature), armature)
        if report["status"] == "PASS":
            armature["studio_pose"] = encoded
            return report
    except (KeyError, ValueError, RuntimeError, TypeError, OverflowError) as exc:
        report = _failure(exc)
    _pose(armature, old)
    return report


def reset(armature):
    return preview(armature, {})


def apply(armature, joints=None, *, requested_pose=None):
    rest = json.loads(armature["studio_rest"])
    pose = json.loads(armature["studio_pose"])
    markers = _markers(armature)
    mesh = bound_mesh(armature)
    backup = None
    try:
        if bpy.context.mode != "OBJECT" or markers.keys() != rest.keys():
            raise ValueError("Use Object Mode with all joint markers present")
        candidate = _validate(read_joints(armature) if joints is None else joints, rest)
        if mesh.data.users != 1 or armature.data.users != 1:
            raise ValueError("Correct only a single-user Studio skin and rig")
        backup = mesh.data
        mesh.data = backup.copy()
        _pose(armature, {})
        _edit(armature, candidate)
        skinning.bind(mesh, armature)
        report = preview(armature, pose if requested_pose is None else requested_pose)
        if report["status"] == "PASS":
            armature["studio_rest"] = json.dumps(candidate)
            rest = candidate
            name = backup.name
            bpy.data.meshes.remove(backup)
            backup = None
            mesh.data.name = name
    except (KeyError, ValueError, RuntimeError, TypeError, OverflowError, IndexError) as exc:
        report = _failure(exc)
    if backup:
        failed = mesh.data
        mesh.data = backup
        bpy.data.meshes.remove(failed)
        _edit(armature, rest)
        _pose(armature, pose)
    for name, marker in markers.items():
        if name in rest:
            marker.location = rest[name]["position"]
    bpy.context.view_layer.update()
    return report


def create(mesh, joints=None):
    if bpy.context.mode != "OBJECT" or mesh.type != "MESH":
        raise ValueError("Select a mesh in Object Mode")
    rest = _validate(default_joints(mesh) if joints is None else joints)
    graph = bpy.context.evaluated_depsgraph_get()
    source = mesh.evaluated_get(graph)
    data = bpy.data.meshes.new_from_object(source, preserve_all_data_layers=True, depsgraph=graph)
    data.transform(source.matrix_world)
    rig = _object("Studio rig", bpy.data.armatures.new("Studio bones"))
    copy = _object("Studio skin", data, rig)
    try:
        rig.show_in_front = True
        rig.data.display_type = "STICK"
        rig["studio_mesh"] = copy
        rig["studio_rest"] = json.dumps(rest)
        rig["studio_pose"] = "{}"
        copy.vertex_groups.clear()
        _edit(rig, rest)
        mod = copy.modifiers.new("Studio skin", "ARMATURE")
        mod.object = rig
        mod.use_deform_preserve_volume = True
        skinning.bind(copy, rig)
        report = skinning.evaluate(copy, rig)
        if report["errors"]:
            raise ValueError(", ".join(report["errors"]))
        _guides(rig, rest, max(copy.dimensions) * 0.013)
        _activate(rig)
        bpy.context.view_layer.update()
        return rig
    except Exception:
        owned = [o for o in bpy.context.scene.objects if o.get("studio_rig") == rig]
        bpy.data.batch_remove(ids=[rig, rig.data, *owned, *(o.data for o in owned if o.data)])
        raise


def _active(context):
    obj = context.active_object
    if obj:
        return obj if "studio_rest" in obj else obj.get("studio_rig")
    return None


class STUDIO_OT_create_rig(bpy.types.Operator):
    bl_idname = "studio.create_rig"
    bl_label = "Create Guided Rig on Copy"
    bl_options: ClassVar = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.active_object and context.active_object.type == "MESH"

    def execute(self, context):
        try:
            create(context.active_object)
        except (ValueError, RuntimeError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class _Action:
    bl_options: ClassVar = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and _active(context) is not None

    def execute(self, context):
        result = self.action(_active(context))
        if result["errors"]:
            self.report({"WARNING"}, ", ".join(result["errors"]))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Max strain {result['metrics']['max_strain']:.3f}")
        return {"FINISHED"}


class STUDIO_OT_apply_joints(_Action, bpy.types.Operator):
    bl_idname = "studio.apply_joints"
    bl_label = "Apply Joint Corrections"
    action = staticmethod(apply)


class STUDIO_OT_preview_pose(_Action, bpy.types.Operator):
    bl_idname = "studio.preview_pose"
    bl_label = "Preview Left Elbow Bend"

    def action(self, rig):
        return preview(rig, {"wrist.L": (0.52, 0, 0)})


class STUDIO_OT_reset_pose(_Action, bpy.types.Operator):
    bl_idname = "studio.reset_pose"
    bl_label = "Reset Pose"
    action = staticmethod(reset)


class STUDIO_PT_guided_rig(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Studio"
    bl_label = "Guided Rig"

    def draw(self, context):
        layout = self.layout
        if context.mode != "OBJECT":
            layout.label(text="Switch to Object Mode")
        elif _active(context):
            layout.label(text="Move joint spheres with G")
            layout.operator("studio.apply_joints")
            layout.operator("studio.preview_pose")
            layout.operator("studio.reset_pose")
        elif context.active_object and context.active_object.type == "MESH":
            layout.operator("studio.create_rig")
        else:
            layout.label(text="Select a character mesh")


def register():
    for cls in (
        STUDIO_OT_create_rig,
        STUDIO_OT_apply_joints,
        STUDIO_OT_preview_pose,
        STUDIO_OT_reset_pose,
        STUDIO_PT_guided_rig,
    ):
        if not hasattr(bpy.types, cls.__name__):
            bpy.utils.register_class(cls)
