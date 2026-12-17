// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-examples-tool-studies
// Assembly and render controls are in sculpt/TOOLS.md.
// This fragment-stage example uses the common library's noise for finishes.
uniform vec2 uResolution;
uniform int uView;           // 0 hero, 1 grazing, 2 cutaway, 3 close-up
uniform float uLightAzimuth; // radians around the vertical axis
out vec4 fragColor;

vec2 nearerTool(vec2 a, vec2 b) {
    return a.x < b.x ? a : b;
}
float roundedBlank(vec3 p, vec3 halfSize, float r) {
    return sdBox(p, halfSize - r) - r;
}
float toolStroke(vec2 p, vec2 a, vec2 b) {
    return damSegment(p, a, b, 0.).dist;
}
float ringLine(vec2 p, float r, float w) {
    return abs(length(p) - r) - w;
}
float roundedPanel(vec2 p, vec2 b, float r) {
    return pocketRectangle(p, b, r);
}

// A closed B with two counters, formed from a stem and two lobes.
float stampLetter(vec2 q) {
    float stem = roundedPanel(q - vec2(-.26, 0.), vec2(.105, .54), .012);
    vec2 upper = vec2(max(q.x + .01, 0.) * .87, q.y - .255);
    vec2 lower = vec2(max(q.x - .016, 0.) * .81, q.y + .245);
    float body = max(min(length(upper) - .285, length(lower) - .295), -.365 - q.x);
    float holes = min(length(vec2(max(q.x + .018, 0.) * .88, q.y - .255)) - .136,
                      length(vec2(max(q.x - .004, 0.) * .84, q.y + .245)) - .144);
    holes = max(holes, -.156 - q.x);
    return max(min(body, stem), -holes);
}

// Straight line, half circle and diagonal share one R-shaped tool path.
float letterPath(vec2 uv) {
    float d = toolStroke(uv, vec2(-.26, -.5), vec2(-.26, .49));
    d = min(d, toolStroke(uv, vec2(-.26, .49), vec2(.005, .49)));
    d = min(d, damArc(uv, vec2(.005, .265), .225, -.5 * PI, PI).dist);
    d = min(d, toolStroke(uv, vec2(-.26, .04), vec2(.005, .04)));
    return min(d, toolStroke(uv, vec2(-.16, .04), vec2(.29, -.5)));
}

// Return signed field and material ID. Coordinates are Y up.
vec2 specimen(vec3 p) {
    vec2 uv = p.xz;
#if TOOL_STUDY == 21
    // Two gauge blocks. Three exterior edges meet above a blind filleted seat.
    bool left = p.x < 0.;
    vec3 q = p - vec3(left ? -.67 : .67, 0., 0.);
    float r = left ? .18 : .23;
    float d = edgeFinishCorner(abs(q) - vec3(.60, .31, .77), r, left ? 0. : 1.);
    vec3 well = vec3(abs(q.x) - .37, .025 - q.y, abs(q.z) - .47);
    d = max(d, -edgeFinishCorner(well, .14, left ? 0. : 1.));
    // Face both ends of the gauge bore. A narrow lead-in catches the key light.
    float bore = length(q.xz) - .125;
    bore -= clamp(.017 - abs(q.y - .025), 0., .017);
    // Graduations cut into the outside front wall provide a scale for the bevel.
    float tick = round(q.x / .060);
    float tickDepth = (mod(abs(tick), 5.) == 0.) ? .085 : .045;
    if (abs(tick) <= 6.) {
        float notch = max(abs(q.x - tick * .060) - .005, max(q.y - .08, .08 - tickDepth - q.y));
        d = max(d, -max(notch, .764 - q.z));
    }
    d = max(d, -bore);
    return vec2(d, left ? 1. : 2.);
#elif TOOL_STUDY == 22
    // Local cuts in an asymmetric convex blank. Each cutter stops behind its face.
    vec3 q = p - vec3(0., .13, 0.);
    float d = (length(q / vec3(1.15, .72, .88)) - 1.) * .72;
    for (int i = 0; i < 17; i++) {
        float a = float(i) * 2.40;
        float strike = hash11(float(i) + 18.);
        vec3 n = normalize(vec3(cos(a), .35 + .32 * float(i % 3), sin(a)));
        vec3 tangent = normalize(cross(vec3(0, 1, 0), n));
        vec3 v = q - vec3(1.15 * 1.15, .72 * .72, .88 * .88) * n / length(vec3(1.15, .72, .88) * n) +
                 n * (.052 + .056 * strike);
        d = localScrapeStroke(d, vec3(dot(v, tangent), dot(v, cross(n, tangent)), dot(v, n)),
                              .10 + .18 * strike, .28 + .08 * strike, .40, .022);
    }
    return vec2(max(d, -p.y - .30), 3.);
#elif TOOL_STUDY == 23
    float d = edgeFinishCorner(abs(p) - vec3(1.46, .22, .78), .075, .20);
    // A bounded tilted scrape truncates one corner before the engraving pass.
    vec3 cutNormal = normalize(vec3(1., .55, -.86));
    vec3 cutAcross = normalize(cross(vec3(0, 1, 0), cutNormal));
    vec3 at = p - vec3(1.40, .155, -.69);
    d = localScrape(d,
                    vec3(dot(at, cutAcross), dot(at, cross(cutNormal, cutAcross)), dot(at, cutNormal)),
                    .34, .28, .015);
    float z = p.y - .22;
    for (int i = 0; i < 3; i++) {
        vec2 q = uv - vec2(float(i - 1) * .89, 0.);
        q.y = -q.y;
        d = profileEngrave(d, letterPath(q), z, .10, i, i == ENGRAVE_BALL ? .085 : .048, .57);
    }
    float frame = abs(roundedPanel(uv, vec2(1.35, .67), .13)) - .008;
    d = profileEngrave(d, max(frame, 0.), z, .018, ENGRAVE_V, .01, .55);
    return vec2(d, 1.);
#elif TOOL_STUDY == 24
    // Domed enamel medallion with a raised die, small lettering counters and rim.
    float radial = length(uv);
    float skin = .24 - .13 * dot(uv, uv);
    // Rolled brass edge with struck reeds between the two smooth collars.
    float angle = atan(p.z, p.x);
    float reeding = .009 * (.5 + .5 * cos(96. * angle)) * smoothstep(-.21, -.175, p.y) *
                    (1. - smoothstep(-.005, .038, p.y));
    float d = max(max(radial - .98 + reeding, p.y - skin), -.25 - p.y);
    d = max(d, (radial - .98 + .024 - (p.y + .25)) * .7071);
    float outline = stampLetter(vec2(p.x, -p.z) * 1.15) / 1.15;
    d = outlineStamp(d, outline, p.y - skin, .087, .20, .040, .22);
    d = outlineStamp(d, ringLine(uv, .84, .031), p.y - skin, .045, .15, .022, .18);
    d = outlineStamp(d, ringLine(uv, .77, .012), p.y - skin, -.020, .14, .005, .18);
    return vec2(d, (radial > .932 || (radial > .816 && radial < .864 && p.y > skin + .033)) ? 1. : 4.);
#elif TOOL_STUDY == 25
    float d = roundedBlank(p, vec3(1.33, .28, .87), .105);
    float z = p.y - .28;
    float outer = roundedPanel(uv, vec2(1.065, .62), .22);
    d = steppedPocket(d, outer, z, .065, .24, .125);
    float slot = roundedPanel(vec2(uv.x, abs(uv.y) - .21), vec2(.67, .094), .09);
    d = steppedPocket(d, slot, z, .30, .42, .035);
    vec2 mount = abs(uv) - vec2(1.146, .69);
    d = steppedPocket(d, length(mount) - .069, z, .052, .70, .028);
    d = profileEngrave(d, length(mount), z, .083, ENGRAVE_V, .01, .79);
    return vec2(d, 2.);
#elif TOOL_STUDY == 26
    float d = roundedBlank(p, vec3(1.30, .25, .88), .085);
    vec2 q = uv;
    float a = atan(q.y, q.x);
    float phase = mod(a + PI / 8., PI / 4.) - PI / 8.;
    vec2 leaf = length(q) * vec2(cos(phase), sin(phase));
    // Eight lancets alternate with thin leaves; the inner voids show the host.
    float lancet = abs(leaf.y) + .40 * abs(leaf.x - .405) - .108;
    float hollow = abs(leaf.y) + .46 * abs(leaf.x - .405) - .048;
    // Set a small spear between neighbouring lancets; normalize the flank
    // gradient so the fit allowance is measured perpendicular to the flank.
    vec2 between = length(q) * vec2(cos(PI / 8. - abs(phase)), sin(PI / 8. - abs(phase)));
    float spear = (abs(between.y) + .26 * abs(between.x - .42) - .046) * inversesqrt(1. + .26 * .26);
    float design =
        min(min(max(lancet * inversesqrt(1. + .40 * .40), -hollow * inversesqrt(1. + .46 * .46)), spear),
            ringLine(q, .686, .012));
    vec2 corner = abs(q) - vec2(.93, .53);
    float pin = length(corner) - .026;
    design = min(design, pin);
    design = min(design, ringLine(q, .102, .021));
    float frame = abs(roundedPanel(q, vec2(1.17, .756), .145)) - .014;
    FittedInlay fit = fittedInlay(d, min(frame, design), p.y - .25, .087, .009, .0025);
    return vec2(fit.d, fit.material == 1 ? 1. : 5.);
#elif TOOL_STUDY == 27
    // Fold a rounded blank of blue modelling wax along three curved strokes.
    vec2 w = uv;
    float rise = 0.;
    for (int i = 0; i < 3; i++) {
        float k = float(i - 1);
        float centre = .31 * k + .17 * sin(2.45 * uv.x + .55 * k) + .10 * uv.x;
        float slope = .4165 * cos(2.45 * uv.x + .55 * k) + .10;
        float normalScale = inversesqrt(1. + slope * slope);
        float x = (uv.y - centre) * normalScale;
        float e = (1. - smoothstep(.55, 1.02, abs(uv.x + .08 * k))) * smoothstep(-.05, .28, p.y);
        PinchCrease fold = pinchCrease(x, .225, .18, k == 0. ? -.115 : .106, e, .75);
        w += vec2(-slope, 1.) * normalScale * fold.sourceShift;
        rise += fold.height;
    }
    // Thumb striae travel with the inverse warp and fade before the unworked rim.
    float printZone =
        (1. - smoothstep(.70, 1.03, length(w / vec2(1.02, .68)))) * smoothstep(.04, .32, p.y);
    float ridgePhase = 118. * length((w - vec2(-.48, .72)) * vec2(.67, 1.)) + 1.8 * vnoise(w * 7.);
    float grain = .0028 * cos(ridgePhase) * printZone;
    vec3 ellipsoid = vec3(w.x, p.y - rise - grain, w.y) / vec3(1.16, .54, .83);
    float d = max((length(ellipsoid) - 1.) * .54, -.22 - p.y);
    return vec2(d, 6.);
#elif TOOL_STUDY == 28
    // The carving strokes follow staggered courses inside a shallow oval tray.
    float d = roundedBlank(p, vec3(1.32, .29, .83), .17);
    float basin = clamp(1. - dot(uv / vec2(1.19, .72), uv / vec2(1.19, .72)), 0., 1.);
    float deck = .29 - .25 * basin * basin;
    float z = p.y - deck;
    // The narrow stop cut follows the tray lip and separates it from the worked basin.
    float rim = abs(length(uv / vec2(1.20, .724)) - 1.) * .724;
    d = profileEngrave(d, rim, p.y - .29, .020, ENGRAVE_V, .02, .62);
    d = max(d, z);
    // A stroke does not reach past an adjacent row or beyond the next cell.
    float courseBend = .045 * sin(3.1 * uv.x);
    vec2 course = uv - vec2(0., courseBend);
    int row = int(floor(course.y / .112 + .5));
    for (int j = -1; j <= 1; j++) {
        int k = row + j;
        float stagger = .19 * float((k % 2 + 2) % 2);
        int column = int(floor((uv.x - stagger) / .39 + .5));
        for (int i = -1; i <= 1; i++) {
            vec2 c = vec2(float(column + i) * .39 + stagger, float(k) * .112);
            vec2 centreOnTray = c + vec2(0., .045 * sin(3.1 * c.x));
            if (length(centreOnTray / vec2(1.08, .61)) > 1.) continue;
            float jitter = hash12(vec2(column + i, k));
            c.y += .020 * (jitter - .5);
            float angle = .20 * sin(2. * c.x + 3. * c.y) + .10 * (jitter - .5);
            vec2 axis = vec2(cos(angle), sin(angle));
            d = scallopGouge(d, course, z, c - .22 * axis, c + (.21 + .04 * jitter) * axis, .094,
                             .031 + .022 * jitter, .125, .21);
        }
    }
    return vec2(d, 5.);
#else
#error Select TOOL_STUDY from 21 through 28
#endif
}

vec2 toolScene(vec3 p) {
    vec2 obj = specimen(p);
    if (uView == 2) obj.x = max(obj.x, -p.z);
    float baseHeights[8] = float[8](.31, .30, .22, .25, .28, .25, .22, .29);
    return nearerTool(obj, vec2(p.y + baseHeights[TOOL_STUDY - 21] + .001, 0.));
}
vec3 toolNormal(vec3 p) {
    const float e = .00065;
    vec2 k = vec2(e, 0);
    return normalize(vec3(toolScene(p + k.xyy).x - toolScene(p - k.xyy).x,
                          toolScene(p + k.yxy).x - toolScene(p - k.yxy).x,
                          toolScene(p + k.yyx).x - toolScene(p - k.yyx).x));
}
// Stable, band-limited highlight breakup. Attenuate tool marks towards
// grazing incidence, where their projected spacing can fall below a pixel.
vec3 finishNormal(vec3 n, vec3 p, vec3 v, float id, float footprint) {
    if (id < .5) return n;
    float visibility = smoothstep(.12, .55, dot(n, v));
    vec3 axis = vec3(.08, .3, 1.);
    float tilt = 0.;
    if (id < 2.5) {
        float coord = dot(p, axis);
#if TOOL_STUDY == 25
        if (p.y < .22 && n.y > .65) {
            vec2 delta = p.xz - vec2(.18, -.88);
            coord = length(delta);
            axis = vec3(delta.x, 0., delta.y) / max(coord, .001);
        }
#endif
        float coarse = 1. - smoothstep(1.3, PI, 210. * footprint);
        float fine = 1. - smoothstep(1.3, PI, 460. * footprint);
        tilt =
            .030 * coarse * sin(210. * coord + 2. * vnoise(p * 18.)) + .012 * fine * sin(460. * coord);
    } else if (id < 3.5) {
        axis = normalize(vec3(.7, .2, 1.));
        tilt = .065 * (vnoise(p * 92.) - .5) + .025 * sin(dot(p, axis) * 126.);
    } else if (id > 4.5 && id < 5.5) {
        axis = vec3(.07, .3, 1.);
        tilt = .052 * (vnoise(vec3(p.x * 8., p.y * 88., p.z * 95.)) - .5);
    }
    return normalize(n + visibility * tilt * (axis - n * dot(n, axis)));
}
vec3 finishColor(float id, vec3 p) {
    if (id < .5) return vec3(.026, .033, .043);
    if (id < 1.5) return vec3(.74, .41, .132);
    if (id < 2.5) return vec3(.39, .47, .49);
    if (id < 3.5) {
        float bed = p.y + .20 * p.x + .035 * vnoise(p * 8.);
        float lamina = smoothstep(.72, .96, cos(bed * 86. + 1.5 * vnoise(p * 14.)));
        float grain = vnoise(p * 180.);
        return mix(vec3(.39, .341, .245), vec3(.77, .70, .54),
                   .55 * fbm(p * 9.) + .28 * grain + .17 * lamina);
    }
    if (id < 4.5) return vec3(.37, .037, .020);
    if (id < 5.5) {
        // Saw through growth cylinders along the board. The displaced rings
        // turn on the end grain; longitudinal vessel pores break up latewood.
        float bend = .04 * sin(2.3 * p.x) + .035 * vnoise(p * 3.);
        vec2 crossGrain = vec2(p.y + 1.45 + .11 * p.z, p.z + .20 + bend);
        float rings = length(crossGrain) * 20. + .33 * vnoise(p * 6.);
        float late = pow(.5 + .5 * cos(TAU * rings), 3.2);
        float fibre = vnoise(vec3(p.x * 2.8, p.y * 95., p.z * 125.));
        float pore = smoothstep(.68, .92, vnoise(vec3(p.x * 13., p.y * 85., p.z * 120.)));
        float fresh = 0.;
#if TOOL_STUDY == 28
        fresh = (1. - smoothstep(.91, 1., length(p.xz / vec2(1.19, .72)))) * smoothstep(-.03, .05, p.y);
#endif
        return mix(vec3(.28, .112, .047), vec3(.118, .041, .016),
                   clamp(.40 * late + .29 * fibre + .42 * pore, 0., 1.)) *
               mix(vec3(1.), vec3(1.26, 1.23, 1.13), fresh);
    }
    return vec3(.075, .22, .25);
}
float toolShadow(vec3 p, vec3 l) {
    float t = .009, shadow = 1.;
    for (int i = 0; i < 48; i++) {
        float h = toolScene(p + t * l).x;
        shadow = min(shadow, 8. * max(h, 0.) / t);
        if (h < .00035 || t > 3.5) break;
        t += clamp(h * .70, .002, .17);
    }
    return clamp(shadow, .0, 1.);
}
vec3 toolLight(vec3 p, vec3 n, vec3 v, float id, float pixelWidth) {
    vec3 light = normalize(vec3(-.72, .93, -.48));
    mat2 turn = rot2(uLightAzimuth);
    light.xz = turn * light.xz;
    vec3 geometricNormal = n;
    n = finishNormal(n, p, v, id, pixelWidth / max(.06, abs(dot(n, v))));
    vec3 reflection = reflect(-v, n);
    vec3 color = finishColor(id, p);
    float metal = (id > .5 && id < 2.5) ? 1. : 0.;
    float rough = id < .5    ? .93
                  : id < 2.5 ? .24
                  : id < 3.5 ? .74
                  : id < 4.5 ? .15
                  : id < 5.5 ? .45
                             : .38;
    // Broad rectangular studio cards create legible reflections across small bevels.
    vec3 cardA = normalize(vec3(-.56, .86, -.32)), cardB = normalize(vec3(.6, .32, .78));
    cardA.xz = turn * cardA.xz;
    cardB.xz = turn * cardB.xz;
    vec2 offCard = (reflection.xz - cardA.xz) / vec2(.58, .23);
    float keyCard = exp(-dot(offCard, offCard)) * smoothstep(.0, .55, reflection.y);
    float rimCard = pow(max(dot(reflection, cardB), 0.), 16.);
    float occlusion = 1.;
    for (int i = 1; i <= 4; i++) {
        float t = .034 * float(i * i);
        occlusion -= .15 * max(0., 1. - toolScene(p + t * geometricNormal).x / t);
    }
    float shadow = toolShadow(p + .002 * geometricNormal, light);
    float direct = max(dot(n, light), 0.) * shadow;
    float fres = pow(1. - clamp(dot(n, v), 0., 1.), 5.);
    vec3 f0 = mix(vec3(.045), color, metal);
    vec3 spec = mix(f0, vec3(1), fres);
    float brush = .94 + .06 * vnoise(vec3(p.x * 8., p.y * 260., p.z * 270.));
    vec3 diffuse = color * (1. - .78 * metal) * (.26 + .26 * max(n.y, 0.) + 1.0 * direct);
    vec3 env = vec3(.22, .26, .32) * (.6 + .5 * reflection.y) + keyCard * vec3(2.3, 2., 1.63) +
               rimCard * vec3(1.7, 1.95, 2.35);
    // A long overhead strip reveals changes in wall slope; the dark flag next
    // to it keeps a polished flat and a shallow chamfer visually distinct.
    vec3 studio = reflection;
    studio.xz = transpose(turn) * studio.xz;
    float strip =
        exp(-pow(abs(studio.z + .42) / (.075 + .15 * rough), 2.)) * smoothstep(.02, .48, studio.y);
    float flag = smoothstep(.04, .24, studio.x) * (1. - smoothstep(.39, .65, studio.x));
    env = env * (1. - .50 * flag) + strip * vec3(1.65, 1.78, 1.95);
    return diffuse * occlusion + spec * env * brush * occlusion * (1. - .55 * rough);
}
void main() {
    vec2 uv = (2. * gl_FragCoord.xy - uResolution) / uResolution.y;
    vec3 target = vec3(0, -.015, 0);
    vec3 camera = vec3(1.46, 2.40, 3.18);
    if (TOOL_STUDY == 27) camera = vec3(.82, 1.81, 3.2);
    if (TOOL_STUDY == 22) camera = vec3(1.78, 1.56, 3.15);
    if (TOOL_STUDY == 24 || TOOL_STUDY == 26) camera = vec3(.49, 2.96, 2.65);
    if (uView == 1) camera = vec3(1.2, .73, 3.75);
    if (uView == 2) camera = vec3(1.65, 1.15, -3.65);
    if (uView == 3) {
        target.y += .10;
        camera = target + .58 * (camera - target);
    }
    vec3 f = normalize(target - camera), right = normalize(cross(f, vec3(0, 1, 0))),
         up = cross(right, f);
    vec3 dir = normalize(f + (.318 * uv.x) * right + (.318 * uv.y) * up);
    float t = 0.;
    vec2 hit = vec2(0.);
    bool found = false;
    for (int i = 0; i < 260; i++) {
        vec3 p = camera + t * dir;
        hit = toolScene(p);
        if (hit.x < .00018) {
            found = true;
            break;
        }
        t += max(.00008, hit.x * (TOOL_STUDY == 27 ? .32 : .70));
        if (t > 18.) break;
    }
    vec3 col = vec3(.10, .12, .145);
    if (found) {
        vec3 p = camera + t * dir, n = toolNormal(p);
        col = toolLight(p, n, -dir, hit.y, .636 * t / uResolution.y);
        if (hit.y < .5) col *= .88 + .12 * vnoise(p * 22.);
    }
    col *= 1. - .16 * dot(uv, uv) / (1. + dot(uv, uv));
    col = 1. - exp(-col * 1.5);
    fragColor = vec4(pow(max(col, 0.), vec3(1. / 2.2)), 1.);
}
