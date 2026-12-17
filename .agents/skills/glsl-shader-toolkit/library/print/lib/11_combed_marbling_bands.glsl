#version 300 es
// Combed marbling bands
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-print-lib-11-combed-marbling-bands
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uOpen;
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
vec3 flowColor(float s){
    float v=fract(s);
    const vec3 ink=vec3(.043,.15,.20),jade=vec3(.147,.448,.40);
    const vec3 ivory=vec3(.905,.79,.57),red=vec3(.58,.174,.109);
    vec3 c=mix(ink,jade,smoothstep(.075,.091,v));
    c=mix(c,ivory,smoothstep(.28,.289,v));
    c=mix(c,red,smoothstep(.354,.364,v));
    c=mix(c,ivory,smoothstep(.513,.525,v));
    c=mix(c,ink,smoothstep(.567,.572,v));
    c=mix(c,jade,smoothstep(.723,.734,v));
    c=mix(c,ivory,smoothstep(.819,.83,v));
    return mix(c,ink,smoothstep(.940,.953,v));
}
float cover(vec2 p,vec2 sz,float radius){
    vec2 d=abs(p)-sz+radius;
    return length(max(d,0.))+min(max(d.x,d.y),0.)-radius;
}
void main(){
    vec2 w=coord(),p=rotate(-.236)*(w-vec2(.038,.007));
    p=1.044*vec2(p.x+.135*p.y,p.y/.91);
    vec2 sz=vec2(.407,.439);
    float shadow=cover(p+vec2(-.026,.072),sz,.025);
    vec3 c=vec3(.209,.226,.219)*(.58+.41*smoothstep(-.033,.046,shadow))+.028*(cloud(w*38.)-.5);
    float back=cover(p+vec2(-.007,.059),sz,.017);
    c=mix(c,vec3(.167,.104,.084),inside(back));
    float page=cover(p+vec2(.003,.041),sz-.009,.011);
    float sheets=(p.y+.47+.0014*noise2(vec2(p.x*35.,p.y*290.)))*550.;
    float edge=.5+.5*cos(6.28*sheets);
    c=mix(c,vec3(.70,.64,.49)*(.75+.19*edge+.10*noise2(p*vec2(31.,420.))),inside(page));
    float face=cover(p,sz,.012);
    vec2 q=p;
    q.x+=.027*sin(q.y*7.+q.x*3.)+.028*(cloud(q*8.)-.5);
    float t=q.x*6.7+.12*sin(q.y*2.8);
    float rake=exp(-5.*abs(fract(t+.5)-.5));
    float dy=q.y-(.39-.31*clamp(uOpen,-1.,1.))*rake;
    float s=dy*5.6+.48*cloud(vec2(q.x*4.,dy*7.))+.41*sin(6.7*dy+q.x*9.);
    float aa=min(.15,.34*fwidth(s));
    vec3 dyes=(flowColor(s-aa)+2.*flowColor(s)+flowColor(s+aa))*.25;
    vec3 surface=stock(p,vec3(.95,.915,.843),.63);
    float lamina=exp(-abs(fract(s*2.03+.11*cloud(q*11.))-.504)*69.);
    dyes=mix(dyes,vec3(.683,.527,.315),.66*lamina);
    dyes*=surface; dyes+=.05*(pulpHeight(p)-.5);
    float spine=p.x+sz.x;
    float grain=noise2(p*vec2(178.,338.));
    vec3 cloth=vec3(.162,.188,.167)*(.76+.23*cos(p.x*2710.)*.5+.22*grain);
    cloth*=.84+.18*sin(clamp(spine/.14,0.,1.)*3.14);
    float hinge=exp(-square((spine-.079)/.008));
    cloth*=1.-.42*hinge;
    vec3 coverColor=mix(cloth,dyes,smoothstep(.119,.121,spine+.0009*grain));
    coverColor+=.059*exp(-abs(face+.002)*400.);
    c=mix(c,coverColor,inside(face));
    fragColor=vec4(c,1.);
}
