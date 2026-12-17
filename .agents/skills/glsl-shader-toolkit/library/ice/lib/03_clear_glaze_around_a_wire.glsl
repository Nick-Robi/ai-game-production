#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-ice-lib-03-clear-glaze-around-a-wire
// Freezing rain on galvanized strand. The jacket lenses the wire and woodland.
// uResolution is the viewport size in pixels. No optional uniforms.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;

float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(.1031,.11369,.13787));
    q += dot(q,q.yzx+19.19);
    return fract((q.x+q.y)*q.z);
}
float noise2(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f*f*(3.0-2.0*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.0),f.x),f.y);
}
vec2 sceneCoord() {
    return (2.0*gl_FragCoord.xy-uResolution)/max(1.0,min(uResolution.x,uResolution.y));
}

float fbm(vec2 p) {
    mat2 twist = mat2(1.68,1.20,-1.20,1.68);
    float sum = 0.0, amplitude = .53;
    for(int i=0;i<4;i++) {
        sum += amplitude*noise2(p);
        p = twist*p+vec2(3.2,7.1);
        amplitude *= .5;
    }
    return sum;
}
float sq(float x) { return x*x; }
mat2 rotate2(float a) {
    return mat2(cos(a),sin(a),-sin(a),cos(a));
}
float edgeMask(float d,float pixel) {
    return 1.0-smoothstep(-pixel,pixel,d);
}
// Defocused winter woodland behind the focal plane. The same scene is
// sampled through the curved ice, so refraction moves recognizable features.
vec3 woods(vec2 p) {
    vec3 sky = mix(vec3(.78,.83,.79),vec3(.51,.65,.72),smoothstep(-.3,1.35,p.y));
    float thicket = fbm(p*2.5+4.1)-.17*p.y;
    vec3 c = mix(sky,vec3(.215,.262,.209),smoothstep(.32,.68,thicket));
    for(int i=0;i<6;i++) {
        float k = float(i);
        float axis = (k-2.6)*.61+.25*sin(5.3*k)+(.15*sin(8.1*k)+.09)*p.y;
        float width = .024+.05*hash(vec2(k,6));
        float d = abs(p.x-axis)-width;
        c = mix(c,vec3(.20,.205,.175)+.04*k/6.0,.66*edgeMask(d,.068));
    }
    float sun = exp(-dot(p-vec2(-.58,.72),p-vec2(-.58,.72))*2.7);
    return c+vec3(.22,.13,.055)*sun;
}

float lowerEdge(float x) {
    float thickness = .115+.051*noise2(vec2(4.1*x,7.6));
    thickness += .27*exp(-sq((x+.46)/.115))+.105*exp(-sq((x-.24)/.092));
    thickness += .20*exp(-sq((x-.78)/.12));
    return -thickness;
}
float upperEdge(float x) { return .128+.025*noise2(vec2(x*6.0,2.0)); }
float iceDepth(vec2 p) {
    float low = lowerEdge(p.x), top = upperEdge(p.x);
    float v = (2.0*p.y-top-low)/(top-low);
    return (.134+.020*sin(p.x*7.0))*sqrt(max(0.0,1.0-v*v));
}
vec3 galvanized(vec3 hit,vec3 incident) {
    float angle = atan(hit.z,hit.y);
    float helix = angle+15.3*hit.x;
    float ridge = cos(3.0*helix);
    vec3 n = normalize(vec3(.18*sin(3.0*helix),hit.y/.037+.28*sin(3.0*helix),hit.z/.037));
    float flakes = fbm(hit.xy*141.0+hit.z*30.0);
    vec3 c = mix(vec3(.105,.125,.129),vec3(.52,.53,.49),.47+.41*ridge+.1*flakes);
    return c*(.52+.6*n.z)+.28*pow(max(dot(reflect(incident,n),normalize(vec3(-.3,.55,.77))),0.0),19.0);
}
void main() {
    vec2 p = sceneCoord();
    vec2 local = rotate2(-.24)*p;
    local.y -= .025*local.x*local.x;
    float aa = fwidth(p.x);
    float low = lowerEdge(local.x), top = upperEdge(local.x);
    float d = max(local.y-top,low-local.y);
    vec3 bg = woods(p*.93+vec2(.3,-.24));
    if(d>aa) { fragColor=vec4(bg,1); return; }
    float z = iceDepth(local);
    float e = .001;
    vec3 n = normalize(vec3(iceDepth(local-vec2(e,0))-iceDepth(local+vec2(e,0)),
                            iceDepth(local-vec2(0,e))-iceDepth(local+vec2(0,e)),2.0*e));
    vec3 incident = vec3(0,0,-1);
    vec3 refracted = refract(incident,n,1.0/1.31);
    vec3 entry = vec3(local,z);
    vec3 exitPoint = entry+refracted*(1.70*z/max(.1,-refracted.z));
    vec3 rearN = normalize(vec3(iceDepth(exitPoint.xy-vec2(e,0))-iceDepth(exitPoint.xy+vec2(e,0)),
                                iceDepth(exitPoint.xy-vec2(0,e))-iceDepth(exitPoint.xy+vec2(0,e)),-2.0*e));
    vec3 outgoing = refract(refracted,-rearN,1.31);
    if(dot(outgoing,outgoing)<.001) outgoing=reflect(refracted,rearN);
    vec2 offset = rotate2(.24)*(outgoing.xy+refracted.xy)*1.48;
    vec3 through = woods(p*.93+vec2(.3,-.24)+offset)*vec3(.96,1.015,1.025);
    // Intersect the metal core after refraction at the near ice wall.
    vec2 oc = entry.yz, r = refracted.yz;
    float a = dot(r,r), b = dot(oc,r);
    float disc = b*b-a*(dot(oc,oc)-.034*.034);
    if(disc>0.0) {
        float t = (-b-sqrt(disc))/a;
        if(t>=0.0) through = galvanized(entry+t*refracted,refracted);
    }
    vec2 grain = vec2(local.x*83.0,local.y*109.0)+6.6;
    vec2 id = floor(grain);
    vec2 off = fract(grain)-.5-.47*(vec2(hash(id),hash(id+3.0))-.5);
    float bubble = length(off)*1.2;
    float trapped = step(.93,hash(id+7.0))*smoothstep(.022,.11,-local.y);
    through += trapped*(.36*exp(-sq((bubble-.19)/.065))-.19*exp(-17.0*bubble*bubble));
    float fresnel = .024+.84*pow(1.0-n.z,3.0);
    vec3 reflectDir = reflect(incident,n);
    vec3 reflection = woods(reflectDir.xy*2.6+vec2(-.2,.58));
    vec3 ice = mix(through,reflection,fresnel);
    ice += .31*exp(-sq((reflectDir.y-.81)/.13))*(.35+.65*noise2(vec2(local.x*3.0,2)));
    ice += .36*pow(max(dot(reflectDir,normalize(vec3(-.27,.78,.56))),0.0),63.0);
    fragColor = vec4(mix(bg,ice,edgeMask(d,aa)),1);
}
