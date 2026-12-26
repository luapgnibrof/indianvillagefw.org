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


if __name__ == "__main__":
    os.umask(0o077)
    try:
        prepare(Path(os.environ["REVIEW_DIR"]))
    except Exception as error:
        sys.exit("Private matching failed (" + type(error).__name__ + ").")
