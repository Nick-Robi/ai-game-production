#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-print-lib-04-letterpress-impression-with-ink-squeeze
// Letterpress impression with ink squeeze
precision highp float;
precision highp int;
uniform vec2 uResolution;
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

float cover(float distanceToEdge) {
    float aa=max(fwidth(distanceToEdge)*.65,.0001);
    return 1.-smoothstep(-aa,aa,distanceToEdge);
}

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

// An original drawn ampersand. A wide oblique nib follows connected cubic strokes.
// The die depresses the sheet. A thin film drains toward a raised ink meniscus
// at the perimeter while isolated fibre peaks break through the printed interior.
vec2 bezier(vec2 a,vec2 b,vec2 c,vec2 d,float t){
    vec2 e=mix(a,b,t),f=mix(b,c,t),g=mix(c,d,t);
    return mix(mix(e,f,t),mix(f,g,t),t);
}
float stroke(vec2 p,vec2 a,vec2 b,vec2 c,vec2 d,float wa,float wb){
    float best=6.;vec2 start=a;
    // Work in the nib frame; its round cross-section maps to a slanted ellipse on paper.
    mat2 twist=rot(-.39);
    vec2 scale=vec2(1.0,2.54);
    for(int j=1;j<=10;j++){
        float t=float(j)*.1;
        vec2 finish=bezier(a,b,c,d,t);
        vec2 v=(twist*(finish-start))*scale,q=(twist*(p-start))*scale;
        float u=clamp(dot(v,q)/max(.000001,dot(v,v)),0.,1.);
        float w=mix(wa,wb,t-.1+.1*u);
        best=min(best,(length(q-u*v)-w)*.72);
        start=finish;
    }
    return best;
}
float mark(vec2 p){
    float d=stroke(p,vec2(.69,-.411),vec2(.58,-.63),vec2(.412,-.649),vec2(.268,-.418),.034,.102);
    d=min(d,stroke(p,vec2(.268,-.418),vec2(.114,-.17),vec2(-.23,.128),vec2(-.239,.385),.102,.116));
    d=min(d,stroke(p,vec2(-.239,.385),vec2(-.254,.657),vec2(.077,.749),vec2(.160,.552),.116,.069));
    d=min(d,stroke(p,vec2(.160,.552),vec2(.259,.336),vec2(-.022,.247),vec2(-.225,.104),.069,.040));
    d=min(d,stroke(p,vec2(-.225,.104),vec2(-.548,-.096),vec2(-.558,-.426),vec2(-.319,-.546),.040,.118));
    d=min(d,stroke(p,vec2(-.319,-.546),vec2(-.089,-.670),vec2(.190,-.464),vec2(.348,-.207),.118,.041));
    d=min(d,stroke(p,vec2(.348,-.207),vec2(.525,.087),vec2(.509,.193),vec2(.678,.163),.041,.058));
    return d;
}
float mount(float d){return -.014*(1.-smoothstep(-.007,.019,d))+.0017*exp(-pow(abs((d-.021)/.011),2.));}
void main(){
    vec2 film=frame();vec2 uv=rot(-.14)*(film*vec2(.84,.94)+vec2(.070,.014));
    uv.x-=.10*uv.y;
    vec2 viewTilt=vec2(.23,-.65);
    vec2 p=uv;float d=0.;
    for(int k=0;k<3;k++){
        d=mark(p);
        p=uv+viewTilt*mount(d);
    }
    d=mark(p);
    vec2 fiber=pulpMat(p*1.06);
    float tooth=cloud(p*83.),speck=noise2(p*336.);
    float edge=d+.0035*(speck-.5)+.0047*(tooth-.5);
    float inked=cover(edge);
    float pressure=1.-smoothstep(-.015,.028,d);
    float meniscus=exp(-pow(abs((edge+.004)/(.0078+.003*tooth)),2.));
    float dry=exp(-pow(abs((edge+.018)/.0075),2.));
    float deposit=(.57+.27*tooth+.26*meniscus-.14*dry);
    float miss=smoothstep(.59,.93,fiber.x+.29*tooth)*smoothstep(-.004,.033,-edge);
    float coat=inked*(1.-.91*miss);
    float relief=mount(d)+.00094*tooth+.00115*fiber.x*(1.-.76*pressure)
                 +inked*(.0015*deposit+.0018*meniscus);
    vec2 dx=dFdx(p),dy=dFdy(p);
    float det=dx.x*dy.y-dx.y*dy.x;
    vec2 grad=vec2(dFdx(relief)*dy.y-dFdy(relief)*dx.y,dx.x*dFdy(relief)-dy.x*dFdx(relief))/max(.00000001,det);
    vec3 n=normalize(vec3(-grad,1)),light=normalize(vec3(-.79,.40,.49));
    vec3 linen=mix(vec3(.698,.602,.453),vec3(.91,.829,.675),.54+.34*cloud(p*7.));
    linen*=.96+.054*fiber.x-.07*fiber.y;
    vec3 pigment=exp(-deposit*vec3(1.8,5.1,4.8));
    pigment=mix(pigment,vec3(.078,.011,.013),meniscus*.81);
    pigment+=.074*dry*vec3(.82,.23,.10);
    vec3 albedo=mix(linen,pigment,coat);
    float cavity=1.-.20*pressure*(1.-smoothstep(-.027,.012,d));
    vec3 c=albedo*(.40*cavity+.86*max(0.,dot(n,light)));
    vec3 halfV=normalize(light+normalize(vec3(viewTilt,1.)));
    c+=coat*.031*pow(max(0.,dot(n,halfV)),21.)*(.52+meniscus);
    fragColor=vec4(pow(c/(.89+.20*c),vec3(.4545)),1);
}
