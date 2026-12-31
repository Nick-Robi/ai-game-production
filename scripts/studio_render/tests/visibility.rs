#[path = "../src/gpu/visibility.rs"]
mod visibility;

use glam::{Mat4, Vec2, Vec4};
use visibility::charge;

#[test]
fn behind_camera_budget() {
    let projection = Mat4::perspective_infinite_rh(std::f32::consts::FRAC_PI_2, 1., 1.);
    let behind = [
        Vec4::new(-1., -1., 40., 1.),
        Vec4::new(1., -1., 40., 1.),
        Vec4::new(0., 1., 40., 1.),
    ]
    .map(|p| projection * p);
    let budget = 64 * 1024 * 1024;
    let mut remaining = budget;
    for _ in 0..108 {
        charge(&mut remaining, behind, Vec2::splat(1024.)).unwrap();
    }
    assert_eq!(remaining, budget);
    assert!(!charge(&mut remaining, behind, Vec2::splat(1024.)).unwrap());
}

#[test]
fn visible_overdraw_exhausts_the_budget() {
    let tri = [
        Vec4::new(-1., -1., 0.5, 1.),
        Vec4::new(1., -1., 0.5, 1.),
        Vec4::new(0., 1., 0.5, 1.),
    ];
    let size = Vec2::splat(1024.);
    let mut remaining = 64 * 1024 * 1024;
    for _ in 0..64 {
        assert!(charge(&mut remaining, tri, size).unwrap());
    }
    assert_eq!(remaining, 0);
    assert_eq!(
        charge(&mut remaining, tri, size).unwrap_err(),
        "GPU fragment budget exceeded"
    );
}

#[test]
fn offscreen_triangles_are_not_submitted() {
    let size = Vec2::new(128., 64.);
    let mut remaining = 0;
    let tri = [
        Vec4::new(-0.5, -0.5, 0.5, 1.),
        Vec4::new(0.5, -0.5, 0.5, 1.),
        Vec4::new(0., 0.5, 0.5, 1.),
    ];
    for axis in [Vec4::X, Vec4::Y, Vec4::Z] {
        for shift in [-2., 2., 1e15] {
            let outside = tri.map(|v| v + axis * shift);
            assert!(!charge(&mut remaining, outside, size).unwrap());
        }
    }
    let corner = [
        Vec4::new(0.5, 2., 0.5, 1.),
        Vec4::new(2., 0.5, 0.5, 1.),
        Vec4::new(2., 2., 0.5, 1.),
    ];
    assert!(!charge(&mut remaining, corner, size).unwrap());
}

#[test]
fn crossings_charge_the_clipped_extent_before_dividing_by_w() {
    let size = Vec2::new(128., 64.);
    let a = Vec4::new(-0.5, -0.5, 1., 2.);
    let b = Vec4::new(0.5, -0.5, 1., 2.);
    let spanning = [
        Vec4::new(-2., -1., 0.5, 1.),
        Vec4::new(-2., 1., 0.5, 1.),
        Vec4::new(2., 0., 0.5, 1.),
    ];
    for (tri, pixels) in [
        ([a, b, Vec4::new(0., 1., -3., -2.)], 48 * 4),
        ([a, b, Vec4::new(0., 1., -1., 0.)], 32 * 16),
        ([a, b, Vec4::new(0., 1., -0.5, 0.5)], 32 * 24),
        (spanning, 128 * 48),
    ] {
        let mut remaining = pixels - 1;
        assert_eq!(
            charge(&mut remaining, tri, size).unwrap_err(),
            "GPU fragment budget exceeded"
        );
        assert_eq!(remaining, pixels - 1);
        remaining += 1;
        assert!(charge(&mut remaining, tri, size).unwrap());
        assert_eq!(remaining, 0);
    }
}

#[test]
fn rejects_invalid_projection_even_with_a_full_budget() {
    let size = Vec2::new(128., 64.);
    let mut remaining = 64 * 1024 * 1024;
    for bad in [Vec4::ZERO, Vec4::NAN, Vec4::INFINITY, Vec4::splat(1e19)] {
        assert_eq!(
            charge(&mut remaining, [bad; 3], size).unwrap_err(),
            "invalid projected coordinate"
        );
    }
    assert_eq!(remaining, 64 * 1024 * 1024);
}

#[test]
fn extreme_intersections_keep_a_full_frame_bound() {
    let size = Vec2::new(128., 64.);
    let mut remaining = 128 * 64;
    let tri = [
        Vec4::new(-0.5, -0.5, 0.5, 1.),
        Vec4::new(0.5, 0.5, 0.5, 1.),
        Vec4::new(1e15, 0., 0.5, 1.),
    ];
    assert!(charge(&mut remaining, tri, size).unwrap());
    assert_eq!(remaining, 0);
}
