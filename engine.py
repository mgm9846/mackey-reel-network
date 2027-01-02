"""Run from the repository root. All times use America/New_York."""
from collections import Counter
import argparse
import hashlib
import json
import os
import random
import subprocess
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

import shows
from render import CARDS, render
from visuals import ILLUSION_CUES, NAMES, video

CATALOG = json.loads(Path("music/catalog.json").read_text())

ZONE = ZoneInfo("America/New_York")
CONFIG = json.loads(Path("accounts.json").read_text())
STATE = Path("state")
STATE.mkdir(exist_ok=True)


def records():
    return [json.loads(p.read_text()) for p in sorted(STATE.glob("*.json"))]


def record_run():
    return {"event": os.getenv("GITHUB_EVENT_NAME", "local"),
            "run_id": os.getenv("GITHUB_RUN_ID"), "attempt": os.getenv("GITHUB_RUN_ATTEMPT")}


def commit_state(message):
    if os.getenv("GITHUB_ACTIONS") != "true":
        return
    subprocess.run(["git", "add", "state"], check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        return
    subprocess.run(["git", "commit", "-m", message], check=True)
    # A plain push is refused whenever anything else reached main since checkout (a manual
    # commit, another workflow). Rebase and try again; never carry on as if the record landed,
    # because the "publishing" claim must be on main before Instagram is asked to publish.
    for attempt in range(1, 9):
        if subprocess.run(["git", "push", "origin", "HEAD:main"]).returncode == 0:
            return
        print(f"push refused, rebasing (attempt {attempt})", flush=True)
        time.sleep(2 + attempt * 2)
        if subprocess.run(["git", "pull", "--rebase", "origin", "main"]).returncode != 0:
            subprocess.run(["git", "rebase", "--abort"])
            break
    raise RuntimeError("Could not push state commit: " + message)


def save(item, checkpoint=True):
    path = STATE / (item["id"] + ".json")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(item, indent=2) + "\n")
    tmp.replace(path)
    if checkpoint:
        commit_state("Queue " + item["id"])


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


def credential(page):
    # A per-page secret wins; otherwise one long-lived Facebook user token (or a Page token
    # minted from it) covers every Instagram account linked to a Page it manages.
    # PAGE_TOKENS (written by tokens.yml, {instagram id: Page token}) never expire, so they come first.
    try:
        minted = json.loads(os.getenv("PAGE_TOKENS") or "{}")
    except ValueError:
        minted = {}
    uid = CONFIG.get(page, {}).get("instagram_id") or os.getenv(page.upper() + "_ID")
    return (minted.get(str(uid)) or os.getenv(page.upper() + "_TOKEN")
            or os.getenv("NETWORK_PUBLISH_TOKEN"))


def studio(now, day=None):
    day = day or now.date()
    history = records()
    for page, cfg in CONFIG.items():
        if not cfg.get("enabled", True) or (page in shows.PAGES and not credential(page)):
            continue
        for hour in cfg["hours"]:
            due = datetime.fromisoformat(f"{day}T{hour}").replace(tzinfo=ZONE)
            key = f"{day}-{page}-{hour.replace(':','')}"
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
            if page in shows.PAGES:
                concept = shows.treatment(page, seed, prev)
                if concept is None:
                    print(f"@{cfg['handle']}: no unused approved story or fact available for {hour}")
                    continue
                subject, copy, caption = concept
            elif page == "illusion":
                last_used = {int(post["subject"]): post["due"] for post in prev}
                family = min(range(len(ILLUSION_CUES)),key=lambda index:last_used.get(index,""))
                while (seed % 193) % len(ILLUSION_CUES) != family:
                    seed += 1
                subject, copy = str(family), ""
                caption = ILLUSION_CUES[family][0] + " Watch the reveal. #OpticalIllusion #VisualPerception"
            elif page=="cards":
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
            item = dict(song_id=None if page in shows.STORIES else song["id"],id=key,page=page,seed=seed,style=style,subject=subject,copy=copy,
                        caption=caption,due=due.isoformat(),status="planned")
            save(item, checkpoint=False)
            history.append(item)
    commit_state("Plan reel slots for " + str(day))


def graph_host(token):
    # Instagram Login tokens (IGAA...) only work on graph.instagram.com; Facebook Login
    # user and Page tokens (EAA...) only on graph.facebook.com. The wrong host answers 400/401.
    return "https://graph.instagram.com" if token.startswith("IG") else "https://graph.facebook.com"


def meta_error(resp):
    try:
        err = resp.json().get("error", {})
    except (ValueError, AttributeError):
        return ""
    parts = [err.get("message"), err.get("type"), "code " + str(err.get("code")),
             "subcode " + str(err.get("error_subcode")), "fbtrace " + str(err.get("fbtrace_id"))]
    return " | ".join(str(x) for x in parts if x)


def graph(item, method, endpoint, **params):
    token = credential(item["page"])
    if not token:
        raise ValueError(f"No publishing credential for {item['page']} "
                         f"(set {item['page'].upper()}_TOKEN or NETWORK_PUBLISH_TOKEN)")
    base = graph_host(token) + "/" + os.environ["GRAPH_VERSION"]
    resp = requests.request(method, base+"/"+endpoint, timeout=40,
                            headers={"Authorization":"Bearer "+token},
                            **({"params":params} if method=="GET" else {"data":params}))
    if not resp.ok:
        # The URL never carries the token (it is in the header), so this is safe to log.
        raise requests.HTTPError(f"{resp.status_code} {method} /{endpoint.split('?')[0]}: {meta_error(resp)}",
                                 response=resp)
    return resp.json()


def verified_account(page):
    prefix = page.upper()
    uid = CONFIG[page].get("instagram_id") or os.environ[prefix + "_ID"]
    account = graph({"page": page}, "GET", uid, fields="username")
    names = (CONFIG[page]["handle"], os.environ.get(prefix + "_USERNAME") or CONFIG[page]["handle"])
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
    headers = {"Authorization": "OAuth " + credential(page),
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
    hold = STATE / "holds" / (page + ".json")
    if hold.exists() and mode != "metrics":
        return
    if status in ("retired","expired","review"):
        return
    if status not in ("published","publishing") and item["style"] in CONFIG[page]["retired_styles"]:
        item["status"]="retired"
        return save(item)
    if status in ("planned","ready","container") and due.date()<now.date():
        item["status"]="expired"
        return save(item)
    if mode=="render" and status=="planned" and due <= now + timedelta(hours=8):
        uid = verified_account(page) if not os.getenv("VIDEO_BUCKET") else None
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"clip.mp4"
            if page=="cards" and " ".join(CARDS[item["seed"]][1:])!=item["copy"]:
                raise ValueError("Append to the card bank without reordering existing lines.")
            track = None if page in shows.STORIES else next(s for s in CATALOG if s["id"]==item.get("song_id","dead-signal"))
            if page in shows.PAGES:
                shows.produce(item, path, track)
            elif page in NAMES:
                video(page,item["seed"],item["style"],path,track)
            else:
                render(page,item["seed"],item["style"],path,track)
            shows.check_export(page, path)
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
        published = [p for p in records() if p.get("published")]
        stamps = [(p["page"], datetime.fromisoformat(p["published"]).astimezone(ZONE))
                  for p in published]
        instant = datetime.now(ZONE)
        if sum(account == page and stamp.date() == instant.date()
               for account, stamp in stamps) >= 3:
            return
        if any(instant - stamp < timedelta(minutes=150 if account == page else 30)
               for account, stamp in stamps):
            return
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
        item["publish_attempt"]=record_run()
        item["status"]="publishing"
        save(item)  # Durable checkpoint before an externally visible action.
        media = graph(item,"POST",uid+"/media_publish",creation_id=item["container"])
        item.update(status="published",media=media["id"],published_by=record_run(),published=datetime.now(ZONE).isoformat())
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
    parser.add_argument("mode",choices=["studio","render","publish","metrics","topup","all","verify","tick","pending"])
    mode = parser.parse_args().mode
    if mode == "verify":
        bad = 0
        for page, cfg in CONFIG.items():
            if not cfg.get("enabled", True):
                continue
            try:
                verified_account(page)
                print("Verified @" + cfg["handle"])
            except (requests.RequestException, KeyError, ValueError) as exc:
                bad += 1
                print(f"::error::@{cfg.get('handle', page)} ({page}): {type(exc).__name__}: {exc}")
        raise SystemExit(1 if bad else 0)
    if mode == "pending":
        # Exit 0 when a render is coming up, so the workflow installs ffmpeg/espeak only then.
        # Counts slots the tick's studio pass is about to plan, too.
        instant = datetime.now(ZONE)
        soon = instant + timedelta(hours=8)
        known = {i["id"]: i for i in records()}
        for page, cfg in CONFIG.items():
            if not cfg.get("enabled", True):
                continue
            for day in (instant.date(), instant.date() + timedelta(days=1)):
                for hour in cfg["hours"]:
                    due = datetime.fromisoformat(f"{day}T{hour}").replace(tzinfo=ZONE)
                    item = known.get(f"{day}-{page}-{hour.replace(':','')}")
                    unplanned = item is None and instant < due <= soon
                    overdue = item is not None and item["status"] == "planned" and due <= soon
                    if unplanned or overdue:
                        raise SystemExit(0)
        raise SystemExit(1)
    now = datetime.now(ZONE)
    if mode == "tick":
        for page in shows.PAGES:
            if CONFIG.get(page, {}).get("enabled") and not credential(page):
                print(f"::warning::@{CONFIG[page]['handle']} has no configured publishing credential")
    if mode in ("studio","topup","all","tick"):
        studio(now)
        if mode == "tick":
            studio(now, now.date() + timedelta(days=1))
    modes = {"tick":["publish","render","publish","metrics"], "all":["render","publish","metrics"],
             "topup":["render"]}.get(mode,[mode])
    failures = []
    attempted = set()
    print("Reel network", record_run(), mode, now.isoformat(), flush=True)
    for phase in modes:
        items = sorted(records(), key=lambda i:i["due"])
        for item in items:
            # Retrying an uncertain post in the same run is never safe.
            key = (phase,item["id"],item["status"])
            if key in attempted:
                continue
            attempted.add(key)
            try:
                process(item,phase,datetime.now(ZONE))
            except (requests.RequestException,KeyError,ValueError,OSError,RuntimeError,subprocess.CalledProcessError) as exc:
                response = getattr(exc, "response", None)
                code = response.status_code if response is not None else None
                meta = {}
                if response is not None:
                    try:
                        meta = response.json().get("error", {})
                    except (ValueError, AttributeError):
                        pass
                detail = (item["id"],phase,type(exc).__name__,code,meta.get("code"),meta.get("error_subcode"),str(exc)[:300])
                failures.append(detail)
                if meta.get("code") == 190:
                    print(f"::error::@{CONFIG[item['page']]['handle']} publishing credential expired or revoked")
                if meta.get("code") == 368:
                    hold = STATE / "holds" / (item["page"] + ".json")
                    hold.parent.mkdir(exist_ok=True)
                    hold.write_text(json.dumps({"item":item["id"], "reason":"Meta policy restriction",
                                                "code":368, **record_run()})+"\n")
                    commit_state("Pause restricted publisher " + item["page"])
    current = records()
    summary = [f"Event {record_run()['event']} | Phase {mode} | New York {now.isoformat()}",
               f"Queue {dict(Counter(i['status'] for i in current))}"]
    summary.extend(f"Published {i['id']} | media {i['media']}" for i in current
                   if i.get("published_by") == record_run() and i.get("media"))
    summary.extend(str(f) for f in failures)
    print("\n".join(summary))
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as report:
            report.write("\n\n".join(summary)+"\n")
    if failures:
        raise SystemExit(1)
