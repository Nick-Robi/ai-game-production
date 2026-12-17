#version 300 es
// Gecko toe-pad lamellae
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-animal-lib-03-gecko-toe-pad-lamellae
precision highp float;
precision highp int;
uniform vec2 uResolution;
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
// softUnion uses the polynomial smooth minimum described by Inigo Quilez, https://archive.ph/9Z4dZ.
float softUnion(float a,float b,float width){float h=max(0.,width-abs(a-b));return min(a,b)-h*h/(4.*width);}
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

const vec3 KEY=vec3(-.55,-.46,.79);
// The three visible toes leave a common metatarsal pad. Local x runs from root to claw.
vec3 toeFrame(vec3 p,int i){
    float j=float(i);
    vec3 root=vec3(-.97+.03*j,-.29+.32*j,.12+.035*j);
    p-=root;
    p.xy=spin(.51-.50*j)*p.xy;
    float t=clamp(p.x/1.94,0.,1.);
    p.y-=(.08+.054*j)*sin(t*TAU-.64*j)*sin(PI*t);
    p.z-=.105*sin(PI*t)-.056*sin(2.*PI*t)+(.11+.13*j)*smoothstep(.64,.99,t)+.095*cos(j*2.)*sin(PI*t);
    p.x/=i==0?.78:i==1?1.:.88;
    return p;
}
float padRadius(float t){
    return .116-.046*gauss((t-.27)/.13)+.095*gauss((t-.63)/.24)-.082*smoothstep(.88,1.,t);
}
vec3 padData(vec3 q){
    float t=sat(q.x/1.94),w=padRadius(t);
    float side=q.y/w;
    float phase=(26.8+.48*sin(3.1*q.y))*t+.47*sqrt(side*side+.018)+.13*side+.14*sin(t*8.);
    float coverage=smoothstep(.26,.45,t)*(1.-smoothstep(.90,.982,t))*smoothstep(-.25,.18,q.z/.10);
    return vec3(phase,coverage,w);
}
float toeSolid(vec3 q){
    float t=sat(q.x/1.94); vec3 data=padData(q);
    float blade=smoothstep(.02,.18,fract(data.x))*(1.-smoothstep(.69,.99,fract(data.x)));
    float h=.081+.051*gauss((t-.58)/.30)-.045*smoothstep(.88,1.,t);
    vec3 section=vec3((q.x-1.94*t)/.068,q.y/data.z,q.z/h);
    float d=(length(section)-1.)*min(h,.065)-.0104*blade*data.y;
    vec3 nail=q-vec3(1.93,0,.006);
    d=min(d,capsule(nail,vec3(0),vec3(.089,.002,.061),.035,.018));
    return min(d,capsule(nail,vec3(.089,.002,.061),vec3(.148,.009,.067),.018,.002));
}
vec2 field(vec3 p){
    vec3 wrist=p-vec3(-1.22,.10,.075);wrist.xy=spin(-.08)*wrist.xy;
    float d=softUnion(oval(wrist,vec3(.72,.54,.20)),oval(p-vec3(-1.79,-.09,.01),vec3(.90,.32,.19)),.10);
    float id=0.;
    for(int i=0;i<3;i++){
        float digit=toeSolid(toeFrame(p,i));
        if(digit<d)id=1.+float(i);
        d=softUnion(d,digit,.047);
    }
    return vec2(d,id);
}
vec3 backdrop(vec2 uv){float bands=.5+.5*sin(2.*uv.x+uv.y+2.1*noise2(uv*1.5));return mix(vec3(.067,.099,.095),vec3(.26,.32,.257),bands*.64+.30*noise2(uv*2.));}
vec2 skinCell(vec2 p){
    vec2 g=p*30.;float first=9.,second=9.;
    for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++){vec2 id=floor(g)+vec2(i,j);vec2 b=id+.22+.55*vec2(rand(id),rand(id+19.))-g;float r=dot(b,b);second=min(second,max(first,r));first=min(first,r);}
    return vec2(smoothstep(.02,.22,second-first),first);
}
vec3 colorHit(vec3 p,vec3 n,vec3 v,vec3 l,float sh,float id){
    vec3 q=id<.5?p:toeFrame(p,int(id-.5));vec3 pad=padData(q);
    float adhesive=id<.5?0.:pad.y;
    vec2 cells=skinCell(vec2(q.x,q.y*.83+q.z*.64));
    float honey=smoothstep(.53,.74,grain(p.xy*8.)+.15*noise2(p.xy*24.));
    vec3 tissue=mix(vec3(.70,.687,.587),vec3(.80,.58,.23),honey);
    vec2 uv=vec2(q.x,q.y*.83+q.z*.64),stepUV=vec2(.0015,0.);
    vec2 emboss=vec2(skinCell(uv+stepUV).x-skinCell(uv-stepUV).x,skinCell(uv+stepUV.yx).x-skinCell(uv-stepUV.yx).x);
    n=normalize(n-vec3(emboss*.17,0.)*(1.-adhesive));
    tissue*=.86+.14*cells.x;
    float lip=fract(pad.x);
    vec3 blade=mix(vec3(.37,.305,.265),vec3(.84,.822,.738),.24+.67*smoothstep(.035,.29,lip));
    blade*=.92+.08*grain(vec2(q.x*170.,q.y*340.));
    tissue=mix(tissue,blade,adhesive);
    if(id>.5 && q.x>1.962)tissue=mix(vec3(.45,.36,.22),vec3(.84,.74,.54),sat((q.x-1.96)*8.));
    return softLight(tissue,n,v,l,.065,26.,sh)+vec3(.07,.026,.006)*pow(1.-max(dot(v,n),0.),3.);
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

vec3 sampleFrame(vec2 uvScreen){vec2 uv=spin(-.17)*uvScreen;return traceScene(uv,vec3(.58,-2.8,2.25),vec3(-.02,.22,.235),.96);}
void main(){
    vec2 uv=screen();
    const vec2 taps[4]=vec2[4](vec2(-.36,-.13),vec2(.13,-.36),vec2(.36,.13),vec2(-.13,.36));
    vec3 sum=vec3(0.);
    for(int i=0;i<4;i++)sum+=sampleFrame(uv+pixel()*taps[i]);
    fragColor=vec4(.25*sum,1.);
}
