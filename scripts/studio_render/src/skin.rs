use crate::pose::{Hierarchy, check_matrix};
use crate::source::Asset;
use glam::Mat4;
use gltf::accessor::{DataType, Dimensions};
use gltf::{Primitive, Semantic};
use std::collections::HashSet;

pub struct Skin {
    joints: Vec<usize>,
    inverse_bind: Vec<Mat4>,
}

impl Skin {
    pub fn load(asset: &Asset, graph: &Hierarchy) -> Result<Vec<Self>, String> {
        let mut skins = Vec::new();
        for skin in asset.doc.skins() {
            let joints: Vec<_> = skin.joints().map(|n| n.index()).collect();
            let skeleton = skin.skeleton().map(|n| n.index());
            if joints.is_empty()
                || joints.iter().collect::<HashSet<_>>().len() != joints.len()
                || !graph.joint_tree(skeleton, &joints)
            {
                return Err("invalid skin joint tree".into());
            }
            let inverse_bind = if let Some(a) = skin.inverse_bind_matrices() {
                if a.data_type() != DataType::F32
                    || a.dimensions() != Dimensions::Mat4
                    || a.normalized()
                    || a.count() != joints.len()
                    || a.view().is_some_and(|v| v.stride().is_some())
                {
                    return Err("invalid inverse bind accessor".into());
                }
                let reader = skin.reader(|b| asset.buffers.get(b.index()).map(Vec::as_slice));
                let mut matrices = Vec::with_capacity(joints.len());
                for value in reader
                    .read_inverse_bind_matrices()
                    .ok_or("missing inverse bind data")?
                {
                    let matrix = Mat4::from_cols_array_2d(&value);
                    check_matrix(matrix)?;
                    matrices.push(matrix);
                }
                matrices
            } else {
                vec![Mat4::IDENTITY; joints.len()]
            };
            skins.push(Self {
                joints,
                inverse_bind,
            });
        }
        for node in asset.doc.nodes().filter(|n| graph.active[n.index()]) {
            if let Some(skin) = node.skin()
                && !graph.active[skins[skin.index()].joints[0]]
            {
                return Err("skin joint outside active scene".into());
            }
        }
        Ok(skins)
    }

    pub fn palette(&self, worlds: &[Mat4]) -> Vec<Mat4> {
        self.joints
            .iter()
            .zip(&self.inverse_bind)
            .map(|(&node, &inverse_bind)| worlds[node] * inverse_bind)
            .collect()
    }
}

pub struct Influence {
    joints: [u16; 4],
    weights: [f32; 4],
}

impl Influence {
    pub fn valid_for(&self, count: usize) -> bool {
        self.joints.iter().all(|&joint| usize::from(joint) < count)
    }

    pub fn read(primitive: &Primitive, buffers: &[Vec<u8>]) -> Result<Vec<Self>, String> {
        let joints = primitive.get(&Semantic::Joints(0));
        let weights = primitive.get(&Semantic::Weights(0));
        if joints.is_none() && weights.is_none() {
            return Ok(Vec::new());
        }
        let reader = primitive.reader(|b| buffers.get(b.index()).map(Vec::as_slice));
        let indices = reader.read_joints(0).ok_or("missing JOINTS_0")?.into_u16();
        let values = reader
            .read_weights(0)
            .ok_or("missing WEIGHTS_0")?
            .into_f32();
        indices
            .zip(values)
            .map(|(joints, mut weights)| {
                let total: f32 = weights.iter().sum();
                if weights.iter().any(|w| !(0.0..=1.0).contains(w)) || (total - 1.0).abs() > 0.002 {
                    return Err("invalid skin weights".into());
                }
                for i in 0..4 {
                    if weights[i] > 0.0
                        && (0..i).any(|j| weights[j] > 0.0 && joints[i] == joints[j])
                    {
                        return Err("duplicate skin influence".into());
                    }
                    weights[i] /= total;
                }
                Ok(Self { joints, weights })
            })
            .collect()
    }

    pub fn blend(&self, palette: &[Mat4]) -> Result<Mat4, String> {
        let mut matrix = Mat4::ZERO;
        for (&joint, &weight) in self.joints.iter().zip(&self.weights) {
            let transform = palette
                .get(joint as usize)
                .ok_or("joint index out of range")?;
            matrix += *transform * weight;
        }
        Ok(matrix)
    }
}

#[cfg(test)]
mod tests {
    use crate::pose::fixtures::Rig;
    use glam::Vec3;
    use serde_json::json;

    #[test]
    fn skin_non_origin() {
        let mut rig = Rig::skinned();
        rig.animate(4, "translation", &[[0.0, 4.0, 0.0], [0.0, 8.0, 0.0]]);
        let rest = rig.load().unwrap();
        assert_eq!(rest.inspect()["skins"], 1);
        assert_eq!(rest.inspect()["joints"], 2);
        let first = rest.inspect_mesh(1).unwrap();
        assert_eq!(
            first["positions"],
            json!([[-0.25, 0.5, -2.0], [2.25, 0.5, -2.0], [1.0, 2.5, -2.0]])
        );
        let sample = rest.sample(0, 0.5).unwrap();
        assert_eq!(sample.geometry.min, Vec3::new(-0.25, 2.0, -2.0));
        assert_eq!(sample.geometry.max, Vec3::new(2.25, 4.0, -2.0));
        assert_eq!(rest.inspect_mesh(1).unwrap(), first);
        rig.doc["skins"][0]
            .as_object_mut()
            .unwrap()
            .remove("inverseBindMatrices");
        let identity = rig.load().unwrap();
        assert_eq!(identity.geometry.min, Vec3::new(0.25, 2.0, -2.0));
    }

    #[test]
    fn normalized_integer_influences() {
        for component in [5121, 5123] {
            let mut rig = Rig::skinned();
            let width = if component == 5121 { 1 } else { 2 };
            let joints = rig.attribute(&vec![0; 12 * width], "VEC4", component, 3);
            let mut weights = vec![0; 4 * width];
            weights[..width].fill(255);
            let values = rig.attribute(&weights.repeat(3), "VEC4", component, 3);
            let attrs = &mut rig.doc["meshes"][0]["primitives"][0]["attributes"];
            attrs["JOINTS_0"] = json!(joints);
            attrs["WEIGHTS_0"] = json!(values);
            assert!(rig.load().is_err());
            rig.doc["accessors"][values]["normalized"] = json!(true);
            assert_eq!(
                rig.load().unwrap().geometry.min,
                Vec3::new(-1.0, -1.0, -2.0)
            );
            rig.doc["accessors"][joints]["normalized"] = json!(true);
            assert!(rig.load().is_err());
        }
    }

    #[test]
    fn rejects_skin_shape_and_tree_errors() {
        for (path, bad) in [
            ("/skins/0/joints", json!([])),
            ("/skins/0/joints", json!([3, 3])),
            ("/skins/0/joints", json!([3, 99])),
            ("/skins/0/skeleton", json!(3)),
            ("/skins/0/skeleton", json!(99)),
            ("/skins/0/inverseBindMatrices", json!(99)),
            ("/accessors/2/type", json!("VEC3")),
            ("/accessors/2/count", json!(2)),
            ("/accessors/3/type", json!("SCALAR")),
            ("/accessors/3/componentType", json!(5122)),
            ("/accessors/4/type", json!("VEC4")),
            ("/accessors/4/count", json!(1)),
            ("/accessors/4/componentType", json!(5125)),
            ("/nodes/1/skin", json!(null)),
            ("/nodes/1/mesh", json!(null)),
            (
                "/meshes/0/primitives/0/attributes",
                json!({"POSITION":0,"JOINTS_0":2}),
            ),
            (
                "/meshes/0/primitives/0/attributes",
                json!({"POSITION":0,"WEIGHTS_0":3}),
            ),
            (
                "/meshes/0/primitives/0/attributes",
                json!({"POSITION":0,"JOINTS_1":2,"WEIGHTS_1":3}),
            ),
        ] {
            let mut rig = Rig::skinned();
            *rig.doc.pointer_mut(path).unwrap() = bad;
            assert!(rig.load().is_err(), "{path}");
        }
        let mut rig = Rig::skinned();
        rig.doc["nodes"][0]["children"] = json!([1]);
        rig.doc["nodes"][3]["children"] = json!([4]);
        rig.doc["skins"][0]["skeleton"] = json!(3);
        assert!(matches!(rig.load(),Err(e) if e.contains("outside active scene")));
        rig.doc["scenes"][0]["nodes"] = json!([0, 2, 3]);
        assert!(rig.load().is_ok());
    }

    #[test]
    fn rejects_invalid_joint_indices_weights_and_inverse_bind_values() {
        for (offset, value) in [(0, 2), (1, 0), (2, 2)] {
            let mut rig = Rig::skinned();
            rig.bytes[offset] = value;
            assert!(rig.load().is_err());
        }
        for weight in [0.0f32, -0.25, 0.3, 1.5, f32::NAN] {
            let mut rig = Rig::skinned();
            rig.bytes[12..16].copy_from_slice(&weight.to_le_bytes());
            assert!(rig.load().is_err());
        }
        let mut rig = Rig::skinned();
        rig.bytes[60..64].fill(0);
        assert!(rig.load().is_err());
    }

    #[test]
    fn validates_indices_in_inactive_skin_instances() {
        let mut rig = Rig::skinned();
        rig.doc["scenes"] = json!([{"nodes":[5]},{"nodes":[0,2]}]);
        rig.doc["nodes"]
            .as_array_mut()
            .unwrap()
            .push(json!({"mesh":1}));
        rig.doc["meshes"]
            .as_array_mut()
            .unwrap()
            .push(json!({"primitives":[{"attributes":{"POSITION":0}}]}));
        assert_eq!(rig.load().unwrap().inspect()["mesh_nodes"], json!([5]));
        rig.bytes[0] = 2;
        assert!(matches!(rig.load(),Err(e) if e.contains("joint index out of range")));
    }
}
