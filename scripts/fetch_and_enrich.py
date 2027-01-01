#!/usr/bin/env python3
"""Fetch RSS/curated AI posts, enrich with an OpenAI-compatible LLM, and output public/data/feed.json."""

from __future__ import annotations

import argparse
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
SEEDS_PATH = ROOT_DIR / "seeds.json"
ENV_PATH = ROOT_DIR / ".env"
OUTPUT_PATH = ROOT_DIR / "public" / "data" / "feed.json"
NEW_MEMBERS_PATH = ROOT_DIR / "public" / "data" / "new_members.json"
HANDLE_RE = re.compile(r"^[A-Za-z0-9_]{1,15}$")
JOIN_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ALLOWED_TAGS = ("AI工具", "科研算力", "独立开发", "开源项目", "行业争议")
USER_AGENT = "X-Reply-Roulette/0.1 (+https://github.com/kaihuCalcium)"
DEFAULT_X_ACTOR = "danek/twitter-scraper"


def load_env(path: Path) -> None:
    """Load key=value pairs from .env into os.environ if not already set."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError:
        return default


def strip_html(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def make_id(url: str, fallback: str = "") -> str:
    basis = (url or fallback).strip()
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()[:12]


def parse_datetime(raw: str | None) -> datetime:
    now = datetime.now(timezone.utc)
    if not raw:
        return now
    raw = raw.strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return now


def iso_z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_url_bytes(url: str, timeout: int = 15, retries: int = 2) -> bytes:
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < retries:
                time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")


def fetch_hn_official(src_cfg: dict[str, Any], max_items: int, timeout: int = 15) -> list[dict[str, Any]]:
    """Fetch top AI-relevant stories from the official Hacker News Firebase API."""
    top_url = src_cfg.get("url") or "https://hacker-news.firebaseio.com/v0/topstories.json"
    ids = json.loads(fetch_url_bytes(top_url, timeout=timeout, retries=1).decode("utf-8"))[:80]
    ai_kws = (
        "ai", "llm", "gpt", "claude", "gemini", "agent", "model", "open source",
        "open-source", "inference", "training", "gpu", "cuda", "rag", "mcp",
        "coding", "dev", "indie", "show hn", "ask hn", "local", "quantiz",
    )
    default_tags = [t for t in src_cfg.get("default_tags", []) if t in ALLOWED_TAGS] or ["AI工具"]
    items: list[dict[str, Any]] = []

    for story_id in ids:
        if len(items) >= max_items:
            break
        try:
            raw_bytes = fetch_url_bytes(
                f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json",
                timeout=min(timeout, 8),
                retries=0,
            )
            story = json.loads(raw_bytes.decode("utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if not story or story.get("type") != "story" or story.get("dead") or story.get("deleted"):
            continue
        title = strip_html(story.get("title") or "")
        if not title:
            continue
        title_lower = title.lower()
        if not any(kw in title_lower for kw in ai_kws):
            continue
        hn_discussion = f"https://news.ycombinator.com/item?id={story_id}"
        url = story.get("url") or hn_discussion
        ts = story.get("time")
        pub_dt = datetime.fromtimestamp(ts, tz=timezone.utc) if isinstance(ts, (int, float)) else datetime.now(timezone.utc)
        items.append(
            {
                "id": make_id(url, title),
                "source": "hn",
                "author": strip_html(story.get("by") or "hn_user")[:48],
                "title": title[:160],
                "excerpt": f"HN score: {story.get('score', 0)}, comments: {story.get('descendants', 0)}. Discussion: {hn_discussion}",
                "url": hn_discussion if not story.get("url") else hn_discussion,
                "published_at": iso_z(pub_dt),
                "default_tags": default_tags,
            }
        )
    return items


def apify_actor_id(actor: str) -> str:
    return actor.strip().replace("/", "~")


def resolve_x_actor(src_cfg: dict[str, Any]) -> str:
    return (
        os.environ.get("APIFY_X_ACTOR", "").strip()
        or str(src_cfg.get("actor") or "").strip()
        or DEFAULT_X_ACTOR
    )


def build_feedminer_list_input(list_id: str, max_items: int) -> dict[str, Any]:
    """Build a cookie-free FeedMiner input for one public X List. Never includes sessions."""
    list_id = str(list_id).strip()
    return {
        "startUrls": [f"https://x.com/i/lists/{list_id}"],
        "maxItems": max(1, int(max_items)),
        "sort": "Latest",
        "includeReplies": False,
    }


def map_feedminer_tweet(tw: dict[str, Any], default_tags: list[str]) -> dict[str, Any] | None:
    """Map one Apify X tweet dataset row (danek / feedminer / scrape.badger) onto raw X item shape."""
    if not isinstance(tw, dict) or tw.get("demo") or tw.get("error") or tw.get("status") == "paid_plan_required":
        return None
    text = strip_html(tw.get("fullText") or tw.get("full_text") or tw.get("text") or "")
    if tw.get("isRetweet") or tw.get("is_retweet") or text.startswith("RT @"):
        return None
    if tw.get("isReply") or tw.get("is_reply") or tw.get("inReplyToId") or tw.get("in_reply_to_status_id"):
        return None
    text_no_links = re.sub(r"https?://\S+", "", text).strip()
    if len(text_no_links) < 12:
        return None

    tw_id = str(tw.get("tweet_id") or tw.get("id") or "").strip()
    author_obj = tw.get("author") if isinstance(tw.get("author"), dict) else {}
    handle = str(
        tw.get("screen_name")
        or author_obj.get("userName")
        or author_obj.get("username")
        or author_obj.get("screen_name")
        or tw.get("username")
        or ""
    ).strip().lstrip("@")
    url = str(tw.get("url") or tw.get("twitterUrl") or "").strip()
    if not url and handle and tw_id:
        url = f"https://x.com/{handle}/status/{tw_id}"
    if not url:
        return None

    author = f"@{handle}" if handle else strip_html(author_obj.get("name") or tw.get("user_name") or "@x_user")
    pub_dt = parse_datetime(tw.get("createdAt") or tw.get("created_at"))
    likes = tw.get("favorites") or tw.get("likeCount") or tw.get("favorite_count") or 0
    replies = tw.get("replies") or tw.get("replyCount") or tw.get("reply_count") or 0
    followers = author_obj.get("followers") or tw.get("user_followers_count") or 0
    stats = f"likes={likes}, replies={replies}, followers={followers}"
    return {
        "id": make_id(url, text),
        "source": "x",
        "author": author[:48],
        "title": text[:160],
        "excerpt": f"{text[:320]} ({stats})",
        "url": url,
        "published_at": iso_z(pub_dt),
        "default_tags": default_tags,
    }


def parse_apify_dataset(raw_bytes: bytes) -> list[Any]:
    payload = json.loads(raw_bytes.decode("utf-8"))
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        err = payload.get("error") or payload.get("message") or payload.get("errorMessage")
        if err:
            raise RuntimeError(str(err)[:180])
        data = payload.get("data")
        if isinstance(data, list):
            return data
    raise RuntimeError("Apify actor returned an unexpected payload")


def fetch_apify_x_lists(src_cfg: dict[str, Any], max_items: int, timeout: int = 90) -> list[dict[str, Any]]:
    """Fetch tweets from public X Lists via Apify feedminer/x-tweet-scraper (no X cookies)."""
    token = os.environ.get("APIFY_TOKEN", "").strip()
    if not token:
        raise RuntimeError("APIFY_TOKEN is not configured")
    list_ids = [str(x).strip() for x in src_cfg.get("list_ids", []) if str(x).strip()]
    if not list_ids:
        return []

    actor = apify_actor_id(resolve_x_actor(src_cfg))
    endpoint = f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items?token={token}"
    per_list = max(10, max_items // len(list_ids))
    default_tags = [t for t in src_cfg.get("default_tags", []) if t in ALLOWED_TAGS] or ["AI工具"]
    items: list[dict[str, Any]] = []
    errors: list[str] = []

    for list_id in list_ids:
        if "danek" in actor:
            payload_obj = {
                "query": f"list:{list_id} -filter:retweets -filter:replies",
                "search_type": "Latest",
                "max_posts": per_list,
            }
        else:
            payload_obj = build_feedminer_list_input(list_id, per_list)
        if "sessions" in payload_obj:
            raise RuntimeError("Refusing to send X session cookies to Apify")
        payload = json.dumps(payload_obj).encode("utf-8")
        req = urllib.request.Request(
            endpoint,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=max(timeout, 120)) as resp:
                raw_items = parse_apify_dataset(resp.read())
        except Exception as exc:  # noqa: BLE001
            errors.append(f"list {list_id}: {exc}")
            continue

        for tw in raw_items:
            mapped = map_feedminer_tweet(tw if isinstance(tw, dict) else {}, default_tags)
            if mapped:
                items.append(mapped)

    if not items:
        detail = "; ".join(errors) if errors else "Apify actor returned 0 usable tweets"
        raise RuntimeError(detail)
    if errors:
        print(f"[WARN] Partial X list fetch: {'; '.join(errors)}", file=sys.stderr)
    return items


def parse_feed_xml(xml_bytes: bytes, source_cfg: dict[str, Any], max_items: int) -> list[dict[str, Any]]:
    """Parse RSS 2.0 or Atom XML into normalized raw item dicts."""
    root = ET.fromstring(xml_bytes)
    items: list[dict[str, Any]] = []
    source_name = source_cfg.get("source", "rss")
    feed_title = source_cfg.get("name", source_name)
    default_tags = [t for t in source_cfg.get("default_tags", []) if t in ALLOWED_TAGS] or ["AI工具"]

    # RSS 2.0 (<rss><channel><item>)
    rss_items = root.findall("./channel/item")
    if rss_items:
        for node in rss_items[:max_items]:
            title = strip_html(node.findtext("title") or "")
            link = (node.findtext("link") or "").strip()
            desc = strip_html(node.findtext("description") or "")
            author = strip_html(
                node.findtext("author")
                or node.findtext("{http://purl.org/dc/elements/1.1/}creator")
                or feed_title
            )
            pub_raw = node.findtext("pubDate") or node.findtext("{http://purl.org/dc/elements/1.1/}date")
            if not title or not link:
                continue
            items.append(
                {
                    "id": make_id(link, title),
                    "source": source_name,
                    "author": author[:48],
                    "title": title[:160],
                    "excerpt": desc[:400],
                    "url": link,
                    "published_at": iso_z(parse_datetime(pub_raw)),
                    "default_tags": default_tags,
                }
            )
        return items

    # Atom (<feed><entry>)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    atom_entries = root.findall("atom:entry", ns) or root.findall("entry")
    for node in atom_entries[:max_items]:
        title_el = node.find("atom:title", ns)
        if title_el is None:
            title_el = node.find("title")
        title = strip_html(title_el.text if title_el is not None and title_el.text else "")

        link = ""
        for link_el in node.findall("atom:link", ns) or node.findall("link"):
            rel = link_el.attrib.get("rel", "alternate")
            href = link_el.attrib.get("href", "").strip()
            if href and (rel == "alternate" or not link):
                link = href

        summary_el = node.find("atom:summary", ns)
        if summary_el is None:
            summary_el = node.find("atom:content", ns)
        if summary_el is None:
            summary_el = node.find("summary") or node.find("content")
        desc = strip_html(summary_el.text if summary_el is not None and summary_el.text else "")

        author_el = node.find("atom:author/atom:name", ns)
        if author_el is None:
            author_el = node.find("author/name")
        author = strip_html(author_el.text if author_el is not None and author_el.text else feed_title)

        pub_el = node.find("atom:published", ns)
        if pub_el is None:
            pub_el = node.find("atom:updated", ns)
        if pub_el is None:
            pub_el = node.find("published") or node.find("updated")
        pub_raw = pub_el.text if pub_el is not None else None

        if not title or not link:
            continue
        items.append(
            {
                "id": make_id(link, title),
                "source": source_name,
                "author": author[:48],
                "title": title[:160],
                "excerpt": desc[:400],
                "url": link,
                "published_at": iso_z(parse_datetime(pub_raw)),
                "default_tags": default_tags,
            }
        )
    return items


def heuristic_enrich(raw: dict[str, Any]) -> dict[str, Any]:
    """Deterministic fallback enricher when no LLM API key is configured or API fails."""
    title = raw["title"]
    excerpt = raw.get("excerpt", "")
    text_blob = f"{title} {excerpt}".lower()
    tags = list(raw.get("default_tags") or [])

    keyword_map = [
        ("AI工具", ("agent", "prompt", "workflow", "tool", "cursor", "claude", "chatgpt", "copilot", "rag")),
        ("科研算力", ("paper", "arxiv", "benchmark", "training", "gpu", "cuda", "quantiz", "inference", "weights")),
        ("独立开发", ("indie", "saas", "shipped", "launch", "show hn", "mrr", "solo", "side project", "micro")),
        ("开源项目", ("open source", "open-source", "github", "repo", "mit license", "apache", "release", "v0.", "v1.")),
        ("行业争议", ("why", "fail", "bubble", "controvers", "copyright", "ban", "layoff", "safety", "hype")),
    ]
    for tag, kws in keyword_map:
        if any(k in text_blob for k in kws) and tag not in tags:
            tags.append(tag)
        if len(tags) >= 2:
            break
    tags = [t for t in tags if t in ALLOWED_TAGS][:2] or ["AI工具"]

    source = raw.get("source", "rss")
    hook_by_source = {
        "x": "可结合自身实测体验，补充一个具体场景下的边界条件或反例。",
        "hn": "可从工程落地成本、延迟或与同类开源方案的对比切入讨论。",
        "github": "可以聊聊 Star 之外的实际接入踩坑、依赖体积或本地跑通体验。",
        "hf": "可从复现门槛、显存占用或真实业务场景适用性角度提问补充。",
        "arxiv": "适合用通俗工程视角总结它解决了什么痛点，以及落地还缺哪一步。",
    }
    reply_hook = hook_by_source.get(source, "可结合实际使用场景，给出一条克制具体的实测观察或替代思路。")

    summary = title if len(title) <= 40 else title[:37].rstrip() + "..."
    score = 78
    if any(k in text_blob for k in ("open", "agent", "benchmark", "shipped", "show hn", "local")):
        score += 7
    if source in ("x", "hn"):
        score += 4

    return {
        "id": raw["id"],
        "source": source,
        "author": raw.get("author") or source.upper(),
        "title": title[:100],
        "url": raw["url"],
        "published_at": raw["published_at"],
        "tags": tags,
        "summary": summary[:40],
        "reply_hook": reply_hook[:50],
        "score": max(1, min(100, score)),
    }


def call_llm_enrich(
    raw: dict[str, Any],
    base_url: str,
    api_key: str,
    model: str,
    timeout: int = 30,
    retries: int = 2,
) -> dict[str, Any]:
    """Call an OpenAI-compatible chat/completions endpoint to tag, summarize, and score an item."""
    endpoint = base_url.rstrip("/") + "/chat/completions"
    prompt = (
        "你是一个面向 AI 工程师、独立开发者与科研人的内容策展编辑。\n"
        "请阅读下面这条帖子，严格输出合法 JSON（不要 Markdown 代码块，不要多余解释），字段如下：\n"
        '1. "tags": 从 ["AI工具", "科研算力", "独立开发", "开源项目", "行业争议"] 中选 1-2 个最贴切的标签数组。\n'
        '2. "summary": 不超过 40 个汉字的一句话中文摘要，客观概括核心信息（包含具体项目名或技术点）。\n'
        '3. "reply_hook": 不超过 50 个汉字的一句话“讨论/纠偏切入提示”。要求具体、有信息增量，指出可补充的实测维度、边界条件、成本/延迟对比或反例（例如“可补充小模型结构化输出在低配环境下的失败率与延迟实测”），严禁写“讨论其影响/分享看法”等空话。\n'
        '4. "score": 1-100 的整数，按“讨论潜力 + 真人可切入度”打分。\n\n'
        f"来源: {raw.get('source')}\n"
        f"作者: {raw.get('author')}\n"
        f"标题: {raw.get('title')}\n"
        f"摘要/节选: {raw.get('excerpt', '')[:300]}\n"
    )
    payload = json.dumps(
        {
            "model": model,
            "temperature": 0.3,
            "messages": [
                {"role": "system", "content": "You output strict JSON only."},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode("utf-8")

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                endpoint,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                    "User-Agent": USER_AGENT,
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            content = body["choices"][0]["message"]["content"].strip()
            content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.IGNORECASE | re.DOTALL).strip()
            parsed = json.loads(content)

            tags = [t for t in parsed.get("tags", []) if t in ALLOWED_TAGS][:2]
            if not tags:
                tags = [t for t in raw.get("default_tags", []) if t in ALLOWED_TAGS][:2] or ["AI工具"]
            summary = str(parsed.get("summary") or raw["title"]).strip()[:40]
            reply_hook = str(parsed.get("reply_hook") or "").strip()[:50]
            if not reply_hook:
                raise ValueError("Empty reply_hook from LLM")
            score = int(parsed.get("score", 75))
            score = max(1, min(100, score))

            return {
                "id": raw["id"],
                "source": raw.get("source", "rss"),
                "author": raw.get("author") or "unknown",
                "title": raw["title"][:100],
                "url": raw["url"],
                "published_at": raw["published_at"],
                "tags": tags,
                "summary": summary,
                "reply_hook": reply_hook,
                "score": score,
            }
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"LLM enrichment failed: {last_err}")


def build_mock_items(seeds: dict[str, Any]) -> list[dict[str, Any]]:
    """Build deterministic mock dataset for offline end-to-end verification."""
    now = datetime.now(timezone.utc)
    items: list[dict[str, Any]] = []

    for idx, x_item in enumerate(seeds.get("x_curated_posts", [])):
        item = dict(x_item)
        item["published_at"] = iso_z(now - timedelta(hours=idx * 3 + 1))
        items.append(item)

    mock_samples = [
        {
            "id": "hn-mock-001",
            "source": "hn",
            "author": "pg_reader",
            "title": "Show HN: Zero-dependency SQLite vector search in 400 lines of C",
            "url": "https://news.ycombinator.com/",
            "hours_ago": 2,
            "tags": ["开源项目", "独立开发"],
            "summary": "400 行 C 语言实现的零依赖 SQLite 向量检索扩展，适合单机小项目。",
            "reply_hook": "可对比 pgvector 或纯内存余弦检索在 10 万条以内数据量的真实耗时。",
            "score": 90,
        },
        {
            "id": "gh-mock-002",
            "source": "github",
            "author": "simonw/llm",
            "title": "llm-cli v0.20: Structured JSON schemas & local OpenAI-compatible plugin support",
            "url": "https://github.com/simonw/llm",
            "hours_ago": 4,
            "tags": ["AI工具", "开源项目"],
            "summary": "开源命令行工具 llm 更新，增强结构化 JSON 输出与本地兼容接口插件。",
            "reply_hook": "适合分享你在 crontab 批处理脚本中用它做数据清洗的稳定性体验。",
            "score": 86,
        },
        {
            "id": "hf-mock-003",
            "source": "hf",
            "author": "HuggingFace Daily",
            "title": "Test-Time Compute Scaling vs. Larger Pretrained Backbones on Reasoning Benchmarks",
            "url": "https://huggingface.co/papers",
            "hours_ago": 6,
            "tags": ["科研算力"],
            "summary": "对比推理阶段算力扩展与单纯增大预训练参数量在推理基准上的性价比。",
            "reply_hook": "可从实际 API 账单和端到端延迟角度，聊聊推理时延对产品留存的影响。",
            "score": 88,
        },
        {
            "id": "arxiv-mock-004",
            "source": "arxiv",
            "author": "cs.CL Authors",
            "title": "Mitigating Context Rot in Long-Horizon Tool-Use Agents via Periodic State Compaction",
            "url": "https://arxiv.org/list/cs.CL/recent",
            "hours_ago": 9,
            "tags": ["科研算力", "AI工具"],
            "summary": "研究长周期工具调用 Agent 中的上下文腐化问题，并提出周期性状态压缩法。",
            "reply_hook": "可结合多轮 Coding Agent 实战经验，补充状态压缩后丢失细节的补救技巧。",
            "score": 85,
        },
        {
            "id": "hn-mock-005",
            "source": "hn",
            "author": "indie_ops",
            "title": "Ask HN: Why are so many AI startups burning VC money on features a cron job can do?",
            "url": "https://news.ycombinator.com/ask",
            "hours_ago": 11,
            "tags": ["行业争议", "独立开发"],
            "summary": "HN 热议：为什么很多 AI 创业项目把简单定时脚本就能搞定的事搞得极其臃肿。",
            "reply_hook": "非常契合极简架构话题，可分享静态前端+定时脚本零数据库跑通 MVP 的实践。",
            "score": 93,
        },
        {
            "id": "gh-mock-006",
            "source": "github",
            "author": "open-webui",
            "title": "Lightweight local prompt evaluation harness without heavy Python ML frameworks",
            "url": "https://github.com/trending",
            "hours_ago": 15,
            "tags": ["开源项目", "AI工具"],
            "summary": "不依赖重型 ML 框架的轻量级本地 Prompt 评测脚手架，开箱即用。",
            "reply_hook": "可补充在低配 VPS 上只用标准库跑回归测试的实践经验与局限性。",
            "score": 82,
        },
    ]

    for sample in mock_samples:
        hours_ago = sample.pop("hours_ago")
        sample["published_at"] = iso_z(now - timedelta(hours=hours_ago))
        items.append(sample)

    return items


def retain_and_cap(items: list[dict[str, Any]], retention_hours: int, max_per_day: int) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=retention_hours)

    dedup_by_url: dict[str, dict[str, Any]] = {}
    for item in items:
        dt = parse_datetime(item.get("published_at"))
        if dt < cutoff:
            continue
        key = (item.get("url") or item.get("id") or "").strip().lower()
        if not key:
            continue
        existing = dedup_by_url.get(key)
        if existing is None or item.get("score", 0) > existing.get("score", 0):
            dedup_by_url[key] = item

    by_day: dict[str, list[dict[str, Any]]] = {}
    for item in dedup_by_url.values():
        day_key = parse_datetime(item.get("published_at")).strftime("%Y-%m-%d")
        by_day.setdefault(day_key, []).append(item)

    result: list[dict[str, Any]] = []
    for day_key in sorted(by_day.keys(), reverse=True):
        day_items = sorted(
            by_day[day_key],
            key=lambda x: (x.get("score", 0), x.get("published_at", "")),
            reverse=True,
        )[:max_per_day]
        result.extend(day_items)

    result.sort(key=lambda x: (x.get("score", 0), x.get("published_at", "")), reverse=True)

    # Zero-wipe guard: if X source returned 0 fresh items within retention_hours,
    # keep up to 15 most recent existing X items so the X tab never goes empty.
    if not any(it.get("source") == "x" for it in result):
        fallback_x: dict[str, dict[str, Any]] = {}
        for it in items:
            if it.get("source") == "x":
                k = (it.get("url") or it.get("id") or "").strip().lower()
                if k and k not in fallback_x:
                    fallback_x[k] = it
        kept_x = sorted(
            fallback_x.values(),
            key=lambda x: (x.get("published_at", ""), x.get("score", 0)),
            reverse=True,
        )[:15]
        if kept_x:
            result.extend(kept_x)
            result.sort(key=lambda x: (x.get("score", 0), x.get("published_at", "")), reverse=True)

    return result


def normalize_new_members(raw_members: Any) -> list[dict[str, str]]:
    """Sanitize the manually maintained display-only new_members list from seeds.json."""
    if not isinstance(raw_members, list):
        return []

    members: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in raw_members:
        if not isinstance(raw, dict):
            continue
        handle = str(raw.get("handle") or "").strip().lstrip("@")
        if not HANDLE_RE.match(handle):
            continue
        key = handle.lower()
        if key in seen:
            continue
        joined_at = str(raw.get("joined_at") or raw.get("date") or "").strip()
        if not JOIN_DATE_RE.match(joined_at):
            continue
        try:
            datetime.strptime(joined_at, "%Y-%m-%d")
        except ValueError:
            continue
        seen.add(key)
        name = str(raw.get("name") or handle).strip()[:48] or handle
        entry: dict[str, str] = {
            "handle": handle,
            "name": name,
            "joined_at": joined_at,
        }
        note = str(raw.get("note") or "").strip()
        recommended_by = str(raw.get("recommended_by") or raw.get("recommendedBy") or "").strip()
        if note:
            entry["note"] = note[:80]
        if recommended_by:
            entry["recommended_by"] = recommended_by.lstrip("@")[:48]
        members.append(entry)

    members.sort(key=lambda item: (item["joined_at"], item["handle"].lower()), reverse=True)
    return members


def load_new_members_from_seeds(seeds: dict[str, Any] | None = None) -> list[dict[str, str]]:
    if seeds is None:
        if not SEEDS_PATH.exists():
            return []
        try:
            seeds = json.loads(SEEDS_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return []
    if not isinstance(seeds, dict):
        return []
    return normalize_new_members(seeds.get("new_members"))


def write_json_atomic(payload: Any, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(output_path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, output_path)


def write_new_members_atomic(
    members: list[dict[str, str]] | None = None,
    output_path: Path = NEW_MEMBERS_PATH,
) -> list[dict[str, str]]:
    """Write the display-only newest-members JSON consumed by the static page."""
    if members is None:
        members = load_new_members_from_seeds()
    payload = {
        "updated_at": iso_z(datetime.now(timezone.utc)),
        "members": members,
    }
    write_json_atomic(payload, output_path)
    return members


def load_feed_json(path: Path = OUTPUT_PATH) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return data if isinstance(data, dict) else {}


def load_x_fetch_status(path: Path = OUTPUT_PATH) -> dict[str, Any]:
    data = load_feed_json(path)
    status = {
        "x_last_success_at": data.get("x_last_success_at"),
        "x_last_fetch_failed": bool(data.get("x_last_fetch_failed")),
        "x_last_error": str(data.get("x_last_error") or ""),
    }
    if not status["x_last_success_at"]:
        newest = ""
        for item in data.get("items", []):
            if isinstance(item, dict) and item.get("source") == "x":
                published = str(item.get("published_at") or "")
                if published > newest:
                    newest = published
        if newest:
            status["x_last_success_at"] = newest
    return status


def write_feed_atomic(
    items: list[dict[str, Any]],
    output_path: Path,
    new_members: list[dict[str, str]] | None = None,
    x_status: dict[str, Any] | None = None,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if new_members is None:
        new_members = load_new_members_from_seeds()
    if x_status is None:
        x_status = load_x_fetch_status(output_path)
    payload = {
        "updated_at": iso_z(datetime.now(timezone.utc)),
        "total": len(items),
        "items": items,
        "new_members": new_members,
        "x_last_success_at": x_status.get("x_last_success_at"),
        "x_last_fetch_failed": bool(x_status.get("x_last_fetch_failed")),
        "x_last_error": str(x_status.get("x_last_error") or ""),
    }
    write_json_atomic(payload, output_path)
    write_new_members_atomic(new_members)


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch and enrich AI posts into public/data/feed.json")
    parser.add_argument("--mock", action="store_true", help="Run offline using mock + curated seed items")
    parser.add_argument("--refresh", action="store_true", help="Ignore existing feed.json cache and re-enrich fetched items")
    parser.add_argument(
        "--sync-members",
        action="store_true",
        help="Only copy seeds.json new_members into public/data/new_members.json (no fetch)",
    )
    args = parser.parse_args()

    load_env(ENV_PATH)
    if not SEEDS_PATH.exists():
        print(f"[ERROR] Missing seeds file: {SEEDS_PATH}", file=sys.stderr)
        return 1

    seeds = json.loads(SEEDS_PATH.read_text(encoding="utf-8"))
    new_members = load_new_members_from_seeds(seeds)
    write_new_members_atomic(new_members)
    if args.sync_members:
        print(f"[MEMBERS] Wrote {len(new_members)} display-only members to {NEW_MEMBERS_PATH}")
        return 0
    retention_hours = env_int("RETENTION_HOURS", env_int("RETENTION_DAYS", 7) * 24)
    max_per_day = env_int("MAX_ITEMS_PER_DAY", 120)

    if args.mock:
        mock_items = build_mock_items(seeds)
        final_items = retain_and_cap(mock_items, retention_hours, max_per_day)
        write_feed_atomic(final_items, OUTPUT_PATH, new_members=new_members)
        print(f"[MOCK] Wrote {len(final_items)} items to {OUTPUT_PATH}")
        return 0

    lookback_hours = env_int("LOOKBACK_HOURS", retention_hours)
    max_per_source = env_int("MAX_ITEMS_PER_SOURCE", 10)
    req_timeout = env_int("REQUEST_TIMEOUT", 15)
    llm_base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").strip()
    llm_api_key = (os.environ.get("LLM_API_KEY") or os.environ.get("cloudflare_key") or "").strip()
    llm_model = os.environ.get("LLM_MODEL", "gpt-4o-mini").strip()
    llm_timeout = env_int("LLM_TIMEOUT", 30)

    existing_by_url: dict[str, dict[str, Any]] = {}
    old_data = load_feed_json(OUTPUT_PATH) if OUTPUT_PATH.exists() and not args.refresh else {}
    x_status = load_x_fetch_status(OUTPUT_PATH)
    if old_data:
        try:
            for old_item in old_data.get("items", []):
                url_key = (old_item.get("url") or "").strip().lower()
                if url_key:
                    existing_by_url[url_key] = old_item
        except Exception as exc:  # noqa: BLE001
            print(f"[WARN] Could not parse existing feed.json: {exc}", file=sys.stderr)

    cutoff_new = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    raw_candidates: list[dict[str, Any]] = []
    x_attempted = False
    x_success = False
    x_error = ""

    for src in seeds.get("rss_sources", []):
        src_type = src.get("type", "rss")
        src_url = src.get("url", "").strip()
        if src_type != "apify_x_list" and not src_url:
            continue
        src_limit = int(src.get("max_items") or max_per_source)
        try:
            if src_type == "hn_api":
                parsed = fetch_hn_official(src, max_items=src_limit, timeout=req_timeout)
            elif src_type == "apify_x_list":
                x_attempted = True
                parsed = fetch_apify_x_lists(src, max_items=src_limit, timeout=max(req_timeout, 120))
            else:
                if "127.0.0.1:1200" in src_url:
                    time.sleep(3)
                xml_bytes = fetch_url_bytes(src_url, timeout=req_timeout, retries=2)
                parsed = parse_feed_xml(xml_bytes, src, max_items=src_limit)
            recent = [it for it in parsed if parse_datetime(it["published_at"]) >= cutoff_new]
            raw_candidates.extend(recent)
            if src_type == "apify_x_list":
                x_success = True
            print(f"[OK] {src.get('name', src_url)}: {len(recent)} recent items")
        except Exception as exc:  # noqa: BLE001
            if src_type == "apify_x_list":
                x_attempted = True
                x_error = str(exc)[:180]
                print(f"[ERROR] X fetch failed ({src.get('name', src_url)}): {exc}", file=sys.stderr)
                print("[ERROR] Keeping previous X items that are still inside the freshness window", file=sys.stderr)
            else:
                print(f"[WARN] Source failed ({src.get('name', src_url)}): {exc}", file=sys.stderr)

    if x_attempted:
        if x_success:
            x_status = {
                "x_last_success_at": iso_z(datetime.now(timezone.utc)),
                "x_last_fetch_failed": False,
                "x_last_error": "",
            }
        else:
            x_status["x_last_fetch_failed"] = True
            x_status["x_last_error"] = x_error or "X fetch returned 0 tweets"
            print(
                f"[ERROR] X data is stale or unavailable. last_success={x_status.get('x_last_success_at') or 'never'} error={x_status['x_last_error']}",
                file=sys.stderr,
            )

    merged_items: list[dict[str, Any]] = list(existing_by_url.values())

    for x_post in seeds.get("x_curated_posts", []):
        if x_post.get("url"):
            merged_items.append(x_post)

    seen_urls = {(it.get("url") or "").strip().lower() for it in merged_items}
    new_count = 0
    for raw in raw_candidates:
        url_key = raw["url"].strip().lower()
        if url_key in seen_urls:
            continue
        seen_urls.add(url_key)

        if llm_api_key:
            try:
                enriched = call_llm_enrich(
                    raw,
                    base_url=llm_base_url,
                    api_key=llm_api_key,
                    model=llm_model,
                    timeout=llm_timeout,
                    retries=2,
                )
            except Exception as exc:  # noqa: BLE001
                print(f"[WARN] LLM fallback for {raw['url']}: {exc}", file=sys.stderr)
                enriched = heuristic_enrich(raw)
        else:
            enriched = heuristic_enrich(raw)

        merged_items.append(enriched)
        new_count += 1

    final_items = retain_and_cap(merged_items, retention_hours, max_per_day)
    write_feed_atomic(final_items, OUTPUT_PATH, new_members=new_members, x_status=x_status)
    print(f"[DONE] Added {new_count} new items. Total retained: {len(final_items)} -> {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
