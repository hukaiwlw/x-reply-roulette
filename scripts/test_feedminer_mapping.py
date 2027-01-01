#!/usr/bin/env python3
"""Offline checks for FeedMiner tweet mapping and cookie-free actor input."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from scripts.fetch_and_enrich import (
    build_feedminer_list_input,
    map_feedminer_tweet,
    parse_apify_dataset,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "feedminer_tweets.json"


class FeedminerMappingTest(unittest.TestCase):
    def test_list_input_has_no_sessions_or_cookies(self) -> None:
        payload = build_feedminer_list_input("2016337295809642993", 15)
        self.assertEqual(payload["startUrls"], ["https://x.com/i/lists/2016337295809642993"])
        self.assertEqual(payload["maxItems"], 15)
        self.assertEqual(payload["sort"], "Latest")
        self.assertFalse(payload["includeReplies"])
        self.assertNotIn("sessions", payload)
        self.assertNotIn("authToken", payload)
        self.assertNotIn("ct0", payload)

    def test_maps_fixture_and_skips_retweets_replies(self) -> None:
        rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
        mapped = [map_feedminer_tweet(row, ["AI工具"]) for row in rows]
        kept = [item for item in mapped if item]
        self.assertEqual(len(kept), 1)
        item = kept[0]
        self.assertEqual(item["source"], "x")
        self.assertEqual(item["author"], "@joguray")
        self.assertEqual(item["url"], "https://x.com/joguray/status/1519480761749016577")
        self.assertIn("followers=1280", item["excerpt"])
        self.assertTrue(item["published_at"].endswith("Z"))
        self.assertEqual(item["default_tags"], ["AI工具"])

    def test_parse_apify_error_object(self) -> None:
        with self.assertRaises(RuntimeError):
            parse_apify_dataset(b'{"error":"This Actor needs a paid Apify plan"}')


if __name__ == "__main__":
    unittest.main()
