// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-common-examples-wind-cable
// Fragment body. Prepend #version 300 es, precision highp float; and wind.glsl.
uniform vec2 uResolution;
uniform float uTime;
uniform vec3 uMeanVelocity;
out vec4 fragColor;

const vec3 attachment = vec3(0., .72, 0.);
const vec3 cableAxis = vec3(0., -1., 0.);
const float cableLength = 1.45;
const float cableRadius = .055;

void main() {
    vec2 uv = (2.*gl_FragCoord.xy - uResolution) / uResolution.y;
    vec3 origin = vec3(uv, 2.);
    WindField field = WindField(uMeanVelocity, vec3(0.,1.,0.), 4., 3., .95, .75);
    vec3 flow = windVelocity(field, attachment, uTime);
    mat3 frame = windFrame(cableAxis, flow);
    float load = windTransverseLoad(frame, flow);
    vec2 pose = vec2(.22*length(flow)*load, 0.);
    float padding = windPaddingRadius(cableRadius, pose);
    // Orthographic rays travel down -Z. Reject against the expanded XY box.
    float radialExtent = cableRadius + padding;
    vec3 color = vec3(.09,.12,.13);
    if (abs(uv.x) <= radialExtent && uv.y >= attachment.y-cableLength-radialExtent
                                  && uv.y <= attachment.y+radialExtent) {
        float stepScale = windMarchScale(1.415*radialExtent, cableLength, pose);
        float t = max(0., origin.z-radialExtent);
        for (int i=0; i<192 && t<=origin.z+radialExtent; ++i) {
            vec3 p = origin-vec3(0.,0.,t);
            vec3 rest = windRestPoint(p,attachment,frame,cableLength,pose);
            float station = clamp(dot(rest-attachment,cableAxis),0.,cableLength);
            vec3 radial = rest-(attachment+station*cableAxis);
            float distanceToCable = length(radial)-cableRadius;
            if (distanceToCable < .0003) {
                vec3 normal = windDeformNormal(rest,normalize(radial),attachment,frame,cableLength,pose);
                float ridges=.5+.5*cos(3.*atan(radial.z,radial.x)+70.*station);
                float light=.42+.58*max(0.,dot(normal,normalize(vec3(-.5,.6,1.))));
                color=mix(vec3(.52,.30,.14),vec3(.85,.65,.35),ridges)*light;
                break;
            }
            t += distanceToCable*stepScale;
        }
    }
    fragColor=vec4(color,1.);
}
