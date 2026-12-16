// Display nested quotations once. Keep the model's original checks for history.
function evidenceGroups(checks) {
  const groups = []
  const ordered = checks.map((check,index)=>({...check,index}))
    .sort((a,b)=>b.quote.length-a.quote.length)
  for(const item of ordered) {
    const parent = item.quote && groups.find(g=>g.status===item.status && g.turn===item.turn && g.quote.includes(item.quote))
    if(parent) {
      parent.items.push(item)
      parent.index=Math.min(parent.index,item.index)
    } else {
      groups.push({turn:item.turn,index:item.index,status:item.status,quote:item.quote,items:[item]})
    }
  }
  return groups.sort((a,b)=>a.index-b.index).map(group=>{
    const checks=group.items.sort((a,b)=>a.index-b.index)
    const core=checks.filter(c=>c.key!=='extra')
    // Extra is a general warning. Preserve the full quote even when more
    // specific criteria already explain the mistake in the same statement.
    const shown=core.length ? core : checks
    return {
      ...(group.turn ? {turn:group.turn} : {}),
      status:group.status,
      quote:group.quote,
      labels:shown.map(c=>c.label),
      tips:group.status==='ok'?[]:[...new Set(shown.map(c=>c.tip))]
    }
  })
}
if(typeof module!=='undefined') module.exports={evidenceGroups}
