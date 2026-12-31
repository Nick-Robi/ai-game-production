use super::{Corner, Vec3, Vec4};

#[derive(Clone, Copy)]
pub(super) struct Clipped {
    pub corner: Corner,
    pub weights: Vec3,
}

impl Clipped {
    fn lerp(self, other: Self, t: f32) -> Self {
        Self {
            corner: self.corner.lerp(other.corner, t),
            weights: self.weights.lerp(other.weights, t),
        }
    }
}

pub(super) fn clip_polygon(points: &mut Vec<Clipped>, scratch: &mut Vec<Clipped>) {
    let planes = [
        Vec4::Z,
        Vec4::W - Vec4::Z,
        Vec4::W + Vec4::X,
        Vec4::W - Vec4::X,
        Vec4::W + Vec4::Y,
        Vec4::W - Vec4::Y,
    ];
    for plane in planes {
        if points.len() < 3 {
            return;
        }
        if points.iter().all(|v| plane.dot(v.corner.clip) >= 0.0) {
            continue;
        }
        scratch.clear();
        let mut last = points[points.len() - 1];
        let mut distance = plane.dot(last.corner.clip);
        for &next in points.iter() {
            let d = plane.dot(next.corner.clip);
            if (distance < 0.0) != (d < 0.0) {
                scratch.push(last.lerp(next, distance / (distance - d)));
            }
            if d >= 0.0 {
                scratch.push(next);
            }
            last = next;
            distance = d;
        }
        std::mem::swap(points, scratch);
    }
}
