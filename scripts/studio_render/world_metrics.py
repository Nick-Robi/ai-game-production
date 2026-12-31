import json
import math
from statistics import median

if __package__:
    from . import parity
    from .fixture import linear
    from .motion_check import depth_stream, digest, require
else:
    import parity
    from fixture import linear
    from motion_check import depth_stream, digest, require

SIZE = (1280, 720)
VIEWS = range(5)
GRID = [(x, y) for y in range(10, SIZE[1], 20) for x in range(10, SIZE[0], 20)]


def validate_source(root, hashes):
    names = {"scene.glb", "cycles.png", *(f"reference{k}.png" for k in VIEWS)}
    require(hashes.keys() == names, "incomplete Blender manifest")
    for name in names:
        path = root / name
        require(not path.is_symlink() and digest(path) == hashes[name], f"stale reference {name}")


def validate_reference(root, loaded, ref):
    validate_source(root, ref["sha256"])
    geometry = ref["geometry"]
    require(geometry["mesh_nodes"] == loaded["mesh_nodes"] and
            len(set(loaded["mesh_nodes"])) == geometry["objects"], "mesh node mismatch")
    require([v["name"] for v in ref["views"]] == [f"View{i}" for i in VIEWS] and
            loaded["cameras"] == len(VIEWS) and not loaded["auto_camera"], "camera mismatch")
    require(len(ref["lights"]) == loaded["lights"] and
            {lamp["kind"] for lamp in ref["lights"]} == {"SUN", "POINT"}, "invalid world lights")
    flat, cycles = ref["workbench"], ref["cycles"]
    require(flat["engine"] == "BLENDER_WORKBENCH" and flat["aa"] == "OFF" and flat["light"] == "FLAT"
            and flat["color"] == "MATERIAL" and flat["culling"], "invalid flat settings")
    require(cycles["engine"] == "CYCLES" and cycles["device"] == "CPU" and cycles["camera"] == "View0"
            and cycles["light_mode"] == "RAW" and cycles["samples"] == 8 and cycles["threads"] == 4
            and cycles["view_transform"] == "Standard" and not cycles["denoise"], "invalid Cycles settings")
    require(len(flat["render_ms"]) == len(VIEWS) and all(math.isfinite(t) and t > 0 for t in
            [*flat["render_ms"], cycles["render_ms"]]), "invalid reference timing")
    return parity.geometry(loaded, geometry)


def rgba(path, depth=False):
    import numpy as np
    from PIL import Image
    require(not path.is_symlink(), f"unexpected link {path.name}")
    raw = path.read_bytes()
    if depth:
        source = depth_stream(raw)
    else:
        require(raw[24:26] == bytes((8, 6)), f"expected RGBA8 {path.name}")
        source = path
    with Image.open(source) as image:
        require(image.format == "PNG" and image.size == SIZE and image.mode == "RGBA" and image.n_frames == 1,
                f"invalid world frame {path.name}")
        return np.asarray(image)


def color(path, cycles=False):
    import numpy as np
    from hashlib import sha256
    pixels = rgba(path)
    alpha = pixels[:, :, 3]
    mask = alpha > 127
    require(mask.mean() >= .05 and (cycles or np.all((alpha == 0) | (alpha == 255))),
            f"empty or invalid alpha {path.name}")
    colors = pixels[mask, :3].astype(np.int32)
    require(len(np.unique(colors @ [1, 256, 65536])) >= 4, f"missing colors {path.name}")
    return pixels, mask, sha256(pixels.tobytes()).hexdigest()


def read_passes(root, k, mask, nodes):
    import numpy as np
    images = {}
    alpha = mask*255
    for name in ("ids", "depth", "normals"):
        data = rgba(root / f"{name}{k}.png", name == "depth")
        require(np.array_equal(data[:, :, 3], alpha), f"{name}{k} silhouette mismatch")
        if name == "depth":
            require(np.array_equal(data[:, :, 2], alpha), "invalid 16-bit alpha")
            codes = data[:, :, 0].astype(np.int32)*256 + data[:, :, 1]
            require(np.ptp(codes[mask]) > 0, "constant depth")
            images[name] = codes
        elif name == "ids":
            ids = data[:, :, :3].astype(np.int32) @ [1, 256, 65536]
            require(set(np.unique(ids[mask])) <= {n+1 for n in nodes} and not ids[~mask].any(), "bad node ID")
            images[name] = ids
        else:
            vectors = data[mask, :3]*(2./255)-1.
            require(np.all(np.abs(np.linalg.norm(vectors, axis=1)-1) < .008), "non-unit encoded normal")
            images[name] = data[:, :, :3]
    return images


def dot(a, b):
    return sum(x*y for x, y in zip(a, b, strict=True))


def subtract(a, b):
    return [x-y for x, y in zip(a, b, strict=True)]


def srgb(x):
    gamma = 12.92*x if x <= .0031308 else 1.055*x**(1/2.4)-.055
    return round(255*min(1., max(0., gamma)))


def lighting(hit, paint, lamps):
    illumination = [.12]*3
    for lamp in lamps:
        direction = lamp["vector"]
        if lamp["kind"] == "POINT":
            direction = subtract(direction, hit["point"])
            distance = math.hypot(*direction)
            if not distance:
                continue
            direction = [x/(distance*max(distance**2, 1e-6)) for x in direction]
        cosine = max(0., dot(direction, hit["normal"]))
        for i, power in enumerate(lamp["power"]):
            illumination[i] += cosine*power
    return [srgb(color*energy + emission) for color, energy, emission in
            zip(paint["base"], illumination, paint["emissive"], strict=True)]


def depth_code(view, distance):
    near, far = view["near"], view["far"]
    return round(65535*far/(far-near)*(1-near/distance))


def pixel_close(pixel, expected, tolerance):
    return all(abs(int(value)-target) <= tolerance for value, target in zip(pixel, expected, strict=True))


def validate_hit(view, hit, ids):
    layers = hit["layers"]
    require(1 <= len(layers) <= 3 and len({n for n, _ in layers}) == len(layers)
            and all(n in ids and view["near"] <= z <= view["far"] for n, z in layers)
            and all(b[1]-a[1] >= .05 for a, b in zip(layers, layers[1:])), "invalid visibility layers")
    require(abs(math.hypot(*hit["normal"])-1) < 1e-4, "invalid ray normal")
    offset = subtract(hit["point"], view["eye"])
    u, v, back = (dot(offset, axis) for axis in view["axes"])
    z = layers[0][1]
    require(abs(z+back) < 1e-4*z and abs(SIZE[0]/2+u*view["focal_px"]/z-hit["x"]-.5) < .05
            and abs(SIZE[1]/2-v*view["focal_px"]/z-hit["y"]-.5) < .05, "ray projects to wrong pixel")


def check_rays(ref, view, images):
    rays = view["rays"]
    require([(r["x"], r["y"]) for r in rays] == GRID, "missing or repeated ray")
    allowed = {n+1 for n in ref["geometry"]["mesh_nodes"]}
    hits = occluded = nearest = matched = sky_errors = 0
    counts = dict.fromkeys(("id_rate", "depth_rate", "normal_rate", "lit_rate"), 0)
    for ray in rays:
        pixel = ray["y"], ray["x"]
        layers = ray["layers"]
        node = int(images["ids"][pixel])
        if not layers:
            sky_errors += int(node != 0)
            continue
        validate_hit(view, ray, allowed)
        hits += 1
        material = ref["materials"][ray["material"]]
        lit = lighting(ray, material, ref["lights"])
        normal = [round(127.5*(x+1)) for x in ray["normal"]]
        identity, z = layers[0]
        checks = (node == identity, abs(int(images["depth"][pixel])-depth_code(view, z)) <= 1,
                  pixel_close(images["normals"][pixel], normal, 1), pixel_close(images["lit"][pixel], lit, 2))
        for name, passed in zip(counts, checks, strict=True):
            counts[name] += int(passed)
        matched += int(all(checks))
        if len(layers) > 1:
            occluded += 1
            nearest += int(all(checks))
    require(hits >= 256 and occluded >= 8, f"insufficient visible or occluded rays {view['name']}")
    rates = {name: count/hits for name, count in counts.items()}
    rates.update(match_rate=matched/hits, occluded_rate=nearest/occluded)
    require(matched/hits >= .99 and nearest/occluded >= .98 and sky_errors <= .01*len(rays),
            f"nearest surface mismatch {view['name']} {rates}, sky errors {sky_errors}")
    return {"samples": len(rays), "hits": hits, "occluded": occluded,
            "max_layers": max(len(ray["layers"]) for ray in rays), **rates}


def parallax(a, b, left, right):
    require(all(math.dist(u, v) < 1e-5 for u, v in zip(a["axes"], b["axes"], strict=True)) and
            all(math.isclose(a[k], b[k], rel_tol=1e-6) for k in ("focal_px", "near", "far")),
            "stereo camera rotation or lens changed")
    baseline = subtract(b["eye"], a["eye"])
    dx, dy, dz = [dot(baseline, axis) for axis in a["axes"]]
    require(abs(dx) > .01 and max(abs(dy), abs(dz)) < 1e-4, "expected horizontal translation")
    matches = []
    for sample in a["rays"]:
        if not sample["layers"]:
            continue
        x, y = sample["x"], sample["y"]
        node, z = sample["layers"][0]
        code = depth_code(a, z)
        target = math.floor(x+.5-a["focal_px"]*dx/z)
        if not 0 <= target < SIZE[0]:
            continue
        def visible(frame, column):
            return int(frame["ids"][y, column]) == node and abs(int(frame["depth"][y, column])-code) <= 1
        if visible(left, x) and visible(right, target) and not visible(right, x):
            matches.append((z, abs(x-target)))
    require(len(matches) >= 64, "too few translated ID and depth correspondences")
    distances = [delta for _, delta in sorted(matches)]
    quarter = len(matches)//4
    near, far = median(distances[:quarter]), median(distances[-quarter:])
    require(near-far >= 2, "missing depth-dependent parallax")
    return {"matches": len(matches), "near_px": near, "far_px": far}


def cycles_gap(native, cycles):
    import numpy as np
    a, b = native[0].astype(np.float32), cycles[0].astype(np.float32)
    overlap = native[1] & cycles[1]
    require(overlap.any(), "no visible Cycles overlap")
    diff = (a[:, :, :3]*a[:, :, 3:] - b[:, :, :3]*b[:, :, 3:])/255
    rms = math.sqrt(float(np.mean(diff**2)))
    require(rms > 0, "repeated native image as Cycles")
    return {"frame_rgb_mae": float(np.abs(diff).mean()), "frame_psnr_db": 20*math.log10(255/rms),
            "visible_rgb_mae": float(np.abs(a[overlap, :3]-b[overlap, :3]).mean())}


def luminance(pixel):
    return dot([linear(int(channel)) for channel in pixel[:3]], [.2126, .7152, .0722])


def contrast(groups):
    require(all(groups.values()), "missing exposed or blocked water samples")
    stats = {name: len(samples) for name, samples in groups.items()}
    for i, renderer in enumerate(("cpu", "cycles")):
        exposed = median(row[i] for row in groups["exposed"])
        blocked = median(row[i] for row in groups["blocked"])
        require(exposed > 0, "undefined water luminance ratio")
        stats.update({renderer+"_exposed": exposed, renderer+"_blocked": blocked, renderer+"_ratio": blocked/exposed})
    return stats


def river_gap(ref, flat, cpu, images, cycles):
    import numpy as np
    view = ref["views"][0]
    require(ref["river"]["sun"] == "Daybreak" and any(lamp["name"] == "Daybreak" and lamp["kind"] == "SUN"
            for lamp in ref["lights"]), "wrong shadow light")
    allowed = {n+1 for n in ref["geometry"]["mesh_nodes"]}
    groups = {"exposed": [], "blocked": []}
    seen = set()
    for hit in ref["river"]["samples"]:
        x, y = hit["x"], hit["y"]
        require(0 < x < SIZE[0]-1 and 0 < y < SIZE[1]-1 and x % 4 == y % 4 == 2
                and (x, y) not in seen, "invalid river sampling grid")
        seen.add((x, y))
        validate_hit(view, hit, allowed)
        require(hit["material"] == "279aaa" and hit["normal"][1] >= .99999, "inconsistent river surface")
        distance = hit["blocker_m"]
        require(distance is None or (math.isfinite(distance) and distance > 0), "invalid shadow distance")
        if not np.all(flat[y-1:y+2, x-1:x+2] == flat[y, x]):
            continue
        node, z = hit["layers"][0]
        require(int(images["ids"][y, x]) == node and abs(int(images["depth"][y, x])-depth_code(view, z)) <= 1
                and pixel_close(cpu[y, x], (39, 154, 170, 255), 0), "river sample ID, depth or material mismatch")
        group = "exposed" if distance is None else "blocked"
        groups[group].append((luminance(images["lit"][y, x]), luminance(cycles[y, x])))
    return contrast(groups)


def verify(root, loaded, gpu):
    import numpy as np
    ref = json.loads((root / "reference.json").read_text(encoding="utf8"))
    report = {"bounds_error": validate_reference(root, loaded, ref), "rays": [], "cpu": []}
    if gpu:
        report["gpu"] = []
    hashes = {name: [] for name in ("cpu", "reference", "lit", "ids", "normals", "depth")}
    if gpu:
        hashes["gpu"] = []
    for k, view in enumerate(ref["views"]):
        frames = {name: color(root / f"{name}{k}.png") for name in hashes if name in ("cpu", "gpu", "reference", "lit")}
        for name in hashes:
            hashes[name].append(frames[name][2] if name in frames else digest(root / f"{name}{k}.png"))
        cpu, lit = frames["cpu"], frames["lit"]
        report["cpu"].append(parity.compare(frames["reference"], cpu))
        if gpu:
            report["gpu"].append(parity.compare(frames["reference"], frames["gpu"]))
        require(np.array_equal(cpu[1], lit[1]), f"lit{k} silhouette mismatch")
        images = read_passes(root, k, cpu[1], loaded["mesh_nodes"])
        images["lit"] = lit[0][:, :, :3]
        scores = check_rays(ref, view, images)
        change = np.abs(cpu[0][cpu[1], :3].astype(np.int16) - lit[0][cpu[1], :3])
        require(change.mean() > 0, "lighting had no effect")
        report["rays"].append({**scores, "lit_vs_flat_mae": float(change.mean())})
        if k == 0:
            cycles = color(root / "cycles.png", cycles=True)
            report["cycles"] = cycles_gap(lit, cycles)
            report["river"] = river_gap(ref, frames["reference"][0], cpu[0], images, cycles[0])
            left = images
        if k == 1:
            report["parallax"] = parallax(ref["views"][0], view, left, images)
            del left
    for values in hashes.values():
        parity.unique(values)
    require(max(row["max_layers"] for row in report["rays"]) >= 3, "expected three visibility layers")
    return report
