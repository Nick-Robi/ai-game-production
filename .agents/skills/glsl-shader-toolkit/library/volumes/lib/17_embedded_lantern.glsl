// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-17-embedded-lantern
// A finite warm source shines through the near and far walls of a heterogeneous hollow shell.
const int sourceCount = 1;
const vec3 skyLow = vec3(.018, .022, .034), skyHigh = vec3(.035, .049, .072),
           floorTint = vec3(.14, .13, .12);
vec3 domainExtent() {
    return vec3(1.93, 1.37, 1.42);
}
Medium optics(vec3 p) {
    float r = length((p - vec3(0, .03, 0)) / vec3(1.03, .86, .82));
    float polar = atan(p.z, p.x + .00001);
    float rib = .5 + .5 * cos(12. * polar + .22 * sin(4. * p.y));
    r += .037 * rib;
    float wall = smoothstep(.61, .73, r) * (1. - smoothstep(.90, 1.04, r));
    float fibres = billow(p * 8. + vec3(.1 * uTime, 0, 0));
    float n = wall * (.38 + 4.3 * fibres * fibres + 2.4 * pow(rib, 6.));
    return Medium(vec3(.90, 1.32, 1.9) * n, vec3(.82, .87, .88) * n, vec3(0), .32);
}
Lamp sourceAt(vec3 p, int j) {
    vec3 v = vec3(.26 * sin(uTime * .55), .12, .05) - p;
    float r = max(length(v), .001);
    return Lamp(v / r, r, vec3(36., 17., 6.) / (.075 + r * r));
}
