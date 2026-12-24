import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("news", Path(__file__).with_name("fetch-news.py"))
news = importlib.util.module_from_spec(spec)
spec.loader.exec_module(news)

CUTOFF = date(2026, 11, 1)
URL = "https://waynedalenews.com/2026/12/santa/"
ITEM = dict(title="Santa's trolley", url=URL, description="Waynedale route",
            content="First stop: Indian Village", date=datetime(2026, 12, 7, tzinfo=news.LOCAL),
            source=news.WAYNEDALE)


class NewsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.posts = self.root / "content/posts"
        self.posts.mkdir(parents=True)
        (self.root / ".github").mkdir()
        (self.root / ".github/seen-articles.json").write_text("{}")

    def test_trolley_list_and_restoration_headline(self):
        raw = '''<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
        <item><title>Christmas in Waynedale</title><link>https://waynedalenews.com/route/</link>
        <description>Santa's trolley</description><pubDate>Mon, 07 Dec 2026 16:00:00 GMT</pubDate>
        <content:encoded><![CDATA[<li>1 p.m.</li><li>Indian&nbsp;<b>Village</b></li>]]></content:encoded>
        </item><item><title>Indian Village restores historic entrance</title>
        <link>https://waynedalenews.com/entrance/</link><pubDate>Mon, 07 Dec 2026 16:00:00 GMT</pubDate>
        </item></channel></rss>'''
        items = list(news.rss(raw, news.WAYNEDALE))
        self.assertEqual([news.matched_field(x) for x in items], ["content", "title"])
        self.assertEqual(news.prepare(self.root, items, CUTOFF, []), 2)
        self.assertEqual(news.prepare(self.root, items, CUTOFF, []), 0)

    def test_search_finds_story_outside_rss(self):
        raw = json.dumps([dict(link=URL, title={"rendered": "Route"},
                               date="2026-12-07T11:00:00", excerpt={"rendered": "Christmas"},
                               content={"rendered": "<li>Indian Village</li>"})])
        with patch.object(news, "get", side_effect=[raw, OSError(), b"<rss/>"]):
            items, errors = news.fetch(CUTOFF)
        self.assertEqual(errors, ["Waynedale RSS"])
        self.assertEqual(news.prepare(self.root, items, CUTOFF, []), 1)

    def test_prior_review_manual_post_and_url_variations(self):
        pr = dict(headRefName="auto/local-news-100", author={"login": "app/github-actions"},
                  body=f"<!-- ivca-news:{news.key(URL)} -->")
        changed = dict(ITEM, url=URL.rstrip("/") + "?utm_medium=rss")
        self.assertEqual(news.prepare(self.root, [changed], CUTOFF, [pr]), 0)
        (self.posts / "manual.md").write_text(f'[story]({URL})')
        self.assertEqual(news.prepare(self.root, [changed], CUTOFF, []), 0)

    def test_decoder_is_optional(self):
        google = "https://news.google.com/rss/articles/example"
        with patch.dict(sys.modules, googlenewsdecoder=None):
            self.assertEqual(news.resolve(google), google)
            self.assertEqual(news.prepare(self.root, [ITEM], CUTOFF, []), 1)
        decoder = SimpleNamespace(gnewsdecoder=lambda *args, **kwargs: dict(success=True, decoded_url=URL))
        with patch.dict(sys.modules, googlenewsdecoder=decoder):
            self.assertEqual(news.resolve(google), URL)

    def test_ignore_unrelated_old_or_wrong_neighborhood(self):
        ignored = [dict(ITEM, title="Indian Village in Detroit"), dict(ITEM, content="Waynedale"),
                   dict(ITEM, date=datetime(2016, 12, 7, tzinfo=news.LOCAL))]
        self.assertEqual(news.prepare(self.root, ignored, CUTOFF, []), 0)
        self.assertFalse((self.root / ".github/pr-body.md").exists())

class SummaryTests(unittest.TestCase):
    def test_grant_distinguishes_past_award_from_new_cap(self):
        story = dict(ITEM, content=(
            "Neighborhood Improvement Grant workshops. Indian Village ($2,500) to restore its historic entrance. "
            "Eligible neighborhood associations can apply for grants of up to $5,000. "
            "Applications open Monday, January 18, 2027. Residents can contact their association."))
        (lead, detail), _ = news.news_summary.summarize(story)
        self.assertIn("$2,500", lead)
        self.assertIn("January 18, 2027", lead)
        self.assertIn("associations", detail)
        self.assertIn("up to $5,000", detail)

    def test_arrival_does_not_imply_duration(self):
        story = dict(ITEM, content="Santa’s trolley on December 24, 2026. 1:00 p.m. – Indian Village 1:20 p.m. – Another stop")
        (lead, detail), _ = news.news_summary.summarize(story)
        self.assertIn("1:00 p.m.", lead)
        self.assertNotIn("1:20", lead + detail)

    def test_lead_and_detail(self):
        brief = ("Indian Village neighbors celebrated the restored entrance.", "The wall stands at Manito Boulevard.")
        with tempfile.TemporaryDirectory() as temp, patch.object(news.news_summary, "summarize", return_value=(brief, "AI draft")):
            path, _ = news.create_post(Path(temp), ITEM)
            meta, body = path.read_text().split("---\n")[1:]
            self.assertIn('summary: "' + brief[0] + '"', meta)
            self.assertIn(brief[0] + "\n\n" + brief[1], body)
            self.assertIn(URL, body)
            self.assertNotIn("excerpt", body)

    def test_validation(self):
        item = dict(ITEM, content="Indian Village was awarded a city grant for the entrance. Associations can apply.")
        safe = dict(lead="Indian Village received a grant.", detail="The money helps pay for entrance repairs.")
        self.assertEqual(news.news_summary.validate(item, safe), tuple(safe.values()))
        for bad in ["The award totals $50,000.", "Visit https://example.com.", "Residents can apply.",
                    "{{< some-shortcode >}}.", item["content"]]:
            with self.assertRaises(ValueError):
                news.news_summary.validate(item, dict(safe, detail=bad))

    def test_thin_input_stays_unpublished(self):
        with tempfile.TemporaryDirectory() as temp:
            path, status = news.create_post(Path(temp), ITEM)
            self.assertIn("draft: true", path.read_text())
            self.assertIn("incomplete", status)

    def test_city_links_must_be_first_party(self):
        self.assertIsNone(news.news_summary.city_url('href="https://engage.cityoffortwayne.org.example.org/path"'))
        self.assertEqual(news.news_summary.city_url('href="http://engage.cityoffortwayne.org/grants"'),
                         "https://engage.cityoffortwayne.org/grants")

    def test_generation_failure_keeps_source_for_review(self):
        item = dict(ITEM, content="Indian Village hosts an event. " * 10)
        with tempfile.TemporaryDirectory() as temp, \
                patch.dict(news.os.environ, NEWS_MODEL_DIR=temp), \
                patch.object(news.news_summary, "model_ready", return_value=True), \
                patch.object(news.news_summary, "ask", side_effect=OSError()):
            path, status = news.create_post(Path(temp), item)
            self.assertIn("draft: true", path.read_text())
            self.assertIn("incomplete", status)
            self.assertIn(URL, path.read_text())
            self.assertNotIn("hosts an event", path.read_text())
