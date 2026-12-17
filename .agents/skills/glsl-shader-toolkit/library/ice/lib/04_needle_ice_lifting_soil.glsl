#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-ice-lib-04-needle-ice-lifting-soil
// Needle ice beneath a torn lip of moist, stony soil.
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

float toe(float x) { return -.66+.10*sin(2.7*x)+.08*noise2(vec2(x*4.8,3)); }
float cap(float x) {
    return .23+.21*sin(2.8*x+.6)+.13*noise2(vec2(x*4.2,7.1))+.039*noise2(vec2(x*24.0,3));
}
void filaments(inout vec3 color,vec2 p,float layer,float aa) {
    float scale = .198+.058*layer;
    for(int j=-2;j<=2;j++) {
        float id = floor(p.x/scale)+float(j);
        float s = hash(vec2(id,layer+3.4));
        float anchor = (id+.12+.72*s)*scale;
        float bottom = toe(anchor)-.16-.045*s;
        float top = cap(anchor)+.041+.06*layer;
        float t = clamp((p.y-bottom)/(top-bottom),0.0,1.0);
        float bend = (.035+.125*s)*sin(t*2.95+s*1.7)+(.14*s-.07)*layer*t;
        float origin = anchor+bend;
        for(int k=0;k<13;k++) {
            float needle = float(k);
            float g = hash(vec2(id+17.9*layer,needle+.81));
            float spread = (g-.5)*(.12+.12*s)*(.76+.64*t);
            float axis = origin+spread+.024*sin(t*6.0+9.0*g)*t;
            float hi = top-.14*pow(hash(vec2(needle,id+3.9)),5.0);
            float radius = (.0024+.0078*g)*(.91+.16*sin(t*16.0+needle));
            float offset = (p.x-axis)/radius;
            float d = max(abs(p.x-axis)-radius,max(bottom-p.y,p.y-hi));
            float facet = .49+.28*clamp(offset,-1.0,1.0)+.19*cos(offset*3.5+g);
            float cloudy = noise2(vec2(t*25.0+needle,1.0))*.11;
            float segment = fbm(vec2(t*10.0,10.0*g));
            vec3 ice = mix(vec3(.20,.27,.26),vec3(.94,.96,.89),facet*(.60+.50*segment)+cloudy);
            ice *= .61+.39*layer;
            float seam = exp(-sq((t-.43-.12*s-.034*g)/.012));
            ice += .16*exp(-sq((offset+.63)*5.5))*layer+.089*seam-.070*exp(-sq((t-.413-.12*s-.034*g)/.013));
            color = mix(color,ice,edgeMask(d,aa*(1.55-.48*layer)));
        }
    }
}
void main() {
    vec2 p = sceneCoord();
    float aa = fwidth(p.x);
    // The rear mud wall is visible between ribbons bent in different directions.
    vec3 c = soil(p*.72+3.9)*.56;
    float floorY = toe(p.x)+.046*(fbm(p*25.0)-.5);
    filaments(c,p,0.0,aa);
    filaments(c,p,1.0,aa);
    float lower = cap(p.x)+.15*(fbm(vec2(p.x*16.0,7.1))-.5);
    float upper = lower+.16+.12*noise2(vec2(p.x*5.0,1))+.10*fbm(vec2(p.x*8.0,3.1));
    vec3 bank = soil(p);
    bank *= .43+.70*smoothstep(lower-.026,upper,p.y);
    float crack = abs(p.x-.56+.07*(p.y-.3)+.038*fbm(p*21.0));
    bank *= .70+.30*smoothstep(.002,.025,crack);
    float mask = edgeMask(max(lower-p.y,p.y-upper),aa);
    c = mix(c,bank,mask);
    // Beyond the torn cap: defocused moss and leaf mould on the bank.
    float moss = fbm(p*10.0);
    vec3 rear = mix(vec3(.22,.23,.15),vec3(.47,.42,.26),moss);
    c = mix(c,rear,smoothstep(upper+.001,upper+.018,p.y));
    vec3 crust = soil(p*1.23+2.3);
    crust *= .83+.23*smoothstep(floorY-.25,floorY,p.y);
    c = mix(c,crust,edgeMask(p.y-floorY,aa));
    fragColor = vec4(c,1);
}
