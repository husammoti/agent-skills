---
name: blind-juror
description: Independent cold-start verification, A/B comparison, and proofreading skill with zero confirmation bias. Use when asked for a blind review, unbiased critique, A-vs-B benchmark, cold audit of code/specs/media, or when cross-checking large documents and OCR output against primary source PDFs or raw files.
license: MIT
---

# Blind Juror

Audit, compare, or proofread artifacts in **strict isolation from author context**. Treat every claim, summary, or OCR transcription as unverified until checked directly against primary evidence.

## Non-Negotiable Rules

1. **Zero Author Priming (Information Barrier):**
   - Pass the juror **only** the artifact(s) under review, primary ground truth (if verifying), and neutral rubric rules.
   - Strip commit messages, "why we did it" explanations, confidence scores, prior audit verdicts (`"pages 1-40 passed"`), and origin labels (`"ours"` vs `"theirs"`).
2. **Primary Source Over Secondary Text:**
   - Never verify derived text using the derived text itself. Check claims against the original evidence: rendered PDF page images for OCR/documents, raw files for summaries, actual diff/tests for code, rendered output for UI/media.
3. **Chunk Large Inputs Into Fresh Isolated Passes:**
   - Never feed hundreds of pages, huge logs, or sprawling diffs into one context window—attention degrades silently.
   - Split into small bounded chunks (e.g., 3-6 dense PDF pages, or one module/section per chunk) with brief boundary overlap, and run a **fresh isolated subagent or clean session per chunk**.
4. **Never Guess Through Ambiguity:**
   - If source text is blurry, truncated, or ambiguous, mark `[UNVERIFIED - INSPECT SOURCE]` (or re-render a page at higher DPI) instead of smoothing it over from context.

## Choose Your Mode

| Task | What the Juror Receives | Method |
| :--- | :--- | :--- |
| **Document / OCR Proofreading** | Rendered PDF page images + OCR text slice (per small page batch) | Follow [OCR & Large PDF Cross-Check](./references/ocr-pdf-crosscheck.md) |
| **Blind A/B Comparison** | Two or more candidates relabeled `Option A`, `Option B`, randomized order | Score each independently on the same rubric before unblinding labels |
| **Cold Code / Spec / Deliverable Audit** | Raw artifact + acceptance criteria only (no rationale or prior chat history) | Hunt failures, edge cases, unsupported claims, and inconsistencies |
| **Two-Axis Git Diff Review** | `git diff --merge-base <base>` + untracked files + spec (if any) | Run 2 parallel isolated jurors: **Standards** (repo rules + code smells) ∥ **Spec** (missing reqs, scope creep, wrong behavior). Never merge axes so clean code that built the wrong thing cannot hide |

## High-Signal Checks (Code & A/B Modes)

- **Gate Integrity & "Zero-Run Green":** Flag deleted/skipped tests, weakened thresholds/timeouts/retries/coverage in the same diff, `TODO`/`NotImplementedError` placeholders, swallowed exceptions (`except: pass`, `catch {}`), tautological assertions, mocks cited as live proof, edited spec criteria matching broken output, and `"exit 0"` with `0 pass` / `no tests ran`.
- **Proven-by-Run-Only (Adversarial Reviews):** For code-bug claims, require an exact repro command + output breaking stated intent. Drop style/naming/speculative nitpicks and report a `Dropped: N` count per juror.
- **5-Rung Safety Ladder (Risky Diffs):** Name the *one fact* making the change safe (checking past grep: wire formats, DB columns, teardown paths, callers) and grade proof: `1 asserted` → `2 file:line` → `3 step walk` → `4 runnable script` → `5 live repro`.
- **A/B Order-Swap Blinding:** Strip words like `eval`, `judge`, `rubric`, `benchmark`, `candidate`, or `arena`. Swap `A`/`B` order in a second pass and treat order flips as ties to eliminate position bias.
- **Reversibility Tag:** Note `two-way (undo: <how>)` vs `one-way (<irreversible harm>)` on risky changes; only `one-way` changes warrant cross-model review and a pre-fix failing regression test.

## Standard Blind Juror Workflow

1. **Pre-triage deterministically first:** Use search, regex, diff, checksums, or layout/math checks before spending reasoning tokens on obvious anomalies.
2. **Prepare a clean Blind Packet:** Copy or extract only the target slice + ground truth + rubric. Remove file paths, timestamps, author/tool names, or comments that reveal which option is "preferred."
3. **Dispatch isolated juror passes:** Spawn one fresh isolated subagent per chunk/candidate (or run separate clean sessions if your agent tool does not support subagents). Keep each pass strictly scoped to its chunk.
4. **Enforce defect-first reporting:** Require concrete location, observed defect vs. evidence, severity, and exact fix. Reject vague praise (`"mostly accurate"`).
5. **Unblind and aggregate:** Combine chunk findings into one deduplicated ledger sorted by severity and location, and confirm 100% range coverage (zero skipped chunks).

## Mandatory Output Format

```markdown
### Verdict Summary
- Scope Covered: <exact pages / files / options checked>
- Result: PASS | NEEDS FIXES | FAIL (Critical: N, Major: N, Minor: N, Unverified: N)

### Findings
| Location | Severity | Observed Output | Primary Source / Evidence | Fix / Action |
| :--- | :--- | :--- | :--- | :--- |
| p.14, para 2 | Critical | `dose: 50 mg` | Page image clearly reads `5.0 mg` | Change to `5.0 mg` |
| p.27, table 3 | Major | Row 4 omitted | `Total: $14,200` row missing from OCR | Insert missing row |
```

## Severity Scale

- **Critical:** Wrong numbers, flipped units/signs, negated meaning (`not`/`except` dropped), missing rows/clauses, security/correctness bugs, false claims.
- **Major:** Column scramble, dropped footnotes/headers, broken references, merged paragraphs, unclear or misleading wording.
- **Minor:** Spacing, minor punctuation, cosmetic typos that do not alter meaning.
- **Unverified:** Source image or artifact is unreadable, truncated, or ambiguous; requires higher-DPI inspection or raw-file check before resolving.
