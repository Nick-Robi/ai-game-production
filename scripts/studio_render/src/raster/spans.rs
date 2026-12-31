use glam::I64Vec2;
use std::array::from_fn;
use std::ops::Range;

pub(super) const SUBPIXEL: i64 = 256;

pub(super) struct Spans {
    pub rows: Range<i64>,
    columns: Range<i64>,
    origin: [i64; 3],
    dx: [i64; 3],
    dy: [i64; 3],
    threshold: [i64; 3],
}

impl Spans {
    pub fn new([a, b, c]: [I64Vec2; 3]) -> Self {
        let min = a.min(b).min(c) / SUBPIXEL;
        let max = (a.max(b).max(c) + I64Vec2::splat(SUBPIXEL - 1)) / SUBPIXEL;
        let edges = [c - b, a - c, b - a];
        let center = I64Vec2::splat(SUBPIXEL / 2);
        Self {
            rows: min.y..max.y,
            columns: min.x..max.x,
            origin: from_fn(|i| edges[i].perp_dot(center - [b, c, a][i])),
            dx: edges.map(|d| -d.y * SUBPIXEL),
            dy: edges.map(|d| d.x * SUBPIXEL),
            threshold: edges.map(|d| i64::from(d.y > 0 || (d.y == 0 && d.x <= 0))),
        }
    }

    pub fn pixels(
        &self,
        y: i64,
        remaining: &mut i64,
    ) -> Result<impl Iterator<Item = (i64, [i64; 3])>, &'static str> {
        let mut span = self.columns.clone();
        let start: [i64; 3] = from_fn(|i| self.origin[i] + self.dy[i] * y);
        for (i, &weight) in start.iter().enumerate() {
            let offset = weight - self.threshold[i];
            let slope = self.dx[i];
            if slope > 0 {
                span.start = span.start.max(-offset.div_euclid(slope));
            } else if slope < 0 {
                span.end = span.end.min(offset.div_euclid(-slope) + 1);
            } else if offset < 0 {
                span.end = span.start;
                break;
            }
        }
        *remaining -= 1 + (span.end - span.start).max(0);
        if *remaining < 0 {
            return Err("raster work exceeds fragment budget");
        }
        Ok(span.map(move |x| (x, from_fn(|i| start[i] + self.dx[i] * x))))
    }
}
