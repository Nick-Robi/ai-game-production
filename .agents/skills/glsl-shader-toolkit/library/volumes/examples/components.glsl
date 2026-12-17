// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-examples-components
// Series II. Each scene supplies coefficients per scene unit. Emission is
// radiance per unit length; it can remain nonzero in a transparent medium.
out vec4 fragColor;
#ifdef RAYLEIGH_PHASE
// Bound the atmosphere about the planet rather than the studio origin.
vec2 mediumSpan(vec3 o, vec3 d) {
    vec3 q = o - planetCenter;
    float b = dot(q, d), radius = planetRadius + 1.15;
    float h = b * b - dot(q, q) + radius * radius;
    if (h <= 0.)
        return vec2(1., 0.);
    return -b + vec2(-1., 1.) * sqrt(h);
}
float mediumEnvelope(vec3 p) {
    return 1. - smoothstep(.90, 1.15, length(p - planetCenter) - planetRadius);
}
#else
#define mediumSpan volumeSpan
#define mediumEnvelope envelope
#endif
vec3 shadowTo(vec3 p, Lamp lamp, int samples) {
    float end = min(lamp.reach, mediumSpan(p, lamp.dir).y);
    if (end <= 0.)
        return vec3(1.);
    float ds = end / float(samples);
    vec3 tau = vec3(0.);
    for (int j = 0; j < samples; j++) {
        vec3 q = p + lamp.dir * ((float(j) + .5) * ds);
        tau += optics(q).extinction * mediumEnvelope(q) * ds;
    }
    return exp(-tau);
}
vec3 incident(vec3 p, vec3 viewRay, Medium m, int samples) {
    vec3 L = vec3(0.);
    for (int j = 0; j < sourceCount; j++) {
        Lamp lamp = sourceAt(p, j);
        float mu = dot(viewRay, lamp.dir);
#ifdef RAYLEIGH_PHASE
        float phase = 3. * (1. + mu * mu) / (16. * 3.14159265);
#else
        float phase = phaseHG(mu, m.g);
#endif
        L += lamp.irradiance * shadowTo(p, lamp, samples) * phase;
    }
    return L;
}
#ifdef SECOND_ORDER
// Fourteen weighted axis and diagonal directions approximate the spherical integral.
// At each direction integrate the once-scattered light arriving from the cloud.
vec3 secondOrder(vec3 p, vec3 viewRay, float g) {
    vec3 total = vec3(0.);
    for (int axis = 0; axis < 14; axis++) {
        vec3 w = vec3(0.);
        float angularWeight;
        if (axis < 6) {
            w[axis / 2] = (axis % 2 == 0) ? 1. : -1.;
            angularWeight = 1. / 15.;
        } else {
            int corner = axis - 6;
            w = normalize(vec3((corner & 1) == 0 ? -1. : 1., (corner & 2) == 0 ? -1. : 1.,
                               (corner & 4) == 0 ? -1. : 1.));
            angularWeight = .075;
        }
        int steps = uReference != 0 ? 9 : 4;
        float ds = max(0., mediumSpan(p, w).y) / float(steps);
        vec3 T = vec3(1.), incoming = vec3(0.);
        for (int k = 0; k < steps; k++) {
            vec3 q = p + w * ((float(k) + .5) * ds);
            Medium m = optics(q);
            float e = mediumEnvelope(q);
            if (e * m.extinction.x <= .0001)
                continue;
            vec3 t = m.extinction * e;
            incoming += T * segmentWeight(t, ds) * m.scattering * e *
                        incident(q, w, m, uReference != 0 ? 8 : 4);
            T *= exp(-t * ds);
        }
        total += incoming * (12.5663706 * angularWeight) * phaseHG(dot(viewRay, w), g);
    }
    return total;
}
#endif
void main() {
    vec2 uv = (2. * gl_FragCoord.xy - uResolution) / uResolution.y;
    vec3 eye = vec3(.18, .22, 3.95), f = normalize(vec3(0., -.04, 0.) - eye);
    vec3 right = normalize(cross(f, vec3(0, 1, 0)));
    vec3 rd = normalize(2.55 * f + uv.x * right + uv.y * cross(right, f));
    vec2 span = mediumSpan(eye, rd);
    float floorT = rd.y < -.0001 ? (-1. - eye.y) / rd.y : 1.e4;
#if defined(RAYLEIGH_PHASE) || defined(OPEN_SKY)
    floorT = 1.e4;
#endif
    vec3 sky = mix(skyLow, skyHigh, smoothstep(-.18, .52, rd.y)), background = sky;
    if (floorT < 12.) {
        vec3 q = eye + rd * floorT, irradiance = vec3(.13);
        for (int j = 0; j < sourceCount; j++) {
            Lamp lamp = sourceAt(q, j);
            vec2 path = mediumSpan(q, lamp.dir);
            float entry = max(0., path.x);
            vec3 trans = vec3(1.);
            if (path.y > entry && entry < lamp.reach)
                trans = shadowTo(q + entry * lamp.dir,
                                 Lamp(lamp.dir, lamp.reach - entry, lamp.irradiance),
                                 uReference != 0 ? 32 : 12);
            irradiance += lamp.irradiance * trans * max(lamp.dir.y, 0.);
        }
        background = mix(floorTint * irradiance / 3.14159265, sky, smoothstep(3., 12., floorT));
    }
#ifdef RAYLEIGH_PHASE
    vec3 relative = eye - planetCenter;
    float b = dot(relative, rd), h = b * b - dot(relative, relative) + planetRadius * planetRadius;
    if (h > 0.) {
        float planetT = -b - sqrt(h);
        if (planetT > 0. && planetT < floorT) {
            floorT = planetT;
            vec3 surface = eye + rd * planetT;
            Lamp sun = sourceAt(surface, 0);
            float cosine = max(0., dot(normalize(surface - planetCenter), sun.dir));
            background = vec3(.035, .040, .045) *
                         (.08 + sun.irradiance * shadowTo(surface, sun, 32) * cosine / 3.14159265);
        }
    }
#endif
    vec3 T = vec3(1.), direct = vec3(0.), glow = vec3(0.), bounce = vec3(0.);
    float lo = max(0., span.x), hi = min(span.y, floorT);
    if (hi > lo) {
        int count = uReference != 0 ? 144 : 64;
        float ds = (hi - lo) / float(count);
        for (int i = 0; i < count; i++) {
            vec3 p = eye + rd * (lo + (float(i) + .5) * ds);
            Medium m = optics(p);
            float e = mediumEnvelope(p);
            vec3 sigma = m.extinction * e;
            vec3 weight = T * segmentWeight(sigma, ds) * e;
            glow += weight * m.emission;
            if (any(greaterThan(m.scattering, vec3(.00001)))) {
                direct += weight * m.scattering * incident(p, rd, m, uReference != 0 ? 32 : 12);
#ifdef SECOND_ORDER
                bounce += weight * m.scattering * secondOrder(p, rd, m.g);
#endif
            }
            T *= exp(-sigma * ds);
        }
    }
    vec3 L = direct + glow + bounce + T * background;
    if (uDebug == 1) {
        fragColor = vec4(T, 1.);
        return;
    }
    if (uDebug == 2)
        L = direct;
    if (uDebug == 3)
        L = glow;
    if (uDebug == 4)
        L = bounce;
    fragColor = vec4(pow(L / (1. + L), vec3(1. / 2.2)), 1.);
}
