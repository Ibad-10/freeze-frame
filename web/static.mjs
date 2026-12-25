// The public site must work with no server behind it: every page feature here runs with Modal blocked.
import assert from 'node:assert/strict'
import { chromium } from 'playwright'

const origin=process.env.WEB_ORIGIN||'http://localhost:4319'
const shots=process.env.SHOTS
const browser=await chromium.launch({headless:true,args:['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist']})
const errors=[],outside=[],missing=[]
async function open(viewport,path='/app'){
  const page=await browser.newPage({viewport})
  page.setDefaultTimeout(9000)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('response',r=>{if(r.url().includes('/snapshot/') && r.status()>=400)missing.push(r.url())})
  await page.route(u=>!u.href.startsWith(origin) && !/^(data|blob):/.test(u.href),r=>{outside.push(r.request().url());return r.abort()})
  await page.goto(origin+path)
  return page
}
const shot=(page,name)=>shots && page.screenshot({path:`${shots}/${name}.png`})
async function match(){
  const page=await open({width:1440,height:900})
  await page.getByText('GPUs are off').waitFor()
  await page.getByRole('button',{name:'Watch silently'}).click()
  assert.equal(await page.locator('.synthetic,.offline').count(),0)
  await page.getByText('Moment freeze').waitFor({timeout:20000}) // plays 7 s, then freezes by itself
  await page.waitForTimeout(800)
  assert.equal(await page.locator('header time').textContent(),'22:32')
  await shot(page,'1-freeze')
  await page.getByRole('button',{name:'Why?'}).click()
  await page.getByRole('dialog').getByText('For analysts').waitFor()
  await page.keyboard.press('Escape')
  await page.getByRole('button',{name:/saved GPU run/}).click()
  await page.getByText('Saved run').waitFor()
  await page.waitForTimeout(900)
  await shot(page,'2-whatif')
  await page.getByRole('button',{name:'Reset move'}).click()
  const p=await page.locator('[data-player="#P18"]').boundingBox()
  await page.mouse.move(p.x+p.width/2,p.y+p.height/2)
  await page.mouse.down()
  await page.mouse.move(p.x+p.width/2+50,p.y+p.height/2,{steps:5})
  await page.mouse.up()
  await page.getByText('New simulations need the live GPUs').waitFor()
  assert.equal(await page.getByRole('link',{name:'Contact Ibad',exact:true}).getAttribute('href'),'https://github.com/Ibad-10')
  await shot(page,'3-drag')
  await page.getByRole('button',{name:/Show a saved example/}).click()
  await page.getByText('Saved run').waitFor()
  await page.getByRole('button',{name:'Ask',exact:true}).last().click()
  await page.getByRole('button',{name:'Who has covered the most ground?'}).click()
  await page.getByText(/covered the most ground so far|has covered/).first().waitFor()
  await page.getByLabel('Ask the gaffer').fill('Who will win?')
  await page.getByRole('button',{name:'Send question'}).click()
  await page.getByText('The Gaffer needs the live GPUs').waitFor()
  await shot(page,'4-ask')
  await page.getByRole('button',{name:'Call the Gaffer',exact:true}).first().click()
  await page.getByText('cannot take calls').waitFor()
  await page.keyboard.press('Escape')
  await page.close()
}
async function player(){
  const page=await open({width:1440,height:900})
  await page.getByRole('button',{name:'Watch silently'}).click()
  await page.getByText('Moment freeze').waitFor({timeout:20000})
  await page.waitForTimeout(800)
  await page.locator('[data-player="#P6"]').click()
  await page.getByText('Load risk from tracking, not a medical assessment').waitFor()
  await page.locator('.ask-chip',{hasText:'Is he tired'}).click()
  await page.getByText('Precomputed').waitFor({timeout:15000})
  await shot(page,'5-player')
  await page.getByLabel(/Your question about/).fill('Is he fast?')
  await page.keyboard.press('Enter')
  await page.getByText('Questions with a dot').waitFor()
  await page.close()
}
async function clock(){ // 16x crosses several one-minute files; then the last minute ends the match cleanly
  const page=await open({width:1440,height:900})
  await page.getByRole('button',{name:'Watch silently'}).click()
  await page.getByText('Moment freeze').waitFor({timeout:20000})
  await page.getByRole('button',{name:'Playback settings'}).click()
  await page.getByRole('button',{name:'16×'}).click()
  await page.getByRole('button',{name:'Continue'}).click()
  await page.getByText('Moment freeze').waitFor({state:'detached'})
  await page.locator('header time',{hasText:'24:15'}).waitFor({timeout:20000})
  await page.getByText('Moment freeze').waitFor()
  await page.close()
}
async function video(){
  const page=await open({width:1440,height:900},'/app?view=video')
  await page.getByRole('button',{name:/with commentary/}).click()
  await page.waitForTimeout(3000)
  assert.ok(await page.locator('video').evaluate(v=>v.currentTime>0))
  await shot(page,'6-video')
  await page.close()
}
async function phone(){
  const page=await open({width:390,height:844})
  await page.getByText('GPUs are off').waitFor()
  await page.getByRole('button',{name:'Watch silently'}).click()
  await page.getByText('Moment freeze').waitFor({timeout:20000})
  await page.waitForTimeout(800)
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  await shot(page,'7-phone')
  await page.close()
}
const results=await Promise.allSettled([match,player,clock,video,phone].map(async f=>{await f();console.log('PASS',f.name)}))
await browser.close()
results.forEach((r,i)=>{if(r.status==='rejected')console.log('FAIL',['match','player','clock','video','phone'][i],String(r.reason?.stack).slice(0,900))})
console.log('page errors:',errors,'\nmissing files:',missing,'\nrequests off the site:',[...new Set(outside)])
if(results.some(r=>r.status==='rejected') || errors.length || missing.length || outside.some(u=>/modal\.run/.test(u)))process.exit(1)
