// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-12-chromatic-extinction-cells
// Two absorbing columns overlap in projection. The crossing multiplies their RGB transmissions.
const int sourceCount = 1;
const vec3 skyLow = vec3(.48, .55, .61), skyHigh = vec3(.75, .83, .92),
           floorTint = vec3(.14, .13, .12);
vec3 domainExtent() {
    return vec3(1.93, 1.37, 1.42);
}
Medium optics(vec3 p) {
    float a = length((p - vec3(-.31, 0., .23)) / vec3(.58, .94, .34));
    float b = length((p - vec3(.33, 0., -.24)) / vec3(.60, .94, .34));
    // Preserve smooth cell boundaries while exposing internal concentration fronts.
    float front = .52 + .48 * smoothstep(-.26, .16, p.y + .20 * sin(3. * p.z + .24 * uTime));
    float rear = .55 + .45 * smoothstep(-.25, .20, -p.y + .20 * cos(3. * p.x));
    vec3 k = front * vec3(.24, 2.9, 3.7) * (1. - smoothstep(.91, 1., a)) +
             rear * vec3(3.4, 1.1, .18) * (1. - smoothstep(.91, 1., b));
    return Medium(k, .08 * k, vec3(0), 0.);
}
Lamp sourceAt(vec3 p, int j) {
    return distant(vec3(-.4, 1., -.5), vec3(6.));
}
