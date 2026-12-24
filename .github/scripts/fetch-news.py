"""Find neighborhood coverage for editorial review. Run with Python 3.12+."""
import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ZoneInfo("America/Indiana/Indianapolis")
WAYNEDALE = "Waynedale News"
GOOGLE = "Google News"
RSS = "https://waynedalenews.com/feed/"
SEARCH = "https://waynedalenews.com/wp-json/wp/v2/posts?"
GOOGLE_RSS = "https://news.google.com/rss/search?" + urlencode({
    "q": '"Indian Village" "Fort Wayne" when:60d', "hl": "en-US", "gl": "US", "ceid": "US:en",
})
NEIGHBORHOOD = re.compile(r"\bindian\s+village\b", re.I)
REJECT = re.compile(r"\b(?:obituar\w*|detroit|pickawillany|battle of the wabash)\b", re.I)


def get(url):
    req = Request(url, headers={"User-Agent": "IndianVillageNewsBot/1.0"})
    with urlopen(req, timeout=30) as response:
        return response.read()


def clean(value):
    # Preserve boundaries between list items and table cells.
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", value, flags=re.I | re.S)
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", text)).split())


def rss(raw, source):
    root = ET.fromstring(raw)
    if root.tag != "rss":
        raise ValueError("Expected an RSS feed")
    for item in root.findall(".//item"):
        yield dict(title=clean(item.findtext("title", "")), url=item.findtext("link", "").strip(),
                   description=clean(item.findtext("description", "")),
                   content=clean(item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded", "")),
                   date=parsedate_to_datetime(item.findtext("pubDate")).astimezone(LOCAL),
                   source=source)


def wordpress(raw):
    for post in json.loads(raw):
        yield dict(title=clean(post["title"]["rendered"]), url=post["link"],
                   description=clean(post["excerpt"]["rendered"]), content=clean(post["content"]["rendered"]),
                   date=datetime.fromisoformat(post["date"]).replace(tzinfo=LOCAL), source=WAYNEDALE)


def matched_field(item):
    if REJECT.search(item["title"]):
        return None
    for field in ("title", "description", "content"):
        if NEIGHBORHOOD.search(item[field]):
            return field
    return None


def normalize(url):
    parsed = urlparse(url)
    return parsed.netloc.lower().removeprefix("www.") + parsed.path.rstrip("/").lower()


def key(url):
    return hashlib.sha256(normalize(url).encode()).hexdigest()[:16]


def resolve(url):
    # The optional decoder must never block the two independent Waynedale sources.
    if urlparse(url).hostname == "news.google.com":
        try:
            from googlenewsdecoder import gnewsdecoder
            result = gnewsdecoder(url, timeout=8)
            if result.get("success") and result.get("decoded_url"):
                return result["decoded_url"]
        except Exception as exc:
            print(f"::warning::Google News decoder unavailable ({type(exc).__name__})")
        print("::warning::Keeping the original Google News link")
    return url


def known_urls(posts, seen, pull_requests):
    known = {key(entry["url"]) for entry in seen.values() if entry.get("url")}
    for post in posts.glob("*.md"):
        for url in re.findall(r'https?://[^\s)"<>]+', post.read_text(encoding="utf-8")):
            known.add(key(url.rstrip(".")))
    # Read only markers from our automated review branches, including closed PRs.
    for pr in pull_requests:
        if pr["headRefName"].startswith("auto/local-news-") and (pr.get("author") or {}).get("login") in (
                "app/github-actions", "github-actions[bot]", "github-actions"):
            known.update(re.findall(r"<!-- ivca-news:([0-9a-f]{16}) -->", pr["body"] or ""))
    return known


def summary(item):
    # Keep a short attributed excerpt around a body-only match, including itinerary stops.
    for field in ("description", "content"):
        text = item[field]
        match = NEIGHBORHOOD.search(text)
        if match and item["source"] == WAYNEDALE:
            left, right = text[:match.start()].split(), text[match.start():].split()
            snippet = " ".join(left[-8:] + right[:12])
            snippet = ("… " if len(left) > 8 else "") + snippet + (" …" if len(right) > 12 else "")
            return f"Waynedale News excerpt — “{snippet}”"
    return f"Read {item['source']} coverage of Indian Village in Fort Wayne."


def create_post(posts, item):
    title, source, url = item["title"], item["source"], item["url"]
    if source == GOOGLE and " - " in title:
        title, source = title.rsplit(" - ", 1)
    title = title.replace("{{", "{ {")
    slug = re.sub("[^a-z0-9]+", "-", title.lower()).strip("-")[:80] or "news"
    stem = f'{item["date"]:%Y-%m-%d}-{slug}'
    path = posts / (stem + ".md")
    if path.exists():
        path = posts / (stem + "-" + key(url) + ".md")
    # JSON strings are valid quoted YAML. Leave the article itself at its source.
    fields = dict(title=title, date=item["date"].isoformat(), author=source,
                  categories=["Local News"], externalUrl=url)
    front = "\n".join(f"{name}: {json.dumps(value, ensure_ascii=False)}" for name, value in fields.items())
    from html import escape
    brief = escape(summary(item), quote=False).replace("{", "&#123;").replace("[", "&#91;")
    with path.open("x", encoding="utf-8") as out:
        out.write(f"---\n{front}\n---\n\n{brief}\n\n[Read the original story](<{url}>)\n")
    return path


def fetch(cutoff):
    query = urlencode({"search": "Indian Village", "after": cutoff.strftime("%Y-%m-%dT00:00:00"),
                       "per_page": 100, "_fields": "link,title,date,excerpt,content"})
    sources = [
        ("Waynedale search", SEARCH + query, wordpress),
        ("Waynedale RSS", RSS, lambda raw: rss(raw, WAYNEDALE)),
        (GOOGLE, GOOGLE_RSS, lambda raw: rss(raw, GOOGLE)),
    ]
    items, errors = [], []
    for name, url, parse in sources:
        try:
            before = len(items)
            items.extend(parse(get(url)))
            if name == "Waynedale RSS" and len(items) == before:
                raise ValueError("Empty Waynedale feed")
            print(f"{name}: {len(items) - before} articles")
        except Exception as exc:
            errors.append(name)
            print(f"::error::{name} failed ({type(exc).__name__})")
    return items, errors


def prepare(root, items, cutoff, prs):
    posts = root / "content/posts"
    seen_file = root / ".github/seen-articles.json"
    seen = json.loads(seen_file.read_text(encoding="utf-8"))
    known = known_urls(posts, seen, prs)
    reviews = []
    for item in items:
        field = matched_field(item)
        if not field or item["date"].date() < cutoff:
            continue
        original = item["url"]
        url = resolve(original)
        if (not re.fullmatch(r'https?://[^\s<>{}"]+', url) or
                (item["source"] == WAYNEDALE and urlparse(url).hostname not in
                 ("waynedalenews.com", "www.waynedalenews.com"))):
            raise ValueError("Unexpected article URL")
        keys = {key(original), key(url)}
        if known & keys:
            print(f"Already covered ({field} match): {normalize(url)}")
            continue
        path = create_post(posts, dict(item, url=url))
        known.update(keys)
        for link in {original, url}:
            seen[key(link)] = {"title": item["title"], "url": link, "added": item["date"].isoformat()}
        markers = " ".join(f"<!-- ivca-news:{k} -->" for k in sorted(keys))
        reviews.append(f"- [{path.stem}](<{url}>) — Indian Village in the {field}. {markers}")
    if reviews:
        seen_file.write_text(json.dumps(seen, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        body = ("Review these neighborhood mentions. Check the excerpt or replace it with a short original summary. "
                "Remove unrelated posts or close the batch to dismiss.\n\n" + "\n".join(reviews))
        (root / ".github/pr-body.md").write_text(body + "\n", encoding="utf-8")
    return len(reviews)


if __name__ == "__main__":
    cutoff = datetime.now(LOCAL).date() - timedelta(days=60)
    items, errors = fetch(cutoff)
    pr_path = os.getenv("NEWS_PRS")
    count = prepare(ROOT, items, cutoff, json.loads(Path(pr_path).read_text()) if pr_path else [])
    print(f"New local stories: {count}")
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print(f"count={count}", file=output)
            print(f"failed={int(bool(errors))}", file=output)
    elif errors:
        raise SystemExit(1)
