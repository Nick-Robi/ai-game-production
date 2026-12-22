// Pure JS shared verbatim by the CLI and the offline preview. Coordinates use metres.
export const defaults = {height:1.8, radius:0.32, step:0.35}
const fail = (ok, why) => { if (!ok) throw Error(why) }
const num = Number.isFinite
const label = s => typeof s === 'string' && s.trim().length > 0
const list = (x, path) => {fail(Array.isArray(x), path+' must be an array'); return x}
const rect = (f,key) => {
  fail(f && [f.x,f.z,f.X,f.Z].every(num) && f.x<f.X && f.z<f.Z,key+' needs x < X, z < Z')
  fail(num(f.y),key+'.y must be a height')
}
export function prepare(raw) {
  fail(raw && typeof raw==='object' && !Array.isArray(raw),'Expected world.json object')
  const legacy=raw.version===undefined
  fail(legacy || raw.version===1,'Expected version 1')
  fail(raw.player===undefined || raw.player&&typeof raw.player==='object'&&!Array.isArray(raw.player),'Invalid player')
  const player={...defaults,...raw.player}
  fail([player.height,player.radius,player.step].every(n=>num(n)&&n>0)
    && player.step<player.height, 'Expected positive player dimensions and step < height')
  const floors=list(raw.floors,'floors').map((value,i)=>{
    const key='floors['+i+']'
    rect(value,key)
    const f={type:'land',axis:'',end:value.y,thickness:0.22,...value}
    fail(label(f.name),key+' needs a name')
    fail(['','x','z'].includes(f.axis)&&num(f.end)&& (f.axis || f.end===f.y),key+' invalid axis/end')
    fail(!f.axis || num(value.end),key+' slope needs an end height')
    fail(num(f.thickness) && f.thickness>0,key+' invalid thickness')
    fail(['land','stairs','ramp','deck','bridge'].includes(f.type),key+' unknown type')
    return f
  })
  fail(floors.length,'Empty floors')
  // Give freestanding terrain a base. Never fill a passage under an overlapping surface.
  const bottom=Math.min(...floors.flatMap(f=>[f.y,f.end]))-.65
  for(const [i,f] of floors.entries()) {
    if(f.type!=='land'||f.axis||raw.floors[i].thickness!==undefined) continue
    const below=floors.some(b=>b!==f&&b.x<f.X&&f.x<b.X&&b.z<f.Z&&f.z<b.Z&&Math.min(b.y,b.end)<f.y)
    if(!below) f.thickness=f.y-bottom
  }
  const solids=list(raw.solids===undefined?[]:raw.solids,'solids').map((b,i)=>{
    const key='solids['+i+']'
    rect(b,key)
    fail(num(b.top)&&b.top>b.y,key+' expects top > y')
    if(b.slope) {
      fail(legacy,key+' slope is a legacy field, use a ramp floor')
      rect(b.slope,key+'.slope')
      fail(['x','z'].includes(b.slope.axis)&&num(b.slope.end),key+'.slope invalid')
    }
    if(b.kind!==undefined) fail(['box','house','tower','tree'].includes(b.kind),key+' unknown kind')
    return b
  })
  const lights=list(raw.lights===undefined?[]:raw.lights,'lights')
  for(const l of lights){
    fail(l && [l.x,l.z,l.y].every(num),'lights need x, z, y')
    const {x,z,y}=l
    const heights=floors.filter(f=>inside(f,x,z)).map(f=>heightAt(f,x,z)).filter(v=>v<y-.2)
    fail(heights.length,'Place lamp over a floor at least 0.2 m below it')
    solids.push({kind:'lamp',x:x-.16,z:z-.16,X:x+.16,Z:z+.16,y:Math.max(...heights),top:y+.22})
  }
  const spots=list(raw.spots,'spots')
  fail(spots.length,'spots[0] must be the spawn')
  for(const [i,s] of spots.entries()) fail(Array.isArray(s)&&s.length===4&&label(s[0])&&s.slice(1).every(num),'spots['+i+'] expects [name,x,z,y]')
  fail(legacy || label(raw.name),'Map name required')
  return {name:raw.name||'Blockout',player,floors,solids,spots,lights}
}
export function heightAt(f,x,z) {
  const t=f.axis==='x'?(x-f.x)/(f.X-f.x):f.axis==='z'?(z-f.z)/(f.Z-f.z):0
  return f.y+t*(f.end-f.y)
}
const inside=(b,x,z)=>x>=b.x-1e-6&&x<=b.X+1e-6&&z>=b.z-1e-6&&z<=b.Z+1e-6
const rim=Array.from({length:8},(_,i)=>[Math.cos(i*Math.PI/4),Math.sin(i*Math.PI/4)])
export function ground(w,x,z,prev) {
  let floor=null, y=prev, best=w.player.step+1e-6
  for(const f of w.floors) if(inside(f,x,z)){
    const h=heightAt(f,x,z), change=Math.abs(h-prev)
    if(change<best || (f.axis && change<=w.player.step)){
      best=change; y=h; floor=f
    }
  }
  if(!floor) return null
  for(const b of w.solids) if(inside(b,x,z)){
    const top=b.slope?heightAt(b.slope,x,z)-.29:b.top
    if(y<top-1e-5 && y+w.player.height>b.y+1e-5) return null
  }
  for(const other of w.floors) if(other!==floor && inside(other,x,z)){
    const cap=heightAt(other,x,z)
    if(cap>y+w.player.step && cap-other.thickness<y+w.player.height-1e-5) return null
  }
  return {x,z,y,floor}
}
export function stand(w,x,z,prev) {
  const g=ground(w,x,z,prev),r=w.player.radius
  if(!g || !rim.every(([a,b])=>ground(w,x+a*r,z+b*r,g.y)))return null
  return g
}
export function move(w,p,dx,dz) {
  const n=Math.max(1,Math.ceil(Math.hypot(dx,dz)/Math.min(.055,w.player.radius/2)))
  for(let i=0;i<n;i++){
    if(dx) p=stand(w,p.x+dx/n,p.z,p.y)||p
    if(dz) p=stand(w,p.x,p.z+dz/n,p.y)||p
  }
  return p
}
export function check(w,paths) {
  let samples=0,blocked=0,passed=0
  function start(point,id){
    const [x,z,y]=point, g=stand(w,x,z,y)
    fail(g&&Math.abs(g.y-y)<.02,id+' cannot stand at '+JSON.stringify(point))
    return g
  }
  w.spots.forEach(([name,...pt],i)=>start(pt,'spot '+i+' '+name))
  for(const [index,path] of list(paths,'routes').entries()){
    const id='route '+(index+1)
    fail(list(path,id).length>=2,id+' needs two or more points')
    path.forEach((point,i)=>fail(Array.isArray(point)&&point.slice(0,3).every(num)&&
       (point.length===3||(i===path.length-1&&point.length===4&&point[3]===false)),id+' invalid point '+(i+1)))
    let p=start(path[0],id)
    for(let k=1;k<path.length;k++){
      const [x,z,y,allowed]=path[k], origin=p
      const len=Math.hypot(x-p.x,z-p.z)
      fail(len>1e-6,id+' point '+(k+1)+' has no horizontal movement')
      const n=Math.ceil(len/Math.min(.05,w.player.radius/2))
      let stopped=false
      for(let j=1;j<=n;j++){
        const t=j/n,X=origin.x+(x-origin.x)*t,Z=origin.z+(z-origin.z)*t
        const next=stand(w,X,Z,p.y)
        samples++
        if(!next){stopped=true;break}
        p=next
      }
      const msg=id+' point '+(k+1)+' near ['+[p.x,p.z,p.y].map(a=>a.toFixed(2)).join(', ')+']'
      if(allowed===false){fail(stopped,msg+' expected a block, path was open');blocked++}
      else {
        fail(!stopped,msg+' blocked before destination')
        fail(Math.abs(p.y-y)<.02,msg+' expected height '+y)
        passed++
      }
    }
  }
  return {spots:w.spots.length,routes:paths.length,passedSegments:passed,blockedAsExpected:blocked,samples}
}
