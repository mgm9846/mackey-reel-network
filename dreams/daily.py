"""Rolling queue and verified comment worker. Never retry a publication by guesswork."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import json,os,sys,shutil
from queueing import *
from services import *
from stories import *
from editorial import fresh

def verify_ledger(rows,hist):
    reconcile(hist,rows)
    if any(r['status']=='declined' for r in hist):raise RuntimeError('Unresolved Buffer decline')
    current={p['id']:p for p in rows}
    for r in hist:
        if r['status']=='scheduled' and dt(r['due'])>datetime.now(NY):
            if r['post'] not in current:raise RuntimeError('Queued post missing')
            p=current[r['post']]
            if (p['status'] not in ('scheduled','sending') or dt(p['dueAt'])!=dt(r['due']) or
                p['schedulingType']!='automatic' or digest(p['text'].encode())!=r['caption'] or
                [a['id'] for a in p['assets']]!=[r['asset']] or
                p['metadata']['type']!='reel' or not p['metadata']['isAiGenerated'] or
                not p['metadata']['shouldShareToFeed']):raise RuntimeError('Queued film no longer matches')
    print('Verified ledger',len(hist),'total queue',sum(p['status']=='scheduled' for p in rows))

def plan():
    rows=snapshot();history=all_records();verify_ledger(rows,history)
    if len(history)<3:raise RuntimeError('Initial launch incomplete')
    now=datetime.now(NY)
    # Conservative cap. At most three new films per UTC day, <=18 images plus rejects.
    today=now.astimezone(timezone.utc).date().isoformat()
    count=sum(r.get('made')==today for r in history)
    remaining=min(3-count,6-sum(p['status'] in ('scheduled','sending') for p in rows))
    times=open_times(rows,history,now)[:max(0,remaining)]
    Path('planned.json').write_text(json.dumps([t.astimezone(timezone.utc).isoformat() for t in times]))
    print('Planned',len(times),'new productions')
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a') as w:print('todo='+str(len(times)),file=w)
def produce():
    from scenes import build
    from film import render,verify,titles
    from geometry import load_models,prepare
    work=Path('out');song=Path('clip.m4a')
    times=json.loads(Path('planned.json').read_text())
    if not times:return
    models=load_models(Path('models'))
    for t in times:
        hist=all_records();n=max(r['number'] for r in hist)+1
        if dt(t)<datetime.now(NY)+timedelta(minutes=28):continue
        s=fresh(n,hist)
        folder=work/s['id'];folder.mkdir(parents=True,exist_ok=True)
        titles(s,folder)
        fp=build(s,Path('plates'),[h for r in hist for h in r['frames']])
        for i in range(3):
            try:
                prepare(models,Path('plates'),s,work)
                break
            except RuntimeError as e:
                if str(e) not in ['Human figure in an empty scene','Water story lacks visible water'] or i>=2:raise
                # Retry only the offending angle. The hook and validated choices stay intact.
                from geometry import failed_index
                j=failed_index
                (Path('plates')/s['id']/(str(j)+'.jpg')).unlink(missing_ok=True)
                s['scenes'][j]['prompt']+=' Unoccupied open landscape. '+('Half the picture must be rippling water. ' if s['scenes'][j]['weather']=='water' else 'Absolutely empty, nobody around. ')+('Early evening.' if i==0 else 'Distant view.')
                fp=build(s,Path('plates'),[h for r in hist for h in r['frames']],attempt=i+1)
        movie=render(s,work,Path('finished'),song)
        sha=verify(movie,song)
        schedule(s,t,movie,sha,fp)
        shutil.rmtree(folder)
        movie.unlink()
def audit():
    rows=snapshot();hist=all_records();verify_ledger(rows,hist)
    can_read()
    try:
        uid=os.environ['IG_ID']
        # Only report the three-state comment permission, never token/user data.
        v=os.environ['GRAPH_VERSION']
        resp=requests.get('https://graph.facebook.com/'+v+'/me/permissions',headers={'Authorization':'Bearer '+os.environ['IG_TOKEN']},timeout=30,allow_redirects=False)
        permissions=resp.json().get('data',[])
        if permissions:print('IG comment permission',any(p.get('permission') in ('instagram_manage_comments','instagram_business_manage_comments') and p.get('status')=='granted' for p in permissions))
        else:print('IG permission check unavailable')
    except Exception:print('IG permission not readable')
    s=fresh(len(hist)+221,hist);print('Planner passed unseen premise',len(s['scenes']),'scenes,',len(s['caption']),'characters')
if __name__=='__main__':
    {'produce':produce,'plan':plan,'comments':comments,'audit':audit}[sys.argv[1]]()

