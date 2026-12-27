from pathlib import Path
import shutil,subprocess,tempfile,sys
here=Path(__file__).resolve().parent
source=here.parent.parent
target=Path(sys.argv[1]).resolve()
if target.exists():
 raise FileExistsError("Choose a new preview filename")
with tempfile.TemporaryDirectory(prefix="garnet-preview-") as handle:
 root=Path(handle)
 shutil.copy2(source/"package.blood",root/"package.blood")
 for path in (source/"src").rglob("*.blood"):
  if path.is_file():shutil.copy2(path,root/path.name)
 shutil.copy2(here/"blend_preview.blood.txt",root/"blend_preview.blood")
 path=root/'prism.blood'
 key='pub fn blend_query(s:BlendBody,cmd:str,points:[XYZ],tol:f64) -> str fails {RectError} {'
 text=path.read_text()
 if text.count(key)!=1:raise RuntimeError("Expected one blend_query in prism.blood")
 path.write_text(text.replace(key,key+'\n    if cmd=="mesh" && (try gpv_mesh(s)) is .Ok(mesh) {return move mesh}'))
 subprocess.run(['blood','build','--dev','garnet.main','-o',str(target)],cwd=root,check=True)
