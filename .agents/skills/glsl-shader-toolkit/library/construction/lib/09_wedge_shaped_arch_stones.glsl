#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-construction-lib-09-wedge-shaped-arch-stones
// Voussoir arch | deep limestone ring, keystone and bearing courses.
// WebGL2: draw a full-screen triangle and set uResolution to the framebuffer size.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;

const float PI=3.14159265359;
const float GROUND=-0.005;
float pixelSize;

struct Hit {float d; int id;};
struct Finish {vec3 pigment; float roughness; float metallic; float relief;};
Hit nearer(Hit a, Hit b){if(a.d<b.d)return a;return b;}
float hash(vec2 p){
    vec3 q=fract(vec3(p.xyx)*vec3(.1031,.11369,.13787));
    q+=dot(q,q.yzx+19.19);
    return fract((q.x+q.y)*q.z);
}
float noise(vec2 p){
    vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float grainNoise(vec2 p){return .58*noise(p)+.29*noise(p*2.13+7.)+.13*noise(p*4.43-3.);}
float box3(vec3 p,vec3 c,vec3 h,float r){
    vec3 q=abs(p-c)-h+r;
    return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.)-r;
}
float slab(float d,float v,float h){
    vec2 q=vec2(d,abs(v)-h);
    return min(max(q.x,q.y),0.)+length(max(q,0.));
}
mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,s,-s,c);}
Finish finish(vec3 pigment,float rough,float metal,float relief){
    return Finish(clamp(pigment,.006,1.),rough,metal,relief);
}
// A deep voussoir ring with a dressed margin, projecting outer lip and lime beds.
const float SPRING=1.04,INNER=.94,OUTER=1.47,ANGLE=PI/15.;
float ringSection(vec2 p,float innerRadius,float outerRadius){
    float r=length(p);
    return max(max(innerRadius-r,r-outerRadius),-p.y);
}
Hit model(vec3 p){
    vec2 v=p.xy-vec2(0.,SPRING);
    float mortar=slab(ringSection(v,INNER+.024,OUTER-.014),p.z,.337);
    float a=clamp(atan(v.y,v.x+.000001),0.,PI-.00001);
    int i=clamp(int(floor(a/ANGLE)),0,14);
    float phi=(float(i)+.5)*ANGLE;
    vec2 local=rot(-phi)*v;
    float depth=.39+.013*sin(float(i)*2.3);
    float outer=OUTER,inner=INNER;
    if(i==7){depth+=.065;outer+=.107;inner-=.023;}
    float wedge=max(.006+abs(local.y)*cos(ANGLE*.5)-local.x*sin(ANGLE*.5),
                    ringSection(v,inner+.007,outer-.007));
    float stone=slab(wedge,p.z,depth)-.003;
    Hit h=nearer(Hit(stone,1+i),Hit(mortar,60));
    // Individual hood moulds follow each radial bed.
    float mould=max(wedge,OUTER-.075-length(v));
    h=nearer(h,Hit(slab(mould,p.z-.016,depth+.028)-.008,1+i));
    float x=abs(p.x);
    int row=clamp(int(floor((p.y-.10)/.269)),0,2);
    float block=box3(vec3(x,p.y,p.z),vec3(1.227,.238+.269*float(row),0.),vec3(.312,.132,.402),.014);
    float bed=box3(vec3(x,p.y,p.z),vec3(1.227,.52,0.),vec3(.298,.42,.371),.005);
    h=nearer(h,nearer(Hit(block,20+row+int(p.x>0.)*3),Hit(bed,60)));
    float base=box3(vec3(x,p.y,p.z),vec3(1.227,.066,0.),vec3(.405,.066,.455),.014);
    float cap=box3(vec3(x,p.y,p.z),vec3(1.227,.968,0.),vec3(.397,.070,.465),.012);
    float bevel=clamp((p.y-.847)/.065,0.,1.);
    float neck=box3(vec3(x,p.y,p.z),vec3(1.227,.867,0.),vec3(.319+.061*bevel,.056,.403+.048*bevel),.008);
    return nearer(h,Hit(min(min(base,cap),neck),38));
}
Finish sampleFinish(vec3 p,vec3 n,int id){
    vec2 uv=abs(n.z)>.67?p.xy:vec2(p.z,p.y+p.x*.44);
    float chalk=grainNoise(uv*9.+float(id));
    float sand=noise(uv*137.);
    if(id==60)return finish(vec3(.52,.483,.40)*(.80+.19*sand),.93,0.,.36*sand);
    float seed=hash(vec2(float(id),6.));
    vec3 base=mix(vec3(.68,.593,.461),vec3(.87,.789,.638),seed);
    vec2 v=p.xy-vec2(0.,SPRING);
    float angle=atan(v.y,v.x+.000001);
    float bedDistance=length(v)*abs(sin((fract(angle/ANGLE)-.5)*ANGLE));
    // Toothed chisel passes stop at a smooth, hand-dressed border.
    float margin=min(min(abs(length(v)-INNER),abs(length(v)-OUTER)),length(v)*sin(.5*ANGLE)-bedDistance);
    float tooling=smoothstep(.025,.052,margin)*float(id<=15);
    vec2 marks=rot((seed-.5)*.65)*uv;
    float pass=noise(vec2(floor(marks.x*9.),floor(marks.y*11.))+seed);
    float cut=.5+.5*sin(dot(marks,vec2(121.,-141.))+9.*pass+3.*noise(uv*5.+seed));
    cut*=smoothstep(.24,.67,chalk);
    float pores=smoothstep(.74,.89,sand)*smoothstep(.35,.66,chalk);
    float bedding=grainNoise(vec2(uv.x*2.9,uv.y*25.+1.2*sin(uv.x*2.3))+seed*6.);
    base*=.92+.14*bedding;
    return finish(base*(.83+.21*chalk+.04*sand-.09*pores-.044*cut*tooling),.79,0.,
                  .24*chalk+.30*pores+.29*cut*tooling);
}
// Bounds limit intersection work and preserve silhouette detail against the floor.
bool interval(vec3 ro,vec3 rd,float margin,out float enter,out float leave){
    vec3 safeDir=mix(vec3(.000001),rd,greaterThan(abs(rd),vec3(.000001)));
    vec3 a=(vec3(-1.78,-.10,-.61)-margin-ro)/safeDir,b=(vec3(1.78,2.73,.66)+margin-ro)/safeDir;
    vec3 lo=min(a,b),hi=max(a,b);
    enter=max(0.,max(lo.x,max(lo.y,lo.z)));
    leave=min(hi.x,min(hi.y,hi.z));
    return leave>=enter;
}
vec3 surfaceNormal(vec3 p){
    float e=max(.0007,pixelSize*.12);
    vec2 k=vec2(1.,-1.)*e;
    return normalize(k.xyy*model(p+k.xyy).d+k.yyx*model(p+k.yyx).d+
                     k.yxy*model(p+k.yxy).d+k.xxx*model(p+k.xxx).d);
}
float shadow(vec3 p,vec3 l){
    float start,end;
    if(!interval(p,l,.95,start,end))return 1.;
    float t=max(.018,start),visible=1.;
    for(int i=0;i<76;i++){
        if(t>end)break;
        float d=model(p+l*t).d;
        if(d<.001)return 0.;
        visible=min(visible,4.0*d/max(.025,t));
        t+=clamp(d*.9,.009,.48);
    }
    return smoothstep(.0,1.,visible);
}
float occlusion(vec3 p,vec3 n){
    float blocked=0.,w=1.;
    for(int i=1;i<=4;i++){
        float d=.038*float(i*i);
        blocked+=w*max(0.,(d-model(p+n*d).d)/d);
        w*=.54;
    }
    return clamp(1.-.43*blocked,.28,1.);
}
// Large light cards and a dark studio horizon make metal curvature legible.
vec3 studio(vec3 r,float rough){
    float sky=smoothstep(-.25,.91,r.y);
    vec3 env=mix(vec3(.10,.095,.099),vec3(.63,.72,.84),sky);
    float card=dot(r,normalize(vec3(-.75,.75,.50)));
    float edge=.085+.45*rough;
    env+=vec3(2.6,2.25,1.78)*smoothstep(.52-edge,.52+edge,card)*
         (1.-smoothstep(.65-edge,.65+edge,abs(r.x+.38*r.z)));
    env+=vec3(1.55,1.75,2.1)*smoothstep(.70-edge,.70+edge,dot(r,normalize(vec3(.8,.42,-.56))));
    return env;
}
vec3 renderSample(vec2 screen){
    vec3 eye=normalize(vec3(2.1,2.8,8.5)),right=normalize(cross(vec3(0,1,0),eye)),up=cross(eye,right);
    vec3 film=clamp(uResolution.y/max(1.,uResolution.x),.85,1.)*1.91*(screen.x*right+screen.y*up);
    vec3 ro=vec3(0.,1.26,.0)+eye*9.+film;
    vec3 rd=normalize(-eye+film*.019);
    float floorT=(GROUND-ro.y)/rd.y;
    float nearT,farT,t=0.;bool found=false;Hit hit=Hit(1.,0);
    if(interval(ro,rd,0.,nearT,farT)){
        t=nearT;
        for(int i=0;i<156;i++){
            if(t>min(floorT,farT))break;
            hit=model(ro+t*rd);
            if(hit.d<max(.00075,pixelSize*.10)){found=true;break;}
            t+=max(.0006,hit.d*.82);
        }
    }
    vec3 p=ro+rd*(found?t:floorT),n=vec3(0,1,0);
    Finish f;
    float ao=1.;
    if(found){
        n=surfaceNormal(p);
        f=sampleFinish(p,n,hit.id);
        ao=occlusion(p,n);
        // Object-space finite differences keep detail continuous at silhouettes.
        vec3 tangent=normalize(cross(n,abs(n.y)<.8?vec3(0,1,0):vec3(1,0,0)));
        vec3 bitangent=cross(n,tangent);
        float delta=clamp(pixelSize*.62,.002,.016);
        float du=sampleFinish(p+delta*tangent,n,hit.id).relief-f.relief;
        float dv=sampleFinish(p+delta*bitangent,n,hit.id).relief-f.relief;
        n=normalize(n-.0027*(du*tangent+dv*bitangent)/delta);

    }else{
        float grit=grainNoise(p.xz*4.3);
        vec3 c=vec3(.302,.33,.346)*(.80+.024*grit+.21*exp(-.095*dot(p.xz+vec2(.9,-1.3),p.xz+vec2(.9,-1.3))));
        f=finish(c,.91,0.,0.);
        ao=1.-.16*exp(-2.7*max(0.,model(p).d));
    }
    vec3 l=normalize(vec3(-4.,5.4,3.)),v=-rd,h=normalize(l+v);
    float nl=max(0.,dot(n,l)),nv=clamp(dot(n,v),.01,1.);
    float vis=1.;
    if(nl>0.){
        vec3 origin=p+n*.006;
        vis=.52*shadow(origin,normalize(l+vec3(-.065,0.,.055)))+
            .48*shadow(origin,normalize(l+vec3(.075,.02,-.045)));
    }
    float bounce=.21+.29*max(n.y,0.)+.14*max(dot(n,normalize(vec3(.8,.1,-.6))),0.);
    vec3 base=pow(f.pigment,vec3(2.2));
    vec3 diffuse=base*(1.-f.metallic)*(bounce*vec3(.88,.95,1.08)*ao+
                 nl*vis*vec3(1.12,1.02,.88)*1.10);
    float fres=.034+.966*pow(1.-nv,5.);
    vec3 F=mix(vec3(fres),mix(base,vec3(1.),.35*pow(1.-nv,4.)),f.metallic);
    float nh=max(dot(n,h),0.),rough=f.roughness;
    vec3 reflected=studio(reflect(rd,n),rough);
    vec3 spec=F*(reflected*mix(.26,1.,f.metallic)*mix(.48,1.,ao)
                 +vis*nl*(1.4-rough)*pow(nh,mix(130.,9.,rough)));
    return diffuse+spec;
}
void main(){
    float shorter=max(1.,min(uResolution.x,uResolution.y));
    pixelSize=2.*1.91/shorter;
    vec2 uv=(2.*gl_FragCoord.xy-uResolution)/shorter;
    vec2 jitter=vec2(.47,.27)/shorter;
    vec3 c=.5*(renderSample(uv-jitter)+renderSample(uv+jitter));
    // Gentle shoulder retains the pale grain and polished highlights.
    c=c/(1.+.27*c);
    fragColor=vec4(pow(max(c,0.),vec3(1./2.2)),1.);
}
