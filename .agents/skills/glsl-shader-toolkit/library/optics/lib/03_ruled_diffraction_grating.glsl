#version 300 es
// Ruled diffraction grating
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-optics-lib-03-ruled-diffraction-grating
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uOpen;
out vec4 fragColor;

float hashCell(ivec2 p) {
    uint h = uint(p.x)*2246822519u + uint(p.y)*3266489917u + 1597334677u;
    h ^= h >> 16u;
    h *= 2246822519u;
    return float(h ^ (h >> 13u)) / 4294967295.;
}

float noise2(vec2 p) {
    ivec2 i=ivec2(floor(p));
    vec2 f=fract(p);
    f *= f*(3.-2.*f);
    return mix(mix(hashCell(i),hashCell(i+ivec2(1,0)),f.x),
               mix(hashCell(i+ivec2(0,1)),hashCell(i+ivec2(1)),f.x),f.y);
}

float inside(float d) {
    float w=max(.0001,.65*fwidth(d));
    return 1.-smoothstep(-w,w,d);
}

vec2 coord() {
    return (gl_FragCoord.xy-.5*uResolution)/min(uResolution.x,uResolution.y);
}

mat2 rotate(float a) {
    return mat2(cos(a),sin(a),-sin(a),cos(a));
}

vec3 cameraRay(vec2 p,vec3 eye,vec3 aim,float focal) {
    vec3 forward=normalize(aim-eye);
    vec3 right=normalize(cross(forward,vec3(0.,0.,1.)));
    return normalize(forward*focal+right*p.x+cross(right,forward)*p.y);
}

vec3 studio(vec3 dir) {
    float sky=smoothstep(-.32,.80,dir.z);
    vec3 c=mix(vec3(.097,.107,.105),vec3(.50,.57,.61),sky);
    float strip=dot(dir,normalize(vec3(-.58,-.21,.74)));
    float bar=smoothstep(.83,.88,strip)*(1.-smoothstep(.13,.20,abs(dir.y+.24)));
    float panel=smoothstep(.915,.971,dot(dir,normalize(vec3(.69,.20,.66))));
    c+=vec3(.93,.92,.85)*bar+vec3(.75,.83,.86)*panel;
    c*=.63+.37*smoothstep(.09,.25,abs(dir.x+.25*dir.z));
    return c;
}

vec3 metal(vec3 pos,vec3 n,vec3 ray,vec3 base) {
    vec3 L=normalize(vec3(-.56,-.20,.83));
    vec3 reflected=reflect(ray,n);
    return base*(.42+.52*max(0.,dot(n,L)))+.54*studio(reflected)
        +.023*(noise2(pos.xy*431.+pos.z*91.)-.5);
}

float rectangle(vec2 p,vec2 halfSize,float bevel) {
    vec2 q=abs(p)-halfSize+bevel;
    return min(max(q.x,q.y),0.)+length(max(q,0.))-bevel;
}

float square(float x){return x*x;}
// Slab intersections give the substrate, carrier and clips their own edges.
// Each reflected order selects a wavelength from the spectrum of the slit.
vec2 slab(vec3 o,vec3 d,vec3 halfSize,out vec3 normal){
    vec3 inv=1./(d+vec3(1.e-8));
    vec3 a=(-halfSize-o)*inv,b=(halfSize-o)*inv;
    vec3 near=min(a,b),far=max(a,b);
    float t=max(near.x,max(near.y,near.z));
    normal=near.x>=near.y && near.x>=near.z?vec3(-sign(d.x),0,0):
           near.y>=near.z?vec3(0,-sign(d.y),0):vec3(0,0,-sign(d.z));
    return vec2(t,min(far.x,min(far.y,far.z)));
}
vec3 sensitivity(float nm){
    vec3 v=(nm-vec3(610.,546.,454.))/vec3(42.,36.,24.);
    return exp(-.5*v*v)+vec3(.14,0,0)*exp(-square((nm-423.)/20.));
}
vec3 gratingFace(vec3 hit,vec3 rd){
    // The narrow source is a vertical slit with a partly closed iris.
    float along=(hit.y+.033)*.91+.052*rd.y;
    float slit=1.-smoothstep(.146,.156,abs(along));
    float iris=1.-.63*exp(-square((along-.074)/.009));
    float angle=-rd.x+.18+.101*uOpen;
    vec3 spectral=vec3(0.);
    for(int m=1;m<=2;m++){
        float wavelength=abs(angle)*4240./float(m);
        vec3 continuum=sensitivity(wavelength)*smoothstep(388.,416.,wavelength)*(1.-smoothstep(688.,717.,wavelength));
        vec3 lines=vec3(exp(-square((wavelength-618.)/8.)),
                        exp(-square((wavelength-548.)/6.)),
                        exp(-square((wavelength-448.)/6.)));
        spectral+=(.65*continuum+.79*lines)*(.88+.12*sign(angle))/float(m*m);
    }
    float zero=exp(-square(angle/.0054));
    vec3 silver=vec3(.145,.153,.166)+.31*studio(reflect(rd,vec3(0,0,1)));
    vec2 reflectedSlit=hit.xy+vec2(rd.x*.48,rd.y*.10);
    silver+=vec3(.14,.165,.187)*exp(-square((reflectedSlit.y+.16*reflectedSlit.x-.181)/.041));
    float ruled=.87+.13*cos(hit.x*1380.)*(1.-smoothstep(1.4,4.,fwidth(hit.x)*1380.));
    return ruled*(silver+(spectral+vec3(1.26,1.18,.97)*zero)*slit*iris);
}
vec3 sampleGrating(vec2 p){
    vec3 eye=vec3(.16,-1.21,1.49);
    vec3 rd=cameraRay(p,eye,vec3(0.,0.,.08),1.67);
    vec2 ground=(eye-rd*eye.z/rd.z).xy;
    vec3 c=vec3(.17,.191,.202)+.042*(noise2(ground*vec2(657.,6.))-.5);
    vec2 baseCoord=rotate(-.43)*ground;
    float dark=rectangle(baseCoord-vec2(.036,.042),vec2(.468,.362),.013);
    c*=.49+.51*smoothstep(-.007,.039,dark);
    vec3 o=eye,d=rd;
    o.xy=rotate(-.43)*o.xy; d.xy=rotate(-.43)*d.xy;
    vec3 n; vec2 span=slab(o-vec3(0,0,.044),d,vec3(.463,.349,.043),n);
    if(span.x<span.y){
        vec3 hit=o+span.x*d;
        float machining=cos(hit.y*1280.)*.013;
        c=metal(hit,n,d,vec3(.045,.048,.053))*.61+machining;
        float lip=rectangle(hit.xy,vec2(.442,.328),.009);
        if(n.z>.5)c+=.11*exp(-abs(lip)*440.);
    }
    span=slab(o-vec3(0,0,.125),d,vec3(.412,.293,.038),n);
    if(span.x<span.y){
        vec3 hit=o+span.x*d;
        c=vec3(.156,.254,.244)+.23*studio(reflect(d,n));
        c+=.09*exp(-abs(hit.z-.155)*590.);
        if(n.z>.5){
            float face=rectangle(hit.xy,vec2(.407,.287),.002);
            c=mix(metal(hit,n,d,vec3(.56)),gratingFace(hit,d),inside(face));
        }
    }
    // Spring fingers hold the substrate at its unruled side margins.
    for(int j=0;j<2;j++){
        float side=j==0?-1.:1.;
        vec3 center=vec3(side*.423,side*.151,.133);
        span=slab(o-center,d,vec3(.024,.051,.036),n);
        if(span.x<span.y){
            vec3 hit=o+span.x*d;
            c=metal(hit,n,d,vec3(.155,.163,.17))*.83;
            if(n.z>.5){
                vec2 fastener=hit.xy-center.xy;
                float h=length(fastener);
                c+=.13*exp(-abs(abs(fastener.x)-.022)*700.);
                c=mix(c,vec3(.46,.48,.49),inside(h-.013));
                c=mix(c,vec3(.079,.087,.091),inside(max(abs(fastener.x+.48*fastener.y)-.0018,h-.009)));
            }
        }
    }
    return c;
}
void main(){
    vec2 p=coord(),px=1./vec2(min(uResolution.x,uResolution.y));
    vec3 c=vec3(0.);
    for(int j=0;j<2;j++)for(int i=0;i<2;i++)c+=sampleGrating(p+(vec2(i,j)-.5)*px*.5);
    fragColor=vec4(c*.25,1.);
}
