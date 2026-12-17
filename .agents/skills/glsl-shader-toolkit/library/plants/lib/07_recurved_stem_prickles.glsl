#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-07-recurved-stem-prickles
// Rose cane | laterally flattened, recurved prickles inserted into the outer stem.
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

vec3 axis(float y){return vec3(-.09+.22*y+.054*sin(2.8*y),y,.032*cos(y*3.));}
float radius(float y){return .161-.019*y+.013*gauss((y-.54)/.09);}
Vertex horn(vec3 base,float az,float t,float a,float size){
    vec3 radial=vec3(sin(az),0.,cos(az)),lateral=vec3(cos(az),0.,-sin(az));
    float reach=.43*t-.123*t*t*t;
    float y=.069*sin(PI*t)*sin(PI*t)-.176*t*t;
    float down=.069*PI*sin(2.*PI*t)-.352*t;
    float outSlope=.43-.369*t*t;
    vec3 across=normalize(vec3(0,outSlope,0)-down*radial);
    float taper=pow(1.-t,1.26);
    // Broad insertion hugs the cylindrical epidermis at both tangential edges.
    float breadth=.105*taper*(1.-.44*t);
    vec3 point=base+size*(radial*(reach-.036*pow(sin(a),2.)*taper)+vec3(0,y,0)
                          +across*(.146*taper*cos(a))+lateral*(breadth*sin(a)));
    return Vertex(point,vec2(t,a));
}
Hit rose(vec2 p){
    Hit h=blank();
    for(int i=0;i<16;i++){
        float y=-1.8+.23*float(i),v=y+.23;
        tube(h,p,axis(y),axis(v),radius(y),radius(v),1.,0.);
    }
    vec3 node=axis(.56);
    tube(h,p,node,vec3(.36,.72,-.11),.060,.030,1.,.6);
    tube(h,p,vec3(.36,.72,-.11),vec3(.60,.81,-.14),.030,.012,1.,.7);
    for(int i=0;i<8;i++){
        float j=float(i),y=-1.04+.294*j+.075*sin(4.7*j);
        float a=1.38+2.40*j;
        float size=.72+.53*hash(vec2(j,17.));
        vec3 base=axis(y)+vec3(sin(a),0,cos(a))*(radius(y)-.044);
        if(abs(p.y-y)>.25*size||abs(p.x-base.x)>.42*size)continue;
        for(int k=0;k<12;k++){
            float t=float(k)/12.,v=float(k+1)/12.;
            for(int m=0;m<10;m++){
                float l=float(m)*TAU/10.,r=float(m+1)*TAU/10.;
                Vertex q=horn(base,a,t,l,size),b=horn(base,a,v,l,size);
                Vertex c=horn(base,a,v,r,size),d=horn(base,a,t,r,size);
                triangle(h,p,q,b,c,2.,j);triangle(h,p,q,c,d,2.,j);
            }
        }
    }
    return h;
}
vec3 leaflet(vec3 bg,vec2 p,vec2 base,float az,float size){
    vec2 q=mat2(cos(az),-sin(az),sin(az),cos(az))*(p-base)/size;
    float t=sat(q.y);
    float teeth=.023*(fract(t*13.)-.5);
    float w=.235*pow(max(.0001,sin(PI*t)),.81)*(1.21-.54*t)+teeth;
    float d=max(abs(q.x)-w,max(-q.y,q.y-1.));
    float veins=gauss(q.x/.009)+.32*gauss((fract((q.y-.66*abs(q.x))*8.+.5)-.5)/.063);
    vec3 green=mix(vec3(.132,.246,.139),vec3(.37,.45,.224),.45+.22*sign(q.x)+.26*fbm(q*11.));
    return mix(bg,green+.065*veins,cover(d*size));
}
vec3 roseColor(vec2 p){
    vec3 bg=backdrop(p,vec3(.142,.166,.119),vec3(.65,.618,.441),28.);
    bg=leaflet(bg,p,vec2(.40,.74),-.03,.36);
    bg=leaflet(bg,p,vec2(.43,.75),1.99,.34);
    bg=leaflet(bg,p,vec2(.55,.80),1.22,.44);
    Hit h=rose(p);
    if(h.id==0.)return bg;
    if(h.id==1.){
        float fiber=fbm(vec2(h.uv.y*21.,p.y*9.));
        float blush=fbm(p*6.)+.19*h.normal.x;
        vec3 green=mix(vec3(.30,.379,.159),vec3(.58,.585,.274),fiber);
        green=mix(green,vec3(.55,.263,.179),smoothstep(.49,.78,blush)*.72);
        return lit(green,h.normal,.14,33.);
    }
    float t=h.uv.x,a=h.uv.y;
    float fiber=fbm(vec2(a*9.+.44*sin(t*9.),t*11.)+h.seed*21.);
    vec3 base=mix(vec3(.39,.178,.126),vec3(.63,.337,.218),fiber);
    base=mix(base,vec3(.37,.238,.153),smoothstep(.70,.99,t));
    base=mix(vec3(.39,.349,.163),base,smoothstep(.0,.19,t)*.78+.22);
    float j=h.seed, y=-1.04+.294*j+.075*sin(4.7*j), az=1.38+2.40*j;
    float size=.72+.53*hash(vec2(j,17.));
    vec3 origin=axis(y)+vec3(sin(az),0,cos(az))*(radius(y)-.044);
    vec3 da=horn(origin,az,t,a+.003,size).pos-horn(origin,az,t,a-.003,size).pos;
    vec3 dt=horn(origin,az,min(.9999,t+.003),a,size).pos-horn(origin,az,max(.0,t-.003),a,size).pos;
    vec3 n=normalize(cross(da,dt));n*=sign(n.z);
    vec3 barkNormal=normalize(vec3(p.x-axis(p.y).x,0.,max(.001,h.z-axis(p.y).z)));
    n=normalize(mix(barkNormal,n,smoothstep(.06,.25,t)));
    n=normalize(n+vec3(.023*(fiber-.5),0.,0.));
    return lit(base,n,.13,38.);
}
void main(){
    vec2 p=viewport()*.89;
    fragColor=vec4(.5*(roseColor(p+pixel()*vec2(-.22,.19))+roseColor(p-pixel()*vec2(-.22,.19))),1.);
}
