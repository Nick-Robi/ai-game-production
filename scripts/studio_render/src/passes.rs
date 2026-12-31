use crate::commands::{Pass, Shading, View};
use crate::geometry::{Triangle, Vertex};
use crate::{
    brdf::{self, Eye},
    scene::Scene,
    shadow::Shadows,
};
use glam::{Mat4, Vec2, Vec3};
use gltf::khr_lights_punctual::{self, Kind};

#[derive(Clone, Copy)]
enum Emitter {
    Directional,
    Point,
    Spot { inner: f32, outer: f32 },
}

#[derive(Clone, Copy)]
pub struct Light {
    area: Option<[Vec3; 2]>,
    emitter: Emitter,
    position: Vec3,
    direction: Vec3,
    power: Vec3,
    range: Option<f32>,
}

impl Light {
    pub fn from_node(
        light: khr_lights_punctual::Light,
        world: Mat4,
        materials: bool,
    ) -> Result<Self, String> {
        if !light.color().iter().all(|c| (0.0..=1.0).contains(c))
            || light.intensity() < 0.0
            || light.range().is_some_and(|v| v <= 0.0)
        {
            return Err("invalid light color, intensity or range".into());
        }
        let emitter = match light.kind() {
            Kind::Point => Emitter::Point,
            Kind::Directional => Emitter::Directional,
            Kind::Spot {
                inner_cone_angle,
                outer_cone_angle,
            } => {
                if inner_cone_angle < 0.0
                    || inner_cone_angle >= outer_cone_angle
                    || outer_cone_angle > std::f32::consts::FRAC_PI_2
                {
                    return Err("invalid spot cone".into());
                }
                Emitter::Spot {
                    inner: inner_cone_angle.cos(),
                    outer: outer_cone_angle.cos(),
                }
            }
        };
        let mut area = None;
        if materials
            && let Some([x, y]) = crate::material::extra::<2>(light.extras(), "studioArea")?
        {
            if !matches!(emitter, Emitter::Point) || x <= 0.0 || y <= 0.0 {
                return Err("studioArea requires a point light and positive dimensions".into());
            }
            area = Some([
                world.x_axis.truncate().normalize() * (x * 0.25),
                world.y_axis.truncate().normalize() * (y * 0.25),
            ]);
        }
        Ok(Self {
            area,
            emitter,
            position: world.w_axis.truncate(),
            direction: -world.z_axis.truncate().normalize(),
            power: Vec3::from(light.color()) * light.intensity(),
            range: light.range(),
        })
    }

    pub fn samples(&self) -> impl Iterator<Item = Self> + '_ {
        let (offsets, count) = match self.area {
            None => ([Vec3::ZERO; 4], 1),
            Some([x, y]) => ([x + y, x - y, -x + y, -x - y], 4),
        };
        offsets.into_iter().take(count).map(|offset| Self {
            position: self.position + offset,
            ..*self
        })
    }

    pub fn diffuse(&self, v: Vertex) -> Vec3 {
        if matches!(self.emitter, Emitter::Directional) {
            return self.power * v.normal.dot(-self.direction).max(0.0);
        }
        let offset = self.position - v.world;
        let d2 = offset.length_squared();
        if d2 == 0.0 || self.range.is_some_and(|r| d2 >= r * r) {
            return Vec3::ZERO;
        }
        let to_light = offset / d2.sqrt();
        let mut energy = v.normal.dot(to_light).max(0.0) / d2.max(1e-6);
        if let Some(range) = self.range {
            let ratio = d2 / (range * range);
            energy *= 1.0 - ratio * ratio;
        }
        if let Emitter::Spot { inner, outer } = self.emitter {
            let cosine = self.direction.dot(-to_light);
            let cone = ((cosine - outer) / (inner - outer).max(f32::EPSILON)).clamp(0.0, 1.0);
            energy *= cone * cone;
        }
        if self.area.is_some() {
            energy *= self.direction.dot(-to_light).max(0.0);
        }
        self.power * energy
    }

    pub fn towards(&self, point: Vec3) -> (Vec3, f32) {
        if matches!(self.emitter, Emitter::Directional) {
            return (-self.direction, f32::INFINITY);
        }
        let offset = self.position - point;
        let distance = offset.length();
        (offset / distance, distance)
    }
}

fn byte(value: f32) -> u8 {
    (value * 255.0).round() as u8
}

pub(crate) fn srgb(linear: f32) -> u8 {
    byte(if linear <= 0.0031308 {
        12.92 * linear
    } else {
        1.055 * linear.powf(1.0 / 2.4) - 0.055
    })
}

fn color(rgb: Vec3) -> [u8; 4] {
    [srgb(rgb.x), srgb(rgb.y), srgb(rgb.z), 255]
}

#[derive(Clone, Copy)]
pub struct Hit {
    pub vertex: Vertex,
    pub uv: Vec2,
}

pub struct Lighting<'a> {
    pub scene: &'a Scene,
    pub eye: Eye,
}

#[cfg(test)]
thread_local! {
    pub(crate) static LIGHTING_EVALUATIONS: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
}

pub fn illuminated(
    face: &Triangle,
    hit: Hit,
    lighting: &Lighting,
    mut shadows: Option<&mut Shadows>,
) -> Result<[u8; 4], String> {
    #[cfg(test)]
    LIGHTING_EVALUATIONS.set(LIGHTING_EVALUATIONS.get() + 1);
    if let Some(profile) = &lighting.scene.profile {
        return brdf::shade(face, hit, lighting, profile, shadows).map(color);
    }
    let lights = &lighting.scene.lights;
    let v = hit.vertex;
    let mut intensity = Vec3::splat(0.12);
    if lights.is_empty() {
        let key = Vec3::new(0.4, 0.7, 0.6).normalize();
        let diffuse = key.dot(v.normal).max(0.0);
        if diffuse > 0.0
            && match shadows {
                Some(tree) => !tree.blocked(face, v.world, key, f32::INFINITY)?,
                None => true,
            }
        {
            intensity += Vec3::splat(diffuse);
        }
    } else {
        for light in lights {
            let diffuse = light.diffuse(v);
            if let Some(tree) = &mut shadows
                && diffuse != Vec3::ZERO
            {
                let (direction, distance) = light.towards(v.world);
                if tree.blocked(face, v.world, direction, distance)? {
                    continue;
                }
            }
            intensity += diffuse;
        }
    }
    Ok(color(
        face.surface.color * intensity + face.surface.emissive,
    ))
}

pub enum Shader<'a> {
    Solid([u8; 4]),
    Albedo(&'a Triangle, &'a crate::material::Profile),
    Lit(&'a Triangle),
    Depth,
    Normals,
}

impl<'a> Shader<'a> {
    pub fn new(
        triangle: &'a Triangle,
        view: &View,
        profile: Option<&'a crate::material::Profile>,
    ) -> Self {
        match view.pass {
            Pass::Color if view.shading != Shading::Flat => Self::Lit(triangle),
            Pass::Color => match profile {
                Some(profile) => Self::Albedo(triangle, profile),
                None => Self::Solid(color(triangle.surface.color)),
            },
            Pass::Depth => Self::Depth,
            Pass::Normals => Self::Normals,
            Pass::Ids => {
                let [r, g, b, _] = triangle.id.to_le_bytes();
                Self::Solid([r, g, b, 255])
            }
        }
    }

    pub fn pixel(
        &self,
        depth: f32,
        sample: impl FnOnce() -> Hit,
        lighting: &Lighting,
    ) -> Result<[u8; 4], String> {
        Ok(match *self {
            Self::Solid(pixel) => pixel,
            Self::Albedo(face, profile) => color(profile.albedo(&face.surface, sample().uv)),
            Self::Depth => {
                let [hi, lo] = ((depth * u16::MAX as f32).round() as u16).to_be_bytes();
                [hi, lo, 255, 255]
            }
            Self::Normals => {
                let n = (sample().vertex.normal + Vec3::ONE) * 0.5;
                [byte(n.x), byte(n.y), byte(n.z), 255]
            }
            Self::Lit(face) => return illuminated(face, sample(), lighting, None),
        })
    }
}

pub fn encode(view: &View, pixels: &[u8]) -> Result<Vec<u8>, String> {
    let mut output = Vec::new();
    let mut encoder = png::Encoder::new(&mut output, view.width, view.height);
    if view.pass == Pass::Depth {
        encoder.set_color(png::ColorType::GrayscaleAlpha);
        encoder.set_depth(png::BitDepth::Sixteen);
    } else {
        encoder.set_color(png::ColorType::Rgba);
        encoder.set_depth(png::BitDepth::Eight);
    }
    encoder.set_compression(png::Compression::Fast);
    if view.pass == Pass::Color {
        encoder.set_source_srgb(png::SrgbRenderingIntent::Perceptual);
    }
    let mut writer = encoder.write_header().map_err(|_| "PNG header failed")?;
    writer
        .write_image_data(pixels)
        .map_err(|_| "PNG data failed")?;
    writer.finish().map_err(|_| "PNG finish failed")?;
    Ok(output)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{geometry::fixture_with_node, scene::Scene};
    use serde_json::json;

    #[test]
    fn encodes_srgb_from_linear_not_display_values() {
        assert_eq!(color(Vec3::new(0.0, 0.5, 1.0)), [0, 188, 255, 255]);
        assert_eq!(color(Vec3::new(0.001, 0.18, 1.5)), [3, 118, 255, 255]);
    }

    #[test]
    fn point_and_spot_lights_use_distance_and_direction() {
        let mut data = fixture_with_node(json!({"extensions":{"KHR_lights_punctual":{"light":1}}}));
        data["extensionsUsed"] = json!(["KHR_lights_punctual"]);
        data["extensions"] = json!({"KHR_lights_punctual":{"lights":[
            {"type":"point","intensity":4},
            {"type":"spot","spot":{"outerConeAngle":0.1},"range":3}
        ]}});
        data["nodes"][2]["extensions"] = json!({"KHR_lights_punctual":{"light":0}});
        let scene = Scene::load(data.to_string().as_bytes(), |_| panic!()).unwrap();
        let center = Vertex {
            world: Vec3::new(0.0, 0.0, -2.0),
            normal: Vec3::Z,
        };
        assert_eq!(scene.lights[0].diffuse(center), Vec3::ONE);
        assert!(scene.lights[1].diffuse(center).x > 0.1);
        for world in [Vec3::new(1.0, 0.0, -2.0), Vec3::new(0.0, 0.0, -4.0)] {
            assert_eq!(
                scene.lights[1].diffuse(Vertex { world, ..center }),
                Vec3::ZERO
            );
        }
    }
}
