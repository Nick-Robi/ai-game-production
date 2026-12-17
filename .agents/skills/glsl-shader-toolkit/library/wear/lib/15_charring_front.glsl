#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-15-charring-front
// A split billet on a hearth: fissured charcoal, a narrow pyrolysis zone and exposed oak.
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

vec3 stone(vec2 p) {
    float fleck=fbm(p*42.0), strata=fbm(p*vec2(3.3,15.0));
    float vein=abs(sin(3.2*p.y+1.8*p.x+3.8*fbm(p*2.1)+.8*strata));
    vec3 c=mix(vec3(.185,.215,.223),vec3(.39,.404,.393),strata);
    c*=.73+.45*fleck;
    c+=vec3(.18,.157,.128)*exp(-vein*40.0);
    return c;
}

vec4 finish(vec3 color) {
    return vec4(clamp(color,0.0,1.0),1.0);
}

vec3 charCells(vec2 p) {
    vec2 k=floor(p);
    float first=9.0,second=9.0,seed=0.0;
    for(int y=-1;y<=1;y++) for(int x=-1;x<=1;x++){
        vec2 id=k+vec2(x,y), v=id+.16+.68*hash2(id)-p;
        float d=dot(v,v);
        if(d<first){second=first;first=d;seed=hash(id+3.9);}else second=min(second,d);
    }
    return vec3(sqrt(second)-sqrt(first),sqrt(first),seed);
}
void main() {
    vec2 p=screen(), q=rot(-.23)*(p-vec2(.01,-.017));
    float fibers=fbm(q*vec2(3.2,36.0)), grit=fbm(q*73.0);
    // The upper face drops onto a split sidewall with a ragged lower edge.
    float top=.48+.078*sin(q.x*2.8)+.045*(fbm(vec2(q.x*8.0,3))-.5);
    float edge=-.36+.043*sin(q.x*4.0)+.059*(fbm(vec2(q.x*6.0,7))-.5);
    float base=edge-.185-.028*noise2(vec2(q.x*21.0,3.7));
    vec3 col=stone(p*1.8)*vec3(.66,.60,.54);
    col*=1.0-.46*gauss((q.y-base+.029)/.057);
    float face=inside(q.y-top)*inside(edge-q.y);
    float side=inside(q.y-edge)*inside(base-q.y);
    float knot=length((q-vec2(.56,.035))*vec2(.86,2.8));
    float grainCoord=q.y+.061*sin(q.x*2.8+q.y)+.098*exp(-knot*3.5)+.019*(fibers-.5);
    float annual=119.0*grainCoord+.91*sin(34.0*grainCoord)+2.5*exp(-knot*2.9)*sin(knot*15.0);
    float grain=smoothstep(-.40,.94,sin(annual));
    vec3 oak=mix(vec3(.50,.267,.136),vec3(.80,.559,.32),.39+.37*fibers+.22*grain);
    float vessels=fbm(q*vec2(19.0,225.0));
    oak*=.87+.19*vessels+.09*grit;
    oak-=vec3(.12,.093,.060)*smoothstep(.56,.79,vessels)*(.32+.68*grain);
    oak*=1.0-.33*gauss((knot-.142)/.022)-.46*gauss(knot/.073);
    float f=q.x+.31*q.y+.15*sin(5.1*q.y)+.29*(fbm(q*5.1)-.5)-.19*(1.0-exp(-.20*max(uTime,0.0)));
    oak*=.48+.52*smoothstep(-.02,.25,f);
    vec3 cells=charCells(q*vec2(6.5,12.0)+.54*vec2(fibers,fbm(q*9.0)));
    float gap=cells.x, crack=exp(-gap*17.0);
    float edgeLift=smoothstep(.012,.22,gap);
    float h=.021*edgeLift+.010*grit+.004*grain;
    float ash=fbm(q*7.2);
    vec3 coal=mix(vec3(.093,.087,.083),vec3(.32,.304,.273),smoothstep(.32,.74,ash+.14*(cells.z-.5)));
    coal*=.54+.56*bump(h)+.14*grain;
    coal*=1.0-.83*crack;
    float ember=exp(-abs(f+.10)*6.8)*(.24+.76*smoothstep(.23,.73,ash));
    coal+=vec3(1.03,.257,.038)*pow(crack,.89)*ember;
    coal+=vec3(.64,.107,.011)*exp(-gap*5.0)*ember*.33;
    vec3 surface=mix(oak,coal,inside(f));
    surface+=vec3(.61,.167,.034)*exp(-abs(f)*104.0)*(.20+.80*grit);
    vec3 sidewall=surface*(.54+.10*fbm(q*vec2(4,95)));
    col=mix(col,sidewall,side);
    col=mix(col,surface,face);
    col+=vec3(.11,.094,.068)*gauss((q.y-edge)/.006)*(.37+.63*fibers);
    fragColor=finish(col);
}
