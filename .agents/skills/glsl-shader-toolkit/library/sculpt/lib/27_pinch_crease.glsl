// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-27-pinch-crease
// 27 · Pinch / crease — inverse surface warp plus a signed relief profile.
// x is signed transverse distance to a stroke. width is the HALF footprint.
// draw pulls existing surface detail towards the centre, in world units;
// ridge is crest height (negative for a crease). envelope [0,1] tapers
// the stroke along its length. sharpness blends a smooth and a pointed peak.
// Sample the ORIGINAL surface at x + sourceShift, then add height. Apply the
// same shift to grain/paint for visible compression. The warp is monotone
// for the clamped draw range. Both relief profiles integrate to zero across
// the strip so material raised at the centre has matching displaced shoulders.
// h(x) defines a height field, not a distance; bound slopes before marching.
struct PinchCrease {
    float sourceShift;
    float height;
};
PinchCrease pinchCrease(float x, float width, float draw, float ridge, float envelope, float sharpness) {
    if (width <= 0. || abs(x) >= width) return PinchCrease(0., 0.);
    float u = x / width, v = abs(u);
    float e = clamp(envelope, 0., 1.);
    float a = 1. - u * u, b = 1. - v;
    float shift = clamp(draw, 0., width) * e * u * a * a * a;
    float broad = a * a * (1. - 7. * u * u);
    float pointed = b * b * (1. - 4. * v);
    return PinchCrease(shift, ridge * e * mix(broad, pointed, clamp(sharpness, 0., 1.)));
}
