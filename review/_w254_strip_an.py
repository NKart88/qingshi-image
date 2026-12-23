from PIL import Image
im=Image.open("review/_w254_real_strip.png").convert("RGB"); print(im.size)
def runs(seq, q=8):
    seq=[tuple(v//q*q for v in c) for c in seq]
    out=[]; s=0
    for i in range(1,len(seq)+1):
        if i==len(seq) or seq[i]!=seq[s]:
            out.append((s,i-1,seq[s])); s=i
    return out
for x in (40, 200, 400, 800, 1100):
    col=[im.getpixel((x,y)) for y in range(im.height)]
    print("x",x,runs(col))
