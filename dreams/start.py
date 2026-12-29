"""One-time bootstrap. Use the reviewed art, no regeneration, no edits."""
import json
from pathlib import Path
from datetime import datetime,timezone,timedelta
from queueing import all_records,open_times,snapshot,schedule,NY,reconcile,comments
from stories import make_start
from scenes import build
from geometry import load_models,prepare
from film import render,verify
from services import digest

if __name__=='__main__':
    rows=snapshot()
    hist=all_records()
    reconcile(hist,rows)
    if any(r['status']=='declined' for r in hist):raise RuntimeError('Unresolved Buffer rejection')
    due=open_times(rows,hist,datetime.now(NY))
    work=Path('out'); song=Path('clip.m4a')
    photos=Path('plates'); pics=[];models=None
    proof=json.loads(Path('dreams/opening.json').read_text())
    for i in range(3):
        s=make_start(i)
        if any(r['id']==s['id'] for r in hist):continue
        if not due:break
        t=due.pop(0)
        for j in range(6):
            f=photos/s['id']/(str(j)+'.jpg')
            if digest(f.read_bytes())!=proof[s['id']][j]: raise RuntimeError('Different source from review')
        fp=build(s,photos,pics,allow=False);pics+=fp
        if models is None:models=load_models(Path('models'))
        prepare(models,photos,s,work)
        dest=render(s,work,Path('finished'),song)
        sha=verify(dest,song)
        schedule(s,t.astimezone(timezone.utc).isoformat(),dest,sha,fp)

