#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-liquids-lib-06-capillary-bridge-between-solids
// A pendular water bridge between two glazed ceramic beads.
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

vec3 studio(vec3 d) {
    vec3 c=mix(vec3(.055,.093,.102),vec3(.48,.61,.62),smoothstep(-.76,.87,d.y));
    float panel=smoothstep(-.8,-.76,d.x)*(1.-smoothstep(-.33,-.28,d.x))
               *smoothstep(-.1,-.04,d.y)*(1.-smoothstep(.88,.93,d.y));
    float strip=exp(-20.*abs(d.x-.68-.13*d.y))*smoothstep(-.55,.20,d.y);
    return c+vec3(1.,.94,.79)*panel+vec3(.65,.81,.91)*strip;
}

const float ballRadius=.70;
vec3 background(vec2 p) {
    float glow=exp(-1.8*dot(p-vec2(-.43,.15),p-vec2(-.43,.15)));
    float bands=.17*exp(-5.*abs(p.x-.40*p.y-.37))+.13*exp(-7.*abs(p.x+.60));
    return mix(vec3(.16,.13,.12),vec3(.59,.47,.31),.22+.55*glow+bands);
}
vec3 porcelain(vec3 n,vec3 view,float seed,float wet) {
    float grain=.54+.37*(terrain(n.xy*20.+seed)-.5);
    vec3 base=mix(vec3(.70,.67,.56),vec3(.91,.87,.72),grain);
    float dust=smoothstep(.77,.92,noise2(n.xy*161.+seed));
    base*=1.-.14*dust;
    vec3 light=normalize(vec3(-.48,.64,.60));
    float diffuse=.48+.53*max(dot(n,light),0.)+.08*n.y;
    vec3 refl=reflect(-view,n);
    return base*diffuse*(1.-.15*wet)+studio(refl)*(.055+.15*wet)+
           vec3(.55,.52,.41)*pow(max(dot(refl,light),0.),52.);
}
float ballHit(vec3 ro,vec3 rd,vec3 center) {
    vec3 q=ro-center;
    float b=dot(rd,q), h=b*b-dot(q,q)+ballRadius*ballRadius;
    if(h<=0.) return 100.;
    float root=sqrt(h);
    if(-b-root>.0001) return -b-root;
    return -b+root>.0001?-b+root:100.;
}
float neckRadius(float y,float gap) {
    // An even meridian with a finite waist; the wetted contact radius broadens
    // until the interface enters the two sphere surfaces.
    float waist=.146+.26*(.18-gap);
    float s=abs(y)/(.17+gap);
    return waist+.20*s*s+.027*s*s*s*s;
}
vec3 render(vec2 p) {
    float t=uTime+2.41;
    float gap=.12+.048*sin(.90*t);
    vec3 top=vec3(0.,ballRadius+gap,0.),bottom=-top;
    vec3 ro=vec3(p,2.4), rd=vec3(0.,0.,-1.);
    float a=ballHit(ro,rd,top),b=ballHit(ro,rd,bottom);
    float solid=min(a,b); vec3 col=background(p);
    if(solid<10.) {
        vec3 n=normalize(ro+solid*rd-(a<b?top:bottom));
        float wet=1.-smoothstep(.24,.45,abs(p.y));
        col=porcelain(n,-rd,a<b?12.:5.,wet);
        col*=.94+.06*smoothstep(.01,.4,abs(p.y)-gap);
    }
    float r=neckRadius(p.y,gap);
    float z=sqrt(max(0.,r*r-p.x*p.x));
    if(abs(p.y)<gap+.125 && abs(p.x)<r && ro.z-z<solid) {
        float slope=(neckRadius(p.y+.001,gap)-neckRadius(p.y-.001,gap))/.002;
        vec3 n=normalize(vec3(p.x,-r*slope,z));
        vec3 point=vec3(p,z),ray=refract(rd,n,1./1.333);
        float t1=ballHit(point+.001*ray,ray,top),t2=ballHit(point+.001*ray,ray,bottom);
        float travel=min(t1,t2);
        vec3 through=background(p+ray.xy*1.55);
        if(travel<2.) {
            vec3 hit=point+ray*(travel+.001);
            vec3 ballNormal=normalize(hit-(t1<t2?top:bottom));
            float grazing=smoothstep(0.,.63,abs(dot(ballNormal,ray)));
            through=mix(through,porcelain(ballNormal,-ray,2.,1.),grazing);
        }
        float thick=2.*z;
        through*=exp(-vec3(3.4,.67,.46)*thick);
        vec3 reflection=studio(reflect(rd,n));
        float fres=.036+.86*pow(1.-max(0.,n.z),4.);
        float strip=exp(-13.*abs(reflect(rd,n).x-.62));
        col=mix(through,reflection,fres)+.09*reflection+vec3(.30,.40,.37)*strip;
    }
    return col;
}
void main() {
    vec2 p=mat2(.985,.174,-.174,.985)*frame()*.76; vec2 dx=vec2(.64/min(uResolution.x,uResolution.y),0.);
    vec3 col=(render(p-dx-dx.yx)+render(p+dx-dx.yx)+render(p-dx+dx.yx)+render(p+dx+dx.yx))*.25;
    fragColor=vec4(col,1.);
}
