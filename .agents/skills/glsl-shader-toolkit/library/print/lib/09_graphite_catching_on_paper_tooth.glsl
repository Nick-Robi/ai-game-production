#version 300 es
// Graphite catching on paper tooth
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-print-lib-09-graphite-catching-on-paper-tooth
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
float pencilPass(vec2 q,float tilt,float spacing,float pressure,float seed){
    vec2 v=rotate(tilt)*q;
    float row=floor(v.y/spacing);
    float wobble=.24*sin(v.x*(9.+mod(row,13.))+.54*row)+.21*noise2(vec2(v.x*22.,row+seed));
    float lane=abs(fract(v.y/spacing+wobble)-.5);
    float load=noise2(vec2(v.x*9.,row+seed));
    return (1.-smoothstep(.08,.45,lane))*(.28+.72*load)*pressure;
}
vec3 pencil(vec2 p,vec3 c){
    vec2 q=rotate(.52)*(p-vec2(.10,-.23));
    float t=q.x;
    float width=.033*clamp(t/.136,0.,1.);
    float d=max(abs(q.y)-width,-t);
    float shadow=max(abs(q.y+.014)-width,-t+.008);
    c*=.57+.43*smoothstep(-.004,.021,shadow);
    float angle=asin(clamp(q.y/max(width,.0001),-.998,.998));
    float facet=floor((angle+.27)/1.0472)*1.0472+.25;
    float wood=cloud(q*vec2(20.,495.));
    float lead=step(t,.031+.003*sin(angle*5.));
    float shaved=.132+.010*cos(3.*angle+.7);
    vec3 tip=mix(vec3(.64,.43,.264)+.19*wood,vec3(.155,.162,.17)+.07*cos(angle-.55),lead);
    vec3 paint=vec3(.12,.235,.235)*(.83+.37*cos(facet-.63))+.026*wood;
    float gloss=exp(-square((angle-.49)/.089));
    paint+=.13*gloss;
    vec3 mat=mix(tip*(.77+.24*cos(angle-.63)),paint,step(shaved,t));
    return mix(c,mat,inside(d));
}
void main(){
    vec2 w=coord(),q=rotate(-.20)*(w-vec2(-.135,.035));
    float height=q.y;
    float width=.237-.098*smoothstep(-.095,.164,height);
    vec2 form=vec2((q.x-.018*sin(13.*height))/width,(height+.012)/.302);
    float d=length(form)-1.;
    float tooth=pulpHeight(w);
    float z=sqrt(max(0.,1.-dot(form,form)));
    vec3 normal=normalize(vec3(form,z)+vec3(.043*sin(q.y*36.),.035*cos(q.x*24.),.024));
    float illumination=dot(normal,normalize(vec3(-.75,.59,.61)));
    float tone=clamp(.64-.64*illumination+.075*cloud(q*25.),.04,1.);
    vec2 warped=q+vec2(.017*sin(q.y*13.)+.007*cloud(q*19.),.051*form.x*form.x+.012*sin(q.x*13.));
    float marks=pencilPass(warped,-.69,.008,tone,7.)
               +pencilPass(warped,.92,.007,smoothstep(.35,.85,tone)*.93,19.)
               +pencilPass(warped,-.22,.004,smoothstep(.56,1.,tone),71.);
    float pickup=smoothstep(.26-.16*tone,.67-.13*tone,tooth+.095*marks);
    float graphite=1.-exp(-(tone*.74+marks*2.6)*pickup);
    float outline=exp(-abs(d+.002*noise2(q*212.))*(47.+47.*tooth))*(.40+.45*tooth);
    float stalkX=q.x-.006-.48*(height-.278)-1.5*square(height-.278);
    float stalk=max(abs(stalkX)-(.006+.004*noise2(q*93.)),abs(height-.309)-.049);
    float shade=exp(-square((q.y+.31+.070*q.x)/.029)-square((q.x-.13)/.245));
    float deposit=max(inside(d)*graphite,max(outline,inside(stalk)*(.28+.48*tooth+.23*smoothstep(-.006,.004,stalkX))));
    deposit=max(deposit,shade*(.19+.66*pencilPass(q,.19,.005,1.,43.))*tooth);
    vec3 c=stock(w,vec3(.935,.91,.847),.86);
    c=mix(c,vec3(.123,.128,.129)+.063*tooth,deposit);
    fragColor=vec4(pencil(w,c),1.);
}
