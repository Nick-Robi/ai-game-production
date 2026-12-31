mod validation;

use base64::{Engine, engine::general_purpose::STANDARD};
use gltf::json::{camera::Type, validation::Checked};
use gltf::{Document, Semantic, binary::Glb, buffer::Source};
use serde_json::Value;

const LIMIT: usize = 32 * 1024 * 1024;

pub struct Asset {
    pub doc: Document,
    pub buffers: Vec<Vec<u8>>,
}

impl Asset {
    pub fn parse(
        bytes: &[u8],
        read_bin: impl Fn(&str) -> Result<Vec<u8>, String>,
    ) -> Result<Self, String> {
        Self::read(bytes, read_bin, false)
    }

    pub fn materials(bytes: &[u8]) -> Result<Self, String> {
        Self::read(
            bytes,
            |_| Err("material previews require embedded buffers".into()),
            true,
        )
    }

    fn read(
        bytes: &[u8],
        read_bin: impl Fn(&str) -> Result<Vec<u8>, String>,
        materials: bool,
    ) -> Result<Self, String> {
        if bytes.len() > LIMIT {
            return Err("asset too large".into());
        }
        let (doc, mut bin) = if bytes.starts_with(b"glTF") {
            if bytes.get(8..12) != Some(&(bytes.len() as u32).to_le_bytes()[..]) {
                return Err("invalid GLB length".into());
            }
            let glb = Glb::from_slice(bytes).map_err(|_| "invalid GLB")?;
            let binary = glb.bin.map(|chunk| chunk.into_owned());
            let payload = binary.as_ref().map_or(0, |b| 8 + b.len());
            if bytes.len() != 20 + glb.json.len() + payload
                || !(payload | glb.json.len()).is_multiple_of(4)
            {
                return Err("invalid GLB chunk".into());
            }
            (parse_document(&glb.json, materials)?, binary)
        } else {
            (parse_document(bytes, materials)?, None)
        };
        check_layout(&doc)?;
        crate::geometry::check_work(&doc)?;
        let mut budget = LIMIT - bytes.len();
        let mut buffers = Vec::new();
        for buffer in doc.buffers() {
            let length = buffer.length();
            if !(1..=LIMIT).contains(&length) {
                return Err("invalid buffer length".into());
            }
            let data = match buffer.source() {
                Source::Bin => {
                    let mut chunk = bin.take().ok_or("missing GLB binary chunk")?;
                    if buffer.index() != 0
                        || chunk.len() != length.next_multiple_of(4)
                        || chunk[length..].iter().any(|&v| v != 0)
                    {
                        return Err("invalid GLB binary length or padding".into());
                    }
                    chunk.truncate(length);
                    chunk
                }
                Source::Uri(uri) if uri.starts_with("data:") => {
                    let payload = uri
                        .strip_prefix("data:application/octet-stream;base64,")
                        .or_else(|| uri.strip_prefix("data:application/gltf-buffer;base64,"))
                        .ok_or("unsupported data URI")?;
                    STANDARD
                        .decode(payload)
                        .map_err(|_| "invalid base64 buffer")?
                }
                Source::Uri(uri) => {
                    let stem = uri.strip_suffix(".bin").ok_or("expected bin buffer")?;
                    if stem.len() > 120
                        || stem.contains("..")
                        || !stem
                            .as_bytes()
                            .first()
                            .is_some_and(u8::is_ascii_alphanumeric)
                        || !stem
                            .bytes()
                            .all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b))
                    {
                        return Err("invalid buffer name".into());
                    }
                    budget = budget.checked_sub(length).ok_or("asset too large")?;
                    read_bin(uri)?
                }
            };
            if data.len() != length {
                return Err("inconsistent buffer length".into());
            }
            buffers.push(data);
        }
        if bin.is_some() {
            return Err("unreferenced GLB binary chunk".into());
        }
        let asset = Self { doc, buffers };
        asset.check_floats()?;
        Ok(asset)
    }

    fn check_floats(&self) -> Result<(), String> {
        use gltf::accessor::DataType;
        let mut budget = 16_000_000usize;
        for a in self
            .doc
            .accessors()
            .filter(|a| a.data_type() == DataType::F32)
        {
            let view = a.view().ok_or("missing float accessor view")?;
            let stride = view.stride().unwrap_or(a.size());
            let offset = view.offset() + a.offset();
            budget = budget
                .checked_sub(a.count() * a.dimensions().multiplicity())
                .ok_or("excessive float accessor data")?;
            let bytes = &self.buffers[view.buffer().index()][offset..];
            for item in bytes.chunks(stride).take(a.count()) {
                if item[..a.size()]
                    .as_chunks::<4>()
                    .0
                    .iter()
                    .any(|&b| !f32::from_le_bytes(b).is_finite())
                {
                    return Err("non-finite float accessor".into());
                }
            }
        }
        Ok(())
    }
}

fn bounded_numbers(value: &Value) -> bool {
    match value {
        Value::Array(a) => a.iter().all(bounded_numbers),
        Value::Object(o) => o.values().all(bounded_numbers),
        Value::Number(n) => n.as_f64().is_some_and(|v| v.abs() <= 1e9),
        _ => true,
    }
}

fn parse_document(bytes: &[u8], materials: bool) -> Result<Document, String> {
    if bytes
        .iter()
        .filter(|&&b| matches!(b, b'[' | b'{' | b','))
        .count()
        > 100_000
    {
        return Err("glTF metadata too complex".into());
    }
    let crate::Unique(value) = serde_json::from_slice(bytes).map_err(|_| "invalid glTF JSON")?;
    validation::check_objects(&value)?;
    if !bounded_numbers(&value) {
        return Err("glTF number out of range".into());
    }
    crate::deform::check_target_keys(&value)?;
    if materials {
        validation::check_materials(&value)?;
    }
    let root: gltf::json::Root =
        serde_json::from_value(value).map_err(|_| "invalid glTF fields")?;
    if root.asset.version != "2.0"
        || root
            .asset
            .min_version
            .as_deref()
            .is_some_and(|v| v != "2.0")
    {
        return Err("expected glTF 2.0".into());
    }
    if root.nodes.len() > 8192 || root.buffers.len() > 64 {
        return Err("too many nodes or buffers".into());
    }
    validation::check_motion(&root)?;
    if !materials && (!root.images.is_empty() || !root.textures.is_empty()) {
        return Err("images and textures unsupported".into());
    }
    if root
        .extensions_used
        .iter()
        .chain(&root.extensions_required)
        .any(|e| {
            e != "KHR_lights_punctual" && !(materials && e == "KHR_materials_emissive_strength")
        })
    {
        return Err("unsupported glTF extension".into());
    }
    for camera in &root.cameras {
        if !matches!(
            (camera.type_, &camera.perspective, &camera.orthographic),
            (Checked::Valid(Type::Perspective), Some(_), None)
                | (Checked::Valid(Type::Orthographic), None, Some(_))
        ) {
            return Err("invalid camera projection".into());
        }
    }
    for prim in root.meshes.iter().flat_map(|mesh| &mesh.primitives) {
        if prim.attributes.len() > 16 {
            return Err("too many attributes per primitive".into());
        }
        let position = prim
            .attributes
            .get(&Checked::Valid(Semantic::Positions))
            .and_then(|i| root.accessors.get(i.value()))
            .ok_or("invalid position accessor")?;
        for bound in [&position.min, &position.max] {
            if !bound
                .as_ref()
                .and_then(Value::as_array)
                .is_some_and(|a| a.len() == 3 && a.iter().all(Value::is_number))
            {
                return Err("missing or invalid position bounds".into());
            }
        }
    }
    Document::from_json(root).map_err(|_| "invalid glTF references or data".into())
}

fn check_layout(doc: &Document) -> Result<(), String> {
    for view in doc.views() {
        if view.length() == 0
            || view
                .offset()
                .checked_add(view.length())
                .is_none_or(|end| end > view.buffer().length())
            || view.stride().is_some_and(|s| !s.is_multiple_of(4))
        {
            return Err("invalid buffer view".into());
        }
    }
    for acc in doc.accessors() {
        if acc.sparse().is_some() || !(1..=1_500_000).contains(&acc.count()) {
            return Err("sparse or invalid accessor count".into());
        }
        let view = acc.view().ok_or("missing accessor view")?;
        let stride = view.stride().unwrap_or(acc.size());
        let align = acc.data_type().size();
        let end = (acc.count() - 1) * stride + acc.size();
        for bound in [acc.min(), acc.max()].into_iter().flatten() {
            if !bound.as_array().is_some_and(|b| {
                b.len() == acc.dimensions().multiplicity() && b.iter().all(Value::is_number)
            }) {
                return Err("invalid accessor bounds".into());
            }
        }
        if stride < acc.size()
            || !acc.offset().is_multiple_of(align)
            || !view.offset().is_multiple_of(align)
            || acc
                .offset()
                .checked_add(end)
                .is_none_or(|v| v > view.length())
        {
            return Err("invalid accessor layout".into());
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn rejects_nonfinite_unused_floats() {
        let mut data = crate::geometry::fixture();
        data["buffers"][0] = json!({"uri":"data.bin","byteLength":88});
        data["bufferViews"]
            .as_array_mut()
            .unwrap()
            .push(json!({"buffer":0,"byteOffset":40,"byteLength":48,"byteStride":16}));
        let mut bytes = vec![0; 88];
        bytes[37] = 1;
        bytes[38] = 2;
        for (semantic, dims, offset) in [
            ("TEXCOORD_0", "VEC2", 76),
            ("TANGENT", "VEC4", 84),
            ("", "SCALAR", 72),
        ] {
            let mut value = data.clone();
            if !semantic.is_empty() {
                value["meshes"][0]["primitives"][0]["attributes"][semantic] = json!(2);
            }
            value["accessors"]
                .as_array_mut()
                .unwrap()
                .push(json!({"bufferView":2,"type":dims,"count":3,"componentType":5126}));
            let text = value.to_string();
            for number in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY, 1.0] {
                bytes[offset..offset + 4].copy_from_slice(&number.to_le_bytes());
                let result = Asset::parse(text.as_bytes(), |_| Ok(bytes.clone()));
                assert_eq!(result.is_ok(), number.is_finite(), "{dims}: {number}");
            }
        }
    }

    #[test]
    fn rejects_bad_lengths_references_and_types_without_file_access() {
        for bad in [
            json!({"meshes":[{"primitives":[{"attributes":{"POSITION":5}}]}]}),
            json!({"nodes":[{"mesh":u64::from(u32::MAX) + 1}]}),
            json!({"cameras":[{"type":"perspective","orthographic":{"xmag":1,"ymag":1,"znear":1,"zfar":2}}]}),
            json!({"images":[{"uri":"invalid"}]}),
            json!({"buffers":[{"uri":"../file.bin","byteLength":16}]}),
            json!({"buffers":[{"uri":"http://host/file.bin","byteLength":16}]}),
            json!({"buffers":[{"uri":"data:text/plain;base64,YQ==","byteLength":1}]}),
            json!({"buffers":[{"uri":"data:application/octet-stream;base64,YQ==","byteLength":2}]}),
        ] {
            let mut value = bad;
            value["asset"] = json!({"version":"2.0"});
            assert!(Asset::parse(value.to_string().as_bytes(), |_| panic!()).is_err());
        }
        assert!(Asset::parse(b"glTF\x02\0\0\0\0\0\0\0", |_| panic!()).is_err());
        let duplicate = br#"{"asset":{"version":"1.0","version":"2.0"}}"#;
        assert!(Asset::parse(duplicate, |_| panic!()).is_err());
    }

    #[test]
    fn rejects_sparse_data_and_large_metadata_before_buffer_access() {
        let value = json!({
            "asset":{"version":"2.0"},
            "buffers":[{"uri":"mesh.bin","byteLength":12}],
            "bufferViews":[{"buffer":0,"byteLength":12}],
            "accessors":[{"bufferView":0,"count":1,"componentType":5126,"type":"VEC3",
                "sparse":{"count":1, "indices":{"bufferView":0,"componentType":5121},
                    "values":{"bufferView":0}}}]
        });
        assert!(
            matches!(Asset::parse(value.to_string().as_bytes(), |_| panic!()),Err(e) if e.contains("sparse"))
        );
        let bytes = vec![b'['; 100_001];
        assert!(matches!(Asset::parse(&bytes, |_| panic!()),Err(e) if e.contains("complex")));
    }

    #[test]
    fn checks_accessor_ranges_before_loading_external_data() {
        let mut value = json!({
            "asset":{"version":"2.0"},
            "buffers":[{"uri":"mesh.bin","byteLength":12}],
            "bufferViews":[{"buffer":0,"byteLength":12}],
            "accessors":[{"bufferView":0,"count":1,"componentType":5126,"type":"VEC3"}]
        });
        let good = Asset::parse(value.to_string().as_bytes(), |name| {
            assert_eq!(name, "mesh.bin");
            Ok(vec![0; 12])
        })
        .unwrap();
        assert_eq!(good.buffers[0].len(), 12);
        for count in [0, 2, 10_000_000] {
            value["accessors"][0]["count"] = json!(count);
            assert!(Asset::parse(value.to_string().as_bytes(), |_| panic!()).is_err());
        }
    }
}
