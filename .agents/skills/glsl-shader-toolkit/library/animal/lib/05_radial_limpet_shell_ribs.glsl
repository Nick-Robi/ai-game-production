#version 300 es
// Radial limpet-shell ribs
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-animal-lib-05-radial-limpet-shell-ribs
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
vec3 softLight(vec3 paint,vec3 n,vec3 view,vec3 key,float spec,float polish,float shadow){
    float lit=max(0.,dot(n,key));
    vec3 halfVector=normalize(key+view);
    vec3 ambient=mix(vec3(.22,.22,.24),vec3(.56,.59,.60),.5+.5*n.z);
    vec3 light=ambient+vec3(.79,.72,.61)*lit*shadow;
    float glint=pow(max(0.,dot(n,halfVector)),polish)*spec*shadow;
    return paint*light+glint*vec3(1.,.93,.80);
}

const vec3 KEY=vec3(-.65,-.38,.72);
vec3 shellCoords(vec3 p){
    p.xy=spin(-.21)*p.xy;
    vec2 foot=p.xy/vec2(1.16,.84);
    vec2 apex=vec2(-.31,.19),q=foot-apex;float a=atan(q.y,q.x);
    vec2 dir=vec2(cos(a),sin(a));float proj=dot(apex,dir);
    return vec3(length(q)/(sqrt(1.-dot(apex,apex)+proj*proj)-proj),a,p.z);
}
float ribPhase(float a,float r){return 29.*a+1.35*sin(6.*a)+.50*sin(11.*a+.70*r)+.46*sin(3.*a+r*3.);}
float shellHeight(vec3 q){
    float r=q.x,a=q.y,ph=ribPhase(a,r);
    float rib=pow(.5+.5*cos(ph),2.4);
    float secondary=pow(.5+.5*cos(2.*ph+.41*sin(a*5.)),3.);
    float worn=smoothstep(.07,.28,r);
    float rim=1.+.023*cos(7.*a);
    float rounded=sqrt(r*r+.011)-.105;
    float cone=.075+.60*(1.-min(rounded/(rim-.10),1.2));
    return cone+(.062*rib+.019*secondary)*r*worn+.0043*sin(132.*r+1.3*sin(5.*a))*worn;
}
float limitRad(vec3 q){return 1.+.021*cos(7.*q.y)+.015*cos(3.*q.y)+.032*pow(.5+.5*cos(ribPhase(q.y,q.x)),2.);}
float bedding(vec2 p){return p.y-.29*p.x+.057*sin(7.*p.x)+.035*noise2(p*9.);}
float groundZ(vec2 p){return -.025+.040*noise2(p*3.1)+.014*noise2(p*13.)-.015*gauss((bedding(p)-.62)/.023);}
vec2 field(vec3 p){
    vec3 q=shellCoords(p);float h=shellHeight(q);
    float shell=max((q.x-limitRad(q))*.59,max((p.z-h)*.56,.035-p.z));
    float rock=(p.z-groundZ(p.xy))*.84;
    return shell<rock?vec2(shell,1.):vec2(rock,0.);
}
vec3 backdrop(vec2 uv){return vec3(.13,.145,.13);}
vec3 colorHit(vec3 p,vec3 n,vec3 v,vec3 l,float sh,float id){
    if(id<.5){
        float mott=grain(p.xy*12.);float mica=pow(noise2(p.xy*180.),8.);
        vec3 slate=mix(vec3(.145,.165,.154),vec3(.315,.32,.27),mott)+.15*mica;
        float seam=bedding(p.xy)-.62;
        slate*=1.-.32*gauss(seam/.012);
        slate+=vec3(.041,.030,.025)*gauss((seam-.020)/.009);
        return softLight(slate,n,v,l,.11,45.,sh);
    }
    vec3 q=shellCoords(p);float r=q.x,a=q.y;
    float bleaching=smoothstep(.38,.8,grain(p.xy*11.)+.38*gauss(r/.20));
    float ray=.5+.5*cos(13.*a+1.3*sin(4.*a)+.55*sin(11.*r));
    float layers=.5+.5*sin(98.*r+1.3*sin(a*4.)+3.*noise2(p.xy*7.));
    vec3 mineral=mix(vec3(.286,.229,.15),vec3(.72,.65,.48),.57*ray+.26*layers+.17*grain(p.xy*110.));
    mineral=mix(mineral,vec3(.85,.81,.67),.78*bleaching);
    mineral=mix(vec3(.29,.303,.235),mineral,smoothstep(.045,.141,p.z));
    return softLight(mineral,n,v,l,.055,22.,sh);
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

vec3 sampleFrame(vec2 uvScreen){return traceScene(spin(-.085)*uvScreen,vec3(1.1,-3.,1.74),vec3(0.,0.,.25),1.04);}
void main(){
    vec2 uv=screen();
    const vec2 taps[4]=vec2[4](vec2(-.36,-.13),vec2(.13,-.36),vec2(.36,.13),vec2(-.13,.36));
    vec3 sum=vec3(0.);
    for(int i=0;i<4;i++)sum+=sampleFrame(uv+pixel()*taps[i]);
    fragColor=vec4(.25*sum,1.);
}
