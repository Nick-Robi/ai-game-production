#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-ice-lib-05-buried-ice-lenses
// Frozen silt core beside a graduated rule. The split face exposes segregated ice.
// uResolution is the viewport size in pixels. No optional uniforms.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;

float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(.1031,.11369,.13787));
    q += dot(q,q.yzx+19.19);
    return fract((q.x+q.y)*q.z);
}
float noise2(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f*f*(3.0-2.0*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.0),f.x),f.y);
}
vec2 sceneCoord() {
    return (2.0*gl_FragCoord.xy-uResolution)/max(1.0,min(uResolution.x,uResolution.y));
}

float fbm(vec2 p) {
    mat2 twist = mat2(1.68,1.20,-1.20,1.68);
    float sum = 0.0, amplitude = .53;
    for(int i=0;i<4;i++) {
        sum += amplitude*noise2(p);
        p = twist*p+vec2(3.2,7.1);
        amplitude *= .5;
    }
    return sum;
}
float sq(float x) { return x*x; }
mat2 rotate2(float a) {
    return mat2(cos(a),sin(a),-sin(a),cos(a));
}
float edgeMask(float d,float pixel) {
    return 1.0-smoothstep(-pixel,pixel,d);
}
// A broken soil face exposes angular sand grains and occasional light pebbles.
vec3 soil(vec2 p) {
    float clay = fbm(p*8.0);
    vec3 c = mix(vec3(.102,.073,.052),vec3(.45,.311,.205),clay);
    for(int level=0;level<2;level++) {
        float scale = level==0 ? 19.0 : 79.0;
        vec2 cell = p*scale+float(level)*2.6;
        vec2 id = floor(cell);
        float s = hash(id);
        vec2 d = rotate2(s*5.1)*(fract(cell)-.5-.2*(vec2(s,hash(id+7.1))-.5));
        d.y *= 1.2+.55*s;
        float r = max(abs(d.x)*.76+.47*abs(d.y),length(d)*.82);
        float rad = .075+.28*s;
        float cover = edgeMask(r-rad,.035)*smoothstep(.32,.64,hash(id+2.7));
        float mineral = hash(id+13.2);
        vec3 grain = mix(vec3(.157,.119,.084),vec3(.62,.51,.38),mineral*mineral);
        float face = clamp(.69+.86*(d.y-d.x)/rad,.38,1.36);
        c = mix(c,grain*face,cover);
    }
    float aggregate = fbm(p*20.0);
    float fissure = abs(noise2(p*10.0+2.0*aggregate)-.51);
    c *= .76+.47*aggregate-.24*exp(-sq(fissure/.035))*smoothstep(.40,.65,clay);
    return c*(.91+.17*noise2(p*131.0))+.027*(noise2(p*276.0)-.5);
}

float perimeter(float y) {
    return .75+.019*sin(y*9.2)+.036*(fbm(vec2(y*13.0,3.3))-.5);
}
float bedding(vec2 p) {
    return p.y+.046*sin(p.x*3.7+.27*sin(8.0*p.y))+.020*sin(p.x*9.1+p.y*4.0)
              +.035*(fbm(p*8.1)-.5);
}
vec3 core(vec2 p) {
    float y = bedding(p);
    float aa = fwidth(p.y);
    float bend = asin(clamp(p.x/.79,-.997,.997));
    vec2 uv = vec2(bend*.78,p.y);
    float band = fbm(vec2(uv.x*4.0,y*35.0));
    vec3 c = soil(uv)*mix(.72,1.28,band);
    for(int i=0;i<10;i++) {
        float k = float(i);
        float s = hash(vec2(k,1.9));
        float center = -.99+k*.221+.069*sin(k*5.19);
        float width = .007+.045*s+.046*exp(-sq((center-.28)/.28));
        float reach = clamp(.32+1.13*cos(2.8*uv.x+4.9*k)+.37*noise2(uv*5.0),0.0,1.0);
        if(i==5 || i==7) reach = .78+.28*sin(3.8*uv.x+k);
        width *= reach;
        float h = y-center-.018*sin(7.0*uv.x+k);
        float d = abs(h)-width;
        float depth = clamp(h/max(width,.001),-1.0,1.0);
        // Transverse crystal faces and trapped grit interrupt the optical path.
        vec2 q = vec2(uv.x*22.0+depth*.24,y*43.0);
        float cleavage = abs(fract(q.x+.68*noise2(q*.51))-.5);
        float frost = fbm(vec2(q.x*.85,q.y*1.8)+depth*.51);
        float inclusion = smoothstep(.68,.86,fbm(uv*55.0));
        vec3 ice = mix(vec3(.25,.35,.36),vec3(.70,.77,.74),
                       .48+.25*depth+.20*noise2(vec2(q.x,q.y*.22)));
        ice += .087*exp(-sq(cleavage/.068))*smoothstep(.25,.72,frost)+.062*exp(-sq((depth-.81)*8.0));
        ice += .18*(frost-.51)+.055*sin(12.0*depth+4.0*frost);
        ice = mix(ice,soil(uv)*.65,inclusion*.74);
        c *= 1.0-.40*exp(-sq((d-.004)/.009))*reach;
        c = mix(c,ice,edgeMask(d,aa)*smoothstep(.0,.007,width));
    }
    float side = sqrt(max(0.0,1.0-sq(p.x/perimeter(p.y))));
    return c*(.67+.37*side-.13*p.x);
}
void main() {
    vec2 p = sceneCoord();
    float aa = fwidth(p.x);
    p.x += .09;
    vec3 background = mix(vec3(.11,.13,.13),vec3(.30,.32,.29),fbm(p*2.3));
    float edge = abs(p.x)-perimeter(p.y);
    vec3 c = mix(background,core(p),edgeMask(edge,aa));
    // Millimetre divisions on a narrow steel rule held next to the core.
    float x = p.x-.80+.025*p.y;
    float plate = max(-x,x-.152);
    vec3 metal = mix(vec3(.41,.44,.43),vec3(.74,.74,.69),smoothstep(0.0,.15,x));
    float v = (p.y+1.73)/.029;
    float line = abs(fract(v+.5)-.5)*.029;
    float index = floor(v+.5);
    float tick = mod(index,10.0)<.5 ? .107 : (mod(index,5.0)<.5 ? .080 : .048);
    metal *= 1.0-.69*edgeMask(max(line-.0018,x-tick),aa);
    c = mix(c,metal,edgeMask(plate,aa));
    fragColor = vec4(c,1);
}
