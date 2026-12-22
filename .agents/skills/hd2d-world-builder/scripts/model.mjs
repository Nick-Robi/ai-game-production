import fs from 'node:fs'
import path from 'node:path'
import assert from 'node:assert/strict'
import {load} from './check-world.mjs'
const read=p=>JSON.parse(fs.readFileSync(p,'utf8').replace(/^\uFEFF/,''))
const sibling=file=>path.join(path.dirname(file),'routes.json')
function verifyLayout(before,after) {
  const a=sibling(before),b=sibling(after)
  assert.equal(fs.existsSync(a),fs.existsSync(b),'Missing routes.json beside one snapshot')
  assert.deepEqual(read(after),read(before),'The accepted layout changed')
  if(fs.existsSync(a))assert.deepEqual(read(a),read(b),'The accepted routes changed')
  return load(after).report
}
export function parseModel(file) {
  const bytes=fs.readFileSync(file)
  assert(bytes.length>=28 && bytes.readUInt32LE(0)===0x46546c67,'Expected GLB')
  assert.equal(bytes.readUInt32LE(4),2,'Expected GLB 2.0')
  assert.equal(bytes.readUInt32LE(8),bytes.length,'GLB length mismatch')
  assert.equal(bytes.readUInt32LE(16),0x4e4f534a,'Missing JSON chunk')
  const end=20+bytes.readUInt32LE(12)
  assert(end+8<=bytes.length && bytes.readUInt32LE(end+4)===0x004e4942,'Missing binary chunk')
  const doc=JSON.parse(bytes.toString('utf8',20,end)),bin=bytes.subarray(end+8)
  assert(bin.length===bytes.readUInt32LE(end)&&doc.buffers?.length===1&&
    !doc.buffers[0].uri&&doc.buffers[0].byteLength<=bin.length,'Expected one embedded GLB buffer')
  const view=id=>{
    const v=doc.bufferViews?.[id],at=v?.byteOffset??0
    assert(v&&v.buffer===0&&Number.isInteger(at)&&at>=0&&v.byteLength>0&&at+v.byteLength<=doc.buffers[0].byteLength,'Invalid embedded buffer view '+id)
    return bin.subarray(at,at+v.byteLength)
  }
  function attr(index,kind){
    const a=doc.accessors?.[index]
    assert(a&&a.type===kind&&Number.isInteger(a.count)&&a.count>0,'Missing '+kind+' accessor')
    const data=view(a.bufferView)
    const n=({5120:1,5121:1,5122:2,5123:2,5125:4,5126:4})[a.componentType]*(kind==='VEC3'?3:2)
    const stride=doc.bufferViews[a.bufferView].byteStride??n
    assert(stride>=n&&(a.byteOffset??0)>=0&&(a.byteOffset??0)+(a.count-1)*stride+n<=data.length,'Truncated '+kind)
    return a.count
  }
  return {doc,view,attr}
}
export function verify(textured,[before,after,file,config,...extras]){
  assert(before&&after&&file&&!extras.length,'Usage: accepted/world.json current/world.json model.glb [rules.json]')
  const report=verifyLayout(before,after),{doc,attr,view}=parseModel(file)
  if(!textured)assert(!doc.images?.length&&!doc.textures?.length,'Unexpected textures in modeling stage')
  let vertices=0,primitives=0,mapped=0
  const used=new Set()
  for(const mesh of doc.meshes??[])for(const part of mesh.primitives??[]){
    primitives++
    const count=attr(part.attributes?.POSITION,'VEC3')
    vertices+=count
    const m=doc.materials?.[part.material]
    if(part.material!==undefined)assert(m,'Unknown material index '+part.material)
    const tex=m?.pbrMetallicRoughness?.baseColorTexture
    if(!tex)continue
    const coord=tex.extensions?.KHR_texture_transform?.texCoord??tex.texCoord??0
    assert.equal(attr(part.attributes['TEXCOORD_'+coord],'VEC2'),count,'UV count differs from vertex count')
    const image=doc.images?.[doc.textures?.[tex.index]?.source]
    assert(image&&!image.uri,'Expected embedded base color image')
    const data=view(image.bufferView)
    const signature={'image/png':'89504e470d0a1a0a','image/jpeg':'ffd8ff'}[image.mimeType]
    assert(signature&&data.subarray(0,signature.length/2).toString('hex')===signature,'Expected PNG or JPEG image header')
    used.add(image.bufferView);mapped++
  }
  assert(vertices>=3 && primitives>0,'No mesh geometry found')
  if(textured)assert(mapped>0,'No embedded base color textures in use')
  if(config){
    const rules=read(config), names=(doc.nodes||[]).map(n=>n.name||'')
    for(const k of Object.keys(rules))assert(['minPrimitives','minVertices','prefixes'].includes(k),'Unknown rule '+k)
    for(const [k,n] of Object.entries({minVertices:vertices,minPrimitives:primitives})){
      if(k in rules)assert(Number.isInteger(rules[k])&&rules[k]>=0&&n>=rules[k],k+' failed, found '+n)
    }
    assert(rules.prefixes===undefined || rules.prefixes && typeof rules.prefixes==='object'&&!Array.isArray(rules.prefixes),'Expected prefixes object')
    for(const [prefix,min] of Object.entries(rules.prefixes||{})){
      const n=names.filter(name=>name.startsWith(prefix)).length
      assert(prefix&&Number.isInteger(min)&&min>0&&n>=min,'Expected '+min+' nodes named '+prefix+'*, got '+n)
    }
  }
  return {...report,layout:'unchanged',primitives,vertices,texturedPrimitives:mapped,embeddedBaseColorImages:used.size}
}
export function checkModel(textured){
  try{console.log(verify(textured,process.argv.slice(2)))}
  catch(e){console.error(e.message.split('\n')[0]);process.exitCode=1}
}
