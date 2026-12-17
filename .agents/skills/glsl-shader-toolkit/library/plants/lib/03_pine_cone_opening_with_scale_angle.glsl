#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-03-pine-cone-opening-with-scale-angle
// Pine seed cone | helically inserted, hinged woody scales with exposed apophyses.
// uResolution: viewport in pixels. Optional uOpen: -1 closed, 0 partly open, +1 fully open.
precision highp float;
uniform vec2 uResolution;
uniform float uOpen;
out vec4 fragColor;

const float PI=3.14159265;
const float TAU=6.28318531;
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
vec3 project(vec3 p,float pitch){
    float c=cos(pitch),s=sin(pitch);
    return vec3(p.x,p.y*c-p.z*s,p.y*s+p.z*c);
}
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

Vertex scalePoint(float t,float section,float az,float y,float len,float angle,float form){
    float u=sin(section);
    vec3 radial=vec3(sin(az),0.,cos(az)),side=vec3(cos(az),0.,-sin(az));
    // Bend is gradual from the hinge. The thick distal shield faces outward
    // even when the long lamina is pressed close to the cone axis.
    float bend=angle+.17*t;
    vec3 dir=radial*sin(bend)+vec3(0,cos(bend),0);
    vec3 outward=radial*cos(bend)-vec3(0,sin(bend),0);
    float wing=(.21+.79*smoothstep(.0,.58,t))*(1.-.74*smoothstep(.77,1.,t));
    float width=(.093+.073*form)*wing*(.95+.065*sin(az*7.+y*4.));
    float shield=.043*gauss((t-.79)/.17)*(1.-.82*abs(u));
    float cup=.018*t*(1.-u*u);
    float hinge=mix(.070,.004,clamp((y+.59)/1.15,0.,1.));
    vec3 p=radial*hinge+vec3(0,y,0)+dir*(len*t);
    // Close the lamina with an elliptical cross-section. The shield is
    // thickest at the distal end and the woody base joins the central axis.
    float thickness=(.006+.022*gauss((t-.78)/.23))*(1.-.91*smoothstep(.88,1.,t));
    p+=side*(width*u)+outward*(shield+cup+thickness*cos(section));
    return Vertex(project(p,.12),vec2(section,t));
}
Hit specimen(vec2 p){
    Hit h=blank();
    tube(h,p,vec3(-1.7,-1.35,-.32),vec3(-.25,-.78,-.19),.069,.047,1.,.3);
    tube(h,p,vec3(-.25,-.78,-.19),vec3(-.105,-.665,-.12),.047,.050,1.,.1);
    tube(h,p,vec3(-.105,-.665,-.12),vec3(.005,-.46,-.015),.050,.061,1.,.1);
    tube(h,p,project(vec3(0,-.59,0.),.12),project(vec3(0,.56,0.),.12),.087,.008,1.,.6);
    if(abs(p.x)>.66||abs(p.y)>.83)return h;
    float open=pow(smoothstep(-1.,1.,uOpen),1.32);
    for(int i=0;i<71;i++){
        float j=float(i),s=(j+.5)/71.;
        float y=mix(-.59,.56,s);
        float form=pow(max(.01,sin(PI*s)),.66)*(1.17-.34*s);
        float az=j*2.399963+.34;
        float len=.142+.312*form;
        float angle=mix(.38+.12*(1.-s),1.03+.30*(1.-s),open);
        float lo=y-.13,hi=y+.11+len*cos(angle);
        if(p.y<lo||p.y>hi)continue;
        float extent=.14+len*sin(angle+.17)+.08;
        if(abs(p.x) > extent)continue;
        // The width peaks before the tip to produce the polygonal scale boss.
        for(int row=0;row<8;row++){
            float a=float(row)/8.,b=float(row+1)/8.;
            for(int k=0;k<10;k++){
                float l=-PI+TAU*float(k)/10.,r=l+TAU/10.;
                Vertex v0=scalePoint(a,l,az,y,len,angle,form);
                Vertex v1=scalePoint(a,r,az,y,len,angle,form);
                Vertex v2=scalePoint(b,r,az,y,len,angle,form);
                Vertex v3=scalePoint(b,l,az,y,len,angle,form);
                triangle(h,p,v0,v1,v2,2.,s);triangle(h,p,v0,v2,v3,2.,s);
            }
        }
    }
    return h;
}
vec3 coneColor(vec2 p){
    Hit h=specimen(p);
    if(h.id==0.)return backdrop(p,vec3(.105,.148,.146),vec3(.53,.535,.389),19.);
    if(h.id==1.){
        float grain=fbm(p*vec2(23.,83.));
        return lit(mix(vec3(.19,.139,.101),vec3(.40,.30,.19),grain),h.normal,.035,14.);
    }
    float t=h.uv.y,section=h.uv.x,u=sin(section);
    float fiber=fbm(vec2(u*34.+1.7*t,t*8.)+h.seed*231.);
    float shield=smoothstep(.64,.81,t+.062*abs(u));
    float umbo=gauss((t-.80)/.058)*gauss(u/.35);
    vec3 lamina=mix(vec3(.26,.151,.086),vec3(.55,.333,.179),.43*t+.50*fiber);
    vec3 face=mix(vec3(.48,.306,.197),vec3(.72,.53,.357),fiber);
    vec3 wood=mix(lamina,face,shield);
    float pith=fbm(p*94.+h.seed*83.);
    wood=mix(wood,vec3(.56,.42,.30)*(.79+.42*pith),shield*.53);
    wood*=1.-.29*umbo;
    wood+=.062*(pith-.5);
    // A weathered transverse keel and central umbo break up the woody shield.
    float keel=gauss((t-.81+.075*abs(u)+.012*(pith-.5))/.026);
    wood+=vec3(.13,.088,.048)*keel*shield;
    wood*=1.-.23*gauss((t-.805)/.031)*gauss(u/.18);
    wood*=.92+.13*hash(vec2(h.seed*71.,3.));
    float recess=.56+.44*smoothstep(.05,.82,t);
    float underside=smoothstep(.08,.82,-cos(section));
    recess*=1.-.18*underside*(1.-.60*t);
    float s=h.seed,j=s*71.-.5;
    float form=pow(max(.01,sin(PI*s)),.66)*(1.17-.34*s);
    float az=j*2.399963+.34,y=mix(-.59,.56,s);
    float opening=pow(smoothstep(-1.,1.,uOpen),1.32);
    float angle=mix(.38+.12*(1.-s),1.03+.30*(1.-s),opening),len=.142+.312*form;
    vec3 du=scalePoint(t,section+.003,az,y,len,angle,form).pos-scalePoint(t,section-.003,az,y,len,angle,form).pos;
    vec3 dt=scalePoint(min(t+.003,1.),section,az,y,len,angle,form).pos-scalePoint(max(t-.003,0.),section,az,y,len,angle,form).pos;
    vec3 n=normalize(cross(du,dt));n*=sign(n.z);
    vec3 c=lit(wood,n,.07,23.)*recess;
    c+=.028*shield*gauss((abs(u)-.86)/.115);
    return c;
}
void main(){
    vec2 p=mat2(.99,.141,-.141,.99)*viewport()*.91;
    vec3 c=.5*(coneColor(p+pixel()*vec2(-.20,.21))+coneColor(p-pixel()*vec2(-.20,.21)));
    fragColor=vec4(c,1.);
}
