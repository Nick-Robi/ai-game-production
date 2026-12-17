#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-04-tendril-coiling-around-a-support
// Cucurbit tendril | contracting free coil and a fixed contact helix on a twig.
// uResolution: viewport in pixels. No optional uniforms.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;

const float PI=3.14159265;
const float TAU=6.28318531;
float sat(float x){return clamp(x,0.,1.);}
float hash(vec2 p){
    vec3 q=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
float noise2(vec2 p){
    vec2 i=floor(p),f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float fbm(vec2 p){
    mat2 turn=mat2(.8,.6,-.6,.8);
    return .55*noise2(p)+.27*noise2(turn*p*2.13+5.)
         +.13*noise2(p*4.57-9.)+.05*noise2(turn*p*9.12);
}
float gauss(float x){return exp(-x*x);}
float pixel(){return 2./min(uResolution.x,uResolution.y);}
vec2 viewport(){return (2.*gl_FragCoord.xy-uResolution)*(.5*pixel());}
float cover(float d){return 1.-smoothstep(-pixel()*.65,pixel()*.65,d);}
// All primitives are intersected along the camera's z axis. Shading uses the
// foremost intersection, including across separate whorls and branch junctions.
struct Hit { float z; vec3 normal; vec2 uv; float id; float seed; };
Hit blank(){return Hit(-100.,vec3(0,0,1),vec2(0),0.,0.);}
void tube(inout Hit h,vec2 p,vec3 a,vec3 b,float ra,float rb,float id,float seed){
    vec3 ba=b-a;
    float length3=max(length(ba),1e-7);
    vec3 along=ba/length3;
    vec3 w=vec3(p-a.xy,0.);
    float fromA=dot(w,along);
    float taper=(rb-ra)/length3;
    float r=ra+taper*fromA;
    vec3 transverse=w-along*fromA;
    vec3 ray=vec3(0,0,1)-along*along.z;
    float slope=taper*along.z;
    float A=dot(ray,ray)-slope*slope;
    float B=dot(transverse,ray)-r*slope;
    float C=dot(transverse,transverse)-r*r;
    float disc=B*B-A*C;
    if(disc>=0. && A>.00001){
        float dz=(-B+sqrt(disc))/A;
        float s=fromA+dz*along.z;
        if(s>=0. && s<=length3 && a.z+dz>h.z){
            vec3 local=w+vec3(0,0,dz)-along*s;
            vec3 n=normalize(local-along*(ra+taper*s)*taper);
            h=Hit(a.z+dz,n,vec2(s/length3,atan(n.x,n.z)),id,seed);
        }
    }
    for(int i=0;i<2;i++){
        vec3 center=i==0?a:b; float radius=i==0?ra:rb;
        vec2 off=p-center.xy;
        float cap=radius*radius-dot(off,off);
        if(cap<=0.)continue;
        float dz=sqrt(cap);
        vec3 normal=vec3(off,dz)/max(radius,1e-8);
        float axial=dot(normal,along);
        if((i==0 && axial>0.)||(i==1 && axial<0.))continue;
        if(center.z+dz>h.z)h=Hit(center.z+dz,normal,vec2(float(i),atan(normal.x,normal.z)),id,seed);
    }
}
struct Vertex { vec3 pos; vec2 uv; };
vec3 backdrop(vec2 p,vec3 dark,vec3 light,float seed){
    // Defocused canopy gaps and out-of-focus branches at two depth planes.
    vec2 q=mat2(.8,.6,-.6,.8)*p+seed;
    float shade=.48*noise2(q*1.25)+.34*noise2(p*2.7-seed)+.18*noise2(q*5.3+6.);
    vec3 c=mix(dark,light,smoothstep(.25,.77,shade));
    for(int i=0;i<8;i++){
        float k=float(i),r=hash(vec2(k,seed));
        float x=-1.9+.48*k+.37*r+(.18-r*.59)*p.y+.026*sin(4.*p.y+k);
        c=mix(c,dark,.22*gauss((p.x-x)/(.027+.073*r)));
    }
    vec2 grid=q*3.1,cell=floor(grid);
    vec2 d=fract(grid)-.24-.50*vec2(hash(cell),hash(cell+13.));
    float bokeh=1.-smoothstep(.085,.215,length(d));
    c+=vec3(.078,.075,.049)*bokeh*smoothstep(.52,.90,hash(cell+9.))*(.35+.65*shade);
    return c;
}
vec3 lit(vec3 albedo,vec3 n,float gloss,float power){
    vec3 key=normalize(vec3(-.57,.68,.62));
    float diffuse=max(dot(n,key),0.);
    float sky=.45+.16*n.y;
    float spec=pow(max(dot(n,normalize(key+vec3(0,0,1))),0.),power);
    return albedo*(sky+vec3(.66,.59,.49)*diffuse+.10*max(-n.x,0.))
          +vec3(1.,.91,.73)*gloss*spec;
}

vec3 reed(float y){return vec3(.285+.15*y+.020*sin(3.*y),y,-.024+.028*y);}
vec3 vine(float y){return vec3(-.66+.14*y+.082*sin(2.9*y),y,.10-.10*y);}
vec3 grip(float t){
    float y=-.28+.97*t;
    float a=-1.68+TAU*(2.75*t+.45*t*t);
    float r=.106-.019*y+.016-.007*t;
    vec3 p=reed(y)+vec3(r*sin(a),-.019*cos(a),r*cos(a));
    p.x-=.098*smoothstep(.91,1.,t); p.y+=.045*smoothstep(.89,1.,t);
    return p;
}
vec3 bridge(float t){
    vec3 a=vine(-.38)+vec3(.032,.0,.035),b=grip(0.);
    vec3 p=mix(a,b,t);
    // The free length coils into a small spring before the contact turns.
    float loop=TAU*(3.2*t+.16),radius=.078*pow(max(0.,sin(PI*t)),1.2);
    p.y+=.11*sin(PI*t)+radius*sin(loop);
    p.x+=radius*.89*cos(loop);
    p.z+=radius*cos(loop)*(1.-2.*smoothstep(.43,.57,t));
    return p;
}
vec3 leaf(vec3 bg,vec2 p,vec2 base,float tilt,float size){
    vec2 q=(p-base)/size; q=mat2(cos(tilt),-sin(tilt),sin(tilt),cos(tilt))*q;
    float t=q.y;
    float width=(.41+.12*cos(t*3.))*pow(max(.0,sin(PI*sat(t+.10))),.82);
    width+=.11*gauss((t-.26)/.086)+.072*gauss((t-.57)/.089);
    width*=1.-.34*smoothstep(.48,.91,t);
    width+=.010*sin(t*145.);
    float d=max(abs(q.x)-width,max(-t-.042,t-.90));
    float v=abs(q.x);
    float veins=gauss(q.x/.010);
    for(int j=0;j<5;j++){
        float rib=.027+.15*float(j)+.50*v+.51*v*v;
        veins+=.65*gauss((t-rib)/.009)*smoothstep(.05,.13,v);
    }
    float cells=fbm(q*48.);
    vec3 green=mix(vec3(.128,.245,.105),vec3(.37,.51,.186),cells*.52+.38*(q.x+.5));
    green+=vec3(.13,.13,.064)*min(1.,veins);
    return mix(bg,green,cover(d*size));
}
Hit plant(vec2 p){
    Hit h=blank();
    for(int i=0;i<19;i++){
        float y=-1.8+.2*float(i),v=y+.2;
        tube(h,p,reed(y),reed(v),.106-.019*y,.106-.019*v,1.,0.);
        tube(h,p,vine(y),vine(v),.056-.010*y,.056-.010*v,2.,0.);
    }
    vec3 node=vine(-.38);
    // A swollen node carries the petiole and gradually narrows into the tendril.
    tube(h,p,vine(-.435),node,.057,.071,2.,0.);
    tube(h,p,node,vine(-.320),.071,.057,2.,0.);
    tube(h,p,node+vec3(.019,0,.037),bridge(.055),.031,.024,3.,0.);
    tube(h,p,node,node+vec3(-.33,.38,.03),.041,.018,2.,0.);
    tube(h,p,vine(.40),vine(.40)+vec3(.20,.23,-.17),.031,.012,2.,0.);
    for(int i=0;i<92;i++){
        float t=float(i)/92.,v=float(i+1)/92.;
        tube(h,p,grip(t),grip(v),.019-.009*t,.019-.009*v,3.,t);
        tube(h,p,bridge(t),bridge(v),.025-.006*t,.025-.006*v,3.,t);
    }
    return h;
}
vec3 scene(vec2 p){
    vec3 bg=backdrop(p,vec3(.086,.155,.114),vec3(.60,.67,.371),12.);
    bg=leaf(bg,p,vine(-.38).xy+vec2(-.33,.38),.63,.71);
    bg=leaf(bg,p,vine(.40).xy+vec2(.20,.23),-.77,.52);
    Hit h=plant(p);
    if(h.id==0.)return bg;
    float arc=h.uv.y;
    if(h.id==1.){
        float fiber=fbm(vec2(15.*arc+1.3*sin(p.y*3.)+.29*noise2(p*21.),p.y*6.3));
        vec3 wood=mix(vec3(.30,.205,.126),vec3(.67,.49,.285),fiber);
        // Trace the winding tendril's shadow on the support below each turn.
        float shadow=0.;
        for(int i=0;i<40;i++){
            vec3 q=grip(float(i)/39.);
            shadow=max(shadow,gauss(length((p-q.xy-vec2(.011,-.016))*vec2(1.,1.25))/.034)*smoothstep(-.01,.09,q.z-h.z+.06));
        }
        return lit(wood,h.normal,.045,21.)*(1.-.38*shadow);
    }
    float groove=fbm(vec2(arc*16.,p.y*8.));
    vec3 green=h.id==2.?mix(vec3(.195,.34,.115),vec3(.40,.51,.195),groove):
                         mix(vec3(.43,.55,.152),vec3(.66,.73,.30),groove);
    return lit(green,h.normal,.13,29.)+.048*pow(1.-abs(h.normal.z),2.);
}
void main(){
    vec2 p=viewport()*.91;
    fragColor=vec4(.5*(scene(p+pixel()*.21)+scene(p-pixel()*.21)),1.);
}
