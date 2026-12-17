#version 300 es
// Jointed insect antenna
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-animal-lib-11-jointed-insect-antenna
precision highp float;
precision highp int;
uniform vec2 uResolution;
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
float capsule(vec3 p,vec3 a,vec3 b,float ra,float rb){vec3 d=b-a;float t=sat(dot(p-a,d)/dot(d,d));return length(p-a-t*d)-mix(ra,rb,t);}
float oval(vec3 p,vec3 r){float k=length(p/r);return (k-1.)*min(r.x,min(r.y,r.z));}
vec3 softLight(vec3 paint,vec3 n,vec3 view,vec3 key,float spec,float polish,float shadow){
    float lit=max(0.,dot(n,key));
    vec3 halfVector=normalize(key+view);
    vec3 ambient=mix(vec3(.22,.22,.24),vec3(.56,.59,.60),.5+.5*n.z);
    vec3 light=ambient+vec3(.79,.72,.61)*lit*shadow;
    float glint=pow(max(0.,dot(n,halfVector)),polish)*spec*shadow;
    return paint*light+glint*vec3(1.,.93,.80);
}

const vec3 KEY=vec3(-.53,-.40,.87);
vec3 anchor(){return vec3(-.70,-.21,.21);}
vec3 joint(float j){
    float t=max(0.,(j-2.)/25.);
    vec3 base=anchor()+vec3(.34,.19,.37);
    if(j<.5)return anchor();
    if(j<1.5)return anchor()+vec3(.24,.12,.31);
    return base+vec3(1.53*t,.12*sin(2.8*t)+.21*t*t,
                     .36*sin(PI*t)-.19*t*t+.34*sin(uTime*1.06+.23*t)*t*t);
}
vec2 field(vec3 p){
    vec3 head=p-vec3(-1.08,.09,-.26);
    float h=oval(head,vec3(.70,.68,.64));
    vec2 hit=vec2(h,0.);
    vec3 e=p-vec3(-1.14,-.33,-.06);e.xz=spin(-.28)*e.xz;
    float eye=oval(e,vec3(.39,.25,.28));
    if(eye<hit.x)hit=vec2(eye,1.);
    vec3 offset=p-anchor();
    vec3 socketAxis=normalize(vec3(.62,-.52,.71));
    vec3 socketX=normalize(cross(vec3(0,0,1),socketAxis));
    vec3 v=vec3(dot(offset,socketX),dot(offset,cross(socketAxis,socketX)),dot(offset,socketAxis));
    float socket=length(vec2(length(v.xy/vec2(1.14,.93))-.094,v.z+.002))-.017;
    if(socket<hit.x)hit=vec2(socket,2.);
    // The monotone x component bounds the candidate flagellomeres per ray sample.
    int center=int(clamp((p.x-joint(2.).x)/1.53*25.+2.,2.,26.));
    for(int k=0;k<7;k++){
        int i=k<2?k:clamp(center+k-4,2,26);
        float j=float(i),t=j/27.;
        vec3 a=joint(j),b=joint(j+1.),axis=b-a;
        float u=sat(dot(p-a,axis)/dot(axis,axis));
        float radius=i==0?.069:i==1?.071:mix(.045,.012,t);
        float sheath=radius*(.65+.28*u+.18*gauss((u-.76)/.17));
        float d=length(p-mix(a,b,u))-sheath;
        if(d<hit.x)hit=vec2(d,3.+j);
        if(i>1){
            vec3 side=normalize(cross(axis,vec3(0,1,0)));
            for(int f=0;f<5;f++){
                float s=float(f);
                float az=TAU*(s*.20+.28*rand(vec2(j,s)));
                vec3 hairAxis=cos(az)*side+sin(az)*normalize(cross(axis,side));
                vec3 root=mix(a,b,.27+.61*rand(vec2(j+11.,s)))+hairAxis*radius*.81;
                vec3 end=root+normalize(axis)*(.021+.034*rand(vec2(j,s)))+hairAxis*(.014+.90*radius);
                float hair=capsule(p,root,end,.0032,.0008);
                if(hair<hit.x)hit=vec2(hair,32.);
            }
        }
    }
    return hit;
}
vec3 backdrop(vec2 uv){float fold=.5+.5*sin(.7*uv.x+1.2*uv.y+2.*noise2(uv));return mix(vec3(.19,.184,.113),vec3(.58,.57,.415),.22+.68*fold);}
float headSuture(vec3 p){return p.z+.006-.18*sin(3.2*p.x)-.19*p.y;}
vec3 colorHit(vec3 p,vec3 n,vec3 v,vec3 l,float sh,float id){
    float gr=grain(p.xy*100.+p.z*35.);
    if(id<.5){
        float cuticle=grain(vec2(p.x*61.,(p.y+p.z*.31)*120.));
        vec3 paint=mix(vec3(.27,.142,.073),vec3(.55,.332,.137),.55*gr+.45*cuticle);
        float suture=abs(headSuture(p));
        paint*=1.-.32*gauss(suture/.012);
        return softLight(paint,n,v,l,.20,46.,sh);
    }
    if(id<1.5){
        vec2 g=vec2(atan(n.x,n.y),n.z)*23.;g.x+=.5*mod(floor(g.y),2.);
        float cell=smoothstep(.04,.28,.55-length(fract(g)-.5));
        return softLight(mix(vec3(.095,.075,.057),vec3(.252,.176,.106),cell*.66),normalize(n+vec3((fract(g)-.5)*.16,0)),v,l,.20,55.,sh);
    }
    if(id<2.5)return softLight(vec3(.40,.249,.129),n,v,l,.12,39.,sh);
    if(id>31.)return softLight(vec3(.36,.251,.132),n,v,l,.07,45.,sh);
    float j=id-3.;vec3 a=joint(j),axis=joint(j+1.)-a;
    float u=sat(dot(p-a,axis)/dot(axis,axis));
    float fiber=noise2(vec2(atan(n.y,n.z)*81.,u*3.+j));
    vec3 paint=mix(vec3(.15,.083,.053),vec3(.55,.325,.137),.16+.32*fiber+.26*gr+.16*u);
    paint=mix(paint,vec3(.72,.52,.29),.76*gauss((u-.82)/.093));
    paint*=.70+.30*smoothstep(.01,.19,u);
    return softLight(paint,n,v,l,.16,48.,sh);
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
    vec3 origin=target+view*2.85;
    view=normalize(origin-target-zoom*(uv.x*right+uv.y*up));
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

vec3 sampleFrame(vec2 uvScreen){return traceScene(spin(-.21)*uvScreen,vec3(-1.32,-2.57,1.29),vec3(-.015,-.02,.37),.85);}
void main(){
    vec2 uv=screen();
    const vec2 taps[4]=vec2[4](vec2(-.36,-.13),vec2(.13,-.36),vec2(.36,.13),vec2(-.13,.36));
    vec3 sum=vec3(0.);
    for(int i=0;i<4;i++)sum+=sampleFrame(uv+pixel()*taps[i]);
    fragColor=vec4(.25*sum,1.);
}
