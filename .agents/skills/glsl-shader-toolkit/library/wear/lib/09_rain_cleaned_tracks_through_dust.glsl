#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-09-rain-cleaned-tracks-through-dust
// Rain on a dusty window, with merged drainage paths, dragged silt and refracting drops.
// WebGL2 fullscreen pass. Set uResolution to drawing-buffer pixels.
precision highp float;
precision highp int;
uniform vec2 uResolution;
out vec4 fragColor;

float hash(vec2 p) {
    uvec2 cell=uvec2(ivec2(floor(p)));
    uint h=(cell.x+731u)*15485863u ^ (cell.y+1871u)*32452843u;
    h=(h^(h>>13u))*49979687u;
    h=(h^(h>>16u))*67867967u;
    return float((h^(h>>11u))>>8u)/16777216.;
}

float noise(vec2 p) {
    vec2 i=floor(p), f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}

float fbm(vec2 p) {
    mat2 m=mat2(1.73,1.12,-1.12,1.73);
    vec2 a=m*p+11., b=m*a+7.;
    return .53*noise(p)+.265*noise(a)+.135*noise(b)+.07*noise(m*b);
}

float inside(float d) {
    float w=max(fwidth(d)*.65,.00001);
    return 1.-smoothstep(-w,w,d);
}

float sq(float x) { return x*x; }

float gauss(float x) { return exp(-sq(x)); }

vec3 courtyard(vec2 p) {
    float horizon=smoothstep(-.4,.76,p.y+.18*p.x);
    vec3 backdrop=mix(vec3(.08,.135,.16),vec3(.39,.53,.55),horizon);
    float block=1.-smoothstep(-.08,.09,p.y-.30+.18*p.x);
    backdrop=mix(backdrop,vec3(.15,.225,.235),block*.79);
    float mullion=gauss((p.x+.77+.18*p.y)/.05)+gauss((p.x-.87+.18*p.y)/.074);
    backdrop*=1.-.34*min(1.,mullion);
    for(int i=0;i<7;i++) {
        vec2 id=vec2(float(i),27.);
        vec2 c=vec2(-1.7+float(i)*.57,.07+.41*(hash(id)-.5));
        float light=1.-smoothstep(.035,.13,length((p-c)*vec2(.82,1.)));
        backdrop+=vec3(.65,.35,.11)*light*(.33+.51*hash(id+4.));
    }
    return backdrop;
}
float channel(float y,float center,float seed) {
    return center+.055*sin(3.3*y+seed)+.025*sin(7.7*y+.4*seed)+.018*sin(12.2*y+seed);
}
vec3 study(vec2 p) {
    float coarse=fbm(p*8.), grit=noise(p*330.);
    float haze=fbm(p*vec2(3.3,1.4));
    float clumps=smoothstep(.56,.79,noise(p*118.))*(.22+.78*coarse);
    vec3 dust=mix(vec3(.38,.32,.24),vec3(.74,.66,.51),.42*coarse+.36*haze+.22*grit);
    dust+=.067*(clumps-.19);
    vec3 behind=courtyard(p);
    dust=mix(dust,behind,.14+.14*(1.-haze));
    float clear=0., sediment=0., wetEdge=0.;
    float closestDrop=10.;
    vec2 dropVec=vec2(4.);
    for(int i=-2;i<=2;i++) {
        float irow=floor(p.x/.42+.5)+float(i);
        vec2 id=vec2(irow,41.);
        float seed=6.28*hash(id);
        float center=irow*.42+.19*(hash(id+3.)-.5);
        float bottom=-1.74+2.37*hash(id+6.);
        float junction=.10+.70*(hash(id+11.)-.5);
        float y=max(p.y,bottom);
        float line=channel(y,center,seed);
        float branch=(.11+.22*hash(id+31.))*(hash(id+2.)>.48?1.:-1.);
        // A tributary and the main channel share the same centerline downstream.
        float fork=line+branch*smoothstep(junction-.02,junction+.72,y);
        float tributary=step(.30,hash(id+26.));
        float trunk=.022+.030*hash(id+18.)+
            .021*tributary*(1.-smoothstep(junction-.1,junction+.1,y));
        float width=trunk*(.88+.19*noise(vec2(y*9.,seed)));
        float branchWidth=width*(.19+.40*hash(id+33.));
        float d=abs(p.x-line)-width;
        if(tributary>.5) d=min(d,abs(p.x-fork)-branchWidth);
        float cap=smoothstep(bottom-.015,bottom+.046,p.y);
        d+=.005*(coarse-.5)+.003*(grit-.5);
        clear=max(clear,cap*(1.-smoothstep(-.005,.005,d)));
        sediment=max(sediment,cap*gauss((d-.009)/.008)*(.23+.67*coarse));
        wetEdge=max(wetEdge,cap*gauss((d+.008)/.005)*.67);
        vec2 dv=(p-vec2(channel(bottom,center,seed),bottom))/vec2(width*1.26,width*1.80);
        dv.x*=1.-.20*clamp(-dv.y,-1.,1.);
        if(length(dv)<closestDrop){closestDrop=length(dv);dropVec=dv;}
    }
    vec3 col=mix(dust,behind+.025*(grit-.5),clear*.96);
    col=mix(col,dust*(.55+.43*clumps),sediment*.91*(1.-clear));
    // Small pinned beads survive in the dusty interstices around the broad wash marks.
    vec2 cell=floor(p*12.), f=fract(p*12.)-.5;
    f-=.55*(vec2(hash(cell+3.),hash(cell+9.))-.5);
    float bead=length(f)/(.024+.16*sq(hash(cell+20.)));
    float pinned=(1.-smoothstep(.76,1.08,bead))*smoothstep(.64,.85,hash(cell+11.))*(1.-clear);
    col=mix(col,behind*.88+vec3(.26)*gauss(length(f-vec2(-.026,.037))/.041),pinned*.79);
    col+=wetEdge*vec3(.055,.067,.062);
    float r=closestDrop;
    vec3 lens=courtyard(p-dropVec*.20)*(.60+.32*max(0.,-dropVec.y));
    lens+=vec3(.70,.81,.83)*gauss(length((dropVec-vec2(-.30,.36))*vec2(.75,1.25))/.20);
    lens+=vec3(.22,.32,.35)*gauss((r-.86)/.08)*(.5+.5*clamp(-dropVec.y,-1.,1.));
    return mix(col,lens,inside(r-1.));
}

void main() {
    vec2 position=(2.0*gl_FragCoord.xy-uResolution)/max(1.0,min(uResolution.x,uResolution.y));
    fragColor=vec4(clamp(study(position),0.0,1.0),1.0);
}
