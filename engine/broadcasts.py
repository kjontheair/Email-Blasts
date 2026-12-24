"""Read-only: asks Kit what happened to recent broadcasts (status, recipients).
Prints to the log only. Never sends, edits, or prints subscriber emails."""
import json
from urllib.error import HTTPError
from pathlib import Path
from check import get

ROOT = Path(__file__).resolve().parent.parent


def safe(path):
    try:
        return get(path)
    except HTTPError as e:
        return {"error": f"{e.code}: {e.read().decode()[:300]}"}


acct = safe("/account")
print("ACCOUNT", json.dumps({k: acct.get("account", {}).get(k) for k in ("name", "plan_type")}))
for r in sorted((ROOT / "sent").glob("2026-12-*.json")):
    d = json.loads(r.read_text())
    b = safe(f"/broadcasts/{d['broadcast_id']}")
    s = safe(f"/broadcasts/{d['broadcast_id']}/stats")
    x = b.get("broadcast", b)
    print("ISSUE", r.stem, json.dumps({k: x.get(k) for k in ("id", "status", "send_at", "published_at", "subscriber_filter", "error")}))
    print("STATS", json.dumps(s.get("broadcast", s))[:600])
