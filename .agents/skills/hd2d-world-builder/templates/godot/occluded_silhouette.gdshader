shader_type spatial;
render_mode unshaded,depth_test_disabled,depth_draw_never,cull_disabled,blend_add,fog_disabled,shadows_disabled;
// Reverse-Z. Draw a narrow warm outline over an intact obstruction. The interior stays clear.
uniform sampler2D depth_tex : hint_depth_texture,filter_nearest;
uniform sampler2D sprite_tex : source_color,filter_nearest;
uniform vec4 region_uv;
uniform float strength = 1.;
varying float subject_depth;
void vertex(){
    vec3 right=normalize(vec3(INV_VIEW_MATRIX[0].x,0.,INV_VIEW_MATRIX[0].z));
    vec3 p=MODEL_MATRIX[3].xyz+right*VERTEX.x+vec3(0.,VERTEX.y,0.);
    vec4 view_pos=VIEW_MATRIX*vec4(p,1.);
    subject_depth=-view_pos.z;
    POSITION=PROJECTION_MATRIX*view_pos;
}
float mask_at(vec2 u){
    vec2 q=min(u,vec2(1.)-u);
    return step(0.,min(q.x,q.y))*step(.45,texture(sprite_tex,region_uv.xy+u*region_uv.zw).a);
}
void fragment(){
    float d=texture(depth_tex,SCREEN_UV).r;
    vec4 p=INV_PROJECTION_MATRIX*vec4(SCREEN_UV*2.-1.,d,1.);
    float gap=subject_depth+p.z/p.w;
    if(gap<.16 || strength<.01)discard;
    float inner=mask_at(UV);
    float hi=0.;
    float lo=1.;
    float bloom=0.;
    for(int i=0;i<8;i++){
        float a=float(i)*.78539816;
        vec2 off=vec2(cos(a),sin(a))/64.;
        float q=mask_at(UV+off*1.06);
        hi=max(q,hi);
        lo=min(q,lo);
        bloom+=mask_at(UV+off*3.2);
    }
    float line=inner*(1.-lo)*.81+(1.-inner)*hi*.31;
    float outside=(1.-inner)*bloom*.024;
    if(line+outside<.002)discard;
    ALBEDO=vec3(1.,.75,.35)*(.93*line+outside);
    EMISSION=vec3(1.,.59,.16)*(.53*line+outside);
    ALPHA=strength*smoothstep(.16,.55,gap);
}
