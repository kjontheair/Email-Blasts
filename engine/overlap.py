"""For people on a protected list (e.g. Grayson Foundation updates), count
which other tags they also have. Saves counts only, no email addresses, to
reports/<group>-overlap.json."""
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from check import ROOT, get  # noqa: E402  (paced Kit GET with 429 retry)
from send import PROTECTED  # noqa: E402


def tag_ids_by_name():
    out, after = {}, None
    while True:
        page = get("/tags?per_page=1000" + (f"&after={after}" if after else ""))
        for t in page.get("tags", []):
            out[t["name"].strip().lower()] = t["id"]
        p = page.get("pagination", {})
        if not p.get("has_next_page"):
            return out
        after = p.get("end_cursor")


def members(tag_id):
    ids, after = [], None
    while True:
        page = get(f"/tags/{tag_id}/subscribers?per_page=1000"
                   + (f"&after={after}" if after else ""))
        ids += [s["id"] for s in page.get("subscribers", [])]
        p = page.get("pagination", {})
        if not p.get("has_next_page"):
            return ids
        after = p.get("end_cursor")


def main():
    names = tag_ids_by_name()
    for group, cfg in PROTECTED.items():
        tag_names = cfg["source"]
        own = {names[n.strip().lower()] for n in tag_names}
        people = sorted({sid for tid in own for sid in members(tid)})
        other_tags, only_this = Counter(), 0
        for sid in people:
            tags = [t["name"] for t in get(f"/subscribers/{sid}/tags?per_page=1000").get("tags", [])
                    if t["id"] not in own]
            if not tags:
                only_this += 1
            other_tags.update(tags)
        report = {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "group": group,
            "protected_tags": tag_names,
            "people": len(people),
            "people_with_no_other_tag": only_this,
            "other_tags": other_tags.most_common(),
        }
        out = ROOT / "reports" / f"{group}-overlap.json"
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(report, indent=2))
        print(json.dumps({k: v for k, v in report.items() if k != "other_tags"}))

    # Stewardship: updates signups vs. tagged donors (counts only).
    who = lambda n: set(members(names[n.lower()])) if n.lower() in names else set()  # noqa: E731
    updates = who("KJ's Krew:Send me Grayson Foundation updates")
    donors = who("grayson foundation donors") | who("grayson foundation first donors 9242026")
    chose = set().union(*(who(n) for n in PROTECTED["grayson"]["also_chose"]))
    box = who("give a cat a box")
    st = {"checked_at": datetime.now(timezone.utc).isoformat(), "updates": len(updates), "donors": len(donors),
          "updates_not_donor": len(updates - donors), "updates_not_donor_gave_a_box": len((updates - donors) & box),
          "donors_not_on_updates": len(donors - updates), "newly_protected": len(donors - updates - chose),
          "donors_who_chose_regular_emails": len(donors & chose),
          "grayson_only_before": len(updates - chose), "grayson_only_now": len((updates | donors) - chose),
          "donor_like_tags": sorted(n for n in names if "donor" in n or "donat" in n)}
    # Were the protected people already on the full Krew list, and what else ties them to KJ? (counts only)
    krew = who("kj's krew") | who("kj krew")
    ignore = ("grayson", "give a cat a box", "imported", "kj's krew", "kj krew", "(auto)")
    def ties(ids):
        combos, t_ = Counter(), Counter()
        for sid in ids:
            ts = sorted(t["name"] for t in get(f"/subscribers/{sid}/tags?per_page=1000").get("tags", [])
                        if not any(w in t["name"].lower() for w in ignore))
            t_.update(ts); combos["has other ties" if ts else "Grayson / box only"] += 1
        return {"people": len(ids), "in_krew": len(ids & krew), "box": len(ids & box), **combos, "other_tags": t_.most_common(30)}
    st["seven_new_donors"] = ties(donors - updates - chose)
    st["updates_only"] = ties(updates - chose)
    (ROOT / "reports" / "grayson-stewardship.json").write_text(json.dumps(st, indent=2))
    print(json.dumps(st))


if __name__ == "__main__":
    main()
