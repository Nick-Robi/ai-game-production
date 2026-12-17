#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-02-contact-wear-on-handled-high-spots
// Polished crown and worn ribs on a patinated brass drawer pull, mounted on oak.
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

mat2 rotate(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }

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

vec3 studio(vec3 n,float rough) {
    vec3 r=reflect(vec3(0.,0.,-1.),n);
    float strip=gauss((r.x+.48*r.y+.32)/(.08+.42*rough));
    float window=smoothstep(-.18-rough,.05+rough,r.y+.43*r.x);
    float warm=gauss((r.y+.2*r.x+.40)/(.12+.26*rough));
    return vec3(.14,.17,.21)+window*vec3(.52,.58,.64)+strip*vec3(.85,.91,.97)+warm*vec3(.57,.37,.19);
}

float pull(vec3 p) {
    // A bent bar: the two returns dive into the escutcheon and the middle clears it.
    float x=abs(p.x);
    float t=smoothstep(.49,.84,x);
    vec2 crossSection=vec2(p.y,p.z-(.37-.32*t));
    float rib=.010*cos(72.*p.x)*smoothstep(.32,.50,x)*(1.-smoothstep(.69,.79,x));
    float radius=.108+.031*gauss(p.x/.42)+rib;
    float dx=max(x-.82,0.);
    return length(vec3(dx,crossSection))-radius;
}
float plate(vec3 p) {
    vec2 q=abs(p.xy)-vec2(.78,.125);
    float body=length(max(q,0.))+min(max(q.x,q.y),0.)-.112;
    return max(body,abs(p.z-.018)-.032);
}
float scene(vec3 p) { return min(p.z+.033,min(pull(p),plate(p))); }
vec3 normalAt(vec3 p) {
    float e=.001;
    return normalize(vec3(scene(p+vec3(e,0,0))-scene(p-vec3(e,0,0)),
                          scene(p+vec3(0,e,0))-scene(p-vec3(0,e,0)),
                          scene(p+vec3(0,0,e))-scene(p-vec3(0,0,e))));
}
vec3 study(vec2 p) {
    vec2 uv=rotate(.31)*(p-vec2(.015,.015));
    vec3 view=normalize(vec3(.12,-.69,1.));
    vec3 right=normalize(cross(vec3(0,1,0),view)), up=cross(view,right);
    vec3 ro=view*2.7+right*uv.x*.94+up*uv.y*.94;
    float travel=0.;
    for(int i=0;i<78;i++) {
        float d=scene(ro-travel*view);
        if(d<.00055) break;
        travel+=max(.0004,d*.66);
    }
    vec3 hit=ro-view*travel,n=normalAt(hit);
    vec3 light=normalize(vec3(-.65,.72,1.));
    float shadow=1., walk=.009;
    for(int i=0;i<28;i++) {
        float d=scene(hit+n*.003+light*walk);
        shadow=min(shadow,8.*d/walk);
        walk+=clamp(d,.006,.16);
        if(walk>1.05 || d<.0004) break;
    }
    shadow=.39+.61*clamp(shadow,0.,1.);
    vec2 xy=hit.xy;
    if(hit.z<-.024){
        float streak=fbm(vec2(xy.x*2.,xy.y*17.));
        float annual=sin(57.*xy.y+15.*streak+2.*sin(2.*xy.x));
        vec3 wood=mix(vec3(.13,.064,.039),vec3(.35,.175,.089),streak+.12*annual);
        float rays=noise(vec2(xy.x*33.+3.*streak,xy.y*185.));
        wood+=vec3(.075,.035,.010)*smoothstep(.64,.83,rays);
        return wood*shadow*(.88+.19*noise(xy*vec2(9.,240.)));
    }
    float isPull=step(pull(hit),plate(hit));
    float angle=atan(hit.y,hit.z-.37+.00001);
    vec2 metalUV=xy+vec2(.0,.26*angle)*isPull;
    float ox=fbm(metalUV*23.);
    float shoulders=smoothstep(.42,.61,abs(hit.x))*(1.-smoothstep(.68,.80,abs(hit.x)));
    float crest=.5+.5*cos(72.*hit.x);
    float handling=(1.-smoothstep(.39,.84,abs(hit.x)))*(.58+.42*n.z)+shoulders*crest*.74;
    float polish=smoothstep(.37,.91,handling+.53*(ox-.48))*isPull;
    float rub=noise(vec2(7.*metalUV.x,245.*metalUV.y));
    polish*=.90+.10*rub;
    float edgeBand=gauss((abs(hit.y)-.218)/.009);
    float patina=fbm(metalUV*8.);
    vec3 aged=mix(vec3(.16,.094,.045),vec3(.25,.28,.18),smoothstep(.43,.67,patina));
    vec3 brass=mix(aged,vec3(.89,.62,.31),polish);
    vec3 reflected=reflect(-view,n);
    vec3 clockNormal=normalize(vec3(reflected.xy,1.+reflected.z+.001));
    vec3 col=brass*(.32+.72*studio(clockNormal,mix(.56,.085,polish)));
    col+=vec3(.14,.10,.056)*polish*gauss((reflected.x-.21)/.48);
    col*=.92+.14*ox+.046*(rub-.5);
    col+=vec3(.19,.14,.072)*edgeBand*(1.-isPull);
    float pore=noise(metalUV*300.);
    col*=.94+.1*pore*(1.-polish);
    // Two slotted fixings are visible at the ends of the back plate.
    float sr=length(vec2(abs(hit.x)-.814,hit.y-.156));
    if(isPull<.5){
        col=mix(col,vec3(.44,.32,.16)*(.7+.3*ox),inside(sr-.037));
        col*=1.-.79*inside(sr-.029)*inside(abs(hit.y-.156+.4*(abs(hit.x)-.814))-.005);
    }
    return col*shadow;
}

void main() {
    vec2 position=(2.0*gl_FragCoord.xy-uResolution)/max(1.0,min(uResolution.x,uResolution.y));
    fragColor=vec4(clamp(study(position),0.0,1.0),1.0);
}
