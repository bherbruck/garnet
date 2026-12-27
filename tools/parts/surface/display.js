// Workers render the current construction directly. Only a complete frame
// for the latest camera and parameter revision can replace the preview.
function surfaceWorker(){
  let api;
  const cache=new Map();
  onmessage=({data:q})=>{
    try{
      if(q.init){
        api=new WebAssembly.Instance(new WebAssembly.Module(q.init),{env:{angleOf:Math.atan2}}).exports;
        return;
      }
      const {w,h,k,y0,y1,items,rot}=q;
      const frames=[],transfer=[];
      for(let layer=0;layer<(q.wire?4:1);layer++){
      const rear=layer===3;
      if(layer>0&&!rear)api.peel();
      else if(!api.begin(w,h,y0,y1,1/k))throw Error('Surface viewport is too large');
      const input=api.input(),memory=api.memory.buffer;
      for(const p of items){
        if(p.box[1]>=y1||p.box[3]<=y0)continue;
        if(p.plan&&!layer){
          const bytes=Uint8Array.from(atob(p.plan.data),v=>v.charCodeAt(0));
          cache.set(p.mesh,{bytes,count:p.plan.count});
        }
        const spec=cache.get(p.mesh);
        if(!spec)throw Error('Surface program missing');
        new Uint8Array(memory,input,spec.bytes.length).set(spec.bytes);
        const floats=new Float32Array(memory,input,spec.bytes.length/4);
        for(const [offset,value] of p.edit)floats[offset]=value;
        if(!api.setup(spec.count,spec.bytes.length/4))throw Error('Unsupported surface program');
        new Float32Array(memory,input,12).set([...rot,...p.center]);
        if(rear){
          const v=new Float32Array(memory,input,12);
          for(let j=6;j<9;j++)v[j]*=-1;
          api.draw(p.index+1,...p.box.slice(0,4),-p.box[5],-p.box[4]);
        }else api.draw(p.index+1,...p.box);
      }
      const size=(y1-y0)*w*4;
      const pixels=memory.slice(api.output(),api.output()+size);
      const depth=memory.slice(api.zbuffer(),api.zbuffer()+size);
      frames.push({pixels,depth});transfer.push(pixels,depth);
      }
      postMessage({id:q.id,y0,y1,frames},transfer);
    }catch(e){postMessage({error:e.message})}
  };
}
const surfaceView=(()=>{
  let previewKey='',lastOwner='',pool=[],serial=0,timer=0,key='',ready='',failed=false,job=null,shader=null,latest=null;
  const hud=$('surfaceState');
  function state(text){hud.textContent=text;hud.hidden=!text;hud.dataset.ready=String(!!ready&&ready===key)}
  function disable(e){
    failed=true;pool.forEach(w=>w.terminate());pool=[];job=null;clearTimeout(timer);
    state('Mesh preview');console.warn('Surface renderer unavailable',e);
  }
  function start(){
    const code=Uint8Array.from(atob('@@WASM@@'),c=>c.charCodeAt(0));
    const url=URL.createObjectURL(new Blob(['('+surfaceWorker.toString()+')()'],{type:'text/javascript'}));
    try{
      const count=Math.min(6,Math.max(1,(navigator.hardwareConcurrency||4)-1));
      for(let j=0;j<count;j++){
        const worker=new Worker(url);
        worker.postMessage({init:code});worker.seen=new Set();
        worker.onmessage=({data:q})=>{
          if(q.error){disable(q.error);return}
          if(!job||q.id!==job.id)return;
          if(q.id===serial||(job.fast&&job.owner===lastOwner)){
            q.frames.forEach(({pixels,depth},j)=>{
              job.frames[j].pixels.set(new Uint8Array(pixels),q.y0*job.w*4);
              job.frames[j].depth.set(new Float32Array(depth),q.y0*job.w);
            });
          }
          if(--job.remaining)return;
          const result=job;job=null;
          if(result.id===serial||(result.fast&&result.owner===lastOwner)){
            try{
              if(!shader)shader=makeSurfaceShader();
              shader.upload(result);previewKey=result.owner;
              if(!result.fast){ready=key;state('Surface')}
              else ready='';
              draw();
            }catch(e){disable(e)}
          }
          submit();
        };
        worker.onerror=e=>disable(e.message);
        pool.push(worker);
      }
    }finally{URL.revokeObjectURL(url)}
  }
  function submit(){
    if(!latest||job||timer||failed)return;
    try{
      if(!pool.length)start();
      const q=latest;latest=null;
      const {w,h}=q;
      const n=Math.min(h,pool.length);
      job={w,h,fast:q.fast,owner:q.owner,k:q.k,id:q.id,remaining:n,frames:Array.from({length:q.wire?4:1},()=>({pixels:new Uint8Array(w*h*4),depth:new Float32Array(w*h)}))};
      for(let i=0;i<n;i++){
        const worker=pool[i];
        const y0=Math.floor(h*i/n),y1=Math.floor(h*(i+1)/n);
        const items=q.items.map(p=>{
          if((worker.seen.has(p.mesh)&&p.mesh!==virtualSlot)||p.box[1]>=y1||p.box[3]<=y0)return p;
          worker.seen.add(p.mesh);
          return {...p,plan:meshes[p.mesh].surface};
        });
        worker.postMessage({...q,items,y0,y1});
      }
    }catch(e){disable(e)}
  }
  function show(rot,pixels,w,h){
    if(failed)return null;
    const direct=!!composition||parts.some(p=>p.edits?.size||meshes[p.mesh].procedural);
    lastOwner=[request,mode===3,!!composition].join('|');
    const next=[request,revision,mode===3,w,h,scale,zoom,dx,dy,...angle,...origin,explosion,...hidden].join('|');
    if(key!==next){
      key=next;serial++;latest=null;clearTimeout(timer);timer=0;
      const items=[];
      if(parts.length>32||parts.some(p=>!meshes[p.mesh].surface)){state('Mesh preview');return null}
      const center=add(origin,add(mul(rot[0],-dx/(scale*zoom)),mul(rot[1],dy/(scale*zoom))));
      for(let index=0;index<parts.length;index++){
        if(hidden.has(index))continue;
        const p=parts[index],mesh=p.mesh,m=meshes[mesh],local=sub(center,mul(p.explode||[0,0,0],explosion));
        const c=sub(mul(add(m.lo,m.hi),.5),local),half=mul(sub(m.hi,m.lo),.5);
        const [x,y,z]=rot.map(r=>dot(c,r));
        const [a,b,d]=rot.map(r=>dot(half,r.map(Math.abs))+2);
        const box=[Math.floor(w/2+(x-a)*pixels),Math.floor(h/2-(y+b)*pixels),
                   Math.ceil(w/2+(x+a)*pixels),Math.ceil(h/2-(y-b)*pixels),z+d,z-d];
        if(box[2]>0&&box[0]<w&&box[3]>0&&box[1]<h)items.push({mesh,index,center:local,box,edit:[...(p.edits||[])]});
      }
      const full={w,h,wire:mode===3,k:pixels,rot:rot.flat(),items,id:serial,owner:lastOwner};
      if(direct){
        const ratio=Math.min(1,Math.sqrt((mode===3?40000:100000)/(w*h)));
        latest={...full,fast:true,w:Math.max(1,Math.round(w*ratio)),h:Math.max(1,Math.round(h*ratio)),
          k:pixels*ratio,items:items.map(item=>({...item,box:item.box.map((v,i)=>i>3?v:i<2?Math.floor(v*ratio):Math.ceil(v*ratio))}))};
        submit();
      }
      state('Refining');
      timer=setTimeout(()=>{timer=0;latest=full;submit()},direct?160:100);
    }
    return ready===next||(direct&&previewKey===lastOwner)?shader:null;
  }
  return {show};
})();
function makeSurfaceShader(){
  const pass=gl.createProgram();
  const compile=(kind,code)=>{
    const s=gl.createShader(kind);
    gl.shaderSource(s,'#version 300 es\nprecision highp float;precision highp int;\n'+code);
    gl.compileShader(s);
    if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(pass,s);gl.deleteShader(s);
  };
  compile(gl.VERTEX_SHADER,`void main(){
    vec2 a=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    gl_Position=vec4(a*2.-1.,0.,1.);
  }`);
  compile(gl.FRAGMENT_SHADER,`
    uniform highp sampler2D normals,depths;
    uniform vec3 inks[32];
    uniform float zScale;uniform vec2 viewport;
    uniform int focus;
    uniform bool picking,ink;
    layout(location=0) out vec4 surface;
    layout(location=1) out vec4 material;
    void main(){
      ivec2 p=ivec2(gl_FragCoord.xy*vec2(textureSize(normals,0))/viewport);p.y=textureSize(normals,0).y-1-p.y;
      ivec4 c=ivec4(texelFetch(normals,p,0)*255.+.5);
      if(c.a==0)discard;
      gl_FragDepth=.5-zScale*texelFetch(depths,p,0).r;
      if(picking){surface=vec4(0.,0.,float(c.a)/255.,1.);return;}
      vec2 a=(vec2(c.r+256*(c.g&15),c.g/16+c.b*16)-2048.)/2047.;
      vec3 n=normalize(vec3(a,max(0.,1.-abs(a.x)-abs(a.y))));
      vec3 base=inks[c.a-1];
      float selected=focus<0?0.:(c.a==focus+1?1.:-1.);
      @@SHADE@@
      material=vec4(rgb,1.);
      surface=ink?vec4(n*.5+.5,float(c.a)/255.):material;
    }`);
  gl.linkProgram(pass);
  if(!gl.getProgramParameter(pass,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(pass));
  const textures=[],vao=gl.createVertexArray();
  let active=0;
  const loc=name=>gl.getUniformLocation(pass,name);
  function bind(i){
    gl.activeTexture(gl.TEXTURE0+i);gl.bindTexture(gl.TEXTURE_2D,textures[active+i]??=gl.createTexture());
  }
  function upload(frame){
    frame.frames.forEach((image,index)=>{
    active=index*2;
    for(let i=0;i<2;i++){
      bind(i);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
      gl.texImage2D(gl.TEXTURE_2D,0,i?gl.R32F:gl.RGBA8,frame.w,frame.h,0,
        i?gl.RED:gl.RGBA,i?gl.FLOAT:gl.UNSIGNED_BYTE,i?image.depth:image.pixels);
    }
    });
    gl.activeTexture(gl.TEXTURE0);
  }
  function paint(pick,ink,layer=0){
    active=layer*2;
    gl.useProgram(pass);gl.bindVertexArray(vao);
    gl.viewport(0,0,canvas.width,canvas.height);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    bind(1);bind(0);gl.uniform2f(loc('viewport'),canvas.width,canvas.height);
    gl.uniform1i(loc('normals'),0);gl.uniform1i(loc('depths'),1);gl.uniform1f(loc('zScale'),(layer===3?-.39:.39)/extent);
    gl.uniform1i(loc('picking'),pick);gl.uniform1i(loc('ink'),ink);gl.uniform1i(loc('focus'),selected);
    gl.uniform3fv(loc('inks[0]'),parts.flatMap(p=>[1,3,5].map(j=>parseInt(p.color.slice(j,j+2),16)/255)));
    gl.drawArrays(gl.TRIANGLES,0,3);
    gl.useProgram(program);gl.bindVertexArray(null);
  }
  return {paint,upload};
}
