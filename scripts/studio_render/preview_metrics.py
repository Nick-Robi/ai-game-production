import json

if __package__:
    from . import parity, world_metrics
    from .preview import digest, require
else:
    import parity
    import world_metrics
    from preview import digest, require


def image(path, size, cycles=False):
    import numpy as np
    from PIL import Image
    with Image.open(path) as src:
        require(src.mode == "RGBA" and src.size == size and src.format == "PNG", "invalid reference image")
        rgba = np.asarray(src)
    mask = rgba[:, :, 3] > 127
    require(mask.mean() > .05, "insufficient visible coverage")
    require(cycles or np.all((rgba[:, :, 3] == 255) | (rgba[:, :, 3] == 0)), "unexpected partial alpha")
    require(np.ptp(rgba[mask, :3]) > 20 and len(np.unique(rgba[mask, 0])) >= 4, "insufficient color range")
    return rgba, mask, digest(path)


def flat_pair(actual, expected, size):
    reference = image(expected, size)
    native = image(actual, size)
    return {**parity.compare(reference, native), "coverage": float(native[1].mean()),
            "output": native[2], "reference": reference[2]}


def direct_lighting(plain, shaded, size):
    import numpy as np
    base, mask, _ = image(plain, size)
    result, foreground, _ = image(shaded, size)
    delta = base[mask, :3].astype(np.int16)-result[mask, :3]
    changed = float(np.mean(np.max(delta, axis=1) > 8))
    require(np.array_equal(mask, foreground) and delta.min() >= 0, "shadows changed silhouette or added light")
    require(.005 < changed < .98, "missing or indiscriminate shadows")
    return {"fraction_darker_over_8": changed, "visible_mean_drop": float(delta.mean())}


def match(native, reference):
    for key in ("scene", "source_sha256"):
        require(native[key] == reference[key], "wrong scene for reference")
    for key in ("width", "height", "cameras", "frames", "scene"):
        require(native["settings"][key] == reference["settings"][key], "reference request mismatch")
    require(native["engine"] == "rust" and reference["engine"] == "workbench", "wrong comparison engines")
    require(len(native["frames"]) == len(reference["frames"]) > 0, "missing reference frames")
    for a, b in zip(native["frames"], reference["frames"], strict=True):
        require(a["evaluation"] == "RENDER" and b["evaluation"] == "BLENDER_WORKBENCH"
                and a["frame"] == b["frame"] and a["cameras"] == b["cameras"], "wrong camera or frame")
        for key, target in (("triangles","triangles"), ("lights","lights"), ("mesh_nodes","objects"), ("vertices","vertices")):
            require(a[key] == a["loaded"][target], "geometry changed during import")


def check_views(native, reference, size):
    import numpy as np
    actual, ref = native[0], reference[0]
    match(native[1], reference[1])
    stats = []
    previous = {}
    for i, frame in enumerate(native[1]["frames"]):
        for j, name in enumerate(frame["cameras"]):
            prefix = f"f{i}-c{j}"
            flat = actual/(prefix+"-flat.png")
            row = {"frame": frame["frame"], "camera": name,
                   "flat": flat_pair(flat, ref/(prefix+".png"), size)}
            if "shadowed" in native[1]["settings"]["passes"]:
                shaded = actual/(prefix+"-shadowed.png")
                row["lighting"] = direct_lighting(actual/(prefix+"-lit.png"), shaded, size)
            pixels = image(flat, size)[0]
            if name in previous:
                changed = float(np.mean(np.any(pixels != previous[name], axis=2)))
                require(changed > .001, "animation did not change the view")
                row["fraction_moved"] = changed
            previous[name] = pixels
            stats.append(row)
    for field in ("reference", "output"):
        parity.unique([v["flat"][field] for v in stats])
    return stats


def alpine(root, replay):
    import numpy as np
    ref = json.loads((root/"reference.json").read_bytes())
    world_metrics.validate_source(root, ref["sha256"])
    recorded = json.loads((root/"cpu-loaded.json").read_bytes())
    require(recorded["triangles"] == 467237 and recorded["objects"] == 1138, "unexpected Alpine layout")
    require(digest(root/"scene.glb") == digest(replay/"f0.glb"), "wrong world snapshot")
    for tag, prior in (("flat", "cpu"), ("lit", "lit"), ("ids", "ids"), ("depth", "depth"), ("normals", "normals")):
        require(digest(root/(prior+"0.png")) == digest(replay/("f0-c0-"+tag+".png")), "pass changed on replay")
    flat = world_metrics.color(root/"cpu0.png")
    wb = world_metrics.color(root/"reference0.png")
    parity.compare(wb, flat)
    cycles = world_metrics.color(root/"cycles.png", cycles=True)
    passes = world_metrics.read_passes(root, 0, flat[1], recorded["mesh_nodes"])
    group = {}
    for key in ("lit","shadowed"):
        candidate = world_metrics.color(replay/("f0-c0-"+key+".png"))
        require(np.array_equal(candidate[1], flat[1]), "changed world coverage")
        passes["lit"] = candidate[0][:, :, :3]
        group[key] = world_metrics.river_gap(ref, wb[0], flat[0], passes, cycles[0])
        group[key]["cycles_error"] = world_metrics.cycles_gap(candidate, cycles)["visible_rgb_mae"]
    old, new = group["lit"], group["shadowed"]
    require(new["exposed"] >= 150 and new["blocked"] >= 80 and new["cpu_ratio"] < .8 and
            abs(new["cpu_ratio"]-new["cycles_ratio"]) < abs(old["cpu_ratio"]-old["cycles_ratio"]),
            "insufficient improvement in river shadows")
    return {**group, "scene_sha256": digest(root/"scene.glb"), "reference": ref["blender"],
            "shadowed_png": digest(replay/"f0-c0-shadowed.png"), "triangles": recorded["triangles"]}
