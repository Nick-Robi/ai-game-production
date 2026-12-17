#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-minerals-lib-03-splitting-mica-sheets
// Splitting mica sheets
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
out vec4 fragColor;

const float TAU = 6.28318530718;
mat2 rot(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }
// randCell uses the two multiply/xorshift rounds of Austin Appleby’s public-domain
// fmix32 from MurmurHash3: https://github.com/aappleby/smhasher/blob/master/src/MurmurHash3.cpp
float randCell(vec2 id) {
    uvec2 k=uvec2(ivec2(floor(id)));
    uint b=(k.x*1664525u+1013904223u) ^ (k.y*747796405u);
    b=(b^(b>>16u))*2246822519u;
    b=(b^(b>>13u))*3266489917u;
    return float(b>>8u)*(1./16777216.);
}
float field(vec2 p) {
    vec2 k=floor(p), s=fract(p);
    s=s*s*(3.-2.*s);
    return mix(mix(randCell(k),randCell(k+vec2(1,0)),s.x),
               mix(randCell(k+vec2(0,1)),randCell(k+1.),s.x),s.y);
}
float stone(vec2 p) {
    mat2 octave=mat2(1.82,1.07,-1.07,1.82);
    float v=.55*field(p);
    p=octave*p+8.3; v+=.26*field(p);
    p=octave*p+5.7; v+=.13*field(p);
    return v+.06*field(octave*p);
}
float pixel() { return 2./min(uResolution.x,uResolution.y); }
float inside(float d,float w) { return 1.-smoothstep(-w,w,d); }

float footprint(vec2 s,float seed){
    float d=max(abs(s.x)-(.91+.034*seed),abs(s.y)-.57);
    d=max(d,abs(s.x+.63*s.y)-1.03);
    d=max(d,abs(s.x-.72*s.y)-1.015);
    float cleavage=.016*(field(s*25.+seed)-.5)+.022*(stone(s*9.+seed)-.5);
    return d+cleavage;
}
float heightOf(float x,float fraction,float openAmount){
    float t=clamp((x+.82)/1.70,0.,1.07);
    return fraction*(.07+.99*openAmount*t*t-.036*sin(t*TAU));
}
vec3 study(vec2 p){
    vec2 q=rot(.18)*(p+vec2(.025,.17));
    float openAmount=1.24+.19*sin(uTime)+.35*clamp(uOpen,-1.,1.);
    // Orthographic camera sees the cleavage normal and the thin front edge.
    const float cosPitch=.49,sinPitch=.872;
    vec2 onTable=vec2(q.x,q.y/cosPitch);
    float shadow=footprint(onTable+vec2(.04,.10),.2);
    vec3 color=vec3(.196,.205,.195)*(.92+.13*stone(p*20.));
    color*=1.-.59*exp(-max(0.,shadow)*11.);
    for(int i=0;i<22;i++){
        float k=float(i),seed=randCell(vec2(k,7.));
        float fraction=i<19?0.:pow((k-18.)/3.,1.72);
        float h=.0075*k+heightOf(q.x,fraction,openAmount);
        float twist=.39*fraction*smoothstep(-.72,.82,q.x);
        float projection=cosPitch-twist*sinPitch;
        vec2 t=vec2(q.x,(q.y-h*sinPitch)/projection);
        float shear=.10*max(0.,t.x+.50)*fraction;
        t.y+=shear+.035*(seed-.5);
        t.x+=.093*fraction*max(0.,t.x+.61)+.028*(seed-.5);
        float d=footprint(t,seed*.68);
        if(i>=18) d=max(d,t.x-.87+.13*fraction+.18*max(0.,t.y)+.045*seed);
        float thickness=i<18?.006:.0025;
        vec2 bottom=t+vec2(0.,thickness*sinPitch/projection);
        float lower=footprint(bottom,seed*.68);
        if(i>=18)lower=max(lower,bottom.x-.87+.13*fraction+.18*max(0.,bottom.y)+.045*seed);
        if(d>pixel()*3. && lower>pixel()*3.)continue;
        float edge=inside(lower,pixel())*(1.-inside(d,pixel()));
        color=mix(color,vec3(.29,.245,.171)*(.67+.42*seed),edge);
        float slope=(heightOf(q.x+.006,fraction,openAmount)-heightOf(q.x-.006,fraction,openAmount))/.012;
        float terrace=stone(rot(-.21)*t*vec2(5.,15.)+seed*.28);
        vec3 n=normalize(vec3(-slope-.018*(terrace-.5),twist+.017*(terrace-.5),1.));
        vec3 ray=normalize(vec3(.07,-.87,.49));
        vec3 ref=reflect(-ray,n);
        float window=.5+.5*tanh((ref.x+.72+.36*ref.y+.28*sin(uTime)+.06*terrace)*12.);
        float crossbar=exp(-pow(abs((t.x-.58*t.y+.15)*4.),2.));
        float fresnel=.042+.958*pow(1.-max(0.,dot(n,ray)),5.);
        float path=(i<18?.27:.12)/max(.23,dot(n,ray));
        vec3 transmit=exp(-path*vec3(.42,.54,.90));
        vec3 beneath=color*transmit;
        vec3 sky=mix(vec3(.17,.156,.115),vec3(.83,.85,.73),window);
        sky*=.62+.38*exp(-pow(abs(t.x+.54*t.y-.32+ref.x)*1.65,4.));
        vec3 face=mix(beneath,sky,clamp(fresnel+.15+.14*crossbar+.042*(terrace-.5),0.,.89));
        float lamination=abs(field(t*vec2(15.,27.)+vec2(3.,0))-.51);
        float hair=exp(-lamination*93.)*smoothstep(.44,.68,terrace);
        face+=.074*hair+.008*(stone(t*123.)-.5);
        float stair=field(rot(.34)*t*vec2(9.,22.)+seed*.2);
        face+=.064*floor(stair*4.)/4.+vec3(.11,.095,.065)*exp(-abs(stair-.48)*63.)*terrace;
        float flaw=abs(t.y-.145-.138*t.x+.027*field(t*13.));
        float wedge=exp(-flaw*23.)*smoothstep(-.08,.67,t.x);
        face+=wedge*.064*cos(vec3(0,2.1,4.2)+flaw*170.+terrace*2.);
        face+=vec3(.27,.25,.18)*exp(-abs(d)*235.)*(.55+.45*seed);
        color=mix(color,face,inside(d,pixel()));
    }
    return color;
}

void main() {
    vec2 p = (2.0 * gl_FragCoord.xy - uResolution) / min(uResolution.x, uResolution.y);
    // Two diagonally staggered samples soften subpixel grain and crystal boundaries.
    vec2 offset = vec2(0.28, -0.19) * pixel();
    vec3 rgb = (study(p - offset) + study(p + offset)) * 0.5;
    fragColor = vec4(clamp(rgb, 0.0, 1.0), 1.0);
}
