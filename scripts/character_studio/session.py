import hashlib
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frames
import review


def mesh(name):
    obj = bpy.context.view_layer.objects.get(name)
    if obj is None or obj.type != "MESH" or not obj.data.polygons:
        raise ValueError(f"Expected a non-empty mesh in the active view layer: {name}")
    return obj


def snapshot(path):
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False):
        raise RuntimeError("Could not save review scene")


def compare(args):
    import fidelity
    source, cage = mesh(args.source), mesh(args.cage)
    if source == cage or source.data == cage.data:
        raise ValueError("Choose independent sculpt and cage meshes")
    frames.publish(args.watch_dir, "sculpt", [source])
    frames.publish(args.watch_dir, "input_cage", [cage])
    if (args.new_uv or args.transfer) and not args.prepare:
        raise ValueError("Use --prepare for new UVs or normal transfer")
    before = fidelity.compare(source, cage) if args.prepare else None
    candidate = fidelity.prepare(source, cage, new_uv=args.new_uv, transfer=args.transfer) if args.prepare else cage
    bpy.context.view_layer.update()
    frames.publish(args.watch_dir, "candidate", [candidate])
    result = fidelity.compare(source, candidate)
    result["objects"] = [source.name, candidate.name]
    if args.prepare:
        result["before"] = before
        result["active_uv"] = candidate.data.uv_layers.active.name
        result["extra_cuts"] = candidate.get("studio_extra_cuts", 0)
        source.hide_set(True)
        cage.hide_set(True)
        snapshot(args.output / "candidate.blend")
    if args.render:
        import views
        views.capture(source, candidate, args.output)
    return result


def rig(args):
    import guided_rig
    target = mesh(args.mesh)
    joints = review.read(args.joints)
    pose = review.read(args.pose)
    arm = guided_rig.create(target, joints)
    bound = guided_rig.bound_mesh(arm)
    result = guided_rig.apply(arm, joints)
    if result["status"] != "PASS":
        return result
    review.write(args.output / "joints.json", guided_rig.read_joints(arm))
    suite = review.read(getattr(args, "suite", None))
    samples = {}
    if suite:
        for name, rotations in suite.items():
            if not isinstance(rotations, dict) or not rotations:
                raise ValueError(f"Expected rotations for {name}")
            samples[name] = guided_rig.preview(arm, rotations)
        result = guided_rig.reset(arm)
        failures = [name for name, sample in samples.items() if sample["status"] != "PASS"]
        if failures or result["status"] != "PASS":
            return {"status": "FAIL", "errors": failures + result["errors"], "poses": samples}
    if pose:
        result = guided_rig.preview(arm, pose)
        if result["status"] != "PASS":
            return result
        review.write(args.output / "pose.json", pose)
    result["poses"] = samples
    result["objects"] = [target.name, arm.name, bound.name]
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and obj != bound:
            obj.hide_set(True)
    arm.show_in_front = True
    if args.action == "guide":
        import viewer
        import corrections
        guided_rig.register()
        viewer.focus(bound)
        corrections.register(arm, args.output)
    snapshot(args.output / "rig.blend")
    return result


def main(args):
    if args.action == "watch":
        import viewer
        viewer.watch(args.folder)
        return
    scene = args.scene.resolve(strict=True)
    if scene.suffix.lower() != ".blend":
        raise ValueError("Use a trusted .blend file")
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    report = args.output / "review.json"
    try:
        with scene.open("rb") as stream:
            revision = hashlib.file_digest(stream, "sha256").hexdigest()
        if "FINISHED" not in bpy.ops.wm.open_mainfile(filepath=str(scene), load_ui=False, use_scripts=False):
            raise RuntimeError("Scene failed to load")
        if args.action == "guide":
            snapshot(args.output / "working.blend")
            window = bpy.context.window_manager.windows[0]
            area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
            region = next(r for r in area.regions if r.type == "WINDOW")
            with bpy.context.temp_override(window=window, area=area, region=region):
                result = rig(args)
        else:
            result = compare(args) if args.action == "compare" else rig(args)
        result.update(source_sha256=revision, artistic_review="HOLD")
        review.write(report, result)
    except Exception as error:
        review.write(report, {"status": "FAIL", "error": str(error)})
        raise
    if result["status"] != "PASS":
        raise ValueError(f"Review failed. See {report}")


if __name__ == "__main__":
    main(review.parse(sys.argv[sys.argv.index("--")+1:]))
