# mackey-reel-network: start here

An unattended engine that makes vertical videos set to Mackey's music and posts them to a network of
faceless Instagram accounts, three a day each. `accounts.json` lists the accounts; `engine.py` plans,
renders, uploads and publishes; `state/*.json` is the queue (one file per post, committed by the jobs).

## Run it yourself, don't hand it to the operator

The operator should only do what needs their hands: Meta logins, approving permissions, pasting a
token into a secret. Everything else is yours, with `gh`:

- Start a run: `gh workflow run network.yml -f phase=verify` (or `tick`, `render`, `publish`).
- Watch it: `gh run list -w network.yml -L 10`, then `gh run view <id> --log | tail -80`.
- What's queued: read `state/*.json` (statuses: planned → ready/container → publishing → published;
  expired, review and retired are terminal).
- Render locally before changing a renderer: `python preview.py illusion /tmp/x.mp4 --seed 5`, then look
  at a frame encoded at phone size (`ffmpeg -i /tmp/x.mp4 -vf scale=720:1280 -crf 32 ...`).

Never ask the operator to "run a test and tell me what it says": run it and read the log.

## Health check (do this whenever asked how things are, and after any change)

1. `gh run list -w network.yml -L 20`: ticks every ~5 minutes from the clock (`workflow_dispatch`,
   phase tick)? If only `schedule` runs appear, or gaps over 20 minutes, the clock is down (`clock/README.md`).
2. Failed runs: read the log's `::error::` lines and the failure tuples at the end; Meta's own message is
   in each one (code 190 = token dead; 368 = account restricted, a hold file is written in `state/holds/`).
3. Every enabled account has posts planned for today and tomorrow in `state/`. A page with none prints
   "no unused approved story" (its bank in `shows.py` is used up) or "no configured publishing credential".
4. Anything stuck in `review` needs a person: check the account's feed before changing the record. Never
   set an uncertain post back to ready: a Reel posted twice cannot be recalled.

## Tokens

One long-lived Facebook user token (`NETWORK_PUBLISH_TOKEN`, starts `EAA`, 60 days) covers every account
linked to a Facebook Page the app was granted. `tokens.yml` turns it weekly into never-expiring Page tokens
(`PAGE_TOKENS`), which the engine prefers. Instagram-Login tokens (`IGAA...`) work too (they go to
graph.instagram.com) but expire in 60 days and are per account. Never print, log or commit a token.

## Rules

- The repo is public: no tokens, emails or phone numbers in it.
- Work on a branch and open a PR; the operator merges. Don't push code straight to `main` (the jobs'
  state commits are the exception).
- Don't reorder or edit existing lines of `campaigns/cards.txt` or `STORIES`/`FACTS` while posts are planned.
- Before an illusion or text format goes out, check a compressed phone-size frame. Full-size PNGs lie.
