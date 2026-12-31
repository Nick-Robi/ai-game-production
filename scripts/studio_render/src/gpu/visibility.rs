use glam::{DVec2, DVec4, Vec2, Vec4};

const INVALID: &str = "invalid projected coordinate";
const MAX_CORNERS: usize = 3 + 6;

fn clip_plane(
    points: &[DVec4],
    plane: DVec4,
    scratch: &mut [DVec4; MAX_CORNERS],
) -> Result<usize, &'static str> {
    let mut output = scratch.iter_mut();
    let mut last = points[points.len() - 1];
    let mut distance = plane.dot(last);
    for &next in points {
        let d = plane.dot(next);
        if distance * d < 0.0 {
            *output.next().ok_or(INVALID)? = (last * d - next * distance) / (d - distance);
        }
        if d >= 0.0 {
            *output.next().ok_or(INVALID)? = next;
        }
        last = next;
        distance = d;
    }
    Ok(MAX_CORNERS - output.len())
}

fn coverage(clip: [Vec4; 3], size: Vec2) -> Result<u64, &'static str> {
    if clip
        .iter()
        .any(|v| !v.is_finite() || v.abs().max_element() > 1e18 || *v == Vec4::ZERO)
    {
        return Err(INVALID);
    }
    let planes = [
        DVec4::Z,
        DVec4::W - DVec4::Z,
        DVec4::W + DVec4::X,
        DVec4::W - DVec4::X,
        DVec4::W + DVec4::Y,
        DVec4::W - DVec4::Y,
    ];
    let mut points = [DVec4::ZERO; MAX_CORNERS];
    let mut scratch = [DVec4::ZERO; MAX_CORNERS];
    let mut count = clip.len();
    points[..count].copy_from_slice(&clip.map(|p| p.as_dvec4()));
    for plane in planes {
        if points[..count].iter().all(|&p| plane.dot(p) >= 0.0) {
            continue;
        }
        count = clip_plane(&points[..count], plane, &mut scratch)?;
        if count < 3 {
            return Ok(0);
        }
        std::mem::swap(&mut points, &mut scratch);
    }

    let scale = clip
        .map(|v| v.abs().max_element())
        .into_iter()
        .fold(0., f32::max);
    let resolution = f64::from(scale * f32::EPSILON * size.max_element());
    let mut min = DVec2::ONE;
    let mut max = DVec2::NEG_ONE;
    for &p in &points[..count] {
        if !p.is_finite() || p.w <= 0.0 {
            return Err(INVALID);
        }
        // WHY(invariant): The GPU clips the original f32 vertices in `clip`, so cancellation at pixel scale needs a full-frame bound.
        if p.w <= resolution || p.w < f64::from(f32::MIN_POSITIVE) {
            return Ok(size.x as u64 * size.y as u64);
        }
        let xy = (p.truncate().truncate() / p.w).clamp(DVec2::NEG_ONE, DVec2::ONE);
        min = min.min(xy);
        max = max.max(xy);
    }
    let half = size.as_dvec2() * 0.5;
    let pixels = ((max + DVec2::ONE) * half).ceil() - ((min + DVec2::ONE) * half).floor();
    Ok(pixels.x as u64 * pixels.y as u64)
}

pub(super) fn charge(remaining: &mut u64, clip: [Vec4; 3], size: Vec2) -> Result<bool, String> {
    let pixels = coverage(clip, size)?;
    *remaining = remaining
        .checked_sub(pixels)
        .ok_or("GPU fragment budget exceeded")?;
    Ok(pixels > 0)
}
