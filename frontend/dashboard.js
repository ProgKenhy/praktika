const icons={
  home:'M3 10L12 3l9 7v11h-7v-7h-4v7H3z',
  route:'M4 20V4l5 2 6-2 5 2v15l-5-2-6 2zM9 6v15m6-17v15',
  mail:'M3 5h18v14H3zM3 6l9 7 9-7',
  chat:'M3 4h18v13H9l-6 4zM8 9h8m-8 4h5',
  plan:'M5 4h14v17H5zM9 3h6v4H9zm0 9h6m-6 4h4',
  time:'M4 6a9 9 0 1 1-1 10M3 3v5h5m4-1v6l4 2',
  next:'M4 12h16m-7-7 7 7-7 7',
  swap:'M4 8h16l-4-4M20 16H4l4 4',
  done:'M4 12l5 5L20 6',
  star:'M12 2l2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z',
  edit:'M3 21l5-1L21 7l-4-4L4 16zM13 7l4 4',
  grid:'M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z'
}
function icon(name){
  return `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.8" aria-hidden="true"><path d="${icons[name]}"/></svg>`
}
const homeKey=m=>m?'creative':'home'
const mapKey=m=>m?'skills':'map'
const accountKey=m=>m?'author':'account'
const inCabinet=key=>['creative','home','skills','map','author','account'].includes(key)
const isCreative=key=>['creative','skills','author'].includes(key)
const navIcons={inbox:'mail',mentor:'chat',course:'plan',journal:'time',studio:'grid',examples:'plan',portfolio:'edit'}
function sidebar(m,active){
  const sections=m?studioTabs:tabs
  const items={[homeKey(m)]:'Мой день',[mapKey(m)]:'Карта развития',...sections}
  return `<button class="identity" data-go="${accountKey(m)}" ${page===accountKey(m)?'aria-current="page"':''}>
    <span class="initial">${safe(current.name[0].toUpperCase())}</span>
    <span><b>${safe(current.name)}</b><small>${m?'Маркетолог':'Менеджер'}</small></span>${icon('edit')}</button>
    ${Object.entries(items).map(([k,label])=>`<button data-go="${k}" ${k===active?'aria-current="page"':''}>${icon(navIcons[k]||(k===homeKey(m)?'home':'route'))}<span>${label}</span></button>`).join('')}`
}
function dailyTasks(m){
  const day=current.day
  return day[m?'marketing':'sales'].map(id=>{
    const done=day.done.includes(id)
    if(m){
      const [type,key]=id.split('-'), b=current.briefs[key]
      const review=type==='review'
      return {id,done,key,title:(review?'Получить разбор':'Собрать макет')+' · '+b.title,
        note:review?'Пришли новую версию наставнику':b.channel+' · Сохрани все три поля',symbol:review?'star':'edit'}
    }
    const t=current.inbox.find(x=>x.topic===id)
    const [title,note,symbol]=t?
      [t.parent+' · '+subjects[id],t.exchange?'Ответь на уточнение семьи':'Заверши разговор и получи разбор','mail']:
      id==='live'?['Сыграть свою ситуацию','Заверши тренировку с разбором','star']:
      ['Задать вопрос наставнику','Обсуди сложный момент из работы','chat']
    return {id,done,key:id,title,note,symbol}
  })
}
function pathNodes(m){
  if(m)return Object.entries(current.briefs).map(([key,b])=>{
    const work=current.campaigns?.[key], count=work?.versions.length||0
    const dirty=campaigns.has(key)
    const drafted=dirty||Object.values(work?.draft||{}).some(Boolean)
    const status=dirty?'В редакторе':count>1?'Есть сравнение':count?'Есть разбор':drafted?'Черновик':'Новая тема'
    const draft=campaigns.get(key)||work?.draft
    const complete=!!draft&&['title','body','cta'].every(field=>draft[field].trim().length>=2)
    const milestones=[['Макет',complete||count>0],['Разбор',count>0],['Сравнение',count>1]]
    return {key,title:b.title,status,milestones,detail:work?.versions.at(-1)?.review.advice||b.lesson,done:count>0,active:drafted}
  })
  return current.day.skills.map(s=>{
    const t=current.inbox.find(x=>x.topic===s.topic)
    const trained=t.last||current.coach?.archive?.some(a=>a.opening.topic===s.topic)
    const milestones=[['Тренировка',!!trained],['Самостоятельный ответ',s.independent>0],['Зачёт',s.mastered]]
    const status=s.mastered?'Освоено':s.independent?'Повторить':t.exchange?'В диалоге':trained?'Практика':current.plan.includes(s.topic)?'В плане':'Новая тема'
    const detail=s.focus[0]||(s.mastered?'Правило подтверждено самостоятельным ответом. Можно закрепить его в разговоре с семьёй.':
      trained?'В истории есть тренировочный ответ. Проверь навык в личном плане.':t.question)
    return {key:s.topic,title:s.title,status,detail,milestones,done:s.mastered,active:!!(t.exchange||trained||s.independent)}
  })
}
function carryTask(m,tasks){
  const item=current.day.carry?.[m?'marketing':'sales']
  if(!item)return
  const task=tasks.find(t=>t.id===item.task)
  if(task)return {...item,...task}
}
function recommend(m,tasks){
  const story=current.day.stories?.[m?'marketing':'sales']
  if(story?.target){
    const key=story.target
    const topic=key==='live'?'Репетиция перед разговором':m?current.briefs[key].title:current.inbox.find(t=>t.topic===key).parent
    return [key,topic,story.log.at(-1).text]
  }
  const pending=carryTask(m,tasks)
  if(pending&&!pending.done)return [pending.key,'Продолжение смены',pending.why]
  if(m){
    for(const key of Object.keys(current.briefs)){
      const w=current.campaigns?.[key],last=w?.versions.at(-1)
      if(campaigns.has(key)||w&&Object.values(w.draft).some(Boolean)&&(!last||Object.keys(w.draft).some(k=>w.draft[k]!==last.draft[k]))){
        return [key,'Продолжи макет',current.briefs[key].title+' · '+(last?'Правки уже есть. Сравни их с разбором.':'Сверь текст с задачей и добавь понятный призыв к действию.')]
      }
    }
    const edit=priorities(true)[0]
    if(edit)return [edit.target,edit.label,edit.tip]
    const item=Object.entries(current.campaigns||{}).find(([,w])=>w.versions.length===1)
    if(item)return [item[0],'Доработай объявление',item[1].versions[0].review.advice]
  }else{
    const chat=current.inbox.find(t=>t.exchange||drafts.get(t.topic))
    if(chat)return [chat.topic,'Вернись к семье',chat.parent+' · '+(chat.exchange?chat.exchange.text:'У тебя остался черновик ответа.')]
    if(current.coach?.scene)return ['live','Продолжи разговор',current.coach.scene.opening.text]
    if(current.stage==='practice'&&current.task.exchange)return ['course','Родитель ждёт уточнения',current.task.exchange.text]
    const practice=priorities(false)[0]
    if(practice)return [practice.target,practice.label,practice.tip]
    const weak=current.day.skills.find(s=>!s.mastered&&s.focus.length)
    if(weak&&skillRows(false).some(r=>r.target===weak.topic&&r.trend==='fixed')){
      return ['course','Подтверди исправление','В тренировке получилось. Проверь результат самостоятельным ответом в курсе.']
    }
    if(weak){
      const inCourse=current.stage==='result'||current.task?.topic===weak.topic||current.stage==='review'&&current.attempts.at(-1)?.topic===weak.topic
      return [inCourse?'course':weak.topic,'Повтори тему «'+weak.title+'»',weak.focus[0]]
    }
    const missed=current.inbox.find(t=>t.last?.grade==='revise'&&!current.day.skills.some(s=>s.topic===t.topic&&s.mastered))
    if(missed)return [missed.topic,'Попробуй ещё раз',missed.last.feedback.find(c=>c.status!=='ok')?.tip||missed.last.reaction]
    const last=current.coach?.archive?.at(-1)
    if(last&&!current.day.skills.some(s=>s.topic===last.opening.topic&&s.mastered))return ['live','Следующая тренировка',last.review.focus]
    if(current.answers.length && current.stage!=='result'){
      const topic=current.lesson?.title||current.topics.find(t=>t.id===current.task?.topic)?.title
      return ['course','Вернись к плану',topic?'Текущая тема — «'+topic+'». Продолжи с сохранённого шага.':'Продолжи с сохранённого шага.']
    }
    if(!current.answers.length && !tasks.some(t=>t.done) && !current.inbox.some(t=>t.last) && current.experience.startsWith('Впервые'))
      return ['course','С чего начать?','Три вопроса помогут подобрать уроки под твой опыт. Можно сразу перейти к семье, если хочется практики.']
  }
  const next=tasks.find(t=>!t.done)
  if(next)return [next.key,m?'Собери объявление':'Начни с задачи дня',m?current.briefs[next.key].lesson:next.title+'. '+next.note+'.']
  return [mapKey(m),'День завершён','Все три дела сделаны. Посмотри, что уже получается и какой навык стоит развить дальше.']
}
function milestones(node){
  return `<span class="milestones">${node.milestones.map(([title,yes])=>
    `<span class="${yes?'earned':''}"><span aria-hidden="true">${yes?'✓':'○'}</span> ${title}<span class="visually-hidden">${yes?' выполнено':' не выполнено'}</span></span>`
  ).join('')}</span>`
}
function journey(m,full=false){
  const nodes=pathNodes(m)
  return `<div class="journey ${full?'expanded':''}">${nodes.map((n,i)=>`<button data-go="${n.key}" class="${n.done?'reached':n.active?'progressing':''}">
    <span class="point">${n.done?icon('done'):'0'+(i+1)}</span>
    <span class="node"><b>${safe(n.title)}</b><small>${n.status}</small>${full?`${milestones(n)}<span>${safe(n.detail)}</span>`:''}</span>${full?icon('next'):''}</button>`).join('')}</div>`
}
function mapView(m){
  const total=pathNodes(m).filter(n=>n.done).length
  return `<h1>Карта развития</h1>
    <p>${m?'Получен разбор по '+total+' из 3 брифов. Повторная проверка покажет, что изменилось.':'Самостоятельно подтверждено навыков — '+total+' из 3. Свободные тренировки учитываются отдельно.'}</p>
    ${growthView(m)}
    <h2>${m?'Брифы':'Темы курса'}</h2>
    ${journey(m,true)}
    <small>Нажми на тему, чтобы открыть ${m?'редактор брифа':'тренировку с семьёй'}. Этапы доступны в любом порядке.</small>
    <button class="primary" data-go="${m?'portfolio':'course'}">${m?'Сравнить свои работы':'Открыть учебный курс'}</button>
    <button class="route" data-go="${m?'examples':'journal'}">${m?'Изучить примеры кампаний':'Посмотреть историю ответов'} →</button>`
}
function profile(m){
  return `<h1>Личный кабинет</h1>
    ${memoryCard()}
    <form id="settings"><label for="alias">Псевдоним</label><input id="alias" name="name" type="text" maxlength="32" required value="${safe(current.name)}">
    <fieldset><legend>Какую роль открывать при входе?</legend>
    ${[['sales','Менеджер по продажам'],['marketing','Маркетолог']].map(([key,name])=>`<label class="option"><input type="radio" name="role" value="${key}" ${(current.role||'sales')===key?'checked':''}>${name}</label>`).join('')}</fieldset>
    ${button('Сохранить профиль')}</form>
    <button class="route" data-go="${homeKey(m)}">Вернуться к задачам →</button>`
}
function cabinet(m){
  if(page===accountKey(m))return profile(m)
  if(page===mapKey(m))return mapView(m)
  const tasks=dailyTasks(m), done=tasks.filter(t=>t.done).length
  const [go,title,note]=recommend(m,tasks)
  const carry=carryTask(m,tasks)
  const date=new Date(current.day.date+'T12:00:00Z').toLocaleDateString('ru-RU',{weekday:'long',day:'numeric',month:'long',timeZone:'UTC'})
  return `<div class="horizon">
    <div class="dateline">${safe(date)}</div>
    <h1>Привет, ${safe(current.name)}!</h1>
    <p>${done===3?'Все задачи на сегодня выполнены.':'Сегодня сделано '+done+' из 3 задач'}</p>
    <div class="meter" aria-hidden="true">${tasks.map((_,i)=>`<i class="${i<done?'filled':''}"></i>`).join('')}</div>
    </div>
    ${shiftPanel(m)}
    <div class="today-grid">
    <div class="agenda"><h2>Задачи дня</h2>
      ${tasks.map(t=>`<div class="todo ${t.done?'complete':''}">
        <button data-go="${t.key}"><span class="badge">${icon(t.done?'done':t.symbol)}</span>
        <span>${carry?.task===t.id?`<span class="from-day">Из смены ${carry.date.slice(8)}.${carry.date.slice(5,7)}</span>`:''}<b>${safe(t.title)}</b><small>${t.done?'Выполнено':safe(t.note)}</small></span></button>
        ${t.done?'':`<button class="swap" title="Заменить задачу" aria-label="Заменить задачу «${safe(t.title)}»" data-swap="${t.id}">${icon('swap')}</button>`}</div>`).join('')}
      <small class="daily-note">Обновление в полночь по Калининграду</small>
    </div>
    <div class="nudge"><div class="dateline">${icon('star')} Совет наставника</div>
      <h2>${safe(title)}</h2><p>${safe(note)}</p>
      <button data-go="${go}">${({live:'К тренировке',mentor:'Спросить',course:'К плану',skills:'На карту',map:'На карту'})[go]||(m?'В редактор':'К диалогу')} ${icon('next')}</button></div>
    </div>
    <div class="map-title"><h2>Карта развития</h2><button class="route" data-go="${mapKey(m)}">План развития ${icon('next')}</button></div>
    ${skillRows(m).length?`<button class="growth-link" data-go="${mapKey(m)}">${icon('route')} ${safe(skillRows(m)[0].label)} · ${trendNames[skillRows(m)[0].trend]} →</button>`:''}
    ${journey(m)}
    <button class="memory-link" data-go="${accountKey(m)}">${icon('time')}
      <span>${current.persistent?'Память включена · История решений':'Сохранить прогресс между сессиями'}</span>${icon('next')}</button>`
}

// Check the date on return from a sleeping tab as well as across midnight.
// Merge only the calendar for the same revision, never discard an open draft.
async function refreshDay(){
  if(!current?.day||busy||!inCabinet(page)||document.hidden)return
  const day=current.day.date
  if(Date.now()<Date.parse(day+'T22:00:00Z'))return
  const revision=current.revision
  const latest=await api('state',undefined,'GET').catch(()=>null)
  if(latest?.day && current?.day && current.revision===revision && latest.revision===revision &&
     latest.day.date!==day){
    current.day=latest.day
    if(page==='home'||page==='creative')showPage(page)
  }
}
setInterval(refreshDay,60000)
document.addEventListener('visibilitychange',refreshDay)

// Optional simulation. Decisions are committed before navigation, like a task swap.
function shiftPanel(m,inline=false){
  const story=current.day?.stories?.[m?'marketing':'sales']
  if(!story)return ''
  const {phase,target,first,other,log,options}=story
  const opening=phase==='start', closed=phase==='closed'
  const rehearsal=phase==='rehearse'||story.outcome==='rehearsed'
  if(inline&&(opening||page!==(target||first)&&!(closed&&page===other)&&!(page==='live'&&rehearsal)))return ''
  const tomorrow=current.day.tomorrow?.[m?'marketing':'sales']
  const name=k=>k==='live'?'Репетиция':m?current.briefs[k].title:current.inbox.find(t=>t.topic===k).parent
  const title=opening?(m?'Два брифа на одно окно. С чего начнём?':'Две семьи написали одновременно. Кому ответишь первым?'):
    (log.filter(e=>!e.mentor).at(-1)?.text||'Задача в работе')
  const note=log.at(-1)?.text
  const context=k=>m?current.briefs[k].goal:({
    process:'Дочь пропустила контрольную из-за сборов. Как теперь её написать?',
    product:'За работу уже стоит четвёрка. Можно попробовать ещё раз?',
    promise:'Нужен конкретный час на прокторинге. Можно его гарантировать?'
  })[k]
  function option(k){
    if(opening)return [name(k),context(k)]
    if(k==='rehearse')return ['Сначала репетиция','Вторая семья переносится на завтра']
    if(k==='headline')return ['Сменить заголовок','Сохранить новый вариант для редактора']
    if(k==='handoff')return ['Передать коллеге','Закрыть очередь без зачёта']
    if(k==='review')return ['Проверить первый макет','Второй останется в резерве']
    return [m?'Подготовить второй':'Ответить лично',name(other)]
  }
  return `<div class="shift ${inline?'compact':''}" role="region" aria-label="Событие смены">
    <div class="pulse">${icon(closed?'done':opening?'time':'chat')} ${closed?'Итог ситуации':opening?'Событие смены':'Наставник'} · Симуляция</div>
    <strong>${safe(title)}</strong>
    ${note?`<p role="status">${closed?'Наставник · ':''}${safe(note)}</p>`:''}
    <div class="branches">${options.map(k=>{
      const [label,detail]=option(k)
      return `<button type="button" data-choice="${k}"><span>${safe(label)}<small>${safe(detail)}</small></span>${icon('next')}</button>`
    }).join('')}
    ${target&&!inline?`<button data-go="${target}">${safe(name(target))} · Продолжить ${icon('next')}</button>`:''}</div>
    ${tomorrow&&(closed||!opening&&phase!=='fork')?`<div class="next-shift">${icon('route')}<span><b>${closed?'На следующую смену':'Если отложить до завтра'}</b>${safe(tomorrow.why)}</span></div>`:''}
    ${log.length?`<details><summary>Лента дня · ${log.length}</summary>${log.map(e=>`<div class="entry"><time>${safe(e.time)}</time><span>${e.mentor?'<b>Наставник</b> · ':''}${safe(e.text)}</span></div>`).join('')}</details>`:''}
    </div>`
}
function chooseShift(option){
  const origin=page,role=isCreative(page)||isStudio(page)?'marketing':'sales'
  run(async()=>{
    current=await api('decision',{role,option,date:current.day.date,revision:current.revision})
    const dest=current.day.stories[role].target
    if(origin!==page){
      if(page==='home'||page==='creative')showPage(page)
      return
    }
    if(dest&&dest!==page)history.pushState(null,'','#'+dest)
    showPage(dest||page)
    const panel=document.querySelector('.shift')
    if(!dest||dest===origin)panel?.scrollIntoView({block:'center'})
    if(option==='headline')$('copyForm')?.elements.title.focus()
    if(option==='review')document.querySelector('#copyForm [value=review]')?.focus()
  })
}

// Only after a pause in an active form. No draft or timer leaves the tab.
let pauseTimer
function watchPause(){
  clearTimeout(pauseTimer)
  const form=$('copyForm')||$('chat')
  if(!form||form.dataset.hinted)return
  pauseTimer=setTimeout(()=>{
    if(!form.isConnected||busy||document.hidden||!form.contains(document.activeElement))return
    const box=document.createElement('div')
    box.className='pause-tip'
    box.setAttribute('role','status')
    let tip
    if(form.id==='chat'){
      const chat=current.inbox.find(t=>t.topic===page)
      tip=chat.exchange?'Прочитай последнее уточнение. Какой один вопрос ещё остался у семьи?':
        chat.last?.grade==='revise'?chat.last.feedback.find(f=>f.status!=='ok')?.tip:
        ({process:'Раздели ответ на два шага. Что делает родитель и что затем делает ученик?',
          product:'Начни с того, почему семье важна оценка. Затем объясни границу правила.',
          promise:'Отдели то, что семья может выбрать сама, от того, что зависит от наличия мест.'})[page]
    }else{
      const data=new FormData(form)
      tip=!data.get('body').trim()?current.briefs[page].lesson:
        !data.get('cta').trim()?'Какое одно действие нужно от семьи? Поставь этот глагол на кнопку.':
        !data.get('title').trim()?'Какую проблему семьи решает текст? Вынеси её в заголовок.':
        'Сравни обещание в тексте с фактами брифа. Можно ли подтвердить каждое условие?'
    }
    if(!tip)return
    form.dataset.hinted='yes'
    box.textContent='Наставник · '+tip
    const dismiss=document.createElement('button')
    dismiss.type='button'
    dismiss.textContent='Скрыть'
    dismiss.onclick=()=>box.remove()
    box.append(dismiss)
    form.append(box)
  },30000)
}

function memoryCard(){
  const enabled=current.persistent
  const actions={first:'Выбор приоритета',next:'Взять вторую задачу',review:'Проверить макет',
    headline:'Сменить заголовок',handoff:'Передать коллеге',rehearse:'Провести репетицию'}
  const history=[...(current.decisions||[])].reverse()
  return `<div class="memory-card">
    <div class="pulse">${icon('time')} Память наставника · ${enabled?'Включена':'Гостевой режим'}</div>
    <h2>${enabled?'Прогресс сохраняется':'Продолжить на другом устройстве'}</h2>
    <p>${enabled?'Используй личный код на экране знакомства. Вход завершит предыдущую сессию.':'Включи память, чтобы возвращаться по личному коду. Без него восстановить профиль после выхода не получится.'}</p>
    <small>На сервере сохраняются профиль, задания, решения, переписка и сохранённые макеты обеих ролей. Срок — 30 дней с последнего входа или сохранения. Используй вымышленные данные.</small>
    ${enabled?`<details open><summary>История решений · ${history.length}</summary>
      ${history.map(h=>`<div class="memory-item"><small>${safe(h.date.split('-').reverse().join('.'))} · ${h.role==='sales'?'Продажи':'Маркетинг'}</small>
        <b>${safe(h.first)} · ${safe(actions[h.decision]||actions.first)}</b>
        <span>${safe(h.status)}</span>${h.next?`<small>План на тот момент · ${safe(h.next)}</small>`:''}</div>`).join('')||'<p>Здесь появятся итоги ситуаций после выбора задачи смены.</p>'}
    </details>
    <button class="primary" data-memory="logout">Выйти из профиля</button>
    <button class="route" data-memory="rotate">Заменить личный код</button>
    <button class="route danger" data-memory="delete">Удалить профиль и прогресс</button>`:
    '<button class="primary" data-memory="enable">Включить память и получить код</button>'}
  </div>`
}
function showCode(code){
  const dialog=document.createElement('dialog')
  dialog.className='secret'
  dialog.setAttribute('aria-labelledby','keyLabel')
  dialog.innerHTML=`<h2 id="keyLabel">Сохрани личный код</h2>
    <p>Показываем его один раз. Любой, кто знает код, может открыть и удалить твой профиль. Храни код в менеджере паролей.</p>
    <input type="text" readonly autocomplete="off" aria-label="Личный код">
    <button class="route" id="copyKey">Скопировать код</button>
    <button class="primary" id="closeKey">Код сохранён</button>`
  document.body.append(dialog)
  const field=dialog.querySelector('input')
  field.value=code
  $('copyKey').onclick=async e=>{
    field.select()
    try{await navigator.clipboard.writeText(code); e.target.textContent='Скопировано'}
    catch{e.target.textContent='Скопируй выделенный код вручную'}
  }
  $('closeKey').onclick=()=>dialog.close()
  dialog.onclose=()=>dialog.remove()
  dialog.showModal()
}
function memoryAction(action){
  if(action==='delete')return $('restart').click()
  if(action==='logout'){
    if(!confirm('Сохрани личный код перед выходом. Несохранённый текст в этой вкладке пропадёт. Выйти?'))return
    return run(async()=>{
      const intro=await api('logout',{revision:current.revision})
      history.replaceState(null,'',location.pathname)
      render(intro)
      $('resumePanel').open=true
      $('accessCode').focus()
    })
  }
  if(action==='rotate'&&!confirm('Прежний код сразу перестанет работать. Выпустить новый?'))return
  run(async()=>{
    const result=await api('memory',{revision:current.revision})
    current=result.state
    if(page==='account'||page==='author')showPage(page)
    showCode(result.code)
  })
}

const trendNames={repeat:'Повторяется',gap:'Нужна правка',fixed:'Исправлено',steady:'Стабильно верно',initial:'Первый успех'}
const pointNames={ok:'Верно',missing:'Не упомянуто',wrong:'Ошибка',revise:'Нужна правка'}
function skillRows(m){
  return current.development?.[m?'marketing':'sales']||[]
}
function priorities(m){
  return skillRows(m).filter(r=>r.trend==='repeat'||r.trend==='gap')
}
function growthSteps(m){
  const rows=skillRows(m),steps=[]
  const add=(dest,title,detail)=>{
    if(!steps.some(s=>s.dest===dest)&&steps.length<3)steps.push({dest,title,detail})
  }
  for(const r of priorities(m)){
    const label=m?current.briefs[r.target].title:subjects[r.target]
    add(r.target,r.label,label+' · '+r.tip)
  }
  if(m){
    const drafts=Object.keys(current.briefs)
    for(const key of drafts){
      const w=current.campaigns?.[key]
      if(campaigns.has(key)||w?.versions.length===1)
        add(key,current.briefs[key].title,w?.versions[0]?.review.advice||'Заверши черновик и отправь его на разбор.')
    }
    for(const key of drafts.filter(k=>!current.campaigns?.[k]?.versions.length))
      add(key,current.briefs[key].title,current.briefs[key].lesson)
    add('portfolio','Сравни версии','Проверь, как изменились обещание и призыв после правок.')
    add('examples','Разбери прошлые кампании','Сопоставь цель каждого объявления с его результатом.')
    if(!steps.some(s=>drafts.includes(s.dest))){
      const key=rows[0]?.target||drafts[0]
      add(key,current.briefs[key].title,'Подготовь альтернативный вариант и сравни разборы.')
    }
  }else{
    const skills=current.day.skills
    const focus=skills.find(s=>!s.mastered&&s.focus.length)
    const topic=focus?.topic||current.plan.find(k=>!skills.find(s=>s.topic===k)?.mastered)||skills.find(s=>!s.mastered)?.topic
    if(!rows.length&&!current.answers.length)add('course','Определи стартовый уровень','Ответь на три вопроса, чтобы подобрать темы.')
    const corrected=rows.some(r=>r.trend==='fixed')
    if(topic&&!priorities(false).length&&!corrected){
      const t=current.inbox.find(t=>t.topic===topic)
      add(topic,subjects[topic],t.exchange?.text||t.question)
    }
    if(!skills.every(s=>s.mastered))add('course','Подтверди навык в курсе','Дойди до самостоятельной проверки. Тренировка с семьёй сохраняется отдельно.')
    add('live','Примени навык в новой ситуации',current.coach?.archive?.at(-1)?.review.focus||'Потренируй ответ на неожиданное уточнение.')
    add('mentor','Обсуди сложный момент','Попроси наставника предложить другую формулировку.')
    add('journal','Сверь с историей','Выбери один приём, который стоит повторить.')
  }
  return steps
}
function progressRow(r,m){
  const source=m?r.points.at(-1).source:subjects[r.target]
  return `<details class="skill-line ${r.trend}">
    <summary><span><b>${safe(r.label)}</b><small>${safe(source)}</small></span>
    <span class="trace" aria-label="Результаты от старых к новым">${r.points.map(p=>`<i class="${p.status==='ok'?'good':'miss'}" title="${pointNames[p.status]}">${p.status==='ok'?'✓':'!'}</i>`).join('')}</span>
    <span class="verdict">${trendNames[r.trend]}</span></summary>
    <p>Замечаний за последние проверки — ${r.errors} из ${r.points.length}. ${safe(r.tip)}</p>
    ${r.points.map((p,i)=>`<div class="proof-point"><small>${i+1} · ${p.date?safe(p.date.split('-').reverse().join('.'))+' · ':''}${safe(p.source)} · ${pointNames[p.status]}</small>
      ${p.quote?`<span>«${safe(p.quote)}»</span>`:'<span>В ответе пропущена эта деталь.</span>'}</div>`).join('')}
    <button class="route" data-go="${r.target}">${m?'Открыть бриф':'К семье'} →</button></details>`
}
function growthView(m){
  const rows=skillRows(m),active=priorities(m),fixed=rows.filter(r=>r.trend==='fixed')
  const lead=active[0]
  const note=lead?`${lead.label} · замечаний ${lead.errors} из ${lead.points.length}. ${lead.trend==='repeat'?'Начни с повторяющейся ошибки.':'Попробуй ещё раз.'}`:
    fixed.length?`Исправлено в последней проверке — ${fixed.map(r=>r.label).join(', ')}. Закрепи результат.`:
    rows.length?'По последним проверкам замечаний нет. Примени навык в другой задаче.':
    m?'После разбора с цитатами здесь появится динамика редакторских навыков.':'План уточнится после первого оценённого ответа в курсе или во входящих.'
  return `<div class="growth"><div class="dateline">Персональный план развития</div>
    <h2>${safe(current.name)}, ${lead?'вот что стоит отработать':'вот твои следующие шаги'}</h2><p>${safe(note)}</p>
    ${growthSteps(m).map((s,i)=>`<button data-go="${s.dest}"><em>0${i+1}</em><span><b>${safe(s.title)}</b><small>${safe(s.detail)}</small></span>${icon('next')}</button>`).join('')}</div>
    ${rows.length?`<div class="trends"><h2>Динамика навыков</h2>
      <p>До шести проверок на навык, слева направо. ✓ — верно, ! — замечание. Нажми на строку, чтобы увидеть детали.</p>
      ${rows.map(r=>progressRow(r,m)).join('')}
      <small>${m?'Сравниваем оценки ИИ с цитатами из проверенных макетов разных брифов.':'Учитываем оценённые тренировки и самостоятельные ответы курса. Пропускаем шаги с подсказкой курса и ответы без оценки.'}</small></div>`:''}`
}
