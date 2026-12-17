#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-11-sunflower-seed-head-packing
// Maturing sunflower capitulum, with retained florets and striped achenes. uResolution only.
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

const float tau=6.2831853;
vec3 ligules(vec3 col,vec2 p,float ring){
    float count=mix(26.,33.,ring),a=atan(p.y,p.x+.00001);
    float index=round(a*count/tau+.39*ring);
    for(int j=-1;j<=1;j++){
        float id=mod(index+float(j),count), seed=hash(vec2(id,ring));
        float phi=(id-.39*ring+.22*(seed-.5))*tau/count;
        vec2 q=turn(-phi)*p;
        float t=sat((q.x-.59)/(.25+.15*seed));
        float bend=(seed-.48)*.14*t*t+.025*sin(5.*t+id)*t;
        float width=(.047+.025*hash(vec2(id+3.,ring)))*pow(max(0.,sin(3.14159*t)),.61);
        float v=(q.y-bend)/max(.001,width);
        float d=max(abs(q.y-bend)-width,max(.59-q.x,q.x-(.84+.15*seed)));
        float curl=.47+.36*cos(2.9*v+.8*seed)+.15*sin(6.*t+id);
        vec3 pigment=mix(vec3(.71,.35,.049),vec3(.99,.78,.22),sat(.32+.5*t+.23*curl));
        pigment*=.80+.18*curl+.032*cos(21.*v+t*2.)+.025*seed;
        pigment*=.67+.33*smoothstep(.63,.86,q.x)+.06*curl;
        pigment+=vec3(.060,.044,.014)*exp(-29.*abs(abs(v)-.89));
        col=mix(col,pigment,1.-smoothstep(-pixel(),pixel(),d));
    }
    return col;
}
void main(){
    vec2 p=screen(),q=turn(.15)*(p-vec2(.015,.02));q.y/=.82;
    float r=length(q),a=atan(q.y,q.x+.00001);
    vec3 bg=mix(vec3(.075,.12,.102),vec3(.23,.29,.16),.63*fbm(p*3.)+.14);
    float stem=abs(p.x-.17+.23*p.y)-.042;
    bg=mix(bg,vec3(.23,.32,.12)*(.79+.20*cos(76.*p.x)),cover(max(stem,p.y+.33)));
    vec3 col=ligules(bg,q,0.);col=ligules(col,q,1.);
    float rim=.707+.009*sin(29.*a+.8*sin(4.*a));
    float husk=fbm(q*vec2(64.,90.));
    col=mix(col,mix(vec3(.29,.21,.072),vec3(.55,.39,.11),husk),cover(r-rim));
    // Locate neighbouring sites by inverting the square-root spiral.
    vec2 g=q+vec2(.012*sin(5.*q.y),.010*sin(6.*q.x));
    float expected=dot(g,g)*1090./(.69*.69);
    float closest=40.,best=0.; vec2 local=vec2(0),axis=vec2(1.,0.);
    for(int j=-76;j<=76;j++){
        float i=floor(expected)+float(j);
        if(i<0.||i>=1090.)continue;
        float theta=i*2.39996323;
        vec2 ray=vec2(cos(theta),sin(theta)),perp=vec2(-ray.y,ray.x);
        vec2 v=g-.69*sqrt((i+.5)/1090.)*ray;
        vec2 e=vec2(dot(v,ray),dot(v,perp))/vec2(.0225,.0182);
        e.y*=1.+.13*clamp(e.x,-1.,1.);
        float d=dot(e,e);
        if(d<closest){closest=d;local=e;best=i;axis=ray;}
    }
    float seed=hash(vec2(best,1.)), maturity=smoothstep(.18,.43,r+.04*sin(4.*a));
    float shell=sqrt(max(.0,1.-min(closest,1.)));
    vec2 slope=local.x*axis+local.y*vec2(-axis.y,axis.x);
    vec3 n=normalize(vec3(slope*.57+q*.45,shell+.16));
    float light=max(0.,dot(n,normalize(vec3(-.49,.62,.64))));
    float stripe=exp(-65.*pow(abs(abs(local.y)-.37-.07*sin(3.*local.x+seed)),2.));
    vec3 achene=mix(vec3(.145,.118,.085),vec3(.32,.265,.174),seed);
    achene+=vec3(.36,.31,.22)*stripe*(.31+.61*seed);
    achene*=.62+.63*light;
    float throat=length(local);
    vec3 floret=mix(vec3(.36,.21,.074),vec3(.89,.56,.15),
        exp(-8.*abs(throat-.64-.13*cos(5.*atan(local.y,local.x+.001)+best)))*(.58+.30*seed)+.20*shell);
    floret+=vec3(.27,.19,.045)*exp(-19.*dot(local-.12,local-.12));
    col=mix(col,mix(floret,achene,maturity),(1.-smoothstep(.97,1.10,closest))*cover(r-.695));
    fragColor=vec4(col,1);
}
