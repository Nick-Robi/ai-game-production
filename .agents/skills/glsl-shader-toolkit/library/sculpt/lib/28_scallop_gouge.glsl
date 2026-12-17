// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-28-scallop-gouge
// 28 · Directional spoon gouge — a round nose enters stock, bites, then lifts.
// a,b are the ends of one straight stroke in a tangent-plane chart. Separate
// entry and exit lengths place the deepest part forward or aft. depth is
// limited to one nose radius (a shallow U cut, no undercut). The two ramps
// share the length proportionally if their nominal lengths overlap.
// Return a conservative cut field for constant chart scale 1. A C2 ramp has
// peak slope 1.875; dividing by 1 + max depth slope bounds the varying tool
// field. Combine passes with max(stock,-cutter), so overlapping cuts remove
// stock once. Rounded end caps are used when either ramp length is zero.
float scallopGouge(float stock, vec2 uv, float z, vec2 a, vec2 b, float radius, float depth, float entry,
                   float exitRun) {
    vec2 delta = b - a;
    float span = length(delta);
    if (span <= 1e-7 || radius <= 0. || depth <= 0.) return stock;
    vec2 ramps = max(vec2(entry, exitRun), 0.);
    ramps *= min(1., span / max(ramps.x + ramps.y, 1e-8));
    float t = clamp(dot(uv - a, delta / span), 0., span);
    float phase = 1.;
    if (ramps.x > 0.) phase = min(phase, t / ramps.x);
    if (ramps.y > 0.) phase = min(phase, (span - t) / ramps.y);
    float relief = min(depth, radius);
    float bite = relief * phase * phase * phase * (10. + phase * (-15. + 6. * phase));
    vec2 across = uv - (a + delta * (t / span));
    float cut = length(vec3(across, min(z - radius + bite, 0.))) - radius;
    float slope = 0.;
    if (ramps.x > 0.) slope = 1.875 * relief / ramps.x;
    if (ramps.y > 0.) slope = max(slope, 1.875 * relief / ramps.y);
    return max(stock, -cut / (1. + slope));
}
