// Starts a private loopback fixture. The app itself has no date override endpoint.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const {spawn}=require('node:child_process')
const path=require('node:path')
const tmp=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'praktika-day-'))
const date=day=>fs.writeFileSync(path.join(tmp,'date'), '2026-12-'+day)
date(17)
const server=spawn('.venv/bin/python',['-u','-c',`
from datetime import date
from pathlib import Path
import socket, sys, uvicorn
from backend import workday, practice, coach
from tests.test_practice import response
raw, stats = response()
raw["checks"]["objection"] = {"status":"ok","quote":"Сообщения мало"}
raw["change"] = {"promise":"","retraction":""}
practice.parent_turn=lambda *a: {"text":"А сообщения хватит?","generated":False,"usage":None}
from backend import marketing
def evaluate(prompt,data,**kw):
    if "куратору" in data["first_reply"]:
        return raw,stats
    checks={**raw["checks"],"recipient":{"status":"missing","quote":""},"document":{"status":"ok","quote":"Передайте справку"}}
    return {**raw,"checks":checks},stats
practice.complete=evaluate
def assess(prompt,data,**kw):
    cta=data["draft"]["cta"]
    checks={"cta":{"quote":cta,"status":"ok" if cta=="Скачать памятку" else "revise"}}
    return dict(quote=cta,strength="Есть кнопка",rewrite="Скачать памятку",advice="Проверь действие",checks=checks),{}
marketing.complete=assess
coach.complete=lambda prompt,*a,**kw: ({
    coach.CREATE:dict(parent="Полина",topic="product",text="Можно переписать контрольную ради пятёрки?"),
    coach.REVIEW:dict(text="Ты объяснил правило.",quote="Попытка одна",focus="Признать эмоции родителя")
}[prompt],{})
from backend.app import app
workday.today=lambda:date.fromisoformat(Path(sys.argv[1]).read_text())
sock=socket.socket()
sock.bind(('127.0.0.1',0))
print(sock.getsockname()[1])
uvicorn.Server(uvicorn.Config(app,log_level="warning")).run(sockets=[sock])
`,path.join(tmp,'date')],{env:{...process.env,PRAKTIKA_DB:path.join(tmp,'test.sqlite')},stdio:['ignore','pipe','inherit']})
;(async()=>{
 let browser
 try{
  const port=await new Promise((ok,fail)=>{
    server.once('error',fail)
    server.once('exit',()=>fail(Error('fixture exited')))
    server.stdout.once('data',data=>ok(Number(data.toString().trim())))
  })
  browser=await chromium.launch({executablePath:process.env.CHROME||'/opt/google/chrome/chrome'})
  for(const width of [320,390,1440])await require('./development.cjs')(browser,port,width)
  for(const width of [390,1440]){
   date(17)
   const page=await browser.newPage({viewport:{width,height:900},isMobile:width<500})
   const errors=[]
   page.on('pageerror',e=>errors.push(e.message))
   page.setDefaultTimeout(6000)
   await page.clock.install({time:new Date('2026-12-17T10:00:00Z')})
   await page.goto('http://127.0.0.1:'+port)
   await page.fill('#name','Лена')
   await page.locator('[name=experience]').first().check()
   await page.click('#start button')
   await page.click('[data-choice=process]')
   await page.fill('#draft','Передайте справку куратору. Запишитесь на прокторинг.')
   await page.click('#chat button')
   await page.waitForFunction(()=>!busy&&current.inbox[0].exchange)
   await page.fill('#draft','Сообщения мало')
   await page.click('#chat button')
   await page.click('[data-choice=rehearse]')
   await page.click('#createScene button')
   await page.fill('#liveChat textarea','Попытка одна. Повторить ради повышения оценки нельзя.')
   await page.click('#liveChat .finish')
   await page.waitForFunction(()=>!busy&&current.day.stories.sales.phase==='closed')
   assert.match(await page.textContent('.next-shift'),/Репетиция завершена/)
   await page.click('#desk [data-go=home]')
   await page.click('#roles [data-go=studio]')
   await page.locator('[data-choice]').first().click()
   await page.fill('[name=title]','Приглашение')
   await page.fill('[name=body]','Встречаемся вместе')
   await page.fill('[name=cta]','Подробнее')
   await page.click('[value=save]')
   await page.click('[data-choice=headline]')
   await page.waitForFunction(()=>!busy&&current.day.stories.marketing.phase==='headline')
   const dest=page.url()
   await page.fill('[name=title]','Что важно узнать заранее?')
   await page.click('[value=save]')
   await page.waitForFunction(()=>!busy&&current.day.stories.marketing.phase==='closed')
   assert.match(await page.textContent('.next-shift'),/Заголовок изменён/)
   await page.click('#desk [data-go=creative]')
   date(18)
   await page.clock.setSystemTime(new Date('2026-12-17T22:01:00Z'))
   await page.clock.fastForward(61000)
   await page.waitForSelector('.from-day')
   await page.reload()
   await page.waitForSelector('.from-day')
   assert.match(await page.textContent('.todo'),/17\.12/)
   assert.match(await page.textContent('.nudge'),/Заголовок изменён/)
   assert.equal(await page.locator('.todo.complete').count(),0)
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
   if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+'/'+width+'tomorrow.png',fullPage:true})
   await page.click('.nudge button')
   assert.equal(page.url(),dest)
   assert.equal(await page.inputValue('[name=title]'),'Что важно узнать заранее?')
   await page.click('#desk [data-go=creative]')
   await page.click('#roles [data-go=inbox]')
   assert.match(await page.textContent('.nudge'),/Репетиция завершена/)
   await page.click('.nudge button')
   assert.ok(page.url().endsWith('#promise'))
   assert.deepEqual(errors,[])
   await page.close()
   console.log(width,'overnight OK')
  }
 }finally{
  server.kill()
  if(browser)await browser.close()
  fs.rmSync(tmp,{recursive:true,force:true})
 }
})().catch(err=>{console.error(err);process.exitCode=1})
