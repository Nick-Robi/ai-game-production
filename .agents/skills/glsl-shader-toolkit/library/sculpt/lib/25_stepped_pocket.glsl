// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-25-stepped-pocket
// 25 · Pocket and rebate — two nesting cutter footprints on one face.
// Box/cylinder distance construction after Inigo Quilez (MIT). See THIRD_PARTY_NOTICES.md.
// Rounded-rectangle outline for a pocket machined with a round end mill.
// b gives OUTER half-sizes. Radius 0 yields a square design corner.
float pocketRectangle(vec2 p, vec2 b, float radius) {
    float r = clamp(radius, 0., max(min(b.x, b.y), 0.));
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - r;
}
// outline < 0 in the outer pocket. z = 0 on the uncut face, +out.
// firstDepth controls the ledge, floorDepth the final floor (total depth).
// ledge is the inward offset to the deep pocket. Narrow regions of the
// outline naturally lose the deep tier. Pass a depth <= stock thickness
// minus the desired back wall for a blind cut. Constant offsets/levels
// preserve a conservative step bound in an orthonormal surface chart.
float steppedPocket(float stock, float outline, float z, float firstDepth, float floorDepth,
                    float ledge) {
    float cutter = 1e20;
    if (firstDepth > 0.) cutter = max(outline, -z - firstDepth);
    if (floorDepth > 0.) cutter = min(cutter, max(outline + max(ledge, 0.), -z - floorDepth));
    if (max(firstDepth, floorDepth) <= 0.) return stock;
    return max(stock, -cutter);
}
