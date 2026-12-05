"""Look up one address (KJ's own) and report whether it's an active
subscriber and which tags it has. Address comes from checks/lookup.txt."""
import json, sys
from pathlib import Path
from urllib.parse import quote
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import get, ROOT

email = (ROOT / "checks" / "lookup.txt").read_text().split()[0]
res = get(f"/subscribers?email_address={quote(email)}&status=all")
out = {"email": email, "found": False}
for s in res.get("subscribers", []):
    out.update(found=True, state=s.get("state"))
    tags = get(f"/subscribers/{s['id']}/tags?per_page=1000").get("tags", [])
    out["tags"] = [t["name"] for t in tags]
(ROOT / "reports" / "lookup.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
