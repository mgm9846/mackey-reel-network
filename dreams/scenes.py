"""Generate six different portrait environments and check them before projection."""
import json, io, os, sys, time, hashlib, re
from pathlib import Path
import numpy as np
from PIL import Image
from services import generate, digest
from stories import art, seed, make_start, signature

def fingerprint(im):
    a=np.asarray(im.convert('L').resize((17,16),Image.Resampling.LANCZOS)).astype('f')
    return np.packbits(a[:,1:]>a[:,:-1]).tobytes().hex()

def acceptable(im,prev):
    if min(im.size)<1000 or abs(im.width/im.height-9/16)>.022: return 'size'
    y=np.asarray(im.convert('L').resize((260,462)),dtype='f')
    if np.std(y)<18 or not 22<y.mean()<226 or np.mean(y<4)>.52 or np.mean(y>249)>.33: return 'exposure'
    if np.abs(np.diff(y,axis=0)).mean()<1.6:return 'detail'
    fp=fingerprint(im)
    if any((int(fp,16)^int(f,16)).bit_count()<39 for f in prev):return 'near copy'
    return None

def build(s,root,previous,allow=True,attempt=0):
    folder=root/s['id'];folder.mkdir(exist_ok=True,parents=True)
    hashes=[]
    for i,c in enumerate(s['scenes']):
        f=folder/('%d.jpg'%i)
        for a in range(3):
            if f.exists() and not a:b=f.read_bytes()
            else:
                if not allow:raise RuntimeError('Missing reviewed plate')
                try:b=generate(art(c),seed(s['id']+':%d:%d'%(i,a+3*attempt)))
                except RuntimeError:
                    if a==2:raise
                    time.sleep(5*(a+1));continue
            try:im=Image.open(io.BytesIO(b)).convert('RGB')
            except (OSError, ValueError):continue
            reason=acceptable(im,previous+hashes)
            if reason:
                print('Candidate rejected:',reason,flush=True);continue
            f.write_bytes(b);hashes.append(fingerprint(im));break
        else:raise RuntimeError('Scene failed quality gate')
        print('Generated',s['number'],i,hashes[-1][:7],flush=True)
    return hashes
if __name__=='__main__':
    prev=[]
    for i in range(3):
        s=make_start(i)
        prev+=build(s,Path('plates'),prev)
    print('Verified',len(prev),'distinct high-res sources')

