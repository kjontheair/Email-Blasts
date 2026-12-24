"""Find people in Kit by part of their email or first name, and size an
audience built from several tags minus opt-out tags.

Reads checks/find.txt:
    find: <term>            one per line; matches email address or first name
    include: <tag name>     tags to add up for the audience
    exclude: <tag name>     opt-out tags to leave out
    exclude_match: <term>   leave out anyone whose email or first name contains this
                            (for people already getting a personal email)

Writes reports/find.json with masked emails only (j***@example.com), so no
full subscriber address is ever saved in the repo.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from check import KEY, ROOT, get  # noqa: E402


def mask(email: str) -> str:
    local, _, domain = email.partition("@")
    return (local[:1] + "***@" + domain) if domain else "***"


def tag_ids():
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
    ids, after = set(), None
    while True:
        page = get(f"/tags/{tag_id}/subscribers?per_page=1000"
                   + (f"&after={after}" if after else ""))
        ids.update(s["id"] for s in page.get("subscribers", []))
        p = page.get("pagination", {})
        if not p.get("has_next_page"):
            return ids
        after = p.get("end_cursor")


def all_subscribers():
    subs, after = [], None
    while True:
        page = get("/subscribers?status=all&per_page=1000"
                   + (f"&after={after}" if after else ""))
        subs += page.get("subscribers", [])
        p = page.get("pagination", {})
        if not p.get("has_next_page"):
            return subs
        after = p.get("end_cursor")


def main():
    lines = (ROOT / "checks" / "find.txt").read_text().splitlines()
    finds = [l.split(":", 1)[1].strip().lower() for l in lines if l.lower().startswith("find:")]
    inc = [l.split(":", 1)[1].strip() for l in lines if l.lower().startswith("include:")]
    exc = [l.split(":", 1)[1].strip() for l in lines if l.lower().startswith("exclude:")]
    exm = [l.split(":", 1)[1].strip().lower() for l in lines if l.lower().startswith("exclude_match:")]
    exm = [t for t in exm if t]
    build = [l.split(":", 1)[1].strip() for l in lines if l.lower().startswith("build_tag:")]
    # keep_domain: a business kept even though an old import also tagged it as press
    keep = [l.split(":", 1)[1].strip().lower() for l in lines if l.lower().startswith("keep_domain:")]

    tags = tag_ids()
    tag_name = {v: k for k, v in tags.items()}
    report = {"checked_at": datetime.now(timezone.utc).isoformat(), "missing_tags": []}

    def ids_for(names):
        got = set()
        for n in names:
            tid = tags.get(n.lower())
            if tid is None:
                report["missing_tags"].append(n)
                continue
            got |= members(tid)
        return got

    audience = ids_for(inc)
    blocked = ids_for(exc)
    subs = all_subscribers()
    by_id = {s["id"]: s for s in subs}
    personal = {s["id"] for s in subs
                if any(t in (s.get("email_address") or "").lower()
                       or t in (s.get("first_name") or "").lower() for t in exm)}
    if keep:
        hard = ids_for([n for n in exc if n.lower() != "press only (auto)"])
        kept = {s["id"] for s in subs
                if (s.get("email_address") or "").lower().rpartition("@")[2] in keep}
        blocked -= (kept - hard)
    # force_domain: KJ asked for this partner by name, so the "not for booth
    # emails" tag doesn't hold them back (real opt-out tags still do)
    force = [l.split(":", 1)[1].strip().lower() for l in lines if l.lower().startswith("force_domain:")]
    if force:
        hard = ids_for([n for n in exc if n.lower() not in
                        ("press only (auto)", "purrcon partners not for booth emails")])
        forced = {s["id"] for s in subs
                  if (s.get("email_address") or "").lower().rpartition("@")[2] in force}
        blocked -= (forced - hard)
        report["forced_in"] = {d: sum(1 for i in (audience & forced) - hard
                                      if by_id[i]["email_address"].lower().endswith("@" + d)
                                      and by_id[i].get("state") == "active") for d in force}
    active_aud = {i for i in audience - blocked - personal
                  if by_id.get(i, {}).get("state") == "active"}
    report["audience"] = {
        "include_tags": inc, "exclude_tags": exc,
        "people_on_include_tags": len(audience),
        "left_out_by_opt_out_tags": len(audience & blocked),
        "left_out_by_match": [{"email": mask(by_id[i]["email_address"]), "first_name": by_id[i].get("first_name")}
                              for i in sorted((audience - blocked) & personal)],
        "active_after_opt_outs": len(active_aud),
    }

    if build:
        # Put the audience on one clean tag (create it if needed) so a send can
        # target it directly; opt-outs are already left out above.
        from send import kit_call  # noqa: E402
        name = build[0]
        tid = tags.get(name.lower())
        if tid is None:
            tid = kit_call(KEY, "POST", "/tags", {"name": name})["tag"]["id"]
        already = members(tid)
        for sid in sorted(active_aud - already):
            kit_call(KEY, "POST", f"/tags/{tid}/subscribers/{sid}", {})
        report["built_tag"] = {"name": name, "id": tid, "added": len(active_aud - already),
                               "now_on_tag": len(members(tid))}

    from send import PROTECTED  # noqa: E402
    press = ids_for(PROTECTED["press"]["source"])
    report["missing_tags"] = [m for m in report["missing_tags"] if m not in PROTECTED["press"]["source"]]
    found = []
    for term in finds:
        for s in subs:
            email = (s.get("email_address") or "").lower()
            name = (s.get("first_name") or "").lower()
            if term in email or (name and term in name):
                found.append({
                    "term": term, "email": mask(email), "first_name": s.get("first_name"),
                    "state": s.get("state"),
                    "in_audience": s["id"] in active_aud,
                    "opted_out_tag": s["id"] in blocked,
                    "on_press_tag": s["id"] in press,
                })
    report["matches"] = found

    # `tag_as: <tag>` + `tag: <term>` lines: give the tag to the ONE person each
    # term matches (email or first name). Ambiguous or missing terms are skipped.
    tag_as = [l.split(":", 1)[1].strip() for l in lines if l.lower().startswith("tag_as:")]
    terms = [l.split(":", 1)[1].strip().lower() for l in lines if l.lower().startswith("tag:")]
    if tag_as and terms:
        from send import kit_call  # noqa: E402
        tid = tags.get(tag_as[0].lower())
        if tid is None:
            tid = kit_call(KEY, "POST", "/tags", {"name": tag_as[0]})["tag"]["id"]
        done = []
        for term in terms:
            hits = [s for s in subs if term in (s.get("email_address") or "").lower()
                    or term in (s.get("first_name") or "").lower().strip()]
            if len(hits) != 1:
                done.append({"term": term, "result": f"skipped: {len(hits)} matches"})
                continue
            kit_call(KEY, "POST", f"/tags/{tid}/subscribers/{hits[0]['id']}", {})
            done.append({"term": term, "result": "tagged " + mask(hits[0]["email_address"])})
        report["tagged"] = {"tag": tag_as[0], "results": done}
    (ROOT / "reports" / "find.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
