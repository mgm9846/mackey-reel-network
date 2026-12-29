"""Cut on the intro, returning to twelve frames directly before the opening frame."""
import sys,os,subprocess as sp,json,hashlib,math,shutil
from pathlib import Path
import numpy as np
from PIL import ImageFont
from services import digest, AUDIO
from stories import seed,make_start
CUTS=[0,76,190,303,398,493,588,600]
here=Path(__file__).parent.resolve()

def stamp(n):
    t=round(100*n/30);return '%d:%02d:%02d.%02d'%(t//360000,t//6000%60,t//100%60,t%100)
def titles(s,folder):
    font=next((p for p in ['/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf','/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf','/System/Library/Fonts/Supplemental/Arial Bold.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf']if Path(p).exists()),None)
    if not font:raise RuntimeError('missing headline font')
    body=s['hook'].strip()
    if any(c in body for c in ['\\','{','}','<','>']):raise ValueError('Bad typography')
    maxw=842
    for size in range(82,52,-1):
        ft=ImageFont.truetype(font,size)
        if max(ft.getlength(l) for l in body.splitlines())<maxw:break
    else:raise ValueError('Overset opening')
    family=ft.getname()[0]
    # ASS font sizing uses nominal line height rather than em.
    data=f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Heading,{family},{round(size*1.105)},&H00FFFFFF,&H00FFFFFF,&H14080605,&H9C000000,-1,0,0,0,100,100,0,0,1,4.4,3.4,5,0,0,0,1
Style: Number,{family},124,&H00FFFFFF,&H00FFFFFF,&H1B080605,&H99000000,-1,0,0,0,100,100,0,0,1,5.4,3.7,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def add(a,b,style,tags,copy):
        nonlocal data
        data+='Dialogue: 0,'+stamp(a)+','+stamp(b)+','+style+',,0,0,0,,{'+tags+'}'+copy+'\n'
    lines=body.splitlines(); gap=[size*1.09 if l else size*.57 for l in lines]
    y=(453 if s["number"]==1 else 785)-sum(gap)/2
    for i,l in enumerate(lines):
        if l.strip():
            tags=r'\an5\pos(515,%d)\fad(0,100)'%round(y+gap[i]/2)
            add(0,CUTS[1],'Heading',tags,l.strip())
        y+=gap[i]
    for j in range(1,6):add(CUTS[j],CUTS[j+1],'Number',r'\an5\pos(522,291)\fscx93\fscy93\t(0,135,\fscx100\fscy100)\fad(35,80)',str(j))
    (folder/'display.ass').write_text(data)
def compile_motion(work):
    work.mkdir(exist_ok=True,parents=True)
    app=(work/'motion').resolve()
    if not app.exists() or app.stat().st_mtime<(here/'motion.cpp').stat().st_mtime:
        flags=[] if sys.platform=='darwin' else ['-fopenmp','-march=native']
        sp.run(['c++','-std=c++17','-O3','-ffast-math',*flags,str(here/'motion.cpp'),'-o',str(app)],check=True)
    return app

def render(s,work,media,song,quick=False):
    folder=work/s['id']; titles(s,folder); media=media.resolve();media.mkdir(exist_ok=True,parents=True)
    assert digest(song.read_bytes())==AUDIO
    movie=media/(s['id']+'.mp4')
    app=compile_motion(work)
    options=['-c:v','libx264','-preset','veryfast' if not quick else 'ultrafast','-crf','16','-g','60','-maxrate','24M','-bufsize','38M','-threads','3','-pix_fmt','yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709']
    output='scale=1080:1920:out_color_matrix=bt709,format=yuv420p,ass=display.ass'
    if quick:output+=',scale=450:800'
    cmd=['ffmpeg','-y','-v','error','-f','rawvideo','-s','1080x1920','-pix_fmt','rgb24','-framerate','30','-i','pipe:0','-i',str(song.resolve()),'-vf',output,'-map','0:v:0','-map','1:a:0','-map_metadata','-1','-map_chapters','-1',*options,'-c:a','copy','-t','20','-movflags','+faststart',str(movie)]
    step=5 if quick else 1
    frame=1080*1920*3
    end=[]
    with sp.Popen(cmd,stdin=sp.PIPE,cwd=folder) as enc:
        for i,c in enumerate(s['scenes']):
            total=88 if not i else CUTS[i+1]-CUTS[i]
            with sp.Popen([str(app),str(s['number']),str(i),c['weather'],str(seed(s['id'])%20000000),str(step)],env=dict(os.environ,OMP_NUM_THREADS='3'),stdout=sp.PIPE,cwd=folder) as gen:
                for j in range(0,total,step):
                    data=gen.stdout.read(frame)
                    if len(data)!=frame:raise RuntimeError('Incomplete scene')
                    for offset in range(j,min(total,j+step)):
                        if not i and offset<12:end.append(data)
                        else:enc.stdin.write(data)
                if gen.wait():raise RuntimeError('Motion render failed')
        for d in end:enc.stdin.write(d)
        enc.stdin.close()
        if enc.wait():raise RuntimeError('Encode failed')
    print('Encoded',s['id'],movie.stat().st_size,flush=True)
    return movie

def verify(movie,song):
    if not 1200000<=movie.stat().st_size<99000000:raise RuntimeError('Asset size out of range')
    if shutil.which('ffprobe'):
        info=json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(movie)]))
        v,=[x for x in info['streams'] if x['codec_type']=='video']
        a,=[x for x in info['streams'] if x['codec_type']=='audio']
        if (v['width'],v['height'],v['avg_frame_rate'],v['codec_name'],int(v['nb_frames']),a['codec_name'],a['channels'])!=(1080,1920,'30/1','h264',600,'aac',2) or abs(float(info['format']['duration'])-20)>.033:raise ValueError('Encoding check failed')
    raw=sp.check_output(['ffmpeg','-v','error','-xerror','-i',str(movie),'-an','-vf','scale=108:192','-f','rawvideo','-pix_fmt','gray','-'])
    x=np.frombuffer(raw,np.uint8).reshape(600,192,108)
    if np.min(x.std((1,2)))<10 or np.min(x.mean((1,2)))<12:raise RuntimeError('Black/flat frame')
    motion=[]
    for a,b in zip(CUTS,CUTS[1:]):
        z=x[a+4:b-2,43:172].astype('f')
        if len(z)<12:continue
        motion.append(round(float(np.abs(z[9:]-z[:-9]).mean()),2))
    if min(motion)<.41:raise ValueError('Static scene')
    if np.abs(x[-1].astype('f')-x[0]).mean()>25:raise ValueError('Loop discontinuity')
    def aud(f):return sp.check_output(['ffmpeg','-v','error','-i',str(f),'-t','20','-map','0:a:0','-f','s16le','-'])
    ref,track=aud(song),aud(movie)
    if ref!=track or len(ref)!=44100*2*2*20:raise RuntimeError('Source soundtrack drift')
    print('Quality verified 600 frames, stereo PCM match, motion',motion,flush=True)
    return digest(movie.read_bytes())
if __name__=='__main__':
    work,media,song=map(Path,sys.argv[1:4])
    for i in range(3):
        movie=render(make_start(i),work,media,song,'--quick' in sys.argv)
        verify(movie,song)

