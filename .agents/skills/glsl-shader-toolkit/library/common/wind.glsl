// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-common-wind
#ifndef GLSL_STUDIES_WIND
#define GLSL_STUDIES_WIND

// Steady periodic response of a damped spring to cos(n*phase).
float windSpringHarmonic(float phase, float n) {
    float ratio = n / 3.35;
    float realPart = 1. - ratio * ratio;
    float loss = 2. * .24 * ratio;
    return (realPart * cos(n * phase) + loss * sin(n * phase))
           / (realPart * realPart + loss * loss);
}

// Returns dimensionless bend, axial roll (radians) and dimensionless edge flex.
vec3 windResponse(float seconds, float period, float intensity, float flutterPhase) {
    float strength = clamp(intensity, 0., 1.);
    if (strength == 0. || period <= 0.) return vec3(0.);
    float phase = 6.28318530718 * (mod(seconds, period) / period);
    float gust = .5 - .5 * cos(phase);
    gust *= gust;
    gust *= gust;
    // sin(phase/2)^8, expanded into four harmonics. Each harmonic gets
    // its own amplitude and phase lag, so the stalk recoils on release.
    float bend = (35. - 56.*windSpringHarmonic(phase,1.) + 28.*windSpringHarmonic(phase,2.)
                  - 8.*windSpringHarmonic(phase,3.) + windSpringHarmonic(phase,4.)) / 128.;
    float load = strength * gust;
    float flutter = smoothstep(.18, .76, load);
    return vec3(strength * bend,
                    .16 * load + .43 * flutter * sin(8.*phase + flutterPhase - .55),
                    flutter * sin(8.*phase + flutterPhase - 1.18));
}

vec3 windSample(float seconds, float period, float intensity) {
    return windResponse(seconds, period, intensity, 0.);
}

// Deterministic [0,1) variate. Keep the same persistent ID through reordering/LOD.
float windTrait(highp uint id, highp uint stream) {
    highp uint x = id * 747796405u + stream * 2891336453u + 1u;
    x ^= x >> 16u;
    x *= 2246822519u;
    x ^= x >> 13u;
    x *= 3266489917u;
    x ^= x >> 16u;
    return float(x >> 8u) / 16777216.;
}

// waveVector points downwind, in gust cycles per world unit. Its reciprocal
// magnitude is the distance between fronts. Use the same field for all leaves.
// One period contains one main gust. The envelope repeats after three gusts.
vec3 windInstanceSample(float seconds, float period, float intensity,
                        vec3 restAnchorWorld, vec3 waveVector, highp uint persistentID) {
    if (period <= 0. || intensity <= 0.) return vec3(0.);
    float cycles = mod(seconds, 3. * period) / period - dot(restAnchorWorld, waveVector);
    float envelope = .84 + .16*cos(2.09439510239 * cycles);
    float lag = .035 * (windTrait(persistentID, 0u) - .5);
    float flutterPhase = 6.28318530718 * windTrait(persistentID, 1u);
    vec3 response = windResponse((cycles-lag)*period, period,
                                 clamp(intensity, 0., 1.) * envelope, flutterPhase);
    response.x *= mix(.82, 1.18, windTrait(persistentID, 2u));
    response.yz *= mix(.75, 1.25, windTrait(persistentID, 3u));
    return response;
}

// axis points from the attachment to the free end. direction selects the
// transverse bending direction. A parallel or zero direction uses a stable
// fallback. Frame columns are orthonormal local x, bend direction, and axis.
mat3 windFrame(vec3 axis, vec3 direction) {
    float axisLength = length(axis);
    vec3 z = axisLength > 0.0 ? axis / axisLength : vec3(0., 0., 1.);
    vec3 y = direction - z * dot(direction, z);
    if (dot(y, y) <= 1e-10 * dot(direction, direction)) {
        vec3 ref = abs(z.y) < .9 ? vec3(0., 1., 0.) : vec3(1., 0., 0.);
        y = ref - z * dot(ref, z);
    }
    y = normalize(y);
    return mat3(cross(y, z), y, z);
}

// Scene-wide flow in world units/second, independent of any object response.
// gustiness and eddies are normalized artistic controls. The temporal mean at
// a fixed point is meanVelocity. Wavelength and world positions share units.
struct WindField {
    vec3 meanVelocity;
    vec3 up;
    float period;
    float wavelength;
    float gustiness;
    float eddies;
};

vec3 windVelocity(WindField field, vec3 worldPoint, float seconds) {
    float speed = length(field.meanVelocity);
    if (speed == 0. || field.period <= 0. || field.wavelength <= 0.
        || (field.gustiness <= 0. && field.eddies <= 0.))
        return field.meanVelocity;
    mat3 basis = windFrame(field.meanVelocity, field.up);
    vec3 position = transpose(basis) * worldPoint / field.wavelength;
    float time = mod(seconds, 3. * field.period) / field.period;
    const float tau = 6.28318530718;
    float front = tau * (time - position.z);
    float crest = .5 - .5*cos(front);
    crest *= crest;
    crest *= crest;
    float along = 1. + clamp(field.gustiness, 0., 1.) * (crest - 35./128.);
    // Two transverse waves at different spatial scales. Time harmonics close
    // after three gusts. Sampling in world space keeps their phases coherent.
    float lateral = .32*sin(front/3. + tau*.45*position.y)
                  + .13*sin(2.*front + tau*1.7*position.y);
    float lift = .12*sin(2.*front/3. + tau*.8*position.x)
               + .05*sin(3.*front - tau*1.4*position.x);
    return field.meanVelocity * along + speed * clamp(field.eddies, 0., 1.)
           * (basis[0]*lateral + basis[1]*lift);
}

// Midpoint integration of a passive tracer. A positive dt advances a point;
// negative dt backtraces a density sample. Subdivide large time intervals.
vec3 windAdvect(WindField field, vec3 point, float seconds, float dt) {
    vec3 midpoint = point + (.5*dt) * windVelocity(field, point, seconds);
    return point + dt * windVelocity(field, midpoint, seconds + .5*dt);
}

// Fraction of flow transverse to the attachment axis. Multiply the pose by
// this to fade out transverse bending and twist as flow becomes axial.
float windTransverseLoad(mat3 frame, vec3 direction) {
    float speed = length(direction);
    if (speed == 0.) return 0.;
    return min(1., length(cross(frame[2], direction / speed)));
}

// pose.x is tip displacement in object units, pose.y is tip twist in radians.
// The two ends join constant poses with zero first derivative.
vec2 windSection(float station, float span, vec2 pose) {
    return span > 0. ? pose * smoothstep(0., span, station) : vec2(0.);
}

vec2 windRotate(vec2 p, float angle) {
    float c = cos(angle), s = sin(angle);
    return mat2(c, s, -s, c) * p;
}

vec3 windDeform(vec3 point, vec3 anchor, mat3 frame, float span, vec2 pose) {
    if (span <= 0. || all(equal(pose, vec2(0.)))) return point;
    vec3 p = transpose(frame) * (point - anchor);
    if (p.z <= 0.) return point;
    vec2 section = windSection(p.z, span, pose);
    p.xy = windRotate(p.xy, section.y) + vec2(0., section.x);
    return anchor + frame * p;
}

// Apply the inverse-transpose Jacobian to a unit rest normal. Position and
// normal must be sampled before this deformation, in the same space as frame.
vec3 windDeformNormal(vec3 point, vec3 normal, vec3 anchor, mat3 frame,
                      float span, vec2 pose) {
    if (span <= 0. || all(equal(pose, vec2(0.)))) return normal;
    vec3 p = transpose(frame) * (point - anchor);
    if (p.z <= 0.) return normal;
    float u = clamp(p.z / span, 0., 1.);
    float slope = 6. * u * (1. - u) / span;
    float angle = windSection(p.z, span, pose).y;
    vec2 radial = windRotate(p.xy, angle);
    vec2 shear = slope * (pose.y * vec2(-radial.y, radial.x) + vec2(0., pose.x));
    vec3 n = transpose(frame) * normal;
    n.xy = windRotate(n.xy, angle);
    n.z -= dot(n.xy, shear);
    return normalize(frame * n);
}

vec3 windRestPoint(vec3 point, vec3 anchor, mat3 frame, float span, vec2 pose) {
    if (span <= 0. || all(equal(pose, vec2(0.)))) return point;
    vec3 p = transpose(frame) * (point - anchor);
    if (p.z <= 0.) return point;
    vec2 section = windSection(p.z, span, pose);
    p.xy = windRotate(p.xy - vec2(0., section.x), -section.y);
    return anchor + frame * p;
}

// Conservative isotropic padding for an object-space rest AABB.
// radius bounds rest geometry's transverse distance from the anchor axis.
float windPaddingRadius(float radius, vec2 pose) {
    return abs(pose.x) + max(0., radius) * min(2., abs(pose.y));
}

// queryRadius bounds transverse distance over the entire marched WORLD
// region (in the same coordinate system as the anchor), including empty space.
float windMarchScale(float queryRadius, float span, vec2 pose) {
    if (span <= 0.) return 1.;
    float shear = (1.5 / span) * (abs(pose.x)
                + abs(pose.y) * (max(0., queryRadius) + abs(pose.x)));
    return 2. / (sqrt(4. + shear * shear) + shear);
}
#endif
