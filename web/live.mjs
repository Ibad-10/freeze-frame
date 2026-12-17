import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { chromium } from 'playwright'

const read=name=>JSON.parse(readFileSync(new URL(`./public/mock/${name}.json`,import.meta.url)))
const frames=read('frames'),moment=read('moment')
const estimated={...frames[0],players:frames[0].players.map(p=>({...p,visible:false}))}
let unavailable=false
const calls=[],errors=[]
const server=createServer((req,res)=>{
  const u=new URL(req.url,'http://localhost')
  const path=u.pathname.slice(5)
  const id=u.searchParams.get('match_id')||'first'
  calls.push([path,id])
  const send=data=>res.end(JSON.stringify(data))
  res.setHeader('Access-Control-Allow-Origin','*')
  res.setHeader('Access-Control-Allow-Headers','Content-Type')
  if(req.method==='OPTIONS'){res.end();return}
  if(unavailable && ['live_insights','commentary'].includes(path)){res.writeHead(404);res.end();return}
  if(unavailable && path==='matches'){res.writeHead(404);res.end();return}
  if(path==='ask')return send({answer:'llm: Unterminated string starting',sandbox:{exit_code:-1,ms:10}})
  if(path==='stream'){
    res.setHeader('Content-Type','text/event-stream')
    let i=0
    const timer=setInterval(()=>{
      const frame=frames[i++ % 40]
      res.write(`event: frame\ndata: ${JSON.stringify(unavailable?{...estimated,t:frame.t}:frame)}\n\n`)
    },100)
    res.on('close',()=>clearInterval(timer))
    return
  }
  if(path==='match')return send({...read('match'),title:id,match_id:id,_synthetic:false,t0:frames[0].t,home:{...read('match').home,short:id==='first'?'ONE':'TWO'}})
  if(path==='frame')return send(unavailable?estimated:frames[0])
  if(path==='matches')return send(['first','second'].map(match_id=>({match_id,title:match_id,competition:'Test',sources:['tracking']})))
  if(path==='commentary')return send([{t:frames[0].t,say:'Moving the ball out wide',refs:['#P4']}])
  if(path==='live_insights')return send([{kind:'fatigue',player_id:'#P4',text:'Midfield running',value:-12},{kind:'tactics',moment_id:moment.moment_id,text:'Defensive line'},{kind:'load',player_id:'#P4',text:'Elevated'}])
  if(path.startsWith('moment/'))return send(moment)
  if(path==='load')return send(read('load'))
  res.writeHead(404);res.end()
})
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
const browser=await chromium.launch({headless:true,args:['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist']})
try{
  const page=await browser.newPage({viewport:{width:1440,height:900}})
  page.setDefaultTimeout(8000)
  page.on('pageerror',e=>errors.push(e.message))
  await page.route('**/api/**',route=>{
    const url=new URL(route.request().url())
    return route.continue({url:`http://127.0.0.1:${server.address().port}${url.pathname}${url.search}`})
  })
  await page.goto(`${process.env.WEB_ORIGIN||'http://localhost:5173'}/app`)
  await page.getByText('Watch silently').click()
  await page.locator('.spoken').filter({hasText:'Moving the ball'}).waitFor()
  assert.equal(await page.locator('.ink-mark').count(),0)
  await page.getByText('Midfield running',{exact:false}).first().waitFor()
  await page.getByText('Defensive line',{exact:false}).first().click()
  await page.getByText('11.4 m').first().waitFor()
  await page.getByRole('button',{name:'Switch match'}).click()
  await page.getByRole('button',{name:/Replay as live.*second/i}).click()
  await page.locator('.score').filter({hasText:'TWO'}).waitFor()
  await page.locator('.spoken').filter({hasText:'Moving'}).waitFor()
  assert(calls.some(([path,id])=>path==='stream' && id==='second'))
  assert.equal(calls.filter(([path,id])=>path==='ch_stats' && id==='first').length,1)
  assert.deepEqual(errors,[])
  console.log('PASS: silent play-by-play, live insights, freeze, match-scoped stream and absent ClickHouse')
  unavailable=true
  calls.length=0
  await page.reload()
  await page.locator('.live-strip').waitFor()
  await page.getByText('Watch silently').click()
  await page.locator('.spoken').waitFor()
  assert.doesNotMatch(await page.locator('.live-strip').innerText(),/waiting for data/i)
  assert.ok(calls.filter(([path])=>path.startsWith('player/')).length<=3)
  assert.equal(await page.locator('.ink-mark').count(),0)
  assert.deepEqual(errors,[])
  console.log('PASS: estimated-only replay has captions, no empty insight pills and at most three profile requests')
  await page.getByRole('button',{name:'Ask',exact:true}).click()
  await page.getByRole('textbox').fill('Who won the ball?')
  await page.getByRole('textbox').press('Enter')
  await page.getByRole('alert').filter({hasText:/try another question/i}).waitFor()
  assert.doesNotMatch(await page.locator('body').innerText(),/unterminated|exit -1/i)
  assert.equal(await page.locator('.spoken').count(),0)
  console.log('PASS: failed sandbox response stays out of the answer and voice')
  await page.getByRole('button',{name:'Switch match'}).click()
  await page.getByRole('button',{name:/Replay as live.*Metrica/i}).click()
  await page.locator('.station').getByText(/Metrica/).waitFor()
  const count=calls.length
  await page.waitForFunction(()=>document.querySelector('time')?.textContent==='00:01')
  assert.equal(await page.locator('[data-player]').count(),22)
  assert.equal(await page.locator('.sql-live,.synthetic,.load-row').count(),0)
  assert.deepEqual(calls.slice(count).filter(([path])=>/^(stream|load|ask|player|commentary|live_insights|ch_stats)/.test(path)),[])
  await page.getByRole('button',{name:'Switch match'}).click()
  await page.getByRole('button',{name:/Replay as live.*first/i}).click()
  await page.locator('.score').filter({hasText:'ONE'}).waitFor()
  assert.deepEqual(errors,[])
  console.log('PASS: local Metrica replay is isolated and the original match can be restored')
}finally{await browser.close();server.closeAllConnections();server.close()}
