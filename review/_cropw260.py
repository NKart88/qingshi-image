from PIL import Image
im=Image.open(r'review\w242_shots\w242-信息面板-浅.png')
print(im.size)
im.crop((1020,40,1280,600)).resize((520,1120)).save(r'review\_w260_panel_zoom.png')
