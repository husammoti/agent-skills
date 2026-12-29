---
name: diagnosing-bugs
description: Loop-first bug diagnosis and root-cause fixing workflow. Enforces building a fast, deterministic, red-capable reproduction before forming hypotheses, testing ranked falsifiable guesses one variable at a time with clean debug tags, landing a failing regression test at the right seam, and verifying full cleanup. Works across Claude Code, Antigravity, Cursor, and Codex.
license: MIT
---

# Diagnosing Bugs

Fix bugs with evidence instead of guesswork. **No red-capable repro command, no hypothesizing.**

## When to Activate

- Flaky or persistent bugs, regressions, failing builds/tests, unexpected runtime behavior, or performance drops.
- Whenever you are tempted to guess at a fix without having watched the bug fail on demand.

## 6-Phase Loop

### Phase 1: Build a Red-Capable Feedback Loop
- Find or write the **fastest deterministic command** that reliably fails on the bug (unit test, CLI call, `curl`, minimal script) and redact any secrets/PII before printing output.
- If the bug cannot be reproduced automatically (hardware, live UI, third-party webhook), build a short human-in-the-loop check script with exact steps and pass/fail prompts.
- **Stop rule:** Do not move to Phase 2 until you have seen the command actually go **red**.

### Phase 2: Minimize the Repro
- Strip unrelated inputs, flags, fixtures, and steps until every remaining element is load-bearing.
- Record the exact failing command and shortest error signature.

### Phase 3: Rank 3–5 Falsifiable Hypotheses
- Write hypotheses that can be disproved in one step:
  - *`H1:` If `<cause X>`, then `<changing Y / inspecting Z>` will produce `<observable outcome>`.*
- **Two-strikes premise rule:** If two fixes sharing one assumption fail the same gate, stop patching. Write the shared assumption in one sentence and run an observation that directly tests *that assumption* before fix #3.

### Phase 4: Probe One Variable at a Time
- For correctness bugs: use temporary probes marked with a unique grep-able tag (e.g., `[DEBUG-94a2]`) so cleanup is 100% deterministic.
- For performance bugs: **measure or bisect** (timers, query plans, profiling) instead of sprinkling print logs.
- Update hypothesis status (`CONFIRMED` / `DISPROVED`) after each single-variable test.

### Phase 5: Lock the Regression Test, Then Fix Root Cause
- Write the narrowest test that fails **at the right seam** (the smallest shared layer owning the invariant) and watch it fail pre-fix.
- If no clean seam exists to test the bug without heavy mocking, note that explicitly as an architecture finding.
- Apply the minimal root-cause fix once in shared code — never patch symptoms across callers.

### Phase 6: Clean Up & Verify
- Remove every temporary debug tag (`grep`/`rg` for `[DEBUG-...]` returns **0 hits**).
- Re-run the regression test and relevant suite; never claim green from `"0 tests ran"`.
- Note the root hypothesis, exact repro command, and (if tests use mocks) `no_claim=<what green does not prove>` in your commit message or summary.
