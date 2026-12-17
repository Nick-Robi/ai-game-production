#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-textiles-lib-02-cable-knit-crossings
// Aran cable | two two-wale stockinette panels cross above a purl ground.
// WebGL2: draw a fullscreen triangle. Set uResolution to the viewport in pixels.
precision highp float;
precision highp int;
uniform vec2 uResolution;
out vec4 fragColor;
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

const vec3 stitch[8]=vec3[8](
 vec3(-.02,-.34,.08),vec3(-.24,.13,.20),vec3(-.28,.47,-.06),vec3(.00,.56,-.18),
 vec3(.28,.47,-.06),vec3(.24,.13,.20),vec3(.045,-.34,.08),vec3(.42,-.43,-.16));
vec3 stitchKnot(int k,vec2 id){vec3 a=stitch[(k+8)%8];a.x+=.82*floor(float(k)/8.);a.xy+=id*vec2(.82,.63);return a;}
float displacement(float y,float lane){return lane*1.16*tanh(2.2*sin(.62*y));}
vec3 place(vec3 a,float lane){
    float w=sin(.62*a.y);
    float crossing=exp(-sq(w*2.7));
    a.x+=displacement(a.y,lane);
    a.z+=.37+.48*lane*cos(.62*a.y)*crossing+.055*cos(a.x*2.);
    return a;
}
void main(){
    vec2 uv=screen(),p=rot(.085)*uv*7.4;p+=vec2(.08,.44);
    setup(p,7.4/max(1.,min(uResolution.x,uResolution.y)));
    vec3 base=vec3(.24,.211,.167);
    // Reverse the stitch depth in the ground to expose its purl heads.
    vec2 gauge=vec2(.69,.43),cell=floor(p/gauge+.5);
    for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++){
        vec2 id=cell+vec2(i,j);
        float run=id.x*1.83;
        for(int k=0;k<8;k++){
            vec3 a=stitchKnot(k,vec2(0)),b=stitchKnot(k+1,vec2(0)),prev=a;
            for(int m=1;m<=2;m++){
                vec3 now=cubic(stitchKnot(k-1,vec2(0)),a,b,stitchKnot(k+2,vec2(0)),float(m)*.5);
                vec3 scale=vec3(gauge/vec2(.82,.63),-.73);
                vec3 basePos=vec3(id*gauge,-.15);
                tube(basePos+prev*scale,basePos+now*scale,.115,run,vec3(.635,.56,.438),0.);
                run+=length((now-prev)*scale);prev=now;
            }
        }
    }
    // Reorder the entire stitch groups, with proper depth only at their crossing.
    for(int group=0;group<2;group++){
        float lane=float(group)*2.-1.;
        for(int j=-1;j<=1;j++)for(int i=0;i<2;i++){
            vec2 id=vec2(float(i)-.5,floor(p.y/.63+.5)+float(j));
            if(abs(p.x-displacement(id.y*.63,lane)-id.x*.82)>1.55)continue;
            float seed=rnd(id+lane*11.);vec3 wool=mix(vec3(.74,.642,.485),vec3(.88,.774,.602),seed*.51);
            // The passing band cuts the light reaching the recessed stitches at its shoulder.
            float under=smoothstep(.0,.74,-lane*cos(.62*p.y));
            float reach=abs(p.x-displacement(p.y,-lane));
            wool*=1.-.24*under*exp(-sq(sin(.62*p.y)*2.2))*(1.-smoothstep(.59,1.19,reach));
            float run=id.x*2.63+.18*id.y;
            for(int k=0;k<8;k++){
                vec3 a=stitchKnot(k,id),b=stitchKnot(k+1,id),prev=place(a,lane);
                if(i==1)prev.z-=.82*smoothstep(.29,.62,a.x-id.x*.82);
                for(int m=1;m<=3;m++){
                    vec3 local=cubic(stitchKnot(k-1,id),a,b,stitchKnot(k+2,id),float(m)/3.);
                    vec3 now=place(local,lane);
                    if(i==1)now.z-=.82*smoothstep(.29,.62,local.x-id.x*.82);
                    tube(prev,now,.154,run,wool,0.);run+=length(now-prev);prev=now;
                }
            }
        }
    }
    fragColor=vec4(finish(yarnColor(base,-.40),uv),1);
}
