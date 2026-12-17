#version 300 es
// Lenticular view-selector sheet
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-optics-lib-02-lenticular-view-selector-sheet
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

float cloud(vec2 p) {
    float n=0., weight=.53;
    for(int i=0;i<5;i++) {
        n+=weight*noise2(p);
        p=mat2(1.67,1.21,-1.21,1.67)*p+vec2(5.1,7.6);
        weight*=.48;
    }
    return n;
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

float rectangle(vec2 p,vec2 halfSize,float bevel) {
    vec2 q=abs(p)-halfSize+bevel;
    return min(max(q.x,q.y),0.)+length(max(q,0.))-bevel;
}

float square(float x){return x*x;}
// Original astronomical flip print: the two printed strips under each
// cylindrical lens carry a lit lunar disk and an eclipsed disk respectively.
vec3 lunarPrint(vec2 uv,float eclipse){
    vec2 q=uv-vec2(-.026,.004);
    float r=length(q)/.199;
    float z=sqrt(max(0.,1.-r*r));
    vec3 n=vec3(q/.199,z);
    vec2 terrain=q*4.7/(.56+.44*z);
    float maria=cloud(terrain*4.+7.);
    float stone=.53+.23*cloud(terrain*26.)-.29*smoothstep(.45,.64,maria);
    for(int j=0;j<44;j++){
        vec2 center=vec2(hashCell(ivec2(j,9)),hashCell(ivec2(j,5)))*1.84-.92;
        float size=.018+.13*square(hashCell(ivec2(j,6)));
        vec2 v=terrain-center;
        float d=length(v)-size;
        float relief=exp(-abs(d)/(size*.18))*(.38+.58*dot(normalize(v+vec2(.0001)),vec2(-.8,.6)));
        stone+=.22*relief-.14*(1.-smoothstep(-size*.30,0.,d));
    }
    vec3 sky=vec3(.070,.101,.141);
    float star=hashCell(ivec2(floor(uv*107.)));
    sky+=step(.983,star)*(1.-smoothstep(.05,.15,length(fract(uv*107.)-.5)))*.44;
    float angle=atan(q.y,q.x+1e-6);
    float corona=exp(-abs(r-1.)*14.)+(.12+.07*sin(angle*13.)+.045*cos(angle*21.))*exp(-abs(r-1.)*4.);
    vec3 outside=mix(sky,sky*.54+vec3(.93,.59,.24)*corona,eclipse);
    float illum=max(0.,dot(n,normalize(vec3(-.50,.26,.72))));
    vec3 lunar=vec3(.93,.89,.78)*stone*(.16+1.40*illum);
    lunar=mix(lunar,vec3(.068,.072,.081)+.043*stone,eclipse);
    return mix(outside,lunar,inside(r-1.));
}
vec3 cardView(vec2 p){
    vec3 eye=vec3(.205+.37*uOpen,-.94,1.38);
    vec3 rd=cameraRay(p,eye,vec3(0.,0.,.035),1.59);
    vec2 floorPos=(eye-rd*eye.z/rd.z).xy;
    vec2 floorLocal=rotate(.19)*floorPos;
    vec2 sz=vec2(.481,.302);
    float sh=rectangle(floorLocal-vec2(.013,.011),sz,.027);
    vec3 c=vec3(.407,.367,.294)*(.62+.38*smoothstep(-.006,.016,sh));
    c+=.05*(cloud(floorPos*25.)-.5);
    vec2 back=rotate(.19)*(eye+rd*((.013-eye.z)/rd.z)).xy;
    float backMask=inside(rectangle(back,sz,.023));
    c=mix(c,vec3(.464,.549,.534),backMask);
    vec2 q=rotate(.19)*(eye+rd*((.048-eye.z)/rd.z)).xy;
    float d=rectangle(q,sz,.025);
    float pitch=.0114;
    float lane=fract(q.x/pitch)-.5;
    vec2 slope=vec2(lane*1.03,0.);
    vec3 n=normalize(vec3(rotate(-.19)*slope,sqrt(1.-dot(slope,slope))));
    vec3 under=refract(rd,n,1./1.57);
    vec2 landing=q+rotate(.19)*under.xy*(-.034/under.z);
    // Locate the two interlaced views relative to the pitch of the extrusion.
    // Adjacent half-pitch printed strips select each view. The slight pitch
    // correction registers the print at the design viewing distance.
    float phase=landing.x/pitch+.28-1.28*q.x;
    float strip=sin(6.2831853*phase);
    float choose=1.-smoothstep(-.16,.16,strip);
    vec3 ink=lunarPrint(landing,choose);
    float seam=smoothstep(.421,.493,abs(lane));
    float reflection=.077+.29*pow(1.-max(0.,dot(-rd,n)),3.);
    vec3 face=mix(ink,studio(reflect(rd,n)),reflection);
    face+=.105*exp(-square((lane+.29)/.10))+.015*seam;
    // At the trimmed edge the clear extrusion extends past the printed insert.
    float margin=smoothstep(.437,.446,abs(q.x));
    vec3 clearBase=vec3(.45,.407,.335)+.045*cloud(landing*29.);
    face=mix(face,mix(clearBase,studio(reflect(rd,n)),.23)+.091*seam,margin);
    float trimmed=inside(-d-.004);
    face=mix(face,vec3(.43,.53,.55)+.20*studio(reflect(rd,n)),trimmed*.78);
    return mix(c,face,inside(d));
}
void main(){
    vec2 p=coord(),px=1./vec2(min(uResolution.x,uResolution.y));
    vec3 c=vec3(0.);
    for(int j=0;j<2;j++)for(int i=0;i<2;i++)c+=cardView(p+(vec2(i,j)-.5)*px*.5);
    fragColor=vec4(c*.25,1.);
}
