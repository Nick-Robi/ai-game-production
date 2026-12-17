// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-16-laser-sheet-billows
// A thin green light sheet scans a rolled density interface.
const int sourceCount = 1;
const vec3 skyLow = vec3(.018, .022, .034), skyHigh = vec3(.035, .049, .072),
           floorTint = vec3(.14, .13, .12);
vec3 domainExtent() {
    return vec3(1.93, 1.37, 1.42);
}
Medium optics(vec3 p) {
    float y = p.y + .14 - .21 * sin(3.9 * p.x + .14 * uTime);
    float x = p.x + .22 * sin(6. * y + .4 * uTime);
    // Roll a local section of the interface around a shear eddy.
    vec2 eddy = vec2(x - .22, y + .03);
    float turn = 3.9 * exp(-4.5 * dot(eddy, eddy));
    eddy = mat2(cos(turn), sin(turn), -sin(turn), cos(turn)) * eddy;
    x = eddy.x + .22;
    y = eddy.y - .03;
    float ripple = .22 * sin(4.2 * x + .2 * uTime) + .10 * sin(7. * x - 3. * y);
    float layer = gaussianProfile((y - ripple) / .15);
    float n = .012 + 2.6 * layer * (.54 + .46 * billow(6. * p));
    return Medium(vec3(n), vec3(.92 * n), vec3(0), .12);
}
Lamp sourceAt(vec3 p, int j) {
    vec3 l = normalize(vec3(-1., .22, -.15));
    float z = p.z - p.x * l.z / l.x;
    float slit = gaussianProfile((z - .35 * sin(.64 * uTime)) / .11);
    return distant(l, vec3(1.1, 130., 14.) * slit);
}
