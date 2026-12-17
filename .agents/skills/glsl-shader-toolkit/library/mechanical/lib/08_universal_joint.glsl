#version 300 es
// Filmic curve by Krzysztof Narkowicz. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-mechanical-lib-08-universal-joint
// Universal joint | orthogonal trunnions and articulated yokes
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
vec2 foldSector(vec2 p,float count){
    float a=mod(azimuth(p)+PI/count,TAU/count)-PI/count;
    return length(p)*vec2(cos(a),sin(a));
}
const float ROLL=0.530;
const vec3 CAMERA=vec3(1.38,-3.25,2.15),TARGET=vec3(.03,0,.79);
const vec3 BOUNDS_MIN=vec3(-2.03,-.79,0.),BOUNDS_MAX=vec3(1.94,1.37,1.55);
const vec2 FRAME=vec2(4.24,2.65);
const vec3 FLOOR_TINT=vec3(.185,.155,.136);
float blend(float a,float b,float k){
    float h=clamp(.5+.5*(b-a)/k,0.,1.);return mix(b,a,h)-k*h*(1.-h);
}
vec2 yoke(vec3 q,bool outputSide){
    // x points along the shaft. The two ears straddle the cross along local y.
    float x=q.x,across=abs(q.y),r=length(q.yz);
    float taper=smoothstep(.08,.82,x);
    float earCentre=mix(.449,.313,taper);
    float outline=segment(q.xz,vec2(0),vec2(.73,0.))-.250-.038*taper;
    float ear=extrude(outline+.034,abs(across-earCentre)-(.079+.061*taper))-.034;
    float socket=roundDisk(vec3(q.yz,x-.917),.396,.214,.062);
    float forging=blend(ear,socket,.165);
    float cupSeat=length(q.xz)-.163;
    forging=max(forging,-cupSeat);
    float face=min(across-.527,.211-length(q.xz));
    forging=max(forging,face);
    vec2 piece=vec2(forging,face>forging-.002?ALLOY:OXIDE);
    float shaft=roundDisk(vec3(q.yz,x-1.48),outputSide?.266:.317,.49,.023);
    if(outputSide){
        // Longitudinal slip splines terminate at a turned shoulder.
        vec2 spline=foldSector(q.yz,14.);
        float notch=segment(spline,vec2(.251,0),vec2(.32,0))-.024;
        shaft=max(shaft,-max(notch,1.38-x));
    }else shaft=max(shaft,.232-r);
    piece=unite(piece,vec2(shaft,outputSide?STEEL:OXIDE));
    // Cap, circlip with opening, and the two drilled plier lugs.
    vec3 cap=vec3(q.xz,across-.474);
    piece=unite(piece,vec2(roundDisk(cap,.159,.080,.011),STEEL));
    vec2 uv=q.xz;
    float clip=max(abs(length(uv)-.143)-.014,min(uv.x+.08,.027-abs(uv.y)));
    vec2 lug=vec2(uv.x+.119,abs(uv.y)-.050);
    clip=min(clip,length(lug)-.027);clip=max(clip,.010-length(lug));
    clip=extrude(clip,abs(across-.554)-.007);
    return unite(piece,vec2(clip,OXIDE));
}
vec2 scene(vec3 p){
    p.z-=.557;
    vec2 left=yoke(vec3(-p.x,p.y,p.z),false);
    vec2 axis=turn(-.54)*p.xy;
    vec2 right=yoke(vec3(axis.x,p.z,axis.y),true);
    // One trunnion pair lies on y, the other on z, irrespective of shaft angle.
    float yPin=roundDisk(vec3(p.xz,p.y),.139,.460,.025);
    float zPin=roundDisk(p,.139,.460,.025);
    float spider=blend(min(yPin,zPin),length(p)-.229,.078);
    vec2 crossPiece=vec2(spider,ALLOY);
    float seal=min(roundDisk(vec3(p.xz,abs(p.y)-.322),.177,.023,.012),
                   roundDisk(vec3(p.xy,abs(p.z)-.322),.177,.023,.012));
    crossPiece=unite(crossPiece,vec2(seal,RUBBER));
    // Grease fitting on the cross feeds the four cup bearings.
    vec3 greaseAxis=normalize(vec3(.78,-.54,.34));
    vec3 side=normalize(cross(greaseAxis,vec3(0,0,1)));
    vec3 nozzle=vec3(dot(p,side),dot(p,cross(greaseAxis,side)),dot(p,greaseAxis));
    float base=extrude(hexagon(nozzle.xy,.048),abs(nozzle.z-.237)-.032);
    float head=min(roundDisk(vec3(nozzle.xy,nozzle.z-.282),.031,.029,.008),
                   length(nozzle-vec3(0,0,.312))-.042);
    crossPiece=unite(crossPiece,vec2(min(base,head),BRASS));
    return unite(unite(left,right),crossPiece);
}
float toolPhase(vec3 p,float m){return m==STEEL?p.x*209.+p.y*29.:dot(p,vec3(59.,93.,121.));}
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
