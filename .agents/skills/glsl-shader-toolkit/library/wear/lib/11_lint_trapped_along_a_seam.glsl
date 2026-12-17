#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-11-lint-trapped-along-a-seam
// Macro view of staple fibres caught in a folded, topstitched denim seam.
// uResolution in framebuffer pixels.
precision highp float;
uniform vec2 uResolution;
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

float sq(float v) { return v*v; }

float gauss(float v) { return exp(-v*v); }

mat2 rot(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }

float pixel() { return 2.0/min(uResolution.x,uResolution.y); }

vec2 screen() { return (gl_FragCoord.xy-.5*uResolution)*pixel(); }

float inside(float d) { return 1.0-smoothstep(-.65*pixel(),.65*pixel(),d); }

float seg(vec2 p,vec2 a,vec2 b) {
    vec2 v=b-a;
    return length(p-a-v*clamp(dot(p-a,v)/max(dot(v,v),.000001),0.0,1.0));
}

float bump(float h) {
    vec2 g=vec2(dFdx(h),dFdy(h))/pixel();
    return dot(normalize(vec3(-g,1)),normalize(vec3(-.52,.69,.74)));
}

vec4 finish(vec3 color) {
    return vec4(clamp(color,0.0,1.0),1.0);
}

float yarn(float t) {
    float x=2.0*fract(t)-1.0;
    return sqrt(max(0.0,1.0-x*x));
}
vec3 twill(vec2 p,float shade) {
    vec2 loom=rot(-.24)*p*vec2(65.0,57.0);
    loom+=.12*vec2(sin(.32*loom.y),sin(.44*loom.x));
    vec2 id=floor(loom);
    float weavePhase=(loom.y-loom.x)*2.0944;
    float warp=smoothstep(-.50,-.16,cos(weavePhase));
    float weft=yarn(loom.y), longitudinal=yarn(loom.x);
    float raised=mix(weft,longitudinal,warp);
    float h=.0032*raised;
    float twist=.5+.5*sin((loom.x*.78+loom.y*1.6)*6.283);
    float filterWidth=length(fwidth(loom));
    twist=mix(twist,.5,smoothstep(.30,1.0,filterWidth));
    vec3 c=mix(vec3(.228,.307,.329),vec3(.094,.197,.265),warp);
    float slub=noise2(vec2(id.x*.7,loom.y*.11));
    vec3 cloth=c*(.62+.26*raised+.17*bump(h)+.15*twist)*(.89+.20*slub);
    float distant=smoothstep(.36,.95,filterWidth);
    return mix(cloth,vec3(.149,.231,.267)*(.90+.15*slub),distant*.93)*shade;
}
void main() {
    vec2 p=screen();
    vec2 q=rot(-.32)*(p+vec2(.02,.035));
    q.y-=.056*sin(2.46*q.x+.45);
    float fold=q.y-.006*sin(23.0*q.x);
    float ridge=gauss((fold-.072)/.080);
    vec2 bent=q+vec2(.003*sin(31.0*q.y),.027*ridge+.016*smoothstep(.0,.03,fold));
    vec3 col=twill(bent,.80+.23*ridge+.18*smoothstep(-.02,.02,fold));
    col*=1.0-.68*gauss((fold+.012)/.033);
    // A real stitch dives into two holes and arches over the welt.
    vec2 s=vec2(mod(q.x+.13,.258)-.129,q.y-.13-.004*sin(6.0*q.x));
    float hole=length(vec2(abs(s.x)-.098,s.y)*vec2(.82,1.0));
    col*=1.0-.77*gauss(hole/.024);
    col+=vec3(.038,.054,.056)*gauss((fold-.061)/.068);
    float arch=sqrt(max(0.0,1.0-sq(clamp(s.x/.098,-1.0,1.0))));
    s.y-=.007*arch;
    float stitch=seg(s,vec2(-.096,0),vec2(.096,0))-.004-.010*arch;
    float ply=.5+.5*cos(320.0*s.x+146.0*s.y);
    col=mix(col,vec3(.79,.54,.264)*(.62+.20*ply+.17*arch+.10*clamp(s.y/.014,-1.0,1.0)),inside(stitch));
    // Bent strand centre-lines orbit the seed of each clump, then peel away.
    float cell=floor(q.x/.28);
    for(int k=-1;k<=1;k++){
        float id=cell+float(k);
        float bulk=.035+.067*hash(vec2(id,6));
        vec2 anchor=vec2((id+.23+.51*hash(vec2(id,8)))*.28,-.020+.028*hash(vec2(id,5)));
        vec2 d=q-anchor;
        float knot=length(d/vec2(1.23,.67));
        col*=1.0-.47*gauss(knot/(.83*bulk));
        float tangle=gauss(knot/(.58*bulk))*(.22+.29*fbm(d*178.0));
        col=mix(col,vec3(.56,.565,.526),tangle);
        for(int j=0;j<27;j++){
            vec2 seed=vec2(id,float(j));
            float h=hash(seed+1.7);
            vec2 offset=(hash2(seed+11.1)-.5)*bulk*vec2(1.24,.78);
            vec2 local=rot(6.283*hash(seed+4.3))*(d-offset);
            float len=bulk*(.42+1.34*h);
            float u=clamp(local.x/len,-1.0,1.0);
            float curl=.25*len*sin((u+.57)*3.9+5.6*h)+.16*len*u*u;
            float dist=length(vec2(max(abs(local.x)-len,0.0),local.y-curl));
            float radius=(.0015+.0025*h)*(1.0-.46*abs(u));
            float fibre=inside(dist-radius);
            vec3 lint=mix(vec3(.30,.383,.392),vec3(.86,.822,.70),hash(seed+3.6));
            col=mix(col,lint*(.77+.22*h),fibre*.93);
        }
    }
    col*=.96-.10*min(1.0,length(p-vec2(-.35,.2))*.58);
    fragColor=finish(col);
}
