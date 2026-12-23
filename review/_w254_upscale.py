from PIL import Image
for name,p in (("about",r"C:\Users\82389\.dsh\attachments\v1\objects\7f\7fe9a575cb2d200cc1727cbda06fd53d097de78c7eacba21e38ad697148c3a9a"),("float",r"C:\Users\82389\.dsh\attachments\v1\objects\ef\ef68c89bfdacf0b30c79e18b1f05b1858dbf9dd0fdb2df5fe5d9c58130e93b08")):
    im=Image.open(p).convert("RGB")
    w,h=im.size
    im.resize((w*3,h*3),Image.LANCZOS).save(f"review\\_w254_{name}_3x.png")
    print(name,w,h)
