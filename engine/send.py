"""Sends any issue marked `status: send` to Kit, once.

Run by GitHub Actions whenever an issue file changes. Each issue that is
handed to Kit gets a receipt in sent/ so it can never go out twice.
"""
import json
import os
import time
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).parent))
from build import ROOT, email_html, parse_issue, send_time_utc  # noqa: E402

API = "https://api.kit.com/v4/broadcasts"


def post_to_kit(payload: dict, key: str) -> dict:
    req = Request(API, data=json.dumps(payload).encode(), method="POST", headers={
        "X-Kit-Api-Key": key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    try:
        with urlopen(req, timeout=60) as r:
            return json.load(r)
    except HTTPError as e:
        raise SystemExit(f"Kit said no ({e.code}): {e.read().decode()[:500]}")


def kit_tags(key: str) -> dict:
    """Tag name (lowercase) → id, so issues can say `to: PurrCon Partners`."""
    tags, after = {}, None
    while True:
        url = "https://api.kit.com/v4/tags?per_page=1000" + (f"&after={after}" if after else "")
        req = Request(url, headers={"X-Kit-Api-Key": key, "Accept": "application/json"})
        with urlopen(req, timeout=60) as r:
            data = json.load(r)
        for t in data.get("tags", []):
            tags[t["name"].strip().lower()] = t["id"]
        page = data.get("pagination", {})
        if not page.get("has_next_page"):
            return tags
        after = page.get("end_cursor")


# Protected lists. People on a `source` tag only get emails about that topic,
# UNLESS they also ticked one of the `also_chose` signup boxes (then they get
# everything). Before every "everyone" email the robot rebuilds `only_tag` in
# Kit = source people minus also_chose people, and leaves `only_tag` out.
# An "everyone" email reaches them too when the issue says `include: grayson`.
PROTECTED = {
    "grayson": {
        "source": ["KJ's Krew:Send me Grayson Foundation updates"],
        # Foundation donors are protected too, but only if they were NOT already on
        # the full Krew list. KJ, Dec 29, 2026: Krew people should not be left off.
        "source_unless_krew": ["grayson foundation donors",
                               "grayson foundation first donors 9242026"],
        "krew": ["kj's krew", "kj krew"],
        "also_chose": [
            "KJ's Krew:Cat Life & The SuPURR Society 🐾",
            "KJ's Krew:Positive Vibes for Your Life",
            "KJ's Krew:Kinda Nerdy & Pop Culture 🎬",
            "Grayson + Krew",  # KJ approved these people for everyone emails too (Dec 29, 2026)
        ],
        "only_tag": "Grayson Updates Only",
    },
    # Press contacts skip "everyone" emails unless the issue says `include: press`,
    # except friends KJ tags "Press Friend" (Dec 10, 2026).
    "press": {
        "source": ["Press", "imported from og press", "CAT PRESS ONLY",
                   "new cat press 2026", "press release only"],
        "also_chose": ["Press Friend"],
        "only_tag": "Press Only (auto)",
    },
}


def kit_call(key, method, path, body=None, tries=6):
    """Paced Kit API call (120/min limit) that waits out a 429."""
    for attempt in range(tries):
        time.sleep(0.6)
        req = Request("https://api.kit.com/v4" + path, method=method,
                      data=None if body is None else json.dumps(body).encode(),
                      headers={"X-Kit-Api-Key": key, "Accept": "application/json",
                               "Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=60) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except HTTPError as e:
            if e.code == 429 and attempt < tries - 1:
                time.sleep(30)
                continue
            raise SystemExit(f"Kit said no ({e.code}) on {method} {path}: {e.read().decode()[:300]}")


def tag_members(key, tag_id):
    ids, after = set(), None
    while True:
        page = kit_call(key, "GET", f"/tags/{tag_id}/subscribers?per_page=1000"
                        + (f"&after={after}" if after else ""))
        ids |= {s["id"] for s in page.get("subscribers", [])}
        p = page.get("pagination", {})
        if not p.get("has_next_page"):
            return ids
        after = p.get("end_cursor")


def refresh_only_tag(key, group):
    """Make Kit's only_tag hold exactly: source people who did NOT also choose
    regular emails. Returns the only_tag id."""
    cfg = PROTECTED[group]
    tags = kit_tags(key)
    have_names = lambda names: [n for n in names if n.strip().lower() in tags]  # noqa: E731
    source = set().union(set(), *(tag_members(key, i) for i in _ids(have_names(cfg["source"]), tags)))
    chose = set().union(set(), *(tag_members(key, i) for i in _ids(have_names(cfg["also_chose"]), tags)))
    extra = cfg.get("source_unless_krew")
    if extra:
        krew = set().union(set(), *(tag_members(key, i) for i in _ids(have_names(cfg["krew"]), tags)))
        donors = set().union(set(), *(tag_members(key, i) for i in _ids(have_names(extra), tags)))
        source |= donors - krew
    want = source - chose
    only_id = tags.get(cfg["only_tag"].strip().lower())
    if only_id is None:
        only_id = kit_call(key, "POST", "/tags", {"name": cfg["only_tag"]})["tag"]["id"]
    have = tag_members(key, only_id)
    for sid in want - have:
        kit_call(key, "POST", f"/tags/{only_id}/subscribers/{sid}", {})
    for sid in have - want:
        kit_call(key, "DELETE", f"/tags/{only_id}/subscribers/{sid}")
    print(f"{cfg['only_tag']}: {len(want)} people (of {len(source)} on the list; "
          f"{len(source & chose)} also chose regular emails)")
    return only_id


def _names(value):
    if value is None:
        return []
    return [value] if isinstance(value, str) else list(value)


def _ids(names, tags):
    missing = [n for n in names if n.strip().lower() not in tags]
    if missing:
        raise SystemExit(f"No Kit tag named: {', '.join(missing)} — nothing was sent")
    return [tags[n.strip().lower()] for n in names]


def audience_filter(meta, key: str):
    """Who gets it.

    to: missing/'everyone'  -> whole list minus each PROTECTED only_tag (unless included)
    to: tag or list of tags -> only people with any of those tags
    include: grayson        -> an 'everyone' email also goes to Grayson-updates-only people
    """
    to = _names(meta.get("to", "everyone"))
    included = {n.strip().lower() for n in _names(meta.get("include"))}
    tags = kit_tags(key)

    if [n.strip().lower() for n in to] == ["everyone"]:
        skip = [refresh_only_tag(key, g) for g in PROTECTED if g not in included]
        if not skip:
            return None
        return [{"none": [{"type": "tag", "ids": skip}]}]

    return [{"any": [{"type": "tag", "ids": _ids(to, tags)}]}]


def main():
    key = os.environ.get("KIT_API_KEY")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not key:
        raise SystemExit("KIT_API_KEY secret is missing")
    receipts = ROOT / "sent"
    receipts.mkdir(exist_ok=True)

    for issue in sorted((ROOT / "issues").glob("*.md")):
        receipt = receipts / (issue.stem + ".json")
        meta, body = parse_issue(issue)
        status = str(meta.get("status", "draft")).lower()
        if status not in ("send", "kit-draft"):
            print(f"skip (not marked send): {issue.name}")
            continue
        if receipt.exists():
            # `update: <n>` changes the wording of a broadcast that is scheduled
            # but has not gone out yet. Each new number is applied once.
            done = json.loads(receipt.read_text())
            upd = meta.get("update")
            if upd is not None and str(upd) != str(done.get("update")):
                sa = done.get("send_at")
                cutoff = (datetime.now(timezone.utc) + timedelta(minutes=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
                if not sa or sa <= cutoff:
                    raise SystemExit(f"{issue.name}: too late to update, it sends at {sa}")
                kit_call(key, "PUT", f"/broadcasts/{done['broadcast_id']}", {
                    "subject": meta["subject"], "preview_text": meta["preview"],
                    "content": email_html(meta, body, repo),
                    # resend the time, or Kit turns the email back into a draft
                    "published_at": sa, "send_at": sa})
                done["update"] = str(upd)
                receipt.write_text(json.dumps(done, indent=2))
                print(f"updated {issue.name} → Kit broadcast {done['broadcast_id']} (still sends {sa} UTC)")
                continue
            print(f"skip (already sent): {issue.name}")
            continue

        send_at = send_time_utc(meta)
        if status == "send" and send_at < datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"):
            raise SystemExit(f"{issue.name}: send_at {meta.get('send_at')} is in the past")

        payload = {
            "subject": meta["subject"],
            "preview_text": meta["preview"],
            "description": f"SuPURR Community · Pawsitive Vibes — {issue.stem}",
            "content": email_html(meta, body, repo),
            "public": bool(meta.get("public", True)),
            "published_at": send_at,
            "send_at": None if status == "kit-draft" else send_at,
        }
        if meta.get("from"):  # a verified Kit sending address, e.g. for Grayson Foundation emails
            payload["email_address"] = str(meta["from"]).strip()
        audience = audience_filter(meta, key)
        if audience:
            payload["subscriber_filter"] = audience
            if _names(meta.get("to", "everyone")) != ["everyone"]:
                payload["public"] = bool(meta.get("public", False))  # group emails stay private
        result = post_to_kit(payload, key)
        bid = result.get("broadcast", {}).get("id")
        receipt.write_text(json.dumps(
            {"broadcast_id": bid, "send_at": payload["send_at"], "status": status, "subject": meta["subject"]},
            indent=2))
        print(f"{'saved as Kit draft (not sent)' if status == 'kit-draft' else 'scheduled'} {issue.name} → Kit broadcast {bid} at {send_at} UTC")


if __name__ == "__main__":
    main()
