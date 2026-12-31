use crate::{
    geometry::Triangle,
    material::{Parameters, Profile},
    passes::{Hit, Lighting},
    shadow::Shadows,
};
use glam::Vec3;
use std::f32::consts::PI;

pub enum Eye {
    Position(Vec3),
    Direction(Vec3),
}

fn response(material: &Parameters, n: Vec3, v: Vec3, l: Vec3) -> Vec3 {
    let nv = n.dot(v).clamp(0.0, 1.0);
    let nl = n.dot(l).clamp(0.0, 1.0);
    if nv <= 0.0 || nl <= 0.0 {
        return Vec3::ZERO;
    }
    let h = (l + v).normalize_or_zero();
    let nh = n.dot(h).clamp(0.0, 1.0);
    let vh = v.dot(h).clamp(0.0, 1.0);
    let f0 = Vec3::splat(0.04).lerp(material.color, material.metallic);
    let fresnel = f0 + (Vec3::ONE - f0) * (1.0 - vh).powi(5);
    let alpha2 = material.roughness.max(0.04).powi(4);
    let denom = (1.0 - nh * nh) + alpha2 * nh * nh;
    let distribution = alpha2 / (PI * denom * denom);
    let smith = |cosine: f32| cosine + (alpha2 + (1.0 - alpha2) * cosine * cosine).sqrt();
    let specular = fresnel * distribution / (smith(nl) * smith(nv));
    let diffuse = (Vec3::ONE - fresnel) * material.color * ((1.0 - material.metallic) / PI);
    diffuse + specular
}

pub fn shade(
    face: &Triangle,
    hit: Hit,
    lighting: &Lighting,
    profile: &Profile,
    mut shadows: Option<&mut Shadows>,
) -> Result<Vec3, String> {
    let material = profile.sample(&face.surface, hit.uv);
    let p = hit.vertex.world;
    let n = hit.vertex.normal;
    let view = match lighting.eye {
        Eye::Position(eye) => (eye - p).normalize_or_zero(),
        Eye::Direction(direction) => direction,
    };
    let mut result =
        material.emission + material.color * profile.ambient.unwrap_or(Vec3::splat(0.12));
    let mut add = |direction: Vec3, distance: f32, irradiance: Vec3| -> Result<(), String> {
        if let Some(tree) = &mut shadows
            && tree.blocked(face, p, direction, distance)?
        {
            return Ok(());
        }
        result += response(&material, n, view, direction) * irradiance;
        Ok(())
    };
    if lighting.scene.lights.is_empty() && profile.ambient.is_none() {
        let key = Vec3::new(0.4, 0.7, 0.6).normalize();
        if n.dot(key) > 0.0 {
            add(key, f32::INFINITY, Vec3::splat(PI * n.dot(key)))?;
        }
    }
    for light in lighting.scene.lights.iter().flat_map(|l| l.samples()) {
        let irradiance = light.diffuse(hit.vertex);
        if irradiance != Vec3::ZERO {
            let (direction, distance) = light.towards(p);
            add(direction, distance, irradiance)?;
        }
    }
    Ok(result)
}
