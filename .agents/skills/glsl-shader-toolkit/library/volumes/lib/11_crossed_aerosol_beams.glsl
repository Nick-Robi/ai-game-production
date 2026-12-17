// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-11-crossed-aerosol-beams
// Two independently attenuated cones cross in a dilute aerosol.
const int sourceCount = 2;
const vec3 skyLow = vec3(.018, .022, .034), skyHigh = vec3(.035, .049, .072),
           floorTint = vec3(.14, .13, .12);
vec3 domainExtent() {
    return vec3(1.93, 1.37, 1.42);
}
Medium optics(vec3 p) {
    float n = .35 + .25 * billow(3. * p + vec3(0, .12 * uTime, 0));
    float ribbon =
        gaussianProfile((p.y + .12 + .31 * sin(3.2 * p.x + 1.7 * p.z + .28 * uTime)) / .15);
    n = .30 * n + ribbon * (.4 + 1.1 * billow(5. * p));
    return Medium(vec3(n), vec3(.95, .94, .91) * n, vec3(0), .27);
}
Lamp sourceAt(vec3 p, int j) {
    bool left = j == 0;
    vec3 o = left ? vec3(-1.6, .9, -.24) : vec3(1.6, .88, -.12);
    vec3 v = o - p;
    float r = max(length(v), .001);
    vec3 aim = normalize(vec3(left ? 1. : -1., -.56 + .13 * sin(.6 * uTime + float(j)), .15));
    float cone = smoothstep(.978, .993, dot(-v / r, aim));
    return Lamp(v / r, r, (left ? vec3(42., 12., 3.) : vec3(3., 22., 45.)) * cone / (.18 + r * r));
}
