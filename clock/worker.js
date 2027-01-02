// Every 5 minutes, start "Reel network" with phase=tick.
// GitHub's own cron skips most runs on a quiet repo; this is the clock (ugc-factory runs the same
// thing as its ugc-publish-timer Worker). Secret GH_TOKEN: a fine-grained PAT on this repo only,
// permission "Actions: read and write". Deploy: see clock/README.md.
const REPO = "mgm9846/mackey-reel-network";
const WORKFLOW = "network.yml";

async function dispatch(env) {
  for (let attempt = 1; attempt <= 4; attempt++) {
    const res = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "reel-network-clock",
      },
      body: JSON.stringify({ ref: "main", inputs: { phase: "tick" } }),
    });
    if (res.status === 204) return "dispatched";
    // GitHub sometimes answers 500 to a dispatch; ugc-factory lost a night to one. Try again.
    if (res.status < 500) return `refused ${res.status}: ${await res.text()}`;
    await new Promise((r) => setTimeout(r, attempt * 3000));
  }
  return "gave up after 4 tries";
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(dispatch(env).then((r) => console.log(r)));
  },
  // GET the worker's URL to fire one tick by hand and see GitHub's answer.
  async fetch(request, env) {
    return new Response(await dispatch(env));
  },
};
