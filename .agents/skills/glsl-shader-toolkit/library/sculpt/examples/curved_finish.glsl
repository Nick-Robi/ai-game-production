// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-sculpt-examples-curved-finish
// Fragment entry point after study 23 and cylinder_coating.glsl.
// uSpecimen: 0 brass cylinder, 1 matching brass plate, 2 enamel, 3 cutaway.
uniform vec2 uResolution;
uniform float uLightAzimuth;
uniform int uSpecimen;
out vec4 fragColor;

float specimenBox(vec3 p,vec3 b,float r) {
    vec3 q=abs(p)-b+r;
    return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.)-r;
}
vec2 specimen(vec3 p) {
    const float R=.7, depth=.055;
    vec2 a=vec2(-.54,-.20), b=vec2(0.,.23), c=vec2(.54,-.20);
    if(uSpecimen==0) {
        float stock=max(length(p.xz)-R,abs(p.y)-.43);
        float d=engraveCylinder(p,stock,R,a,b,depth,ENGRAVE_V,0.,.78);
        return vec2(engraveCylinder(p,d,R,b,c,depth,ENGRAVE_V,0.,.78),0.);
    }
    float base=specimenBox(p,vec3(.74,.44,.18),.055);
    if(uSpecimen==1) {
        float path=min(chartSegment(p.xy,a,b),chartSegment(p.xy,b,c));
        return vec2(profileEngrave(base,path,p.z-.18,depth,ENGRAVE_V,0.,.78),0.);
    }
    // Two overlapping edge chips with a shallow, irregular enamel bevel.
    float outline=min(length((p.xy-vec2(.60,.36))*vec2(.7,1.))-.22,
                      length(p.xy-vec2(.19,.39))-.091);
    outline+=.010*sin(39.*p.x)*sin(31.*p.y);
    vec2 layer=chippedCoating(base,outline,.052,.025);
    if(uSpecimen==3 && p.y-.28>layer.x)
        layer=vec2(p.y-.28,float(base<-.052));
    return layer;
}
void main(){
    vec2 uv=(2.*gl_FragCoord.xy-uResolution)/uResolution.y;
    vec3 ro=vec3(.38,.78,2.75), fw=normalize(-ro), rt=normalize(cross(fw,vec3(0,1,0)));
    vec3 rd=normalize(fw*2.7+rt*uv.x+cross(rt,fw)*uv.y);
    float t=0.;vec3 col=vec3(.105,.12,.12);
    for(int i=0;i<200;i++){
        vec3 p=ro+t*rd;vec2 hit=specimen(p);
        if(hit.x<.0004){
            vec2 e=vec2(.00045,0.);
            vec3 n=normalize(vec3(specimen(p+e.xyy).x-specimen(p-e.xyy).x,
                                  specimen(p+e.yxy).x-specimen(p-e.yxy).x,
                                  specimen(p+e.yyx).x-specimen(p-e.yyx).x));
            vec3 l=normalize(vec3(cos(uLightAzimuth),.7,sin(uLightAzimuth)));
            vec3 pigment=uSpecimen<2?vec3(.67,.42,.16):mix(vec3(.029,.24,.21),vec3(.42,.45,.47),hit.y);
            vec3 refl=reflect(rd,n);
            float metal=uSpecimen<2?1.:hit.y;
            float rough=uSpecimen<2?.24:mix(.16,.36,metal);
            // A broad softbox and a long strip reveal curvature under rotation.
            vec3 tangent=normalize(cross(l,vec3(0,1,0)));
            vec3 vertical=cross(tangent,l);
            float panel=max(abs(dot(refl,tangent))/.58,abs(dot(refl,vertical))/.29);
            float softbox=step(0.,dot(refl,l))*(1.-smoothstep(1.-rough,1.+rough,panel));
            float strip=pow(max(dot(refl,normalize(-tangent+.55*vertical)),0.),mix(60.,9.,rough));
            vec3 env=vec3(.12)+vec3(.56,.63,.71)*smoothstep(-.2,.9,refl.y)
                     +vec3(2.4,2.24,1.95)*softbox+vec3(1.55,1.72,1.9)*strip;
            vec3 f0=mix(vec3(.043),pigment,metal);
            vec3 fresnel=f0+(1.-f0)*pow(1.-max(dot(n,-rd),0.),5.);
            col=pigment*(1.-metal)*(.24+.65*max(dot(n,l),0.))+fresnel*env;
            break;
        }
        t+=hit.x*.6;if(t>5.)break;
    }
    fragColor=vec4(pow(col,vec3(.75)),1.);
}
