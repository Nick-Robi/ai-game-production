#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-01-directional-scuff-scratches
// Scoured satin steel, with raised plough lips and late cross-cuts on a pressed tray.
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

vec3 study(vec2 p) {
    vec2 q=rotate(-.32)*p;
    float formed=length((p-vec2(-1.35,.79))*vec2(.78,1.));
    float lip=.064*gauss((formed-2.04)/.072);
    float fiber=noise(q*vec2(7.,220.));
    float relief=lip+.0007*fiber;
    float bare=0., burr=0., groove=0.;
    // Each swipe has a shared direction and curvature but independent grain tracks.
    for(int pass=0;pass<4;pass++){
        float k=float(pass);
        vec2 s=rotate(k==3.?.73:.055*k)*q;
        float y=s.y+.058*sq(s.x+.18)+.044*k*s.x;
        float axis=-.04+.155*(k-1.);
        if(k==3.) axis=.39;
        float band=gauss((y-axis)/(k==3.?.078:.17));
        float row=floor((y-axis)*70.);
        for(int n=-1;n<=1;n++){
            vec2 id=vec2(row+float(n),k*29.);
            float seed=hash(id+3.),x0=-.68+1.08*hash(id+13.);
            float end=x0+.16+1.32*seed;
            float extent=smoothstep(x0-.14,x0+.04,s.x)*(1.-smoothstep(end-.045,end+.085,s.x));
            float d=y-axis-(id.x+.86*hash(id+9.))/70.;
            d+=.002*(noise(vec2(s.x*15.,id.x+90.*k))-.5);
            float w=.0009+.0038*seed;
            float footprint=max(w,pixel()*.57);
            float trench=gauss(d/footprint)*w/footprint;
            float lipEdge=gauss((d-w*1.45)/footprint);
            float interrupted=.65+.35*smoothstep(.21,.68,noise(vec2(s.x*9.,id.x+13.*k)));
            float trayFace=1.-smoothstep(1.94,2.07,formed);
            float contact=band*extent*(.3+.7*seed)*interrupted*trayFace;
            relief+=contact*w*(-1.2*trench+.67*lipEdge);
            groove=max(groove,trench*contact);
            burr=max(burr,lipEdge*contact);
            bare=max(bare,contact);
        }
    }
    vec3 n=heightNormal(relief);
    n=normalize(n+vec3(.13*p.x+.11*p.y,.16*p.y,0.));
    float beam=gauss((q.x+.36*q.y+.34)/.53);
    vec3 steel=vec3(.31,.373,.415)*(.38+.52*studio(n,.40)+.39*beam);
    steel+=.044*(fiber-.5)+.014*(noise(p*310.)-.5);
    steel*=1.-.46*groove;
    steel+=vec3(.49,.48,.42)*burr*(.69+.28*beam)+.065*bare;
    return steel;
}

void main() {
    vec2 position=(2.0*gl_FragCoord.xy-uResolution)/max(1.0,min(uResolution.x,uResolution.y));
    fragColor=vec4(clamp(study(position),0.0,1.0),1.0);
}
