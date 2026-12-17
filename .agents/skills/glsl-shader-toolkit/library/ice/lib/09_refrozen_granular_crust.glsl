#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-ice-lib-09-refrozen-granular-crust
// Melt–freeze crust | fractured edge of a thin glaze on a granular snow bank.
// uResolution: viewport in pixels. No optional uniforms.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;

const float PI=3.14159265;
const float TAU=6.28318531;
float sat(float x){return clamp(x,0.,1.);}
float hash(vec2 p){
    vec3 q=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
float noise2(vec2 p){
    vec2 i=floor(p),f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float fbm(vec2 p){
    mat2 turn=mat2(.8,.6,-.6,.8);
    return .55*noise2(p)+.27*noise2(turn*p*2.13+5.)
         +.13*noise2(p*4.57-9.)+.05*noise2(turn*p*9.12);
}
float gauss(float x){return exp(-x*x);}
float pixel(){return 2./min(uResolution.x,uResolution.y);}
vec2 viewport(){return (2.*gl_FragCoord.xy-uResolution)*(.5*pixel());}

// The exposed edge is the intersection of an irregular footprint and a sloped
// ice slab. Lowering the ray past it reveals the separate powder surface.
float lip(vec2 p){
    float line=-.20+.28*p.x+.12*sin(3.8*p.x)+.073*sin(8.*p.x+1.);
    line+=.15*(fbm(p*6.1)-.5)+.09*(noise2(p*22.)-.5);
    return p.y-line;
}
vec3 beads(vec2 p){
    // Random radii and two packings let smaller grains nest between large ones.
    vec2 cell=floor(p),local=fract(p); float h=0.,grain=0.,rbest=0.;
    for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){
        vec2 k=vec2(x,y),id=k+cell;
        float r=.31+.43*hash(id+4.);
        vec2 off=k+.13+.74*vec2(hash(id+13.),hash(id+31.))-local;
        float cap=sqrt(max(0.,r*r-dot(off,off)));
        if(cap>h){h=cap;grain=hash(id+57.);rbest=r;}
    }
    return vec3(h,grain,rbest);
}
float topHeight(vec2 q){return .10+.064*fbm(q*2.4)+.015*noise2(q*14.);}
float powder(vec2 q){return -.027+.088*fbm(q*2.3)+.016*noise2(q*19.);}
float profile(vec2 p){
    float e=lip(p),snow=powder(p);
    float face=topHeight(p)-.46*sat(-e/.071);
    // Loose powder climbs partway up the broken edge, leaving a blue seam.
    return max(snow+.029*exp(-abs(e+.08)*7.)*noise2(p*9.),face);
}
vec3 shade(vec2 screen){
    vec2 uv=screen*1.10;
    vec2 drift=vec2(.16,1.37);
    float high=.42,low=high;
    for(int i=0;i<48;i++){
        low=high-.017;
        if(low<=profile(uv-low*drift))break;
        high=low;
    }
    for(int i=0;i<5;i++){
        float mid=(high+low)*.5;
        if(mid>profile(uv-mid*drift))high=mid;else low=mid;
    }
    float h=(high+low)*.5;
    vec2 p=uv-h*drift;
    float edge=lip(p),top=topHeight(p);
    float rough=fbm(mat2(.83,.56,-.56,.83)*p*11.);
    vec2 grainUV=p*13.5+.26*vec2(noise2(p*31.),noise2(p*32.+3.));
    vec3 grain=beads(grainUV),small=beads(grainUV*1.93+13.);
    float dome=max(.93*grain.x,.62*small.x);
    float glass=smoothstep(.29,.68,rough+.13*grain.y);
    float cap=smoothstep(top-.034,top-.004,h);
    float side=smoothstep(-.085,-.055,edge)*(1.-cap);
    float dust=beads(p*66.+grain.y*.09).x;
    float relief=(.015+.020*glass)*dome*cap+.0011*dust*(1.-side);
    // Actual world tangent vectors include the parallax at the ledge.
    vec3 pos=vec3(p,h+relief);
    vec3 n=normalize(cross(dFdx(pos),dFdy(pos)));
    vec3 sun=normalize(vec3(-.65,-.30,.57));
    float diffuse=max(dot(n,sun),0.);
    vec3 snow=mix(vec3(.75,.85,.91),vec3(.96,.97,.94),rough);
    vec3 rind=mix(vec3(.54,.71,.76),vec3(.94,.97,.97),.27*rough+.49*dome+.24*grain.y);
    vec3 band=mix(vec3(.22,.46,.55),vec3(.54,.73,.77),rough+.19*dust);
    vec2 fracture=vec2(p.x+.15*p.y,h*1.45);
    float trapped=fbm(fracture*69.);
    band=mix(band,vec3(.72,.85,.89),.50*trapped);
    band+=.14*smoothstep(.55,.74,trapped)+.08*gauss((h-top+.048+.008*noise2(p*34.))/.009);
    vec3 c=mix(snow,rind,cap); c=mix(c,band,side);
    float pocket=exp(-abs(edge+.091)*17.)*(1.-cap);
    c*=.66+.45*diffuse-.23*pocket;
    vec3 eye=normalize(vec3(-drift,1.));
    c+=(.14+.53*glass)*cap*pow(max(dot(n,normalize(sun+eye)),0.),25.);
    c+=.09*smoothstep(.64,.76,dust)*diffuse;
    return c;
}
void main(){
    vec2 p=viewport(), offset=pixel()*vec2(.24,.17);
    fragColor=vec4(.5*(shade(p-offset)+shade(p+offset)),1.);
}
