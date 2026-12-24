"""Read-only: did KJ's test signup land in Kit? Writes reports/site-forms-check.json."""
import json, sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import get, ROOT
TEST = "kjontheair+kittest@gmail.com"
out = {"by_state": {}}
for st in ("all", "active", "inactive", "bounced", "cancelled", "complained"):
    try:
        subs = get(f"/subscribers?email_address={quote(TEST, safe='')}&status={st}").get("subscribers", [])
        out["by_state"][st] = [{"state": s["state"], "first_name": s["first_name"], "fields": {k: v for k, v in s["fields"].items() if v},
            "tags": [t["name"] for t in get(f"/subscribers/{s['id']}/tags?per_page=100")["tags"]]} for s in subs]
    except HTTPError as e:
        out["by_state"][st] = f"{e.code} {e.read().decode()[:200]}"
for fid in (10314400, 10186285):
    for st in ("all", "active", "inactive"):
        try:
            p = get(f"/forms/{fid}/subscribers?status={st}&include_total_count=true&per_page=5")
            out[f"form_{fid}_{st}"] = p.get("pagination", {}).get("total_count")
        except HTTPError as e:
            out[f"form_{fid}_{st}"] = f"{e.code} {e.read().decode()[:200]}"
(ROOT / "reports" / "site-forms-check.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
print(json.dumps(out, indent=2, ensure_ascii=False))
