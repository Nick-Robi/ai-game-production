#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-14-rose-petals
// Oblique garden rose. Overlapping thin petal cups with turned margins. uResolution only.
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
mat2 turn(float a){ float c=cos(a),s=sin(a); return mat2(c,s,-s,c); }

struct Surface{float d;float height;float tip;float width;vec2 uv;};
Surface surface(vec2 p,float i){
    float seed=hash(vec2(i,5.)),a=i*2.40+.32*sin(1.65*i);
    float size=.85*exp(-.077*i)*(1.+.11*sin(1.84*i));
    float lift=.18*(1.-size/.85);
    vec2 q=turn(-a)*vec2(p.x+.30*lift,(p.y-lift)/.88)/size;
    // Broad petals narrow into a claw at the base. A variable curl folds
    // the free margin back and produces a visible underside on the lip.
    float x=q.y+.12*q.x*q.x*(.4+seed);
    float y=q.x+.10*sin(3.8*x+i)+.11*x*x;
    float breadth=.68+.17*clamp(y,-.4,1.)+.06*cos(3.*i);
    vec2 e=vec2(x/breadth,(y-.40)/(.57+.035*sin(2.*i)));
    float angle=atan(e.y,e.x+.00001);
    float cusp=.055*exp(-4.*abs(e.x-.28*sin(i)))*smoothstep(.36,.9,e.y);
    float contour=length(e)-1.-cusp+.059*cos(3.*angle+i)+.025*sin(5.*angle+1.7*i);
    float tip=smoothstep(-.12,.84,e.y);
    float width=.06+.13*smoothstep(-.57,.91,sin(angle+.75*i));
    float v=-contour/width;
    float roll=exp(-2.2*(v-.65)*(v-.65))*tip;
    float z=size*(.13*y+.19*x*x-.095*cos(3.*x+i)*y+.040*roll);
    return Surface(contour,z,tip,width,e);
}
void main(){
    vec2 p=screen()-vec2(.01,-.045);
    vec3 col=mix(vec3(.083,.125,.107),vec3(.254,.265,.174),.66*fbm(p*2.)+.12);
    for(int j=0;j<34;j++){
        float i=float(j),seed=hash(vec2(i,5.));
        Surface s=surface(p,i);
        // Symmetric samples avoid the paired-pixel steps of quad derivatives
        // along the tightly recurved edges of the inner petals.
        float dx=max(pixel()*.62,.0008);
        vec2 offset=vec2(dx,0.);
        vec2 gradient=vec2(surface(p+offset,i).height-surface(p-offset,i).height,
                           surface(p+offset.yx,i).height-surface(p-offset.yx,i).height);
        vec3 n=normalize(vec3(-gradient,2.*dx));
        float aa=clamp(.70*fwidth(s.d),.0001,.14);
        float illuminated=max(dot(n,normalize(vec3(-.60,.66,.44))),0.);
        float under=exp(-11.*abs(s.d+s.width*1.48))*s.tip;
        float lobe=.45+.46*sat(.62*s.uv.y+.43);
        float velvet=.48+.51*illuminated;
        float branching=s.uv.x/(.92+.22*clamp(s.uv.y,-1.,1.));
        float veins=fbm(vec2(39.*branching,5.*s.uv.y)+i);
        vec3 pigment=mix(vec3(.43,.030,.084),vec3(.98,.42,.44),
                     sat(.13+.43*lobe+.21*seed+.17*veins+.13*illuminated));
        vec3 flesh=pigment*velvet*(.76+.26*lobe-.28*under);
        float rolled=exp(-13.*abs(s.d+s.width*.61))*s.tip;
        flesh+=vec3(.19,.12,.095)*rolled*(.45+.55*illuminated);
        flesh+=vec3(.085,.055,.052)*pow(1.-max(n.z,0.),2.);
        // A narrow contact shadow follows the next petal's silhouette.
        float foot=s.d+.019-.027*s.uv.x+.015*s.uv.y;
        float shadow=exp(-max(0.,foot)*15.)*(.37+.22*seed);
        col*=1.-shadow*(1.-smoothstep(0.,.24,s.d));
        col=mix(col,flesh,1.-smoothstep(-aa,aa,s.d));
    }
    fragColor=vec4(col,1);
}
