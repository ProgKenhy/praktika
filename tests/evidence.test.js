const test = require('node:test')
const assert = require('node:assert/strict')
const {evidenceGroups} = require('../frontend/evidence.js')
const item=(key,quote,status='wrong')=>({key,label:key,quote,status,tip:'tip '+key})

test('one promise, two rubric criteria and one overlapping general warning',()=>{
  const text='Если записаться сегодня, разрешат переписать на четвёрку, мы сделаем исключение'
  const input=[item('retake',text.slice(25)),item('reason',text.slice(0,55)),item('extra',text)]
  const before=JSON.stringify(input)
  assert.deepEqual(evidenceGroups(input),[{quote:text,labels:['retake','reason'],tips:['tip retake','tip reason'],status:'wrong'}])
  assert.equal(JSON.stringify(input),before)
})
test('unrelated promises, missing criteria and opposing verdicts stay separate',()=>{
  const input=[item('a','Да, без справки'),item('b','справки','ok'),item('c','','missing'),item('d','','missing'),item('extra','Время гарантировано')]
  assert.equal(evidenceGroups(input).length,5)
})
test('same valid quote is shown once with both criteria',()=>{
  const result=evidenceGroups([item('document','Справку куратору','ok'),item('recipient','куратору','ok')])
  assert.deepEqual(result[0].labels,['document','recipient'])
  assert.deepEqual(result[0].tips,[])
})

test('identical phrases on different turns keep separate evidence',()=>{
  const results=evidenceGroups([{...item('booking','нет мест'),turn:1},{...item('objection','нет мест'),turn:2}])
  assert.deepEqual(results.map(r=>r.turn),[1,2])
})
