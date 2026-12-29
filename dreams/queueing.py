"""Only @dreams_from_another_life. Use the channel-bound API and never 'share now'."""
from pathlib import Path
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
import base64, json, os, re, subprocess as sp
import requests
from services import api,snapshot,media,graph,digest,ORG,CHANNEL,HANDLE
from stories import signature, norm, hashed

NY=ZoneInfo('America/New_York')
SLOTS=[(9,15),(15,15),(21,15)]
STATE=Path('dreams/ledger')
def all_records():
    return sorted([json.loads(p.read_text()) for p in STATE.glob('*.json')],key=lambda p:p['number'])
def dt(x):return datetime.fromisoformat(x.replace('Z','+00:00')).astimezone(NY)
def timekey(x):return dt(x).strftime('%Y-%m-%d-%H%M')
def checkpoint(rec):
    assert re.fullmatch('[0-9a-f]{16}',rec['id'])
    path=STATE/(rec['id']+'.json')
    STATE.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(rec,indent=1,sort_keys=True)+'\n')
    def git(*cmd):return sp.check_output(['git',*cmd],text=True).strip()
    git('add',str(path))
    if not git('diff','--cached','--name-only'):return
    if git('diff','--cached','--name-only')!=str(path):raise RuntimeError('Unexpected staged path')
    git('commit','-m','Dreams '+rec['slot']+' '+rec['status'])
    git('push','origin','HEAD:refs/heads/main')
    print('Receipt',rec['slot'],rec['status'],flush=True)
def open_times(posts,records,now,days=4):
    now=now.astimezone(NY); occupied=set();posted=set(); daycounts={}
    def reserve(t,k):
        occupied.add(t.strftime('%Y-%m-%d-%H%M'))
        daycounts.setdefault(t.date(),set()).add(k)
    for p in posts:
        if p.get('channelId')!=CHANNEL:raise RuntimeError('Wrong destination')
        t=p.get('dueAt') or p.get('sentAt')
        if t:
            t=dt(t)
            if p['status'] in ('draft','needs_approval','error'):occupied.add(t.strftime('%Y-%m-%d-%H%M'))
            else:reserve(t,p['id'])
        posted.add(p['id'])
    for r in records:
        if r.get('post') not in posted:reserve(dt(r['due']),r.get('post') or r['id'])
    slots=[]
    n=sum(p['status'] in ('scheduled','sending') for p in posts)
    for d in range(days):
        for h,m in SLOTS:
            t=datetime.combine(now.date()+timedelta(days=d),time(h,m),NY)
            if n+len(slots)>=8:return slots
            if t<now+timedelta(minutes=27) or t.strftime('%Y-%m-%d-%H%M') in occupied:continue
            if len(daycounts.get(t.date(),[]))>=3:continue
            reserve(t,t.isoformat())
            slots.append(t)
    return slots
def upload(f):
    enc=lambda t:base64.b64encode(t.encode()).decode()
    headers={'Authorization':'Bearer '+os.environ['BUFFER_API_KEY'],'Tus-Resumable':'1.0.0',
             'Content-Type':'application/offset+octet-stream','Upload-Length':str(f.stat().st_size),
             'Upload-Metadata':'filename '+enc('dream-'+f.name)+',organizationId '+enc(ORG)}
    with f.open('rb') as data:
        r=requests.post('https://uploads.buffer.com/uploads',data=data,headers=headers,timeout=240,allow_redirects=False)
    if r.status_code not in [200,201]:raise RuntimeError('Buffer upload HTTP '+str(r.status_code))
    a=r.json();v=a.get('video') or {}
    if a.get('status')!='ready' or not a.get('id') or (v.get('width'),v.get('height'),v.get('frameRate'))!=(1080,1920,30) or abs((v.get('durationMs') or 0)-20000)>38:
        print('Buffer upload status',a.get('status'),[v.get(x)for x in ('width','height','durationMs','frameRate')])
        raise RuntimeError('Uploaded media failed verification')
    print('Verified Buffer media 1080 x 1920 at 30 fps')
    return a['id']
def confirm(r,p):
    md=p.get('metadata') or {}
    if not (p['channelId']==CHANNEL and p['status'] in ('scheduled','sending','sent') and p['schedulingType']=='automatic'
       and dt(p['dueAt'])==dt(r['due']) and digest(p['text'].encode())==r['caption']
       and [a['id'] for a in p['assets']]==[r['asset']] and md.get('type')=='reel' and md.get('shouldShareToFeed') and md.get('isAiGenerated')):
        raise RuntimeError('Scheduled post changed or incomplete')
    if md.get('firstComment') not in (None,'',r['comment']):raise RuntimeError('Unexpected first comment')
    r.update(post=p['id'],status='scheduled',promo='buffer' if md.get('firstComment') else 'after')
    checkpoint(r)
    print('Scheduled',r['slot'],'promo',r['promo'])
def reconcile(pending,posts):
    for r in pending:
        if r['status']!='claim':continue
        matches=[p for p in posts if [x['id'] for x in p['assets']]==[r['asset']] and digest(p['text'].encode())==r['caption']]
        if len(matches)!=1:raise RuntimeError('Uncertain submission, blocking duplicate')
        confirm(r,matches[0])
def create(r,s,with_comment=True):
    meta={'type':'reel','shouldShareToFeed':True,'isAiGenerated':True}
    if with_comment:meta['firstComment']=s['comment']
    params={'channelId':CHANNEL,'schedulingType':'automatic','mode':'customScheduled','dueAt':r['due'],
            'text':s['caption'],'assets':[{'video':{'id':r['asset']}}],'metadata':{'instagram':meta}}
    q='''mutation($input:CreatePostInput!) {createPost(input:$input) {__typename ... on PostActionSuccess {post{id}} ... on MutationError{message}}}'''
    res=api(q,{'input':params})['createPost']
    if res.get('post'):return res['post']['id']
    msg=res.get('message','').lower()
    print('Buffer declined',res['__typename'],'comment restriction',bool('comment' in msg))
    if with_comment and 'comment' in msg and any(w in msg for w in ('plan','upgrade','paid','available','subscription','premium','support','access','allow')):
        posts=snapshot()
        if any(any(a['id']==r['asset'] for a in p['assets']) or p['text']==s['caption'] or (p.get('dueAt') and timekey(p['dueAt'])==r['slot']) for p in posts):raise RuntimeError('Reconcile before fallback')
        if r['slot'] not in [timekey(t.isoformat()) for t in open_times(posts,[x for x in all_records() if x['id']!=r['id']],datetime.now(NY))]:raise RuntimeError('Slot unavailable')
        print('Promo via verified Instagram owner after publication')
        return create(r,s,False)
    r['status']='declined';checkpoint(r)
    raise RuntimeError('Buffer rejected scheduling. No immediate publishing.')
def tokens(txt):
    ignored=set('what when where which who how are you your yours to of the in on with for one an at does a and is it its s this that have i if can do or my again we be go'.split())
    return sorted({hashed(t)[:9] for t in norm(txt).split() if t not in ignored})
def duplicate(s,history):
    bag=set(tokens(s['hook']))
    for r in history:
        prev=set(r['words'])
        if r['id']==s['id'] or r['caption']==digest(s['caption'].encode()) or r['comment']==s['comment']:return True
        if len(prev&bag)/max(1,len(prev|bag))>=.60:return True
        if set(r['scenes'])&{signature(c['prompt'])[:16] for c in s['scenes']}:return True
    return False
def record(s,due,sha,fp):
    return {'id':s['id'],'slot':timekey(due),'due':due,'number':s['number'],'caption':digest(s['caption'].encode()),'words':tokens(s['hook']),
            'scenes':[signature(c['prompt'])[:16] for c in s['scenes']],'comment':s['comment'],'video':sha,'frames':fp,'topic':s.get('topic',['snow day bedroom','midnight hotel pool','road trip stop'][s['number']%3])}
def schedule(s,due,movie,sha,fp):
    posts=snapshot();hist=all_records();reconcile(hist,posts)
    if any(h['status']=='declined' for h in hist):raise RuntimeError('Prior rejection requires reconciliation')
    if dt(due) not in open_times(posts,hist,datetime.now(NY)):raise RuntimeError('Slot not available')
    if digest(movie.read_bytes())!=sha or any(h['video']==sha for h in hist) or duplicate(s,hist) or any(signature(p['text'])==signature(s['caption']) for p in posts):raise RuntimeError('Duplicate or modified film')
    r=record(s,due,sha,fp)
    r.update(status='claim',asset=upload(movie),made=datetime.now(timezone.utc).date().isoformat())
    checkpoint(r)
    post=create(r,s,not any(x.get('promo')=='after' for x in hist))
    verified=[p for p in snapshot() if p['id']==post]
    if len(verified)!=1:raise RuntimeError('Buffer receipt not visible yet')
    confirm(r,verified[0])
    return r

def comments():
    now=datetime.now(NY)
    hist=all_records()
    todo=[r for r in hist if r['status'] in ('scheduled','commenting') and dt(r['due'])<=now-timedelta(minutes=3)]
    if not todo:print('No song comments due');return
    posts=snapshot();owned=media()
    for r in todo:
        match=[p for p in posts if p['id']==r['post'] and p['channelId']==CHANNEL and digest(p['text'].encode())==r['caption'] and [a['id'] for a in p['assets']]==[r['asset']]]
        if len(match)!=1 or match[0]['status']!='sent':
            if now-dt(r['due'])>timedelta(hours=3):raise RuntimeError('Scheduled reel not confirmed sent')
            continue
        sent=dt(match[0]['sentAt'])
        found=[m for m in owned if m.get('username')==HANDLE and m.get('media_product_type')=='REELS' and abs((dt(m['timestamp'])-sent).total_seconds())<1200 and digest(m.get('caption','').encode())==r['caption']]
        if len(found)!=1:raise RuntimeError('Instagram identity not confirmed')
        mid=found[0]['id']
        def get():
            data=graph('GET',mid+'/comments',params={'fields':'id,text,username','limit':100})
            own=[c for c in data['data'] if c.get('username')==HANDLE and ('how lucky we were' in norm(c.get('text','')) or c.get('id')==r.get('comment_id'))]
            if own:return own[0]['id']
            if data.get('paging',{}).get('next'):raise RuntimeError('Comment search incomplete')
        cid=get()
        if not cid:
            if r['status']=='commenting':raise RuntimeError('Pending comment requires verification')
            if now-sent<timedelta(minutes=8):continue
            if now-sent>timedelta(hours=48):raise RuntimeError('Comment slot was missed')
            r.update(status='commenting',media=mid);checkpoint(r)
            r['comment_id']=graph('POST',mid+'/comments',data={'message':r['comment']})['id'];checkpoint(r)
            cid=get()
            if not cid:raise RuntimeError('Comment has not been confirmed')
        r.update(status='published',media=mid,comment_id=cid);checkpoint(r)
        print('Verified published reel and song comment',r['slot'])

