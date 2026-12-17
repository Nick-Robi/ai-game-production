from pathlib import Path
import sys
import traceback

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d

sys.path.insert(0, str(Path(__file__).resolve().parent))
import guided_rig
import review
import rig_probe
import session


def exercise():
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    arm = bpy.data.objects["Studio rig"]
    skin = guided_rig.bound_mesh(arm)
    markers = {o.get("studio_joint"): o for o in bpy.context.scene.objects if o.get("studio_rig") == arm}
    chain = "shoulder.L elbow.L wrist.L"
    original = markers["elbow.L"].location.copy()
    with bpy.context.temp_override(window=window, area=area, region=region):
        assert bpy.ops.studio.preview_pose() == {"FINISHED"}
        before = rig_probe.points(skin)
        assert bpy.ops.studio.trace_limb("INVOKE_DEFAULT", chain=chain) == {"RUNNING_MODAL"}
    for name in chain.split():
        xy = location_3d_to_region_2d(region, area.spaces.active.region_3d, markers[name].location)
        x = region.x + int(xy.x)
        y = region.y + int(xy.y) + (5 if name == "elbow.L" else 0)
        for event in ("PRESS", "RELEASE"):
            window.event_simulate(type="LEFTMOUSE", value=event, x=x, y=y)
        yield 0.3
    changed = (markers["elbow.L"].location - original).length
    assert changed > 1e-5
    with bpy.context.temp_override(window=window, area=area, region=region):
        assert bpy.ops.studio.save_correction() == {"FINISHED"}
    after = rig_probe.points(skin)
    delta = rig_probe.difference(before, after)
    assert delta > 1e-5
    return {"background": bpy.app.background, "joint_delta": changed, "vertex_delta": delta}


def step():
    try:
        return next(probe)
    except StopIteration as done:
        review.write(args.output / "live.json", done.value)
    except Exception:
        review.write(args.output / "live.json", {"error": traceback.format_exc()})
    bpy.ops.wm.quit_blender()


if __name__ == "__main__":
    args = review.parse(sys.argv[sys.argv.index("--")+1:])
    if args.action != "guide" or bpy.app.background:
        raise ValueError("Run in visible Blender with guide and --enable-event-simulate")
    session.main(args)
    probe = exercise()
    bpy.app.timers.register(step, first_interval=1.4)
