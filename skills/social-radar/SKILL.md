---
name: social-radar
description: Mine trailing 30-day practitioner pain points, complaints, bugs, and sentiment across Reddit, Hacker News, and GitHub Issues for any B2B, SaaS, or developer niche. Use when researching user friction, "last 30 days" trends, competitor backlash, or drafting evidence-backed hooks. Zero-dependency Python CLI with configurable sources, presets, and JSON/Markdown output.
license: MIT
---

# Social Radar — 30-Day Practitioner Pain-Point & Sentiment Mining

`social-radar` mines recent discussions across **Reddit** (Atom RSS), **Hacker News** (Algolia API), and **GitHub Issues** (Search API) to surface real practitioner complaints, bugs, pricing backlash, and operational friction over a configurable lookback window (default: 30 days).

Instead of guessing topics from generic SEO blogs, use `social-radar` to pull unfiltered quotes and turn them into evidence-backed product insights, content angles, and outreach hooks.

## Requirements

- Python 3.10+ (standard library only — zero `pip` dependencies).
- Optional: set `GITHUB_TOKEN` in your environment for higher GitHub Search API rate limits.

## When to Activate

- **Content & Hook Research**: Finding grounded pain points and raw quotes before writing carousels, blog posts, emails, or short-form videos.
- **Product & Competitor Audits**: Checking recent complaints, migration friction, or pricing backlash around a tool, framework, or vendor.
- **User Discovery**: Scanning what developers, ops teams, or B2B buyers report breaking in the last 30 days.
- **Trigger phrases**: "social radar", "last 30 days", "mine trends", "reddit complaints", "find pain points for", "what are devs saying about".

## Quick Start

Run the script relative to this skill directory:

```bash
# Default scan (programming, devops, sysadmin, saas + HN + GitHub Issues)
python3 scripts/mine_trends.py --topic "kubernetes cost"

# Use a built-in niche preset
python3 scripts/mine_trends.py --topic "permission inheritance" --preset m365

# Custom subreddits, separate HN/GitHub queries, and specific GitHub repos
python3 scripts/mine_trends.py \
  --topic "vector database latency" \
  --subreddits "MachineLearning,LocalLLaMA,postgres" \
  --hn-query "pgvector latency" \
  --github-repo "pgvector/pgvector" \
  --days 30 \
  --limit 10

# Output raw JSON for downstream automation or agent parsing
python3 scripts/mine_trends.py --topic "sso outage" --sources "reddit,hn" --json

# Save both Markdown and JSON reports to ./social_radar_output (or a custom dir)
python3 scripts/mine_trends.py --topic "ci flakiness" --save --output-dir ./social_radar_output

# List all built-in subreddit presets
python3 scripts/mine_trends.py --list-presets
```

## CLI Flags

| Flag | Default | Description |
| :--- | :--- | :--- |
| `-t`, `--topic` | *(required)* | Core topic or search keywords. |
| `-p`, `--preset` | *(none)* | Built-in subreddit preset (`devtools`, `saas`, `cloud`, `security`, `ai`, `m365`). |
| `-s`, `--subreddits` | `programming,devops,sysadmin,saas` | Comma-separated subreddits (overrides `--preset`). |
| `--hn-query` | same as `--topic` | Override query sent to Hacker News Algolia API. |
| `--github-query` | same as `--topic` | Override query sent to GitHub Issues Search API. |
| `--github-repo` | *(none)* | Comma-separated `owner/repo` filters for GitHub Issues. |
| `--sources` | `reddit,hn,github` | Comma-separated subset of sources to query. |
| `-d`, `--days` | `30` | Trailing lookback window in days (applied to all sources). |
| `-l`, `--limit` | `8` | Max items fetched per subreddit / HN / GitHub query. |
| `--top` | `10` | Max ranked pain points to include in output. |
| `--keywords` | *(none)* | Extra comma-separated niche friction terms to boost scoring. |
| `--include-promo` | `false` | Keep promotional/announcement posts instead of filtering them out. |
| `--json` | `false` | Print structured JSON to stdout instead of Markdown. |
| `--save` | `false` | Write `.md` and `.json` reports to `--output-dir`. |
| `-o`, `--output-dir` | `./social_radar_output` | Output directory used with `--save`. |
| `--list-presets` | `false` | Print available niche presets and exit. |

## Built-in Presets (Examples)

Presets are convenient starting points — override them anytime with `--subreddits`:

- `devtools`: `programming`, `devops`, `webdev`, `softwarearchitecture`
- `saas`: `saas`, `startups`, `entrepreneur`, `b2bmarketing`
- `cloud`: `devops`, `aws`, `kubernetes`, `sre`
- `security`: `netsec`, `cybersecurity`, `sysadmin`, `infosec`
- `ai`: `MachineLearning`, `LocalLLaMA`, `LLMDevs`, `OpenAI`
- `m365`: `sysadmin`, `m365`, `msp`, `sharepoint`

## The 4-Step Sentiment-to-Hook Workflow

1. **Mine Recent Friction**: Query Reddit RSS, Hacker News Algolia, and GitHub Issues over the trailing `--days` window, filtering out outdated posts and deduplicating URLs.
2. **Score & Filter Pain Points**: Rank posts by acute friction signals (`broken`, `outage`, `slow`, `expensive`, `leak`, `migration`, `bug`, `rate limit`, plus any custom `--keywords`) while filtering obvious promotional posts.
3. **Verify Before Quoting**: Open the returned source URLs and pull exact practitioner numbers, error messages, and context. Never invent statistics — keep unverified slots marked as placeholders until backed by real data.
4. **Synthesize Actionable Hooks**: Translate the verified friction into concise, concrete messaging:
   - **Lead with the cost, failure, or friction** — avoid weak yes/no questions (*"Are you struggling with X?"*).
   - **Anchor to a real metric** from the mined thread or your own benchmark.
   - **Pair with a clear visual analogy** (e.g., an overflowing inbox, a propped-open vault door, or a ticking toll meter) for landing pages, carousels, or short-form video.
   - **End with a specific next step or resource CTA** (e.g., link to a checklist, diagnostic script, or teardown).

## Output Notes & Limitations

- Reddit RSS endpoints are rate-limited and may occasionally return HTTP 429/403. Warnings are printed to `stderr` so partial results from Hacker News and GitHub still succeed.
- Unauthenticated GitHub Search API requests are limited (typically 10 requests/minute). Export `GITHUB_TOKEN` to increase limits.
- Hook templates generated by `scripts/mine_trends.py` intentionally avoid fabricating stats or percentages. Always replace `[metric]` placeholders with numbers from verified source threads or first-party measurements.
- Output is printed to stdout by default; nothing is written to disk unless `--save` is passed.
