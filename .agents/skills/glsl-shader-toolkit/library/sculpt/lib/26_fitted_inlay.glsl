// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-lib-26-fitted-inlay
// 26 · Inlay — two independently queryable solids from one closed outline.
// z is signed distance above a selected face, outline < 0 in the design.
// bedDepth locates the seat; top is the insert height relative to the
// uncut face (negative/recessed, zero/flush, positive/proud). clearance
// is the PER-SIDE fit allowance. Positive islands in the design are holes.
// For an assembly use d and material (0 host, 1 insert). For an exploded
// view or separate fabrication evaluate host and insert independently.
// Seat strictly within the stock and restrict the chart to the working face.
struct FittedInlay {
    float d;
    float host;
    float insert;
    int material;
};
FittedInlay fittedInlay(float stock, float outline, float z, float bedDepth, float top,
                        float clearance) {
    if (bedDepth <= 0.) return FittedInlay(stock, stock, 1e20, 0);
    float cavity = max(outline, -z - bedDepth);
    float host = max(stock, -cavity);
    if (top <= -bedDepth) return FittedInlay(host, host, 1e20, 0);
    float side = outline + max(clearance, 0.);
    float insert = max(side, max(z - top, -z - bedDepth));
    // The shared bottom (and zero-clearance side) is an internal interface.
    // Construct the exterior by trimming stock only in the actual void,
    // then union the protruding portion. min(host,insert) alone leaves a
    // spurious zero sheet where both solids meet.
    float voidField = max(cavity, min(top - z, -side));
    if (clearance <= 0.) voidField = max(cavity, top - z);
    float exterior = min(max(stock, -voidField), insert);
    int material = (side <= 0. && z >= -bedDepth && z <= max(0., top) + 1e-5) ? 1 : 0;
    if (insert < host) material = 1;
    return FittedInlay(exterior, host, insert, material);
}
