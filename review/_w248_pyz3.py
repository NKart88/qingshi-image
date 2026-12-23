from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
import os, tempfile
REPO=r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
EXE=os.path.join(REPO,"dist_142","QingshiImage","QingshiImage.exe")
arch=CArchiveReader(EXE)
keys=[k for k in arch.toc if "PYZ" in str(k).upper()]
print("PYZ keys:", keys)
data=arch.extract(keys[0])
if isinstance(data, tuple): data=data[-1]
tmp=os.path.join(tempfile.gettempdir(),"w248_pyz3.pyz")
open(tmp,"wb").write(data)
pyz=ZlibArchiveReader(tmp)
rootpy=[f[:-3] for f in os.listdir(REPO) if f.endswith(".py")]
print("REPO root py:", sorted(rootpy))
print("IN PYZ:", sorted([r for r in rootpy if r in pyz.toc]))
print("IN CARCHIVE:", sorted([r for r in rootpy if r in arch.toc]))
print("NEITHER:", sorted([r for r in rootpy if r not in pyz.toc and r not in arch.toc]))
print("design in pyz:", sorted([k for k in pyz.toc if k.startswith("design")]))
