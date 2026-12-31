from io import BytesIO
import json
import math
import struct

if __package__:
    from . import world_metrics
    from .preview import digest, require
else:
    import world_metrics
    from preview import digest, require

SIZES = {"receiver": (960, 600), "chart": (720, 480), "meter": (513, 385), "screen": (640, 320), "slope": (400, 400)}


def read(path, size):
    import numpy as np
    from PIL import Image
    with Image.open(path) as frame:
        require(frame.mode == "RGBA" and frame.format == "PNG" and frame.size == size, "wrong image format")
        pixels = np.asarray(frame)
    require(np.count_nonzero(pixels[...,3]) > pixels[...,3].size*.03, "image is blank")
    return pixels


def overlap(a, b):
    import numpy as np
    masks = a[...,3] > 127, b[...,3] > 127
    iou = float(np.sum(masks[0] & masks[1])/np.sum(masks[0] | masks[1]))
    require(iou >= .98, "inconsistent coverage")
    return iou


def glb(path):
    data = path.read_bytes()
    magic, version, total, size, key = struct.unpack_from("<4sIII4s", data)
    require((magic, version, total, key) == (b"glTF", 2, len(data), b"JSON"), "not a GLB")
    length, name = struct.unpack_from("<I4s", data, 20+size)
    require(name == b"BIN\0" and len(data) == length+28+size, "broken GLB")
    return json.loads(data[20:20+size]), data[28+size:]


def packed(root, path):
    import numpy as np
    from PIL import Image
    doc, binary = glb(path)
    materials = {m["name"]: m for m in doc["materials"]}
    errors = {}

    def verify(name, ref, channels, channel_names):
        asset = doc["images"][doc["textures"][ref["index"]]["source"]]
        view = doc["bufferViews"][asset["bufferView"]]
        start = view["byteOffset"]
        require("uri" not in asset and asset["mimeType"] == "image/png", "image not embedded")
        with Image.open(BytesIO(binary[start:start+view["byteLength"]])) as image, Image.open(root/(name+".png")) as src:
            a, b = np.asarray(image)[:, :, channels], np.asarray(src)[:, :, channels]
            require(a.shape == b.shape, "texture size mismatch")
            errors[name+"/"+channel_names] = int(np.abs(a.astype(np.int16)-b).max())
            require(errors[name+"/"+channel_names] <= 1, "embedded texture mismatch")

    for key in ("weave","wood","enamel","cover","brand","scale"):
        entry = materials[key]
        pbr = entry["pbrMetallicRoughness"]
        verify(key, pbr["baseColorTexture"], [0,1,2], "base")
        if key in ("weave","wood","enamel"):
            verify(key+"-orm", pbr["metallicRoughnessTexture"], [1,2], "rough-metal")
            verify(key+"-normal", entry["normalTexture"], [0,1,2], "normal")
            require(abs(entry["normalTexture"]["scale"]-.68) < 1e-5, "missing normal strength")
        if key == "scale":
            verify(key, entry["emissiveTexture"], [0,1,2], "emission")
    return {"textures":len(doc["textures"]), "images":len(doc["images"]), "max_byte_error":errors}


def chart(flat, emission, cycles):
    import numpy as np
    size = SIZES["chart"]
    actual, light, reference = (read(p,size) for p in (flat,emission,cycles))
    width, height = size
    y,x = np.indices((height,width))
    q = x+.5-width/2
    focal = 44*width/36
    local = 4*q/(focal*math.cos(.61)-q*math.sin(.61))
    z = (height/2-y-.5)*(4+local*math.sin(.61))/focal
    u,v = (local/3.3+.5)*12, (.5-z/1.88)*8
    inside = (u>=0) & (u<12) & (v>=0) & (v<8)
    samples = inside & (np.abs(u-np.rint(u)) > .14) & (np.abs(v-np.rint(v)) > .14)
    a,b = np.floor(u[samples]).astype(int),np.floor(v[samples]).astype(int)
    expected = np.stack(((a*73+b*21)%211+23, (a*31+b*109)%205+30, (a*113+b*49)%215+18),axis=1)
    require(len(expected)>80000 and len(set(a*8+b))>=90, "too few independent chart samples")
    result = {"samples":len(expected), "cells":len(set(a*8+b)), "iou":overlap(actual,reference)}
    for label, image in (("flat",actual), ("emission",light), ("cycles",reference)):
        delta = np.abs(image[samples,:3]-expected)
        rate = float((np.max(delta,axis=1)<=3).mean())
        require(rate >= .98 and np.all(image[samples,3]==255), f"UV or color mismatch for {label}: {rate}")
        result[label] = {"match":rate, "mae":float(delta.mean()), "max":int(delta.max())}
    return result


def linear(x):
    return x/3294.6 if x <= 10 else ((x/255+.055)/1.055)**2.4


def expected(nl, strength):
    nh = math.sqrt((1+nl)*.5)
    alpha2 = .54**4
    distribution = alpha2/(math.pi*(1+(alpha2-1)*nh*nh)**2)
    geometry = 2*nl/(nl+math.sqrt(alpha2+(1-alpha2)*nl*nl))
    fresnel = .04+.96*(1-nh)**5
    specular = distribution*geometry*fresnel/(4*nl)
    values = []
    for c, power, world in zip(bytes.fromhex("95795e"),(1.,.8,.6),(.15,.12,.09),strict=True):
        pigment = linear(c)
        radiance = pigment*world + power*strength*nl*(pigment*(1-fresnel)/math.pi+specular)
        values.append(world_metrics.srgb(radiance))
    return values


def meter(native, reference):
    import numpy as np
    size = SIZES["meter"]
    distance2 = 9+(.25*3.5)**2+(.25*1.72)**2
    area_cos = 3/math.sqrt(distance2)
    terms = [("ambient",1,0), ("sun",.8,2.6), ("area",area_cos,48*area_cos/(math.pi*distance2)),
             ("point",1,96/(4*math.pi*9)), ("spot",1,165/(4*math.pi*9))]
    report = {}
    for i,(kind,cosine,strength) in enumerate(terms):
        target = expected(cosine,strength)
        require(max(target)<255, "clipped light target")
        actual = {}
        for tag in ("lit","shadowed"):
            image = read(native/f"f{i}-c0-{tag}.png", size)
            pixel = image[size[1]//2,size[0]//2,:3].tolist()
            require(world_metrics.pixel_close(pixel,target,4), f"{kind} mismatch {pixel} vs {target}")
            actual[tag] = pixel
        ref = read(reference/f"f{i}-c0.png",size)
        y,x = size[1]//2,size[0]//2
        sample = np.median(ref[y-12:y+13,x-12:x+13,:3],axis=(0,1)).astype(int).tolist()
        require(world_metrics.pixel_close(actual["lit"],sample,8),f"{kind} differs from Cycles")
        report[kind] = {"expected":target,"cycles_25x25_median":sample,**actual}
    return report


def cutout(native):
    import numpy as np
    tags = ("flat","lit","shadowed","ids","depth","normals")
    frames = [read(native/("f0-c0-"+tag+".png"), SIZES["screen"]) for tag in tags]
    flat, lit, shadows, ids, depth, normals = frames
    require(all(np.array_equal(img[:,:,3],flat[:,:,3]) for img in frames), "cutout coverage changed")
    pattern = ["100001","110011","010010","011110","001100","001100"]
    blocked, clear = [],[]
    for row, cells in enumerate(pattern):
        for col, cell in enumerate(cells):
            x = round(176+(col-2.5)*38.4)
            y = round(160+(row-2.5)*38.4)
            opacity = cell == "1"
            require(bool(np.any(ids[y,x,:3]!=ids[y,x+288,:3])) == opacity, "cutout ID mismatch")
            require(depth[y,x,0] == (4 if opacity else 6), "cutout depth mismatch")
            require(world_metrics.pixel_close(normals[y,x,:3],(128,128,255),1), "cutout normal mismatch")
            target = (244,185,72) if opacity else (67,118,117)
            require(world_metrics.pixel_close(flat[y,x,:3],target,1), "cutout albedo mismatch")
            drop = int(np.max(lit[y,x+288,:3].astype(int)-shadows[y,x+288,:3]))
            (blocked if opacity else clear).append(drop)
    require(min(blocked)>20 and max(map(abs,clear))==0, "incorrect alpha shadow")
    return {"opaque":len(blocked),"holes":len(clear),"min_drop":min(blocked),"unblocked_max":max(clear)}


def direction(native, blender):
    import numpy as np
    report = {}
    for label, path in (("lit",native/"f0-c0-lit.png"), ("cycles",blender/"f0-c0.png")):
        rgb = read(path,SIZES["slope"])
        left, right = (int(np.median(rgb[175:225,x-25:x+25,:3])) for x in (120,280))
        require(left-right>=35, "normal map green axis reversed or missing")
        report[label] = [left,right]
    require(world_metrics.pixel_close(report["lit"],report["cycles"],12),"normal map intensity mismatch")
    return report


def hero(native, reference, baseline):
    import numpy as np
    size = SIZES["receiver"]
    get = lambda path: read(path, size)
    shading = [get(native/f"f{i}-c{j}-shadowed.png") for i in range(2) for j in range(2)]
    flat = [get(native/f"f{i}-c{j}-flat.png") for i in range(2) for j in range(2)]
    require(len({im.tobytes() for im in flat}) == 4, "missing animation or camera")
    gap = []
    for i, pixels in enumerate(shading):
        pose, camera = divmod(i,2)
        raw = get(native/f"f{pose}-c{camera}-lit.png")
        require(all(np.array_equal(im[:,:,3],pixels[:,:,3]) for im in (flat[i],raw)), "pass coverage mismatch")
        delta = raw[:,:,:3].astype(int)-pixels[:,:,:3]
        changed = float((np.max(delta,axis=2)>8).mean())
        require(np.min(delta)>=0 and .002 < changed < .99, "missing or inverted shadows")
        row = {"frame": [1,24][pose], "camera":camera,"fraction_shadowed":changed}
        ref = get(reference/f"f{pose}-c{camera}.png")
        old = get(baseline/f"f{pose}-c{camera}-shadowed.png")
        target = ref,ref[:,:,3]>127
        row["iou"] = overlap(pixels,ref)
        for name, frame in (("materials",pixels),("viewport",old)):
            row[name] = world_metrics.cycles_gap((frame,frame[:,:,3]>127),target)
        gap.append(row)
    return gap


def response(before, after):
    import numpy as np
    a,b = (read(path,SIZES["receiver"]) for path in (before,after))
    require(np.array_equal(a[:,:,3],b[:,:,3]), "unexpected alpha shift")
    delta = np.abs(a[:,:,:3].astype(int)-b[:,:,:3])
    changed = int(np.count_nonzero(np.max(delta,axis=2)>2))
    require(changed > 50, "insensitive to material change")
    return {"pixels":changed,"maximum":int(delta.max()),"digest":digest(after)}
