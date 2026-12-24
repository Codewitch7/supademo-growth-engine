import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts.module_02 import run
from src.content.planning import brief, content_opportunities
from src.intelligence.evidence_review import discussion_key, recurrence_by_distinct_source, review
from src.seo.ai_visibility import metrics, normalize_observation, query_theme
from src.seo.audit import aeo_readiness, audit_html, audit_url
from src.seo.search_demand import classify_search, opportunity_rows
from src.shared.evidence import Evidence
from src.shared.storage import LocalStore


def row(url, title="Interactive demo alternatives", excerpt="We need an alternative to our demo tool.", provenance="observed"):
    item = Evidence(url, title, excerpt, "other", "manual_import", provenance=provenance)
    return {"evidence": item.to_dict(), "analysis": {"voc": {"customer_vocabulary": ["interactive demo"], "competitor_mentions": []}}}


class ModuleTwoTests(unittest.TestCase):
    def test_source_classification_and_recurrence(self):
        vendor = row("https://www.navattic.com/blog/alternatives")
        editorial = row("https://editorial.example/best-demo-tools", "Best demo tools compared")
        community = row("https://www.reddit.com/r/saas/comments/abc/thread/comment-one")
        repeated = row("https://www.reddit.com/r/saas/comments/abc/thread/comment-two")
        self.assertEqual(review(vendor["evidence"])["kind"], "vendor_claim")
        self.assertEqual(review(editorial["evidence"])["kind"], "editorial_comparison")
        self.assertEqual(review(community["evidence"])["kind"], "community_discussion")
        self.assertNotEqual(review(vendor["evidence"])["kind"], "customer_review_platform")
        self.assertEqual(discussion_key(community["evidence"]["source_url"]), discussion_key(repeated["evidence"]["source_url"]))
        counts = recurrence_by_distinct_source([community, repeated, vendor])
        self.assertEqual(counts[community["evidence"]["id"]], 2)

    def test_search_intent_and_score_missing_evidence(self):
        self.assertEqual(classify_search("interactive demo pricing"), ("transactional", "purchase-ready"))
        self.assertEqual(classify_search("best interactive demo software"), ("commercial", "solution-aware"))
        self.assertEqual(classify_search("how to make a demo"), ("informational", "problem-aware"))
        r = row("https://www.navattic.com/a", "Interactive demo software", "Interactive demo software")
        opportunities = opportunity_rows([r], {r["evidence"]["id"]: review(r["evidence"])})
        self.assertEqual(opportunities[0]["distinct_source_count"], 1)
        self.assertEqual(opportunities[0]["factors"]["corroboration"], 0)
        self.assertTrue(0 <= opportunities[0]["score_proxy"] <= 100)
        self.assertIn("no volume", opportunities[0]["metric_label"])

    def test_technical_seo_and_aeo(self):
        html = '<html><head><title>A</title><title>B</title><meta name="robots" content="noindex"></head><body><h2>Question?</h2><img src="x"><a href="#missing">link</a></body></html>'
        result = audit_html(html, "https://example.org/page", robots_text="Sitemap: https://example.org/sitemap.xml")
        codes = {x["code"] for x in result["findings"]}
        self.assertTrue({"title", "meta_description", "noindex", "broken_local_links", "image_alt"} <= codes)
        self.assertEqual(result["sitemaps_declared"], ["https://example.org/sitemap.xml"])
        self.assertEqual(aeo_readiness(html, "https://example.org/page")["factors"]["question_headings"], 1)
        with self.assertRaises(PermissionError):
            audit_url("https://example.org/page")

    def test_visibility_metrics_and_provenance(self):
        fixture = json.loads(Path("data/fixtures/module_02_ai_visibility_synthetic.json").read_text(encoding="utf-8"))
        observations = [normalize_observation(r) for r in fixture]
        result = metrics(observations, expected_queries=[r["question"] for r in fixture])
        self.assertEqual(result["sample_size"], 2)
        self.assertEqual(result["brand_mention_rate"], .5)
        self.assertEqual(result["recommendation_rate"], .5)
        self.assertEqual(result["competitor_share_of_mentions"], .5)
        self.assertEqual(result["citation_frequency"], .5)
        self.assertEqual(result["query_coverage"], 1)
        self.assertIsNone(metrics([])["brand_mention_rate"])
        bad = {**fixture[0], "provenance": "observed"}
        with self.assertRaises(ValueError):
            normalize_observation(bad)

    def test_exact_vs_topic_coverage_and_duplicate_questions(self):
        observation = normalize_observation({"question":"What tools can reduce repetitive live product demos?",
            "platform":"manual evaluation","model":"test model","observed_at":"2026-12-22T00:00:00+00:00",
            "method":"manual_observation","provenance":"observed","brand_mentions":[],"competitor_mentions":[],
            "recommendations":[],"citation_urls":[],"use_case":"sales efficiency"})
        result = metrics([observation], expected_queries=["How can teams create product demos?"], expected_topics=["demo creation"])
        self.assertEqual(result["query_coverage"],0)
        self.assertEqual(result["topic_coverage"],1)
        self.assertEqual(query_theme(observation["question"]),"demo creation")
        first = row("https://example.org/one", "Interactive demo software", "interactive demo software pricing")
        second = row("https://example.org/two", "Interactive demo software", "interactive demo software guide")
        reviews = {r["evidence"]["id"]:review(r["evidence"]) for r in (first,second)}
        opportunities = opportunity_rows([first,second], reviews)
        self.assertEqual(len(opportunities),1)
        self.assertEqual(len(opportunities[0]["intent_variants"]),2)
        self.assertEqual(opportunities[0]["evidence_count"],2)

    def test_content_brief_provenance_and_no_invented_gap(self):
        r = row("https://www.reddit.com/r/saas/comments/abc/thread", provenance="observed")
        op = opportunity_rows([r], {r["evidence"]["id"]: review(r["evidence"])})[0]
        synthetic = normalize_observation(json.loads(Path("data/fixtures/module_02_ai_visibility_synthetic.json").read_text(encoding="utf-8"))[0])
        ranked = content_opportunities([op], [synthetic])[0]
        self.assertEqual(ranked["observation_sample_size"], 0)
        self.assertEqual(ranked["content_factors"]["visibility_gap"], 0)
        result = brief(ranked)
        self.assertEqual(result["evidence_ids"], [r["evidence"]["id"]])
        self.assertEqual(result["source_urls"], [r["evidence"]["source_url"]])
        self.assertEqual(result["status"], "draft_human_review")

    def test_pipeline_replay_preserves_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            db = str(Path(temp) / "evidence.sqlite")
            store = LocalStore(db)
            item = Evidence("https://www.reddit.com/r/saas/comments/abc/thread", "How to create interactive demos?", "How to create interactive demos for SaaS teams?", "reddit", "manual_import")
            store.upsert_evidence(item)
            store.close()
            before = sqlite3.connect(db).execute("SELECT payload FROM evidence").fetchone()[0]
            kwargs = {"observations": ["data/fixtures/module_02_ai_visibility_synthetic.json"], "html_files": ["data/fixtures/module_02_seo_synthetic.html"]}
            first = run(db, **kwargs)
            second = run(db, **kwargs)
            self.assertEqual(first["search_opportunities"], second["search_opportunities"])
            self.assertEqual(second["ai_observations"]["synthetic"], 2)
            connection = sqlite3.connect(db)
            self.assertEqual(connection.execute("SELECT payload FROM evidence").fetchone()[0], before)
            self.assertEqual(connection.execute("SELECT count(*) FROM m2_content_brief").fetchone()[0], 1)
            connection.close()


if __name__ == "__main__":
    unittest.main()
