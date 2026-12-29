"""I/O boundary for Dreams. Secrets live only in the corresponding Action steps."""
import base64, hashlib, json, os, re, sys, time
from pathlib import Path
import requests

ORG = '6b1ad4e16e68f6ee03b3774a'
CHANNEL = '6b1ad5295ead0a865d8435ea'
HANDLE = 'dreams_from_another_life'
AUDIO = '7e293f653c7f34f7dc0fe0d5fcca690fa820e8e946beffd512179e526f96dbd2'
def digest(b): return hashlib.sha256(b).hexdigest()
def music(path):
    data = base64.b64decode(''.join(os.environ['CLIP_%02d'%i] for i in range(24)),validate=True)
    if digest(data) != AUDIO: raise ValueError('Audio digest mismatch')
    Path(path).write_bytes(data)
    print('Verified 20s soundtrack against master excerpt')

def api(q, variables=None):
    a = requests.post('https://api.buffer.com',headers={'Authorization':'Bearer '+os.environ['BUFFER_API_KEY']},json={'query':q,'variables':variables or {}},timeout=45,allow_redirects=False)
    if a.status_code != 200: raise RuntimeError('Buffer HTTP '+str(a.status_code))
    result = a.json()
    if result.get('errors'):
        msg=result['errors'][0].get('message','')
        if 'Cannot query field' in msg or 'Unknown type' in msg:
            print(msg[:155])
        raise RuntimeError('GraphQL request rejected')
    return result['data']

FIELDS='''id status channelId dueAt sentAt schedulingType text metadata { ... on InstagramPostMetadata { type firstComment isAiGenerated shouldShareToFeed } } assets { id }'''
def snapshot():
    query='''query {channels(input:{organizationId:"ORG"}) { id name service isDisconnected isLocked isQueuePaused }
    pending:posts(first:100,input:{organizationId:"ORG",filter:{channelIds:["CHAN"],status:[draft,needs_approval,scheduled,sending]}}){pageInfo{hasNextPage} edges{node{FIELDS}}}
    recent:posts(first:40,input:{organizationId:"ORG",filter:{channelIds:["CHAN"],status:[sent,error]}}){edges{node{FIELDS}}}}'''.replace('FIELDS',FIELDS).replace('ORG',ORG).replace('CHAN',CHANNEL)
    a=api(query)
    matches=[x for x in a['channels'] if x['id']==CHANNEL and x['name']==HANDLE and x['service']=='instagram']
    if len(matches)!=1 or any(matches[0][k] for k in ['isDisconnected','isQueuePaused','isLocked']):
        raise RuntimeError('Dreams destination is not live')
    if a['pending']['pageInfo']['hasNextPage']: raise RuntimeError('Incomplete queue')
    rows=[x['node'] for g in ('pending','recent') for x in a[g]['edges']]
    if any(p['channelId']!=CHANNEL for p in rows): raise RuntimeError('Scope mismatch')
    print('Verified @'+HANDLE,'pending',len(a['pending']['edges']),'recent',len(a['recent']['edges']))
    return rows

def graph(method,path,**kwargs):
    v=os.environ['GRAPH_VERSION']
    if not re.fullmatch(r'v\d+\.\d+',v) or not re.fullmatch(r'\d+(?:/(?:media|comments))?',path): raise ValueError('Meta route')
    try:
        res=requests.request(method,'https://graph.facebook.com/'+v+'/'+path,headers={'Authorization':'Bearer '+os.environ['IG_TOKEN']},timeout=35,allow_redirects=False,**kwargs)
    except requests.RequestException:
        raise RuntimeError('Meta transport error') from None
    if res.status_code!=200:
        raise RuntimeError('Meta status %d code %s'%(res.status_code,res.json().get('error',{}).get('code')))
    return res.json()
def media():
    uid=os.environ['IG_ID']
    account=graph('GET',uid,params={'fields':'id,username'})
    if account.get('id')!=uid or account.get('username')!=HANDLE:raise ValueError('Wrong social account')
    return graph('GET',uid+'/media',params={'fields':'id,username,caption,permalink,timestamp,media_product_type','limit':40})['data']
def can_read():
    owned=media()
    print('Verified Instagram account and media read',len(owned))
    if owned:
        graph('GET',owned[0]['id']+'/comments',params={'fields':'id,text,username','limit':1})
        print('Verified own-media comment read')
def generate(prompt,seed):
    account=os.environ['CF_ACCOUNT']
    if not re.fullmatch('[0-9a-fA-F]{32}',account):raise ValueError('Unexpected account format')
    uri='https://api.cloudflare.com/client/v4/accounts/'+account+'/ai/run/@cf/black-forest-labs/flux-2-klein-4b'
    auth={'Authorization':'Bearer '+os.environ['CF_TOKEN']}
    args={'prompt':prompt,'width':'1072','height':'1904','seed':str(seed%2147483646+1)}
    try:
        r=requests.post(uri,headers=auth,files={k:(None,str(v))for k,v in args.items()},timeout=140,allow_redirects=False)
    except requests.RequestException:
        raise RuntimeError('Scene request failed') from None
    if r.status_code!=200:
        print('Scene service HTTP',r.status_code)
        try:print('Error code',int(r.json()['errors'][0]['code']))
        except Exception:pass
        raise RuntimeError('No source scene')
    if r.content.startswith((b'\x89PNG',b'\xff\xd8')):return r.content
    return base64.b64decode(r.json()['result']['image'])
if __name__=='__main__':
    if sys.argv[1]=='buffer': snapshot()
    elif sys.argv[1]=='meta': can_read()
    elif sys.argv[1]=='music': music(sys.argv[2])
    elif sys.argv[1]=='source':
        import io
        from PIL import Image
        picture=generate('A hushed rainstorm seen from inside the attic of a timber cabin, amber reading light, book, hand-knit patchwork quilt and a massive window facing a misty spruce forest. Real 35mm photograph, no people.',12421)
        with Image.open(io.BytesIO(picture)) as im:im.load();print('Portrait test',im.size)
