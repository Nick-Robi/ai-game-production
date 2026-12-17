#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-wear-lib-06-salt-efflorescence-on-masonry
// Wicking salt on fired brick, with recessed lime joints and granular crystal colonies.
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

float pixel() { return 2./max(1.,min(uResolution.x,uResolution.y)); }

float sq(float x) { return x*x; }

float gauss(float x) { return exp(-sq(x)); }

vec3 heightNormal(float height) {
    return normalize(vec3(-dFdx(height),-dFdy(height),pixel()));
}

vec3 study(vec2 p) {
    vec2 q=rotate(.075)*p;
    float grit=noise(q*290.), medium=fbm(q*19.), broad=fbm(q*3.);
    vec2 masonry=q+vec2(.012,.014)*(medium-.5);
    float row=floor(masonry.y/.485);
    float shift=.53*mod(row,2.)+.12*(hash(vec2(row,9))-.5);
    vec2 g=vec2(masonry.x/1.02+shift,masonry.y/.485);
    vec2 id=floor(g), tile=(fract(g)-.5)*vec2(1.02,.485);
    vec2 corner=abs(tile)-vec2(.473,.204);
    float brickEdge=length(max(corner,0.))+min(max(corner.x,corner.y),0.)-.022;
    brickEdge+=.023*(medium-.5)+.010*(grit-.5);
    float brick=1.-smoothstep(-.003,.003,brickEdge);
    float pore=smoothstep(.58,.8,noise(q*vec2(177.,245.)));
    float flutes=noise(vec2(q.x*6.,q.y*111.));
    float relief=.026*(1.-smoothstep(-.019,.016,brickEdge))+
        brick*(.012*medium+.0038*flutes-.0028*pore);
    vec3 n=heightNormal(relief);
    float light=.61+.46*max(0.,dot(n,normalize(vec3(-.56,.68,.72))));
    vec3 clay=mix(vec3(.38,.16,.087),vec3(.66,.337,.19),.45*hash(id)+.55*broad);
    clay*=.79+.25*medium+.11*flutes-.12*pore;
    vec3 mortar=vec3(.43,.39,.31)*(.74+.36*grit);
    vec3 col=mix(mortar,clay,brick)*light;
    // Dampness rises most readily at a joint and across the porous lower bed.
    float joint=exp(-max(0.,-brickEdge)/.095);
    float tide=.08-.34*q.x+.24*sin(2.1*q.x)+.71*(broad-.5);
    float wet=tide-q.y;
    col*=1.-.22*smoothstep(-.07,.28,wet);
    float front=gauss((wet-.03)/.23);
    float saltField=.53*front+.29*joint+.73*medium+.12*grit+.11*smoothstep(.1,.6,wet);
    float veil=smoothstep(.62,.94,saltField)*(.55+.45*front);
    vec2 crystals=q*131.+.42*vec2(noise(q*67.),noise(q*74.+5.));
    vec2 cell=floor(crystals), local=fract(crystals)-.5;
    local=rotate(3.*hash(cell))*(local-.25*(vec2(hash(cell+3.),hash(cell+8.))-.5));
    float facet=abs(local.x)*1.25+abs(local.y)*.78;
    float flower=(1.-smoothstep(.15,.58,facet))*(.34+.63*hash(cell+2.));
    flower=mix(flower,.26,smoothstep(.38,.92,pixel()*131.));
    float colony=fbm(q*39.+vec2(1.,3.));
    float crust=smoothstep(.88,1.12,saltField+.12*flower+.23*(colony-.5));
    vec3 powder=mix(vec3(.62,.588,.49),vec3(.90,.87,.76),.54*medium+.46*grit);
    col=mix(col,powder,veil*.69);
    vec3 facets=powder*(.78+.14*flower+.05*sign(local.x)*flower+.30*colony);
    facets+=.036*joint*crust;
    return mix(col,facets,crust);
}

void main() {
    vec2 position=(2.0*gl_FragCoord.xy-uResolution)/max(1.0,min(uResolution.x,uResolution.y));
    fragColor=vec4(clamp(study(position),0.0,1.0),1.0);
}
