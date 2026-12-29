#!/usr/bin/env python3
"""Manually add a high-potential post (e.g. an X URL) into feed.json using cookie-free public APIs."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from scripts.fetch_and_enrich import (  # noqa: E402
    ENV_PATH,
    OUTPUT_PATH,
    call_llm_enrich,
    env_int,
    fetch_url_bytes,
    heuristic_enrich,
    iso_z,
    load_env,
    make_id,
    parse_datetime,
    retain_and_cap,
    strip_html,
    write_feed_atomic,
)

X_STATUS_RE = re.compile(r"https?://(?:www\.)?(?:x|twitter)\.com/([^/]+)/status/(\d+)", re.IGNORECASE)


def fetch_x_public(url: str, timeout: int = 15) -> dict[str, Any]:
    """Fetch a single X post via cookie-free public endpoints (FxTwitter -> X official oEmbed)."""
    m = X_STATUS_RE.search(url)
    if not m:
        raise ValueError("URL is not a valid X/Twitter status link")
    handle, status_id = m.group(1), m.group(2)
    canonical_url = f"https://x.com/{handle}/status/{status_id}"

    # 1. Try api.fxtwitter.com (no login, no cookie, returns full tweet text & metadata)
    try:
        fx_url = f"https://api.fxtwitter.com/{handle}/status/{status_id}"
        data = json.loads(fetch_url_bytes(fx_url, timeout=timeout, retries=1).decode("utf-8"))
        tweet = data.get("tweet") or {}
        text = strip_html(tweet.get("text") or "")
        author_obj = tweet.get("author") or {}
        screen_name = author_obj.get("screen_name") or handle
        author = f"@{screen_name}"
        pub_raw = tweet.get("created_at")
        published_at = iso_z(parse_datetime(pub_raw)) if pub_raw else iso_z(datetime.now(timezone.utc))
        if text:
            return {
                "url": canonical_url,
                "author": author,
                "title": text[:160],
                "excerpt": text[:400],
                "published_at": published_at,
                "via": "fxtwitter",
            }
    except Exception as exc:  # noqa: BLE001
        print(f"[INFO] FxTwitter lookup failed, falling back to X oEmbed: {exc}", file=sys.stderr)

    # 2. Fallback to X official public oEmbed (zero login, zero cookie)
    oembed_url = "https://publish.twitter.com/oembed?omit_script=1&url=" + urllib.parse.quote(canonical_url, safe="")
    data = json.loads(fetch_url_bytes(oembed_url, timeout=timeout, retries=1).decode("utf-8"))
    html_block = data.get("html") or ""
    p_match = re.search(r"<p[^>]*>(.*?)</p>", html_block, flags=re.IGNORECASE | re.DOTALL)
    text = strip_html(p_match.group(1) if p_match else html_block)
    author_name = strip_html(data.get("author_name") or f"@{handle}")
    return {
        "url": canonical_url,
        "author": f"@{handle}" if handle != "i" else author_name,
        "title": (text or f"X post by @{handle}")[:160],
        "excerpt": text[:400],
        "published_at": iso_z(datetime.now(timezone.utc)),
        "via": "oembed",
    }


def load_cloudflare_key_from_bashrc() -> None:
    if os.environ.get("LLM_API_KEY") or os.environ.get("cloudflare_key"):
        return
    bashrc = Path.home() / ".bashrc"
    if not bashrc.exists():
        return
    for line in bashrc.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"^(?:export\s+)?cloudflare_key=(.+)$", line.strip())
        if m:
            os.environ["cloudflare_key"] = m.group(1).strip().strip('"').strip("'")
            break


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Add a single post URL (auto-fetches X posts via cookie-free FxTwitter/oEmbed) into feed.json"
    )
    parser.add_argument("url", help="Post URL (e.g. https://x.com/user/status/123456)")
    parser.add_argument("--title", "-t", default="", help="Optional title/excerpt override (auto-fetched for X links)")
    parser.add_argument("--author", "-a", default="", help="Optional author override")
    parser.add_argument("--source", "-s", default="x", help="Source label: x, hn, github, hf, arxiv, rss (default: x)")
    parser.add_argument("--score", type=int, default=0, help="Optional score override (1-100); 0 uses LLM score")
    parser.add_argument("--push", action="store_true", help="Automatically git commit and push feed.json to GitHub")
    args = parser.parse_args()

    load_env(ENV_PATH)
    load_cloudflare_key_from_bashrc()

    url = args.url.strip()
    source = args.source.strip().lower()
    author = args.author.strip()
    title = args.title.strip()
    excerpt = title
    published_at = iso_z(datetime.now(timezone.utc))

    if X_STATUS_RE.search(url) and not title:
        fetched = fetch_x_public(url, timeout=env_int("REQUEST_TIMEOUT", 15))
        url = fetched["url"]
        author = author or fetched["author"]
        title = fetched["title"]
        excerpt = fetched["excerpt"]
        published_at = fetched["published_at"]
        source = "x"
        print(f"[OK] Fetched X post via {fetched['via']} (no cookie): {author}")

    if not title:
        print("[ERROR] --title is required for non-X URLs (or when auto-fetch fails).", file=sys.stderr)
        return 1

    llm_base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").strip()
    llm_api_key = (os.environ.get("LLM_API_KEY") or os.environ.get("cloudflare_key") or "").strip()
    llm_model = os.environ.get("LLM_MODEL", "gpt-4o-mini").strip()
    llm_timeout = env_int("LLM_TIMEOUT", 30)

    raw = {
        "id": make_id(url, title),
        "source": source,
        "author": author or ("@x_post" if source == "x" else source),
        "title": title,
        "excerpt": excerpt,
        "url": url,
        "published_at": published_at,
        "default_tags": ["AI工具"],
    }

    if llm_api_key:
        try:
            enriched = call_llm_enrich(raw, llm_base_url, llm_api_key, llm_model, timeout=llm_timeout)
        except Exception as exc:  # noqa: BLE001
            print(f"[WARN] LLM fallback: {exc}", file=sys.stderr)
            enriched = heuristic_enrich(raw)
    else:
        enriched = heuristic_enrich(raw)

    if args.score:
        enriched["score"] = max(1, min(100, args.score))

    existing_items = []
    if OUTPUT_PATH.exists():
        try:
            existing_items = json.loads(OUTPUT_PATH.read_text(encoding="utf-8")).get("items", [])
        except Exception:  # noqa: BLE001
            existing_items = []

    existing_items.append(enriched)
    final_items = retain_and_cap(
        existing_items,
        retention_hours=env_int("RETENTION_HOURS", 10),
        max_per_day=env_int("MAX_ITEMS_PER_DAY", 120),
    )
    write_feed_atomic(final_items, OUTPUT_PATH)
    print(json.dumps(enriched, ensure_ascii=False, indent=2))
    print(f"[DONE] Added to {OUTPUT_PATH} (total: {len(final_items)})")

    if args.push:
        subprocess.run(["git", "-C", str(ROOT_DIR), "add", "public/data/feed.json"], check=True)
        diff = subprocess.run(["git", "-C", str(ROOT_DIR), "diff", "--cached", "--quiet"])
        if diff.returncode != 0:
            subprocess.run(
                ["git", "-C", str(ROOT_DIR), "commit", "-m", f"chore: add post {enriched['id']}"],
                check=True,
            )
            subprocess.run(["git", "-C", str(ROOT_DIR), "push", "origin", "main"], check=True)
            print("[PUSHED] Updated feed.json pushed to GitHub -> Cloudflare Workers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
