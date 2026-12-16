const test = require('node:test')
const assert = require('node:assert/strict')
const {readFileSync} = require('node:fs')
const vm = require('node:vm')

// Drive the actual form handler with a minimal DOM and a controlled clock.
function formTest(responses) {
  const calls = [], timers = new Map(), button = {}
  const fields = {view:{}, restart:{}, message:{value:'Мой ответ'}, pending:{}, error:{}}
  const actions = []
  const ctx = vm.createContext({
    AbortController, document:{getElementById:id=>fields[id],querySelectorAll:()=>[button]},
    FormData:class {constructor(){return [['text',fields.message.value]]}},
    setTimeout(fn,ms){timers.set(fn,ms);return fn},clearTimeout(fn){timers.delete(fn)},
    async fetch(url,options){
      calls.push(url)
      const next = responses.shift()
      if(typeof next==='function')return next(options)
      if(next instanceof Error)throw next
      return {ok:!next.status,status:next.status||200,json:async()=>next}
    }
  })
  const code = readFileSync(require.resolve('../frontend/app.js'),'utf8')
  vm.runInContext(code.slice(0,code.lastIndexOf('run(async()=>render(await api(')),ctx)
  ctx.capture = state=>actions.push(state)
  vm.runInContext('current={revision:4,task:{}}; render=capture',ctx)
  const submit=()=>fields.view.onsubmit({preventDefault(){},target:{id:'reply'}})
  const tick=ms=>{for(const [fn,time] of timers)if(time===ms)fn()}
  return {calls,submit,tick,fields,actions,timers,button}
}
const settle=()=>new Promise(resolve=>setImmediate(resolve))

test('slow reply, disconnect and late success use one paid POST',async()=>{
  const state={revision:5,stage:'review',attempts:[{reply:'Мой ответ'}]}
  const t=formTest([({signal})=>new Promise((_,reject)=>signal.addEventListener('abort',()=>reject(Error()))),state])
  t.submit()
  t.submit()
  t.tick(8000)
  assert.match(t.fields.pending.textContent,/больше времени/)
  assert.equal(t.button.disabled,true)
  t.tick(100000)
  await settle()
  assert.deepEqual(t.calls,['/api/reply','/api/state'])
  assert.deepEqual(t.actions,[state])
  assert.equal(t.timers.size,0)
  assert.equal(t.button.disabled,false)
})

test('503 and inconsistent state keep the draft editable for manual retry',async()=>{
  const t=formTest([{status:503,detail:'Нет ответа'}, {revision:5,stage:'review',attempts:[{reply:'Другая вкладка'}]}, {stage:'review'}])
  t.submit()
  await settle()
  assert.equal(t.actions.length,0)
  assert.equal(t.fields.message.value,'Мой ответ')
  assert.equal(t.fields.message.readOnly,false)
  assert.equal(t.fields.error.textContent,'Нет ответа')
  t.submit()
  await settle()
  assert.equal(t.actions.length,1)
  assert.equal(t.timers.size,0)
})

test('recover first turn after connection loss without requesting another question',async()=>{
  const state={revision:5,stage:'practice',task:{exchange:{first_reply:'Мой ответ'}}}
  const t=formTest([Error('offline'),state])
  t.submit()
  await settle()
  assert.deepEqual(t.actions,[state])
  assert.equal(t.fields.pending.textContent,'')
})
