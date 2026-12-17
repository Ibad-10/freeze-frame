import * as THREE from 'three'
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js'
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js'
import { BokehPass } from 'three/examples/jsm/postprocessing/BokehPass.js'
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js'
import type { Frame } from './data'

export type Hooks = {
  label(x: number, y: number, text: string, show: boolean): void
  clock(text: string): void
  ready(): void
  weak(): void
}
export type Hero = { dispose(): void; scroll(p: number): void; tier(): number }

const W = 105, H = 68, PAD = 14, S = 14
const LIGHT_BOKEH = /* glsl */`
#include <common>
varying vec2 vUv;
uniform sampler2D tColor;
uniform sampler2D tDepth;
uniform float maxblur;
uniform float aperture;
uniform float nearClip;
uniform float farClip;
uniform float focus;
uniform float aspect;
#include <packing>
void main() {
  float viewZ = perspectiveDepthToViewZ( unpackRGBAToDepth( texture2D( tDepth, vUv ) ), nearClip, farClip );
  vec2 blur = vec2( 1.0, aspect ) * clamp( ( focus + viewZ ) * aperture, -maxblur, maxblur );
  vec4 col = texture2D( tColor, vUv );
  for ( int i = 0; i < 6; i ++ ) {
    float a = float( i ) * 1.0471976;
    col += texture2D( tColor, vUv + vec2( cos( a ), sin( a ) ) * blur * 0.42 );
    col += texture2D( tColor, vUv + vec2( cos( a + 0.5236 ), sin( a + 0.5236 ) ) * blur * 0.21 );
  }
  gl_FragColor = vec4( col.rgb / 13.0, 1.0 );
}`
const BG = '#0b0b0c'

function grass() {
  const c = document.createElement('canvas')
  c.width = (W + PAD * 2) * S
  c.height = (H + PAD * 2) * S
  const g = c.getContext('2d')!
  g.fillStyle = '#0a2618'
  g.fillRect(0, 0, c.width, c.height)
  g.save()
  g.translate(PAD * S, PAD * S)
  g.scale(S, S)
  for (let i = 0; i < 20; i++) {
    g.fillStyle = i % 2 ? '#0f3a26' : '#14482e'
    g.fillRect(i * W / 20, 0, W / 20 + .02, H)
  }
  g.strokeStyle = 'rgba(232,244,255,.92)'
  g.fillStyle = 'rgba(232,244,255,.92)'
  g.lineWidth = .2
  g.strokeRect(0, 0, W, H)
  g.beginPath(); g.moveTo(W / 2, 0); g.lineTo(W / 2, H); g.stroke()
  g.beginPath(); g.arc(W / 2, H / 2, 9.15, 0, 7); g.stroke()
  g.beginPath(); g.arc(W / 2, H / 2, .4, 0, 7); g.fill()
  for (const side of [0, 1]) {
    g.save()
    if (side) { g.translate(W, 0); g.scale(-1, 1) }
    g.strokeRect(0, 13.84, 16.5, 40.32)
    g.strokeRect(0, 24.84, 5.5, 18.32)
    g.strokeRect(-2, 30.34, 2, 7.32)
    g.beginPath(); g.arc(11, 34, 9.15, -.93, .93); g.stroke()
    g.beginPath(); g.arc(11, 34, .35, 0, 7); g.fill()
    g.restore()
  }
  g.restore()
  const cx = c.width / 2, cy = c.height / 2
  const pool = g.createRadialGradient(cx, cy, c.height * .12, cx, cy, c.width * .56)
  pool.addColorStop(0, 'rgba(11,11,12,0)')
  pool.addColorStop(.66, 'rgba(11,11,12,.3)')
  pool.addColorStop(1, BG)
  g.fillStyle = pool
  g.fillRect(0, 0, c.width, c.height)
  const t = new THREE.CanvasTexture(c)
  t.colorSpace = THREE.SRGBColorSpace
  t.anisotropy = 8
  return t
}

function glow(inner = .0) {
  const c = document.createElement('canvas')
  c.width = c.height = 128
  const g = c.getContext('2d')!
  const r = g.createRadialGradient(64, 64, 64 * inner, 64, 64, 64)
  r.addColorStop(0, 'rgba(255,255,255,1)')
  r.addColorStop(.35, 'rgba(255,255,255,.35)')
  r.addColorStop(1, 'rgba(255,255,255,0)')
  g.fillStyle = r
  g.fillRect(0, 0, 128, 128)
  return new THREE.CanvasTexture(c)
}

export function software(gl: WebGLRenderingContext | WebGL2RenderingContext) {
  const ext = gl.getExtension('WEBGL_debug_renderer_info')
  const name = ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : ''
  return /swiftshader|llvmpipe|software|basic render/i.test(name)
}

export function createHero(canvas: HTMLCanvasElement, frames: Frame[], colors: { home: string; away: string }, link: string[], hooks: Hooks): Hero {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance', preserveDrawingBuffer: false })
  if (software(renderer.getContext())) {
    renderer.dispose()
    throw Error('software renderer')
  }
  const scene = new THREE.Scene()
  scene.background = new THREE.Color(BG)
  const camera = new THREE.PerspectiveCamera(30, 1, 1, 400)
  const disposables: { dispose(): void }[] = []
  const keep = <T extends { dispose(): void }>(x: T) => { disposables.push(x); return x }

  const turf = new THREE.Mesh(keep(new THREE.PlaneGeometry(W + PAD * 2, H + PAD * 2)), keep(new THREE.MeshBasicMaterial({ map: keep(grass()) })))
  turf.rotation.x = -Math.PI / 2
  scene.add(turf)
  scene.add(new THREE.HemisphereLight(0xffffff, 0x0b2418, 1.5))
  const sun = new THREE.DirectionalLight(0xffffff, 1.6)
  sun.position.set(-30, 60, 40)
  scene.add(sun)

  const halo = keep(glow())
  const body = keep(new THREE.CapsuleGeometry(.5, 1.05, 6, 14))
  const disc = keep(new THREE.RingGeometry(.95, 1.2, 40))
  const pool = keep(new THREE.PlaneGeometry(1, 1))
  const first = frames[0]
  const n = first.players.length
  const TRAIL = 14
  const players = first.players.map(p => {
    const color = new THREE.Color(colors[p.team])
    const group = new THREE.Group()
    const mesh = new THREE.Mesh(body, keep(new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: .32, roughness: .55 })))
    mesh.position.y = 1.03
    const ring = new THREE.Mesh(disc, keep(new THREE.MeshBasicMaterial({ color, transparent: true, opacity: .95, depthWrite: false })))
    ring.rotation.x = -Math.PI / 2
    ring.position.y = .04
    const light = new THREE.Mesh(pool, keep(new THREE.MeshBasicMaterial({ map: halo, color, transparent: true, opacity: .34, blending: THREE.AdditiveBlending, depthWrite: false })))
    light.rotation.x = -Math.PI / 2
    light.position.y = .03
    light.scale.setScalar(6.5)
    group.add(light, ring, mesh)
    group.position.set(p.x - W / 2, 0, p.y - H / 2)
    scene.add(group)
    const geometry = keep(new THREE.BufferGeometry())
    const points = new Float32Array(TRAIL * 3)
    const shade = new Float32Array(TRAIL * 3)
    for (let i = 0; i < TRAIL; i++) {
      points.set([group.position.x, .06, group.position.z], i * 3)
      const k = (1 - i / (TRAIL - 1)) ** 2 * .7
      shade.set([color.r * k, color.g * k, color.b * k], i * 3)
    }
    geometry.setAttribute('position', new THREE.BufferAttribute(points, 3))
    geometry.setAttribute('color', new THREE.BufferAttribute(shade, 3))
    const trail = new THREE.Line(geometry, keep(new THREE.LineBasicMaterial({ vertexColors: true, blending: THREE.AdditiveBlending, transparent: true, depthWrite: false })))
    trail.frustumCulled = false
    scene.add(trail)
    return { group, points, geometry, id: p.id }
  })

  const ball = new THREE.Group()
  const sphere = new THREE.Mesh(keep(new THREE.SphereGeometry(.42, 20, 14)), keep(new THREE.MeshBasicMaterial({ color: 0xffffff })))
  sphere.position.y = .42
  const spark = new THREE.Mesh(pool, keep(new THREE.MeshBasicMaterial({ map: halo, color: 0xffffff, transparent: true, opacity: .55, blending: THREE.AdditiveBlending, depthWrite: false })))
  spark.rotation.x = -Math.PI / 2
  spark.position.y = .05
  spark.scale.setScalar(7)
  ball.add(spark, sphere)
  ball.position.set(first.ball.x - W / 2, 0, first.ball.y - H / 2)
  scene.add(ball)

  const ends = link.map(id => players.findIndex(p => p.id === id)).filter(i => i >= 0)
  const danger = new THREE.Color(0xffb020)
  const bar = new THREE.Mesh(pool, keep(new THREE.MeshBasicMaterial({ color: danger, transparent: true, opacity: .95, depthWrite: false })))
  bar.rotation.x = -Math.PI / 2
  bar.position.y = .07
  const marks = ends.map(() => {
    const m = new THREE.Mesh(keep(new THREE.RingGeometry(1.5, 1.78, 48)), keep(new THREE.MeshBasicMaterial({ color: danger, transparent: true, opacity: .95, depthWrite: false })))
    m.rotation.x = -Math.PI / 2
    m.position.y = .08
    scene.add(m)
    return m
  })
  if (ends.length === 2) scene.add(bar)

  let composer: EffectComposer | undefined
  let bokeh: BokehPass | undefined
  try {
    composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(4, 4, { samples: 4, type: THREE.HalfFloatType }))
    composer.addPass(new RenderPass(scene, camera))
    bokeh = new BokehPass(scene, camera, { focus: 80, aperture: .00017, maxblur: .008 })
    bokeh.materialBokeh.fragmentShader = LIGHT_BOKEH
    composer.addPass(bokeh)
    composer.addPass(new OutputPass())
  } catch {
    composer = undefined
  }

  let width = 0, height = 0, portrait = false, tier = 0, base = 0, moved = 0, drawn = 0, burst = 0
  const costs: number[] = []
  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight
    if (!w || !h || (w === width && h === height)) return
    width = w; height = h
    const ratio = Math.min(devicePixelRatio || 1, tier ? (w < 700 ? 1.5 : 1) : w < 700 ? 2 : 1.5)
    renderer.setPixelRatio(ratio)
    renderer.setSize(w, h, false)
    composer?.setSize(Math.round(w * ratio), Math.round(h * ratio))
    camera.aspect = w / h
    portrait = camera.aspect < .9
    camera.fov = portrait ? 50 : 32
    camera.updateProjectionMatrix()
    if (bokeh) (bokeh.uniforms as Record<string, { value: number }>).aspect.value = camera.aspect
  }

  const pointer = { x: 0, y: 0, sx: 0, sy: 0 }
  const move = (e: PointerEvent) => { pointer.x = e.clientX / innerWidth - .5; pointer.y = e.clientY / innerHeight - .5 }
  addEventListener('pointermove', move, { passive: true })

  const target = new THREE.Vector3()
  const look = new THREE.Vector3(0, 0, 2)
  const v = new THREE.Vector3()
  let scroll = 0, play = 0, last = 0, sample = 0, raf = 0, frame = 0, slow = 0, shown = false, dead = false, visible = true, clock = ''

  function tick(now: number) {
    raf = 0
    if (dead) return
    if (!visible || document.hidden) { last = 0; return }
    raf = requestAnimationFrame(tick)
    resize()
    const dt = last ? Math.min(.05, (now - last) / 1000) : 0
    if (last) {
      frame++
      if (frame > 20 && frame <= 110) {
        costs.push(now - last)
        if (frame === 110) {
          const typical = costs.sort((x, y) => x - y).slice(0, 72).reduce((x, y) => x + y, 0) / 72
          costs.length = 0
          if (tier === 1 && typical > base * .85) {
            tier = 0; width = 0
            if (base > 45) { slow = 1; hooks.weak(); return }
          } else if (typical > 19 && tier < 2) { base = typical; tier++; frame = 0; width = 0 }
          else if (typical > 30) { slow = 1; hooks.weak(); return }
        }
      }
    }
    last = now
    if (now - moved < 140 && dt) {
      burst = burst ? burst * .75 + dt * 250 : dt * 1000
      if (burst > 21 && now - drawn < 120) return
    } else burst = 0
    drawn = now
    play += dt
    const f = play * 10
    const i = Math.floor(f) % frames.length
    const a = frames[i], b = frames[i + 1] || a, u = f - Math.floor(f)
    const k = 1 - Math.exp(-dt * 16)
    for (let j = 0; j < n; j++) {
      const pa = a.players[j], pb = b.players[j], g = players[j].group
      g.position.x += (pa.x + (pb.x - pa.x) * u - W / 2 - g.position.x) * k
      g.position.z += (pa.y + (pb.y - pa.y) * u - H / 2 - g.position.z) * k
    }
    ball.position.x += (a.ball.x + (b.ball.x - a.ball.x) * u - W / 2 - ball.position.x) * k
    ball.position.z += (a.ball.y + (b.ball.y - a.ball.y) * u - H / 2 - ball.position.z) * k
    sample += dt
    if (sample > .07) {
      sample = 0
      for (const p of players) {
        p.points.copyWithin(3, 0, (TRAIL - 1) * 3)
        p.points[0] = p.group.position.x
        p.points[2] = p.group.position.z
        p.geometry.attributes.position.needsUpdate = true
      }
    }
    if (a.clock !== clock) hooks.clock(clock = a.clock)

    const time = now / 1000
    pointer.sx += (pointer.x - pointer.sx) * .04
    pointer.sy += (pointer.y - pointer.sy) * .04
    const follow = portrait ? .85 : .42
    target.set(ball.position.x * follow, 0, ball.position.z * (portrait ? .5 : .12))
    look.lerp(target, 1 - Math.exp(-dt * .9))
    const lift = scroll * scroll
    camera.position.set(
      look.x * .8 + Math.sin(time * .08) * 5 + pointer.sx * 7,
      (portrait ? 46 : 37) + Math.sin(time * .06) * 1.6 + lift * 46 - pointer.sy * 3,
      look.z + (portrait ? 54 : 69) + Math.cos(time * .07) * 3 - lift * 44
    )
    camera.lookAt(look.x, 0, look.z + (portrait ? 6 : 8))
    if (bokeh) (bokeh.uniforms as Record<string, { value: number }>).focus.value = camera.position.distanceTo(v.set(look.x, 0, look.z))

    if (ends.length === 2) {
      const p = players[ends[0]].group.position, q = players[ends[1]].group.position
      const d = Math.hypot(p.x - q.x, p.z - q.z)
      bar.position.set((p.x + q.x) / 2, .07, (p.z + q.z) / 2)
      bar.scale.set(Math.max(.01, d - 3.3), .3, 1)
      bar.rotation.z = -Math.atan2(q.z - p.z, q.x - p.x)
      const pulse = 1 + Math.sin(time * 3.2) * .06
      marks[0].position.set(p.x, .08, p.z); marks[0].scale.setScalar(pulse)
      marks[1].position.set(q.x, .08, q.z); marks[1].scale.setScalar(pulse)
      v.set(bar.position.x, 2.4, bar.position.z).project(camera)
      const on = v.z < 1 && Math.abs(v.x) < .96 && Math.abs(v.y) < .96
      hooks.label((v.x + 1) / 2 * width, (1 - v.y) / 2 * height, d.toFixed(1) + ' m', on)
    }
    if (composer && tier < 2) composer.render()
    else renderer.render(scene, camera)
    if (!shown && frame > 2) { shown = true; hooks.ready() }
  }
  const wake = () => { if (!raf && !dead && !slow) raf = requestAnimationFrame(tick) }
  const watch = new IntersectionObserver(([e]) => { visible = e.isIntersecting; wake() })
  watch.observe(canvas)
  document.addEventListener('visibilitychange', wake)
  wake()

  return {
    scroll(p) { if (p !== scroll) moved = performance.now(); scroll = p },
    tier: () => slow ? 3 : tier,
    dispose() {
      dead = true
      cancelAnimationFrame(raf)
      watch.disconnect()
      document.removeEventListener('visibilitychange', wake)
      removeEventListener('pointermove', move)
      disposables.forEach(d => d.dispose())
      composer?.dispose()
      renderer.dispose()
    }
  }
}
