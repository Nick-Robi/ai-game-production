#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-14-melting
// A thawing piece of ice on veined slate, with trapped air and a shallow melt pool.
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

float box(vec2 p,vec2 halfSize,float radius) {
    vec2 d=abs(p)-halfSize+radius;
    return length(max(d,0.0))+min(max(d.x,d.y),0.0)-radius;
}

vec3 stone(vec2 p) {
    float fleck=fbm(p*42.0), strata=fbm(p*vec2(3.3,15.0));
    float vein=abs(sin(3.2*p.y+1.8*p.x+3.8*fbm(p*2.1)+.8*strata));
    vec3 c=mix(vec3(.185,.215,.223),vec3(.39,.404,.393),strata);
    c*=.73+.45*fleck;
    c+=vec3(.18,.157,.128)*exp(-vein*40.0);
    return c;
}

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

float ice(vec3 p,float melt) {
    float height=.86-.22*melt;
    p.x+=.033*p.y+.024*sin(5.1*p.z+2.1*p.y);
    p.y-=.5*height-.010;
    float bevel=.108+.073*melt+.012*sin(5.0*p.x-3.0*p.z);
    vec3 d=abs(p)-vec3(.48,height*.5,.413)+bevel;
    return length(max(d,0.0))+min(max(d.x,max(d.y,d.z)),0.0)-bevel;
}
vec3 iceNormal(vec3 p,float melt) {
    vec2 e=vec2(.0008,0);
    return normalize(vec3(ice(p+e.xyy,melt)-ice(p-e.xyy,melt),
                          ice(p+e.yxy,melt)-ice(p-e.yxy,melt),
                          ice(p+e.yyx,melt)-ice(p-e.yyx,melt)));
}
float puddle(vec2 p,float melt) {
    p-=vec2(.15,-.09);
    float a=atan(p.y,p.x);
    float bound=.77+.16*melt+.078*sin(3.0*a+.7)+.061*cos(5.0*a-1.4)+.036*sin(7.0*a);
    return length(p*vec2(.87,1.09))-bound;
}
vec3 ground(vec2 p,vec3 ray,float melt) {
    vec3 dry=stone(p*1.12)*vec3(1.18,1.04,.96);
    dry=mix(dry,vec3(.39,.433,.448),.32);
    float d=puddle(p,melt);
    vec2 e=vec2(.002,0);
    vec2 grad=vec2(puddle(p+e,melt)-puddle(p-e,melt),puddle(p+e.yx,melt)-puddle(p-e.yx,melt))/.004;
    vec3 n=normalize(vec3(.36*grad.x*gauss(d/.020),1.0,.36*grad.y*gauss(d/.020)));
    vec3 transmit=stone(p+refract(ray,n,.75).xz*.017);
    vec3 liquid=mix(.7*dry+.3*transmit,studio(reflect(ray,n)),.086+.53*pow(1.0-abs(dot(ray,n)),3.0));
    liquid*=vec3(.82,.91,.94);
    liquid+=vec3(.30,.34,.31)*gauss(d/.008)*(.19+.81*max(n.x-n.z,0.0));
    vec3 col=mix(dry,liquid,inside(d));
    float foot=box(p,vec2(.46,.388),.13);
    float shade=box(p-vec2(.13,-.085),vec2(.50,.42),.13);
    col*=1.0-.24*exp(-max(shade,0.0)*4.6)-.35*exp(-max(foot,0.0)*25.0);
    float meniscus=gauss((foot-.021)/.011)*smoothstep(-.04,.55,p.x+p.y);
    col+=vec3(.095,.123,.125)*meniscus;
    return mix(col,vec3(.31,.351,.365),smoothstep(3.0,13.0,length(p))*.89);
}
vec3 beyond(vec3 p,vec3 ray,float melt) {
    if(ray.y<-.0001) {
        vec3 floorColor=ground((p+ray*(-p.y/ray.y)).xz,ray,melt);
        return mix(vec3(.31,.351,.365),floorColor,smoothstep(.0,.085,-ray.y));
    }
    return mix(vec3(.31,.351,.365),studio(ray)*.77,.56*smoothstep(.0,.22,ray.y));
}
vec3 sampleScene(vec2 uv,float melt) {
    vec3 eye=vec3(2.13,1.37,3.13);
    vec3 ray=cameraRay(uv,eye,vec3(.025,.29,0),.253);
    float floorT=-eye.y/min(ray.y,-.001);
    float t=max(0.0,length(eye)-1.20);
    for(int i=0;i<66;i++){
        float d=ice(eye+ray*t,melt);
        if(d<.0006 || t>=floorT || t>6.0) break;
        t+=d*.91;
    }
    vec3 hit=eye+ray*t;
    if(t>=floorT || t>6.0 || ice(hit,melt)>.0015) return beyond(eye,ray,melt);
    vec3 normal=iceNormal(hit,melt);
    vec3 insideRay=refract(ray,normal,1.0/1.309);
    float travel=.005;
    for(int i=0;i<78;i++){
        float depth=-ice(hit+travel*insideRay,melt);
        if(depth<.0004) break;
        travel+=max(depth*.85,.0015);
    }
    vec3 exitAt=hit+insideRay*travel;
    vec3 exitN=iceNormal(exitAt,melt);
    vec3 outRay=refract(insideRay,-exitN,1.309);
    // An internal reflection can send the viewer back down to the slate.
    if(dot(outRay,outRay)<.01) {
        vec3 bounce=reflect(insideRay,-exitN);
        float span=.005;
        for(int i=0;i<40;i++){
            float depth=-ice(exitAt+bounce*span,melt);
            if(depth<.0007) break;
            span+=max(.0015,.88*depth);
        }
        exitAt+=span*bounce;
        vec3 n2=iceNormal(exitAt,melt);
        outRay=refract(bounce,-n2,1.309);
        if(dot(outRay,outRay)<.01) outRay=bounce;
    }
    vec3 trans=beyond(exitAt+.003*outRay,outRay,melt)*exp(-travel*vec3(.38,.13,.055));
    // Submillimetre air pockets cluster along the last-to-freeze core.
    vec3 mid=hit+insideRay*.54*travel;
    float cloud=exp(-dot((mid-vec3(.01,.32,.02))*vec3(4.1,3.7,4.2),(mid-vec3(.01,.32,.02))*vec3(4.1,3.7,4.2)));
    float fog=fbm(mid.xz*17.0+mid.y*vec2(3.0,-5.0));
    trans=mix(trans,vec3(.69,.798,.804),cloud*(.21+.57*fog)*min(1.0,travel*2.1));
    float bubbles=0.0;
    for(int i=0;i<49;i++){
        vec2 id=vec2(i,7);
        vec3 center=vec3((hash(id)-.5)*.53,.14+.47*hash(id+7.8),(hash(id+2.0)-.5)*.37);
        float along=clamp(dot(center-hit,insideRay),0.0,travel);
        vec3 from=center-hit-along*insideRay;
        float radius=.005+.019*pow(hash(id+5.6),2.0);
        float rim=abs(length(from)-radius);
        bubbles+=exp(-rim/max(.0017,pixel()*.68))*(.22+.32*smoothstep(-.01,.01,from.y));
    }
    float f=.021+.84*pow(1.0-max(dot(-ray,normal),0.0),4.5);
    vec3 reflectDir=reflect(ray,normal);
    vec3 col=mix(trans,studio(reflectDir),.072+.83*f);
    float ribbon=gauss((reflectDir.x+.34*reflectDir.z+.34)/.14)*smoothstep(.18,.59,reflectDir.y);
    col+=vec3(.21,.23,.23)*ribbon;
    col+=vec3(.48,.57,.57)*min(1.0,bubbles);
    col+=vec3(.073,.10,.11)*min(travel,1.0);
    return col;
}
void main() {
    float melt=.30+.67*(1.0-exp(-.18*max(uTime,0.0)));
    vec2 p=screen();
    vec3 col=(sampleScene(p+pixel()*vec2(-.26,.17),melt)+sampleScene(p+pixel()*vec2(.26,-.17),melt))*.50;
    fragColor=finish(col);
}
