"""Add a few people to Kit without their emails ever being readable in this public repo.
The run makes a one-time key, publishes only the public half, waits for a locked file,
opens it, adds the people, and throws the key away. Logs only counts, never emails."""
import base64, json, subprocess, sys, time
from pathlib import Path
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.fernet import Fernet
sys.path.insert(0, str(Path(__file__).resolve().parent))
import os
from send import kit_call  # noqa
KEY_ENV = os.environ["KIT_API_KEY"]

key = rsa.generate_private_key(65537, 3072)
Path("private").mkdir(exist_ok=True)
Path("private/public.pem").write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
git = lambda *a: subprocess.run(["git", *a], check=True)
git("add", "private/public.pem"); git("commit", "-qm", "One-time public key"); git("pull", "-q", "--rebase"); git("push", "-q")
box = Path("private/locked.json")
for _ in range(40):
    time.sleep(6); git("pull", "-q", "--rebase")
    if box.exists():
        break
else:
    raise SystemExit("No locked file arrived")
b = json.loads(box.read_text())
pad = padding.OAEP(padding.MGF1(hashes.SHA256()), hashes.SHA256(), None)
data = json.loads(Fernet(key.decrypt(base64.b64decode(b["key"]), pad)).decrypt(b["data"].encode()))
out = []
for i, p in enumerate(data["people"], 1):
    s = kit_call(KEY_ENV, "POST", "/subscribers", {"email_address": p["email"], "first_name": p["first"], "fields": {"last_name": p["last"]}})["subscriber"]
    for t in data["tags"]:
        kit_call(KEY_ENV, "POST", f"/tags/{t}/subscribers/{s['id']}", {})
    have = {t["id"] for t in kit_call(KEY_ENV, "GET", f"/subscribers/{s['id']}/tags?per_page=100")["tags"]}
    out.append({"person": i, "state": s["state"], "already_in_kit": time.time() - time.mktime(time.strptime(s["created_at"][:19], "%Y-%m-%dT%H:%M:%S")) > 600, "tagged": set(data["tags"]) <= have})
Path("reports/private-add.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
git("rm", "-rq", "private"); git("add", "reports/private-add.json"); git("commit", "-qm", "People added to Kit (counts only)"); git("pull", "-q", "--rebase"); git("push", "-q")
