// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-checks-emission
// Append to 00_common.glsl. Render 64 x 32 to an unblended RGBA8 target.
vec3 domainExtent() { return vec3(1.); }
out vec4 fragColor;
void main() {
    float distance = gl_FragCoord.y / 16.;
    // Include vacuum, optically thin and absorbing channels in every pixel.
    vec3 sigma = vec3(0., 1.e-5, .12 + gl_FragCoord.x / 20.);
    float halfDistance = .5 * distance;
    vec3 weights = segmentWeight(sigma, distance);
    vec3 halves = segmentWeight(sigma, halfDistance) * (1. + exp(-sigma * halfDistance));
    vec3 expected = vec3(distance, distance * (1. - .5 * sigma.y * distance),
                         (1. - exp(-sigma.z * distance)) / sigma.z);
    fragColor = vec4(lessThan(abs(weights - expected), vec3(1.e-5)),
                     all(lessThan(abs(halves - weights), vec3(1.e-5))));
}
