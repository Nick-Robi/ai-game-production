#version 300 es
// Corner-cube retroreflector
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-optics-lib-04-corner-cube-retroreflector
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

vec2 coord() {
    return (gl_FragCoord.xy-.5*uResolution)/min(uResolution.x,uResolution.y);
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

float square(float x){return x*x;}
// A finite hollow trihedral. All rays compete against its open triangular
// entrance after each hit. At most three mutually orthogonal mirrors are hit.
const vec3 axis=vec3(.577350269);
const vec3 ex=vec3(.707106781,-.707106781,0.);
const vec3 ey=vec3(.408248290,.408248290,-.816496581);
const float depth=.333;
vec3 cubeCoords(vec3 p){return ex*p.x+ey*p.y+axis*p.z;}
vec3 localDir(vec3 p){return vec3(dot(p,ex),dot(p,ey),dot(p,axis));}
float lipDistance(vec2 p){
    vec3 v=cubeCoords(vec3(p,depth));
    return min(v.x,min(v.y,v.z));
}
vec3 opticsRoom(vec3 d){
    vec3 c=studio(d)*vec3(.80,.91,1.);
    float mullion=abs(fract((d.x*.85+d.z*.26)*7.)-.5);
    float window=smoothstep(-.55,-.32,d.y)*(1.-smoothstep(.55,.77,d.y));
    return c*(1.-.39*window*(1.-smoothstep(.019,.056,mullion)));
}
vec3 reflector(vec2 uv,vec3 rd){
    vec3 pos=cubeCoords(vec3(uv,depth)),dir=cubeCoords(rd);
    vec3 throughput=vec3(1.);float edge=0.,hits=0.;
    for(int j=0;j<3;j++){
        vec3 t=vec3(100.);
        if(dir.x<-.00001)t.x=-pos.x/dir.x;
        if(dir.y<-.00001)t.y=-pos.y/dir.y;
        if(dir.z<-.00001)t.z=-pos.z/dir.z;
        float first=min(t.x,min(t.y,t.z));
        if(dot(dir,axis)>0. && dot(pos+first*dir,axis)>depth)break;
        pos+=dir*first;
        vec3 n;vec2 side;
        if(t.x<=min(t.y,t.z)){n=vec3(1,0,0);side=pos.yz;}
        else if(t.y<=t.z){n=vec3(0,1,0);side=pos.zx;}
        else{n=vec3(0,0,1);side=pos.xy;}
        float joint=min(side.x,side.y);
        edge=max(edge,1.-smoothstep(.0010,.0049,joint));
        float backBevel=exp(-abs(joint-.008)*480.);
        float buff=.96+.024*noise2(side*vec2(112.,210.));
        throughput*=vec3(.947,.970,.982)*buff*(1.-.39*backBevel);
        dir=reflect(dir,n);hits+=1.;
    }
    vec3 outgoing=localDir(dir);
    pos+=dir*((depth-dot(pos,axis))/max(.0001,dot(dir,axis)));
    vec2 exitUV=localDir(pos).xy;
    vec3 env=opticsRoom(outgoing);
    // Finite inspection-bench reflections move across the two-bounce corners.
    vec2 room=exitUV+outgoing.xy*(.77/max(.24,abs(outgoing.z)));
    vec2 frame=abs(fract(room*vec2(2.2,1.6))-.5);
    float crossbar=1.-smoothstep(.008,.020,min(frame.x,frame.y));
    float haze=exp(-square((room.y+.42*room.x-.28)/.26));
    env=mix(env,vec3(.71,.76,.75),.40*haze);
    env*=1.-.32*crossbar;

    if(hits>2.5){
        // Image a slotted annular source at finite conjugate around the camera.
        vec2 footprint=exitUV+(outgoing.xy+rd.xy)*1.08-vec2(.23*uOpen,.035*uOpen);
        float rad=length(footprint),theta=atan(footprint.y,footprint.x+1.e-7);
        float cut=.41+.59*smoothstep(.05,.16,abs(sin(3.*theta+.67)));
        float ring=exp(-square((rad-.122)/.015))*cut;
        float band=exp(-square((rad-.122)/.044));
        env=vec3(.19,.272,.301)+vec3(.99,.68,.32)*(.91*ring+.21*band);
        env+=vec3(.17,.22,.23)*exp(-abs(rad-.047)*275.);
    }
    return mix(env*throughput,vec3(.082,.105,.117),edge*.84);
}
vec3 cubeView(vec2 p){
    vec3 eye=vec3(.41+.21*uOpen,-1.25,1.28);
    vec3 rd=cameraRay(p,eye,vec3(0.,0.,.268),1.48);
    vec2 ground=(eye-rd*eye.z/rd.z).xy;
    vec3 c=vec3(.235,.254,.255)+.043*(cloud(ground*14.)-.5);
    float sh=length((ground-vec2(.081,.083))/vec2(.43,.27));
    c*=.55+.45*smoothstep(.70,1.23,sh);
    vec3 right=normalize(vec3(.9986,-.053,0.));
    vec3 front=normalize(vec3(-.030,-.565,.824));
    vec3 up=normalize(cross(front,right));
    right=-right; up=-up;
    vec3 center=vec3(0.,0.,.235);
    vec3 rel=eye-center;
    vec3 o=vec3(dot(rel,right),dot(rel,up),dot(rel,front));
    vec3 d=vec3(dot(rd,right),dot(rd,up),dot(rd,front));
    // Extruded triangular shell, clipped by its two end planes and three side planes.
    vec3 planeOrigin=cubeCoords(vec3(o.xy,depth));
    vec3 planeDir=cubeCoords(vec3(d.xy,0.));
    float nearT=(-.164-o.z)/d.z,farT=-o.z/d.z;
    float lo=min(nearT,farT),hi=max(nearT,farT);
    vec3 shellN=vec3(0.,0.,1.);
    for(int k=0;k<3;k++){
        float t=(-.031-planeOrigin[k])/planeDir[k];
        if(planeDir[k]>0.){
            if(t>lo){lo=t;shellN=normalize(vec3(-ex[k],-ey[k],0.));}
        }else hi=min(hi,t);
    }
    if(lo<=hi){
        vec3 hit=o+lo*d;
        float edge=lipDistance(hit.xy);
        float cut=.5+.5*cos(hit.z*1110.);
        c=metal(hit,shellN,d,vec3(.125,.143,.15))*(.73+.07*cut);
        if(shellN.z>.5){
            c+=.20*exp(-abs(edge+.027)*550.)+.17*exp(-abs(edge+.005)*500.);
            if(edge>0.)c=reflector(hit.xy,d);
        }
    }
    return c;
}
void main(){
    vec2 p=coord(),px=1./vec2(min(uResolution.x,uResolution.y));
    vec3 c=vec3(0.);
    for(int j=0;j<2;j++)for(int i=0;i<2;i++)c+=cubeView(p+(vec2(i,j)-.5)*px*.5);
    fragColor=vec4(c*.25,1.);
}
