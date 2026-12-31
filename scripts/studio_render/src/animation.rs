use crate::{channels::Track, pose::Pose, source::Asset};
use gltf::json::validation::Checked;
use serde_json::{Value, json};
use std::collections::HashSet;

const MAX_COMPONENTS: usize = 4 * 1024 * 1024;

pub struct Clips(Vec<Clip>);

struct Clip {
    start: f32,
    end: f32,
    tracks: Vec<Track>,
}

impl Clips {
    pub fn load(asset: &Asset) -> Result<Self, String> {
        let root = asset.doc.as_json();
        let mut remaining = MAX_COMPONENTS;
        let mut clips = Vec::new();
        for (animation, raw) in asset.doc.animations().zip(&root.animations) {
            if raw.channels.is_empty() {
                return Err("empty animation".into());
            }
            let mut clip = Clip {
                start: f32::INFINITY,
                end: 0.0,
                tracks: Vec::with_capacity(raw.channels.len()),
            };
            let mut used = vec![false; raw.samplers.len()];
            let mut targets = HashSet::new();
            for (channel, entry) in animation.channels().zip(&raw.channels) {
                let node = entry.target.node.value();
                let Checked::Valid(path) = entry.target.path else {
                    return Err("unsupported animation property".into());
                };
                if root.nodes.get(node).is_none_or(|n| n.matrix.is_some())
                    || !targets.insert((node, path as u8))
                {
                    return Err("invalid or duplicate animation target".into());
                }
                *used
                    .get_mut(entry.sampler.value())
                    .ok_or("invalid animation sampler")? = true;
                let track = Track::read(channel, asset, &mut remaining)?;
                let (start, end) = track.range();
                clip.start = clip.start.min(start);
                clip.end = clip.end.max(end);
                clip.tracks.push(track);
            }
            if used.contains(&false) {
                return Err("unused animation sampler unsupported".into());
            }
            clips.push(clip);
        }
        Ok(Self(clips))
    }

    pub fn inspect(&self) -> Value {
        self.0.iter().enumerate().map(|(index, clip)| {
            json!({"index":index, "start":clip.start, "end":clip.end, "channels":clip.tracks.len()})
        }).collect()
    }

    pub fn apply(&self, animation: usize, time: f32, nodes: &mut [Pose]) -> Result<(), String> {
        if !time.is_finite() || time < 0.0 {
            return Err("invalid animation time".into());
        }
        let clip = self.0.get(animation).ok_or("animation out of range")?;
        for track in &clip.tracks {
            track.apply(time, nodes)?;
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use glam::{Quat, Vec3};

    struct Motion {
        doc: Value,
        data: Vec<u8>,
    }

    impl Motion {
        fn new() -> Self {
            let mut doc = crate::geometry::fixture();
            doc["animations"] = json!([{"channels":[],"samplers":[]}]);
            doc["buffers"]
                .as_array_mut()
                .unwrap()
                .push(json!({"uri":"motion.bin"}));
            Self { doc, data: vec![] }
        }

        fn accessor(&mut self, values: &[f32], shape: &str) -> usize {
            let width = match shape {
                "VEC3" => 3,
                "VEC4" => 4,
                _ => 1,
            };
            let i = self.doc["accessors"].as_array().unwrap().len();
            self.doc["bufferViews"].as_array_mut().unwrap().push(json!({
                "buffer":1,"byteOffset":self.data.len(),"byteLength":values.len()*4
            }));
            self.doc["accessors"].as_array_mut().unwrap().push(json!({
                "bufferView":i,"componentType":5126,"type":shape,"count":values.len()/width,"normalized":false
            }));
            self.data
                .extend(values.iter().flat_map(|v| v.to_le_bytes()));
            self.doc["buffers"][1]["byteLength"] = json!(self.data.len());
            i
        }

        fn channel(&mut self, path: &str, mode: &str, times: &[f32], values: &[f32]) {
            let input = self.accessor(times, "SCALAR");
            self.doc["accessors"][input]["min"] = json!([times[0]]);
            self.doc["accessors"][input]["max"] = json!([times.last()]);
            let shape = match path {
                "rotation" => "VEC4",
                "weights" => {
                    self.doc["meshes"][0]["primitives"][0]["targets"] =
                        json!([{"POSITION":0},{"POSITION":0}]);
                    self.doc["meshes"][0]["weights"] = json!([0.125, 0.25]);
                    "SCALAR"
                }
                _ => "VEC3",
            };
            let output = self.accessor(values, shape);
            let clip = &mut self.doc["animations"][0];
            let i = clip["samplers"].as_array().unwrap().len();
            clip["channels"]
                .as_array_mut()
                .unwrap()
                .push(json!({"sampler":i,"target":{"path":path,"node":1}}));
            clip["samplers"]
                .as_array_mut()
                .unwrap()
                .push(json!({"input":input,"output":output,"interpolation":mode}));
        }

        fn load(&self) -> Result<(Clips, Vec<Pose>), String> {
            let asset = Asset::parse(self.doc.to_string().as_bytes(), |_| Ok(self.data.clone()))?;
            Ok((Clips::load(&asset)?, Pose::rest(&asset.doc)?))
        }
    }

    #[test]
    fn linear_midpoint() {
        let mut m = Motion::new();
        m.channel(
            "translation",
            "LINEAR",
            &[1., 3.],
            &[0., -2., 4., 6., 2., 2.],
        );
        m.channel(
            "scale",
            "STEP",
            &[0., 2., 5.],
            &[1., 1., 1., 3., 3., 3., 4., 4., 4.],
        );
        let (clips, mut nodes) = m.load().unwrap();
        assert_eq!(
            clips.inspect(),
            json!([{"index":0, "start":0.0,"end":5.0,"channels":2}])
        );
        for (time, xyz, scale) in [
            (0., [0., -2., 4.], 1.),
            (2., [3., 0., 3.], 3.),
            (4., [6., 2., 2.], 3.),
            (6., [6., 2., 2.], 4.),
        ] {
            clips.apply(0, time, &mut nodes).unwrap();
            assert_eq!(nodes[1].translation, Vec3::from_array(xyz));
            assert_eq!(nodes[1].scale, Vec3::splat(scale));
        }
        for t in [f32::NAN, f32::INFINITY, -0.1] {
            assert!(clips.apply(0, t, &mut nodes).is_err());
        }
    }

    #[test]
    fn shortest_arc_slerp_and_single_key_hold() {
        let mut m = Motion::new();
        let end = -Quat::from_rotation_z(120f32.to_radians());
        let rotations = [Quat::IDENTITY.to_array(), end.to_array()];
        m.channel("rotation", "LINEAR", &[0., 4.], rotations.as_flattened());
        m.channel("translation", "LINEAR", &[2.], &[1., 2., 3.]);
        let (clips, mut nodes) = m.load().unwrap();
        clips.apply(0, 1., &mut nodes).unwrap();
        let expected = Quat::from_rotation_z(30f32.to_radians());
        assert!(nodes[1].rotation.abs_diff_eq(expected, 1e-5));
        assert_eq!(nodes[1].translation, Vec3::new(1., 2., 3.));
    }

    #[test]
    fn cubic_tangents_scale_with_duration_and_quaternions_normalize() {
        let mut m = Motion::new();
        let values = [[0., 0.], [0., 1.], [1., 2.], [0., 3.], [1., 0.], [0., 0.]];
        m.channel("weights", "CUBICSPLINE", &[1., 3.], values.as_flattened());
        let mut keys = [[0.; 4]; 6];
        keys[1][3] = 1.;
        keys[4][0] = 1.;
        m.channel("rotation", "CUBICSPLINE", &[1., 3.], keys.as_flattened());
        let (clips, mut nodes) = m.load().unwrap();
        assert_eq!(nodes[1].weights, [0.125, 0.25]);
        clips.apply(0, 2., &mut nodes).unwrap();
        assert_eq!(nodes[1].weights, [0.75, 0.25]);
        assert!(
            nodes[1]
                .rotation
                .abs_diff_eq(Quat::from_rotation_x(std::f32::consts::FRAC_PI_2), 1e-6)
        );
        for (time, weights) in [(0., [0., 1.]), (4., [1., 0.])] {
            clips.apply(0, time, &mut nodes).unwrap();
            assert_eq!(nodes[1].weights, weights);
        }
        let mut m = Motion::new();
        keys[4] = [0., 0., 0., -1.];
        m.channel("rotation", "CUBICSPLINE", &[1., 3.], keys.as_flattened());
        let (clips, mut nodes) = m.load().unwrap();
        assert!(clips.apply(0, 2., &mut nodes).is_err());
    }

    #[test]
    fn weight_overrides_require_matching_targets_and_format() {
        let mut m = Motion::new();
        m.channel("weights", "LINEAR", &[0., 1.], &[0., 1., 1., 0.]);
        m.data[8..12].copy_from_slice(&[0, 255, 255, 0]);
        m.doc["accessors"][3]["componentType"] = json!(5121);
        assert!(m.load().is_err());
        m.doc["accessors"][3]["normalized"] = json!(true);
        let (clips, mut nodes) = m.load().unwrap();
        clips.apply(0, 0.25, &mut nodes).unwrap();
        assert_eq!(nodes[1].weights, [0.25, 0.75]);
        m.doc["accessors"][3]["count"] = json!(2);
        assert!(m.load().is_err());
    }

    #[test]
    fn rejects_malformed_animation_before_channel_reader() {
        let mut m = Motion::new();
        m.channel("translation", "LINEAR", &[0., 1.], &[0.; 6]);
        m.load().unwrap();
        let original = m.doc.clone();
        for (path, bad) in [
            ("/animations/0/channels/0/target/node", json!(99)),
            ("/animations/0/channels/0/target/path", json!("unsupported")),
            ("/animations/0/channels/0/sampler", json!(99)),
            ("/animations/0/samplers/0/input", json!(99)),
            ("/animations/0/samplers/0/output", json!(99)),
            ("/animations/0/samplers/0/interpolation", json!("BEZIER")),
            (
                "/animations/0/samplers/0/interpolation",
                json!("CUBICSPLINE"),
            ),
            ("/accessors/2/min", json!(null)),
            ("/accessors/2/max", json!([5])),
            ("/accessors/2/componentType", json!(5125)),
            ("/accessors/3/type", json!("SCALAR")),
            ("/accessors/3/normalized", json!(true)),
            ("/accessors/3/count", json!(1)),
            (
                "/nodes/1",
                json!({"matrix":[1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]}),
            ),
        ] {
            m.doc = original.clone();
            *m.doc
                .pointer_mut(path)
                .unwrap_or_else(|| panic!("missing mutation field {path}")) = bad;
            assert!(m.load().is_err(), "{path}");
        }
        m.doc = original.clone();
        m.doc["animations"][0]["channels"]
            .as_array_mut()
            .unwrap()
            .push(original["animations"][0]["channels"][0].clone());
        assert!(m.load().is_err());
    }

    #[test]
    fn rejects_invalid_animation_numbers_and_time_order() {
        for times in [[-1., 0.], [1., 1.], [2., 1.], [0., f32::INFINITY]] {
            let mut m = Motion::new();
            m.channel("scale", "STEP", &times, &[1.; 6]);
            assert!(m.load().is_err());
        }
        for key in [[0.; 4], [1.; 4], [0., 0., 0., f32::NAN]] {
            let mut m = Motion::new();
            m.channel("rotation", "LINEAR", &[0.], &key);
            assert!(m.load().is_err());
        }
        let mut m = Motion::new();
        m.channel("translation", "CUBICSPLINE", &[0.], &[0.; 9]);
        assert!(m.load().is_err());
    }

    #[test]
    fn reused_sampler_is_charged_for_every_decode() {
        let mut m = Motion::new();
        let times: Vec<_> = (0..1024).map(|i| i as f32).collect();
        m.channel("scale", "LINEAR", &times, &[1.; 3072]);
        for i in 1..=MAX_COMPONENTS / (times.len() * 4) {
            m.doc["nodes"].as_array_mut().unwrap().push(json!({}));
            m.doc["animations"][0]["channels"]
                .as_array_mut()
                .unwrap()
                .push(json!({"sampler":0,"target":{"path":"scale","node":i+2}}));
        }
        assert!(matches!(m.load(), Err(e) if e.contains("animation decode budget")));
    }
}
