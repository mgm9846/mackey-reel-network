"""Mint never-expiring Page tokens for every Instagram account linked to the operator's Pages.

A Page token taken from a long-lived Facebook user token does not expire. NETWORK_PUBLISH_TOKEN is
that user token, so this needs no app secret and no logins: it reads me/accounts and stores
{instagram id: page token} as the PAGE_TOKENS secret, which engine.credential() prefers.
Adapted from ugc-factory's scripts/page_tokens.py. Needs SECRETS_PAT (fine-grained, this repo,
Secrets: read and write) because the workflow's own GITHUB_TOKEN cannot write secrets.
"""
import json
import os
import subprocess
import sys

import requests

VERSION = os.environ.get("GRAPH_VERSION") or "v27.0"


def mask(value):
    if value and os.environ.get("GITHUB_ACTIONS"):
        print("::add-mask::" + value)


def main():
    user = os.environ.get("NETWORK_PUBLISH_TOKEN", "")
    if not user.startswith("EAA"):
        print("::error::NETWORK_PUBLISH_TOKEN must be a long-lived Facebook user token (starts EAA)")
        return 1
    if not os.environ.get("SECRETS_PAT"):
        print("::error::SECRETS_PAT missing: cannot save PAGE_TOKENS")
        return 1
    mask(user)
    url = f"https://graph.facebook.com/{VERSION}/me/accounts"
    params = {"fields": "name,access_token,instagram_business_account{id,username}", "limit": 100}
    tokens = {}
    while url:
        resp = requests.get(url, params=params, headers={"Authorization": "Bearer " + user}, timeout=30)
        if not resp.ok:
            print("::error::me/accounts failed:", resp.text[:300])
            return 1
        body = resp.json()
        for page in body.get("data", []):
            iba = page.get("instagram_business_account") or {}
            if not iba.get("id"):
                print(f"page {page.get('name')}: no Instagram account linked")
                continue
            mask(page.get("access_token"))
            tokens[str(iba["id"])] = page["access_token"]
            print(f"@{iba.get('username')} (page {page.get('name')}, id {iba['id']})")
        url, params = (body.get("paging") or {}).get("next"), None
    if not tokens:
        print("::error::no Instagram accounts found on the Pages: PAGE_TOKENS left as it was")
        return 1
    subprocess.run(["gh", "secret", "set", "PAGE_TOKENS", "--repo", os.environ["GITHUB_REPOSITORY"]],
                   input=json.dumps(tokens).encode(), check=True, stdout=subprocess.DEVNULL,
                   env=dict(os.environ, GH_TOKEN=os.environ["SECRETS_PAT"]))
    print(f"PAGE_TOKENS saved: {len(tokens)} accounts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
