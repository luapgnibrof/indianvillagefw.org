"""Exercise the generated site with an isolated calendar, without network access."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("hugo"), "Hugo Extended required for render tests")
class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        source = Path(__file__).resolve().parents[1]
        for name in ("content", "data", "themes", "static"):
            shutil.copytree(source / name, cls.root / name, ignore=shutil.ignore_patterns("posts"))
        # Future resident announcements must not change this fixture's event order.
        posts = cls.root / "content/posts"
        posts.mkdir()
        (posts / "sample.md").write_text(
            '---\ntitle: Example\ndate: 2026-12-31\ncategories: ["Board Updates"]\n---\nSample.\n'
        )
        shutil.copy(source / "hugo.toml", cls.root)
        cls.pickups = [
            dict(date="2027-01-02", holiday="New Year’s Day", recycling=False),
            dict(date="2027-01-08", holiday="", recycling=True),
        ]
        cls.events = [
            dict(id="early", title="Rail crossing closure", allday=False,
                 start="2027-01-02T09:00:00-05:00", end="2027-01-02T10:00:00-05:00",
                 location="Nuttman", description="Details https://example.org/work\n<script>alert(1)</script>"),
            dict(id="late", title="Open house", allday=True,
                 start="2027-01-12T00:00:00-05:00", end="2027-01-13T00:00:00-05:00",
                 location="", description="See https://example.org/a and https://example.org/b. <script>alert(2)</script>"),
        ]

    def render(self, clock, calendar=True):
        data = self.root / "data/calendar.json"
        if calendar:
            data.write_text(json.dumps(dict(events=self.events, pickups=self.pickups)))
        else:
            data.unlink(missing_ok=True)
        subprocess.run(["hugo", "--clock", clock, "--cacheDir", str(self.root / "cache"),
                        "--logLevel", "error"], cwd=self.root, check=True, stdout=subprocess.DEVNULL)
        return (self.root / "public/index.html").read_text()

    def test_holiday_and_active_closure(self):
        home = self.render("2027-01-02T09:30:00-05:00")
        self.assertIn("One day late for New Year’s Day", home)
        self.assertIn("Recycling returns Friday, Jan 8", home)
        self.assertIn('class="closure"', home)
        self.assertIn("/events/#event-early", home)
        self.assertIn("Dec 28, 2026 – Jan 3, 2027", home)
        events = (self.root / "public/events/index.html").read_text()
        self.assertIn('href="https://example.org/work"', events)
        self.assertIn('href="https://example.org/b"', events)
        self.assertNotIn("<script>alert(1)</script>", events)
        self.assertNotIn("<script>alert(2)</script>", events)
        self.assertIn('id="event-early"', events)

    def test_crossbuck_and_local_crossing_resources(self):
        self.render("2027-01-02T09:30:00-05:00")
        page = (self.root / "public/crossings/index.html").read_text()
        group = "https://crossbuck.app/groups/indian-village"
        self.assertEqual(page.count(f'src="{group}/embed"'), 1)
        self.assertIn(f'href="{group}"', page)
        self.assertIn('href="https://crossbuck.app/get?s=group_indian-village"', page)
        self.assertNotIn('class="rail-status"', page)
        self.assertIn('id="rail-form"', page)
        self.assertIn("images/crossing-map.svg", page)
        self.assertTrue((self.root / "public/images/crossing-map.svg").is_file())
        self.assertIn('id="alerts"', page)
        self.assertIn('id="report"', page)
        self.assertNotIn("ZgotmplZ", page)
        self.assertEqual(page.count('class="rail-pin"'), 4)
        self.assertIn('one.network', page)
        self.assertIn('/events/#event-early', page)
        self.assertEqual(page.count('www.google.com/maps/search/'), 4)
        for dot in ("478238D", "478058F", "478240E", "478057Y"):
            self.assertIn(f'id="dot-{dot}"', page)
            self.assertIn(f'href="#dot-{dot}"', page)
            self.assertIn(f'data-report="{dot}"', page)

    def test_expired_and_future_dates(self):
        home = self.render("2027-01-02T10:01:00-05:00")
        self.assertNotIn('class="closure"', home)
        self.assertNotIn("/events/#event-early", home)
        self.assertIn("Coming up", home)
        self.assertIn("/events/#event-late", home)
        self.assertIn('id="event-early"', (self.root / "public/events/index.html").read_text())
        self.assertIn("Garbage &amp; recycling", self.render("2027-01-03T00:01:00-05:00"))
        self.assertNotIn("/events/#event-late", self.render("2027-01-13T00:01:00-05:00"))

    def test_without_import(self):
        home = self.render("2027-01-03T09:00:00-05:00", calendar=False)
        self.assertIn("Check garbage and recycling dates with the city", home)
        self.assertIn('href="/posts/"', home)
        self.assertNotIn('href="/events/#event-', home)
        self.assertIn('id="pickups"', (self.root / "public/events/index.html").read_text())

    def test_resident_shortcuts_and_archived_records(self):
        home = self.render("2026-12-28T08:00:00-05:00")
        def page(name):
            return (self.root / "public" / name / "index.html").read_text()

        for html in (home, page("map"), page("welcome"), page("membership"), page("documents")):
            self.assertIn('class="numbers-link" href="/public-safety/#reporting--contact"', html)
            self.assertNotIn("Map &amp; covenants", html)
        for html in (home, page("map"), page("welcome"), page("faq")):
            self.assertNotIn('form id="section-lookup"', html)
            self.assertNotIn('js/section-lookup.js', html)
        self.assertIn('class="village-plan"', page("map"))
        docs = page("documents")
        block = docs.split('<details class="archive-panel" id="historical-protective-covenants">')[1].split("</details>")[0]
        self.assertIn("For historical reference only", block)
        self.assertIn('form id="section-lookup"', block)
        self.assertIn('id="map-section-a"', block)
        self.assertIn('id="reporting--contact"', page("public-safety"))
        for number in ["911", "311", "2604271222", "2604271478", "8004532530", "2604494747"]:
            self.assertIn(f'href="tel:{number}"', page("public-safety"))
        self.assertIn('id="reg-year"', page("membership"))
        self.assertIn("<option>2027</option>", page("membership"))
        self.assertIn("No meeting date posted yet", page("meeting-minutes"))

    def test_meeting_and_sale_dates_follow_calendar(self):
        self.events = self.events + [
            dict(self.events[1], id="meeting", title="IVCA Board Meeting", location="Library"),
            dict(self.events[1], id="sale", title="Indian Village Neighborhood Garage Sale"),
        ]
        self.render("2027-01-04T09:00:00-05:00")
        for name in ["meeting-minutes", "about"]:
            html = (self.root / "public" / name / "index.html").read_text()
            self.assertIn('href="/events/#event-meeting"', html)
            self.assertIn("Library", html)
        events = (self.root / "public/events/index.html").read_text()
        self.assertIn('href="/events/#event-sale"', events.split('id="garage-sales"')[1])
        self.render("2027-01-14T09:00:00-05:00")
        self.assertIn("No meeting date posted yet", (self.root / "public/about/index.html").read_text())
