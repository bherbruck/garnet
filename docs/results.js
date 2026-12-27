'use strict'
const el = id => document.getElementById(id)
const suite = el('suite'), search = el('search'), filter = el('filter')
const size = 20
let data, matches = [], page = 0
function add(parent, tag, text) {
  const node = document.createElement(tag)
  node.textContent = text
  parent.append(node)
  return node
}
function draw() {
  const box = el('rows')
  box.replaceChildren()
  const spring = suite.value === 'spring'
  const count = matches.length
  el('status').textContent = count ? count.toLocaleString('en-US')+' cases · Select a row for details' : 'No cases match. Try a different term or filter.'
  for (const r of matches.slice(size*page,size*(page+1))) {
    const row = add(box,'details','')
    const head = add(row,'summary','')
    add(head,'span',r.test+(spring?' · '+r.id.slice(-8):''))
    add(head,'i',r.ms.toFixed(3)+' ms')
    const pass = r.outcome === 'pass'
    const refused = spring && r.result.startsWith('refused')
    const label = !pass ? 'Ungraded' : r.flag ? 'Pass †' : refused ? 'Pass by refusal' : 'Pass'
    add(head,'b',label).className = label==='Pass'?'':'alt'
    const body = add(row,'div','')
    if (spring) {
      add(body,'p',r.id)
      add(body,'p',refused ? r.result.replaceAll('-',' ') : 'Tolerance tier '+r.result+' mm')
      add(body,'p',r.passed+' checks passed · '+r.failed+' failed'+(r.unrun.length?' · Skipped '+r.unrun.join(', '):''))
    } else {
      if (r.flag) add(body,'p','† Alternative construction · '+r.flag)
      if (!pass) add(body,'p','Built without an upstream grade.')
      const items = [r.measured.toUpperCase()]
      if (r.volume != null) items.push('Volume '+r.volume.toPrecision(8)+' mm³')
      if (r.area != null) items.push('Area '+r.area.toPrecision(8)+' mm²')
      add(body,'p',items.join(' · '))
      for (const [name,outcome] of r.probes) add(body,'p',name+' · '+outcome)
      add(body,'a','Definition ↗').href='https://github.com/bmander/brep-bench/blob/6a6c5dbec842233cdc60a0985877b069cf244a6b/cases/'+r.id+'.md'
      add(body,'span',' · ')
      add(body,'a','Blood source ↗').href='https://github.com/bherbruck/brep-bench/blob/d25c3dd2dab977acd055f4475f90d3b2a5208bf6/kernels/garnet/cases/'+r.id+'.blood'
    }
  }
  el('prev').disabled = page===0
  el('next').disabled = size*(page+1)>=count
  el('page').textContent = count?'Page '+(page+1)+' of '+Math.ceil(count/size):''
}
function update() {
  if (!data) return
  const words=search.value.toLowerCase().trim().split(/\s+/)
  const test = filter.value
  matches=data[suite.value].filter(r=>{
    const text=[r.id,r.test,r.flag||''].join(' ').toLowerCase()
    if (!words.every(word=>text.includes(word))) return false
    if (test==='flag') return r.flag
    if (test==='built') return r.outcome==='built'
    if (test==='probe') return r.probes.length
    if (test==='skip') return r.unrun.length
    if (test==='refusal') return r.result.startsWith('refused')
    return true
  })
  page=0
  draw()
}
function switchSuite() {
  const choices=suite.value==='spring'?{refusal:'Expected refusals',skip:'Checks skipped'}:{flag:'Workarounds †',built:'Ungraded',probe:'With probes'}
  filter.replaceChildren(new Option('All cases','all'))
  for(const [value,text] of Object.entries(choices)) filter.add(new Option(text,value))
  update()
}
suite.onchange=switchSuite
filter.onchange=search.oninput=update
for (const [id,step] of [['prev',-1],['next',1]]) el(id).onclick=()=>{
  page+=step
  draw()
  el('cases').scrollIntoView()
}
fetch('benchmark-index.json').then(r=>{
  if(!r.ok) throw Error(r.status)
  return r.json()
}).then(json=>{data=json;switchSuite()}).catch(()=>{
  el('status').textContent='Cannot load the search index. The reports below are available separately.'
})
