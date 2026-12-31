use base64::{Engine, engine::general_purpose::STANDARD};
use serde_json::{Value, json};
use std::io::{Cursor, Write};
use std::process::{Command, Stdio};

const SIDE: usize = 25;

fn scene(kind: &str) -> Value {
    let positions: Vec<u8> = [-2.0f32, -2., 0., 2., -2., 0., 0., 2., 0.]
        .into_iter()
        .flat_map(f32::to_le_bytes)
        .collect();
    let mut light = json!({"type":kind,"intensity":1});
    if kind != "directional" {
        light["intensity"] = json!(32);
        light["range"] = json!(10);
    }
    if kind == "spot" {
        light["spot"] = json!({"innerConeAngle":0.1,"outerConeAngle":0.2});
    }
    json!({
        "asset":{"version":"2.0"},
        "buffers":[{"byteLength":36,"uri":format!("data:application/octet-stream;base64,{}",STANDARD.encode(positions))}],
        "bufferViews":[{"buffer":0,"byteLength":36}],
        "accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3","min":[-2,-2,0],"max":[2,2,0]}],
        "materials":[
            {"pbrMetallicRoughness":{"baseColorFactor":[0.5,0.5,0.5,1]},"emissiveFactor":[0,0.125,0.25]},
            {"alphaMode":"MASK","pbrMetallicRoughness":{"baseColorFactor":[1,1,1,1]}}
        ],
        "meshes":[
            {"primitives":[{"attributes":{"POSITION":0},"material":0}]},
            {"primitives":[{"attributes":{"POSITION":0},"material":1}]}
        ],
        "extensionsUsed":["KHR_lights_punctual"],
        "extensions":{"KHR_lights_punctual":{"lights":[light]}},
        "cameras":[{"type":"orthographic","orthographic":{"xmag":1,"ymag":1,"znear":1,"zfar":8}}],
        "nodes":[
            {"mesh":0,"translation":[0,0,-4]},
            {"mesh":1,"translation":[2,0,-2],"scale":[0.2,0.2,0.2]},
            {"camera":0},
            {"translation":[4,0,0],"rotation":[0,0.38268343,0,0.92387953],"extensions":{"KHR_lights_punctual":{"light":0}}}
        ],
        "scenes":[{"nodes":[0,1,2,3]}],"scene":0
    })
}

fn render(scene: &Value) -> [Vec<u8>; 2] {
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path();
    std::fs::write(root.join("scene.gltf"), scene.to_string()).unwrap();
    let mut child = Command::new(env!("CARGO_BIN_EXE_studio-render"))
        .arg("--root")
        .arg(root)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    writeln!(input, "{}", json!({"op":"load","path":"scene.gltf"})).unwrap();
    let calls = ["lit", "shadowed"].map(|mode| {
        json!({"op":"render","shading":mode,"width":SIDE,"height":SIDE,"output":format!("{mode}.png")})
    });
    writeln!(input, "{}", json!({"op":"batch","calls":calls})).unwrap();
    writeln!(
        input,
        "{}",
        json!({"op":"render","backend":"gpu","shading":"shadowed","output":"gpu.png"})
    )
    .unwrap();
    drop(input);
    let output = child.wait_with_output().unwrap();
    assert!(output.status.success());
    let replies: Vec<Value> = String::from_utf8(output.stdout)
        .unwrap()
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect();
    assert_eq!(replies.len(), 3);
    assert!(replies[0]["result"]["shading"]["shadowed"].is_string());
    assert_eq!(replies[1]["ok"], true, "{replies:?}");
    assert_eq!(replies[2]["ok"], false);
    assert!(!root.join("gpu.png").exists());
    ["lit.png", "shadowed.png"].map(|name| {
        let bytes = std::fs::read(root.join(name)).unwrap();
        let mut image = png::Decoder::new(Cursor::new(bytes)).read_info().unwrap();
        let mut data = vec![0; SIDE * SIDE * 4];
        let info = image.next_frame(&mut data).unwrap();
        assert_eq!(info.color_type, png::ColorType::Rgba);
        assert_eq!(info.buffer_size(), data.len());
        data
    })
}

fn center(pixels: &[u8]) -> &[u8] {
    let start = (SIDE * SIDE / 2) * 4;
    &pixels[start..start + 4]
}

#[test]
fn shadow_off_camera_blocker_only_removes_direct_light() {
    for kind in ["directional", "point", "spot"] {
        let mut doc = scene(kind);
        let [lit, shadowed] = render(&doc);
        assert!(center(&lit)[0] > 140);
        assert_eq!(center(&shadowed), [69, 119, 151, 255], "{kind}");
        assert_eq!(
            lit[3..].iter().step_by(4).collect::<Vec<_>>(),
            shadowed[3..].iter().step_by(4).collect::<Vec<_>>()
        );
        doc["nodes"][1]["translation"] = json!([4, 0, -2]);
        assert_eq!(render(&doc), [lit.clone(), lit.clone()]);
        doc["scenes"][0]["nodes"] = json!([0, 2, 3]);
        assert_eq!(render(&doc), [lit.clone(), lit]);
    }
}

#[test]
fn shadow_cutout_and_finite_emitters() {
    for kind in ["point", "spot"] {
        let mut doc = scene(kind);
        doc["materials"][1]["pbrMetallicRoughness"]["baseColorFactor"][3] = json!(0.25);
        let [lit, masked] = render(&doc);
        assert_eq!(masked, lit);
        doc["materials"][1]["alphaMode"] = json!("OPAQUE");
        doc["nodes"][1]["translation"] = json!([6, 0, 2]);
        assert_eq!(render(&doc), [lit.clone(), lit]);
        doc["extensions"]["KHR_lights_punctual"]["lights"][0]["range"] = json!(3);
        let [dark, shadowed] = render(&doc);
        assert_eq!(center(&dark), [69, 119, 151, 255]);
        assert_eq!(dark, shadowed);
    }
}
