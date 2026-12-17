// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-18-mist-against-backdrop
// A cool backlight and warm side light reveal the two layers of a low mist bank.
const int sourceCount = 2;
const vec3 skyLow = vec3(.018, .022, .034), skyHigh = vec3(.035, .049, .072),
           floorTint = vec3(.14, .13, .12);
vec3 domainExtent() {
    return vec3(1.93, 1.37, 1.42);
}
Medium optics(vec3 p) {
    float front = gaussianProfile((p.z - .43) / .32) *
                  gaussianProfile((p.y + .28 + .14 * sin(3. * p.x)) / .32);
    float rear = gaussianProfile((p.z + .55) / .36) *
                 gaussianProfile((p.y - .13 - .22 * cos(2.6 * p.x + .3 * uTime)) / .38);
    float gap = gaussianProfile((p.x - .12 - .44 * sin(2.8 * p.y + .21 * uTime)) / .39);
    float n = (front * (1. - .91 * gap) + 1.5 * rear) *
              (.52 + 1.2 * billow(4. * p + vec3(.10 * uTime, 0, 0)));
    return Medium(vec3(n), vec3(.96 * n), vec3(0), .54);
}
Lamp sourceAt(vec3 p, int j) {
    if (j == 0)
        return distant(vec3(.25, .35, -1.), vec3(2.4, 5.6, 12.));
    return distant(vec3(-.88, .35, .2), vec3(13., 4., 1.2));
}
