// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-examples-experiment-render
// Scene output is linear radiance. Apply the same exposure curve across studies.
out vec4 fragColor;
void main() {
    vec2 uv = (2. * gl_FragCoord.xy - uResolution) / uResolution.y;
    vec3 L = max(experiment(uv), vec3(0.));
    fragColor = vec4(pow(L / (1. + L), vec3(1. / 2.2)), 1.);
}
