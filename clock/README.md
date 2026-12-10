# The clock

GitHub's `schedule:` is a backup only: on this repo it fired once between 03:33 and 17:30 UTC on
2026-12-04, so due posts sat unpublished until someone ran the workflow by hand. This Worker
dispatches `network.yml` with `phase=tick` every 5 minutes, so a post goes out within ~5 minutes of
its slot with nobody touching anything.

1. GitHub → Settings → Developer settings → Fine-grained tokens → new token, repository
   `mgm9846/mackey-reel-network` only, permission **Actions: Read and write**. Long expiry.
2. `cd clock && npx wrangler login && npx wrangler secret put GH_TOKEN` (paste the token), then
   `npx wrangler deploy`.
3. Check: open the Worker's URL once; it should answer `dispatched`, and a `workflow_dispatch` run
   with phase `tick` appears in Actions. After 15 minutes there should be three.

No Cloudflare account? cron-job.org (free) can do the same: every 5 minutes, POST
`https://api.github.com/repos/mgm9846/mackey-reel-network/actions/workflows/network.yml/dispatches`,
headers `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`,
body `{"ref":"main","inputs":{"phase":"tick"}}`.

The workflow's `concurrency` group keeps one run going and one waiting, and drops the rest, so a
slow run never stacks up ticks. Most ticks only publish and skip the ffmpeg install (`engine.py pending`).
