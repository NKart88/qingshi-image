from PIL import Image
p=r"review\w238_shots\w238-编辑-chip-浅.png"
im=Image.open(p).convert("RGB")
print(im.size)
# top right area: last 320px, first 60px
w,h=im.size
c=im.crop((w-360,0,w,60))
c=c.resize((c.width*3,c.height*3),Image.LANCZOS)
c.save(r"review\_w254_cur_topbar_3x.png")
