import hashlib
import math

GATES = {"bbox_max": 1e-4, "min_iou": .99, "max_rgb_mae": 2, "max_alpha_mae": 1, "min_psnr": 30}


def geometry(actual, reference):
    values = ["triangles", "objects", "cameras", "lights"]
    if any(actual[k] != reference[k] or reference[k] < 1 for k in values):
        raise ValueError("geometry counts differ")
    for box in (actual["bounds"], reference["bounds"]):
        if len(box) != 2 or any(len(row) != 3 or not all(map(math.isfinite, row)) for row in box):
            raise ValueError("invalid world bounds")
    error = max(abs(a-b) for pair in zip(actual["bounds"], reference["bounds"]) for a, b in zip(*pair))
    if error > GATES["bbox_max"]:
        raise ValueError("bounds differ")
    return error


def read(path, size):
    import numpy as np
    from PIL import Image
    with Image.open(path) as image:
        if image.format != "PNG" or image.mode != "RGBA" or image.size != (size, size):
            raise ValueError("expected RGBA8 PNG at requested resolution")
        image.load()
        pixels = np.asarray(image)
    mask = pixels[:, :, 3] > 127
    if not .05 < mask.mean() < .90 or not np.all(np.isin(pixels[:, :, 3], [0, 255])):
        raise ValueError("invalid silhouette or transparency")
    colors = pixels[mask][:, :3].astype(np.uint32)
    if len(np.unique((colors[:, 0] << 16) | (colors[:, 1] << 8) | colors[:, 2])) < 4:
        raise ValueError("missing material separation")
    return pixels, mask, hashlib.sha256(pixels.tobytes()).hexdigest()


def validate(metrics):
    if not all(math.isfinite(x) for x in metrics.values()) or (
        metrics["iou"] < GATES["min_iou"] or metrics["rgb_mae"] > GATES["max_rgb_mae"]
        or metrics["alpha_mae"] > GATES["max_alpha_mae"] or metrics["psnr_db"] < GATES["min_psnr"]
    ):
        raise ValueError(f"pixel mismatch {metrics}")


def unique(hashes):
    if not hashes or len(hashes) != len(set(hashes)):
        raise ValueError("missing or repeated camera output")


def compare(ref, candidate):
    import numpy as np
    base, a, _ = ref
    test, b, _ = candidate
    difference = np.abs(base.astype(np.float32) - test.astype(np.float32))
    union = a | b
    overlap = a & b
    if not overlap.any():
        raise ValueError("empty overlap")
    difference[~union, :3] = 0
    rms = float(np.mean(difference**2)) ** .5
    metrics = {"iou": float(overlap.sum()/union.sum()), "rgb_mae": float(difference[overlap, :3].mean()),
               "alpha_mae": float(difference[:, :, 3].mean()), "psnr_db": 20*math.log10(255/max(1e-12, rms))}
    validate(metrics)
    return metrics


def verify(root, rows, size):
    reports = {}
    reference = rows["blender"]
    if "gpu" in rows:
        same_device = reference["frames"][0]["adapter"] in rows["gpu"]["frames"][0]["adapter"]
        if not same_device:
            raise ValueError("Blender and wgpu adapter mismatch")
    for name, row in rows.items():
        reports[name] = {"bounds_error": geometry(row["geometry"], reference["geometry"]),
                         "frames": [], "pixels_sha256": []}
        if len(row["frames"]) != len(reference["frames"]):
            raise ValueError("incomplete batch")
    for i, frame in enumerate(reference["frames"]):
        ref = read(root / frame["output"], size)
        for name, row in rows.items():
            target = row["frames"][i]
            if target["camera"] != frame["camera"]:
                raise ValueError("camera mismatch")
            candidate = read(root / target["output"], size) if name != "blender" else ref
            reports[name]["pixels_sha256"].append(candidate[2])
            if name != "blender":
                reports[name]["frames"].append(compare(ref, candidate))
    for report in reports.values():
        unique(report["pixels_sha256"])
    return reports
