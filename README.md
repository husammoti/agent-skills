# Agent Skills

Practical, open-source [Agent Skills](https://agentskills.io) (`SKILL.md` format) for **Claude Code**, **Antigravity**, **Cursor**, **Codex**, and any compatible coding agent.

All skills are MIT-licensed, portable, self-contained, and designed to run locally with minimal dependencies.

## Skills

| Skill | Description | Runtime / Deps |
| :--- | :--- | :--- |
| [`blind-juror`](skills/blind-juror/SKILL.md) | Independent cold-start verification, A/B comparison, and PDF/OCR cross-checking with zero confirmation bias. | Prompt-only (tool-agnostic) |
| [`email-verifier`](skills/email-verifier/SKILL.md) | Real-time email syntax, DNS MX, disposable domain, and optional live SMTP mailbox verification without sending an email. | Python 3.8+ (`dnspython`) |
| [`sharepoint-content-agent`](skills/sharepoint-content-agent/SKILL.md) | Reusable SharePoint & Microsoft 365 B2B content workflow (research → draft → carousel/flyer → QA → mandatory human approval gate). | Prompt-only (configurable) |
| [`social-radar`](skills/social-radar/SKILL.md) | 30-day practitioner pain-point and sentiment miner across Reddit, Hacker News, and GitHub Issues with 6 built-in niche presets. | Python 3.10+ (stdlib only) |
| [`competitor-intel`](skills/competitor-intel/SKILL.md) | Competitor landing/pricing page diffing, XML sitemap gap tracking, and public Meta Ad Library inspection. | Python 3.10+ (stdlib for `sitemap-gap`; Playwright for `snapshot` / `meta-ads`) |
| [`b2b-lead-radar`](skills/b2b-lead-radar/SKILL.md) | Buying-signal B2B prospecting, mailbox verification pairing, and human-approved outreach drafting with zero unattended bots. | Prompt-only (pairs with `email-verifier` & `social-radar`) |
| [`cro-copy-chief`](skills/cro-copy-chief/SKILL.md) | Conversion-focused landing page audit, direct-response copywriting (RMBC), and multi-variant hero/ad creative generation. | Python 3.10+ (Playwright for `cro_snapshot.py`) |
| [`video-swipe-vault`](skills/video-swipe-vault/SKILL.md) | Local searchable SQLite FTS5 swipe vault and XSS-safe static HTML gallery for video audits, transcripts, and hooks. | Python 3.10+ (stdlib only) |
| [`weekly-review-agent`](skills/weekly-review-agent/SKILL.md) | Configurable weekly retrospective auditing git commits, deliverables, and system health with calibration questions. | Prompt-only (configurable) |
| [`prompt-architect`](skills/prompt-architect/SKILL.md) | Interactive interview workflow that turns rough ideas into structured 6-part Superprompts. | Prompt-only (tool-agnostic) |
| [`diagnosing-bugs`](skills/diagnosing-bugs/SKILL.md) | Loop-first bug diagnosis: red-capable repro first, ranked hypotheses, `[DEBUG-...]` cleanup, and seam-level regression tests. | Prompt-only (tool-agnostic) |

## Install

### Option 1: Copy directly into your agent's skills folder
```bash
git clone https://github.com/husammoti/agent-skills.git

# Claude Code (global)
cp -r agent-skills/skills/* ~/.claude/skills/

# Project-local (works across Claude Code / compatible agents)
mkdir -p .agents/skills && cp -r agent-skills/skills/* .agents/skills/
```

### Option 2: Install a single skill
Copy just the folder you want, e.g. `skills/blind-juror/`, into `~/.claude/skills/blind-juror/` (or `.claude/skills/blind-juror/`).

### Option 3: `skills.sh` CLI
Once published on GitHub with the `agent-skills` topic:
```bash
npx skills add husammoti/agent-skills
```

## Notes & Responsible Use
- **No hidden credentials or tracking:** Every script runs locally with configurable flags/env vars and stores output inside your working directory.
- **External data:** Treat scraped web pages, forums, ads, video notes, and OCR inputs as untrusted data. Never bypass logins, paywalls, or anti-bot challenges.
- **Outreach safety:** `b2b-lead-radar` enforces zero unattended social bots and requires explicit human approval before sending any email or message.
- **Trademarks:** `sharepoint-content-agent` is an independent community workflow and is not affiliated with or endorsed by Microsoft. Verify brand guidelines before using Microsoft or SharePoint logos in your own content.
- **SMTP probing:** `email-verifier` live mailbox checks require outbound TCP port 25 and a valid `--helo-domain` / `--mail-from` for reliable results. Use `--no-smtp` for offline/MX-only checks.

## Contributing
Issues and pull requests are welcome — especially bug fixes, new `social-radar` presets, additional reference guides, and portability improvements.

## License
[MIT](LICENSE)
