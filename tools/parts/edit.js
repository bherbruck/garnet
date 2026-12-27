// Edits are attached to an individual body. A history download records the
// same feature parameters that drive the WebAssembly display program.
const recipes=new WeakMap();
function documentOf(p){
  if(!recipes.has(p))recipes.set(p,JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(p.history),c=>c.charCodeAt(0)))));
  return structuredClone(recipes.get(p));
}
function currentDocument(p){
  const h=documentOf(p);
  for(const [id,value] of p.changes||[]){
    const param=meshes[p.mesh].surface.controls[id];
    (h.features||h.nodes)[param.i][param.field]=value;
  }
  return h;
}
function saveDocument(name,h){
  const url=URL.createObjectURL(new Blob([JSON.stringify(h,null,2)+'\n'],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download=name.replace(/[^a-zA-Z0-9_-]+/g,'-')+'.json';
  a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
}
function updateProgram(p){
  const fields=meshes[p.mesh].surface.controls;
  const shifts=new Map();
  p.edits=new Map();
  for(const [i,v] of p.changes){
    const c=fields[i];
    p.edits.set(c.slot,v);
    for(const [k,base,factor] of c.motion){
      shifts.set(k,(shifts.get(k)??base)+(v-c.value)*factor);
    }
  }
  for(const [k,v] of shifts)p.edits.set(k,v);
  revision++;surfaceView.cancel();
  $('stepFile').hidden=!p.step||!!p.changes.size;
  $('save').textContent=p.changes.size?'Download edited history':'Download history JSON';
  $('resetSizes').disabled=!p.changes.size;
  $('editState').textContent=p.changes.size?'Preview · '+p.changes.size+' edited. Rebuild the JSON for validation.':'';
  facts();liveView.ensure();scheduleDraw();
}
function parameters(p){
  const fields=p&&preview<0&&meshes[p.mesh].surface?.controls;
  $('parameters').hidden=!fields?.length;
  if(!fields?.length)return;
  p.changes??=new Map();
  const menu=$('feature'),bar=$('amount'),entry=$('dimension');
  menu.replaceChildren();
  fields.forEach((c,i)=>menu.add(new Option(c.label+' · '+c.name.replace(/[_-]/g,' '),i)));
  menu.value=String(p.parameter||0);
  function open(){
    const i=p.parameter=+menu.value,c=fields[i];
    for(const control of [bar,entry]){
      control.min=c.motion.length||c.field==='radius'?0.05:0;
      control.max=c.limit;
      control.step=control===bar?.01:'any';
      control.value=p.changes.get(i)??c.value;
    }
    $('resetSizes').disabled=!p.changes.size;
    $('editState').textContent=p.changes.size?'Preview · '+p.changes.size+' edited. Rebuild the JSON for validation.':'';
  }
  function apply(value){
    const i=p.parameter,c=fields[i];
    if(!Number.isFinite(value))return;
    value=Math.max(+entry.min,Math.min(c.limit,value));
    entry.value=bar.value=value;
    if(value===c.value)p.changes.delete(i);else p.changes.set(i,value);
    updateProgram(p);
  }
  open();menu.onchange=open;
  entry.onchange=()=>apply(entry.valueAsNumber);
  entry.onkeydown=e=>{if(e.key==='Enter')entry.blur()};
  bar.oninput=()=>apply(bar.valueAsNumber);
  $('resetSizes').onclick=()=>{p.changes.clear();open();updateProgram(p)};
}

// Each operand keeps its own frame, history and local cutters. A separate
// bytecode record on its first primitive combines the completed body.
const choices=[],virtualSlot=meshes.length;
meshes.push(null);
let composition=null;
function canUse(p){
  if(!p?.history||!meshes[p.mesh].surface)return false;
  return !!documentOf(p).features;
}
function donorIndex(){
  return $('donor').selectedIndex<0?-1:Number($('donor').value);
}
function filterDonors(preferred=donorIndex()){
  const menu=$('donor');
  const terms=searchTerms($('donorSearch').value);
  const fragment=document.createDocumentFragment();
  let found=false;
  choices.forEach((choice,i)=>{
    if(!terms.every(q=>choice.search.includes(q)))return;
    const option=new Option(choice.label,i);
    if(i===preferred){option.selected=true;found=true}
    fragment.append(option);
  });
  menu.replaceChildren(fragment);
  const missing=menu.options.length===0;
  if(missing)menu.add(new Option('No matching bodies',''));
  menu.disabled=$('applyPart').disabled=$('updatePart').disabled=missing;
  if(!missing&&!found)menu.selectedIndex=0;
}
function buildChoices(){
  // Index metadata only. Library payloads are decoded on first use.
  for(const item of items)for(const p of item.parts){
    if(p.libraryId==null&&!canUse(p))continue;
    const label=item.name+(item.parts.length===1?'':' · '+p.name);
    choices.push({p,label,search:normalizeText(label+' '+designFamily(item))});
  }
  $('donorSearch').oninput=()=>{filterDonors();suggest()};
  filterDonors();
}
function selectionBase(){
  return parts.length===1?parts[0]:parts[selected];
}
function mergeProgram(ops){
  const records=[],points=[];
  let count=0,lo=[],hi=[];
  for(const [j,op] of ops.entries()){
    const mesh=meshes[op.p.mesh],v=mesh.surface;
    const f=new Float32Array(Uint8Array.from(atob(v.data),c=>c.charCodeAt(0)).buffer);
    for(const [slot,value] of op.p.edits||[])f[slot]=value;
    for(let i=0;i<v.count;i++){
      const k=36*i;
      for(let a=0;a<3;a++)f[k+a]+=op.at[a];
      f[k+22]+=points.length/4;
      if(i===0&&j){f[k+35]=op.mode==='cut'?2:1;f[k+29]=op.blend;f[k+30]=op.bevel}
      for(let a=k;a<k+36;a++)records.push(f[a]);
    }
    count+=v.count;
    for(let a=v.count*36;a<f.length;a++)points.push(f[a]);
    if(count>256||points.length>108000)throw Error('This selection exceeds the live preview budget.');
    if(!j||op.mode==='join'){
      const pad=liveView.padding(op.p);
      lo=mesh.lo.map((x,k)=>Math.min(lo[k]??Infinity,x+op.at[k]-pad[k]));
      hi=mesh.hi.map((x,k)=>Math.max(hi[k]??-Infinity,x+op.at[k]+pad[k]));
    }
  }
  const bytes=new Uint8Array(new Float32Array(records.concat(points)).buffer);
  let text='';
  for(let i=0;i<bytes.length;i+=8192)text+=String.fromCharCode(...bytes.subarray(i,i+8192));
  return {lo,hi,procedural:true,count:0,triangles:0,surface:{count,data:btoa(text)}};
}
const axes=['tx','ty','tz'];
function suggest(){
  if($('donor').disabled||donorIndex()<0)return;
  const base=composition?.ops.at(-1)?.p||selectionBase();
  const m=meshes[composition?virtualSlot:base.mesh],n=meshes[choices[donorIndex()].p.mesh];
  const delta=m.lo.map((x,k)=>(x+m.hi[k]-n.lo[k]-n.hi[k])/2);
  if($('boolean').value==='join')delta[2]=m.hi[2]-n.lo[2]-Math.min(4,(n.hi[2]-n.lo[2])*.25);
  axes.forEach((id,i)=>$(id).value=Number(delta[i].toFixed(2)));
}
function recipe(){
  const bodies=composition.ops.map(o=>({
    mode:o.mode,history:currentDocument(o.p),at:{x:o.at[0],y:o.at[1],z:o.at[2]},
    blend:o.blend,bevel:o.bevel
  }));
  const m=meshes[virtualSlot],size=sub(m.hi,m.lo);
  const pitch=Math.max(.55,...bodies.map(b=>b.history.pitch||1),Math.max(...size)/118);
  return {pitch:Math.ceil(pitch*100)/100,bodies};
}
function showCombination(ops,refit){
  const updated=mergeProgram(ops);
  pause();cancelAnimationFrame(anim);
  if(!composition)composition={prior:parts,selected,hidden,ops:[]};
  composition.ops=ops;
  meshes[virtualSlot]=updated;
  parts=[{name:'Combination',mesh:virtualSlot,color:ops[0].p.color}];
  selected=-1;hidden=new Set();explosion=0;exploded=false;
  revision++;surfaceView.cancel();
  $('parameters').hidden=$('steps').hidden=$('original').hidden=true;
  $('comboActions').hidden=false;
  $('opList').textContent=ops.map((o,i)=>(i?o.mode==='cut'?'− ':'+ ':'')+o.label).join('  ');
  $('facts').textContent=ops.length+' bodies · Boolean preview';
  $('problem').textContent='';
  liveView.ensure();
  if(refit)fit();
  else {extent=Math.max(extent,len(sub(updated.hi,updated.lo))*1.2);draw()}
}
function abandonCombination(){
  if(!composition)return;
  ({prior:parts,selected,hidden}=composition);composition=null;
  $('comboActions').hidden=true;$('original').hidden=false;
  $('opList').textContent='';$('problem').textContent='';
  revision++;surfaceView.cancel();
}
function offerCombination(p){
  if(composition)return;
  $('composer').hidden=preview>=0||!canUse(p);
  if($('composer').hidden)return;
  if(choices[donorIndex()]?.p===p&&$('donor').options.length>1)$('donor').selectedIndex=($('donor').selectedIndex+1)%$('donor').options.length;
  suggest();
}
function operand(){
  const donor=choices[donorIndex()];
  const at=axes.map(k=>$(k).valueAsNumber),amount=$('seamSize').valueAsNumber;
  if(!at.every(v=>Number.isFinite(v)&&Math.abs(v)<=1000)||!(amount>=0&&amount<=25))throw Error('Use offsets within ±1000 mm and a finish between 0 and 25 mm.');
  return {...donor,mode:$('boolean').value,at,blend:$('joint').value==='blend'?amount:0,bevel:$('joint').value==='bevel'?amount:0};
}
let combining=false;
async function combine(replace){
  if(combining||$('donor').disabled)return;
  const ticket=request,prior=composition?.ops,p=selectionBase();
  const op=operand();
  const ops=composition?[...composition.ops]:[{p,label:item.name,at:[0,0,0],mode:'base',blend:0,bevel:0}];
  if(replace&&ops.length>1)ops.pop();
  combining=true;
  try{
    if(op.p.libraryId!=null)await hydratePart(op.p);
    if(ticket!==request||prior!==composition?.ops||selectionBase()!==p)return;
    ops.push(op);showCombination(ops,!replace);
  }finally{combining=false}
}
function applyCombination(replace){
  combine(replace).catch(e=>{$('problem').textContent=e.message});
}
$('donor').onchange=$('boolean').onchange=suggest;
$('applyPart').onclick=()=>applyCombination(false);
$('updatePart').onclick=()=>applyCombination(true);
$('downloadCombination').onclick=()=>saveDocument('Garnet-combination',recipe());
$('closeCombo').onclick=()=>{abandonCombination();liveView.ensure();refresh();historyPanel();fit()};
$('undoPart').onclick=()=>{
  if(composition.ops.length<=2)return $('closeCombo').click();
  showCombination(composition.ops.slice(0,-1),true);
  const o=composition.ops.at(-1);
  $('donorSearch').value='';filterDonors(choices.findIndex(c=>c.p===o.p));
  $('boolean').value=o.mode;
  axes.forEach((id,k)=>$(id).value=o.at[k]);
  $('joint').value=o.bevel?'bevel':'blend';$('seamSize').value=o.bevel||o.blend;
};
buildChoices();
