"""Suggest one-off events from the Waynedale News full-text RSS feed."""
import calendar
import json
import re
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup
from defusedxml import ElementTree

from scripts.calendar_sync import LOCAL, SOURCE, build
from .review import github, issues, key, duplicate, review_body, valid_source

FEED = "https://waynedalenews.com/feed/"
NEAR = re.compile(r"\b(Indian Village|Waynedale|46809|Poco Pool|Bluffton Road|Lower Huntington|Indian Trails Park|Poka-Bache)\b", re.I)
CITY = re.compile(r"\b(recycling|tree pickup|neighborhood improvement|public hearing|early voting|hazardous waste)\b", re.I)
EVENT = re.compile(r"\b(concerts?|meetings?|workshops?|sales?|fundraiser|recycling|festivals?|picnic|parade|cleanup|sessions?|open house|public hearing|early voting|classes|celebration|hosting|will host|join us)\b", re.I)
MONTHS = {name.lower(): n for names in (calendar.month_name, calendar.month_abbr)
          for n, name in enumerate(names) if n}
MONTHS["sept"] = 9
DATE = re.compile(r"\b(" + "|".join(MONTHS) + r")\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(20\d{2}))?", re.I)
CLOCK = r"(?:noon|midnight|(?:1[0-2]|0?[1-9])(?::[0-5]\d)?\s*(?:[ap]\.?m\.?)?)"
TIME = re.compile(r"(?:^|\b(?:at|from)\s+|@\s*)(" + CLOCK + r")(?:\s*(?:to|[-–—])\s*(" + CLOCK + r"))?(?!\w)", re.I)


def clock(value, suffix=""):
    value = value.lower().replace(".", "").replace(" ", "")
    if value in ("noon", "midnight"):
        return "12:00" if value == "noon" else "00:00"
    if not value.endswith(("am", "pm")):
        if not suffix:
            return ""
        value += suffix
    fmt = "%I:%M%p" if ":" in value else "%I%p"
    return datetime.strptime(value, fmt).strftime("%H:%M")


def times(fragment):
    m = TIME.search(fragment.strip(" ,:"))
    if not m:
        return "", ""
    last = (m[2] or "").lower().replace(".", "")
    end = clock(last) if last else ""
    start = clock(m[1], last[-2:] if last.endswith(("am", "pm")) else "")
    if end and start >= end:
        return "", ""
    return start, end


def dates(text, published):
    for match in DATE.finditer(text):
        month, day, year = match.groups()
        month = MONTHS[month.lower()]
        # Only infer a new year across a winter boundary.
        inferred = published.year + int(published.month >= 10 and month <= 3)
        try:
            yield match, date(int(year or inferred), month, int(day))
        except ValueError:
            continue


def article(item, today):
    url = item.findtext("link", "").strip()
    if not valid_source(url):
        return
    published = parsedate_to_datetime(item.findtext("pubDate")).date()
    title = item.findtext("title", "").strip()
    raw = item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or item.findtext("description", "")
    soup = BeautifulSoup(raw, "html.parser")
    text = soup.get_text(" ", strip=True)
    if not (NEAR.search(title + " " + text) or
            ("fort wayne" in text.lower() and CITY.search(text))):
        return
    for paragraph in soup.find_all("p") or [soup]:
        lines = paragraph.get_text("\n", strip=True).splitlines()
        block = " ".join(lines)
        listings = [i for i, line in enumerate(lines) if line.lower().startswith("when:")]
        if listings:
            for i in listings:
                if not i or not NEAR.search(block):
                    continue
                # Do not turn a recurring program or date range into one long event.
                if re.search(r"every|weekly|thru|through", lines[i], re.I):
                    continue
                where = lines[i+1] if i+1 < len(lines) else ""
                location = where[6:].strip() if where.lower().startswith("where:") else ""
                yield from candidates(lines[i-1], lines[i], published, today, url, location)
        elif EVENT.search(block) or (EVENT.search(title) and TIME.search(block)):
            yield from candidates(title, block, published, today, url, "")


def candidates(title, block, published, today, url, location):
    matches = list(dates(block, published))
    for i, (match, day) in enumerate(matches):
        if not today < day <= today + timedelta(days=365):
            continue
        stop = matches[i+1][0].start() if i+1 < len(matches) else len(block)
        fragment = block[match.end():stop][:85]
        before = block[:match.start()]
        if re.search(r"(?:applications?|registration) (?:open|close|deadline)[^.!?]{0,35}$", before, re.I):
            continue
        start, end = times(fragment)
        if not start and re.fullmatch(r",? and (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),? ", fragment):
            start, end = times(block[matches[i+1][0].end():][:65])
        if not start and not re.search(r"workshop|meeting|festival|sale|parade|picnic|concert|when:", block, re.I):
            continue
        name = title
        venue = location
        address = re.search(r"(?:located at|held in (?:the )?)([^.]{5,150})\.", block, re.I)
        if address and not venue:
            venue = address[1].strip()
        if "neighborhood" in block.lower() and "grant" in block.lower() and "workshops" in block.lower():
            name = "Neighborhood Grant Workshop"
        pickup = re.search(r"annual (.{3,70} Fundraiser) on ", block, re.I)
        if pickup:
            name = pickup[1]
        yield dict(title=" ".join(name.split())[:150], date=day.isoformat(),
                   start=start, end=end, location=venue[:180], source=url)


def scan(raw, today):
    found = {}
    items = ElementTree.fromstring(raw).findall(".//item")
    if not items:
        raise ValueError("No RSS items found")
    for item in items:
        for event in article(item, today):
            found[key(event)] = event
    return sorted(found.values(), key=lambda e: (e["date"], e["start"]))


def main(publish=False):
    now = datetime.now(LOCAL)
    with urlopen(Request(FEED, headers={"User-Agent": "IndianVillageNewsBot/1.0"}), timeout=30) as response:
        results = scan(response.read(8_000_000), now.date())
    with urlopen(SOURCE, timeout=30) as response:
        existing, _ = build(response.read(), now)
    seen = set()
    if publish:
        for issue in issues():
            seen.update(re.findall(r"<!-- ivca-waynedale:([a-f0-9]{32}) -->", issue.get("body") or ""))
    count = 0
    for event in results:
        if key(event) in seen or duplicate(event, existing):
            continue
        if publish:
            if count >= 10:
                print("Daily limit reached. Remaining items will be checked again tomorrow.")
                break
            issue = github("/issues", {"title": f"[Event review] {event['date']} {event['title'].replace('@', '＠')}",
                                        "body": review_body(event)})
            print("Review:", issue["html_url"])
        else:
            print(json.dumps(event, ensure_ascii=False))
        count += 1
    print(f"{count} event proposals")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", action="store_true")
    main(parser.parse_args().publish)
