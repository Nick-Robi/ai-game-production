#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-minerals-lib-09-crossed-metal-bands-in-an-etched-meteorite
// Crossed metal bands in an etched meteorite
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uTime;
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

float perimeter(vec2 p){
    float a=atan(p.y,p.x);
    return length(p)-(.94+.073*sin(3.*a+.73)+.046*cos(5.*a-.9)+.035*cos(7.*a))
        +.032*(stone(p*15.)-.5);
}
void plate(vec2 p,float angle,float pitch,float family,inout float first,inout float next,inout vec3 mat){
    vec2 st=rot(angle)*p;
    float k=floor(st.y/pitch);
    for(int i=-1;i<=1;i++){
        float j=k+float(i);vec2 id=vec2(j,family);
        float seed=randCell(id);
        float y=(j+.17+.63*randCell(id+13.))*pitch;
        float period=1.47+1.8*randCell(id+17.);
        float X=st.x/period+seed;
        float cap=abs(fract(X)-.5)*2.;
        float end=.67+.31*randCell(vec2(j+family*29.,floor(X)));
        float w=pitch*(.055+.19*seed)*(1.-.89*smoothstep(end*.47,end,cap));
        float d=max(abs(st.y-y)-w,(cap-end)*period*.35);
        if(d<first){next=first;first=d;mat=vec3(angle,seed,st.y-y);}
        else next=min(next,d);
    }
}
vec3 etched(vec2 p,vec2 screen,float polish){
    float d=9.,next=9.;vec3 mat=vec3(0);
    plate(p,.22,.091,2.,d,next,mat);
    plate(p,1.29,.079,7.,d,next,mat);
    plate(p,2.24,.104,11.,d,next,mat);
    plate(p,2.77,.236,19.,d,next,mat);
    float view=sin(.88*uTime);
    vec2 st=rot(mat.x)*p;
    float angular=cos(2.*mat.x+.36+1.3*view);
    float brush=field(st*vec2(18.,384.)+mat.y);
    float etch=.083*angular+.059*(mat.y-.5)+.043*(brush-.5);
    float mixture=field(rot(mat.x+1.04)*p*vec2(34.,210.));
    float micro=.081*(mixture-.5)-.049;
    float coating=mix(etch,micro,smoothstep(-.001,.0035,d));
    float border=exp(-abs(d+.0004)*640.)+.38*exp(-abs(d-next)*545.)*inside(d,.001);
    // Window reflection and fine lapping marks cross the phase boundaries.
    float u=screen.y+.53*screen.x-.028+.34*view;
    float env=.34+.34*exp(-pow(abs(u)/.52,4.))+.15*exp(-pow(abs(u+.66)*6.,2.));
    float fine=field(rot(-.47)*p*vec2(2.6,362.));
    vec3 color=vec3(.976,.985,1.)*(env+coating+.071*border+.035*(fine-.5));
    float troilite=length(rot(-.32)*(p-vec2(.52,-.17))/vec2(.102,.050))-1.+.19*(stone(p*59.)-.5);
    color=mix(color,vec3(.195,.167,.121)*(.70+.55*stone(p*86.))+.18*env,inside(troilite,.025));
    color+=polish*vec3(.19,.182,.171);
    return color;
}
vec3 study(vec2 uv){
    vec2 p=rot(-.27)*(uv-vec2(.015,.148))/vec2(1.18,.69);
    vec2 offset=vec2(-.12,.40);
    float boundary=perimeter(p);
    vec3 floorCol=vec3(.313,.323,.322)*(.97+.05*field(uv*28.));
    float shadow=perimeter((p+offset*.98+vec2(-.075,.078))/.91);
    vec3 color=floorCol*(1.-.55*exp(-max(0.,shadow)*11.));
    float grain=stone(p*84.);
    if(boundary<=0.){
        float polishedEdge=exp(-pow(abs(boundary+.017)*176.,2.))*max(0.,.59+.41*p.y);
        vec3 face=etched(p,uv,polishedEdge);
        return mix(face,vec3(.203,.176,.148)*(.75+.56*grain),
                   smoothstep(-.010,.001,boundary+.009*(grain-.5)));
    }
    float last=0.;
    for(int i=1;i<=16;i++){
        float hi=float(i)/16.;
        vec2 local=(p+offset*hi)/(1.-.19*hi*hi);
        if(perimeter(local)>0.) {last=hi;continue;}
        for(int j=0;j<6;j++){
            float mid=.5*(last+hi);
            if(perimeter((p+offset*mid)/(1.-.19*mid*mid))>0.)last=mid;else hi=mid;
        }
        local=(p+offset*hi)/(1.-.19*hi*hi);
        float a=atan(local.y,local.x);
        vec2 side=vec2(2.*a,hi*.41);
        float weather=stone(side*9.),fine=stone(side*59.);
        float high=smoothstep(.34,.66,weather+.18*(fine-.5));
        vec3 oxide=mix(vec3(.118,.114,.108),vec3(.32,.213,.139),high);
        float lap=smoothstep(.58,.82,stone(side*19.))*smoothstep(.43,.62,fine);
        vec3 rind=mix(oxide,vec3(.432,.417,.374),lap);
        rind*=.62+.34*max(0.,dot(normalize(local),normalize(vec2(-.46,.67))))+.24*fine;
        return rind;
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
