mod clipping;
use clipping::{Clipped, clip_polygon};
mod resolve;
mod spans;

use crate::commands::{Pass, Shading, View};
use crate::geometry::{Triangle, Vertex};
use crate::passes::{Hit, Lighting, Shader, encode, illuminated};
use crate::scene::Scene;
use crate::shadow::Shadows;
use glam::{I64Vec2, Vec2, Vec3, Vec4};
use spans::{SUBPIXEL, Spans};
use std::time::Instant;

pub struct Frame {
    pub png: Vec<u8>,
    pub render_ms: f64,
    pub readback_ms: f64,
    pub encode_ms: f64,
}

#[derive(Clone, Copy)]
struct Corner {
    clip: Vec4,
    vertex: Vertex,
}

impl Corner {
    fn lerp(self, other: Self, t: f32) -> Self {
        Self {
            clip: self.clip.lerp(other.clip, t),
            vertex: Vertex {
                world: self.vertex.world.lerp(other.vertex.world, t),
                normal: self.vertex.normal.lerp(other.vertex.normal, t),
            },
        }
    }
}

fn perspective_weights(corners: &[Corner; 3], barycentric: Vec3) -> Vec3 {
    let inverse = Vec3::from_array(corners.map(|p| p.clip.w.recip()));
    let weighted = barycentric * inverse;
    weighted / weighted.element_sum()
}

fn interpolate(corners: &[Corner; 3], barycentric: Vec3, back: bool) -> Vertex {
    let w = perspective_weights(corners, barycentric);
    let [a, b, c] = corners.map(|v| v.vertex);
    let world = a.world * w.x + b.world * w.y + c.world * w.z;
    let normal = (a.normal * w.x + b.normal * w.y + c.normal * w.z).normalize_or_zero();
    Vertex {
        world,
        normal: if back { -normal } else { normal },
    }
}

struct Target<'a> {
    size: Vec2,
    depth: Vec<f32>,
    pixels: Vec<[u8; 4]>,
    remaining: i64,
    receivers: Option<Vec<Option<(&'a Triangle, Hit)>>>,
    lighting: Lighting<'a>,
}

impl<'a> Target<'a> {
    fn project(&self, p: Vec3) -> I64Vec2 {
        let uv = Vec2::new(p.x + 1.0, 1.0 - p.y) * 0.5;
        (uv.clamp(Vec2::ZERO, Vec2::ONE) * self.size * SUBPIXEL as f32)
            .round()
            .as_i64vec2()
    }

    fn draw(
        &mut self,
        mut points: [Clipped; 3],
        face: &'a Triangle,
        shader: &Shader,
    ) -> Result<(), String> {
        let mut corners = points.map(|p| p.corner);
        if corners.iter().any(|c| c.clip.w <= 0.0) {
            return Ok(());
        }
        let ndc = corners.map(|v| v.clip.truncate() / v.clip.w);
        let mut screen = ndc.map(|p| self.project(p));
        let mut depths = ndc.map(|p| p.z);
        let area = (screen[1] - screen[0]).perp_dot(screen[2] - screen[0]);
        let back = area > 0;
        if area == 0 || (back && !face.surface.double_sided) {
            return Ok(());
        }
        if !back {
            screen.swap(1, 2);
            depths.swap(1, 2);
            corners.swap(1, 2);
            points.swap(1, 2);
        }
        let spans = Spans::new(screen);
        let scene = self.lighting.scene;
        let mapping = &scene.geometry.mappings[face.surface.mapping];
        let profile = scene
            .profile
            .as_deref()
            .filter(|_| face.surface.mapping != 0);
        let depth = Vec3::from_array(depths);
        let inv_area = 1.0 / area.unsigned_abs() as f32;
        for y in spans.rows.clone() {
            let row = y as usize * self.size.x as usize;
            for (x, weights) in spans.pixels(y, &mut self.remaining)? {
                let bary = Vec3::from_array(weights.map(|n| n as f32)) * inv_area;
                let z = depth.dot(bary).clamp(0.0, 1.0);
                let index = row + x as usize;
                if z < self.depth[index] {
                    let (w, uv) = if let Some(profile) = profile {
                        let b = perspective_weights(&corners, bary);
                        let [u, v, w] = points.map(|p| p.weights);
                        let weights = u * b.x + v * b.y + w * b.z;
                        let uv = mapping.uv(weights);
                        if !profile.covers(&face.surface, uv) {
                            continue;
                        }
                        (weights, uv)
                    } else {
                        (Vec3::ZERO, Vec2::ZERO)
                    };
                    self.depth[index] = z;
                    let sample = || {
                        let mut vertex = interpolate(&corners, bary, false);
                        if let Some(profile) = profile {
                            vertex.normal =
                                profile.normal(&face.surface, mapping, w, uv, vertex.normal);
                        }
                        if back {
                            vertex.normal = -vertex.normal;
                        }
                        Hit { vertex, uv }
                    };
                    if let Some(receivers) = &mut self.receivers {
                        receivers[index] = Some((face, sample()));
                    } else {
                        self.pixels[index] = shader.pixel(z, sample, &self.lighting)?;
                    }
                }
            }
        }
        Ok(())
    }
}

pub fn render(scene: &Scene, view: &View) -> Result<Frame, String> {
    let start = Instant::now();
    let (width, height) = view.raster_size()?;
    let pixels = (width * height) as usize;
    let size = Vec2::new(width as f32, height as f32);
    let vp = scene.view_projection(view.camera, size.x / size.y, view.orbit_deg)?;
    let shadowed = view.shading == Shading::Shadowed;
    let defer_lit = view.shading == Shading::Lit && scene.profile.is_some();
    let mut target = Target {
        size,
        lighting: Lighting {
            scene,
            eye: scene.eye(view.camera, view.orbit_deg),
        },
        depth: vec![f32::INFINITY; pixels],
        pixels: vec![[0; 4]; pixels],
        remaining: 64 * 1024 * 1024,
        receivers: (view.pass == Pass::Color && (shadowed || defer_lit))
            .then(|| vec![None; pixels]),
    };
    let mut points = Vec::with_capacity(10);
    let mut scratch = Vec::with_capacity(10);
    for face in &scene.geometry.faces {
        if !face.surface.visible {
            continue;
        }
        points.clear();
        for (vertex, weights) in face.vertices.into_iter().zip([Vec3::X, Vec3::Y, Vec3::Z]) {
            let clip = vp * vertex.world.extend(1.0);
            if !clip.is_finite() || clip.abs().max_element() > 1e18 {
                return Err("invalid projected coordinate".into());
            }
            points.push(Clipped {
                corner: Corner { clip, vertex },
                weights,
            });
        }
        clip_polygon(&mut points, &mut scratch);
        if points.len() < 3 {
            continue;
        }
        let shader = Shader::new(face, view, scene.profile.as_deref());
        for pair in points[1..].windows(2) {
            target.draw([points[0], pair[0], pair[1]], face, &shader)?;
        }
    }
    if let Some(receivers) = target.receivers {
        let mut tree = shadowed.then(|| Shadows::new(scene));
        for (pixel, receiver) in target.pixels.iter_mut().zip(receivers) {
            if let Some((face, vertex)) = receiver {
                *pixel = illuminated(face, vertex, &target.lighting, tree.as_mut())?;
            }
        }
    }
    if view.antialias {
        resolve::downsample(&mut target.pixels, width as usize);
    }
    let render_ms = start.elapsed().as_secs_f64() * 1000.0;
    let start = Instant::now();
    let png = encode(view, target.pixels.as_flattened())?;
    Ok(Frame {
        png,
        render_ms,
        readback_ms: 0.0,
        encode_ms: start.elapsed().as_secs_f64() * 1000.0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        commands::{Pass, Shading},
        geometry::fixture,
    };
    use serde_json::json;
    use std::io::Cursor;

    fn scene() -> Scene {
        Scene::load(fixture().to_string().as_bytes(), |_| panic!()).unwrap()
    }

    fn image(scene: &Scene, view: View) -> Vec<u8> {
        let view = View {
            width: 32,
            height: 32,
            ..view
        };
        let frame = render(scene, &view).unwrap();
        let mut reader = png::Decoder::new(Cursor::new(frame.png))
            .read_info()
            .unwrap();
        let mut data = vec![0; 32 * 32 * 4];
        let info = reader.next_frame(&mut data).unwrap();
        let format = if view.pass == Pass::Depth {
            (png::ColorType::GrayscaleAlpha, png::BitDepth::Sixteen)
        } else {
            (png::ColorType::Rgba, png::BitDepth::Eight)
        };
        assert_eq!((info.width, info.height), (32, 32));
        assert_eq!((info.color_type, info.bit_depth), format);
        data
    }

    fn center(data: &[u8]) -> &[u8] {
        let offset = (16 * 32 + 16) * 4;
        &data[offset..offset + 4]
    }

    #[test]
    fn png_passes_have_expected_pixels_and_clear_background() {
        let scene = scene();
        for (pass, expected) in [
            (Pass::Color, [255, 188, 0, 255]),
            (Pass::Depth, [64, 0, 255, 255]),
            (Pass::Normals, [128, 128, 255, 255]),
            (Pass::Ids, [2, 0, 0, 255]),
        ] {
            let data = image(
                &scene,
                View {
                    pass,
                    ..View::default()
                },
            );
            assert_eq!(center(&data), expected);
            assert_eq!(&data[..4], [0; 4]);
        }
        let lit = image(
            &scene,
            View {
                shading: Shading::Lit,
                ..View::default()
            },
        );
        assert!(center(&lit)[0] > 0 && center(&lit)[0] < 255);
        let turn = image(
            &scene,
            View {
                orbit_deg: 180.0,
                ..View::default()
            },
        );
        assert!(turn.iter().all(|&v| v == 0));
    }

    #[test]
    fn nearest_triangle_wins_in_both_orders() {
        let data = crate::geometry::fixture_with_node(json!({"mesh":0,"translation":[0,0,-4]}));
        let mut scene = Scene::load(data.to_string().as_bytes(), |_| panic!()).unwrap();
        for _ in 0..2 {
            let pixels = image(
                &scene,
                View {
                    pass: Pass::Ids,
                    ..View::default()
                },
            );
            assert_eq!(center(&pixels), [2, 0, 0, 255]);
            scene.geometry.faces.reverse();
        }
    }

    #[test]
    fn material_lighting_runs_once_per_visible_pixel() {
        use crate::passes::LIGHTING_EVALUATIONS;
        let data = crate::geometry::fixture_with_node(json!({"mesh":0,"translation":[0,0,-4]}));
        let mut scene = Scene::load_materials(data.to_string().as_bytes()).unwrap();
        scene
            .geometry
            .faces
            .sort_by(|a, b| a.vertices[0].world.z.total_cmp(&b.vertices[0].world.z));
        scene.geometry.faces[0].surface.color = Vec3::Z;
        let view = View {
            shading: Shading::Lit,
            ..View::default()
        };
        LIGHTING_EVALUATIONS.set(0);
        let pixels = image(&scene, view);
        let visible = pixels
            .as_chunks::<4>()
            .0
            .iter()
            .filter(|p| p[3] != 0)
            .count();
        assert!(visible > 0);
        assert!(center(&pixels)[0] > center(&pixels)[2]);
        assert_eq!(LIGHTING_EVALUATIONS.get(), visible);
        scene.geometry.faces.reverse();
        LIGHTING_EVALUATIONS.set(0);
        assert_eq!(image(&scene, view), pixels);
        assert_eq!(LIGHTING_EVALUATIONS.get(), visible);
    }

    #[test]
    fn depth_distinguishes_nearby_surfaces_below_one_byte() {
        let mut scene = scene();
        let view = View {
            pass: Pass::Depth,
            ..View::default()
        };
        let before = image(&scene, view);
        for v in &mut scene.geometry.faces[0].vertices {
            v.world.z -= 0.001;
        }
        let after = image(&scene, view);
        assert_eq!(center(&before)[0], center(&after)[0]);
        assert!(center(&before)[1] < center(&after)[1]);
    }

    #[test]
    fn clips_across_eye_without_dropping_visible_area() {
        let mut data = fixture();
        data["cameras"][0] = json!({"type":"perspective","perspective":{"znear":1,"yfov":1.58}});
        let mut scene = Scene::load(data.to_string().as_bytes(), |_| panic!()).unwrap();
        scene.geometry.faces[0].vertices[2].world.z = 0.5;
        let data = image(&scene, View::default());
        let covered = data
            .as_chunks::<4>()
            .0
            .iter()
            .filter(|p| p[3] == 255)
            .count();
        assert!(covered > 10 && covered < 128);
        for v in &mut scene.geometry.faces[0].vertices {
            v.world.z = -0.5;
        }
        assert!(image(&scene, View::default()).iter().all(|&b| b == 0));
    }

    #[test]
    fn world_and_normals_use_perspective_weights() {
        let corners = [1.0, 2.0, 4.0].map(|w| Corner {
            clip: Vec4::W * w,
            vertex: Vertex {
                world: Vec3::Z * w,
                normal: if w == 1.0 { Vec3::X } else { Vec3::Y },
            },
        });
        let v = interpolate(&corners, Vec3::splat(1.0 / 3.0), false);
        assert!((v.world.z - 12.0 / 7.0).abs() < 1e-5);
        assert!((v.normal - Vec3::new(0.8, 0.6, 0.0)).length() < 1e-5);
    }
}
