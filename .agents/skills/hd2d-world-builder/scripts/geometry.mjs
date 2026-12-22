import {heightAt} from './world.mjs'

// Shared, flat-shaded triangles. Floor tops use exactly the walker's height function.
export function geometry(w) {
  const meshes=[]
  let part
  function begin(name,color,glow=false){
    part={name,color,glow,positions:[],normals:[]}
    meshes.push(part)
  }
  function tri(a,b,c){
    const [x,y,z]=b.map((n,i)=>n-a[i]),[u,v,t]=c.map((n,i)=>n-a[i])
    const normal=[y*t-z*v,z*u-x*t,x*v-y*u], d=Math.hypot(...normal)
    if(d<1e-10)return
    const unit=normal.map(n=>n/d)
    part.positions.push(...a,...b,...c)
    part.normals.push(...unit,...unit,...unit)
  }
  function prism(top,bottom){
    for(let i=1;i<top.length-1;i++){
      tri(top[0],top[i+1],top[i])
      tri(bottom[0],bottom[i],bottom[i+1])
    }
    for(let i=0;i<top.length;i++){
      const j=(i+1)%top.length
      tri(top[i],top[j],bottom[j]);tri(top[i],bottom[j],bottom[i])
    }
  }
  function rect(x,z,X,Z,at){
    return [[x,z],[X,z],[X,Z],[x,Z]].map(([a,b])=>[a,at(a,b),b])
  }
  function box(x,z,X,Z,y,top){
    prism(rect(x,z,X,Z,()=>top),rect(x,z,X,Z,()=>y))
  }
  function cone(x,z,r,y,h){
    const base=Array.from({length:8},(_,i)=>[x+r*Math.cos(i*Math.PI/4),y,z+r*Math.sin(i*Math.PI/4)])
    prism(base.map(()=>[x,y+h,z]),base)
  }
  for(const [i,f] of w.floors.entries()){
    const {x,z,X,Z,thickness:d}=f
    const h=(a,b)=>heightAt(f,a,b)
    begin('Floor_'+i+'_'+f.name,f.type==='bridge'?'cfbda4':f.axis?'d6bd97':'dee4e6')
    prism(rect(x,z,X,Z,h),rect(x,z,X,Z,(a,b)=>h(a,b)-d))
    if(f.axis){
      // Slope markers are flush visual cues, never extra collision steps.
      begin('Treads_'+i,'eddfc6')
      const horizontal=f.axis==='x'
      const span=horizontal?X-x:Z-z
      const count=Math.min(160,Math.max(2,Math.round(span/.5)))
      for(let k=0;k<count;k++){
        const u=span*(k+.42)/count,v=span*(k+.52)/count
        const vs=rect(horizontal?x+u:x,horizontal?z:z+u,horizontal?x+v:X,horizontal?Z:z+v,(a,b)=>h(a,b)+.008)
        tri(vs[0],vs[2],vs[1]);tri(vs[0],vs[3],vs[2])
      }
    }
  }
  for(const [i,b] of w.solids.entries()){
    const {x,z,X,Z,y,top,kind}=b,cx=(x+X)/2,cz=(z+Z)/2
    if(kind==='lamp')continue
    const name='Solid_'+i+'_'+(b.name||kind||'Wall')
    const h=top-y,depth=Z-z,width=X-x
    if(kind==='tree'){
      const r=Math.min(depth,width)*.5
      begin(name,'9cafa9');box(cx-r*.2,cz-r*.2,cx+r*.2,cz+r*.2,y,y+h*.5)
      begin('Crown_'+i,'a1bdb3')
      const crown=Math.min(h*.26,r)
      cone(cx,cz,crown,y+h*.18,h*.56);cone(cx,cz,crown*.73,y+h*.4,h*.60)
      continue
    }
    begin(name,'f5f2ea')
    if(b.slope){
      prism(rect(x,z,X,Z,(a,c)=>heightAt(b.slope,a,c)-.29),rect(x,z,X,Z,()=>y))
      continue
    }
    if(kind!=='house'&&kind!=='tower'){box(x,z,X,Z,y,top); continue}
    const tower=kind==='tower'
    const eave=top-Math.min(h*.31,(tower ? .72 : .42)*Math.min(width,depth))
    box(x,z,X,Z,y,eave)
    begin('Roof_'+i,tower?'829eae':'afc5d2')
    const r=rect(x,z,X,Z,()=>eave)
    const across=width>=depth
    const ridge=r.map(([a,_,b])=>[tower||!across?cx:a,top,tower||across?cz:b])
    prism(ridge,r)
    begin('Trim_'+i,'8294a2')
    box(x-.015,z-.015,X+.015,Z+.015,eave-.115,eave)
    const door=Math.min(.58,width*.15),doorTop=y+Math.min(2.05,(eave-y)*.73)
    box(cx-door,Z-.015,cx+door,Z+.014,y,doorTop)
    for(const side of [-1,1]){
      const mid=cx+width*.32*side, half=width*.071
      box(mid-half,Z-.01,mid+half,Z+.016,y+(doorTop-y)*.42,doorTop)
    }
    if(tower){
      box(x-.01,z-.01,X+.01,Z+.01,eave-h*.14,eave-h*.10)
      for(const k of [-1,0,1]){
        const u=cx+k*width*.24
        box(u-width*.065,Z-.01,u+width*.065,Z+.01,eave-h*.29,eave-h*.17)
      }
    }
  }
  for(const [i,l] of w.lights.entries()){
    const surfaces=w.floors.filter(f=>f.x<=l.x&&f.X>=l.x&&f.z<=l.z&&f.Z>=l.z)
    const base=Math.max(...surfaces.map(f=>heightAt(f,l.x,l.z)).filter(y=>y<l.y-.2))
    if(Number.isFinite(base)){
      begin('Post_'+i,'768e99')
      box(l.x-.055,l.z-.055,l.x+.055,l.z+.055,base,l.y)
      box(l.x-.16,l.z-.16,l.x+.16,l.z+.16,l.y+.17,l.y+.22)
    }
    begin('Light_'+i,'ffcc7d',true)
    box(l.x-.11,l.z-.11,l.x+.11,l.z+.11,l.y-.17,l.y+.17)
  }
  return meshes
}

// Self-contained glTF 2.0, metres, Y up. One named node per selectable part.
export function glb(parts){
  const data={asset:{version:'2.0',generator:'hd2d-world-builder'},scene:0,scenes:[{nodes:[]}],
    nodes:[],meshes:[],materials:[],accessors:[],bufferViews:[],buffers:[]}
  const bytes=[],matIndex=new Map()
  let offset=0
  function attribute(values,position=false){
    const vec=Float32Array.from(values)
    const view=data.bufferViews.push({buffer:0,byteOffset:offset,byteLength:vec.byteLength,target:34962})-1
    bytes.push(Buffer.from(vec.buffer));offset+=vec.byteLength
    const a={bufferView:view,componentType:5126,count:vec.length/3,type:'VEC3'}
    if(position){
      a.min=[Infinity,Infinity,Infinity];a.max=[-Infinity,-Infinity,-Infinity]
      vec.forEach((v,k)=>{const j=k%3;a.min[j]=Math.min(a.min[j],v);a.max[j]=Math.max(a.max[j],v)})
    }
    return data.accessors.push(a)-1
  }
  for(const {name,color,glow,positions,normals} of parts){
    const key=color+glow
    if(!matIndex.has(key)){
      const rgb=color.match(/../g).map(s=>Math.pow(parseInt(s,16)/255,2.2))
      matIndex.set(key,data.materials.push({name:key,doubleSided:true,
        pbrMetallicRoughness:{baseColorFactor:[...rgb,1],metallicFactor:0,roughnessFactor:.93},
        emissiveFactor:glow?rgb:[0,0,0]})-1)
    }
    const attributes={POSITION:attribute(positions,true),NORMAL:attribute(normals)}
    const mesh=data.meshes.push({name,primitives:[{attributes,material:matIndex.get(key)}]})-1
    data.scenes[0].nodes.push(data.nodes.push({name,mesh})-1)
  }
  data.buffers.push({byteLength:offset})
  const json=Buffer.from(JSON.stringify(data))
  const padded=Buffer.concat([json,Buffer.alloc((4-json.length%4)%4,32)])
  const header=Buffer.alloc(20),bin=Buffer.alloc(8)
  header.write('glTF');header.writeUInt32LE(2,4);header.writeUInt32LE(28+padded.length+offset,8)
  header.writeUInt32LE(padded.length,12);header.write('JSON',16)
  bin.writeUInt32LE(offset,0);bin.write('BIN\0',4)
  return Buffer.concat([header,padded,bin,...bytes])
}
