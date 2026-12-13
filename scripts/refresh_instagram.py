"""Refresh live.json with Luma's Instagram profile and recent posts.

Runs in GitHub Actions. Talks to Composio's MCP server, the same way Claude
does, with the account API key (ck_...) from the COMPOSIO_API_KEY secret,
sent in the x-consumer-api-key header. COMPOSIO_MCP_URL may override the
MCP address; otherwise a few known addresses are tried.
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.request

KEY = os.environ.get("COMPOSIO_API_KEY", "").strip()
ACCOUNT = os.environ.get("IG_ACCOUNT", "lumasnotes").strip()
OUT = os.path.join(os.path.dirname(__file__), "..", "live.json")
URLS = [u for u in [os.environ.get("COMPOSIO_MCP_URL", "").strip(),
                    "https://connect.composio.dev/mcp",
                    "https://mcp.composio.dev/mcp",
                    "https://backend.composio.dev/mcp"] if u]

TOOLS = [
    {"tool_slug": "INSTAGRAM_GET_USER_INFO", "account": ACCOUNT, "arguments": {"ig_user_id": "me", "fields": "id,username,name,account_type,followers_count,follows_count,media_count,biography,website"}},
    {"tool_slug": "INSTAGRAM_GET_IG_USER_MEDIA", "account": ACCOUNT, "arguments": {"ig_user_id": "me", "fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count", "limit": 12}},
]


class MCP:
    def __init__(self, url):
        self.url, self.session, self.n = url, None, 0

    def post(self, payload):
        headers = {"x-consumer-api-key": KEY, "Content-Type": "application/json", "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        req = urllib.request.Request(self.url, data=json.dumps(payload).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=90) as r:
            self.session = r.headers.get("Mcp-Session-Id") or self.session
            body = r.read().decode("utf-8", errors="replace")
            ctype = r.headers.get("Content-Type", "")
        if "id" not in payload:
            return None
        msgs = []
        if "text/event-stream" in ctype:
            for line in body.splitlines():
                if line.startswith("data:"):
                    try:
                        msgs.append(json.loads(line[5:].strip()))
                    except ValueError:
                        pass
        elif body.strip():
            msgs.append(json.loads(body))
        for m in msgs:
            if isinstance(m, dict) and m.get("id") == payload["id"]:
                if m.get("error"):
                    raise RuntimeError(f"MCP error: {m['error']}")
                return m.get("result")
        raise RuntimeError(f"No MCP reply to {payload.get('method')}: {body[:300]}")

    def rpc(self, method, params=None):
        self.n += 1
        return self.post({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}})

    def notify(self, method):
        self.post({"jsonrpc": "2.0", "method": method, "params": {}})


def connect():
    last = None
    for url in URLS:
        m = MCP(url)
        try:
            m.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "luma-studio-refresh", "version": "1"}})
            m.notify("notifications/initialized")
            print("Connected to Composio MCP at", url)
            return m
        except urllib.error.HTTPError as e:
            last = f"{url}: HTTP {e.code} {e.read().decode(errors='replace')[:200]}"
        except Exception as e:  # noqa: BLE001
            last = f"{url}: {e}"
        print(last)
    sys.exit("Could not connect to Composio MCP.")


def main():
    if not KEY:
        sys.exit("COMPOSIO_API_KEY secret is missing.")
    m = connect()
    res = m.rpc("tools/call", {"name": "COMPOSIO_MULTI_EXECUTE_TOOL", "arguments": {"tools": TOOLS, "sync_response_to_workbench": False, "thought": "Refresh the Instagram data for the Luma Studio page."}})
    payload = res.get("structuredContent") if isinstance(res, dict) else None
    if not payload:
        for block in (res or {}).get("content", []):
            if block.get("type") == "text":
                try:
                    payload = json.loads(block["text"])
                    break
                except ValueError:
                    continue
    if res and res.get("isError"):
        sys.exit(f"Composio tool error: {json.dumps(res)[:500]}")
    results = ((payload or {}).get("data") or {}).get("results") or (payload or {}).get("results") or []
    out = {}
    for r in results:
        resp = r.get("response") or {}
        if resp.get("successful") is False:
            sys.exit(f"{r.get('tool_slug')} failed: {json.dumps(resp)[:400]}")
        if r.get("tool_slug") == "INSTAGRAM_GET_USER_INFO":
            out["profile"] = dict(resp.get("data") or {})
        if r.get("tool_slug") == "INSTAGRAM_GET_IG_USER_MEDIA":
            out["media"] = (resp.get("data") or {}).get("data") or []
    if not out.get("profile"):
        sys.exit(f"No profile in the reply: {json.dumps(payload)[:500]}")
    out["profile"].pop("composio_execution_message", None)
    at = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"at": at, "profile": out["profile"], "media": out.get("media", [])}, f, ensure_ascii=False, indent=1)
    p = out["profile"]
    print(f"@{p.get('username')}: {p.get('followers_count')} followers, {len(out.get('media', []))} posts, at {at}")


if __name__ == "__main__":
    main()
