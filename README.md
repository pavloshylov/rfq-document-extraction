# rfq-document-extraction

Demo project: turn messy **request-for-quotation (RFQ) documents** - text PDFs, scans, Excel/CSV files and e-mails -
into validated structured data, match every line to a product catalog, send uncertain lines to a human review
queue, and **measure how accurate all of it is**.

Everything runs on **synthetic data** for a fictional company, *Northwind Industrial Supply* (bearings, fasteners,
valves, fittings). No real customer documents were used.

```
 documents ──► extraction ──► validation ──► catalog matching ──► routing ──► report
 PDF / scan    Gemini JSON    plain code     exact → xref →       auto-approved
 Excel / CSV   schema (Excel/ (qty, unit,    fuzzy → embeddings   or review queue
 e-mail        CSV: code)     numbers in     + attributes →       (CSV)
                              source, rows)  model re-rank
                                             only if ambiguous
```

## Results (synthetic test set, 60 documents, 486 labelled lines)

Measured with `gemini-3.5-flash-lite` on 2026-12-08. Full details: [`out/report.html`](out/report.html) (open it in a browser).

| Document type | Docs | Lines | Line precision / recall | Part no. exact | Qty + unit exact* |
|---|---|---|---|---|---|
| Text PDF | 20 | 163 | 100 / 100 % | 99.4 % | 100 % |
| Scans (JPG / image PDF) | 15 | 120 | 100 / 100 % | 100 % | 100 % |
| Excel | 8 | 59 | 100 / 100 % | 100 % | 100 % |
| CSV | 7 | 57 | 100 / 100 % | 100 % | 100 % |
| E-mail | 10 | 87 | 100 / 100 % | 98.9 % | 98.9 % |
| **All** | **60** | **486** | **100 / 100 %** | **99.6 %** | **99.8 %** |

\* after converting "box of 100", dozens and feet to pcs / m.

Catalog matching (298 SKUs), by difficulty:

| Group | Lines | Top-1 correct | Sent to review |
|---|---|---|---|
| Exact part number | 139 | 100 % | 0 % |
| Other format (`6205 2RS1`, `62052RS`, `DIN 933 M8X30 A2`) | 73 | 100 % | 0 % |
| Customer's own part number (cross-reference) | 52 | 92.3 % | 7.7 % |
| Typo / abbreviations | 56 | 98.2 % | 7.1 % |
| Description only | 98 | 100 % | 1.0 % |
| Not in catalog (correct answer: no match) | 30 | 100 % | 100 % |
| Under-specified, e.g. "hex bolt M8x30 stainless" (A2 or A4?) | 38 | - | 100 % |
| **All, excluding under-specified** | **448** | **98.9 %** | **8.7 %** |

Routing at confidence threshold 0.85: **84.2 % of lines auto-approved (409 of 486), 0 of them wrong.**
The threshold matters: below ~0.82 the six under-specified lines that the matcher scored just under the line start
to pass (1.4 % wrong among auto-approved). The report has the full trade-off curve.

Cost and time (from measured tokens): 69,765 input + 35,564 output tokens for the whole set, **about $0.11 at list price
(~$0.002 per document)**; median extraction time 6.9 s per document. The run itself used a free-tier key; free-tier rate limits caused
53 retries and stretched the wall time to 460 s for 60 documents with 3 parallel workers. List prices ($0.30 in / $2.50 out per 1M tokens) were taken from
public price lists, not from a contract.

## What the numbers do NOT say

* The test set is **synthetic and cleaner than real mail**. Scans are rendered pages with rotation, blur, noise and a stamp - not real office scans.
  Expect lower numbers on real documents; this repo shows the method and the measurement, not an expected real-world score.
* 100 % precision/recall means the model found every line of these documents. It is not a promise for hand-written orders, multi-page
  documents, photos at an angle or other languages beyond the few German headers used here.
* Results depend on the model version and on run-to-run variation of the model. Re-running may change a few lines.
* Matching weights and the threshold were tuned on a separate generated set (different seed, 25 documents); the table above is
  the test set, run once with the final settings (extraction of the test set was not re-run after the last matcher fixes - the matching step was).
* Azure Document Intelligence, AWS Textract and Google Document AI were **not tested**. OCR/extraction here is Gemini multimodal only; the extractor is a single function
  (`rfqx/extract.py`), so another provider can be plugged in.

### Where it breaks (from the run)

* The model sometimes puts the specification text into the *part number* field when a document has no part-number column
  (2 lines of 486). One unit written as "m coil" was flagged by the unit check.
* A scan blurred "Ridgeline" into "Rideline"; the customer's cross-reference list was then not found and four lines safely went to review.
  A fuzzy customer lookup would fix it (not implemented).
* Validators that check numbers against the source need a text layer; on scans a misread digit is not caught by code
  (see "Fault injection" in the report: 0 of 15 changed quantities caught on scans vs 42 of 43 on documents with a text layer).
* The strict model re-ranker refuses some lines the rules had right; they go to review (safe, but costs reviewer time).

## How it works

1. **Extraction** (`rfqx/extract.py`) - one fixed schema: customer, RFQ no., date and lines (line no., customer part no., description, qty, unit, requested date, notes).
   PDF / scan / image → Gemini with a JSON schema; Excel / CSV → parsed in code, the model only maps unknown column headers (any language) to our fields;
   e-mail → Gemini on the text. Text is copied as written; no correction.
2. **Validation in code** (`rfqx/validate.py`) - quantity numeric and > 0; unit known (with conversions such as "box of 100"); part or description present;
   every quantity and part number must appear in the source's text layer; table row count (text PDFs). A flag sends the line to review.
3. **Matching** (`rfqx/match.py`, `rfqx/normalize.py`) - normalised part numbers (`6205-2RS` = `6205 2RS1` = `62052RS`) → exact match on MPN / alias / the customer's cross-reference →
   fuzzy match (rapidfuzz) → local embeddings of the description (fastembed) → **attribute check** (size, length, thread, material, pressure class, seal:
   `M8x30` is not `M8x35`, "stainless" fits A2 *and* A4 so it stays ambiguous) → only if still ambiguous, a model re-ranks the top 5 and must explain → one confidence per line.
4. **Routing** (`rfqx/route.py`) - confidence ≥ threshold and no validation flag → `approved_lines.csv/.xlsx`, otherwise → `review_queue.csv` with the reason and top candidates.
5. **Evaluation** (`rfqx/evaluate.py`, `rfqx/faults.py`, `rfqx/report.py`) - against the ground truth, by document type and difficulty, threshold sweep,
   validation on/off, fault-injection test of the validators (a simulation), cost and time, error examples → `out/report.html`.

The data generator (`rfqx/generate.py`, `rfqx/lines.py`, `rfqx/render.py`) is separate from the extractor: the pipeline reads only the file path and type from the ground-truth files, never the expected lines.

## Run it

```bash
python -m venv .venv && .venv/Scripts/activate        # or source .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests                                 # 22 tests, no API key needed

python -m rfqx.generate data                           # regenerate the test set (fixed seed -> same files)
export GEMINI_API_KEY=...                              # your own Google AI Studio key (or put it in .env)
python -m rfqx.run --data data --out out               # extract -> validate -> match -> route
python -m rfqx.evaluate data out                       # metrics.json
python -m rfqx.report data out                         # out/report.html
```

`--model` selects another Gemini model; `--workers` sets parallelism (reduce it if you hit free-tier limits); extraction results are cached in `out/extracted/`.
The committed `data/`, `out/results/` and `out/report.html` are the run described above.

## Data format

`data/catalog.csv` (298 SKUs: bearings, fasteners, valves, fittings; MPN, aliases), `data/customer_xrefs.json` (three customers with their own part numbers),
`data/docs/` (60 documents: 20 text PDF in 4 layouts, 15 scans, 8 xlsx + 7 csv with 5 header variants, 10 e-mails),
`data/ground_truth/<doc>.json` (per document: customer, RFQ no., date and lines with the expected catalog SKU, difficulty group and base quantity/unit).
Hard cases are built in: abbreviations, typos, other dash formats, description-only lines, mixed units, two items in one row, handwritten-style notes, items missing from the catalog.

## Roadmap (not built)

Review UI where corrections become new aliases (learning loop), a mock ERP API with idempotent quote drafts, fuzzy customer lookup, a second OCR provider.
