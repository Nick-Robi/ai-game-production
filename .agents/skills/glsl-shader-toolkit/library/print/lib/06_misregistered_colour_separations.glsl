#version 300 es
// Misregistered colour separations
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-print-lib-06-misregistered-colour-separations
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

vec3 board(vec2 p) {
    vec2 g=rotate(-.07)*p;
    float grain=cloud(g*vec2(3.5,45.));
    float annual=.5+.5*sin(g.y*215.+12.*grain);
    return mix(vec3(.234,.179,.135),vec3(.374,.287,.212),.66*grain+.34*annual)
           +.03*(noise2(g*vec2(30.,640.))-.5);
}

float square(float x){return x*x;}
// A three-pass botanical proof. The pulp, juice vesicles, rind and leaf have
// independent plate densities and screen angles. Registration translates every plate.
float dotScreen(vec2 p,float angle,float coverage){
    vec2 grid=rotate(angle)*p*114.;
    float radius=length(fract(grid)-.5);
    return 1.-smoothstep(-.056,.056,radius-sqrt(max(coverage,.001))*.643);
}
float impression(vec2 p,int plate){
    vec2 q=rotate(.18)*(p-vec2(-.105,.012))/vec2(1.02,.96);
    float r=length(q), a=atan(q.y,q.x+1e-7);
    float irregular=.008*sin(3.*a)+.004*sin(7.*a)+.0023*(noise2(q*192.)-.5);
    r+=irregular;
    float outer=inside(r-.307), flesh=inside(r-.276);
    float spoke=a*1.752+.091*sin(3.*a)+.035*sin(r*18.+4.*a)+.03*noise2(q*136.);
    float segment=abs(fract(spoke+.5)-.5)*r;
    float membrane=smoothstep(.0013,.0087,segment)*smoothstep(.016,.028,r);
    vec2 polar=vec2(r*159.,a*max(r,.035)*194.);
    float cells=noise2(vec2(r*126.,sin(a)*155.+cos(a)*79.));
    float juice=.43*cells+.33*noise2(polar*vec2(.53,1.5))+.24*cloud(q*34.);
    vec2 pulp=vec2(r*93.,a*max(.04,r)*177.);
    pulp.y+=2.4*noise2(q*41.);
    float sac=length((fract(pulp)-.5)*vec2(.78,1.24));
    float shine=exp(-square((sac-.34)/.086));
    juice=clamp(juice-.38*shine+.09*cos(13.*a),0.,1.);
    float rind=outer*(1.-inside(r-.291));
    float density;
    if(plate==0) density=.96*outer*(.25+.75*max(rind,membrane*flesh));
    else if(plate==1) density=rind*.61+flesh*membrane*(.12+.98*juice+.19*cos(4.*a+8.*r));
    else density=.28*rind+.29*flesh*membrane*smoothstep(.36,.78,juice)*(.5+.5*cos(2.*a));
    // Two leaves share a stem but have different vein spacing and inclination.
    for(int j=0;j<2;j++){
        vec2 l=rotate(j==0?-.67:.17)*(p-(j==0?vec2(.224,.194):vec2(.282,-.035)));
        float t=l.x/(j==0?.354:.284)+.5;
        float width=sin(3.14159*clamp(t,0.,1.))*(j==0?.078:.061);
        float mid=.023*sin(3.14*t);
        float d=max(abs(l.y-mid)-width,max(-t,t-1.)*.3);
        float vein=abs(fract(t*12.-abs(l.y-mid)*13.1)-.5);
        float relief=smoothstep(.018,.15,vein)*smoothstep(.0009,.0038,abs(l.y-mid));
        float leaf=(plate==2?.80:plate==0?.83:.14)*(.33+.66*relief)*(.85+.16*(l.y>mid?1.:0.));
        density=max(density,inside(d)*leaf);
    }
    float target=length(abs(p)-vec2(.487,.329));
    vec2 k=abs(abs(p)-vec2(.487,.329));
    float marks=inside(min(abs(target-.011)-.0009,min(max(k.x-.00085,k.y-.018),max(k.y-.00085,k.x-.018))));
    float transfer=.84+.15*noise2(p*269.)-.17*smoothstep(.53,.77,pulpHeight(p));
    return max(marks,mix(clamp(density,0.,1.),dotScreen(p,float(plate)*.54+.12,density),.66)*step(.002,density))*transfer;
}
void main(){
    vec2 w=coord(),p=rotate(.083)*(w+vec2(.012,.01));
    float edge=max(abs(p.x)-.562,abs(p.y)-.383)+.002*(noise2(p*207.)-.5);
    vec3 base=board(w)*(.52+.48*smoothstep(-.002,.024,edge));
    vec3 c=stock(p,vec3(.94,.91,.80),.48);
    float shift=1.-clamp(uOpen,-1.,1.);
    c*=exp(-impression(p-shift*vec2(-.009,.003),0)*vec3(.065,.32,2.30));
    c*=exp(-impression(p-shift*vec2(.008,-.004),1)*vec3(.13,2.5,1.49));
    c*=exp(-impression(p-shift*vec2(.003,.005),2)*vec3(2.74,.77,.67));
    fragColor=vec4(mix(base,c,inside(edge)),1.);
}
