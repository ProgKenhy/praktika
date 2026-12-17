// Called only by overnight.cjs against its local fixture with model stubs.
const assert=require('node:assert/strict')
module.exports=async function checkPlan(browser,port,width){
 const page=await browser.newPage({viewport:{width,height:900},isMobile:width<500})
 const errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 page.setDefaultTimeout(6000)
 const base='http://127.0.0.1:'+port
 await page.goto(base)
 const post=async(path,data)=>{
   const response=await page.request.post(base+'/api/'+path,{data})
   assert.equal(response.status(),200)
   return await response.json()
 }
 let s=await post('start',{name:'Лена',experience:'До года'})
 const send=async text=>{s=await post('reply',{topic:'process',revision:s.revision,text})}
 const visit=async(route,trend)=>{
   await page.goto(base+'/#'+route)
   await page.reload()
   await page.waitForSelector('.skill-line.'+trend)
   assert.equal(await page.locator('.growth button').count(),3)
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
   assert.deepEqual(errors,[])
 }
 for(let i=0;i<2;i++){
   await send('Передайте справку. Запишитесь на прокторинг.')
   await send('Сообщения мало')
 }
 await visit('map','repeat')
 await page.click('.repeat summary')
 await page.evaluate(()=>window.scrollTo(0,0))
 assert.equal(await page.locator('.repeat .proof-point').count(),2)
 if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+'/'+width+'growth.png',fullPage:true})
 await page.locator('.growth button').first().click()
 assert.ok(page.url().endsWith('#process'))
 await send('Передайте справку куратору. Запишитесь на прокторинг.')
 await send('Сообщения мало')
 await visit('map','fixed')
 assert.equal(await page.locator('.growth button').first().getAttribute('data-go'),'course')
 assert.equal(await page.locator('.repeat').count(),0)
 for(const cta of ['Купить билет','Оплатить','Скачать памятку']){
   s=await post('campaign',{action:'review',brief:'move',revision:s.revision,title:'Переезд',body:'План первой недели',cta})
   if(cta==='Оплатить')await visit('skills','repeat')
 }
 await visit('skills','fixed')
 await page.click('.fixed summary')
 await page.evaluate(()=>window.scrollTo(0,0))
 assert.match(await page.textContent('.fixed'),/Скачать памятку/)
 if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+'/'+width+'editing.png',fullPage:true})
 await page.close()
 console.log(width,'development OK')
}
