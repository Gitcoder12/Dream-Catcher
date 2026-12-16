"""Fixture-based tests for Dream-Catcher's public-data refresh pipeline."""

from __future__ import annotations

import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import scripts.refresh as refresh


class RefreshParserTests(unittest.TestCase):
    def test_rss_item_keeps_source_link_and_cleans_html(self):
        payload = b"""<?xml version="1.0"?>
        <rss><channel><item>
          <title>New <b>research</b> result</title>
          <link>https://example.com/research</link>
          <pubDate>Tue, 15 Dec 2026 10:00:00 GMT</pubDate>
          <description><![CDATA[<p>Useful <b>summary</b>.</p><script>bad()</script>]]></description>
        </item></channel></rss>"""

        items = refresh.parse_feed(payload, "https://example.com/feed.xml")

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "New research result")
        self.assertEqual(items[0]["link"], "https://example.com/research")
        self.assertEqual(items[0]["published"], "2026-12-15")
        self.assertEqual(items[0]["summary"], "Useful summary.")

    def test_atom_feed_resolves_relative_links(self):
        payload = b"""<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>Research update</title>
            <link rel="alternate" href="/blog/update"/>
            <updated>2026-12-15T08:30:00Z</updated>
            <summary>Atom summary</summary>
          </entry>
        </feed>"""

        items = refresh.parse_feed(payload, "https://example.com/feed.xml")

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["link"], "https://example.com/blog/update")
        self.assertEqual(items[0]["published"], "2026-12-15")

    def test_non_http_feed_links_are_excluded(self):
        payload = b"""<rss><channel><item>
          <title>Unsafe result</title><link>javascript:alert(1)</link>
          <pubDate>Tue, 15 Dec 2026 10:00:00 GMT</pubDate>
        </item></channel></rss>"""

        self.assertEqual(refresh.parse_feed(payload, "https://example.com/feed.xml"), [])

    def test_invalid_xml_raises_instead_of_becoming_an_empty_success(self):
        with self.assertRaises(Exception):
            refresh.parse_feed(b"<rss><item>", "https://example.com/feed.xml")

    def test_item_date_accepts_rfc822_and_iso8601(self):
        self.assertEqual(refresh.item_date("Tue, 15 Dec 2026 10:00:00 GMT"), "2026-12-15")
        self.assertEqual(refresh.item_date("2026-12-15T10:00:00Z"), "2026-12-15")
        self.assertEqual(refresh.item_date("not a date"), "")

    @patch("scripts.refresh.urllib.request.urlopen")
    def test_fetch_bytes_rejects_oversized_truncated_response(self, urlopen):
        response = Mock()
        response.read.return_value = b"x" * (refresh.MAX_RESPONSE_BYTES + 1)
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        urlopen.return_value = response

        with self.assertRaisesRegex(ValueError, "safety limit"):
            refresh.fetch_bytes("https://example.com/feed.xml")

    @patch("scripts.refresh.urllib.request.urlopen")
    def test_fetch_bytes_returns_small_complete_response(self, urlopen):
        response = Mock()
        response.read.return_value = b"<rss/>"
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        urlopen.return_value = response

        self.assertEqual(refresh.fetch_bytes("https://example.com/feed.xml"), b"<rss/>")


class RefreshPersistenceTests(unittest.TestCase):
    def test_failed_feed_preserves_last_known_good_updates(self):
        with tempfile.TemporaryDirectory() as temporary:
            data_dir = Path(temporary)
            updates_path = data_dir / "updates.csv"
            feeds_path = data_dir / "feeds.csv"

            with updates_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=refresh.UPDATE_FIELDS)
                writer.writeheader()
                writer.writerow({
                    "update_id": "existing-1",
                    "company_id": "openai",
                    "published_date": "2026-12-01",
                    "checked_date": "2026-12-01",
                    "update_title": "Previously saved update",
                    "summary": "Keep this row",
                    "source_url": "https://openai.com/news/old",
                    "source_type": "official_company_blog",
                    "evidence_status": "source_page_verified",
                })

            with feeds_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=[
                        "company_id", "company_name", "feed_url",
                        "feed_type", "enabled", "source_scope", "notes",
                    ],
                )
                writer.writeheader()
                writer.writerow({
                    "company_id": "openai",
                    "company_name": "OpenAI",
                    "feed_url": "https://openai.com/news/rss.xml",
                    "feed_type": "rss",
                    "enabled": "true",
                    "source_scope": "official_company_feed",
                    "notes": "test fixture",
                })

            with patch.object(refresh, "DATA", data_dir), patch.object(
                refresh, "fetch_bytes", side_effect=OSError("upstream unavailable")
            ):
                checked, added, status = refresh.refresh_feeds()

            self.assertEqual(checked, 1)
            self.assertEqual(added, 0)
            self.assertEqual(status[0]["status"], "failed_using_last_saved_data")
            preserved = refresh.read_csv(updates_path)
            self.assertEqual(len(preserved), 1)
            self.assertEqual(preserved[0]["update_id"], "existing-1")

    def test_duplicate_source_url_is_not_imported_twice(self):
        with tempfile.TemporaryDirectory() as temporary:
            data_dir = Path(temporary)
            updates_path = data_dir / "updates.csv"
            feeds_path = data_dir / "feeds.csv"
            with updates_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=refresh.UPDATE_FIELDS)
                writer.writeheader()
                writer.writerow({
                    "update_id": "existing-1",
                    "company_id": "openai",
                    "published_date": "2026-12-15",
                    "checked_date": "2026-12-15",
                    "update_title": "Existing update",
                    "summary": "",
                    "source_url": "https://example.com/duplicate",
                    "source_type": "official_rss_feed",
                    "evidence_status": "feed_imported_needs_review",
                })
            with feeds_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=[
                        "company_id", "company_name", "feed_url",
                        "feed_type", "enabled", "source_scope", "notes",
                    ],
                )
                writer.writeheader()
                writer.writerow({
                    "company_id": "openai",
                    "company_name": "OpenAI",
                    "feed_url": "https://example.com/feed.xml",
                    "feed_type": "rss",
                    "enabled": "true",
                })

            feed = b"""<rss><channel><item>
              <title>Duplicate</title><link>https://example.com/duplicate</link>
              <pubDate>Tue, 15 Dec 2026 10:00:00 GMT</pubDate>
            </item></channel></rss>"""
            with patch.object(refresh, "DATA", data_dir), patch.object(
                refresh, "fetch_bytes", return_value=feed
            ):
                checked, added, status = refresh.refresh_feeds()

            self.assertEqual(checked, 1)
            self.assertEqual(added, 0)
            self.assertEqual(status[0]["status"], "ok")
            self.assertEqual(len(refresh.read_csv(updates_path)), 1)


if __name__ == "__main__":
    unittest.main()
