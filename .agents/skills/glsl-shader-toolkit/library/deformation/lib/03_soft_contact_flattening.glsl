#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-deformation-lib-03-soft-contact-flattening
// Soft contact flattening
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uTime;
out vec4 fragColor;
const float PI=3.14159265;
const float FAR=24.;
float sq(float x){return x*x;}

float box3(vec3 p,vec3 halfSize,float fillet){
    vec3 q=abs(p)-halfSize+fillet;
    return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.)-fillet;
}
float extrude(float profile,float cap,float bevel){
    vec2 q=vec2(profile,cap)+bevel;
    return length(max(q,0.))+min(max(q.x,q.y),0.)-bevel;
}
float disk(vec3 p,float r,float h,float b){return extrude(length(p.xz)-r,abs(p.y)-h,b);}
vec2 nearer(vec2 a,vec2 b){return a.x<b.x?a:b;}

float line(float x,float width){return 1.-smoothstep(width,width+.003,abs(x));}
float gridLine(float x,float period){return abs(fract(x/period+.5)-.5)*period;}
struct Finish {vec3 base;float metal;float rough;};
struct View {vec3 eye;vec3 at;float focal;};
const float INDEX=1.43;
const vec3 EXTINCTION=vec3(.115,1.16,2.81);
const float baseY=.267;
float load(){return .65+.27*sin(uTime);}
float height(){return .764-.279*load();}
float radius(){return .71+.163*load();}
float fraction(){return .93-.32*load();}
float top(){return baseY+(1.+fraction())*height()-.18;}
View view(){return View(vec3(1.45,1.96,3.82),vec3(-.10,.73,-.10),3.31);}
float volume(vec3 p){
    float h=height(),r=radius(),y=p.y-baseY;
    float ellipsoid=(length(vec3(p.x/r,(y-h+.18)/h,p.z/r))-1.)*min(h,r);
    float cut=max(-y,p.y-top());
    float blend=max(.07-abs(cut-ellipsoid),0.)/.07;
    return max(cut,ellipsoid)+.0175*blend*blend;
}
vec2 scene(vec3 p){
    vec2 m=vec2(volume(p),1);
    float base=disk(p-vec3(0,.222,0),1.037,.045,.015);
    vec3 bedPoint=p-vec3(-.075,.095,-.12);
    float bed=box3(bedPoint,vec3(1.057,.093,1.12),.066);
    m=nearer(m,vec2(bed,4));
    // A stationary scale behind the ram marks the changing contact height.
    vec3 post=p-vec3(-.65,.77,-.74);
    m=nearer(m,vec2(box3(post,vec3(.117,.645,.114),.024),5));
    m=nearer(m,vec2(base,2));
    float face=radius()*sqrt(1.-sq(fraction()))+.045;
    float pad=disk(p-vec3(0,top()+.071,0),face,.07,.017);
    m=nearer(m,vec2(pad,3));
    float shank=disk(p-vec3(0,top()+.25,0),.228,.16,.027);
    m=nearer(m,vec2(shank,3));
    float press=disk(p-vec3(0,top()+1.42,0),.156,1.04,.012);
    return nearer(m,vec2(press,3));
}
vec3 floorColor(vec3 p){return vec3(.131,.115,.102);}
Finish material(vec3 p,float id){
    float r=length(p.xz);
    if(id==4.)return Finish(vec3(.062,.108,.119),.64,.26);
    if(id==5.){
        float mark=line(gridLine(p.y,.082),.0035)*smoothstep(-.74,-.69,p.z);
        return Finish(mix(vec3(.27,.316,.326),vec3(.033,.048,.051),mark),.78,.22);
    }
    if(id==3.)return Finish(vec3(.49,.526,.54)*(.981+.019*cos(p.y*880.)),.88,.155);
    vec3 white=vec3(.80,.76,.66);
    float ring=line(r-.958,.008)+line(r-.985,.004);
    float groundMark=(line(gridLine(p.x,.205),.0035)+line(gridLine(p.z,.205),.0035))*.30;
    white=mix(white,vec3(.091,.112,.110),clamp(ring+groundMark,0.,1.));
    float foot=radius()*sqrt(1.-sq(1.-.18/height()));
    white*=1.-.58*exp(-sq((r-foot)/.13));
    white+=vec3(.17,.054,0)*exp(-sq((r-foot-.10)/.13));
    return Finish(white,.11,.23);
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
    vec3 v=refract(rd,n,1./INDEX),o=p-.002*n;
    float path=traverse(o,v);
    vec3 end=o+v*path,en=boundaryNormal(end);
    vec3 outgoing=refract(v,-en,INDEX);
    float escape=1.-INDEX*INDEX*(1.-sq(clamp(dot(en,v),0.,1.)));
    vec3 background=vec3(.19,.18,.16);
    if(escape>0.){
        if(outgoing.y<-.015){
            float gap=(baseY-end.y)/outgoing.y;
            vec3 basePoint=end+max(gap,0.)*outgoing;
            if(length(basePoint.xz)<1.037)background=material(basePoint,2.).base*.76;
            else background=floorColor(basePoint);
        }else background=sky(outgoing,end,.36)*.57;
    }
    // Integrate light scattered toward the viewer along the refracted chord.
    // A chord toward the key supplies the optical depth on the illumination leg.
    vec3 key=normalize(vec3(-1.4,1.7,-.75));
    vec3 glow=vec3(0);
    for(int j=0;j<6;j++){
        float distance=path*(float(j)+.5)/6.;
        float lightingPath=traverse(o+v*distance,key);
        glow+=exp(-(distance+lightingPath)*vec3(.58,1.45,3.1));
    }
    vec3 pigment=vec3(.86,.265,.041);
    vec3 color=background*exp(-path*(EXTINCTION+vec3(.87)))*smoothstep(.005,.24,escape);
    color+=pigment*(.09+.71*glow*path/6.)+vec3(.14,.020,.003)*(1.-exp(-path*1.8));
    float lightWrap=.38+.62*max(dot(n,normalize(vec3(-.7,.8,.4))),0.);
    color+=vec3(.14,.036,.007)*lightWrap;
    float axial=(p.y-baseY+.18)/height()-1.;
    float mark=line(gridLine(atan(p.z,p.x),PI/8.),.008)*line(axial,.07);
    color=mix(color,vec3(.79,.56,.27),.40*mark);
    float fresnel=.029+.971*pow(1.-clamp(-dot(rd,n),0.,1.),5.);
    return mix(color,sky(reflect(rd,n),p,.16),fresnel);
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
