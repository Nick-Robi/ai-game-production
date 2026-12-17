#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-10-seed-pod-splitting-along-a-seam
// Splitting speckled bean pod, with an attached row of seeds. uResolution only.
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
vec3 bump(float height){
    return normalize(vec3(-dFdx(height)/pixel(),-dFdy(height)/pixel(),1.));
}
float segment(vec2 p,vec2 a,vec2 b){
    vec2 v=b-a; return length(p-a-v*clamp(dot(p-a,v)/dot(v,v),0.,1.));
}

const vec3 key=vec3(-.44,.68,.58);
float bow(float t){return .13*sin(3.14159*t)-.12*t+.04*sin(6.*t);}
vec3 valve(vec3 col,vec2 q,float front){
    float t=sat((q.x+.94)/1.85), tip=sin(3.14159*t);
    float gape=pow(max(tip,0.),1.3)*(.13+.10*t);
    float twist=sin(4.6*t+.40);
    float center=bow(t)+mix(gape,-gape*.81,front);
    float halfWidth=pow(max(tip,0.),.65)*mix(.10+.052*twist,.095-.047*twist,front);
    float v=(q.y-center)/max(.002,halfWidth);
    float d=max(abs(q.y-center)-halfWidth,max(-.94-q.x,q.x-.91));
    float pulp=.57+.25*fbm(vec2(t*7.,v*4.))+.18*noise2(vec2(t*97.,v*9.));
    float rib=fbm(vec2(t*9.,v*11.+.9*sin(6.*t)));
    float filaments=fbm(vec2(t*17.,v*47.+3.*t));
    float h=halfWidth*(.39*v*v-.17*v)+.0009*rib;
    vec3 n=bump(h);
    float outer=smoothstep(-.28,.46,front*(.50-twist)+.38*v);
    vec3 hull=mix(vec3(.91,.78,.51),vec3(.52,.35,.155),outer);
    hull*=pulp*(.70+.40*max(dot(n,key),0.)+.14*filaments);
    hull+=vec3(.22,.16,.085)*exp(-35.*abs(abs(v)-.88));
    hull*=1.-.27*exp(-18.*abs(abs(v)-.69));
    return mix(col,hull,cover(d));
}
void main(){
    vec2 p=screen(),q=turn(-.46)*p; q.x*=.94;
    vec3 col=mix(vec3(.125,.155,.143),vec3(.36,.37,.28),.47+.34*fbm(p*2.5)-.17*dot(p,p));
    float t=sat((q.x+.94)/1.85);
    vec2 footprint=vec2((q.x-.03)/1.02,(q.y-bow(t)+.105)/.23);
    float shadow=dot(footprint,footprint);
    col*=1.-.49*exp(-1.3*shadow);
    // The back valve recedes behind the exposed funicles; the near valve
    // passes in front of the beans and narrows as the shell turns edge-on.
    col=valve(col,q,0.);
    for(int j=0;j<6;j++){
        float id=float(j),x=-.64+.243*id;
        float u=(x+.94)/1.85;
        vec2 center=vec2(x,bow(u)+.012*cos(id*2.1));
        float tether=segment(q,center+vec2(-.011,-.036),
            vec2(x+.036,bow(u)-.10*pow(max(sin(3.14159*u),0.),1.3)));
        col=mix(col,vec3(.62,.48,.28),cover(tether-.005));
        vec2 e=turn(.32-.13*sin(id*2.))*(q-center)/vec2(.130,.094);
        e.y+=.33*exp(-4.6*e.x*e.x);
        float r=dot(e,e),z=sqrt(max(.0001,1.-r));
        vec3 n=normalize(vec3(turn(.46)*e,z));
        float fleck=fbm(vec2(e.x*4.,e.y*8.)+id*5.);
        vec3 coat=mix(vec3(.85,.65,.43),vec3(.38,.105,.105),smoothstep(.55,.72,fleck));
        coat*=.43+.65*max(dot(n,key),0.);
        coat*=.80+.20*smoothstep(-.79,.25,e.y);
        coat+=vec3(.065,.040,.025)*pow(max(n.z,0.),3.);
        float scar=length((e-vec2(-.10,-.55))*vec2(1.7,6.));
        coat=mix(coat,vec3(.86,.69,.46),.86*(1.-smoothstep(.72,1.05,scar)));
        coat+=.25*pow(max(dot(n,normalize(key+vec3(0,0,1))),0.),21.);
        float frontEdge=bow(u)-.81*pow(max(sin(3.14159*u),0.),1.3)*(.13+.10*u);
        float lipHeight=pow(max(sin(3.14159*u),0.),.65)*(.095-.047*sin(4.6*u+.40));
        coat*=1.-.29*exp(-44.*abs(q.y-frontEdge-lipHeight));
        col=mix(col,coat,cover(r-1.));
    }
    col=valve(col,q,1.);
    fragColor=vec4(col,1);
}
