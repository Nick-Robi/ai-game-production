#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-minerals-lib-08-fossil-fragments-in-a-limestone-cut
// Fossil fragments in a limestone cut
precision highp float;
precision highp int;
uniform vec2 uResolution;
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

// Carbonate skeletons intersect one cut plane at varied angles. Axial cuts
// have paired calcite bars; transverse cuts retain the central lumen.
vec3 bioclasts(vec2 p,float scale,vec3 mud,float contrast){
    vec2 q=p*scale;
    float rough=stone(p*117.);
    for(int iy=-1;iy<=1;iy++)for(int ix=-1;ix<=1;ix++){
        vec2 id=floor(q)+vec2(ix,iy);
        float seed=randCell(id+23.),kind=randCell(id+7.);
        float radius=.071+.385*pow(randCell(id+98.),1.7);
        vec2 v=rot(TAU*seed)*(q-id-vec2(randCell(id+5.),randCell(id+71.)))/radius;
        if(dot(v,v)>2.9)continue;
        float d,textureValue=.0;
        float scaleNoise=stone(v*5.+23.*seed);
        if(kind<.23){
            vec2 s=v*vec2(1.,1.10+1.05*seed);
            float angle=atan(s.y,s.x),r=length(s);
            float exterior=1.+.055*cos(5.*angle+.1)+.044*(scaleNoise-.5);
            float lumen=.17+.06*seed+.031*cos(5.*angle);
            d=max(r-exterior,lumen-r);
            textureValue=.057*cos(angle*31.+r*2.)*smoothstep(.65,.98,r)
                        -.21*exp(-abs(r-lumen)*11.);
        }else if(kind<.61){
            // A partially sectioned ossicle has a rectangular, often oblique outline.
            vec2 s=v;s.x+=.24*s.y;
            float height=.34+.31*seed;
            d=max(abs(s.x)-.92+.12*abs(s.y),abs(s.y)-height+.083*s.x*s.x);
            d=max(d,dot(s,vec2(.61,.79))-.76);
            float tunnel=abs(s.y+.16*s.x+.045*seed);
            if(kind>.38)d=max(d,.033+.033*s.x*s.x-tunnel);
            textureValue=.051*cos(s.x*36.+scaleNoise*1.8)*smoothstep(.1,.57,abs(s.y));
        }else if(kind<.82){
            float oval=length((v-vec2(0.,.69))*vec2(.80,1.));
            d=max(abs(oval-.93)-(.055+.055*seed),abs(v.x)-(.62+.37*seed));
            textureValue=.045*cos(oval*121.);
        }else{
            float a=atan(v.y,v.x);
            d=length(v)-(.45+.22*sin(3.*a+seed)+.081*cos(4.*a));
        }
        if(seed<.56)d=max(d,v.x+.34*v.y-.14-.81*seed);
        d+=.088*(scaleNoise-.5);
        float aa=clamp(pixel()*scale/radius,.014,.27);
        vec3 calcite=mix(vec3(.53,.462,.332),vec3(.88,.834,.711),.27+.48*scaleNoise+.18*seed);
        calcite+=textureValue+.065*(rough-.5);
        calcite*=.76+.24*smoothstep(-.011,-.003,-d)+.08*stone(v*3.5);
        float weather=exp(-max(0.,-d)*9.);
        calcite=mix(calcite,vec3(.421,.34,.229),.47*weather);
        mud=mix(mud,calcite,inside(d,aa)*contrast);
    }
    return mud;
}
float outline(vec2 p){
    return max(max(abs(p.x)-1.07,abs(p.y)-.736),max(p.x+.76*p.y-1.20,-p.x-.53*p.y-1.23))
        +.088*(stone(p*11.)-.5)+.022*(stone(p*51.)-.5);
}
vec3 study(vec2 uv){
    vec2 p=rot(-.25)*(uv-vec2(-.028,.085))/vec2(1.075,.775);
    float edge=outline(p),grit=stone(p*121.);
    vec3 bg=vec3(.29,.282,.264)*(.96+.055*field(uv*43.));
    bg*=1.-.52*exp(-max(0.,outline(p+vec2(-.02,.23)))*11.);
    float base=outline(p+vec2(.036,.166));
    float fracture=stone(p*vec2(37.,22.));
    vec3 rough=mix(vec3(.225,.225,.209),vec3(.637,.600,.524),.62*fracture+.38*grit);
    vec3 result=mix(bg,rough*(.55+.29*grit),inside(base,pixel()));
    if(edge>.005)return result;
    float carbonate=stone(p*8.);
    vec3 matrix=mix(vec3(.132,.138,.138),vec3(.30,.291,.268),carbonate);
    matrix+=.080*(grit-.5);
    matrix=bioclasts(p+4.,28.,matrix,.41);
    matrix=bioclasts(p+3.,11.,matrix,.69);
    vec2 bed=rot(.15)*p;
    // Patchy packing leaves lenses of plain micrite between concentrations.
    float pack=.53+.40*smoothstep(.19,.72,stone(bed*vec2(1.9,4.7)));
    matrix=bioclasts(p+vec2(.36,.17),4.8,matrix,pack);
    float seam=abs(p.y+.37*p.x+.46+.061*stone(p*7.));
    matrix+=vec3(.13,.122,.106)*exp(-seam*310.);
    matrix+=vec3(.062,.064,.065)*exp(-pow(abs(uv.y-.48*uv.x+.081)*3.4,4.));
    float broken=max(smoothstep(-.032,0.,edge+.022*(grit-.5)),
                     smoothstep(.95,1.07,-p.x+.12*p.y+.13*(carbonate-.5)));
    matrix=mix(matrix,rough*(.80+.40*grit),broken);
    return mix(result,matrix,inside(edge,pixel()));
}

void main() {
    vec2 p = (2.0 * gl_FragCoord.xy - uResolution) / min(uResolution.x, uResolution.y);
    // Two diagonally staggered samples soften subpixel grain and crystal boundaries.
    vec2 offset = vec2(0.28, -0.19) * pixel();
    vec3 rgb = (study(p - offset) + study(p + offset)) * 0.5;
    fragColor = vec4(clamp(rgb, 0.0, 1.0), 1.0);
}
