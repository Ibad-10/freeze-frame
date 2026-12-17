import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { chromium } from 'playwright'

// Exercise the HTTP/SSE path without spending credits on inference or speech.
const fixture=name=>JSON.parse(readFileSync(new URL(`./public/mock/${name}.json`,import.meta.url)))
const match=fixture('match'),moment=fixture('moment'),frames=fixture('frames')
const sample=new URL('../video/out/soccertrack_118577_video.json',import.meta.url)
const clip=new URL('../video/out/soccertrack_118577_web.mp4',import.meta.url)
const hasClip=existsSync(sample)&&existsSync(clip)
const video=hasClip?JSON.parse(readFileSync(sample)):fixture('video')
const audio=Buffer.alloc(44+16000,128)
audio.write('RIFF');audio.writeUInt32LE(audio.length-8,4);audio.write('WAVEfmt ',8)
audio.writeUInt32LE(16,16);audio.writeUInt16LE(1,20);audio.writeUInt16LE(1,22)
audio.writeUInt32LE(8000,24);audio.writeUInt32LE(8000,28);audio.writeUInt16LE(1,32)
audio.writeUInt16LE(8,34);audio.write('data',36);audio.writeUInt32LE(16000,40)
moment.beats[0].audio_url='/api/audio/sample.wav'
moment.beats[0].word_times=[{word:'Watch',start_s:.6}]
moment.beats[0].draw[0].label='11.4 m'
const errors=[],moves=[]
let spoken=0
const browser=await chromium.launch({headless:true,args:['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist']})
try {
  const page=await browser.newPage({viewport:{width:1280,height:720}})
  page.setDefaultTimeout(15000)
  page.on('pageerror',e=>errors.push(e.message))
  await page.route('**/api/**',async route=>{
    const req=route.request(),path=new URL(req.url()).pathname.split('/')[2]
    const headers={'Access-Control-Allow-Origin':'*'}
    const send=json=>route.fulfill({headers,json})
    if(path==='match')return send(match)
    if(path==='frame')return send(frames[0])
    if(path==='video')return send(video)
    if(path==='media' && hasClip)return route.fulfill({headers,body:readFileSync(clip),contentType:'video/mp4'})
    if(path==='audio') {spoken++;return route.fulfill({headers,body:audio,contentType:'audio/wav'})}
    if(path==='moment')return send(moment)
    if(path==='stream'){
      const event=(type,value)=>`event: ${type}\ndata: ${JSON.stringify(value)}\n\n`
      return route.fulfill({headers,contentType:'text/event-stream',body:event('frame',frames[0])+event('insight',{t:frames[0].t,text:'Test commentary',refs:[]})+event('moment',moment)})
    }
    if(path==='whatif'){
      moves.push(req.postDataJSON())
      if(moves.length===1)return route.fulfill({headers,status:503})
      if(moves.length===2)return send(fixture('whatif'))
      return send({...fixture('whatif'),_synthetic:false})
    }
    if(path==='ch_stats')return send({rows_per_s:frames.length,last_ms:fixture('whatif').ms})
    if(path==='queries')return send([{sql:fixture('why').sql,ms:fixture('whatif').ms}])
    if(['why','load','ask','player'].includes(path))return send(fixture(path))
    return route.fulfill({headers,status:404})
  })
  await page.goto(`${process.env.WEB_ORIGIN||'http://localhost:5173'}/app`)
  await page.getByRole('button',{name:/Kick off/}).click()
  await page.locator('.ticker').getByText(/Test commentary/).waitFor().catch(async e=>{
    console.log('Replay state:',(await page.locator('body').innerText()).slice(0,500),errors)
    throw e
  })
  await page.getByText('11.4 m').first().waitFor()
  await page.locator('.voice.speaking').waitFor()
  await page.keyboard.press('n')
  await page.waitForTimeout(850)
  assert.equal(spoken,1)
  await page.keyboard.press('t')
  await page.locator('canvas.broadcast').waitFor({state:'hidden'})
  const puck=page.locator('[data-player="#P4"] .disc')
  const box=await puck.boundingBox()
  await page.mouse.move(box.x+box.width/2,box.y+box.height/2)
  await page.mouse.down()
  await page.mouse.move(box.x+box.width/2+50,box.y+box.height/2,{steps:5})
  await page.mouse.up()
  await page.getByRole('button',{name:/Simulation unavailable/}).click()
  await page.getByRole('button',{name:/Simulation unavailable/}).click()
  await page.getByText('12%',{exact:true}).waitFor()
  assert.deepEqual(moves[0],moves[1])
  assert.deepEqual(moves[1],moves[2])
  assert.equal(moves[0].moves[0].id,'#P4')
  const player=moment.freeze_frame.players.find(p=>p.id==='#P4')
  assert.ok(moves[0].moves[0].x>player.x && Math.abs(moves[0].moves[0].y-player.y)<.1)
  await page.getByRole('button',{name:/ClickHouse/}).click()
  await page.locator('dialog[open] pre').first().waitFor()
  await page.keyboard.press('Escape')
  console.log('PASS: SSE insight and freeze, audio fetched once, failed POST retried in metres, live SQL')
  if(hasClip) {
    await page.getByRole('button',{name:'Video',exact:true}).click()
    await page.locator('.film ellipse').first().waitFor()
    await page.getByRole('button',{name:'Pause clip'}).click()
    await page.waitForTimeout(300)
    assert.equal(await page.locator('.film ellipse').count(),await page.locator('.radar .video-ring').count())
    await page.screenshot({path:'shots/soccertrack.png'})
    console.log('PASS: local SoccerTrack clip and matching radar')
  }
  let offline=true
  await page.route('**/api/match',async route=>{
    if(!offline)return route.fallback()
    await new Promise(resolve=>setTimeout(resolve,5000))
    await route.abort().catch(()=>{})
  })
  await page.goto(`${process.env.WEB_ORIGIN||'http://localhost:5173'}/app?call=1`,{waitUntil:'domcontentloaded'})
  await page.getByText(/backend offline/i).waitFor({timeout:4000})
  await page.locator('[data-player]').first().waitFor()
  await page.getByRole('button',{name:'Close call'}).click()
  offline=false
  await page.getByText(/backend offline/i).waitFor({state:'hidden',timeout:12500})
  await page.getByText('Watch silently').click({timeout:3000})
  assert.equal(await page.locator('dialog[open]').count(),0)
  console.log('PASS: hung API falls back to synthetic replay and reconnects without reopening a dismissed call')
  assert.deepEqual(errors,[])
}finally{await browser.close()}
