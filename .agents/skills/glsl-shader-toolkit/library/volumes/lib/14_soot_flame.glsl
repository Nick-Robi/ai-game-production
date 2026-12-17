// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-14-soot-flame
// Hot emitting filaments and a cooler, absorbing soot cap share the same ray.
const int sourceCount = 1;
const vec3 skyLow = vec3(.018, .022, .034), skyHigh = vec3(.035, .049, .072),
           floorTint = vec3(.14, .13, .12);
vec3 domainExtent() {
    return vec3(1.93, 1.37, 1.42);
}
Medium optics(vec3 p) {
    float h = clamp(p.y + .95, 0., 2.);
    vec2 q = p.xz - vec2(.15 * sin(4. * h + .8 * uTime), .07 * sin(5. * h));
    float width = .11 + .24 * sin(1.55 * min(h, 1.9));
    float noise = billow(p * 5. - vec3(0, .65 * uTime, 0));
    float plume = smoothstep(-.35, .36, 1. - length(q) / width + 1.7 * (noise - .5));
    float flame = plume * (1. - smoothstep(.28, 1.44, h + .42 * (.5 - noise)));
    float soot = plume * smoothstep(.45, 1.15, h) * (1. - smoothstep(1.55, 2., h));
    float edge = gaussianProfile((length(q) / width - .72 - .36 * (noise - .5)) / .24);
    flame *= .32 + 1.40 * edge;
    vec3 fire = mix(vec3(6.8, 2.7, .42), vec3(3., .43, .055), smoothstep(.10, .93, h));
    return Medium(vec3(3. * soot + .72 * flame), vec3(.82 * soot),
                  fire * flame * (.4 + 1.6 * noise), .34);
}
Lamp sourceAt(vec3 p, int j) {
    return distant(vec3(-.65, .55, -.35), vec3(8., 10., 12.));
}
