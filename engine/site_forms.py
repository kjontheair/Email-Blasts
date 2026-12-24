"""Set up and test the kjontheair.com signup route into Kit.
1. Makes sure the tags and custom fields the site's forms use exist.
2. Sends one test signup (KJ's own test address) through the public Kit form.
3. Reports what Kit saved. Writes reports/site-forms.json. Sends no broadcast."""
import json, os, sys, time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import get, ROOT, KEY

FORM = 10314400
TEST = "kjontheair+kittest@gmail.com"
NEW_TAGS = ["Site: Pawsitive Vibes signup", "Site: Interest - Workplace well-being",
            "Site: Interest - Partnerships", "Site: PurrCon 2027 renewal form"]
USE_TAGS = ["Purrcon Community", "wellbeingfest", "KJ TEST",
            "KJ's Krew:Send me Grayson Foundation updates",
            "KJ's Krew:Cat Life & The SuPURR Society \U0001F43E"]


def post(path, body):
    req = Request("https://api.kit.com/v4" + path, data=json.dumps(body).encode(), method="POST",
                  headers={"X-Kit-Api-Key": KEY, "Content-Type": "application/json", "Accept": "application/json"})
    with urlopen(req, timeout=60) as r:
        return json.load(r)


out = {}
tags = {t["name"]: t["id"] for t in get("/tags?per_page=1000")["tags"]}
for n in NEW_TAGS:
    if n not in tags:
        tags[n] = post("/tags", {"name": n})["tag"]["id"]
out["tags"] = {n: tags.get(n) for n in NEW_TAGS + USE_TAGS}
fields = [f["key"] for f in get("/custom_fields?per_page=500")["custom_fields"]]
if "last_name" not in fields:
    fields.append(post("/custom_fields", {"label": "Last name"})["custom_field"]["key"])
out["custom_fields"] = fields

data = [("email_address", TEST), ("fields[first_name]", "KJ"), ("fields[last_name]", "Test"),
        ("tags[]", tags["KJ TEST"]), ("tags[]", tags[NEW_TAGS[0]])]
req = Request(f"https://app.kit.com/forms/{FORM}/subscriptions", data=urlencode(data).encode(), method="POST",
              headers={"Accept": "application/json", "Origin": "https://kjontheair.com",
                       "Referer": "https://kjontheair.com/join", "User-Agent": "Mozilla/5.0"})
try:
    with urlopen(req, timeout=60) as r:
        out["form_reply"] = {"status": r.status, "cors": r.headers.get("Access-Control-Allow-Origin"), "body": r.read().decode()[:1500]}
except HTTPError as e:
    out["form_reply"] = {"status": e.code, "cors": e.headers.get("Access-Control-Allow-Origin"), "body": e.read().decode()[:1500]}
time.sleep(15)
for s in get(f"/subscribers?email_address={quote(TEST)}&status=all").get("subscribers", []):
    out["saved"] = {"state": s["state"], "first_name": s["first_name"], "fields": {k: v for k, v in s["fields"].items() if v},
                    "tags": [t["name"] for t in get(f"/subscribers/{s['id']}/tags?per_page=100")["tags"]]}
(ROOT / "reports" / "site-forms.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
print(json.dumps(out, indent=2, ensure_ascii=False))
