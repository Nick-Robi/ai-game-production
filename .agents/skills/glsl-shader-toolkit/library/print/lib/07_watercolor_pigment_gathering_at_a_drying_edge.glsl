#version 300 es
// Watercolor pigment gathering at a drying edge
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-print-lib-07-watercolor-pigment-gathering-at-a-drying-edge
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

float deckle(vec2 p) {
    return .012*(cloud(p*27.)-.5)+.003*(noise2(p*246.)-.5);
}

// The lower contact line pins the wash as it retreats. Valley deposits and
// short, fibre-led capillaries continue across its wet/dry boundary.
void main(){
    vec2 w=coord(),p=rotate(.20)*(w-vec2(-.09,.03));
    vec2 s=p*vec2(1.,1.22);
    float tooth=pulpHeight(w),f=strands(w);
    float flow=cloud(s*5.+vec2(.7,5.8));
    float ridge=s.y+.19+.062*sin(7.*s.x)+.064*sin(2.2+s.x*15.)+.056*(cloud(s*19.)-.48);
    float edge=ridge+.007*(tooth-.5)-.0025*f;
    float shoulder=s.x-.83+.071*(cloud(s*13.)-.5);
    float wet=inside(max(-edge,shoulder));
    float bead=exp(-abs(edge-.004)/(.004+.013*flow))*(1.05+1.15*flow);
    float terrace=exp(-abs(edge-.043-.025*(cloud(s*16.)-.5))/.009)*smoothstep(.32,.66,flow);
    float packed=(1.-smoothstep(.28,.56,tooth))*(.26+.99*smoothstep(.36,.67,flow));
    float diffusion=.10+.65*flow+.57*smoothstep(-.04,.44,s.y);
    vec3 c=stock(w,vec3(.947,.92,.847),1.27);
    vec3 pigment=vec3(2.18,.79,.43)*(.46*diffusion+bead+.40*terrace)
                +vec3(1.28,.95,.60)*packed;
    c*=exp(-wet*pigment);
    // Older, dilute deposits survive below the present waterline.
    float old=edge+.081+.052*(cloud(s*7.+9.)-.52);
    c*=exp(-vec3(.36,.26,.15)*(inside(-old)*(.10+.11*flow)+(.11+.47*smoothstep(.29,.63,flow+.24*(.5-tooth)))*exp(-abs(old)*250.)));
    float page=w.x+.608+.071*w.y+deckle(w);
    vec3 table=vec3(.157,.168,.157)*(.66+.28*smoothstep(-.02,-.003,-page));
    c=mix(table,c,inside(-page));
    fragColor=vec4(c,1.);
}
