#!/usr/bin/env python3
"""Manually add a high-potential post (e.g. an X post URL) into feed.json with AI enrichment."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from scripts.fetch_and_enrich import (  # noqa: E402
    ENV_PATH,
    OUTPUT_PATH,
    call_llm_enrich,
    env_int,
    heuristic_enrich,
    iso_z,
    load_env,
    make_id,
    retain_and_cap,
    write_feed_atomic,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Manually add a post URL into public/data/feed.json")
    parser.add_argument("url", help="Post URL (e.g. https://x.com/user/status/123456)")
    parser.add_argument("--title", "-t", required=True, help="Post title or excerpt (first 80-160 chars)")
    parser.add_argument("--author", "-a", default="", help="Author handle (e.g. @karpathy)")
    parser.add_argument("--source", "-s", default="x", help="Source label: x, hn, github, hf, arxiv, rss (default: x)")
    parser.add_argument("--score", type=int, default=90, help="Optional override score (1-100)")
    args = parser.parse_args()

    load_env(ENV_PATH)
    llm_base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").strip()
    llm_api_key = (os.environ.get("LLM_API_KEY") or os.environ.get("cloudflare_key") or "").strip()
    llm_model = os.environ.get("LLM_MODEL", "gpt-4o-mini").strip()
    llm_timeout = env_int("LLM_TIMEOUT", 30)

    raw = {
        "id": make_id(args.url, args.title),
        "source": args.source.strip().lower(),
        "author": args.author.strip() or ("@x_post" if args.source == "x" else args.source),
        "title": args.title.strip(),
        "excerpt": args.title.strip(),
        "url": args.url.strip(),
        "published_at": iso_z(datetime.now(timezone.utc)),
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
        retention_days=env_int("RETENTION_DAYS", 7),
        max_per_day=env_int("MAX_ITEMS_PER_DAY", 30),
    )
    write_feed_atomic(final_items, OUTPUT_PATH)
    print(json.dumps(enriched, ensure_ascii=False, indent=2))
    print(f"[DONE] Added to {OUTPUT_PATH} (total: {len(final_items)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
