#version 300 es
// Fresnel lens grooves
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-optics-lib-01-fresnel-lens-grooves
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uOpen;
out vec4 fragColor;

float hashCell(ivec2 p) {
    uint h = uint(p.x)*2246822519u + uint(p.y)*3266489917u + 1597334677u;
    h ^= h >> 16u;
    h *= 2246822519u;
    return float(h ^ (h >> 13u)) / 4294967295.;
}

float noise2(vec2 p) {
    ivec2 i=ivec2(floor(p));
    vec2 f=fract(p);
    f *= f*(3.-2.*f);
    return mix(mix(hashCell(i),hashCell(i+ivec2(1,0)),f.x),
               mix(hashCell(i+ivec2(0,1)),hashCell(i+ivec2(1)),f.x),f.y);
}

float inside(float d) {
    float w=max(.0001,.65*fwidth(d));
    return 1.-smoothstep(-w,w,d);
}

vec2 coord() {
    return (gl_FragCoord.xy-.5*uResolution)/min(uResolution.x,uResolution.y);
}

mat2 rotate(float a) {
    return mat2(cos(a),sin(a),-sin(a),cos(a));
}

vec3 cameraRay(vec2 p,vec3 eye,vec3 aim,float focal) {
    vec3 forward=normalize(aim-eye);
    vec3 right=normalize(cross(forward,vec3(0.,0.,1.)));
    return normalize(forward*focal+right*p.x+cross(right,forward)*p.y);
}

vec3 studio(vec3 dir) {
    float sky=smoothstep(-.32,.80,dir.z);
    vec3 c=mix(vec3(.097,.107,.105),vec3(.50,.57,.61),sky);
    float strip=dot(dir,normalize(vec3(-.58,-.21,.74)));
    float bar=smoothstep(.83,.88,strip)*(1.-smoothstep(.13,.20,abs(dir.y+.24)));
    float panel=smoothstep(.915,.971,dot(dir,normalize(vec3(.69,.20,.66))));
    c+=vec3(.93,.92,.85)*bar+vec3(.75,.83,.86)*panel;
    c*=.63+.37*smoothstep(.09,.25,abs(dir.x+.25*dir.z));
    return c;
}

vec3 metal(vec3 pos,vec3 n,vec3 ray,vec3 base) {
    vec3 L=normalize(vec3(-.56,-.20,.83));
    vec3 reflected=reflect(ray,n);
    return base*(.42+.52*max(0.,dot(n,L)))+.54*studio(reflected)
        +.023*(noise2(pos.xy*431.+pos.z*91.)-.5);
}

float rectangle(vec2 p,vec2 halfSize,float bevel) {
    vec2 q=abs(p)-halfSize+bevel;
    return min(max(q.x,q.y),0.)+length(max(q,0.))-bevel;
}

float square(float x){return x*x;}
// The ray enters a sawtooth annulus, propagates through PMMA, then exits
// its planar back toward the same printed resolving target seen outside.
vec3 chart(vec2 p){
    p=rotate(.12)*p-vec2(.11,-.045);
    float card=rectangle(p,vec2(.86,.51),.012);
    vec3 substrate=mix(vec3(.153,.19,.194),vec3(.83,.81,.715),inside(card));
    vec2 q=p-vec2(-.165,.045);
    float r=length(q), a=atan(q.y,q.x+1.e-7);
    float star=smoothstep(-.2,.2,sin(21.*a));
    float contrast=inside(r-.183)*smoothstep(.004,.012,r);
    substrate=mix(substrate,vec3(.078,.105,.11),star*contrast);
    float rings=inside(abs(r-.190)-.002)+inside(abs(r-.207)-.0011);
    substrate=mix(substrate,vec3(.21,.245,.233),clamp(rings,0.,1.));
    float bars=inside(abs(q.y+.027)-.069)*inside(abs(q.x-.380)-.136);
    float cycle=sin(245.*q.x);
    substrate=mix(substrate,vec3(.185,.205,.202),bars*smoothstep(-.25,.25,cycle));
    substrate=mix(substrate,vec3(.80,.35,.16),inside(abs(p.y+.285)-.016)*inside(card));
    float ruler=inside(abs(p.y+.354)-(.009+.009*step(.85,fract(p.x*8.+.05))))*inside(abs(fract(p.x*40.+.5)-.5)-.032);
    return mix(substrate,vec3(.27),ruler*inside(card))+.016*(noise2(p*430.)-.5);
}
vec3 renderLens(vec2 pixel){
    vec3 eye=vec3(.67+.57*uOpen,-1.02+.29*uOpen,1.49);
    vec3 rd=cameraRay(pixel,eye,vec3(0.,0.,.08),1.43);
    vec2 ground=(eye-rd*eye.z/rd.z).xy;
    vec3 c=chart(ground);
    float softShadow=length((ground-vec2(.057,.04))/vec2(1.05,1.));
    c*=.67+.33*smoothstep(.42,.58,softShadow);
    float zTop=.115,zBase=.071,R=.471;
    // Intersect the outside wall before the faces, retaining the closest hit.
    vec2 ro=eye.xy;
    float A=dot(rd.xy,rd.xy),B=dot(ro,rd.xy),C=dot(ro,ro)-R*R;
    float delta=B*B-A*C,sideT=(-B-sqrt(max(0.,delta)))/A;
    vec3 side=eye+rd*sideT;
    if(delta>0. && side.z>.003 && side.z<zTop){
        vec3 normal=normalize(vec3(side.xy,0.));
        float rings=.5+.5*cos((side.z-zBase)*2060.);
        c=.38*studio(reflect(rd,normal))+vec3(.073,.159,.161)*(.71+.29*rings);
        c+=.30*exp(-abs(side.z-zTop+.002)*550.);
        if(side.z<zBase){
            c=metal(side,normal,rd,vec3(.06,.068,.071))*(.65+.12*rings);
            c+=.13*exp(-abs(side.z-.009)*520.);
        }
    }
    float t=(zTop-eye.z)/rd.z;
    vec3 top=eye+t*rd;
    float rr=length(top.xy);
    if(rr<R){
        float pitch=.0125;
        vec2 xy=top.xy;
        float hitT=t+.08;
        vec3 n=vec3(0,0,1);
        float riser=0.;
        // Test nearby annuli explicitly. A discontinuous height iteration
        // can hop repeatedly from a ramp to the adjoining vertical riser.
        for(int j=-2;j<=2;j++){
            float ri=(floor(rr/pitch)+float(j))*pitch;
            if(ri<0.)continue;
            float slope=.045+(ri+.5*pitch)*1.64;
            vec2 radial=top.xy/max(rr,.0001);
            float faceT=t-(rr-ri)*slope/(rd.z+slope*dot(radial,rd.xy));
            vec2 trial=(eye+rd*faceT).xy;
            float radius=length(trial);
            faceT-=(eye.z+rd.z*faceT-zTop+(radius-ri)*slope)/(rd.z+slope*dot(trial/max(radius,.0001),rd.xy));
            trial=(eye+rd*faceT).xy;radius=length(trial);
            if(radius>=ri && radius<ri+pitch && faceT<hitT){
                hitT=faceT;xy=trial;n=normalize(vec3(trial/max(radius,.0001)*slope,1.));riser=0.;
            }
            float det=B*B-A*(dot(ro,ro)-ri*ri);
            if(det>=0.){
                for(int sideIndex=0;sideIndex<2;sideIndex++){
                    float wallT=(-B+(sideIndex==0?-1.:1.)*sqrt(det))/A;
                    vec3 wall=eye+wallT*rd;
                    if(wallT>=t-.00001 && wallT<hitT && wall.z>zTop-pitch*slope){
                        hitT=wallT;xy=wall.xy;n=normalize(vec3(-wall.xy,.0007));riser=1.;
                    }
                }
            }
        }
        if(rr>.458)n=normalize(vec3(top.xy/max(rr,.0001)*(rr-.458)*58.,1.));
        vec3 inner=refract(rd,n,1./1.49);
        float entryZ=eye.z+hitT*rd.z;
        vec2 base=xy+inner.xy*(zBase-entryZ)/min(-.012,inner.z);
        vec3 outRay=refract(inner,vec3(0,0,1),1.49);
        vec2 samplePos=base+outRay.xy*(-zBase)/min(-.016,outRay.z);
        vec3 trans=chart(samplePos)*vec3(.91,.985,.98);
        float fresnel=.047+.68*pow(1.-clamp(dot(-rd,n),0.,1.),4.);
        if(dot(outRay,outRay)<.2)fresnel=.89;
        c=mix(trans,studio(reflect(rd,n)),fresnel);
        float flute=fract(length(xy)/pitch);
        float crest=exp(-square((flute-.069)/.063));
        float lamp=.30+.70*max(0.,dot(normalize(xy+vec2(.0001)),vec2(-.87,.49)));
        c+=vec3(.15,.20,.21)*riser+vec3(.16,.19,.18)*crest*lamp;
        c*=1.-.095*exp(-abs(flute-.98)*21.);
        c=mix(c,vec3(.52,.68,.65),.45*exp(-abs(rr-.466)*470.));
    }
    return c;
}
void main(){
    vec2 p=coord(),px=1./vec2(min(uResolution.x,uResolution.y));
    vec3 c=vec3(0.);
    for(int j=0;j<3;j++)for(int i=0;i<3;i++)c+=renderLens(p+(vec2(i,j)-1.)*px/3.);
    fragColor=vec4(c/9.,1.);
}
