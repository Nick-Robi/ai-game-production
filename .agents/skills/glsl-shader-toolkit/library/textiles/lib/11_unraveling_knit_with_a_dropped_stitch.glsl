#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-textiles-lib-11-unraveling-knit-with-a-dropped-stitch
// Dropped stockinette stitch | a single course snakes through adjacent loops.
// WebGL2: draw a fullscreen triangle with uResolution set to the framebuffer size.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;
const float PI=3.14159265359;
const float TAU=6.28318530718;
float sat(float x) { return clamp(x,0.,1.); }
float sq(float x) { return x*x; }
float hash(vec2 p) {
    vec3 v=fract(p.xyx*vec3(.1031,.11369,.13787));
    v+=dot(v,v.yzx+19.19);
    return fract((v.x+v.y)*v.z);
}
float noise(vec2 p) {
    vec2 i=floor(p), f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float pixel() { return 2./max(1.,min(uResolution.x,uResolution.y)); }
vec2 field() { return (gl_FragCoord.xy-.5*uResolution)*pixel(); }
mat2 turn(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }
float aa(float d,float footprint) { return 1.-smoothstep(-footprint*.55,footprint*.55,d); }
float band(float phase,float footprint) { return cos(phase)*exp(-.11*sq(min(footprint,12.))); }
float segment(vec2 p,vec2 a,vec2 b) {
    vec2 v=b-a;
    return length(p-a-v*sat(dot(p-a,v)/max(dot(v,v),1e-8)));
}
vec3 backdrop(vec2 p,vec3 tint) {
    return tint*(.86+.20*noise(p*3.)+.07*noise(p*32.)+.045*noise(p*130.));
}
vec3 spline(vec3 a,vec3 b,vec3 c,vec3 d,float t) {
    return .5*((2.*b)+(-a+c)*t+(2.*a-5.*b+4.*c-d)*t*t+(-a+3.*b-3.*c+d)*t*t*t);
}

// Orthographic depth test for a round swept yarn. Arc length transports the ply
// phase across segment boundaries; the normal is reconstructed from the tube.
struct Yarn {
    float z, coverage, side, crown, phase;
    vec3 normal, dye;
};
Yarn emptyYarn() { return Yarn(-1000.,0.,0.,0.,0.,vec3(0,0,1),vec3(0)); }
void strand(inout Yarn hit,vec2 p,vec3 a,vec3 b,float radius,float u,float pitch,
            float fp,vec3 dye) {
    vec3 v=b-a;
    // The irregular boundary is continuous across adjoining swept segments.
    radius*=.971+.063*noise(p*51.)+.019*noise(p*133.);
    float len=max(length(v),.00001);
    vec3 axis=v/len;
    float projected=max(dot(v.xy,v.xy),.0000001);
    float along=dot(p-a.xy,v.xy)/projected;
    vec2 across=vec2(-v.y,v.x)/sqrt(projected);
    float signedDistance=dot(p-a.xy,across);
    float dist=length(p-a.xy-sat(along)*v.xy);
    if(dist>radius+.61*fp) {
        if(dist>radius*1.75 || fp>radius*.42) return;
        float random=fract(u*41.327+radius*83.);
        float hand=random<.5?-1.:1.;
        vec2 base=mix(a.xy,b.xy,random)+across*hand*radius*.78;
        vec2 end=base+across*hand*radius*(.29+.52*random)+v.xy*.51;
        float tHair=sat(dot(p-base,end-base)/max(1e-7,dot(end-base,end-base)));
        float distanceHair=length(p-mix(base,end,tHair));
        float alpha=.52*aa(distanceHair-radius*.021*(1.-.62*tHair),fp);
        float zHair=mix(a.z,b.z,random)-radius*.21;
        if(alpha>.01 && zHair>hit.z && hit.coverage<.35)
            hit=Yarn(zHair,alpha,.5,.56,u*pitch,vec3(-.4,.5,.76),dye);
        return;
    }
    // Front intersection of an orthographic ray with the infinite cylinder.
    // Beyond a segment end the spherical cap closes the sweep continuously.
    float height=sqrt(max(0.,radius*radius-signedDistance*signedDistance))*len/sqrt(projected);
    float t=along+height*v.z/(len*len);
    float z=a.z+along*v.z+height;
    if(t<0. || t>1.) {
        t=sat(t);
        vec3 end=a+t*v;
        vec2 radial=p-end.xy;
        z=end.z+sqrt(max(0.,radius*radius-dot(radial,radial)));
    }
    float coverage=aa(dist-radius,fp);
    if(coverage<.002) return;
    // Fractional edge samples must not punch holes in a solid lower strand.
    float depth=z-(1.-coverage)*radius;
    if(depth<=hit.z) return;
    vec3 n=normalize(vec3(p,z)-(a+t*v)+vec3(0.,0.,.000001));
    float side=clamp(dot(n.xy,across),-1.,1.);
    float helix=(u+t*len)*pitch+3.*asin(side);
    n=normalize(n+vec3(across,0.)*.19*sin(helix)*exp(-.10*sq(min(pitch*fp,10.))));
    hit=Yarn(depth,coverage,side,max(0.,n.z),helix,n,dye);
}
vec3 yarnColor(Yarn hit,float fp,float pitch,float softness) {
    float broad=band(hit.phase,pitch*fp);
    float hair=band(3.2*hit.phase+11.*hit.side,3.2*pitch*fp);
    float filaments=band(60.*hit.side+1.3*hit.phase+1.6*sin(hit.phase*.83),92.*fp);
    vec3 key=normalize(vec3(-.52,.65,.58));
    float lambert=max(0.,dot(hit.normal,key));
    float satin=pow(max(0.,dot(hit.normal,normalize(key+vec3(0,0,1)))),9.);
    return hit.dye*(.44+.61*lambert+.085*broad+.04*hair+.047*filaments)
          +vec3(.12,.10,.075)*satin*softness;
}

vec3 knot(int k,vec2 id) {
    const vec3 v[11]=vec3[11](vec3(-.50,.055,-.20),vec3(-.29,.08,-.14),
        vec3(-.075,.29,.17),vec3(-.278,.804,.25),vec3(-.286,1.10,-.10),
        vec3(0.,1.26,-.24),vec3(.286,1.10,-.10),vec3(.278,.804,.25),
        vec3(.075,.29,.17),vec3(.29,.08,-.14),vec3(.50,.055,-.20));
    vec3 q=v[clamp(k,0,10)];
    float u=float(clamp(k,0,10))*.1;
    if(id.x==0. && id.y>=0.) {
        q.x=u-.5;
        q.y=.055-(.12+.16*hash(id))*sin(PI*u)+.032*sin(TAU*u);
        q.z=-.2+.18*sin(PI*u);
    } else if(id.x==0. && id.y==-1.) {
        q.x*=1.+.34*sin(PI*u);
        q.y+=.33*sin(PI*u);
        q.z+=.28*sin(PI*u);
    }
    // Released tension pulls neighbouring wales toward the ladder.
    q.x+=.051*sin(PI*u)*sin(id.x+id.y*2.);
    vec2 world=id+q.xy;
    world.x+=.205*tanh(world.x*1.53)*smoothstep(-1.,1.,world.y);
    return vec3(world,q.z);
}
void main() {
    vec2 p=turn(.17)*field();
    vec2 g=p*vec2(3.78,4.55);
    g.x+=.21*sin(.58*g.y);
    float fp=pixel()*4.3;
    Yarn hit=emptyYarn();
    vec3 c=backdrop(p,vec3(.165,.145,.145));
    float shade=1.;
    vec2 cell=floor(g+vec2(.5,0.));
    for(int j=-2;j<=1;j++) for(int i=-1;i<=1;i++) {
        vec2 id=cell+vec2(i,j);
        if(abs(g.x-id.x)>.99) continue;
        vec3 dye=mix(vec3(.65,.38,.245),vec3(.87,.65,.44),.20+.47*hash(id));
        float u=hash(id);
        for(int k=0;k<10;k++) {
            vec3 a=knot(k-1,id),b=knot(k,id),cc=knot(k+1,id),d=knot(k+2,id);
            vec3 prev=b;
            for(int t=1;t<=3;t++) {
                vec3 next=spline(a,b,cc,d,float(t)/3.);
                float r=id.x==0. && id.y>=0.?.109:.174;
                float ds=segment(g+vec2(.087,.108),prev.xy,next.xy);
                shade=min(shade,.42+.58*smoothstep(r,r+.19,ds));
                strand(hit,g,prev,next,r,u,35.,fp,dye);
                u+=length(next-prev);prev=next;
            }
        }
    }
    c*=shade;
    if(hit.coverage>0.) {
        vec3 wool=yarnColor(hit,fp,35.,.85);
        float heather=noise(g*43.+4.*noise(g*9.));
        wool*=.89+.20*heather;
        wool*=.80+.20*smoothstep(-.15,.25,hit.z);
        c=mix(c,wool,hit.coverage);
    }
    fragColor=vec4(c,1.);
}
