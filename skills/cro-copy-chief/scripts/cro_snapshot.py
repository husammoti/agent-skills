#!/usr/bin/env python3
"""
cro_snapshot.py: Capture rendered landing-page CRO telemetry and above-the-fold
screenshots (desktop + mobile) via Playwright.

Extracts visible H1/H2 headings, above-the-fold CTAs and link count, forms,
metadata, and word count into snapshot.json alongside desktop_fold.png and
mobile_fold.png.

Enforces public http(s) URL validation (SSRF guard) and keeps the Chromium
sandbox enabled by default (opt in to CRO_SNAPSHOT_NO_SANDBOX=1 for containers).
"""

from __future__ import annotations

import argparse
import datetime
import ipaddress
import json
import os
import re
import socket
import sys
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_OUTPUT_DIR = Path(os.environ.get("CRO_SNAPSHOT_DIR") or "./cro_snapshots")

DOM_EXTRACT_JS = r"""() => {
  const vh = window.innerHeight;
  const vis = (el) => {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none';
  };
  const aboveFold = (el) => {
    const r = el.getBoundingClientRect();
    return vis(el) && r.top < vh && r.bottom > 0;
  };
  const h1s = [...document.querySelectorAll('h1')].filter(vis).map(e => ({
    text: (e.innerText || '').trim().replace(/\s+/g, ' '),
    above_fold: aboveFold(e)
  }));
  const h2s = [...document.querySelectorAll('h2')]
    .filter(vis)
    .slice(0, 12)
    .map(e => (e.innerText || '').trim().replace(/\s+/g, ' '))
    .filter(Boolean);
  const linksAndButtons = [...document.querySelectorAll('a, button')].filter(vis);
  const aboveFoldLinksCount = linksAndButtons.filter(aboveFold).length;
  const ctas = linksAndButtons.map(e => ({
    tag: e.tagName.toLowerCase(),
    text: (e.innerText || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' '),
    href: e.getAttribute('href') || '',
    above_fold: aboveFold(e)
  })).filter(x => x.text.length > 0 && x.text.length <= 80);

  const forms = [...document.querySelectorAll('form')].map(f => ({
    action: f.getAttribute('action') || '',
    inputs: [...f.querySelectorAll('input:not([type=hidden]), textarea, select')].map(i => ({
      name: i.name || i.id || i.placeholder || i.type,
      type: i.type || i.tagName.toLowerCase(),
      required: !!i.required
    })),
    submit: (f.querySelector('button[type=submit], input[type=submit], button')?.innerText || '').trim()
  }));

  const bodyText = (document.body?.innerText || '').replace(/\s+/g, ' ').trim();
  const title = document.title || '';
  const metaDesc = document.querySelector('meta[name="description"]')?.getAttribute('content') || '';
  return {
    url: location.href,
    title,
    meta_description: metaDesc,
    word_count: bodyText ? bodyText.split(/\s+/).length : 0,
    h1s,
    h2s,
    above_fold_links_count: aboveFoldLinksCount,
    above_fold_ctas: ctas.filter(c => c.above_fold).slice(0, 15),
    all_ctas_count: ctas.length,
    forms,
    body_excerpt: bodyText.slice(0, 5000)
  };
}"""

MOBILE_SUMMARY_JS = r"""() => {
  const vh = window.innerHeight;
  const vis = (el) => {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none';
  };
  const aboveFold = (el) => {
    const r = el.getBoundingClientRect();
    return vis(el) && r.top < vh && r.bottom > 0;
  };
  const h1s = [...document.querySelectorAll('h1')].filter(vis).map(e => ({
    text: (e.innerText || '').trim().replace(/\s+/g, ' '),
    above_fold: aboveFold(e)
  }));
  const aboveFoldCtasCount = [...document.querySelectorAll('a, button')]
    .filter(aboveFold)
    .filter(e => {
      const t = (e.innerText || e.getAttribute('aria-label') || '').trim();
      return t.length > 0 && t.length <= 80;
    }).length;
  return { h1s, above_fold_ctas_count: aboveFoldCtasCount };
}"""


def slugify(url: str) -> str:
    parsed = urlparse(url)
    raw = (parsed.netloc + parsed.path).strip("/").replace("/", "-")
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", raw)
    cleaned = re.sub(r"\.{2,}", "-", cleaned).strip("._-")
    return cleaned[:70] or "site"


NAT64_PREFIX = ipaddress.IPv6Network("64:ff9b::/96")


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        not ip.is_global
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_unspecified
    )


def _ensure_public_ip(raw_ip: str, label: str) -> None:
    ip_text = raw_ip.split("%", 1)[0]
    ip = ipaddress.ip_address(ip_text)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if _is_blocked_ip(ip):
        raise ValueError(f"Refusing non-public IP address ({ip}) for {label}")
    if isinstance(ip, ipaddress.IPv6Address) and ip in NAT64_PREFIX:
        embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if _is_blocked_ip(embedded):
            raise ValueError(
                f"Refusing non-public NAT64 embedded IP address ({embedded} via {ip}) for {label}"
            )


def validate_http_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        raise ValueError(f"Expected an http(s) URL, got: {url!r}")
    host = parsed.hostname
    host_lower = host.rstrip(".").lower()
    if host_lower == "localhost" or host_lower.endswith(".localhost"):
        raise ValueError(f"Refusing non-public host: {host!r}")
    try:
        ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port)
        except socket.gaierror as exc:
            raise ValueError(f"Could not resolve hostname: {host!r}") from exc
        if not infos:
            raise ValueError(f"No IP addresses resolved for hostname: {host!r}")
        for info in infos:
            _ensure_public_ip(info[4][0], repr(host))
        return
    _ensure_public_ip(host, repr(host))


def _chromium_launch_args() -> list[str]:
    if os.environ.get("CRO_SNAPSHOT_NO_SANDBOX") == "1":
        return ["--no-sandbox", "--disable-setuid-sandbox"]
    return []


def _require_playwright():
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "Playwright is required to run cro_snapshot.py. Install it with:\n"
            "  pip install playwright && playwright install chromium"
        ) from exc
    return sync_playwright


def _guard_navigation_route(route) -> None:
    req_url = route.request.url
    scheme = urlparse(req_url).scheme.lower()
    if scheme in {"http", "https"}:
        try:
            validate_http_url(req_url)
        except ValueError:
            route.abort("blockedbyclient")
            return
    route.continue_()


def capture(url: str, out_dir: Path, timeout_ms: int = 25000) -> dict:
    validate_http_url(url)
    sync_playwright = _require_playwright()

    out_dir.mkdir(parents=True, exist_ok=True)
    desktop_png = out_dir / "desktop_fold.png"
    mobile_png = out_dir / "mobile_fold.png"
    json_path = out_dir / "snapshot.json"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=_chromium_launch_args())
        ctx = None
        mctx = None
        try:
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            page.route("**/*", _guard_navigation_route)
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            page.wait_for_timeout(1200)
            data = page.evaluate(DOM_EXTRACT_JS)
            page.screenshot(path=str(desktop_png), full_page=False)

            mctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True)
            mpage = mctx.new_page()
            mpage.route("**/*", _guard_navigation_route)
            mpage.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            mpage.wait_for_timeout(1000)
            mobile_summary = mpage.evaluate(MOBILE_SUMMARY_JS)
            mpage.screenshot(path=str(mobile_png), full_page=False)
        finally:
            for resource in (mctx, ctx, browser):
                if resource is not None:
                    try:
                        resource.close()
                    except Exception:
                        pass

    data["captured_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    data["mobile"] = mobile_summary
    data["desktop_screenshot"] = str(desktop_png)
    data["mobile_screenshot"] = str(mobile_png)
    json_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Capture rendered landing-page CRO telemetry and desktop/mobile fold screenshots."
    )
    parser.add_argument("url", help="Public http(s) target URL (e.g. https://example.com)")
    parser.add_argument(
        "--output-dir",
        help="Exact output directory for this capture (default: <CRO_SNAPSHOT_DIR or ./cro_snapshots>/<slug>)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=25000,
        help="Page navigation timeout in milliseconds (default: 25000)",
    )
    args = parser.parse_args()

    out_dir = Path(args.output_dir) if args.output_dir else DEFAULT_OUTPUT_DIR / slugify(args.url)
    try:
        data = capture(args.url, out_dir, timeout_ms=args.timeout)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"[+] CRO snapshot saved -> {out_dir}")
    print(f"    Title: {data['title']}")
    print(
        f"    Words: {data['word_count']} | Forms: {len(data['forms'])} | "
        f"Above-fold links: {data['above_fold_links_count']} | "
        f"Above-fold CTAs: {len(data['above_fold_ctas'])}"
    )
    for h in data["h1s"]:
        print(f"    H1 (fold={h['above_fold']}): {h['text']}")
    for c in data["above_fold_ctas"][:6]:
        print(f"    CTA: [{c['tag']}] {c['text']} -> {c['href']}")
    print(f"    Screenshots: {data['desktop_screenshot']} | {data['mobile_screenshot']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
