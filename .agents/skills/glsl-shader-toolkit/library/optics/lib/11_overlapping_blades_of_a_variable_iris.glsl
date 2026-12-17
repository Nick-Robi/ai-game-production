#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-optics-lib-11-overlapping-blades-of-a-variable-iris
// Overlapping blades of a variable iris
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uTime;
out vec4 fragColor;
const float PI=3.14159265;
const float FAR=24.;
float sq(float x){return x*x;}
mat2 spin(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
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

struct Finish {vec3 base;float metal;float rough;};
struct View {vec3 eye;vec3 at;float focal;};
uniform float uOpen;
View view(){return View(vec3(1.78,3.40,2.58),vec3(0,.22,0),3.75);}
float aperture(){return clamp(.34+.19*sin(uTime)+.23*uOpen,.12,.65);}
float ringBody(vec3 p,float outer,float inner,float h,float bevel){
    return extrude(max(length(p.xz)-outer,inner-length(p.xz)),abs(p.y)-h,bevel);
}
vec3 leafCoords(vec3 p){
    float r=length(p.xz),a=atan(p.z,p.x),open=aperture(),sector=2.*PI/9.;
    float circum=open/cos(.5*sector);
    float turn=acos(clamp(open/max(r,circum),0.,1.))-.5*sector;
    float pivot=.27+.74*open;
    float sweep=(a-pivot-turn-.13*max(r-circum,0.))/sector;
    return vec3(fract(sweep),floor(sweep),r*cos(mod(a-pivot,sector)-sector*.5)-open);
}
vec2 scene(vec3 p){
    float r=length(p.xz);
    vec2 m=vec2(ringBody(p-vec3(0,.118,0),1.116,.825,.115,.028),2);
    // Expose one sector of the cover so the leaf pivots can be seen.
    float lid=ringBody(p-vec3(0,.287,0),1.101,.810,.057,.016);
    lid=max(lid,min(p.x+.27*p.z,p.z-.37*p.x));
    float phi=atan(p.z,p.x);
    float sector=mod(phi+.53,2.0944)-1.0472;
    vec2 topFastener=vec2(r*cos(sector)-.972,r*sin(sector));
    float screwHole=length(topFastener)-.040;
    lid=max(lid,-screwHole);
    m=nearer(m,vec2(lid,2));
    if(min(p.x+.27*p.z,p.z-.37*p.x)<-.04){
        vec3 head=vec3(topFastener.x,p.y-.327,topFastener.y);
        float screw=disk(head,.033,.008,.003);
        screw=max(screw,-box3(head-vec3(0,.008,0),vec3(.019,.004,.004),.001));
        m=nearer(m,vec2(screw,3));
    }
    m=nearer(m,vec2(ringBody(p-vec3(0,.219,0),1.122,1.071,.027,.009),3));
    vec3 leaf=leafCoords(p);
    float level=.240+.018*(1.-leaf.x)+.012*smoothstep(.46,.85,r);
    float blade=max(max(-leaf.z,r-.992),abs(p.y-level)-.011);
    m=nearer(m,vec2(blade,4));
    float angle=atan(p.z,p.x);
    float folded=mod(angle+.3491,.698132)-.3491;
    vec3 pin=vec3(r*cos(folded)-.938,p.y-.263,r*sin(folded));
    m=nearer(m,vec2(disk(pin,.033,.031,.006),5));
    float pegAngle=-.57+.9*aperture();
    vec2 at=spin(-pegAngle)*p.xz-vec2(1.105,0);
    float lever=box3(vec3(at.x-.10,p.y-.216,at.y),vec3(.144,.033,.046),.018);
    return nearer(m,vec2(lever,5));
}
vec3 floorColor(vec3 p){
    float r=length(p.xz);
    vec3 card=vec3(.74,.626,.398);
    float reticle=min(abs(r-.115)-.005,abs(r-.40)-.006);
    reticle=min(reticle,max(min(abs(p.x),abs(p.z))-.003,abs(r-.18)-.075));
    return mix(mix(card,vec3(.065,.086,.084),1.-smoothstep(0.,.004,reticle)),vec3(.124,.146,.158),smoothstep(.701,.704,r));
}
Finish material(vec3 p,float id){
    float r=length(p.xz),a=atan(p.z,p.x);
    if(id==2.)return Finish(vec3(.108,.129,.146)*(.975+.025*cos(r*864.)),.825,.18);
    if(id==3.)return Finish(vec3(.09,.105,.114)*(.82+.18*cos(a*140.)),.72,.22);
    if(id==5.)return Finish(vec3(.58,.365,.133),.91,.175);
    vec3 leaf=leafCoords(p);
    float sheen=.5+.5*cos(leaf.y*.698+.62);
    float lip=smoothstep(.002,.047,leaf.x);
    return Finish(mix(vec3(.034,.050,.062),vec3(.158,.180,.192),sheen)*(.76+.24*lip),.83,.235);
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
    vec3 a=render(vec2(-.375,.125))+render(vec2(.125,.375));
    vec3 b=render(vec2(.375,-.125))+render(vec2(-.125,-.375));
    vec3 linear=max(vec3(0),.25*(a+b));
    vec3 c=pow(linear/(.90+.36*linear),vec3(.45455));
    fragColor=vec4(clamp(c,0.,1.),1.);
}
