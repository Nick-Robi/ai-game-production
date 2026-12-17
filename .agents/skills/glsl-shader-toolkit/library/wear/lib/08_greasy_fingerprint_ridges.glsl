#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-08-greasy-fingerprint-ridges
// Sebaceous loop print on smoked glass, with broken ridge endings, pores and pressure drag.
// WebGL2 fullscreen pass. Set uResolution to drawing-buffer pixels.
precision highp float;
precision highp int;
uniform vec2 uResolution;
out vec4 fragColor;

float hash(vec2 p) {
    uvec2 cell=uvec2(ivec2(floor(p)));
    uint h=(cell.x+731u)*15485863u ^ (cell.y+1871u)*32452843u;
    h=(h^(h>>13u))*49979687u;
    h=(h^(h>>16u))*67867967u;
    return float((h^(h>>11u))>>8u)/16777216.;
}

float noise(vec2 p) {
    vec2 i=floor(p), f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}

mat2 rotate(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }

float fbm(vec2 p) {
    mat2 m=mat2(1.73,1.12,-1.12,1.73);
    vec2 a=m*p+11., b=m*a+7.;
    return .53*noise(p)+.265*noise(a)+.135*noise(b)+.07*noise(m*b);
}

float sq(float x) { return x*x; }

float gauss(float x) { return exp(-sq(x)); }

vec3 glass(vec2 p) {
    vec2 q=rotate(-.34)*p;
    float softbox=gauss((q.x+.40)/.38)+.38*gauss((q.x-.68)/.12);
    return vec3(.039,.071,.099)+vec3(.072,.094,.116)*softbox+
           .012*(noise(p*310.)-.5);
}
float dislocation(vec2 q,vec2 start,vec2 stop) {
    // A pair of opposite phase defects creates a local ridge ending and a bifurcation.
    vec2 a=q-start,b=q-stop;
    return atan(a.y*b.x-a.x*b.y,dot(a,b)+.000001);
}
vec3 printOn(vec3 col,vec2 q,float exposure) {
    vec2 pad=q;
    pad.x*=1.+.11*q.y;
    float boundary=length(pad*vec2(1.02,.84));
    float pressure=(1.-smoothstep(.66,1.04,boundary+.105*(fbm(q*9.)-.5)));
    // A hooked ridge recurves at its upper end, and exits at the ulnar side below.
    vec2 v=q-vec2(-.14,.16);
    v.x+=.12*v.y-.70*sq(min(v.y,0.))+.128*sin(2.8*v.y);
    float loopRadius=length(vec2(v.x, max(v.y,0.)+.13*min(v.y,0.)));
    // Below the recurve the same ridges exit the impression on one side.
    float field=loopRadius+.07*sq(min(v.y,0.))+.046*sin(3.2*v.y)*v.x;
    float phase=field*117.+.66*sin(7.*v.y)+.75*fbm(q*19.)+.42*sin(11.*q.x+6.*q.y);
    phase+=dislocation(q,vec2(-.43,.14),vec2(-.48,.32));
    phase+=dislocation(q,vec2(.34,-.18),vec2(.41,-.33));
    phase+=dislocation(q,vec2(-.02,.51),vec2(.16,.57));
    float aa=clamp(117.*fwidth(field),.0,3.2);
    float ridge=mix(smoothstep(-.24-.15*aa,.52+.10*aa,cos(phase)),.45,smoothstep(1.9,3.2,aa));
    float pores=noise(vec2(q.x*125.+2.4*sin(17.*q.y),q.y*139.));
    float breaks=smoothstep(.68,.83,pores);
    float transfer=smoothstep(.12,.65,fbm(q*13.)+.12*noise(q*83.));
    float oil=pressure*transfer*ridge*(1.-.82*breaks);
    float drag=pressure*.080*smoothstep(.31,.67,noise(vec2(q.x*47.,q.y*4.)));
    float lamp=gauss((q.x-.42*q.y+.20)/.54);
    vec3 reflectance=mix(vec3(.35,.43,.46),vec3(.80,.73,.55),lamp);
    return mix(col,reflectance,exposure*(oil*(.72+.20*lamp)+drag));
}
vec3 study(vec2 p) {
    vec3 col=glass(p);
    col=printOn(col,rotate(.38)*(p-vec2(1.02,.80))*1.86,.43);
    return printOn(col,rotate(-.34)*(p-vec2(-.16,.03))*1.23,1.);
}

void main() {
    vec2 position=(2.0*gl_FragCoord.xy-uResolution)/max(1.0,min(uResolution.x,uResolution.y));
    fragColor=vec4(clamp(study(position),0.0,1.0),1.0);
}
