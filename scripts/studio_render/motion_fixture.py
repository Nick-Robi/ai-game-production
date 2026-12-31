import json
import math
from pathlib import Path
import sys

SIZE = 384
FPS = 24
PALETTE = {
    "slate": "15283c", "steel": "34566b", "porcelain": "f6eed1", "turquoise": "129594",
    "mint": "83e5ce", "amber": "ffa835", "orange": "ee572a", "ink": "0c1627",
}


def linear(value):
    v = value / 255
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def material(name):
    import bpy
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*map(linear, bytes.fromhex(PALETTE[name])), 1)
    shader = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = 1
    return mat


def link(name, data):
    import bpy
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def disk(radius, sides=16):
    return [(radius * math.cos(math.tau*i/sides), radius * math.sin(math.tau*i/sides)) for i in range(sides)]


def panel(x, z, r=.03):
    return [(x-r, z), (-x+r, z), (-x, z-r), (-x, -z+r), (-x+r, -z), (x-r, -z), (x, -z+r), (x, z-r)]


class Parts:
    def __init__(self):
        self.points, self.faces, self.colors, self.weights, self.grip = [], [], [], [], []

    def add(self, rim, at, depth, paint, joint, slide=0., vertical=False):
        start = len(self.points)
        n = len(rim)
        for d in (-depth/2, depth/2):
            for u, v in rim:
                delta = (u, v, -d) if vertical else (u, d, v)
                xyz = tuple(a + b for a, b in zip(at, delta))
                self.points.append(xyz)
                self.weights.append(joint(xyz[2]) if callable(joint) else {joint: 1.})
                self.grip.append(slide)

        def tri(a, b, c):
            self.faces.append((start+a, start+b, start+c))
            self.colors.append(paint)

        for i in range(1, n-1):
            tri(0, i, i+1)
            tri(n, n+i+1, n+i)
        for i in range(n):
            j = (i+1) % n
            tri(i, n+i, n+j)
            tri(i, n+j, j)

    def solid(self, label):
        import bpy
        mesh = bpy.data.meshes.new(label)
        mesh.from_pydata(self.points, [], self.faces)
        mesh.update()
        colors = list(dict.fromkeys(self.colors))
        for name in colors:
            mesh.materials.append(bpy.data.materials.get(name) or material(name))
        for poly, name in zip(mesh.polygons, self.colors):
            poly.material_index = colors.index(name)
        return link(label, mesh)

    def mesh(self):
        obj = self.solid("Picker")
        for idx, influences in enumerate(self.weights):
            for bone, value in influences.items():
                group = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
                group.add([idx], value, "REPLACE")
        obj.shape_key_add(name="Basis")
        close = obj.shape_key_add(name="Pinch")
        for idx, shift in enumerate(self.grip):
            close.data[idx].co.x += shift
        return obj, close


def picker():
    body = Parts()
    for radius, z, height, paint in [
        (.79, .08, .16, "slate"), (.74, .19, .08, "turquoise"), (.67, .27, .1, "porcelain"),
        (.59, .35, .09, "turquoise"), (.47, .43, .12, "slate"),
    ]:
        body.add(disk(radius, 24), (0, 0, z), height, paint, "base", vertical=True)
    for side in [-1, 1]:
        body.add(panel(.37, .23, .10), (0, side*.24, .55), .115, "turquoise", "base")
    for bone, bottom, top, paint in [("lift", .59, 1.99, "amber"), ("reach", 1.99, 3.18, "porcelain")]:
        height, mid = (top-bottom)/2, (top+bottom)/2
        body.add(panel(.22, height, .11), (0, 0, mid), .31, paint, bone)
        body.add(panel(.13, height-.25, .07), (0, -.17, mid), .04, "slate", bone)
        body.add(panel(.076, height-.31, .045), (0, -.197, mid), .02, "turquoise", bone)
        for i in range(3):
            body.add(panel(.041, .018, .008), (0, -.212, mid-.077+i*.077), .015, "porcelain", bone)
    for z, bone in [(.59, "lift"), (1.99, "reach"), (3.18, "wrist")]:
        for radius, y, depth, paint in [
            (.28, 0, .63, "slate"), (.227, -.33, .05, "turquoise"),
            (.156, -.37, .05, "amber"), (.091, -.41, .05, "porcelain"),
        ]:
            body.add(disk(radius), (0, y, z), depth, paint, bone)

    def cable(z):
        t = .25 if z < 1.99 else .75
        return {"lift": 1-t, "reach": t}

    body.add(panel(.073, .39), (-.34, .07, 1.99), .12, "amber", cable)
    body.add(panel(.37, .119, .05), (0, 0, 3.45), .32, "amber", "wrist")
    body.add(panel(.26, .054), (0, -.169, 3.45), .035, "slate", "wrist")
    for side in (-1, 1):
        slide = -.183*side
        body.add(panel(.072, .22), (.31*side, 0, 3.745), .238, "slate", "wrist", slide)
        body.add(panel(.072, .038), (.31*side, -.12, 3.69), .02, "amber", "wrist", slide)
        body.add(panel(.101, .085), (.28*side, 0, 3.961), .245, "turquoise", "wrist", slide)
        body.add(disk(.039, 8), (.19*side, -.204, 3.45), .045, "porcelain", "wrist", slide)
    return body


def rig():
    import bpy
    from mathutils import Quaternion
    data = bpy.data.armatures.new("Linkage")
    arm = link("Linkage", data)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    parent = None
    for name, bottom, top in [("base", 0, .59), ("lift", .59, 1.99), ("reach", 1.99, 3.18), ("wrist", 3.18, 4.046)]:
        bone = data.edit_bones.new(name)
        bone.head, bone.tail = (0, 0, bottom), (0, 0, top)
        bone.parent = parent
        bone.use_connect = parent is not None
        parent = bone
    bpy.ops.object.mode_set(mode="OBJECT")
    obj, close = picker().mesh()
    obj.modifiers.new("Bind", "ARMATURE").object = arm
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    for frame, lift, reach, wrist, amount in [
        (0, 28, -77, -81, 0), (6, 13, -71, -82, .25), (12, -21, -73, -74, 1),
        (18, -6, -52, -61, .74), (24, 28, -77, -81, 0),
    ]:
        bpy.context.scene.frame_set(frame)
        for name, angle in zip(("lift", "reach", "wrist"), (lift, reach, wrist)):
            bone = arm.pose.bones[name]
            bone.rotation_mode = "QUATERNION"
            bone.rotation_quaternion = Quaternion((0, 0, 1), math.radians(angle))
            bone.keyframe_insert("rotation_quaternion", frame=frame)
        close.value = amount
        close.keyframe_insert("value", frame=frame)
    return [obj]


def stage(center, scale):
    import bpy
    from mathutils import Vector
    cam = link("View0", bpy.data.cameras.new("View0"))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = scale
    offset = Vector((3.6, -9., 3.1))
    cam.location = Vector(center) + offset
    cam.rotation_euler = (-offset).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    key = link("Key", bpy.data.lights.new("Key", "SUN"))
    key.rotation_euler = (.52, -.42, -.4)
    key.data.energy = 1.


def setup(end):
    import bpy
    scene = bpy.context.scene
    bpy.data.batch_remove(ids=list(scene.objects))
    scene.frame_start, scene.frame_end = 0, end
    scene.render.fps, scene.render.fps_base = FPS, 1
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = scene.render.resolution_y = SIZE
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = True
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.dither_intensity = 0
    scene.display_settings.display_device = "sRGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.display.render_aa = "OFF"
    shade = scene.display.shading
    shade.light, shade.color_type = "FLAT", "MATERIAL"
    shade.show_cavity = shade.show_shadows = shade.show_object_outline = shade.show_specular_highlight = False
    shade.show_backface_culling = True
    return scene


def collect(obj):
    import bpy
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        points = [evaluated.matrix_world @ v.co for v in mesh.vertices]
        return [[points[i].x, points[i].z, -points[i].y] for tri in mesh.loop_triangles for i in tri.vertices]
    finally:
        evaluated.to_mesh_clear()


def capture(root, scene, objects, frames, subframe=0.):
    import bpy
    samples = []
    for frame in frames:
        scene.frame_set(frame, subframe=subframe)
        corners = {obj.name: collect(obj) for obj in objects}
        scene.render.filepath = str(root / f"blender{frame}.png")
        if "FINISHED" not in bpy.ops.render.render(write_still=True):
            raise ValueError("reference render failed")
        if scene.frame_current != frame or scene.frame_subframe != subframe:
            raise ValueError("reference sample time changed")
        samples.append({"frame": frame, "time": (frame+subframe)/FPS, "corners": corners})
    return samples


def export(root, scene):
    import bpy
    scene.frame_set(0)
    result = bpy.ops.export_scene.gltf(
        filepath=str(root / "scene.glb"), export_format="GLB", export_apply=False,
        export_animations=True, export_frame_range=True, export_force_sampling=True,
        export_animation_mode="SCENE", export_anim_scene_split_object=False, export_frame_step=1,
        export_optimize_animation_size=False, export_try_sparse_sk=False, export_morph=True,
        export_morph_animation=True, export_morph_normal=True, export_skins=True,
        export_texcoords=False, export_vertex_color="NONE", export_cameras=True, export_lights=True,
        export_import_convert_lighting_mode="RAW", export_materials="EXPORT", export_yup=True)
    if "FINISHED" not in result:
        raise ValueError("animation export failed")


def main():
    import bpy
    kind, path = sys.argv[-2:]
    root = Path(path)
    root.mkdir()
    if kind == "picker":
        scene = setup(24)
        objects = rig()
        stage((.55, 0, 1.40), 3.81)
        samples = capture(root, scene, objects, range(0, 25, 3))
        solver = None
    elif kind == "midway":
        scene = setup(24)
        asset = root / "scene.glb"
        with asset.open("xb") as stream:
            stream.write((root.parent / "picker" / "scene.glb").read_bytes())
        if bpy.ops.import_scene.gltf(filepath=str(asset), disable_bone_shape=True) != {"FINISHED"}:
            raise ValueError("could not reopen exported rig")
        scene.camera = bpy.data.objects["View0"]
        samples = capture(root, scene, [bpy.data.objects["Picker"]], range(24), subframe=.5)
        solver = None
    elif kind == "drop":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from motion_bake import drop
        scene = setup(36)
        stage((0, 0, 1.38), 4.91)
        samples, solver = drop(root, scene, Parts, panel, capture, collect)
    else:
        raise ValueError("unknown fixture")
    if kind != "midway":
        export(root, scene)
    with (root / "reference.json").open("x", encoding="utf8") as stream:
        json.dump({"blender": bpy.app.version_string, "fps": FPS, "samples": samples, "solver": solver}, stream)


if __name__ == "__main__":
    main()
