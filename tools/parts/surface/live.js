// Keep view-dependent work on the GPU. The worker runs only when a shape
// changes. While it runs we keep the last complete vertex buffer in motion.
const wasmBytes=Uint8Array.from(atob('@@WASM@@'),c=>c.charCodeAt(0));
function geometryWorker(){
  let api;
  onmessage=({data:q})=>{
    try{
      if(q.init){
        api=new WebAssembly.Instance(q.init,{env:{angleOf:Math.atan2}}).exports;
        return;
      }
      const t=performance.now();
      const a=new Float32Array(api.memory.buffer,api.input(),q.raw.length);
      a.set(q.raw);
      for(const [k,v] of q.edits)a[k]=v;
      if(!api.setup(q.count,a.length))throw Error('Could not resolve edit');
      api.partition(q.tile,q.tiles);
      const length=api.mesh(...q.lo,...q.hi,q.res);
      if(length<0)throw Error('No interactive mesh');
      const vertices=api.memory.buffer.slice(api.vertices(),api.vertices()+24*api.vertexCount());
      const indices=api.memory.buffer.slice(api.indices(),api.indices()+4*length);
      postMessage({vertices,indices,tile:q.tile,ms:performance.now()-t},[vertices,indices]);
    }catch(e){postMessage({error:e.message})}
  };
}
const liveView=(()=>{
  const cache=new Map(),stats={builds:0,compute:0,latency:0};
  let job,disabled=false;
  const pool=[];
  function begin(){
    const url=URL.createObjectURL(new Blob(['('+geometryWorker.toString()+')()'],{type:'text/javascript'}));
    const cores=navigator.hardwareConcurrency||4;
    const tiles=cores>=12?8:cores>=6?4:cores>=3?2:1;
    try{
      const init=new WebAssembly.Module(wasmBytes);
      for(let i=0;i<tiles;i++){
        const worker=new Worker(url);
        worker.postMessage({init});
        worker.onmessage=complete;
        worker.onerror=e=>{disabled=true;job=null;surfaceView.prepared();console.warn(e.message)};
        pool.push(worker);
      }
    }finally{URL.revokeObjectURL(url)}
  }
  function release(live){
    if(live.texture)gl.deleteTexture(live.texture);
    for(const tile of live.tiles){
      gl.deleteVertexArray(tile.vao);gl.deleteBuffer(tile.v);gl.deleteBuffer(tile.i);
    }
  }
  function complete({data:r}){
    if(!job)return;
    if(r.error)job.error=r.error;
    else job.tiles[r.tile]=r;
    if(--job.remaining)return;
    const {p,edits,start,tiles,error,cell}=job;job=null;
    if(!parts.includes(p)){ensure();return}
    if(error||tiles.every(tile=>!tile.indices.byteLength)){
      p.failed=edits;
      if(cache.has(p)){release(cache.get(p));cache.delete(p)}
      console.warn(error||'Empty surface');
    }else{
      const live=cache.get(p)||{tiles:[]};
      cache.delete(p);cache.set(p,live);
      for(const [k,r] of tiles.entries()){
        const t=live.tiles[k]??={vao:gl.createVertexArray(),v:gl.createBuffer(),i:gl.createBuffer()};
        t.length=r.indices.byteLength/4;
        if(!t.length)continue;
        gl.bindVertexArray(t.vao);gl.bindBuffer(gl.ARRAY_BUFFER,t.v);
        gl.bufferData(gl.ARRAY_BUFFER,r.vertices,gl.DYNAMIC_DRAW);
        for(let i=0;i<2;i++){
          gl.enableVertexAttribArray(i);
          gl.vertexAttribPointer(i,3,gl.FLOAT,false,24,i*12);
        }
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,t.i);
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,r.indices,gl.DYNAMIC_DRAW);
      }
      gl.bindVertexArray(null);
      live.edits=edits;live.cell=cell;
      prepareNormals(live,meshes[p.mesh]);
      stats.builds++;stats.compute=Math.max(...tiles.map(t=>t.ms));stats.latency=performance.now()-start;
      if(cache.size>Math.max(10,parts.length)){
        for(const [k,v] of cache)if(!parts.includes(k)){
          release(v);cache.delete(k);break;
        }
      }
    }
    ensure();scheduleDraw();
  }
  function needs(p){
    const m=meshes[p.mesh];
    return p.edits?.size||m.procedural||(parts.length===1&&m.sampled&&m.surface);
  }
  function dirty(p){
    const edits=p.edits||null;
    return needs(p)&&cache.get(p)?.edits!==edits&&p.failed!==edits;
  }
  function pending(){return !disabled&&parts.some(dirty)}
  // Called only by model/feature changes and by completion of queued work.
  function ensure(){
    surfaceView.prepared();
    if(disabled||job)return;
    for(const p of parts){
      if(!dirty(p))continue;
      const m=meshes[p.mesh],edits=p.edits||null;
      if(!m.surface)continue;
      if(!pool.length)begin();
      const raw=m.raw??=new Float32Array(Uint8Array.from(atob(m.surface.data),c=>c.charCodeAt(0)).buffer);
      job={p,edits,tiles:[],remaining:pool.length,start:performance.now()};
      const extra=padding(p),lo=sub(m.lo,extra),hi=add(m.hi,extra);
      const res=p.changes?.size ? 96 : p.libraryId!=null ? libraryDensity(lo,hi) : 116;
      job.cell=Math.max(...sub(hi,lo))/res;
      for(const [tile,worker] of pool.entries())worker.postMessage({
        tile,tiles:pool.length,raw,count:m.surface.count,lo,hi,edits:[...(edits||[])],res
      });
      return;
    }
  }
  function padding(p){
    const m=meshes[p.mesh];
    const padding=[0,0,0];
    // Chamfer datums can move a whole subtree, including its far end.
    for(const [i,value] of p.changes||[]){
      const c=m.surface.controls[i];
      const delta=[0,0,0];
      for(const [k,,s] of c.motion)delta[k%36]=Math.max(delta[k%36],Math.abs((value-c.value)*s));
      padding.forEach((_,a)=>padding[a]+=delta[a]);
    }
    return padding;
  }
  function get(p){return needs(p)?cache.get(p):null}
  function paint(m,p,span,offset,center,delta,thumb=false){
    const live=!thumb&&get(p);
    if(live){
      gl.uniform3f(span,1,1,1);gl.uniform3fv(offset,sub(delta,center));
      for(const t of live.tiles)if(t.length){
        gl.bindVertexArray(t.vao);gl.drawElements(gl.TRIANGLES,t.length,gl.UNSIGNED_INT,0);
      }
    }else if(m.vao){
      gl.uniform3fv(span,sub(m.hi,m.lo));gl.uniform3fv(offset,add(sub(m.lo,center),delta));
      gl.bindVertexArray(m.vao);gl.drawArrays(gl.TRIANGLES,0,m.triangles*3);
    }
  }
  function prepareNormals(live,m){
    live.analytic=false;
    if(m.surface.count>96||m.raw.length>36*m.surface.count+4*1900)return;
    const rows=Math.ceil(m.raw.length/1024);
    const data=new Float32Array(rows*1024);
    data.set(m.raw);
    for(const [k,v] of live.edits||[])data[k]=v;
    for(let i=0;i<m.surface.count;i++)if(data[36*i+12]>4)return;
    live.analytic=true;
    gl.activeTexture(gl.TEXTURE3);
    gl.bindTexture(gl.TEXTURE_2D,live.texture??=gl.createTexture());
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA32F,256,rows,0,gl.RGBA,gl.FLOAT,data);
    gl.activeTexture(gl.TEXTURE0);
  }
  function normals(g,m,p,skip=false){
    const live=!skip&&get(p);
    if(live?.analytic){
      gl.activeTexture(gl.TEXTURE3);
      gl.bindTexture(gl.TEXTURE_2D,live.texture);
      gl.uniform1i(g.tools,3);
      gl.activeTexture(gl.TEXTURE0);
    }
    gl.uniform1i(g.toolCount,live?.analytic?m.surface.count:0);
  }
  return {ensure,pending,paint,get,stats,padding,normals};
})();
