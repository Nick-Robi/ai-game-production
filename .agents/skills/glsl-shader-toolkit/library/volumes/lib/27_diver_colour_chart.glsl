// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-27-diver-colour-chart
// Diver colour chart
vec3 experiment(vec2 uv) {
    float depth = 2.7 + 2.4 * sin(.48 * uTime);
    vec3 k = vec3(.66, .21, .072), ambient = exp(-k * depth);
    vec3 fog = vec3(.012, .13, .20) * (.75 + .25 * billow(vec3(uv * 4., .10 * uTime)));
    vec2 cell = (uv + vec2(.96, .54)) / vec2(.32, .36);
    if (any(lessThan(cell, vec2(0.))) || any(greaterThanEqual(cell, vec2(6, 3))))
        return fog;
    const vec3 chips[6] = vec3[6](vec3(.9, .065, .025), vec3(.88, .45, .03), vec3(.74, .87, .05),
                                  vec3(.08, .66, .23), vec3(.03, .48, .76), vec3(.65, .12, .62));
    vec3 base = chips[int(cell.x)] * (.40 + .29 * floor(cell.y));
    if (cell.y < 1.)
        base = vec3(.05 + .15 * floor(cell.x));
    vec2 edge = min(fract(cell), 1. - fract(cell));
    base = mix(vec3(.045), base, smoothstep(.014, .045, min(edge.x, edge.y)));
    vec3 v = vec3(uv - vec2(.70 * sin(.59 * uTime), .20), .39);
    float dist = length(v);
    float power = smoothstep(-.32, .32, cos(.70 * uTime));
    vec3 lamp = 1.1 * power * exp(-k * dist) * max(0., v.z / dist) / (.19 + dist * dist);
    vec3 cameraT = exp(-k * .36);
    return fog * (1. - cameraT) + base * (ambient + lamp) * cameraT;
}
