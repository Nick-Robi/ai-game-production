// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-examples-receiver-vert
// N*N GL_POINTS. uGrid=N, uMapSize=width of square additive float target.
uniform int uGrid;
uniform float uMapSize;
out vec3 packet;
void main() {
    int ix = gl_VertexID % uGrid, iy = gl_VertexID / uGrid;
    vec2 seed = ((vec2(ix, iy) + .5) / float(uGrid) - .5) * 5.6;
    vec3 d = -sunDirection(), o = vec3(seed.x, 0., seed.y) - 3.8 * d;
    vec3 energy = vec3(1.);
    int medium = 0, band = 1;
    if (dispersive) {
        band = (ix + 2 * iy) % 3;
        energy = vec3(0.);
        energy[band] = 3.;
    }
    bool touched = false, escaped = false;
    for (int i = 0; i < 18; i++) {
        float t;
        int next;
        vec3 n;
        if (!crossing(o, d, medium, t, next, n)) {
            escaped = medium == 0;
            break;
        }
        touched = true;
        energy *= exp(-absorption(medium) * t);
        vec3 p = o + d * t;
        float ct, eta = ior(medium, band) / ior(next, band);
        float F = fresnelPair(clamp(-dot(d, n), 0., 1.), eta, ct);
        if (F >= 1.) {
            d = reflect(d, n);
            o = p + n * .00075;
        } else {
            d = refract(d, n, eta);
            medium = next;
            o = p - n * .00075;
            energy *= 1. - F;
        }
    }
    gl_PointSize = 5.;
    gl_Position = vec4(2., 2., 0., 1.);
    packet = vec3(0.);
    if (touched && escaped && d.y < -.0001) {
        vec2 land = o.xz - d.xz * (o.y / d.y);
        gl_Position = vec4(land / 2.8, 0., 1.);
        packet = energy * pow(uMapSize / float(uGrid), 2.);
    }
}
