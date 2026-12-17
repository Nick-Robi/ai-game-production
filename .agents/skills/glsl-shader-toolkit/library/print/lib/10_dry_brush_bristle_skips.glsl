#version 300 es
// Dry-brush bristle skips
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-print-lib-10-dry-brush-bristle-skips
precision highp float;
precision highp int;
uniform vec2 uResolution;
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

float inside(float d) {
    float w=max(.0001,.65*fwidth(d));
    return 1.-smoothstep(-w,w,d);
}

vec2 coord() {
    return (gl_FragCoord.xy-.5*uResolution)/min(uResolution.x,uResolution.y);
}

mat2 rotate(float a) {
    return mat2(cos(a),sin(a),-sin(a),cos(a));
}

float pulpHeight(vec2 p) {
    vec2 warp=vec2(noise2(p*45.),noise2(p*43.+4.))*.007;
    vec2 q=rotate(.51)*(p+warp);
    float pits=noise2(q*vec2(148.,213.));
    float hills=cloud((p+warp)*63.);
    return .49*hills+.31*pits+.20*noise2(q*vec2(326.,558.));
}

float strands(vec2 p) {
    vec2 q=p*112.;
    ivec2 cell=ivec2(floor(q));
    float fiber=0.;
    for(int y=-1;y<=1;y++) for(int x=-1;x<=1;x++){
        ivec2 id=cell+ivec2(x,y);
        vec2 v=q-vec2(id)-vec2(hashCell(id),hashCell(id+19));
        float angle=6.28*hashCell(id+53);
        vec2 local=rotate(angle)*v;
        local.y+=.16*local.x*local.x;
        float d=length(vec2(max(abs(local.x)-.46,0.),local.y));
        fiber=max(fiber,(1.-smoothstep(.018,.083,d))*(.2+.8*hashCell(id+73)));
    }
    return fiber;
}

vec3 stock(vec2 p,vec3 base,float roughness) {
    float h=pulpHeight(p), f=strands(p);
    float relief=h+.048*f;
    vec2 slope=vec2(dFdx(relief),dFdy(relief))*min(uResolution.x,uResolution.y)*.0031;
    vec3 n=normalize(vec3(-slope*roughness,1.));
    float light=dot(n,normalize(vec3(-.72,.55,.83)));
    return base*(.64+.50*light)+.075*(h-.46)+.021*f;
}

float square(float x){return x*x;}
// Drag a brush across the local paper height. The surviving ink film is
// continuous along individual hairs but breaks when their bundle lifts.
float drag(vec2 p,float seed,float h){
    float t=clamp((p.x+.60)/1.12,0.,1.);
    float arc=.126*sin(3.92*t-.7)+.083*t;
    float width=.106*(.78+.39*sin(3.3*t))*(1.-.74*smoothstep(.60,1.,t));
    float v=(p.y-arc)/width;
    float fan=v*75.+2.*sin(4.*t+2.1*v)+noise2(vec2(8.*t,15.*v));
    float hair=noise2(vec2(t*9.+seed,fan));
    float clump=noise2(vec2(3.*t,16.*v+seed));
    float cutoff=.53-.107*v*v+.082*(clump-.5)+.076*(noise2(vec2(v*56.,seed))-.5);
    float d=max(max(-.60+.041*v*v+.048*(clump-.5)-p.x,p.x-cutoff),(abs(v)-1.)*width+.008*(clump-.5));
    float wet=.6*hair+.43*clump+.47*h+.25*(1.-t)-.13*abs(v);
    return inside(d)*smoothstep(.41+.22*t,.64+.21*t,wet)*smoothstep(.13+.10*t,.46+.13*t,h+.17*clump);
}
vec3 brush(vec2 p,vec3 c){
    vec2 q=rotate(-.38)*(p-vec2(-.358,-.037));
    float x=q.x;
    float width=.057+.027*smoothstep(-.10,.11,x);
    float y=q.y/width;
    float hairs=noise2(vec2(x*18.,y*89.+2.3*sin(x*11.+y*1.93)));
    float clump=noise2(vec2(x*6.,y*19.));
    float tip=.146-.050*y*y+.028*(clump-.5)+.012*(hairs-.5);
    float d=max(abs(q.y)-width+.004*(1.-hairs),x-tip);
    float sh=max(abs(q.y+.019)-width,x-tip-.003);
    c*=.52+.48*smoothstep(-.012,.033,sh);
    float crossSection=sqrt(max(0.,1.-min(1.,y*y)));
    vec3 bristle=mix(vec3(.221,.157,.093),vec3(.68,.49,.295),.29+.65*hairs)*(.58+.53*crossSection);
    float dipped=smoothstep(.043,.112,x+.030*clump);
    bristle=mix(bristle,vec3(.092,.135,.148)+hairs*.12,dipped);
    float metalBand=exp(-square((y-.38)/.24))+.7*exp(-square((y+.76)/.09));
    float crease=exp(-abs(x+.138)*440.)+exp(-abs(x+.151)*440.);
    vec3 ferrule=vec3(.22,.232,.226)+vec3(.58,.60,.57)*metalBand-.15*crease+.028*hairs;
    float few=inside(d-.002*(hairs-.5));
    vec3 finish=mix(bristle,ferrule,step(x,-.096));
    return mix(c,finish,few);
}
void main(){
    vec2 w=coord(),p=rotate(-.26)*w;
    float h=pulpHeight(w);
    vec3 c=stock(w,vec3(.934,.885,.777),1.22);
    vec2 under=rotate(.21)*(w-vec2(.03,-.117))/vec2(1.15,.84);
    float ochre=drag(under,9.,h);
    c*=exp(-vec3(.14,.87,1.54)*ochre*(.96+.23*h));
    float mark=drag(p,5.,h);
    vec3 blue=vec3(.080,.16,.194)+.067*h+.035*cloud(p*18.);
    c=mix(c,blue,mark);
    fragColor=vec4(brush(w,c),1.);
}
