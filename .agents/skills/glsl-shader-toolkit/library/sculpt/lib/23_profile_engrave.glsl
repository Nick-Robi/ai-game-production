// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-23-profile-engrave
// 23 · Profiled engraving — cutter sweep along an explicit centreline.
// radial is the nonnegative closest distance in the surface chart, including
// round end caps. damSegment, damArc and damJoin (study 16) supply it as
// DamStroke.dist. At crossings, take the closest path for one setting or
// apply successive cuts for independent settings. z is signed height from
// the original face (+out). depth sets the floor below that face.
// V: halfAngle in radians from cutter axis. Half-width = depth*tan(angle).
// Ball: radius is the nose radius, with a cylindrical shank above the nose.
// Flat: radius is the bit radius. Constant settings in a Euclidean chart
// give conservative distance fields. For curved charts bound their stretch.
const int ENGRAVE_V = 0, ENGRAVE_BALL = 1, ENGRAVE_FLAT = 2;
float profileEngrave(float stock, float radial, float z, float depth, int profile, float radius,
                     float halfAngle) {
    if (depth <= 0.) return stock;
    float r = max(radial, 0.);
    float h = z + depth;
    float cutter;
    if (profile == ENGRAVE_V) {
        if (halfAngle <= 0. || halfAngle >= 1.5707963) return stock;
        cutter = r * cos(halfAngle) - h * sin(halfAngle);
    } else {
        if (radius <= 0.) return stock;
        if (profile == ENGRAVE_BALL)
            cutter = length(vec2(r, min(h - radius, 0.))) - radius;
        else
            cutter = max(r - radius, -h);
    }
    return max(stock, -cutter);
}
