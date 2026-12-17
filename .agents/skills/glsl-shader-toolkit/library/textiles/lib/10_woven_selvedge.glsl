#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-textiles-lib-10-woven-selvedge
// Shuttle-woven selvedge | doubled-back ecru picks enclose a vermilion tracer.
// WebGL2: draw a fullscreen triangle with uResolution set to the framebuffer size.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;
const float PI=3.14159265359;
const float TAU=6.28318530718;
float sq(float x) { return x*x; }
float hash(vec2 p) {
    vec3 v=fract(p.xyx*vec3(.1031,.11369,.13787));
    v+=dot(v,v.yzx+19.19);
    return fract((v.x+v.y)*v.z);
}
float noise(vec2 p) {
    vec2 i=floor(p), f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float pixel() { return 2./max(1.,min(uResolution.x,uResolution.y)); }
vec2 field() { return (gl_FragCoord.xy-.5*uResolution)*pixel(); }
mat2 turn(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }
float aa(float d,float footprint) { return 1.-smoothstep(-footprint*.55,footprint*.55,d); }
float band(float phase,float footprint) { return cos(phase)*exp(-.11*sq(min(footprint,12.))); }
vec3 backdrop(vec2 p,vec3 tint) {
    return tint*(.86+.20*noise(p*3.)+.07*noise(p*32.)+.045*noise(p*130.));
}

vec3 spun(vec3 dye,float side,float phase,float fp) {
    side=clamp(side,-1.,1.);
    float crown=sqrt(max(0.,1.-side*side));
    float helix=phase+2.5*asin(side);
    float plies=band(helix,fp*10.);
    float lint=band(3.*helix+side,fp*30.);
    return dye*(.56+.39*crown-.19*side+.073*plies+.037*lint);
}
void main() {
    vec2 p=turn(.27)*field();
    float edge=.38+.098*sin(2.3*p.y)+.021*sin(7.*p.y);
    vec2 g=vec2((p.x-edge)*17.,p.y*20.);
    float fp=pixel()*20.;
    vec3 c=backdrop(p,vec3(.45,.375,.30));
    c*=1.-.45*exp(-max(g.x-.95,0.)*.98);
    // A separate tightly set group of undyed warp ends closes the blue cloth.
    float ix=floor(g.x+.5),iy=floor(g.y+.5);
    float wobble=.055*sin(2.1*g.y+ix)+.032*sin(.72*g.y+ix*3.);
    float x=g.x-ix-wobble;
    float drift=.044*sin(1.5*g.x+iy*2.)*(1.-smoothstep(-4.,-.5,g.x));
    float y=g.y-iy-drift;
    float parity=1.-2.*mod(ix+iy,2.);
    float zw=.29*parity*cos(PI*y);
    float zf=-.29*parity*cos(PI*x);
    float width=mix(.43,.38,hash(vec2(ix,5.)));
    float warpMask=aa(abs(x)-width,fp)*step(ix,.1);
    float weftMask=aa(abs(y)-.389,fp);
    vec3 indigo=mix(vec3(.138,.228,.283),vec3(.29,.40,.43),hash(vec2(ix,3.))*.75);
    vec3 dye=ix< -6.5?indigo:vec3(.83,.79,.64);
    if(ix==-3. || ix==-4.) dye=vec3(.66,.204,.154);
    vec3 warp=spun(dye,x/width,g.y*9.+ix,fp);
    vec3 pick=mix(vec3(.40,.48,.48),vec3(.76,.73,.61),smoothstep(-7.,-5.5,g.x));
    vec3 weft=spun(pick,y/.389,g.x*9.+iy,fp);
    // The outer bend joins two successive picks and turns over the last end.
    if(g.x>0.) {
        float v=mod(g.y+.5,2.)-1.;
        vec2 e=vec2(g.x/.65,v/.5);
        float radius=length(e);
        float signedDist=(radius-1.)*.55;
        float theta=atan(e.y,max(e.x,.0001));
        weftMask=aa(abs(signedDist)-.36,fp);
        weft=spun(vec3(.78,.75,.63),signedDist/.36,theta*5.+floor(g.y*.5)*2.,fp);
        zf=.29*sin(theta);
    }
    if(g.x<0.) c=vec3(.095,.105,.097);
    warp*=.72+.28*smoothstep(-.22,.22,zw);
    weft*=.73+.27*smoothstep(-.22,.22,zf);
    float warpFront=smoothstep(-.09,.09,zw-zf);
    // Contact shade follows the upper yarn across each change of shed.
    warp*=1.-.21*(1.-warpFront)*exp(-sq((abs(y-.055)-.38)/.135));
    weft*=1.-.23*warpFront*exp(-sq((abs(x-.06)-width)/.15));
    c=mix(c,warp,warpMask);
    c=mix(c,weft,weftMask);
    c=mix(c,warp,warpFront*warpMask);
    fragColor=vec4(c*(.96+.065*noise(p*2.)),1.);
}
