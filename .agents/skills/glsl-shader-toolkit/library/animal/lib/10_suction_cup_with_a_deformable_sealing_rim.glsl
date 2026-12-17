#version 300 es
// Suction cup with a deformable sealing rim
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-animal-lib-10-suction-cup-with-a-deformable-sealing-rim
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uOpen;
uniform float uTime;
out vec4 fragColor;
const float PI=3.14159265359, TAU=6.28318530718;
float sat(float x){return clamp(x,0.,1.);}
float gauss(float x){return exp(-x*x);}
mat2 spin(float a){float c=cos(a),s=sin(a);return mat2(c,s,-s,c);}
float rand(vec2 cell){
    uvec2 k=uvec2(ivec2(cell)); uint h=k.x*1597334677u+k.y*3812015801u+1136930381u;
    h=(h^(h>>16u))*2246822519u;return float(h^(h>>13u))/4294967295.;
}
float noise2(vec2 p){
    vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
    return mix(mix(rand(i),rand(i+vec2(1,0)),f.x),mix(rand(i+vec2(0,1)),rand(i+1.),f.x),f.y);
}
float grain(vec2 p){return .52*noise2(p)+.30*noise2(3.7*p)+.18*noise2(12.6*p);}
vec2 screen(){return (2.*gl_FragCoord.xy-uResolution)/min(uResolution.y,.95*uResolution.x);}
float pixel(){return 2./min(uResolution.y,.95*uResolution.x);}
vec3 softLight(vec3 paint,vec3 n,vec3 view,vec3 key,float spec,float polish,float shadow){
    float lit=max(0.,dot(n,key));
    vec3 halfVector=normalize(key+view);
    vec3 ambient=mix(vec3(.22,.22,.24),vec3(.56,.59,.60),.5+.5*n.z);
    vec3 light=ambient+vec3(.79,.72,.61)*lit*shadow;
    float glint=pow(max(0.,dot(n,halfVector)),polish)*spec*shadow;
    return paint*light+glint*vec3(1.,.93,.80);
}

const vec3 KEY=vec3(-.58,-.47,.86);
float pressure(){return clamp(.36+.64*uOpen+.38*sin(1.3*uTime),0.,1.);}
vec2 axisAt(float x){return vec2(.08+.23*sin(1.33*x),-.15+.10*cos(x*1.1));}
float armWidth(float x){return .48-.13*tanh(.9*x);}
vec4 cupFrame(vec3 p,int i){
    float ix=float(i/2)-2., side=mod(float(i),2.)*2.-1.;
    float x=.80*ix+.18*side;float r=armWidth(x);
    float angle=.65*side+.20*sin(x*1.4)-.12;
    vec2 axis=axisAt(x);vec3 base=vec3(x,axis)+vec3(0.,r*.90*sin(angle),r*.79*cos(angle));
    vec3 q=p-base;
    q.yz=spin(angle)*q.yz;
    q.xz=spin(.11*sin(x)+.08*side)*q.xz;
    return vec4(q,r*(.70+.06*cos(ix+side)));
}
vec4 cupForm(vec4 local){
    float press=pressure();vec3 q=local.xyz/local.w;
    q.y/=1.-.18*press;q.x+=.13*press*q.y;
    float a=atan(q.y,q.x),r=length(q.xy);
    float load=pow(.5+.5*cos(a+.53),7.);
    float edge=1.+.031*sin(5.*a+.6)+.015*sin(9.*a)-.29*press*load+.11*press*cos(2.*a-.55);
    float t=r/edge;
    float collar=gauss((t-(.83-.17*press*load))/(.112+.13*press*load));
    float groove=smoothstep(.19,.34,t)*(1.-smoothstep(.67,.84,t));
    float rays=cos(40.*a+1.5*sin(5.*a)+3.7*t);
    float hole=smoothstep(.096+.038*(1.-press),.245,t+.008*sin(3.*a));
    float top=.14+.14*sqrt(t*t+.016)+.22*collar*(1.-.82*press*load)-.17*(1.-hole)+.014*groove*rays;
    float sideWall=t-(.78+.23*smoothstep(-.21,.30,q.z));
    float vertical=q.z-top;
    float d=length(max(vec2(sideWall,vertical)+.068,0.)) + min(max(sideWall,vertical)+.068,0.)-.068;
    d=max(d,-.28-q.z);
    return vec4(d*local.w*.55,t,collar,hole);
}
vec2 field(vec3 p){
    vec2 axis=axisAt(p.x);float radius=armWidth(p.x);
    float arm=(length((p.yz-axis)/vec2(radius,.77*radius))-1.)*.71*radius;
    vec2 hit=vec2(8.,0.);
    for(int i=0;i<10;i++){
        vec4 q=cupFrame(p,i);
        if(abs(q.x)>q.w*1.48+.15)continue;
        vec4 form=cupForm(q);
        float cavity=max(form.y-.898,-.16-q.z/q.w)*q.w;
        arm=max(arm,-cavity);
        float d=form.x;
        if(d<hit.x)hit=vec2(d,1.+float(i));
    }
    return arm<hit.x?vec2(arm,0.):hit;
}
vec3 backdrop(vec2 uv){return mix(vec3(.033,.112,.135),vec3(.14,.27,.257),.46+.27*noise2(uv*1.5)+.18*uv.y);}
vec3 colorHit(vec3 p,vec3 n,vec3 v,vec3 l,float sh,float id){
    if(id<.5){
        vec2 local=vec2(p.x,atan(p.y-axisAt(p.x).x,p.z-axisAt(p.x).y)*armWidth(p.x));
        vec2 grid=local*70.;vec2 cell=floor(grid);
        float spot=gauss(length(fract(grid)-(.30+.40*vec2(rand(cell),rand(cell+3.))))/(.07+.26*rand(cell+8.)));
        float mott=grain(local*9.);
        vec3 flesh=mix(vec3(.51,.193,.147),vec3(.83,.51,.371),mott);
        flesh=mix(flesh,vec3(.36,.104,.080),.70*spot);
        return softLight(flesh,n,v,l,.19,43.,sh);
    }
    vec4 q=cupFrame(p,int(id-.5)),form=cupForm(q);float t=form.y,lip=form.z;
    vec3 lining=mix(vec3(.39,.16,.147),vec3(.83,.57,.46),form.w);
    lining=mix(lining,vec3(.88,.765,.656),.77*lip);
    float side=smoothstep(.08,.25,q.z/q.w);
    lining=mix(lining,vec3(.66,.37,.30),(1.-side)*smoothstep(.78,.95,t));
    lining*=.96+.07*grain(p.xy*84.);
    vec3 result=softLight(lining,n,v,l,.18+.22*lip,57.,sh);
    return result+vec3(.08,.039,.017)*pow(1.-max(0.,dot(v,n)),3.);
}
// visibility uses the clearance / travel penumbra estimate described by Inigo Quilez in his softshadow() article (archived at https://vodacek.zvb.cz/archiv/102.html).
// Orthographic macro camera with a depth-tested surface and a finite contact shadow.
vec3 surfaceNormal(vec3 p,float e){
    vec3 a=vec3(e,0,0);
    return normalize(vec3(field(p+a).x-field(p-a).x,field(p+a.yxy).x-field(p-a.yxy).x,field(p+a.yyx).x-field(p-a.yyx).x));
}
float visibility(vec3 p,vec3 light,float bias){
    float travel=bias,illumination=1.;
    for(int j=0;j<28;j++){
        float clearance=field(p+light*travel).x;
        illumination=min(illumination,13.*max(0.,clearance)/travel);
        travel+=clamp(clearance*.83,.008,.20);
        if(travel>1.65||illumination<.02)break;
    }
    return mix(.38,1.,sat(illumination));
}
vec3 traceScene(vec2 uv,vec3 eye,vec3 target,float zoom){
    vec3 view=normalize(eye-target);
    vec3 right=normalize(cross(vec3(0,0,1),view)),up=cross(view,right);
    vec3 origin=target+view*3.7+zoom*(uv.x*right+uv.y*up);
    float travel=0.; vec2 hit=vec2(1.,0.);
    for(int i=0;i<210;i++){
        hit=field(origin-view*travel);
        if(hit.x<.0008||travel>13.)break;
        travel+=clamp(hit.x*.74,.0006,.40);
    }
    vec3 p=origin-view*travel;
    if(travel>13.)return backdrop(uv);
    vec3 normal=surfaceNormal(p,.0018);
    vec3 key=normalize(KEY);
    float shadow=visibility(p+normal*.004,key,.013);
    return colorHit(p,normal,view,key,shadow,hit.y);
}

vec3 sampleFrame(vec2 uvScreen){return traceScene(spin(.31)*uvScreen,vec3(.69,-2.3,2.55),vec3(.04,.05,.07),.70);}
void main(){
    vec2 uv=screen();
    const vec2 taps[4]=vec2[4](vec2(-.36,-.13),vec2(.13,-.36),vec2(.36,.13),vec2(-.13,.36));
    vec3 sum=vec3(0.);
    for(int i=0;i<4;i++)sum+=sampleFrame(uv+pixel()*taps[i]);
    fragColor=vec4(.25*sum,1.);
}
