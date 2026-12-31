use crate::source::Asset;
use base64::{Engine, engine::general_purpose::STANDARD};
use glam::{Vec2, Vec4};
use gltf::image::Source;
use gltf::texture::{MagFilter, MinFilter, WrappingMode};
use std::{io::Cursor, rc::Rc, sync::LazyLock};

pub(crate) static SRGB: LazyLock<[f32; 256]> = LazyLock::new(|| {
    std::array::from_fn(|i| {
        let x = i as f32 / 255.0;
        if x <= 0.04045 {
            x / 12.92
        } else {
            ((x + 0.055) / 1.055).powf(2.4)
        }
    })
});

struct Image {
    width: i32,
    height: i32,
    channels: usize,
    bytes: Vec<u8>,
}

impl Image {
    fn decode(data: &[u8], remaining: &mut usize) -> Result<Self, String> {
        let mut options = png::DecodeOptions::default();
        options.set_ignore_checksums(false);
        options.set_ignore_text_chunk(true);
        options.set_ignore_iccp_chunk(true);
        let mut decoder = png::Decoder::new_with_options(Cursor::new(data), options);
        decoder.set_transformations(png::Transformations::EXPAND);
        let info = decoder
            .read_header_info()
            .map_err(|_| "invalid PNG header")?;
        let (width, height) = (info.width, info.height);
        if !(1..=4096).contains(&width) || !(1..=4096).contains(&height) {
            return Err("PNG side exceeds 4096".into());
        }
        if info.bit_depth != png::BitDepth::Eight
            || !matches!(info.color_type, png::ColorType::Rgb | png::ColorType::Rgba)
        {
            return Err("expected 8-bit RGB or RGBA PNG".into());
        }
        *remaining = remaining
            .checked_sub((width * height) as usize)
            .ok_or("texture pixel budget exceeded")?;
        let mut reader = decoder.read_info().map_err(|_| "invalid PNG metadata")?;
        if reader.info().animation_control.is_some() || reader.info().frame_control.is_some() {
            return Err("animated PNG unsupported".into());
        }
        let mut bytes = vec![0; reader.output_buffer_size().ok_or("invalid PNG size")?];
        let output = reader
            .next_frame(&mut bytes)
            .map_err(|_| "invalid PNG data")?;
        reader.finish().map_err(|_| "invalid PNG end")?;
        let channels = output.color_type.samples();
        if output.width != width
            || output.height != height
            || !matches!(channels, 3 | 4)
            || bytes.len() != (width * height) as usize * channels
        {
            return Err("invalid PNG format".into());
        }
        Ok(Self {
            width: width as i32,
            height: height as i32,
            channels,
            bytes,
        })
    }

    fn texel(&self, x: usize, y: usize, srgb: bool) -> Vec4 {
        let start = (y * self.width as usize + x) * self.channels;
        let pixel = &self.bytes[start..start + self.channels];
        let rgb = |i: usize| {
            if srgb {
                SRGB[pixel[i] as usize]
            } else {
                pixel[i] as f32 / 255.0
            }
        };
        Vec4::new(
            rgb(0),
            rgb(1),
            rgb(2),
            pixel.get(3).copied().unwrap_or(255) as f32 / 255.0,
        )
    }
}

pub struct Texture {
    image: Rc<Image>,
    nearest: bool,
    s: WrappingMode,
    t: WrappingMode,
}

fn coordinate(x: f32, size: i32, mode: WrappingMode) -> f32 {
    let uv = match mode {
        WrappingMode::ClampToEdge => x.clamp(0.0, 1.0),
        WrappingMode::Repeat => x.rem_euclid(1.0),
        WrappingMode::MirroredRepeat => x.rem_euclid(2.0),
    };
    uv * size as f32
}

fn wrap(i: i32, size: i32, mode: WrappingMode) -> usize {
    let index = match mode {
        WrappingMode::ClampToEdge => i.clamp(0, size - 1),
        WrappingMode::Repeat => i.rem_euclid(size),
        WrappingMode::MirroredRepeat => {
            let p = i.rem_euclid(2 * size);
            p.min(2 * size - 1 - p)
        }
    };
    index as usize
}

impl Texture {
    pub fn load(asset: &Asset) -> Result<Vec<Self>, String> {
        let mut remaining = 16 * 1024 * 1024;
        let mut encoded = 32usize * 1024 * 1024;
        let mut images = Vec::new();
        for image in asset.doc.images() {
            let decoded;
            let bytes = match image.source() {
                Source::View { view, .. } => {
                    if view.stride().is_some() || view.target().is_some() {
                        return Err("expected dedicated PNG buffer view".into());
                    }
                    &asset.buffers[view.buffer().index()]
                        [view.offset()..view.offset() + view.length()]
                }
                Source::Uri { uri, .. } => {
                    let data = uri
                        .strip_prefix("data:image/png;base64,")
                        .ok_or("expected embedded PNG")?;
                    decoded = STANDARD.decode(data).map_err(|_| "invalid base64 PNG")?;
                    decoded.as_slice()
                }
            };
            encoded = encoded
                .checked_sub(bytes.len())
                .ok_or("encoded texture budget exceeded")?;
            images.push(Rc::new(Image::decode(bytes, &mut remaining)?));
        }
        let mut textures = Vec::new();
        for texture in asset.doc.textures() {
            let sampler = texture.sampler();
            let min = match sampler.min_filter() {
                Some(MinFilter::Nearest) => Some(true),
                Some(MinFilter::Linear) => Some(false),
                Some(_) => return Err("mipmap filters unsupported".into()),
                None => None,
            };
            let mag = sampler.mag_filter().map(|f| f == MagFilter::Nearest);
            if mag.zip(min).is_some_and(|(a, b)| a != b) {
                return Err("mixed texture filters unsupported".into());
            }
            textures.push(Self {
                image: Rc::clone(&images[texture.source().index()]),
                nearest: mag.or(min).unwrap_or(false),
                s: sampler.wrap_s(),
                t: sampler.wrap_t(),
            });
        }
        Ok(textures)
    }

    pub fn sample(&self, uv: Vec2, srgb: bool) -> Vec4 {
        let image = &self.image;
        let fetch = |x, y| {
            image.texel(
                wrap(x, image.width, self.s),
                wrap(y, image.height, self.t),
                srgb,
            )
        };
        let p = Vec2::new(
            coordinate(uv.x, image.width, self.s),
            coordinate(uv.y, image.height, self.t),
        );
        if self.nearest {
            return fetch(p.x as i32, p.y as i32);
        }
        let pos = p - Vec2::splat(0.5);
        let base = pos.floor();
        let f = pos - base;
        let (x, y) = (base.x as i32, base.y as i32);
        let a = fetch(x, y).lerp(fetch(x + 1, y), f.x);
        let b = fetch(x, y + 1).lerp(fetch(x + 1, y + 1), f.x);
        a.lerp(b, f.y)
    }
}
