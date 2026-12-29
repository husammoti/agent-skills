---
name: sharepoint-content-agent
description: Automates daily Microsoft SharePoint and M365 B2B content research, brief drafting, flyer and carousel generation, pre-flight QA, and human-approval-gated publishing for Instagram and LinkedIn. Configurable for any M365 consultant, MSP, or SharePoint agency. Trigger on SharePoint content, M365 social posts, LinkedIn carousels, or daily content agent.
license: MIT
---

# SharePoint & M365 B2B Content Agent

Automates daily Microsoft SharePoint and Microsoft 365 trend research, brief drafting, flyer and carousel rendering, pre-flight QA, and **human-approval-gated** publishing to Instagram and LinkedIn.

## Configuration

Set these variables in your project instructions, environment, or prompt before running the skill:

| Placeholder | Required | Example / Default | Purpose |
| :--- | :--- | :--- | :--- |
| `{{COMPANY_NAME}}` | Yes | `Acme Cloud Partners` | Agency, MSP, or consultancy name for brand lockups and copy |
| `{{OUTPUT_DIR}}` | Yes | `./content-output` | Root folder where dated `<YYYY-MM-DD>/` asset folders are saved |
| `{{BRAND_COLORS}}` | No | Bone `#F4EFE6`, Carbon `#121316`, Accent `#0F6CBD` | Primary light/dark/accent palette for flyers and carousels |
| `{{COMPANY_LOGO_PATH}}` | No | `./assets/company_logo.png` | Transparent brand logo for the 3-logo lockup |
| `{{MS_LOGO_PATH}}` | No | `./assets/microsoft_logo.png` | Optional Microsoft partner/product mark |
| `{{SP_LOGO_PATH}}` | No | `./assets/sharepoint_logo.png` | Optional SharePoint mark |
| `{{CTA_KEYWORD}}` | No | `AUDIT` | Comment/DM lead-magnet keyword used in calls to action |
| `{{SOCIAL_HANDLES}}` | No | `@acmecloud` (IG), `acme-cloud` (LI) | Target publishing handles |
| `{{PUBLISH_CHANNELS}}` | No | `Instagram, LinkedIn` | Enabled live channels after approval |
| `{{SCHEDULE_TIME}}` | No | `08:00 AM local time` | Optional cron/runner trigger time |
| `{{HOOKS_VAULT_PATH}}` | No | `./hooks/negative_hooks.md` | Optional custom library of proven B2B hooks |
| `{{CONTENT_LOG_PATH}}` | No | `./content-output/content_log.md` | Optional log tracking topics, visuals (for 14-day deduplication), and live URLs |
| `{{RENDER_CMD}}` | No | `python3 ./scripts/render_assets.py` | Optional local renderer invoked with `brief.json` |
| `{{MIRROR_DIR}}` | No | *(optional)* | Optional secondary archive folder for dated deliverables |

## Weekly Cadence (5 Flyers + 2 Educational Carousels)

* **Mon–Fri — Direct Response Flyer:** Single-problem diagnostic covering pain points, workflows, migrations, governance, or security (`flyer_portrait.png` 1080×1440 + `flyer.png` 1080×1080 + DM/comment CTA using `{{CTA_KEYWORD}}`).
* **Sat–Sun — Educational Info Carousel:** Architectural governance, rollout, or adoption roadmap (3:4 portrait 1080×1440, 5–10 slides + `carousel.pdf` for LinkedIn).

## Daily Workflow

### 1. Research & Selection
1. **Fresh Session:** Start each day in a clean session (manually or via an automated runner at `{{SCHEDULE_TIME}}`).
2. **Trend Search:** Run at least 3 distinct searches covering the past 7 days:
   * Microsoft SharePoint Online / M365 roadmap and feature updates
   * Microsoft 365 / Copilot security, permissions, and governance issues
   * Migration/governance practitioner discussions and vendor case studies (e.g., AvePoint, ShareGate, community forums)
3. **Hook Selection:** Pull a strong B2B negative/contrarian hook from `{{HOOKS_VAULT_PATH}}` (if configured) or draft one across standard enterprise archetypes (cost leak, broken permission, migration trap, contrarian truth, quiet outage, rollout failure).
4. **Concrete Metric Rule (No Generic Prose):** Every brief must include at least one concrete operational or benchmark metric on the main canvas or Slide 2/3 (time saved, permission sprawl count, storage cost delta, recovery SLA, etc.). Never invent statistics—label internal estimates or cite public sources.
5. **Visual Template & Theme Selection:**
   * **Physical Metaphor Anchor:** Pair abstract M365 concepts with contrasting, realistic 3D or photographic physical metaphors (avoid generic glowing wireframes and floating boxes). For carousels, include a quick recap slide, a one-line takeaway pill, and a clear `[SAVE]` + `[FOLLOW]` CTA slide.
   * **Flyers (Mon–Fri):** Default to an **editorial split-diff** layout—warm light surface / matte dark surface split (`{{BRAND_COLORS}}`), a realistic PowerShell/CLI or config diff snippet, and a 2-column before/after comparison card. Generate one clean master pair (`flyer_portrait.png` + `flyer.png`) rather than spamming multiple style variations.
   * **Carousels (Sat–Sun):** Keep layouts minimal with **zero harsh divider lines**. Approved moods: `minimalist_slate`, `minimalist_concrete`, `minimalist_editorial`, `quiet_luxury`, `scenic_terminal`, `forensic_casefile`, `neumorphic`. Avoid cluttered neon, heavy gridlines, or hard-bordered template boxes.

### 2. Autonomous Generation (Draft Without Blocking)
Generate all local draft deliverables end-to-end without pausing for pre-generation approval:
1. **Prepare Visual Asset:**
   * *Carousels:* Generate or source a native **1080×1440 (3:4)** clean minimal background (`bg.jpg`) with negative space for legible typography.
   * *Flyers:* Generate or source a non-cliché workplace/physical-metaphor visual (`hero.jpg`), or render a product-led PowerShell/CLI diff graphic. If `{{CONTENT_LOG_PATH}}` exists, check the past 14 days to avoid repeating the same topic or visual metaphor. Describe the visual choice in the brief so the user can swap it before publishing.
2. **Render Deliverables:** Save outputs to `{{OUTPUT_DIR}}/<YYYY-MM-DD>/` (using `{{RENDER_CMD}}` with `brief.json`, HTML/CSS + headless browser, or your preferred design pipeline):
   * Flyers: `flyer_portrait.png` (1080×1440) and `flyer.png` (1080×1080)
   * Carousels: `slide-1-hook.png` … `slide-N-cta.png` (1080×1440) and `carousel.pdf`
   * Companion files: `brief.json`, `copy.txt`, `preview.html`, and `preview_grid.png`
   * Optionally mirror the dated folder to `{{MIRROR_DIR}}/<YYYY-MM-DD>/`.
3. **Dual-Gate Quality Verification:**
   * **Structural Invariants Check:** Verify exact canvas dimensions, safe margins, logo contrast, font legibility on mobile, caption length, hashtag count, audio track metadata, and zero missing files.
   * **Blind Visual & Copy Review:** Review the rendered PNGs cold (ideally via a separate read-only reviewer/subagent) for clipping, overlap, weak contrast, AI-slop phrasing, and whether the hook communicates the problem in under 2 seconds. Fix any defects before presenting the brief.

### 3. Present Deliverables & Human Approval Gate
Present the completed package using [`references/output_template.md`](references/output_template.md), and **stop strictly at this approval line**:

> `Reply APPROVE TO POST (or specify channel: POST INSTAGRAM / POST LINKEDIN) to publish live, or provide feedback to revise.`

Never publish to any live social media channel before receiving explicit human approval.

### 4. Publishing Execution (Explicit Approval Only)
Once approved for `{{PUBLISH_CHANNELS}}`:
* Publish only the approved channel(s) using your configured publishing script, CLI, or social MCP integration for `{{SOCIAL_HANDLES}}`.
* Verify and report the live post URL(s) and ID(s).
* Append the date, topic, hook, visual metaphor, and live URL(s) to `{{CONTENT_LOG_PATH}}` (if configured) to power future deduplication.

## Copy, Audio, Logos & Layout Standards

* **Captions (`copy.txt`):**
  * Line 1 hook **≤125 characters** (no greetings, no hashtags on line 1).
  * Scannable short paragraphs with restrained section emojis (e.g., 💸/⚠️ problem, 📉 impact, 🛠️ fix, 🔐 governance, 📩 CTA, 🏷️ hashtags).
  * Include 2–3 natural search keywords (e.g., *SharePoint governance*, *Microsoft 365 migration*, *Copilot readiness*).
  * **3–5 targeted hashtags max** (never use generic tags like `#fyp` or `#viral`).
  * **Anti-slop engineer voice:** Write plainly and concretely; ban cliché filler such as *delve, seamless, leverage, game-changer, tapestry, paradigm, bespoke, unlock, elevate*.
* **Instagram Audio Pairing:** Always include an exact commercial track title, artist, and Instagram audio search query (plus a fallback mood) at the bottom of `copy.txt`—never leave generic stock filenames like `bg_music_01.mp3`. Select from [`references/audio_catalog.md`](references/audio_catalog.md).
* **3-Logo Lockup (Optional/Recommended):** Place `{{COMPANY_LOGO_PATH}}`, `{{MS_LOGO_PATH}}`, and `{{SP_LOGO_PATH}}` together with automatic dark/light contrast inversion (if you hold Microsoft partner/trademark usage rights—otherwise use only your own brand mark). Use a clean header island on flyers and a centered footer strip on carousels.
* **Layout & Typography Rules:**
  * Snap spacing to an **8pt grid** with inner card padding strictly smaller than outer canvas margins (`P_inner < M_outer`).
  * Maintain mobile-legible type (body copy **≥18pt** on a 1080px-wide canvas; strong headline-to-body scale contrast).
  * Use concentric corner radii (`R_outer = R_inner + padding`) and `tabular-nums` for metrics and timestamps.
