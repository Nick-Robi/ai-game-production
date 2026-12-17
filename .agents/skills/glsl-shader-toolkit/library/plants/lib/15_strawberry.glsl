#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-plants-lib-15-strawberry
// Ripe strawberry. Receptacle and individual achene sockets have separate normals. uResolution only.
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
vec3 bump(float height){
    return normalize(vec3(-dFdx(height)/pixel(),-dFdy(height)/pixel(),1.));
}
float segment(vec2 p,vec2 a,vec2 b){
    vec2 v=b-a; return length(p-a-v*clamp(dot(p-a,v)/dot(v,v),0.,1.));
}

vec3 calyx(vec3 col,vec2 p,float front){
    for(int j=0;j<8;j++){
        float i=float(j),a=i*2.39996+.18*sin(i);
        vec2 ray=vec2(.39*cos(a),.17*sin(a)-.048);
        if((ray.y<-.055)!=(front>.5))continue;
        vec2 q=p-vec2(-.006,.55);
        float t=sat(dot(q,ray)/dot(ray,ray));
        float s=(q.x*ray.y-q.y*ray.x)/length(ray)+(.045+.016*sin(i))*sin(3.14*t);
        float w=(.057+.015*cos(i))*pow(max(.0,sin(3.14159*t)),.82);
        float d=max(abs(s)-w,max(-dot(q,ray),dot(q-ray,ray)));
        float fold=s/max(w,.002);
        float venation=exp(-170.*abs(s))+.25*pow(.5+.5*cos(62.*t+9.*abs(fold)),7.);
        vec3 leaf=mix(vec3(.14,.235,.059),vec3(.37,.455,.12),.47+.25*sin(a)+.18*fold);
        leaf+=vec3(.10,.091,.027)*venation;
        col=mix(col,leaf,cover(d));
    }
    return col;
}
void main(){
    vec2 p=screen(),q=turn(-.24)*(p-vec2(.00,-.025));
    float y=(q.y+.045)/.75,t=sat(.5+.5*y);
    // Broad twin shoulders taper to a blunt asymmetric apex.
    float width=.42+.26*t+.075*sin(3.14159*t)+.031*y;
    float x=(q.x-.032*(1.-t)*(1.-t))/width;
    float topIndent=.055*exp(-11.*x*x)*smoothstep(.58,.96,y);
    vec2 e=vec2(x,y+topIndent);
    float r2=dot(e,e),z=sqrt(max(.0001,1.-r2));
    vec3 bg=mix(vec3(.19,.145,.140),vec3(.39,.305,.25),.54+.2*fbm(p*5.)-.09*dot(p,p));
    vec2 shadow=(q-vec2(.09,-.25))*vec2(1.58,1.15);
    bg*=1.-.5*exp(-2.7*dot(shadow,shadow));
    vec3 col=bg;
    float lat=asin(clamp(e.y,-1.,1.)), lon=atan(e.x,z);
    // Tangent-space depressions narrow around the flanks. Search adjacent
    // bands so each tilted pit can cross the nominal latitude boundary.
    float row=round(lat*5.25),best=99.,chosen=0.;vec2 cell=vec2(0);
    for(int j=-1;j<=1;j++){
        float band=row+float(j);
        float count=max(5.,round(26.*cos(band/5.25)*(.92+.13*sin(band/5.25))));
        float phase=lon*count/6.2831853+.5*mod(band,2.)+.13*sin(1.8*band);
        float id=round(phase),seed=hash(vec2(id,band));
        vec2 v=vec2(phase-id+.13*(seed-.5),lat*5.25-band+.18*(hash(vec2(id,band+20.))-.5));
        v=turn(.23*(seed-.5))*v/vec2(.25,.34);
        float d=dot(v,v);
        if(d<best){best=d;cell=v;chosen=seed;}
    }
    float radius=sqrt(best);
    float pore=.00085*fbm(q*180.);
    float pocket=-.012*exp(-1.9*best)+.005*exp(-15.*pow(abs(radius-.85),2.));
    float height=.54*z+pocket+pore;
    vec3 n=bump(height),L=normalize(vec3(-.52,.61,.60)),H=normalize(L+vec3(0,0,1));
    float lit=max(dot(n,L),0.),gloss=pow(max(dot(n,H),0.),24.);
    float speckle=fbm(q*29.);
    vec3 skin=mix(vec3(.60,.019,.028),vec3(.93,.13,.074),
                  .26+.45*speckle+.20*t);
    skin*=.45+.66*lit;
    skin+=vec3(.28,.18,.13)*gloss;
    vec3 reflected=reflect(vec3(0,0,-1),n);
    vec2 panel=(reflected.xy-vec2(-.53,.58))*vec2(1.8,3.3);
    float softbox=exp(-13.*dot(panel,panel));
    skin+=vec3(.31,.24,.19)*softbox*(.50+.50*speckle);
    skin+=vec3(.14,.025,.015)*pow(1.-z,2.)*sat(.57+.38*e.y);
    // Each achene sits below the rim yet has its own waxy raised surface.
    vec2 pit=(cell-vec2(.015,-.06))/vec2(.38,.54);
    float rr=dot(pit,pit);

    float kernelDome=sqrt(max(.001,1.-rr));
    vec3 sn=normalize(.70*n+vec3(.55*turn(.24)*pit,.42*kernelDome));
    vec3 kernel=mix(vec3(.64,.37,.095),vec3(.97,.74,.35),chosen);
    kernel*=.55+.45*max(0.,dot(sn,L));
    kernel+=vec3(.21,.16,.08)*pow(max(dot(sn,H),0.),19.);
    skin=mix(skin,kernel,cover(rr-1.));
    col=mix(col,skin,cover(r2-1.));
    col=calyx(col,q,0.);
    col=calyx(col,q,1.);
    float stem=segment(q,vec2(-.008,.551),vec2(.088,.79));
    stem+=.005*smoothstep(.54,.80,q.y);
    col=mix(col,vec3(.29,.34,.11)*(.85+.23*noise2(q*82.)),cover(stem-.020));
    fragColor=vec4(col,1);
}
