#!/usr/bin/env python3
"""
competitor-intel: Local competitor website diffing, sitemap gap tracking,
and public Meta Ad Library inspection with zero third-party spy subscriptions.

Stops cleanly if gated by login, CAPTCHA, or anti-bot verification.
"""

from __future__ import annotations

import argparse
import collections
import datetime
import difflib
import hashlib
import ipaddress
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable
from urllib.parse import quote_plus, urlparse

DEFAULT_OUTPUT_DIR = Path(os.environ.get("COMPETITOR_INTEL_DIR", "./competitor_intel"))
MAX_SITEMAP_BYTES = 5 * 1024 * 1024
MAX_CHILD_SITEMAPS = 15
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "com", "en", "for", "from",
    "how", "html", "in", "index", "is", "it", "of", "on", "or", "page", "php",
    "the", "to", "us", "with", "www",
}


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9._-]+", "-", value.lower()).strip("-")[:60] or "target"


def validate_http_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        raise ValueError(f"Expected an http(s) URL, got: {url!r}")
    host = parsed.hostname
    try:
        ip = ipaddress.ip_address(host)
        if not ip.is_global:
            raise ValueError(f"Refusing non-public IP address: {host!r}")
    except ValueError as exc:
        if "Refusing non-public IP" in str(exc):
            raise
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror as gexc:
            raise ValueError(f"Could not resolve hostname: {host!r}") from gexc
        for info in infos:
            addr = ipaddress.ip_address(info[4][0])
            if not addr.is_global:
                raise ValueError(f"Refusing non-public resolved IP ({addr}) for host {host!r}")


def _chromium_launch_args() -> list[str]:
    if os.environ.get("COMPETITOR_INTEL_NO_SANDBOX") == "1":
        return ["--no-sandbox", "--disable-setuid-sandbox"]
    return []


def _require_playwright():
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "Playwright is required for 'snapshot' and 'meta-ads'. Install it with:\n"
            "  pip install playwright && playwright install chromium"
        ) from exc
    return sync_playwright


def snapshot_site(name: str, url: str, output_dir: Path) -> dict:
    validate_http_url(url)
    sync_playwright = _require_playwright()

    slug = slugify(name)
    tdir = output_dir / "snapshots" / slug
    tdir.mkdir(parents=True, exist_ok=True)
    latest = tdir / "latest.json"
    prev = tdir / "previous.json"
    shot = tdir / "latest.png"

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=_chromium_launch_args(),
        )
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(url, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(1200)
            payload = page.evaluate(
                """() => ({
                    title: document.title || '',
                    h1: [...document.querySelectorAll('h1')].map(e => e.innerText.trim()).filter(Boolean),
                    h2: [...document.querySelectorAll('h2')].map(e => e.innerText.trim()).filter(Boolean).slice(0, 15),
                    text: (document.body?.innerText || '').replace(/\\s+/g, ' ').trim()
                })"""
            )
            page.screenshot(path=str(shot), full_page=False)
        finally:
            browser.close()

    text_hash = hashlib.sha256(payload["text"].encode("utf-8", errors="ignore")).hexdigest()[:16]
    record = {
        "name": name,
        "url": url,
        "captured_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "text_hash": text_hash,
        "title": payload["title"],
        "h1": payload["h1"],
        "h2": payload["h2"],
        "text_lines": payload["text"][:12000],
        "screenshot": str(shot),
    }

    changed = False
    previous_hash = None
    diff_summary: list[str] = []
    if latest.exists():
        raw_old = latest.read_text(encoding="utf-8", errors="ignore")
        try:
            old = json.loads(raw_old)
        except json.JSONDecodeError:
            old = None
        if isinstance(old, dict):
            prev.write_text(raw_old, encoding="utf-8")
            previous_hash = old.get("text_hash")
            changed = previous_hash != text_hash
            if changed:
                old_chunks = old.get("text_lines", "").split(". ")
                new_chunks = record["text_lines"].split(". ")
                diff_summary = list(difflib.unified_diff(old_chunks, new_chunks, lineterm="", n=0))[:20]

    latest.write_text(json.dumps(record, indent=2), encoding="utf-8")
    record["previous_hash"] = previous_hash
    record["changed_since_last"] = changed
    record["diff_preview"] = diff_summary
    return record


def _read_sitemap_bytes(source: str, allow_local: bool = False) -> bytes:
    if allow_local:
        path = Path(source)
        if path.exists() and path.is_file():
            return path.read_bytes()[:MAX_SITEMAP_BYTES]

    validate_http_url(source)
    req = urllib.request.Request(
        source,
        headers={"User-Agent": "competitor-intel/1.0 (+sitemap-audit)"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read(MAX_SITEMAP_BYTES)


def _strip_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def fetch_sitemap_urls(
    source: str,
    max_urls: int = 5000,
    max_children: int = MAX_CHILD_SITEMAPS,
) -> list[str]:
    top_is_local = Path(source).exists() and Path(source).is_file()
    queue: list[tuple[str, bool]] = [(source, top_is_local)]
    seen_sources: set[str] = set()
    urls: list[str] = []
    seen_urls: set[str] = set()
    children_followed = 0

    while queue and len(urls) < max_urls:
        current, allow_local = queue.pop(0)
        if current in seen_sources:
            continue
        seen_sources.add(current)

        data = _read_sitemap_bytes(current, allow_local=allow_local)
        root = ET.fromstring(data)
        root_name = _strip_tag(root.tag)

        if root_name == "sitemapindex":
            for child in root:
                if _strip_tag(child.tag) != "sitemap":
                    continue
                for elem in child:
                    if _strip_tag(elem.tag) == "loc" and elem.text:
                        loc = elem.text.strip()
                        if loc and loc not in seen_sources and children_followed < max_children:
                            child_allow_local = top_is_local and not urlparse(loc).scheme
                            queue.append((loc, child_allow_local))
                            children_followed += 1
        elif root_name == "urlset":
            for child in root:
                if _strip_tag(child.tag) != "url":
                    continue
                for elem in child:
                    if _strip_tag(elem.tag) == "loc" and elem.text:
                        loc = elem.text.strip()
                        if loc and loc not in seen_urls:
                            seen_urls.add(loc)
                            urls.append(loc)
                            if len(urls) >= max_urls:
                                return urls
        else:
            for elem in root.iter():
                if _strip_tag(elem.tag) == "loc" and elem.text:
                    loc = elem.text.strip()
                    if loc and loc not in seen_urls:
                        seen_urls.add(loc)
                        urls.append(loc)
                        if len(urls) >= max_urls:
                            return urls
    return urls


def _normalize_path(url: str) -> str:
    parsed = urlparse(url)
    path = (parsed.path or "/").rstrip("/") or "/"
    return path.lower()


def _extract_tokens(paths: Iterable[str]) -> collections.Counter[str]:
    counts: collections.Counter[str] = collections.Counter()
    for path in paths:
        for token in re.split(r"[^a-z0-9]+", path.lower()):
            if len(token) >= 3 and not token.isdigit() and token not in STOPWORDS:
                counts[token] += 1
    return counts


def _top_segments(paths: Iterable[str]) -> collections.Counter[str]:
    counts: collections.Counter[str] = collections.Counter()
    for path in paths:
        if path == "/":
            continue
        seg = "/" + path.lstrip("/").split("/", 1)[0]
        counts[seg] += 1
    return counts


def audit_sitemap_gaps(
    yours: str,
    competitors: list[str],
    output_dir: Path,
    name: str = "report",
    limit: int = 25,
    max_urls: int = 5000,
) -> dict:
    your_urls = fetch_sitemap_urls(yours, max_urls=max_urls)
    your_paths = {_normalize_path(u) for u in your_urls}
    your_tokens = _extract_tokens(your_paths)
    your_segments = _top_segments(your_paths)

    results = []
    for comp in competitors:
        entry: dict = {"source": comp}
        try:
            comp_urls = fetch_sitemap_urls(comp, max_urls=max_urls)
            comp_path_map: dict[str, str] = {}
            for u in comp_urls:
                norm = _normalize_path(u)
                comp_path_map.setdefault(norm, u)

            missing_paths = sorted(p for p in comp_path_map if p not in your_paths)
            comp_tokens = _extract_tokens(comp_path_map.keys())
            comp_segments = _top_segments(comp_path_map.keys())

            missing_tokens = [
                {"token": tok, "count": cnt}
                for tok, cnt in comp_tokens.most_common()
                if tok not in your_tokens
            ][:15]
            missing_segments = [
                {"segment": seg, "count": cnt}
                for seg, cnt in comp_segments.most_common()
                if seg not in your_segments
            ][:15]

            entry.update(
                {
                    "status": "ok",
                    "total_urls": len(comp_path_map),
                    "missing_path_count": len(missing_paths),
                    "missing_segments": missing_segments,
                    "missing_keywords": missing_tokens,
                    "sample_missing_urls": [comp_path_map[p] for p in missing_paths[:limit]],
                }
            )
        except (urllib.error.URLError, ET.ParseError, OSError, ValueError) as exc:
            entry.update({"status": "error", "error": str(exc)})
        results.append(entry)

    report = {
        "name": name,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "yours": {"source": yours, "total_urls": len(your_paths)},
        "competitors": results,
    }
    out_dir = output_dir / "sitemap-gaps"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{slugify(name)}.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    report["report_file"] = str(out_file)
    return report


def meta_ads_lookup(
    query: str,
    output_dir: Path,
    country: str = "ALL",
    max_cards: int = 12,
) -> dict:
    sync_playwright = _require_playwright()

    out_dir = output_dir / "meta-ads" / slugify(query)
    out_dir.mkdir(parents=True, exist_ok=True)
    shot = out_dir / "meta_ad_library.png"
    ad_url = (
        "https://www.facebook.com/ads/library/?active_status=active&ad_type=all"
        f"&country={quote_plus(country)}&q={quote_plus(query)}&search_type=keyword_unordered"
    )

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=_chromium_launch_args(),
        )
        try:
            ctx = browser.new_context(
                viewport={"width": 1440, "height": 900},
                user_agent=(
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                ),
            )
            page = ctx.new_page()
            page.goto(ad_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3000)
            body_text = (page.inner_text("body") or "").strip()
            page.screenshot(path=str(shot), full_page=False)
        finally:
            browser.close()

    lower = body_text.lower()
    blocked_markers = (
        "log in",
        "captcha",
        "verify you are human",
        "temporarily blocked",
        "security check",
    )
    if any(marker in lower for marker in blocked_markers) and "library id" not in lower:
        res = {
            "query": query,
            "url": ad_url,
            "blocked": True,
            "reason": (
                "Meta Ad Library requested login or anti-bot verification — open the URL "
                "manually in a regular browser session instead. Never bypass login or anti-bot checks."
            ),
            "screenshot": str(shot),
            "ads": [],
        }
        (out_dir / "latest.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
        return res

    lines = [ln.strip() for ln in body_text.splitlines() if ln.strip()]
    ads = []
    for i, ln in enumerate(lines):
        if ln.startswith("Library ID:") or ln.startswith("Started running on"):
            snippet = " | ".join(lines[max(0, i - 2) : min(len(lines), i + 5)])
            ads.append(snippet[:320])
            if len(ads) >= max_cards:
                break

    res = {
        "query": query,
        "url": ad_url,
        "blocked": False,
        "ads_found": len(ads),
        "ads": ads,
        "screenshot": str(shot),
    }
    (out_dir / "latest.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--output-dir",
        type=Path,
        default=argparse.SUPPRESS,
        help="Directory to store snapshots, reports, and screenshots (default: $COMPETITOR_INTEL_DIR or ./competitor_intel)",
    )

    ap = argparse.ArgumentParser(
        description="Local competitor website diffing, sitemap gap tracking, and public Meta Ad Library inspector",
        parents=[common],
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser(
        "snapshot",
        help="Snapshot a competitor page and diff against the previous capture",
        parents=[common],
    )
    sp.add_argument("name", help="Competitor short name (used as output folder slug)")
    sp.add_argument("url", help="Target competitor http(s) URL")

    sg = sub.add_parser(
        "sitemap-gap",
        help="Compare your sitemap.xml against one or more competitor sitemaps (stdlib only)",
        parents=[common],
    )
    sg.add_argument("--yours", required=True, help="Your sitemap.xml URL or local file path")
    sg.add_argument(
        "--competitor",
        action="append",
        required=True,
        help="Competitor sitemap.xml URL or local file path (repeatable)",
    )
    sg.add_argument("--name", default="report", help="Label for the saved JSON report")
    sg.add_argument("--limit", type=int, default=25, help="Sample missing URLs to include per competitor")
    sg.add_argument("--max-urls", type=int, default=5000, help="Maximum URLs to read per sitemap source")

    mp = sub.add_parser(
        "meta-ads",
        help="Inspect public Meta Ad Library active ads for a brand or keyword",
        parents=[common],
    )
    mp.add_argument("query", help="Brand or keyword to search")
    mp.add_argument("--country", default="ALL", help="ISO country code (e.g., US, GB) or ALL")
    mp.add_argument("--limit", type=int, default=12, help="Maximum ad snippets to extract")

    return ap


def main() -> int:
    ap = _build_parser()
    args = ap.parse_args()
    output_dir: Path = getattr(args, "output_dir", DEFAULT_OUTPUT_DIR)

    if args.cmd == "snapshot":
        r = snapshot_site(args.name, args.url, output_dir)
        print(f"[+] Snapshot {r['name']} ({r['text_hash']}): changed={r['changed_since_last']}")
        print(f"    Title: {r['title']}")
        print(f"    H1: {r['h1']}")
        print(f"    Screenshot: {r['screenshot']}")
        if r["diff_preview"]:
            print("    Diff preview:")
            for line in r["diff_preview"][:8]:
                print(f"      {line}")
        return 0

    if args.cmd == "sitemap-gap":
        report = audit_sitemap_gaps(
            yours=args.yours,
            competitors=args.competitor,
            output_dir=output_dir,
            name=args.name,
            limit=args.limit,
            max_urls=args.max_urls,
        )
        print(f"[+] Your sitemap ({report['yours']['source']}): {report['yours']['total_urls']} URLs")
        for comp in report["competitors"]:
            if comp["status"] != "ok":
                print(f"[!] {comp['source']}: error — {comp['error']}")
                continue
            print(
                f"[-] {comp['source']}: {comp['total_urls']} URLs, "
                f"{comp['missing_path_count']} missing paths"
            )
            if comp["missing_segments"]:
                segs = ", ".join(f"{s['segment']} ({s['count']})" for s in comp["missing_segments"][:6])
                print(f"    Missing sections: {segs}")
            if comp["missing_keywords"]:
                kws = ", ".join(f"{k['token']} ({k['count']})" for k in comp["missing_keywords"][:8])
                print(f"    Missing keywords: {kws}")
            for u in comp["sample_missing_urls"][:5]:
                print(f"    - {u}")
        print(f"    Report saved: {report['report_file']}")
        return 0

    if args.cmd == "meta-ads":
        r = meta_ads_lookup(args.query, output_dir, args.country, args.limit)
        print(f"[+] Meta Ad Library URL: {r['url']}")
        if r["blocked"]:
            print(f"[!] Blocked: {r['reason']}")
        else:
            print(f"    Active snippets found: {r['ads_found']}")
            for snippet in r["ads"]:
                print(f"    - {snippet}")
        print(f"    Screenshot: {r['screenshot']}")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
