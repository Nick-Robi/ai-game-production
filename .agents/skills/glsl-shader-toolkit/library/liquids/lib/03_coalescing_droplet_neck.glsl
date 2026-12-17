#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-liquids-lib-03-coalescing-droplet-neck
// Coalescing sessile droplets on a brushed, ruled copper-alloy surface.
// uResolution in framebuffer pixels. Optional uTime in seconds; zero shows an intermediate stage.
precision highp float;
uniform vec2 uResolution;
uniform float uTime;
out vec4 fragColor;

float hash(vec2 v) {
    vec3 p=fract(v.xyx*vec3(.1031,.1030,.0973));
    p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}

float noise2(vec2 p) {
    vec2 i=floor(p), f=fract(p);
    f=f*f*(3.0-2.0*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.0),f.x),f.y);
}

float fbm(vec2 p) {
    mat2 octave=mat2(1.73,1.12,-1.12,1.73);
    float value=0.0, weight=.53;
    for(int i=0;i<4;i++){
        value+=weight*noise2(p); p=octave*p+vec2(9.4,17.1); weight*=.50;
    }
    return value;
}

float gauss(float v) { return exp(-v*v); }

float pixel() { return 2.0/min(uResolution.x,uResolution.y); }

vec2 screen() { return (gl_FragCoord.xy-.5*uResolution)*pixel(); }

float inside(float d) { return 1.0-smoothstep(-.65*pixel(),.65*pixel(),d); }

vec3 studio(vec3 r) {
    // Softboxes, a dark flag and a warm bounce card seen in specular reflection.
    vec3 c=mix(vec3(.067,.083,.096),vec3(.44,.57,.67),smoothstep(-.5,.85,r.y));
    float left=dot(r,normalize(vec3(-.64,.72,.23)));
    float back=dot(r,normalize(vec3(.41,.43,-.80)));
    c+=vec3(.94,1.02,1.06)*smoothstep(.82,.90,left);
    c+=vec3(1.01,.79,.51)*smoothstep(.92,.975,back);
    c*=1.0-.66*smoothstep(.89,.97,dot(r,normalize(vec3(.89,.24,.30))));
    return c;
}

vec3 cameraRay(vec2 uv,vec3 eye,vec3 target,float scale) {
    vec3 f=normalize(target-eye), right=normalize(cross(f,vec3(0,1,0)));
    return normalize(f+scale*(right*uv.x+cross(right,f)*uv.y));
}

vec4 finish(vec3 color) {
    return vec4(clamp(color,0.0,1.0),1.0);
}

float liquid(vec3 p,float stage) {
    // Two unequal spherical caps approach. The growing bridge first widens at
    // the contact line and then rises between their upper surfaces.
    vec3 a=vec3(-.378+.23*stage,-.098+.095*stage,.027);
    vec3 b=vec3(.373-.26*stage,-.083+.084*stage,-.022);
    float dA=length(p-a)-(.429-.007*stage);
    float dB=length(p-b)-(.347+.015*stage);
    float blend=.047+.275*stage;
    float t=clamp(.5+.5*(dB-dA)/blend,0.0,1.0);
    return mix(dB,dA,t)-blend*t*(1.0-t);
}
vec3 waterNormal(vec3 p,float stage) {
    vec2 e=vec2(.00065,0);
    return normalize(vec3(liquid(p+e.xyy,stage)-liquid(p-e.xyy,stage),
                          liquid(p+e.yxy,stage)-liquid(p-e.yxy,stage),
                          liquid(p+e.yyx,stage)-liquid(p-e.yyx,stage)));
}
vec3 plate(vec2 p,float stage) {
    float milling=fbm(p*vec2(4.1,103.0)), patina=fbm(p*4.2);
    vec3 col=mix(vec3(.385,.262,.191),vec3(.685,.508,.364),.18+.45*milling+.35*patina);
    // Etched major/minor divisions supply scale and a feature to refract.
    float mark=floor(p.x/.148+.50);
    float tick=abs(p.x-.148*mark);
    float height=(mod(mark,5.0)<.1)?.228:.112;
    float line=max(tick-.0027,abs(p.y+.042-height*.5)-height*.5);
    float rule=abs(p.y+.042)-.0026;
    float engraving=min(line,rule);
    col*=1.0-.57*inside(engraving);
    col+=vec3(.065,.053,.037)*exp(-abs(engraving-.004)*290.0);
    float footprint=liquid(vec3(p.x,.0,p.y),stage);
    float shadow=liquid(vec3(p.x-.042,0,p.y+.028),stage);
    col*=1.0-.16*exp(-abs(shadow)*12.0)-.36*exp(-abs(footprint)*63.0);
    float contactLight=gauss((footprint-.018)/.010)*smoothstep(-.20,.48,p.x+.69*p.y);
    col+=vec3(.18,.146,.092)*contactLight;
    return col;
}
vec3 renderDrop(vec2 uv,float stage) {
    vec3 eye=vec3(.32,1.30,3.22);
    vec3 ray=cameraRay(uv,eye,vec3(-.035,.16,0),.274);
    float floorT=-eye.y/min(ray.y,-.01);
    vec3 floorP=eye+ray*floorT;
    float t=max(0.0,length(eye)-1.04);
    for(int i=0;i<68;i++){
        float d=liquid(eye+ray*t,stage);
        if(d<.0005 || t>=floorT) break;
        t+=max(d*.90,.0004);
    }
    vec3 at=eye+t*ray;
    if(t>=floorT || liquid(at,stage)>.0010) return plate(floorP.xz,stage);
    vec3 n=waterNormal(at,stage);
    vec3 rr=refract(ray,n,1.0/1.333);
    vec3 substrate=at+rr*(-at.y/min(rr.y,-.001));
    float path=length(substrate-at);
    vec3 seen=plate(substrate.xz,stage)*exp(-vec3(.33,.16,.09)*path);
    // At the far contact edge the refracted ray can leave the second interface.
    if(liquid(substrate,stage)>.0){
        float tr=.004;
        for(int j=0;j<48;j++){
            float depth=-liquid(at+tr*rr,stage);
            if(depth<.0005 || tr>=path) break;
            tr+=max(.001,depth*.90);
        }
        vec3 exitP=at+tr*rr, outN=waterNormal(exitP,stage);
        vec3 away=refract(rr,-outN,1.333);
        if(dot(away,away)<.01) away=reflect(rr,-outN);
        if(away.y<-.018)
            seen=plate((exitP+away*(-exitP.y/away.y)).xz,stage)*.91;
        else seen=studio(away)*.85;
    }
    float f=.023+.95*pow(1.0-max(dot(-ray,n),0.0),4.8);
    vec3 reflection=studio(reflect(ray,n));
    vec3 reflectDir=reflect(ray,n);
    float strip=gauss((reflectDir.x+.33*reflectDir.z+.29)/.125)*smoothstep(.41,.64,reflectDir.y);
    float warm=gauss((reflectDir.x-.52*reflectDir.z-.63)/.17)*smoothstep(.03,.48,reflectDir.y);
    vec3 body=mix(seen,reflection,f);
    body+=vec3(.50,.56,.56)*strip+vec3(.27,.191,.114)*warm;
    body+=vec3(.034,.046,.049)*path;
    return body;
}
void main() {
    float stage=.13+.87*(1.0-exp(-.42*max(0.0,uTime)));
    vec2 p=screen();
    vec3 c=.5*(renderDrop(p+vec2(.24,-.20)*pixel(),stage)+renderDrop(p-vec2(.24,-.20)*pixel(),stage));
    fragColor=finish(c);
}
