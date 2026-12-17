#version 300 es
// Watercolor backrun bloom
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-print-lib-08-watercolor-backrun-bloom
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

float finger(vec2 q,vec2 a,vec2 b,float root,float tip){
    vec2 dir=b-a;
    float u=clamp(dot(q-a,dir)/dot(dir,dir),0.,1.);
    return length(q-a-u*dir)-mix(root,tip,u);
}
float boundary(vec2 q){
    float field=10.;
    // Seven unequal wet lobes coalesce, then split at the drying front.
    for(int j=0;j<7;j++){
        float v=float(j);
        vec2 c=vec2(-.37+.104*v,-.15+.14*sin(.81*v-.72));
        vec2 z=q-c;
        vec2 e=vec2(.122+.051*hashCell(ivec2(j,4)),.14+.084*hashCell(ivec2(j,8)));
        field=min(field,(length(z/e)-1.)*min(e.x,e.y));
        for(int k=0;k<10;k++){
            float a=float(k)*.6283+.19*v;
            vec2 n=vec2(cos(a),sin(a)),t=vec2(-n.y,n.x);
            float rl=hashCell(ivec2(j,k));
            vec2 base=c+n*e*.95, fork=base+n*(.032+.025*rl)+.024*t*(rl-.5);
            field=min(field,finger(q,base,fork,.036,.014));
            field=min(field,finger(q,fork,fork+n*.026+t*.018,.014,.002));
            field=min(field,finger(q,fork,fork+n*.038-t*.012,.014,.003));
        }
    }
    return field;
}
void main(){
    vec2 p=coord(),q=rotate(-.33)*(p-vec2(-.025,.012));
    float tooth=pulpHeight(p),m=cloud(q*6.);
    vec2 warped=q+.13*vec2(cloud(q*9.+4.)-.5,cloud(q*11.+8.)-.5);
    float d=boundary(warped)+.012*(cloud(p*89.)-.5)+.004*(tooth-.50);
    float flood=1.-smoothstep(-.038,.004,d);
    float bank=exp(-abs(d+.001)/(.003+.007*m));
    float stopping=exp(-abs(d+.023+.012*(cloud(p*36.)-.5))/.006);
    float capillary=exp(-abs(d+.010)/.019)*strands(p);
    float soft=cloud(q*11.+11.);
    vec3 dark=mix(vec3(.88,1.71,1.12),vec3(.49,1.37,1.55),smoothstep(.25,.69,m));
    float density=(.68+.88*m+.21*(1.-tooth))*(1.-.87*flood)
                  +(.58+.83*m)*bank+.28*stopping+.24*capillary+.38*flood*soft;
    vec3 c=stock(p,vec3(.96,.905,.82),1.)*exp(-dark*density);
    // Residual violet pools remain beneath the incoming warmer glaze.
    c*=exp(-vec3(.47,.32,.10)*smoothstep(.46,.68,soft)*(.24+.65*(1.-flood)));
    fragColor=vec4(c,1.);
}
