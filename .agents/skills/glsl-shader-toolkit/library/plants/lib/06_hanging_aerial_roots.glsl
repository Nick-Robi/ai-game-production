#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-06-hanging-aerial-roots
// Banyan | descending adventitious roots, branching rootlets and pale growing tips.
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

vec3 branch(float x){
    return vec3(x,.58+.19*x+.12*sin(x*2.7)+.03*cos(6.*x),.11*sin(2.1*x));
}
float diameter(float x){return .132-.043*x+.016*cos(4.*x);}
vec3 hanging(vec3 base,float t,float len,float seed){
    float a=seed*TAU;
    float flex=.021*sin(6.*t+a)+.012*sin(13.*t+a);
    // Strongest curvature is at the insertion. The growing end hangs freely.
    return base+vec3(.056*(1.-exp(-8.*t))*sin(a)+t*(.102*cos(a)+flex),
                     -len*t,.044*sin(3.4*t+a)*t);
}
Hit fig(vec2 p){
    Hit h=blank();
    for(int i=0;i<22;i++){
        float x=-1.9+.18*float(i),v=x+.18;
        tube(h,p,branch(x),branch(v),diameter(x),diameter(v),1.,0.);
    }
    vec3 fork=branch(-.46);
    tube(h,p,fork,vec3(-.17,1.0,-.18),.096,.049,1.,.5);
    tube(h,p,vec3(-.17,1.0,-.18),vec3(.07,1.36,-.22),.049,.023,1.,.6);
    for(int cluster=0;cluster<8;cluster++){
        float j=float(cluster),x=-1.09+.316*j+.147*sin(j*4.7);
        float large=hash(vec2(j,17.));
        for(int k=0;k<5;k++){
            float seed=hash(vec2(j,k)+14.);
            if(k>1 && seed<.22)continue;
            float bx=x+.175*(seed-.5);
            if(abs(p.x-bx)>.28)continue;
            vec3 base=branch(bx);
            float offset=.82*(hash(vec2(j,k)+5.)-.5);
            base.z+=diameter(bx)*offset;
            base.y-=diameter(bx)*sqrt(1.-offset*offset)*.91;
            float len=.24+(.43+.90*large)*(.35+.71*seed);
            if(k==0)len+=.25;
            if(p.y>base.y+.06||p.y<base.y-len-.04)continue;
            float r=(k==0?.011+.017*large:.004)+.007*seed;
            // Each ray tests only the segments near its own vertical position.
            float at=sat((base.y-p.y)/len);
            int index=int(min(18.,floor(at*19.)));
            for(int s=-1;s<=1;s++){
                float t=clamp(float(index+s)/19.,0.,1.),u=min(1.,t+1./19.);
                vec3 a=hanging(base,t,len,seed),b=hanging(base,u,len,seed);
                float ra=r*(1.-.85*t)+.011*exp(-t*23.);
                float rb=r*(1.-.85*u)+.011*exp(-u*23.);
                tube(h,p,a,b,ra,rb,2.,t+seed*.015);
            }
            if(k>1)continue;
            for(int s=0;s<6;s++){
                float t=.15+.12*float(s)+.10*hash(vec2(s,j)+seed);
                vec3 a=hanging(base,t,len,seed);
                float side=mod(float(s+k),2.)*2.-1.;
                vec3 b=a+vec3(side*(.018+.032*seed),-.049,.014);
                vec3 end=b+vec3(.012*side,-.058-.064*seed,.009);
                vec3 mid=mix(a,b,.5)+vec3(.005*side,.006,0.);
                tube(h,p,a,mid,.0048,.0039,3.,t);
                tube(h,p,mid,b,.0039,.003,3.,t);
                vec3 elbow=mix(b,end,.46)+vec3(side*.004,.004,0.);
                tube(h,p,b,elbow,.003,.0022,3.,t);
                tube(h,p,elbow,end,.0022,.0009,3.,.98);
            }
        }
    }
    return h;
}
vec3 foliage(vec3 c,vec2 p,vec2 base,float angle,float size){
    vec2 q=mat2(cos(angle),-sin(angle),sin(angle),cos(angle))*(p-base)/size;
    float t=sat(q.y);
    float width=.29*pow(max(.0001,sin(PI*t)),.74)*(1.25-.49*t);
    float d=max(abs(q.x)-width,max(-q.y,q.y-1.));
    float line=gauss(q.x/.011);
    float ribs=gauss((fract((q.y-.58*abs(q.x))/.115+.5)-.5)/.065);
    vec3 blade=mix(vec3(.137,.242,.128),vec3(.33,.438,.228),fbm(q*8.)+.14*sign(q.x));
    blade+=vec3(.09,.10,.05)*(line+.36*ribs);
    return mix(c,blade,cover(d*size));
}
vec3 banyan(vec2 p){
    vec3 bg=backdrop(p,vec3(.165,.216,.165),vec3(.72,.735,.565),7.);
    bg=foliage(bg,p,vec2(.68,.84),1.99,.59);
    bg=foliage(bg,p,vec2(.82,.91),-1.32,.54);
    bg=foliage(bg,p,vec2(-.89,.63),2.48,.43);
    Hit h=fig(p);
    if(h.id==0.)return bg;
    if(h.id==1.){
        float grain=fbm(vec2(p.x*6.5,19.*(p.y-branch(p.x).y)+.31*noise2(p*18.)));
        float moss=fbm(p*18.)+.38*h.normal.y;
        vec3 wood=mix(vec3(.249,.208,.163),vec3(.48,.397,.284),grain);
        wood=mix(wood,vec3(.36,.405,.215),.83*smoothstep(.57,.89,moss));
        return lit(wood,h.normal,.045,24.);
    }
    float t=h.seed;
    float fibers=fbm(vec2(h.uv.y*7.,p.y*27.));
    vec3 root=mix(vec3(.26,.144,.090),vec3(.61,.37,.198),fibers);
    root=mix(root,vec3(.79,.58,.352),smoothstep(.77,.97,t)*.87);
    float diffuse=.68+.32*smoothstep(.0,.19,t);
    return lit(root,h.normal,.095,24.)*diffuse;
}
void main(){
    vec2 p=viewport()*1.01;
    fragColor=vec4(.5*(banyan(p+pixel()*vec2(.25,-.17))+banyan(p-pixel()*vec2(.25,-.17))),1.);
}
