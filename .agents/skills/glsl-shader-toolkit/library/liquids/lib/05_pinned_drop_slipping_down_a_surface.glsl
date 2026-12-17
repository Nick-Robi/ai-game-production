#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-liquids-lib-05-pinned-drop-slipping-down-a-surface
// Rain held on a waxy leaf; the rear contact releases as the advancing belly slides.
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

// Leaf coordinates put the midrib and its arching lateral veins in one surface.
vec3 leaf(vec2 p) {
    vec2 q=mat2(.88,-.475,.475,.88)*p;
    float axis=q.x+.09*sin(2.*q.y)-.15;
    float side=sign(axis),x=abs(axis);
    float lateral=q.y-.58*x-.21*x*x+.018*sin(8.*q.y+4.*x);
    float row=fract(3.85*lateral+.16*sin(1.6*lateral))-.5;
    float vein=exp(-abs(row)/(.026+.023*exp(-4.*x)))*exp(-.65*x);
    float rib=exp(-abs(axis)/.023);
    float sub=abs(fract(15.*lateral+1.5*x+.32*terrain(14.*q))-.5);
    float cells=.7*terrain(q*17.)+.3*noise2(q*138.);
    float ridge=sin(6.283*(row+.5))*.055*exp(-1.8*x);
    vec3 blade=mix(vec3(.066,.184,.106),vec3(.29,.43,.17),
                   .22+.52*cells+.12*sin(2.*lateral)+.09*side);
    blade+=ridge+vec3(.06,.09,.025)*exp(-sub/.10);
    blade=mix(blade,vec3(.50,.52,.21),.48*vein+.66*rib);
    return blade*(.83+.18*exp(-1.8*length(p+vec2(.39,.47))));
}
// The body advances during the pinned interval. After release its rear follows.
vec3 dropState(float t) {
    float age=fract(t/7.);
    float belly=.20-.32*smoothstep(.08,.62,age)-1.95*smoothstep(.61,.96,age);
    float pin=.54-1.98*smoothstep(.65,.94,age);
    float grow=smoothstep(0.,.15,age);
    return vec3(belly,mix(belly+.02,pin,grow),grow);
}
float dropForm(vec2 p,vec3 state) {
    vec2 center=vec2(-.09+.035*(.18-state.x),state.x);
    vec2 q=p-center;
    float extension=max(.12,state.y-center.y);
    float h=q.y/extension;
    float r=.25*max(.03,state.z);
    if(q.y<0.) return length(q/vec2(r,r*1.09))-1.;
    float width=r*sqrt(max(0.,1.-clamp(h,0.,1.)*clamp(h,0.,1.)))*
                mix(1.,.31,smoothstep(.02,1.,h));
    return max((abs(q.x+.037*sin(PI*clamp(h,0.,1.)))-width)/r,(q.y-extension)/r);
}
float smallDrops(vec2 p,out float radius) {
    vec2 cell=floor(p*2.8),q=fract(p*2.8)-.5;
    vec2 c=.62*(vec2(hash(cell+9.),hash(cell+23.))-.5);
    radius=.012+.049*pow(hash(cell+2.),2.);
    return length((q-c)/2.8)/radius-1.;
}
float capHeight(vec2 p,vec3 state) {
    float r; float small=smallDrops(p,r);
    vec2 center=vec2(-.09+.035*(.18-state.x),state.x);
    vec2 q=p-center;
    float bodyRadius=.25*max(.03,state.z),height;
    if(q.y>0.) {
        float h=clamp(q.y/max(.12,state.y-state.x),0.,1.);
        float taper=mix(1.,.31,smoothstep(.02,1.,h));
        float x=(q.x+.037*sin(PI*h))/(bodyRadius*taper);
        height=(1.-h*h-x*x)*taper*taper;
    } else {
        vec2 ell=q/(bodyRadius*vec2(1.,1.09));
        height=1.-dot(ell,ell);
    }
    float a=.22*state.z*sqrt(max(0.,height));
    float b=r*.83*sqrt(max(0.,1.-pow(clamp(1.+small,0.,1.),2.)));
    return max(a,b*smoothstep(-.13,.04,dropForm(p,state)));
}
void main() {
    vec2 p=frame(); float t=uTime+3.65;
    vec3 state=dropState(t);
    float radius,d=min(dropForm(p,state),smallDrops(p,radius));
    vec2 e=vec2(.002,0.);
    float h=capHeight(p,state);
    vec2 g=vec2(capHeight(p+e,state)-capHeight(p-e,state),
                capHeight(p+e.yx,state)-capHeight(p-e.yx,state))/.004;
    vec3 n=normalize(vec3(-g,1.));
    vec3 ray=refract(vec3(0.,0.,-1.),n,1./1.333);
    vec3 refl=reflect(vec3(0.,0.,-1.),n);
    vec3 substrate=leaf(p);
    float ds=min(dropForm(p-vec2(.025,-.043),state),smallDrops(p-vec2(.005,-.008),radius));
    substrate*=.69+.31*smoothstep(-.13,.34,ds);
    float trail=exp(-abs(p.x+.085)/.048)*smoothstep(state.x+.12,state.x+.37,p.y)
                *(1.-smoothstep(.53,.72,p.y));
    substrate=mix(substrate,substrate*vec3(.74,.83,.77),.55*trail);
    vec3 lens=leaf(p+ray.xy*h/max(.22,-ray.z))*vec3(.89,.98,.93);
    float fres=.04+.82*pow(1.-n.z,3.);
    vec3 trees=mix(vec3(.053,.105,.075),vec3(.72,.87,.85),smoothstep(.36,.64,terrain(refl.xy*3.8+7.)));
    lens=mix(lens,trees,.09+fres);
    lens+=vec3(.98,.99,.84)*pow(max(dot(refl,normalize(vec3(-.42,.57,.71))),0.),82.);
    lens+=vec3(.31,.41,.23)*exp(-abs(d+.16)/.085)*smoothstep(.2,.85,n.x-n.y);
    float aa=max(fwidth(d),.004);
    fragColor=vec4(mix(substrate,lens,1.-smoothstep(-aa,aa,d)),1.);
}
