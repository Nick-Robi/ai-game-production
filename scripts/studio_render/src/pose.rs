use glam::{Mat4, Quat, Vec3, Vec4};
use gltf::Document;
use std::ops::Range;

#[derive(Clone)]
pub struct Pose {
    pub translation: Vec3,
    pub rotation: Quat,
    pub scale: Vec3,
    pub weights: Vec<f32>,
}

impl Pose {
    pub fn rest(doc: &Document) -> Result<Vec<Self>, String> {
        let mut poses = Vec::with_capacity(doc.nodes().len());
        for node in doc.nodes() {
            let raw = &doc.as_json().nodes[node.index()];
            let rotation = Quat::from_array(raw.rotation.unwrap_or_default().0);
            if raw.matrix.is_some()
                && (raw.rotation.is_some() || raw.translation.is_some() || raw.scale.is_some())
                || (rotation.length_squared() - 1.0).abs() > 0.001
            {
                return Err("invalid node transform".into());
            }
            let mesh = node.mesh();
            let count = mesh
                .as_ref()
                .and_then(|m| m.primitives().next())
                .map_or(0, |p| p.morph_targets().len());
            let weights = node
                .weights()
                .or_else(|| mesh.as_ref().and_then(|m| m.weights()));
            if weights.is_some_and(|w| w.is_empty() || w.len() != count)
                || mesh.is_none() && node.skin().is_some()
            {
                return Err("invalid node skin or morph weights".into());
            }
            poses.push(Self {
                translation: raw.translation.map_or(Vec3::ZERO, Vec3::from_array),
                rotation: rotation.normalize(),
                scale: raw.scale.map_or(Vec3::ONE, Vec3::from_array),
                weights: weights.map_or_else(|| vec![0.0; count], <[f32]>::to_vec),
            });
        }
        Ok(poses)
    }
}

pub struct Hierarchy {
    pub active: Vec<bool>,
    parents: Vec<Option<usize>>,
    order: Vec<usize>,
    roots: Vec<usize>,
    subtrees: Vec<Range<usize>>,
}

impl Hierarchy {
    pub fn load(doc: &Document) -> Result<Self, String> {
        let count = doc.nodes().len();
        let mut parents = vec![None; count];
        for node in doc.nodes() {
            for next in node.children() {
                if parents[next.index()].replace(node.index()).is_some() {
                    return Err("node reused or has multiple parents".into());
                }
            }
        }
        let mut active = vec![false; count];
        if let Some(scene) = doc.default_scene().or_else(|| doc.scenes().next()) {
            for root in scene.nodes() {
                if parents[root.index()].is_some()
                    || std::mem::replace(&mut active[root.index()], true)
                {
                    return Err("invalid scene roots".into());
                }
            }
        } else {
            active.fill(true);
        }
        let mut roots = vec![0; count];
        let mut order = Vec::with_capacity(count);
        let mut subtrees = vec![0..0; count];
        let mut stack: Vec<_> = doc
            .nodes()
            .filter(|n| parents[n.index()].is_none())
            .collect();
        while let Some(node) = stack.pop() {
            let i = node.index();
            roots[i] = match parents[i] {
                Some(parent) => {
                    active[i] = active[parent];
                    roots[parent]
                }
                None => i,
            };
            subtrees[i] = order.len()..order.len() + 1;
            order.push(i);
            stack.extend(node.children());
        }
        if order.len() != count {
            return Err("cycle in node graph".into());
        }
        for &i in order.iter().rev() {
            if let Some(parent) = parents[i] {
                subtrees[parent].end = subtrees[parent].end.max(subtrees[i].end);
            }
        }
        Ok(Self {
            active,
            parents,
            order,
            roots,
            subtrees,
        })
    }

    pub fn joint_tree(&self, skeleton: Option<usize>, joints: &[usize]) -> bool {
        let root = skeleton.unwrap_or(self.roots[joints[0]]);
        joints
            .iter()
            .all(|&i| self.subtrees[root].contains(&self.subtrees[i].start))
    }

    pub fn worlds(&self, doc: &Document, poses: &[Pose]) -> Result<Vec<Mat4>, String> {
        let mut worlds = vec![Mat4::IDENTITY; self.order.len()];
        for &i in &self.order {
            let pose = &poses[i];
            let local = match &doc.as_json().nodes[i].matrix {
                Some(m) => Mat4::from_cols_array(m),
                None => Mat4::from_scale_rotation_translation(
                    pose.scale,
                    pose.rotation,
                    pose.translation,
                ),
            };
            let world = self.parents[i].map_or(local, |parent| worlds[parent] * local);
            check_matrix(world)?;
            worlds[i] = world;
        }
        Ok(worlds)
    }
}

pub fn check_matrix(matrix: Mat4) -> Result<(), String> {
    if matrix.row(3) != Vec4::W
        || !matrix.is_finite()
        || !matrix.inverse().is_finite()
        || matrix.to_cols_array().iter().any(|x| x.abs() > 1e9)
    {
        return Err("singular or invalid transform".into());
    }
    Ok(())
}

#[cfg(test)]
pub mod fixtures {
    use super::*;
    use crate::scene::Scene;
    use serde_json::{Value, json};

    pub struct Rig {
        pub doc: Value,
        pub bytes: Vec<u8>,
    }

    impl Rig {
        pub fn new() -> Self {
            let mut doc = crate::geometry::fixture();
            doc["buffers"]
                .as_array_mut()
                .unwrap()
                .push(json!({"uri":"rig.bin"}));
            Self { doc, bytes: vec![] }
        }

        pub fn attribute(
            &mut self,
            data: &[u8],
            shape: &str,
            component: u32,
            count: usize,
        ) -> usize {
            let start = self.bytes.len().next_multiple_of(4);
            self.bytes.resize(start, 0);
            self.bytes.extend_from_slice(data);
            self.doc["buffers"][1]["byteLength"] = json!(self.bytes.len());
            let views = self.doc["bufferViews"].as_array_mut().unwrap();
            let id = views.len();
            views.push(json!({"buffer":1,"byteOffset":start,"byteLength":data.len()}));
            self.doc["accessors"].as_array_mut().unwrap().push(
                json!({"bufferView":id,"type":shape,"componentType":component,"count":count}),
            );
            id
        }

        pub fn floats<const N: usize>(&mut self, rows: &[[f32; N]], shape: &str) -> usize {
            let data: Vec<_> = rows
                .as_flattened()
                .iter()
                .flat_map(|f| f.to_le_bytes())
                .collect();
            self.attribute(&data, shape, 5126, rows.len())
        }

        pub fn skinned() -> Self {
            let mut rig = Self::new();
            rig.doc["nodes"] = json!([
                {"children":[1,3,4],"translation":[1,0,-2]},
                {"mesh":0,"skin":0,"translation":[10,0,0]},
                {"camera":0},
                {"translation":[2,0,0],"scale":[2,1,1]},
                {"translation":[0,4,0]}
            ]);
            let joints = rig.attribute(&[0, 1, 0, 0].repeat(3), "VEC4", 5121, 3);
            let weights = rig.floats(&[[0.25, 0.75, 0.0, 0.0]; 3], "VEC4");
            let bind = rig.floats(
                &[
                    Mat4::from_translation(-Vec3::X).to_cols_array(),
                    Mat4::from_translation(-2.0 * Vec3::Y).to_cols_array(),
                ],
                "MAT4",
            );
            rig.doc["skins"] = json!([{"joints":[3,4],"skeleton":0,"inverseBindMatrices":bind}]);
            rig.doc["meshes"][0]["primitives"][0]["attributes"] =
                json!({"POSITION":0,"JOINTS_0":joints,"WEIGHTS_0":weights});
            rig
        }

        pub fn animate<const N: usize>(&mut self, node: usize, path: &str, values: &[[f32; N]; 2]) {
            let input = self.floats(&[[0.0], [1.0]], "SCALAR");
            self.doc["accessors"][input]["min"] = json!([0]);
            self.doc["accessors"][input]["max"] = json!([1]);
            let output = self.floats(values, if N == 1 { "SCALAR" } else { "VEC3" });
            self.doc["animations"] = json!([{
                "samplers":[{"input":input,"output":output}],
                "channels":[{"sampler":0,"target":{"node":node,"path":path}}]
            }]);
        }

        pub fn load(&self) -> Result<Scene, String> {
            Scene::load(self.doc.to_string().as_bytes(), |name| {
                assert_eq!(name, "rig.bin");
                Ok(self.bytes.clone())
            })
        }
    }
}

#[cfg(test)]
mod tests {
    use super::fixtures::Rig;
    use crate::commands::{Shading, View};
    use crate::{raster, scene::Scene};
    use serde_json::json;
    use std::cell::Cell;

    #[test]
    fn resident_samples_restore_rest_and_preserve_auto_camera() {
        let mut rig = Rig::new();
        rig.doc["nodes"][2] = json!({});
        rig.animate(1, "translation", &[[0.0, 0.0, 0.0], [4.0, 0.0, 0.0]]);
        let loaded = Cell::new(false);
        let rest = Scene::load(rig.doc.to_string().as_bytes(), |_| {
            assert!(!loaded.replace(true));
            Ok(rig.bytes.clone())
        })
        .unwrap();
        assert!(loaded.get());
        let base = rest.inspect();
        assert_eq!(base["auto_camera"], true);
        let sampled = rest.sample(0, 0.5).unwrap();
        assert_eq!(sampled.geometry.min.x, 1.0);
        assert_eq!(
            sampled.view_projection(0, 1.0, 45.0).unwrap(),
            rest.view_projection(0, 1.0, 45.0).unwrap()
        );
        assert!(rest.sample(1, 0.0).is_err());
        for time in [f32::NAN, f32::INFINITY, -1.0] {
            assert!(rest.sample(0, time).is_err());
        }
        assert_eq!(rest.inspect(), base);
        assert_eq!(sampled.sample(0, 0.0).unwrap().inspect(), base);
    }

    #[test]
    fn camera_and_lights_use_sampled_world_transforms() {
        let mut rig = Rig::new();
        rig.animate(2, "translation", &[[0.0, 0.0, 0.0], [2.0, 0.0, 0.0]]);
        let rest = rig.load().unwrap();
        let moved = rest.sample(0, 0.5).unwrap();
        assert_ne!(
            rest.view_projection(0, 1.0, 0.0).unwrap(),
            moved.view_projection(0, 1.0, 0.0).unwrap()
        );
        rig.doc["nodes"][2] = json!({"extensions":{"KHR_lights_punctual":{"light":0}}});
        rig.doc["extensionsUsed"] = json!(["KHR_lights_punctual"]);
        rig.doc["extensions"] =
            json!({"KHR_lights_punctual":{"lights":[{"type":"point","intensity":4}]}});
        let rest = rig.load().unwrap();
        let moved = rest.sample(0, 1.0).unwrap();
        let mut view = View {
            width: 32,
            height: 32,
            ..Default::default()
        };
        assert_eq!(
            raster::render(&rest, &view).unwrap().png,
            raster::render(&moved, &view).unwrap().png
        );
        view.shading = Shading::Lit;
        assert_ne!(
            raster::render(&rest, &view).unwrap().png,
            raster::render(&moved, &view).unwrap().png
        );
    }
}
