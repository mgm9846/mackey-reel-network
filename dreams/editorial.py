"""Commission a new story from recent themes and human editorial direction.
The launch commissions are consumed once. They are never a modulo playlist.
"""
from pathlib import Path
import os, json, random, re, textwrap, time
import requests
from stories import signature,seed,make_start,story,norm,hashed
from queueing import duplicate,tokens

# subject, screen, caption, song note. Deliberately written as different conversations.
SEEDS=[
("basement reunion","the whole crew is 12 again. which basement was ours?","find the friend who always slept on the floor even when the couch was empty. which one would they pick?","the soundtrack to one more sleepover"),
("2016 summer","it’s july 2016. where are we riding our bikes?","your phone’s at 4% and somebody’s mom said to be home when the streetlights come on. where are we headed?","a little time machine for the ride home"),
("after hours balcony","you finally say it. which balcony are you two on?","you came out for some air and went back inside three hours later. who’s on the other chair?","for the conversation that got you through it"),
("forever nap","you can sleep for 15 years. pick your bed.","the pillow stays cold the entire time. i’m looking for the one where i can hear the weather.","music for a very long nap"),
("endless pizza table","free pizza for life. where are friday nights now?","one big pie on the table. who’s taking a slice before everybody sits down?","add this one to the friday night playlist"),
("last sunset","you get one more sunset. where do you watch it?","think of the person you’d want next to you before you pick a number.","for the last few minutes of daylight"),
("favorite bathroom","hot water never runs out. which bathroom wins?","i need a window so big i forget to check my phone. which one’s yours?","for the everything shower"),
("midnight hangout","everyone’s still awake at 3am. where do we meet?","one ‘you up?’ in the group chat and suddenly we’ve got plans. first person there picks the spot.","the song still playing at 3am"),
("private islands","the ferry only stops once. which island is home?","you get the keys to one of these and two extra tickets. who’s on the boat?","for the ferry ride over"),
("game room","your old squad logs on. which setup are you at?","hearing that one voice in the headset after five years would fix a lot. which desk feels right?","for the loading screen while everyone joins"),
("one day escape","nobody can reach you for 24 hours. where are you?","leave your phone on the charger. where would you actually forget to go back for it?","a song to get a little lost in"),
("long road gas station","last stop for 300 miles. which gas station?","the driver gets gas. you’ve got five minutes inside. what are you bringing back to the car?","for the mile markers you stopped counting"),
("new planet","earth goes quiet. which planet gets your spaceship?","the person sitting next to you gets one veto. see if you can agree before the fuel runs out.","what i’d put on for the landing"),
("nap couch","you’re already half asleep. which couch gets you?","somebody’s watching a movie in the next room and you can smell dinner. pick a spot.","to fall asleep to while the house is still awake"),
("rooftop sunrise","we stayed up all night. which roof for sunrise?","the city’s starting to wake up and you’re still talking. i’d miss the train for this.","for the walk down all those stairs"),
("quarantine house","another year inside. which house could you do it in?","i’d check the kitchen first. what’s the one room that makes the decision for you?","for the days that all ran together"),
("dinner reservation","a table for two just opened up. which restaurant?","no dress code. no bill at the end. who are you texting from the table?","something for the walk home after dinner"),
("forever home","one key. no rent forever. which front door?","picture where you’d drop your bag after a long day. does that change your pick?","for the first night in a new place"),
("passage between worlds","this door leads to five worlds. which one feels familiar?","one of these looks like a place i’ve been in a dream. tell me which one you’d recognize.","the song behind the door"),
("night air hideaway","the party’s too loud. where are we stepping outside?","that one friend who sees you grab your jacket and follows without asking. which spot is yours?","for the quieter part of the night"),
]

DIRECTIONS=[
'think of a small childhood ritual that used to require a specific place',
'invent a harmless rule of time travel tied to an everyday object',
'pick a place to wait out weather that only occurs in dreams',
'focus on a thing two people do when they are too comfortable to talk',
'try an unlikely place to hear a song for the first time',
'find a moment from the holidays that has nothing to do with gifts',
'think of the journey to a familiar place when someone else used to drive',
'design a once in a lifetime invitation with a concrete choice of five seats',
'choose a meeting point for two people who lost touch',
'give a quiet third place a magical opening hour',
'turn a familiar neighborhood ritual into a destination you cannot reach anymore',
'think of something a family did together on the same night every week',
'give the viewer an extra hour of one specific day they want back',
'choose a place to hide an object that someone will rediscover years from now',
'start from an ordinary sensory memory and transport it somewhere impossible',
'five different ways to pass a few hours without the internet, all in one category',
'pick somewhere to take someone who has never seen a particular kind of landscape',
'think of the first thing you would build if space and gravity were no problem']
def request(messages):
    account=os.environ['CF_ACCOUNT']
    if not re.fullmatch('[0-9a-fA-F]{32}',account):raise RuntimeError('Unexpected provider id')
    try:
        r=requests.post('https://api.cloudflare.com/client/v4/accounts/'+account+'/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast',
            headers={'Authorization':'Bearer '+os.environ['CF_TOKEN']},
            json={'messages':messages,'temperature':.91,'max_tokens':990,'response_format':{'type':'json_object'}},
            timeout=100,allow_redirects=False)
    except requests.RequestException:raise RuntimeError('Editorial transport failure') from None
    if r.status_code!=200:raise RuntimeError('Editorial provider HTTP '+str(r.status_code))
    a=r.json()['result']['response']
    return a if isinstance(a,dict) else json.loads(a.strip())
def clean(txt,lo,hi):
    if not isinstance(txt,str):raise ValueError('Text type')
    txt=' '.join(txt.strip().split())
    if not lo<=len(txt)<=hi or re.search(r'[<>{}\[\]@#\\/]|www\.|https?:|(?i:\b(?:nud\w*|naked|sex\w*|gore|gun|guns|weapon\w*|blood\w*|suicid\w*|dead|drugs?|cocaine|weed|vape|cigarettes?|smoking|vodka|casino|gambling|alcohol|dm|follow|like and share|subscribe|discount|promo|sponsor|giveaway|instagram|advertisement|adults? only|chatgpt)\b)',txt):raise ValueError('Unsafe or off-brief text')
    return txt
def wrap(q):
    lines=textwrap.wrap(q,23,break_long_words=False,break_on_hyphens=False)
    if len(lines)>4 or max(map(len,lines))>24:raise ValueError('Opening too long')
    if len(lines)>1 and len(lines[-1])<6 and len(lines[-2].split())>=2:
        a,b=lines[-2].rsplit(' ',1);lines[-2:]=[a,b+' '+lines[-1]]
    return '\n'.join(lines)
def commission(n,history,attempt=0):
    if n<3:return make_start(n)
    fixed=SEEDS[n-3] if n-3<len(SEEDS) else None
    rng=random.SystemRandom()
    rec=history[-65:]
    prompt="""You are the location scout and caption writer for Dreams From Another Life. Invent a wistful but fun choice among FIVE visually distinct places. Make it feel like a detail someone remembers about a friend. Concrete situations, lower-case casual English. PG. Environments only, unoccupied. No people, drugs, smoking, alcohol, violence, names, brands, written messages, calls to follow or like, hashtags or icons. No tag bait, no diagnosis, no promises or sales pitch. No AI cliches like vibes, ultimate, imagine this, escape reality, hits different, unlock or POV.
Return JSON ONLY shaped exactly like {"topic":"2 to 4 words","question":"up to 13 words ending in ?","caption":"one or two natural sentences under 30 words","note":"a new brief phrase specific to the scene","shots":[{"weather":"rain","view":"description"}]}. The caption adds a specific human detail and invites a choice. The note introduces a song without naming it. shots must have exactly SIX objects, a prelude PLUS five options. Shot 0 is an arresting believable establishing shot, one surreal visual idea. Then five direct choices that each CLEARLY show the object or place the question asks about. Change setting, color temperature, viewpoint, lighting, decor and geography. Make shot 5 the most surprising. For EACH view write 35-55 words in English as a precise cinematic location description for one vertical photograph. Include warm/cool contrast, tactile materials, signs someone just left. Large close foreground object and distant view. Frame through a big opening, with active light or visible weather. No signs, logos, collage, labels or letters. weather is exactly one of: rain (big rain window), snow (big snowy window), stars (visible starry sky), water (visible rippling water lower half), mist (visible foggy distance), wind (leaves or curtains). Choose effects that make sense. """
    if fixed:brief='Choose scenes for this exact commission, use the listed question unchanged: '+fixed[1]+'. Account for: '+fixed[2]
    else:
        brief='Make a genuinely original premise, different even in meaning from all these recent topics: '+', '.join(r['topic'] for r in rec)+'. Creative direction: '+rng.choice(DIRECTIONS)+'. Use an unexpected specific location or relationship. A sample of tone only, not for reuse: '+rng.choice(SEEDS)[1]
    data=request([{'role':'system','content':prompt},{'role':'user','content':brief}])
    if not isinstance(data,dict) or not isinstance(data.get('shots'),list) or len(data['shots'])<5:
        print('Planner shape',type(data).__name__,len(data.get("shots",[])) if isinstance(data,dict) else '-')
        raise ValueError('Shot count')
    if len(data['shots'])==5:
        # With five destinations generate the prelude from its own art direction.
        entry=rng.choice([
          ('rain','View through a rain-streaked windshield down an empty road running between huge black fir trees. A violet wall of storm clouds with one crack of warm orange light casts impossible pink reflections down the asphalt.'),
          ('stars','At the top of an old coastal stairway, a door stands by itself with pale gold light spilling out into the night. Midnight sky of blue green stars over the black sea. Close white flowers and warm light.'),
          ('mist','A single tiny station at the far end of a high wooden platform among immense pink clouds at dusk. A red signal lantern with visible light beams deep in the fog, wet boards reflecting apricot sunset.'),
          ('wind','Looking up a winding steep path of glowing gold meadow grass to one small pocket of warm light in a giant purple thunderhead. Convincing mountain landscape at dusk, windblown daisies in the foreground.')])
        data['shots'].insert(0,{'weather':entry[0],'view':entry[1]+' A hint of '+(fixed[0] if fixed else clean(data['topic'],3,44))+' on the way.'})
    data["shots"]=data['shots'][:6]
    if fixed:topic,q,cap,note=fixed
    else:
        topic=clean(data['topic'],3,44).lower()
        q=clean(data['question'],11,75).lower()
        cap=clean(data['caption'],28,190).lower()
        note=clean(data['note'],9,80).lower()
        if not q.endswith('?') or q.count('?')!=1 or len(q.split())>15 or cap.startswith(q[:16]):raise ValueError('Weak hook')
        if any(signature(topic)==signature(r['topic']) for r in history):raise ValueError('Old premise')
        if any(z in norm(cap+' '+q+' '+note) for z in ('mackey','how lucky we were','link in bio','drop a','tag a','send this')):raise ValueError('Promo copy in main post')
    scenes=[]
    for shot in data['shots']:
        if not isinstance(shot,dict):raise ValueError('Shot not a record')
        w=shot['weather'].strip().lower()
        if w not in ('snow','rain','water','mist','wind','stars'):raise ValueError('Unrecognized weather')
        view=clean(shot['view'],72,590)
        scenes.append((w,view))
    if len({signature(z[1]) for z in scenes})!=6:raise ValueError('Repeated angle')
    comment=note.rstrip('.!?')+rng.choice([' 🎧 “how lucky we were” by mackey',' 🤍 the song is “how lucky we were” by mackey.',' 🌙 now playing “how lucky we were” by mackey.',' · search “how lucky we were” by mackey for the full song.'])
    s=story(wrap(q),cap,comment,scenes)|dict(id=signature(q)[:16],number=n,topic=topic)
    if duplicate(s,history):raise ValueError('Near-repeat')
    return s
def fresh(n,history):
    for attempt in range(3):
        try:return commission(n,history,attempt)
        except (ValueError,AttributeError,TypeError,KeyError,RuntimeError) as e:
            print('Planner retry',type(e).__name__,str(e)[:42] if type(e) in (ValueError,RuntimeError) else '')
            time.sleep(2)
    raise RuntimeError('No new concept passed screening')
if __name__=='__main__':
    assert len({signature(t[1]) for t in SEEDS})==20
    for t in SEEDS:wrap(t[1])
    for n in (3,147):
        s=fresh(n,[])
        print('Planner verified',s['number'],len(s['scenes']),len(s['hook']),len(s['caption']))

