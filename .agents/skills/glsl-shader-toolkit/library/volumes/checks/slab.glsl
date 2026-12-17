// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-checks-slab
// Assemble after volumes/lib/00_common.glsl. Render 64 x 32 RGBA8.
vec3 domainExtent() {
    return vec3(1.);
}
out vec4 fragColor;
void main() {
    float sigma = gl_FragCoord.x * .045, depth = gl_FragCoord.y * .065;
    float ds = depth / 32., T = 1., L = 0.;
    for (int i = 0; i < 32; i++) {
        float tr = segmentTransmission(sigma, ds);
        L += T * (1. - tr) * .71;
        T *= tr;
    }
    float expected = exp(-sigma * depth);
    float g = .64 * (gl_FragCoord.x / 64.);
    float integral = 0.;
    for (int i = 0; i < 256; i++)
        integral += phaseHG(-1. + (float(i) + .5) / 128., g) * 12.5663706 / 256.;
    fragColor = vec4(abs(T - expected) < 1e-5, abs(L - .71 * (1. - expected)) < 1e-5,
                     abs(integral - 1.) < .001, 1.);
}
