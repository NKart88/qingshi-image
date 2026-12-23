# -*- coding: utf-8 -*-
import os, random, tempfile
from PIL import Image
import core

d = tempfile.mkdtemp(prefix="pdftest_")
random.seed(1)

def mk(name, w, h):
    p = os.path.join(d, name)
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(0, h, 7):
        for x in range(0, w, 7):
            c = (random.randint(0,255), random.randint(0,255), random.randint(0,255))
            for yy in range(y, min(y+7,h)):
                for xx in range(x, min(x+7,w)):
                    px[xx,yy] = c
    im.save(p, "PNG")
    return p

a = mk("a.png", 1200, 900)
b = mk("b.png", 800, 1200)
c = mk("c.png", 600, 600)

r = core.run_job(core.JobSpec(src=a, dst=os.path.join(d,"one.pdf"), target="pdf"))
print("单图PDF:", r.dst_size, r.width, r.height, r.message, "页数=", core.pdf_page_count(r.dst))

r2 = core.images_to_pdf([a,b], os.path.join(d,"multi.pdf"))
print("合并PDF:", r2.dst_size, r2.message, "页数=", core.pdf_page_count(r2.dst))

r3 = core.images_to_pdf([a,b,c], os.path.join(d,"a4.pdf"), page_size="a4")
print("A4 PDF:", r3.dst_size, r3.message, "页数=", core.pdf_page_count(r3.dst))

r4 = core.images_to_pdf([a,b], os.path.join(d,"exact.pdf"), page_size="a4", page_mode="exact")
print("exact PDF:", r4.dst_size, r4.message, "页数=", core.pdf_page_count(r4.dst))

t = os.path.join(d,"t.png")
Image.new("RGBA",(500,400),(255,0,0,128)).save(t)
r5 = core.images_to_pdf([t], os.path.join(d,"alpha.pdf"))
print("透明PDF:", r5.dst_size, r5.message, "页数=", core.pdf_page_count(r5.dst))

print("DIR", d)
