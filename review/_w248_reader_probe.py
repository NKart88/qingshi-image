import os, sys, tempfile, types
from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
EXE=r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\dist_141\QingshiImage\QingshiImage.exe"
arch=CArchiveReader(EXE)
keys=[k for k in arch.toc if "PYZ" in str(k).upper()]
data=arch.extract(keys[0])
if isinstance(data,tuple): data=data[-1]
tmp=os.path.join(tempfile.gettempdir(),"probe141.pyz")
open(tmp,"wb").write(data)
pyz=ZlibArchiveReader(tmp)
print("pyz keys sample:", list(pyz.toc.keys())[:10] if hasattr(pyz,"toc") else "no toc")
o=pyz.extract("brand")
print("type",type(o))
try:
    print("brand VERSION present:", "1.4.1" in (o if isinstance(o,str) else str(o)))
except Exception as e: print(e)
o2=pyz.extract("brand", raw=True)
print("raw type", type(o2), len(o2) if hasattr(o2,'__len__') else '')
try:
    import marshal
    co=marshal.loads(o2)
    print("code", type(co), co.co_name if hasattr(co,'co_name') else '')
except Exception as e: print("marshal fail", repr(e), o2[:20])
