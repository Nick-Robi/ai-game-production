#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-animal-lib-02-compound-eye-facets
// Lateral fly-head study with individually curved facet lenses. uResolution only.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;

float pixel(){ return 2.0 / min(uResolution.x, uResolution.y); }
vec2 screen(){ return (gl_FragCoord.xy - 0.5*uResolution)*pixel(); }
float sat(float x){ return clamp(x,0.0,1.0); }
float hash(vec2 p){
    vec3 q=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
float noise2(vec2 p){
    vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float fbm(vec2 p){
    return .56*noise2(p)+.28*noise2(p*2.07+11.)+.16*noise2(p*4.13-5.);
}
float cover(float d){
    float aa=max(.00001,min(fwidth(d),.2))*.65;
    return 1.-smoothstep(-aa,aa,d);
}
mat2 turn(float a){ float c=cos(a),s=sin(a); return mat2(c,s,-s,c); }
float segment(vec2 p,vec2 a,vec2 b){
    vec2 v=b-a; return length(p-a-v*clamp(dot(p-a,v)/dot(v,v),0.,1.));
}

const float root3=1.73205081;
vec3 bristle(vec3 col,vec2 p,vec2 base,vec2 tip,float width){
    vec2 ray=tip-base;float t=sat(dot(p-base,ray)/dot(ray,ray));
    vec2 bend=base+t*ray+.012*sin(3.1416*t)*normalize(vec2(-ray.y,ray.x));
    return mix(col,vec3(.115,.084,.060),cover(length(p-bend)-width*(1.-.90*t)));
}
void main(){
    vec2 p=screen();
    vec3 bg=mix(vec3(.20,.227,.187),vec3(.47,.46,.345),.38+.46*fbm(p*2.2));
    // The eye sits in a narrow orbital rim embedded in the fly head capsule.
    vec2 cheek=p-vec2(.19,-.08);
    cheek.x+=.11*cheek.y*cheek.y;
    vec2 head=turn(-.20)*cheek/vec2(.855,.91);
    float hr=dot(head,head),hz=sqrt(max(.0001,1.-hr));
    vec3 hn=normalize(vec3(head,hz));
    float fuzz=fbm(p*vec2(113.,51.));
    vec3 chitin=mix(vec3(.18,.185,.126),vec3(.48,.47,.32),fuzz);
    chitin*=.49+.58*max(dot(hn,normalize(vec3(-.43,.65,.62))),0.);
    float scute=abs(head.x-.79+.21*head.y+.10*sin(4.*head.y));
    chitin*=1.-.32*exp(-43.*scute);
    vec3 col=mix(bg,chitin,cover(hr-1.));
    // The first flagellomere and its arista define the frontal side of the head.
    vec2 antenna=turn(-.46)*(p-vec2(.762,.38))/vec2(.097,.161);
    float ar=dot(antenna,antenna);
    vec3 an=normalize(vec3(antenna,sqrt(max(.001,1.-ar))));
    vec3 auburn=vec3(.49,.32,.176)*(.48+.52*max(dot(an,normalize(vec3(-.52,.62,.58))),0.));
    auburn*=.88+.20*fbm(p*120.);
    col=mix(col,auburn,cover(ar-1.));
    vec2 root=vec2(.790,.443),apex=vec2(.95,.74);
    col=bristle(col,p,root,apex,.006);
    for(int j=1;j<8;j++){
        float v=float(j)/8.;vec2 base=mix(root,apex,v);
        float len=.085*(1.-v)+.017;
        col=bristle(col,p,base,base+vec2(len,.69*len),.0024);
        col=bristle(col,p,base,base+vec2(-.32*len,len),.0021);
    }
    vec2 eye=turn(.20)*(p-vec2(-.085,.07))/vec2(.70,.825);
    float r=length(eye),z=sqrt(max(.00001,1.-r*r));
    float band=abs(r-1.016);
    vec3 rim=mix(vec3(.115,.092,.069),vec3(.49,.417,.252),sat(.42+.45*eye.y+.23*fuzz));
    col=mix(col,rim,cover(band-.033));
    // Project a locally hexagonal sheet onto the dome. The inverse projection
    // yields each optical axis and a tangent basis for that lens's convex cap.
    float density=24.;
    vec2 chart=eye/(1.+z)*density;
    vec2 cell=vec2(1.,root3),a=mod(chart+.5*cell,cell)-.5*cell;
    vec2 b=mod(chart,cell)-.5*cell;
    vec2 local=dot(a,a)<dot(b,b)?a:b;
    vec2 center=(chart-local)/density;
    vec2 id=round((chart-local)*vec2(2.,2./root3));
    float k=dot(center,center);
    vec3 axis=vec3(2.*center,1.-k)/(1.+k);
    vec3 tx=normalize(vec3(1.-2.*center.x*center.x/(1.+k),-2.*center.x*center.y/(1.+k),-axis.x));
    vec3 ty=cross(axis,tx);
    vec3 cap=.69*(local.x*tx+local.y*ty);
    vec2 s=abs(local);
    float edge=.5-max(s.x,dot(s,vec2(.5,.5*root3)));
    float footprint=max(length(dFdx(chart)),length(dFdy(chart)));
    float resolve=1.-smoothstep(.20,.78,footprint);
    vec3 globe=normalize(vec3(eye,z));
    vec3 lens=normalize(mix(globe,axis+cap,resolve));
    float seam=smoothstep(.007,.075+.3*min(.3,footprint),edge);
    float variation=mix(.5,hash(id+7.),resolve),pigment=fbm(center*8.+11.);
    vec3 L=normalize(vec3(-.47,.56,.69)),H=normalize(L+vec3(0,0,1));
    vec3 shell=mix(vec3(.285,.061,.047),vec3(.73,.225,.120),.40*variation+.6*pigment);
    float absorption=exp(-18.*dot(axis.xy-vec2(.13,-.12),axis.xy-vec2(.13,-.12)));
    shell*=1.-.51*absorption;
    shell*=.52+.60*max(dot(lens,L),0.);
    // A broad softbox establishes globe curvature; its narrow reflection
    // breaks up across the individual hard corneal lens surfaces.
    shell+=vec3(.32,.29,.217)*pow(max(dot(lens,H),0.),12.);
    shell+=vec3(.73,.71,.56)*pow(max(dot(lens,H),0.),125.);
    shell*=mix(.60,1.,mix(.81,seam,resolve));
    float socket=length(local-vec2(.0,.47));
    shell*=1.-.41*exp(-80.*socket*socket)*smoothstep(.60,.75,variation)*resolve;
    vec2 hair=local-vec2(.015,.43);
    float tactile=segment(hair,vec2(0.),vec2(.12,-.22));
    shell=mix(shell,vec3(.22,.106,.055),.64*resolve*(1.-smoothstep(.012,.04+min(.08,footprint*.27),tactile))*smoothstep(.51,.70,variation));
    col=mix(col,shell,cover(r-1.));
    // Mechanosensory setae rise from cuticle at the orbital rim.
    for(int j=0;j<26;j++){
        float i=float(j),ang=-2.42+3.65*i/25.,h=hash(vec2(i,5.));
        vec2 normal=vec2(cos(ang),sin(ang));
        vec2 base=turn(-.20)*(normal*vec2(.736,.864))+vec2(-.085,.07);
        vec2 tip=base+turn(.40+.35*h)*normal*(.061+.070*h);
        col=bristle(col,p,base,tip,.003+.002*h);
    }
    fragColor=vec4(col,1);
}
