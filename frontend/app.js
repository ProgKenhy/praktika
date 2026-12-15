const $ = id => document.getElementById(id)
const labels = ['Знакомство', 'Диагностика', 'Личный план', 'Обучение', 'Практика', 'Результаты']
const steps = ['intro', 'quiz', 'plan', 'lesson', 'practice', 'result']
const safe = value => String(value).replace(/[&<>"']/g, c => '&#'+c.charCodeAt(0)+';')
const button = text => `<button class="primary">${text}</button>`
const options = (key, items) => items.map((item, i) =>
  `<label class="option"><input type="radio" name="${key}" value="${key==='choice'?i:safe(item)}" required>${safe(item)}</label>`).join('')
let current
async function api(path, body, method='POST') {
  const res = await fetch('/api/'+path, {method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  const data = await res.json()
  if(!res.ok) throw Error(typeof data.detail==='string'?data.detail:'Проверь введённые данные.')
  return data
}
async function run(action) {
  $('error').textContent=''
  const controls = document.querySelectorAll('button')
  controls.forEach(el => el.disabled=true)
  try { await action() }
  catch(e) { $('error').textContent=e.message }
  finally {controls.forEach(el => el.disabled=false)}
}
function screen(s) {
  switch(s.stage) {
    case 'intro':
      return `<h1>Давай знакомиться!</h1>
      <p>Я твой наставник в Онлайн Гимназии №1. Помогу разобраться в правилах школы и подготовлю к первому разговору с родителями.</p>
      <form id="start"><label for="name">Как тебя называть?</label>
      <input id="name" name="name" type="text" maxlength="32" autocomplete="off" required placeholder="Имя или псевдоним">
      <fieldset><legend>Как давно ты работаешь в продажах?</legend>
      ${options('experience',['Впервые в продажах','До года','Больше года'])}</fieldset>
      ${button('Начать диагностику')}</form>`
    case 'quiz':
      return `<h1 class="long">${safe(s.quiz.question)}</h1>
      <p>Вопрос ${s.answers.length+1} из ${s.topics.length} · Школьный тариф</p>
      <form id="quiz">${options('choice',s.quiz.choices)}${button(s.answers.length===2?'Узнать свой план':'Следующий вопрос')}</form>`
    case 'plan':
      return `<h1>${safe(s.name)}, твой план готов</h1>
      <p>${s.plan.length?'Начнём с темы «'+safe(s.topics.find(t=>t.id===s.plan[0]).title)+'». Здесь в диагностике была ошибка. Знакомые темы пропустим.':'Ты верно ответил на все вопросы. Сразу перейдём к разговору с клиентом.'}</p>
      ${s.topics.map(t=>`<div class="panel"><strong>${safe(t.title)}</strong><br><small>${s.plan.includes(t.id)?'Урок '+(1+s.plan.indexOf(t.id))+' · повторим':'✓ Подтверждено в диагностике'}</small></div>`).join('')}
      <form>${button(s.plan.length?'Перейти к уроку':'Начать практику')}</form>`
    case 'lesson':
      return `<h1>${safe(s.lesson.title)}</h1><small>Урок ${s.index+1} из ${s.plan.length} · Школьный тариф</small>
      <p>${safe(s.lesson.rule)}</p><div class="panel"><strong>Совет наставника</strong><p>${safe(s.lesson.tip)}</p></div>
      <a href="${safe(s.lesson.source)}" target="_blank" rel="noopener noreferrer">FAQ гимназии · Контрольные работы ↗</a>
      <details><summary>Спросить наставника</summary><form id="ask">
      <label for="question">Что хочешь уточнить?</label>
      <input id="question" type="text" name="text" placeholder="Например, кому передать справку?" required minlength="3" maxlength="500">
      <small>Текст вопроса получит ИИ. Не вводи личные данные.</small>
      ${button('Задать вопрос')}</form><div id="answer" aria-live="polite"></div></details>
      <form>${button(s.index+1===s.plan.length?'Начать практику':'Следующий урок')}</form>`
    case 'practice':
      return `<h1>Первый разговор</h1><div class="panel"><strong>Родитель ученика</strong><p>${safe(s.task)}</p></div><p>Подготовь ответ своими словами. Проверка ответа пока в разработке.</p>`
  }
}
function render(s) {
  current=s
  const i=steps.indexOf(s.stage)
  document.body.classList.toggle('intro',!i)
  $('restart').hidden=!i
  $('track').innerHTML=labels.map((v,j)=>`<li class="${i===j?'current':i>j?'done':''}"><b>${i>j?'✓':j+1}</b><span>${v}</span></li>`).join('')
  $('step').textContent='Шаг 0'+(i+1)+' / 06   ·   '+labels[i]
  $('view').innerHTML=screen(s)
  window.scrollTo(0,0)
}
$('view').onsubmit = e => {
  e.preventDefault()
  const form=e.target
  const payload=Object.fromEntries(new FormData(form))
  if(form.id==='ask') {
    const target=$('answer')
    target.textContent='Ищу в материалах гимназии…'
    run(async()=>{
      try {
        const a=await api('question',{revision:current.revision,text:payload.text})
        target.innerHTML=`<div class="panel">${safe(a.text)}</div>`+a.sources.map(s=>`<details open><summary>${safe(s.title)}</summary><p>${safe(s.rule)}</p><a target="_blank" rel="noopener noreferrer" href="${safe(s.url)}">Открыть FAQ ↗</a></details>`).join('')
      } catch(e) { target.textContent=''; throw e }
    })
    return
  }
  if(form.id==='quiz') payload.choice=Number(payload.choice)
  run(async()=>render(await (form.id==='start'?api('start',payload):api('next',{...payload,revision:current.revision}))))
}
$('restart').onclick=()=> {
  if(confirm('Удалить прогресс в этом браузере и начать сначала?')) run(async()=>render(await api('state',undefined,'DELETE')))
}
run(async()=>render(await api('state',undefined,'GET')))
