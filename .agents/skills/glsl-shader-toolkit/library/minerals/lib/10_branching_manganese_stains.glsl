#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-minerals-lib-10-branching-manganese-stains
// Branching manganese stains
precision highp float;
precision highp int;
uniform vec2 uResolution;
out vec4 fragColor;

float hash2(vec2 cell) {
    uvec2 v = uvec2(ivec2(floor(cell)));
    uint n = (v.x * 1597334677u) ^ (v.y * 3812015801u);
    n = (n ^ (n >> 16u)) * 2246822519u;
    return float(n ^ (n >> 13u)) / 4294967296.;
}

float noise2(vec2 p) {
    vec2 cell = floor(p), f = fract(p);
    f = f*f*(3.-2.*f);
    return mix(mix(hash2(cell),hash2(cell+vec2(1,0)),f.x),
               mix(hash2(cell+vec2(0,1)),hash2(cell+1.),f.x), f.y);
}

float cloud(vec2 p) {
    return .52*noise2(p)+.27*noise2(p*2.13+5.)+.14*noise2(p*4.37-9.)+.07*noise2(p*9.17);
}

mat2 rot(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }

float segment(vec2 p, vec2 a, vec2 b) {
    vec2 ab=b-a;
    return length(p-a-ab*clamp(dot(p-a,ab)/dot(ab,ab),0.,1.));
}

float cover(float distanceToEdge) {
    float aa=max(fwidth(distanceToEdge)*.65,.0001);
    return 1.-smoothstep(-aa,aa,distanceToEdge);
}

vec2 frame() {
    return (2.*gl_FragCoord.xy-uResolution.xy)/min(uResolution.y,uResolution.x*.9);
}

// The growth front splits into a wandering leader and shorter lateral deposits.
// A stack traverses only subtrees whose geometric reach can include this pixel.
struct Front{vec2 pos;vec2 axis;float len;float width;float seed;int depth;};
float deposit(vec2 p,vec2 base,float angle,float scale,float seed){
    Front stack[20];int count=1;
    stack[0]=Front(base,vec2(cos(angle),sin(angle)),.23*scale,.014*scale,seed,0);
    float best=3.;
    for(int it=0;it<760;it++){
        if(count<=0)break;
        Front f=stack[--count];
        if(distance(p,f.pos)>f.len*4.90+.012)continue;
        vec2 perp=vec2(-f.axis.y,f.axis.x);
        float n=hash2(vec2(f.seed,12)),r=hash2(vec2(f.seed,27)),z=hash2(vec2(f.seed,8));
        vec2 elbow=f.pos+f.len*(f.axis*(.36+.18*z)+perp*(n-.5)*.32);
        vec2 tip=f.pos+f.len*(f.axis+perp*(r-.5)*.55);
        float d=min(segment(p,f.pos,elbow)-f.width,segment(p,elbow,tip)-f.width*.79);
        best=min(best,d);
        if(f.depth>=10 || f.len<.0045)continue;
        float side=r>.5?1.:-1.;
        stack[count++]=Front(elbow,rot(side*(.53+.64*n))*f.axis,f.len*(.54+.16*r),f.width*.61,f.seed*2.+3.,f.depth+1);
        stack[count++]=Front(tip,rot((z-.49)*1.10)*f.axis,f.len*(.67+.10*r),f.width*.77,f.seed*2.+4.,f.depth+1);
        if(f.depth<4 && n>.31)
            stack[count++]=Front(mix(elbow,tip,.62),rot(-side*(.53+.41*z))*f.axis,f.len*(.42+.18*r),f.width*.57,f.seed*3.+6.,f.depth+1);
    }
    return best;
}
float outline(vec2 q){
    float d=max(abs(q.y)-.82,max(abs(q.x)-1.26,
          max(dot(q,normalize(vec2(.68,1.)))-1.03,dot(q,normalize(vec2(-.78,-1.)))-1.13)));
    return d+.045*(cloud(q*8.)-.5)+.015*(noise2(q*62.)-.5);
}
float fracture(vec2 q){
    return q.y+.12+.19*q.x+.108*sin(q.x*3.2)+.027*(cloud(q*18.)-.5);
}
float relief(vec2 q){
    float grain=cloud(q*29.);
    return .012*grain+.012*cloud(q*vec2(4.,31.))-
           .006*exp(-abs(fracture(q))*210.)-.004*smoothstep(.78,.92,noise2(q*111.));
}
void main(){
    vec2 p=frame(),q=rot(-.27)*(p-vec2(-.07,.035));q.y/=.88;
    float top=outline(q),thick=.145+.025*sin(q.x*7.);
    vec2 lower=q+vec2(.020,thick);
    float bottom=outline(lower), shadow=outline(q+vec2(.036,thick+.077));
    vec3 bg=vec3(.158,.157,.143)*(.94+.10*cloud(p*8.));
    bg*=.55+.45*smoothstep(-.09,.09,shadow);
    float fraction=clamp(top/(abs(top)+abs(bottom)+.001),0.,1.);
    float bed=cloud(vec2(q.x*5.3,fraction*15.+.65*sin(q.x*11.)));
    vec3 side=mix(vec3(.39,.32,.22),vec3(.67,.58,.43),bed);
    side*=.82+.15*noise2(q*190.);
    vec3 color=mix(bg,side,cover(bottom));
    if(top<.006){
        vec2 w=q+.018*vec2(cloud(q*35.)-.5,cloud(q*24.+81.)-.5);
        float oxide=4.;
        for(int i=0;i<12;i++){
            float k=float(i),x=-1.23+.216*k+.06*sin(5.2*k),y=-.12-.19*x-.108*sin(3.2*x);
            float spread=(i==6?1.13:.34+.55*hash2(vec2(11.,k)));
            float direct=(i%4==0 || i==7?-1.:1.)*(.49+1.77*hash2(vec2(k,52.)));
            oxide=min(oxide,deposit(w,vec2(x,y),direct,spread,11.+33.*k));
        }
        float f=fracture(q);
        // Oxide also precipitates intermittently in the feeding joint, with
        // smaller fans distributed between the main dendritic colonies.
        float joint=abs(f+.006*(noise2(q*68.)-.5))-.0023-.003*cloud(q*28.);
        oxide=min(oxide,joint+.008*smoothstep(.43,.66,cloud(q*5.)));
        float ix=floor((q.x+1.6)*10.),bx=ix*.1-1.55;
        for(int j=-1;j<=1;j++){
            float xx=bx+float(j)*.10,by=-.12-.19*xx-.108*sin(3.2*xx);
            float key=ix+float(j)+42.;
            oxide=min(oxide,deposit(w,vec2(xx,by),.70+4.75*hash2(vec2(key,6.)),.15+.17*hash2(vec2(9.,key)),key+115.));
        }
        float sand=cloud(q*4.+.81*cloud(q*11.));
        float ochre=exp(-3.6*abs(f+.10))*cloud(q*9.);
        vec3 rock=mix(vec3(.74,.675,.55),vec3(.92,.88,.76),sand);
        rock=mix(rock,vec3(.69,.48,.26),.32*ochre);
        float eps=.002,base=relief(q);
        vec2 slope=vec2(relief(q+vec2(eps,0))-base,relief(q+vec2(0,eps))-base)/eps;
        rock*=.97+.12*dot(normalize(vec3(-slope,1)),normalize(vec3(-.8,.67,.39)));
        rock-=vec3(.19,.15,.095)*exp(-abs(f)*162.);
        float grains=noise2(q*230.);
        oxide+=(grains-.48)*.006+.005*(cloud(q*69.)-.5);
        vec3 stain=mix(vec3(.098,.087,.072),vec3(.29,.204,.13),smoothstep(.38,.80,sand)*.55);
        rock=mix(rock,vec3(.45,.30,.16),.29*exp(-abs(oxide)*100.));
        rock=mix(rock,stain,cover(oxide)*(.85+.14*grains));
        color=mix(color,rock,cover(top));
    }
    fragColor=vec4(color,1);
}
