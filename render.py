import math
import os
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
CARDS = [row.split("|") for row in (ROOT / "campaigns/cards.txt").read_text().splitlines()]
FONT = os.getenv("CARD_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
FF = os.getenv("FFMPEG", "ffmpeg")
W, H = 1080, 1920
DURATION = 12
# Seconds from the beginning of the bundled excerpt to the reveal accent.
ACCENT = 2.786


def lines(draw, words, font):
    result = [""]
    for word in words.split():
        candidate = (result[-1] + " " + word).strip()
        if draw.textlength(candidate, font=font) > 815 and result[-1]:
            result.append(word)
        else:
            result[-1] = candidate
    return result


def render(page, seed, style, path, track=None):
    track = track or {"file":"music/dead-signal.m4a"}
    accent = track.get("reveal_seconds", ACCENT)
    import random
    rng = random.Random(seed)
    font = ImageFont.truetype(FONT, 78)
    ink = "#102d1b"
    bg = ["#a8eb87", "#a2db93", "#b5ef9f"][style]
    base = Image.new("RGB", (W, H), bg)
    draw = ImageDraw.Draw(base)
    if page == "cards":
        _, setup, payoff = CARDS[seed % len(CARDS)]
        top, bottom = (lines(draw, phrase, font) for phrase in (setup, payoff))
        y = (H - (len(top) + len(bottom)) * 94 - 55) // 2 - 30
        for line in top:
            draw.text((115, y), line, font=font, fill=ink, anchor="lt")
            y += 94
        payoff_y = y + 55
    else:
        pts = []
        for i in range(501):
            a = 2 * math.pi * i / 500
            k = 2 + seed % 9
            r = 315 + (68 + seed % 40) * math.cos(k * a)
            pts.append((540 + r * math.cos(a), 960 + r * math.sin(a)))
        bars = list(range(1, 31))
        rng.shuffle(bars)
        steps = [bars.copy()]
        for end in range(len(bars)-1, 0, -1):
            for i in range(end):
                if bars[i] > bars[i+1]:
                    bars[i], bars[i+1] = bars[i+1], bars[i]
                    steps.append(bars.copy())

    def frame(t):
        img = base.copy()
        d = ImageDraw.Draw(img)
        if page == "cards":
            offset = round(8 * max(0, 1-t/.34)**2)
            if offset:
                img = Image.new("RGB", base.size, bg)
                img.paste(base, (0, offset))
                d = ImageDraw.Draw(img)
            progress = min(1, max(0, (t-accent)/.26))
            if progress:
                y = payoff_y + round(16*(1-progress)**2)
                color = tuple(round(b+(f-b)*progress) for b,f in zip(base.getpixel((0,0)),(16,45,27)))
                for line in bottom:
                    d.text((115, y), line, font=font, fill=color, anchor="lt")
                    y += 94
        elif page == "curves":
            img.paste("#101722", (0,0,W,H))
            n = min(501, 5 + int(496*t/9))
            d.line(pts[:n], fill=["#adc9ff","#ffc2d1","#afeacc"][style], width=10)
            x,y = pts[n-1]
            d.ellipse((x-15,y-15,x+15,y+15), fill="white")
        else:
            img.paste("#181321", (0,0,W,H))
            values = steps[min(len(steps)-1, int(t/9*(len(steps)-1)))]
            for i,v in enumerate(values):
                x = 129 + i*28
                d.rounded_rectangle((x,1250-v*20,x+20,1250),radius=9,
                                    fill=["#ffac84","#a6b8ff","#ebc0ef"][style])
        return img

    sheet = Image.new("RGB",(540,320))
    for i,t in enumerate([0,accent+0.3,10]):
        sheet.paste(frame(t).resize((180,320)),(180*i,0))
    sheet.save(Path(path).with_suffix(".jpg"))
    cmd = [FF,"-y","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24","-s","1080x1920",
           "-r","30","-i","-","-i",str(ROOT/track["file"]),"-c:v","libx264",
           "-preset","veryfast","-crf","21","-pix_fmt","yuv420p","-c:a","copy",
           "-movflags","+faststart","-t","12",str(path)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for i in range(DURATION*30):
            proc.stdin.write(frame(i/30).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Video encode failed")
