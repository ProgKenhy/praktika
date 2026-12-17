const test = require('node:test')
const assert = require('node:assert/strict')
const {readFileSync} = require('node:fs')
const vm = require('node:vm')
const source=readFileSync(require.resolve('../frontend/dashboard.js'),'utf8')

function desk(){
  const current={
    name:'Лена',stage:'quiz',answers:[],plan:[],experience:'До года',
    inbox:[{topic:'process',parent:'Анна',question:'Как записаться?'}],
    day:{skills:[{topic:'process',title:'Пропуск',mastered:false,independent:0,focus:[]}],
      sales:['process','live'],marketing:['draft-lab'],done:[],date:'2026-12-16'},
    briefs:{lab:{title:'Клуб',lesson:'Уточни пользу',channel:'Пост'}},
    campaigns:{},revision:3
  }
  const ctx=vm.createContext({current,drafts:new Map(),campaigns:new Map(),
    subjects:{process:'Пропуск'},document:{addEventListener(){}},setInterval(){}})
  vm.runInContext(source,ctx)
  return ctx
}

test('unfinished dialogue, actual mistake and grade have distinct states',()=>{
  const d=desk(), topic=d.current.inbox[0], skill=d.current.day.skills[0]
  topic.exchange={text:'А тренер может подтвердить?'}
  const tasks=d.dailyTasks(false)
  assert.equal(d.recommend(false,tasks)[2],'Анна · А тренер может подтвердить?')
  delete topic.exchange
  topic.last={grade:'revise',feedback:[{status:'missing',tip:'Назови куратора'}]}
  assert.equal(d.recommend(false,tasks)[2],'Назови куратора')
  assert.equal(d.pathNodes(false)[0].done,false)
  skill.mastered=true
  skill.independent=1
  assert.equal(d.pathNodes(false)[0].done,true)
  assert.notEqual(d.recommend(false,tasks)[2],'Назови куратора')
})

test('incomplete drafts and edited versions are not additional reviews',()=>{
  const d=desk(),tasks=d.dailyTasks(true)
  const draft={title:'Клуб',body:'',cta:''}
  const work=d.current.campaigns.lab={draft,versions:[]}
  assert.equal(d.pathNodes(true)[0].milestones[0][1],false)
  Object.assign(draft,{body:'Приходите!',cta:'Войти'})
  work.versions.push({draft:{...draft},review:{advice:'Добавь тему занятия'}})
  assert.equal(d.recommend(true,tasks)[2],'Добавь тему занятия')
  draft.body='Изучаем свет'
  assert.equal(d.recommend(true,tasks)[1],'Продолжи макет')
  assert.equal(d.pathNodes(true)[0].milestones[2][1],false)
})

test('completed work stays separate by role and a full day points to the map',()=>{
  const d=desk()
  d.current.day.done=['process','live']
  assert.equal(d.recommend(false,d.dailyTasks(false))[0],'map')
  assert.equal(d.dailyTasks(true)[0].done,false)
})

test('chosen assignment has priority over an older draft',()=>{
  const d=desk()
  d.current.briefs.move={title:'Переезд'}
  d.campaigns.set('lab',{title:'Клуб'})
  d.current.day.stories={marketing:{target:'move',log:[{text:'Добавь пользу'}]}}
  assert.deepEqual([...d.recommend(true,[])],['move','Переезд','Добавь пользу'])
})

test('follow-up respects swap, completion and chosen rehearsal',()=>{
  const d=desk()
  d.current.day.carry={sales:{task:'process',why:'Передано коллеге'}}
  const tasks=d.dailyTasks(false)
  assert.equal(d.recommend(false,tasks)[2],'Передано коллеге')
  assert.notEqual(d.recommend(false,tasks.slice(1))[2],'Передано коллеге')
  tasks[0].done=true
  assert.notEqual(d.recommend(false,tasks)[2],'Передано коллеге')
  d.current.day.stories={sales:{target:'live',log:[{text:'Подготовься'}]}}
  assert.equal(d.recommend(false,tasks)[0],'live')
})

test('repeat leads to practice and a correction leads to independent confirmation',()=>{
  const d=desk()
  const row={target:'process',label:'Получатель',trend:'repeat',tip:'Назови куратора'}
  d.current.development={sales:[row],marketing:[]}
  d.current.day.skills[0].focus=['Старое замечание']
  assert.equal(d.growthSteps(false)[0].dest,'process')
  assert.equal(d.recommend(false,[])[2],row.tip)
  row.trend='fixed'
  assert.equal(d.growthSteps(false)[0].dest,'course')
  assert.equal(d.recommend(false,[])[0],'course')
  assert.notEqual(d.recommend(false,[])[2],'Старое замечание')
  assert.equal(d.priorities(false).length,0)
})
