#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-07-hard-water-rings
// Hard tap-water residues on midnight-blue glaze, from a pinned rim to inner crystal rafts.
// WebGL2 fullscreen pass. Set uResolution to drawing-buffer pixels.
precision highp float;
precision highp int;
uniform vec2 uResolution;
out vec4 fragColor;

float hash(vec2 p) {
    uvec2 cell=uvec2(ivec2(floor(p)));
    uint h=(cell.x+731u)*15485863u ^ (cell.y+1871u)*32452843u;
    h=(h^(h>>13u))*49979687u;
    h=(h^(h>>16u))*67867967u;
    return float((h^(h>>11u))>>8u)/16777216.;
}

float noise(vec2 p) {
    vec2 i=floor(p), f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}

mat2 rotate(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }

float fbm(vec2 p) {
    mat2 m=mat2(1.73,1.12,-1.12,1.73);
    vec2 a=m*p+11., b=m*a+7.;
    return .53*noise(p)+.265*noise(a)+.135*noise(b)+.07*noise(m*b);
}

float pixel() { return 2./max(1.,min(uResolution.x,uResolution.y)); }

float sq(float x) { return x*x; }

float gauss(float x) { return exp(-sq(x)); }

vec3 heightNormal(float height) {
    return normalize(vec3(-dFdx(height),-dFdy(height),pixel()));
}

vec3 studio(vec3 n,float rough) {
    vec3 r=reflect(vec3(0.,0.,-1.),n);
    float strip=gauss((r.x+.48*r.y+.32)/(.08+.42*rough));
    float window=smoothstep(-.18-rough,.05+rough,r.y+.43*r.x);
    float warm=gauss((r.y+.2*r.x+.40)/(.12+.26*rough));
    return vec3(.14,.17,.21)+window*vec3(.52,.58,.64)+strip*vec3(.85,.91,.97)+warm*vec3(.57,.37,.19);
}

float stain(vec2 q,float key) {
    float r=length(q);
    float aa=max(length(fwidth(q)),.001);
    if(r>1.19) return 0.;
    float a=atan(q.y,q.x+.00001);
    float coarse=fbm(q*4.+key), fine=noise(q*143.+key);
    float d=r-1.+.12*(coarse-.5)+.019*cos(3.*a+key);
    float settled=.5+.5*cos(a-2.17+key);
    float width=.019+.058*settled;
    float border=gauss(d/(width+aa*.4))*(.40+.53*settled);
    float terrace=0.;
    for(int i=1;i<=4;i++){
        float k=float(i);
        float distance=d+k*(.046+.012*sin(a*2.+key))+.019*(coarse-.5)*k;
        float patchiness=smoothstep(.34+.033*k,.64,coarse+.12*sin(a+2.*k));
        terrace+=gauss(distance/(.006+.39*aa))*patchiness*.35;
    }
    // Discrete precipitates concentrate against the inner edge; the center retains a veil.
    float inner=1.-smoothstep(-.04,.0,d);
    float crystals=smoothstep(.56,.85,noise(rotate(.58)*q*87.+key)+.18*(coarse-.5));
    crystals*=smoothstep(.21,.71,fine)*(.34+.66*coarse);
    float rafts=crystals*inner*(.14+.41*gauss((r-.83)/.22))*(.5+.5*fine);
    return clamp((border+terrace)*(.65+.36*fine)+rafts+.056*inner,0.,1.);
}
vec3 study(vec2 p) {
    vec2 q=rotate(.18)*p;
    float curve=length((q-vec2(-1.51,1.23))*vec2(.78,1.));
    float glaze=.079*gauss((curve-2.29)/.12);
    vec3 n=heightNormal(glaze+.0015*fbm(q*26.));
    float reflection=gauss((q.x+.36*q.y+.57)/.42);
    vec3 col=vec3(.043,.115,.165)+vec3(.069,.104,.127)*reflection+.055*studio(n,.28);
    col+=.014*(noise(q*280.)-.5);
    float film=0.;
    // A splash comprises a main stain, two neighbouring drops, and directionally scattered satellites.
    film=max(film,stain((rotate(-.13)*(q-vec2(-.33,.07)))/vec2(.58,.53),2.));
    film=max(film,.86*stain((q-vec2(.63,-.27))/vec2(.32,.30),7.));
    film=max(film,.75*stain((q-vec2(-.95,.68))/vec2(.31,.28),4.));
    for(int i=0;i<15;i++){
        vec2 id=vec2(float(i),6.);
        float lane=hash(id),size=.028+.139*sq(hash(id+8.));
        vec2 center=vec2(-1.43+lane*2.95,.64-.59*lane+.46*(hash(id+4.)-.5));
        film=max(film,stain((q-center)/vec2(size,size*.89),float(i)+11.)*.80);
    }
    vec3 deposit=mix(vec3(.70,.71,.668),vec3(.95,.92,.79),fbm(q*82.));
    return mix(col,deposit,film);
}

void main() {
    vec2 position=(2.0*gl_FragCoord.xy-uResolution)/max(1.0,min(uResolution.x,uResolution.y));
    fragColor=vec4(clamp(study(position),0.0,1.0),1.0);
}
