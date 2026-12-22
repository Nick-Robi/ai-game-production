const T=window.THREE, $=id=>document.getElementById(id)
const {w,parts,paths}=JSON.parse($('payload').textContent)
$('name').textContent=w.name
document.title=w.name+' · 白模试走'
const scene=new T.Scene(),cam=new T.PerspectiveCamera(32,1,.1,900)
let render
try{render=new T.WebGLRenderer({antialias:true})}catch(e){$('message').textContent='请开启 WebGL 2 或在 Godot 打开同目录工程';throw e}
const canvas=render.domElement
document.body.append(canvas)
render.shadowMap.enabled=true;render.shadowMap.type=T.PCFSoftShadowMap
render.setPixelRatio(Math.min(1.65,devicePixelRatio))
scene.background=new T.Color(0xc8dce4)
const bounds=(values)=>[Math.min(...values),Math.max(...values)]
const [x,X]=bounds(w.floors.flatMap(f=>[f.x,f.X])),[z,Z]=bounds(w.floors.flatMap(f=>[f.z,f.Z]))
const [y,Y]=bounds([...w.floors.flatMap(f=>[f.y,f.end]),...w.solids.map(b=>b.top)])
const center=new T.Vector3((x+X)/2,(y+Y)/2,(z+Z)/2),span=Math.max(X-x,Z-z,Y-y,10)
const sun=new T.DirectionalLight(0xffedd0,2.1)
sun.position.copy(center).addScaledVector(new T.Vector3(-.55,1.25,.7),span)
sun.target.position.copy(center);sun.castShadow=true
Object.assign(sun.shadow.camera,{left:-span,right:span,top:span,bottom:-span,near:.1,far:span*4})
sun.shadow.camera.updateProjectionMatrix()
sun.shadow.mapSize.setScalar(2048);sun.shadow.normalBias=.035;sun.shadow.bias=-.00012
scene.add(sun,sun.target,new T.HemisphereLight(0xecf5ff,0xa7bdcb,1.7))
const surfaces=[]
for(const part of parts){
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(part.positions,3))
  g.setAttribute('normal',new T.Float32BufferAttribute(part.normals,3))
  const m=new T.Mesh(g,new T.MeshStandardMaterial({color:'#'+part.color,roughness:.96,side:T.DoubleSide}))
  m.castShadow=m.receiveShadow=true;m.name=part.name
  scene.add(m);surfaces.push(m)
}
scene.updateMatrixWorld(true)
const hero=new T.Group(),h=w.player.height
scene.add(hero)
function piece(g,y,color){
  const m=new T.Mesh(g,new T.MeshStandardMaterial({color,roughness:1}))
  m.position.y=y;m.castShadow=true;hero.add(m);return m
}
hero.scale.setScalar(h/1.8)
piece(new T.CylinderGeometry(.24,.37,.84,10),.76,0xe85823)
piece(new T.SphereGeometry(.34,16,12),1.46,0xf76924)
piece(new T.CylinderGeometry(.34,.36,.14,12),1.15,0xffbb43)
piece(new T.SphereGeometry(.263,12,10),1.46,0x153646).position.z=.119
const feet=[-1,1].map(s=>{const m=piece(new T.BoxGeometry(.23,.38,.3),.19,0x214257);m.position.x=s*.15;return m})
const pin=new T.Mesh(new T.SphereGeometry(.58,14,8),new T.MeshBasicMaterial({color:0xe64e19,depthTest:false}))
pin.renderOrder=10;scene.add(pin)
let p,mode='overview',yaw,pitch,zoom,phase=0,drag,stick=[0,0],tour=null,routeIndex=0
const keys=new Set(),ray=new T.Raycaster(),v=new T.Vector3(),aim=new T.Vector3()
const routes=paths.filter(r=>r.at(-1).length===3)
$('route').hidden=!routes.length
function resize(){
  cam.aspect=innerWidth/innerHeight;cam.far=Math.max(900,span*25/Math.min(cam.aspect,1))
  cam.updateProjectionMatrix();render.setSize(innerWidth,innerHeight)
}
window.onresize=resize;resize()
function view(next){
  mode=next;zoom=1;yaw=mode==='walk'?0:.23;pitch=mode==='walk'?.506:.785
  for(const k of ['walk','overview'])$(k).classList.toggle('on',k===mode)
  pin.visible=mode==='overview'
}
function stop(){
  tour=null;$('route').classList.remove('on');$('route').textContent='沿路走'
}
function warp(pt){
  stop();p=stand(w,...pt);hero.rotation.y=0;view('walk')
}
function place(i){warp(w.spots[i].slice(1));$('places').value=''}
$('places').add(new Option('前往地点',''))
w.spots.forEach(([name],i)=>$('places').add(new Option((i+1)+' '+name,String(i))))
$('places').onchange=e=>{if(e.target.value!=='')place(+e.target.value);e.target.blur()}
$('home').onclick=()=>place(0)
for(const k of ['walk','overview'])$(k).onclick=()=>view(k)
$('route').onclick=()=>{
  if(tour){stop();return}
  const which=routeIndex++%routes.length
  const points=routes[which]
  warp(points[0]);tour={points,k:1}
  $('route').textContent='停止 '+(which+1)+'/'+routes.length;$('route').classList.add('on')
}
$('message').hidden=true;place(0);view('overview')
function manual(){stop();if(mode==='overview')view('walk')}
window.addEventListener('keydown',e=>{
  if(e.altKey||e.ctrlKey||e.metaKey||e.target.tagName==='SELECT')return
  const k=e.key.toLowerCase()
  if(['arrowleft','arrowright','arrowup','arrowdown','a','d','w','s'].includes(k)){e.preventDefault();manual()}
  if(k===' '){e.preventDefault();if(!e.repeat)view(mode==='walk'?'overview':'walk')}
  if(k==='escape')stop()
  if(k==='r')place(0)
  keys.add(k)
})
window.onkeyup=e=>keys.delete(e.key.toLowerCase())
window.onblur=()=>{keys.clear();stick=[0,0]}
canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.45,Math.min(2.4,zoom*Math.exp(e.deltaY*.001)))}
canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)}
canvas.onpointermove=e=>{
  if(!drag)return
  yaw-=(e.clientX-drag[0])*.006;pitch=Math.max(.18,Math.min(1.52,pitch+(e.clientY-drag[1])*.005))
  drag=[e.clientX,e.clientY]
}
canvas.onlostpointercapture=()=>{drag=null}
const pad=$('pad')
pad.onpointerdown=e=>{manual();pad.setPointerCapture(e.pointerId);pad.onpointermove(e)}
pad.onpointermove=e=>{
  if(!pad.hasPointerCapture(e.pointerId))return
  const r=pad.getBoundingClientRect(),x=e.clientX-r.left-53,z=e.clientY-r.top-53,d=Math.max(32,Math.hypot(x,z))
  stick=[x/d,z/d];pad.firstChild.style.transform='translate('+stick[0]*32+'px,'+stick[1]*32+'px)'
}
pad.onlostpointercapture=()=>{stick=[0,0];pad.firstChild.style.transform=''}
function frame(dt){
  const key=(a,b)=>Number(keys.has(a)||keys.has(b))
  const u=key('d','arrowright')-key('a','arrowleft')+stick[0],b=key('s','arrowdown')-key('w','arrowup')+stick[1]
  const last=p
  if(tour){
    const [tx,tz,ty]=tour.points[tour.k],dx=tx-p.x,dz=tz-p.z,len=Math.hypot(dx,dz)
    const t=Math.min(1,dt*5.5/Math.max(len,.00001))
    const n=Math.max(1,Math.ceil(len*t/Math.min(.05,w.player.radius/2)))
    for(let k=1;k<=n;k++){
      const next=stand(w,last.x+dx*t*k/n,last.z+dz*t*k/n,p.y)
      if(!next){stop();$('message').textContent='这段路径受阻';$('message').hidden=false;break}
      p=next
    }
    if(tour&&t===1&&++tour.k===tour.points.length)stop()
  }else if(u||b){
    const factor=dt*(keys.has('shift')?7.4:4.5)/Math.max(1,Math.hypot(u,b))
    p=move(w,p,(u*Math.cos(yaw)+b*Math.sin(yaw))*factor,(b*Math.cos(yaw)-u*Math.sin(yaw))*factor)
  }
  const dist=Math.hypot(p.x-last.x,p.z-last.z)
  phase=dist>0?phase+dist*3.8:0
  if(dist>0)hero.rotation.y=Math.atan2(p.x-last.x,p.z-last.z)
  feet.forEach((f,i)=>f.position.z=(i?1:-1)*.18*Math.sin(phase))
  hero.position.set(p.x,p.y+.02+.035*Math.abs(Math.sin(phase)),p.z)
  pin.position.copy(hero.position);pin.position.y+=h+.2;pin.scale.setScalar(span/35)
  $('where').textContent=p.floor.name+' · '+p.y.toFixed(1)+' m'
  const overview=mode==='overview'
  if(overview)aim.copy(center);else aim.set(p.x,p.y+h*.72,p.z)
  const distance=(overview?span*2.36/Math.min(cam.aspect,1):19*h/1.8)*zoom
  cam.position.set(Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch),Math.cos(yaw)*Math.cos(pitch)).multiplyScalar(distance).add(aim)
  cam.lookAt(aim)
  const fade=new Set()
  if(!overview)for(const height of [.15,.85]){
    v.set(p.x,p.y+height*h,p.z)
    ray.far=v.distanceTo(cam.position);ray.set(v,cam.position.clone().sub(v).normalize())
    for(const hit of ray.intersectObjects(surfaces,false))fade.add(hit.object)
  }
  for(const obj of surfaces){
    const m=obj.material,hidden=fade.has(obj)
    if(m.transparent!==hidden){m.opacity=hidden?.13:1;m.transparent=hidden;m.depthWrite=!hidden;m.needsUpdate=true}
  }
  render.render(scene,cam)
}
let prev=performance.now()
render.setAnimationLoop(now=>{frame(Math.max(0,Math.min(.08,(now-prev)/1000)));prev=now})
