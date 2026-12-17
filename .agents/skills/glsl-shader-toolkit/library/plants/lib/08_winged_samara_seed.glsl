#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-08-winged-samara-seed
// Paired Amur maple fruit under transmitted light. uResolution only.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;

float pixel(){ return 2.0 / min(uResolution.x, uResolution.y); }
vec2 screen(){ return (gl_FragCoord.xy - 0.5*uResolution)*pixel(); }
float sat(float x){ return clamp(x,0.0,1.0); }
float hash(vec2 p){
    vec3 q=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
float noise2(vec2 p){
    vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float fbm(vec2 p){
    return .56*noise2(p)+.28*noise2(p*2.07+11.)+.16*noise2(p*4.13-5.);
}
float cover(float d){
    float aa=max(.00001,min(fwidth(d),.2))*.65;
    return 1.-smoothstep(-aa,aa,d);
}
mat2 turn(float a){ float c=cos(a),s=sin(a); return mat2(c,s,-s,c); }
float segment(vec2 p,vec2 a,vec2 b){
    vec2 v=b-a; return length(p-a-v*clamp(dot(p-a,v)/dot(v,v),0.,1.));
}

// Project each wing into its own tilted local frame. The rounded tip and
// thin neck share a continuous outline, independent of the vein pattern.
vec3 mericarp(vec3 back,vec2 p,float lengthWing,float tilt,float width,float seed){
    vec2 q=turn(-tilt)*p;
    float t=clamp(q.x/lengthWing,0.,1.);
    float curve=.07*sin(3.14159*t)-.032*t*t;
    float chord=width*(.97+.037*sin(17.*t+seed)+.016*sin(41.*t))*(.10+.90*smoothstep(.03,.64,t))*sqrt(max(0.,1.-pow(t,4.4)));
    float y=q.y-curve+.020*t*t*sin(8.*t+seed);
    float d=max(abs(y+.68*chord)-chord,max(-q.x,q.x-lengthWing));
    float crossWing=clamp((.32*chord-y)/max(.0005,2.*chord),0.,1.);
    // Long, oblique veins branch out of the spar and run into the free margin.
    float v=t-.56*crossWing*(.25+.75*t)+.072*crossWing*crossWing;
    float capillary=fbm(vec2(v*103.,crossWing*8.7)+seed);
    float mainVein=abs(fract(v*13.+.16*sin(21.*v)+.5)-.5);
    float vein=exp(-10.*mainVein);
    float fork=exp(-17.*abs(fract(v*13.+.47*smoothstep(.22,.85,crossWing)+.5)-.5));
    float mesh=fbm(vec2(v*180.,crossWing*30.)+seed);
    float pigment=sat(.19+.50*(1.-crossWing)-.18*sin(t*4.)+.22*mesh+.13*capillary);
    vec3 membrane=mix(vec3(.94,.73,.34),vec3(.71,.255,.115),pigment);
    membrane=mix(membrane,vec3(.93,.79,.43),.5*smoothstep(.65,.99,t));
    float secondary=exp(-12.*abs(fract(v*26.+.37*sin(crossWing*3.+14.*t)+.5)-.5));
    float camber=sin(3.14159*crossWing+.75*t);
    membrane*=.77+.26*mesh+.12*capillary+.085*camber-.09*vein-.050*secondary-.055*fork*smoothstep(.2,.65,crossWing);
    float radial=8.7*crossWing*(.7+.25*t)+1.30*t+1.6*t*t+.14*sin(4.*crossWing+8.*t);
    float strand=exp(-16.*abs(fract(radial+.5)-.5));
    membrane*=1.-.21*strand*(.35+.65*capillary);
    float spar=exp(-abs(y-.30*chord)/(.004+.008*(1.-t)));
    membrane=mix(membrane,vec3(.49,.29,.105),spar*.78);
    vec3 col=mix(back,membrane,cover(d)*(.83+.15*vein));
    vec2 e=turn(.28)*(q-vec2(.055,-.027))/vec2(.163,.098);
    float r=dot(e,e),z=sqrt(max(.0001,1.-r));
    float grooves=fbm(vec2(e.x*4.,e.y*14.+1.1*sin(3.*e.x))+seed);
    vec3 n=normalize(vec3(turn(tilt)*e,z));
    vec3 nut=mix(vec3(.31,.28,.11),vec3(.68,.59,.27),grooves);
    nut*=.50+.58*max(0.,dot(n,normalize(vec3(-.48,.66,.63))));
    float dimple=length((e-vec2(-.18,.21))*vec2(1.4,2.2));
    nut*=1.-.25*exp(-4.*dimple*dimple);
    nut+=vec3(.12,.09,.037)*pow(max(n.z,0.),5.);
    return mix(col,nut,cover(r-1.));
}
void main(){
    vec2 p=screen(), joint=vec2(-.08,-.21);
    float grain=fbm(p*8.);
    vec3 paper=mix(vec3(.78,.735,.615),vec3(.94,.91,.80),.51+.28*grain-.10*dot(p,p));
    vec2 q=p-joint;
    paper*=1.-.20*exp(-dot((q-vec2(.07,-.135))*vec2(2.6,6.),
                            (q-vec2(.07,-.135))*vec2(2.6,6.)));
    float stalk=segment(q,vec2(-.024,-.014),vec2(-.108,.28));
    paper=mix(paper,vec3(.39,.33,.16),cover(stalk-.011));
    vec3 col=mericarp(paper,q,.89,2.64,.133,9.);
    col=mericarp(col,q,1.08,.57,.199,1.);
    fragColor=vec4(col,1);
}
