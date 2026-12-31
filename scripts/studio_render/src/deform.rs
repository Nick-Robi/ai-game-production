use crate::geometry::Vertex;
use crate::material::Maps;
use crate::skin::Influence;
use glam::{Mat3, Mat4, Vec2, Vec3, Vec4};
use gltf::accessor::{DataType, Dimensions, Iter};
use gltf::{Accessor, Primitive, Semantic};
use serde_json::Value;

pub fn check_target_keys(doc: &Value) -> Result<(), String> {
    fn array(value: &Value) -> &[Value] {
        value.as_array().map_or(&[], Vec::as_slice)
    }
    for mesh in array(&doc["meshes"]) {
        for primitive in array(&mesh["primitives"]) {
            for target in array(&primitive["targets"]) {
                let fields = target.as_object().ok_or("invalid morph target")?;
                if fields.is_empty()
                    || fields.iter().any(|(key, id)| {
                        !matches!(key.as_str(), "POSITION" | "NORMAL") || !id.is_u64()
                    })
                {
                    return Err("unsupported morph target attribute".into());
                }
            }
        }
    }
    Ok(())
}

struct Target {
    positions: Vec<Vec3>,
    normals: Vec<Vec3>,
}

pub struct Shape {
    positions: Vec<Vec3>,
    normals: Vec<Vec3>,
    targets: Vec<Target>,
    influences: Vec<Influence>,
    pub uv: Vec<Vec2>,
    tangents: Vec<Vec4>,
}

fn vectors(
    attribute: Option<Accessor>,
    count: usize,
    buffers: &[Vec<u8>],
) -> Result<Vec<Vec3>, String> {
    let Some(a) = attribute else {
        return Ok(Vec::new());
    };
    if a.count() != count
        || a.data_type() != DataType::F32
        || a.dimensions() != Dimensions::Vec3
        || a.normalized()
    {
        return Err("invalid vertex vector accessor".into());
    }
    let values = Iter::<[f32; 3]>::new(a, |b| buffers.get(b.index()).map(Vec::as_slice))
        .ok_or("missing vertex vectors")?;
    Ok(values.map(Vec3::from_array).collect())
}

impl Shape {
    pub fn read(
        primitive: &Primitive,
        count: usize,
        buffers: &[Vec<u8>],
        maps: Option<&Maps>,
    ) -> Result<Self, String> {
        let positions = vectors(primitive.get(&Semantic::Positions), count, buffers)?;
        let normals = vectors(primitive.get(&Semantic::Normals), count, buffers)?;
        if positions.len() != count || normals.iter().any(|n| n.try_normalize().is_none()) {
            return Err("invalid positions or normals".into());
        }
        let mut targets = Vec::new();
        for target in primitive.morph_targets() {
            if target.tangents().is_some()
                || target.normals().is_some() && normals.is_empty()
                || target.positions().is_none() && target.normals().is_none()
            {
                return Err("unsupported morph target attributes".into());
            }
            targets.push(Target {
                positions: vectors(target.positions(), count, buffers)?,
                normals: vectors(target.normals(), count, buffers)?,
            });
        }
        let reader = primitive.reader(|b| buffers.get(b.index()).map(Vec::as_slice));
        let mut uv = Vec::new();
        let mut tangents = Vec::new();
        if let Some(maps) = maps
            && maps.requires_uv()
        {
            uv = reader
                .read_tex_coords(0)
                .ok_or("missing TEXCOORD_0")?
                .into_f32()
                .map(Vec2::from)
                .collect();
            if uv.len() != count || uv.iter().any(|v| v.abs().max_element() > 1e8) {
                return Err("invalid texture coordinates".into());
            }
            if maps.has_normal() && primitive.get(&Semantic::Tangents).is_some() {
                tangents = reader
                    .read_tangents()
                    .ok_or("missing tangents")?
                    .map(Vec4::from)
                    .collect();
                if tangents.len() != count
                    || tangents
                        .iter()
                        .any(|t| t.w.abs() != 1.0 || t.truncate().try_normalize().is_none())
                {
                    return Err("invalid tangent".into());
                }
            }
        }
        let influences = Influence::read(primitive, buffers)?;
        Ok(Self {
            positions,
            normals,
            targets,
            influences,
            uv,
            tangents,
        })
    }

    pub fn has_normals(&self) -> bool {
        !self.normals.is_empty()
    }

    pub fn accepts_skin(&self, count: usize) -> bool {
        self.influences.iter().all(|v| v.valid_for(count))
    }

    pub fn vertices(
        &self,
        world: Mat4,
        weights: &[f32],
        palette: Option<&[Mat4]>,
    ) -> Result<(Vec<Vertex>, Vec<Vec4>), String> {
        if weights.len() != self.targets.len() || weights.iter().any(|w| !w.is_finite()) {
            return Err("invalid morph weights".into());
        }
        let normal_matrix = Mat3::from_mat4(world).inverse().transpose();
        let mut vertices = Vec::with_capacity(self.positions.len());
        let mut tangents = Vec::with_capacity(self.tangents.len());
        for (i, &base) in self.positions.iter().enumerate() {
            let mut position = base;
            let mut normal = self.normals.get(i).copied().unwrap_or_default();
            for (target, &weight) in self.targets.iter().zip(weights) {
                if let Some(&delta) = target.positions.get(i) {
                    position += delta * weight;
                }
                if let Some(&delta) = target.normals.get(i) {
                    normal += delta * weight;
                }
            }
            let transform = match palette {
                Some(matrices) => self.influences[i].blend(matrices)?,
                None => world,
            };
            let world = transform.transform_point3(position);
            if !world.is_finite() || world.abs().max_element() > 1e8 {
                return Err("invalid vertex position".into());
            }
            if self.has_normals() {
                let matrix = if palette.is_some() {
                    Mat3::from_mat4(transform).inverse().transpose()
                } else {
                    normal_matrix
                };
                normal = (matrix * normal).try_normalize().ok_or("invalid normal")?;
            }
            if let Some(t) = self.tangents.get(i) {
                let axis = transform
                    .transform_vector3(t.truncate())
                    .try_normalize()
                    .ok_or("invalid transformed tangent")?;
                tangents.push(axis.extend(t.w * transform.determinant().signum()));
            }
            vertices.push(Vertex { world, normal });
        }
        Ok((vertices, tangents))
    }
}

#[cfg(test)]
mod tests {
    use crate::pose::fixtures::Rig;
    use crate::source::Asset;
    use glam::Vec3;
    use serde_json::json;

    #[test]
    fn morph_blend() {
        let mut rig = Rig::skinned();
        let delta = rig.floats(&[[2.0, 0.0, 0.0]; 3], "VEC3");
        let normals = rig.floats(&[[0.0, 1.0, 0.0]; 3], "VEC3");
        let prim = &mut rig.doc["meshes"][0]["primitives"][0];
        prim["attributes"]["NORMAL"] = json!(normals);
        prim["targets"] = json!([{"POSITION":delta,"NORMAL":delta}]);
        rig.doc["meshes"][0]["weights"] = json!([0.25]);
        rig.doc["nodes"][1]["weights"] = json!([0.5]);
        rig.animate(1, "weights", &[[0.0], [1.0]]);
        let rest = rig.load().unwrap();
        assert_eq!(rest.inspect()["morph_targets"], 1);
        assert_eq!(rest.geometry.min, Vec3::new(1.0, 0.5, -2.0));
        let expected = Vec3::new(0.8, 1.0, 0.0).normalize();
        for vertex in rest.geometry.faces[0].vertices {
            assert!((vertex.normal - expected).length() < 1e-6);
        }
        assert_eq!(rest.sample(0, 0.0).unwrap().geometry.min.x, -0.25);
        assert_eq!(rest.sample(0, 0.75).unwrap().geometry.min.x, 1.625);
        assert_eq!(rest.geometry.min.x, 1.0);
        rig.doc["nodes"][1]
            .as_object_mut()
            .unwrap()
            .remove("weights");
        assert_eq!(rig.load().unwrap().geometry.min.x, 0.375);
        rig.doc["meshes"][0]
            .as_object_mut()
            .unwrap()
            .remove("weights");
        assert_eq!(rig.load().unwrap().geometry.min.x, -0.25);
    }

    #[test]
    fn dense_positions_only_and_multiple_targets() {
        let mut rig = Rig::new();
        let a = rig.floats(&[[1.0, 0.0, 0.0]; 3], "VEC3");
        let b = rig.floats(&[[0.0, 2.0, 0.0]; 3], "VEC3");
        rig.doc["meshes"][0]["primitives"][0]["targets"] = json!([{"POSITION":a},{"POSITION":b}]);
        rig.doc["nodes"][1]["weights"] = json!([-1.0, 0.5]);
        let scene = rig.load().unwrap();
        assert_eq!(scene.geometry.min, Vec3::new(-2.0, 0.0, -2.0));
        assert_eq!(scene.geometry.faces[0].vertices[0].normal, Vec3::Z);
        assert_eq!(scene.inspect()["morph_targets"], 2);
    }

    #[test]
    fn rejects_unknown_target_keys_alongside_positions() {
        let mut rig = Rig::new();
        let delta = rig.floats(&[[0.5, 0.0, 0.0]; 3], "VEC3");
        rig.doc["meshes"][0]["primitives"][0]["targets"] = json!([{"POSITION":delta}]);
        assert!(rig.load().is_ok());
        rig.doc["meshes"][0]["primitives"][0]["targets"][0]["COLOR_0"] = json!(delta);
        assert!(matches!(rig.load(),Err(e) if e.contains("unsupported morph target attribute")));
    }

    #[test]
    fn rejects_broken_targets_and_weights() {
        let mut rig = Rig::new();
        let a = rig.floats(&[[1.0, 0.0, 0.0]; 3], "VEC3");
        let short = rig.floats(&[[0.0, 1.0, 0.0]; 2], "VEC3");
        let prim = "/meshes/0/primitives/0/targets";
        rig.doc["meshes"][0]["primitives"][0]["targets"] = json!([{"POSITION":a}]);
        for targets in [
            json!([]),
            json!([{}]),
            json!([{"POSITION":1}]),
            json!([{"POSITION":99}]),
            json!([{"POSITION":short}]),
            json!([{"NORMAL":a}]),
            json!([{"TANGENT":a}]),
        ] {
            *rig.doc.pointer_mut(prim).unwrap() = targets;
            assert!(rig.load().is_err());
        }
        *rig.doc.pointer_mut(prim).unwrap() = json!([{"POSITION":a}]);
        rig.doc["nodes"][1]["weights"] = json!([0.5, 0.5]);
        assert!(rig.load().is_err());
        rig.doc["nodes"][1]["weights"] = json!([0.5]);
        rig.doc["meshes"][0]["weights"] = json!([0, 1]);
        assert!(rig.load().is_err());
        rig.doc["meshes"][0]["weights"] = json!([0]);
        assert!(rig.load().is_ok());
        rig.doc["meshes"][0]["primitives"]
            .as_array_mut()
            .unwrap()
            .push(json!({"attributes":{"POSITION":0}}));
        assert!(rig.load().is_err());
    }

    #[test]
    fn charges_reused_morph_accessors_and_mesh_instances_before_decode() {
        let mut data = crate::geometry::fixture();
        data["buffers"][0] = json!({"uri":"mesh.bin","byteLength":120000});
        data["bufferViews"][0]["byteLength"] = json!(120000);
        data["accessors"][0]["count"] = json!(10000);
        for (n, instances) in [(201, 1), (101, 2), (100, 2)] {
            data["nodes"] = json!(vec![json!({"mesh":0}); instances]);
            data["scenes"][0]["nodes"] = json!([0]);
            data["meshes"][0]["primitives"][0]["targets"] = json!(vec![json!({"POSITION":0}); n]);
            let allowed = n * instances <= 200;
            let result = Asset::parse(data.to_string().as_bytes(), |_| {
                assert!(allowed);
                Ok(vec![0; 120000])
            });
            assert_eq!(result.is_ok(), allowed);
        }
    }
}
