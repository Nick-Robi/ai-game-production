// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-checks-experiments
// Append after experiment_common.glsl and the selected scene, in place of
// experiment_render.glsl. Define STUDY to match the scene number.
// Set uTime = 0 except for 23 (1.4) and 25 (pi / .67). White means pass.
out vec4 result;
void main() {
#if STUDY == 22
    bool pass = returned(1.2) > 10. * returned(.70) && returned(2.7) > 10. * returned(2.05) &&
                returned(2.7) < returned(1.2);
#elif STUDY == 23
    bool pass = experiment(vec2(-.53, .10)).r > experiment(vec2(.50, .10)).r;
#elif STUDY == 25
    vec3 direction = vec3(1. / .75, 0., 0.);
    bool pass = experiment(vec2(0.)).g < .10 &&
                abs(illuminatedPath(vec3(0.), direction) - .75) < 1.e-5 &&
                abs(illuminatedPath(vec3(2., 0., 0.), direction) - 1.5) < 1.e-5 &&
                illuminatedPath(vec3(-2., 0., 0.), direction) == 0.;
#elif STUDY == 29
    bool pass = iceRefraction(radians(22.), .012).g > 10. * iceRefraction(radians(17.), .012).g;
#elif STUDY == 32
    bool pass = abs(airy(0.) - 1.) < 1.e-6 && airy(3.831706) < 1.e-8 && airy(5.13562) > .016;
#elif STUDY == 33
    float radius = .00465, moment = 0.;
    for (int j = 0; j < 5; j++) {
        vec2 offset = diskOffset(j, radius);
        moment += dot(offset, offset) / 5.;
    }
    bool pass = abs(moment / (radius * radius) - .5) < 1.e-5;
#elif STUDY == 36
    bool pass =
        all(greaterThan(diffusion(.05, vec3(8.), vec3(.2)), diffusion(.40, vec3(8.), vec3(.2))));
#else
#error Select study 22, 23, 25, 29, 32, 33 or 36.
#endif
    result = vec4(vec3(pass ? 1. : 0.), 1.);
}
