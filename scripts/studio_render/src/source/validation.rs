use serde_json::Value;

fn entries<'a>(object: &'a Value, key: &str) -> &'a [Value] {
    object[key].as_array().map_or(&[], Vec::as_slice)
}

pub(super) fn check_objects(doc: &Value) -> Result<(), String> {
    if !doc.is_object() || !doc["asset"].is_object() {
        return Err("expected glTF root and asset objects".into());
    }
    for key in [
        "accessors",
        "animations",
        "buffers",
        "bufferViews",
        "cameras",
        "images",
        "materials",
        "meshes",
        "nodes",
        "samplers",
        "scenes",
        "skins",
        "textures",
    ] {
        if entries(doc, key).iter().any(|v| !v.is_object()) {
            return Err("expected glTF object entries".into());
        }
    }
    for mesh in entries(doc, "meshes") {
        if entries(mesh, "primitives").iter().any(|v| !v.is_object()) {
            return Err("expected primitive objects".into());
        }
    }
    Ok(())
}

fn check_fields(value: &Value, allowed_extensions: &[&str]) -> Result<(), String> {
    let fields = value
        .as_object()
        .ok_or("expected material or texture object")?;
    if fields.values().any(Value::is_null) {
        return Err("null material or texture field".into());
    }
    if let Some(extensions) = fields.get("extensions")
        && extensions.as_object().is_none_or(|map| {
            map.keys()
                .any(|key| !allowed_extensions.contains(&key.as_str()))
        })
    {
        return Err("unsupported material or texture extension".into());
    }
    Ok(())
}

pub(super) fn check_materials(doc: &Value) -> Result<(), String> {
    if entries(doc, "images").len() > 64 {
        return Err("too many images".into());
    }
    for key in ["images", "textures", "samplers"] {
        for item in entries(doc, key) {
            check_fields(item, &[])?;
        }
    }
    for image in entries(doc, "images") {
        if image.get("uri").is_some() == image.get("bufferView").is_some()
            || image.get("mimeType").is_some_and(|v| v != "image/png")
            || (image.get("bufferView").is_some() && image.get("mimeType").is_none())
        {
            return Err("expected one embedded PNG source".into());
        }
    }
    for material in entries(doc, "materials") {
        check_fields(material, &["KHR_materials_emissive_strength"])?;
        if let Some(strength) = material["extensions"].get("KHR_materials_emissive_strength") {
            check_fields(strength, &[])?;
        }
        if let Some(pbr) = material.get("pbrMetallicRoughness") {
            check_fields(pbr, &[])?;
        }
        if material.get("occlusionTexture").is_some() {
            return Err("occlusion maps unsupported".into());
        }
        for field in [
            "/pbrMetallicRoughness/baseColorTexture",
            "/pbrMetallicRoughness/metallicRoughnessTexture",
            "/emissiveTexture",
            "/normalTexture",
        ] {
            if let Some(map) = material.pointer(field) {
                check_fields(map, &[])?;
                if map.get("texCoord").is_some_and(|v| v.as_u64() != Some(0)) {
                    return Err("material textures require TEXCOORD_0".into());
                }
            }
        }
    }
    Ok(())
}

pub(super) fn check_motion(root: &gltf::json::Root) -> Result<(), String> {
    for clip in &root.animations {
        if clip
            .channels
            .iter()
            .any(|c| c.sampler.value() >= clip.samplers.len())
            || clip.samplers.iter().any(|s| {
                s.input.value() >= root.accessors.len() || s.output.value() >= root.accessors.len()
            })
        {
            return Err("invalid animation sampler reference".into());
        }
    }
    for mesh in &root.meshes {
        let first = mesh.primitives.first().ok_or("empty mesh")?;
        let count = first.targets.as_ref().map_or(0, Vec::len);
        if count > 256
            || mesh
                .weights
                .as_ref()
                .is_some_and(|w| w.is_empty() || w.len() != count)
            || mesh.primitives.iter().any(|p| match &p.targets {
                None => count != 0,
                Some(targets) => targets.is_empty() || targets.len() != count,
            })
        {
            return Err("invalid morph target or weight count".into());
        }
    }
    for skin in &root.skins {
        if skin.joints.is_empty()
            || skin.joints.len() > root.nodes.len()
            || skin.joints.iter().any(|j| j.value() >= root.nodes.len())
            || skin.skeleton.is_some_and(|i| i.value() >= root.nodes.len())
            || skin
                .inverse_bind_matrices
                .is_some_and(|i| i.value() >= root.accessors.len())
        {
            return Err("invalid skin references".into());
        }
    }
    Ok(())
}
