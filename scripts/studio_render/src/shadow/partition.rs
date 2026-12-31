use super::Caster;
use glam::Vec3;

const BINS: usize = 12;

#[derive(Clone, Copy)]
struct Bounds {
    min: Vec3,
    max: Vec3,
    count: usize,
}

impl Bounds {
    const EMPTY: Self = Self {
        min: Vec3::splat(f32::INFINITY),
        max: Vec3::splat(f32::NEG_INFINITY),
        count: 0,
    };

    fn include(&mut self, other: Self) {
        self.min = self.min.min(other.min);
        self.max = self.max.max(other.max);
        self.count += other.count;
    }

    fn cost(&self) -> f32 {
        let d = self.max - self.min;
        (d.x * d.y + d.y * d.z + d.z * d.x) * self.count as f32
    }
}

pub(super) fn split(faces: &[Caster]) -> Option<(usize, usize)> {
    let mut lo = Vec3::splat(f32::INFINITY);
    let mut hi = Vec3::splat(f32::NEG_INFINITY);
    for caster in faces {
        lo = lo.min(caster.center);
        hi = hi.max(caster.center);
    }
    let mut best = None;
    let mut cost = f32::INFINITY;
    for axis in 0..3 {
        let size = hi[axis] - lo[axis];
        if size <= 0.0 {
            continue;
        }
        let mut bins = [Bounds::EMPTY; BINS];
        for caster in faces {
            let ratio = (caster.center[axis] - lo[axis]) / size;
            let i = ((ratio * BINS as f32) as usize).min(BINS - 1);
            let [a, b, c] = caster.face.vertices.map(|v| v.world);
            bins[i].include(Bounds {
                min: a.min(b).min(c),
                max: a.max(b).max(c),
                count: 1,
            });
        }
        let mut suffix = bins;
        for i in (1..BINS - 1).rev() {
            let next = suffix[i + 1];
            suffix[i].include(next);
        }
        let mut prefix = Bounds::EMPTY;
        for (bin, right) in bins.into_iter().zip(&suffix[1..]) {
            prefix.include(bin);
            if prefix.count == 0 || right.count == 0 {
                continue;
            }
            let candidate = prefix.cost() + right.cost();
            if candidate < cost {
                cost = candidate;
                best = Some((axis, prefix.count));
            }
        }
    }
    best
}

#[cfg(test)]
mod tests {
    use super::super::{RAY_WORK, Shadows};
    use crate::{
        geometry::{Triangle, Vertex, fixture},
        scene::Scene,
    };
    use glam::Vec3;

    #[test]
    fn material_shadow_skips_separated_strips_with_overlapping_long_axis() {
        let data = fixture().to_string();
        let mut scene = Scene::load_materials(data.as_bytes()).unwrap();
        let surface = scene.geometry.faces[0].surface;
        scene.geometry.faces.extend((0..RAY_WORK).map(|i| {
            let x = if i % 2 == 0 { 0.3 } else { -0.3 };
            let y = i as f32 / RAY_WORK as f32;
            let vertices =
                [(x, y - 10.0), (x + 0.1, y - 10.0), (x, y + 10.0)].map(|(x, y)| Vertex {
                    world: Vec3::new(x, y, -1.0),
                    normal: Vec3::Z,
                });
            Triangle {
                vertices,
                surface,
                id: 3,
            }
        }));
        let mut tree = Shadows::new(&scene);
        let result = tree.blocked(
            &scene.geometry.faces[0],
            -Vec3::Z * 2.0,
            Vec3::Z,
            f32::INFINITY,
        );
        assert_eq!(result, Ok(false));
    }
}
