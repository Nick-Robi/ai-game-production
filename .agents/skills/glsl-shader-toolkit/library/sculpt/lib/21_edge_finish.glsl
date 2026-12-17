// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-21-edge-finish
// 21 · Selected edge finish — a machined chamfer or a tangent-radius fillet.
// Box/cylinder distance construction after Inigo Quilez (MIT). See THIRD_PARTY_NOTICES.md.
// Input a,b: signed distances to outward supporting planes (negative in stock).
// cosAngle is the dot product of the unit outward normals. The intersection is
// max(a,b). width is a setback measured ALONG each face for a chamfer, or the
// tool radius for a fillet. roundness=0/1 gives the two exact profiles.
// Parallel or opposed planes do not define an edge. Leave them sharp.
// To apply only to a selected pair, intersect the returned field with the
// remaining stock constraints. Supply locally valid face planes, not a pair
// of unsigned distances to features. Constant-radius straight edges only.
float edgeFinishPair(float a, float b, float cosAngle, float width, float roundness) {
    float sharp = max(a, b);
    if (width <= 0. || abs(cosAngle) >= .9999) return sharp;
    float gram = 1. - cosAngle * cosAngle;
    float chamfer = max(sharp, (a + b + width * sqrt(gram)) / sqrt(2. + 2. * cosAngle));

    // The circle centre lies one radius inside each plane. Only the circular
    // arc between the two plane normals belongs to the machined surface.
    vec2 v = vec2(a, b) + width;
    vec2 weights = (v - cosAngle * v.yx) / gram;
    float fillet = sharp;
    if (min(weights.x, weights.y) > 0.) fillet = sqrt(max(dot(v, weights), 0.)) - width;
    return mix(chamfer, fillet, clamp(roundness, 0., 1.));
}

// Inside corner of a union (sharp field min(a,b)); the fillet adds stock.
float edgeFinishInside(float a, float b, float cosAngle, float width, float roundness) {
    return -edgeFinishPair(-a, -b, cosAngle, width, roundness);
}

// Three mutually perpendicular outward planes meeting at one corner. A round
// corner is an octant tangent to three cylindrical edges. A chamfer is the
// intersection of three equal-setback bevel planes (a pointed, mitred join).
float edgeFinishCorner(vec3 face, float width, float roundness) {
    float sharp = max(face.x, max(face.y, face.z));
    if (width <= 0.) return sharp;
    vec3 q = face + width;
    float fillet = length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.) - width;
    float pairs = max(face.x + face.y, max(face.y + face.z, face.z + face.x));
    float chamfer = max(sharp, (pairs + width) * .7071067812);
    return mix(chamfer, fillet, clamp(roundness, 0., 1.));
}
