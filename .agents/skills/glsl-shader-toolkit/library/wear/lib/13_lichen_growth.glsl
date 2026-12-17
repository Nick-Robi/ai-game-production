#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-13-lichen-growth
// Map lichen on fractured rock. Yellow-green areoles grow over a black prothallus.
// uResolution in framebuffer pixels. Optional uTime in seconds; zero shows an intermediate stage.
precision highp float;
uniform vec2 uResolution;
uniform float uTime;
out vec4 fragColor;

float hash(vec2 v) {
    vec3 p=fract(v.xyx*vec3(.1031,.1030,.0973));
    p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}

vec2 hash2(vec2 p) {
    return vec2(hash(p),hash(p+vec2(52.4,17.8)));
}

float noise2(vec2 p) {
    vec2 i=floor(p), f=fract(p);
    f=f*f*(3.0-2.0*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.0),f.x),f.y);
}

float fbm(vec2 p) {
    mat2 octave=mat2(1.73,1.12,-1.12,1.73);
    float value=0.0, weight=.53;
    for(int i=0;i<4;i++){
        value+=weight*noise2(p); p=octave*p+vec2(9.4,17.1); weight*=.50;
    }
    return value;
}

float gauss(float v) { return exp(-v*v); }

mat2 rot(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }

float pixel() { return 2.0/min(uResolution.x,uResolution.y); }

vec2 screen() { return (gl_FragCoord.xy-.5*uResolution)*pixel(); }

float inside(float d) { return 1.0-smoothstep(-.65*pixel(),.65*pixel(),d); }

float bump(float h) {
    vec2 g=vec2(dFdx(h),dFdy(h))/pixel();
    return dot(normalize(vec3(-g,1)),normalize(vec3(-.52,.69,.74)));
}

vec4 finish(vec3 color) {
    return vec4(clamp(color,0.0,1.0),1.0);
}

vec3 mosaic(vec2 p) {
    vec2 cell=floor(p);
    float first=8.0,second=8.0,seed=0.0;
    for(int y=-1;y<=1;y++) for(int x=-1;x<=1;x++){
        vec2 id=cell+vec2(x,y);
        vec2 v=id+.12+.76*hash2(id)-p;
        float d=dot(v,v);
        if(d<first){second=first;first=d;seed=hash(id+6.7);}else second=min(second,d);
    }
    return vec3(sqrt(second)-sqrt(first),sqrt(first),seed);
}
float colonyEdge(vec2 p) {
    float a=length((p-vec2(-.19,.15))*vec2(1.15,.93))-.51;
    float b=length((p-vec2(.44,-.20))*vec2(1.16,1.73))-.42;
    float c=length((p-vec2(-.51,-.38))*vec2(1.27,1.61))-.29;
    float d=length((p-vec2(.67,.39))*vec2(1.5,1.03))-.18;
    return min(min(a,b),min(c,d))+.36*(fbm(p*4.5)-.51)+.051*(fbm(p*24.0)-.5);
}
void main() {
    vec2 p=screen();
    float rough=fbm(p*40.0), quartz=fbm(rot(.61)*p*vec2(14,49));
    float strat=fbm(p*vec2(7.0,17.0));
    float seam=abs(.60*p.x-p.y-.44+.18*(fbm(p*4.0)-.5));
    vec3 granite=mix(vec3(.223,.242,.231),vec3(.45,.415,.36),strat);
    granite+=vec3(.18,.17,.15)*smoothstep(.55,.77,quartz);
    granite*=.57+.49*bump(.020*strat+.009*rough+.004*quartz);
    granite*=1.0-.61*exp(-seam*111.0);
    granite+=vec3(.085,.083,.070)*gauss((seam-.019)/.012);
    float d=colonyEdge(p)-.037*(1.0-exp(-max(0.0,uTime)*.15));
    // Warping and local scale variation keep individual areoles irregular.
    vec2 substrate=p+.042*vec2(fbm(p*14.0),fbm(p*14.0+5.0));
    vec2 q=substrate*23.0+1.34*vec2(fbm(p*4.0+2.0),fbm(p*3.7-4.0));
    vec3 cell=mosaic(q);
    float taper=smoothstep(-.12,.025,d);
    float cut=.034+.095*taper+.072*cell.z+.074*(rough-.50);
    float gap=cell.x-cut;
    float margin=d+.014*cell.z+.012*taper*(1.0-cell.x);
    float thallus=inside(margin)*(smoothstep(-.018,.038,gap));
    float fruit=smoothstep(.71,.80,cell.z)*smoothstep(.13,.30,cell.x)*smoothstep(.032,.16,-d);
    float dome=(.002+.010*smoothstep(-.03,.38,gap))*(1.0-.55*cell.y)+.0024*rough;
    vec3 plate=mix(vec3(.54,.576,.299),vec3(.80,.795,.414),.22+.37*fbm(p*4.8)+.26*cell.z);
    plate*=.73+.36*bump(dome)+.08*rough;
    plate=mix(plate,vec3(.113,.116,.092)*(.65+.42*bump(dome)),fruit);
    vec3 basal=mix(vec3(.093,.096,.081),vec3(.222,.233,.176),rough);
    float perimeter=inside(d-.005-.008*quartz+.008*(rough-.5));
    vec3 col=mix(granite,basal,perimeter*(.76+.24*smoothstep(.0,.026,-d)));
    col=mix(col,plate,thallus);
    col*=.99-.09*min(1.0,length(p-vec2(-.33,.26))*.65);
    fragColor=finish(col);
}
