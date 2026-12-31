use base64::{Engine, engine::general_purpose::STANDARD};
use serde_json::{Value, json};
use std::{
    fs,
    io::{BufRead, BufReader, Cursor, Write},
    process::{Child, ChildStdout, Command, Stdio},
};
use tempfile::TempDir;

const SIDE: usize = 17;
const COLOR: [u8; 16] = [
    255, 0, 0, 0, 0, 220, 0, 255, 0, 0, 240, 255, 128, 90, 75, 255,
];

fn png(pixels: &[u8]) -> Vec<u8> {
    let mut data = Vec::new();
    let mut encoder = png::Encoder::new(&mut data, 2, 2);
    encoder.set_color(png::ColorType::Rgba);
    encoder.set_depth(png::BitDepth::Eight);
    encoder
        .write_header()
        .unwrap()
        .write_image_data(pixels)
        .unwrap();
    data
}

fn doc(pixels: &[u8]) -> Value {
    let binary: Vec<_> = [
        -2.0f32, -2.0, 0.0, 2.0, -2.0, 0.0, 0.0, 2.0, 0.0, -0.5, 1.5, 1.5, 1.5, 0.5, -0.5,
    ]
    .into_iter()
    .flat_map(f32::to_le_bytes)
    .collect();
    json!({
        "asset":{"version":"2.0"},
        "images":[{"uri":format!("data:image/png;base64,{}",STANDARD.encode(png(pixels)))}],
        "textures":[{"source":0,"sampler":0},{"source":0}],
        "samplers":[{"magFilter":9728,"minFilter":9728}],
        "buffers":[{"byteLength":60,"uri":format!("data:application/octet-stream;base64,{}",STANDARD.encode(binary))}],
        "bufferViews":[{"buffer":0,"byteLength":36},{"buffer":0,"byteOffset":36,"byteLength":24}],
        "accessors":[
            {"bufferView":0,"componentType":5126,"type":"VEC3","count":3,"min":[-2,-2,0],"max":[2,2,0]},
            {"bufferView":1,"componentType":5126,"type":"VEC2","count":3}],
        "materials":[{"pbrMetallicRoughness":{"baseColorTexture":{"index":0},"metallicFactor":0}}],
        "meshes":[{"primitives":[{"material":0,"attributes":{"POSITION":0,"TEXCOORD_0":1}}]}],
        "cameras":[{"type":"orthographic","orthographic":{"xmag":1,"ymag":1,"znear":1,"zfar":8}}],
        "nodes":[{"mesh":0,"translation":[0,0,-4]},{"camera":0}],
        "scenes":[{"nodes":[0,1],"extras":{"studioAmbient":[0.5,0.25,1]}}],"scene":0
    })
}

struct Session {
    dir: TempDir,
    child: Child,
    output: BufReader<ChildStdout>,
    frame: u32,
}

impl Session {
    fn new(mcp: bool) -> Self {
        let dir = tempfile::tempdir_in(env!("CARGO_TARGET_TMPDIR")).unwrap();
        let mut binary = Command::new(env!("CARGO_BIN_EXE_studio-render"));
        binary.arg("--root").arg(dir.path());
        if mcp {
            binary.arg("--mcp");
        }
        let mut child = binary
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let output = BufReader::new(child.stdout.take().unwrap());
        Self {
            dir,
            child,
            output,
            frame: 0,
        }
    }

    fn write(&self, scene: &Value) {
        fs::write(self.dir.path().join("model.gltf"), scene.to_string()).unwrap();
    }

    fn send(&mut self, request: Value) {
        writeln!(self.child.stdin.as_mut().unwrap(), "{request}").unwrap();
    }

    fn call(&mut self, request: Value) -> Value {
        self.send(request);
        let mut line = String::new();
        assert_ne!(self.output.read_line(&mut line).unwrap(), 0);
        serde_json::from_str(&line).unwrap()
    }

    fn load(&mut self, scene: &Value) -> Value {
        self.write(scene);
        self.call(json!({"op":"load","path":"model.gltf","materials":true}))
    }

    fn render(&mut self, pass: &str, shading: &str) -> Vec<u8> {
        self.frame += 1;
        let path = format!("view{}.png", self.frame);
        let reply=self.call(json!({"op":"render","width":SIDE,"height":SIDE,"output":path,"pass":pass,"shading":shading}));
        assert_eq!(reply["ok"], true, "{reply}");
        let bytes = fs::read(self.dir.path().join(path)).unwrap();
        let mut reader = png::Decoder::new(Cursor::new(bytes)).read_info().unwrap();
        let mut data = vec![0; SIDE * SIDE * 4];
        reader.next_frame(&mut data).unwrap();
        data
    }
}

impl Drop for Session {
    fn drop(&mut self) {
        drop(self.child.stdin.take());
        let status = self.child.wait().unwrap();
        assert!(status.success() || std::thread::panicking());
    }
}

fn pixel(image: &[u8], x: usize, y: usize) -> [u8; 4] {
    image.as_chunks::<4>().0[y * SIDE + x]
}

#[test]
fn texture_load_is_opt_in_and_retained_through_errors() {
    let mut session = Session::new(false);
    let mut model = doc(&COLOR);
    session.write(&model);
    let rejected = session.call(json!({"op":"load","path":"model.gltf"}));
    assert_eq!(rejected["error"], "images and textures unsupported");
    let loaded = session.load(&model);
    let info = &loaded["result"];
    assert_eq!(info["material_mode"], true, "{loaded}");
    assert_eq!(info["texture_count"], 2);
    assert_eq!(info["default_key"], false);
    assert_eq!(info["available_backends"], json!(["cpu"]));
    for invalid in [json!(null), json!("true"), json!(0)] {
        assert_eq!(
            session.call(json!({"op":"load","path":"model.gltf","materials":invalid}))["ok"],
            false
        );
    }
    let gpu = session.call(json!({"op":"render","backend":"gpu","output":"gpu.png"}));
    assert_eq!(gpu["ok"], false);
    assert!(!session.dir.path().join("gpu.png").exists());
    let original = session.render("color", "flat");
    for (x, y, expected) in [
        (4, 4, [255, 0, 0, 255]),
        (12, 4, [0, 220, 0, 255]),
        (4, 12, [0, 0, 240, 255]),
        (12, 12, [128, 90, 75, 255]),
    ] {
        assert_eq!(pixel(&original, x, y), expected);
    }
    for (path, bad) in [
        ("/images/0", json!({})),
        ("/images/0", json!({"uri":"file.png"})),
        ("/images/0", json!({"uri":"https://example.invalid/a.png"})),
        ("/images/0", json!({"bufferView":0})),
        ("/images/0", json!({"uri":"data:image/png;base64,YQ=="})),
        ("/images/0", json!({"bufferView":2,"mimeType":"image/png"})),
        (
            "/images/0",
            json!({"uri":"data:image/png;base64,","bufferView":0,"mimeType":"image/png"}),
        ),
        ("/images", json!(vec![model["images"][0].clone(); 65])),
        ("/samplers/0/minFilter", json!(9987)),
        ("/textures/0/source", json!(8)),
        (
            "/materials/0/pbrMetallicRoughness/baseColorTexture",
            json!(null),
        ),
        (
            "/materials/0/pbrMetallicRoughness/baseColorTexture",
            json!({"index":2}),
        ),
        (
            "/materials/0/pbrMetallicRoughness/baseColorTexture",
            json!({"index":0,"texCoord":1}),
        ),
        (
            "/materials/0/pbrMetallicRoughness/baseColorTexture",
            json!({"index":0,"extensions":{"KHR_texture_transform":{"scale":[2,1]}}}),
        ),
        ("/meshes/0/primitives/0/attributes", json!({"POSITION":0})),
        ("/buffers/0/uri", json!("external.bin")),
        ("/scenes/0/extras/studioAmbient", json!([1, -1, 1])),
    ] {
        let mut variant = model.clone();
        *variant.pointer_mut(path).unwrap() = bad;
        let rejected = session.load(&variant);
        assert_eq!(rejected["ok"], false, "{path}: {rejected}");
    }
    assert_eq!(
        session.call(json!({"op":"inspect"}))["result"]["material_mode"],
        true
    );
    assert_eq!(session.render("color", "flat"), original);
    model["materials"][0]["alphaMode"] = json!("MASK");
    assert_eq!(session.load(&model)["ok"], true);
    for pass in ["color", "ids", "normals", "depth"] {
        let image = session.render(pass, "flat");
        assert_eq!(pixel(&image, 4, 4), [0; 4], "{pass}");
        assert_eq!(pixel(&image, 12, 4)[3], 255);
    }
}

#[test]
fn texture_mcp_session_renders_without_reopening_source() {
    let mut session = Session::new(true);
    session.write(&doc(&COLOR));
    let init=session.call(json!({"jsonrpc":"2.0","id":1,"method":"initialize",
        "params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"material","version":"1"}}}));
    assert_eq!(init["result"]["protocolVersion"], "2025-11-25");
    session.send(json!({"jsonrpc":"2.0","method":"notifications/initialized"}));
    let call = |name: &str, args: Value| json!({"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":name,"arguments":args}});
    let bad = session.call(call("load", json!({"path":"model.gltf","materials":null})));
    assert_eq!(bad["error"]["code"], -32602);
    let reply = session.call(call("load", json!({"path":"model.gltf","materials":true})));
    let info: Value =
        serde_json::from_str(reply["result"]["content"][0]["text"].as_str().unwrap()).unwrap();
    assert_eq!(info["texture_count"], 2);
    session.write(&json!({}));
    let render = session.call(call(
        "render",
        json!({"output":"saved.png","width":17,"height":17}),
    ));
    assert_eq!(render["result"]["isError"], false, "{render}");
    assert!(session.dir.path().join("saved.png").is_file());
}

fn directional(model: &mut Value) {
    model["scenes"][0]["extras"]["studioAmbient"] = json!([0, 0, 0]);
    model["extensionsUsed"] = json!(["KHR_lights_punctual"]);
    model["extensions"] =
        json!({"KHR_lights_punctual":{"lights":[{"type":"directional","intensity":1}]}});
    model["nodes"][1]["extensions"] = json!({"KHR_lights_punctual":{"light":0}});
}

#[test]
fn texture_mask_casts_offscreen_shadows_and_reveals_deeper_layers() {
    let mut session = Session::new(false);
    let mut model = doc(&COLOR);
    directional(&mut model);
    model["materials"][0]["alphaMode"] = json!("MASK");
    model["materials"]
        .as_array_mut()
        .unwrap()
        .push(json!({"pbrMetallicRoughness":{"metallicFactor":0}}));
    model["meshes"]
        .as_array_mut()
        .unwrap()
        .push(json!({"primitives":[{"attributes":{"POSITION":0},"material":1}]}));
    model["nodes"][0] = json!({"mesh":0,"translation":[0,0,-2]});
    model["nodes"]
        .as_array_mut()
        .unwrap()
        .push(json!({"mesh":1,"translation":[0,0,-4]}));
    model["scenes"][0]["nodes"] = json!([0, 1, 2]);
    assert_eq!(session.load(&model)["ok"], true);
    let ids = session.render("ids", "flat");
    assert_eq!(pixel(&ids, 4, 4), [3, 0, 0, 255]);
    assert_eq!(pixel(&ids, 12, 4), [1, 0, 0, 255]);
    model["nodes"][0]["translation"] = json!([2, 0, -2]);
    model["nodes"][0]["scale"] = json!([0.5, 0.5, 0.5]);
    model["nodes"].as_array_mut().unwrap().push(json!({"rotation":[0,0.38268343,0,0.92387953],"extensions":{"KHR_lights_punctual":{"light":0}}}));
    model["nodes"][1] = json!({"camera":0});
    model["scenes"][0]["nodes"] = json!([0, 1, 2, 3]);
    assert_eq!(session.load(&model)["ok"], true);
    let lit = session.render("color", "lit");
    let shadows = session.render("color", "shadowed");
    assert!(pixel(&lit, 6, 6)[0] > 100);
    assert_eq!(pixel(&shadows, 6, 6), pixel(&lit, 6, 6));
    assert_eq!(pixel(&shadows, 10, 6), [0, 0, 0, 255]);
}

#[test]
fn texture_normal_scale_and_off_axis_data_match_physical_channels() {
    let mut session = Session::new(false);
    let mut model = doc(&[128, 255, 255, 255].repeat(4));
    directional(&mut model);
    model["materials"][0] =
        json!({"normalTexture":{"index":0},"pbrMetallicRoughness":{"metallicFactor":0}});
    assert_eq!(session.load(&model)["ok"], true);
    let mapped = session.render("normals", "flat");
    assert_eq!(pixel(&mapped, 8, 8), [128, 37, 218, 255]);
    let tilted = session.render("color", "lit");
    model["materials"][0]["normalTexture"]["scale"] = json!(0);
    assert_eq!(session.load(&model)["ok"], true);
    assert_eq!(
        pixel(&session.render("normals", "flat"), 8, 8),
        [128, 128, 255, 255]
    );
    assert!(pixel(&session.render("color", "lit"), 8, 8)[0] > pixel(&tilted, 8, 8)[0]);
}

#[test]
fn texture_roughness_metallic_and_emission_change_direct_response() {
    let mut session = Session::new(false);
    let mut model = doc(&[
        0, 255, 0, 255, 0, 128, 0, 255, 0, 255, 255, 255, 0, 255, 0, 255,
    ]);
    directional(&mut model);
    model["materials"][0] = json!({"pbrMetallicRoughness":{"baseColorFactor":[0.5,0.5,0.5,1],"metallicRoughnessTexture":{"index":0}}});
    assert_eq!(session.load(&model)["ok"], true);
    let image = session.render("color", "lit");
    assert!(pixel(&image, 12, 4)[0] > pixel(&image, 4, 4)[0] + 10);
    assert!(pixel(&image, 4, 4)[0] > pixel(&image, 4, 12)[0] + 40);
    model["scenes"][0]["nodes"] = json!([0, 1]);
    model["nodes"][1] = json!({"camera":0});
    model["extensionsUsed"] = json!(["KHR_lights_punctual", "KHR_materials_emissive_strength"]);
    model["materials"][0] = json!({"emissiveFactor":[0,0.25,0.25],"emissiveTexture":{"index":0},
        "extensions":{"KHR_materials_emissive_strength":{"emissiveStrength":2}}});
    assert_eq!(session.load(&model)["ok"], true);
    assert_eq!(
        pixel(&session.render("color", "lit"), 4, 12),
        [0, 188, 188, 255]
    );
    assert_eq!(
        pixel(&session.render("color", "lit"), 12, 4),
        [0, 92, 0, 255]
    );
}

#[test]
fn material_area_uses_four_cosine_weighted_samples_and_stops_behind_emitter() {
    let mut session = Session::new(false);
    let mut model = doc(&COLOR);
    directional(&mut model);
    model["materials"][0] = json!({"pbrMetallicRoughness":{"metallicFactor":0}});
    model["extensions"]["KHR_lights_punctual"]["lights"][0] = json!({"type":"point","intensity":4});
    assert_eq!(session.load(&model)["ok"], true);
    let point = pixel(&session.render("color", "lit"), 8, 8);
    assert!((77..=80).contains(&point[0]));
    model["extensions"]["KHR_lights_punctual"]["lights"][0]["extras"] = json!({"studioArea":[4,4]});
    assert_eq!(session.load(&model)["ok"], true);
    let area = pixel(&session.render("color", "shadowed"), 8, 8);
    assert!((134..=137).contains(&area[0]), "{area:?}");
    model["nodes"][1] = json!({"camera":0});
    model["nodes"]
        .as_array_mut()
        .unwrap()
        .push(json!({"rotation":[0,1,0,0],"extensions":{"KHR_lights_punctual":{"light":0}}}));
    model["scenes"][0]["nodes"] = json!([0, 1, 2]);
    assert_eq!(session.load(&model)["ok"], true);
    assert_eq!(pixel(&session.render("color", "lit"), 8, 8), [0, 0, 0, 255]);
}

#[test]
fn material_and_default_loads_require_gltf_objects_and_retain_scene() {
    let mut session = Session::new(false);
    let mut model = doc(&COLOR);
    model["images"] = json!([]);
    model["textures"] = json!([]);
    model["materials"][0] = json!({});
    let primitives = &model["meshes"][0]["primitives"];
    let root = json!([
        model["accessors"],
        [],
        model["asset"],
        model["buffers"],
        model["bufferViews"],
        0,
        null,
        null,
        [],
        [],
        model["cameras"],
        [],
        model["materials"],
        model["meshes"],
        model["nodes"],
        [],
        model["scenes"],
        [],
        []
    ]);
    let mut mesh = model.clone();
    mesh["meshes"] = json!([[null, null, null, primitives, null]]);
    let mut primitive = model.clone();
    primitive["meshes"][0]["primitives"] =
        json!([[primitives[0]["attributes"], null, null, null, 0, 4, null]]);
    for materials in [false, true] {
        let request = json!({"op":"load","path":"model.gltf","materials":materials});
        session.write(&model);
        assert_eq!(session.call(request.clone())["ok"], true);
        for malformed in [&root, &mesh, &primitive] {
            session.write(malformed);
            assert_eq!(session.call(request.clone())["ok"], false);
        }
        let reply = session.call(json!({"op":"inspect"}));
        assert_eq!(reply["result"]["material_mode"], materials);
    }
}
