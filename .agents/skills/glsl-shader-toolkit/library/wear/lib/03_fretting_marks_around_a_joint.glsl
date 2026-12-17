#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-03-fretting-marks-around-a-joint
// Displaced washer exposes oxidized fretting crescents on a machined joint face.
// WebGL2 fullscreen pass. Set uResolution to drawing-buffer pixels.
precision highp float;
precision highp int;
uniform vec2 uResolution;
out vec4 fragColor;

float hash(vec2 p) {
    uvec2 cell=uvec2(ivec2(floor(p)));
    uint h=(cell.x+731u)*15485863u ^ (cell.y+1871u)*32452843u;
    h=(h^(h>>13u))*49979687u;
    h=(h^(h>>16u))*67867967u;
    return float((h^(h>>11u))>>8u)/16777216.;
}

float noise(vec2 p) {
    vec2 i=floor(p), f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}

mat2 rotate(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }

float fbm(vec2 p) {
    mat2 m=mat2(1.73,1.12,-1.12,1.73);
    vec2 a=m*p+11., b=m*a+7.;
    return .53*noise(p)+.265*noise(a)+.135*noise(b)+.07*noise(m*b);
}

float pixel() { return 2./max(1.,min(uResolution.x,uResolution.y)); }

float inside(float d) {
    float w=max(fwidth(d)*.65,.00001);
    return 1.-smoothstep(-w,w,d);
}

float sq(float x) { return x*x; }

float gauss(float x) { return exp(-sq(x)); }

vec3 heightNormal(float height) {
    return normalize(vec3(-dFdx(height),-dFdy(height),pixel()));
}

vec3 studio(vec3 n,float rough) {
    vec3 r=reflect(vec3(0.,0.,-1.),n);
    float strip=gauss((r.x+.48*r.y+.32)/(.08+.42*rough));
    float window=smoothstep(-.18-rough,.05+rough,r.y+.43*r.x);
    float warm=gauss((r.y+.2*r.x+.40)/(.12+.26*rough));
    return vec3(.14,.17,.21)+window*vec3(.52,.58,.64)+strip*vec3(.85,.91,.97)+warm*vec3(.57,.37,.19);
}

vec3 study(vec2 p) {
    vec2 plate=rotate(-.19)*p;
    vec2 q=(plate-vec2(-.28,.02))/vec2(1.,.81);
    float r=length(q), a=atan(q.y,q.x+.00001);
    float tool=noise(plate*vec2(4.,290.));
    float rough=fbm(q*17.), grit=noise(q*195.);
    float seam=abs(plate.y+.62);
    vec3 base=vec3(.43,.47,.48)*(.66+.23*tool+.14*fbm(p*5.));
    base+=.12*gauss((p.x-.36*p.y+.24)/.69);
    base*=.36+.64*smoothstep(.002,.013,seam);
    float band=smoothstep(.274,.31,r)*(1.-smoothstep(.56,.588,r));
    float pressure=.45+.33*cos(2.*a-.73)+.20*cos(3.*a)+.12*cos(a+.35);
    float scar=smoothstep(.28,.68,pressure+.74*(rough-.44))*band;
    float slip=length((q+vec2(.045,-.018))*vec2(1.,1.02));
    float fibers=noise(vec2(188.*slip,5.*a+19.));
    float oxide=scar*smoothstep(.19,.73,.56*rough+.40*fibers+.19*grit);
    float compacted=scar*(.37+.48*fibers);
    base=mix(base,vec3(.18,.144,.121),compacted);
    base=mix(base,mix(vec3(.26,.105,.053),vec3(.64,.279,.106),rough),oxide);
    float abrasion=scar*pow(max(0.,cos(241.*slip+20.*noise(vec2(22.*slip,1.3*a))+3.*rough)),6.)*smoothstep(.37,.58,rough);
    base+=vec3(.23,.19,.15)*abrasion;
    float powder=gauss((r-.591)/.046)*smoothstep(.51,.76,rough+.21*(grit-.4))*pressure;
    base=mix(base,vec3(.40,.184,.093),clamp(powder,0.,.9));
    // Chamfer at the bore drops away from the observer; threads catch light at the rear.
    float rim=inside(r-.263), hole=inside(r-.226);
    float bevel=.5+.5*cos(a+1.0);
    base=mix(base,vec3(.26,.30,.31)*(.38+1.62*bevel),rim);
    float thread=gauss((fract((q.y+.065*q.x)*46.)-.45)/.16);
    base=mix(base,vec3(.052,.063,.068)+.16*thread*smoothstep(-.12,.22,q.y),hole);
    vec2 w=(plate-vec2(.85,.33))/vec2(1.,.80);
    float wr=length(w), wa=atan(w.y,w.x+.00001);
    float outsideRing=max(wr-.58,.274-wr);
    float shadowR=length(w-vec2(.042,-.073));
    base*=1.-.51*(1.-smoothstep(.56,.67,shadowR))*smoothstep(.20,.29,shadowR);
    float lowerR=length(w+vec2(-.013,.044));
    float lower=max(lowerR-.58,.274-lowerR);
    base=mix(base,vec3(.17,.19,.19)*(.81+.30*sin(wa)+.11*grit),inside(lower));
    float z=.055*smoothstep(.26,.31,wr)*(1.-smoothstep(.54,.59,wr));
    vec3 n=heightNormal(z);
    vec3 washer=vec3(.48,.51,.52)*(.41+.65*studio(n,.21));
    washer+=.093*cos(wa-2.)+.061*(noise(vec2(185.*wr,2.))- .5);
    washer*=.85+.19*fbm(w*16.);
    washer+=.22*gauss((wr-.568)/.008)*(.5+.5*sin(wa));
    return mix(base,washer,inside(outsideRing));
}

void main() {
    vec2 position=(2.0*gl_FragCoord.xy-uResolution)/max(1.0,min(uResolution.x,uResolution.y));
    fragColor=vec4(clamp(study(position),0.0,1.0),1.0);
}
