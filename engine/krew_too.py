"""One-time (KJ, Dec 29, 2026): Grayson-updates-only people who are on the Krew list AND have
other ties to KJ (PurrCon, PopCon, SuPURR in 60...) get the tag "Grayson + Krew", so everyone
emails reach them again. Sends nothing. Prints and saves counts only."""
import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import send
from check import ROOT, get

NEW, IGNORE = "Grayson + Krew", ("grayson", "give a cat a box", "imported", "kj's krew", "kj krew", "(auto)")
OPT_OUT = {"no purrcon sponsor email 2026", "only personal notes", "personal note only"}
key = os.environ["KIT_API_KEY"]
tags = send.kit_tags(key)
m = lambda n: send.tag_members(key, tags[n.lower()]) if n.lower() in tags else set()  # noqa: E731
only = send.refresh_only_tag(key, "grayson")
people = send.tag_members(key, only) & (m("kj's krew") | m("kj krew"))
pick, opted_out = [], 0
for sid in sorted(people):
    names = [t["name"].lower() for t in get(f"/subscribers/{sid}/tags?per_page=1000").get("tags", [])]
    if any(not any(w in n for w in IGNORE) for n in names):
        if OPT_OUT & set(names): opted_out += 1
        else: pick.append(sid)
out = {"krew_and_updates_only": len(people), "picked": len(pick), "skipped_opted_out": opted_out}
print(out)
if len(pick) > 16: raise SystemExit("More people than KJ approved; nothing changed")
tid = tags.get(NEW.lower()) or send.kit_call(key, "POST", "/tags", {"name": NEW})["tag"]["id"]
for sid in pick: send.kit_call(key, "POST", f"/tags/{tid}/subscribers/{sid}", {})
only = send.refresh_only_tag(key, "grayson")
out["tagged_now"], out["updates_only_now"] = len(send.tag_members(key, tid)), len(send.tag_members(key, only))
(ROOT / "reports" / "krew-too.json").write_text(json.dumps(out, indent=2))
print(out)
