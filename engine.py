"""Run from the repository root. All times use America/New_York."""
from collections import Counter
import argparse
import hashlib
import json
import os
import random
import subprocess
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from render import CARDS, render
from visuals import NAMES, video

CATALOG = json.loads(Path("music/catalog.json").read_text())

ZONE = ZoneInfo("America/New_York")
CONFIG = json.loads(Path("accounts.json").read_text())
STATE = Path("state")
STATE.mkdir(exist_ok=True)


def records():
    return [json.loads(p.read_text()) for p in sorted(STATE.glob("*.json"))]


def save(item):
    path = STATE / (item["id"] + ".json")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(item, indent=2) + "\n")
    tmp.replace(path)
    if os.getenv("GITHUB_ACTIONS") == "true":
        for args in (["add", str(path)], ["commit", "-m", "Queue " + item["id"]], ["push"]):
            subprocess.run(["git", *args], check=True)


def choose_song(history, page_history, rng):
    lead = next(song for song in CATALOG if song["id"] == "dead-signal")
    others = [song for song in CATALOG if song != lead]
    # Alternate the lead with a discovery slot on each individual page.
    if not others or not page_history or page_history[-1].get("song_id", lead["id"]) != lead["id"]:
        return lead
    total = Counter(post.get("song_id") for post in history)
    local = Counter(post.get("song_id") for post in page_history)
    rng.shuffle(others)
    return min(others, key=lambda song: (total[song["id"]], local[song["id"]]))


def studio(now):
    history = records()
    for page, cfg in CONFIG.items():
        if not cfg.get("enabled", True):
            continue
        for hour in cfg["hours"]:
            due = datetime.fromisoformat(f"{now.date()}T{hour}").replace(tzinfo=ZONE)
            key = f"{now.date()}-{page}-{hour.replace(':','')}"
            if due <= now or any(p["id"] == key for p in history):
                continue
            prev = sorted((p for p in history if p["page"] == page),key=lambda x:x["due"])
            rng = random.Random(key)
            styles = [i for i in range(3) if i not in cfg["retired_styles"]]
            if not styles:
                continue
            # Compare the same metric within this page and only at a comparable age.
            scored = [p for p in prev if p.get("metrics",{}).get("ig_reels_avg_watch_time") is not None]
            times = [p["metrics"]["ig_reels_avg_watch_time"] for p in scored]
            baseline = sum(times)/len(times) if times else 1
            weights = []
            for style in styles:
                scores = [p["metrics"]["ig_reels_avg_watch_time"] for p in scored if p["style"] == style]
                weights.append((sum(scores)+4*max(1,baseline))/(len(scores)+4))
            style = rng.choice(styles) if rng.random()<.2 else rng.choices(styles,weights)[0]
            seed = rng.randrange(1_000_000_000)
            subject = str(seed%9) if page=="curves" else str(seed)
            if page=="cards":
                used = {p["copy"] for p in prev}
                choices = [i for i,c in enumerate(CARDS) if " ".join(c[1:]) not in used]
                if not choices:
                    print("Card bank exhausted. Append fresh lines in campaigns/cards.txt.")
                    continue
                fresh = [i for i in choices if not prev or CARDS[i][0]!=prev[-1]["subject"]]
                seed = rng.choice(fresh or choices)
                subject, setup, payoff = CARDS[seed]
                copy = setup+" "+payoff
                caption = setup+"\n#EverydayThoughts #Relatable"
            elif page in NAMES:
                def theme(n):
                    variation = n % 193
                    return str(variation % 3 if page in ("town","illusion","maps") else variation)
                while prev and theme(seed) == prev[-1]["subject"]:
                    seed += 1
                subject, copy, caption = theme(seed), "", cfg["caption"]
            else:
                if prev and subject==prev[-1]["subject"]:
                    seed += 1
                subject = str(seed%9) if page=="curves" else str(seed)
                copy = ""
                caption = ("One line finds its way home.\n#GenerativeArt" if page=="curves" else
                           "Thirty bars. Watch the smallest find its place.\n#SortingAlgorithm")
            song = choose_song(history, prev, rng)
            caption += "\n♫ "+song["title"]+" — "+song["artist"]
            item = dict(song_id=song["id"],id=key,page=page,seed=seed,style=style,subject=subject,copy=copy,
                        caption=caption,due=due.isoformat(),status="planned")
            save(item)
            history.append(item)


def graph(item, method, endpoint, **params):
    key = item["page"].upper()
    base = "https://graph.facebook.com/" + os.environ["GRAPH_VERSION"]
    token = os.environ[key+"_TOKEN"]
    resp = requests.request(method, base+"/"+endpoint, timeout=40,
                            headers={"Authorization":"Bearer "+token},
                            **({"params":params} if method=="GET" else {"data":params}))
    resp.raise_for_status()
    return resp.json()


def verified_account(page):
    prefix = page.upper()
    uid = os.environ[prefix + "_ID"]
    account = graph({"page": page}, "GET", uid, fields="username")
    names = (CONFIG[page]["handle"], os.environ[prefix + "_USERNAME"])
    if any(account["username"].casefold() != name.casefold() for name in names):
        raise ValueError("Instagram username differs from the configured account")
    return uid


def upload_direct(item, path, uid):
    page = item["page"]
    container = graph(item, "POST", uid + "/media", media_type="REELS",
                      upload_type="resumable", caption=item["caption"])
    endpoint = container["uri"]
    if not endpoint.startswith("https://rupload.facebook.com/ig-api-upload/"):
        raise ValueError("Unexpected Meta upload destination")
    headers = {"Authorization": "OAuth " + os.environ[page.upper() + "_TOKEN"],
               "offset": "0", "file_size": str(path.stat().st_size)}
    with path.open("rb") as video_file:
        response = requests.post(endpoint, headers=headers, data=video_file,
                                 timeout=180, allow_redirects=False)
    response.raise_for_status()
    if not response.json().get("success"):
        raise ValueError("Meta did not confirm the video upload")
    item.update(status="container", container=container["id"])
    save(item)


def process(item, mode, now):
    page = item["page"]
    if page not in CONFIG or not CONFIG[page].get("enabled", True):
        return
    status = item["status"]
    due = datetime.fromisoformat(item["due"])
    if status in ("retired","expired","review"):
        return
    if status not in ("published","publishing") and item["style"] in CONFIG[page]["retired_styles"]:
        item["status"]="retired"
        return save(item)
    if status in ("planned","ready","container") and now-due>timedelta(hours=2):
        item["status"]="expired"
        return save(item)
    if mode=="render" and status=="planned":
        uid = verified_account(page) if not os.getenv("VIDEO_BUCKET") else None
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"clip.mp4"
            if page=="cards" and " ".join(CARDS[item["seed"]][1:])!=item["copy"]:
                raise ValueError("Append to the card bank without reordering existing lines.")
            track = next(s for s in CATALOG if s["id"]==item.get("song_id","dead-signal"))
            if page in NAMES:
                video(page,item["seed"],item["style"],path,track)
            else:
                render(page,item["seed"],item["style"],path,track)
            if uid is not None:
                return upload_direct(item, path, uid)
            import boto3
            key = f"reels/{item['id']}-{hashlib.sha256(path.read_bytes()).hexdigest()[:12]}.mp4"
            boto3.client("s3",endpoint_url=os.getenv("S3_ENDPOINT") or None).upload_file(
                str(path),os.environ["VIDEO_BUCKET"],key,ExtraArgs={"ContentType":"video/mp4"})
            item.update(status="ready",url=os.environ["VIDEO_BASE_URL"].rstrip("/")+"/"+key)
            save(item)
    if mode=="publish" and due<=now and status in ("ready","container","publishing"):
        uid = verified_account(page)
        if status=="publishing":
            item["status"]="review"
            return save(item)
        if status=="ready":
            cid = graph(item,"POST",uid+"/media",media_type="REELS",video_url=item["url"],
                        caption=item["caption"])["id"]
            item.update(status="container",container=cid)
            save(item)
        state = graph(item,"GET",item["container"],fields="status_code")["status_code"]
        if state in ("ERROR","EXPIRED","PUBLISHED"):
            item["status"]="review"
            return save(item)
        if state!="FINISHED":
            return
        item["status"]="publishing"
        save(item)  # Durable checkpoint before an externally visible action.
        media = graph(item,"POST",uid+"/media_publish",creation_id=item["container"])
        item.update(status="published",media=media["id"],published=now.isoformat())
        save(item)
    if mode=="metrics" and status=="published" and "metrics" not in item:
        if now-datetime.fromisoformat(item["published"]) < timedelta(hours=48):
            return
        metrics = {}
        for metric in ("views","ig_reels_avg_watch_time","reels_skip_rate"):
            try:
                result = graph(item,"GET",item["media"]+"/insights",metric=metric)
            except requests.HTTPError as exc:
                if exc.response.status_code==400 and metric=="reels_skip_rate":
                    continue
                raise
            for row in result.get("data",[]):
                if row.get("values"):
                    metrics[metric]=row["values"][0]["value"]
        if metrics:
            item.update(metrics=metrics,measured=now.isoformat())
            save(item)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode",choices=["studio","render","publish","metrics","topup","all","verify"])
    mode = parser.parse_args().mode
    if mode == "verify":
        for page, cfg in CONFIG.items():
            if cfg.get("enabled", True):
                verified_account(page)
                print("Verified @" + cfg["handle"])
        raise SystemExit(0)
    now = datetime.now(ZONE)
    if mode in ("studio","topup","all"):
        studio(now)
    modes = ["render","publish","metrics"] if mode=="all" else ["render"] if mode=="topup" else [mode]
    failures = []
    for phase in modes:
        for item in records():
            try:
                process(item,phase,now)
            except (requests.RequestException,KeyError,ValueError,OSError) as exc:
                failures.append((item["id"],phase,type(exc).__name__))
    if failures:
        raise SystemExit(str(failures))
