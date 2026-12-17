// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-examples-receiver-frag
in vec3 packet;
out vec4 fragColor;
void main() {
    vec2 q = 2. * gl_PointCoord - 1.;
    float w = max(0., 1. - dot(q, q));
    fragColor = vec4(packet * (3. / (3.14159265 * 6.25)) * w * w, 0.);
}
