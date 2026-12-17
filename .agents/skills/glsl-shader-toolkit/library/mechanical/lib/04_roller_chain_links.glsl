#version 300 es
// Filmic curve by Krzysztof Narkowicz. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-mechanical-lib-04-roller-chain-links
// Roller-chain links | alternating inner and outer side plates
// WebGL2: fullscreen triangle; set uResolution to the framebuffer dimensions.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;
const float PI=3.14159265, TAU=6.28318531;
const float STEEL=1., BRASS=2., OXIDE=3., ALLOY=4., RUBBER=5., ENAMEL=6., GROUND=7., POLISHED=8.;
float pixel;
mat2 turn(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
float squared(float v){return v*v;}
float extrude(float shape,float ends){
    vec2 d=vec2(shape,ends);return min(max(d.x,d.y),0.)+length(max(d,0.));
}
float box2(vec2 p,vec2 b){vec2 v=abs(p)-b;return length(max(v,0.))+min(max(v.x,v.y),0.);}
float segment(vec2 p,vec2 a,vec2 b){
    vec2 axis=b-a;return length(p-a-axis*clamp(dot(p-a,axis)/dot(axis,axis),0.,1.));
}
float roundDisk(vec3 p,float radius,float halfWidth,float bevel){
    return extrude(length(p.xy)-(radius-bevel),abs(p.z)-(halfWidth-bevel))-bevel;
}
vec2 unite(vec2 a,vec2 b){return a.x<b.x?a:b;}
const float ROLL=0.530;
const vec3 CAMERA=vec3(1.14,-3.05,1.99),TARGET=vec3(0,0,.43);
const vec3 BOUNDS_MIN=vec3(-2.18,-.77,0.),BOUNDS_MAX=vec3(2.19,.83,1.12);
const vec2 FRAME=vec2(4.53,2.68);
const vec3 FLOOR_TINT=vec3(.26,.234,.19);
const float pitch=.76;
// The centre spacing is constant even where adjacent plates articulate.
const vec2 pins[6]=vec2[6](vec2(-1.785,.14),vec2(-1.114,-.217),vec2(-.368,-.362),
    vec2(.369,-.177),vec2(1.008,.234),vec2(1.754,.379));
float cheek(vec3 p,vec2 a,vec2 b,float level,float radius){
    vec2 dir=(b-a)/pitch,mid=p.xy-(a+b)*.5;
    vec2 uv=vec2(dot(mid,dir),dot(mid,vec2(-dir.y,dir.x)));
    float profile=segment(uv,vec2(-.5*pitch,0),vec2(.5*pitch,0))-radius;
    // Concave circular side cuts form the waisted outline of a stamped plate.
    profile=max(profile,.485-length(vec2(uv.x,abs(uv.y)-(.485+radius*.67))));
    return extrude(profile+.014,abs(p.z-level)-.037)-.014;
}
vec2 scene(vec3 p){
    vec2 assembly=vec2(10.,STEEL);
    for(int i=0;i<5;i++){
        vec2 a=pins[i],b=pins[i+1];
        if(abs(p.x-.5*(a.x+b.x))-.69>assembly.x)continue;
        bool outer=i%2==0;
        float lo=outer?.059:.169,hi=outer?.860:.750;
        float r=outer?.267:.278;
        float metal=min(cheek(p,a,b,lo,r),cheek(p,a,b,hi,r));
        assembly=unite(assembly,vec2(metal,outer && i!=4?OXIDE:STEEL));
    }
    for(int i=0;i<6;i++){
        vec2 q=p.xy-pins[i];
        if(abs(q.x)-.235>assembly.x)continue;
        float roller=roundDisk(vec3(q,p.z-.46),.230,.233,.020);
        if(i>0 && i<5)assembly=unite(assembly,vec2(roller,POLISHED));
        float bush=roundDisk(vec3(q,p.z-.459),.162,.339,.008);
        if(i>0 && i<5)assembly=unite(assembly,vec2(bush,BRASS));
        float pin=roundDisk(vec3(q,p.z-.462),.127,.464,.016);
        vec2 mark=vec2(abs(q.x)-.069,q.y);
        if(i<4)pin=max(pin,-extrude(box2(mark,vec2(.014,.047)),.912-p.z));
        if(i>=4){
            pin=roundDisk(vec3(q,p.z-.488),.120,.487,.011);
            pin=max(pin,-max(abs(p.z-.933)-.016,.095-length(q)));
        }
        assembly=unite(assembly,vec2(pin,ALLOY));
    }
    // Spring clip on the removable pin-link plate engages both pin grooves.
    vec2 dir=normalize(pins[5]-pins[4]),rel=p.xy-pins[4];
    vec2 uv=vec2(dot(rel,dir),dot(rel,vec2(-dir.y,dir.x)));
    float clip=segment(uv,vec2(0),vec2(pitch,0))-.161;
    float eyes=min(length(uv),length(uv-vec2(pitch,0)))-.099;
    float slit=segment(uv,vec2(.02,0),vec2(pitch+.19,0))-.045;
    clip=max(clip,-min(eyes,slit));
    return unite(assembly,vec2(extrude(clip+.003,abs(p.z-.933)-.009)-.003,OXIDE));
}
float toolPhase(vec3 p,float m){return m==POLISHED?p.z*220.:p.x*154.+p.y*90.;}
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
