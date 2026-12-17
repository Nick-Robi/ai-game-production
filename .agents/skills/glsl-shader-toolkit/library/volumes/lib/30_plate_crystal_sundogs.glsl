// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-30-plate-crystal-sundogs
// Plate crystal sundogs
vec3 experiment(vec2 uv) {
    vec2 slope = .51 * (uv - vec2(0., -.09));
    float elevation = atan(slope.y, sqrt(1. + sq(slope.x)));
    float spread = .015 + .045 * (.5 + .5 * sin(.62 * uTime));
    float ice = .56 + .75 * grain(vec3(uv.x * 3., uv.y * 12., .13 * uTime));
    vec3 dog =
        ice * iceRefraction(abs(atan(slope.x)), .008) * bell(elevation, spread) * (.028 / spread);
    return daylight(uv) * vec3(.97, .70, .57) + dog * vec3(.95, .64, .34) +
           vec3(8., 4., 1.5) * bell(length(slope), .012);
}
