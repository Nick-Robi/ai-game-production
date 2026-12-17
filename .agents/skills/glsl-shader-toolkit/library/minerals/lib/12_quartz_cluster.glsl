#version 300 es
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-minerals-lib-12-quartz-cluster
// Quartz cluster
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

vec2 frame() {
    return (2.*gl_FragCoord.xy-uResolution.xy)/min(uResolution.y,uResolution.x*.9);
}

// Intersections of prismatic and rhombohedral half-spaces track both surfaces.
// Bend the view ray on entry, trace internal reflections and look through neighboring prisms.
struct Crystal{mat3 axes;vec3 base;float width;float height;float twist;};
struct Span{float enter;float leave;vec3 front;vec3 back;};
Crystal shape(int index){
    float id=float(index), phi=2.39996*id, r=sqrt((id+.35)/25.);
    float ran=hash2(vec2(id,61.)),a=phi+.38*ran;
    vec2 root=vec2(cos(a)*.94,sin(a)*.48)*r;
    float tall=.35+1.02*(1.-r)+.44*ran;
    float width=.092+.113*ran+.04*(1.-r);
    vec2 tilt=.87*root+vec2(.16*sin(3.*id),.13*cos(6.*id));
    if(index==0){root=vec2(-.18,-.12);tall=1.60;width=.205;tilt=vec2(.32,-.08);}
    if(index==1){root=vec2(.15,-.23);tall=1.34;width=.19;tilt=vec2(.52,-.29);}
    if(index==3){root=vec2(-.45,.12);tall=1.19;width=.16;tilt=vec2(-.52,.14);}
    if(index>=25){
        root=vec2(.87*cos(a),.46*sin(a));
        tall=.16+.22*ran;width=.048+.043*ran;
        tilt=vec2(.57*root.x+.22*sin(id),.75*root.y);
    }
    vec3 y=normalize(vec3(tilt.x,1.,tilt.y)),x=normalize(cross(y,vec3(0,0,1)));
    return Crystal(mat3(x,y,cross(x,y)),vec3(root.x,-.65+.05*ran,root.y),width,tall,phi);
}
void plane(vec3 o,vec3 d,vec3 n,float c,inout Span s){
    float den=dot(n,d),rem=c-dot(n,o);
    if(abs(den)<.00001){if(rem<0.)s.leave=-99.;return;}
    float t=rem/den;
    if(den<0. && t>s.enter){s.enter=t;s.front=normalize(n);}
    if(den>0. && t<s.leave){s.leave=t;s.back=normalize(n);}
}
Span clipPrism(Crystal c,vec3 o,vec3 d){
    mat3 basis=transpose(c.axes);vec3 p=basis*(o-c.base),v=basis*d;
    Span s=Span(-99.,99.,vec3(0),vec3(0));
    plane(p,v,vec3(0,-1,0),.08,s);
    for(int i=0;i<6;i++){
        float a=c.twist+float(i)*1.04719755;
        vec3 n=vec3(cos(a),0,sin(a));plane(p,v,n,c.width,s);
        n.y=.79+.19*mod(float(i),2.);
        plane(p,v,n,c.height*n.y+.020*mod(float(i),2.),s);
    }
    s.front=c.axes*s.front;s.back=c.axes*s.back;return s;
}
vec3 studio(vec3 d){
    float window=smoothstep(-.13,.22,d.y)*smoothstep(-.49,-.30,d.x)*(1.-smoothstep(.27,.44,d.x));
    float edge=exp(-pow(abs((d.z+.27)/.19),4.))*smoothstep(-.21,.3,-d.x);
    return mix(vec3(.009,.026,.042),vec3(.20,.37,.47),smoothstep(-.28,.92,d.y))
        +vec3(.90,1.,1.01)*window+vec3(1.33,1.13,.88)*edge;
}
float bed(vec3 ro,vec3 rd,out vec3 n){
    vec3 scale=vec3(1.02,.238,.59),o=(ro-vec3(-.035,-.615,0.))/scale,d=rd/scale;
    float nearT=-40.,farT=40.;
    for(int i=0;i<26;i++){
        float k=float(i),y=1.-2.*(k+.5)/26.,a=2.39996*k;
        vec3 face=vec3(cos(a)*sqrt(1.-y*y),y,sin(a)*sqrt(1.-y*y));
        float den=dot(face,d),t=(.93+.09*hash2(vec2(k,31.))-dot(face,o))/(sign(den)*max(.000001,abs(den)));
        if(den<0. && t>nearT){nearT=t;n=normalize(face/scale);}
        if(den>0.)farT=min(t,farT);
    }
    return nearT>0. && farT>=nearT?nearT:80.;
}
vec3 matrixColor(vec3 p,vec3 n){
    float band=cloud(p.xz*9.+p.y*19.),grain=noise2((p.xz+p.y*.65)*95.);
    float silica=smoothstep(.39,.68,band);
    vec3 c=mix(vec3(.18,.13,.082),vec3(.56,.52,.41),silica);
    float flake=hash2(floor((p.xz+p.y*.7)*73.));
    return c*(.41+.59*max(0.,dot(n,normalize(vec3(-.57,.83,.40)))))*(.71+.37*grain+.24*flake);
}
vec3 scene(vec3 o,vec3 d){
    vec3 n=vec3(0,1,0);float mt=bed(o,d,n);
    float floorT=(-.849-o.y)/d.y;
    vec3 gp=o+floorT*d;float contact=exp(-dot(gp.xz/vec2(.95,.46),gp.xz/vec2(.95,.46)));
    vec3 result=vec3(.055,.073,.077)*(.81+.28*cloud(gp.xz*4.))*(1.-.64*contact);
    // Refracted silhouettes land in a denser shadow directly beneath the bed.
    float softShade=exp(-pow(abs((gp.x-.18)/.98),2.)-pow(abs((gp.z+.19)/.59),2.));
    result*=1.-.49*softShade;
    float nearest=min(floorT,mt);if(mt<floorT)result=matrixColor(o+d*mt,n);
    int which=-1;Span first=Span(0.,0.,vec3(0),vec3(0));
    for(int i=0;i<36;i++){
        Span s=clipPrism(shape(i),o,d);
        if(s.enter<nearest && s.enter<s.leave && s.enter>0.){nearest=s.enter;which=i;first=s;}
    }
    if(which<0)return result;
    Crystal c=shape(which);vec3 entry=o+first.enter*d;
    vec3 surf=transpose(c.axes)*(entry-c.base);
    float roughness=.008+.015*cloud(surf.xy*16.+surf.z*27.);
    vec3 bump=vec3(noise2(surf.xy*24.)-.5,noise2(surf.zy*38.)-.5,noise2(surf.xz*29.)-.5);
    first.front=normalize(first.front+roughness*bump);
    vec3 travel=refract(d,first.front,1./1.544),p=entry+.00025*travel;
    vec3 lightPath=vec3(1.),internal=vec3(0.);float lengthInside=0.;
    for(int bounce=0;bounce<3;bounce++){
        Span inner=clipPrism(c,p,travel);float path=max(.0001,inner.leave);
        vec3 opaqueN=vec3(0,1,0);
        float bedT=bed(p,travel,opaqueN);
        bool blocked=bedT<path;
        path=min(path,bedT);
        vec3 local=transpose(c.axes)*(p+.50*path*travel-c.base);
        float cloudy=.022+.18*hash2(vec2(float(which),9.))+.78*exp(-3.1*max(0.,local.y)/c.height);
        float veil=abs(local.y-.43*c.height-.51*local.x+.11*(cloud(local.xz*9.+float(which))-.5));
        float fracture=exp(-veil*75.)*smoothstep(.29,.72,cloud(local.xz*22.));
        float extinction=path*(.37+cloudy*2.1)+.40*fracture;
        vec3 atten=exp(-extinction*vec3(1.18,1.06,1.03));
        internal+=lightPath*(1.-atten)*vec3(.42,.51,.53);lightPath*=atten;lengthInside+=path;
        // Sparse healed fissures terminate within the crystal. Intersect the ray
        // with each plane so the feathering stays behind the exterior facets.
        vec3 start=transpose(c.axes)*(p-c.base),dir=transpose(c.axes)*travel;
        for(int k=0;k<3;k++){
            float j=float(k),sgn=mod(j,2.)*2.-1.;
            vec3 planeN=normalize(vec3(.75*sgn,1.,.57-j*.43));
            float den=dot(dir,planeN);
            float ft=(c.height*(.21+.19*j)-dot(start,planeN))/(abs(den)<.0001?.0001:den);
            if(ft>0. && ft<path){
                vec3 at=start+dir*ft;vec2 st=at.xz/c.width;
                float spread=1.-smoothstep(.20,1.06,length(st-vec2(.40*sgn,-.15)));
                float feather=cloud(at.xz*vec2(61.,123.)+j*8.);
                float trace=exp(-abs(.58-length(st+.10*feather))*17.);
                float film=spread*(.035+.29*trace+.19*smoothstep(.52,.78,feather));
                internal+=lightPath*film*vec3(.85,.88,.86);
                lightPath*=1.-film*.82;
            }
        }
        if(blocked){
            internal+=lightPath*matrixColor(p+bedT*travel,opaqueN);
            lightPath=vec3(0.);break;
        }
        p+=path*travel;
        vec3 escaped=refract(travel,-inner.back,1.544);
        if(dot(escaped,escaped)>.1){travel=escaped;p+=.001*travel;break;}
        travel=reflect(travel,inner.back);p+=.0005*travel;
    }
    vec3 beyond=studio(travel),bn=vec3(0,1,0);
    float best=bed(p,travel,bn);if(best<60.)beyond=matrixColor(p+best*travel,bn);
    for(int j=0;j<36;j++){
        if(j==which)continue;
        Span next=clipPrism(shape(j),p,travel);
        // Intergrowth can place the exit point already inside a neighbor.
        bool inside=next.enter<0. && next.leave>.002;
        float distance=inside?next.leave:next.enter;
        if(next.enter<next.leave && distance>.002 && distance<best){
            best=distance;vec3 normal=inside?-next.back:next.front;
            vec3 hitOther=p+distance*travel;
            float clouding=cloud(hitOther.xy*7.+hitOther.z*12.);
            beyond=.028+studio(reflect(travel,normal))*(.57+.41*clouding);
        }
    }
    float grazing=1.-abs(dot(d,first.front)),f=.046+.954*pow(grazing,5.);
    vec3 reflected=studio(reflect(d,first.front));
    vec3 local=transpose(c.axes)*(entry-c.base);
    float face=abs(dot(first.front,c.axes[1]));
    float striation=pow(.5+.5*cos(local.y*235.+2.0*cloud(local.xz*11.)),12.);
    float weight=(1.-smoothstep(.05,.4,face))*.044*striation;
    return mix(internal+lightPath*beyond,reflected,min(.98,f+weight))+.010*min(2.,lengthInside);
}
void main(){
    vec2 p=frame()*1.17+vec2(0.,.006);vec3 v=normalize(vec3(.34,.37,1.)),rt=normalize(cross(vec3(0,1,0),v)),up=cross(v,rt);
    vec3 c=vec3(0);
    const vec2 offsets[4]=vec2[4](vec2(-.375,-.125),vec2(.125,-.375),vec2(.375,.125),vec2(-.125,.375));
    for(int j=0;j<4;j++){vec2 uv=p+offsets[j]*2.34/uResolution.y;
        c+=.25*scene(v*4.8,normalize(-4.8*v+rt*uv.x+up*uv.y));}
    fragColor=vec4(pow(c/(.86+.43*c),vec3(.4545)),1);
}
