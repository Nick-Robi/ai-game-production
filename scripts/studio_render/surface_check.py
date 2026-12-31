from io import BytesIO
import json
from pathlib import Path
import platform
import struct
import subprocess
import tempfile
from time import perf_counter

import alpine
import atelier_maps
import surface_metrics as metrics
from bench import processor
from fixture import write_new
from inventory import read
from preview import ROOT, HERE, digest, elapsed, release, require, rpc, save
from preview_check import discovery, execute, check_snapshot, distribution, hashlib_sha
from probe import Client, EVIDENCE, isolated
from world_check import textured

MODES = ["--passes","flat","lit","shadowed"]
VIEWS = ["--cameras","Receiver","Tuner"]
POSES = [*VIEWS,"--frames","1","24"]
EXPOSURES = ["--frames","1","2","3","4","5"]
SOURCES = ["atelier_maps.py", "atelier.py", "preview.py", "blend_capture.py", "blend_geometry.py",
           "blend_materials.py", "blend_images.py", "surface_check.py", "surface_metrics.py"]


def author(folder):
    env = isolated(folder)
    atelier_maps.maps(folder)
    cmd = [env["BLENDER_PATH"],"--background","--factory-startup","--disable-autoexec","--offline-mode",
           "--threads","4","--python-exit-code","1","--python",HERE/"atelier.py"]
    with (folder/"author.log").open("xb") as log:
        subprocess.run(cmd, cwd=folder, env=env, stdout=log, stderr=log, timeout=120, check=True)


def args(scene, engine):
    w,h = metrics.SIZES[scene]
    mode = ["--materials"] if engine == "materials" else [] if engine == "legacy" else ["--engine",engine]
    return ["--width",str(w),"--height",str(h),*mode]


def check_capture(folder, scene, engine, extra):
    path, report = execute(folder, folder/(scene+".blend"), args(scene,engine)+extra)
    require(report["engine"] == ("rust" if engine in ("materials","legacy") else engine), "unexpected engine")
    if engine == "materials":
        for frame in report["frames"]:
            loaded = frame["loaded"]
            require(frame["evaluation"] == "RENDER" and loaded["material_mode"]
                    and frame["sha256"] == digest(path/frame["snapshot"]), "snapshot mismatch")
            for name, key in (("triangles","triangles"),("mesh_nodes","objects"),("lights","lights"),
                              ("vertices","vertices"),("texture_count","texture_count")):
                require(frame[name] == loaded[key], "lost capture data")
    return path, report


def describe(result):
    path, report = result
    captures = []
    for f in report["frames"]:
        captures.append({k:f[k] for k in ("frame","cameras","evaluation","capture_ms","render_ms","export_ms",
                         "triangles","mesh_nodes","instances","lights","image_count","texture_count","sha256","images",
                         "batch_ms") if k in f})
        if "loaded" in f:
            captures[-1]["import_ms"] = f["loaded"]["import_ms"]
    return {"engine":report["engine"],"settings":report["settings"], "blender":report["blender"],
            "command_ms":report["command_ms"], "blender_ms":report["process_ms"], "source":report["source_sha256"],
            "warnings":report["frames"][0]["warnings"],"frames":captures,"report_sha256":digest(path/"report.json")}


def capture(folder):
    jobs = {}
    for name, scene, engine, options in [
        ("chart","chart","materials",MODES), ("chart_ref","chart","cycles",[]),
        ("meter","meter","materials",[*EXPOSURES,*MODES]), ("meter_ref","meter","cycles",EXPOSURES),
        ("screen","screen","materials",[*MODES,"ids","depth","normals"]),
        ("slope","slope","materials",[*MODES,"normals"]), ("slope_ref","slope","cycles",[]),
        ("receiver","receiver","materials",[*POSES,*MODES]),
        ("cycles","receiver","cycles",POSES),
        ("legacy","receiver","legacy",[*POSES,"--passes","shadowed","flat"])
    ]:
        jobs[name] = check_capture(folder,scene,engine,options)
        save(folder/(name+"-job.json"),{"root":jobs[name][1]["directory"],"result":describe(jobs[name])})
        print(name,jobs[name][0].name,flush=True)
    return jobs


def binary(doc, raw):
    header = json.dumps(doc,allow_nan=False,separators=(",",":")).encode()
    header += b" "*(-len(header)%4)
    layout = struct.pack("<4sIII4s",b"glTF",2,28+len(header)+len(raw),len(header),b"JSON")
    return layout+header+struct.pack("<I4s",len(raw),b"BIN\0")+raw


def channel(doc, raw, material, key):
    from PIL import Image
    binding = material["pbrMetallicRoughness"]["metallicRoughnessTexture"]
    image = doc["images"][doc["textures"][binding["index"]]["source"]]
    view = doc["bufferViews"][image["bufferView"]]
    start = view["byteOffset"]
    buffer = BytesIO()
    with Image.open(BytesIO(raw[start:start+view["byteLength"]])) as png:
        channels = list(png.split())
        channels[1 if key == "green" else 2] = Image.new("L",png.size,37 if key == "green" else 229)
        Image.merge(png.mode,channels).save(buffer,"PNG")
    data = buffer.getvalue()
    view.update(byteOffset=len(raw),byteLength=len(data))
    raw += data+b"\0"*(-len(data)%4)
    doc["buffers"][0]["byteLength"] = len(raw)
    return raw


def change(scene, key):
    doc, raw = metrics.glb(scene)
    materials = {m["name"]:m for m in doc["materials"]}
    metal = materials["e8b461"]["pbrMetallicRoughness"]
    if key == "roughness":
        metal["roughnessFactor"] = .93
    elif key == "metal":
        metal["metallicFactor"] = 0.
    elif key == "emission":
        materials["scale"]["emissiveFactor"] = [0.,0.,0.]
    elif key == "normal":
        del materials["weave"]["normalTexture"]
    elif key in ("green", "blue"):
        raw = channel(doc,raw,materials["enamel"],key)
    elif key == "area":
        lights = doc["extensions"]["KHR_lights_punctual"]["lights"]
        del next(lamp for lamp in lights if "studioArea" in lamp.get("extras",{}))["extras"]["studioArea"]
    else:
        raise ValueError("unknown perturbation")
    return binary(doc,raw)


def controls(folder, jobs):
    out,report = jobs["receiver"]
    params = args("receiver","materials")
    records = {}
    native = out/"f0.glb"
    for name in ("roughness","metal","normal","emission","green","blue","area"):
        file = folder/(name+".glb")
        write_new(file,change(native,name))
        path, _ = execute(folder,file,params+["--passes","flat","lit"])
        require(digest(path/"f0-c0-flat.png")==digest(out/"f0-c0-flat.png"),"unexpected albedo change")
        records[name] = metrics.response(out/"f0-c0-lit.png",path/"f0-c0-lit.png")
        save(folder/(name+"-control.json"),{"directory":path.relative_to(ROOT).as_posix(),"result":records[name]})
    require(len({info["digest"] for info in records.values()})==len(records),"repeated material change")
    replay, data = execute(folder,native,params+MODES)
    wanted = [r["sha256"] for r in report["frames"][0]["images"] if r["camera"] == 0]
    require("blender" not in data and [r["sha256"] for r in data["frames"][0]["images"]]==wanted, "replay drift")
    options = params+MODES+["--baseline",replay/"report.json"]
    changed = execute(folder,folder/"normal.glb",options,changed=True)[1]
    require(changed["changed"] == ["f0-c0-lit.png","f0-c0-shadowed.png"], "incorrect baseline response")
    return {"responses":records, "identical_replay":wanted, "changed":changed["changed"]}


def alpine_test(folder):
    import numpy as np
    scene = alpine.build()
    base = folder/"river.glb"
    write_new(base, scene.glb())
    file = folder/"textured.glb"
    write_new(file, textured(scene))
    raw = execute(folder, file, error="embedded PNG")
    options = ["--width","960","--height","540","--materials","--passes","flat","depth","ids","normals"]
    a,_ = execute(folder,base,options)
    b,result = execute(folder,file,options)
    loaded = result["frames"][0]["loaded"]
    require(loaded["texture_count"]==1 and loaded["triangles"]==467237, "wrong Alpine fixture")
    for tag in ("depth","ids","normals"):
        name = "f0-c0-"+tag+".png"
        require(digest(a/name)==digest(b/name),"map changed geometry")
    before, after = [metrics.read(p/"f0-c0-flat.png",(960,540)) for p in (a,b)]
    river = np.all(before[:,:,:3]==[39,154,170],axis=2)
    changed = np.any(before!=after,axis=2)
    require(changed.sum()>1000 and not np.any(changed & ~river),"texture applied outside river")
    return {"source":digest(file),"triangles":loaded["triangles"],"changed":int(changed.sum()),
            "default_error":raw, "flat":digest(b/"f0-c0-flat.png")}


def translation_clip(native):
    doc, raw = metrics.glb(native/"f0.glb")
    other, second = metrics.glb(native/"f1.glb")
    require(raw == second, "expected rigid animation")
    blocks = bytearray(raw)
    def accessor(values,kind):
        view = len(doc["bufferViews"])
        data = struct.pack("<"+"f"*len(values),*values)
        doc["bufferViews"].append({"buffer":0,"byteOffset":len(blocks),"byteLength":len(data)})
        blocks.extend(data)
        info = {"bufferView":view,"componentType":5126,"count":2,"type":kind}
        if kind == "SCALAR":
            info.update(min=[0],max=[1])
        doc["accessors"].append(info)
        return len(doc["accessors"])-1

    keys = accessor([0.,1.],"SCALAR")
    roots = doc["scenes"][0]["nodes"]
    channels, samplers = [],[]
    changes = [(i,a,b) for i,(a,b) in enumerate(zip(doc["nodes"],other["nodes"],strict=True)) if a!=b]
    require(len(changes)==2, "expected a moving needle and point light")
    for i,a,b in changes:
        first, last = a["matrix"], b["matrix"]
        require(first[:12]==last[:12] and i in roots,"unexpected transform")
        track = accessor(first[12:15]+last[12:15],"VEC3")
        node = len(doc["nodes"])
        roots[roots.index(i)] = node
        doc["nodes"].append({"translation":first[12:15],"children":[i]})
        first[12:15] = [0,0,0]
        channels.append({"sampler":len(samplers),"target":{"node":node,"path":"translation"}})
        samplers.append({"input":keys,"output":track,"interpolation":"LINEAR"})
    doc["animations"] = [{"name":"Tuner","channels":channels,"samplers":samplers}]
    doc["buffers"][0]["byteLength"] = len(blocks)
    return binary(doc,bytes(blocks))


def motion(folder,native):
    root = folder/"animation"
    root.mkdir()
    clip = root/"tune.glb"
    write_new(clip,translation_clip(native))
    client = Client([release("cpu"),"--root",root,"--mcp"],root,isolated(root,False))
    try:
        client.discover()
        info = rpc(client,"load",path=clip.name,materials=True)
        require(info["animations"][0]["channels"]==2, "missing motion tracks")
        calls = [{"op":"render","animation":0,"time":time,"camera":1,"width":960,"height":600,
                  "shading":"shadowed","output":f"position{i}.png"} for i,time in enumerate((0.,.5,1.))]
        results = rpc(client,"batch",calls=calls)
        hashes = [digest(root/img["output"]) for img in results]
        require(len(set(hashes))==3, "missing animated material updates")
        require(hashes[::2]==[digest(native/f"f{i}-c1-shadowed.png") for i in range(2)],"motion endpoint drift")
        return {"source":digest(clip),"images":hashes,"channels":2}
    finally:
        client.close()


def samples(folder, native):
    directory = folder/"resident"
    directory.mkdir()
    write_new(directory/"pose.glb",(native/"f0.glb").read_bytes())
    client = Client([release("cpu"),"--root",directory,"--mcp"],directory,isolated(directory,False))
    try:
        client.discover()
        loaded = rpc(client,"load",path="pose.glb",materials=True)
        rows = []
        for repeat in range(7):
            requests = [{"op":"render","camera":n,"width":960,"height":600,
                         "shading":"lit","output":f"shot{repeat}-{n}.png"} for n in range(2)]
            start = perf_counter()
            images = rpc(client,"batch",calls=requests)
            wall = elapsed(start)
            require(len(images)==2, "incomplete resident batch")
            for n,img in enumerate(images):
                require(img["render_ms"]>0 and img["encode_ms"]>0 and
                        digest(directory/img["output"])==digest(native/f"f0-c{n}-lit.png"), "unstable resident result")
            rows.append({"wall_ms":wall,"images":images})
        return {"import_ms":loaded["import_ms"], "first":rows[0], "warm":rows[1:],
                "two_views":distribution([row["wall_ms"] for row in rows[1:]])}
    finally:
        client.close()


def verify(folder,jobs):
    paths = {k:v[0] for k,v in jobs.items()}
    native = paths["receiver"]
    proof = {"chart":metrics.chart(paths["chart"]/"f0-c0-flat.png",paths["chart"]/"f0-c0-lit.png",
                                  paths["chart_ref"]/"f0-c0.png"),
             "meter":metrics.meter(paths["meter"],paths["meter_ref"]), "cutout":metrics.cutout(paths["screen"]),
             "slope":metrics.direction(paths["slope"],paths["slope_ref"]),
             "receiver":metrics.hero(native,paths["cycles"],paths["legacy"]),"embedded":metrics.packed(folder,native/"f0.glb")}
    checked = jobs["receiver"][1]["frames"][0]
    proof["mesh_check"] = check_snapshot(folder,native/"f0.glb",checked["triangles"])
    print("UVs, lighting, cutouts, material inputs and Blender controls passed",flush=True)
    proof["controls"] = controls(folder,jobs)
    proof["alpine"] = alpine_test(folder)
    proof["motion"] = motion(folder,native)
    proof["timing"] = samples(folder,native)
    return proof


def run():
    base = EVIDENCE/"surfaces"
    base.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="run-",dir=base))
    print(folder.name,flush=True)
    signatures = discovery(folder)
    author(folder)
    jobs = capture(folder)
    report = {"schema":1,"profiles":signatures,"cpu":processor(),"system":platform.system()+" "+platform.version(),
              "jobs":{k:describe(v) for k,v in jobs.items()},"checks":verify(folder,jobs),
              "scripts":{name:hashlib_sha(HERE/name) for name in SOURCES},
              "method":["Trusted packed Blender inputs. Evaluated render meshes and lights. No Blender image render in Rust.",
                        "The synthetic GLB motion test joins the two translating objects at the saved poses linearly.",
                        "sRGB encoded visible RGB mean absolute error on 0 to 255. Cycles CPU at eight samples is diagnostic.",
                        "Fresh outputs in one CPU session. Exclude first pair for warm median and p95. No speedup claim."],
              "status":"PASS"}
    save(folder/"report.json",report)
    print("PASS",report["checks"]["timing"]["two_views"])


if __name__ == "__main__":
    run()
