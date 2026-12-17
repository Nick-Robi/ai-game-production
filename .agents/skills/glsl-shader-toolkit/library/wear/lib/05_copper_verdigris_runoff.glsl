#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-05-copper-verdigris-runoff
// Copper scupper with a rolled lip and a layered verdigris wash down its splash plate.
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

vec3 copper(vec3 n,float oxide,float grain) {
    vec3 metal=vec3(.68,.355,.228)*(.32+.62*studio(n,.36));
    metal*=.85+.20*grain;
    vec3 crust=mix(vec3(.09,.31,.25),vec3(.52,.73,.58),grain);
    return mix(metal,crust,clamp(oxide,0.,1.));
}
vec3 study(vec2 p) {
    vec2 q=rotate(-.055)*p;
    float weather=fbm(q*5.), grains=fbm(q*70.);
    float run=.36-q.y;
    float fan=.16+.30*smoothstep(.0,1.35,run);
    float wander=.072*sin(3.*run)+.028*sin(8.*run);
    float x=q.x+.32-wander;
    float flow=fbm(vec2((x+.02*sin(8.*q.y))*16.,q.y*2.6));
    float trickle=fbm(vec2(x*51.+1.6*sin(3.1*q.y),q.y*3.3));
    float shelf=smoothstep(-.17,.05,run);
    float wet=shelf*(1.-smoothstep(fan*.49,fan*1.39,abs(x)+.12*(flow-.5)));
    // Two drainage lines leave opposite points of the lower lip, then feather into the wash.
    float edgeFlow=gauss((abs(x+.024)-fan*.64)/(.023+.025*smoothstep(0.,1.,run)));
    float trace=wet*(.16+.48*flow+.45*trickle+.12*weather+.22*edgeFlow);
    // Repeated wetting leaves channels of exposed brown copper between pale crusts.
    float streak=smoothstep(.38,.83,trace+.19*(grains-.5));
    float margin=gauss((abs(x)-fan*.84)/.083)*shelf;
    float lap=q.x-.81-.045*q.y;
    float standing=.09*gauss(lap/.050)+.025*gauss((lap-.070)/.028);
    float dents=.0034*fbm(q*13.)+.0003*grains;
    vec3 n=heightNormal(standing+dents+.005*streak);
    float general=smoothstep(.68,.85,weather+.15*grains+.21*gauss(lap/.14));
    vec3 col=copper(n,max(streak,general*.70),.51*flow+.49*grains);
    col*=.65+.20*weather+.17*gauss((q.x+.2*q.y+.5)/.74)+.15*streak;
    col+=vec3(.06,.14,.12)*streak*trickle;
    float ledge=gauss((length((q-vec2(-.29,.31))/vec2(.32,.12))-.69)/.63);
    col*=1.-.40*ledge;
    col=mix(col,vec3(.12,.20,.15),.32*margin*(1.-streak));
    col*=1.-.32*gauss((lap-.053)/.019);
    // Oblique drain barrel projects from above the plate. The lip is an elliptical annulus.
    vec2 pipe=rotate(-.28)*(q-vec2(-.36,.38));
    float width=.265;
    float side=abs(pipe.x)-width;
    float cut=length(vec2(pipe.x/width,pipe.y/.107));
    float barrel=inside(side)*smoothstep(-.012,.012,pipe.y);
    float shadow=exp(-max(0.,pipe.x-width-.047)/.073)*smoothstep(.0,.16,pipe.y)*smoothstep(.24,.29,pipe.x);
    col*=1.-.36*shadow;
    float nx=clamp(pipe.x/width,-1.,1.);
    vec3 tubeN=normalize(vec3(nx,.15,sqrt(max(.001,1.-nx*nx))));
    float tubeWeather=fbm(pipe*vec2(14.,4.));
    float tarnish=smoothstep(.48,.79,tubeWeather+.10*grains+.12*abs(nx));
    vec3 tube=copper(tubeN,tarnish,.45*tubeWeather+.55*grains);
    tube*=.76+.24*sqrt(max(0.,1.-nx*nx))+.13*gauss((nx+.52)/.23);
    float bead=gauss((pipe.y-.14)/.035);
    tube+=bead*vec3(.16,.116,.064)-.11*gauss((pipe.y-.10)/.015);
    col=mix(col,tube,barrel);
    vec3 lip=copper(normalize(vec3(nx,-.53,1.)),.58*tarnish,grains)+.13*gauss((cut-.99)/.048);
    col=mix(col,lip,inside(cut-1.08));
    vec3 bore=mix(vec3(.037,.040,.03),vec3(.27,.155,.083),smoothstep(-.074,.082,pipe.y)*(.58+.39*tubeWeather));
    return mix(col,bore,inside(cut-.86));
}

void main() {
    vec2 position=(2.0*gl_FragCoord.xy-uResolution)/max(1.0,min(uResolution.x,uResolution.y));
    fragColor=vec4(clamp(study(position),0.0,1.0),1.0);
}
