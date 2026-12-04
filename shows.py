"""Original reel treatments. Recorded subjects are never recycled on narrative feeds."""
import math
import random
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from visuals import FF, ROOT, features, font, label

PAGES = {"townfiles", "plots", "transmissions", "oasis", "coordinates"}
STORIES = {
    "townfiles": [
        ("The return slot", [
            "At closing time in Bellwether, June found a library book sticking out of the return slot. Somebody on the other side was holding on.",
            "She let go. A small voice asked her to turn the page. Through the brass flap she could see lamplight, and a desk exactly like hers.",
            "June turned one page. Across the street, every upstairs light went out. The voice asked for the next chapter.",
            "She stamped the book due tomorrow and pushed it back. In the morning there was a thank-you note in her handwriting. It was dated tomorrow."]),
        ("The overdue light", [
            "Bellwether's last streetlight started blinking out library due dates. June recognized the first one. It was written on the note she had locked in her desk.",
            "Each time the light went dark, the bus shelter moved one paving stone closer. Nobody inside it looked up.",
            "June stood under the light with her date stamp. She pressed it against the glass. The shelter stopped against her shoes.",
            "One passenger got out and handed her an empty envelope. Through its paper window she could see her desk, and someone reaching for the stamp."])
    ],
    "plots": [
        ("Floor sample", [
            "Someone bought the square of carpet I was standing on. I only knew because the department store printer spat out a receipt with my shoe size on it.",
            "I stepped onto the tile. The printer refunded the sale. When I put one foot back, it printed half the price.",
            "I lifted the carpet. On its underside was a little room, furnished right down to a woman looking up at a missing ceiling.",
            "She held up a receipt. From where she stood, my whole store was the free sample. Then she folded it."]),
        ("The night key", [
            "My hotel key opened the same room on every floor. I tried three doors before I realized the wet footprints were getting smaller.",
            "On the fourth floor my suitcase was a school bag. On the fifth it was a lunch box with my old address written under the lid.",
            "I went back downstairs without opening another door. The clerk asked whether I wanted to keep the years I had visited.",
            "I gave her the key. She handed me the lunch box. Inside was a sandwich cut exactly the way my mother used to cut it, still warm."])
    ]}
STORIES["townfiles"].append(("The stamp drawer", [
    "June came to unlock the library and found the brass date stamp waiting on the steps. The handle was warm. Inside, every drawer was open except the one she had left unlocked.",
    "She tugged it free. It held a tiny glass streetlight and a bus ticket punched for a stop Bellwether had paved over before she was born.",
    "Outside, the bus shelter went dark. In the drawer, a passenger stood beneath the little lamp, tapping the glass.",
    "June slid the ticket under the drawer. A bell rang in the wall. When she looked down, the passenger was gone. Someone had left exact change."]))
STORIES["plots"].append(("The rehearsal room", [
    "I recorded ten seconds of silence in a rehearsal room. When I played it back, someone counted me in.",
    "I clapped on four. On the recording, a second pair of hands clapped a beat ahead. I stopped the tape. The hands kept going.",
    "I unplugged the recorder and followed the sound into the hall. Behind the next door, a woman sat with headphones, editing a waveform that looked exactly like my footsteps.",
    "She lifted one finger to her lips and cut a little gap into the track. For ten seconds I could hear nothing. Then I heard myself count her in."]))
FACTS = [
    ("The star sits off-center", "An elliptical orbit has two foci. The star occupies one.", "https://science.nasa.gov/solar-system/orbits-and-keplers-laws/"),
    ("Watch the planet accelerate", "A planet moves faster when its orbit carries it closer to its star.", "https://science.nasa.gov/learn/basics-of-space-flight/chapter3-3/"),
    ("Equal time, unequal distance", "The line to the star sweeps equal areas in equal times.", "https://science.nasa.gov/learn/basics-of-space-flight/chapter3-3/")]
MOTIFS = {
    "transmissions": ["Tracking drift", "Carrier echo", "The missing horizon"],
    "oasis": ["Interlocking tides", "Orbital loom", "Standing wave garden"]}


def treatment(page, seed, history):
    if page in STORIES or page == "coordinates":
        i = next((i for i in range(len(STORIES.get(page, FACTS))) if str(i) not in {p["subject"] for p in history}), None)
        if i is None:
            return None
        if page in STORIES:
            title, lines = STORIES[page][i]
            return str(i), lines, title + " • Original fiction. " + ("#Bellwether #FictionPodcast" if page == "townfiles" else "#ShortHorror #WeirdFiction")
        title, fact, source = FACTS[i]
        return str(i), [title, fact], title + ". " + fact + " Source: NASA " + source + " #OrbitalMechanics"
    # A distinct arrangement and motion system for each edition.
    i = (int(history[-1]["subject"])+1) % 3 if history else seed % 3
    title = MOTIFS[page][i]
    caption = (f"Recovered frame sequence {seed:08x}. {title}. Fictional archive. #AnalogHorror" if page == "transmissions"
               else f"{title}. Study {seed:08x} follows the low end. #GenerativeArt #AudioReactive")
    return str(i), [title], caption


def subtitle(draw, text):
    words = text.split()
    rows = [""]
    for word in words:
        candidate = (rows[-1]+" "+word).strip()
        if draw.textlength(candidate,font=font(25,True)) > 452:
            rows.append(word)
        else:
            rows[-1] = candidate
    for i,line in enumerate(rows):
        label(draw,(270,704+34*i),line,25,"#f4f1df","ma",True)


def narrate(item, folder):
    # Time each caption from its actual synthesized audio segment.
    samples, captions = [], []
    elapsed = 0
    sr = None
    for paragraph in item["copy"]:
        for sentence in paragraph.replace("?","?.").split(". "):
            sentence = sentence.strip().rstrip(".")+"."
            wav = folder/"line.wav"
            subprocess.run(["espeak-ng","-v","en-us" if item["page"]=="plots" else "en-gb",
                            "-s","151","-p","36","-w",str(wav),sentence],check=True)
            with wave.open(str(wav)) as f:
                sr = f.getframerate()
                line = np.frombuffer(f.readframes(f.getnframes()),"<i2").astype(float)
            samples.extend([line,np.zeros(int(sr*.30))])
            elapsed += len(line)/sr+.30
            captions.append((elapsed,sentence))
    signal = np.concatenate(samples)
    t = np.arange(len(signal))/sr
    noise = np.random.default_rng(item["seed"]).normal(0,1,len(signal))
    wind = np.convolve(noise,np.ones(33)/33,"same")
    signal = signal*.82 + 420*np.sin(2*math.pi*49*t)*(1+.3*np.sin(.7*t)) + 620*wind
    output = folder/"narration.wav"
    with wave.open(str(output),"wb") as f:
        f.setparams((1,2,sr,0,"NONE","not compressed"))
        f.writeframes(np.clip(signal,-32767,32767).astype("<i2").tobytes())
    return output, elapsed, captions


def draw_frame(item,t,levels,captions):
    page, model = item["page"], int(item["subject"])
    rng = random.Random(item["seed"])
    img = Image.new("RGB",(540,960),"#090d19")
    d = ImageDraw.Draw(img)
    tau = math.tau
    phase = rng.random()*tau
    if page in STORIES:
        # A continuous dolly moves through street lamps or door frames.
        town = page=="townfiles"
        horizon = 455+9*math.sin(t*.6)
        x = 270+24*math.sin(t*.24+phase)
        speed = .15 if town else .10
        for j in range(21,0,-1):
            z = j-(t*speed)%1
            width = 330/max(.15,z*.38)
            y = horizon+width*.75
            left,right = x-width,x+width
            roof = horizon-width*(1.30 if town else 1.7)
            shade = int(30+60/j)
            d.line([(left,y),(left,roof),(right,roof),(right,y)],fill=(shade//2,shade,shade),width=max(1,round(5/z)))
            if town:
                d.line([(left,roof),(left+width*.35,roof-width*.28),(x,roof)],fill="#465352",width=2)
            if math.sin(t*3+j)>.0:
                d.ellipse((right-4,roof+5,right+4,roof+11),fill="#f5c782")
        shadow = x+55*math.sin(t*.36+model)
        d.ellipse((shadow-7,horizon-17,shadow+7,horizon-3),fill="#070a0c")
        d.polygon([(shadow,horizon-5),(shadow-13,horizon+41),(shadow+12,horizon+41)],fill="#070a0c")
        subtitle(d,next((s for end,s in captions if end>t),captions[-1][1]))
    elif page=="coordinates":
        e=.52
        def orbit(time):
            m=time*tau/7
            a=m
            for _ in range(6):
                a-=(a-e*math.sin(a)-m)/(1-e*math.cos(a))
            return (270+190*math.cos(a),450+190*math.sqrt(1-e*e)*math.sin(a))
        star=(270+190*e,450)
        for _ in range(115):
            px,py=rng.randrange(540),rng.randrange(960)
            d.point((px,py),fill="#a8bbd4")
        d.line([orbit(i/30) for i in range(211)],fill="#728aa6",width=2)
        if model==2:
            for moment in (0,3.5):
                d.polygon([star]+[orbit(moment+k/50) for k in range(36)],fill="#395c70")
        px,py=orbit(t)
        d.ellipse((star[0]-10,440,star[0]+10,460),fill="#ffe0a8")
        d.ellipse((px-7,py-7,px+7,py+7),fill="#83d6fa")
        subtitle(d,item["copy"][int(t>=4)])
    else:
        bass,mid,high = levels
        analog=page=="transmissions"
        n=rng.randint(3,8)
        for j in range(58):
            u=j/57
            pts=[]
            for k in range(95):
                v=k/94
                theta=tau*v
                if analog:
                    x=540*v
                    y=250+460*u+(18+22*bass)*math.sin((n+model)*v*tau+t*(1+model)+u*5+phase)
                    x+=model*7*math.sin(t*9+j*.3)*high
                elif model==0:
                    x=270+(70+155*u)*math.cos(theta+t*.25+phase)
                    y=475+145*math.sin(theta*2+t*.5+phase)+150*(u-.5)+20*bass*math.sin(theta*n)
                elif model==1:
                    x=270+195*math.cos(theta+u*3+t*.3)*math.sin(theta*n+t*.45)
                    y=480+(70+160*u)*math.sin(theta+u*2+t*.3)
                else:
                    x=25+490*v
                    y=280+390*u+66*math.sin(theta*2+t+phase)*math.cos(u*n+theta)+18*mid*math.sin(theta*3)
                pts.append((x,y))
            col=(34,int(76+145*u),int(76+87*bass)) if analog else (int(92+130*u),int(75+130*(1-u)),int(170+80*high))
            d.line(pts,fill=col,width=2)
        if analog:
            for y in range(0,960,5):
                d.line((0,y,540,y),fill="#111d23")
            label(d,(46,180),item["copy"][0].upper(),19,"#99bbae")
    return img


def produce(item,path,track):
    if item["page"] in STORIES:
        audio,duration,captions=narrate(item,Path(path).parent)
        bands=None
    else:
        audio=ROOT/track["file"]
        bands=features(audio)
        duration=18 if item["page"]=="coordinates" else 12
        captions=[]
    fps=30
    cmd=[FF,"-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s","540x960","-r",str(fps),"-i","-"]
    if bands is not None:
        cmd+=["-stream_loop","-1"]
    cmd+=["-i",str(audio),"-map","0:v","-map","1:a","-map_metadata","-1","-map_chapters","-1","-t",str(duration),"-vf","scale=1080:1920:flags=lanczos",
          "-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",str(path)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for i in range(math.ceil(duration*fps)):
            levels=bands[i%len(bands)] if bands is not None else None
            proc.stdin.write(draw_frame(item,i/fps,levels,captions).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Reel encoder failed")


def check_export(page, path):
    import json
    probe = subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)])
    info = json.loads(probe)
    video = next(s for s in info["streams"] if s["codec_type"]=="video")
    audio = next(s for s in info["streams"] if s["codec_type"]=="audio")
    limits = {"townfiles":(30,75),"plots":(30,90),"transmissions":(12,30),"coordinates":(15,35)}
    lower, upper = limits.get(page,(10,25))
    if (video["width"], video["height"], video["codec_name"], audio["codec_name"]) != (1080,1920,"h264","aac"):
        raise ValueError("Unexpected reel dimensions or encoding")
    duration=float(info["format"]["duration"])
    if not lower-.05 <= duration <= upper+.05:
        raise ValueError("Reel duration outside this brand's specified range")
    # Reject a blank or frozen export even when the container metadata looks valid.
    buf=subprocess.check_output([FF,"-v","error","-i",str(path),"-vf","fps=1,scale=80:144,format=gray","-an","-f","rawvideo","-"])
    frames=np.frombuffer(buf,np.uint8).reshape(-1,144,80).astype(float)
    if len(frames)<2 or np.percentile(frames.std(axis=(1,2)),75)<5 or np.max(np.abs(np.diff(frames,axis=0)).mean(axis=(1,2)))<.35:
        raise ValueError("Export failed image contrast or motion checks")
