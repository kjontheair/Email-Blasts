"""Read-only: why people are left out of an audience. Prints counts only."""
import collections
from check import get
from find import tag_ids, members, all_subscribers

tags = tag_ids()
M = lambda n: members(tags[n.lower()]) if n.lower() in tags else set()
subs = {s["id"]: s for s in all_subscribers()}
base = M("PurrCon Partner Update Dec 2026")
print("OUT base", len(base), dict(collections.Counter(subs.get(i, {}).get("state") for i in base)))
groups = {n: M(n) for n in [
    "NO PURRCON SPONSOR EMAIL 2026", "Only personal notes", "personal note only",
    "PURRCON PARTNERS NOT FOR BOOTH EMAILS", "Press Only (auto)", "Press", "imported from og press",
    "CAT PRESS ONLY", "new cat press 2026", "CAT PARTNER LEADS - NOT PAST SPONSORS", "CAT VENDORS",
    "CAT VENDORS NOT PRESS 11/2026", "CAT VENDOR", "PURRCON 2027 RENEWAL LIST", "PUrrCon Partner",
    "PurrCon Partners 2026", "Partner/Sponsor", "PurrCon Sponsor 2025", "PURRCON PARTNERS AND MEDIA TOTAL",
    "PUrrCon new leads 2026/27", "purrcon partner request 2026", "kj's krew"]}
for n, g in groups.items():
    print("OUT", n, "| size", len(g), "| on base", len(g & base), "| on base+PressOnly", len(g & base & groups["Press Only (auto)"]))
opt = set().union(*(groups[n] for n in ["NO PURRCON SPONSOR EMAIL 2026", "Only personal notes", "personal note only", "PURRCON PARTNERS NOT FOR BOOTH EMAILS"]))
press = set().union(*(groups[n] for n in ["Press", "imported from og press", "CAT PRESS ONLY", "new cat press 2026"]))
left = base - opt
print("OUT base minus opt-outs", len(left), "| of those on any press tag", len(left & press), "| on CAT PRESS ONLY or new cat press", len(left & (groups["CAT PRESS ONLY"] | groups["new cat press 2026"])))
dom = collections.Counter((subs[i]["email_address"].split("@")[1]) for i in left & groups["Press Only (auto)"] if i in subs)
print("OUT domains of press-flagged", ", ".join(d for d, _ in dom.most_common(120)))
dom = collections.Counter((subs[i]["email_address"].split("@")[1]) for i in left - groups["Press Only (auto)"] if i in subs)
print("OUT domains not press-flagged", ", ".join(d for d, _ in dom.most_common(60)))
dom = collections.Counter((subs[i]["email_address"].split("@")[1]) for i in base & groups["PURRCON PARTNERS NOT FOR BOOTH EMAILS"] if i in subs)
print("OUT domains not-for-booth", ", ".join(d for d, _ in dom.most_common(60)))
