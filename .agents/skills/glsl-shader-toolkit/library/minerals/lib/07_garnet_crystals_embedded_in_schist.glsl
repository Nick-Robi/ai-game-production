#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-minerals-lib-07-garnet-crystals-embedded-in-schist
// Garnet crystals embedded in schist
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

// Intersect the viewing line (x,y,z) with n·point <= offset.
// Upper and lower bounds on z retain the nearest visible facet.
void clipPlane(vec2 xy,vec3 n,float offset,inout float top,inout float bottom,inout vec3 face) {
    float room=offset-dot(xy,n.xy);
    if(abs(n.z)<.00001) { if(room<0.) bottom=10000.; }
    else if(n.z>0.) {
        float z=room/n.z;
        if(z<top) {top=z;face=n;}
    } else bottom=max(bottom,room/n.z);
}

const vec3 gems[9]=vec3[9](vec3(-.41,.07,.183),vec3(.40,.29,.137),vec3(.24,-.36,.084),
    vec3(-.92,-.24,.10),vec3(.85,.08,.055),vec3(-.19,.44,.046),vec3(.03,-.21,.043),
    vec3(-.70,.38,.064),vec3(.58,-.34,.074));
float stream(vec2 p){
    float beds=p.y+.087*sin(3.2*p.x+.4)+.039*sin(8.2*p.x);
    for(int i=0;i<9;i++){
        vec2 s=(p-gems[i].xy)/gems[i].z;
        beds-=gems[i].z*.79*s.y/(.80+.67*dot(s/vec2(1.61,1.),s/vec2(1.61,1.)));
    }
    return beds;
}
float edge(vec2 p){
    return max(abs(p.y+.12*sin(2.7*p.x))-.67,p.x+.43*abs(p.y+.07)-1.25)
        +.098*(stone(p*9.)-.5)+.042*(stone(p*48.)-.5);
}
float hostHeight(vec2 p){
    float b=stream(p),bend=stone(p*7.);
    vec2 s=vec2(p.x,b);
    float grain=stone(s*vec2(4.2,25.));
    float leaf=field(s*vec2(14.,106.)+vec2(0.,1.3*bend));
    float quartz=smoothstep(.56,.77,grain+.059*cos(b*85.));
    return .032*grain+.010*leaf+.012*bend+.018*quartz
        +.010*field(rot(.39)*p*vec2(41.,95.))-.065*smoothstep(-.07,.005,edge(p));
}
vec3 study(vec2 uv){
    vec2 p=rot(-.31)*(uv-vec2(.0,.05));
    float margin=edge(p);
    vec3 floorCol=vec3(.26,.253,.229)*(.92+.10*field(uv*38.));
    float shadow=exp(-max(0.,edge(p+vec2(.011,.16)))*13.);
    floorCol*=1.-.49*shadow;
    float underside=edge(p+vec2(.027,.104));
    float bed=stream(p), bend=stone(p*7.);
    vec2 schist=vec2(p.x,bed);
    float coarse=stone(schist*vec2(4.2,25.));
    float leaf=field(schist*vec2(14.,106.)+vec2(0.,1.3*bend));
    float mica=field(schist*vec2(58.,163.)+.36*coarse);
    float quartz=smoothstep(.56,.77,coarse+.059*cos(bed*85.));
    float terrain=hostHeight(p);
    float e=.0043;
    vec2 gradient=vec2(hostHeight(p+vec2(e,0.))-hostHeight(p-vec2(e,0.)),
                       hostHeight(p+vec2(0.,e))-hostHeight(p-vec2(0.,e)))/(2.*e);
    vec3 hostN=normalize(vec3(-rot(.31)*gradient,1.));
    vec3 lamp=normalize(vec3(-.42,.66,.70));
    float reflectance=pow(max(0.,dot(hostN,normalize(lamp+vec3(.27*sin(uTime),.02,1.)))),11.);
    vec3 host=mix(vec3(.226,.238,.23),vec3(.63,.615,.54),.68*quartz+.28*coarse);
    host*=.46+.56*max(0.,dot(hostN,lamp));
    host+=vec3(.31,.31,.29)*reflectance*(.10+.73*smoothstep(.44,.70,mica));
    vec3 result=mix(floorCol,host*(.37+.12*leaf),inside(underside,pixel()));
    result=mix(result,host,inside(margin,pixel()));
    if(margin>-.002)return result;
    for(int i=0;i<9;i++){
        vec2 rel=p-gems[i].xy;float r=gems[i].z;
        if(length(rel)>1.43*r)continue;
        float b=.36+float(i)*1.79;
        vec3 ax=normalize(vec3(cos(b),sin(b),.33+.66*fract(.58*float(i)+.22)));
        vec3 ay=normalize(cross(vec3(-.32,.57,.78),ax));
        mat3 basis=mat3(ax,ay,cross(ax,ay));
        float hi=4.,lo=-4.;vec3 face=ax;
        for(int j=0;j<3;j++)for(int h=0;h<4;h++){
            vec3 plane=normalize(basis[j]*(h<2?1.:-1.)+basis[(j+1)%3]*(h%2==0?1.:-1.));
            clipPlane(rel,plane,r,hi,lo,face);
        }
        // Subordinate {211} faces truncate the vertices of the {110} form.
        for(int j=0;j<3;j++)for(int h=0;h<8;h++){
            vec3 weights=vec3(h%2==0?1.:-1.,(h/2)%2==0?1.:-1.,h<4?1.:-1.);
            weights[j]*=2.;
            clipPlane(rel,normalize(basis*weights),r*1.092,hi,lo,face);
        }
        float buried=.39*r+.032-.16*rel.y+.12*rel.x;
        float above=hi-buried-terrain+.061-.021*leaf-.017*coarse;
        if(hi<lo||above<=0.)continue;
        float depth=(hi-lo)/r;
        vec3 ray=refract(vec3(0,0,-1),face,1./1.80);
        float cloud=stone((rel+(hi-lo)*.43*ray.xy)*43.);
        vec3 body=vec3(.52,.15,.13)*exp(-depth*vec3(.42,1.45,1.71));
        body+=vec3(.12,.033,.021)*pow(abs(cloud),2.);
        float split=abs(rel.x-.60*rel.y+.015*stone(rel*66.)-.32*r);
        body+=vec3(.13,.046,.034)*exp(-split*260.)*cloud;
        vec3 ref=reflect(vec3(0,0,-1),face);
        float broad=.077*max(0.,dot(face,normalize(vec3(-.39,.71,.73))));
        body+=vec3(broad,broad*.78,broad*.73);
        float pane=exp(-pow(abs((ref.x+.30*ref.y+.42*sin(uTime)-.03)*2.6),4.))
                    *smoothstep(-.44,.25,ref.y);
        body+=vec3(.48,.396,.373)*pane*(.40+.60*pow(abs(1.-face.z),2.));
        body*=.66+.33*smoothstep(0.,.035,above);
        result=mix(result,body,smoothstep(0.,.009,above));
    }
    return result;
}

void main() {
    vec2 p = (2.0 * gl_FragCoord.xy - uResolution) / min(uResolution.x, uResolution.y);
    // Two diagonally staggered samples soften subpixel grain and crystal boundaries.
    vec2 offset = vec2(0.28, -0.19) * pixel();
    vec3 rgb = (study(p - offset) + study(p + offset)) * 0.5;
    fragColor = vec4(clamp(rgb, 0.0, 1.0), 1.0);
}
