// Isolated drafts let a manager and a marketer share the same training session.
const campaigns=new Map()
const studioTabs={studio:'Все брифы',examples:'Кампании',portfolio:'Мои работы'}
const isStudio=key=>Object.hasOwn(studioTabs,key)||Object.hasOwn(current.briefs||{},key)
const motifs={
  sport:`<circle cx="221" cy="68" r="52" fill="#ffda88"/>
    <path d="M0 130L79 33l90 94 52-39 99 53v45H0" fill="#9ea8f8"/>
    <path d="M46 74l33-41 35 37-27-10-12 14-9-13z" fill="#fff3cd"/>
    <path d="M0 111Q90 158 178 107T320 92V180H0" fill="#224c40"/>
    <path d="M46 188Q75 134 216 143T274 75" stroke="#d7fb96" stroke-width="36" fill="none"/>
    <path d="M46 188Q75 134 216 143T274 75" stroke="#376551" stroke-dasharray="9 6" stroke-width="2" fill="none"/>
    <path d="M275 88V28" stroke="#fff9db" stroke-width="3"/><path d="M275 27l-42 14 42 13" fill="#ff754c"/>`,
  move:`<circle cx="66" cy="64" r="45" fill="#ffd66d"/><path d="M0 126Q97 79 168 124T320 98V180H0" fill="#788dc6"/>
    <path d="M103 182V83l56-45 54 45v99" fill="#fff2c6"/><path d="M93 89l66-56 64 56" fill="none" stroke="#254b45" stroke-width="11"/>
    <path d="M126 104h19v23h-19zm36 0h19v23h-19zM147 145h25v35h-25z" fill="#335b51"/>
    <path d="M210 180V110l51-35 45 35v70" fill="#fc916a"/><path d="M203 113l57-44 53 44" fill="#204839"/>
    <path d="M17 180v-37l32-20 34 20v37" fill="#faab86"/><path d="M7 146l42-30 41 30" fill="#254b45"/>
    <path d="M214 39l68-23-21 39-10-21z" fill="#fff"/><path d="M249 34l33-18-41 26" fill="#94a7dc"/>`,
  lab:`<circle cx="154" cy="92" r="75" fill="none" stroke="#b3addb" opacity=".5"/>
    <path d="M0 65l144 34" stroke="white" stroke-width="5"/>
    <path d="M164 95l156-78v32z" fill="#fe825c"/><path d="M164 95l156-46v35z" fill="#ffd66d"/>
    <path d="M164 95l156-11v36z" fill="#d2f89b"/><path d="M164 95l156 25v40z" fill="#94d5fd"/>
    <path d="M154 28l-68 116h136z" fill="#c8c0ff" fill-opacity=".4" stroke="#fff" stroke-width="3"/>
    <path d="M40 104l4 14 13 4-13 4-4 14-4-14-13-4 13-4zm188-89 3 10 10 3-10 3-3 10-3-10-10-3 10-3z" fill="#fff"/>`
}
function cover(key){
  return `<svg class="cover ${key}" viewBox="0 0 320 180" aria-hidden="true">${motifs[key]}</svg>`
}
function studioHome(){
  return `<h1>Студия маркетолога</h1>
    <p>Выбери задачу, изучи аудиторию и собери объявление. Наставник подскажет, как усилить текст.</p>
    <div class="brief-grid">${Object.entries(current.briefs).map(([key,b])=>{
      const work=current.campaigns?.[key]
      return `<button class="brief" data-go="${key}">${cover(key)}
        <span><small>${safe(b.channel)}</small><strong>${safe(b.title)}</strong>
        ${safe(b.goal)}<b>${work||campaigns.has(key)?'Продолжить':'Открыть бриф'} ↗</b></span></button>`
    }).join('')}</div>
    <button class="route" data-go="examples">Что сработало в прошлых кампаниях? →</button>`
}
function example(b){
  return `<blockquote>${safe(b.example)}</blockquote>
    <div class="stats"><span>Переходы<b>${b.visits}</b></span><span>${safe(b.metric)}<b>${b.actions}</b></span><span>Конверсия<b>${Math.round(100*b.actions/b.visits)}%</b></span></div>
    <p>${safe(b.lesson)}</p>`
}
function examples(){
  return `<h1 class="long">Кампании для разбора</h1>
    <p>Вымышленные примеры. Конверсия показывает, сколько перешедших по ссылке выполнили целевое действие. Цели и аудитории разные, поэтому проценты напрямую не сравниваем.</p>
    ${Object.entries(current.briefs).map(([k,b])=>`<article class="campaign"><div>${cover(k)}<small>${safe(b.channel)}</small></div>
      <div><h2>${safe(b.title)}</h2>${example(b)}<button class="route" data-go="${k}">Попробовать свой вариант →</button></div></article>`).join('')}`
}
function critique(v){
  const r=v.review
  return `<div class="critique"><strong>Разбор наставника</strong><blockquote>«${safe(r.quote)}»</blockquote>
    <p>${safe(r.strength)}</p><strong>Что изменить</strong><p>${safe(r.advice)}</p>
    <strong>Вариант формулировки</strong><p>${safe(r.rewrite)}</p><small>Проверь совет ИИ по разделу «Что можно обещать» в брифе.</small></div>`
}
function versions(key){
  return (current.campaigns?.[key]?.versions||[]).slice().reverse().map((v,i)=>
    `<details><summary>${i?'Предыдущая версия':'Последняя проверка'} · ${safe(v.draft.title)}</summary>
      <p>${safe(v.draft.body)}</p><b>${safe(v.draft.cta)}</b>${critique(v)}
      <button class="route" data-restore="${key}" data-index="${i}">Использовать эту версию →</button></details>`).join('')
}
function portfolio(){
  const keys=Object.keys(current.briefs).filter(k=>current.campaigns?.[k]||campaigns.has(k))
  return `<h1>Мои работы</h1><p>Здесь собраны черновики и три последние проверки по каждому брифу. Ничего не публикуется.</p>
    ${keys.map(k=>`<article class="campaign"><div>${cover(k)}</div><div><h2>${safe(current.briefs[k].title)}</h2>
      <small>${campaigns.has(k)?'Изменения только в этой вкладке':(current.persistent?'Сохранено в профиле':'Сохранено в сессии')}</small>
      ${versions(k)}<button class="route" data-go="${k}">В редактор →</button></div></article>`).join('')}
    <button class="primary" data-go="studio">${keys.length?'Все брифы':'Выбрать первую задачу'}</button>`
}
function changes(key,draft){
  const before=current.campaigns?.[key]?.versions.at(-1)?.draft
  if(!before)return ''
  const names={title:'Заголовок',body:'Текст',cta:'Кнопка'}
  const changed=Object.keys(names).filter(k=>draft[k].trim()!==before[k])
  if(!changed.length)return '<small>Эта версия уже проверена.</small>'
  return '<strong>Изменения после проверки</strong>'+changed.map(k=>
    `<div><b>${names[k]}</b><del>${safe(before[k])}</del><ins>${safe(draft[k]||'Пока пусто')}</ins></div>`).join('')
}
function editor(key){
  const b=current.briefs[key], work=current.campaigns?.[key]
  const draft=campaigns.get(key)||work?.draft||{title:'',body:'',cta:''}
  const reviewed=work?.versions.at(-1)
  return `<button class="back" data-go="studio">← Все брифы</button>
    <h1 class="long">${safe(b.title)}</h1>
    <div class="studio-layout"><div>
      <strong>Для кого</strong><p>${safe(b.audience)}</p>
      <strong>Задача</strong><p>${safe(b.goal)}</p>
      <details open><summary>Что можно обещать</summary><p>${safe(b.fact)}</p></details>
      <details><summary>Пример и результаты</summary>${example(b)}</details>
      <form id="copyForm">
        <label>Заголовок<input type="text" name="title" maxlength="80" placeholder="Зацепи внимание" value="${safe(draft.title)}"></label>
        <label>Текст<textarea name="body" maxlength="600" rows="5" placeholder="Почему это важно семье?">${safe(draft.body)}</textarea></label>
        <label>Кнопка<input type="text" name="cta" maxlength="45" placeholder="Что сделать дальше?" value="${safe(draft.cta)}"></label>
        <small>ИИ получит текст и прошлый разбор. Используй вымышленные данные.</small>
        <div id="copyHint" aria-live="polite"></div>
        <button class="primary" value="review">${reviewed?'Сравнить с прошлой версией':'Получить разбор ИИ'}</button>
        <button class="route" value="save">Сохранить черновик</button>
        <small id="saveStatus" role="status">${campaigns.has(key)?'Изменения только в этой вкладке':work?(current.persistent?'Сохранено в профиле':'Сохранено в сессии'):''}</small>
      </form>
      ${shiftPanel(true,true)}
    </div><div><div class="proof">
      <small>Предпросмотр · ${safe(b.channel)}</small>
      <div class="poster">${cover(key)}<div><h2 id="proofTitle"></h2><p id="proofBody"></p><b id="proofCta"></b></div></div>
      <small>Учебный макет. Публикации нет.</small><div id="copyChanges"></div>
    </div></div></div>
    ${reviewed?`<div id="critique"><h2>Последняя проверка · ${safe(reviewed.draft.title)}</h2>${critique(reviewed)}
      <button type="button" class="route" id="editAgain">Доработать текст ↑</button></div>`:''}`
}
function studioPage(key){
  return key==='studio'?studioHome():key==='portfolio'?portfolio():key==='examples'?examples():editor(key)
}
function preview(form){
  const d=Object.fromEntries(new FormData(form))
  $('proofTitle').textContent=d.title||'Твой заголовок'
  $('proofBody').textContent=d.body||'Здесь появится текст объявления.'
  $('proofCta').textContent=d.cta||'Подробнее'
  $('copyChanges').innerHTML=changes(page,d)
  const warning=/(?:гарантиру(?:ю|ем)|100\s*%|безусловно получите|точно получите)/i.test(Object.values(d).join(' '))
  $('copyHint').textContent=warning?'Проверь обещание. В брифе нет гарантии результата.':''
  return d
}
function editCampaign(form){
  campaigns.set(page,preview(form))
  $('saveStatus').textContent='Изменения только в этой вкладке'
}
function submitCampaign(form,action){
  const key=page, draft=preview(form)
  if(action==='review'&&Object.values(draft).some(v=>v.trim().length<2)){
    $('error').textContent='Заполни все три поля перед разбором.'
    return
  }
  sending=key
  $('saveStatus').textContent=action==='save'?'Сохраняю…':'Наставник читает объявление…'
  run(async()=>{
    try{
      current=await api('campaign',{...draft,brief:key,action,revision:current.revision})
      campaigns.delete(key)
      if(page===key){
        showPage(key)
        const target=action==='save'?$('saveStatus'):$('critique')
        target.scrollIntoView({block:'center'})
      }else if(inCabinet(page)||['portfolio','studio'].includes(page))showPage(page)
    }catch(error){
      if(page===key)$('saveStatus').textContent='Не сохранено'
      throw error
    }
  })
}
