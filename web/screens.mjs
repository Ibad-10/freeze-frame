import { chromium, devices } from 'playwright'
import assert from 'node:assert/strict'

const browser=await chromium.launch({headless:true,args:['--enable-gpu','--use-angle=d3d11','--ignore-gpu-blocklist']})
try {
  for (const [width,height] of [[1440,900],[390,844],[844,390],[1280,720],[1024,768],[1920,1080],[2560,1440],[1918,1000]]) {
    if(process.argv.length>2 && !process.argv.slice(2).includes(String(width)))continue
    const phone=width<900
    const page=await browser.newPage({
      ...(phone ? devices['iPhone 13'] : {}),
      viewport:{width,height},isMobile:phone,hasTouch:phone
    })
    page.setDefaultTimeout(7000)
    const errors=[]
    page.on('pageerror',e=>errors.push(e.message))
    const click=async locator=>phone ? locator.tap() : locator.click()
    const snap=async state=>{
      await page.waitForTimeout(400)
      await page.screenshot({path:`shots/${width}x${height}${state?`-${state}`:''}.png`,scale:'css',timeout:30000})
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
      const metrics=await page.evaluate(()=>[document.documentElement.scrollHeight,scrollY,
        [...document.querySelectorAll('button')].filter(b=>b.offsetWidth && (b.offsetWidth<44 || b.offsetHeight<44)).map(b=>b.textContent).join(',')])
      console.log(width,state||'moment','page height / scroll / undersized controls:',...metrics)
    }
    await page.goto(`${process.env.WEB_ORIGIN||'http://localhost:5173'}/app?source=mock`)
    await page.locator('[data-player]').first().waitFor()
    await page.evaluate(()=>document.fonts.ready)
    if(!phone) await page.locator('canvas.broadcast').waitFor()
    if(width===1440 || width===390)await snap('kickoff')
    await click(page.getByRole('button',{name:/Kick off/}))
    await snap('play')
    await click(page.getByRole('button',{name:'Next moment'}))
    await page.getByText('11.4 m').first().waitFor()
    await page.waitForTimeout(550)
    await snap('')
    if(!phone && ![1440,1280].includes(width)){await page.close();continue}
    if(phone) {
      await click(page.getByRole('button',{name:'Why?'}))
      await page.getByText(/For analysts/).click()
      await page.locator('dialog pre').waitFor()
      await snap('why')
      await click(page.getByRole('button',{name:'Close evidence'}))
    }
    const box=await page.locator('[data-player="#P4"] .disc').boundingBox()
    const x=box.x+box.width/2,y=box.y+box.height/2
    if (phone) {
      const cdp=await page.context().newCDPSession(page)
      for (const [type,dx] of [['touchStart',0],['touchMove',30],['touchEnd',0]]) {
        await cdp.send('Input.dispatchTouchEvent',{type,touchPoints:type==='touchEnd'?[]:[{x:x+dx,y}]})
      }
    } else {
      await page.mouse.move(x,y)
      await page.mouse.down()
      await page.mouse.move(x+40,y,{steps:5})
      await page.mouse.up()
    }
    await page.getByText('12%',{exact:true}).waitFor()
    await snap('trial')
    if(phone) {
      for(const tab of ['Player','Ask','Video']) {
        await click(page.getByRole('button',{name:tab,exact:true}))
        await snap(tab.toLowerCase())
      }
    }
    assert.deepEqual(errors,[])
    await page.close()
  }
} finally {await browser.close()}
