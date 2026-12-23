from PIL import Image
im=Image.open("review/_w254_realwin.png").convert("RGB")
print(im.size)
im.crop((0,0,im.width,200)).save("review/_w254_realwin_top.png")
c=im.crop((im.width-800,0,im.width,140)); c=c.resize((c.width*2,c.height*2),Image.LANCZOS); c.save("review/_w254_realwin_topright_2x.png")
im2=Image.open("review/_w254_real_strip.png").convert("RGB"); print("strip", im2.size)
im2.save("review/_w254_real_strip_v.png")
