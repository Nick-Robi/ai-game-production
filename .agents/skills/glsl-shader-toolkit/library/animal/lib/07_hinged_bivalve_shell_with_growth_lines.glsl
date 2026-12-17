#version 300 es
// Hinged bivalve shell with growth lines
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-animal-lib-07-hinged-bivalve-shell-with-growth-lines
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uOpen;
uniform float uTime;
out vec4 fragColor;
const float PI=3.14159265359, TAU=6.28318530718;
float sat(float x){return clamp(x,0.,1.);}
float sq(float x){return x*x;}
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
float oval(vec3 p,vec3 r){float k=length(p/r);return (k-1.)*min(r.x,min(r.y,r.z));}
vec3 softLight(vec3 paint,vec3 n,vec3 view,vec3 key,float spec,float polish,float shadow){
    float lit=max(0.,dot(n,key));
    vec3 halfVector=normalize(key+view);
    vec3 ambient=mix(vec3(.22,.22,.24),vec3(.56,.59,.60),.5+.5*n.z);
    vec3 light=ambient+vec3(.79,.72,.61)*lit*shadow;
    float glint=pow(max(0.,dot(n,halfVector)),polish)*spec*shadow;
    return paint*light+glint*vec3(1.,.93,.80);
}

const vec3 KEY=vec3(-.67,-.36,.81);
float gape(){return clamp(.50+.50*uOpen+.19*sin(uTime),0.,1.);}
vec3 valveFrame(vec3 p,int id){
    p.xy=spin(-.22)*p.xy;
    float a=id==1?-2.80:mix(.39,3.41,sq(1.-gape()));
    p.yz=spin(-a)*p.yz;
    return p;
}
vec4 valve(vec3 p,int id){
    vec3 q=valveFrame(p,id);
    float a=atan(q.x,q.y+.075);
    float ribs=pow(.5+.5*cos(20.*a+.38*sin(4.*a+3.*q.y)),1.35);
    vec2 outline=(q.xy-vec2(.034*q.y,.515))/vec2(.64+.115*clamp(q.y,0.,1.),.535);
    float radius=length(outline);
    float d=(radius-1.)*.52-.025*ribs*smoothstep(.12,.50,q.y);
    float ear=max(abs(q.x)-(.255-.39*abs(q.y)),max(-q.y-.02,q.y-.14));
    d=min(d,ear);
    float t=clamp((.61*q.x*q.x+q.y*q.y)/max(.081,1.04*q.y+.030),0.,1.12);
    float bulge=.20*max(0.,1.-dot(outline,outline));
    float phase=t*104.+.95*sin(t*18.)+.60*sin(7.*a+9.*t);
    float wear=smoothstep(.09,.38,t);
    float height=-bulge-(id==1?.046:.007)*t*ribs-(id==1?.0024:.00018)*sin(phase)*wear;
    float thick=.017+.013*(1.-min(t,1.));
    float vertical=abs(q.z-height)-thick;
    return vec4(max(d,vertical)*.50,t,a,q.z-height);
}
vec2 field(vec3 p){
    vec4 front=valve(p,1),rear=valve(p,2);
    float floorD=p.z+.39;vec2 hit=front.x<rear.x?vec2(front.x,1.):vec2(rear.x,2.);
    float hinge=oval(p-vec3(0,0,-.014),vec3(.208,.064,.066));
    if(hinge<hit.x)hit=vec2(hinge,3.);
    return hit.x<floorD?hit:vec2(floorD,0.);
}
vec3 backdrop(vec2 uv){return vec3(.3);}
vec3 colorHit(vec3 p,vec3 n,vec3 v,vec3 l,float sh,float id){
    if(id<.5)return softLight(mix(vec3(.32,.333,.315),vec3(.43,.443,.407),grain(p.xy*7.)),n,v,l,.015,18.,sh);
    if(id>2.5)return softLight(vec3(.29,.224,.143)*(.62+.36*grain(vec2(p.x*110.,p.y*12.))),n,v,l,.16,30.,sh);
    vec4 s=valve(p,int(id));vec3 q=valveFrame(p,int(id));float t=s.y,a=s.z;
    float layers=.5+.5*sin(t*47.+.5*sin(6.*a)+1.2*sin(t*12.));
    float stripe=.5+.5*cos(a*19.+1.4*sin(a*3.)+.48*t);
    vec3 outer=mix(vec3(.44,.216,.146),vec3(.88,.687,.494),.22+.26*stripe+.21*layers+.22*grain(q.xy*23.));
    outer=mix(outer,vec3(.88,.83,.71),.55*smoothstep(.65,.86,grain(q.xy*7.)+.16*cos(a*6.)));
    vec3 inner=mix(vec3(.77,.665,.59),vec3(.94,.89,.79),.30+.42*t);
    inner+=vec3(-.05,.016,.061)*sin(5.*a+8.*t);
    vec2 scar=(q.xy-vec2(.09,.55))/vec2(.157,.095);
    inner*=1.-.10*exp(-abs(dot(scar,scar)-1.)*4.);
    inner=mix(inner,outer,.60*smoothstep(.88,1.,t));
    vec3 paint=id==1.?outer*(.92+.11*grain(q.xy*85.)):inner;
    paint=mix(paint,vec3(.88,.81,.67),.58*smoothstep(.975,1.01,t));
    return softLight(paint,n,v,l,id==1.?.055:.13,id==1.?30.:48.,sh);
}
// visibility uses the clearance / travel penumbra estimate described by Inigo Quilez in his softshadow() article (archived at https://vodacek.zvb.cz/archiv/102.html).
// Orthographic macro camera with a depth-tested surface and a finite contact shadow.
vec3 surfaceNormal(vec3 p,float e){
    vec3 a=vec3(e,0,0);
    vec3 gradient=vec3(field(p+a).x-field(p-a).x,field(p+a.yxy).x-field(p-a.yxy).x,field(p+a.yyx).x-field(p-a.yyx).x);
    return dot(gradient,gradient)>1e-15?normalize(gradient):vec3(0.,0.,1.);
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

vec3 sampleFrame(vec2 uvScreen){return traceScene(spin(-.19)*uvScreen,vec3(.55,-2.35,1.96),vec3(.0,-.11,.20),1.06);}
void main(){
    vec2 uv=screen();
    const vec2 taps[4]=vec2[4](vec2(-.36,-.13),vec2(.13,-.36),vec2(.36,.13),vec2(-.13,.36));
    vec3 sum=vec3(0.);
    for(int i=0;i<4;i++)sum+=sampleFrame(uv+pixel()*taps[i]);
    fragColor=vec4(.25*sum,1.);
}
