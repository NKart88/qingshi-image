from PIL import Image
p=r"C:\Users\82389\.dsh\attachments\v1\objects\7f\7fe9a575cb2d200cc1727cbda06fd53d097de78c7eacba21e38ad697148c3a9a"
im=Image.open(p).convert("RGB")
for x in (10, 60, 120, 200, 280, 340, 390, 410):
    print("x=",x)
    last=None; start=0
    for y in range(im.height):
        c=im.getpixel((x,y))
        # quantize
        q=tuple(v//16*16 for v in c)
        if q!=last:
            if last is not None: print("  y%d-%d %s"%(start,y-1,last))
            last=q; start=y
    print("  y%d-%d %s"%(start,im.height-1,last))
