"""Draw the original WOOD wallpaper. Run from repo root with Pillow and NumPy."""
from pathlib import Path
import random as r
from math import exp, sin, pi
import numpy as np
from PIL import Image, ImageDraw, ImageColor

OUT = Path("frontend/public")
OUT.mkdir(parents=True, exist_ok=True)
H, SHORE = 400, 280
rand, pick = r.randint, r.choice


def rgb(s):
    return ImageColor.getrgb("#" + s) if isinstance(s, str) else s


def mix(a, b, v):
    return tuple(round(i+(j-i)*v) for i,j in zip(rgb(a),rgb(b)))


def noise(n, scale):
    t = np.arange(0, n+scale, scale)
    return np.interp(np.arange(n), t, rng.uniform(-1,1,len(t)))


def line(x,y,u,v,c,w=1):
    draw.line((x,y,u,v),rgb(c),w)


def box(x,y,u,v,c):
    draw.rectangle((x,y,u,v),rgb(c))


def blob(x,y,rx,ry,c):
    draw.ellipse((x-rx,y-ry,x+rx,y+ry),rgb(c))


def poly(points,c):
    draw.polygon(points,rgb(c))


def glow(x,y,rad,c,strength):
    x,y = int(x),int(y)
    mask = np.arange(-rad,rad+1)**2
    alpha = strength*np.exp(-3.6*(mask[:,None]+mask)/rad**2)
    im.paste(rgb(c),(x-rad,y-rad,x+rad+1,y+rad+1),Image.fromarray((255*alpha).astype('uint8')))


def sky():
    palette = [(0,"131637"),(63,"302962"),(142,"6c509c"),(191,"b572af"),
               (222,"f38b9f"),(247,"ffb08c"),(278,"ffdb99")]
    for (start,a),(end,b) in zip(palette,palette[1:]):
        for y in range(start,end+1):
            line(0,y,W,y,mix(a,b,(y-start)/(end-start)))
    glow(.5*W,260,175,"ffb67b",.33)
    for _ in range(W//2):
        x,y = rand(0,W-1),rand(0,170)
        c=mix(im.getpixel((x,y)),pick(["ffffff","ffd9ae","b5dfff"]),r.uniform(.2,.96))
        line(x,y,x,y,c)
    for _ in range(W//36):
        x,y=rand(0,W-1),rand(6,150)
        glow(x,y,6,"f2caff",.22)
        c=pick(["fff9d2","ffd8ac","f4d4ff"])
        line(x-1,y,x+1,y,c)
        line(x,y-1,x,y+1,c)
        line(x,y,x,y,"fffced")
    x,y=int(W*.8),67
    glow(x,y,55,"ffcfb3",.18)
    glow(x,y,26,"fff4bf",.26)
    for j in range(-16,17):
        for i in range(-16,17):
            if i*i+j*j<=14**2 and (i-5)**2+(j+5)**2>13**2:
                line(x+i,y+j,x+i,y+j,"ffefbc" if i*i+j*j>152 else "fff8d7")
    x,y=int(.218*W),81
    for j in range(40):
        u,v=x+j,y-int(j*.47)
        line(u,v,u+1,v,mix(im.getpixel((u,v)),"fff4db",(1-j/40)**2))
    glow(x,y,6,"fffade",.38)
    line(x,y,x+2,y-1,"fffde1")


def cloud(x,y,width,h,flip):
    # A flat base, wind-swept filaments, and a rim catching the sunset.
    peaks = [(r.random()*.86,r.uniform(.08,.24),r.uniform(.3,1)) for _ in range(12)]
    xs = np.arange(width)
    top = np.max([v*np.sqrt(np.maximum(0,1-((xs/width-p)/s)**2)) for p,s,v in peaks],axis=0)
    top = (top*h+noise(width,6)*2+noise(width,2)*1)*np.clip(2.6-2.6*xs/width,0,1)
    bot = noise(width,12)*3+noise(width,3)
    skycol=im.getpixel((min(W-1,max(x,0)),y))
    t=(y-95)/155
    shade = mix(skycol,"462967",.27)
    pink = mix(skycol,"ffa5a6",.25+.6*t)
    for i in range(width):
        u=x+i*flip
        depth=int(top[i])
        floor=int(bot[i])
        for j in range(-floor,depth):
            blend = .26*j/h+.43*max(0,1-(depth-j)/4)
            if j<3+floor: blend+=.18
            c=mix(shade,pink,round(max(0,blend)*6)/6)
            line(u,y-j,u,y-j,c)
    for _ in range(width//3):
        i=rand(0,width-1)
        u=x+i*flip
        j=rand(-4,6)
        line(u,y+j,u+flip*rand(3,24),y+j,mix(shade,pink,r.uniform(.18,.9)))


def ridge(points,scale=1):
    p=np.array(points)
    base=np.interp(np.arange(W)/W,p[:,0],p[:,1])
    return (base+scale*sum(noise(W,s)*a for s,a in [(18,5),(7,4),(3,2),(1,1.3)])).astype(int)


def mountains(points,dark,lit,mist):
    edge=ridge(points)
    # Offset the contours at each height to create rock faces.
    for d in range(150):
        shift=round(d*.52 + 3*sin(d/7))
        altitude=np.clip((edge+d-200)/80,0,1)
        sx=np.arange(W)
        slope=np.roll(edge,-4)-np.roll(edge,4)
        tex=np.roll(slope,shift)+np.roll(slope,shift//2)*.4
        strength = np.select([tex>8,tex>3,tex>0],[.85,.55,.26],default=.03)
        strength *= max(0,1-d/62)
        for x,y in enumerate(edge+d):
            if y < SHORE:
                c=mix(dark,lit,strength[x])
                line(x,y,x,y,mix(c,mist,round(altitude[x]*16)/16))


def pine(x,y,h,c,highlight=None):
    w=max(1,round(h/55))
    line(x,y,x,y-h,c)
    line(x,y,x,y-int(h*.79),c,w)
    for j in range(2,h):
        span=int(j*.125*(.76+.24*sin(j*1.47)))
        line(x-span,y-h+j,x+span,y-h+j,c)
    for i in range(max(3,int(h*.58))):
        s=r.uniform(.06,.96)
        v=y-h+int(h*s)
        dx=int(h*(.025+.165*s)*r.uniform(.38,1))
        dy=int((.025+.06*s)*h)
        for sign in (-1,1):
            u=x+sign*dx
            if h<20:
                line(x,v,u,v+dy,c)
                continue
            poly([(x,v-w),(u,v+dy),(x,v+dy+w)],c)
            for j in range(0,dx,2):
                a=x+j*sign
                b=v+round(j*dy/dx)
                k=rand(1,1+w*2)
                line(a,b,a+sign*k,b+rand(1,k+2),c)
                if highlight and r.random()<.18:
                    line(a,b-1,a+sign*k,b-1+k//2,highlight)


def forest(points,shade,h):
    ground = ridge(points,.42)
    for x,y in enumerate(ground):
        if y>=SHORE: continue
        line(x,y,x,SHORE,shade)
        if r.random()<.55:
            size=rand(3,h)
            pine(x,y+1,min(size,(SHORE-y)*2),shade)
            if y>SHORE-4 or abs(x-W*.5)<W*.12:
                continue
            for j in range(2,size):
                span=int(j*.18)
                line(x-span,y-size+j,x+span,y-size+j,shade)


def water():
    prev=np.array(im)
    for y in range(SHORE,H):
        d=y-SHORE
        offsets=(noise(W,5)*(.35*d+1)+noise(W,13)*3).astype(int)
        ref=prev[SHORE-1-int(.82*d+rand(-2,2)),np.clip(np.arange(W)+offsets,0,W-1)]
        tint=mix("e38fad","403781",min(1,d/95))
        for x,col in enumerate(ref):
            amt=.22+.34*d/120
            line(x,y,x,y,mix(tuple(map(int,col)),tint,amt))
    for _ in range(W*3):
        x,y=rand(0,W-1),rand(SHORE,H-1)
        d=y-SHORE
        c=im.getpixel((x,y))
        color=mix(c,pick(["18184b","ffcadb","ffb784"]),r.uniform(.05,.28))
        line(x,y,x+rand(1,4+d//7),y,color)
    for _ in range(320):
        x=int(r.gauss(.5*W,35))
        y=rand(SHORE,390)
        if abs(x-W*.5)<.21*W:
            c=im.getpixel((x,y))
            line(x,y,x+rand(1,8),y,mix(c,"ffddb0",r.uniform(.12,.74)*(1-(y-SHORE)/130)))


def cabin(x,y):
    wall,edge,wood="4e2c48","1b193a","a4504c"
    box(x-23,y-22,x+23,y,wall)
    poly([(x-23,y-21),(x-9,y-38),(x+6,y-21),(x+6,y),(x-23,y)],"7d4047")
    for j in range(0,20,3):
        line(x-23,y-j,x+23,y-j,"3c2540")
    box(x+10,y-41,x+14,y-29,edge)
    box(x+9,y-42,x+15,y-40,"66405b")
    for i in range(8):
        u=x+12+int(3*sin(i*.9))+i
        v=y-45-i*3
        if 0<=u<W: glow(u,v,4+i,"febfc1",.14)
    poly([(x-10,y-40),(x+12,y-40),(x+30,y-20),(x+5,y-20)],edge)
    for i in range(16):
        u=x-8+i
        line(u,y-39+i,u+rand(13,21),y-39+i,pick(["462c51","392549","342442"]))
    line(x-10,y-41,x+12,y-41,"bc6765")
    line(x-28,y-19,x-10,y-40,edge,4)
    line(x-10,y-40,x+8,y-19,edge,4)
    line(x-29,y-20,x-10,y-42,"ffad75")
    line(x-10,y-41,x+9,y-20,"b65c50")
    for i in [-22,4,22]:
        line(x+i,y-20,x+i,y,edge,2)
    for i,j,w,h in [(-12,-25,4,5),(-19,-15,6,8),(-8,-16,7,15),(10,-15,7,8)]:
        u,v=x+i,y+j
        glow(u+3,v+4,14,"ff6b1f",.48)
        box(u-1,v-1,u+w+1,v+h+1,edge)
        box(u,v,u+w,v+h,"ff9a38")
        box(u+1,v+1,u+w-1,v+h-2,"ffe583")
        line(u+w//2,v,u+w//2,v+h,"ac4330")
        line(u,v+3,u+w,v+3,"a14130")
        glow(u+2,v+3,8,"ffaf37",.25)
    box(x-29,y,x+24,y+2,edge)
    for j in range(4):
        line(x-10-j,y+j*2,x+1+j,y+j*2,wood)
    for j in range(60):
        u=x+pick([-17,-6,13])+rand(-4,3)
        v=y+rand(10,58)
        if 0<=u<W:
            line(u,v,u+rand(1,6),v,mix(im.getpixel((u,v)),"ffae47",r.uniform(.25,.88)))


def scenery(width,suffix):
    global im,draw,W,rng
    r.seed(38)
    rng=np.random.default_rng(22)
    W=width
    im=Image.new("RGB",(W,H))
    draw=ImageDraw.Draw(im)
    sky()
    for origin,y,width,h,d in [(-.08,130,.29,25,1),(1.09,142,.33,27,-1),
        (.1,161,.18,7,1),(.98,170,.3,13,-1),(-.05,189,.38,34,1),
        (1.03,203,.4,26,-1),(.01,214,.4,16,1),(.85,221,.22,7,-1),
        (.25,234,.2,5,1),(.69,241,.22,4,-1)]:
        cloud(int(W*origin),y,int(W*width),h,d)
    mountains([(0,221),(.19,198),(.32,234),(.36,220),(.5,268),(.61,233),(.75,222),(.91,188),(1,220)],
              "92579e","ffa7a6","ffa883")
    mountains([(0,210),(.085,184),(.21,235),(.26,223),(.48,278),(.64,252),(.78,219),(.805,203),(.85,222),(1,172)],
              "553c86","c67ab0","e88793")
    forest([(0,213),(.16,241),(.24,262),(.32,264),(.47,282),(.56,284),(.73,249),(.89,242),(1,214)],"523776",9)
    forest([(0,226),(.12,255),(.22,266),(.39,282),(.64,283),(.84,255),(1,246)],"382962",15)
    forest([(0,242),(.07,251),(.21,278),(.3,282),(.68,282),(.87,263),(1,251)],"241e4d",22)
    line(0,279,W,279,"5e3b7a")
    water()
    for side,depth,length in [(1,293,.274),(-1,310,.259),(1,335,.19)]:
        xs=int(W*length)
        for j in range(xs):
            x=j if side==1 else W-1-j
            h=int(28*(1-j/xs)**.8)
            line(x,depth-h,x,depth+rand(0,2),"17183b")
            line(x,depth+3,x,depth+3+rand(0,1+h),"292354")
            if j%3==0 and (side>0 or x>W*.91):
                pine(x,depth-h,rand(6,14+int(3*h)),"191842","2a2051")
            if j%4==0:
                u=x+rand(-6,6)
                line(u,depth+5,u+rand(1,18),depth+5,"29214a")
                blob(x,depth-rand(0,3),rand(1,6),rand(1,4),"151536")
    cabin(int(W*.85) if W>400 else W-39,303)
    for s in [1,-1]:
        for ratio,y,h in [(0,335,201),(.039,326,146),(.081,336,127),(.115,337,83),(.145,340,62),(.179,337,41)]:
            if s<0 and ratio>.065: break
            x=int(W*ratio)
            pine(x if s>0 else W-1-x,y,h+rand(-19,19),"0e112e","201a43")
        for j in range(int(W*.46)):
            x=j if s>0 else W-1-j
            y=round(323+85*(j/(W*.45))**.68)+rand(-2,2)
            if y>=H: continue
            line(x,y,x,H,"0c0e27")
            for _ in range(2):
                u=x+rand(-9,9)
                v=y+rand(-4,12)
                color=pick(["241950","211847","171539","13112e"])
                blob(u,v,rand(2,7),rand(1,5),color)
                line(u,v,u+rand(-4,4),v-rand(4,12),color)
                if r.random()<.13:
                    blob(u,v-3,1,1,pick(["ac5d9c","693d80","db7e9b","71499b"]))
            if r.random()<.08:
                v=y-rand(5,33)
                glow(x,v,5,"ffa842",.55)
                line(x,v,x+1,v,"ffe796")
    im.save(OUT/f"lake{suffix}.png",optimize=True)
    # Alternative palettes, preserving the little cabin's warm lights.
    data=np.asarray(im,dtype=float)
    value=data @ [.25,.55,.20]
    for name,colors in [
        ("midnight",["050c20","0a1c38","123054","225078","3780a8","6dbace","d2f8f8"]),
        ("ember",["160e23","301530","593056","9c435b","dc6463","ffb175","fff5c5"])]:
        alt=np.stack([np.interp(value,[10,30,60,96,143,191,236],c) for c in zip(*map(rgb,colors))],axis=-1)
        warm=(data[:,:,0]>185)&(data[:,:,2]<121)&(np.arange(H)[:,None]>260)
        alt[warm]=data[warm]
        Image.fromarray(alt.astype('uint8')).save(OUT/f"{name}{suffix}.png",optimize=True)


if __name__=="__main__":
    scenery(640,"")
    scenery(278,"-mobile")
