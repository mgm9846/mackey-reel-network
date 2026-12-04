"""Six independent shows. Coordinates use a 540 x 960 portrait design grid."""
import functools
import math
import os
import random
import subprocess
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

ROOT = Path(__file__).resolve().parent
FF = os.getenv("FFMPEG", "ffmpeg")
S, C, PI = math.sin, math.cos, math.pi
NAMES = dict(stage="Afterlight Assembly",body="Pocket Anatomy",maps="Contour FM",
             wash="Spin Cycle Afterhours",town="Last Stop Miniatures",illusion="Second Look Lab")
PALETTES = [("#8af7ef","#ff7a9e","#ffd898"),("#bda3ff","#83ffba","#fca984"),
            ("#7db9ff","#ff95d9","#fff399")]
STORIES = [
 ("The last bus left at midnight.","Someone still rang the bell.","It was the driver’s day off."),
 ("One passenger always missed the bus.","Tonight the driver waited.","Even for a pigeon."),
 ("The stop had been closed for years.","Every night one window lit up.","Tonight it lit up for two.")]
CUES = {
"stage":["Watch the floor when the low end hits.","The high end steers the lights.","Now watch the whole room."],
"body":["Watch the knees.","Now follow the shoulders.","Same groove. Two different motions."],
"maps":["This is the low end in orbit.","The top line traces the treble.","Together they draw the track."],
"wash":[],
"illusion":["Which orange dot looks bigger?","Keep your eye on the middle dots.","Same size. Watch them meet."]}


def features(path):
    raw=subprocess.check_output([FF,"-v","error","-i",str(path),"-t","12","-ac","1","-ar","12000","-f","f32le","-"])
    x=np.frombuffer(raw,np.float32)
    if len(x)<143950:
        raise ValueError("Supply a music excerpt at least 12 seconds long.")
    x=np.pad(x,(512,1024))
    bins=np.fft.rfftfreq(1024,1/12000)
    fft=np.abs(np.fft.rfft(np.array([x[i*400:i*400+1024] for i in range(360)])*np.hanning(1024)))
    result=[]
    for lo,hi in [(35,165),(165,1700),(1700,5800)]:
        e=np.sqrt((fft[:,(bins>=lo)&(bins<hi)]**2).mean(axis=1))
        e=np.clip((e-np.percentile(e,8))/max(.001,np.percentile(e,95)-np.percentile(e,8)),0,1)
        for i in range(1,len(e)): e[i]=max(e[i],e[i-1]*.81)
        result.append(e)
    return np.array(result).T


@functools.lru_cache(None)
def font(size,bold=False):
    path=os.getenv("CARD_FONT" if bold else "LABEL_FONT",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans"+("-Bold" if bold else "")+".ttf")
    return ImageFont.truetype(path,size)


def label(d,xy,text,size=14,color="#ecebe3",anchor="la",bold=False):
    d.text(xy,text,font=font(size,bold),fill=color,anchor=anchor)


def ellipse(d,x,y,rx,ry,fill=None,outline=None,width=1):
    d.ellipse((x-rx,y-ry,x+rx,y+ry),fill=fill,outline=outline,width=width)


def tint(color,k):
    return tuple(min(255,max(0,int(int(color[i:i+2],16)*k))) for i in (1,3,5))


def glow(img, layer):
    # Bloom at a lower resolution so long nightly batches stay affordable.
    halo=layer.resize((180,320)).filter(ImageFilter.GaussianBlur(3)).resize(img.size)
    return ImageChops.add(ImageChops.add(img,halo),layer)


def stage(img,d,t,a,p,rng,variant):
    low,mid,hi=a
    layer=Image.new("RGB",img.size); g=ImageDraw.Draw(layer)
    horizon=480
    for k in range(-8,9): g.line((270+k*15,horizon,270+k*115,745),fill="#193448")
    for j in range(1,10): 
        y=horizon+2.8*j*j; g.line((0,y,540,y),fill="#274254")
    d.rectangle((125,315,415,475),fill="#0e1724",outline="#36445a",width=3)
    for j in range(63):
        x=134+j*4.4; h=(8+25*mid)*(1+S(j*.21+t*4+variant))
        g.line((x,392-h,x,392+h),fill=tint(p[0],.85),width=2)
    for j in range(6):
        x=56+j*85
        g.ellipse((x-5,255,x+5,260),fill=p[2])
        for k in range(3):
            angle=S(t*.86+j*.88+variant)*165+(k-1)*(16+hi*28)
            g.line((x,260,x+angle,565+k*6),fill=tint(p[j%2],.34+hi*.61),width=2)
    for j in range(195):
        x=rng.uniform(-8,548); depth=rng.random()
        y=478+depth**1.7*260; size=1.2+4.1*depth
        y-=low*(4+9*depth)*(.8+.2*S(j))
        col=tint(p[j%3],.16+depth*.36)
        ellipse(d,x,y,size,size,col)
        d.line((x,y+size,x,y+size*3.8),fill=col,width=max(1,int(size)))
        if j%6==0:d.line((x-size*2,y-4-low*7,x,y+size*1.5,x+size*1.8,y-3),fill=col,width=2)
    return glow(img,layer)


def body(img,d,t,a,p,rng,variant):
    low,mid,hi=a; layer=Image.new("RGB",img.size); g=ImageDraw.Draw(layer)
    for i in range(32):
        angle=i*PI/16+t*.13; x=270+167*C(angle); y=610+64*S(angle)
        h=7+27*[low,mid,hi][i%3]*(1+.45*C(i*.65+t*2))
        g.polygon([(x-7,y),(x,y-4),(x+7,y),(x,y+4)],fill=p[i%3])
        g.polygon([(x-7,y),(x,y+4),(x,y+4+h),(x-7,y+h)],fill=tint(p[i%3],.37))
        g.polygon([(x+7,y),(x,y+4),(x,y+4+h),(x+7,y+h)],fill=tint(p[i%3],.67))
    hip=(270+9*S(t*3+variant),435+14*low); neck=(hip[0]+7*S(t*3),320+19*low)
    for sign in (-1,1):
        knee=(hip[0]+sign*(32+16*low),490+10*low)
        ankle=(270+sign*48,548)
        shoulder=(neck[0]+sign*33,neck[1]+sign*hi*10)
        elbow=(neck[0]+sign*(55+19*mid),365+hi*14*sign)
        hand=(elbow[0]+sign*7,395-hi*30)
        g.line([hip,knee,ankle],p[0],7); g.line([neck,shoulder,elbow,hand],p[1],6)
        for x,y in [knee,hand,shoulder]:ellipse(g,x,y,5,5,p[2])
    g.line([neck,hip],p[2],6)
    ellipse(g,neck[0],neck[1]-34,19,21,None,p[2],6)
    return glow(img,layer)


def maps(img,d,t,a,p,rng,variant):
    layer=Image.new("RGB",img.size);g=ImageDraw.Draw(layer)
    for i in range(-5,6):
        d.line((270+i*35,365,270+i*93,630),fill="#242a32")
        d.line((30,400+i*16,505,418+i*30),fill="#20282e")
    for j in range(14):
        pts=[]; u=j/13
        for k in range(181):
            b=2*PI*k/180
            r=(53+116*u)*(1+.11*S(b*(3+variant%3)+t*.7+u*3)+.095*C(b*2-t*.9+u*5)*a[j%3])
            pts.append((269+r*C(b+.22)+24*S(t*.44),482+r*S(b)*.47-u*71+17*S(b+t*.8)))
        g.line(pts,fill=tint(p[(j//5)%3],.42+.51*u),width=2)
        x,y=pts[int((t*17+j*12)%180)]
        ellipse(g,x,y,2,2,p[2])
    return glow(img,layer)


def wash(img,d,t,a,p,rng,variant):
    # Perspective projection of a tiled aisle and two banks of front-loaders.
    pos=(t*.47+variant*.4)%2
    def proj(x,y,z):return (270+255*x/z,422+255*y/z)
    def face(coords,fill,outline=None): d.polygon([proj(*q) for q in coords],fill=fill,outline=outline)
    d.rectangle((0,0,540,960),fill="#182039")
    for k in range(22,0,-1):
        z=.75+k*.8-pos*.4
        if z<=.6:continue
        z2=z+.81
        for col in range(-3,3):
            face([(col,1.9,z),(col+1,1.9,z),(col+1,1.9,z2),(col,1.9,z2)],
                 ["#232a47","#353c58"][(col+k)%2])
        for sign in [-1,1]:
            x=sign*2.55
            face([(x,-1.8,z),(x,-1.8,z2),(x,1.8,z2),(x,1.8,z)],"#353e5e","#161e34")
            for row in [-.85,.73]:
                center=z+.4; pts=[]
                for i in range(41):
                    b=i*PI/20; pts.append(proj(x,row+.56*S(b),center+.32*C(b)))
                bright=(k+int(t*2)+variant)%6==0
                d.polygon(pts,fill=tint(p[(k+variant)%3],.46+.39*a[row>0 and 0 or 2]) if bright else "#171d33",outline="#9694b1")
                pts=[proj(x,row+.39*S(b+t*3),center+.23*C(b+t*3)) for b in np.linspace(0,3.8,16)]
                d.line(pts,fill="#b1b7d2" if bright else "#485574",width=max(1,int(5/z)))
        face([(-1,-2,z),(-.75,-2,z),(-.75,-2,z2),(-1,-2,z2)],p[2] if k%4==0 else "#536076")
    return img


def town(img,d,t,a,p,rng,variant):
    # Isometric miniatures with a shallow tracking shot and a working bus door.
    d.rectangle((0,0,540,960),fill="#b6d6cf")
    zoom=1.03+.08*min(1,t/8)
    def iso(x,y,z):
        return (265+zoom*((x-y)*.92+17*S(t*.25)),425+zoom*((x+y)*.43-z))
    def quad(coords,col):d.polygon([iso(*pt) for pt in coords],fill=col)
    def box(x,y,z,w,l,h,color):
        quad([(x,y+l,z),(x+w,y+l,z),(x+w,y+l,z+h),(x,y+l,z+h)],tint(color,.79))
        quad([(x+w,y,z),(x+w,y+l,z),(x+w,y+l,z+h),(x+w,y,z+h)],tint(color,.59))
        quad([(x,y,z+h),(x+w,y,z+h),(x+w,y+l,z+h),(x,y+l,z+h)],color)
    box(-480,-420,-45,1000,1000,30,"#a5b69a")
    box(-420,32,-15,900,155,3,"#718891")
    for x in range(-360,500,55):box(x,104,-11,29,3,1,"#ffe7ad")
    box(-190,-147,-14,360,175,12,"#eacdb2")
    for x,y,h in [(-150,-140,70),(-35,-155,96),(68,-150,64)]:
        box(x,y,0,89,73,h,"#eab889");box(x-3,y-4,h,96,81,9,"#b96c58")
        for j in [10,35,60]:box(x+j,y+73,23,14,2,20,"#85b4ad")
    box(-90,-18,0,140,6,54,"#337f77");box(-96,-21,54,153,44,7,"#ffd79b")
    for x in [-85,45]:box(x,18,0,4,4,54,"#31665f")
    box(-66,0,11,85,13,4,"#cf8a56")
    # A different miniature passenger and ending for each story.
    sx=-5+max(0,min(1,(t-7)/3))*21
    if variant%3==1:
        box(sx,21,0,10,10,8,"#78899c");box(sx+6,20,6,7,7,8,"#93a3b2")
        box(sx+12,21,8,4,4,3,"#ffc47e")
    else:
        for offset in ([0,23] if variant%3==2 and t>6 else [0]):
            box(sx+offset,17,0,8,8,15,"#32374e");box(sx+offset-2,16,15,12,10,14,p[1])
            box(sx+offset-1,16,29,10,10,10,"#bc835f")
    bx=-335+min(1,t/7)*311
    box(bx,53,-5,143,42,53,"#ecc977");box(bx-2,51,48,147,46,5,"#f6efe1")
    for j in range(6):box(bx+5+j*22,95,22,17,1,19,"#4c7781")
    for j in [21,115]:
        xx,yy=iso(bx+j,96,-1);ellipse(d,xx,yy,10,11,"#263944");ellipse(d,xx,yy,4,5,"#b7afb1")
    door=min(12,max(0,(t-7)*9))
    box(bx+124+door/2,94,-1,14-door,3,36,"#aa6549")
    return img


ILLUSION_CUES = [
    ("Which line looks longer?", "Look between the tips.", "The endpoints line up."),
    ("Which orange dot looks bigger?", "Watch the surrounding circles.", "The center dots match."),
    ("Which center square is lighter?", "Ignore the background.", "One shade of gray across both."),
    ("Are the lanes tilted?", "Follow one row across.", "Every row is horizontal."),
    ("Which rail is longer?", "Watch the tracks disappear.", "Both rails have the same length."),
    ("Where is the circle?", "Follow one bead at a time.", "Each bead moves on a straight line."),
]


def illusion(img,d,t,a,p,rng,variant):
    d.rectangle((0,0,540,960),fill="#152c36")
    radius=22+variant%4; ease=min(1,max(0,(t-7)/2)); ease=ease*ease*(3-2*ease)
    family = variant % len(ILLUSION_CUES)
    if family == 3:
        width = 42 + variant % 9
        for row in range(7):
            top = 290 + row*38
            offset = (row%2)*width*.53*(1-ease) + 10*S(t*.75)
            for col in range(-2,16):
                x = col*width + offset
                d.rectangle((x,top,x+width,top+36),fill=("#ecdfca" if col%2 else "#192c39"))
            d.line((0,top+37,540,top+37), fill=("#f9ab48" if ease>.7 else "#949895"),width=2)
        return img
    if family == 4:
        for sign in (-1,1):
            d.line((270+sign*34,253,270+sign*228,665),fill=tint(p[0],1-ease),width=5)
        for j in range(12):
            depth=((j+t*.3)%12)/12
            y=253+412*depth**1.6
            w=34+194*depth**1.6
            d.line((270-w,y,270+w,y),fill=tint(p[0],.6*(1-ease)),width=2)
        for y in (365+80*ease,525-80*ease):
            d.line((195,y,345,y),fill=p[2],width=9)
        return img
    if family == 5:
        for j in range(10):
            angle=PI*j/10
            dx,dy=180*C(angle),180*S(angle)
            if ease>.05:
                d.line((270-dx,455-dy,270+dx,455+dy),fill=tint(p[0],ease*.55),width=2)
            position=C(t*.95-angle)
            ellipse(d,270+dx*position,455+dy*position,7,7,p[2] if j==0 else p[0])
        return img
    if family==0:
        for side in [0,1]:
            y=350+side*165+(82 if not side else -83)*ease
            length=160; left=190; right=left+length
            d.line((left,y,right,y),fill=p[2],width=5)
            for x,sign in [(left,1),(right,-1)]:
                arm=sign*(1 if side else -1)*28*(1-ease)
                d.line([(x+arm,y-25*(1-ease)),(x,y),(x+arm,y+25*(1-ease))],fill=p[0],width=4)
        return img
    if family==2:
        for side in [0,1]:
            x=145+side*250
            shade=int((48 if side==0 else 218)*(1-ease)+123*ease)
            d.rounded_rectangle((x-109,342,x+109,558),radius=12,fill=(shade,shade,shade))
            d.rectangle((x-32,418,x+32,482),fill=(138,138,138))
        if ease>.99: d.rectangle((145,440,395,460),fill=(138,138,138))
        return img
    for side in [0,1]:
        x=270; y=(325 if side==0 else 566)+(120 if side==0 else -121)*ease
        surround=(15 if side==0 else 41)
        ring=radius+surround+12
        for i in range(7):
            b=2*PI*i/7+.09*t+variant
            col=tint("#c8dbcb",1-ease)
            if ease<.97:
                ellipse(d,x+ring*C(b),y+ring*S(b),surround*(1-ease),surround*(1-ease),col)
        ellipse(d,x,y,radius,radius,"#ff9c54")
    if t>9.1:
        y=445;d.line((270-radius,y+radius+16,270+radius,y+radius+16),fill="#fff6dc",width=2)
        label(d,(270,y+radius+33),f"{radius*2} units across",16,"#fff6dc","ma")
    return img


SCENES=dict(stage=stage,body=body,maps=maps,wash=wash,town=town,illusion=illusion)


def frame(page,seed,style,track,t,levels):
    img=Image.new("RGB",(540,960),"#0c1018");d=ImageDraw.Draw(img)
    p=PALETTES[style]; variant=seed%193
    img=SCENES[page](img,d,t,levels,p,random.Random(seed),variant)
    d=ImageDraw.Draw(img)
    if page=="wash":
        label(d,(42,114),NAMES[page].upper(),14,"#e7ebff",bold=True)
    else:
        dark=page=="town"; ink="#163e3f" if dark else "#e5e9ed"
        if page != "illusion":
            label(d,(44,117),NAMES[page].upper(),17,ink,bold=True)
            d.line((44,151,496,151),fill=ink,width=1)
        cues = ILLUSION_CUES[variant % len(ILLUSION_CUES)] if page=="illusion" else (STORIES[variant%3] if page=="town" else CUES[page])
        section=0 if t<3.8 else 1 if t<7.1 else 2
        text=cues[section]; words=text.split(); rows=[""]
        for word in words:
            trial=(rows[-1]+" "+word).strip()
            if d.textlength(trial,font=font(29,True))>433:rows.append(word)
            else:rows[-1]=trial
        if dark:d.rounded_rectangle((29,723,510,815),radius=15,fill="#193535")
        for i,line in enumerate(rows):label(d,(45,743+34*i),line,29,"#f4f5ed",bold=True)
    return img


def video(page,seed,style,path,track):
    source=ROOT/track["file"]; bands=features(source)
    def at(i):return frame(page,seed,style,track,i/30,bands[i])
    sheet=Image.new("RGB",(540,320))
    for j,i in enumerate((12,164,308)):sheet.paste(at(i).resize((180,320)),(180*j,0))
    sheet.save(Path(path).with_suffix(".jpg"))
    cmd=[FF,"-loglevel","error","-y","-f","rawvideo","-s","540x960","-pix_fmt","rgb24",
         "-r","30","-i","-","-i",str(source),"-map","0:v","-map","1:a","-map_metadata","-1","-map_chapters","-1",
         "-vf","scale=1080:1920:flags=lanczos","-c:v","libx264","-threads","2","-preset","veryfast",
         "-crf","20","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-t","12",
         "-movflags","+faststart",str(path)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for i in range(360):proc.stdin.write(at(i).tobytes())
        proc.stdin.close()
        if proc.wait():raise RuntimeError("Video encoder failed")
