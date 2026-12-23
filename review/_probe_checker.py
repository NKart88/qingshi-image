import sys, os, tempfile
sys.path.insert(0, os.getcwd())
import checker
from PIL import Image
import numpy as np
d = tempfile.mkdtemp(prefix="chk_")
def mk(name, size, bg=(255,255,255), mode="RGB", center=(120,60,30), box=(0.25,0.25,0.75,0.75)):
    w, h = size
    im = Image.new(mode, size, bg)
    if mode in ("RGB", "RGBA"):
        from PIL import ImageDraw
        dr = ImageDraw.Draw(im)
        x0, y0, x1, y1 = int(w*box[0]), int(h*box[1]), int(w*box[2]), int(h*box[3])
        dr.rectangle([x0, y0, x1, y1], fill=center if mode=="RGB" else center+(255,))
    p = os.path.join(d, name)
    im.save(p)
    return p
# 1. pure PNG white 800
p = mk("pure.png", (800, 800))
print("pure", checker.check_image(p)["verdict"], checker.check_image(p)["white"]["value"], checker.check_image(p)["long_edge"]["status"])
# 2. JPEG noise white (add ±3 random noise on white border)
im = Image.new("RGB", (1600, 1600), (255,255,255))
arr = np.asarray(im).astype(np.int16)
rng = np.random.default_rng(0)
noise = rng.integers(-4, 5, size=arr.shape)
arr2 = np.clip(arr + noise, 0, 255).astype(np.uint8)
im2 = Image.fromarray(arr2)
from PIL import ImageDraw
ImageDraw.Draw(im2).rectangle([400,400,1200,1200], fill=(100,80,60))
p2 = os.path.join(d, "jpeg_noise.jpg"); im2.save(p2, quality=88)
r = checker.check_image(p2)
print("jpeg noise", r["verdict"], round(r["white"]["value"],4), r["white"]["status"])
# 3. transparent PNG white edge (alpha 0 border), white bg composite
im3 = Image.new("RGBA", (800,800), (0,0,0,0))
ImageDraw.Draw(im3).rectangle([200,200,600,600], fill=(90,70,50,255))
p3 = os.path.join(d, "alpha.png"); im3.save(p3)
r3 = checker.check_image(p3)
print("alpha", r3["verdict"], round(r3["white"]["value"],4), r3["white"]["status"])
# 4. non-white grey border -> FAIL white
im4 = Image.new("RGB", (800,800), (200,200,200)); ImageDraw.Draw(im4).rectangle([200,200,600,600], fill=(90,70,50))
p4 = os.path.join(d, "grey.png"); im4.save(p4)
r4 = checker.check_image(p4)
print("grey", r4["white"]["status"], round(r4["white"]["value"],4))
# 5. boundaries 999/1000/1599/1600
for s in (999, 1000, 1599, 1600):
    q = mk(f"s{s}.png", (s, s))
    rr = checker.check_image(q)
    print("size", s, rr["long_edge"]["status"], rr["verdict"], rr["ratio"]["status"])
# 6. ratio 3:4 vs 1:1
q = mk("r34.png", (750, 1000))
print("ratio 3:4 vs 1:1:", checker.check_ratio(750, 1000, "1:1")["status"])
print("ratio 3:4 vs 3:4:", checker.check_ratio(750, 1000, "3:4")["status"])
# 7. text with fake ocr
def fake_ocr(path):
    return [([(10,10),(200,10),(200,60),(10,60)], "SALE", 0.9),
            ([(500,500),(510,500),(510,510),(500,510)], "x", 0.99),
            ([(10,10),(200,10),(200,60),(10,60)], "low", 0.2)]
r7 = checker.check_text(p, ocr=fake_ocr)
print("text:", r7["status"], r7["value"], r7["reason"])
r8 = checker.check_image(p, with_text=True, ocr=lambda path: [])
print("no text:", r8["verdict"], r8["text"]["reason"])
# 8. pdd white 480 entry uses white_bg
import presets
print("pdd_white_480 white_bg:", presets.get("pdd_white_480")["white_bg"])
print("report_row:", checker.report_row(checker.check_image(p2)))
