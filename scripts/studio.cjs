// Use only a separate local test server. REVIEW=1 calls its configured model.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const url='http://127.0.0.1:'+Number(process.env.PORT||8139)
;(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME||'/opt/google/chrome/chrome'})
 try{
 for(const width of [320,390,768,1024,1440]){
   const page=await browser.newPage({viewport:{width,height:900},isMobile:width<500,hasTouch:true})
   page.setDefaultTimeout(7500)
   const errors=[]
   page.on('pageerror',err=>errors.push(err.message))
   const check=async name=>{
     assert.deepEqual(errors,[])
     assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width,name)
     assert.equal(await page.textContent('#error'),'')
     if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+'/'+width+name+'.png',fullPage:true})
   }
   const click=sel=>page.tap(sel)
   const save=async action=>{
     const [r]=await Promise.all([page.waitForResponse(r=>r.url().endsWith('/campaign'),{timeout:105000}),click('#copyForm [value='+action+']')])
     assert.equal(r.status(),200)
     await page.waitForFunction(()=>!busy)
   }
   await page.goto(url)
   await page.fill('#name','Лена')
   await click('[value=studio]')
   await click('[name=experience]')
   await check('start')
   await click('#start button')
   await click('#desk [data-go=studio]')
   await page.waitForSelector('.brief-grid')
   await check('studio')
   await click('#desk [data-go=examples]')
   await check('examples')
   await click('[data-go=lab]')
   await page.fill('[name=title]','Как увидеть радугу?')
   await page.fill('[name=body]','Вместе с учителем изучим спектр. Гарантируем пятёрку по физике!')
   await page.fill('[name=cta]','Оставить заявку')
   assert.match(await page.textContent('#copyHint'),/обещание/)
   await check('editor')
   await click('#roles [data-go=inbox]')
   await check('sales')
   await click('.mail.product')
   await page.fill('#draft','Ответ родителю')
   await click('#roles [data-go=studio]')
   await click('[data-go=lab]')
   assert.equal(await page.textContent('#proofTitle'),'Как увидеть радугу?')
   await save('save')
   await page.reload()
   await page.waitForSelector('#copyForm')
   assert.equal(await page.inputValue('[name=title]'),'Как увидеть радугу?')
   if(width===390 && process.env.REVIEW==='1'){
     await save('review')
     await check('critique')
     await page.fill('[name=body]','Пятиклассники исследуют спектр света вместе с учителем. Приходите на занятие!')
     assert.match(await page.textContent('#copyChanges del'),/Гарантируем/)
     assert.match(await page.textContent('#copyChanges ins'),/Пятиклассники/)
     await save('review')
     assert.equal(await page.evaluate(()=>current.campaigns.lab.versions.length),2)
   }
   await click('#desk [data-go=portfolio]')
   await check('portfolio')
   if(width===390 && process.env.REVIEW==='1'){
     await page.locator('#workspace summary').last().tap()
     page.once('dialog',d=>d.accept())
     await click('[data-restore=lab][data-index="1"]')
     assert.match(await page.inputValue('[name=body]'),/Гарантируем/)
   }
   await page.request.delete(url+'/api/state')
   await page.close()
   console.log(width,'OK')
 }
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
