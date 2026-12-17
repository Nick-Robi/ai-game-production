#version 300 es
// Hash adapted from David Hoskins, Hash without Sine. See THIRD_PARTY_NOTICES.md.
// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-ice-lib-07-snowmelt-sun-cups
// Ablation hollows in granular spring snow on a rolling alpine slope.
// uResolution is the viewport size in pixels. No optional uniforms.
precision highp float;
uniform vec2 uResolution;
out vec4 fragColor;

float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(.1031,.11369,.13787));
    q += dot(q,q.yzx+19.19);
    return fract((q.x+q.y)*q.z);
}
float noise2(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f*f*(3.0-2.0*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),
               mix(hash(i+vec2(0,1)),hash(i+1.0),f.x),f.y);
}
vec2 sceneCoord() {
    return (2.0*gl_FragCoord.xy-uResolution)/max(1.0,min(uResolution.x,uResolution.y));
}

float fbm(vec2 p) {
    mat2 twist = mat2(1.68,1.20,-1.20,1.68);
    float sum = 0.0, amplitude = .53;
    for(int i=0;i<4;i++) {
        sum += amplitude*noise2(p);
        p = twist*p+vec2(3.2,7.1);
        amplitude *= .5;
    }
    return sum;
}

float terrain(vec2 p) {
    vec2 q = p*2.8;
    q += .46*vec2(noise2(q*.64),noise2(q*.64+5.1));
    float basin = 4.0;
    for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++) {
        vec2 id = floor(q)+vec2(i,j);
        vec2 center = id+.5+.76*(vec2(hash(id+1.3),hash(id+3.8))-.5);
        vec2 d = q-center;
        d.x += .19*d.y;
        float curve = dot(d,d)*(.83+.35*hash(id+4.6));
        float blend = max(.0,.11-abs(basin-curve))/.11;
        basin = min(basin,curve)-.0275*blend*blend;
    }
    float rolling = .126*sin(1.26*p.x+.49*p.y)+.074*sin(2.3*p.y-.67*p.x);
    return rolling+.183*(1.0-exp(-3.6*basin))+.0065*noise2(p*26.0);
}
float trace(vec3 ro,vec3 rd) {
    float t = (.53-ro.z)/rd.z;
    for(int i=0;i<43;i++) {
        vec3 p = ro+t*rd;
        float gap = p.z-terrain(p.xy);
        if(gap<.0018) break;
        t += max(.001,gap/(.85-rd.z));
    }
    return t;
}
void main() {
    vec2 uv = sceneCoord();
    vec3 ro = vec3(.16,-1.8,1.12);
    vec3 rd = normalize(vec3(.60*uv.x,1.1,-.80+.32*uv.y));
    if(rd.z>-.04) {fragColor=vec4(.76,.84,.88,1);return;}
    float t = trace(ro,rd);
    vec3 p = ro+t*rd;
    float e = max(.002,min(.015,.0009*t));
    float h = terrain(p.xy);
    vec3 n = normalize(vec3(terrain(p.xy-vec2(e,0))-terrain(p.xy+vec2(e,0)),
                            terrain(p.xy-vec2(0,e))-terrain(p.xy+vec2(0,e)),2.0*e));
    vec3 sun = normalize(vec3(-.68,.42,.49));
    float visibility = 1.0;
    for(int i=1;i<=7;i++) {
        float stepLength = .030*float(i)*float(i)*.52;
        float clearance = h+.008+sun.z*stepLength-terrain(p.xy+sun.xy*stepLength);
        visibility = min(visibility,smoothstep(-.018,.023,clearance));
    }
    float localDepth = h-.126*sin(1.26*p.x+.49*p.y)-.074*sin(2.3*p.y-.67*p.x);
    float snowGrain = fbm(p.xy*118.0);
    float light = max(dot(sun,n),0.0)*visibility;
    vec3 shade = mix(vec3(.47,.61,.73),vec3(.61,.72,.79),smoothstep(.0,.14,localDepth));
    vec3 snow = shade+vec3(.39,.30,.19)*light+.048*light;
    float dirt = smoothstep(.64,.83,snowGrain+.13*noise2(p.xy*23.0))*smoothstep(.22,.67,noise2(p.xy*2.2))*(1.0-smoothstep(.022,.082,localDepth));
    snow *= 1.0-.33*dirt;
    snow += .051*(snowGrain-.5)+.075*light*pow(noise2(p.xy*213.0),7.0);
    fragColor = vec4(snow,1);
}
