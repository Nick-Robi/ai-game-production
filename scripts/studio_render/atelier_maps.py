from math import cos, pi, sin, tau
from pathlib import Path

FONT = {
    "A":"062046 1333", "B":"060030414233033344453606", "C":"41100105163645",
    "D":"06003041453606", "E":"40000646 0333", "F":"400006 0333", "G":"4110000616464323",
    "H":"0006 4046 0343", "I":"0040 2026 0646", "J":"204045361605", "K":"0006 400346",
    "L":"000646", "M":"0600234046", "N":"06004640", "O":"103041453616050110",
    "P":"06003041423303", "Q":"103041453616050110 2446", "R":"06003041423303 2346",
    "S":"411001021343453606", "T":"0040 2026", "U":"000516364540", "V":"0002264240",
    "W":"0006234640", "X":"0046 4006", "Y":"002340 2326", "Z":"00400646",
    "0":"103041453616050110 0541", "1":"022026 0646", "2":"0110304142030646",
    "3":"004023334445361605", "4":"3036 300444", "5":"400003334445361605",
    "6":"41100105163645443303", "7":"004016", "8":"103041423313020110 1304051636454433",
    "9":"433313020110304145361605", "-":"0343", "/":"0640", ".":"2526",
}


def lettering(draw, word, center, size, ink, spacing=6, bold=1.):
    x, y = center
    x -= ((len(word)-1)*spacing+4)*size/2
    for c in word:
        if c != " ":
            for line in FONT[c].split():
                pts = [(round(x+int(a)*size), round(y+(int(b)-3)*size)) for a, b in zip(line[::2], line[1::2])]
                draw.line(pts, fill=ink, width=max(1,round(size*bold)), joint="curve")
        x += spacing*size


def rays(draw, center, r, ink, n):
    x,y = center
    draw.ellipse((x-r*.57,y-r*.57,x+r*.57,y+r*.57), fill=ink)
    for i in range(n):
        a = tau*i/n
        draw.line([(x+cos(a)*s*r,y+sin(a)*s*r) for s in (.69,1)], fill=ink, width=max(1,int(.085*r)))


def scale():
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1024,320), "#efbb63")
    d = ImageDraw.Draw(im)
    ink, white = "#38202b", "#ffefab"
    d.rounded_rectangle((16,16,1007,303), radius=12, outline=ink, width=4)
    d.line((45,164,977,164), ink, 5)
    for i in range(101):
        x = 74+i*8.75
        major, minor = i%10 == 0, i%5 == 0
        d.line((x,164,x,103 if major else 123 if minor else 144), ink, 5 if major else 3)
        d.line((x,164,x,197 if minor else 181), ink, 3)
        if major:
            lettering(d, str(88+i//5), (x, 71), 4, ink, bold=1.12)
    for i, number in enumerate(("54","60","70","80","100","130","160")):
        lettering(d, number, (80+i*144,228), 4, ink)
    d.rounded_rectangle((241,253,783,291), radius=7, fill=ink)
    lettering(d, "FM  STEREO   -   AM  KHZ", (512,272), 3.2, white, spacing=6.4)
    return im


def brand():
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (768,216), "#103439")
    d = ImageDraw.Draw(im)
    d.rectangle((4,4,763,211), outline="#dba763", width=8)
    rays(d,(115,108),72,"#ff9b48",16)
    lettering(d, "VELA", (467,91), 17, "#fff1ce", spacing=8.6, bold=1.32)
    lettering(d, "PORTABLE SOUND", (462,177), 3.65, "#eca54e", spacing=8)
    return im


def cover():
    import numpy as np
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (768,768), "#f5d8a3")
    d = ImageDraw.Draw(im)
    d.rectangle((27,27,741,741), fill="#103841")
    d.ellipse((155,102,613,560), fill="#ff7147")
    for i in range(6):
        y = 305+30*i
        d.rectangle((35,y,730,y+i*3+3), fill="#103841")
    for j, ink in enumerate(("#f0c688","#37898b","#1e656a","#124751","#103841")):
        pts = [(x,390+j*46+29*sin(x*.009-j*.73)+26*sin(x*.02+j*.4)) for x in range(27,742)]
        d.polygon([(27,740),*pts,(741,740)],fill=ink)
    for x,y,s in ((540,153,26),(596,209,13),(658,139,21)):
        d.line(((x-s,y-s*.45),(x,y),(x+s,y-s*.45)), fill="#fff0d2", width=7)
    lettering(d, "TIDEPOOL", (380,632), 10, "#f5dbaf",spacing=7.6)
    lettering(d, "SIDE A    -    33 RPM", (384,707),3.4,"#f5dbaf",spacing=7)
    grain = np.random.default_rng(9).normal(0,4,(768,768,1))
    return Image.fromarray(np.clip(np.asarray(im)+grain,0,255).astype("uint8"))


def lacquer(x, y, rng):
    import numpy as np
    stripe = 6*np.sin(x*8)+3*np.cos(y*11)
    dust = rng.normal(0, 4, x.shape)
    grains = (stripe+dust)[...,None]
    return np.array([22.,112.,114.])+grains, 98+dust*4, .09+dust*.002


def wood(x, y, rng):
    import numpy as np
    grain = rng.normal(0,3,x.shape)
    warp = y*116+np.sin(13*x+3*y)+.7*np.cos(20*y+5*x)
    fibers = 6*np.sin(7*warp)+5*np.sin(3.5*warp)+2*np.sin(19*warp)
    lines = (np.cos(warp*.67)*.5-.5)*12+fibers+grain
    return np.array([166.,87.,43.])+lines[...,None]*[1.,.79,.43], 142+lines, lines*.003


def tweed(x, y, rng):
    import numpy as np
    a,b = x*41, y*34
    fiber = np.maximum(np.sin(a*pi)**4, np.cos(b*pi)**4)
    thread = (np.sin(a*pi)*np.cos(b*pi)+1)*.25
    h = fiber*.8+thread
    color = np.array([39.,24.,23.])+h[...,None]*[157.,121.,77.]
    return color+rng.normal(0,6,(*x.shape,1)), 207-38*h, h*.24


def swatch():
    import numpy as np
    from PIL import Image
    y, x = np.indices((8,12))
    pixels = np.stack(((x*73+y*21)%211+23,(x*31+y*109)%205+30,(x*113+y*49)%215+18), axis=2)
    return Image.fromarray(pixels.astype("uint8")).resize((384,256),Image.Resampling.NEAREST)


def screen():
    from PIL import Image
    cells = ["100001", "110011", "010010", "011110", "001100", "001100"]
    data = bytes(v for row in cells for digit in row for v in (244,185,72,255*int(digit)))
    return Image.frombytes("RGBA",(6,6),data).resize((192,192),Image.Resampling.NEAREST)


def maps(root):
    import numpy as np
    from PIL import Image
    for name, factory in (("scale",scale), ("brand",brand), ("cover",cover), ("chart",swatch), ("screen",screen)):
        factory().save(root/(name+".png"), optimize=False)
    slope = Image.frombytes("RGB",(2,1),bytes([128,204,230,128,51,230]))
    slope.resize((64,32),Image.Resampling.NEAREST).save(root/"slope-normal.png")
    rng = np.random.default_rng(581)
    y,x = np.indices((512,512))/512
    for name, fn in (("wood",wood), ("weave",tweed), ("enamel",lacquer)):
        rgb,roughness,h = fn(x,y,rng)
        dy,dx = np.gradient(h*8.)
        normals = np.stack((-dx,dy,np.ones_like(dy)),axis=2)
        normals /= np.linalg.norm(normals,axis=2,keepdims=True)
        metal = np.full_like(h, .08 if name == "enamel" else 0.)
        orm = np.stack((np.ones_like(h)*255, roughness, metal*255), axis=2)
        for suffix, array in (("",rgb), ("-orm",orm), ("-normal",127.5*(1+normals))):
            Image.fromarray(np.clip(np.rint(array),0,255).astype("uint8")).save(root/(name+suffix+".png"))


if __name__ == "__main__":
    maps(Path.cwd())
