#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-print-lib-02-corrugated-cardboard-cutaway
// Corrugated cardboard cutaway
precision highp float;
precision highp int;
uniform vec2 uResolution;
out vec4 fragColor;

float hash2(vec2 cell) {
    uvec2 v = uvec2(ivec2(floor(cell)));
    uint n = (v.x * 1597334677u) ^ (v.y * 3812015801u);
    n = (n ^ (n >> 16u)) * 2246822519u;
    return float(n ^ (n >> 13u)) / 4294967296.;
}

float noise2(vec2 p) {
    vec2 cell = floor(p), f = fract(p);
    f = f*f*(3.-2.*f);
    return mix(mix(hash2(cell),hash2(cell+vec2(1,0)),f.x),
               mix(hash2(cell+vec2(0,1)),hash2(cell+1.),f.x), f.y);
}

float cloud(vec2 p) {
    return .52*noise2(p)+.27*noise2(p*2.13+5.)+.14*noise2(p*4.37-9.)+.07*noise2(p*9.17);
}

mat2 rot(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }

vec2 pulpMat(vec2 uv){
    float height=0.,occlusion=0.;
    for(int sheet=0;sheet<3;sheet++){
        vec2 q=rot(.29+1.08*float(sheet))*uv*vec2(54.,116.)+float(sheet)*15.37;
        vec2 cell=floor(q),f=fract(q)-.5;
        for(int j=-1;j<=1;j++){
            vec2 id=cell+vec2(j,0);
            float seed=hash2(id+vec2(19.,37.));
            vec2 offset=vec2(.37*(seed-.5),.70*(hash2(id+81.)-.5));
            vec2 t=f-vec2(j,0)-offset;
            float s=clamp(t.x/(.33+.53*seed),-1.,1.);
            float dy=t.y-s*(hash2(id+9.)-.5)*.45-.075*sin(3.*s+seed*5.);
            float radius=(.08+.11*seed)*sqrt(max(0.,1.-s*s));
            float ribbon=clamp(1.-abs(dy)/max(.005,radius),0.,1.);
            height+=ribbon*(.15+.20*seed);
            occlusion+=exp(-pow(abs((dy+.13)/.085),2.))*(1.-s*s)*.14;
        }
    }
    return vec2(height,occlusion);
}

vec2 frame() {
    return (2.*gl_FragCoord.xy-uResolution.xy)/min(uResolution.y,uResolution.x*.9);
}

// Single-wall board: two independent liners enclose an undulating sheet.
// A sloping rupture lifts the free top lip and exposes the adhesive contact lines.
float rupture(float x){
    return .26+.72*x+.13*sin(2.4*x+.4)+.043*sin(10.*x)+.032*(noise2(vec2(28.*x,3.))-.5);
}
float flute(vec2 p){
    float drift=.29*sin(2.4*p.x+1.1*p.y)+.12*sin(5.8*p.x-.9*p.y)+.039*sin(11.*p.y+2.*p.x);
    float angle=15.4*p.x+drift;
    float crush=1.-.32*exp(-pow(abs((p.x-.67+.090*p.y)/.19),2.));
    return .181*crush*(1.11*cos(angle)-.11*(cos(angle)*cos(angle)*cos(angle)))-.18*(1.-crush);
}
float field(vec3 p,out int part){
    float bound=max(abs(p.x)-1.22,abs(p.z)-.77);
    float y=flute(p.xz);
    float deriv=(flute(p.xz+vec2(.0008,0))-y)/.0008;
    float core=(abs(p.y-y)-.0092*sqrt(1.+deriv*deriv))/3.55;
    float bottom=abs(p.y+.196)-.013;
    float tear=rupture(p.x),delta=tear-p.z;
    float lift=.12*exp(-max(0.,delta)*7.2)*(.40+.56*smoothstep(-.70,.45,p.x));
    float crush=.115*exp(-pow(abs((p.x-.67+.09*p.z)/.19),2.));
    float faceY=.198+lift-crush+.003*cos(p.x*15.4);
    // Tangled bundles continue beyond the main tear; their taper changes both
    // silhouette and apparent cut thickness.
    float id=floor(p.x*165.);
    float strand=1.-abs(fract(p.x*165.)-.5)*2.;
    float fray=.050*strand*strand*hash2(vec2(id,12.))+.009*(noise2(p.xz*155.)-.5);
    float thickness=.0147*(.26+.74*smoothstep(-.019,.035,delta));
    float upper=max((abs(p.y-faceY)-thickness)*.79,-delta-fray);
    float closest=min(upper,min(core,bottom));
    part=closest==upper?1:(closest==core?2:3);
    return max(bound,closest);
}
float march(vec3 o,vec3 d,float cap,out int part){
    float t=0.;
    for(int i=0;i<190;i++){
        vec3 p=o+d*t;
        float dist=max(field(p,part),max(p.y-.355,-.215-p.y));
        if(dist<.00048 || t>cap)break;
        t+=max(.0004,dist*.83);
    }
    return t;
}
vec3 photo(vec2 uv){
    vec3 v=normalize(vec3(.68,1.05,1.73)),r=normalize(cross(vec3(0,1,0),v)),u=cross(v,r);
    vec3 o=4.8*v+vec3(-.02,.012,0.),d=normalize(-4.8*v+uv.x*r+uv.y*u);
    float ground=(-.212-o.y)/d.y;int part;
    float t=march(o,d,ground,part);
    vec3 p=o+min(t,ground)*d,n=vec3(0,1,0);
    vec3 light=normalize(vec3(-.84,1.06,.37));
    if(t>=ground){
        vec2 m=max(abs(p.xz-vec2(.035,-.015))-vec2(1.22,.77),0.);
        return vec3(.106,.135,.142)*(.87+.18*cloud(p.xz*3.))*(.45+.55*smoothstep(.0,.18,length(m)));
    }
    float e=.0011;int ignore;
    n=normalize(vec3(field(p+vec3(e,0,0),ignore)-field(p-vec3(e,0,0),ignore),
                     field(p+vec3(0,e,0),ignore)-field(p-vec3(0,e,0),ignore),
                     field(p+vec3(0,0,e),ignore)-field(p-vec3(0,0,e),ignore)));
    vec2 coord=vec2(p.x+.48*p.y,p.z+.31*p.y);
    vec2 pulp=pulpMat(coord);
    float grade=.32+.27*cloud(coord*8.)+.40*(pulp.x-pulp.y);
    vec3 base=mix(vec3(.34,.205,.106),vec3(.66,.44,.25),clamp(grade,0.,1.));
    if(part==2)base*=vec3(.87,.82,.78);
    float machine=noise2(vec2(coord.x*48.,coord.y*290.));
    float stockTooth=.84+.16*noise2(coord*174.)+.095*machine+.075*pulp.x;
    base*=stockTooth;
    float cut=max(smoothstep(.759,.769,p.z),smoothstep(1.208,1.218,abs(p.x)));
    if(cut>.0){
        float walls=part==2?abs(p.y-flute(p.xz)):abs(p.y+(part==3?.196:-.198));
        float fibres=noise2(vec2(p.x*215.+p.y*61.,p.y*350.));
        base=mix(base,vec3(.79,.58,.34)*(.68+.36*fibres-.09*exp(-walls*270.)),cut);
    }
    float torn=smoothstep(-.04,.025,p.z-rupture(p.x))*float(part==1);
    base=mix(base,vec3(.79,.61,.40)*(.88+.21*pulp.x),torn*.81);
    float glue=part==2?exp(-abs(abs(p.y)-.174)*105.)*(.43+.54*noise2(p.xz*37.)):0.;
    base=mix(base,vec3(.44,.265,.128),.38*glue);
    float vis=0.;
    for(int i=0;i<5;i++){
        float a=float(i)*2.40+6.28*hash2(gl_FragCoord.xy);
        vec3 l=normalize(light+.16*vec3(cos(a),0,sin(a)));
        vis+=march(p+n*.0035,l,.94,ignore)>=.94?.2:0.;
    }
    float under=1.-smoothstep(-.04,.37,p.z-rupture(p.x));
    float cavity=1.-.34*under*float(part!=1);
    float trough=1.-.14*exp(-abs(p.y+.182)*29.)*float(part==2);
    vec3 color=base*(.22*cavity+(.090+.72*vis)*max(0.,dot(n,light)))*trough;
    color+=.025*glue*pow(max(0.,dot(n,normalize(light+v))),14.);
    return color;
}
void main(){
    vec2 uv=frame()*1.17;vec2 j=vec2(.46,.27)/uResolution.y;
    vec3 col=.5*(photo(uv+j)+photo(uv-j));
    fragColor=vec4(pow(col/(.93+.28*col),vec3(.4545)),1);
}
