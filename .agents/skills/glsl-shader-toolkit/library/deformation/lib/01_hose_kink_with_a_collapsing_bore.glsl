#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-deformation-lib-01-hose-kink-with-a-collapsing-bore
// Hose kink with a collapsing bore
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uTime;
out vec4 fragColor;
const float PI=3.14159265;
const float FAR=24.;
float sq(float x){return x*x;}
mat2 spin(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}

float phaseNoise(vec3 p){
    uvec3 k=uvec3(ivec3(floor(p)));
    uint v=(k.x*2246822519u)^(k.y*3266489917u)^(k.z*668265263u);
    v=(v^(v>>13u))*2246822519u;
    return float(v>>8u)/16777216.-.5;
}
float line(float x,float width){return 1.-smoothstep(width,width+.003,abs(x));}

struct Finish {vec3 base;float metal;float rough;};
struct View {vec3 eye;vec3 at;float focal;};
View view(){return View(vec3(.37,3.74,2.95),vec3(-.10,.23,.27),3.78);}
float bendR(){return .324-.071*sin(uTime);}
float sweep(){return 2.05+.23*sin(uTime);}
vec3 section(vec3 p){
    float R=bendR(),a=sweep();
    vec2 v=spin(.18)*(p.xz-vec2(.49,-.34));
    vec2 radial=vec2(sin(a),-cos(a));
    vec2 finalTangent=vec2(cos(a),sin(a));
    vec2 center=vec2(0,R);
    float phi=clamp(atan(v.x,R-v.y),0.,a);
    float s=phi*R;
    vec2 n=vec2(sin(phi),-cos(phi));
    vec2 path=center+R*n;
    vec2 join=center+R*radial;
    float after=max(dot(v-join,finalTangent),0.);
    vec2 first=vec2(min(v.x,0.),0.);
    vec2 last=join+after*finalTangent;
    float nearest=dot(v-path,v-path);
    if(dot(v-first,v-first)<nearest){
        path=first;s=first.x;n=vec2(0,-1);nearest=dot(v-path,v-path);
    }
    if(dot(v-last,v-last)<nearest){
        path=last;s=a*R+after;n=radial;
    }
    float lift=.173*exp(-sq((s-.5*a*R)/.49));
    return vec3(s,length(v-path)*sign(dot(v-path,n)),p.y-.224-lift);
}
vec2 tube(vec3 p){
    vec3 q=section(p);
    float centered=q.x-.50*bendR()*sweep();
    float pinch=(.70+.18*sin(uTime))*exp(-sq(centered/.26));
    float fold=.022*cos(centered*72.)*exp(-sq(centered/.28))*smoothstep(.02,.19,-q.y);
    vec2 radii=vec2(.222*(1.-pinch),.219*(1.+.29*pinch));
    vec2 inner=max(radii-vec2(.043,.044),vec2(.005));
    float outside=(length(q.yz/radii)-1.)*min(radii.x,radii.y)+fold;
    float lumen=(length(q.yz/inner)-1.)*min(inner.x,inner.y)+fold*.5;
    float endcap=max(-1.86-q.x,q.x-(sweep()*bendR()+.86));
    // A longitudinal cut removes the crown locally, leaving the bent wall
    // and both plies visible on the same continuous piece of hose.
    float window=min(q.z-.025+.16*q.y,.54-abs(centered));
    float bound=max(max(outside,-lumen),max(window,endcap));
    float mat=outside>=bound-.001?2.:(-lumen>=bound-.001?3.:4.);
    return vec2(bound*.68,mat);
}
vec2 scene(vec3 p){return tube(p);}
// Project the whole elbow onto the bench. The raised fold has a wider
// penumbra than either straight length in contact with the surface.
float groundShadow(vec3 p){
    vec3 q=section(p-vec3(.12,0,-.094));
    float c=q.x-.50*bendR()*sweep();
    float height=.173*exp(-sq(c/.49));
    q=section(p-vec3(.12+.53*height,0,-.094-.43*height));
    float end=max(-1.86-q.x,q.x-(sweep()*bendR()+.86));
    float width=.197*(1.-.52*exp(-sq(c/.26)));
    float distanceToHose=max(abs(q.y)-width,end);
    float penumbra=.065+.45*height;
    return .25+.75*smoothstep(-penumbra,penumbra,distanceToHose);
}
vec3 floorColor(vec3 p){return vec3(.29,.31,.31)*(.99+.016*phaseNoise(p*240.));}
Finish material(vec3 p,float id){
    vec3 q=section(p);
    float a=atan(q.z,q.y);
    if(id==3.)return Finish(vec3(.026,.035,.035),.035,.43);
    if(id==4.){
        float cen=q.x-.50*bendR()*sweep();
        float pin=(.70+.18*sin(uTime))*exp(-sq(cen/.26));
        vec2 r=vec2(.222*(1.-pin),.219*(1.+.29*pin));
        float radius=length(q.yz/max(r-.021,vec2(.006)));
        vec3 wall=mix(vec3(.066,.069,.061),vec3(.295,.09,.042),smoothstep(.98,1.02,radius));
        float cord=exp(-sq((radius-1.0)*23.))*(.58+.42*cos(q.x*285.+a*54.));
        return Finish(mix(wall,vec3(.79,.60,.35),cord),0.,.55);
    }
    vec3 rubber=vec3(.287,.051,.026);
    float tracer=line(abs(a-1.08)-.095,.038);
    rubber=mix(rubber,vec3(.65,.47,.20),tracer);
    float fabric=cos(q.x*150.+a*18.)*cos(q.x*150.-a*18.);
    return Finish(rubber*(.97+.048*fabric),.085,.31);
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
        float sh=groundShadow(p);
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
