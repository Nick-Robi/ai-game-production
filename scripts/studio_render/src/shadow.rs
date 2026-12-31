mod partition;

use crate::{geometry::Triangle, scene::Scene};
use glam::Vec3;
use std::ops::Range;

const LEAF_SIZE: usize = 4;
const VIEW_WORK: usize = 1024 * 1024 * 1024;
const RAY_WORK: usize = 16 * 1024;

struct Caster<'a> {
    face: &'a Triangle,
    center: Vec3,
}

struct Node {
    min: Vec3,
    max: Vec3,
    faces: Range<usize>,
    skip: usize,
}

pub struct Shadows<'a> {
    casters: Vec<Caster<'a>>,
    nodes: Vec<Node>,
    remaining: usize,
    scene: &'a Scene,
}

impl<'a> Shadows<'a> {
    pub fn new(scene: &'a Scene) -> Self {
        let faces = &scene.geometry.faces;
        let casters: Vec<_> = faces
            .iter()
            .filter(|face| face.surface.visible)
            .map(|face| {
                let [a, b, c] = face.vertices.map(|v| v.world);
                Caster {
                    face,
                    center: (a + b + c) / 3.0,
                }
            })
            .collect();
        let mut tree = Self {
            nodes: Vec::with_capacity(casters.len()),
            casters,
            remaining: VIEW_WORK,
            scene,
        };
        if !tree.casters.is_empty() {
            tree.build(0..tree.casters.len(), 0);
        }
        tree
    }

    fn build(&mut self, range: Range<usize>, depth: u32) {
        let faces = &mut self.casters[range.clone()];
        let index = self.nodes.len();
        let mut min = Vec3::splat(f32::INFINITY);
        let mut max = Vec3::splat(f32::NEG_INFINITY);
        for caster in faces.iter() {
            for v in caster.face.vertices {
                min = min.min(v.world);
                max = max.max(v.world);
            }
        }
        self.nodes.push(Node {
            min,
            max,
            faces: 0..0,
            skip: index + 1,
        });
        if faces.len() <= LEAF_SIZE {
            self.nodes[index].faces = range;
            return;
        }
        let median = ((max - min).max_position(), faces.len() / 2);
        let (axis, mid) = if self.scene.profile.is_some() && depth < 32 {
            partition::split(faces).unwrap_or(median)
        } else {
            median
        };
        faces.select_nth_unstable_by(mid, |a, b| a.center[axis].total_cmp(&b.center[axis]));
        let split = range.start + mid;
        self.build(range.start..split, depth + 1);
        self.build(split..range.end, depth + 1);
        self.nodes[index].skip = self.nodes.len();
    }

    pub fn blocked(
        &mut self,
        receiver: &Triangle,
        point: Vec3,
        direction: Vec3,
        distance: f32,
    ) -> Result<bool, String> {
        let ray = Ray {
            point,
            direction,
            inverse: direction.recip(),
            near: point.abs().max_element() * (4.0 * f32::EPSILON),
            far: distance,
        };
        let mut index = 0;
        let limit = self.remaining.saturating_sub(RAY_WORK);
        while index < self.nodes.len() {
            let node = &self.nodes[index];
            let cost = 1 + node.faces.len();
            if self.remaining - limit < cost {
                return Err("shadow traversal budget exceeded".into());
            }
            self.remaining -= cost;
            if !ray.crosses(node) {
                index = node.skip;
                continue;
            }
            for caster in &self.casters[node.faces.clone()] {
                if !std::ptr::eq(caster.face, receiver) && ray.hits(caster.face, self.scene) {
                    return Ok(true);
                }
            }
            index += 1;
        }
        Ok(false)
    }
}

struct Ray {
    point: Vec3,
    direction: Vec3,
    inverse: Vec3,
    near: f32,
    far: f32,
}

impl Ray {
    fn crosses(&self, node: &Node) -> bool {
        if self.inverse.is_finite() {
            let a = (node.min - self.point) * self.inverse;
            let b = (node.max - self.point) * self.inverse;
            return self.near.max(a.min(b).max_element()) <= self.far.min(a.max(b).min_element());
        }
        let (mut near, mut far) = (self.near, self.far);
        for i in 0..3 {
            let p = self.point[i];
            if self.direction[i] == 0.0 {
                if p < node.min[i] || p > node.max[i] {
                    return false;
                }
            } else {
                let a = (node.min[i] - p) * self.inverse[i];
                let b = (node.max[i] - p) * self.inverse[i];
                near = near.max(a.min(b));
                far = far.min(a.max(b));
                if far < near {
                    return false;
                }
            }
        }
        true
    }

    fn hits(&self, face: &Triangle, scene: &Scene) -> bool {
        let [a, b, c] = face.vertices.map(|v| v.world);
        let (ab, ac) = (b - a, c - a);
        let h = self.direction.cross(ac);
        let det = ab.dot(h);
        if det == 0.0 {
            return false;
        }
        let delta = self.point - a;
        let u = delta.dot(h) / det;
        if !(0.0..=1.0).contains(&u) {
            return false;
        }
        let q = delta.cross(ab);
        let v = self.direction.dot(q) / det;
        let distance = ac.dot(q) / det;
        if !(v >= 0.0 && u + v <= 1.0 && distance > self.near && distance < self.far) {
            return false;
        }
        if let Some(profile) = &scene.profile {
            let mapping = &scene.geometry.mappings[face.surface.mapping];
            return profile.covers(&face.surface, mapping.uv(Vec3::new(1.0 - u - v, u, v)));
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::commands::{Shading, View};
    use crate::geometry::{Vertex, fixture};
    use crate::{raster, scene::Scene};

    #[test]
    fn shadow_only_final_receivers_consume_the_budget() {
        let mut scene = Scene::load(fixture().to_string().as_bytes(), |_| panic!()).unwrap();
        let surface = scene.geometry.faces[0].surface;
        let mut front = scene.geometry.faces[0].vertices;
        for vertex in &mut front {
            vertex.world.z = -1.1;
        }
        let corner = |x, y| Vertex {
            world: Vec3::new(x, y, -1.4),
            normal: Vec3::Z,
        };
        let vertices = [corner(0.1, 0.4), corner(0.5, 0.4), corner(0.1, 0.8)];
        let faces = &mut scene.geometry.faces;
        faces.extend((0..RAY_WORK).map(|_| Triangle {
            vertices,
            surface,
            id: 3,
        }));
        let view = View {
            width: 1,
            height: 1,
            shading: Shading::Shadowed,
            ..View::default()
        };
        assert!(
            matches!(raster::render(&scene, &view), Err(e) if e == "shadow traversal budget exceeded")
        );
        scene.geometry.faces.push(Triangle {
            vertices: front,
            surface,
            id: 4,
        });
        let visible = raster::render(&scene, &view).unwrap();
        let lit = raster::render(
            &scene,
            &View {
                shading: Shading::Lit,
                ..view
            },
        )
        .unwrap();
        assert_eq!(visible.png, lit.png);
    }
}
