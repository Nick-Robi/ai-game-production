use gltf::binary::{Glb, Header};
use serde_json::{Value, json};
use std::{
    fs,
    io::{Cursor, Write},
    process::{Command, Stdio},
};

fn rgb(width: u32, height: u32, pixels: &[u8]) -> Vec<u8> {
    let mut bytes = Vec::new();
    let mut encoder = png::Encoder::new(&mut bytes, width, height);
    encoder.set_color(png::ColorType::Rgb);
    encoder.set_depth(png::BitDepth::Eight);
    encoder.set_compression(png::Compression::Fast);
    encoder
        .write_header()
        .unwrap()
        .write_image_data(pixels)
        .unwrap();
    bytes
}

fn glb(image: &[u8], copies: usize, u: [f32; 3], sampler: Value) -> Vec<u8> {
    let mut data: Vec<u8> = [
        -1.0f32, -1., -1., 2., -2., -2., 0., 4., -4., u[0], 0.5, u[1], 0.5, u[2], 0.5,
    ]
    .into_iter()
    .flat_map(f32::to_le_bytes)
    .collect();
    data.extend_from_slice(image);
    let gltf = json!({
        "asset":{"version":"2.0"},"buffers":[{"byteLength":data.len()}],
        "bufferViews":[{"buffer":0,"byteLength":36},{"buffer":0,"byteOffset":36,"byteLength":24},
            {"buffer":0,"byteOffset":60,"byteLength":image.len()}],
        "accessors":[{"bufferView":0,"componentType":5126,"type":"VEC3","count":3,"min":[-1,-2,-4],"max":[2,4,-1]},
            {"bufferView":1,"componentType":5126,"type":"VEC2","count":3}],
        "images":vec![json!({"mimeType":"image/png","bufferView":2});copies],
        "textures":[{"source":0,"sampler":0}],"samplers":[sampler],
        "materials":[{"pbrMetallicRoughness":{"baseColorTexture":{"index":0}}}],
        "meshes":[{"primitives":[{"attributes":{"POSITION":0,"TEXCOORD_0":1},"material":0}]}],
        "nodes":[{"mesh":0},{"camera":0}],
        "cameras":[{"type":"perspective","perspective":{"znear":1.1,"yfov":std::f32::consts::FRAC_PI_2}}],
        "scenes":[{"nodes":[0,1]}]
    });
    Glb {
        header: Header {
            magic: *b"glTF",
            version: 2,
            length: 0,
        },
        json: gltf.to_string().into_bytes().into(),
        bin: Some(data.into()),
    }
    .to_vec()
    .unwrap()
}

fn preview(model: Vec<u8>) -> Result<[u8; 4], String> {
    let temp = tempfile::tempdir_in(env!("CARGO_TARGET_TMPDIR")).unwrap();
    let root = temp.path();
    fs::write(root.join("image.glb"), model).unwrap();
    let mut child = Command::new(env!("CARGO_BIN_EXE_studio-render"))
        .arg("--root")
        .arg(root)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    for call in [
        json!({"op":"load","path":"image.glb","materials":true}),
        json!({"op":"render","width":1,"height":1,"output":"pixel.png"}),
    ] {
        writeln!(input, "{call}").unwrap();
    }
    drop(input);
    let out = child.wait_with_output().unwrap();
    assert!(out.status.success());
    let replies = String::from_utf8(out.stdout).unwrap();
    let loaded: Value = serde_json::from_str(replies.lines().next().unwrap()).unwrap();
    if let Some(error) = loaded["error"].as_str() {
        return Err(error.to_owned());
    }
    let mut pixel = [0; 4];
    let bytes = fs::read(root.join("pixel.png")).unwrap();
    let mut reader = png::Decoder::new(Cursor::new(bytes)).read_info().unwrap();
    reader.next_frame(&mut pixel).unwrap();
    Ok(pixel)
}

#[test]
fn texture_glb_filters_linear_light_wraps_and_preserves_uv_through_near_clip() {
    let image = rgb(2, 1, &[0, 0, 0, 255, 255, 255]);
    for (u, filter, mode, expected) in [
        ([0.5; 3], 9729, 10497, 188),
        ([1.25; 3], 9728, 10497, 0),
        ([1.25; 3], 9728, 33648, 255),
        ([-0.25; 3], 9728, 33648, 0),
        ([-0.25; 3], 9728, 10497, 255),
        ([-0.25; 3], 9728, 33071, 0),
        ([1.0, 0.25, 0.25], 9728, 33071, 255),
    ] {
        let model = glb(&image, 1, u, json!({"magFilter":filter,"wrapS":mode}));
        assert_eq!(
            preview(model),
            Ok([expected, expected, expected, 255]),
            "{u:?}, {mode}"
        );
    }
}

#[test]
fn texture_glb_rejects_corruption_and_repeated_decoded_pixels_over_budget() {
    let mut valid = rgb(1, 1, &[10, 20, 30]);
    let asset = |png: &[u8], count| glb(png, count, [0.0; 3], json!({}));
    assert_eq!(preview(asset(&valid, 1)), Ok([10, 20, 30, 255]));
    valid.pop();
    assert!(preview(asset(&valid, 1)).is_err());
    let wide = rgb(4097, 1, &[0; 4097 * 3]);
    assert_eq!(
        preview(asset(&wide, 1)),
        Err("PNG side exceeds 4096".to_owned())
    );
    let repeated = rgb(1024, 1024, &vec![9; 1024 * 1024 * 3]);
    assert_eq!(preview(asset(&repeated, 16)), Ok([9, 9, 9, 255]));
    assert_eq!(
        preview(asset(&repeated, 17)),
        Err("texture pixel budget exceeded".to_owned())
    );
}
