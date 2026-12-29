#!/usr/bin/env python3
"""
social-radar: Zero-dependency CLI that mines trailing N-day practitioner
complaints, bugs, and sentiment across Reddit, Hacker News, and GitHub Issues,
then formats evidence-grounded hook templates for any B2B or developer niche.
"""

import argparse
import datetime
import html
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

USER_AGENT = "social-radar/1.0 (open-source community research CLI)"
ATOM_NS = "{http://www.w3.org/2005/Atom}"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024

DEFAULT_SUBREDDITS = ["programming", "devops", "sysadmin", "saas"]
DEFAULT_SOURCES = ["reddit", "hn", "github"]

PRESETS: Dict[str, List[str]] = {
    "devtools": ["programming", "devops", "webdev", "softwarearchitecture"],
    "saas": ["saas", "startups", "entrepreneur", "b2bmarketing"],
    "cloud": ["devops", "aws", "kubernetes", "sre"],
    "security": ["netsec", "cybersecurity", "sysadmin", "infosec"],
    "ai": ["MachineLearning", "LocalLLaMA", "LLMDevs", "OpenAI"],
    "m365": ["sysadmin", "m365", "msp", "sharepoint"],
}

DEFAULT_FRICTION_KEYWORDS = [
    "broken", "broke", "error", "fail", "failing", "failed", "failure",
    "slow", "latency", "timeout", "drag", "nightmare", "overage", "billing",
    "expensive", "cost", "pricing", "price hike", "hate", "leak", "security",
    "breach", "lost", "corrupt", "bug", "regression", "outage", "downtime",
    "issue", "stuck", "frustrat", "worst", "unusable", "headache", "crash",
    "problem", "access", "permission", "lock", "lock-in", "rate limit",
    "deprecated", "migration", "bypass", "warn", "sync", "audit", "help",
    "workaround", "rollback", "flaky", "memory leak", "vulnerability",
]

PROMO_PATTERNS = [
    re.compile(r"\b(we launched|show hn:|i built a|promo code|discount code)\b", re.I),
    re.compile(r"\b(free webinar|register now|black friday|limited time offer)\b", re.I),
    re.compile(r"\b(check out my (tool|app|saas)|sign up free|sponsor(ed)? post)\b", re.I),
]


def clean_text(raw_text: Optional[str]) -> str:
    """Strip HTML tags, decode entities, and collapse whitespace."""
    if not raw_text:
        return ""
    unescaped = html.unescape(raw_text)
    stripped = re.sub(r"<[^>]+>", " ", unescaped)
    return re.sub(r"\s+", " ", stripped).strip()


def parse_iso_date(date_str: Optional[str]) -> Optional[datetime.date]:
    """Parse an ISO-8601 date or timestamp into a UTC date."""
    if not date_str:
        return None
    normalized = date_str.strip().replace("Z", "+00:00")
    try:
        dt = datetime.datetime.fromisoformat(normalized)
        if dt.tzinfo is not None:
            dt = dt.astimezone(datetime.timezone.utc)
        return dt.date()
    except ValueError:
        match = re.match(r"^(\d{4}-\d{2}-\d{2})", normalized)
        if match:
            try:
                return datetime.date.fromisoformat(match.group(1))
            except ValueError:
                return None
    return None


def reddit_time_filter(days: int) -> str:
    """Map lookback days to Reddit RSS search time filter."""
    if days <= 1:
        return "day"
    if days <= 7:
        return "week"
    if days <= 31:
        return "month"
    if days <= 365:
        return "year"
    return "all"


def http_get_bytes(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 10,
) -> Tuple[Optional[bytes], Optional[str]]:
    """Fetch raw bytes from a URL using stdlib urllib."""
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read(MAX_RESPONSE_BYTES), None
    except urllib.error.HTTPError as exc:
        return None, f"HTTP {exc.code}: {exc.reason}"
    except urllib.error.URLError as exc:
        return None, f"URL error: {exc.reason}"
    except Exception as exc:
        return None, str(exc)


def fetch_reddit_trends(
    topic: str,
    subreddits: List[str],
    days: int = 30,
    limit: int = 8,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Fetch recent Reddit posts matching topic via Atom RSS feeds."""
    posts: List[Dict[str, Any]] = []
    warnings: List[str] = []
    t_filter = reddit_time_filter(days)
    cutoff_date = datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=days)
    encoded_topic = urllib.parse.quote(topic)

    for sub in subreddits:
        clean_sub = re.sub(r"^/?r/", "", sub.strip(), flags=re.I).strip("/")
        if not clean_sub:
            continue
        url = (
            f"https://www.reddit.com/r/{urllib.parse.quote(clean_sub)}/search.rss"
            f"?q={encoded_topic}&restrict_sr=1&sort=new&t={t_filter}"
        )
        raw, err = http_get_bytes(url, headers={"Accept": "application/atom+xml, application/xml"})
        if err or raw is None:
            warnings.append(f"Reddit r/{clean_sub}: {err or 'empty response'}")
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as exc:
            warnings.append(f"Reddit r/{clean_sub}: invalid RSS XML ({exc})")
            continue

        entries = root.findall(f"{ATOM_NS}entry")
        kept = 0
        for entry in entries:
            if kept >= limit:
                break
            title_elem = entry.find(f"{ATOM_NS}title")
            link_elem = entry.find(f"{ATOM_NS}link")
            content_elem = entry.find(f"{ATOM_NS}content")
            published_elem = entry.find(f"{ATOM_NS}published")
            updated_elem = entry.find(f"{ATOM_NS}updated")

            raw_date = (
                published_elem.text
                if published_elem is not None and published_elem.text
                else (updated_elem.text if updated_elem is not None else "")
            )
            parsed_date = parse_iso_date(raw_date)
            if parsed_date and parsed_date < cutoff_date:
                continue

            title = clean_text(title_elem.text if title_elem is not None else "")
            link = link_elem.attrib.get("href", "") if link_elem is not None else ""
            summary = clean_text(content_elem.text if content_elem is not None else "")[:320]
            if not title:
                continue

            posts.append({
                "source": f"r/{clean_sub}",
                "title": title,
                "summary": summary,
                "url": link,
                "date": parsed_date.isoformat() if parsed_date else "",
                "engagement": 0,
            })
            kept += 1

    return posts, warnings


def fetch_hn_trends(
    query: str,
    days: int = 30,
    limit: int = 8,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Fetch recent Hacker News stories via the public Algolia API."""
    posts: List[Dict[str, Any]] = []
    warnings: List[str] = []
    cutoff_dt = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)
    cutoff_ts = int(cutoff_dt.timestamp())

    params = urllib.parse.urlencode({
        "query": query,
        "tags": "story",
        "numericFilters": f"created_at_i>={cutoff_ts}",
        "hitsPerPage": str(limit),
    })
    url = f"https://hn.algolia.com/api/v1/search_by_date?{params}"
    raw, err = http_get_bytes(url, headers={"Accept": "application/json"})
    if err or raw is None:
        warnings.append(f"Hacker News: {err or 'empty response'}")
        return posts, warnings

    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        warnings.append(f"Hacker News: invalid JSON ({exc})")
        return posts, warnings

    for hit in payload.get("hits", []):
        title = clean_text(hit.get("title"))
        if not title:
            continue
        object_id = hit.get("objectID", "")
        story_url = hit.get("url") or (
            f"https://news.ycombinator.com/item?id={object_id}" if object_id else ""
        )
        parsed_date = parse_iso_date(hit.get("created_at"))
        points = int(hit.get("points") or 0)
        comments = int(hit.get("num_comments") or 0)
        story_text = clean_text(hit.get("story_text"))[:220]
        summary = f"{points} points, {comments} comments"
        if story_text:
            summary = f"{summary} — {story_text}"

        posts.append({
            "source": "HackerNews",
            "title": title,
            "summary": summary,
            "url": story_url,
            "date": parsed_date.isoformat() if parsed_date else "",
            "engagement": points + comments,
        })

    return posts, warnings


def fetch_github_issues(
    query: str,
    repos: Optional[List[str]] = None,
    days: int = 30,
    limit: int = 8,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Fetch recent GitHub Issues via the public Search API."""
    issues: List[Dict[str, Any]] = []
    warnings: List[str] = []
    since_date = (
        datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=days)
    ).isoformat()

    q_parts = [query.strip(), "is:issue", f"created:>={since_date}"]
    if repos:
        repo_clauses = [f"repo:{r.strip()}" for r in repos if r.strip()]
        if repo_clauses:
            q_parts.extend(repo_clauses)
    search_q = " ".join(q_parts)

    params = urllib.parse.urlencode({
        "q": search_q,
        "sort": "updated",
        "order": "desc",
        "per_page": str(min(max(limit, 1), 100)),
    })
    url = f"https://api.github.com/search/issues?{params}"
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    raw, err = http_get_bytes(url, headers=headers)
    if err or raw is None:
        warnings.append(f"GitHub Issues: {err or 'empty response'}")
        return issues, warnings

    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        warnings.append(f"GitHub Issues: invalid JSON ({exc})")
        return issues, warnings

    for item in payload.get("items", []):
        title = clean_text(item.get("title"))
        if not title:
            continue
        html_url = item.get("html_url", "")
        parsed_date = parse_iso_date(item.get("created_at"))
        body = clean_text(item.get("body"))[:260]
        comments = int(item.get("comments") or 0)
        reactions = 0
        if isinstance(item.get("reactions"), dict):
            reactions = int(item["reactions"].get("total_count") or 0)
        repo_label = "GitHub"
        repo_url = item.get("repository_url", "")
        if "/repos/" in repo_url:
            repo_label = f"GitHub:{repo_url.split('/repos/', 1)[1]}"

        issues.append({
            "source": repo_label,
            "title": title,
            "summary": body,
            "url": html_url,
            "date": parsed_date.isoformat() if parsed_date else "",
            "engagement": comments + reactions,
        })

    return issues, warnings


def dedupe_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Deduplicate items by normalized URL while preserving order."""
    seen = set()
    unique: List[Dict[str, Any]] = []
    for item in items:
        raw_url = (item.get("url") or "").strip().lower().rstrip("/")
        key = raw_url if raw_url else f"{item.get('source', '')}:{item.get('title', '').lower()}"
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def is_promotional(text: str) -> bool:
    """Return True if text matches common self-promo or announcement patterns."""
    return any(pattern.search(text) for pattern in PROMO_PATTERNS)


def score_pain_points(
    items: List[Dict[str, Any]],
    extra_keywords: Optional[List[str]] = None,
    include_promo: bool = False,
) -> List[Dict[str, Any]]:
    """Score items by acute friction keywords and filter obvious promos."""
    keywords = list(DEFAULT_FRICTION_KEYWORDS)
    if extra_keywords:
        for kw in extra_keywords:
            cleaned = kw.strip().lower()
            if cleaned and cleaned not in keywords:
                keywords.append(cleaned)

    scored: List[Dict[str, Any]] = []
    for item in items:
        text = f"{item.get('title', '')} {item.get('summary', '')}".lower()
        promo_flag = is_promotional(text)
        if promo_flag and not include_promo:
            continue

        matched: List[str] = []
        for kw in keywords:
            if " " in kw or "-" in kw:
                if kw in text:
                    matched.append(kw)
            else:
                if re.search(rf"\b{re.escape(kw)}", text):
                    matched.append(kw)

        enriched = dict(item)
        enriched["friction_score"] = len(matched)
        enriched["matched_keywords"] = matched
        enriched["is_promo"] = promo_flag
        scored.append(enriched)

    scored.sort(
        key=lambda x: (x["friction_score"], x.get("engagement", 0), x.get("date", "")),
        reverse=True,
    )
    return scored


def build_hook_templates(
    topic: str,
    pain_points: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Build evidence-grounded hook templates without fabricating statistics."""
    label = topic.strip().title()
    top = pain_points[:3]

    def source_ref(idx: int) -> Dict[str, str]:
        if idx < len(top):
            item = top[idx]
            return {
                "source": item.get("source", ""),
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "signals": ", ".join(item.get("matched_keywords", [])[:5]),
            }
        return {"source": "none", "title": "", "url": "", "signals": ""}

    return [
        {
            "archetype": "Hidden Cost / Operational Drag",
            "template_headline": (
                f"Your {label} bill isn't the real cost — it's [insert verified overhead or delay metric]."
            ),
            "metric_placeholder": "[COST / TIME METRIC FROM VERIFIED SOURCE]",
            "visual_metaphor": "Ticking toll meter or leaking pipe connected to a server rack",
            "grounded_in": source_ref(0),
            "cta_template": (
                f"Share a concrete fix or checklist for diagnosing {label} friction (no fluff)."
            ),
        },
        {
            "archetype": "Risk / Failure Mode",
            "template_headline": (
                f"Most teams only catch this {label} failure mode after [insert real incident trigger]."
            ),
            "metric_placeholder": "[ERROR RATE / INCIDENT COUNT FROM VERIFIED SOURCE]",
            "visual_metaphor": "Steel vault with a propped-open side door",
            "grounded_in": source_ref(1 if len(top) > 1 else 0),
            "cta_template": (
                f"Offer a short audit checklist covering the top {label} misconfigurations."
            ),
        },
        {
            "archetype": "Workflow Friction / Fix",
            "template_headline": (
                f"Stop patching {label} symptoms one by one — fix [insert root cause from thread] first."
            ),
            "metric_placeholder": "[TIME SAVED / ISSUE COUNT FROM VERIFIED SOURCE]",
            "visual_metaphor": "Overflowing inbox tray next to a single labeled filter funnel",
            "grounded_in": source_ref(2 if len(top) > 2 else 0),
            "cta_template": (
                f"Point readers to a reproducible snippet, config diff, or diagnostic guide for {label}."
            ),
        },
    ]


def slugify(text: str) -> str:
    """Convert arbitrary topic text into a safe filename slug."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return slug[:60] or "topic"


def render_markdown(result: Dict[str, Any], top_n: int) -> str:
    """Render scan results as a clean Markdown report."""
    lines: List[str] = []
    meta = result["meta"]
    pain_points = result["high_friction_pain_points"][:top_n]
    hooks = result["hook_templates"]

    lines.append(f"# Social Radar Report: `{meta['topic']}`")
    lines.append("")
    sources_desc = ", ".join(meta["sources"])
    sub_desc = f" ({', '.join('r/' + s for s in meta['subreddits'])})" if "reddit" in meta["sources"] else ""
    lines.append(
        f"> **Window:** Last {meta['days']} days | "
        f"**Sources:** {sources_desc}{sub_desc} | "
        f"**Scanned:** {meta['total_posts_found']} unique posts | "
        f"**Filtered:** {meta['total_after_filter']}"
    )
    lines.append("")

    if meta.get("warnings"):
        lines.append("> **Fetch warnings:** " + " ; ".join(meta["warnings"]))
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## Top Practitioner Pain Points")
    lines.append("")

    if not pain_points:
        lines.append("*No matching posts found. Try broadening `--topic`, increasing `--days`, or adjusting `--subreddits`.*")
        lines.append("")
    else:
        for idx, item in enumerate(pain_points, 1):
            lines.append(f"### {idx}. [{item['source']}] {item['title']}")
            signals = ", ".join(item.get("matched_keywords", [])) or "none"
            date_str = item.get("date") or "unknown"
            lines.append(
                f"- **Date:** {date_str} | **Friction Score:** {item['friction_score']} "
                f"(`{signals}`) | **Link:** {item['url']}"
            )
            if item.get("summary"):
                lines.append(f"- **Excerpt:** {item['summary']}")
            lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## Evidence-Grounded Hook Templates")
    lines.append("")
    lines.append(
        "> Replace every `[placeholder]` with verified figures from the linked threads or your own benchmarks before publishing."
    )
    lines.append("")

    for idx, hook in enumerate(hooks, 1):
        lines.append(f"### {idx}. {hook['archetype']}")
        lines.append(f"- **Draft Hook:** {hook['template_headline']}")
        lines.append(f"- **Metric Slot:** `{hook['metric_placeholder']}`")
        lines.append(f"- **Visual Analogy:** {hook['visual_metaphor']}")
        ref = hook.get("grounded_in", {})
        if ref.get("title"):
            lines.append(
                f"- **Grounded Thread:** [{ref['source']}] {ref['title']} ({ref['url']})"
            )
        lines.append(f"- **CTA Angle:** {hook['cta_template']}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def save_reports(
    output_dir: str,
    topic: str,
    result: Dict[str, Any],
    markdown_text: str,
) -> Tuple[pathlib.Path, pathlib.Path]:
    """Persist JSON and Markdown reports into output_dir."""
    out_path = pathlib.Path(output_dir).expanduser().resolve()
    out_path.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    stem = f"social-radar-{slugify(topic)}-{stamp}"
    json_path = out_path / f"{stem}.json"
    md_path = out_path / f"{stem}.md"
    json_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    md_path.write_text(markdown_text, encoding="utf-8")
    return md_path, json_path


def parse_csv(value: Optional[str]) -> List[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mine_trends.py",
        description=(
            "Mine trailing N-day practitioner pain points across Reddit RSS, "
            "Hacker News Algolia, and GitHub Issues for any niche."
        ),
    )
    parser.add_argument("-t", "--topic", help="Topic or keywords to search (required unless --list-presets).")
    parser.add_argument(
        "-p", "--preset",
        choices=sorted(PRESETS.keys()),
        help="Built-in subreddit preset (overridden by --subreddits).",
    )
    parser.add_argument(
        "-s", "--subreddits",
        help=f"Comma-separated subreddits (default: {','.join(DEFAULT_SUBREDDITS)}).",
    )
    parser.add_argument("--hn-query", help="Override Hacker News query (defaults to --topic).")
    parser.add_argument("--github-query", help="Override GitHub Issues query (defaults to --topic).")
    parser.add_argument("--github-repo", help="Comma-separated owner/repo filters for GitHub Issues.")
    parser.add_argument(
        "--sources",
        default=",".join(DEFAULT_SOURCES),
        help=f"Comma-separated sources to query: {','.join(DEFAULT_SOURCES)} (default: all).",
    )
    parser.add_argument("-d", "--days", type=int, default=30, help="Trailing lookback window in days (default: 30).")
    parser.add_argument("-l", "--limit", type=int, default=8, help="Max items fetched per query/subreddit (default: 8).")
    parser.add_argument("--top", type=int, default=10, help="Max ranked pain points to include (default: 10).")
    parser.add_argument("--keywords", help="Extra comma-separated friction keywords to boost ranking.")
    parser.add_argument(
        "--include-promo",
        action="store_true",
        help="Include self-promo/announcement posts instead of filtering them out.",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON output to stdout instead of Markdown.")
    parser.add_argument("--save", action="store_true", help="Save .md and .json reports to --output-dir.")
    parser.add_argument(
        "-o", "--output-dir",
        default="./social_radar_output",
        help="Directory for saved reports when --save is used (default: ./social_radar_output).",
    )
    parser.add_argument("--list-presets", action="store_true", help="List built-in subreddit presets and exit.")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.list_presets:
        print("Available subreddit presets:")
        for name in sorted(PRESETS.keys()):
            print(f"  {name:<10} -> {', '.join('r/' + s for s in PRESETS[name])}")
        return 0

    if not args.topic:
        parser.error("--topic is required (or pass --list-presets).")

    if args.days < 1:
        parser.error("--days must be >= 1.")
    if args.limit < 1:
        parser.error("--limit must be >= 1.")
    if args.top < 1:
        parser.error("--top must be >= 1.")

    valid_sources = set(DEFAULT_SOURCES)
    sources = [s.lower() for s in parse_csv(args.sources)]
    invalid_sources = [s for s in sources if s not in valid_sources]
    if invalid_sources:
        parser.error(f"Unknown source(s): {', '.join(invalid_sources)}. Valid: {', '.join(DEFAULT_SOURCES)}.")
    if not sources:
        parser.error("At least one source must be specified via --sources.")

    if args.subreddits:
        subreddits = [re.sub(r"^/?r/", "", s.strip(), flags=re.I).strip("/") for s in parse_csv(args.subreddits)]
        subreddits = [s for s in subreddits if s]
    elif args.preset:
        subreddits = list(PRESETS[args.preset])
    else:
        subreddits = list(DEFAULT_SUBREDDITS)

    hn_query = args.hn_query or args.topic
    gh_query = args.github_query or args.topic
    gh_repos = parse_csv(args.github_repo)
    extra_keywords = parse_csv(args.keywords)

    print(
        f"[*] Scanning Social Radar for '{args.topic}' "
        f"(last {args.days}d, sources: {', '.join(sources)})...",
        file=sys.stderr,
    )

    all_items: List[Dict[str, Any]] = []
    warnings: List[str] = []

    if "reddit" in sources:
        r_items, r_warn = fetch_reddit_trends(args.topic, subreddits, days=args.days, limit=args.limit)
        all_items.extend(r_items)
        warnings.extend(r_warn)

    if "hn" in sources:
        h_items, h_warn = fetch_hn_trends(hn_query, days=args.days, limit=args.limit)
        all_items.extend(h_items)
        warnings.extend(h_warn)

    if "github" in sources:
        g_items, g_warn = fetch_github_issues(gh_query, repos=gh_repos, days=args.days, limit=args.limit)
        all_items.extend(g_items)
        warnings.extend(g_warn)

    for w in warnings:
        print(f"[!] {w}", file=sys.stderr)

    unique_items = dedupe_items(all_items)
    scored_items = score_pain_points(
        unique_items,
        extra_keywords=extra_keywords,
        include_promo=args.include_promo,
    )
    hook_templates = build_hook_templates(args.topic, scored_items)

    result: Dict[str, Any] = {
        "meta": {
            "topic": args.topic,
            "days": args.days,
            "sources": sources,
            "subreddits": subreddits if "reddit" in sources else [],
            "hn_query": hn_query if "hn" in sources else None,
            "github_query": gh_query if "github" in sources else None,
            "github_repos": gh_repos if "github" in sources else [],
            "scanned_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "total_posts_found": len(unique_items),
            "total_after_filter": len(scored_items),
            "warnings": warnings,
        },
        "high_friction_pain_points": scored_items[: args.top],
        "hook_templates": hook_templates,
    }

    markdown_text = render_markdown(result, top_n=args.top)

    if args.save:
        md_path, json_path = save_reports(args.output_dir, args.topic, result, markdown_text)
        print(f"[*] Saved Markdown report: {md_path}", file=sys.stderr)
        print(f"[*] Saved JSON report:     {json_path}", file=sys.stderr)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(markdown_text, end="")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
