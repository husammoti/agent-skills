# Large PDF & OCR Blind Cross-Check Playbook

OCR errors survive normal proofreading because wrong output still reads like fluent prose—especially flipped digits (`50` vs `5.0`, `1,850` vs `1,050`), dropped negations (`not`), skipped footnotes, and scrambled multi-column layouts.

**Core rule:** Never proofread OCR output using the PDF's embedded text layer. Always check OCR text against **visually rendered page images**.

---

## 1. Zero-Token Deterministic Pre-Scan

Before reviewing pages visually, run a fast text scan on the OCR output to flag high-probability defects across hundreds of pages in seconds:

```bash
# Flag mixed letter/digit confusions, mojibake, broken words, and odd spacing
rg -n '[A-Za-z][0-9]|[0-9][A-Za-z]|\ufffd|\|\||[a-z]-\s+[a-z]' ocr_output.txt
```

Also check programmatically (or with a quick script) for:
- **Page count & number continuity:** Compare PDF total pages against page headers/markers in OCR (`missing pages`, `duplicate pages`).
- **Numeric consistency:** Tables whose sub-items do not sum to printed totals, mismatched dates, broken decimals (`12. 4` or `12,4OO`).
- **Dropped sections:** Sudden jumps in chapter/clause/figure numbering (`Section 3.2` -> `Section 3.4`).

Feed any flagged hotspots to the juror batches **as page numbers to inspect**, without priming the juror on what error to expect.

---

## 2. Render Pages as Visual Ground Truth

Render bounded batches (3-6 pages per batch) at 150-200 DPI. Avoid loading 100 images into one prompt or context window.

```bash
# Option A: poppler-utils (fast, widely available)
mkdir -p batch_01
pdftoppm -png -r 180 -f 1 -l 5 source.pdf batch_01/page

# Re-render a single dense/blurry page at 300 DPI for fine print or subscripts
pdftoppm -png -r 300 -f 14 -l 14 source.pdf batch_01/page_14_hd
```

```python
# Option B: PyMuPDF (if poppler is unavailable)
import os
import fitz

os.makedirs("batch_01", exist_ok=True)
doc = fitz.open("source.pdf")
for p in range(0, 5):  # 0-indexed batch
    pix = doc[p].get_pixmap(dpi=180)
    pix.save(f"batch_01/page_{p+1:04d}.png")
```

## 3. Slice & Isolate Chunks (Prevent Context Rot)

- **Batch size:**
  - Dense tables, legal/medical/engineering specs, two-column academic papers: **2-3 pages per fresh juror**.
  - Standard single-column prose: **5-6 pages per fresh juror**.
- **Cross-page overlap:** Include the last 2 lines of page `N-1` OCR text (or check sentence completion at the top/bottom of consecutive pages) so dropped lines across page breaks are caught.
- **Strict isolation:** Launch a fresh isolated subagent (or new clean session) per batch. Never pass `"batches 1-8 were error-free"` into batch 9.

---

## 4. Visual-First Reading Order (Per Page)

Instruct every blind juror pass to read **Image -> OCR** (never skim OCR first):

1. Scan the page image top-to-bottom: title/header, main columns (respect column order), callout boxes, tables, figure captions, footnotes, and page numbers.
2. Compare against the corresponding OCR text slice line-by-line.
3. Hunt specifically for the **Top 6 Silent OCR Failures**:
   - **High-stakes characters:** `0`/`O`, `1`/`l`/`I`, `5`/`S`, `8`/`B`, `rn`/`m`, `cl`/`d`, decimal points, negative signs, currency symbols, units (`mg` vs `mcg`, `mm` vs `m`).
   - **Negation & modal flips:** `not`, `no`, `never`, `except`, `must` vs `may`.
   - **Omissions:** Missing footnotes, table rows/columns, headers, stamp text, margin notes, figure labels.
   - **Reading-order scrambles:** Two-column text read straight across into garbage sentences, sidebars spliced mid-paragraph.
   - **Table column drift:** Blank cells skipped so later columns shift left into the wrong header.
   - **Page-break damage:** Repeated running headers/footers accidentally injected mid-sentence, or split hyphenated words broken/dropped.

---

## 5. Blind Juror Prompt Template (Portable)

Copy and adapt this prompt when dispatching each isolated page-batch juror:

```text
You are an independent Blind Proofreading Juror checking pages [START]-[END] of a scanned document.
You have ZERO prior assumptions about OCR quality. Assume errors exist until every line is verified.

Inputs provided:
1. Ground truth: rendered page images for pages [START]-[END].
2. Candidate text: OCR output covering pages [START]-[END].

Instructions:
- Read each rendered page IMAGE visually first, then compare line-by-line against the OCR text.
- Check body text, headings, multi-column order, tables, footnotes, captions, units, symbols, and numbers.
- Do NOT "fix" blurry or unreadable text from memory. If pixels are unclear at current resolution, flag `[UNVERIFIED - NEED 300 DPI]`.
- Output ONLY:
  1. Coverage confirmation (`Pages [START]-[END] checked`)
  2. A defect table: `Page | Area/Line | OCR Says | Image Shows | Severity | Exact Fix`
  3. Any missing or out-of-order blocks across page boundaries.
```

---

## 6. Reconcile Final Report

After all batches finish:
1. Merge defect tables in ascending page order and remove overlap duplicates.
2. Re-render any `[UNVERIFIED - NEED 300 DPI]` pages at 300 DPI and run one final targeted juror check on just those pages.
3. Verify the page range log has zero gaps (`1..TotalPages` accounted for).
4. Spot-check the highest-severity numbers/tables one final time after applying fixes to the OCR text.
