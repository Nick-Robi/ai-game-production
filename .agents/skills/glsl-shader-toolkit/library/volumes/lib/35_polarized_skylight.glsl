// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-35-polarized-skylight
// Polarized skylight
vec3 experiment(vec2 uv) {
    vec3 ray = normalize(vec3(1.12 * uv, 1.)), sun = normalize(vec3(.94, .35, .17));
    float mu = dot(ray, sun);
    vec3 field = cross(ray, sun);
    vec3 up = normalize(vec3(0., 1., 0.) - ray * ray.y), right = cross(up, ray);
    float axis = .63 * uTime;
    vec3 filterAxis = cos(axis) * up + sin(axis) * right;
    // Rayleigh intensity I=1+mu^2; the polarized portion has magnitude 1-mu^2.
    float transmitted = mu * mu + sq(dot(field, filterAxis));
    float horizon = exp(-2.5 * max(0., uv.y + .55));
    float glass = sphereMask(uv, .76);
    vec3 sky = vec3(.16, .40, .91);
    vec3 haze = horizon * vec3(.13, .11, .10);
    vec3 filtered = transmitted * sky + .5 * haze;
    vec3 image = mix((1. + mu * mu) * sky + haze, filtered, glass);
    float rim = bell(length(uv) - .745, .006);
    float notch = pow(abs(dot(normalize(uv + vec2(1.e-7)), vec2(sin(axis), cos(axis)))), 90.);
    image += rim * notch * vec3(.72, .55, .31);
    return mix(image, vec3(.024, .027, .031), bell(length(uv) - .77, .009));
}
