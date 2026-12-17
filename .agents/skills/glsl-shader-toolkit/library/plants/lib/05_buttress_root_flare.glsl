#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-05-buttress-root-flare
// Rainforest buttress | a continuous bole flaring into broad, load-bearing plank roots.
// uResolution: viewport in pixels. No optional uniforms.
precision highp float;
uniform vec2 uResolution;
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
float pixel(){return 2./min(uResolution.x,uResolution.y);}
vec2 viewport(){return (2.*gl_FragCoord.xy-uResolution)*(.5*pixel());}
// All primitives are intersected along the camera's z axis. Shading uses the
// foremost intersection, including across separate whorls and branch junctions.
struct Hit { float z; vec3 normal; vec2 uv; float id; float seed; };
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

const float pitch=.22;
float soilHeight(vec2 p){return -.045+.085*fbm(p*4.6);}
float softUnion(float a,float b,float k){
    float t=max(k-abs(a-b),0.)/k;
    return min(a,b)-.25*k*t*t;
}
float tree(vec3 p){
    // Sections perpendicular to the trunk reveal tapering, radial plank roots.
    // Their lower ends continue beneath the independently intersected soil.
    float y=max(p.y,0.);
    vec2 q=p.xz-vec2(.074*y-.15,.032*sin(y*2.));
    float radius=.309+.027*sin(2.4*y)+.14*exp(-y*2.);
    float d=length(q)-radius;
    for(int i=0;i<6;i++){
        float j=float(i),a=.56+j*1.047+.17*sin(j*8.31);
        vec2 dir=vec2(cos(a),sin(a)),perp=vec2(-dir.y,dir.x);
        float run=dot(q,dir),lateral=dot(q,perp);
        float height=1.08+.61*hash(vec2(j,9.));
        float longRoot=.81+.65*hash(vec2(j,12.));
        float reach=radius+longRoot*pow(max(0.,1.-y/height),2.2);
        float bend=.10*sin(2.9*run+j)*run*run;
        float thickness=.139*exp(-1.14*max(0.,run))+.014;
        float side=abs(lateral-bend)-thickness;
        // A rounded crest joins the lateral faces; no sheet boundary at the trunk.
        float plank=length(max(vec2(side,run-reach),0.))
                   +min(max(side,run-reach),0.)-.037;
        d=softUnion(d,max(plank,.08-run),.19);
    }
    return d;
}
vec3 unproject(vec2 p,float z){
    float c=cos(pitch),s=sin(pitch);
    return vec3(p.x,(p.y+.50)*c+z*s,-(p.y+.50)*s+z*c);
}
vec3 floorColor(vec2 p,float depth){
    float grain=fbm(p*16.);
    vec3 ground=mix(vec3(.175,.132,.090),vec3(.38,.299,.178),grain);
    vec2 grid=p*8.,id=floor(grid),q=fract(grid)-.5;
    float seed=hash(id);
    q-=.29*(vec2(hash(id+7.),hash(id+11.))-.5);
    float a=TAU*hash(id+3.);
    q=mat2(cos(a),-sin(a),sin(a),cos(a))*q;
    q.y+=.075*sin(5.*q.x+seed*4.);
    float leaf=(length(q/vec2(.19+.20*seed,.094+.056*seed))-1.);
    float litter=(1.-smoothstep(-.08,.09,leaf))*smoothstep(.20,.51,seed);
    vec3 blade=mix(vec3(.29,.165,.080),vec3(.62,.45,.215),seed*.62+.35*grain);
    blade*=.78+.22*smoothstep(-.012,.018,q.y);
    ground=mix(ground,blade,litter);
    float contact=1.-smoothstep(.0,.46,tree(vec3(p.x,.035,p.y)));
    float lightAccess=1.;
    vec3 surf=vec3(p.x,soilHeight(p)+.014,p.y);
    for(int j=1;j<=14;j++){
        float run=.055*float(j);
        lightAccess=min(lightAccess,smoothstep(-.055,.13,tree(surf+run*normalize(vec3(-.72,.71,.54)))));
    }
    ground*= (.90-.33*contact)*(.66+.34*lightAccess);
    float dapple=fbm(p*2.7+vec2(10,6));
    ground*=.77+.44*smoothstep(.31,.65,dapple);
    return mix(ground,vec3(.33,.39,.285),smoothstep(3.,13.,depth)*.8);
}
void main(){
    vec2 uv=viewport()*1.32;
    vec3 c=backdrop(uv,vec3(.091,.144,.123),vec3(.445,.51,.317),31.);
    vec3 distanceColor=c;
    // Diffuse receding verticals place the supporting trunk on a forest floor.
    for(int i=0;i<8;i++){
        float j=float(i),x=-2.3+.62*j+.10*sin(j*6.3);
        float d=abs(uv.x-x-.036*uv.y)-(.027+.068*hash(vec2(j,5.)));
        c=mix(c,vec3(.25,.275,.188),.57*(1.-smoothstep(-.025,.034,d)));
    }
    float z=max(3.4,1.-(uv.y+.50)/tan(pitch)),last=z;
    bool landed=false,wood=false;
    for(int i=0;i<155;i++){
        vec3 p=unproject(uv,z);
        float bark=tree(p),soil=p.y-soilHeight(p.xz);
        if(min(bark,soil)<.0015){landed=true;wood=bark<soil;break;}
        last=z;
        z-=clamp(min(bark*.47,soil*1.9),.006,.23);
        if(z< -4.1)break;
    }
    if(landed){
        for(int i=0;i<5;i++){
            float mid=(last+z)*.5;vec3 v=unproject(uv,mid);
            if(min(tree(v),v.y-soilHeight(v.xz))>0.)last=mid;else z=mid;
        }
        vec3 p=unproject(uv,z);
        if(wood){
            float e=.0028;
            vec3 n=normalize(vec3(tree(p+vec3(e,0,0))-tree(p-vec3(e,0,0)),
                                  tree(p+vec3(0,e,0))-tree(p-vec3(0,e,0)),
                                  tree(p+vec3(0,0,e))-tree(p-vec3(0,0,e))));
            float angle=atan(p.z,p.x+.13);
            float grain=fbm(vec2(angle*22.+.9*sin(2.7*p.y),p.y*6.));
            float fleck=fbm(vec2(angle*100.,p.y*46.));
            float algae=fbm(vec2(angle*5.,p.y*4.))+.27*exp(-p.y*3.);
            vec3 timber=mix(vec3(.29,.255,.213),vec3(.57,.51,.402),grain*.68+fleck*.32);
            timber=mix(timber,vec3(.29,.327,.177),.56*smoothstep(.56,.80,algae));
            float ao=.63+.37*smoothstep(-.04,.31,p.y);
            float sun=max(dot(n,normalize(vec3(-.72,.71,.54))),0.);
            float visibility=1.;
            for(int j=1;j<=8;j++){
                float run=.075*float(j);
                visibility=min(visibility,smoothstep(-.025,.055,tree(p+n*.02+normalize(vec3(-.72,.71,.54))*run)));
            }
            c=timber*(.64+.64*sun*(.20+.80*visibility))*ao;
            c+=.024*fleck*sun;
        }else {
            c=floorColor(p.xz,-z);
            c=mix(c,distanceColor,smoothstep(1.7,4.15,-z)*.82);
        }
    }
    fragColor=vec4(c,1.);
}
