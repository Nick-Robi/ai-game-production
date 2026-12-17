#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-liquids-lib-04-rivulet-splitting-around-an-obstacle
// Runoff splitting at a river pebble on a sloping granite slab.
// uResolution: framebuffer dimensions in pixels. Optional uTime: seconds (default 0).
precision highp float;
uniform vec2 uResolution;
uniform float uTime;
out vec4 fragColor;
const float PI=3.14159265;
vec2 frame() {
    return (2.*gl_FragCoord.xy-uResolution)/min(uResolution.x,uResolution.y);
}

float hash(vec2 p) {
    vec3 q=fract(p.xyx*vec3(.1031,.1030,.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
float noise2(vec2 p) {
    vec2 i=floor(p),f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float terrain(vec2 p) {
    mat2 m=mat2(1.62,1.19,-1.19,1.62);
    return .54*noise2(p)+.27*noise2(m*p+7.1)+.13*noise2(m*m*p+19.)+
           .06*noise2(m*m*m*p-8.3);
}

// Signed banks of two unequal flow paths, measured in the plane of the slab.
float banks(vec2 p) {
    float bend=.12*sin(3.3*p.y+.7)+.085*p.y;
    float split=exp(-pow(abs(p.y+.01)/.51,2.6));
    float axis=mix(bend,-.12*p.y,split);
    float left=abs(p.x-axis+.396*split)-(.158+.027*sin(5.*p.y+1.));
    float right=abs(p.x-axis-.367*split)-(.094+.027*cos(4.*p.y));
    float pool=length((p-vec2(.01,.01))/vec2(.365,.447))-1.;
    return min(min(left,right),.25*pool)+.021*(terrain(vec2(14.,8.)*p)-.5);
}
float flowHeight(vec2 p,float t) {
    float d=banks(p);
    float full=1.-smoothstep(-.065,.007,d);
    float phase=35.*p.y+11.*p.x*p.x+4.*sin(6.*p.x+2.*p.y)+5.2*t;
    float ripples=(sin(phase)+.38*sin(1.83*phase+2.4*p.x))*.006;
    float meniscus=.023*exp(-abs(d+.016)/.018);
    return full*(.031+ripples)+meniscus;
}
vec3 granite(vec2 p) {
    float fold=.13*terrain(4.*p)+.045*noise2(18.*p);
    float bedding=terrain(vec2(3.,13.)*vec2(p.x,p.y+.41*p.x+fold));
    float pits=noise2(132.*p);
    float mica=smoothstep(.69,.91,pits)*noise2(55.*p);
    float crack=abs(sin(7.*(p.y+.28*p.x+fold)+1.5*terrain(2.*p)));
    vec3 col=mix(vec3(.32,.265,.19),vec3(.72,.63,.47),bedding);
    col*=.79+.27*noise2(47.*p)+.14*pits;
    col*=.89+.11*smoothstep(.006,.037,crack)*(.55+.45*noise2(8.*p));
    return col+vec3(.18,.15,.10)*mica;
}
vec3 pebble(vec2 p,vec2 center,vec2 axes,float angle,float seed,vec3 under) {
    mat2 rot=mat2(cos(angle),sin(angle),-sin(angle),cos(angle));
    vec2 q=rot*(p-center)/axes;
    float radial=length(q)+.056*(terrain(3.4*q+seed)-.5);
    float aa=max(.001,fwidth(radial));
    float shadow=length(rot*(p-center-vec2(.035,-.048)*axes.x/.32)/(axes*1.07));
    under*=.52+.48*smoothstep(.74,1.18,shadow);
    float cap=sqrt(max(0.,1.-radial*radial));
    vec2 xy=transpose(rot)*(q*vec2(.85,1.08));
    vec3 n=normalize(vec3(xy,1.22*cap+.01));
    vec2 tex=q+vec2(.44,-.34)*cap;
    float grain=terrain(tex*7.+seed);
    float quartz=abs(sin(4.*tex.y+2.7*tex.x+2.*terrain(3.*tex+seed)));
    float seam=(1.-smoothstep(.018,.068,quartz))*(.45+.55*noise2(38.*tex));
    vec3 mineral=mix(vec3(.155,.168,.162),vec3(.46,.41,.32),grain);
    mineral+=vec3(.32,.29,.21)*seam+.095*(noise2(76.*tex)-.5);
    float light=max(0.,dot(n,normalize(vec3(-.48,.59,.66))));
    vec3 rock=mineral*(.55+.86*light)*mix(.66,1.,smoothstep(.02,.47,cap));
    rock+=vec3(.21,.23,.21)*pow(max(dot(n,normalize(vec3(-.23,.35,.91))),0.),19.);
    return mix(under,rock,1.-smoothstep(1.-aa,1.+aa,radial));
}
void main() {
    vec2 p=frame(); p=mat2(.955,-.296,.296,.955)*p;
    p.y=p.y*1.16+.035; float t=uTime+1.7;
    float d=banks(p),aa=max(fwidth(d),.0015);
    vec2 e=vec2(.0025,0.);
    vec2 slope=vec2(flowHeight(p+e,t)-flowHeight(p-e,t),
                    flowHeight(p+e.yx,t)-flowHeight(p-e.yx,t))/.005;
    vec3 n=normalize(vec3(-slope,1.));
    vec3 ray=reflect(normalize(vec3(.07,.39,-.92)),n);
    vec3 bed=granite(p)*mix(.52,1.,smoothstep(.00,.09,d));
    vec3 water=granite(p-.055*n.xy)*vec3(.66,.77,.74);
    float trees=smoothstep(.30,.67,terrain(ray.xy*vec2(5.,7.)+3.));
    vec3 reflected=mix(vec3(.18,.27,.22),vec3(.72,.84,.85),trees);
    water=mix(water,reflected,.16+.45*pow(1.-abs(dot(n,normalize(vec3(-.07,-.39,.92)))),2.));
    water+=vec3(.65,.65,.54)*pow(max(dot(ray,normalize(vec3(-.37,.58,.72))),0.),48.);
    float trace=pow(.5+.5*sin(61.*p.x+4.*sin(5.*p.y)+5.*terrain(p*9.+vec2(0,.9*t))),8.);
    water+=.055*trace*(1.-smoothstep(-.10,0.,d));
    // Small bubbles follow each bypass rather than crossing the obstacle.
    float foam=0.;
    for(int i=0;i<16;i++) {
        float id=float(i),side=i<7?1.:-1.;
        float y=1.68-3.36*fract(.15*t+hash(vec2(id,18.)));
        float fork=exp(-pow(abs(y+.01)/.51,2.6));
        float x=mix(.12*sin(3.3*y+.7)+.085*y,-.12*y,fork);
        x+=fork*(side>0.?.367:-.396)+.108*(hash(vec2(id,5.))-.5);
        float rr=.004+.006*hash(vec2(id,17.));
        vec2 local=p-vec2(x,y);
        float bubble=abs(length(local)-rr);
        foam=max(foam,(1.-smoothstep(rr*.19,rr*.38+aa,bubble))*(.25+.48*fork));
    }
    water=mix(water,vec3(.84,.87,.77),foam);
    vec3 col=mix(bed,water,1.-smoothstep(-aa,aa,d));
    col=pebble(p,vec2(.024,.01),vec2(.32,.395),-.38,1.4,col);
    col=pebble(p,vec2(-.65,.55),vec2(.097,.064),.58,8.,col);
    col=pebble(p,vec2(.61,-.56),vec2(.053,.084),.8,14.,col);
    col=pebble(p,vec2(.52,-.64),vec2(.032,.037),-.3,20.,col);
    fragColor=vec4(col,1.);
}
