// Allocate a bounded 3D sample grid once per library solid. A long header
// needs more divisions along its length to resolve the smaller branches.
// The lattice includes a six-sample guard in each direction.
function libraryDensity(lo,hi){
  const span=hi.map((v,i)=>v-lo[i]), size=Math.max(...span);
  for(let n=208;n>116;n-=4){
    if(span.reduce((a,d)=>a*(Math.ceil(n*d/size)+6),1)<=2150000)return n;
  }
  return 116;
}
if(typeof module!=='undefined')module.exports=libraryDensity;
