from PIL import Image
im=Image.open(r"C:\Users\82389\.dsh\attachments\v1\objects\7f\7fe9a575cb2d200cc1727cbda06fd53d097de78c7eacba21e38ad697148c3a9a").convert("RGB")
for pt in [(30,50),(30,80),(30,15),(240,14),(240,20),(270,30),(270,60),(310,30),(330,30),(340,30),(340,50),(400,50),(150,40),(150,25),(200,50),(85,30),(10,50)]:
    print(pt, im.getpixel(pt))
# row runs at y=15,18,20,30,50 (exact)
def runs(y):
    out=[]; s=0
    row=[im.getpixel((x,y)) for x in range(im.width)]
    for i in range(1,len(row)+1):
        if i==len(row) or row[i]!=row[s]:
            out.append((s,i-1,row[s])); s=i
    return out
for y in (13,16,18,21,25,50,86,90,100):
    print("y",y,runs(y))
