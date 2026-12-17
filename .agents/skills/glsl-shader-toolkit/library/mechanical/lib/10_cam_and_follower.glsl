#version 300 es
// Filmic curve by Krzysztof Narkowicz. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-mechanical-lib-10-cam-and-follower
// Cam and follower | roller tappet on a pear-shaped cam
// WebGL2: fullscreen triangle; set uResolution to the framebuffer dimensions.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;
const float PI=3.14159265, TAU=6.28318531;
const float STEEL=1., BRASS=2., OXIDE=3., ALLOY=4., RUBBER=5., ENAMEL=6., GROUND=7., POLISHED=8.;
float pixel;
mat2 turn(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
float azimuth(vec2 p){return atan(p.y,p.x+1.e-8);}
float squared(float v){return v*v;}
float extrude(float shape,float ends){
    vec2 d=vec2(shape,ends);return min(max(d.x,d.y),0.)+length(max(d,0.));
}
float box2(vec2 p,vec2 b){vec2 v=abs(p)-b;return length(max(v,0.))+min(max(v.x,v.y),0.);}
float segment(vec2 p,vec2 a,vec2 b){
    vec2 axis=b-a;return length(p-a-axis*clamp(dot(p-a,axis)/dot(axis,axis),0.,1.));
}
float hexagon(vec2 p,float apothem){
    return max(abs(p.x),dot(abs(p),vec2(.5,.8660254)))-apothem;
}
float roundDisk(vec3 p,float radius,float halfWidth,float bevel){
    return extrude(length(p.xy)-(radius-bevel),abs(p.z)-(halfWidth-bevel))-bevel;
}
vec2 unite(vec2 a,vec2 b){return a.x<b.x?a:b;}
// Revolved profile of a socket-head fastener, including the recessed hex keyway.
float socketScrew(vec3 p,float r,float h){
    float head=roundDisk(p,r,h,.12*r);
    float socket=extrude(hexagon(p.xy,.45*r),.10*h-p.z);
    return max(head,-socket);
}
vec2 foldSector(vec2 p,float count){
    float a=mod(azimuth(p)+PI/count,TAU/count)-PI/count;
    return length(p)*vec2(cos(a),sin(a));
}
const float ROLL=-0.050;
const vec3 CAMERA=vec3(1.32,-1.99,3.75),TARGET=vec3(-.12,.18,.26);
const vec3 BOUNDS_MIN=vec3(-1.48,-1.46,0.),BOUNDS_MAX=vec3(1.02,1.95,.90);
const vec2 FRAME=vec2(3.15,3.05);
const vec3 FLOOR_TINT=vec3(.094,.130,.128);
const vec2 centre=vec2(-.39,-.53),tip=vec2(.15,.155);
const vec2 roller=vec2(.15,.704);
float camOutline(vec2 p){
    const float baseRadius=.808,noseRadius=.324;
    vec2 e=tip-centre;float distanceBetween=length(e);e/=distanceBetween;
    vec2 q=p-centre;float x=dot(q,e),y=abs(dot(q,vec2(-e.y,e.x)));
    float k=(baseRadius-noseRadius)/distanceBetween,s=sqrt(1.-k*k);
    float u=s*x-k*y;
    if(u<0.)return length(q)-baseRadius;
    if(u>s*distanceBetween)return length(p-tip)-noseRadius;
    return k*x+s*y-baseRadius;
}
vec2 scene(vec3 p){
    vec2 q=p.xy-centre,at=p.xy-roller;
    float profile=camOutline(p.xy);
    float cam=extrude(profile+.015,abs(p.z-.406)-.128)-.015;
    vec2 sector=foldSector(turn(.21)*q,3.);
    float holes=length(sector-vec2(.482,0.))-.112;
    cam=max(cam,-holes);
    float track=max(abs(p.z-.406)-.121,abs(profile+.020)-.022);
    // A shallow turned recess leaves an uninterrupted hardened contact rim.
    float relief=max(profile+.103,.511-p.z);
    cam=max(cam,-relief);
    vec2 part=vec2(cam,track<.001?POLISHED:STEEL);
    // One casting carries the cam bearing and both sides of the follower guide.
    float plate=segment(p.xy,centre,vec2(.20,1.40))-.289;
    plate=min(plate,box2(p.xy-vec2(.15,1.40),vec2(.49,.18)));
    part=unite(part,vec2(extrude(plate+.032,abs(p.z-.086)-.052)-.032,ENAMEL));
    part=unite(part,vec2(roundDisk(vec3(q,p.z-.350),.248,.224,.022),OXIDE));
    part=unite(part,vec2(socketScrew(vec3(q,p.z-.575),.141,.053),STEEL));
    part=unite(part,vec2(roundDisk(vec3(at,p.z-.408),.225,.118,.014),POLISHED));
    // Twin cheeks retain the roller between the tines of the translating tappet.
    float cheek=segment(at,vec2(0),vec2(0,.226))-.083;
    part=unite(part,vec2(extrude(cheek+.012,abs(abs(p.z-.409)-.152)-.018)-.012,OXIDE));
    part=unite(part,vec2(socketScrew(vec3(at,p.z-.589),.073,.032),STEEL));
    vec2 lateral=vec2(at.x,p.z-.409);
    float stem=roundDisk(vec3(lateral,p.y-1.386),.066,.478,.009);
    part=unite(part,vec2(stem,POLISHED));
    float collar=roundDisk(vec3(lateral,p.y-.953),.148,.036,.009);
    part=unite(part,vec2(collar,OXIDE));
    float angle=azimuth(lateral);
    float pitch=.068;
    float helix=length(vec2(length(lateral)-.102,mod(p.y-.980-angle*pitch/TAU+.5*pitch,pitch)-.5*pitch))-.014;
    part=unite(part,vec2(max(helix,abs(p.y-1.12)-.150),STEEL));
    float guide=roundDisk(vec3(lateral,p.y-1.41),.20,.147,.019);
    guide=min(guide,extrude(box2(vec2(at.x,p.z-.212),vec2(.236,.077)),abs(p.y-1.41)-.147)-.018);
    part=unite(part,vec2(max(guide,.089-length(lateral)),ENAMEL));
    float bush=roundDisk(vec3(lateral,p.y-1.41),.119,.167,.010);
    part=unite(part,vec2(max(bush,.069-length(lateral)),BRASS));
    vec2 feet=vec2(abs(at.x)-.365,p.y-1.41);
    return unite(part,vec2(socketScrew(vec3(feet,p.z-.181),.072,.029),OXIDE));
}
float toolPhase(vec3 p,float m){return m==STEEL?length(p.xy-centre)*217.:dot(p,vec3(55.,188.,91.));}
// The studio is evaluated in reflection space. Large rectangular cards give
// polished curved surfaces continuous bands and distinguish adjacent facets.
float card(vec3 r,vec3 direction,vec2 halfSize,float blur){
    vec3 w=normalize(direction),u=normalize(cross(vec3(0,0,1),w)),v=cross(w,u);
    float forward=dot(r,w);
    vec2 q=vec2(dot(r,u),dot(r,v))/max(forward,.01);
    return (1.-smoothstep(-blur,blur,box2(q,halfSize)))*smoothstep(.05,.25,forward);
}
vec3 studio(vec3 r,float rough){
    float b=.065+rough*.65;
    vec3 c=mix(vec3(.055,.070,.090),vec3(.44,.51,.61),smoothstep(-.16,1.,r.z));
    c*=1.-.60*card(r,vec3(.7,-.85,.29),vec2(1.22,.44),b);
    c+=vec3(3.3,2.98,2.65)*card(r,vec3(-.68,-.54,1.05),vec2(.91,.34),b);
    c+=vec3(1.38,1.76,2.1)*card(r,vec3(.65,.76,.68),vec2(.34,1.04),b);
    c+=vec3(1.25,1.19,1.)*card(r,vec3(.45,-1.,.15),vec2(.66,.055),b);
    return c;
}
vec3 normalAt(vec3 p){
    const vec2 e=vec2(.0011,0.);
    return normalize(vec3(scene(p+e.xyy).x-scene(p-e.xyy).x,
        scene(p+e.yxy).x-scene(p-e.yxy).x,scene(p+e.yyx).x-scene(p-e.yyx).x));
}
float visibility(vec3 p){
    vec3 light=normalize(vec3(-.64,-.51,1.2));
    float shadow=1.,t=.024;
    for(int j=0;j<38;j++){
        float d=scene(p+t*light).x;
        shadow=min(shadow,5.0*d/t);
        if(d<.0008 || t>4.)break;
        t+=clamp(d,.012,.32);
    }
    return clamp(shadow,0.,1.);
}
vec3 nearbyReflection(vec3 p,vec3 ray,vec3 environment){
    float t=.015;
    for(int k=0;k<32;k++){
        vec3 q=p+ray*t;
        vec2 h=scene(q);
        if(h.x<.0013){
            vec3 n=normalAt(q);
            vec3 albedo=vec3(.50,.57,.64);
            if(h.y==BRASS || h.y==GROUND)albedo=vec3(.68,.35,.11);
            if(h.y==OXIDE || h.y==RUBBER)albedo=vec3(.079,.097,.105);
            if(h.y==ENAMEL)albedo=vec3(.046,.15,.14);
            float key=max(dot(n,normalize(vec3(-.64,-.51,1.2))),0.);
            vec3 bounce=albedo*(.16+.35*key+.45*studio(reflect(ray,n),.38));
            return mix(environment,bounce,.78*(1.-smoothstep(.35,1.35,t)));
        }
        t+=max(.004,h.x*.87);
        if(t>1.35)break;
    }
    return environment;
}
vec3 exposure(vec3 c){
    return pow(clamp(c*(2.51*c+.03)/(c*(2.43*c+.59)+.14),0.,1.),vec3(.454545));
}
vec3 render(vec2 samplePos){
    vec3 eye=normalize(CAMERA),right=normalize(cross(vec3(0,0,1),eye));
    vec3 up=cross(eye,right);
    vec2 uv=turn(-ROLL)*(samplePos-uResolution*.5)*pixel;
    vec3 origin=TARGET+eye*6.5+right*uv.x+up*uv.y;
    vec3 ray=-eye;
    float floorT=-origin.z/ray.z;
    // Slab intersection bounds both the primary march and the empty background.
    vec3 a=(BOUNDS_MIN-origin)/ray,b=(BOUNDS_MAX-origin)/ray;
    vec3 enter=min(a,b),leave=max(a,b);
    float t=max(0.,max(enter.x,max(enter.y,enter.z)));
    float stop=min(floorT,min(leave.x,min(leave.y,leave.z)));
    vec2 hit=vec2(1.,0.);
    for(int k=0;k<140;k++){
        if(t>stop)break;
        hit=scene(origin+ray*t);
        if(hit.x<.00065)break;
        t+=max(hit.x*.85,.0003);
    }
    bool object=t<=stop && hit.x<.00065;
    vec3 p=origin+ray*(object?t:floorT);
    vec3 n=object?normalAt(p):vec3(0,0,1);
    float shadow=visibility(p+n*.004);
    float ao=1.;
    for(int j=1;j<=3;j++){
        float s=.055*float(j*j);
        ao-=max(0.,s-scene(p+n*s).x)/s*(.22/float(j));
    }
    ao=clamp(ao,.32,1.);
    float key=max(0.,dot(n,normalize(vec3(-.64,-.51,1.2))));
    if(!object){
        vec2 pool=p.xy-vec2(-1.50,-.60);
        float falloff=exp(-.071*dot(pool,pool));
        float tooth=fract(52.9829189*fract(dot(samplePos,vec2(.06711056,.00583715))));
        return exposure(FLOOR_TINT*(.44+.61*falloff)*(.29+.71*shadow)*ao*(.985+.030*tooth));
    }
    vec3 tint=vec3(.56,.61,.65);float rough=.20,metal=.94;
    if(hit.y==BRASS){tint=vec3(.76,.365,.116);rough=.24;}
    if(hit.y==OXIDE){tint=vec3(.090,.119,.139);rough=.32;}
    if(hit.y==ALLOY){tint=vec3(.72,.75,.76);rough=.29;}
    if(hit.y==RUBBER){tint=vec3(.034,.038,.041);rough=.64;metal=.03;}
    if(hit.y==ENAMEL){tint=vec3(.044,.146,.14);rough=.40;metal=.2;}
    if(hit.y==GROUND){tint=vec3(.82,.65,.40);rough=.40;}
    if(hit.y==POLISHED){tint=vec3(.69,.73,.76);rough=.065;}
    // Machining lay is attached to the part; suppress it below screen resolution.
    float lay=toolPhase(p,hit.y);
    float filtering=1.-smoothstep(.7,2.8,pixel*215.);
    float grain=sin(lay)*filtering;
    rough+=.014*grain;
    float facing=max(dot(n,eye),0.),fresnel=pow(1.-min(facing,1.),5.);
    vec3 reflection=reflect(ray,n);
    // Finite studio distance produces gradients across even perfectly flat faces.
    vec3 lookup=normalize(reflection+vec3(.24*p.xy,.14*(p.z-.4)));
    vec3 reflected=studio(lookup,rough);
    vec3 de=vec3(.001,0.,0.);
    vec3 grad=vec3(toolPhase(p+de.xyy,hit.y)-lay,toolPhase(p+de.yxy,hit.y)-lay,
                   toolPhase(p+de.yyx,hit.y)-lay);
    vec3 tangent=cross(n,grad);
    float axisWeight=smoothstep(.002,.045,length(tangent));
    tangent/=max(length(tangent),.0001);
    vec3 halfVector=normalize(eye+normalize(vec3(-1.5,-1.7,2.1)-.22*p));
    float brushed=exp(-squared(dot(tangent,halfVector)/.23))*axisWeight;
    float turned=(hit.y==STEEL || hit.y==ALLOY || hit.y==BRASS)?1.:.0;
    reflected+=turned*brushed*vec3(.42,.37,.30)*(.22+.78*key);
    // A nearby wall blocks the studio reflection inside bores, pockets and races.
    float blocked=1.;
    for(int j=1;j<=3;j++){
        float distanceAlong=.064*float(j*j);
        float clearance=scene(p+n*.005+reflection*distanceAlong).x;
        blocked=min(blocked,smoothstep(-.04,.32,clearance/distanceAlong));
    }
    reflected*=.38+.62*blocked;
    if(hit.y==POLISHED || hit.y==STEEL){
        float clarity=hit.y==POLISHED?.78:.36;
        reflected=mix(reflected,nearbyReflection(p+n*.008,reflection,reflected),clarity);
    }
    vec3 f0=mix(vec3(.042),tint,metal);
    vec3 spec=reflected*mix(f0,vec3(.91),fresnel);
    vec3 diffuse=tint*(1.-.80*metal)*(.28+.84*key*(.19+.81*shadow));
    vec3 c=(diffuse+spec*(.49+.51*shadow))*ao*(1.+.009*grain);
    return exposure(c*.89);
}
void main(){
    vec2 resolution=max(uResolution,vec2(1.));
    pixel=max(FRAME.x/resolution.x,FRAME.y/resolution.y);
    vec3 a=render(gl_FragCoord.xy+vec2(-.24,.19));
    vec3 b=render(gl_FragCoord.xy+vec2(.24,-.19));
    fragColor=vec4((a+b)*.5,1.);
}
