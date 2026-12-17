import {
  BoxGeometry, CanvasTexture, Color, CylinderGeometry, DirectionalLight, HemisphereLight,
  InstancedMesh, Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial, PerspectiveCamera,
  Plane, PlaneGeometry, Raycaster, Scene, SRGBColorSpace, Vector2, Vector3, Vector4, WebGLRenderer
} from 'three'
import type { Match, Player, XY } from './api'

// Bake grain and pools of floodlight once, rather than adding lights per player.
function turf() {
  const canvas=document.createElement('canvas')
  canvas.width=2048
  canvas.height=1280
  const c=canvas.getContext('2d')!
  const gradient=c.createRadialGradient(1000,450,50,1000,610,1180)
  gradient.addColorStop(0,'#247569')
  gradient.addColorStop(.65,'#115456')
  gradient.addColorStop(1,'#092837')
  c.fillStyle=gradient
  c.fillRect(0,0,2048,1280)
  c.translate(1024,640)
  c.scale(2048/117,1280/80)
  c.translate(-52.5,-34)
  for(let i=0;i<12;i++) {
    c.fillStyle=i%2?'#a6ffeb0c':'#000d2224'
    c.fillRect(i*8.75,-6,8.75,80)
  }
  const pixels=c.getImageData(0,0,2048,1280)
  for(let i=0;i<pixels.data.length;i+=4) {
    const noise=(Math.random()-.5)*30
    for(let j=0;j<3;j++) pixels.data[i+j]+=noise
  }
  c.putImageData(pixels,0,0)
  const map=new CanvasTexture(canvas)
  map.colorSpace=SRGBColorSpace
  map.anisotropy=4
  return map
}

export function stadium(canvas:HTMLCanvasElement,overlay:SVGSVGElement,match:Match) {
  const renderer=new WebGLRenderer({canvas,alpha:true,antialias:true})
  renderer.setPixelRatio(Math.min(devicePixelRatio,1.6))
  const scene=new Scene()
  const camera=new PerspectiveCamera(32,1,1,600)
  const light=new DirectionalLight(0xe4fcff,2)
  light.position.set(-42,75,-24)
  scene.add(new HemisphereLight(0xffffff,0x293446,1.6),light)
  const map=turf()
  const field=new Mesh(new PlaneGeometry(117,80),new MeshBasicMaterial({map}))
  field.rotation.x=-Math.PI/2
  field.position.set(52.5,0,34)
  scene.add(field)
  const steel=new MeshStandardMaterial({color:0xf6ffff})
  const rim=new MeshBasicMaterial({color:0x29565f})
  const box=new BoxGeometry()
  function beam(x:number,y:number,z:number,w:number,h:number,d:number,material:MeshBasicMaterial|MeshStandardMaterial) {
    const mesh=new Mesh(box,material)
    mesh.scale.set(w,h,d)
    mesh.position.set(x,y,z)
    scene.add(mesh)
  }
  beam(52.5,-.6,34,117,1.15,80,rim)
  for(const x of [0,105]) {
    beam(x,2.44,34,.18,.18,7.5,steel)
    for(const z of [30.34,37.66]) beam(x,1.22,z,.18,2.44,.18,steel)
  }
  const pucks=new InstancedMesh(new CylinderGeometry(1.88,1.96,1,32),new MeshStandardMaterial({roughness:.32}),128)
  pucks.frustumCulled=false
  pucks.count=0
  scene.add(pucks)
  const colors={home:new Color(match.home.color),away:new Color(match.away.color)}
  const matrix=new Matrix4()
  const ray=new Raycaster()
  const floor=new Plane(new Vector3(0,1,0),0)
  let width=1,height=1,angle=0,elevation=.84,zoom=1,raf=0
  const target=new Vector3(52.5,0,39)
  const reduced=matchMedia('(prefers-reduced-motion: reduce)')
  let redraw=()=>renderer.render(scene,camera)
  function position() {
    const distance=Math.max(108/(.5735*camera.aspect)+32*Math.cos(elevation),74*Math.sin(elevation)/.5735)/zoom
    camera.position.set(Math.sin(angle)*Math.cos(elevation),Math.sin(elevation),Math.cos(angle)*Math.cos(elevation))
      .multiplyScalar(distance).add(target)
    camera.lookAt(target)
    camera.updateMatrixWorld()
    // Project the SVG metre grid onto the exact WebGL plane. Both views share
    // the same drawing and hit targets, including while the camera is moving.
    const clip=new Matrix4().multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse)
    function project(x:number,z:number) {
      const p=new Vector4(x,0,z,1).applyMatrix4(clip)
      return new Vector4((p.x+p.w)*width/2,(p.w-p.y)*height/2,0,p.w)
    }
    const o=project(-3,-3)
    const dx=project(-2.9,-3).sub(o),dy=project(-3,-2.9).sub(o)
    overlay.style.transform=`matrix3d(${[...dx,...dy,0,0,1,0,...o].join(',')})`
    redraw()
  }
  const resize=new ResizeObserver(()=>{
    width=canvas.clientWidth||1; height=canvas.clientHeight||1
    renderer.setSize(width,height,false)
    camera.aspect=width/height
    camera.updateProjectionMatrix()
    position()
  })
  resize.observe(canvas)
  function focus(point?:XY) {
    cancelAnimationFrame(raf)
    const start=performance.now(),initial=target.clone(),before=zoom,yaw=angle,tilt=elevation
    const to=point?new Vector3(52.5+(point.x-52.5)*.72,0,39+(point.y-34)*.7):new Vector3(52.5,0,39)
    function fly(now:number) {
      const t=reduced.matches?1:Math.min(1,Math.max(0,(now-start)/620))
      const k=t*t*(3-2*t)
      target.lerpVectors(initial,to,k)
      angle=yaw+(point?-.09-yaw:-yaw)*k
      elevation=tilt+((point ? .76 : .84)-tilt)*k
      zoom=before+((point?1.42:1)-before)*k
      position()
      if(t<1) raf=requestAnimationFrame(fly)
    }
    fly(start)
  }
  return {
    focus,
    screen(x:number,y:number) {
      const p=new Vector3(x,0,y).project(camera)
      return [(p.x+1)*width/2,(1-p.y)*height/2]
    },
    orbit(dx:number,dy:number) {
      cancelAnimationFrame(raf)
      angle-=dx*.006
      elevation=Math.max(.42,Math.min(1.53,elevation+dy*.005))
      position()
    },
    point(clientX:number,clientY:number) {
      const rect=canvas.getBoundingClientRect()
      ray.setFromCamera(new Vector2((clientX-rect.left)*2/width-1,1-(clientY-rect.top)*2/height),camera)
      const p=ray.ray.intersectPlane(floor,new Vector3())
      return new DOMPoint(p?.x??-100,p?.z??-100)
    },
    update(players:Player[],locations:XY[],nodes:Element[]) {
      redraw=()=>{
      pucks.count=0
      players.forEach((p,i)=>{
        const {x,y}=locations[i]
        if (p.visible!==false && pucks.count<128) {
          const index=pucks.count++
          pucks.setMatrixAt(index,matrix.makeTranslation(x,.51,y))
          pucks.setColorAt(index,colors[p.team])
        }
        const top=nodes[i].lastElementChild!
        const k=1/(camera.position.y-1)
        top.setAttribute('transform',`translate(${(x-camera.position.x)*k} ${(y-camera.position.z)*k}) rotate(${-angle*180/Math.PI})`)
      })
      pucks.instanceMatrix.needsUpdate=true
      if(pucks.instanceColor) pucks.instanceColor.needsUpdate=true
      renderer.render(scene,camera)
      }
      redraw()
    },
    dispose() {
      resize.disconnect()
      cancelAnimationFrame(raf)
      overlay.style.transform=''
      for(const asset of [map,steel,rim,box,field.geometry,field.material,pucks.geometry,pucks.material,pucks,renderer]) asset.dispose()
    }
  }
}
