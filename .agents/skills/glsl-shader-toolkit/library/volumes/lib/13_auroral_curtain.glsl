// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-13-auroral-curtain
// A folded emissive sheet with oxygen-green lower folds and a red upper fringe.
#define OPEN_SKY
const int sourceCount = 0;
const vec3 skyLow = vec3(.0016, .003, .012), skyHigh = vec3(.005, .014, .036),
           floorTint = vec3(.14, .13, .12);
vec3 domainExtent() {
    return vec3(1.93, 1.37, 1.42);
}
Medium optics(vec3 p) {
    float z = .48 * sin(2.9 * p.x + .52 * sin(.36 * uTime)) + .18 * sin(6. * p.x - .2 * uTime);
    float sheet = gaussianProfile((p.z - z) / .055);
    float fold = z + .28 + .12 * sin(5. * p.x - .32 * uTime);
    sheet += .42 * gaussianProfile((p.z - fold) / .075);
    float bottom = -.43 + .17 * sin(3.5 * p.x + .3 * uTime);
    float h = p.y - bottom;
    float band = smoothstep(-.05, .08, h) * exp(-2.4 * max(h, 0.));
    float rays =
        .27 + .73 * pow(.5 + .5 * sin(54. * p.x + 3.4 * grain(vec3(p.x * 9., h * .9, .22 * uTime)) +
                                      5. * sin(6.3 * p.x) + uTime),
                        2.);
    vec3 emission = mix(vec3(.09, 4.3, 1.4), vec3(2.8, .25, .60), smoothstep(.41, .94, h));
    return Medium(vec3(.055 * sheet), vec3(0), 10. * emission * sheet * band * rays, 0.);
}
Lamp sourceAt(vec3 p, int j) {
    return distant(vec3(0, 1, 0), vec3(0));
}
