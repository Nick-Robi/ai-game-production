use crate::{passes::srgb, texture::SRGB};
use glam::Vec3;

fn average(samples: [[u8; 4]; 4]) -> [u8; 4] {
    let alpha: u16 = samples.iter().map(|p| u16::from(p[3])).sum();
    let coverage = ((alpha + 2) / 4) as u8;
    if coverage == 0 {
        return [0; 4];
    }
    if samples == [samples[0]; 4] {
        return samples[0];
    }
    let linear = &*SRGB;
    let mut sum = Vec3::ZERO;
    for [r, g, b, a] in samples {
        let rgb = [r, g, b].map(|value| linear[value as usize]);
        sum += Vec3::from_array(rgb) * f32::from(a);
    }
    let [r, g, b] = (sum / f32::from(alpha)).to_array().map(srgb);
    [r, g, b, coverage]
}

pub(super) fn downsample(pixels: &mut Vec<[u8; 4]>, stride: usize) {
    let mut output = 0;
    for row in (0..pixels.len()).step_by(2 * stride) {
        for i in (row..row + stride).step_by(2) {
            let top = [pixels[i], pixels[i + 1]];
            let bottom = [pixels[i + stride], pixels[i + stride + 1]];
            pixels[output] = average([top[0], top[1], bottom[0], bottom[1]]);
            output += 1;
        }
    }
    pixels.truncate(output);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn resolve_weights_linear_light_by_alpha_and_returns_straight_color() {
        let clear = [255, 255, 255, 0];
        let red = [255, 0, 0, 255];
        let green = [0, 255, 0, 85];
        assert_eq!(average([clear; 4]), [0; 4]);
        assert_eq!(average([red, clear, clear, clear]), [255, 0, 0, 64]);
        assert_eq!(average([red, green, clear, clear]), [225, 137, 0, 85]);
        let black = [0, 0, 0, 255];
        assert_eq!(average([red, black, black, red]), [188, 0, 0, 255]);
    }
}
