#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-09-packed-pomegranate-arils
// Broken pomegranate section, projected cut face and rind. uResolution only.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;

float pixel(){ return 2.0 / min(uResolution.x, uResolution.y); }
vec2 screen(){ return (gl_FragCoord.xy - 0.5*uResolution)*pixel(); }
float sat(float x){ return clamp(x,0.0,1.0); }
float hash(vec2 p){
    vec3 q=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
float noise2(vec2 p){
    vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float fbm(vec2 p){
    return .56*noise2(p)+.28*noise2(p*2.07+11.)+.16*noise2(p*4.13-5.);
}
float cover(float d){
    float aa=max(.00001,min(fwidth(d),.2))*.65;
    return 1.-smoothstep(-aa,aa,d);
}
mat2 turn(float a){ float c=cos(a),s=sin(a); return mat2(c,s,-s,c); }

const vec2 chambers[6]=vec2[6](vec2(-.49,.33),vec2(.12,.57),vec2(.47,.14),
    vec2(.37,-.41),vec2(-.32,-.45),vec2(-.12,.02));
float boundary(vec2 q){
    float a=atan(q.y,q.x+.00001);
    return length(q)-(.853+.024*cos(5.*a+.5)+.013*sin(3.*a));
}
// Smooth max preserves the rounded shoulders where two compressed sacs meet.
float smoothMax(float a,float b,float k){
    float h=max(k-abs(a-b),0.)/k; return max(a,b)+.25*k*h*h;
}
vec3 looseSeed(vec3 table,vec2 p,vec2 center,float angle,float size,float seed){
    vec2 q=turn(angle)*(p-center)/size;
    vec2 e=vec2(q.x/(.79+.16*clamp(q.y,-1.,1.)),q.y);
    float d=.55*dot(e,e)+.45*dot(e*e,e*e);
    vec2 sh=q-vec2(.24,-.44);
    table*=1.-.47*exp(-1.5*dot(sh,sh));
    float z=sqrt(max(.001,1.-d));
    vec3 n=normalize(vec3(turn(-angle)*e,z));
    vec3 l=normalize(vec3(-.53,.60,.60));
    vec3 flesh=mix(vec3(.40,.012,.055),vec3(.82,.062,.125),.33+.49*fbm(e*4.+seed));
    flesh*=.42+.61*max(dot(n,l),0.);
    flesh+=vec3(.30,.059,.073)*pow(1.-z,1.5)+vec3(.17,.065,.042)*exp(-6.*dot(e-.14,e-.14));
    flesh+=vec3(.77,.66,.61)*pow(max(dot(n,normalize(l+vec3(0,0,1))),0.),65.);
    return mix(table,flesh,cover(d-1.));
}
void main(){
    vec2 p=screen(), q=turn(-.19)*(p-vec2(-.025,.105)); q.y/=.81;
    vec3 table=mix(vec3(.112,.086,.091),vec3(.27,.203,.197),.58+.28*fbm(p*4.)-.13*dot(p,p));
    vec2 shadow=(p-vec2(.08,-.20))*vec2(1.1,1.65);
    table*=1.-.51*exp(-2.8*dot(shadow,shadow));
    float side=boundary(q+vec2(.014,.20)), face=boundary(q);
    float mottled=fbm(q*19.);
    vec3 rind=mix(vec3(.31,.034,.043),vec3(.80,.16,.107),mottled);
    rind*=.42+.55*sat(1.-5.*abs(face))+.13*(1.-sat(q.x+.45));
    rind+=vec3(.09,.045,.031)*pow(sat(1.-abs(face-.052)*11.),4.);
    vec3 col=mix(table,rind,cover(min(side,face)));
    vec2 warp=q+vec2(.10*sin(4.*q.y)+.04*sin(9.*q.x+2.*q.y),.10*cos(4.*q.x-3.*q.y));
    float first=3.,second=3.;
    for(int k=0;k<6;k++){
        float ds=length(warp-chambers[k])+.035*sin(float(k)*3.);
        second=min(second,max(ds,first)); first=min(first,ds);
    }
    float tissue=.5*(second-first)-.010+.018*(fbm(q*20.)-.5);
    float inner=-face-.055-.031*noise2(q*8.);
    float cavity=min(tissue,inner);
    float sponge=fbm(q*78.);
    vec3 pith=mix(vec3(.78,.55,.36),vec3(.98,.88,.68),sponge);
    pith*=1.-.25*exp(-200.*abs(cavity+.007));
    col=mix(col,pith,cover(face+.013));
    // Overlapping irregular, rounded polyhedral sacs. Their shoulders wrap
    // around neighbouring seeds and the pith occludes those below its lip.
    vec2 g=q*9.1+vec2(.25*sin(q.y*8.),.20*cos(q.x*7.));
    vec2 base=floor(g); float best=-8.,behind=-8.; vec3 jewel=vec3(.25,.01,.033);
    for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++){
        vec2 id=base+vec2(i,j);
        float a=hash(id),b=hash(id+27.);
        vec2 v=g-id-.5-(vec2(a,b)-.5)*.60;
        vec2 e=turn(5.*b)*v/vec2(.51+.15*a,.49+.20*b);
        float radius=smoothMax(abs(e.x)*.91,abs(e.y)*.90,.30);
        radius=smoothMax(radius,.78*abs(e.x)+.57*abs(e.y),.24);
        float z=.53*sqrt(max(0.,1.-radius*radius))+.12*a;
        float height=z-3.*max(radius-.97,0.);
        behind=max(behind,min(best,height));
        if(height>best){
            best=height;
            vec2 slopes=turn(-5.*b)*(e*(.42+.58*pow(abs(e),vec2(2.))));
            vec3 n=normalize(vec3(slopes,z+.08)), l=normalize(vec3(-.45,.66,.70));
            float wet=pow(max(0.,dot(n,normalize(l+vec3(0,0,1)))),82.);
            float rimLight=pow(1.-max(n.z,0.),2.);
            float pulp=fbm(e*vec2(4.,8.)+id);
            float innerSeed=exp(-8.*dot(e-vec2(.14,-.22),e-vec2(.14,-.22)));
            vec3 juice=mix(vec3(.43,.012,.055),vec3(.86,.064,.14),a);
            juice*=.47+.58*max(0.,dot(n,l));
            juice*=.82+.25*pulp;
            juice+=vec3(.36,.134,.095)*innerSeed*(.24+b);
            juice+=vec3(.24,.055,.052)*rimLight;
            juice+=vec3(.26,.026,.041)*pow(sat(radius),3.)*(.6-.32*n.y);
            jewel=juice+vec3(.83,.72,.67)*wet;
        }
    }
    // Darken the narrow contact where neighbouring curved shoulders meet.
    jewel*=.78+.22*smoothstep(.0,.115,best-behind);
    float lip=clamp(cavity*65.,-1.,1.);
    jewel*=.77+.23*smoothstep(.0,.052,cavity);
    col=mix(col,mix(vec3(.25,.027,.046),jewel,smoothstep(.01,.21,best)),
            smoothstep(-.17,.17,lip));
    col=looseSeed(col,p,vec2(.47,-.785),-.56,.065,7.);
    col=looseSeed(col,p,vec2(.63,-.736),.46,.078,11.);
    col=looseSeed(col,p,vec2(-.72,-.594),1.1,.051,3.);
    fragColor=vec4(col,1.);
}
