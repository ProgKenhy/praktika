const $ = id => document.getElementById(id)
const labels = ['Знакомство', 'Диагностика', 'Личный план', 'Обучение', 'Практика', 'Результаты']
const steps = ['intro', 'quiz', 'plan', 'lesson', 'practice', 'result']
const safe = value => String(value).replace(/[&<>"']/g, c => '&#'+c.charCodeAt(0)+';')
const button = text => `<button class="primary">${text}</button>`
const options = (key, items) => items.map((item, i) =>
  `<label class="option"><input type="radio" name="${key}" value="${key==='experience'?safe(item):i}" required>${safe(item)}</label>`).join('')
let current
async function api(path, body, method='POST') {
  const controller = new AbortController()
  const timer = setTimeout(()=>controller.abort(), ['reply','question','coach','campaign'].includes(path)?100000:10000)
  let res, data
  try {
    res = await fetch('/api/'+path, {method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal:controller.signal})
    data = await res.json()
  } catch {
    const message = controller.signal.aborted?'Сервер долго не отвечает.':'Не удалось получить ответ сервера.'
    throw Error(message+' Проверь соединение и попробуй ещё раз.')
  } finally {
    clearTimeout(timer)
  }
  if(!res.ok) throw Object.assign(Error(typeof data.detail==='string'?data.detail:'Проверь введённые данные.'),{status:res.status})
  return data
}
async function sendReply(revision,text,pending,topic) {
  const slow = setTimeout(()=>{
    pending.textContent='Ответ отправлен. Проверка занимает больше времени, чем обычно. Повторно отправлять текст не нужно.'
  },8000)
  try {
    return await api('reply',{revision,text,topic})
  } catch(error) {
    // A disconnected client may have missed a successful write. Read once,
    // never replay the paid request automatically.
    if(error.status && error.status!==409 && error.status<500) throw error
    clearTimeout(slow)
    pending.textContent='Проверяю, сохранился ли ответ…'
    const state = await api('state',undefined,'GET').catch(()=>null)
    if(state?.revision===revision+1) {
      const chat=topic && state.inbox?.find(item=>item.topic===topic)
      const saved = topic ? (chat?.exchange?.first_reply ?? chat?.last?.reply) : state.stage==='review'?state.attempts.at(-1)?.reply:state.task?.exchange?.first_reply
      if(saved===text.trim()) return state
    }
    throw error
  } finally {
    clearTimeout(slow)
  }
}
let busy=false, sending='', waitingFor=''
function syncControls(){
  document.querySelectorAll('button:not([data-go])').forEach(el=>el.disabled=busy)
  if($('copyForm'))for(const el of $('copyForm').querySelectorAll('input,textarea'))el.readOnly=busy&&sending===page
  const field=$('draft')||$('consultText')
  if(field)field.readOnly=busy && sending===page
  const progress=$('coachProgress')
  if(progress)progress.textContent=busy && sending===page?waitingFor:''
  if($('busy'))$('busy').textContent=busy && current?.inbox && !progress?.textContent?
    'Жду ответ. Пока можно читать правила и готовить другие сообщения.':''
}
async function run(action) {
  if(busy)return
  $('error').textContent=''
  busy=true
  syncControls()
  try { await action() }
  catch(e) { $('error').textContent=e.message }
  finally {busy=false; sending='';waitingFor='';syncControls()}
}
const modes = {initial:'Самостоятельно',guided:'С подсказкой',transfer:'Новая ситуация',recheck:'Повторная проверка'}
const grades = {pass:'Верно',revise:'Нужно уточнить',unknown:'Без оценки'}
const statuses = {ok:'Верно',wrong:'Ошибка',missing:'Не хватает детали',unclear:'Не удалось проверить'}
function parentCard(t,text) {
  return `<div class="parent"><div class="avatar">${safe(t.parent[0])}</div><div>
    <strong>${safe(t.parent)}</strong><small>Виртуальный клиент</small>
    <p>${safe(text)}</p></div></div>`
}
function coachingTips(attempt) {
  return evidenceGroups(attempt.feedback).flatMap(g=>g.tips)
    .map(tip=>`<p>${safe(tip)}</p>`).join('')
}
function thread(t) {
  const x=t.exchange
  return `<div class="thread">
    ${parentCard(t,t.question)}
    ${x?`<div class="reply">${safe(x.first_reply)}</div>
      ${parentCard(t,x.text)}
      ${x.generated?'':'<small>Уточнение из учебного сценария</small>'}`:''}
    ${t.objection?`<p class="follow">${safe(t.objection)}</p>`:''}
    ${t.reply?`<div class="reply">${safe(t.reply)}</div>`:''}
  </div>`
}
function practice(s) {
  const t=s.task
  const guided=t.kind==='guided'
  const previous=guided && s.attempts.findLast(a=>a.topic===t.topic && a.grade==='revise')
  const heading=guided?'Уточни свой ответ':t.exchange?'Родитель уточняет':
    ['transfer','recheck'].includes(t.kind)?'Попробуй без подсказки':'Разговор с родителем'
  const label=t.exchange?'Что ответишь на уточнение?':guided?'Сформулируй полный ответ заново':'Твой ответ родителю'
  return `<h1 class="long">${heading}</h1>
   <div class="case-meta">${t.kind==="recheck"?"Повторная проверка":"Ситуация "+t.number+" из "+t.total} · Школьный тариф</div>
   ${t.conversation?`<div class="turns"><strong>Реплика ${t.exchange?2:1} из 2</strong> Разбор после диалога</div>`:''}
   ${thread(t)}
   ${guided?`${t.objection?'':`<p class="follow">${safe(t.follow_up)}</p>`}
     <div class="panel"><strong>Совет наставника</strong>${coachingTips(previous)}
     ${t.objection?'<p>Собери ответ на оба вопроса в одном сообщении.</p>':''}</div>`:''}
   <form id="reply"><label for="message">${label}</label>
    <textarea id="message" name="text" rows="4" required minlength="3" maxlength="1200"
      placeholder="${t.exchange?'Можно уточнить или исправить первый ответ…':'Ответь так, как написал бы в рабочем чате…'}"></textarea>
    <small>Ответ проверит ИИ. Используй только вымышленные данные.</small>
    ${button(t.exchange?'Завершить диалог':'Отправить ответ')}
    <div role="status" id="pending"></div></form>
    ${t.kind==="recheck"?'<form class="leave"><button>Вернуться к итогам без ответа</button></form>':''}`
}
function faqLink(url) {
  return `<div class="source"><a href="${safe(url)}" target="_blank" rel="noopener noreferrer">Открыть FAQ гимназии ↗</a>
    <small>Учебный процесс → Формы организации урока → Контрольная работа. Прокторинг. (Школьный тариф)</small></div>`
}
function referenceCard(card,open=false) {
  return `<details class="reference" ${open?'open':''}><summary>${safe(card.title)}</summary>
    <p>${safe(card.rule)}</p><small>Школьный тариф · версия ${safe(card.version)}</small>
    ${faqLink(card.url)}</details>`
}
function askMentor() {
  return `<details><summary>Спросить наставника</summary><form id="ask">
    <label for="question">Что хочешь уточнить?</label>
    <input id="question" type="text" name="text" placeholder="Например, кому передать справку?" required minlength="3" maxlength="500">
    <small>Текст вопроса получит ИИ. Не вводи личные данные.</small>
    ${button('Задать вопрос')}</form><div id="answer" aria-live="polite"></div></details>`
}
function workshop(s) {
  if(!s.workshop) return ''
  const w=s.workshop
  return `<details class="workshop" ${s.experience==='Впервые в продажах'?'open':''}>
    <summary>Найди ошибку в ответе коллеги</summary>
    <blockquote>«${safe(w.draft)}»</blockquote>
    <fieldset><legend>Что стоит исправить?</legend>
      ${options('workshop',w.choices)}
    </fieldset>
    <div id="explanation" aria-live="polite"><small>Разминка без оценки</small></div>
  </details>`
}
function handbook(s) {
  if(!s.handbook) return ''
  return `<h2>Справочник менеджера</h2>
    <p>Перед разговором с семьёй можно вернуться к правилам или задать вопрос. Оценки сохранятся.</p>
    ${askMentor()}
    ${s.handbook.map(card=>referenceCard(card)).join('')}`
}

function feedback(a) {
  const evidence=evidenceGroups(a.feedback).map(c=>`<div class="claim ${c.status}">
      <div><strong>${safe(c.labels.join(" · "))}</strong><span>${statuses[c.status]}</span></div>
      ${c.quote?`<blockquote>${a.exchange&&c.turn?`<small>Реплика ${c.turn}</small>`:''}«${safe(c.quote)}»</blockquote>`:''}
      ${c.tips.map(tip=>`<p>${safe(tip)}</p>`).join('')}</div>`).join('')
  return `${a.grade==='unknown'?'<p>Недостаточно данных для оценки. Прогресс не изменился. Ответь конкретнее, опираясь на правила гимназии.</p>':evidence}
  <details><summary>На чём основан разбор</summary>
  ${a.sources.map(item=>`<p>${safe(item.rule)}</p>`).join('')}
  ${faqLink(a.sources[0].url)}
  ${a.exchange?`<div class="meta">Уточнение · ${a.exchange.generated?'ИИ в роли родителя':'учебный сценарий'}${a.exchange.generated&&a.exchange.usage?' · '+(a.exchange.usage.ms/1000).toFixed(1)+' с':''}</div>`:''}
  <div class="meta">Разбор${a.usage.format_retry?' · повтор после ошибки формата':''} · правила ${safe(a.sources[0].version)} · ${safe(a.usage.model)} · ${(a.usage.ms/1000).toFixed(1)} с${Number.isInteger(a.usage.tokens)?' · '+a.usage.tokens+' токенов':''}</div>
  </details>`
}
function review(s) {
  const a=s.attempts.at(-1)
  const next=s.next==='result'?'Посмотреть результаты':a.grade==='unknown'?'Ответить ещё раз':
    s.next==='guided'?'Исправить ответ':s.next==='transfer'?'Проверить себя без подсказок':'Следующая ситуация'
  return `<h1 class="long">${grades[a.grade]}</h1>
    <small>Ситуация ${a.number} · ${modes[a.kind]}</small>
    ${a.exchange||a.objection?`<details class="context"><summary>Показать весь разговор</summary>${thread(a)}</details>`:
      `<details class="context"><summary>Вопрос клиента</summary><p>${safe(a.question)}</p></details>
      <div class="reply">${safe(a.reply)}</div>`}
    ${parentCard(a,a.reaction)}
    <h2>Разбор наставника</h2>${feedback(a)}
    ${a.grade==='revise' && ['transfer','recheck'].includes(a.kind)?'<div class="panel">Эта тема остаётся в плане. Её можно повторить отдельно на экране итогов.</div>':''}
    ${s.next==='transfer'&&a.grade!=='unknown'?'<p>Теперь проверим этот навык в новой ситуации. В зачёт идёт самостоятельный ответ.</p>':''}
    <form>${button(next)}</form>`
}
function objectionCard(skill) {
  if(!skill) return '<div class="panel"><strong>Работа с возражением</strong><p>В этом маршруте отдельного диалога с возражением не было.</p></div>'
  const passed=skill.status==='ok'
  const verdict=passed?'Получилось самостоятельно':skill.status==='missing'?'Вопрос остался без ответа':'Стоит повторить'
  return `<div class="role-result ${passed?'panel ok':'target'}">
    <small>Работа с возражением · ${safe(skill.title)}</small>
    <h2>${verdict}</h2>
    <p>Вопрос родителя<br>«${safe(skill.question)}»</p>
    ${skill.quote?`<blockquote><small>Твои слова</small>${safe(skill.quote)}</blockquote>`:''}
    ${passed?'':`<p>${safe(skill.tip)}</p>
      <form><input type="hidden" name="recheck" value="objection">${button('Повторить диалог')}</form>`}
    <small>Самостоятельных диалогов — ${skill.independent}. Здесь учитывается последний. Подсказки и задачи без возражения эту оценку не меняют.</small>
  </div>`
}
function results(s) {
  const mastered=s.skills.filter(x=>x.mastered).length
  const first=s.skills.filter(x=>x.first_pass).length
  const enriched=s.skills.every(x=>Array.isArray(x.focus))
  return `<h1 class="long">${safe(s.name)}, итоги практики</h1>
    <div class="panel"><strong>Знание правил · ${mastered} из ${s.skills.length}</strong>
    <progress max="${s.skills.length}" value="${mastered}"></progress>
    ${enriched?`<div class="trend"><span>С первой попытки <b>${first} из ${s.skills.length}</b></span><span>Сейчас <b>${mastered} из ${s.skills.length}</b></span></div>`:''}
    <small>В зачёт идёт последний самостоятельный ответ по каждой теме.</small></div>
    ${objectionCard(s.objection)}
    ${s.skills.filter(skill=>skill.focus?.length).map(skill=>`<div class="target">
      <small>Следующая тренировка</small><h2>${safe(skill.title)}</h2>
      ${[...new Set(skill.focus)].map(tip=>`<p>${safe(tip)}</p>`).join('')}
      <form><input type="hidden" name="recheck" value="${safe(skill.topic)}">${button('Повторить без подсказок')}</form>
      </div>`).join('')}
    <h2>История по темам</h2>
    ${s.skills.map(skill=>`<details class="skill"><summary>${safe(skill.title)} <span class="${skill.mastered?'mastered':'pending'}">${skill.mastered?'✓ Освоено':'Повторить'}</span></summary>
      ${skill.fixed?.length?`<p class="gain">Теперь получается · ${safe(skill.fixed.join(' · '))}</p>`:''}
      <p>Правила применены верно · ${skill.passed} из ${skill.independent}</p>
      ${s.attempts.filter(x=>x.topic===skill.topic).map((a,i)=>`<details class="attempt">
        <summary>${i+1}. ${a.exchange?(a.kind==='recheck'?'Повтор диалога':'Диалог с возражением'):modes[a.kind]} · ${grades[a.grade]}</summary>
        ${thread(a)}${feedback(a)}</details>`).join('')}
    </details>`).join('')}
    <p>${mastered===s.skills.length?'Все три правила применены без подсказок. Открой любую тему, чтобы посмотреть свои ответы.':'Открой тему, чтобы сравнить ответы и советы наставника.'}</p>
    ${handbook(s)}`
}

function screen(s) {
  switch(s.stage) {
    case 'intro':
      return `<h1>Твоя первая смена</h1>
      <p>Выбери, с чего начать. Между ролями можно переключаться в любой момент.</p>
      <details id="resumePanel"><summary>Уже есть личный код? Продолжить</summary>
        <form id="resume"><label for="accessCode">Личный код</label>
        <input id="accessCode" name="code" type="password" maxlength="100" required autocomplete="off" spellcheck="false">
        <small>Вход завершит предыдущую сессию этого профиля.</small>
        ${button('Войти по коду')}</form></details>
      <form id="start">
      <div class="role-pick">
        <label><input type="radio" name="role" value="inbox" checked><b>Продажи</b><span>Переговоры с семьями и разбор диалога</span></label>
        <label><input type="radio" name="role" value="studio"><b>Маркетинг</b><span>Бриф, макет рекламы и редактура с ИИ</span></label>
      </div>
      <label for="name">Как тебя называть?</label>
      <input id="name" name="name" type="text" maxlength="32" autocomplete="off" required placeholder="Например, Саша">
      <small>Для демо выбери псевдоним. Вопросы и ответы получает внешний ИИ. Используй вымышленные данные.</small>
      <fieldset><legend>Какой у тебя опыт в этой роли?</legend>
      ${options('experience',['Впервые в продажах','До года','Больше года']).replace('>Впервые в продажах','>Начинаю')}</fieldset>
      ${button('Открыть мой день')}</form>`
    case 'quiz':
      return `<h1 class="long">${safe(s.quiz.question)}</h1>
      <p>Вопрос ${s.answers.length+1} из ${s.topics.length} · Школьный тариф</p>
      <form id="quiz">${options('choice',s.quiz.choices)}${button(s.answers.length===2?'Узнать свой план':'Следующий вопрос')}</form>`
    case 'plan':
      return `<h1>${safe(s.name)}, твой план готов</h1>
      <p>${s.plan.length?'Начнём с темы «'+safe(s.topics.find(t=>t.id===s.plan[0]).title)+'». Здесь в диагностике была ошибка. Знакомые уроки пропустим.':'Ты верно ответил на все вопросы. Сразу перейдём к разговору с клиентом.'}</p>
      ${s.practice_order&&s.plan.length?'<p>Практика начнётся с тем, которые вызвали затруднения. Затем проверим остальные навыки в разговоре.</p>':''}
      ${s.topics.map(t=>`<div class="panel"><strong>${safe(t.title)}</strong><br><small>${s.plan.includes(t.id)?'Урок '+(1+s.plan.indexOf(t.id))+' · повторим':'✓ Подтверждено в диагностике'}</small></div>`).join('')}
      <form id="plan">
        ${s.can_converse?`<label class="dialog-choice"><input type="checkbox" name="conversation" checked>
          <span>Диалог с возражением<small>В первой ситуации родитель задаст ещё один вопрос. Наставник разберёт обе реплики вместе.</small></span></label>`:''}
        ${button(s.plan.length?'Перейти к уроку':'Начать практику')}</form>`
    case 'lesson':
      return `<h1>${safe(s.lesson.title)}</h1><small>Урок ${s.index+1} из ${s.plan.length} · Школьный тариф</small>
      <p>${safe(s.lesson.rule)}</p><div class="panel"><strong>Совет наставника</strong><p>${safe(s.lesson.tip)}</p></div>
      ${workshop(s)}
      ${askMentor()}
      ${faqLink(s.lesson.source)}
      <form>${button(s.index+1===s.plan.length?'Начать практику':'Следующий урок')}</form>`
    case 'practice': return practice(s)
    case 'review': return review(s)
    case 'result': return results(s)
  }
}
const tabs={inbox:'Входящие',mentor:'Наставник',course:'Мой план',journal:'История'}
const subjects={process:'Пропуск из-за сборов',product:'Ещё одна попытка',promise:'Запись на пятницу'}
let page='inbox', library, returnTo=''
const drafts=new Map()
function render(s) {
  const started=!current || current.stage==='intro'
  current=s
  const intro=s.stage==='intro'
  document.body.classList.toggle('intro',intro)
  $('restart').hidden=intro
  $('restart').textContent=s.persistent?'Удалить профиль':'Начать заново'
  $('desk').hidden=intro
  $('roles').hidden=intro
  $('user').hidden=intro
  document.body.classList.remove('studio','sales-home','dashboard','overview')
  if(intro) {
    $('desk').replaceChildren()
    $('user').textContent=''
    drafts.clear()
    campaigns.clear()
    returnTo=''
    library=null
    page='inbox'
    $('view').hidden=false
    $('workspace').hidden=true
    $('workspace').replaceChildren()
    $('step').textContent='Знакомство · Онлайн Гимназия №1'
    $('view').innerHTML=screen(s)
    window.scrollTo(0,0)
    return
  }
  if(started) page=location.hash.slice(1) || homeKey(s.role==='marketing')
  $('view').innerHTML=screen(s)
  if($('message')) $('message').value=drafts.get('course')||''
  showPage(page)
}
function liveEntry(){
  const scene=current.coach?.scene
  return `<button class="live-entry" data-go="live">
    <strong>${scene?'Продолжить разговор · '+safe(scene.opening.parent):'Придумать свою ситуацию'}</strong>
    <span>${scene?safe(scene.turns.at(-1)?.parent||scene.opening.text):'Опиши сложный случай. ИИ сыграет родителя, а ты решишь, когда закончить.'}</span>
  </button>`
}
function transcript(scene){
  return parentCard(scene.opening,scene.opening.text)+
    (scene.count>12?'<small>Показаны последние 12 обменов репликами.</small>':'')+
    scene.turns.map(t=>`<div class="reply">${safe(t.manager)}</div>${t.parent?parentCard(scene.opening,t.parent):''}`).join('')
}
function summary(item){
  return `<div class="panel"><strong>Разбор наставника</strong>
    <blockquote>«${safe(item.review.quote)}»</blockquote>
    <p>${safe(item.review.text)}</p><strong>В следующий раз</strong>
    <p>${safe(item.review.focus)}</p></div>${referenceCard(item.source)}
    <details class="context"><summary>Разговор · ${safe(item.opening.parent)}</summary>${transcript(item)}</details>`
}
function live(){
  const space=current.coach||{}
  const scene=space.scene, last=space.archive?.at(-1)
  if(!scene)return `<h1 class="long">${last?'Как прошёл разговор':'Какой разговор потренируем?'}</h1>
    ${shiftPanel(false,true)}
    ${last?summary(last):'<p>Напиши, что вызывает трудности. Можно оставить поле пустым и доверить выбор наставнику.</p>'}
    <form id="createScene">
      <label for="draft">Пожелание к новой ситуации</label>
      <textarea id="draft" rows="3" maxlength="500" placeholder="Например, мама настаивает на пересдаче. Хочу научиться отказывать мягко.">${safe(drafts.get('live')||'')}</textarea>
      <small>Темы курса — пропуск работы, пересдача и запись. Используй вымышленные данные.</small>
      ${button('Создать ситуацию')}
    </form>
    <button class="route" data-go="mentor">Обсудить с наставником →</button>`
  return `<h1 class="long">${safe(scene.opening.parent)} · диалог</h1>
    ${shiftPanel(false,true)}
    <small>${scene.prepared?"Подготовленная ситуация · ":""}Виртуальный клиент. Тренировка без зачёта.</small>
    <div class="thread">${transcript(scene)}</div>
    <form id="liveChat">
      <label for="draft">Ответ семье</label>
      <textarea id="draft" rows="3" maxlength="1200" placeholder="Напиши своими словами…">${safe(drafts.get('live')||'')}</textarea>
      <small>Ты выбираешь, когда закончить. Для разбора отправим и текст в поле. ИИ видит последние 12 обменов.</small>
      ${button('Отправить родителю')}
      <button class="finish" value="finish">Завершить и получить разбор</button>
    </form>
    <button class="route" data-go="mentor">Спросить совета у наставника →</button>
    <button class="back" data-reset="discard">Закрыть без разбора</button>`
}
async function coachAction(action,text=''){
  if(busy)return
  const dest=page, revision=current.revision
  waitingFor=({ask:'Наставник обдумывает ответ…',create:'Подбираю ситуацию для тренировки…',
    say:'Родитель печатает…',finish:'Наставник разбирает разговор…'})[action]||''
  sending=dest
  await run(async()=>{
    const s=await api('coach',{revision,action,text,source:dest==='mentor'?returnTo:''})
    current=s
    drafts.delete(dest)
    if(action==='forget'){
      drafts.delete('live')
      returnTo=''
    }
    if(inCabinet(page)||page===dest || page==='journal'||page==='inbox'){
      showPage(page)
      if(page===dest && (action==='say'||action==='ask')){
        const replies=$('workspace').querySelectorAll('.reply')
        replies[replies.length-1]?.scrollIntoView()
      }
    }
  })
}

function inbox(){
  return `<h1>Привет, ${safe(current.name)}!</h1>
    <p>Кому ответим? Можешь переключаться между семьями или спросить совета у наставника.</p>
    ${liveEntry()}
    ${current.inbox.map(t=>`<button class="mail ${t.topic}" data-go="${t.topic}">
      <span class="avatar">${safe(t.parent[0])}</span>
      <span><strong>${safe(t.parent)}</strong><small>${drafts.get(t.topic)?'Черновик':t.exchange?'Ждёт уточнения':t.last?'Есть разбор':'Новое'}</small>
      <b>${subjects[t.topic]}</b><span>${safe(t.exchange?.text||t.question)}</span></span></button>`).join('')}
    <button class="route" data-go="course">${current.answers.length?'Продолжить свой план':'Подобрать уроки за три вопроса'} →</button>`
}
function family(t){
  const last=t.last
  return `<button data-go="inbox" class="back">← Все обращения</button>
    <h1 class="long">${subjects[t.topic]}</h1>
    ${shiftPanel(false,true)}
    ${last&&!t.exchange?`<details open class="context"><summary>Последний разговор · ${grades[last.grade]}</summary>
      ${thread(last)}${parentCard(last,last.reaction)}<h2>Разбор наставника</h2>${feedback(last)}</details>`:''}
    ${last&&!t.exchange?'<h2>Попробовать ещё раз</h2>':''}
    ${thread(t)}
    <form id="chat"><label for="draft">${t.exchange?'Ответь на уточнение':'Что напишешь семье?'}</label>
    <textarea id="draft" rows="3" minlength="3" maxlength="1200" required placeholder="Напиши своими словами…">${safe(drafts.get(t.topic)||'')}</textarea>
    <small>Две реплики и разбор без зачёта. Используй вымышленные данные.</small>
    ${button(t.exchange?'Получить разбор':'Отправить родителю')}
    <div role="status" id="waiting"></div></form>
    <button class="route" data-go="mentor">Обсудить с наставником →</button>`
}
function journal(){
  const chats=current.inbox.filter(t=>t.last)
  return `<h1 class="long">История работы</h1>
    ${current.coach?.scene?liveEntry():''}
    ${current.coach?.archive?.length?'<h2>Свободные тренировки</h2>'+current.coach.archive.slice().reverse().map(item=>`<details><summary>${safe(item.opening.parent)} · ${safe(item.review.focus)}</summary>${summary(item)}</details>`).join(''):''}
    <h2>Разговоры с семьями</h2>
    ${chats.length?chats.map(t=>`<button class="route" data-go="${t.topic}">${safe(t.parent)} · ${grades[t.last.grade]} →</button>
      ${t.exchange?`<details><summary>Предыдущий разбор</summary>${thread(t.last)}${feedback(t.last)}</details>`:''}`).join(''):'<p>Здесь появится последний разбор по каждой семье.</p>'}
    <h2>Личный план</h2>
    ${current.attempts.map(a=>`<details><summary>${subjects[a.topic]} · ${modes[a.kind]} · ${grades[a.grade]}</summary>${thread(a)}${feedback(a)}</details>`).join('')||'<p>Свободные разговоры не влияют на зачёт. В плане можно проверить себя самостоятельно.</p>'}
    <button class="route" data-go="course">Открыть план →</button>`
}
function mentor(){
  const space=current.coach||{}, messages=space.messages||[]
  const source=current.inbox.find(t=>t.topic===returnTo)
  const focus=source?.last && !source.exchange ? coachingTips(source.last) : ''
  const exchanges=messages.map(m=>`<div class="reply">${safe(m.user)}</div><div class="panel advice">${safe(m.text)}</div>`+m.sources.map(card=>referenceCard(card)).join(''))
  return `<h1 class="long">Что обсудим?</h1>
    ${messages.length?'':'<p>Расскажи, где обычно теряешься в разговоре с семьёй. Можем вместе подобрать слова или разыграть ситуацию.</p>'}
    ${space.archive?.length?`<small>После последнего разбора · ${safe(space.archive.at(-1).review.focus)}</small>`:''}
    ${returnTo?`<button class="back" data-go="${returnTo}">← Вернуться к разговору · ${returnTo==="live"?"Свободная тренировка":subjects[returnTo]}</button>`:''}
    ${source?`<div class="panel"><strong>${safe(source.parent)} · ${subjects[source.topic]}</strong>
      <p>${safe(source.exchange?.text||source.question)}</p>
      ${focus}
      <button class="route" type="button" data-rule="${source.topic}">Показать правило для этого разговора ↓</button></div>`:''}
    ${exchanges.length>2?`<details><summary>Предыдущие сообщения</summary>${exchanges.slice(0,-2).join('')}</details>`:''}
    ${exchanges.slice(-2).join('')}
    <form id="consult"><label for="consultText">Вопрос наставнику</label>
      <textarea id="consultText" rows="2" required minlength="3" maxlength="500" placeholder="Кому передать справку со сборов?">${safe(drafts.get('mentor')||'')}</textarea>
      <small>ИИ видит последние 4 обмена, опыт и учебные трудности. Используй вымышленные данные.</small>
      ${button('Спросить')}</form>
    ${liveEntry()}
    <details><summary>Что помнит наставник</summary>
      <p>Доступны 12 последних обменов, текущий разговор и 5 разборов. ${current.persistent?'Наставник учитывает до трёх последних решений в продажах. Очистка оставит историю решений.':''} Учебный прогресс хранится отдельно.</p>
      <button data-reset="forget" class="back">Очистить память свободного режима</button>
    </details>
    <h2>Правила гимназии</h2><div id="library"></div>`
}
function showPage(key){
  const t=current.inbox.find(x=>x.topic===key)
  if(key==='mentor' && page!=='mentor')returnTo=(page==='live'||Object.hasOwn(subjects,page))?page:current.coach?.scene?'live':''
  if(!inCabinet(key)&&!isStudio(key)&&!t&&key!=='live'&&!Object.hasOwn(tabs,key))key=homeKey(current.role==='marketing')
  const marketing=isStudio(key)||isCreative(key)
  page=key
  document.body.classList.toggle('dashboard',inCabinet(page))
  document.body.classList.toggle('overview',page===homeKey(marketing))
  $('user').dataset.go=accountKey(marketing)
  $('user').textContent=current.name[0].toUpperCase()
  document.body.classList.toggle('studio',marketing)
  document.body.classList.toggle('sales-home',page==='inbox')
  for(const el of $('roles').children)el.setAttribute('aria-pressed',String((el.dataset.go==='studio')===marketing))
  history.replaceState(null,'','#'+page)
  const course=page==='course'
  $('view').hidden=!course
  $('workspace').hidden=course
  $('error').textContent=''
  const active=inCabinet(page)?page:marketing?(studioTabs[page]?page:'studio'):((t||page==='live')?'inbox':page)
  $('desk').innerHTML=sidebar(marketing,active)
  $('step').textContent=inCabinet(page)?(marketing?'Маркетолог':'Менеджер по продажам'):marketing?'Маркетинг · Учебные данные':course?'Мой план · '+(current.stage==='review'?'Разбор':labels[steps.indexOf(current.stage)]):
    page==='live'?'Свободная тренировка':t?'Тренировка · Без зачёта':tabs[page]+' · Школьный тариф'
  $('workspace').innerHTML=inCabinet(page)?cabinet(marketing):marketing?studioPage(page):course?'':page==='live'?live():t?family(t):page==='inbox'?inbox():page==='mentor'?mentor():journal()
  if($('copyForm')){
    preview($('copyForm'))
    if($('editAgain'))$('editAgain').onclick=()=>$('copyForm').elements.body.focus()
  }
  if(page==='mentor'||page==='live'){
    const form=$('workspace').querySelector('form')
    form.insertAdjacentHTML('beforeend','<small id="coachProgress" role="status"></small>')
  }
  syncControls()
  if(page==='mentor') loadLibrary()
  if(page==='home'||page==='creative')refreshDay()
  window.scrollTo(0,0)
}
async function loadLibrary(){
  const target=$('library')
  try {
    library ||= await api('library',undefined,'GET')
    target.innerHTML=library.map(card=>referenceCard(card)).join('')
    const link=$('workspace').querySelector('[data-rule]')
    if(link && target.isConnected)link.onclick=()=>{
      const card=target.children[library.findIndex(c=>c.id===link.dataset.rule)]
      if(card){card.open=true;card.scrollIntoView({block:'center'})}
    }
  } catch(e) { target.textContent=e.message }
}
function navigate(e){
  const memory=e.target.closest('[data-memory]')?.dataset.memory
  if(memory)return memoryAction(memory)
  const option=e.target.closest('[data-choice]')?.dataset.choice
  if(option)return chooseShift(option)
  const swap=e.target.closest('[data-swap]')
  if(swap){
    const role=isCreative(page)?'marketing':'sales'
    const index=[...$('workspace').querySelectorAll('.swap')].indexOf(swap)
    run(async()=>{
      current=await api('swap',{role,task:swap.dataset.swap,date:current.day.date,revision:current.revision})
      if(inCabinet(page)){
        const y=window.scrollY
        showPage(page)
        window.scrollTo(0,y)
        $('workspace').querySelectorAll('.swap')[index]?.focus({preventScroll:true})
      }
    })
    return
  }
  const restore=e.target.closest('[data-restore]')
  if(restore){
    const key=restore.dataset.restore, work=current.campaigns[key]
    if((campaigns.has(key)||work.draft) && !confirm('Открыть копию этой версии в редакторе? Текущий черновик в этой вкладке будет заменён.'))return
    campaigns.set(key,{...work.versions.at(-1-Number(restore.dataset.index)).draft})
    history.pushState(null,'','#'+key)
    showPage(key)
    return
  }
  const reset=e.target.closest('[data-reset]')?.dataset.reset
  if(reset){
    if(confirm(reset==='discard'?'Удалить незавершённый разговор?':'Удалить переписку наставника, свободную тренировку и её разборы? Личный план останется.'))coachAction(reset)
    return
  }
  let dest=e.target.closest('[data-go]')?.dataset.go
  if(dest && e.currentTarget===$('roles') && inCabinet(page)){
    const map=page==='map'||page==='skills'
    dest=map?mapKey(dest==='studio'):homeKey(dest==='studio')
  }
  if(!dest) return
  history.pushState(null,'','#'+dest)
  showPage(dest)
}
if($('desk')){
  $('user').onclick=$('roles').onclick=$('desk').onclick=$('workspace').onclick=navigate
  window.onpopstate=()=>{if(current?.inbox)showPage(location.hash.slice(1))}
  $('workspace').onfocusin=watchPause
  $('workspace').oninput=e=>{
    watchPause()
    if(e.target.form?.id==='copyForm')editCampaign(e.target.form)
    else if(e.target.matches('textarea'))drafts.set(page,e.target.value)
  }
  $('view').oninput=e=>{if(e.target.id==='message')drafts.set('course',e.target.value)}
  $('workspace').onsubmit=e=>{
    e.preventDefault()
    if(e.target.id==='settings'){
      const payload=Object.fromEntries(new FormData(e.target))
      run(async()=>{
        current=await api('profile',{...payload,revision:current.revision})
        showPage(homeKey(current.role==='marketing'))
      })
      return
    }
    if(e.target.id==='copyForm'){
      if(!busy)submitCampaign(e.target,e.submitter?.value||'save')
      return
    }
    const dest=page, field=e.target.querySelector('textarea'), text=field.value
    if(field.readOnly || busy)return
    if(dest==='mentor')return coachAction('ask',text)
    if(dest==='live')return coachAction(e.target.id==='createScene'?'create':e.submitter?.value==='finish'?'finish':'say',text)
    sending=dest
    field.readOnly=true
    run(async()=>{
      try{
        $('waiting').textContent='Отправляю…'
        const s=await sendReply(current.revision,text,$('waiting'),dest)
        drafts.delete(dest)
        current=s
        if(inCabinet(page)||[dest,'journal','inbox'].includes(page))showPage(page)
      }finally{
        field.readOnly=false
        if($('waiting'))$('waiting').textContent=''
      }
    })
  }
}
$('view').onchange = e => {
  if(e.target.name==='role'){
    const marketing=e.target.value==='studio'
    $('start').querySelector('[name=experience]').value=marketing?'Впервые в маркетинге':'Впервые в продажах'
  }
  if(e.target.name!=='workshop') return
  const w=current.workshop
  const correct=Number(e.target.value)===w.correct
  $('explanation').innerHTML=`<strong>${correct?'Верно':'Давай разберём'}</strong>
    <p>${safe(w.explanation)}</p><small>Пример ответа родителю</small><p>${safe(w.example)}</p>`
}
$('view').onsubmit = e => {
  e.preventDefault()
  if(busy)return
  const form=e.target
  const payload=Object.fromEntries(new FormData(form))
  if(form.id==='reply') {
    const field=$('message')
    if(field.readOnly) return
    const pending=$('pending')
    field.readOnly=true
    pending.textContent=current.task.conversation&&!current.task.exchange?
      current.task.parent+' печатает…':'Наставник сверяет твой ответ с правилами гимназии…'
    run(async()=>{
      try {
        const s=await sendReply(current.revision,payload.text,pending)
        drafts.delete("course")
        render(s)
      } finally {
        field.readOnly=false
        pending.textContent=''
      }
    })
    return
  }
  if(form.id==='ask') {
    const target=$('answer')
    target.textContent='Ищу в материалах гимназии…'
    run(async()=>{
      try {
        const a=await api('question',{revision:current.revision,text:payload.text})
        target.innerHTML=`<div class="panel">${safe(a.text)}</div>`+a.sources.map(card=>referenceCard(card,true)).join('')
      } catch(e) { target.textContent=''; throw e }
    })
    return
  }
  if(form.id==='plan') payload.conversation=payload.conversation==='on'
  if(form.id==='quiz') payload.choice=Number(payload.choice)
  run(async()=>{
    if(form.id==='resume'){
      const resumed=await api('resume',{code:payload.code.trim()})
      form.reset()
      history.replaceState(null,'','#'+homeKey(resumed.role==='marketing'))
      render(resumed)
    }else if(form.id==='start'){
      const {role,...profile}=payload
      const started=await api('start',{...profile,role:role==='studio'?'marketing':'sales'})
      history.replaceState(null,'','#'+homeKey(role==='studio'))
      render(started)
    }else render(await api('next',{...payload,revision:current.revision}))
  })
}
$('restart').onclick=()=> {
  if(confirm(current.persistent?'Удалить профиль, личный код, переписку и прогресс обеих ролей навсегда?':'Удалить прогресс в этом браузере и начать сначала?')) run(async()=>{
    const s=await api('state?revision='+current.revision,undefined,'DELETE')
    history.replaceState(null,'',location.pathname)
    render(s)
  })
}
run(async()=>render(await api('state',undefined,'GET')))
