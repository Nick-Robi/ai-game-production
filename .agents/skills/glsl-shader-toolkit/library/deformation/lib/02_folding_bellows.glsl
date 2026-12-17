#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-deformation-lib-02-folding-bellows
// Folding bellows
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uTime;
out vec4 fragColor;
const float PI=3.14159265;
const float FAR=24.;
float sq(float x){return x*x;}

float extrude(float profile,float cap,float bevel){
    vec2 q=vec2(profile,cap)+bevel;
    return length(max(q,0.))+min(max(q.x,q.y),0.)-bevel;
}

vec2 nearer(vec2 a,vec2 b){return a.x<b.x?a:b;}

struct Finish {vec3 base;float metal;float rough;};
struct View {vec3 eye;vec3 at;float focal;};
float span(){return .753-.247*sin(uTime);}
View view(){return View(vec3(2.36,1.98,3.48),vec3(0,.45,0),4.01);}
vec2 scene(vec3 p){
    float h=span(),axis=p.x,r=length(vec2(p.y-.52,p.z));
    float period=2.*h/12.;
    float local=abs(fract((axis+h)/period+.5)-.5)*period;
    // Each section joins an inner valley weld to the next outer crest
    // weld. Distance to the sheet section preserves thickness at any pitch.
    vec2 sheet=vec2(.5*period,.152);
    vec2 q=vec2(local,r-.282);
    float fraction=clamp(dot(q,sheet)/dot(sheet,sheet),0.,1.);
    float skin=length(q-fraction*sheet)-.0105;
    skin=max(skin,abs(axis)-h);
    vec2 m=vec2(skin,2);
    float xx=abs(axis)-h;
    float collar=extrude(max(r-.315,.247-r),abs(xx-.061)-.076,.009);
    m=nearer(m,vec2(collar,3));
    float flange=extrude(max(r-.52,.25-r),abs(xx-.189)-.081,.016);
    float angle=atan(p.z,p.y-.52);
    float holeAngle=mod(angle+PI/6.,PI/3.)-PI/6.;
    float hole=length(vec2(r*cos(holeAngle)-.412,r*sin(holeAngle)))-.047;
    float entrance=.012*smoothstep(.244,.269,xx);
    flange=max(flange,-hole+entrance);
    float recess=extrude(max(r-.350,.277-r),.257-xx,.004);
    flange=max(flange,-recess);
    return nearer(m,vec2(flange,3));
}
vec3 floorColor(vec3 p){return vec3(.049,.069,.087);}
Finish material(vec3 p,float id){
    float r=length(vec2(p.y-.52,p.z));
    if(id==3.){
        float turning=cos(r*790.);
        return Finish(vec3(.62,.651,.671)*(.972+.028*turning),.89,.20);
    }
    float crest=smoothstep(.412,.44,r);
    vec3 oxide=mix(vec3(.38,.397,.434),vec3(.56,.442,.292),smoothstep(.38,.43,r));
    return Finish(mix(oxide,vec3(.72,.70,.625),crest),.90,.19);
}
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

    return opaque(p,n,rd,h.y);
}
void main(){
    vec3 a=render(vec2(-.24,.18)),b=render(vec2(.24,-.18));
    vec3 linear=max(vec3(0),.5*(a+b));
    vec3 c=pow(linear/(.90+.36*linear),vec3(.45455));
    fragColor=vec4(clamp(c,0.,1.),1.);
}
