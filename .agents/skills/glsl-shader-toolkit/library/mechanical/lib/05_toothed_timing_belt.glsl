#version 300 es
// Filmic curve by Krzysztof Narkowicz. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-mechanical-lib-05-toothed-timing-belt
// Toothed timing belt | synchronous drive with exposed belt teeth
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
float roundDisk(vec3 p,float radius,float halfWidth,float bevel){
    return extrude(length(p.xy)-(radius-bevel),abs(p.z)-(halfWidth-bevel))-bevel;
}
vec2 unite(vec2 a,vec2 b){return a.x<b.x?a:b;}
vec2 foldSector(vec2 p,float count){
    float a=mod(azimuth(p)+PI/count,TAU/count)-PI/count;
    return length(p)*vec2(cos(a),sin(a));
}
const float ROLL=0.530;
const vec3 CAMERA=vec3(.95,-2.9,2.10),TARGET=vec3(0,0,.38);
const vec3 BOUNDS_MIN=vec3(-2.09,-.86,0.),BOUNDS_MAX=vec3(2.09,.86,.98);
const vec2 FRAME=vec2(4.50,2.67);
const vec3 FLOOR_TINT=vec3(.105,.143,.17);
const float radius=.680,pitch=TAU*radius/20.,span=5.*pitch;
float tooth(float phase){return clamp(cos(phase)*1.48,-1.,1.);}
vec2 pulley(vec3 p,bool drive){
    float r=length(p.xy),angle=azimuth(p.xy);
    float toothR=radius-.058+.045*tooth(20.*angle);
    float rim=extrude(max((r-toothR)*.51,r-radius+.012)+.008,abs(p.z-.422)-.221)-.008;
    // A single rear guide flange leaves the tooth engagement visible from above.
    float flange=roundDisk(vec3(p.xy,p.z-.159),radius+.077,.046,.010);
    float webCut=extrude(r-.516,.477-p.z);
    float wheel=max(min(rim,flange),-webCut);
    vec2 window=foldSector(turn(drive?.23:-.11)*p.xy,drive?5.:4.);
    wheel=max(wheel,.105-length(window-vec2(.371,0.)));
    float hub=roundDisk(vec3(p.xy,p.z-.405),drive?.249:.221,.387,.019);
    float bore=min(r-.117,box2(p.xy-vec2(.108,0),vec2(.043,.031)));
    return vec2(max(min(wheel,hub),-bore),drive?ALLOY:STEEL);
}
vec2 scene(vec3 p){
    vec2 wheel=unite(pulley(p-vec3(-span,0,0),true),pulley(p-vec3(span,0,0),false));
    vec2 delta=p.xy-vec2(clamp(p.x,-span,span),0.);
    float r=length(delta),path=0.;
    if(p.x>span)path=radius*(PI*.5-azimuth(delta));
    else if(p.x< -span)path=PI*radius+2.*span+radius*mod(1.5*PI-azimuth(delta),TAU);
    else path=p.y<0.?PI*radius+span-p.x:2.*PI*radius+3.*span+p.x;
    // Ten pitches per straight run. The pitch is measured on the cord line.
    float inner=radius-.052+.045*tooth(TAU*path/pitch);
    float belt2=max((inner-r)*.51,r-(radius+.074));
    float belt=extrude(belt2+.006,abs(p.z-.421)-.199)-.006;
    // A narrow line of winding is exposed along the cut edge of the belt.
    bool cord=p.z>.623 && abs(r-radius)<.004;
    return unite(wheel,vec2(belt,cord?GROUND:RUBBER));
}
float toolPhase(vec3 p,float m){
    vec2 q=p.xy-vec2(clamp(p.x,-span,span),0);
    return m==RUBBER?dot(p,vec3(117.,83.,146.)):length(vec2(abs(p.x)-span,p.y))*223.;
}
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
