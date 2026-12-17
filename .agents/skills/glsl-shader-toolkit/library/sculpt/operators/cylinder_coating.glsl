// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-operators-cylinder-coating
// Cylinder axis is local Y. Chart X is arc length measured from +Z toward
// +X, chart Y is axial height. Endpoints use unwrapped arc lengths; one
// segment may span up to one circumference. Subdivide longer paths.
float chartSegment(vec2 q, vec2 a, vec2 b) {
    vec2 ab = b-a;
    float u = clamp(dot(q-a,ab)/max(dot(ab,ab),1e-20),0.,1.);
    return length(q-a-u*ab);
}

float cylinderStroke(vec3 p, float radius, vec2 a, vec2 b) {
    float wrap = 6.28318530718*radius;
    float arc = dot(p.xz,p.xz)>0. ? radius*atan(p.x,p.z) : 0.;
    float middle = .5*(a.x+b.x);
    vec2 q = vec2(middle + mod(arc-middle+.5*wrap,wrap)-.5*wrap,p.y);
    vec2 period = vec2(wrap,0.);
    return min(chartSegment(q,a,b), min(chartSegment(q-period,a,b),chartSegment(q+period,a,b)));
}

// Include profile_engrave.glsl first. Use on the lateral surface of positive
// radius stock. Scaling the cutter bounds angular stretch above the floor.
float engraveCylinder(vec3 p, float stock, float radius, vec2 a, vec2 b,
                      float depth, int profile, float bitRadius, float halfAngle) {
    if (depth <= 0. || depth >= radius) return stock;
    float h = length(p.xz)-radius;
    float radial = cylinderStroke(p,radius,a,b);
    float carved = profileEngrave(-1.e20,radial,h,depth,profile,bitRadius,halfAngle);
    return max(stock,carved*((radius-depth)/radius));
}

// Signed exterior field of the coated solid, zero at the outer surface.
// chip is a signed surface-chart outline, negative where enamel is missing.
// thickness is the coating depth, bevel is the horizontal setback at the rim.
// Result x is the assembled field; result y is 0 enamel or 1 substrate.
vec2 chippedCoating(float outer, float chip, float thickness, float bevel) {
    if (thickness <= 0.) return vec2(outer,1.);
    float substrate = outer+thickness;
    float slope = max(bevel,0.)/thickness;
    float wall = (-chip+slope*substrate)/sqrt(1.+slope*slope);
    float enamel = max(outer,wall);
    return vec2(min(substrate,enamel),float(substrate<=enamel));
}
