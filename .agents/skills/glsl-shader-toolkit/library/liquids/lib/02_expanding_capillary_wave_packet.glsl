#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-liquids-lib-02-expanding-capillary-wave-packet
// Dispersing capillary packet in a shallow sunlit pool above sand and submerged pebbles.
// uResolution in framebuffer pixels. Optional uTime in seconds; zero shows an intermediate stage.
precision highp float;
uniform vec2 uResolution;
uniform float uTime;
out vec4 fragColor;

float hash(vec2 v) {
    vec3 p=fract(v.xyx*vec3(.1031,.1030,.0973));
    p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}

vec2 hash2(vec2 p) {
    return vec2(hash(p),hash(p+vec2(52.4,17.8)));
}

float noise2(vec2 p) {
    vec2 i=floor(p), f=fract(p);
    f=f*f*(3.0-2.0*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.0),f.x),f.y);
}

float fbm(vec2 p) {
    mat2 octave=mat2(1.73,1.12,-1.12,1.73);
    float value=0.0, weight=.53;
    for(int i=0;i<4;i++){
        value+=weight*noise2(p); p=octave*p+vec2(9.4,17.1); weight*=.50;
    }
    return value;
}

float gauss(float v) { return exp(-v*v); }

mat2 rot(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }

float pixel() { return 2.0/min(uResolution.x,uResolution.y); }

vec2 screen() { return (gl_FragCoord.xy-.5*uResolution)*pixel(); }

float inside(float d) { return 1.0-smoothstep(-.65*pixel(),.65*pixel(),d); }

vec3 studio(vec3 r) {
    // Softboxes, a dark flag and a warm bounce card seen in specular reflection.
    vec3 c=mix(vec3(.067,.083,.096),vec3(.44,.57,.67),smoothstep(-.5,.85,r.y));
    float left=dot(r,normalize(vec3(-.64,.72,.23)));
    float back=dot(r,normalize(vec3(.41,.43,-.80)));
    c+=vec3(.94,1.02,1.06)*smoothstep(.82,.90,left);
    c+=vec3(1.01,.79,.51)*smoothstep(.92,.975,back);
    c*=1.0-.66*smoothstep(.89,.97,dot(r,normalize(vec3(.89,.24,.30))));
    return c;
}

vec3 cameraRay(vec2 uv,vec3 eye,vec3 target,float scale) {
    vec3 f=normalize(target-eye), right=normalize(cross(f,vec3(0,1,0)));
    return normalize(f+scale*(right*uv.x+cross(right,f)*uv.y));
}

vec4 finish(vec3 color) {
    return vec4(clamp(color,0.0,1.0),1.0);
}

vec3 bed(vec2 p) {
    vec2 grid=p*2.65;
    vec2 id=floor(grid);
    vec2 d=fract(grid)-(.24+.52*hash2(id));
    float seed=hash(id+4.3);
    vec2 v=rot(seed*5.5)*d*vec2(1.0,1.34+.82*seed);
    float r=length(v), radius=.070+.10*hash(id+1.3);
    float grit=fbm(p*35.0);
    float mineral=fbm(p*4.1);
    vec3 sand=mix(vec3(.40,.371,.257),vec3(.66,.61,.433),.57*grit+.43*mineral);
    sand*=1.0-.23*exp(-max(0.0,r-radius)*29.0)*smoothstep(.45,.68,seed);
    vec3 pebble=mix(vec3(.36,.356,.30),vec3(.58,.528,.439),hash(id-3.1));
    pebble*=.80+.26*grit+.18*clamp((-v.x+v.y)/radius,-1.0,1.0);
    return mix(sand,pebble,inside((r-radius)/2.65)*smoothstep(.45,.68,seed));
}
// Each Fourier component travels with its gravity-capillary frequency.
// Different group velocities spread the radial impulse into a finite packet.
vec2 waves(float radius,float time) {
    vec2 sum=vec2(0);
    for(int i=0;i<15;i++){
        float k=31.0+2.7*float(i);
        float omega=sqrt(1.8*k+.0014*k*k*k);
        float phase=k*radius-omega*time;
        float weight=gauss((k-50.0)/13.4);
        sum+=weight*vec2(cos(phase),-k*sin(phase));
    }
    return sum*(.0027/sqrt(max(radius,.12)))*smoothstep(.015,.14,radius);
}
vec3 sampleWater(vec2 uv,float time,float amplitude) {
    vec3 eye=vec3(.58,2.28,2.94);
    vec3 ray=cameraRay(uv,eye,vec3(0,0,0),.309);
    float t=-eye.y/min(ray.y,-.01);
    vec2 center=vec2(-.075,.038);
    vec2 projected=(eye+t*ray).xz-center;
    // Only the leading impulse is kept. The spectral sum is periodic in radius.
    float envelopeCenter=.36*time;
    float spread=.18+.09*time;
    float envelope=gauss((length(projected)-envelopeCenter)/spread);
    vec2 wave=waves(length(projected),time)*amplitude*envelope;
    t=(wave.x-eye.y)/ray.y;
    vec3 at=eye+t*ray;
    vec2 q=at.xz-center;
    wave=waves(length(q),time)*amplitude*envelope;
    vec2 ripple=wave.y*q/max(.001,length(q));
    vec2 breeze=.018*vec2(sin(3.0*at.z+2.0*at.x),cos(4.2*at.x-at.z));
    vec3 n=normalize(vec3(-ripple.x-breeze.x,1.0,-ripple.y-breeze.y));
    vec3 rr=refract(ray,n,.7502);
    vec2 bottom=at.xz+rr.xz*(.30/max(.1,-rr.y));
    vec3 transmission=bed(bottom)*vec3(.46,.82,.90);
    float light=.5+.5*cos(length(q)*39.0-9.0*time+.8);
    transmission+=vec3(.105,.12,.076)*light*envelope*min(1.0,abs(wave.y))*amplitude;
    float f=.070+.89*pow(1.0-max(dot(n,-ray),0.0),4.0);
    vec3 reflected=studio(reflect(ray,n));
    vec3 reflecting=reflect(ray,n);
    float skyBand=gauss((reflecting.x+.41*reflecting.z+.18)/.17);
    reflected+=vec3(.44,.61,.67)*skyBand;
    vec3 water=mix(transmission,reflected,f+.088);
    water+=vec3(.08,.16,.17)*max(0.0,-wave.y)*envelope;
    return water;
}
void main() {
    float cycle=fract(.31+max(uTime,0.0)*.067);
    float time=.17+6.9*cycle;
    float amplitude=smoothstep(.015,.1,cycle)*(1.0-smoothstep(.79,1.0,cycle));
    vec2 p=screen(); vec3 c=vec3(0);
    for(int j=0;j<4;j++){
        vec2 offset=vec2(float(j%2),float(j/2))-.5;
        c+=.25*sampleWater(p+offset*pixel()*.52,time,amplitude);
    }
    fragColor=finish(c);
}
