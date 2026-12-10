"""Publish one staged draft-release MP4 per New York slot and retain a receipt."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests


def gh(*args):
    return subprocess.check_output(['gh', *args], text=True).strip()


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def checkpoint(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + '\n')
    git('add', str(path))
    git('commit', '-m', 'Checkpoint Dreams reel ' + data['status'])
    git('push', 'origin', 'HEAD:' + os.environ['DEFAULT_BRANCH'])


def publish():
    now = datetime.now(ZoneInfo('America/New_York'))
    minute = now.hour * 60 + now.minute
    slots = [555, 765, 1095, 1365]
    due = next((s for s in slots if 0 <= minute - s < 90), None)
    test = os.getenv('TEST_REEL', '')
    if not test and due is None:
        print('Outside a publishing window.')
        return
    slot = now.strftime('%Y-%m-%d') + '-' + (str(due) if due is not None else 'test')
    root = Path('dreams/receipts')
    records = [json.loads(p.read_text()) for p in root.glob('*.json')]
    if any(r['slot'] == slot for r in records):
        print('Slot already claimed.')
        return
    if any(r['status'] != 'published' for r in records):
        raise RuntimeError('Resolve the outstanding submission before continuing.')
    if not test and not records:
        raise RuntimeError('A verified test publication is required first.')
    endpoint = 'repos/' + os.environ['GITHUB_REPOSITORY'] + '/releases'
    pages = json.loads(gh('api', '--paginate', '--slurp', endpoint + '?per_page=100'))
    releases = sorted((r for p in pages for r in p if r['draft'] and re.fullmatch(r'dreams-approved-[a-z0-9-]+', r['tag_name'])), key=lambda r: r['id'])
    for release in releases:
        if test and release['tag_name'] != test:
            continue
        if not any(r['release'] == release['id'] for r in records):
            break
    else:
        if test:
            raise RuntimeError('Requested approved reel is missing or already posted.')
        print('No new approved reels.')
        return
    assets = release['assets']
    if len(assets) != 1 or not assets[0]['name'].lower().endswith('.mp4'):
        raise ValueError('Stage exactly one MP4 on each approved draft release.')
    caption = (release['body'] or '').strip()
    if not 0 < len(caption) <= 2200:
        raise ValueError('Draft release description must contain the final caption.')
    asset = assets[0]
    uid = os.environ['IG_ID']
    api = 'https://graph.facebook.com/' + os.environ['GRAPH_VERSION'] + '/'
    session = requests.Session()
    session.headers['Authorization'] = 'Bearer ' + os.environ['IG_TOKEN']
    def graph(method, route, **kwargs):
        response = session.request(method, api + route, timeout=60, allow_redirects=False, **kwargs)
        if response.status_code != 200:
            error = response.json().get('error', {})
            raise RuntimeError(f"Meta HTTP {response.status_code}, code {error.get('code')}, subcode {error.get('error_subcode')}")
        return response.json()
    account = graph('GET', uid, params={'fields': 'id,username'})
    if account.get('username') != 'dreams_from_another_life' or account.get('id') != uid:
        raise RuntimeError('Instagram destination mismatch.')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'reel.mp4'
        with path.open('wb') as output:
            subprocess.run(['gh','api','-H','Accept: application/octet-stream', endpoint + '/assets/' + str(asset['id'])], stdout=output, check=True)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if any(r['sha256'] == digest for r in records):
            raise RuntimeError('Duplicate reel content in queue.')
        info = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)]))
        video, = (s for s in info['streams'] if s['codec_type']=='video')
        audio, = (s for s in info['streams'] if s['codec_type']=='audio')
        if (video['codec_name'],video['width'],video['height'],video['avg_frame_rate'],video.get('nb_frames'),audio['codec_name'],audio['channels']) != ('h264',1080,1920,'30/1','600','aac',2) or abs(float(info['format']['duration']) - 20) > .04:
            raise ValueError('Reel fails the 20-second delivery specification.')
        container = graph('POST', uid+'/media', data={'media_type':'REELS','upload_type':'resumable','caption':caption})
        if not container['uri'].startswith('https://rupload.facebook.com/ig-api-upload/'):
            raise ValueError('Unexpected upload destination.')
        with path.open('rb') as video_file:
            upload = requests.post(container['uri'],headers={'Authorization':'OAuth '+os.environ['IG_TOKEN'],'offset':'0','file_size':str(path.stat().st_size)},data=video_file,timeout=180,allow_redirects=False)
        if not upload.ok or not upload.json().get('success'):
            raise RuntimeError('Meta refused reel upload.')
    for _ in range(36):
        status = graph('GET', container['id'], params={'fields':'status_code'})['status_code']
        if status == 'FINISHED':
            break
        if status != 'IN_PROGRESS':
            raise RuntimeError('Meta processing status '+status)
        time.sleep(10)
    else:
        raise TimeoutError('Meta processing timed out before submission.')
    receipt = root / (str(release['id']) + '.json')
    data = dict(slot=slot,release=release['id'],sha256=digest,container=container['id'],status='submitting')
    checkpoint(receipt, data)
    media = graph('POST', uid+'/media_publish',data={'creation_id':container['id']})['id']
    data.update(media_id=media, status='verifying')
    checkpoint(receipt,data)
    post = graph('GET',media,params={'fields':'id,username,timestamp,permalink'})
    if post['username'] != account['username'] or not post.get('permalink') or post['id'] != media:
        raise RuntimeError('Published media verification failed.')
    data.update(status='published', permalink=post['permalink'], timestamp=post['timestamp'])
    checkpoint(receipt,data)
    print(post['permalink'])


if __name__ == '__main__':
    publish()
