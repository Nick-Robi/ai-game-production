#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-textiles-lib-04-bobbin-lace-junctions
// Torchon bobbin lace | paired twists feeding four-end cloth stitches on a pricked pillow.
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
    if(hit.type>2.5)c=hit.dye*(.40+.67*lam)+.52*pow(max(0.,dot(n,normalize(light+vec3(0,0,1)))),19.);
    return mix(back,c*(1.-.29*shadow),silhouette);
}
vec3 cloth(vec2 p,vec3 color,float rate){
    vec2 f=p*rate;
    float w=pixelWidth*rate;
    float weft=sin(TAU*f.y+.37*sin(TAU*f.x*.5));
    float warp=cos(TAU*f.x+.29*sin(f.y*PI));
    float structure=(.045*weft+.045*warp+.035*weft*warp)*(1.-smoothstep(.13,.56,w));
    return color*(.92+.12*fb(p*1.7)+structure);
}

const float spacing=1.42, pitch=.81;
float lane(float t,float a,float b){return mix(a,b,smoothstep(0.,1.,t));}
// C-T-C exchanges the middle bobbins, twists both pairs, then crosses the middle again.
vec3 bobbin(float y,int end){
    float k=float(end),a=k-1.5;
    float b=end==1?.5:(end==2?-.5:a);
    float c=b< -1.?-.5:(b<0.?-1.5:(b<1.?1.5:.5));
    float d=abs(c)<1.?-c:c;
    float x,z;
    if(y<-.16 || y>.16){
        bool before=y<0.;float station=before?a:d;
        float signPair=sign(station),within=station-signPair;
        float t=sat((abs(y)-.16)/(pitch*.5-.16));
        float phase=t*TAU;
        x=signPair*mix(.086,spacing*.25,t)+within*.086*cos(phase);
        z=.046*sin(phase)*sign(within);
    }else{
        float t=(y+.16)/.32*3.;
        float l=t<1.?a:(t<2.?b:c),r=t<1.?b:(t<2.?c:d);
        float f=clamp(t-floor(t),0.,1.);
        if(t>=3.){l=d;r=d;f=0.;}
        x=lane(f,l,r)*.086;
        z=.052*sign(r-l)*sin(PI*f);
    }
    return vec3(x,y,z);
}
void main(){
    vec2 uv=screen(),p=rot(-.20)*uv*4.6;p.y-=.97;
    setup(p,4.6/max(1.,min(uResolution.x,uResolution.y)));
    vec3 base=cloth(p,vec3(.184,.303,.335),39.);
    vec3 flax=vec3(.89,.806,.648);
    float j=floor(p.y/pitch+.5);
    for(int jj=-1;jj<=1;jj++){
        float row=j+float(jj);if(row>0.)continue;
        float shift=.5*mod(row,2.);
        float c=floor(p.x/spacing-shift+.5);
        for(int i=-1;i<=1;i++){
            vec2 origin=vec2((c+float(i)+shift)*spacing,row*pitch);
            if(abs(p.x-origin.x)>.80 || abs(p.y-origin.y)>.50)continue;
            for(int k=0;k<4;k++){
                vec3 prev=bobbin(-pitch*.5,k)+vec3(origin,0);
                float run=row*1.1+float(k)*.23;
                for(int m=1;m<=32;m++){
                    float y=pitch*(float(m)/32.-.5);
                    vec3 now=bobbin(y,k)+vec3(origin,0);
                    tube(prev,now,.034,run,flax*(.93+.025*float(k)),0.);run+=length(now-prev);prev=now;
                }
            }
        }
    }
    // Free pairs spread toward the suspended bobbins above the last completed stitch.
    float col=floor(p.x/spacing+.5);
    for(int i=-1;i<=1;i++)for(int k=0;k<4;k++){
        vec3 a=bobbin(pitch*.5,k)+vec3((col+float(i))*spacing,0,0);
        float s=sign(a.x-(col+float(i))*spacing);
        vec3 b=a+vec3(s*.38+(float(k)-1.5)*.16,3.,-.045);
        vec3 tangent=normalize(a-(bobbin(pitch*.5-.014,k)+vec3((col+float(i))*spacing,0,0)));
        vec3 bend=a+.16*tangent, endBend=mix(a,b,.10);
        vec3 prev=a;float run=0.;
        for(int m=1;m<=8;m++){
            float t=float(m)/8.;
            vec3 now=mix(mix(a,bend,t),mix(bend,endBend,t),t);
            tube(prev,now,.032,run,flax,0.);
            run+=length(now-prev);prev=now;
        }
        tube(endBend,b,.032,run,flax,0.);
    }
    // Pins pass beside each completed junction; lit spherical heads sit proud of the work.
    vec2 pin=vec2(col*spacing,.18),tail=pin+vec2(.083,.15);
    if(length(p-pin)<.28){
        tube(vec3(pin,-.07),vec3(tail,.17),.014,0.,vec3(.70,.67,.53),2.);
        tube(vec3(tail,.17),vec3(tail+vec2(.001,0),.171),.050,0.,vec3(.89,.62,.23),3.);
    }
    fragColor=vec4(finish(yarnColor(base,-.12),uv),1);
}
