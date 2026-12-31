use crate::geometry::{Geometry, Part};
use crate::pose::{Hierarchy, Pose};
use crate::{animation::Clips, brdf::Eye, material::Profile};
use crate::{passes::Light, skin::Skin, source::Asset};
use glam::{Mat4, Vec3};
use gltf::{Document, camera::Projection};
use serde_json::{Value, json};
use std::rc::Rc;

pub(crate) const MAX_INSPECT_TRIANGLES: usize = 2048;

struct Motion {
    doc: Document,
    clips: Clips,
    graph: Hierarchy,
    rest: Vec<Pose>,
    skins: Vec<Skin>,
    meshes: Vec<Vec<Part>>,
    profile: Option<Rc<Profile>>,
}

pub struct Scene {
    pub geometry: Geometry,
    pub cameras: Vec<Camera>,
    pub lights: Vec<Light>,
    pub profile: Option<Rc<Profile>>,
    materials: usize,
    mesh_nodes: Vec<usize>,
    skins: usize,
    joints: usize,
    morph_targets: usize,
    center: Vec3,
    motion: Option<Rc<Motion>>,
}

impl Scene {
    pub fn load(
        bytes: &[u8],
        read_bin: impl Fn(&str) -> Result<Vec<u8>, String>,
    ) -> Result<Self, String> {
        Self::from_asset(Asset::parse(bytes, read_bin)?, None)
    }

    pub fn load_materials(bytes: &[u8]) -> Result<Self, String> {
        let asset = Asset::materials(bytes)?;
        let profile = Profile::load(&asset)?;
        Self::from_asset(asset, Some(Rc::new(profile)))
    }

    fn from_asset(asset: Asset, profile: Option<Rc<Profile>>) -> Result<Self, String> {
        let graph = Hierarchy::load(&asset.doc)?;
        let rest = Pose::rest(&asset.doc)?;
        let skins = Skin::load(&asset, &graph)?;
        let clips = Clips::load(&asset)?;
        let meshes = Part::load_meshes(&asset, profile.as_deref())?;
        let source = Rc::new(Motion {
            doc: asset.doc,
            clips,
            graph,
            rest,
            skins,
            meshes,
            profile,
        });
        Self::evaluate(&source, &source.rest, None)
    }

    pub fn sample(&self, animation: usize, time: f32) -> Result<Self, String> {
        if !time.is_finite() || time < 0.0 {
            return Err("invalid animation time".into());
        }
        let source = self.motion.as_ref().ok_or("animation out of range")?;
        let mut poses = source.rest.clone();
        source.clips.apply(animation, time, &mut poses)?;
        Self::evaluate(source, &poses, Some(self))
    }

    fn evaluate(source: &Rc<Motion>, poses: &[Pose], base: Option<&Scene>) -> Result<Self, String> {
        let doc = &source.doc;
        let worlds = source.graph.worlds(doc, poses)?;
        let palettes: Vec<_> = source.skins.iter().map(|s| s.palette(&worlds)).collect();
        let mut geometry = Geometry::new();
        let mut cameras = Vec::new();
        let mut lights = Vec::new();
        let mut mesh_nodes = Vec::new();
        for node in doc.nodes().filter(|n| source.graph.active[n.index()]) {
            let index = node.index();
            let world = worlds[index];
            if let Some(mesh) = node.mesh() {
                let palette = node.skin().map(|skin| palettes[skin.index()].as_slice());
                geometry.add_mesh(
                    &source.meshes[mesh.index()],
                    world,
                    index as u32 + 1,
                    &poses[index].weights,
                    palette,
                )?;
                mesh_nodes.push(index);
            }
            if let Some(camera) = node.camera() {
                cameras.push(Camera::from_node(camera.projection(), world, node.index())?);
            }
            if let Some(light) = node.light() {
                if lights.len() >= 16 {
                    return Err("too many lights".into());
                }
                lights.push(Light::from_node(light, world, source.profile.is_some())?);
            }
        }
        if geometry.faces.is_empty() {
            return Err("scene contains no triangles".into());
        }
        if cameras.is_empty() {
            cameras.push(base.map_or_else(|| Camera::framing(&geometry), |s| s.cameras[0]));
        }
        let center = base.map_or_else(|| (geometry.min + geometry.max) * 0.5, |s| s.center);
        Ok(Self {
            geometry,
            cameras,
            lights,
            profile: source.profile.clone(),
            mesh_nodes,
            materials: doc.materials().count(),
            skins: source.skins.len(),
            joints: palettes.iter().map(Vec::len).sum(),
            morph_targets: doc
                .meshes()
                .filter_map(|m| m.primitives().next())
                .map(|p| p.morph_targets().len())
                .sum(),
            center,
            motion: (doc.animations().len() > 0).then(|| Rc::clone(source)),
        })
    }

    pub fn view_projection(
        &self,
        camera: usize,
        aspect: f32,
        orbit_deg: f32,
    ) -> Result<Mat4, String> {
        let camera = self.cameras.get(camera).ok_or("camera out of range")?;
        let mut projection = camera.projection;
        if camera.dynamic_aspect {
            if camera.node.is_none() && aspect < 1.0 {
                projection.y_axis *= aspect;
            } else {
                projection.x_axis /= aspect;
            }
        }
        let view = self.view(camera, orbit_deg);
        let vp = projection * view;
        if !vp.is_finite() {
            return Err("invalid view projection".into());
        }
        Ok(vp)
    }

    fn view(&self, camera: &Camera, orbit_deg: f32) -> Mat4 {
        let mut view = camera.view;
        if orbit_deg != 0.0 {
            view = view
                * Mat4::from_translation(self.center)
                * Mat4::from_rotation_y(-orbit_deg.to_radians())
                * Mat4::from_translation(-self.center);
        }
        view
    }

    pub fn eye(&self, camera: usize, orbit_deg: f32) -> Eye {
        let camera = &self.cameras[camera];
        let world = self.view(camera, orbit_deg).inverse();
        if camera.projection.w_axis.w == 0.0 {
            Eye::Position(world.w_axis.truncate())
        } else {
            Eye::Direction(world.z_axis.truncate().normalize())
        }
    }

    pub fn inspect(&self) -> Value {
        let mut info = json!({
            "material_mode":self.profile.is_some(),"texture_count":0,
            "triangles": self.geometry.faces.len(),
            "vertices": self.geometry.vertices,
            "bounds": [self.geometry.min.to_array(), self.geometry.max.to_array()],
            "materials": self.materials, "objects": self.mesh_nodes.len(),
            "mesh_nodes": self.mesh_nodes, "skins": self.skins, "joints": self.joints,
            "morph_targets": self.morph_targets,
            "animations": self.motion.as_ref().map_or_else(|| json!([]), |s| s.clips.inspect()),
            "lights": self.lights.len(), "cameras": self.cameras.len(),
            "camera_nodes": self.cameras.iter().map(|c| c.node).collect::<Vec<_>>(),
            "auto_camera": self.cameras[0].node.is_none(),
            "default_backend": "cpu", "available_backends": crate::commands::BACKENDS,
            "shading": {
                "flat":"sRGB base color", "lit":"diffuse + emissive, no specular or shadows",
                "shadowed":"CPU diffuse + emissive with hard shadows from punctual lights or a default key"
            },
            "passes": {"depth":"16-bit grayscale + alpha, NDC z = gray / 65535", "normals":"world XYZ mapped to RGB",
                       "ids":"node index + 1 in RGB, least significant byte first"}
        });
        if let Some(profile) = &self.profile {
            profile.inspect(&mut info, self.lights.len());
        }
        info
    }

    pub fn inspect_mesh(&self, node: usize) -> Result<Value, String> {
        if !self.mesh_nodes.contains(&node) {
            return Err("mesh node out of range".into());
        }
        let faces = self
            .geometry
            .faces
            .iter()
            .filter(|f| f.id as usize == node + 1);
        let triangles = faces.clone().count();
        let positions: Vec<_> = faces
            .take(MAX_INSPECT_TRIANGLES)
            .flat_map(|f| f.vertices.map(|v| v.world.to_array()))
            .collect();
        Ok(json!({
            "node":node, "triangles":triangles, "truncated":triangles > MAX_INSPECT_TRIANGLES,
            "positions":positions
        }))
    }
}

#[derive(Clone, Copy)]
pub struct Camera {
    node: Option<usize>,
    view: Mat4,
    projection: Mat4,
    dynamic_aspect: bool,
}

impl Camera {
    fn from_node(input: Projection, world: Mat4, index: usize) -> Result<Self, String> {
        let (projection, dynamic_aspect) = match input {
            Projection::Orthographic(o) => {
                let (x, y, n, f) = (o.xmag(), o.ymag(), o.znear(), o.zfar());
                if x <= 0.0 || y <= 0.0 || n < 0.0 || f <= n {
                    return Err("invalid orthographic camera".into());
                }
                (Mat4::orthographic_rh(-x, x, -y, y, n, f), false)
            }
            Projection::Perspective(p) => {
                let (fov, n, a) = (p.yfov(), p.znear(), p.aspect_ratio().unwrap_or(1.0));
                if fov <= 0.0
                    || fov >= std::f32::consts::PI
                    || n <= 0.0
                    || a <= 0.0
                    || p.zfar().is_some_and(|f| f <= n)
                {
                    return Err("invalid perspective camera".into());
                }
                let matrix = match p.zfar() {
                    None => Mat4::perspective_infinite_rh(fov, a, n),
                    Some(f) => Mat4::perspective_rh(fov, a, n, f),
                };
                (matrix, p.aspect_ratio().is_none())
            }
        };
        let direction = -world.z_axis.truncate().normalize();
        let up = world.y_axis.truncate().normalize();
        let view = Mat4::look_to_rh(world.w_axis.truncate(), direction, up);
        if !view.is_finite() || !projection.is_finite() {
            return Err("invalid camera matrix".into());
        }
        Ok(Self {
            node: Some(index),
            view,
            projection,
            dynamic_aspect,
        })
    }

    fn framing(g: &Geometry) -> Self {
        let center = (g.min + g.max) * 0.5;
        let radius = ((g.max - g.min).length() * 0.525).max(0.001);
        let view = Mat4::look_to_rh(center + Vec3::Z * radius * 4.0, -Vec3::Z, Vec3::Y);
        let projection = Mat4::orthographic_rh(
            -radius,
            radius,
            -radius,
            radius,
            radius * 0.02,
            radius * 16.0,
        );
        Self {
            node: None,
            view,
            projection,
            dynamic_aspect: true,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::geometry::fixture;

    fn load(value: &Value) -> Result<Scene, String> {
        Scene::load(value.to_string().as_bytes(), |_| panic!())
    }

    #[test]
    fn mesh_probe_caps_corners_and_preserves_full_count() {
        use crate::pose::fixtures::Rig;
        for triangles in [MAX_INSPECT_TRIANGLES, MAX_INSPECT_TRIANGLES + 1] {
            let mut rig = Rig::new();
            let indices = [0, 1, 2].repeat(triangles);
            let id = rig.attribute(&indices, "SCALAR", 5121, indices.len());
            rig.doc["meshes"][0]["primitives"][0]["indices"] = json!(id);
            let scene = rig.load().unwrap();
            assert_eq!(scene.inspect()["mesh_nodes"], json!([1]));
            assert!(scene.inspect_mesh(0).is_err());
            assert!(scene.inspect_mesh(usize::MAX).is_err());
            let mesh = scene.inspect_mesh(1).unwrap();
            assert_eq!(mesh["node"], 1);
            assert_eq!(mesh["triangles"], triangles);
            assert_eq!(mesh["truncated"], triangles > MAX_INSPECT_TRIANGLES);
            assert_eq!(
                mesh["positions"].as_array().unwrap().len(),
                MAX_INSPECT_TRIANGLES * 3
            );
        }
    }

    #[test]
    fn rejects_cycles_and_repeated_children() {
        let mut data = fixture();
        data["nodes"][1]["children"] = json!([0]);
        assert!(load(&data).is_err());
        data["scenes"][0]["nodes"] = json!([2]);
        assert!(matches!(load(&data), Err(e) if e.contains("cycle")));
        let mut data = fixture();
        data["nodes"][0]["children"] = json!([1, 1]);
        assert!(load(&data).is_err());
    }

    #[test]
    fn light_references_and_cones_must_resolve() {
        let mut data = fixture();
        data["extensionsUsed"] = json!(["KHR_lights_punctual"]);
        data["nodes"][2]["extensions"] = json!({"KHR_lights_punctual":{"light":1}});
        assert!(load(&data).is_err());
        data["extensions"] = json!({"KHR_lights_punctual":{"lights":[{"type":"directional"}]}});
        assert!(load(&data).is_err());
        data["nodes"][2]["extensions"]["KHR_lights_punctual"]["light"] = json!(0);
        assert_eq!(load(&data).unwrap().lights.len(), 1);
        data["extensions"]["KHR_lights_punctual"]["lights"][0]["type"] = json!("spot");
        assert!(load(&data).is_err());
    }

    #[test]
    fn rejects_bad_projection_and_uses_ortho_when_absent() {
        let mut data = fixture();
        data["cameras"][0]["orthographic"]["zfar"] = json!(0);
        assert!(load(&data).is_err());
        data["cameras"] = json!([]);
        data["nodes"][2] = json!({});
        let scene = load(&data).unwrap();
        assert_eq!(scene.inspect()["auto_camera"], true);
        let vp = scene.view_projection(0, 1.0, 45.0).unwrap();
        for v in scene.geometry.faces[0].vertices {
            let p = vp.project_point3(v.world);
            assert!(p.abs().max_element() < 1.0 && p.z > 0.0);
        }
    }
}
