#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-textiles-lib-03-crochet-chain
// Foundation chain | a continuous mercerized cotton strand and the live loop on its hook.
// WebGL2: draw a fullscreen triangle. Set uResolution to the viewport in pixels.
precision highp float;
precision highp int;
uniform vec2 uResolution;
out vec4 fragColor;
const float PI=3.14159265;
const float TAU=6.28318531;
vec2 screen(){return (gl_FragCoord.xy-.5*uResolution)/max(1.,min(uResolution.x,uResolution.y));}
float rnd(vec2 id){
    uvec2 p=uvec2(ivec2(floor(id)));
    uint v=p.x*1597334677u ^ p.y*3812015801u ^ 1013904223u;
    v=(v^(v>>16u))*2246822519u;
    return float(v^(v>>13u))*(1./4294967296.);
}
float noiseAt(vec2 p){
    vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
    return mix(mix(rnd(i),rnd(i+vec2(1,0)),f.x),mix(rnd(i+vec2(0,1)),rnd(i+1.),f.x),f.y);
}
float fb(vec2 p){
    mat2 m=mat2(1.74,1.01,-1.01,1.74);
    return .55*noiseAt(p)+.27*noiseAt(m*p+11.)+.13*noiseAt(m*m*p-7.)+.05*noiseAt(m*m*m*p+29.);
}
mat2 rot(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
float sat(float a){return clamp(a,0.,1.);}
float sq(float a){return a*a;}
float mask(float d,float aa){return 1.-smoothstep(-aa,aa,d);}
vec3 finish(vec3 col,vec2 uv){
    return clamp(col*(1.-.12*smoothstep(.16,.9,length(uv)))+.009*(rnd(gl_FragCoord.xy)-.5),0.,1.);
}
// Orthographic ray intersection with a capsule. Keep the foremost surface;
// adjacent spline spans share end spheres, including on steep return legs.
struct Sample { float z; vec3 normal; float arc; float side; float radius; vec3 dye; float type; float alpha; };
Sample hit;
float shadowZ;
float silhouette;
vec2 pixel;
float pixelWidth;
void setup(vec2 p,float aa){
    pixel=p;pixelWidth=max(.0001,aa);shadowZ=-8.;silhouette=0.;
    hit=Sample(-8.,vec3(0,0,1),0.,0.,1.,vec3(0),0.,1.);
}
void capsule(vec3 a,vec3 b,float r,float arc,vec3 dye,float kind){
    vec2 v=b.xy-a.xy;float len=max(.0001,length(v));vec2 dir=v/len,across=vec2(-dir.y,dir.x);
    vec2 local=pixel-a.xy;
    vec2 shadowLocal=local+vec2(-.67,.85)*r;
    float u=dot(shadowLocal,dir),st=clamp(u/len,0.,1.);
    float sd=length(shadowLocal-st*v);
    shadowZ=max(shadowZ,mix(a.z,b.z,st)+r*.95-max(0.,sd-r*.48)*2.4);
    u=dot(local,dir);
    float side=dot(local,across);
    vec2 nearest=local-clamp(u/len,0.,1.)*v;
    if(dot(nearest,nearest)>sq(r+pixelWidth))return;
    float dz=b.z-a.z;
    float lateral=sqrt(max(0.,r*r-side*side));
    float t=clamp((u+dz*lateral/sqrt(len*len+dz*dz))/len,0.,1.);
    vec3 center=mix(a,b,t);
    vec2 xy=pixel-center.xy;
    float dzHit=sqrt(max(0.,r*r-dot(xy,xy)));
    float z=center.z+dzHit;
    float alpha=mask(length(nearest)-r,pixelWidth);
    silhouette=max(silhouette,alpha);
    if(z<=hit.z || alpha<.18)return;
    vec3 n=normalize(vec3(xy,max(.0001,dzHit)));
    hit=Sample(z,n,arc+t*length(b-a),clamp(side/r,-1.,1.),r,dye,kind,mask(length(nearest)-r,pixelWidth));
}
// Construct each ply on a helical centreline around the local yarn axis.
// Only spans near this pixel enter the more expensive three-ply intersection.
void tube(vec3 a,vec3 b,float r,float arc,vec3 dye,float kind){
    if(kind>.5){capsule(a,b,r,arc,dye,kind);return;}
    vec3 delta=b-a;
    float len=length(delta);if(len<.00001)return;
    vec3 axis=delta/len;
    vec3 crosswise=normalize(vec3(-axis.y,axis.x,.00001));
    vec3 front=normalize(cross(axis,crosswise));
    float projected=max(.00001,dot(delta.xy,delta.xy));
    float t=clamp(dot(pixel-a.xy,delta.xy)/projected,0.,1.);
    if(distance(pixel,mix(a.xy,b.xy,t))>r*3.0+pixelWidth)return;
    float turns=1.26/r;
    // Keep roughly nine construction samples per revolution on long free ends.
    int spans=max(1,int(ceil(len*turns*1.50)));
    int center=int(floor(t*float(spans)));
    for(int j=-3;j<=3;j++){
        int idx=center+j;if(idx<0||idx>=spans)continue;
        float ta=float(idx)/float(spans),tb=float(idx+1)/float(spans);
        for(int ply=0;ply<3;ply++){
            float phase=float(ply)*TAU/3.;
            float fa=(arc+ta*len)*turns+phase,fb=(arc+tb*len)*turns+phase;
            vec3 pa=mix(a,b,ta)+.32*r*(crosswise*cos(fa)+front*sin(fa));
            vec3 pb=mix(a,b,tb)+.32*r*(crosswise*cos(fb)+front*sin(fb));
            capsule(pa,pb,.70*r,arc+ta*len,dye*(.94+.034*float(ply)),0.);
        }
        // A sparse staple breaks the silhouette of the tightly spun plies.
        float ha=(arc+ta*len)/r,hb=(arc+tb*len)/r;
        float lift=.88+.20*sin(ha*.57)+.11*sin(ha*1.23);
        vec3 hairA=mix(a,b,ta)+r*lift*(crosswise*cos(ha*1.11+.7)+front*sin(ha*1.11+.7));
        vec3 hairB=mix(a,b,tb)+r*lift*(crosswise*cos(hb*1.11+.7)+front*sin(hb*1.11+.7));
        if(lift>.94 && pixelWidth<r*.15)
            capsule(hairA,hairB,max(.019*r,.31*pixelWidth),arc+ta*len,dye*1.24,-1.);
    }
}
vec3 yarnColor(vec3 background,float baseZ){
    float groundShadow=smoothstep(-.03,.40,shadowZ-baseZ);
    vec3 back=background*(1.-.28*groundShadow);
    if(hit.z < -7.)return back;
    vec3 n=hit.normal;
    float r=hit.radius;
    float angle=asin(clamp(hit.side,-.999,.999));
    float turn=hit.arc/r*2.55+angle*3.0;
    float ply=.5+.5*cos(turn);
    float groove=smoothstep(.60,.99,1.-ply);
    // Staple fibres run diagonally around each constituent ply.
    float fibril=hit.arc/r*3.1+angle*22.+1.44*sin(turn*.31)+1.3*noiseAt(vec2(hit.arc/r*1.5,angle*3.));
    float filterWeight=1.-smoothstep(.042,.17,pixelWidth/r);
    float furrow=.5+.5*cos(fibril);
    float grain=noiseAt(vec2(hit.arc/r*13.,angle*22.));
    vec3 light=normalize(vec3(-.58,.65,.56));
    float lam=max(0.,dot(n,light));
    float shadow=sat((shadowZ-hit.z-.012)*9.);
    vec3 c=hit.dye*(.49+.58*lam+.11*n.z)*(1.-.085*groove);
    c*=1.+filterWeight*(.105*(furrow-.5)+.14*(grain-.5));
    c+=vec3(.10,.087,.070)*(.30+.70*ply)*pow(max(0.,dot(n,normalize(light+vec3(0,0,1)))),6.);
    c+=.08*filterWeight*smoothstep(.84,.98,furrow)*(.6+.4*grain);
    if(hit.type<-.5)c=hit.dye*(.88+.17*lam);
    if(hit.type>.5){
        float wood=fb(vec2(hit.arc*1.1,hit.side*28.));
        c=hit.dye*(.47+.65*lam+.18*wood)+.19*pow(max(0.,dot(n,normalize(light+vec3(0,0,1)))),20.);
    }
    if(hit.type>1.5){
        float stripe=.5+.5*cos(4.4*angle+.3);
        c=hit.dye*(.38+.63*stripe+.18*lam)+.36*exp(-sq((angle+.5)/.13));
    }
    return mix(back,c*(1.-.29*shadow),silhouette);
}
vec3 cubic(vec3 a,vec3 b,vec3 c,vec3 d,float t){
    return b+.5*t*((c-a)+t*((2.*a-5.*b+4.*c-d)+t*(3.*b-a-3.*c+d)));
}
vec3 cloth(vec2 p,vec3 color,float rate){
    vec2 f=p*rate;
    float w=pixelWidth*rate;
    float weft=sin(TAU*f.y+.37*sin(TAU*f.x*.5));
    float warp=cos(TAU*f.x+.29*sin(f.y*PI));
    float structure=(.045*weft+.045*warp+.035*weft*warp)*(1.-smoothstep(.13,.56,w));
    return color*(.92+.12*fb(p*1.7)+structure);
}

const vec3 chain[10]=vec3[10](
 vec3(-.015,-.29,.04),vec3(-.265,-.02,.16),vec3(-.32,.24,.13),
 vec3(-.19,.42,-.02),vec3(.03,.46,-.13),vec3(.25,.27,-.12),
 vec3(.25,.04,-.015),vec3(.12,-.185,.115),vec3(-.017,-.255,.18),vec3(.006,.075,-.22));
float spine(float y){return .51*sin(y*1.13)-.14*y;}
vec3 chainKnot(int i,float row){
    float shift=floor(float(i)/10.),id=row+shift;vec3 a=chain[(i+10)%10];
    a.x+=.21*a.y+.035*sin(id*2.8);a.y+=id*.58;
    if(id==0.)a.y+=.16*smoothstep(.04,.46,a.y);
    a.x+=spine(a.y);
    return a;
}
void main(){
    vec2 uv=screen(),p=rot(.42)*uv*4.1;p.y-=.92;
    setup(p,4.1/max(1.,min(uResolution.x,uResolution.y)));
    vec3 base=cloth(p,vec3(.70,.635,.53),31.);
    vec3 cotton=vec3(.13,.39,.415);
    float row=floor(p.y/.58+.5);
    for(int j=-1;j<=1;j++){
        float id=row+float(j);if(id>0.)continue;
        float run=id*2.7;
        for(int k=0;k<10;k++){
            if(id==0. && k>=8)break;
            vec3 a=chainKnot(k,id),b=chainKnot(k+1,id),prev=a;
            for(int m=1;m<=4;m++){
                vec3 now=cubic(chainKnot(k-1,id),a,b,chainKnot(k+2,id),float(m)/4.);
                tube(prev,now,.099,run,cotton,0.);run+=length(now-prev);prev=now;
            }
        }
    }
    // The free working strand comes back through the throat and runs to the ball off frame.
    vec3 tip=chainKnot(8,0.),prev=tip;
    float run=0.;
    for(int k=1;k<=42;k++){
        float t=float(k)/42.;
        vec3 now=tip+vec3(4.*t,-.53*sin(t*TAU)+.57*t,-.20*smoothstep(0.,.15,t));
        tube(prev,now,.097,run,cotton,0.);run+=length(now-prev);prev=now;
    }
    // Turned brass hook passes through the final eye. A narrowed throat leads into its beak.
    vec3 neck=vec3(.03,.35,-.02);vec2 dir=normalize(vec2(-.86,.51)),across=vec2(-dir.y,dir.x);
    prev=neck+vec3(-dir*3.9,0.);
    for(int k=1;k<=72;k++){
        float t=float(k)/72.,u=mix(-3.9,.27,t);
        vec3 now=neck+vec3(dir*u,0.);
        float r=.067+.042*(1.-smoothstep(-.86,-.25,u));
        tube(prev,now,r,u+4.,vec3(.79,.554,.252),2.);prev=now;
    }
    for(int k=1;k<=16;k++){
        float t=float(k)/16.;
        vec2 q=dir*(.27+.16*sin(t*PI*.96))+across*(.122*(1.-cos(PI*t)));
        vec3 now=neck+vec3(q,.025*t);
        tube(prev,now,mix(.070,.025,t),4.3+t*.4,vec3(.83,.60,.29),2.);prev=now;
    }
    fragColor=vec4(finish(yarnColor(base,-.28),uv),1);
}
