use crate::{geometry::Vertex, source::Asset, texture::Texture};
use glam::{Vec2, Vec3, Vec4};
use gltf::{Material, material::AlphaMode};
use serde_json::{Value, json};

#[derive(Clone, Copy)]
pub struct Surface {
    pub color: Vec3,
    pub emissive: Vec3,
    pub double_sided: bool,
    pub visible: bool,
    pub slot: usize,
    pub mapping: usize,
}

impl Surface {
    pub fn from_material(material: Material) -> Result<Self, String> {
        let pbr = material.pbr_metallic_roughness();
        let rgba = pbr.base_color_factor();
        let emissive = material.emissive_factor();
        let cutoff = material.alpha_cutoff().unwrap_or(0.5);
        if !rgba
            .into_iter()
            .chain(emissive)
            .chain([pbr.metallic_factor(), pbr.roughness_factor()])
            .all(|v| (0.0..=1.0).contains(&v))
            || !cutoff.is_finite()
            || cutoff < 0.0
        {
            return Err("invalid material parameters".into());
        }
        let visible = match material.alpha_mode() {
            AlphaMode::Opaque => true,
            AlphaMode::Mask => rgba[3] >= cutoff,
            AlphaMode::Blend => return Err("alpha blending unsupported".into()),
        };
        Ok(Self {
            color: Vec3::from_slice(&rgba),
            emissive: emissive.into(),
            visible,
            slot: material.index().map_or(0, |id| id + 1),
            mapping: 0,
            double_sided: material.double_sided(),
        })
    }
}

#[derive(Default)]
pub struct Mapping {
    uv: [Vec2; 3],
    tangents: [Vec4; 3],
}

impl Mapping {
    pub fn new(
        indices: [u32; 3],
        coordinates: &[Vec2],
        tangents: &[Vec4],
        vertices: [Vertex; 3],
    ) -> Self {
        let uv = indices.map(|i| coordinates[i as usize]);
        let tangents = if tangents.is_empty() {
            let [a, b, c] = vertices.map(|v| v.world);
            let [p, q, r] = uv;
            let (s, t) = (q - p, r - p);
            let sign = s.perp_dot(t).signum();
            let tangent = ((b - a) * t.y - (c - a) * s.y).normalize_or_zero() * sign;
            [tangent.extend(sign); 3]
        } else {
            indices.map(|i| tangents[i as usize])
        };
        Self { uv, tangents }
    }

    pub fn uv(&self, w: Vec3) -> Vec2 {
        let [a, b, c] = self.uv;
        a * w.x + b * w.y + c * w.z
    }

    fn tangent(&self, w: Vec3) -> Vec4 {
        let [a, b, c] = self.tangents;
        a * w.x + b * w.y + c * w.z
    }
}

#[derive(Default)]
pub struct Maps {
    albedo: Option<usize>,
    orm: Option<usize>,
    normal: Option<(usize, f32)>,
    emission: Option<usize>,
    strength: f32,
    metallic: f32,
    roughness: f32,
    mask: Option<(f32, f32)>,
}

impl Maps {
    pub fn requires_uv(&self) -> bool {
        self.albedo.is_some()
            || self.orm.is_some()
            || self.normal.is_some()
            || self.emission.is_some()
    }

    pub fn has_normal(&self) -> bool {
        self.normal.is_some()
    }
}

pub struct Profile {
    textures: Vec<Texture>,
    maps: Vec<Maps>,
    pub ambient: Option<Vec3>,
}

pub fn extra<const N: usize>(
    extras: &gltf::json::Extras,
    name: &str,
) -> Result<Option<[f32; N]>, String> {
    let Some(raw) = extras else { return Ok(None) };
    let json: Value = serde_json::from_str(raw.get()).map_err(|_| "invalid extras")?;
    let Some(value) = json.get(name) else {
        return Ok(None);
    };
    let values = value
        .as_array()
        .filter(|v| v.len() == N)
        .ok_or("invalid light extras")?;
    let mut result = [0.0; N];
    for (dst, v) in result.iter_mut().zip(values) {
        *dst = v
            .as_f64()
            .filter(|&x| x >= 0.0)
            .ok_or("invalid light extras")? as f32;
    }
    Ok(Some(result))
}

pub struct Parameters {
    pub color: Vec3,
    pub metallic: f32,
    pub roughness: f32,
    pub emission: Vec3,
}

impl Profile {
    pub fn load(asset: &Asset) -> Result<Self, String> {
        let doc = &asset.doc;
        let ambient = doc
            .default_scene()
            .or_else(|| doc.scenes().next())
            .map(|scene| extra::<3>(scene.extras(), "studioAmbient"))
            .transpose()?
            .flatten()
            .map(Vec3::from);
        let mut maps = vec![Maps {
            metallic: 1.0,
            roughness: 1.0,
            ..Maps::default()
        }];
        for mat in doc.materials() {
            let pbr = mat.pbr_metallic_roughness();
            let strength = mat.emissive_strength().unwrap_or(1.0);
            if strength < 0.0 {
                return Err("invalid emissive strength".into());
            }
            maps.push(Maps {
                albedo: pbr.base_color_texture().map(|t| t.texture().index()),
                orm: pbr
                    .metallic_roughness_texture()
                    .map(|t| t.texture().index()),
                normal: mat
                    .normal_texture()
                    .map(|t| (t.texture().index(), t.scale())),
                emission: mat.emissive_texture().map(|t| t.texture().index()),
                metallic: pbr.metallic_factor(),
                roughness: pbr.roughness_factor(),
                mask: (mat.alpha_mode() == AlphaMode::Mask).then(|| {
                    (
                        pbr.base_color_factor()[3],
                        mat.alpha_cutoff().unwrap_or(0.5),
                    )
                }),
                strength,
            });
            Surface::from_material(mat)?;
        }
        Ok(Self {
            textures: Texture::load(asset)?,
            maps,
            ambient,
        })
    }

    pub fn inspect(&self, info: &mut Value, lights: usize) {
        info["available_backends"] = json!(["cpu"]);
        info["texture_count"] = json!(self.textures.len());
        info["ambient"] = json!(self.ambient.unwrap_or(Vec3::splat(0.12)).to_array());
        info["default_key"] = json!(self.ambient.is_none() && lights == 0);
        info["passes"]["normals"] = json!("world XYZ after tangent-space normal mapping");
        info["shading"] = json!({
            "flat":"sRGB albedo with base factor and UV0 texture",
            "lit":"direct GGX metallic/roughness, ambient times albedo and emission, four samples per rectangular area light",
            "shadowed":"lit with CPU visibility rays and alpha-tested shadows"
        });
    }

    pub fn maps(&self, surface: &Surface) -> &Maps {
        &self.maps[surface.slot]
    }

    pub fn covers(&self, surface: &Surface, uv: Vec2) -> bool {
        let m = self.maps(surface);
        if let (Some((alpha, cutoff)), Some(map)) = (m.mask, m.albedo) {
            return alpha * self.textures[map].sample(uv, false).w >= cutoff;
        }
        surface.visible
    }

    pub fn normal(&self, surface: &Surface, mapping: &Mapping, w: Vec3, uv: Vec2, n: Vec3) -> Vec3 {
        let Some((id, scale)) = self.maps(surface).normal else {
            return n;
        };
        let local = self.textures[id].sample(uv, false).truncate() * 2.0 - Vec3::ONE;
        let tangent = mapping.tangent(w);
        let axis = tangent.truncate();
        let Some(t) = (axis - n * n.dot(axis)).try_normalize() else {
            return n;
        };
        let b = n.cross(t) * tangent.w.signum();
        (scale * (t * local.x + b * local.y) + n * local.z)
            .try_normalize()
            .unwrap_or(n)
    }

    pub fn albedo(&self, surface: &Surface, uv: Vec2) -> Vec3 {
        surface.color
            * self
                .maps(surface)
                .albedo
                .map_or(Vec3::ONE, |i| self.textures[i].sample(uv, true).truncate())
    }

    pub fn sample(&self, surface: &Surface, uv: Vec2) -> Parameters {
        let m = self.maps(surface);
        let factors = m
            .orm
            .map_or(Vec4::ONE, |i| self.textures[i].sample(uv, false));
        let glow = m
            .emission
            .map_or(Vec3::ONE, |i| self.textures[i].sample(uv, true).truncate());
        Parameters {
            color: self.albedo(surface, uv),
            metallic: m.metallic * factors.z,
            roughness: m.roughness * factors.y,
            emission: surface.emissive * glow * m.strength,
        }
    }
}
