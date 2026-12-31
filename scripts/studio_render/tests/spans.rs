#[path = "../src/raster/spans.rs"]
mod spans;

use glam::I64Vec2;
use spans::{SUBPIXEL, Spans};

const BUDGET: i64 = 64 * 1024 * 1024;

#[test]
fn span_matches_edge_tests_including_shared_edges() {
    let points = [
        (0, 0),
        (128, 128),
        (1919, 128),
        (127, 1152),
        (129, 127),
        (1152, 128),
        (1152, 1152),
        (1152, 0),
        (2048, 2048),
        (0, 2048),
    ]
    .map(|(x, y)| I64Vec2::new(x, y));
    for a in points {
        for b in points {
            for c in points {
                if (b - a).perp_dot(c - a) <= 0 {
                    continue;
                }
                let tri = Spans::new([a, b, c]);
                let edges = [c - b, a - c, b - a];
                let include = edges.map(|d| d.y < 0 || (d.y == 0 && d.x > 0));
                let mut remaining = BUDGET;
                for y in 0..8 {
                    let expected: Vec<_> = (0..8)
                        .filter_map(|x| {
                            let p = I64Vec2::new(x, y) * SUBPIXEL + I64Vec2::splat(SUBPIXEL / 2);
                            let w = [
                                edges[0].perp_dot(p - b),
                                edges[1].perp_dot(p - c),
                                edges[2].perp_dot(p - a),
                            ];
                            (0..3)
                                .all(|i| w[i] >= i64::from(!include[i]))
                                .then_some((x, w))
                        })
                        .collect();
                    if tri.rows.contains(&y) {
                        let before = remaining;
                        let actual: Vec<_> = tri.pixels(y, &mut remaining).unwrap().collect();
                        assert_eq!(actual, expected);
                        assert_eq!(before - remaining, 1 + expected.len() as i64);
                    } else {
                        assert!(expected.is_empty());
                    }
                }
            }
        }
    }
}

#[test]
fn span_diagonals_skip_empty_columns_but_debit_empty_rows() {
    let hi = 2048 * SUBPIXEL;
    let thin = Spans::new([
        I64Vec2::ZERO,
        I64Vec2::new(hi, hi - SUBPIXEL),
        I64Vec2::splat(hi),
    ]);
    let mut remaining = BUDGET;
    for _ in 0..32 {
        for y in thin.rows.clone() {
            let count = thin.pixels(y, &mut remaining).unwrap().count();
            assert!(count <= 1);
        }
    }
    assert!(BUDGET - remaining <= 32 * 2048 * 2);
    let empty = Spans::new([I64Vec2::ZERO, I64Vec2::new(1, 0), I64Vec2::new(1, hi)]);
    let mut last = 1;
    assert_eq!(empty.pixels(0, &mut last).unwrap().count(), 0);
    assert!(empty.pixels(1, &mut last).is_err());
}

#[test]
fn span_fullscreen_overdraw_exhausts_unchanged_budget() {
    let hi = 2048 * SUBPIXEL;
    let a = I64Vec2::ZERO;
    let b = I64Vec2::new(hi, 0);
    let c = I64Vec2::splat(hi);
    let d = I64Vec2::new(0, hi);
    let triangles = [Spans::new([a, b, c]), Spans::new([a, c, d])];
    let mut remaining = BUDGET;
    for layer in 1..=16 {
        for tri in &triangles {
            for y in tri.rows.clone() {
                if let Err(reason) = tri.pixels(y, &mut remaining) {
                    assert_eq!(reason, "raster work exceeds fragment budget");
                    assert_eq!(layer, 16);
                    return;
                }
            }
        }
        assert_eq!(BUDGET - remaining, layer * 2048 * (2048 + 2));
    }
    panic!("overdraw accepted");
}
