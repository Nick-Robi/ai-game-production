// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-22-local-scrape
// 22 · Local planar scrape — a finite flat-ended tool with a rounded rim.
// Box/cylinder distance construction after Inigo Quilez (MIT). See THIRD_PARTY_NOTICES.md.
// toolPoint is in an orthonormal tool frame. XY lies in the finished plane;
// +Z points out of the stock. radius is the outer footprint; the exactly
// planar land extends to radius - shoulder. reach limits the tool on +Z:
// an overhanging wall beyond reach survives. Place the plane at the desired
// depth. Pass the previous stock field to compose another stroke.
// Returns intersection(stock, complement(tool)), a 1-Lipschitz field when
// stock is 1-Lipschitz. A positive shoulder rounds both ends of the tool.
float localScrape(float stock, vec3 toolPoint, float radius, float reach, float shoulder) {
    if (radius <= 0. || reach <= 0.) return stock;
    float r = clamp(shoulder, 0., min(radius, .5 * reach));
    vec2 q = vec2(length(toolPoint.xy) - radius, abs(toolPoint.z - .5 * reach) - .5 * reach) + r;
    float tool = length(max(q, 0.)) + min(max(q.x, q.y), 0.) - r;
    return max(stock, -tool);
}

// Translate the same cutter along its local X axis. halfTravel measures the
// distance from the stroke centre to each cap centre. Its swept planar land
// has straight sides, two round ends, and the same bounded axial reach.
float localScrapeStroke(float stock, vec3 toolPoint, float halfTravel, float radius, float reach,
                        float shoulder) {
    float travel = max(halfTravel, 0.);
    toolPoint.x -= clamp(toolPoint.x, -travel, travel);
    return localScrape(stock, toolPoint, radius, reach, shoulder);
}
