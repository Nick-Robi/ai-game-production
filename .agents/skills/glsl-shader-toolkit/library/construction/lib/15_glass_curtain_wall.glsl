#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-construction-lib-15-glass-curtain-wall
// Blue hour | two captured curtain-wall elevations meet at a glazed corner.
// WebGL2: draw a fullscreen triangle. Set uResolution to the viewport in pixels.
precision highp float;
precision highp int;
uniform vec2 uResolution;
out vec4 fragColor;
const float TAU=6.28318531;
vec2 screen(){return (gl_FragCoord.xy-.5*uResolution)/max(1.,min(uResolution.x,uResolution.y));}
float rnd(vec2 id){
    uvec2 p=uvec2(ivec2(floor(id)));
    uint v=p.x*1597334677u ^ p.y*3812015801u ^ 1013904223u;
    v=(v^(v>>16u))*2246822519u;
    return float(v^(v>>13u))*(1./4294967296.);
}
float noiseAt(vec2 p){
    vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
    return mix(mix(rnd(i),rnd(i+vec2(1,0)),f.x),mix(rnd(i+vec2(0,1)),rnd(i+1.),f.x),f.y);
}
float fb(vec2 p){
    mat2 m=mat2(1.74,1.01,-1.01,1.74);
    return .55*noiseAt(p)+.27*noiseAt(m*p+11.)+.13*noiseAt(m*m*p-7.)+.05*noiseAt(m*m*m*p+29.);
}
float sq(float a){return a*a;}
vec3 finish(vec3 col,vec2 uv){
    return clamp(col*(1.-.12*smoothstep(.16,.9,length(uv)))+.009*(rnd(gl_FragCoord.xy)-.5),0.,1.);
}

vec3 evening(vec3 ray){
    float y=ray.y;
    vec3 sky=mix(vec3(.95,.66,.48),vec3(.27,.46,.61),smoothstep(-.04,.58,y));
    vec2 at=ray.xz/max(.12,y+.34);
    float cloud=fb(at*vec2(2.,5.)+31.);
    return mix(sky,vec3(.69,.705,.72),.48*smoothstep(.53,.76,cloud));
}
vec3 exterior(vec3 r){
    vec3 col=evening(r);float bearing=atan(r.z,r.x);
    for(int k=0;k<2;k++){
        float f=float(k);
        float fcol=bearing*(9.+4.*f)+9.7*f;
        float id=floor(fcol),h=rnd(vec2(id,13.+f));
        float roof=-.13+.39*h-.12*f;
        if(r.y<roof){
            vec2 facade=vec2(fract(fcol)*(6.+floor(h*5.)),r.y*81.);
            vec2 cell=fract(facade);
            vec3 tower=mix(vec3(.21,.264,.31),vec3(.38,.404,.42),.36*f+.48*fract(fcol));
            float window=smoothstep(.09,.21,cell.x)*(1.-smoothstep(.77,.91,cell.x))
                        *smoothstep(.13,.25,cell.y)*(1.-smoothstep(.68,.84,cell.y));
            float lit=smoothstep(.76,.90,rnd(floor(facade)+vec2(id,37.)));
            col=tower+window*mix(vec3(-.07,-.05,-.03),vec3(.53,.36,.19),lit);
        }
    }
    return col;
}
void main(){
    vec2 uv=screen();vec3 ro=vec3(5.3,3.75,7.3),target=vec3(-.50,6.3,0.);
    vec3 forward=normalize(target-ro),right=normalize(cross(forward,vec3(0,1,0)));
    vec3 up=cross(right,forward);
    vec3 ray=normalize(forward+.77*(uv.x*right+uv.y*up));
    float tz=-ro.z/min(ray.z,-.001),tx=-ro.x/min(ray.x,-.001);
    bool side=tx>tz;
    float t=side?tx:tz;
    vec3 pos=ro+t*ray;
    // Above the parapet the reflected sky gives way to open sky.
    float parapet=9.30;
    if(pos.y>parapet){fragColor=vec4(finish(evening(ray),uv),1);return;}
    vec2 p=vec2(side?-pos.z:pos.x,pos.y);
    vec2 panel=vec2(1.26,2.10),cell=floor(p/panel),uvp=fract(p/panel);
    float seed=rnd(cell+float(side)*31.);
    vec3 n=side?vec3(1,0,0):vec3(0,0,1), orient=side?vec3(0,0,-1):vec3(1,0,0);
    vec2 bow=sin(TAU*uvp)*.014+.006*(seed-.5);
    vec3 refl=reflect(ray,normalize(n+orient*bow.x+vec3(0,bow.y,0)));
    vec3 reflection=exterior(refl);
    // Ray continuation behind the exterior pane locates recessed floor and lighting strips.
    vec3 room=pos+ray*(1.0/max(.16,-dot(ray,n)));
    float y=fract(room.y/panel.y),roomX=dot(room,orient)/panel.x;
    float warm=step(.61,rnd(vec2(floor(roomX*.56),cell.y)+17.));
    vec3 inside=mix(vec3(.106,.18,.20),vec3(.42,.273,.148),warm);
    inside+=vec3(.37,.26,.13)*warm*exp(-sq((y-.78)/.021))
           *smoothstep(.06,.18,fract(roomX*.66))*(1.-smoothstep(.76,.88,fract(roomX*.66)));
    float fresnel=.35+.48*pow(1.-abs(dot(n,ray)),2.);
    vec3 col=mix(inside,reflection*vec3(.86,.96,1.),fresnel+.13);
    if(uvp.y<.19)col=mix(vec3(.121,.191,.215),reflection,.31);
    vec2 edge=min(uvp,1.-uvp)*panel,w=max(.52*fwidth(p),vec2(.0003));
    vec2 seal=1.-smoothstep(vec2(.048,.055)-w,vec2(.048,.055)+w,edge);
    col=mix(col,vec3(.061,.079,.085),max(seal.x,seal.y));
    vec2 bar=1.-smoothstep(vec2(.033,.037)-w,vec2(.033,.037)+w,edge);
    vec2 signedDist=(fract(p/panel+.5)-.5)*panel;
    vec2 lip=1.-smoothstep(vec2(.004)-w,vec2(.009)+w,abs(signedDist+vec2(.020,.021)));
    vec3 metal=mix(vec3(.21,.245,.255),vec3(.47,.47,.437),float(!side));
    col=mix(col,metal+.29*lip.y,bar.y);
    col=mix(col,metal+.33*lip.x,bar.x);
    if(abs(p.x)<.045)col=mix(metal*.77,metal+.19,smoothstep(-.005,.035,p.x));
    float coping=pos.y-(parapet-.16);
    if(coping>0.)col=metal*(.80+.55*smoothstep(.105,.145,coping));
    fragColor=vec4(finish(col,uv),1);
}
