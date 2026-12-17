#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-mechanical-lib-11-interleaved-hinge-knuckles
// Five-knuckle butt hinge | unseated wood screw and drawn steel pin.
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
// g.x follows the fibres. A single distorted log volume is sampled on all cuts.
Finish wood(vec3 g,vec3 n,vec3 lightWood,vec3 lateWood,float seed){
    g+=vec3(.71*seed,.23*seed,.09*seed);
    // Swept fibres converge around a branch axis, then straighten along the board.
    vec2 branch=vec2((g.x-.95-seed*.15)*.70,(g.y-.18)*1.9);
    float knot=exp(-2.5*dot(branch,branch));
    float sweep=.11*sin(g.x*.87+seed)+.049*g.x+.084*knot*sin(g.y*4.1);
    g.z+=.26*knot+.049*g.x+.035*sin(g.x*2.3+g.y);
    vec2 section=vec2(g.y+sweep,g.z+.86+.065*sin(g.x*.85)) * vec2(1.,.85);
    float radius=length(section);
    float variation=grainNoise(vec2(g.x*.48,radius*2.6)+seed);
    float cycle=radius*15.3+.59*sin(radius*9.)+.67*variation+.17*noise(vec2(radius*32.,g.x*.9));
    float growth=fract(cycle);
    float late=smoothstep(.58,.91,growth)*(1.-smoothstep(.91,1.,growth));
    float resolve=1.-smoothstep(.018,.065,pixelSize);
    float ray=atan(section.y,section.x+.000001);
    float figure=grainNoise(vec2(g.x*.81, radius*21.7));
    float capillary=noise(vec2(g.x*12.+.7*sin(radius*27.), radius*152.+variation*2.));
    float fineFibre=grainNoise(vec2(g.x*4.2+seed,radius*121.+variation*4.));
    float curling=noise(vec2(g.x*1.7,radius*37.))+noise(vec2(g.x*2.9,radius*71.));
    float vessel=smoothstep(.68,.91,capillary)*(.42+.58*smoothstep(.52,.9,growth));
    vec3 c=mix(lightWood,lateWood,.115+.31*figure+(.12+.10*abs(n.x))*late*resolve);
    c*=.81+.17*variation+.10*figure+.11*fineFibre+.045*(curling-1.);
    c*=1.-.13*knot*smoothstep(.40,.85,noise(vec2(g.x*12.,radius*24.)));
    float end=abs(n.x);
    // Vessel mouths are short elliptical pores on the transverse cut.
    vec2 poreCell=section*vec2(113.,82.);
    vec2 cell=floor(poreCell);
    vec2 center=.25+.50*vec2(hash(cell+seed),hash(cell+seed+18.));
    float poreRadius=length((fract(poreCell)-center)*vec2(.86,1.26));
    float pores=1.-smoothstep(.09,.27+min(.16,10.*pixelSize),poreRadius);
    c*=1.-resolve*(.105*vessel+.21*end*pores*(.35+.65*late));
    c*=1.-end*(.065+.08*late);
    float medullary=smoothstep(.80,.92,noise(vec2(ray*38.,radius*4.+.4*g.x)));
    c+=lightWood*.073*medullary*(.35+.65*end);
    return finish(c,.39+.13*end+.08*vessel,0.,.055*late+.075*vessel+.08*fineFibre);
}
// A hinge leaf in its local, unrotated mounting plane.
vec3 leafPoint(vec3 p,float hand){
    p.xy-=vec2(0.,.68);
    if(hand>0.)p.xy=rot(-.30)*p.xy;
    p.x*=hand;
    return p;
}
Hit model(vec3 p){
    Hit hit=Hit(10.,0);
    for(int side=0;side<2;side++){
        float hand=side==0?-1.:1.;
        vec3 q=leafPoint(p,hand);
        float timber=box3(q,vec3(.85,-.42,0),vec3(.66,.255,1.50),.032);
        float leaf=box3(q,vec3(.828,-.125,0),vec3(.59,.050,1.36),.047);
        // All three pilot holes continue into the backing. One screw is partly withdrawn.
        float index=clamp(round(q.z/.93),-1.,1.);
        vec3 s=q-vec3(abs(index)>.1?.97:.60,0.,index*.93);
        float r=length(s.xz);
        leaf=max(leaf,-(r-(.052+.075*clamp((s.y+.164)/.095,0.,1.))));
        timber=max(timber,-(r-.048));
        hit=nearer(hit,Hit(timber,side+1));
        // Round to the nearest knuckle owned by this leaf, including from outside its end.
        float lane=clamp(round(((q.z+1.055)/.525-float(side))*.5),0.,side==0?2.:1.);
        float center=-1.055+(2.*lane+float(side))*.525;
        {
            vec3 b=q-vec3(0.,0.,center);
            float outer=slab(length(b.xy)-.212,b.z,.239)-.006;
            float bore=length(b.xy)-.104;
            float socket=max(outer,-bore);
            float strap=box3(b,vec3(.151,-.125,0),vec3(.165,.049,.236),.010);
            leaf=min(leaf,min(socket,strap));
        }
        hit=nearer(hit,Hit(leaf,3+side));
        float lift=(side==1 && index==1.)?.32:0.;
        float sy=s.y-lift;
        float neck=slab(r-.043,sy+.255,.132);
        float threadPhase=sy/.036+atan(s.z,s.x+.000001)/(2.*PI);
        float thread=slab(r-(.046+.010*(1.-abs(2.*fract(threadPhase)-1.))),sy+.25,.12);
        float taper=clamp((sy+.174)/.095,0.,1.);
        float headTop=-.074+.009*(1.-clamp(r*r/.0137,0.,1.));
        float head=max(r-(.052+.065*taper),max(-.175-sy,sy-headTop));
        float slot=box3(vec3(rot(.41+index*.63)*s.xz,sy),vec3(0.,0.,-.064),vec3(.105,.018,.035),.002);
        hit=nearer(hit,Hit(min(min(neck,thread),max(head,-slot)),5));
    }
    vec3 b=p-vec3(0.,.68,.16);
    float pin=slab(length(b.xy)-.100,b.z,1.48);
    float crown=slab(length(b.xy)-.147,b.z-1.48,.022)-.009;
    return nearer(hit,Hit(min(pin,crown),6));
}
Finish sampleFinish(vec3 p,vec3 n,int id){
    if(id<=2){
        vec3 q=leafPoint(p,id==1?-1.:1.);
        return wood(q.zyx,n.zyx,vec3(.59,.337,.156),vec3(.24,.108,.052),float(id));
    }
    vec3 q=leafPoint(p,id==3?-1.:1.);
    float lines=noise(vec2(q.z*6.,(q.x+q.y*.45)*235.));
    float tarnish=.72*grainNoise(p.xz*5.3+p.y*.3)+.28*grainNoise(p.xz*19.);
    vec3 brass=mix(vec3(.56,.36,.135),vec3(.92,.73,.405),.36+.52*tarnish);
    float dirt=smoothstep(.57,.82,tarnish);
    brass=mix(brass,vec3(.27,.29,.18),dirt*.23);
    vec3 agedBronze=mix(vec3(.34,.255,.155),vec3(.61,.54,.36),.30+.55*tarnish);
    vec3 c=id==3?brass:(id==4?agedBronze:vec3(.63,.655,.64));
    return finish(c*(.935+.11*lines),id==6?.19:.26+.15*tarnish,.93,.09*lines);
}
// Bounds limit intersection work and preserve silhouette detail against the floor.
bool interval(vec3 ro,vec3 rd,float margin,out float enter,out float leave){
    vec3 safeDir=mix(vec3(.000001),rd,greaterThan(abs(rd),vec3(.000001)));
    vec3 a=(vec3(-1.7,-.10,-1.7)-margin-ro)/safeDir,b=(vec3(1.8,1.65,1.87)+margin-ro)/safeDir;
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
    vec3 eye=normalize(vec3(2.3,5.6,6.9)),right=normalize(cross(vec3(0,1,0),eye)),up=cross(eye,right);
    vec3 film=clamp(uResolution.y/max(1.,uResolution.x),.85,1.)*1.80*(screen.x*right+screen.y*up);
    vec3 ro=vec3(0.,.48,.06)+eye*9.+film;
    vec3 rd=normalize(-eye+film*.019);
    float floorT=(GROUND-ro.y)/rd.y;
    float nearT,farT,t=0.;bool found=false;Hit hit=Hit(1.,0);
    if(interval(ro,rd,0.,nearT,farT)){
        t=nearT;
        for(int i=0;i<156;i++){
            if(t>min(floorT,farT))break;
            hit=model(ro+t*rd);
            if(hit.d<max(.00075,pixelSize*.10)){found=true;break;}
            t+=max(.0006,hit.d*.90);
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
        vec3 c=vec3(.23,.267,.277)*(.80+.024*grit+.21*exp(-.095*dot(p.xz+vec2(.9,-1.3),p.xz+vec2(.9,-1.3))));
        f=finish(c,.91,0.,0.);
        ao=1.-.16*exp(-2.7*max(0.,model(p).d));
    }
    vec3 l=normalize(vec3(-4.,6.,3.)),v=-rd,h=normalize(l+v);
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
    pixelSize=2.*1.80/shorter;
    vec2 uv=(2.*gl_FragCoord.xy-uResolution)/shorter;
    vec2 jitter=vec2(.47,.27)/shorter;
    vec3 c=.5*(renderSample(uv-jitter)+renderSample(uv+jitter));
    // Gentle shoulder retains the pale grain and polished highlights.
    c=c/(1.+.27*c);
    fragColor=vec4(pow(max(c,0.),vec3(1./2.2)),1.);
}
