# Did That Too · Mackey's Reel network

Start with Did That Too. Suggested handle @didthattoo.daily (availability unverified). Creator category: Digital creator. Bio: “little things i thought only i did. music by @mackeysmusic.” Confirm the artist handle on Instagram before using the mention. Upload avatar.png as the profile photo. Pin the phone/time Reel first.

The editorial rule is one action someone can picture, followed by the detail that gives the speaker away. Put the payoff in the video; leave it out of the caption. Lowercase lettering, a solid green field and the opening line are visible from frame zero. The second line lands on an onset measured in the included song excerpt. The music is “Dead Signal” by Mackey, taken from the finished WAV, 0:50–1:02. Use this package only for Mackey’s authorized campaign. Keep the repo private; only publish rendered videos.

## Launch

1. Create each desired Instagram professional account and link it to the corresponding Facebook Page. This implementation uses Meta's Facebook Login path. In a Meta developer app authorize the managing user for the appropriate Pages, Instagram publishing and insights. With this flow use pages_show_list, pages_read_engagement, instagram_basic, instagram_content_publish and instagram_manage_insights as applicable. Check app access level and review requirements for the accounts involved. Get the linked IG professional account ID and Page token from me/accounts?fields=name,access_token,instagram_business_account{id,username}. Keep tokens out of logs. Follow Meta’s current dashboard and verify current API version, token expiration and publishing quota for your account.
2. Extract the archive and put its contents, including .github, at the root of a private GitHub repo. Allow Actions to write queue commits on its default branch. Keep code changes on a separate branch until tested. To start with just the green page remove the sort and curves entries in accounts.json before enabling. Each remaining page has three daily local posting slots. Use accounts.json to change times or retire a palette (0, 1 or 2); the next pass cancels affected unpublished jobs.
3. Configure an S3-compatible bucket and a public media URL. Grant the workflow upload rights to the reels/ prefix only. Make those rendered MP4 objects publicly readable through VIDEO_BASE_URL. Test a media URL without logging in. Set repository variables VIDEO_BUCKET, VIDEO_BASE_URL, AWS_DEFAULT_REGION, and optionally S3_ENDPOINT for non-AWS storage. Set repository secrets AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY.
4. Set GRAPH_VERSION (including the v prefix, from your Meta app). For each enabled page set repository variables CARDS_ID and CARDS_USERNAME (no @), and secret CARDS_TOKEN. Use SORT_ or CURVES_ for the other two accounts. Set NETWORK_ENABLED=true when ready. Scheduled runs can publish immediately once posts are due. Use a GitHub runner budget appropriate to the render workload; 15-minute polling alone can exceed private-repo included minutes.
5. For a staged test enable the workflow with future posting slots and run studio then render manually. Check the MP4 at the URL in state/. Use publish only when a real post is due. A manual all invocation runs phases sequentially. Processing containers are polled on subsequent ticks, so a posting slot is the earliest attempt, not a guaranteed publication minute. Scheduled GitHub jobs can be late. The 4am, 10am and 4pm top-up windows recover unfilled future slots. If automatic publishing is interrupted after a submission, status becomes review; inspect the Instagram feed and container before repairing its record. Never reset an ambiguous submission to ready without reconciliation.
6. After about two weeks review skips, watch time and views per page. Metrics are sampled on the first nightly check at least 48 hours after publication. Missing skip rate stays missing. Palette selection favors stronger average watch time, shrunk toward the page average, with 20% random exploration. Compare after 8–10 examples per style. Look at the clips themselves before retiring a palette. A stored record has the caption, URL, subject, seed, palette, timestamps and metrics.
7. The included bank has 42 original cards, enough for the first two weeks at three per day. Append new topic|setup|payoff rows before it runs out. Published lines are never automatically recycled. Edit neither row order nor existing copy while renders are pending. The other two pages use seeded generative sorting and polar-curve animations. Each uses the same music excerpt. To change music replace the 12-second music file and update credits and the reveal onset together.

## Hands-off operation (2026-12-04)

- **Clock:** an outside timer dispatches `phase=tick` every 5 minutes (`clock/README.md`). GitHub's cron is a backup only.
- **Tokens:** set one long-lived Facebook user token as `NETWORK_PUBLISH_TOKEN` and a `SECRETS_PAT`; `tokens.yml` mints never-expiring Page tokens (`PAGE_TOKENS`) for every linked account. Per-account `<PAGE>_TOKEN` secrets still override.
- **Errors:** failed runs now print Meta's own error message and code for each account; `verify` checks every enabled account instead of stopping at the first.
- **Agents:** see `CLAUDE.md`; agents dispatch runs and read logs with `gh` themselves.

## Local preview

Install Python 3, Pillow, requests and FFmpeg (H.264 support). On Linux install fonts-dejavu-core. On macOS set CARD_FONT to a bold TrueType font path. Run from this folder:

    python -c 'from render import render; render("cards",0,0,"example.mp4")'

The renderer saves a three-frame contact sheet before encoding. Open the JPG to inspect a sample. Live jobs do not require a person to approve each render. Review a sample when adding new copy or changing a design. To test queue generation locally, run python engine.py studio in a disposable copy of the project. No credentials are required for that command.

## Change log

2026-12-02 — Launched the green text-card bank and two companion renderers. Set three daily slots per page, preserve publication checkpoints, and gate scheduling on explicit configuration.
