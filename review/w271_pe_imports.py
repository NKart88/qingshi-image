import os, struct, sys
from pathlib import Path

def imports_of(path):
    try:
        data = Path(path).read_bytes()
        if data[:2] != b"MZ": return []
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe+4] != b"PE\0\0": return []
        nsec = struct.unpack_from("<H", data, pe+6)[0]
        optsz = struct.unpack_from("<H", data, pe+20)[0]
        opt = pe+24
        magic = struct.unpack_from("<H", data, opt)[0]
        dd = opt + (112 if magic == 0x20b else 96)
        imp_rva = struct.unpack_from("<I", data, dd+8)[0]
        secs = []
        so = opt + optsz
        for i in range(nsec):
            name = data[so+i*40:so+i*40+8].rstrip(b"\0")
            vsize = struct.unpack_from("<I", data, so+i*40+8)[0]
            va = struct.unpack_from("<I", data, so+i*40+12)[0]
            rsz = struct.unpack_from("<I", data, so+i*40+16)[0]
            raw = struct.unpack_from("<I", data, so+i*40+20)[0]
            secs.append((va, vsize, raw, rsz))
        def off(rva):
            for va, vsize, raw, rsz in secs:
                if va <= rva < va + max(vsize, rsz):
                    return raw + (rva - va)
            return None
        if not imp_rva: return []
        o = off(imp_rva)
        out = []
        while o is not None:
            rva, ts, fwd, name_rva, first = struct.unpack_from("<IIIII", data, o)
            if not name_rva: break
            no = off(name_rva)
            if no is None: break
            end = data.index(b"\0", no)
            out.append(data[no:end].decode("ascii", "replace"))
            o += 20
        return out
    except Exception:
        return []

root = sys.argv[1]
targets = sys.argv[2:]
names = []
for dirpath, _, files in os.walk(root):
    for f in files:
        p = os.path.join(dirpath, f)
        if f.lower().endswith((".dll", ".pyd", ".exe")):
            im = imports_of(p)
            hits = sorted({x for x in im if any(t.lower() in x.lower() for t in targets)})
            if hits:
                names.append((os.path.relpath(p, root), hits))
for rel, hits in names:
    print(rel, "->", ", ".join(hits))
print("TOTAL", len(names))
