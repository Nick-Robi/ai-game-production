#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-animal-lib-01-human-iris-fibres-responding-to-pupil-dilation
// Optional uDilation (0..1) dilates the pupil and compresses the stroma inside a fixed limbus.
precision highp float;
uniform vec2 uResolution;
uniform float uDilation;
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
mat2 turn(float a){ float c=cos(a),s=sin(a); return mat2(c,s,-s,c); }
vec3 bump(float height){
    return normalize(vec3(-dFdx(height)/pixel(),-dFdy(height)/pixel(),1.));
}

const float limbus=.80;
float periodicNoise(float angle,float cells,float radius){
    float u=angle*cells/6.2831853;
    vec2 id=vec2(mod(floor(u),cells),floor(radius));
    vec2 nextID=vec2(mod(id.x+1.,cells),id.y);
    vec2 f=vec2(fract(u),fract(radius));f=f*f*(3.-2.*f);
    return mix(mix(hash(id),hash(nextID),f.x),
               mix(hash(id+vec2(0,1)),hash(nextID+vec2(0,1)),f.x),f.y);
}
void main(){
    vec2 p=screen(),dir=normalize(p+vec2(.00001));
    float r=length(p),a=atan(dir.y,dir.x),ctrl=sat(uDilation);
    float pupil=mix(.216,.532,ctrl);
    float t=sat((r-pupil)/(limbus-pupil));
    float collar=.31+.15*(periodicNoise(a,21.,.3)-.5)+.052*sin(8.*a);
    // Long bundles divide around irregular radial crypts. Tissue-space t
    // carries both crypts and trabeculae when the pupil margin moves.
    float whorl=.070*sin(5.*a+2.2*t)+.064*(periodicNoise(a,19.,2.8*t)-.5);
    float streak=a+whorl+.027*sin(15.*a+6.*t)*sin(3.14*t);
    float bundles=periodicNoise(streak,157.,4.*t);
    float fibre=periodicNoise(streak+.012*sin(a*19.+7.*t),391.,6.4*t);
    float crypts=periodicNoise(streak,57.,1.5+5.8*t);
    float crypt=smoothstep(.51,.78,crypts)*exp(-24.*pow(abs(t-collar-.12),2.));
    float ridge=1.-smoothstep(.04,.16,abs(t-collar));
    float cuff=exp(-43.*abs(t-collar-.03));
    float furrowAngle=t*103.+4.3*periodicNoise(a,9.,.6)+1.9*sin(4.*a);
    float furrow=pow(.5+.5*cos(furrowAngle),9.)*smoothstep(.64,.88,t)
               *smoothstep(.15,.64,periodicNoise(a,11.,2.))*mix(.37,1.,ctrl);
    float laceAngle=streak+.023*sin(17.*a+11.*t)+.014*sin(31.*a-7.*t);
    float ridges=periodicNoise(laceAngle,243.,10.*t);
    float lace=smoothstep(.48,.84,ridges)*smoothstep(.08,.67,bundles);
    float threadAngle=streak+.050*crypt*sin(18.*a+1.3);
    float threads=cos(223.*threadAngle+3.1*bundles+1.3*sin(9.*t+a));
    float resolved=1.-smoothstep(.6,2.7,223.*fwidth(threadAngle));
    lace+=.42*resolved*pow(.5+.5*threads,5.)*(1.-crypt);
    float relief=.0033*lace+.007*bundles+.0042*fibre+.014*cuff-.010*crypt-.009*furrow;
    vec3 n=bump(relief);vec3 L=normalize(vec3(-.55,.59,.65));
    vec3 green=mix(vec3(.18,.265,.235),vec3(.58,.62,.46),.68*bundles+.32*fibre);
    float honey=(1.-smoothstep(collar-.13,collar+.17,t))*(.48+.40*periodicNoise(a,13.,1.));
    vec3 stroma=mix(green,mix(vec3(.37,.24,.11),vec3(.76,.51,.235),fibre),honey);
    stroma*=(.65+.4*max(dot(n,L),0.))*(1.-.53*crypt-.29*furrow);
    stroma+=vec3(.105,.105,.071)*lace;
    stroma+=vec3(.13,.107,.062)*(cuff+.18*ridge)*(.33+.60*bundles);
    stroma*=1.-.66*smoothstep(.86,1.,t);
    stroma=mix(vec3(.115,.080,.052),stroma,smoothstep(.009,.045,t+.01*(bundles-.5)));
    // Damp sclera and a soft peripheral shadow from the corneoscleral border.
    vec3 sclera=mix(vec3(.70,.63,.57),vec3(.91,.87,.78),.6+.22*fbm(p*8.));
    float vessel=abs(sin(14.*a+1.9*sin(5.*r+7.*a)+1.1*sin(13.*r+3.*a)));
    sclera=mix(sclera,vec3(.65,.34,.31),.22*exp(-23.*vessel)*smoothstep(.83,1.29,r));
    sclera*=.90-.15*exp(-18.*abs(r-limbus))+.04*p.y;
    vec3 col=mix(stroma,sclera,smoothstep(limbus-.009,limbus+.013,r));
    col=mix(vec3(.014,.019,.018),col,smoothstep(pupil-pixel(),pupil+pixel(),r));
    // The catchlight stays on the cornea as the pupil moves beneath it.
    vec2 w=turn(-.32)*(p-vec2(-.252,.278));
    float box=length(max(abs(w)-vec2(.050,.021),vec2(0.)))-.009;
    float reflection=(1.-smoothstep(-.002,.009,box))*(.64+.16*w.y/.04);
    col=mix(col,vec3(.985,.98,.91),sat(reflection));
    col+=vec3(.115,.132,.125)*exp(-17.*dot(p+vec2(.22,-.27),p+vec2(.22,-.27)));
    fragColor=vec4(col,1);
}
