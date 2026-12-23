import os,tempfile
from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
EXE=r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\dist_142\QingshiImage\QingshiImage.exe"
arch=CArchiveReader(EXE)
ks=[k for k in arch.toc if "app" in str(k).lower() or "PYZ" in str(k).upper() or "script" in str(k).lower()]
print("CARCH keys:", ks[:30])
k=[k for k in arch.toc if "PYZ" in str(k).upper()][0]
d=arch.extract(k)
if isinstance(d,tuple): d=d[-1]
tmp=os.path.join(tempfile.gettempdir(),"w248p.pyz"); open(tmp,"wb").write(d)
pyz=ZlibArchiveReader(tmp)
for m in ["app","app.py","main","__main__"]:
    try:
        o=pyz.extract(m, raw=True); print("PYZ has",m,len(o))
    except Exception as e: print("PYZ no",m,repr(e)[:80])
print("PYZ top-level names containing app:", [n for n in pyz.toc if "app" in n.lower()][:20])
