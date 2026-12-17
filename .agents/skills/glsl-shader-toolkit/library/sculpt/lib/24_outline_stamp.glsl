// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-24-outline-stamp
// 24 · Emboss / deboss a closed signed outline on a selected face.
// outline < 0 inside ink. Positive islands within ink stay open (counters).
// face is normal height from the support surface. Supply an oriented chart
// covering the chosen face only. amount is signed: raised > 0, pressed < 0.
// draft is inward run per unit rise. shoulder blends cap into wall; it is
// limited by feature height. backing is available thickness before the back
// face, less any required residual wall. It limits a deboss, and also limits
// overlap of raised work with the base. All lengths are in model units.
// On curved faces the chart must remain one-to-one throughout the relief.
float outlineStamp(float stock, float outline, float face, float amount, float draft, float shoulder,
                   float backing) {
    if (amount == 0. || backing <= 0.) return stock;
    float height = amount > 0. ? amount : min(-amount, backing);
    float axial = amount > 0. ? face : -face;
    float taper = max(draft, 0.);
    float wall = (outline + taper * max(axial, 0.)) / sqrt(1. + taper * taper);
    float cap = axial - height;
    float r = clamp(shoulder, 0., height);
    float body = max(wall, cap);
    if (r > 0.) {
        float t = max(1. - abs(wall - cap) / r, 0.);
        body += .25 * r * t * t;
    }
    // For an emboss, root the die below the support. For a deboss the tool
    // opens through the front surface, so no cap there can leave a membrane.
    if (amount > 0.) return min(stock, max(body, -axial - min(backing, height)));
    return max(stock, -body);
}
