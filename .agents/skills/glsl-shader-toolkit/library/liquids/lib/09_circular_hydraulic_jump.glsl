#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-liquids-lib-09-circular-hydraulic-jump
// An impinging jet spreads across a cobalt-decorated porcelain basin.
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

float jumpEdge(vec2 p,float t) {
    vec2 v=p/max(length(p),.001);
    return .69+.018*sin(4.1*t)*.6+.030*(terrain(6.*v+vec2(.3*t,0.))-.5);
}
float level(vec2 p,float t) {
    float r=length(p), edge=r-jumpEdge(p,t), a=atan(p.y,p.x+.00001);
    float lip=.074*smoothstep(-.013,.027,edge);
    float eddy=(terrain(25.*p+vec2(.55*t,-.32*t))-.45)*.074;
    float roll=exp(-pow(abs(edge-.039)/.060,2.));
    float outer=.023*terrain(7.*p-.34*t)+.004*sin(29.*edge+3.*sin(3.*a)-2.3*t);
    float inner=.0015*sin(46.*r-7.*t+1.1*sin(4.*a))*exp(-4.*r);
    return .012+lip+roll*(.032+eddy)+mix(inner,outer,smoothstep(-.012,.09,edge))+
           .042*exp(-r/.062);
}
float paintedLine(float d,float w) {
    float aa=max(.0014,min(.009,fwidth(d))*.65);
    return 1.-smoothstep(w-aa,w+aa,abs(d));
}
vec3 glaze(vec2 p) {
    // Underglaze petals and brush rings are fixed to the ceramic under the film.
    vec2 q=p-vec2(.19,.12); float r=length(q),a=atan(q.y,q.x+.00001);
    float pigment=.72+.24*terrain(33.*p);
    float brush=.0018*(noise2(p*92.)-.5);
    float rings=paintedLine(r-1.14+brush,.010)+paintedLine(r-1.107+brush,.0035);
    float petal=abs(sin(4.*a+.20));
    float flower=.13+.24*petal;
    float motif=paintedLine(r-flower+brush,.007)+.55*paintedLine(r-.84*flower,.003);
    motif+=.65*paintedLine(r-.070,.006);
    float dots=length(vec2((r-.42)*20.,sin(8.*a)*2.2));
    motif+=1.-smoothstep(.14,.23,dots);
    vec3 ivory=mix(vec3(.75,.74,.65),vec3(.93,.91,.78),.45+.28*terrain(5.*p));
    return mix(ivory,vec3(.11,.25,.36),clamp(motif+rings,0.,1.)*pigment);
}
void main() {
    vec2 uv=frame(); float t=uTime+4.77;
    vec2 screen=uv+vec2(.10,.13);
    vec2 p=screen/vec2(1.,.65);
    // Find the frontmost contact along the oblique sight line. A steep roller
    // can overlap the thin film behind it in projection.
    float upper=.21,lower=0.;
    for(int stepIndex=1;stepIndex<=18;stepIndex++) {
        float z=.21*(1.-float(stepIndex)/18.);
        vec2 candidate=vec2(screen.x,(screen.y-.76*z)/.65);
        if(z<=level(candidate,t)) {lower=z;break;}
        upper=z;
    }
    for(int stepIndex=0;stepIndex<5;stepIndex++) {
        float z=.5*(lower+upper);
        vec2 candidate=vec2(screen.x,(screen.y-.76*z)/.65);
        if(z<=level(candidate,t)) lower=z;else upper=z;
    }
    p.y=(screen.y-.76*.5*(lower+upper))/.65;
    float h=level(p,t),r=length(p),d=r-jumpEdge(p,t);
    vec2 e=vec2(.0028,0.);
    vec2 g=vec2(level(p+e,t)-level(p-e,t),level(p+e.yx,t)-level(p-e.yx,t))/.0056;
    vec3 n=normalize(vec3(-g,1.));
    vec3 view=normalize(vec3(.0,-.77,.64));
    vec3 ray=refract(-view,n,1./1.333);
    vec2 footprint=p+ray.xy*h/max(.17,-ray.z);
    float shear=sin(39.*atan(p.y,p.x+.00001)+2.*sin(13.*r-4.*t)+2.1*terrain(9.*p));
    float glancing=.020*shear*smoothstep(.08,.27,r)*(1.-smoothstep(-.13,.0,d));
    vec3 col=glaze(footprint+glancing*.026)*mix(vec3(.96,.98,.95),vec3(.70,.83,.83),smoothstep(.02,.11,h));
    vec3 ref=reflect(-view,n);
    float fres=.035+.65*pow(1.-clamp(dot(n,view),0.,1.),4.);
    col=mix(col,studio(vec3(ref.x,ref.z,ref.y)),fres);
    col+=vec3(.8,.9,.83)*glancing;
    float roller=exp(-pow(abs(d-.034)/.054,2.));
    float turbulence=terrain(60.*p+vec2(.8*t,-.61*t));
    float bubbles=roller*smoothstep(.39,.70,turbulence)*.85;
    col=mix(col,vec3(.95,.96,.89),bubbles);
    // A rolled ceramic rim casts a soft contact shadow onto the slate worktop.
    vec2 bowlPos=screen/vec2(1.,.65)-vec2(.16,.08);
    float bowlRadius=length(bowlPos), rim=length(p-vec2(.19,.12));
    col*=.78+.22*(1.-smoothstep(.98,1.55,rim));
    float bevel=smoothstep(1.12,1.32,bowlRadius);
    col=mix(col,vec3(.80,.80,.71)*(.84+.14*cos(atan(bowlPos.y,bowlPos.x)+1.)),.72*bevel);
    col+=vec3(.16,.16,.12)*exp(-abs(bowlRadius-1.30)/.012);
    vec3 slate=mix(vec3(.19,.19,.18),vec3(.35,.33,.28),terrain(14.*screen));
    slate*=.63+.37*smoothstep(1.32,1.47,length(bowlPos-vec2(.025,-.054)));
    col=mix(col,slate,smoothstep(1.326,1.334,bowlRadius));
    // Vertical jet. Fresnel, axial corrugations and the expanded root meet the film.
    vec2 j=screen-vec2(0.,.032);
    float radius=.038+.019*clamp(j.y,0.,1.)+.060*exp(-max(0.,j.y)/.036);
    float axis=.004*sin(16.*j.y-7.*t)*(.4+.6*smoothstep(.02,.56,j.y));
    float across=(j.x-axis)/radius;
    float front=sqrt(max(0.,1.-across*across));
    float jet=max(abs(j.x-axis)-radius,-j.y-.022*front);
    vec3 jetN=normalize(vec3(across,.09*cos(19.*j.y-7.*t),front));
    vec3 jr=reflect(vec3(0.,0.,-1.),jetN);
    vec3 distorted=mix(glaze(vec2(-.22*across,p.y+.24*front)),studio(jr),smoothstep(.02,.87,j.y));
    vec3 jetCol=mix(distorted,studio(jr),.27+.55*pow(1.-front,2.));
    jetCol*=vec3(.84,.92,.92)*(.83+.17*front);
    jetCol+=vec3(.46,.57,.52)*exp(-20.*abs(across+.42+.09*sin(17.*j.y-7.*t)));
    float aa=max(fwidth(jet),.0015);
    fragColor=vec4(mix(col,jetCol,1.-smoothstep(-aa,aa,jet)),1.);
}
