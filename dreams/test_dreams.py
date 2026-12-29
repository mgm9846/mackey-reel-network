"""Offline regression tests. No contact with Buffer or Instagram."""
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from datetime import datetime,timedelta,timezone
import unittest,json
import queueing as q
import services, editorial, daily
from stories import make_start,signature
from film import titles
from copy import deepcopy

class Dreams(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,29,5,20,tzinfo=q.NY)
        self.t=q.open_times([],[],self.now)
    def post(self,i):
        return {'channelId':q.CHANNEL,'dueAt':self.t[i].isoformat(),'id':str(i),'status':'scheduled'}
    def test_slot(self):
        self.assertEqual([t.hour for t in self.t[:3]],[9,15,21])
        self.assertEqual(q.open_times([self.post(0),self.post(2)],[],self.now)[0],self.t[1])
        self.assertEqual(q.open_times(list(map(self.post,range(8))),[],self.now),[])
        self.assertEqual(q.open_times([self.post(0)|{'status':'draft'}],[],self.now)[0],self.t[1])
        with self.assertRaises(RuntimeError):q.open_times([self.post(0)|{'channelId':'other'}],[],self.now)
        self.assertEqual(q.open_times([],[],self.t[0]-timedelta(minutes=5))[0],self.t[1])
        self.assertEqual(q.open_times([self.post(0)|{'status':'sent'}],[],self.now)[0],self.t[1])
    def test_three_per_day_with_existing_off_grid(self):
        extra=self.post(0)|dict(id='extra',dueAt=(self.t[1]+timedelta(hours=1)).isoformat())
        self.assertEqual(q.open_times([self.post(0),self.post(1),extra],[],self.now)[0],self.t[3])
    def test_dst(self):
        for dt in [datetime(2027,3,13,2,tzinfo=q.NY),datetime(2027,11,6,2,tzinfo=q.NY)]:
            planned=q.open_times([],[],dt)
            self.assertEqual([x.hour for x in planned[:6]],[9,15,21]*2)
            self.assertNotEqual(planned[0].utcoffset(),planned[3].utcoffset())
    def test_noncycling(self):
        self.assertEqual(len({signature(x[1])for x in editorial.SEEDS}),20)
        self.assertEqual(len({signature(x[2])for x in editorial.SEEDS}),20)
        a=make_start(0); b=make_start(1)
        r=q.record(a,self.t[0].isoformat(),'movie',[])
        self.assertTrue(q.duplicate(a,[r]))
        self.assertFalse(q.duplicate(b,[r]))
        self.assertTrue(q.duplicate(b | dict(caption=a['caption']),[r]))
        self.assertTrue(q.duplicate(b | dict(hook=a['hook']+' now'),[r]))
        self.assertTrue(q.duplicate(b | dict(comment=a['comment']),[r]))
        with TemporaryDirectory() as tmp:
            for x in editorial.SEEDS:titles(dict(hook=editorial.wrap(x[1]),number=4),Path(tmp))
    def test_unknown_source(self):
        with self.assertRaises(RuntimeError):q.reconcile([dict(status='claim',asset='A')],[])
    def test_second_comment(self):
        s=make_start(1)
        t=datetime.now(q.NY)-timedelta(minutes=22)
        r=q.record(s,t.isoformat(),'abc',[])|dict(post='P',status='scheduled',asset='video')
        p=self.post(0)|dict(id='P',sentAt=t.isoformat(),status='sent',text=s['caption'],assets=[{'id':'video'}])
        m=dict(id='1',timestamp=t.isoformat(),caption=p['text'],media_product_type='REELS',username=q.HANDLE)
        already=[];written=[]
        def reply(method,path,**kw):
            if method=='GET':return dict(data=already)
            self.assertEqual('1/comments',path)
            self.assertIn('how lucky we were',kw['data']['message'])
            already.append(dict(id='10',text=s['comment'],username=q.HANDLE))
            written.append(1);return {'id':'10'}
        with patch.object(q,'all_records',lambda:[r]),patch.object(q,'snapshot',lambda:[p]),patch.object(q,'media',lambda:[m]),patch.object(q,'graph',reply),patch.object(q,'checkpoint',lambda r:None):
            q.comments()
            r['status']='scheduled';q.comments()
            self.assertEqual([1],written)
            r['status']='scheduled';m['username']='somebodyelse'
            with self.assertRaises(RuntimeError):q.comments()
            self.assertEqual([1],written)
if __name__=='__main__':unittest.main()

