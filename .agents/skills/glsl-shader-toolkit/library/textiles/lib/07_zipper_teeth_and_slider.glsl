#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-textiles-lib-07-zipper-teeth-and-slider
// Brass zip on indigo twill | crimped teeth, slider flanges, bridge and pierced pull.
// WebGL2: draw a fullscreen triangle with uResolution set to the framebuffer size.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;
const float PI=3.14159265359;
const float TAU=6.28318530718;
float sat(float x) { return clamp(x,0.,1.); }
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
float box(vec2 p,vec2 extent,float r) {
    vec2 q=abs(p)-extent+r;
    return length(max(q,0.))+min(max(q.x,q.y),0.)-r;
}
float segment(vec2 p,vec2 a,vec2 b) {
    vec2 v=b-a;
    return length(p-a-v*sat(dot(p-a,v)/max(dot(v,v),1e-8)));
}
vec3 backdrop(vec2 p,vec3 tint) {
    return tint*(.86+.20*noise(p*3.)+.07*noise(p*32.)+.045*noise(p*130.));
}
float weave(vec2 uv,float fp) {
    // Two intersecting yarn systems. Each arches above alternate crossings.
    vec2 g=uv+.105*vec2(noise(vec2(uv.y*.17,1.)),noise(vec2(uv.x*.17,6.)));
    vec2 cell=floor(g+.5), f=fract(g+.5)-.5;
    float parity=1.-2.*mod(cell.x+cell.y,2.);
    vec2 roundness=sqrt(max(vec2(0.),1.-(f*f)/(.515*.515)));
    vec2 z=roundness*.56+parity*vec2(cos(PI*f.y),-cos(PI*f.x))*.21;
    float warp=smoothstep(-.075,.075,z.x-z.y);
    float arc=mix(roundness.y,roundness.x,warp);
    float face=mix(f.y,-f.x,warp);
    float thread=mix(g.x+f.y*.87,g.y-f.x*.87,warp);
    float twist=band(thread*15.,fp*15.);
    float contact=1.-.26*exp(-abs(z.x-z.y)*9.);
    float value=(.62+.36*arc+.24*face+.063*twist)*contact;
    return mix(value,.88,smoothstep(.30,1.15,fp));
}

float spread(float y) { return .018+.55*pow(max(y+.01,0.),1.38); }
float hardware(vec2 p,int part) {
    float s=spread(p.y);
    if(part==0) {
        float closest=100.;
        for(int i=0;i<2;i++){
            float side=float(i)*2.-1.;
            vec2 q=vec2(side*p.x-s,mod(p.y+.061*float(i),.122)-.061);
            // Each jaw grips the beaded tape. The stepped head mates half a pitch out.
            float jaw=box(q-vec2(.097,0.),vec2(.054,.046),.013);
            float shank=box(q-vec2(.052,.003),vec2(.062,.031),.016);
            float head=box(q-vec2(-.005,.018),vec2(.035,.034),.017);
            float notch=box(q-vec2(.134,0.),vec2(.021,.009),.005);
            closest=min(closest,max(min(jaw,min(head,shank)),-notch));
        }
        return closest;
    }
    vec2 q=p-vec2(.002,.085);
    if(part==1) {
        float waist=mix(.144,.229,smoothstep(-.20,.19,q.y));
        return box(vec2(q.x,q.y),vec2(waist,.255),.073);
    }
    if(part==2) {
        // The crossbar is visible through the window in the pull.
        return box(q-vec2(0.,.056),vec2(.087,.091),.052);
    }
    vec2 tab=turn(-.36)*(q-vec2(.067,-.129));
    float width=.077+.023*(1.-smoothstep(-.05,.11,tab.y));
    float outline=box(tab,vec2(width,.281),.053);
    float opening=box(tab-vec2(0.,-.104),vec2(.052,.098),.034);
    float eye=box(tab-vec2(0.,.190),vec2(.038,.046),.025);
    return max(outline,-min(opening,eye));
}
vec3 metal(vec2 p,int part,float d) {
    float e=.0014;
    vec2 grad=vec2(hardware(p+vec2(e,0),part)-hardware(p-vec2(e,0),part),
                   hardware(p+vec2(0,e),part)-hardware(p-vec2(0,e),part))/(2.*e);
    float bevel=1.-smoothstep(0.,part==0?.010:.025,max(-d,0.));
    if(part==2) bevel*=.72;
    vec2 curvature=part==0?vec2(-.08,.17):vec2(p.x*.95,.19+p.y*.14);
    vec3 n=normalize(vec3(grad*bevel*3.1+curvature,1.));
    vec3 r=reflect(vec3(0,0,-1),n);
    float panel=.75*exp(-sq((r.x+.28*r.y+.32)*2.6))+.52*exp(-sq((r.y-.71)*5.7));
    if(part==1) panel+=.13*exp(-sq((p.x+.085)*9.));
    float burnish=noise(p*36.);
    vec3 bronze=vec3(.40,.308,.197)*(.63+.38*max(0.,n.y)+.19*burnish);
    bronze+=vec3(.57,.50,.37)*panel;
    bronze*=.96+.035*band(p.y*653.+7.*noise(p*39.),pixel()*653.);
    float patina=noise(p*90.)*.55+noise(p*28.)*.45;
    bronze*=.88+.18*patina+.05*bevel;
    return bronze;
}
void main() {
    vec2 p=turn(-.31)*field()*.84;
    float fp=pixel()*.84;
    float side=abs(p.x)-spread(p.y);
    float twill=weave(p*95.,fp*95.);
    float bias=band(365.*(p.x+.59*p.y)+3.*noise(p*27.),fp*365.);
    vec3 denim=vec3(.19,.29,.36)*(.69+.36*twill+.12*bias);
    denim+=vec3(.08,.079,.06)*pow(noise(p*104.),4.);
    vec3 c=backdrop(p,vec3(.122,.105,.093));
    float tape=aa(.096-side,fp);
    vec3 webbing=vec3(.27,.32,.32)*weave(vec2(side*120.,p.y*65.),fp*103.);
    c=mix(c,webbing,tape);
    float bead=abs(side-.123);
    c=mix(c,vec3(.42,.39,.295)*(.62+.32*sqrt(max(0.,1.-sq(bead/.032)))),aa(bead-.032,fp));
    float lip=side-.255-.009*sin(5.*p.y);
    c*=1.-.41*exp(-abs(lip)*47.);
    c=mix(c,denim*(.81+.17*smoothstep(0.,.055,lip)),aa(-lip,fp));
    for(int i=0;i<2;i++) {
        float q=lip-.043-.073*float(i);
        float phase=mod(p.y+.038*float(i),.113)-.0565;
        float stitch=segment(vec2(q,phase),vec2(0,-.038),vec2(.003,.038));
        c*=1.-.32*exp(-sq(stitch/.012));
        c=mix(c,vec3(.78,.57,.32)*(.81+.13*band(phase*450.+q*170.,fp*460.)),
              aa(stitch-.0061,fp));
    }
    for(int layer=0;layer<4;layer++) {
        int part=layer==2?3:(layer==3?2:layer);
        float d=hardware(p,part);
        float shadow=hardware(p+vec2(.012,.022)*(1.+float(part)*.35),part);
        c*=1.-.48*exp(-max(shadow,0.)*49.);
        // The near wall of each stamping is visible below its bevel.
        float wall=hardware(p-vec2(.003,-.008)*(part==0?1.:1.65),part);
        c=mix(c,vec3(.32,.24,.15),aa(wall,fp));
        if(d<fp) c=mix(c,metal(p,part,d),aa(d,fp));
    }
    fragColor=vec4(c,1.);
}
