#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-textiles-lib-06-satin-stitch-embroidery-following-a-contour
// Turned satin stitch | silk leaves worked on flax.
// WebGL2: draw a fullscreen triangle with uResolution set to the framebuffer size.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;
const float PI=3.14159265359;
const float TAU=6.28318530718;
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

// Each adjoining length of floss rises out of one puncture, spans the
// padded motif, then sinks into the far puncture. The ranks turn toward the tip.
void leaf(inout vec3 c,vec2 point,vec2 base,float angle,float size,vec3 silk) {
    vec2 q=turn(angle)*(point-base)/size;
    float fp=pixel()/size;
    float t=clamp(q.y,0.,1.);
    float mid=.11*sin(PI*t)-.065*t;
    float width=.25*pow(max(0.,sin(PI*t)),.83)*(.82+.30*t);
    float x=q.x-mid;
    float along=q.y-(.49-.36*t+.19*sin(PI*t))*x;
    float index=floor(along*33.+.5);
    float r=hash(vec2(index,angle));
    float off=fract(along*33.+.5)-.5;
    float endD=max(abs(x)-width-(r-.5)*.006,max(-q.y,q.y-1.));
    float arc=sqrt(max(0.,1.-sq(clamp(off/.509,-1.,1.))));
    float span=clamp(x/max(.001,width),-1.,1.);
    float top=sqrt(max(0.,1.-span*span));
    float floss=TAU*(3.*off+2.1*x+.16*sin(7.*q.y)+r*.38);
    float twist=band(floss,TAU*99.*fp);
    float filament=.5+.5*band(floss*1.8+.7*sin(16.*x),TAU*175.*fp);
    float reflection=exp(-sq((span+.30+.13*sin(8.*q.y)+.16*(r-.5))*2.8));
    float light=.50+.34*arc+.18*top-.16*span;
    vec3 color=silk*light*(.87+.13*r+.11*twist)
        +vec3(.32,.26,.17)*reflection*(.18+.55*arc+.32*filament);
    float rim=1.-smoothstep(0.,.019,-endD);
    float eye=exp(-sq((endD+.002)*121.))*exp(-sq(off*2.7));
    color*=1.-.29*rim-.17*eye;
    float needleHole=exp(-sq((endD-.003)*96.)-sq(off*2.8));
    c*=1.-.21*needleHole-.28*exp(-max(endD,0.)*53.)*(.55+.45*span);
    c=mix(c,color,aa(endD,fp));
}
void main() {
    vec2 p=turn(-.28)*field();
    float cloth=weave((p+.005*sin(13.*p.yx))*68.,pixel()*68.);
    vec3 c=vec3(.57,.58,.48)*cloth*(.87+.13*noise(p*5.));
    float stemX=.07+.22*p.y-.18*p.y*p.y;
    float stem=max(abs(p.x-stemX)-.011,max(-.98-p.y,p.y-.74));
    c=mix(c,vec3(.39,.46,.28)*(.78+.17*band(p.y*260.+(p.x-stemX)*170.,pixel()*305.)),aa(stem,pixel()));
    leaf(c,p,vec2(-.035,-.48),-.89,.88,vec3(.64,.24,.15));
    leaf(c,p,vec2(.058,-.055),.94,1.01,vec3(.78,.42,.21));
    leaf(c,p,vec2(.112,.29),-.53,.74,vec3(.62,.31,.17));
    fragColor=vec4(c,1.);
}
