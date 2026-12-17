#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-16-water-staining
// An old supply-pipe penetration leaks into lime plaster; retreating water leaves ochre rims.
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

float box(vec2 p,vec2 halfSize,float radius) {
    vec2 d=abs(p)-halfSize+radius;
    return length(max(d,0.0))+min(max(d.x,d.y),0.0)-radius;
}

float bump(float h) {
    vec2 g=vec2(dFdx(h),dFdy(h))/pixel();
    return dot(normalize(vec3(-g,1)),normalize(vec3(-.52,.69,.74)));
}

vec4 finish(vec3 color) {
    return vec4(clamp(color,0.0,1.0),1.0);
}

float footprint(vec2 p,float extent) {
    vec2 q=p-vec2(-.19,.28);
    q.x-=.073*sin(4.0*q.y)+.092*q.y;
    float noise=fbm(p*6.8)-.48;
    float basin=length((q-vec2(.06,-.26))*vec2(1.02,1.18))-.46*extent;
    float channel=length((q-vec2(-.10,-.45))*vec2(2.8,1.04))-.44*extent;
    float side=length((q-vec2(.28,-.23))*vec2(1.52,1.24))-.30*extent;
    return min(basin,min(channel,side))+.134*noise+.012*(fbm(p*47.0)-.5);
}
void main() {
    vec2 p=screen(), c=p-vec2(-.18,.385);
    float stoneGrain=fbm(p*56.0), mottling=fbm(p*8.0);
    float edge=footprint(p,1.0+.049*(1.0-exp(-.13*max(uTime,0.0))));
    float inner=edge+.112+.042*sin(5.0*p.x+2.8*p.y);
    float recent=edge+.228+.09*p.x+.077*sin(6.0*p.y);
    float salt=exp(-abs(edge+.011)*45.0)*smoothstep(.31,.70,stoneGrain);
    float roughness=.012*fbm(p*11.0)+.0037*stoneGrain+.003*salt;
    vec3 plaster=mix(vec3(.755,.715,.596),vec3(.884,.846,.734),mottling);
    vec3 col=plaster*(.79+.23*bump(roughness)+.06*stoneGrain);
    col=mix(col,vec3(.65,.503,.305)*(.89+.18*mottling),(1.0-smoothstep(-.030,.036,edge))*(.23+.21*mottling));
    col*=1.0-(.15+.18*stoneGrain)*exp(-abs(edge)*115.0);
    col+=vec3(.19,.18,.14)*salt;
    col*=1.0-.26*exp(-abs(inner)*72.0)*(.49+.73*mottling)-.045*inside(inner);
    col+=vec3(.081,.071,.052)*gauss((inner+.020)/.015)*stoneGrain;
    col=mix(col,vec3(.465,.417,.329)*(.77+.37*mottling),.40*(1.0-smoothstep(-.055,.04,recent)));
    float wick=gauss((c.x-.024*sin(c.y*12.0))/.030)*smoothstep(.05,.31,-c.y)*(1.0-smoothstep(.60,.78,-c.y));
    col*=1.0-.14*wick;
    // Elliptical escutcheon, lip, recessed screw holes and the upright pipe.
    vec2 e=c*vec2(1.0,1.15);
    float r=length(e), az=atan(e.y,e.x);
    col*=1.0-.56*gauss(max(0.0,length((c-vec2(.021,-.032))*vec2(1,1.15))-.24)/.036);
    float patina=fbm(c*23.0);
    vec3 brass=mix(vec3(.40,.292,.174),vec3(.38,.44,.349),smoothstep(.34,.62,patina));
    vec3 flange=brass*(.73+.22*cos(az-2.37)+.19*stoneGrain);
    flange+=vec3(.31,.274,.171)*gauss((r-.221)/.007)*(.65+.34*cos(az-2.35));
    flange*=1.0-.62*gauss((r-.151)/.010);
    col=mix(col,flange,inside(r-.24));
    vec2 screw=vec2(abs(e.x)-.186,e.y);
    col=mix(col,vec3(.23,.206,.153),inside(length(screw)-.020));
    col*=1.0-.72*inside(box(rot(.38)*screw,vec2(.014,.0035),.003));
    // A short elbow turns out from the wall and continues up through the frame.
    float bend=clamp(c.y/.16,0.0,1.0);
    float dist=length(vec2(c.x-.034*bend,min(c.y,0.0)))-.102;
    col*=1.0-.37*gauss(max(0.0,dist-.019)/.03);
    float nx=clamp((c.x-.034*bend)/.102,-1.0,1.0);
    float barrel=sqrt(max(0.0,1.0-nx*nx));
    vec3 pipe=mix(vec3(.293,.162,.095),vec3(.562,.343,.191),.34+.42*patina);
    pipe*=.44+.54*barrel-.25*nx;
    pipe+=vec3(.27,.191,.105)*gauss((nx+.48)/.20)*(.69+.31*patina);
    float collar=gauss((c.y-.158)/.016);
    pipe=mix(pipe,brass*(.55+.52*barrel),collar);
    col=mix(col,pipe,inside(dist));
    fragColor=finish(col);
}
