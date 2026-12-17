#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-liquids-lib-10-liquid-sheet-breaking-into-ligaments
// Two colliding jets spread into a backlit sheet, retracting rims and spray.
// uResolution: framebuffer dimensions in pixels. Optional uTime: seconds (default 0).
precision highp float;
uniform vec2 uResolution;
uniform float uTime;
out vec4 fragColor;
const float PI=3.14159265;
vec2 frame() {
    return (2.*gl_FragCoord.xy-uResolution)/min(uResolution.x,uResolution.y);
}

float hash(vec2 p) {
    vec3 q=fract(p.xyx*vec3(.1031,.1030,.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
float noise2(vec2 p) {
    vec2 i=floor(p),f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float terrain(vec2 p) {
    mat2 m=mat2(1.62,1.19,-1.19,1.62);
    return .54*noise2(p)+.27*noise2(m*p+7.1)+.13*noise2(m*m*p+19.)+
           .06*noise2(m*m*m*p-8.3);
}

vec3 studio(vec3 d) {
    vec3 c=mix(vec3(.055,.093,.102),vec3(.48,.61,.62),smoothstep(-.76,.87,d.y));
    float panel=smoothstep(-.8,-.76,d.x)*(1.-smoothstep(-.33,-.28,d.x))
               *smoothstep(-.1,-.04,d.y)*(1.-smoothstep(.88,.93,d.y));
    float strip=exp(-20.*abs(d.x-.68-.13*d.y))*smoothstep(-.55,.20,d.y);
    return c+vec3(1.,.94,.79)*panel+vec3(.65,.81,.91)*strip;
}

vec3 backdrop(vec2 p) {
    float light=exp(-.83*dot(p-vec2(-.48,.20),p-vec2(-.48,.20)));
    float shadow=.12*exp(-5.4*abs(p.x-.72+.20*p.y));
    return mix(vec3(.42,.52,.55),vec3(.94,.92,.81),.26+.68*light-shadow);
}
float edgeRadius(float a,float t) {
    return .89+.14*a+.21*cos(a*1.35)+.055*sin(3.5*a+.7*t)
           +.029*sin(12.*a-1.3*t+.6*sin(3.*a));
}
float curtain(vec2 p,float t) {
    float r=length(p),a=atan(p.x,-p.y+.00001);
    float rim=edgeRadius(a,t)+.029*(terrain(13.*p+.32*t)-.5);
    float spread=1.00+.095*sin(3.6*r+.46*t)-.09*smoothstep(.68,1.18,r);
    float side=(abs(a)-spread)*r;
    float corner=max(.11-abs(r-rim-side),0.)/.11;
    float shape=max(r-rim,side)+.0275*corner*corner;
    // Expanding perforations are convected outward. Stretch the local cells
    // along material trajectories before measuring their rounded apertures.
    vec2 uv=vec2(a*4.7+.42*sin(7.*r+2.3*a-t),
                 (r-.18*t)*5.7+.40*sin(3.2*a+.72*t));
    uv+=.37*vec2(terrain(11.*p-.22*t),terrain(8.*p+.16*t));
    float holes=10.;
    for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++) {
        vec2 id=floor(uv)+vec2(i,j);
        vec2 c=id+.23+.54*vec2(hash(id+8.),hash(id+18.));
        float radius=smoothstep(.49,.99,r)*(.085+.42*hash(id+4.));
        vec2 q=(uv-c)*vec2(1.15,.78)+.13*vec2(uv.y-c.y,0.);
        holes=min(holes,(length(q)-radius)*.155);
    }
    return max(shape,-holes);
}
float segment(vec2 p,vec2 a,vec2 b) {
    vec2 ab=b-a;
    return length(p-a-ab*clamp(dot(p-a,ab)/dot(ab,ab),0.,1.));
}
vec3 sheetColor(vec2 p,float d,float t) {
    float r=length(p),angle=atan(p.x,-p.y+.00001);
    float wave=29.*r-6.0*t+1.55*sin(4.*angle+1.6*r)+.9*terrain(9.*p);
    vec2 outward=p/max(r,.002),across=vec2(-outward.y,outward.x);
    float corrugation=.16*sin(wave)+.065*sin(1.74*wave+2.5*angle);
    vec2 slope=outward*corrugation+across*(.38*sin(3.*angle)+.07*cos(13.*angle-1.6*t));
    vec3 n=normalize(vec3(-slope,1.));
    vec3 ray=reflect(vec3(0.,0.,-1.),n);
    vec3 bg=backdrop(p+vec2(0.,.66)+n.xy*.50);
    float rim=exp(-abs(d)/.0095);
    float strip=exp(-4.5*abs(ray.x+.54*ray.y-.11));
    float secondary=exp(-13.*abs(ray.x-.31*ray.y+.45));
    vec3 liquid=bg*vec3(.93,.98,.99)*(.83+.17*strip);
    liquid-=vec3(.27,.25,.23)*secondary;
    liquid=mix(liquid,vec3(.15,.23,.25),.72*rim);
    liquid+=vec3(.18,.21,.19)*exp(-abs(d+.015)/.006)*(.3+.7*strip);
    return liquid;
}
void main() {
    vec2 uv=frame(); float t=uTime+5.27;
    vec2 p=uv-vec2(-.025,.66);
    float aa=2./min(uResolution.x,uResolution.y);
    float d=curtain(p,t);
    float strand=10.,beads=10.;
    // Adjacent channels in the rim draw out to independent capillary threads.
    for(int j=-7;j<=7;j++) {
        float id=float(j),theta=.117*id+.024*sin(id*5.2+.8*t);
        float rim=edgeRadius(theta,t),end=rim+.073+.21*hash(vec2(id,4.));
        vec2 dir=vec2(sin(theta),-cos(theta));
        vec2 tangent=vec2(-dir.y,dir.x);
        float along=dot(p,dir);
        float arc=max(0.,along-rim);
        float bend=.028*sin(10.*along+id+.8*t)+arc*arc*.95*sin(.7*id+t);
        float x=dot(p,tangent)-bend;
        float s=clamp((along-rim)/(end-rim),0.,1.);
        float width=mix(.026,.007,pow(s,.43))+.003*sin(39.*along-5.*t+id);
        float axial=along-clamp(along,rim-.15,end);
        float root=length(vec2(x,axial))-width;
        root=min(root,length(vec2(x,along-end))-.012);
        strand=min(strand,root);
        for(int k=0;k<3;k++) {
            float life=fract(.93*t+hash(vec2(id,float(k)))+.35*float(k));
            float birth=t-life/.93;
            float th=.117*id+.024*sin(id*5.2+.8*birth);
            vec2 v=vec2(sin(th),-cos(th));
            float start=edgeRadius(th,birth)+.073+.21*hash(vec2(id,4.));
            vec2 tangentAtBirth=vec2(-v.y,v.x);
            float reach=.073+.21*hash(vec2(id,4.));
            float offset=.028*sin(10.*start+id+.8*birth)+reach*reach*.95*sin(.7*id+birth);
            vec2 pos=v*(start+.016+.35*life)+tangentAtBirth*offset+vec2(0.,-.16*life*life);
            float beadRadius=(.006+.009*hash(vec2(id,float(k)+2.)))*(1.-.51*life);
            beads=min(beads,length((p-pos)*vec2(1.,.88))-beadRadius);
        }
    }
    float streams=min(segment(p,vec2(-1.07,1.61),vec2(0.)),segment(p,vec2(1.12,1.61),vec2(0.)))-.030;
    float threads=min(strand,min(streams,beads));
    float blend=max(.028-abs(threads-d),0.)/.028;
    float allWater=min(d,threads)-.007*blend*blend;
    vec3 col=sheetColor(p,d,t);
    vec2 cordSlope=vec2(dFdx(threads),dFdy(threads))/aa;
    if(threads<d+.024) {
        float tubeScale=streams<min(strand,beads)?.030:.015;
        float dist=clamp(1.+threads/tubeScale,0.,1.);
        vec2 grad=cordSlope;
        vec3 normal=normalize(vec3(grad*dist,sqrt(max(.0001,1.-dist*dist))));
        vec3 ref=reflect(vec3(0,0,-1),normal);
        float darkEdge=smoothstep(.49,1.,dist);
        vec3 cord=mix(backdrop(uv+normal.xy*.25)*.93,vec3(.20,.28,.29),darkEdge*.84);
        cord+=vec3(.43,.47,.40)*exp(-12.*abs(ref.x+.37*ref.y+.39));
        col=mix(col,cord,smoothstep(-.012,.028,d-threads)*smoothstep(-.11,-.015,d));
    }
    fragColor=vec4(mix(backdrop(uv),col,1.-smoothstep(-aa,aa,allWater)),1.);
}
