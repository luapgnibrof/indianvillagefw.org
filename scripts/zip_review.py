"""Process a fixed private list. Keep exports in memory and only persist to Fastmail."""
import hashlib
import html
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

from defusedxml import ElementTree

from .ivca_archive import LIMIT, files, read
from .registration_book import Card, PersonalBook, REPORT, fold, properties
from .zip_usps import exact

CONFIG = "Postal-original.json"
STATE = "Postal-state.json"
REPORT_FILE = "IVCA-USPS-remaining.html"


def compact(text):
    return " ".join(re.sub(r"\\([,;\\])", r"\1", text).casefold().split())


def identity(card, parts):
    values = [card.uid, card.name, *map(compact, parts)]
    return hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


def export(book):
    body, _ = book.request("REPORT", book.path, REPORT,
                           {"Depth": "1", "Content-Type": "application/xml; charset=utf-8"})
    root = ElementTree.fromstring(body)
    cards = {}
    for item in root.findall("{DAV:}response"):
        path = urlsplit(item.findtext("{DAV:}href", "")).path
        value = item.findtext(".//{urn:ietf:params:xml:ns:carddav}address-data")
        etag = item.findtext(".//{DAV:}getetag")
        base, _, leaf = unquote(path).rpartition("/")
        if (base + "/" != unquote(book.path) or leaf in ("", ".", "..") or not etag
                or etag.startswith("W/") or not value or path in cards):
            raise ValueError()
        raw = re.sub(r"\r?\n", "\r\n", value).rstrip("\r\n") + "\r\n"
        card = Card(path, etag, raw)
        if (card.values("BEGIN") != ["VCARD"] or card.values("END") != ["VCARD"]
                or not raw.startswith("BEGIN:VCARD\r\n") or not raw.endswith("END:VCARD\r\n")):
            raise ValueError()
        cards[path] = card
    if (not any(c.kind == "group" for c in cards.values())
            or not any(c.kind == "individual" for c in cards.values())
            or len({c.uid for c in cards.values()}) != len(cards)):
        raise ValueError()
    return cards


def target_list(config):
    targets = config["targets"]
    if (config["version"] != 1 or not 1 <= len(targets) <= 6 or len(set(targets)) != len(targets)
            or not all(re.fullmatch("[a-f0-9]{64}", s) for s in targets)):
        raise ValueError()
    return targets


def select(cards, targets):
    found = defaultdict(list)
    for card in cards.values():
        if card.kind != "individual" or len(card.values("FN")) != 1 or not card.name:
            continue
        for key, value, line in properties(card.raw):
            if key != "ADR":
                continue
            parts = value.split(";")
            if len(parts) != 7 or not re.fullmatch(r"[0-9]{5}(-[0-9]{4})?", parts[5]):
                continue
            original = parts.copy()
            original[5] = parts[5][:5]
            label = identity(card, original)
            if label in targets:
                found[label].append((card, parts, line))
    eligible, status = {}, {}
    for target in targets:
        if len(found[target]) != 1:
            status[target] = "Changed, missing or ambiguous"
            continue
        card, parts, line = found[target][0]
        box, extra, street, city, state, postal, country = parts
        if len(postal) > 5:
            status[target] = "Already extended"
        elif (box or extra or not re.fullmatch(r"[0-9][A-Za-z0-9 .-]+", street)
              or not re.fullmatch(r"[A-Za-z][A-Za-z .-]+", city) or state.upper() != "IN"
              or country.lower() not in ("us", "united states", "usa")):
            status[target] = "Manual review"
        else:
            eligible[target] = (card, parts, line)
            status[target] = "Retry"
    return eligible, status


def put_private(name, data, mime, previous=None):
    if not 0 < len(data) <= LIMIT:
        raise ValueError()
    guard = {"If-Match": previous} if previous else {"If-None-Match": "*"}
    code, _, _ = files("PUT", name, data, {"Content-Type": mime, **guard})
    if code not in (200, 201, 204):
        raise ValueError()
    status, saved, tag = files("GET", name)
    if status != 200 or saved != data or not tag or tag.startswith("W/"):
        raise ValueError()
    return tag


def snapshot(cards, stamp, phase):
    data = "".join(card.raw for card in cards.values()).encode()
    put_private("ZIP-" + stamp + "-" + phase + ".vcf", data, "text/vcard; charset=utf-8")


def prepare(folder):
    config, tag = read(CONFIG)
    targets = target_list(config)
    state, state_tag = read(STATE)
    if config.get("enabled") is not True or (state and state.get("complete") and state["config"] == tag):
        return
    if state and state.get("pending"):
        raise RuntimeError("Check incomplete backup")
    cards = export(PersonalBook())
    print("Fresh address book validated.")
    eligible, status = select(cards, targets)
    if all(reason == "Changed, missing or ambiguous" for reason in status.values()):
        raise ValueError()
    print("Original record matching completed.")
    queries = sorted({tuple(parts[2:6]) for _, parts, _ in eligible.values()})
    folder.mkdir(mode=0o700)
    with (folder / "queries.json").open("x") as out:
        json.dump(queries, out)
    with (folder / "version.json").open("x") as out:
        json.dump([tag, state_tag], out)


def comparable(raw):
    # Fastmail may update REV and refold lines. All other properties must survive.
    return sorted(re.sub(r"\r?\n[ \t]", "", line)
                  for key, _, line in properties(raw) if key != "REV")


def patched(card, target, postal):
    entries, _ = select({card.path: card}, [target])
    _, parts, line = entries[target]
    if not re.fullmatch(parts[5] + r"-[0-9]{4}", postal):
        raise ValueError()
    unfolded = re.sub(r"\r?\n[ \t]", "", line)
    header, _, original = unfolded.partition(":")
    if original != ";".join(parts) or card.raw.count(line) != 1:
        raise ValueError()
    replacement = parts.copy()
    replacement[5] = postal
    return card.raw.replace(line, fold(header + ":" + ";".join(replacement)), 1)


def state_write(state, old):
    return put_private(STATE, (json.dumps(state, indent=2) + "\n").encode(), "application/json", old)


def apply(book, cards, plan, stamp, version, state_tag):
    if len({card.path for card, _, _ in plan}) != len(plan):
        raise ValueError()
    snapshot(cards, stamp, "before")
    if read(CONFIG)[1] != version:
        raise ValueError()
    # An interrupted or inconsistent write blocks another edit pending reconciliation.
    state_tag = state_write({"pending": stamp, "config": version}, state_tag)
    expected = {key: card.raw for key, card in cards.items()}
    try:
        for selected, target, postal in plan:
            current = book.read(selected.path)
            if (current.etag != selected.etag or comparable(current.raw) != comparable(selected.raw)
                    or read(CONFIG)[1] != version):
                raise ValueError()
            raw = patched(current, target, postal)
            confirmed = book.put(current.path, raw, {"If-Match": current.etag})
            expected[current.path] = raw
            if comparable(confirmed.raw) != comparable(raw):
                raise ValueError()
    finally:
        refreshed = export(book)
        snapshot(refreshed, stamp, "after")
    if (set(expected) != set(refreshed)
            or any(comparable(refreshed[key].raw) != comparable(raw) for key, raw in expected.items())):
        raise ValueError()
    return refreshed, state_tag


def report(targets, status, eligible, saved, control, now, held_addresses=None):
    retry = list(eligible)
    extended = sum(s == "Already extended" for s in status.values())
    held = len(targets) - extended - len(retry)
    rows = []
    for index, key in enumerate(targets, 1):
        if key in eligible:
            parts = eligible[key][1]
            address = ", ".join(parts[2:6])
            reason = "No unique exact match" if control else "USPS lookup unavailable"
        elif held_addresses and key in held_addresses:
            address = ", ".join(held_addresses[key])
            reason = "Multiple USPS results. Confirm the delivery office, suite or room before retrying."
        elif status[key] != "Already extended":
            address = "See original private entry"
            reason = status[key]
        else:
            continue
        rows.append(f"<tr><td>{index}</td><td>{html.escape(address)}</td><td>{reason}</td></tr>")
    body = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>IVCA postal review</title><style>body{{font:17px/1.6 system-ui;max-width:50rem;margin:4% auto;padding:1rem;color:#163430}}
table{{border-collapse:collapse}}td,th{{padding:.6rem;text-align:left;border-bottom:1px solid #ccc}}</style>
<h1>IVCA postal review</h1><p>{now.astimezone(ZoneInfo("America/Indiana/Indianapolis")):%B %d, %Y at %I:%M %p %Z}</p>
<p>{len(targets)} original entries · {saved} saved this check · {extended} with ZIP+4 · {len(retry)} to retry · {held} for review</p>
<table><thead><tr><th>Original row</th><th>Address</th><th>Status</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></html>"""
    code, _, tag = files("GET", REPORT_FILE)
    if code != 404 and (code != 200 or not tag or tag.startswith("W/")):
        raise ValueError()
    put_private(REPORT_FILE, body.encode(), "text/html; charset=utf-8", tag if code == 200 else None)


def finish(folder):
    if not (folder / "version.json").exists():
        return
    config, version = read(CONFIG)
    state, state_tag = read(STATE)
    if (config.get("enabled") is not True or (state and state.get("pending"))
            or [version, state_tag] != json.loads((folder / "version.json").read_bytes())):
        raise ValueError()
    targets = target_list(config)
    response = json.loads((folder / "responses.json").read_bytes())
    control = response["control"] is True
    matches = {}
    for address, rows in response["matches"]:
        if not control or tuple(address) in matches:
            raise ValueError()
        matches[tuple(address)] = exact(address, rows)
    book = PersonalBook()
    cards = export(book)
    eligible, status = select(cards, targets)
    plan = []
    for target, (card, parts, _) in eligible.items():
        code = matches.get(tuple(parts[2:6]))
        if code:
            plan.append((card, target, code))
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ-") + os.environ["GITHUB_RUN_ID"]
    if plan:
        cards, state_tag = apply(book, cards, plan, stamp, version, state_tag)
        eligible, status = select(cards, targets)
        if any(status[target] != "Already extended" for _, target, _ in plan):
            raise ValueError()
    elif state is None:
        # Verify the private export and readback path once during commissioning.
        snapshot(cards, stamp, "before")
    report(targets, status, eligible, len(plan), control, now)
    totals = {"config": version, "checked": now.isoformat(), "complete": not eligible,
              "control": control, "saved": len(plan), "retry": len(eligible),
              "extended": sum(x == "Already extended" for x in status.values())}
    state_write(totals, state_tag)
    print("Private report verified.")
    if eligible and not control:
        print("::warning::USPS control unavailable. No edits made. Review privately.")


def saved_cards(stamp, phase):
    code, payload, _ = files("GET", f"ZIP-{stamp}-{phase}.vcf")
    if code != 200 or not payload.startswith(b"BEGIN:VCARD"):
        raise ValueError()
    cards = {}
    for raw in payload.decode().split("BEGIN:VCARD")[1:]:
        card = Card("", "", "BEGIN:VCARD" + raw)
        if card.uid in cards or card.values("END") != ["VCARD"]:
            raise ValueError()
        cards[card.uid] = card
    return cards


def audit(_folder):
    state, _ = read(STATE)
    if not state or not state.get("complete") or not state.get("backups"):
        return
    config, tag = read(CONFIG)
    if state["config"] != tag:
        return
    targets = target_list(config)
    before = saved_cards(state["backups"], "before")
    after = saved_cards(state["backups"], "after")
    if set(before) != set(after):
        raise ValueError()
    originals, _ = select(before, targets)
    remaining, _ = select(after, targets)
    if len(remaining) != state["manual"] or len(originals) != state["saved"] + state["manual"]:
        raise ValueError()
    changed = {card.uid: key for key, (card, _, _) in originals.items() if key not in remaining}
    if len(changed) != state["saved"]:
        raise ValueError()
    for uid, card in before.items():
        expected = card.raw
        if uid in changed:
            matches = []
            for value in after[uid].values("ADR"):
                parts = value.split(";")
                if len(parts) == 7 and re.fullmatch(r"[0-9]{5}-[0-9]{4}", parts[5]):
                    if identity(after[uid], parts[:5] + [parts[5][:5], parts[6]]) == changed[uid]:
                        matches.append(parts[5])
            if len(matches) != 1:
                raise ValueError()
            expected = patched(card, changed[uid], matches[0])
        if comparable(expected) != comparable(after[uid].raw):
            raise ValueError()
    print("Verified only the intended postal fields changed in the archived address book.")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        {"prepare": prepare, "finish": finish, "audit": audit}[sys.argv[1]](Path(os.environ["REVIEW_DIR"]))
    except Exception as error:
        sys.exit("Private verification stopped (" + type(error).__name__ + "). Check private status.")
