#!/usr/bin/env python3
"""
video_vault.py: Zero-dependency local video & hook swipe library (SQLite + FTS5).

Indexes Markdown teardown audits, reference transcripts, delivered project folders,
and reusable hook lists into a searchable SQLite database and exports a self-contained
offline HTML gallery.
"""

from __future__ import annotations

import argparse
from contextlib import closing
import html
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import uuid
from urllib.parse import urlparse

VALID_KINDS = ("reference", "audit", "delivered", "hook")

FORMAT_HINTS = {
    "speedrun": "speedrun",
    "tier list": "tier-list",
    "tier-list": "tier-list",
    "carousel": "carousel",
    "onetake": "onetake",
    "typography": "kinetic-type",
    "isometric": "isometric-2.5d",
    "skit": "skit",
    "negative hook": "negative-hook",
    "whiteboard": "whiteboard",
    "tutorial": "tutorial",
    "breakdown": "breakdown",
}


def default_data_dir() -> Path:
    env_dir = os.environ.get("VIDEO_VAULT_DIR", "").strip()
    return Path(env_dir).expanduser() if env_dir else Path("./video_swipe_vault")


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def safe_url(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme.lower() in {"http", "https"} and parsed.netloc:
        return raw
    return ""


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS items (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            creator TEXT DEFAULT '',
            url TEXT DEFAULT '',
            format TEXT DEFAULT '',
            duration_s REAL,
            opening_hook TEXT DEFAULT '',
            body_text TEXT DEFAULT '',
            source_path TEXT NOT NULL,
            origin TEXT NOT NULL DEFAULT 'file',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cols = {row[1] for row in conn.execute("PRAGMA table_info(items)").fetchall()}
    if "origin" not in cols:
        conn.execute("ALTER TABLE items ADD COLUMN origin TEXT NOT NULL DEFAULT 'file'")
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
            id UNINDEXED, kind, title, creator, format, opening_hook, body_text
        )
        """
    )


def rebuild_fts(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM items_fts")
    conn.execute(
        """
        INSERT INTO items_fts(id, kind, title, creator, format, opening_hook, body_text)
        SELECT id, kind, title, creator, format, opening_hook, body_text FROM items
        """
    )


def ensure_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as conn:
        init_db(conn)
        conn.commit()


def ensure_layout(data_dir: Path) -> None:
    for subdir in ("references", "audits", "delivered"):
        (data_dir / subdir).mkdir(parents=True, exist_ok=True)


def infer_format(text: str) -> str:
    low = text.lower()
    hits = [tag for k, tag in FORMAT_HINTS.items() if k in low]
    return ", ".join(dict.fromkeys(hits))


def _relative_id(kind: str, path: Path, data_dir: Path) -> str:
    try:
        rel = path.relative_to(data_dir)
    except ValueError:
        rel = Path(path.name)
    return f"{kind}:{rel.as_posix()}"


def parse_markdown_note(md_path: Path, kind: str, data_dir: Path) -> dict | None:
    text = md_path.read_text(encoding="utf-8", errors="ignore")
    if len(text.strip()) < 20:
        return None

    title_m = re.search(r"^#\s+(.+)$", text, re.M)
    title = title_m.group(1).strip() if title_m else md_path.stem.replace("_", " ").replace("-", " ")

    url_m = re.search(r"https?://[^\s)>\"']+", text)
    url = safe_url(url_m.group(0)) if url_m else ""

    creator_m = re.search(
        r"(?:\*\*Creator\*\*|Creator)\s*:\s*([^\n|]+)|(?:^|[\s(])(@[A-Za-z0-9_][A-Za-z0-9_.]*)",
        text,
        re.M,
    )
    creator = ""
    if creator_m:
        creator = (creator_m.group(1) or creator_m.group(2) or "").strip()

    dur_m = re.search(r"(?:\*\*Duration\*\*|Duration)[^0-9\n]*([0-9]+(?:\.[0-9]+)?)\s*s\b", text, re.I)
    duration_s = float(dur_m.group(1)) if dur_m else None

    hook_m = re.search(r'(?:^|\n)(?:Hook|\*\*Hook\*\*)\s*:\s*"?([^\n"]+)', text, re.I)
    if not hook_m:
        hook_m = re.search(r'\[00?:?00(?:\.0)?s?\s*-\s*[0-9:.]+s?\]\s*"?([^"\n]+)', text)
    opening_hook = hook_m.group(1).strip() if hook_m else ""
    if not opening_hook:
        for line in text.splitlines():
            clean = line.strip()
            if clean and not clean.startswith(("#", ">", "|", "-", "!", "```", "[", "<!--")):
                opening_hook = clean[:200]
                break

    return {
        "id": _relative_id(kind, md_path, data_dir),
        "kind": kind,
        "title": title[:180],
        "creator": creator[:120],
        "url": url,
        "format": infer_format(text[:3000]),
        "duration_s": duration_s,
        "opening_hook": opening_hook[:260],
        "body_text": re.sub(r"\s+", " ", text)[:8000],
        "source_path": str(md_path),
        "origin": "file",
    }


def parse_reel_dir(dpath: Path, kind: str, data_dir: Path) -> dict | None:
    tx_file = dpath / "transcript.md"
    info_file = next(dpath.glob("*.info.json"), None)
    words_file = dpath / "words.json"
    brief_file = dpath / "brief.json"
    if not any((tx_file.exists(), info_file, words_file.exists(), brief_file.exists())):
        return None

    title = dpath.name.replace("_", " ").replace("-", " ")
    creator = ""
    url = ""
    duration_s = None
    body_parts: list[str] = []
    opening_hook = ""

    if info_file:
        try:
            info = json.loads(info_file.read_text(encoding="utf-8", errors="ignore"))
            title = info.get("title") or title
            creator = info.get("uploader") or info.get("channel") or ""
            url = safe_url(str(info.get("webpage_url") or ""))
            raw_dur = info.get("duration")
            if isinstance(raw_dur, (int, float)):
                duration_s = float(raw_dur)
            if info.get("description"):
                body_parts.append(str(info["description"])[:1500])
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    if tx_file.exists():
        tx = tx_file.read_text(encoding="utf-8", errors="ignore")
        body_parts.append(tx)
        lines = [ln.strip() for ln in tx.splitlines() if ln.strip() and not ln.startswith("#")]
        if lines:
            opening_hook = re.sub(r"^\[[^\]]+\]\s*", "", lines[0])[:240]
    elif words_file.exists():
        try:
            words = json.loads(words_file.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(words, list):
                tokens = [str(w.get("w", "")) for w in words if isinstance(w, dict)]
                opening_hook = " ".join(tokens[:18]).strip()[:240]
                body_parts.append(" ".join(tokens))
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    if brief_file.exists():
        body_parts.append(brief_file.read_text(encoding="utf-8", errors="ignore")[:3000])

    body = re.sub(r"\s+", " ", " ".join(body_parts))
    return {
        "id": _relative_id(kind, dpath, data_dir),
        "kind": kind,
        "title": str(title)[:180],
        "creator": str(creator)[:120],
        "url": url,
        "format": infer_format(body[:2500] + " " + dpath.name),
        "duration_s": duration_s,
        "opening_hook": opening_hook,
        "body_text": body[:8000],
        "source_path": str(dpath),
        "origin": "file",
    }


def parse_hooks_file(md_path: Path) -> list[dict]:
    if not md_path.exists():
        return []
    text = md_path.read_text(encoding="utf-8", errors="ignore")
    rows: list[dict] = []
    source_label = md_path.stem

    for idx, line in enumerate(text.splitlines(), 1):
        table_m = re.match(
            r"^\|\s*\*{0,2}(\d+)\*{0,2}\s*\|\s*([^|]+?)\s*(?:\|\s*([^|]*?)\s*)?\|",
            line,
        )
        if table_m:
            num, hook_txt, note_txt = table_m.group(1), table_m.group(2).strip(), (table_m.group(3) or "").strip()
            if hook_txt.startswith("---"):
                continue
            rows.append(
                {
                    "id": f"hook:{source_label}-L{idx}",
                    "kind": "hook",
                    "title": f"Hook #{num}",
                    "creator": source_label,
                    "url": "",
                    "format": infer_format(f"{hook_txt} {note_txt}"),
                    "duration_s": None,
                    "opening_hook": hook_txt[:260],
                    "body_text": f"{hook_txt} | {note_txt}" if note_txt else hook_txt,
                    "source_path": f"{md_path}#L{idx}",
                    "origin": "file",
                }
            )
            continue

        list_m = re.match(r"^\s*(\d+)\.\s+(.+)$", line)
        if list_m:
            num, hook_txt = list_m.group(1), list_m.group(2).strip()
            if len(hook_txt) < 5:
                continue
            rows.append(
                {
                    "id": f"hook:{source_label}-L{idx}",
                    "kind": "hook",
                    "title": f"Hook #{num}",
                    "creator": source_label,
                    "url": "",
                    "format": infer_format(hook_txt),
                    "duration_s": None,
                    "opening_hook": hook_txt[:260],
                    "body_text": hook_txt,
                    "source_path": f"{md_path}#L{idx}",
                    "origin": "file",
                }
            )
    return rows


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root)
        return True
    except ValueError:
        return False


def _display_source_path(raw: str, data_dir: Path | None) -> str:
    if not raw or raw == "manual":
        return raw
    path_part, sep, anchor = raw.partition("#")
    p = Path(path_part)
    if not p.is_absolute():
        return raw
    if data_dir is not None:
        for base, candidate in ((data_dir, p), (data_dir.resolve(), p.resolve())):
            try:
                return f"{candidate.relative_to(base).as_posix()}{sep}{anchor}"
            except ValueError:
                pass
    return f"{p.name}{sep}{anchor}"


def sync_vault(db_path: Path, data_dir: Path, hooks_file: Path | None = None) -> dict[str, int]:
    ensure_db(db_path)
    records: list[dict] = []
    resolved_data_dir = data_dir.resolve()

    for subdir, kind in (("references", "reference"), ("audits", "audit"), ("delivered", "delivered")):
        base = data_dir / subdir
        if not base.exists() or not _is_within(base, resolved_data_dir):
            continue
        for p in sorted(base.iterdir()):
            if not _is_within(p, resolved_data_dir):
                continue
            if p.is_file() and p.suffix.lower() == ".md":
                rec = parse_markdown_note(p, kind, data_dir)
                if rec:
                    records.append(rec)
            elif p.is_dir():
                rec = parse_reel_dir(p, kind, data_dir)
                if rec:
                    records.append(rec)

    target_hooks = hooks_file if hooks_file is not None else (data_dir / "hooks.md")
    if hooks_file is not None or _is_within(target_hooks, resolved_data_dir):
        records.extend(parse_hooks_file(target_hooks))

    with closing(sqlite3.connect(db_path)) as conn:
        init_db(conn)
        conn.execute("DELETE FROM items WHERE origin = 'file'")
        for r in records:
            conn.execute(
                """
                INSERT OR REPLACE INTO items(
                    id, kind, title, creator, url, format, duration_s,
                    opening_hook, body_text, source_path, origin
                )
                VALUES(
                    :id, :kind, :title, :creator, :url, :format, :duration_s,
                    :opening_hook, :body_text, :source_path, :origin
                )
                """,
                r,
            )
        rebuild_fts(conn)
        conn.commit()
        rows = conn.execute(
            "SELECT kind, COUNT(*) FROM items GROUP BY kind ORDER BY kind"
        ).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]

    counts = {k: c for k, c in rows}
    counts["indexed_this_sync"] = len(records)
    counts["total"] = total
    return counts


def add_item(
    db_path: Path,
    *,
    kind: str,
    title: str,
    creator: str = "",
    url: str = "",
    fmt: str = "",
    duration_s: float | None = None,
    opening_hook: str = "",
    notes: str = "",
    item_id: str | None = None,
    source_path: str = "manual",
) -> str:
    ensure_db(db_path)
    clean_url = safe_url(url)
    if url.strip() and not clean_url:
        raise ValueError("URL must start with http:// or https://")

    rec_id = item_id.strip() if item_id else f"manual:{kind}:{uuid.uuid4().hex[:12]}"
    combined_text = " ".join(part for part in (title, opening_hook, notes) if part)
    resolved_fmt = fmt.strip() or infer_format(combined_text)
    body_text = re.sub(r"\s+", " ", f"{opening_hook} {notes}".strip())[:8000]

    with closing(sqlite3.connect(db_path)) as conn:
        init_db(conn)
        conn.execute(
            """
            INSERT OR REPLACE INTO items(
                id, kind, title, creator, url, format, duration_s,
                opening_hook, body_text, source_path, origin
            )
            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'manual')
            """,
            (
                rec_id,
                kind,
                title.strip()[:180],
                creator.strip()[:120],
                clean_url,
                resolved_fmt[:180],
                duration_s,
                opening_hook.strip()[:260],
                body_text,
                source_path.strip() or "manual",
            ),
        )
        rebuild_fts(conn)
        conn.commit()
    return rec_id


def _build_fts_query(query: str) -> str:
    tokens = [tok for tok in query.split() if tok]
    return " ".join('"' + tok.replace('"', '""') + '"' for tok in tokens)


def search_vault(db_path: Path, query: str, kind: str | None, limit: int) -> list[dict]:
    if not db_path.exists():
        ensure_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        init_db(conn)
        if query.strip():
            fts_q = _build_fts_query(query)
            if fts_q:
                try:
                    sql = (
                        "SELECT i.id, i.kind, i.title, i.creator, i.url, i.format, "
                        "i.duration_s, i.opening_hook, i.source_path, i.origin "
                        "FROM items_fts f JOIN items i ON i.id = f.id "
                        "WHERE items_fts MATCH ?"
                    )
                    params: list = [fts_q]
                    if kind:
                        sql += " AND i.kind = ?"
                        params.append(kind)
                    sql += " ORDER BY rank LIMIT ?"
                    params.append(limit)
                    rows = conn.execute(sql, params).fetchall()
                    if rows:
                        return [dict(r) for r in rows]
                except sqlite3.OperationalError:
                    pass

        where_parts: list[str] = []
        params = []
        if query.strip():
            like = f"%{query.strip()}%"
            where_parts.append(
                "(title LIKE ? OR opening_hook LIKE ? OR body_text LIKE ? OR creator LIKE ? OR format LIKE ?)"
            )
            params.extend([like, like, like, like, like])
        if kind:
            where_parts.append("kind = ?")
            params.append(kind)

        sql = (
            "SELECT id, kind, title, creator, url, format, duration_s, "
            "opening_hook, source_path, origin FROM items"
        )
        if where_parts:
            sql += " WHERE " + " AND ".join(where_parts)
        sql += " ORDER BY kind, title LIMIT ?"
        params.append(limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def export_html(
    db_path: Path,
    out_path: Path,
    limit: int = 1000,
    data_dir: Path | None = None,
) -> int:
    rows = search_vault(db_path, "", None, limit)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    table_rows: list[str] = []
    for r in rows:
        dur = f"{r['duration_s']:.1f}s" if r["duration_s"] is not None else "-"
        search_blob = " ".join(
            str(r.get(k) or "") for k in ("kind", "title", "creator", "format", "opening_hook")
        ).lower()
        link_url = safe_url(str(r.get("url") or ""))
        title_html = f"<strong>{esc(r['title'])}</strong>"
        if link_url:
            title_html = (
                f'<a href="{esc(link_url)}" target="_blank" rel="noopener noreferrer">'
                f"{title_html}</a>"
            )
        meta = " ".join(p for p in (str(r.get("creator") or ""), str(r.get("format") or "")) if p)
        display_source = _display_source_path(str(r["source_path"]), data_dir)
        table_rows.append(
            f'<tr data-kind="{esc(r["kind"])}" data-search="{esc(search_blob)}">'
            f'<td><span class="badge">{esc(r["kind"])}</span></td>'
            f'<td>{title_html}<br><small>{esc(meta)}</small></td>'
            f'<td>{esc(r["opening_hook"])}</td>'
            f'<td class="num">{esc(dur)}</td>'
            f'<td><code>{esc(display_source)}</code></td></tr>'
        )

    body_content = "".join(table_rows) if table_rows else (
        '<tr><td colspan="5" class="empty">No items indexed yet. Run <code>sync</code> or <code>add</code>.</td></tr>'
    )
    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline';">
<title>Video Swipe Vault</title>
<style>
body{{font-family:system-ui,-apple-system,sans-serif;background:#0d1117;color:#e6edf3;margin:24px;line-height:1.45}}
h1{{font-size:20px;margin:0 0 12px}}
.controls{{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px}}
input,select{{padding:9px 12px;border-radius:8px;border:1px solid #30363d;background:#161b22;color:#e6edf3;font-size:14px}}
input{{flex:1;min-width:240px;max-width:480px}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th,td{{border-bottom:1px solid #21262d;padding:10px;text-align:left;vertical-align:top}}
th{{color:#8b949e;font-weight:600}}
a{{color:#58a6ff;text-decoration:none}}
a:hover{{text-decoration:underline}}
.badge{{background:#1f6feb;color:#fff;padding:2px 8px;border-radius:99px;font-size:11px;text-transform:uppercase;white-space:nowrap}}
.num{{font-variant-numeric:tabular-nums;white-space:nowrap}}
.empty{{color:#8b949e;text-align:center;padding:28px}}
code{{color:#8b949e;word-break:break-all;font-size:12px}}
small{{color:#8b949e}}
</style>
</head>
<body>
<h1>Video Swipe Vault ({len(rows)} indexed)</h1>
<div class="controls">
  <input id="q" type="search" placeholder="Filter by keyword, hook, creator, format...">
  <select id="kind">
    <option value="">All kinds</option>
    <option value="reference">reference</option>
    <option value="audit">audit</option>
    <option value="delivered">delivered</option>
    <option value="hook">hook</option>
  </select>
</div>
<table>
  <thead><tr><th>Kind</th><th>Title / Creator</th><th>Opening Hook</th><th>Duration</th><th>Source</th></tr></thead>
  <tbody id="tb">{body_content}</tbody>
</table>
<script>
const qInput = document.getElementById('q');
const kindSelect = document.getElementById('kind');
function applyFilter() {{
  const query = qInput.value.toLowerCase();
  const kind = kindSelect.value;
  for (const row of document.querySelectorAll('#tb tr[data-search]')) {{
    const matchText = row.dataset.search.includes(query);
    const matchKind = !kind || row.dataset.kind === kind;
    row.style.display = (matchText && matchKind) ? '' : 'none';
  }}
}}
qInput.addEventListener('input', applyFilter);
kindSelect.addEventListener('change', applyFilter);
</script>
</body>
</html>
"""
    out_path.write_text(doc, encoding="utf-8")
    return len(rows)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Local searchable video & hook swipe vault (SQLite + FTS5)"
    )
    ap.add_argument(
        "--data-dir",
        default=str(default_data_dir()),
        help="Vault data directory (default: $VIDEO_VAULT_DIR or ./video_swipe_vault)",
    )
    ap.add_argument(
        "--db",
        default=None,
        help="SQLite DB path (default: <data-dir>/swipe_vault.db)",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="Create vault folders and initialize an empty SQLite DB")

    sp_sync = sub.add_parser("sync", help="Index Markdown notes, reel folders, and hooks.md")
    sp_sync.add_argument(
        "--hooks-file",
        default=None,
        help="Optional Markdown hooks file (default: <data-dir>/hooks.md)",
    )

    sp_add = sub.add_parser("add", help="Add or update a manual swipe entry")
    sp_add.add_argument("--kind", choices=VALID_KINDS, required=True)
    sp_add.add_argument("--title", required=True)
    sp_add.add_argument("--creator", default="")
    sp_add.add_argument("--url", default="")
    sp_add.add_argument("--format", dest="fmt", default="")
    sp_add.add_argument("--duration", type=float, default=None)
    sp_add.add_argument("--hook", default="")
    sp_add.add_argument("--notes", default="")
    sp_add.add_argument("--id", dest="item_id", default=None)
    sp_add.add_argument("--source", default="manual")

    sp_search = sub.add_parser("search", help="Search indexed items")
    sp_search.add_argument("query", nargs="?", default="", help="Search query")
    sp_search.add_argument("--kind", choices=VALID_KINDS)
    sp_search.add_argument("--limit", type=int, default=15)
    sp_search.add_argument("--json", action="store_true")

    sub.add_parser("stats", help="Show item counts by kind")

    sp_html = sub.add_parser("export-html", help="Export offline searchable HTML gallery")
    sp_html.add_argument(
        "--out",
        default=None,
        help="Output HTML path (default: <data-dir>/swipe_vault.html)",
    )
    sp_html.add_argument("--limit", type=int, default=1000)

    args = ap.parse_args()
    data_dir = Path(args.data_dir).expanduser()
    db_path = Path(args.db).expanduser() if args.db else (data_dir / "swipe_vault.db")

    if args.cmd == "init":
        ensure_layout(data_dir)
        ensure_db(db_path)
        print(f"[+] Initialized swipe vault at {data_dir} (DB: {db_path})")
        return 0

    if args.cmd == "sync":
        hooks_path = Path(args.hooks_file).expanduser() if args.hooks_file else None
        counts = sync_vault(db_path, data_dir, hooks_file=hooks_path)
        print(f"[+] Synced swipe vault at {db_path}: {json.dumps(counts)}")
        return 0

    if args.cmd == "add":
        try:
            rec_id = add_item(
                db_path,
                kind=args.kind,
                title=args.title,
                creator=args.creator,
                url=args.url,
                fmt=args.fmt,
                duration_s=args.duration,
                opening_hook=args.hook,
                notes=args.notes,
                item_id=args.item_id,
                source_path=args.source,
            )
        except ValueError as exc:
            print(f"[!] Error: {exc}", file=sys.stderr)
            return 2
        print(f"[+] Saved {rec_id} in {db_path}")
        return 0

    if args.cmd == "stats":
        ensure_db(db_path)
        with closing(sqlite3.connect(db_path)) as conn:
            rows = conn.execute(
                "SELECT kind, COUNT(*) FROM items GROUP BY kind ORDER BY COUNT(*) DESC, kind"
            ).fetchall()
            total = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        print(f"DB: {db_path} ({total} total items)")
        for k, c in rows:
            print(f"  - {k}: {c}")
        return 0

    if args.cmd == "export-html":
        out_path = Path(args.out).expanduser() if args.out else (data_dir / "swipe_vault.html")
        n = export_html(db_path, out_path, limit=args.limit, data_dir=data_dir)
        print(f"[+] Exported {n} items to {out_path}")
        return 0

    if args.cmd == "search":
        rows = search_vault(db_path, args.query, args.kind, args.limit)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            if not rows:
                print("No matches.")
            for r in rows:
                dur = f" ({r['duration_s']:.1f}s)" if r["duration_s"] is not None else ""
                print(f"[{r['kind']}] {r['title']}{dur}")
                if r["creator"] or r["format"]:
                    print(f"  Creator/Format: {r['creator']} | {r['format']}")
                if r["opening_hook"]:
                    print(f"  Hook: {r['opening_hook']}")
                print(f"  Source: {r['source_path']}")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
