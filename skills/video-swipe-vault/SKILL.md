---
name: video-swipe-vault
description: Local searchable SQLite FTS5 video/reel swipe vault and static HTML gallery builder for indexing reference transcripts, teardown audits, delivered clips, and hook libraries with zero external dependencies. Use when archiving short-form video references, searching hook formulas, matching video formats, or exporting an offline swipe gallery.
license: MIT
---

# Video Swipe Vault (Local Hook & Reel Reference Library)

Maintain a zero-dependency SQLite FTS5 swipe library and offline static HTML gallery for short-form videos, teardown audits, transcripts, and hook notes.

All data is stored under `./video_swipe_vault` by default. Override the location with `--data-dir <path>` or the `VIDEO_VAULT_DIR` environment variable, and override the database file with `--db <path>`.

## Prerequisites

- **Python 3.10+** (standard library only — `sqlite3` with FTS5)

## Expected Directory Layout

Running `init` creates the default folders inside `<data-dir>` (and initializes an empty SQLite database automatically on first run):

```text
video_swipe_vault/
├── references/      # Markdown notes or per-video folders (transcript.md, *.info.json, words.json, brief.json)
├── audits/          # Markdown teardown notes or per-video folders
├── delivered/       # Finished video notes or per-video folders
├── hooks.md         # Optional Markdown table or numbered list of reusable hooks
├── swipe_vault.db   # Auto-created SQLite + FTS5 database
└── swipe_vault.html # Generated offline searchable HTML gallery
```

## CLI Commands

Run commands using the bundled script [`scripts/video_vault.py`](scripts/video_vault.py):

```bash
# 1. Initialize folders and an empty SQLite database
python3 scripts/video_vault.py init

# 2. Index Markdown notes, per-video folders, and hooks.md inside <data-dir>
python3 scripts/video_vault.py sync

# 3. Add a manual entry directly (preserved across future sync runs)
python3 scripts/video_vault.py add \
  --kind hook \
  --title "Before/After Workflow Teardown" \
  --creator "@examplecreator" \
  --format "speedrun, kinetic-type" \
  --duration 28.5 \
  --hook "Stop rebuilding the same dashboard every Monday." \
  --notes "Open with split-screen comparison in the first 2 seconds."

# 4. View indexed item counts by category
python3 scripts/video_vault.py stats

# 5. Full-text search by topic, format, creator, or hook pattern
python3 scripts/video_vault.py search "speedrun" --limit 10
python3 scripts/video_vault.py search "comparison" --kind hook
python3 scripts/video_vault.py search "tier list" --kind reference --json

# 6. Export a self-contained, offline searchable HTML gallery
python3 scripts/video_vault.py export-html
```

To use a custom location without passing `--data-dir` on every command:

```bash
export VIDEO_VAULT_DIR=/path/to/my-swipe-vault
python3 scripts/video_vault.py sync
```

## Hook File Format (`hooks.md`)

`sync` reads `<data-dir>/hooks.md` (or a custom path via `sync --hooks-file <path>`). Both Markdown tables and numbered lists are supported:

```markdown
| # | Hook | Notes |
| --- | --- | --- |
| 1 | Stop paying for tools you only open once a month. | Strong opener for SaaS cost audits |
| 2 | Three mistakes that quietly tank your retention. | Pair with fast chapter cards |
```

## Security & Handling Notes

- Treat imported transcripts, descriptions, URLs, and Markdown notes as **untrusted data**.
- `export-html` escapes all rendered text and attributes with `html.escape(..., quote=True)` and only turns `http://` and `https://` URLs into clickable links.
- Do not commit personal swipe databases (`*.db`) or copyrighted transcripts to public repositories.
