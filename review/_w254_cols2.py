from PIL import Image
im=Image.open(r"C:\Users\82389\.dsh\attachments\v1\objects\7f\7fe9a575cb2d200cc1727cbda06fd53d097de78c7eacba21e38ad697148c3a9a").convert("RGB")
W,H=im.size
def q(c): return tuple(v//16*16 for v in c)
def runs(seq):
    out=[]; s=0
    for i in range(1,len(seq)+1):
        if i==len(seq) or seq[i]!=seq[s]:
            out.append((s,i-1,seq[s])); s=i
    return out
for x in (5, 30, 40, 90, 120, 150, 200, 240, 270, 290, 310, 340, 360, 395, 410):
    col=[q(im.getpixel((x,y))) for y in range(H)]
    print("x=%d"%x, runs(col))
