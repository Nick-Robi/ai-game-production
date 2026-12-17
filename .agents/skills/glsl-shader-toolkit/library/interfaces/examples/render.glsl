// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-examples-render
uniform vec2 uResolution;
uniform sampler2D uReceiver;
uniform bool uHasReceiver;
uniform int uDebug;
out vec4 fragColor;
vec3 studio(vec3 o, vec3 d) {
    if (d.y >= -.0001)
        return chartSky(d);
    vec3 p = o - d * (o.y / d.y);
    vec2 cell = abs(fract(p.xz * 1.1 + .5) - .5);
    float rule = 1. - smoothstep(.009, .025, min(cell.x, cell.y));
    float range = 1. - smoothstep(1.7, 4.1, length(p.xz));
    float sweep = exp(-.28 * dot(p.xz - vec2(-1., -.9), p.xz - vec2(-1., -.9)));
    vec3 stone = mix(vec3(.027, .049, .070), vec3(.16, .24, .27), sweep);
    stone += vec3(.15, .14, .105) * range * rule;
    float t;
    int other;
    vec3 n;
    bool shade = crossing(p + vec3(0, .001, 0), sunDirection(), 0, t, other, n);
    vec3 illum = vec3(.23, .31, .40) + (shade ? 0. : 1.) * vec3(1.22, 1.10, .91);
    vec2 uv = p.xz / 5.6 + .5;
    if (uHasReceiver && all(greaterThan(uv, vec2(0))) && all(lessThan(uv, vec2(1))))
        illum += vec3(1.22, 1.10, .91) * texture(uReceiver, uv).rgb;
    return mix(stone * illum, chartSky(d), smoothstep(3., 14., length(p.xz)));
}
// Follow a first-generation reflected branch through the actual specimen.
// Later ordinary reflections in this secondary path use the studio environment;
// total internal reflections continue on the same path without losing energy.
uniform bool uFastReflection;
vec3 reflectedPath(vec3 o, vec3 d, int medium, int band) {
    vec3 throughput = vec3(1.), result = vec3(0.);
    for (int j = 0; j < 12; j++) {
        float t;
        int next;
        vec3 n;
        if (!crossing(o, d, medium, t, next, n)) {
            if (medium == 0)
                result += throughput * studio(o, d);
            break;
        }
        throughput *= exp(-absorption(medium) * t);
        float ct, eta = ior(medium, band) / ior(next, band);
        float F = fresnelPair(clamp(-dot(d, n), 0., 1.), eta, ct);
        vec3 p = o + t * d;
        if (F >= 1.) {
            d = reflect(d, n);
            o = p + n * .00075;
        } else {
            result += throughput * F * chartSky(reflect(d, n));
            throughput *= 1. - F;
            d = refract(d, n, eta);
            medium = next;
            o = p - n * .00075;
        }
    }
    return result;
}
vec3 cameraPath(vec3 o, vec3 d, int band, out int count) {
    int medium = 0;
    vec3 weight = vec3(1.), radiance = vec3(0.);
    count = 0;
    for (int i = 0; i < 18; i++) {
        float t;
        int next;
        vec3 n;
        if (!crossing(o, d, medium, t, next, n)) {
            if (medium == 0 && uDebug != 2)
                radiance += weight * studio(o, d);
            break;
        }
        count++;
        weight *= exp(-absorption(medium) * t);
        float ct, eta = ior(medium, band) / ior(next, band);
        float F = fresnelPair(clamp(-dot(d, n), 0., 1.), eta, ct);
        vec3 p = o + t * d;
        if (F >= 1.) {
            d = reflect(d, n);
            o = p + .00075 * n;
        } else {
            vec3 r = reflect(d, n);
            if (F > 0.) {
                vec3 reflected =
                    uFastReflection ? chartSky(r) : reflectedPath(p + .00075 * n, r, medium, band);
                radiance += weight * F * reflected;
            }
            weight *= 1. - F;
            d = refract(d, n, eta);
            medium = next;
            o = p - .00075 * n;
        }
    }
    return radiance;
}
void main() {
    vec3 eye = vec3(1.82, cameraSetup.z, 3.30), f = normalize(vec3(0., cameraSetup.x, 0.) - eye);
    vec3 right = normalize(cross(f, vec3(0, 1, 0)));
    vec2 uv = (2. * gl_FragCoord.xy - uResolution) / uResolution.y;
    vec3 d = normalize(uv.x * right + uv.y * cross(right, f) + cameraSetup.y * f);
    int count;
    vec3 L = cameraPath(eye, d, 1, count);
    if (dispersive) {
        int nr, nb;
        L.r = cameraPath(eye, d, 0, nr).r;
        L.b = cameraPath(eye, d, 2, nb).b;
    }
    if (uDebug == 1) {
        fragColor = vec4(vec3(float(count) / 18.), 1.);
        return;
    }
    fragColor = vec4(pow(L / (1. + L), vec3(1. / 2.2)), 1.);
}
