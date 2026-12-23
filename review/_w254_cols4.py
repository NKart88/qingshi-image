from PIL import Image
im=Image.open(r"C:\Users\82389\.dsh\attachments\v1\objects\7f\7fe9a575cb2d200cc1727cbda06fd53d097de78c7eacba21e38ad697148c3a9a").convert("RGB")
def runs(y, x0=0, x1=None, q=8):
    x1 = x1 or im.width
    row=[tuple(v//q*q for v in im.getpixel((x,y))) for x in range(x0,x1)]
    out=[]; s=0
    for i in range(1,len(row)+1):
        if i==len(row) or row[i]!=row[s]:
            out.append((x0+s,x0+i-1,row[s])); s=i
    return out
for y in (11,12,13,14,15,16,17,18,19,20,21,22,23,24,30):
    print("y",y,runs(y,0,140))
print("--- around about x 200-360 ---")
for y in (12,14,15,16,17,18,20,22):
    print("y",y,runs(y,200,360))
