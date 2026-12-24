"""Read-only: did a website test signup reach Kit? Looks at people on the site's signup tags
and KJ's own test addresses. Reports times, tags and state only, never anyone's email."""
import json, sys
from pathlib import Path
from urllib.parse import quote
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import get, ROOT

out = {"recent": {}, "test_addresses": {}}
for name, tid in {"newsletter": 27819822, "grayson": 25836837, "join": 25836985, "cat_life": 25836836, "renewal": 27819826}.items():
    subs = get(f"/tags/{tid}/subscribers?per_page=1000&status=all").get("subscribers", [])
    rows = sorted(({"tagged_at": s.get("tagged_at"), "created_at": s["created_at"], "state": s["state"],
                    "looks_like_kj_test": s["email_address"].startswith(("kjontheair", "kj@"))} for s in subs),
                  key=lambda r: r["tagged_at"] or r["created_at"], reverse=True)
    out["recent"][name] = {"total": len(rows), "latest": rows[:3]}
for n in ("test1", "test2", "test"):
    for s in get(f"/subscribers?email_address={quote(f'kjontheair+{n}@gmail.com', safe='')}&status=all").get("subscribers", []):
        out["test_addresses"][n] = {"state": s["state"], "created_at": s["created_at"], "has_first": bool(s["first_name"]), "has_last": bool(s["fields"].get("last_name")),
            "tags": [t["name"] for t in get(f"/subscribers/{s['id']}/tags?per_page=100")["tags"]]}
kj = []
for st in ("active", "inactive", "cancelled", "bounced"):
    after = ""
    while True:
        p = get(f"/subscribers?per_page=1000&status={st}{after}")
        for x in p.get("subscribers", []):
            e = x["email_address"].lower()
            if e.startswith("kindness"):  # KJ's other test inbox
                out.setdefault("second_inbox", []).append({"state": x["state"], "created_at": x["created_at"], "tags": [t["name"] for t in get(f"/subscribers/{x['id']}/tags?per_page=100")["tags"]]})
            if "kjontheair" in e or "kjmediaco" in e or (x["first_name"] or "").strip().lower() in ("kj", "kari", "test"):
                kj.append({"kind": e.split("@")[0][:14] + "@…" if ("kjontheair" in e or "kjmediaco" in e) else "other address, name KJ/Kari/Test",
                           "state": x["state"], "created_at": x["created_at"], "tags": [t["name"] for t in get(f"/subscribers/{x['id']}/tags?per_page=100")["tags"]]})
        if not p["pagination"]["has_next_page"]: break
        after = "&after=" + p["pagination"]["end_cursor"]
out["kj_addresses"] = kj
new = get("/subscribers?per_page=100&status=all&created_after=2026-12-24T14:15:00Z").get("subscribers", [])
out["anyone_new_since_9_15am"] = [{"created_at": s["created_at"], "state": s["state"], "looks_like_kj_test": s["email_address"].startswith(("kjontheair", "kj@"))} for s in new if s["created_at"] >= "2026-12-24T14:15"]
(ROOT / "reports" / "recent-signups.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
print(json.dumps(out, indent=2, ensure_ascii=False))
# last asked: Thu Dec 24 15:25:38 UTC 2026
