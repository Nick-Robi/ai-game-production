#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-print-lib-05-offset-halftone-rosette
// Offset halftone rosette
precision highp float;
precision highp int;
uniform vec2 uResolution;
uniform float uOpen;
out vec4 fragColor;

float hash2(vec2 cell) {
    uvec2 v = uvec2(ivec2(floor(cell)));
    uint n = (v.x * 1597334677u) ^ (v.y * 3812015801u);
    n = (n ^ (n >> 16u)) * 2246822519u;
    return float(n ^ (n >> 13u)) / 4294967296.;
}

float noise2(vec2 p) {
    vec2 cell = floor(p), f = fract(p);
    f = f*f*(3.-2.*f);
    return mix(mix(hash2(cell),hash2(cell+vec2(1,0)),f.x),
               mix(hash2(cell+vec2(0,1)),hash2(cell+1.),f.x), f.y);
}

float cloud(vec2 p) {
    return .52*noise2(p)+.27*noise2(p*2.13+5.)+.14*noise2(p*4.37-9.)+.07*noise2(p*9.17);
}

mat2 rot(float a) { return mat2(cos(a),sin(a),-sin(a),cos(a)); }

vec2 pulpMat(vec2 uv){
    float height=0.,occlusion=0.;
    for(int sheet=0;sheet<3;sheet++){
        vec2 q=rot(.29+1.08*float(sheet))*uv*vec2(54.,116.)+float(sheet)*15.37;
        vec2 cell=floor(q),f=fract(q)-.5;
        for(int j=-1;j<=1;j++){
            vec2 id=cell+vec2(j,0);
            float seed=hash2(id+vec2(19.,37.));
            vec2 offset=vec2(.37*(seed-.5),.70*(hash2(id+81.)-.5));
            vec2 t=f-vec2(j,0)-offset;
            float s=clamp(t.x/(.33+.53*seed),-1.,1.);
            float dy=t.y-s*(hash2(id+9.)-.5)*.45-.075*sin(3.*s+seed*5.);
            float radius=(.08+.11*seed)*sqrt(max(0.,1.-s*s));
            float ribbon=clamp(1.-abs(dy)/max(.005,radius),0.,1.);
            height+=ribbon*(.15+.20*seed);
            occlusion+=exp(-pow(abs((dy+.13)/.085),2.))*(1.-s*s)*.14;
        }
    }
    return vec2(height,occlusion);
}

vec2 frame() {
    return (2.*gl_FragCoord.xy-uResolution.xy)/min(uResolution.y,uResolution.x*.9);
}

// A four-plate botanical print on uncoated stock. Coverage is sampled at each
// cell centre, independently for C, M, Y and K. Ink ridges stack in press order.
float widthAt(float t){
    return sqrt(max(0.,1.-t*t))*(.52-.24*t-.15*exp(-pow(abs((t-.48)/.30),2.)));
}
vec4 separation(vec2 p){
    vec2 q=rot(.28)*(p-vec2(-.055,-.095));
    float t=(q.y+.06)/.80,w=widthAt(t);
    float silhouette=max(abs(q.x)-w,abs(t)-1.);
    float fruit=1.-smoothstep(-.006,.006,silhouette);
    float z=sqrt(max(0.,w*w-q.x*q.x));
    float slope=(widthAt(clamp(t+.003,-.998,.998))-widthAt(clamp(t-.003,-.998,.998)))/.0048;
    vec3 n=normalize(vec3(q.x,-slope*w,z)+vec3(0,0,.00001));
    float lambert=clamp(dot(n,normalize(vec3(-.64,.50,.65))),0.,1.);
    float shadow=clamp(.96-.82*lambert-.11*n.z,0.,1.);
    float speck=smoothstep(.71,.88,noise2(q*143.));
    float flush=smoothstep(-.24,.41,q.x+.20*t+.065*cloud(q*13.));
    vec4 skin=mix(vec4(.10,.065,.61,.013),vec4(.64,.42,.88,.30),shadow);
    skin+=flush*vec4(-.02,.35,-.07,.025)+speck*vec4(.03,.06,.02,.05);
    float glint=exp(-dot((q-vec2(-.28,.12))*vec2(6.,4.),(q-vec2(-.28,.12))*vec2(6.,4.)));
    skin*=1.-.59*glint;
    vec2 shade=p-vec2(.26,-.84);
    float castTone=.39*exp(-pow(abs(shade.x/.65),2.)-pow(abs((shade.y-.085*shade.x)/.080),2.));
    vec4 ink=mix(vec4(0.),vec4(.48,.39,.37,.30),castTone);
    ink=mix(ink,skin,fruit);
    float s=clamp((q.y-.706)/.285,0.,1.);
    vec2 root=vec2(.009+.078*s+.050*s*s,.706+.285*s);
    float branch=length(q-root)-(.021-.008*s);
    ink=mix(ink,vec4(.48,.62,.78,.51),1.-smoothstep(-.001,.003,branch));
    vec2 leaf=rot(-.35)*(q-vec2(.352,.828));
    float u=leaf.x/.36;
    float mid=.036*(1.-u*u),blade=max(0.,1.-pow(abs(u),1.7));
    float leafEdge=max(abs(leaf.y-mid)-.119*blade,abs(leaf.x)-.36);
    float nerve=exp(-abs(leaf.y-mid)*420.);
    float veins=exp(-abs(fract((leaf.x-.61*abs(leaf.y-mid))*22.)-.5)*29.);
    vec4 chlorophyll=mix(vec4(.77,.30,.71,.37),vec4(.47,.16,.54,.11),smoothstep(-.08,.10,leaf.y));
    chlorophyll*=1.-.32*nerve-.13*veins;
    return clamp(mix(ink,chlorophyll,1.-smoothstep(-.002,.003,leafEdge)),0.,1.);
}
vec2 plate(vec2 p,float angle,float freq,int channel,vec2 registerOffset,vec2 paper){
    mat2 axes=rot(angle);
    vec2 st=(axes*p)*freq+registerOffset;
    vec2 cell=floor(st+.5);
    vec2 center=transpose(axes)*(cell-registerOffset)/freq;
    float cov=mix(separation(center)[channel],separation(p)[channel],.32);
    vec2 delta=st-cell;
    float v=cos(6.2831853*delta.x)+cos(6.2831853*delta.y);
    const float cut[9]=float[9](2.,1.627,1.289,.994,.733,.505,.305,.133,0.);
    float area=clamp(min(cov,1.-cov)*16.,0.,7.9999);
    int i=int(area);
    float limit=mix(cut[i],cut[i+1],fract(area))*sign(.5-cov);
    float tooth=paper.x-.16;
    float edge=v-limit+.085*tooth+.037*(noise2(p*340.+float(channel)*21.)-.5);
    float aa=clamp(.54*fwidth(v),.024,.62);
    float weight=smoothstep(-aa,aa,edge)*smoothstep(.00025,.012,cov);
    float ridge=weight*exp(-edge*edge/.060);
    return vec2(weight,ridge);
}
vec3 spot(vec2 p){
    vec2 relief=pulpMat(p*.94);
    vec2 c=plate(p,.261799,34.,0,vec2(.04,.15),relief);
    vec2 m=plate(p,1.308997,34.,1,vec2(.13,-.06),relief);
    vec2 y=plate(p,0.,34.,2,vec2(.23,.13),relief);
    vec2 k=plate(p,.785398,34.,3,vec2(-.03,.09),relief);
    float fibers=.00084*relief.x+.00051*cloud(p*82.);
    float h=fibers+.00066*c.x+.00071*m.x+.00052*y.x+.00084*k.x+
            .00075*(c.y+m.y+y.y+k.y);
    vec2 dx=dFdx(p),dy=dFdy(p);
    float det=dx.x*dy.y-dx.y*dy.x;
    vec2 grad=vec2(dFdx(h)*dy.y-dFdy(h)*dx.y,dx.x*dFdy(h)-dy.x*dFdx(h))/max(.0000001,det);
    vec3 n=normalize(vec3(-grad,1.));
    float pores=.90+.22*noise2(p*280.)-.06*relief.y;
    vec3 density=c.x*vec3(2.20,.47,.25)+m.x*vec3(.14,2.14,1.01)
           +y.x*vec3(.016,.14,2.46)+k.x*vec3(1.85,1.82,1.71);
    vec3 paperColor=vec3(.91,.838,.690)*(.96+.043*cloud(p*11.));
    vec3 body=paperColor*exp(-density*pores);
    float stacked=c.x+m.x+y.x+k.x;
    float spec=.012*stacked*pow(max(0.,dot(n,normalize(vec3(-.26,.16,1.)))),32.);
    vec3 light=normalize(vec3(-.73,.46,.73));
    return body*(.49+.78*max(0.,dot(n,light)))+spec;
}
void main(){
    vec2 screen=frame(),uv=rot(.10)*(screen*1.08+vec2(.023,-.008));
    float zoom=1.+2.6*max(0.,uOpen);
    uv=uv/zoom+vec2(.012,-.30)*(1.-1./zoom);
    vec3 color=spot(uv);
    fragColor=vec4(pow(color/(.94+.18*color),vec3(.4545)),1.);
}
