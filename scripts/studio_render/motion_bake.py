def check_center(points):
    for axis in zip(*points, strict=True):
        if abs((max(axis) + min(axis))/2) > .015:
            raise ValueError("box collider must be centered on its local origin")


def rigid(obj, passive=False):
    import bpy
    check_center([v.co for v in obj.data.vertices])
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.rigidbody.object_add(type="PASSIVE" if passive else "ACTIVE")
    body = obj.rigid_body
    body.collision_shape = "BOX"
    body.friction = .58
    body.restitution = .81
    body.use_margin = True
    body.collision_margin = .001
    return obj


def platform_parts(parts, panel):
    base = parts()
    base.add(panel(2.06, .79, .11), (0, 0, -.025), .19, "slate", None, vertical=True)
    base.add(panel(2.11, .84, .11), (0, 0, .07), .10, "steel", None, vertical=True)
    for i in range(-6, 7):
        base.add(panel(.069, .021, .007), (i*.29, -.85, .06), .02, "mint", None)
    return base


def stage_bodies(parts, panel):
    platform = platform_parts(parts, panel).solid("Platform")
    platform.location.z = -.12
    rigid(platform, True)
    active = []
    for name, paint, x, z, tilt in [
        ("Coral", "orange", -1.24, 1.45, .23), ("Lagoon", "turquoise", 0., 2.96, -.27),
        ("Honey", "amber", 1.24, 2.13, .13)
    ]:
        cube = parts()
        cube.add(panel(.349, .349, .058), (0, 0, 0), .64, paint, None)
        for side in (-1, 1):
            cube.add(panel(.316, .057, .023), (0, side*.328, 0), .021, "porcelain", None)
            cube.add(panel(.068, .070, .019), (0, side*.346, 0), .019, "slate", None)
            cube.add(panel(.124, .206, .034), (0, 0, side*.35), .014, "porcelain", None, vertical=True)
        obj = cube.solid(name)
        obj.location = (x, 0, z)
        obj.rotation_euler = (0, tilt, 0)
        active.append(rigid(obj))
    return platform, active


def bake(scene, active, poses):
    import bpy
    bpy.ops.rigidbody.world_remove()
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    for obj in active:
        obj.rotation_mode = "QUATERNION"
        previous = None
        for frame, pose in enumerate(poses):
            transform = pose[obj.name]
            quat = transform.to_quaternion().normalized()
            if previous and quat.dot(previous) < 0:
                quat.negate()
            previous = quat
            obj.location = transform.translation
            obj.rotation_quaternion = quat
            obj.keyframe_insert("location", frame=frame)
            obj.keyframe_insert("rotation_quaternion", frame=frame)
    scene.frame_set(0)


def drop(root, scene, parts, panel, capture, collect):
    import bpy
    platform, active = stage_bodies(parts, panel)
    world = scene.rigidbody_world
    world.substeps_per_frame = 12
    world.solver_iterations = 20
    world.point_cache.frame_start = scene.frame_start
    world.point_cache.frame_end = scene.frame_end
    poses, samples = [], []
    for frame in range(scene.frame_end + 1):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        poses.append({obj.name: obj.evaluated_get(graph).matrix_world.copy() for obj in active})
        if frame % 4 == 0:
            samples.extend(capture(root, scene, [platform, *active], [frame]))
    heights = {obj.name: [pose[obj.name].translation.z for pose in poses] for obj in active}
    for track in heights.values():
        hit = next((i for i, z in enumerate(track) if z < .55), None)
        if hit is None or track[0] - track[hit] < .8 or max(track[hit:]) < .60:
            raise ValueError(f"missing drop, contact or rebound {track}")
    bake(scene, active, poses)
    worst = 0.
    for sample in samples:
        scene.frame_set(sample["frame"])
        for obj in active:
            expected = sample["corners"][obj.name]
            for p, q in zip(expected, collect(obj), strict=True):
                worst = max(worst, *(abs(a-b) for a, b in zip(p, q)))
    if worst > 1e-5:
        raise ValueError(f"solver pose changed during bake {worst}")
    return samples, {"heights": heights, "max_bake_error_m": worst}
