use crate::deform::Shape;
use crate::material::{Mapping, Profile, Surface};
use glam::{Mat4, Vec3};
use gltf::accessor::{DataType, Dimensions};
use gltf::{Document, Primitive, Semantic, mesh::Mode};

#[derive(Clone, Copy)]
pub struct Vertex {
    pub world: Vec3,
    pub normal: Vec3,
}

pub struct Triangle {
    pub vertices: [Vertex; 3],
    pub surface: Surface,
    pub id: u32,
}

pub struct Geometry {
    pub faces: Vec<Triangle>,
    pub mappings: Vec<Mapping>,
    pub min: Vec3,
    pub max: Vec3,
    pub vertices: usize,
}

pub struct Part {
    shape: Shape,
    indices: Vec<u32>,
    surface: Surface,
}

pub fn check_work(doc: &Document) -> Result<(), String> {
    let instances = doc
        .nodes()
        .filter_map(|n| n.mesh().map(|m| (m, Some(n.skin().is_some()))));
    let definitions = doc.meshes().map(|m| (m, None));
    for meshes in [definitions.collect::<Vec<_>>(), instances.collect()] {
        let (mut vertices, mut corners, mut primitives, mut deltas) = (0, 0, 0, 0);
        for (mesh, skinned) in meshes {
            for p in mesh.primitives() {
                let count = p
                    .get(&Semantic::Positions)
                    .ok_or("missing positions")?
                    .count();
                let indices = p.indices().map_or(count, |a| a.count());
                vertices += count;
                corners += indices;
                primitives += 1;
                deltas += count * p.morph_targets().len();
                if p.mode() != Mode::Triangles
                    || !indices.is_multiple_of(3)
                    || vertices > 1_000_000
                    || corners > 1_500_000
                    || primitives > 16384
                    || deltas > 2_000_000
                {
                    return Err("invalid or excessive geometry".into());
                }
                let joints = p.get(&Semantic::Joints(0)).is_some();
                if joints != p.get(&Semantic::Weights(0)).is_some()
                    || skinned.is_some_and(|v| v != joints)
                {
                    return Err("skin attributes do not match node".into());
                }
            }
        }
    }
    Ok(())
}

impl Part {
    pub fn load_meshes(
        asset: &crate::source::Asset,
        profile: Option<&Profile>,
    ) -> Result<Vec<Vec<Self>>, String> {
        let mut meshes = Vec::new();
        for mesh in asset.doc.meshes() {
            let parts = mesh
                .primitives()
                .map(|p| Self::load(p, &asset.buffers, profile))
                .collect::<Result<Vec<_>, _>>()?;
            meshes.push(parts);
        }
        for node in asset.doc.nodes() {
            if let (Some(mesh), Some(skin)) = (node.mesh(), node.skin()) {
                let count = skin.joints().len();
                if meshes[mesh.index()]
                    .iter()
                    .any(|part| !part.shape.accepts_skin(count))
                {
                    return Err("joint index out of range".into());
                }
            }
        }
        Ok(meshes)
    }

    fn load(
        primitive: Primitive,
        buffers: &[Vec<u8>],
        profile: Option<&Profile>,
    ) -> Result<Self, String> {
        let count = primitive
            .get(&Semantic::Positions)
            .ok_or("missing positions")?
            .count();
        check_attributes(&primitive, count)?;
        let surface = Surface::from_material(primitive.material())?;
        let maps = profile.map(|p| p.maps(&surface));
        let shape = Shape::read(&primitive, count, buffers, maps)?;
        let reader = primitive.reader(|b| buffers.get(b.index()).map(Vec::as_slice));
        let indices: Vec<u32> = if primitive.indices().is_some() {
            reader
                .read_indices()
                .ok_or("invalid indices")?
                .into_u32()
                .collect()
        } else {
            (0..count as u32).collect()
        };
        if indices.iter().any(|&i| i as usize >= count) {
            return Err("invalid triangle index".into());
        }
        Ok(Self {
            shape,
            indices,
            surface,
        })
    }
}

impl Geometry {
    pub fn new() -> Self {
        Self {
            faces: Vec::new(),
            mappings: vec![Mapping::default()],
            min: Vec3::splat(f32::INFINITY),
            max: Vec3::splat(f32::NEG_INFINITY),
            vertices: 0,
        }
    }

    pub fn add_mesh(
        &mut self,
        parts: &[Part],
        world: Mat4,
        id: u32,
        weights: &[f32],
        palette: Option<&[Mat4]>,
    ) -> Result<(), String> {
        let mirrored = palette.is_none() && world.determinant() < 0.0;
        for part in parts {
            let (vertices, tangents) = part.shape.vertices(world, weights, palette)?;
            self.vertices += vertices.len();
            for v in &vertices {
                self.min = self.min.min(v.world);
                self.max = self.max.max(v.world);
            }
            for chunk in part.indices.as_chunks::<3>().0 {
                let mut indices = *chunk;
                if mirrored {
                    indices.swap(1, 2);
                }
                let mut face = indices.map(|i| vertices[i as usize]);
                if !part.shape.has_normals() {
                    let [a, b, c] = face.map(|v| v.world);
                    let normal = (b - a).cross(c - a).normalize_or_zero();
                    for v in &mut face {
                        v.normal = normal;
                    }
                }
                let mut surface = part.surface;
                if !part.shape.uv.is_empty() {
                    surface.mapping = self.mappings.len();
                    self.mappings
                        .push(Mapping::new(indices, &part.shape.uv, &tangents, face));
                }
                self.faces.push(Triangle {
                    vertices: face,
                    surface,
                    id,
                });
            }
        }
        Ok(())
    }
}

fn check_attributes(primitive: &Primitive, count: usize) -> Result<(), String> {
    for (semantic, a) in primitive.attributes() {
        if a.count() != count || !a.offset().is_multiple_of(4) {
            return Err("attribute count mismatch".into());
        }
        let valid = match semantic {
            Semantic::Positions | Semantic::Normals => {
                a.dimensions() == Dimensions::Vec3
                    && a.data_type() == DataType::F32
                    && !a.normalized()
            }
            Semantic::Tangents => {
                a.dimensions() == Dimensions::Vec4
                    && a.data_type() == DataType::F32
                    && !a.normalized()
            }
            Semantic::Joints(0) => {
                a.dimensions() == Dimensions::Vec4
                    && matches!(a.data_type(), DataType::U8 | DataType::U16)
                    && !a.normalized()
            }
            Semantic::TexCoords(_) | Semantic::Weights(0) => {
                let dims = if matches!(semantic, Semantic::Weights(_)) {
                    Dimensions::Vec4
                } else {
                    Dimensions::Vec2
                };
                a.dimensions() == dims
                    && matches!(
                        (a.data_type(), a.normalized()),
                        (DataType::F32, false) | (DataType::U8 | DataType::U16, true)
                    )
            }
            _ => false,
        };
        if !valid {
            return Err("unsupported vertex attribute or format".into());
        }
    }
    if let Some(a) = primitive.indices()
        && (a.dimensions() != Dimensions::Scalar
            || a.normalized()
            || !matches!(a.data_type(), DataType::U8 | DataType::U16 | DataType::U32)
            || a.view().is_some_and(|v| v.stride().is_some()))
    {
        return Err("invalid index accessor".into());
    }
    Ok(())
}

#[cfg(test)]
pub fn fixture() -> serde_json::Value {
    use base64::{Engine, engine::general_purpose::STANDARD};
    let mut bytes: Vec<u8> = [-1.0f32, -1.0, 0.0, 1.0, -1.0, 0.0, 0.0, 1.0, 0.0]
        .into_iter()
        .flat_map(f32::to_le_bytes)
        .collect();
    bytes.extend([0, 1, 2]);
    serde_json::json!({
        "asset":{"version":"2.0"},
        "buffers":[{"uri":format!("data:application/octet-stream;base64,{}", STANDARD.encode(&bytes)),"byteLength":39}],
        "bufferViews":[{"buffer":0,"byteLength":36},{"buffer":0,"byteOffset":36,"byteLength":3}],
        "accessors":[
            {"bufferView":0,"componentType":5126,"count":3,"type":"VEC3","min":[-1,-1,0],"max":[1,1,0]},
            {"bufferView":1,"componentType":5121,"count":3,"type":"SCALAR"}],
        "materials":[{"pbrMetallicRoughness":{"baseColorFactor":[1.0,0.5,0.0,1.0]}}],
        "meshes":[{"primitives":[{"attributes":{"POSITION":0},"indices":1,"material":0}]}],
        "cameras":[{"type":"orthographic","orthographic":{"xmag":1,"ymag":1,"znear":1,"zfar":5}}],
        "nodes":[{"children":[1],"translation":[0,0,-2]},{"mesh":0},{"camera":0}],
        "scenes":[{"nodes":[0,2]}], "scene":0
    })
}

#[cfg(test)]
pub fn fixture_with_node(node: serde_json::Value) -> serde_json::Value {
    let mut data = fixture();
    let nodes = data["nodes"].as_array_mut().unwrap();
    let index = nodes.len();
    nodes.push(node);
    data["scenes"][0]["nodes"]
        .as_array_mut()
        .unwrap()
        .push(index.into());
    data
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::scene::Scene;
    use serde_json::{Value, json};

    fn load(v: Value) -> Result<Scene, String> {
        Scene::load(v.to_string().as_bytes(), |_| panic!())
    }

    #[test]
    fn applies_parent_transforms_and_reverses_mirrored_winding() {
        let mut data = fixture();
        data["nodes"][0]["scale"] = json!([-2, 3, 1]);
        data["nodes"][1]["translation"] = json!([1, 0, 0]);
        let scene = load(data).unwrap();
        assert_eq!(scene.geometry.min, Vec3::new(-4.0, -3.0, -2.0));
        assert_eq!(scene.geometry.max, Vec3::new(0.0, 3.0, -2.0));
        assert_eq!(scene.geometry.faces[0].vertices[0].normal, Vec3::Z);
    }

    #[test]
    fn strided_normals_follow_inverse_transpose() {
        let mut data = fixture();
        data["nodes"][0]["scale"] = json!([2, 1, 1]);
        data["buffers"][0] = json!({"uri":"mesh.bin","byteLength":72});
        data["bufferViews"] = json!([{"buffer":0,"byteLength":72,"byteStride":24}]);
        data["accessors"][1] =
            json!({"bufferView":0,"byteOffset":12,"type":"VEC3","componentType":5126,"count":3});
        data["meshes"][0]["primitives"][0] = json!({"attributes":{"POSITION":0,"NORMAL":1}});
        let n = std::f32::consts::FRAC_1_SQRT_2;
        let bytes: Vec<u8> = [
            -1.0, -1.0, 0.0, n, n, 0.0, 1.0, -1.0, 0.0, n, n, 0.0, 0.0, 1.0, 0.0, n, n, 0.0,
        ]
        .into_iter()
        .flat_map(f32::to_le_bytes)
        .collect();
        let scene = Scene::load(data.to_string().as_bytes(), |_| Ok(bytes.clone())).unwrap();
        let expected = Vec3::new(1.0, 2.0, 0.0).normalize();
        for v in scene.geometry.faces[0].vertices {
            assert!((v.normal - expected).length() < 1e-5);
        }
    }

    #[test]
    fn rejects_invalid_indices_topologies_and_attributes() {
        let mut data = fixture();
        data["buffers"][0]["uri"] = json!("positions.bin");
        let mut bytes = vec![0; 39];
        bytes[38] = 3;
        assert!(Scene::load(data.to_string().as_bytes(), |_| Ok(bytes.clone())).is_err());
        bytes[38] = 2;
        bytes[..4].copy_from_slice(&f32::NAN.to_le_bytes());
        assert!(Scene::load(data.to_string().as_bytes(), |_| Ok(bytes.clone())).is_err());
        let mut data = fixture();
        data["meshes"][0]["primitives"][0]["mode"] = json!(1);
        assert!(load(data).is_err());
        let mut data = fixture();
        data["accessors"][1]["componentType"] = json!(5120);
        assert!(load(data).is_err());
    }

    #[test]
    fn mask_cutout_and_blend_are_explicit() {
        let mut data = fixture();
        data["materials"][0]["alphaMode"] = json!("MASK");
        data["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"][3] = json!(0.25);
        assert!(
            !load(data.clone()).unwrap().geometry.faces[0]
                .surface
                .visible
        );
        data["materials"][0]["alphaMode"] = json!("BLEND");
        assert!(load(data).is_err());
    }
}
