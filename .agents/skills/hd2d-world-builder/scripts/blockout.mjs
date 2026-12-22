import fs from 'node:fs'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
import {load} from './check-world.mjs'
import {geometry,glb} from './geometry.mjs'

const read=name=>fs.readFileSync(fileURLToPath(new URL(name,import.meta.url)),'utf8')
function generate(worldFile,out,routeFile){
  if(!out) throw Error('Usage: node scripts/blockout.mjs world.json new-directory [routes.json]')
  if(fs.existsSync(out) && (!fs.statSync(out).isDirectory()||fs.readdirSync(out).length))
    throw Error('Output must be a new or empty directory. Preserve earlier versions.')
  const {raw,w,routes,report}=load(worldFile,routeFile)
  const parts=geometry(w)
  const lib=read('../templates/web/vendor/three.min.js')
  const license=read('../templates/web/vendor/THREE-LICENSE.txt')
  const source=read('world.mjs').replace(/^export /gm,'')+'\n'+read('../templates/web/viewer.js')
  const escape=s=>s.replace(/<\/script/gi,'<\\/script')
  const payload=JSON.stringify({w,parts,paths:routes}).replaceAll('<','\\u003c')
  const html=read('../templates/web/viewer.html')
    .replace('/*THREE*/',()=>escape('/*'+license+'*/\n'+lib))
    .replace('/*MAP*/',()=>payload).replace('/*APP*/',()=>escape(source))
  const files={
    'index.html':html,
    'world.json':JSON.stringify(raw,null,2),
    'routes.json':JSON.stringify(routes,null,2),
    'walk-data.json':JSON.stringify(w),
    'blockout.glb':glb(parts),
    'hd2d_light.gd':read('../templates/godot/hd2d_light.gd'),
    'preview.gd':read('../templates/godot/preview.gd'),
    'project.godot':`config_version=5
[application]
config/name="HD-2D Blockout"
run/main_scene="res://preview.tscn"
[display]
window/size/viewport_width=1280
window/size/viewport_height=720
window/stretch/mode="canvas_items"
[rendering]
renderer/rendering_method="forward_plus"
anti_aliasing/quality/msaa_3d=2
`,
    'preview.tscn':`[gd_scene load_steps=2 format=3]
[ext_resource type="Script" path="res://preview.gd" id="1"]
[node name="Preview" type="Node3D"]
script = ExtResource("1")
`
  }
  fs.mkdirSync(out,{recursive:true})
  for(const [key,content] of Object.entries(files))fs.writeFileSync(path.join(out,key),content,{flag:'wx'})
  console.log({output:out,meshes:parts.length,...report})
}
try{generate(...process.argv.slice(2))}catch(e){console.error(e.message);process.exitCode=1}
