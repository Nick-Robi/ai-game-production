// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-checks-tumbler
// Assemble with the half-filled tumbler and transport.glsl. 64 x 32 RGBA8.
out vec4 fragColor;
void main() {
    float eta = 1. / 1.515, ct;
    float normalF = fresnelPair(1., eta, ct);
    bool fresnelOK = abs(normalF - pow((1. - eta) / (1. + eta), 2.)) < 1e-6;
    float ci = gl_FragCoord.x / 64.;
    float reflectance = fresnelPair(ci, 1.515, ct);
    bool tir = (1.515 * 1.515 * (1. - ci * ci) > 1.) ? reflectance == 1. : reflectance < 1.;
    // Normal ray at different positions well inside the lip. Check actual
    // ordered material crossings and their heights, including the wet profile.
    float r = .35 * gl_FragCoord.x / 64., phi = 6.2831853 * gl_FragCoord.y / 32.;
    vec3 o = vec3(r * cos(phi), 2., r * sin(phi)), d = vec3(0., -1., 0.);
    bool sequence = true, heights = true;
    int medium = 0;
    for (int i = 0; i < 3; i++) {
        float t;
        vec3 n;
        int next;
        if (!crossing(o, d, medium, t, next, n)) {
            sequence = false;
            break;
        }
        o += d * t;
        sequence = sequence && next == (i == 0 ? 2 : (i == 1 ? 1 : 0));
        float top = .79 + .045 * exp(-(.67 - .056 + .073 * o.y - r) / .055);
        heights = heights && abs(o.y - (i == 0 ? top : (i == 1 ? .13 : .005))) < .0001;
        o += d * .001;
        medium = next;
    }
    // A side ray below the waterline must see both walls and the water.
    o = vec3(0., .25 + .36 * gl_FragCoord.y / 32., 2.);
    d = vec3(0., 0., -1.);
    medium = 0;
    for (int i = 0; i < 4; i++) {
        float t;
        int next;
        vec3 n;
        int expected = (i == 3) ? 0 : (i == 1 ? 2 : 1);
        if (!crossing(o, d, medium, t, next, n) || next != expected) {
            sequence = false;
            break;
        }
        o += d * (t + .001);
        medium = next;
    }
    fragColor = vec4(fresnelOK, tir, sequence, heights);
}
