"""Refresh live.json with Luma's Instagram profile and recent posts.

Runs in GitHub Actions. Calls Composio's REST API with the COMPOSIO_API_KEY
secret. Optional: COMPOSIO_CONNECTED_ACCOUNT_ID pins the Instagram connection;
otherwise the active Instagram connection whose username is IG_USERNAME is used.
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://backend.composio.dev/api/v3"
KEY = os.environ.get("COMPOSIO_API_KEY", "").strip()
USERNAME = os.environ.get("IG_USERNAME", "lumasnotes").strip()
PINNED = os.environ.get("COMPOSIO_CONNECTED_ACCOUNT_ID", "").strip()
OUT = os.path.join(os.path.dirname(__file__), "..", "live.json")

PROFILE_ARGS = {"ig_user_id": "me", "fields": "id,username,name,account_type,followers_count,follows_count,media_count,biography,website"}
MEDIA_ARGS = {"ig_user_id": "me", "fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count", "limit": 12}


# Composio has several key types, each sent in its own header. Try them in
# turn and keep the first one the API accepts.
HEADERS = ["x-api-key", "x-user-api-key", "x-org-api-key", "x-consumer-api-key", "Authorization"]
AUTH = None


def _request(method, path, body, header):
    value = ("Bearer " + KEY) if header == "Authorization" else KEY
    req = urllib.request.Request(API + path, method=method, headers={header: value, "Content-Type": "application/json", "Accept": "application/json"})
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(req, data, timeout=60) as r:
        return json.load(r)


def call(method, path, body=None):
    global AUTH
    tried = [AUTH] if AUTH else HEADERS
    last = None
    for header in tried:
        try:
            res = _request(method, path, body, header)
            if AUTH is None:
                print("Composio accepted the key in header:", header)
            AUTH = header
            return res
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code} {e.read().decode(errors='replace')[:300]}"
            print(f"{header}: {last}")
            if e.code not in (400, 401, 403) or AUTH:
                break
    sys.exit(f"Composio {method} {path} failed: {last}")


def execute(slug, account, args):
    body = {"connected_account_id": account["id"], "arguments": args}
    if account.get("user_id"):
        body["user_id"] = account["user_id"]
    res = call("POST", f"/tools/execute/{slug}", body)
    if not res.get("successful", False) or res.get("error"):
        raise RuntimeError(f"{slug}: {res.get('error')}")
    return res.get("data") or {}


def accounts():
    if PINNED:
        return [{"id": PINNED}]
    res = call("GET", "/connected_accounts?toolkit_slugs=instagram&statuses=ACTIVE&limit=50")
    return res.get("items") or []


def main():
    if not KEY:
        sys.exit("COMPOSIO_API_KEY secret is missing.")
    found = accounts()
    if not found:
        sys.exit("No active Instagram connection found in Composio for this API key.")
    profile = account = None
    for acc in found:
        try:
            p = execute("INSTAGRAM_GET_USER_INFO", acc, PROFILE_ARGS)
        except RuntimeError as e:
            print("skip", acc.get("id"), e)
            continue
        if PINNED or str(p.get("username", "")).lower() == USERNAME.lower():
            profile, account = p, acc
            break
    if not profile:
        sys.exit(f"No Instagram connection for @{USERNAME} worked.")
    profile.pop("composio_execution_message", None)
    media = execute("INSTAGRAM_GET_IG_USER_MEDIA", account, MEDIA_ARGS).get("data") or []
    at = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"at": at, "profile": profile, "media": media}, f, ensure_ascii=False, indent=1)
    print(f"@{profile.get('username')}: {profile.get('followers_count')} followers, {len(media)} posts, at {at}")


if __name__ == "__main__":
    main()
