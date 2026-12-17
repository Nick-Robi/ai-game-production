#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-print-lib-01-folded-paper-crease-with-sheet-thickness
// Folded paper crease with sheet thickness
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uTime;
uniform float uOpen;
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

// Cross-section around a rounded spine, followed by a flat lower leaf and an
// opening upper leaf. Sheet thickness and compressed plies follow the neutral line.
float bumpAngle(){return .36+.25*sin(uTime*.86)+.29*uOpen;}
vec3 section(vec3 p){
    float a=bumpAngle(),radius=.093+.012*sin(2.8*p.z);
    vec2 center=vec2(-.75,radius+.008);
    vec2 q=p.xy-center;
    vec2 start=vec2(-sin(a),cos(a))*radius;
    vec2 tangent=vec2(cos(a),sin(a));
    float s=clamp(dot(q-start,tangent),0.,1.60+.035*p.z);
    float curvature=0.;
    for(int i=0;i<3;i++){
        curvature=.045*sin(s*2.8+p.z*1.7)*smoothstep(.05,.55,s)
            +.048*(.43+p.z)*pow(s/1.60,3.);
        vec2 err=q-start-s*tangent-vec2(0,curvature);
        vec2 velocity=tangent+vec2(0,.126*cos(s*2.8+p.z*1.7)*smoothstep(.05,.55,s)
            +.090*(.43+p.z)*pow(s/1.60,2.));
        s=clamp(s+dot(err,velocity)/dot(velocity,velocity),0.,1.60+.035*p.z);
    }
    vec2 delta=q-start-s*tangent-vec2(0,curvature);
    float upper=length(delta);
    float lo=clamp(q.x,0.,1.87),lower=length(q-vec2(lo,-radius));
    float ang=atan(q.y,q.x);if(ang<0.)ang+=6.2831853;
    float ar=clamp(ang,1.5707963+a,4.712389);
    float arc=length(q-radius*vec2(cos(ar),sin(ar)));
    if(arc<min(lower,upper))return vec3(arc,(4.712389-ar)*radius,0.);
    return upper<lower?vec3(upper,(3.14159-a)*radius+s,1.):vec3(lower,-lo,2.);
}
float sheet(vec3 p){
    vec3 hit=section(p);
    float side=.68+.014*sin(p.x*7.)+.0027*(noise2(vec2(p.x*190.,3.))-.5);
    float thickness=.0105+.0037*exp(-pow(abs((hit.y-.17)/.16),2.));
    return max(hit.x-thickness,abs(p.z)-side);
}
float traceStock(vec3 o,vec3 d,float limit){
    float t=0.;
    for(int j=0;j<140;j++){
        float dist=sheet(o+t*d);
        if(dist<.00042 || t>limit)break;
        t+=max(.00038,.86*dist);
    }
    return t;
}
vec3 renderPaper(vec2 screen){
    vec3 v=normalize(vec3(-.60,.68,1.98)),r=normalize(cross(vec3(0,1,0),v)),u=cross(v,r);
    vec3 o=4.5*v+vec3(.04,.28,0.),d=normalize(-4.5*v+screen.x*r+screen.y*u);
    float floorT=(-.008-o.y)/d.y,t=traceStock(o,d,floorT);
    vec3 p=o+min(t,floorT)*d,light=normalize(vec3(-.83,1.35,-.30));
    bool isPaper=t<floorT;
    vec3 n=vec3(0,1,0);
    vec3 base=vec3(.205,.184,.157);
    if(isPaper){
        float e=.0009;
        n=normalize(vec3(sheet(p+vec3(e,0,0))-sheet(p-vec3(e,0,0)),sheet(p+vec3(0,e,0))-sheet(p-vec3(0,e,0)),sheet(p+vec3(0,0,e))-sheet(p-vec3(0,0,e))));
        vec3 sec=section(p);vec2 uv=vec2(sec.y,p.z);
        vec2 pulp=pulpMat(uv);
        float stress=exp(-pow(abs((sec.y-.17)/.15),2.));
        float flake=noise2(uv*vec2(110.,240.));
        float angle=bumpAngle(),rad=.093+.012*sin(2.8*p.z);
        vec2 radial=normalize(p.xy-vec2(-.75,rad+.008));
        float exterior=sec.z==0.?dot(n.xy,radial):(sec.z==1.?dot(n.xy,vec2(-sin(angle),cos(angle))):-n.y);
        float coating=smoothstep(.40,.78,exterior);
        vec3 indigo=vec3(.069,.15,.245)*(.80+.21*cloud(uv*8.));
        base=mix(vec3(.81,.735,.578),indigo,coating)*(.96+.055*cloud(uv*10.)+.040*pulp.x-.035*pulp.y);
        if(abs(n.z)>.72){
            float fiber=pulpMat(vec2(sec.y,p.y*1.4)).x;
            float middle=exp(-pow(sec.x/.0047,2.));
            base=mix(vec3(.81,.73,.55),vec3(.46,.385,.275),.45*middle+.25*fiber);
        } else {
            vec3 tangent=normalize(cross(vec3(0,0,1),n));
            float h=pulp.x;
            vec2 grad=vec2(pulpMat(uv+vec2(.002,0)).x-h,pulpMat(uv+vec2(0,.002)).x-h);
            n=normalize(n-.14*(grad.x*tangent+grad.y*vec3(0,0,1))*(1.-.50*stress));
            float craze=noise2(vec2(sec.y*270.,p.z*15.))*.68+.32*flake;
            float broken=stress*smoothstep(.57,.82,craze);
            base=mix(base,vec3(.75,.68,.52),broken*coating*.42);
            base*=.94+.16*pulp.x-.095*pulp.y;
        }
    }
    float vis=0.;
    for(int j=0;j<9;j++){
        float a=2.4*float(j)+6.28*hash2(gl_FragCoord.xy);
        vec3 l=normalize(light+vec3(cos(a),0,sin(a))*.21*sqrt((float(j)+.5)/9.));
        vis+=traceStock(p+n*.0028,l,1.6)>=1.6?1./9.:0.;
    }
    float localAO=1.;
    for(int j=1;j<=3;j++){
        float reach=.035*float(j*j);
        localAO-=max(0.,1.-max(0.,sheet(p+n*reach))/reach)*(.16/float(j));
    }
    return base*(localAO*(.32+.17*max(0.,n.y))+.66*vis*max(dot(n,light),0.))+
           (isPaper?vec3(.018,.014,.009)*max(0.,-n.y):vec3(0));
}
void main(){
    vec2 uv=frame()*.99;vec2 j=vec2(.47,.25)/uResolution.y;
    vec3 c=.5*(renderPaper(uv-j)+renderPaper(uv+j));
    fragColor=vec4(pow(c/(.95+.22*c),vec3(.4545)),1.);
}
