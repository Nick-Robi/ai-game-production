#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-textiles-lib-08-two-thread-lockstitch-seam
// Balanced 301 lockstitch | oblique section through two cloth plies.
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
vec3 backdrop(vec2 p,vec3 tint) {
    return tint*(.86+.20*noise(p*3.)+.07*noise(p*32.)+.045*noise(p*130.));
}
float weave(vec2 uv,float fp) {
    // Two intersecting yarn systems. Each arches above alternate crossings.
    vec2 g=uv+.105*vec2(noise(vec2(uv.y*.17,1.)),noise(vec2(uv.x*.17,6.)));
    vec2 cell=floor(g+.5), f=fract(g+.5)-.5;
    float parity=1.-2.*mod(cell.x+cell.y,2.);
    vec2 roundness=sqrt(max(vec2(0.),1.-(f*f)/(.515*.515)));
    vec2 z=roundness*.56+parity*vec2(cos(PI*f.y),-cos(PI*f.x))*.21;
    float warp=smoothstep(-.075,.075,z.x-z.y);
    float arc=mix(roundness.y,roundness.x,warp);
    float face=mix(f.y,-f.x,warp);
    float thread=mix(g.x+f.y*.87,g.y-f.x*.87,warp);
    float twist=band(thread*15.,fp*15.);
    float contact=1.-.26*exp(-abs(z.x-z.y)*9.);
    float value=(.62+.36*arc+.24*face+.063*twist)*contact;
    return mix(value,.88,smoothstep(.30,1.15,fp));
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
    float len=max(length(v),.00001);
    vec3 axis=v/len;
    float projected=max(dot(v.xy,v.xy),.0000001);
    float along=dot(p-a.xy,v.xy)/projected;
    vec2 across=vec2(-v.y,v.x)/sqrt(projected);
    float signedDistance=dot(p-a.xy,across);
    float dist=length(p-a.xy-sat(along)*v.xy);
    if(dist>radius+.6*fp) return;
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
    float hair=band(4.*hit.phase+1.7*hit.side,4.*pitch*fp);
    vec3 key=normalize(vec3(-.52,.65,.58));
    float lambert=max(0.,dot(hit.normal,key));
    float satin=pow(max(0.,dot(hit.normal,normalize(key+vec3(0,0,1)))),9.);
    return hit.dye*(.44+.61*lambert+.09*broad+.042*hair)
          +vec3(.12,.10,.075)*satin*softness;
}

vec3 stitchPoint(int k,bool needle) {
    // Both threads travel left to right. The red bight sweeps behind
    // the rising bobbin on one side and comes forward on the return.
    if(needle) {
        const vec3 knots[10]=vec3[10](vec3(-.50,.327,.05),vec3(-.18,.325,.06),
            vec3(-.072,.287,.045),vec3(-.052,.070,-.047),vec3(-.052,-.035,-.056),
            vec3(.010,-.086,.029),vec3(.063,-.014,.082),vec3(.047,.235,.080),
            vec3(.124,.325,.073),vec3(.50,.327,.05));
        return knots[clamp(k,0,9)];
    }
    const vec3 knots[10]=vec3[10](vec3(-.50,-.325,.054),vec3(-.19,-.326,.047),
        vec3(-.091,-.29,.061),vec3(-.077,-.087,.049),vec3(-.045,-.004,.035),
        vec3(.012,.043,.01),vec3(.053,-.018,-.060),vec3(.087,-.25,-.027),
        vec3(.158,-.322,.05),vec3(.50,-.325,.054));
    return knots[clamp(k,0,9)];
}
void threadPath(inout Yarn hit,vec2 p,bool needle,float fp,vec3 dye) {
    float u=0.;
    for(int i=0;i<9;i++) {
        vec3 a=stitchPoint(i-1,needle),b=stitchPoint(i,needle);
        vec3 c=stitchPoint(i+1,needle),d=stitchPoint(i+2,needle);
        vec3 prev=b;
        for(int j=1;j<=6;j++) {
            vec3 next=spline(a,b,c,d,float(j)/6.);
            strand(hit,p,prev,next,needle?.022:.023,u,207.,fp,dye);
            u+=length(next-prev);prev=next;
        }
    }
}
vec3 section(vec2 p,float fp,float side) {
    // End-on picks are packed between the longitudinal, undulating warp.
    vec2 g=vec2(p.x*14.,p.y*17.);
    float row=floor(g.y+.5);
    g.x+=.5*mod(row,2.);
    vec2 id=floor(g+.5);
    vec2 q=fract(g+.5)-.5;
    float seed=hash(id);
    q.y+=.10*sin(1.8*g.x+row)+.056*(seed-.5);
    q.x+=.041*sin(2.8*g.y+seed);
    float d=length(q/vec2(.49+.07*seed,.37+.07*hash(id+14.)));
    d+=.07*(noise(q*12.+id)-.5);
    float phase=atan(q.y,q.x+.00001)+seed*TAU;
    vec2 cut=q+vec2(.06*cos(phase*2.),.06*sin(phase*2.));
    float fibres=noise(cut*16.+id)*1.7-.65+.35*band(phase*4.+d*12.,fp*220.);
    vec3 crossYarn=mix(vec3(.48,.48,.405),vec3(.71,.70,.57),seed);
    if(side<0.) crossYarn=mix(crossYarn,vec3(.36,.47,.45),.54);
    vec3 lengthYarn=mix(vec3(.19,.29,.29),vec3(.36,.40,.34),.5+.5*band(g.y*TAU+.9*sin(g.x),fp*90.));
    return mix(lengthYarn,crossYarn*(.68+.28*sqrt(max(0.,1.-d*d))+.075*fibres),
               aa(d-1.,fp*22.));
}
void main() {
    vec2 p=turn(-.14)*field()*.92;
    float fp=pixel()*.92;
    p.y-=.067*sin(1.7*p.x);
    float x=fract(p.x+.5)-.5;
    float dent=.035*exp(-sq(x/.104));
    float halfHeight=.30-dent;
    float depth=p.y-halfHeight;
    vec3 c=backdrop(p,vec3(.30,.266,.224));
    float shadow=abs(p.y+.065)-.35;
    c*=1.-.50*exp(-max(shadow,0.)*10.);
    // Receding top face behind the section plane.
    float top=max(-depth,depth-.29);
    vec3 topcloth=vec3(.42,.49,.43)*weave(vec2(p.x*66.,p.y*118.),fp*88.);
    c=mix(c,topcloth*(.78+.21*smoothstep(0.,.2,depth)),aa(top,fp));
    float rough=.0075*(noise(p*142.)-.5);
    float wall=abs(p.y)-halfHeight+rough;
    vec3 cut=section(p,fp,sign(p.y))*(1.-.45*exp(-abs(p.y)*102.));
    cut*=1.-.55*exp(-sq(x/.082))*(.67+.33*cos(9.*p.y));
    c=mix(c,cut,aa(wall,fp));
    Yarn hit=emptyYarn();
    vec2 samplePoint=vec2(x,p.y+sign(p.y)*dent);
    // The cut face receives the short shadow of both thread runs and the bight.
    Yarn threadShadow=emptyYarn();
    vec2 shadowPoint=samplePoint+vec2(-.008,.013);
    threadPath(threadShadow,shadowPoint,false,fp*3.,vec3(0));
    threadPath(threadShadow,shadowPoint,true,fp*3.,vec3(0));
    c*=1.-.33*threadShadow.coverage;
    threadPath(hit,samplePoint,false,fp,vec3(.92,.81,.57));
    threadPath(hit,samplePoint,true,fp,vec3(.76,.225,.116));
    if(hit.coverage>0.) c=mix(c,yarnColor(hit,fp,207.,1.1),hit.coverage);
    fragColor=vec4(c,1.);
}
