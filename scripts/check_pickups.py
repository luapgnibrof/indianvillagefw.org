"""Find residential recycling calendars on the City of Fort Wayne website."""
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

CITY = "https://www.cityoffortwayne.in.gov"
LISTINGS = ("/669/Solid-Waste", "/679/Fort-Wayne-Recycling")


class Calendars(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = {}
        self.href = None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.label = ""

    def handle_data(self, data):
        if self.href:
            self.label += data

    def handle_endtag(self, tag):
        if tag != "a" or not self.href:
            return
        url = urlsplit(urljoin(CITY, self.href))
        self.href = None
        label = re.search(r"\b(20\d{2})\s+recycl(?:ing|e)\s+calendar\b", self.label, re.I)
        doc = re.fullmatch(r"/DocumentCenter/View/(\d+)(?:/.*)?", url.path, re.I)
        if label and doc and url.scheme == "https" and url.netloc == urlsplit(CITY).netloc:
            year = int(label[1])
            canonical = f"{CITY}/DocumentCenter/View/{doc[1]}"
            if self.links.setdefault(year, canonical) != canonical:
                raise ValueError(f"Conflicting {year} calendars")


def fetch(url):
    request = Request(url, headers={"User-Agent": "IndianVillageFW.org/1.0 (neighborhood pickup calendar)"})
    with urlopen(request, timeout=25) as response:
        data = response.read(8_000_001)
        if len(data) > 8_000_000:
            raise ValueError("Oversized response from the city")
        return data


def discover():
    for path in LISTINGS:
        try:
            page = Calendars()
            page.feed(fetch(CITY + path).decode("utf-8"))
            if page.links:
                return page.links
        except OSError as exc:
            print(f"Could not read {path} ({exc})")
    raise RuntimeError("No Fort Wayne recycling calendar links available")


if __name__ == "__main__":
    for year, link in sorted(discover().items()):
        raw = fetch(link)
        if not raw.startswith(b"%PDF-"):
            raise ValueError(f"Expected a PDF for {year}")
        print(f"Verified {year} calendar download at {link} ({len(raw)} bytes)")
