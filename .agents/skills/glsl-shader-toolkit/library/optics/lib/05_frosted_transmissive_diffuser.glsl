#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-optics-lib-05-frosted-transmissive-diffuser
// Frosted transmissive diffuser
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uTime;
out vec4 fragColor;
const float PI=3.14159265;
const float FAR=24.;
float sq(float x){return x*x;}
mat2 spin(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}

float extrude(float profile,float cap,float bevel){
    vec2 q=vec2(profile,cap)+bevel;
    return length(max(q,0.))+min(max(q.x,q.y),0.)-bevel;
}
float disk(vec3 p,float r,float h,float b){return extrude(length(p.xz)-r,abs(p.y)-h,b);}
vec2 nearer(vec2 a,vec2 b){return a.x<b.x?a:b;}
float phaseNoise(vec3 p){
    uvec3 k=uvec3(ivec3(floor(p)));
    uint v=(k.x*2246822519u)^(k.y*3266489917u)^(k.z*668265263u);
    v=(v^(v>>13u))*2246822519u;
    return float(v>>8u)/16777216.-.5;
}
float line(float x,float width){return 1.-smoothstep(width,width+.003,abs(x));}

struct Finish {vec3 base;float metal;float rough;};
struct View {vec3 eye;vec3 at;float focal;};
const float INDEX=1.52;
const vec3 EXTINCTION=vec3(.54,.12,.09);
View view(){return View(vec3(1.19,3.16,3.04),vec3(0,.22,0),3.56);}
vec3 local(vec3 p){p.y-=.32;p.xy=spin(-.16)*p.xy;return p;}
float volume(vec3 p){return disk(local(p),1.02,.074,.021);}
vec2 scene(vec3 p){
    vec2 m=vec2(volume(p),1);
    for(int i=0;i<3;i++){
        float a=2.095*float(i)+.24;
        vec2 foot=.905*vec2(cos(a),sin(a));float h=.248+.162*foot.x;
        vec3 q=p-vec3(foot.x,.5*h,foot.y);
        m=nearer(m,vec2(disk(q,.099,.5*h,.012),2));
    }
    return m;
}
vec3 print(vec2 q){
    q=spin(.26)*q;
    vec3 c=vec3(.77,.70,.53);
    float r=length(q-vec2(-.49,-.28));
    c=mix(c,vec3(.006,.084,.12),smoothstep(.33,.335,r));
    c=mix(c,vec3(.028,.59,.59),line(r-.67,.16));
    c=mix(c,vec3(.91,.155,.027),line(r-1.07,.105));
    c=mix(c,vec3(.95,.58,.074),line(r-1.27,.026));
    return c;
}
vec3 floorColor(vec3 p){
    vec2 q=spin(-.085)*p.xz;
    vec2 edge=abs(q)-vec2(1.43,1.20);
    vec3 board=vec3(.086,.110,.119);
    return mix(board,print(p.xz),1.-smoothstep(-.002,.002,max(edge.x,edge.y)));
}
Finish material(vec3 p,float id){return Finish(vec3(.125,.143,.149),.83,.23);}
vec3 sky(vec3 d,vec3 p,float rough){
    vec3 c=mix(vec3(.045,.052,.066),vec3(.30,.36,.42),smoothstep(-.20,.8,d.y));
    // Finite-distance strip and window banks give flat faces a changing reflection.
    vec3 a=normalize(d+vec3(.07*p.x,.025*p.y,.08*p.z));
    vec2 uv=a.xz/max(.15,a.y);
    float blur=.085+rough*.89;
    float panel=1.-smoothstep(-blur,blur,max(abs(uv.x+.55)-.63,abs(uv.y+.33)-.83));
    float strip=1.-smoothstep(-blur,blur,max(abs(uv.x-1.32)-.17,abs(uv.y-.27)-1.55));
    float flag=1.-smoothstep(-blur,blur,max(abs(uv.y-1.7)-.23,abs(uv.x)-1.75));
    float above=smoothstep(.05,.25,a.y);
    float azimuth=atan(a.z,a.x);
    float vertical=exp(-sq((azimuth+.95)/(.095+rough*.54)))*
                   smoothstep(-.65,-.15,a.y)*(1.-smoothstep(.39,.78,a.y));
    float window=exp(-sq((azimuth-2.45)/(.20+rough*.6)))*
                 smoothstep(-.26,-.03,a.y)*(1.-smoothstep(.48,.8,a.y));
    c+=vec3(1.95,2.08,2.19)*vertical+vec3(1.36,1.14,.90)*window;
    return c*(1.-.79*flag*above)+above*(vec3(1.85,1.78,1.67)*panel+vec3(1.47,1.77,2.16)*strip);
}
vec3 surfaceNormal(vec3 p){
    const vec2 e=vec2(.0012,0);
    return normalize(vec3(scene(p+e.xyy).x-scene(p-e.xyy).x,scene(p+e.yxy).x-scene(p-e.yxy).x,scene(p+e.yyx).x-scene(p-e.yyx).x));
}
vec2 trace(vec3 o,vec3 d,float limit){
    float t=.002;
    for(int j=0;j<190;j++){
        vec2 m=scene(o+t*d);
        if(m.x<.00066)return vec2(t,m.y);
        t+=max(.00045,m.x*.85);
        if(t>limit)break;
    }
    return vec2(limit,-1);
}
float shadow(vec3 p,vec3 l){
    float t=.018,visibility=1.;
    for(int j=0;j<33;j++){
        vec2 m=scene(p+l*t);
        if(m.y==1.){
            // The translucent penumbra changes continuously across the edge.
            visibility=min(visibility,.69+.31*clamp(m.x*4.4/t,0.,1.));
            t+=clamp(abs(m.x)*.79,.045,.25);
        }else{
            visibility=min(visibility,clamp(4.1*m.x/t,.055,1.));
            if(visibility<.065)break;
            t+=clamp(m.x*.85,.013,.23);
        }
        if(t>2.35)break;
    }
    return visibility;
}
float microfacet(vec3 n,vec3 eye,vec3 light,float roughness){
    vec3 halfVector=normalize(eye+light);
    float ndl=max(dot(n,light),0.),ndv=max(dot(n,eye),.01);
    float nh=max(dot(n,halfVector),0.);
    float width=max(.015,pow(roughness,4.));
    float distribution=width/(PI*sq(nh*nh*(width-1.)+1.));
    return min(3.,distribution*ndl/(4.*(ndl+.16)*(ndv+.16)));
}
vec3 opaque(vec3 p,vec3 n,vec3 rd,float id){
    Finish m=material(p,id);
    vec3 l=normalize(vec3(-2.6,4.6,2.2)-p*.24);
    float shade=shadow(p+.003*n,l);
    float ao=1.;
    for(int j=1;j<=3;j++){
        float s=.038*float(j*j);
        ao-=max(0.,s-scene(p+n*s).x)/s*(.15/float(j));
    }
    vec3 reflection=reflect(rd,n);
    vec3 env=sky(reflection,p,m.rough);
    if(m.metal>.35) {
        for(int j=1;j<4;j++){
            float s=.08*float(j*j);
            env*=mix(.72,1.,smoothstep(.003,.5,scene(p+n*.007+s*reflection).x/s));
        }
    }
    float cosI=clamp(-dot(rd,n),0.,1.);
    vec3 F=mix(mix(vec3(.032),m.base,m.metal),vec3(.95),pow(1.-cosI,5.));
    vec3 diffuse=m.base*(1.-.87*m.metal)*(.28+.17*max(n.y,0.)+.86*max(dot(n,l),0.)*shade);
    vec3 softbox=vec3(.63,.59,.54)*microfacet(n,-rd,l,m.rough)*shade;
    vec3 side=normalize(vec3(2.7,1.9,-.6)-.20*p);
    softbox+=vec3(.24,.31,.38)*microfacet(n,-rd,side,m.rough);
    return max(vec3(0),ao*(diffuse+F*(env*(.65+.35*shade)+softbox)));
}
vec3 boardHit(vec3 o,vec3 d){
    if(d.y>=-.006){vec3 light=sky(d,o,.16);return light/(1.+.80*light);}
    vec3 p=o-d*(o.y/d.y);
    return floorColor(p)*(.59+.46*exp(-.086*dot(p.xz-vec2(-.7,1.4),p.xz-vec2(-.7,1.4))));
}
vec3 behind(vec3 o,vec3 d){
    float floorT=d.y<-.006?clamp(-o.y/d.y,0.,FAR):FAR;
    vec2 h=trace(o,d,floorT);
    if(h.y>1.){vec3 p=o+d*h.x;return opaque(p,surfaceNormal(p),d,h.y);}
    return boardHit(o,d);
}
vec3 boundaryNormal(vec3 p){
    const vec2 e=vec2(.0011,0);
    return normalize(vec3(volume(p+e.xyy)-volume(p-e.xyy),volume(p+e.yxy)-volume(p-e.yxy),volume(p+e.yyx)-volume(p-e.yyx)));
}
float traverse(vec3 o,vec3 d){
    float t=.003;
    for(int i=0;i<105;i++){
        float s=-volume(o+d*t);
        if(s<.00045)break;
        t+=clamp(s*.91,.0006,.45);
        if(t>4.)break;
    }
    return t;
}
vec3 lens(vec3 p,vec3 n,vec3 rd){
    float ior=INDEX;
    float incidence=clamp(dot(-rd,n),0.,1.);
    vec3 v=refract(rd,n,1./ior);
    vec3 o=p-n*.002;
    float depth=traverse(o,v);
    vec3 end=o+v*depth;
    vec3 en=boundaryNormal(end);
    vec3 outDir=refract(v,-en,ior);
    for(int bounce=0;bounce<3;bounce++){
        if(dot(outDir,outDir)>.1)break;
        v=reflect(v,en);o=end-en*.002;
        float back=traverse(o,v);
        depth+=back;end=o+v*back;en=boundaryNormal(end);
        outDir=refract(v,-en,ior);
    }
    vec3 ray=dot(outDir,outDir)<.1?reflect(v,-en):outDir;
    vec3 trans=dot(outDir,outDir)<.1?sky(ray,end,.24)*.37:behind(end+en*.006,ray);
        // A ground face scatters into a cone whose projected footprint grows with its stand-off.
    float spread=(.54+.30*sin(uTime))*(.5+1.5*max(end.y,0.));
    vec3 grit=vec3(0);
    float seed=phaseNoise(p*1490.);
    for(int j=0;j<32;j++){
        float k=float(j)+.5, phi=k*2.39996+6.28318*seed;
        vec2 scatter=spread*sqrt(-log(1.-k/32.))*vec2(cos(phi),sin(phi));
        grit+=boardHit(end,normalize(ray+vec3(scatter.x,0,scatter.y)));
    }
    float ground=smoothstep(.5,.91,dot(n,vec3(-.159,.987,0)));
    float micro=phaseNoise(p*512.)*.047+seed*.048;
    vec3 frost=.71*grit/32.+vec3(.106,.137,.145);
    frost+=vec3(.18,.19,.18)*exp(-sq((p.x+.4*p.z+.57)*3.6));
    trans=mix(trans,frost+micro,ground);
    vec3 atten=exp(-EXTINCTION*depth);
    float base=sq((ior-1.)/(ior+1.));
    float f=base+(1.-base)*pow(1.-incidence,5.);
    vec3 reflected=sky(reflect(rd,n),p,.07);
    if(reflect(rd,n).y<-.01)reflected=boardHit(p,reflect(rd,n));
    return mix(trans*atten,reflected,clamp(f,.025,.98));
}
vec3 render(vec2 offset){
    View camera=view();
    vec3 forward=normalize(camera.at-camera.eye);
    vec3 right=normalize(cross(forward,vec3(0,1,0))),up=cross(right,forward);
    vec2 uv=(2.*(gl_FragCoord.xy+offset)-uResolution)/max(1.,min(uResolution.y,uResolution.x*.75));
    vec3 rd=normalize(camera.focal*forward+uv.x*right+uv.y*up);
    float groundT=rd.y<-.002?min(FAR,-camera.eye.y/rd.y):FAR;
    vec2 h=trace(camera.eye,rd,groundT);
    vec3 p=camera.eye+rd*h.x;
    if(h.y<0.){
        if(groundT>=FAR)return floorColor(vec3(0,0,-12.))*.58;
        vec3 light=normalize(vec3(-2.6,4.6,2.2)-.24*p);
        float sh=shadow(p+vec3(0,.003,0),light);
        float illumination=.58+.49*exp(-.086*dot(p.xz-vec2(-.7,1.4),p.xz-vec2(-.7,1.4)));
        return floorColor(p)*(.32+.68*sh)*illumination;
    }
    vec3 n=surfaceNormal(p);
    if(h.y==1.)return lens(p,n,rd);

    return opaque(p,n,rd,h.y);
}
void main(){
    vec3 a=render(vec2(-.24,.18)),b=render(vec2(.24,-.18));
    vec3 linear=max(vec3(0),.5*(a+b));
    vec3 c=pow(linear/(.90+.36*linear),vec3(.45455));
    fragColor=vec4(clamp(c,0.,1.),1.);
}
