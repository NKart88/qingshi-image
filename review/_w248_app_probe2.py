from PyInstaller.archive.readers import CArchiveReader
import marshal, codecs
EXE=r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\dist_142\QingshiImage\QingshiImage.exe"
arch=CArchiveReader(EXE)
d=arch.extract("app")
print("type", type(d), "len", len(d) if hasattr(d,"__len__") else "")
if isinstance(d, (bytes, bytearray)):
    print("head", bytes(d[:16]))
    for what, fn in (("marshal", marshal.loads),):
        try:
            o=fn(bytes(d)); print(what, "->", type(o), getattr(o,"co_name",None)); break
        except Exception as e: print(what, "fail", repr(e)[:120])
print("toc entry:", arch.toc.get("app"))
