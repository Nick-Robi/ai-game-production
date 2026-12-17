#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-10-soot-spreading-above-a-vent
// Cast-iron furnace register. Particulates plate onto a painted masonry wall.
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

float box(vec2 p,vec2 halfSize,float radius) {
    vec2 d=abs(p)-halfSize+radius;
    return length(max(d,0.0))+min(max(d.x,d.y),0.0)-radius;
}

float bump(float h) {
    vec2 g=vec2(dFdx(h),dFdy(h))/pixel();
    return dot(normalize(vec3(-g,1)),normalize(vec3(-.52,.69,.74)));
}

vec4 finish(vec3 color) {
    return vec4(clamp(color,0.0,1.0),1.0);
}

float plume(vec2 p) {
    float h=max(p.y+.31,0.0);
    float drift=(.07*h+.084*h*h)+.059*h*sin(4.0*h);
    vec2 air=vec2(p.x-drift,h);
    float eddy=fbm(air*vec2(4.6,3.0))-.5;
    float soot=0.0;
    // The upper outlets feed separate streaks that merge and dilute aloft.
    for(int i=0;i<9;i++){
        float k=float(i)-4.0;
        float source=k*.121-.07;
        float dx=air.x-source*(1.0-.17*h)+eddy*(.03+.27*h);
        float width=.034+.103*h+.014*hash(vec2(k,7));
        soot+=gauss(dx/width)*(.58+.68*hash(vec2(k,3)))*exp(-h*(1.2+.45*hash(vec2(k,4))));
    }
    float rough=fbm(air*vec2(18.0,7.0));
    return smoothstep(-.44,-.27,p.y)*(1.0-exp(-2.65*soot))*(.73+.44*rough)*exp(-.94*h*h);
}
void main() {
    vec2 p=screen(), q=rot(.025)*(p-vec2(-.07,-.48));
    float age=1.0+.17*(1.0-exp(-.16*max(uTime,0.0)));
    float pebble=fbm(p*61.0), paint=fbm(p*8.0);
    float row=floor((p.y+.17)/.50);
    vec2 brick=vec2(fract((p.x+.54*row)/1.13),fract((p.y+.17)/.50));
    vec2 seam=min(brick,1.0-brick)*vec2(1.13,.50);
    float joint=exp(-sq((min(seam.x,seam.y)+.006*(paint-.5))/.012));
    float wallHeight=.0034*pebble+.003*paint-.004*joint;
    vec3 col=mix(vec3(.74,.706,.61),vec3(.88,.85,.74),paint)*(.89+.13*bump(wallHeight)-.068*joint);
    float deposit=clamp(age*plume(p),0.0,1.0);
    vec3 powder=vec3(.102,.096,.083)*(.77+.47*pebble);
    col=mix(col,powder,deposit*(.86+.13*paint+.055*pebble));
    col*=1.0-.055*joint*deposit;
    col*=.99-.07*length(p-vec2(-.45,.42));
    float plate=box(q,vec2(.69,.225),.048);
    float shadow=box(q-vec2(.017,-.035),vec2(.69,.225),.048);
    col*=1.0-.52*exp(-28.0*max(shadow,0.0));
    float rolled=smoothstep(.0,.020,-plate)*(1.0-smoothstep(.024,.042,-plate));
    vec3 iron=mix(vec3(.15,.163,.155),vec3(.33,.339,.308),.20+.41*paint+.12*pebble);
    iron+=vec3(.26,.245,.20)*rolled*(.67+.33*q.y/.225);
    col=mix(col,iron,inside(plate));
    float well=box(q,vec2(.586,.154),.024);
    col=mix(col,vec3(.042,.048,.046)+.021*gauss((abs(q.y)-.10)/.014),inside(well));
    // Individual blade crowns catch the same oblique light as the rolled flange.
    for(int i=0;i<9;i++){
        vec2 b=q-vec2((float(i)-4.0)*.121,0);
        b.x+=.082*b.y;
        float blade=box(b,vec2(.033,.144),.020);
        float arc=sqrt(max(0.0,1.0-sq(clamp(b.x/.036,-1.0,1.0))));
        float light=clamp(.31+.53*arc-.30*b.x/.036,0.0,1.1);
        vec3 enamel=vec3(.32,.343,.326)*light*(.83+.17*pebble);
        enamel+=vec3(.16,.154,.132)*gauss((b.x+.014)/.006);
        col=mix(col,enamel,inside(blade));
    }
    vec2 bolt=vec2(abs(q.x)-.635,q.y);
    float radius=length(bolt);
    col*=1.0-.70*inside(radius-.030);
    col=mix(col,vec3(.43,.417,.35)*(.73-.23*bolt.x/.025+.27*bolt.y/.025),inside(radius-.024));
    col=mix(col,vec3(.068,.066,.056),inside(box(rot(.63)*bolt,vec2(.020,.0035),.003)));
    fragColor=finish(col);
}
