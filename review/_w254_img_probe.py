from PIL import Image
import os
p=r"C:\Users\82389\.dsh\attachments\v1\objects\7f\7fe9a575cb2d200cc1727cbda06fd53d097de78c7eacba21e38ad697148c3a9a"
im=Image.open(p).convert("RGB")
w,h=im.size
print("size",w,h)
# coarse map: 6px cells -> char by mean luminance
step=6
for y in range(0,h,step):
    row=""
    for x in range(0,w,step):
        box=im.crop((x,y,min(x+step,w),min(y+step,h)))
        px=list(box.getdata())
        r=sum(p[0] for p in px)/len(px); g=sum(p[1] for p in px)/len(px); b=sum(p[2] for p in px)/len(px)
        lum=(r+g+b)/3
        if r>200 and g<100 and b<100: ch="R"
        elif lum>235: ch="."
        elif lum>180: ch=":"
        elif lum>100: ch="+"
        else: ch="#"
        row+=ch
    print(f"{y:3d} {row}")
