#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-02-overlapping-bud-scales
// Horse-chestnut twig | imbricate resinous scales over a stout terminal bud.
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
float cross2(vec2 a,vec2 b){return a.x*b.y-a.y*b.x;}
float pixel(){return 2./min(uResolution.x,uResolution.y);}
vec2 viewport(){return (2.*gl_FragCoord.xy-uResolution)*(.5*pixel());}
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
void triangle(inout Hit h,vec2 p,Vertex a,Vertex b,Vertex c,float id,float seed){
    vec2 ab=b.pos.xy-a.pos.xy,ac=c.pos.xy-a.pos.xy;
    float det=cross2(ab,ac);
    if(abs(det)<1e-8)return;
    vec2 ap=p-a.pos.xy;
    float u=cross2(ap,ac)/det,v=cross2(ab,ap)/det,w=1.-u-v;
    if(min(w,min(u,v))<0.)return;
    float z=w*a.pos.z+u*b.pos.z+v*c.pos.z;
    if(z<=h.z)return;
    vec3 n=normalize(cross(b.pos-a.pos,c.pos-a.pos))*sign(det);
    h=Hit(z,n,w*a.uv+u*b.uv+v*c.uv,id,seed);
}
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

float envelope(float y){
    float t=sat((y+.22)/1.065);
    return .322*pow(max(.0001,sin(PI*t)),.67)*(1.27-.60*t);
}
Vertex bract(float u,float t,float angle,float base,float tip,float width,float rank){
    float y=mix(base,tip,t);
    float a=angle+u*width*(.18+.82*pow(max(.0001,sin(PI*t)),.60));
    float margin=pow(abs(u),3.);
    float irregular=.004*sin(angle*2.+4.*t)*sin(PI*t)+.003*sin(7.*u+angle)*t;
    float r=irregular+envelope(y)+.015+.023*rank+.017*t*t;
    r+=.010*(1.-abs(u))+.006*margin;
    return Vertex(vec3(.08*y+r*sin(a),y,r*cos(a)),vec2(u,t));
}
Hit intersectBud(vec2 p){
    Hit h=blank();
    if(p.y<-.19||p.y>.86||abs(p.x)>.41)return h;
    // A central folded bud fills the openings between the outer cups.
    float r=envelope(p.y),x=p.x-.08*p.y;
    if(abs(x)<r){
        float z=sqrt(max(.0,r*r-x*x));
        h=Hit(z,normalize(vec3(x,.06,z)),vec2(x/r,p.y),2.,.6);
    }
    for(int i=0;i<11;i++){
        float rank=float(i)/10.;
        float base=mix(.30,-.225,rank);
        float tip=mix(.844,.14,rank)+.035*sin(float(i)*2.42);
        if(p.y<base||p.y>tip)continue;
        float az=float(i)*2.40+.32;
        float t=(p.y-base)/(tip-base);
        float width=mix(.85,1.26,rank);
        // Each row intersects only one strip of the scale's surface mesh.
        float lo=floor(t*13.)/13.,hi=min(1.,lo+1./13.);
        for(int j=0;j<12;j++){
            float u=-1.+float(j)/6.,v=u+1./6.;
            Vertex a=bract(u,lo,az,base,tip,width,rank),b=bract(v,lo,az,base,tip,width,rank);
            Vertex c=bract(v,hi,az,base,tip,width,rank),d=bract(u,hi,az,base,tip,width,rank);
            triangle(h,p,a,b,c,3.,rank);triangle(h,p,a,c,d,3.,rank);
        }
    }
    return h;
}
vec3 renderBud(vec2 uv){
    vec2 p=mat2(.984,-.178,.178,.984)*uv;
    vec3 bg=backdrop(uv,vec3(.14,.135,.15),vec3(.68,.62,.50),5.);
    Hit h=blank();
    tube(h,p,vec3(-.103,-1.65,-.025),vec3(-.008,-.12,0),.159,.132,1.,0.);
    tube(h,p,vec3(-.027,-.40,-.06),vec3(-.18,-.285,-.12),.070,.031,1.,.5);
    tube(h,p,vec3(-.177,-.285,-.12),vec3(-.214,-.20,-.11),.036,.002,2.,.4);
    Hit scales=intersectBud(p);
    if(scales.z>h.z)h=scales;
    if(h.id==0.)return bg;
    if(h.id<1.5){
        float fibers=fbm(vec2(p.x*74.,p.y*9.));
        vec3 wood=mix(vec3(.27,.211,.16),vec3(.55,.45,.31),fibers);
        // Leaf scar and seven vascular bundle scars are inset into the twig.
        vec2 scar=(p-vec2(-.035,-.39))/vec2(.098,.077);
        float d=length(vec2(scar.x*(1.-.27*scar.y),scar.y+.22*scar.x*scar.x))-1.+.053*(fbm(p*66.)-.5);
        float scarMask=(1.-smoothstep(-.04,.04,d))*step(0.,h.z);
        float cork=fbm(scar*vec2(18.,13.));
        wood=mix(wood,vec3(.61,.47,.34)*(.62+.68*cork),scarMask);
        wood*=1.-.17*gauss((d+.02)/.06);
        float collar=gauss((p.y+.235+.036*cos(10.*p.x))/.010);
        wood*=1.-.23*collar;
        for(int j=0;j<7;j++){
            float a=-1.23+.41*float(j);
            float mark=length((scar-vec2(.68*sin(a),-.52*cos(a)+.043*sin(14.*a)))*vec2(1.,1.38));
            wood*=1.-.45*(1.-smoothstep(.045,.10,mark))*scarMask;
        }
        return lit(wood,h.normal,.045,17.);
    }
    float u=h.uv.x,t=h.uv.y,edge=smoothstep(.79,1.,abs(u));
    float line=fbm(vec2(u*24.+.8*t,t*3.)+h.seed*37.);
    float striation=fbm(vec2(u*64.+1.25*sin(4.*t+h.seed),t*7.)+h.seed*91.);
    float skinGrain=fbm(p*85.);
    vec3 shell=mix(vec3(.235,.071,.037),vec3(.59,.254,.108),.30+.43*t+.24*line);
    shell*=.68+.32*smoothstep(.0,.62,t);
    shell=mix(shell,vec3(.57,.31,.158),.72*edge);
    shell+=.029*sin(17.*u+.8*t)*smoothstep(.2,.7,t);
    shell+=vec3(.058,.038,.025)*(striation-.5)+.030*(skinGrain-.5);
    shell*=1.-.20*gauss((abs(u)-.94)/.043);
    shell+=vec3(.105,.067,.041)*smoothstep(.962,.998,abs(u));
    vec3 n=h.normal;
    if(h.id>2.5){
        float rank=h.seed,i=rank*10.;
        float base=mix(.30,-.225,rank),tip=mix(.844,.14,rank)+.035*sin(i*2.42);
        float az=i*2.4+.32,width=mix(.85,1.26,rank);
        vec3 du=bract(u+.002,t,az,base,tip,width,rank).pos-bract(u-.002,t,az,base,tip,width,rank).pos;
        vec3 dt=bract(u,min(t+.002,1.),az,base,tip,width,rank).pos-bract(u,max(0.,t-.002),az,base,tip,width,rank).pos;
        n=normalize(cross(du,dt));n*=sign(n.z);
    }
    n=normalize(n+vec3(.069*(striation-.5),.044*(skinGrain-.5),0.));
    return lit(shell,n,.20+.23*striation,41.)+.22*pow(max(dot(n,normalize(vec3(-.55,.63,1.49))),0.),110.);
}
void main(){
    vec2 p=viewport()*.97;
    vec3 c=.5*(renderBud(p+pixel()*vec2(-.24,.18))+renderBud(p+pixel()*vec2(.24,-.18)));
    fragColor=vec4(c,1.);
}
