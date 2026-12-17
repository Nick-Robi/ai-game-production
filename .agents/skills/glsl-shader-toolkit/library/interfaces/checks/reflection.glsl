// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-checks-reflection
// Assemble the tumbler camera shader with its main renamed, then append this file.
// Disable uHasReceiver and draw 64 x 32. All four channels should be white.
void main() {
    vec2 uv = gl_FragCoord.xy / vec2(64., 32.);
    vec3 origin = vec3(2.1 + uv.x, .6 + uv.y, 1.7);
    vec3 down = normalize(vec3(.1, -1., .3));
    vec3 up = normalize(vec3(.1 + uv.x, .4 + uv.y, .3));
    vec3 table = reflectedPath(origin, down, 0, 1);
    vec3 sky = reflectedPath(origin, up, 0, 1);
    // From just below the waterline a vertical ray crosses only the free
    // surface. The incident and transmitted directions coincide at normal incidence.
    float depth = .04 + .48 * uv.y;
    vec3 start = vec3(0., .79 - depth, 0.);
    vec3 vertical = vec3(0., 1., 0.);
    float ct;
    float F = fresnelPair(1., liquidIOR, ct);
    vec3 expected = exp(-liquidAbsorption * depth) *
                    mix(chartSky(vertical), chartSky(-vertical), F);
    vec3 water = reflectedPath(start, vertical, 2, 1);
    fragColor = vec4(all(lessThan(abs(table - studio(origin, down)), vec3(.00001))),
                     all(lessThan(abs(sky - chartSky(up)), vec3(.00001))),
                     all(lessThan(abs(water - expected), vec3(.00002))), 1.);
}
