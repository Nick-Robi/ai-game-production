// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-common-checks-geometry
// Fragment entry point. Assemble after wind.glsl, profile_engrave.glsl and
// cylinder_coating.glsl. Render 128 x 32, RGBA8. Every passing pixel is white.
out vec4 fragColor;
void main() {
    float i=floor(gl_FragCoord.x), j=floor(gl_FragCoord.y);
    vec3 anchor=vec3(.13,-.4,.31);
    mat3 frame=windFrame(vec3(.3,1.,-.2),vec3(1.,.2,.5));
    vec3 response=windInstanceSample(i*.12,5.,1.,anchor,vec3(.3,0.,.2),uint(j));
    vec2 pose=vec2(.26*response.x,.7*response.y);
    vec3 p=anchor+frame*vec3(.25*sin(i),.18*cos(j),j/19.);
    vec3 moved=windDeform(p,anchor,frame,1.,pose);
    bool root=all(equal(anchor,windDeform(anchor,anchor,frame,1.,pose)));
    bool inverse=distance(windRestPoint(moved,anchor,frame,1.,pose),p)<2e-6;
    // Both sides of the atan seam, including a segment crossing it.
    float R=.36+.009*j, arc=(3.14159265+(i-64.)*.001)*R;
    float y=(j-16.)*.004;
    vec3 point=vec3(R*sin(arc/R),y,R*cos(arc/R));
    vec2 a=vec2(3.14*R-.13,0.), b=vec2(3.14*R+.13,0.);
    float radial=cylinderStroke(point,R,a,b);
    float depth=.05, angle=.785398163;
    bool cut=abs(radial-abs(y))<2e-6;
    vec3 floorPoint=vec3((R-depth)*sin(arc/R),0.,(R-depth)*cos(arc/R));
    cut=cut && abs(engraveCylinder(floorPoint,-depth,R,a,b,depth,ENGRAVE_V,0.,angle))<2e-6;
    point.y=depth*tan(angle);
    cut=cut && abs(engraveCylinder(point,0.,R,a,b,depth,ENGRAVE_V,0.,angle))<2e-6;
    point.y=.5*depth;
    cut=cut && engraveCylinder(point,0.,R,a,b,depth,ENGRAVE_V,0.,angle)>.005;
    vec3 below=floorPoint*.99;
    cut=cut && engraveCylinder(below,length(below.xz)-R,R,a,b,depth,ENGRAVE_V,0.,angle)<0.;
    vec2 bare=chippedCoating(-.04,-.2,.04,.015),paint=chippedCoating(0.,.2,.04,.015);
    bool material=bare.y==1. && paint.y==0. && abs(bare.x)+abs(paint.x)<1e-6;
    fragColor=vec4(root,inverse,cut,material);
}
