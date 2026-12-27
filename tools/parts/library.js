// Archive contains metadata and one separately deflated model per entry.
// Mesh indices stay stable across edits, navigation and operand selection.
const library=@@LIBRARY@@;
const originalCount=items.length;
for(const [libraryId,entry] of library.entries()){
  const {name,description,camera,family,color,lo,hi,genus,thumb}=entry;
  const part={name,color,libraryId,mesh:meshes.length,explode:[0,0,0]};
  meshes.push({lo,hi,procedural:true});
  items.push({name,description,camera,family,thumb,genus,parts:[part],steps:[]});
}

async function hydratePart(p){
  const m=meshes[p.mesh];
  if(m.surface)return;
  if(!m.pending){
    m.pending=(async()=>{
      const raw=atob(library[p.libraryId].payload);
      const bytes=Uint8Array.from(raw,ch=>ch.charCodeAt(0));
      const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate'));
      const {mesh,history}=await new Response(stream).json();
      if(!mesh?.surface||!history?.features)throw Error('Missing design data for '+p.name);
      recipes.set(p,history);
      p.history=true;
      Object.assign(m,mesh,{procedural:true});
    })().catch(e=>{delete m.pending;throw e});
  }
  return m.pending;
}

const normalizeText=text=>text.normalize('NFKD').toLowerCase()
  .replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,' ').trim();
const searchTerms=text=>normalizeText(text).split(/\s+/).filter(Boolean);
const designCount=n=>n.toLocaleString('en-US');
const designFamily=m=>m.family||'Studio originals';
const designLabels=items.map((m,i)=>normalizeText([m.name,designFamily(m),m.description,
  m.parts.length>1?'assembly':'single body',...m.parts.map(p=>p.name)].join(' ')));
const browseDialog=$('browseDialog'),browseGrid=$('browseGrid');
const browseSearch=$('browseSearch'),browseFamily=$('browseFamily');
const pageSize=20;
let browseResults=[],browsePage=0,activeShelf,requestedDesign=0;

function requestedIndex(){
  const match=/^#design\/(\d+)$/i.exec(location.hash);
  if(match&&+match[1]>=1&&+match[1]<=items.length)return +match[1]-1;
  return Math.max(0,items.findIndex(m=>m.name.toLowerCase().split(' ')[0]===location.hash.slice(1)));
}

function markDesign(i){
  requestedDesign=i;
  const el=$('shelf').children[i];
  if(activeShelf!==el){
    activeShelf?.classList.remove('active');
    activeShelf?.removeAttribute('aria-current');
    el.classList.add('active');
    el.setAttribute('aria-current','true');
    activeShelf=el;
    el.scrollIntoView({block:'nearest',inline:'nearest'});
  }
  const hash='#design/'+(i+1);
  if(location.hash!==hash){
    try{if(!location.hash||requestedIndex()===i)window.history.replaceState(null,'',hash);else window.history.pushState(null,'',hash)}
    catch{location.hash=hash}
  }
}

function requestDesign(i){
  requestedDesign=i;
  return openModel(i);
}

function showPage(page){
  const count=browseResults.length,pages=Math.ceil(count/pageSize);
  browsePage=Math.max(0,Math.min(pages-1,page));
  const start=browsePage*pageSize,end=Math.min(count,start+pageSize);
  $('matchCount').textContent=count?
    designCount(start+1)+'–'+designCount(end)+' of '+designCount(count)+(count===1?' design':' designs'):
    'No matches';
  $('browseReset').hidden=!browseSearch.value&&!browseFamily.value;
  $('browsePrev').disabled=browsePage===0;
  $('browseNext').disabled=browsePage>=pages-1;
  $('browsePage').replaceChildren();
  for(let n=0;n<pages;n++)$('browsePage').add(new Option('Page '+(n+1)+' of '+pages,n));
  $('browsePage').disabled=!count;
  $('browsePage').selectedIndex=browsePage;
  browseGrid.replaceChildren();
  browseGrid.scrollTop=0;
  if(!count){
    const empty=document.createElement('div');
    empty.id='browseEmpty';
    empty.innerHTML='<b>No designs found</b>Try a shorter search or clear the family filter.';
    browseGrid.append(empty);
  }
  for(const i of browseResults.slice(start,end)){
    const m=items[i];
    const card=button(browseGrid,()=>{browseDialog.close();requestDesign(i)});
    card.className='design';
    card.title=m.description||m.name;
    card.dataset.index=i;
    if(i===index)card.setAttribute('aria-current','true');
    const img=new Image(),frame=document.createElement('picture');
    const family=document.createElement('small'),name=document.createElement('b'),number=document.createElement('i');
    img.alt='';img.decoding='async';
    if(m.thumb)img.src=m.thumb;
    name.textContent=m.name;
    number.textContent=i===index?'Current':String(i+1).padStart(3,'0');
    family.textContent=designFamily(m);
    frame.append(img,number);card.append(frame,family,name);
  }
}
function searchLibrary(page=0){
  const family=browseFamily.value;
  const terms=searchTerms(browseSearch.value);
  const numbered=/^#(?:design\/)?(\d+)$/i.exec(browseSearch.value.trim());
  browseResults=[];
  items.forEach((m,i)=>{
    if(family&&designFamily(m)!==family)return;
    const matched=numbered?i+1===+numbered[1]:
      terms.every(q=>designLabels[i].includes(q)||String(i+1)===q);
    if(matched)browseResults.push(i);
  });
  showPage(page);
}
function currentPage(){
  browseSearch.value='';browseFamily.value='';
  searchLibrary(Math.floor(index/pageSize));
  const active=browseGrid.querySelector('[aria-current]');
  if(active)active.scrollIntoView({block:'nearest'});
}
function openLibrary(){
  pause();
  browseDialog.showModal();
  if(!browseSearch.value&&!browseFamily.value)currentPage();
  else searchLibrary(browsePage);
  browseSearch.focus();browseSearch.select();
}
function thumbnailReady(i,src){
  items[i].thumb=src;
  $('shelf').children[i].querySelector('img').src=src;
  const card=browseGrid.querySelector('[data-index="'+i+'"] img');
  if(card)card.src=src;
}

function prepareLibrary(){
  const frequencies=new Map();
  for(const m of items){
    const family=designFamily(m);
    frequencies.set(family,(frequencies.get(family)||0)+1);
  }
  for(const family of [...frequencies.keys()].sort((a,b)=>a.localeCompare(b))){
    browseFamily.add(new Option(family+' ('+designCount(frequencies.get(family))+')',family));
  }
  $('browseLabel').textContent='Browse '+designCount(items.length);
  $('browse').onclick=openLibrary;
  $('browseClose').onclick=()=>browseDialog.close();
  browseDialog.onclick=e=>{
    if(e.target!==browseDialog)return;
    const b=browseDialog.getBoundingClientRect();
    if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)browseDialog.close();
  };
  browseSearch.oninput=browseFamily.onchange=()=>searchLibrary();
  $('browseReset').onclick=()=>{
    browseSearch.value='';browseFamily.value='';searchLibrary();browseSearch.focus();
  };
  $('browseCurrent').onclick=currentPage;
  $('browsePrev').onclick=()=>showPage(browsePage-1);
  $('browseNext').onclick=()=>showPage(browsePage+1);
  $('browsePage').onchange=()=>showPage(+$('browsePage').value);
  browseDialog.onkeydown=e=>{
    if(e.target===browseSearch&&e.key==='Enter'&&!e.isComposing){
      e.preventDefault();browseGrid.querySelector('button')?.click();
    }
    if(e.target.tagName!=='SELECT'&&(e.key==='PageDown'||e.key==='PageUp')){
      e.preventDefault();showPage(browsePage+(e.key==='PageDown'?1:-1));
    }
  };
  const observer=new IntersectionObserver(entries=>{
    for(const {target,isIntersecting} of entries)if(isIntersecting){
      target.src=items[+target.dataset.index].thumb;
      observer.unobserve(target);
    }
  },{root:$('shelf'),rootMargin:'0px 300px'});
  const fragment=document.createDocumentFragment();
  items.forEach((m,i)=>{
    const b=button(fragment,()=>requestDesign(i));
    const image=new Image(),name=document.createElement('span'),number=document.createElement('small');
    image.alt='';image.decoding='async';
    name.textContent=m.name;
    number.textContent=String(i+1).padStart(3,'0');
    name.prepend(number);b.append(image,name);
    if(m.thumb){image.dataset.index=i;observer.observe(image)}
    if(i>=originalCount)return;
    const bounds=box(m.parts);
    m.parts.forEach((p,j)=>{
      if(p.explode)return;
      const d=sub(box([p]).center,bounds.center),l=len(d),r=len(bounds.size);
      p.explode=l>1e-5*r?mul(d,.36*r/l):[0,0,(j-(m.parts.length-1)/2)*r*.35];
    });
  });
  $('shelf').append(fragment);
  window.addEventListener('hashchange',()=>{
    const n=requestedIndex();
    if(n!==requestedDesign){
      if(browseDialog.open)browseDialog.close();
      requestDesign(n);
    }
  });
}
