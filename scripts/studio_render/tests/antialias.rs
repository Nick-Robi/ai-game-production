use base64::{Engine, engine::general_purpose::STANDARD};
use serde_json::{Value, json};
use std::fs;
use std::io::{BufRead, BufReader, Cursor, Write};
use std::process::{Command, Stdio};
use tempfile::TempDir;

fn fixture() -> TempDir {
    let root = tempfile::tempdir_in(env!("CARGO_TARGET_TMPDIR")).unwrap();
    let bytes: Vec<_> = [
        -0.75f32, -0.75, 0.0, 0.75, -0.75, 0.0, 0.0, 0.75, 0.0, 0.0, 1.0, 0.0, 0.0, -2.0, 0.5, 0.0,
        -2.0,
    ]
    .into_iter()
    .flat_map(f32::to_le_bytes)
    .collect();
    let model = json!({
        "asset":{"version":"2.0"}, "scene":0, "scenes":[{"nodes":[0,1,2]}],
        "nodes":[{"mesh":0,"translation":[0,0,-2]},{"camera":0},{"camera":0,"translation":[0.125,0,0]}],
        "cameras":[{"type":"orthographic","orthographic":{"xmag":1,"ymag":1,"znear":1,"zfar":5}}],
        "meshes":[{"primitives":[{"attributes":{"POSITION":0},"material":0}]}],
        "materials":[{"pbrMetallicRoughness":{"baseColorFactor":[1,0.5,0,1],"metallicFactor":0}}],
        "buffers":[{"byteLength":68,"uri":format!("data:application/octet-stream;base64,{}", STANDARD.encode(bytes))}],
        "bufferViews":[{"buffer":0,"byteLength":36},{"buffer":0,"byteOffset":36,"byteLength":8},
                       {"buffer":0,"byteOffset":44,"byteLength":24}],
        "accessors":[
            {"bufferView":0,"componentType":5126,"count":3,"type":"VEC3","min":[-0.75,-0.75,0],"max":[0.75,0.75,0]},
            {"bufferView":1,"componentType":5126,"count":2,"type":"SCALAR","min":[0],"max":[1]},
            {"bufferView":2,"componentType":5126,"count":2,"type":"VEC3"}],
        "animations":[{"samplers":[{"input":1,"output":2}],
                       "channels":[{"sampler":0,"target":{"node":0,"path":"translation"}}]}]
    });
    fs::write(root.path().join("scene.gltf"), model.to_string()).unwrap();
    root
}

fn run(root: &TempDir, materials: bool, calls: &[Value]) -> Vec<Value> {
    let mut child = Command::new(env!("CARGO_BIN_EXE_studio-render"))
        .arg("--root")
        .arg(root.path())
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    let mut output = BufReader::new(child.stdout.take().unwrap());
    let mut send = |call: &Value| -> Value {
        writeln!(input, "{call}").unwrap();
        let mut line = String::new();
        output.read_line(&mut line).unwrap();
        serde_json::from_str(&line).unwrap()
    };
    let loaded = send(&json!({"op":"load","path":"scene.gltf","materials":materials}));
    assert_eq!(loaded["ok"], true, "{loaded}");
    let replies = calls.iter().map(send).collect();
    drop(input);
    assert!(child.wait().unwrap().success());
    replies
}

fn image(root: &TempDir, name: &str, width: u32, height: u32) -> Vec<[u8; 4]> {
    let data = fs::read(root.path().join(name)).unwrap();
    let mut reader = png::Decoder::new(Cursor::new(data)).read_info().unwrap();
    let mut pixels = vec![[0; 4]; (width * height) as usize];
    let info = reader.next_frame(pixels.as_flattened_mut()).unwrap();
    assert_eq!((info.width, info.height), (width, height));
    assert_eq!(info.color_type, png::ColorType::Rgba);
    assert_eq!(info.bit_depth, png::BitDepth::Eight);
    pixels
}

#[test]
fn animation_and_camera_match_four_real_samples_in_each_color_mode() {
    for shading in ["flat", "lit", "shadowed"] {
        let root = fixture();
        let frame = json!({"op":"render","output":"frame.png","width":17,"height":13,
            "animation":0,"time":0.5,"camera":1,"shading":shading,"antialias":true});
        let mut reference = frame.clone();
        reference["width"] = 34.into();
        reference["height"] = 26.into();
        reference["output"] = "reference.png".into();
        reference.as_object_mut().unwrap().remove("antialias");
        let mut repeated = reference.clone();
        repeated["output"] = "repeated.png".into();
        repeated["antialias"] = false.into();
        let mut spin = frame.clone();
        spin["op"] = "turntable".into();
        spin["frames"] = 2.into();
        spin["output"] = "spin.png".into();
        let mut earlier = frame.clone();
        earlier["time"] = 0.0.into();
        earlier["output"] = "earlier.png".into();
        let mut other_camera = frame.clone();
        other_camera["camera"] = 0.into();
        other_camera["output"] = "other.png".into();
        let batch = json!({"op":"batch","calls":[reference,frame,repeated]});
        let replies = run(&root, true, &[batch, spin, earlier, other_camera]);
        let frames = &replies[0]["result"];
        assert!(frames[0].get("antialias").is_none());
        assert!(frames[2].get("antialias").is_none());
        for result in [
            &frames[1],
            &replies[1]["result"][0],
            &replies[1]["result"][1],
        ] {
            assert_eq!(result["antialias"], true, "{replies:?}");
            assert_eq!(result["width"], 17);
            assert_eq!(result["height"], 13);
            assert_eq!(result["camera"], 1);
            assert_eq!(result["animation"], 0);
            assert_eq!(result["time"], 0.5);
        }
        let read = |name| fs::read(root.path().join(name)).unwrap();
        assert_eq!(read("reference.png"), read("repeated.png"));
        assert_eq!(read("frame.png"), read("spin-000.png"));
        assert_ne!(read("frame.png"), read("earlier.png"));
        assert_ne!(read("frame.png"), read("other.png"));
        let source = image(&root, "reference.png", 34, 26);
        let pixels = image(&root, "frame.png", 17, 13);
        assert!(pixels.iter().any(|p| (1..255).contains(&p[3])));
        for (index, &pixel) in pixels.iter().enumerate() {
            let i = (index / 17) * 68 + (index % 17) * 2;
            let quad = [source[i], source[i + 1], source[i + 34], source[i + 35]];
            let mut expected = [0; 4];
            let mut count = 0;
            for sample in quad {
                if sample[3] == 255 {
                    expected = sample;
                    count += 1;
                }
            }
            expected[3] = ((count * 255 + 2) / 4) as u8;
            assert_eq!(pixel, expected, "{shading} pixel {index}");
        }
    }
}

#[test]
fn invalid_antialias_requests_leave_no_outputs() {
    let root = fixture();
    let first = json!({"op":"render","output":"first.png","width":1,"height":1});
    let mut calls = vec![
        json!({"op":"turntable","frames":2,"output":"spin.png","antialias":true,"height":1025}),
        json!({"op":"turntable","frames":5,"output":"spin.png","antialias":true,"width":1024,"height":1024}),
    ];
    for invalid in [
        json!({"pass":"ids"}),
        json!({"pass":"depth"}),
        json!({"pass":"normals"}),
        json!({"backend":"gpu"}),
        json!({"width":1025}),
        json!({"height":0}),
        json!({"width":u32::MAX}),
        json!({"antialias":null}),
        json!({"antialias":1}),
        json!({"antialias":"true"}),
    ] {
        let mut second = json!({"op":"render","output":"second.png","antialias":true});
        second
            .as_object_mut()
            .unwrap()
            .extend(invalid.as_object().unwrap().clone());
        calls.push(json!({"op":"batch","calls":[first,second]}));
    }
    for result in run(&root, false, &calls) {
        assert_eq!(result["ok"], false, "{result}");
    }
    assert_eq!(fs::read_dir(root.path()).unwrap().count(), 1);
}

#[test]
fn mixed_batch_counts_raster_samples_at_limit_and_one_pixel_over() {
    let root = fixture();
    let mut calls: Vec<_> = (0..4)
        .map(|index| {
            let side = if index == 0 { 2048 } else { 1024 };
            json!({"op":"render","output":format!("frame{index}.png"),"width":side,"height":side,
               "antialias":index != 0,"orbit_deg":180})
        })
        .collect();
    let exact = json!({"op":"batch","calls":calls});
    calls.push(json!({"op":"render","output":"extra.png","width":1,"height":1}));
    let over = json!({"op":"batch","calls":calls});
    let replies = run(&root, false, &[over, exact]);
    assert_eq!(replies[0]["error"], "combined frame pixel limit exceeded");
    assert_eq!(replies[1]["ok"], true, "{replies:?}");
    assert_eq!(replies[1]["result"].as_array().unwrap().len(), 4);
    assert!(!root.path().join("extra.png").exists());
}
