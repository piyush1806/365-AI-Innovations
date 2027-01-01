import io, json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from demandmine import analyze, render_markdown, Comment
from demandmine.classify import classify
from demandmine.text import tokens, anon_author
from demandmine.ingest import load_comments, load_catalog
from demandmine.llm import polish_title
from demandmine.youtube_client import fetch_comments, YouTubeError

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"

def c(text, author="a", likes=0, day=1, **kw):
    return Comment(text=text, author=author, likes=likes,
                   published_at=Comment.from_dict({"published_at": f"2026-12-{day:02d}T10:00:00+05:30"}).published_at, **kw)

class ClassifyTests(unittest.TestCase):
    def test_hinglish_question(self): self.assertEqual(classify("SIP kaise shuru karu?")[0], "question")
    def test_confusion_outranks_question(self):
        self.assertEqual(classify("Samajh nahi aaya, minimum due kaise kaam karta hai?")[0], "confusion")
    def test_request(self): self.assertEqual(classify("Emergency fund par video banao")[0], "request")
    def test_devanagari(self): self.assertIn(classify("क्रेडिट कार्ड कैसे काम करता है?")[0], ("question",))
    def test_spam_link(self): self.assertEqual(classify("Earn money per day https://x.example")[0], "spam")
    def test_praise_not_demand(self): self.assertEqual(classify("Bahut badhiya, thank you")[0], "praise")
    def test_synonym_folding(self):
        self.assertIn("money", tokens("paise kaise invest karu"))
        self.assertIn("invest", tokens("nivesh kaise karu"))

class EngineTests(unittest.TestCase):
    def test_demo_top_brief_is_minimum_due(self):
        report = analyze(load_comments(EXAMPLES / "sample_comments.json"), load_catalog(EXAMPLES / "catalog.json"))
        self.assertGreaterEqual(report.briefs[0].unique_authors, 8)
        self.assertIn("minimum", report.briefs[0].top_terms)
        self.assertEqual(report.briefs[0].suggested_format, "long")
    def test_spam_and_dupes_filtered(self):
        report = analyze(load_comments(EXAMPLES / "sample_comments.json"))
        self.assertGreaterEqual(report.spam_filtered, 1)
        self.assertGreaterEqual(report.duplicates_filtered, 4)  # loud1 repeats
    def test_people_not_shouting(self):
        many = [c("credit card minimum due interest kaise lagta hai?", f"u{i}", 1, 20) for i in range(6)]
        loud = [c("crypto invest video banao", "loud", 1, 20)] * 1 + \
               [c(f"crypto invest topic {i} video banao", "loud", 1, 20) for i in range(8)]
        report = analyze(many + loud)
        self.assertIn("minimum", report.briefs[0].top_terms)
    def test_already_covered_penalty(self):
        comments = [c("SIP compounding return kaise banta hai?", f"u{i}", 2, 20) for i in range(4)]
        catalog = [{"title": "SIP Compounding", "transcript": "SIP compounding return long term"}]
        report = analyze(comments, catalog)
        self.assertIsNotNone(report.briefs[0].already_covered)
        self.assertLess(report.briefs[0].score_parts["covered_penalty"], 0)
    def test_anonymised_by_default(self):
        report = analyze([c("tax kaise bharu?", "realname", 1, 20), c("tax filing kaise karu?", "other", 1, 20)])
        authors = [e["author"] for b in report.briefs for e in b.evidence]
        self.assertNotIn("realname", authors)
        self.assertTrue(all(a.startswith("viewer-") for a in authors))
    def test_empty_and_praise_only(self):
        self.assertEqual(analyze([]).briefs, [])
        self.assertEqual(analyze([c("great video thank you")]).briefs, [])
    def test_recency_boosts(self):
        old = [c("gold invest kaise karu?", f"o{i}", 1, 1) for i in range(3)]
        new = [c("silver invest kaise karu?", f"n{i}", 1, 28) for i in range(3)]
        report = analyze(old + new)
        self.assertIn("silver", report.briefs[0].top_terms)
    def test_markdown_render(self):
        md = render_markdown(analyze(load_comments(EXAMPLES / "sample_comments.json")))
        self.assertIn("DemandMine", md); self.assertIn("Evidence", md)
    def test_unanswered_ratio(self):
        comments = [c("loan interest kaise calculate hota hai?", "a", 1, 20, answered=True),
                    c("loan interest calculation batao?", "b", 1, 20)]
        report = analyze(comments)
        self.assertAlmostEqual(report.briefs[0].unanswered_ratio, 0.5)

class IngestTests(unittest.TestCase):
    def test_youtube_api_shape(self):
        item = {"id": "x1", "snippet": {"videoId": "v9", "totalReplyCount": 2, "topLevelComment": {"snippet": {
            "textDisplay": "Tax kaise bharu?", "authorDisplayName": "Asha", "likeCount": 7,
            "publishedAt": "2026-12-20T10:00:00Z"}}}}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"; p.write_text(json.dumps({"items": [item]}))
            rows = load_comments(p)
        self.assertEqual((rows[0].author, rows[0].likes, rows[0].video_id), ("Asha", 7, "v9"))
    def test_csv_and_jsonl(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.csv"; p.write_text("text,author,likes\nTax kaise bharu?,Asha,3\n")
            self.assertEqual(load_comments(p)[0].likes, 3)
            p2 = Path(d) / "c.jsonl"; p2.write_text('{"text": "Loan kaise milega?", "author": "Raj"}\n')
            self.assertEqual(load_comments(p2)[0].author, "Raj")
    def test_bad_json_shape(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"; p.write_text('{"nope": 1}')
            with self.assertRaises(ValueError): load_comments(p)

class ClientTests(unittest.TestCase):
    def test_fetch_requires_key(self):
        old = os.environ.pop("YOUTUBE_API_KEY", None)
        try:
            with self.assertRaises(YouTubeError): fetch_comments("abc")
        finally:
            if old: os.environ["YOUTUBE_API_KEY"] = old
    def test_fetch_paginates_with_mock(self):
        pages = [{"items": [], "nextPageToken": "t2"}, {"items": []}]
        def opener(url, timeout=0):
            return io.BytesIO(json.dumps(pages.pop(0)).encode())
        # BytesIO needs context-manager support for `with opener(...)`
        class CM(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): self.close()
        pages = [{"items": [], "nextPageToken": "t2"}, {"items": []}]
        def opener2(url, timeout=0): return CM(json.dumps(pages.pop(0)).encode())
        self.assertEqual(fetch_comments("abc", api_key="k", opener=opener2), [])
        self.assertEqual(pages, [])
    def test_llm_offline_fallback(self):
        for k in ("DEMANDMINE_LLM_API_KEY", "DEMANDMINE_LLM_MODEL"):
            os.environ.pop(k, None)
        self.assertEqual(polish_title("Draft title", ["evidence"]), "Draft title")
    def test_anon_stable(self): self.assertEqual(anon_author("Asha"), anon_author("Asha"))

if __name__ == "__main__":
    unittest.main()
