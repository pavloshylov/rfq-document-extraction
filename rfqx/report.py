"""Self-contained HTML accuracy report (ECharts inlined, fixed light palette)."""
import html
import json
import os
import sys

TYPE_LABEL = {'pdf': 'Text PDF', 'scan': 'Scans (JPG / image PDF)', 'xlsx': 'Excel', 'csv': 'CSV', 'email': 'E-mail', 'all': 'All documents'}
DIF_LABEL = {'exact': 'Exact part number', 'format': 'Other format of the number', 'xref': 'Customer cross-reference',
             'typo_abbrev': 'Typo / abbreviations', 'desc_only': 'Description only', 'not_in_catalog': 'Not in catalog',
             'ambiguous': 'Under-specified (ambiguous)', 'all': 'All (excl. ambiguous)'}
CSS = """
body{font:15px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#1f2937;background:#f6f7f9;margin:0}
.wrap{max-width:1080px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:34px 0 10px}
.sub{color:#5b6472;margin:0 0 18px}
.note{background:#fff7e6;border:1px solid #f1d9a6;border-radius:8px;padding:10px 14px;margin:14px 0;font-size:14px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}
.kpi{background:#fff;border:1px solid #e3e6ea;border-radius:10px;padding:12px 14px}
.kpi b{display:block;font-size:26px;color:#1f4e8c}.kpi span{font-size:13px;color:#5b6472}
.card{background:#fff;border:1px solid #e3e6ea;border-radius:10px;padding:14px 16px;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:6px 8px;border-bottom:1px solid #eceff2;text-align:right}
th:first-child,td:first-child{text-align:left}th{color:#5b6472;font-weight:600;background:#fafbfc}
td.l,th.l{text-align:left}.chart{height:340px}.small{font-size:13px;color:#5b6472}
code{background:#eef1f5;padding:1px 5px;border-radius:4px;font-size:13px}
"""


def fmt(v, suffix='%'):
    return '–' if v is None else f'{v}{suffix}'


def table(head, rows, left=1):
    h = ''.join(f'<th class="{"l" if i < left else ""}">{html.escape(str(x))}</th>' for i, x in enumerate(head))
    b = ''.join('<tr>' + ''.join(f'<td class="{"l" if i < left else ""}">{html.escape(str(c))}</td>' for i, c in enumerate(r)) + '</tr>' for r in rows)
    return f'<table><tr>{h}</tr>{b}</table>'


def build(out_dir, data_dir):
    M = json.load(open(os.path.join(out_dir, 'metrics.json'), encoding='utf-8'))
    run = json.load(open(os.path.join(out_dir, 'run_summary_extraction.json')))
    echarts = open(os.path.join(os.path.dirname(__file__), '..', 'assets', 'echarts.min.js'), encoding='utf-8').read()
    ex, mt, ro, ct, va, fi = M['extraction'], M['matching'], M['routing'], M['cost_time'], M['validation'], M['fault_injection']
    T = M['threshold']
    a = ex['all']
    w, wo = ro['with_validation'], ro['without_validation']
    types = ['pdf', 'scan', 'xlsx', 'csv', 'email']
    difs = ['exact', 'format', 'xref', 'typo_abbrev', 'desc_only', 'not_in_catalog']
    kpis = [(f'{a["precision"]}% / {a["recall"]}%', 'line precision / recall (extraction)'),
            (f'{a["qty_unit_base_exact"]}%', 'quantity + unit exact (after pack conversion)'),
            (f'{mt["all"]["top1_pct"]}%', 'catalog match top-1 (excl. under-specified lines)'),
            (f'{w["auto_pct"]}%', f'lines auto-approved at threshold {T}'),
            (f'{w["error_pct"]}%', f'wrong lines among auto-approved ({w["errors"]} of {w["auto"]})'),
            (f'{mt["ambiguous"]["sent_to_review_pct"]}%', 'under-specified lines sent to review'),
            (f'${ct["all"]["usd_per_doc"]:.4f}', 'cost per document at list price'),
            (f'{ct["all"]["extract_sec_median"]} s', 'median extraction time per document')]
    d = {'types': [TYPE_LABEL[t] for t in types],
         'ext': {k: [ex[t][k] for t in types] for k in ('precision', 'recall', 'part_exact', 'qty_unit_base_exact')},
         'difs': [DIF_LABEL[x] for x in difs], 'top1': [mt[x]['top1_pct'] for x in difs],
         'rev': [mt[x]['sent_to_review_pct'] for x in difs],
         'sweep': M['sweep'], 'T': T}
    ex_rows = [[TYPE_LABEL[t], ex[t]['docs'], ex[t]['gt_lines'], fmt(ex[t]['precision']), fmt(ex[t]['recall']), fmt(ex[t]['part_exact']),
                fmt(ex[t]['qty_exact']), fmt(ex[t]['unit_exact']), fmt(ex[t]['qty_unit_base_exact']), fmt(ex[t]['customer_ok']),
                fmt(ex[t]['rfq_no_ok']), fmt(ex[t]['date_ok'])] for t in types + ['all']]
    mt_rows = [[DIF_LABEL[x], mt[x]['lines'], fmt(mt[x]['top1_pct']), fmt(mt[x]['sent_to_review_pct'])] for x in difs + ['ambiguous', 'all']]
    ct_rows = [[TYPE_LABEL[t], ct[t]['docs'], ct[t]['tokens_in'], ct[t]['tokens_out'], f'${ct[t]["usd_list_price"]:.3f}',
                f'${ct[t]["usd_per_doc"]:.4f}', ct[t]['extract_sec_median'], ct[t]['extract_sec_mean'], ct[t]['retried_docs'],
                ct[t]['rerank_calls']] for t in types + ['all']]
    fi_rows = []
    names = {'qty_changed': 'quantity changed (x10 + 7)', 'qty_zero': 'quantity = 0', 'unit_garbled': 'unknown unit',
             'part_char_changed': 'one character of the part number changed', 'line_dropped': 'a table row lost'}
    for k, v in fi.items():
        t, s = v['text_layer'], v['scan']
        fi_rows.append([names[k], f'{t[0]} / {t[1]}', f'{s[0]} / {s[1]}'])
    exm = M['examples']
    ex_err = [[e['doc'], e['part'] or '–', e['desc'] or '–', f'{e["qty"]} {e["unit"]}', e['expected_part'] or '–', f'{e["expected_qty"]} {e["expected_unit"]}',
               ', '.join(e['flags']) or 'not flagged'] for e in exm['extraction']]
    mt_err = [[e['doc'], e['difficulty'], e['part'] or '–', e['desc'] or '–', e['predicted'] or 'none → review', f'{e["confidence"]}',
               (e['llm_reason'] or '')[:150]] for e in exm['matching']]
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>RFQ extraction - accuracy report</title>
<style>{CSS}</style></head><body><div class="wrap">
<h1>RFQ document extraction: accuracy report</h1>
<p class="sub">Demo project on synthetic data (fictional company “Northwind Industrial Supply”). Model: <b>{html.escape(run['model'])}</b>, run date {run['date']}.
{ex['all']['docs']} documents, {ex['all']['gt_lines']} labelled lines, catalog of 298 SKUs.</p>
<div class="note"><b>How to read the numbers.</b> All figures are measured on this generated test set, not on real customer documents.
Scans are synthetic renders (rotation, blur, noise, stamp), not real office scans. The set is cleaner than real mail; expect lower numbers on real documents.
Matching weights and the threshold were tuned on a separate generated set (different seed), the numbers below come from the test set.</div>
<div class="kpis">{''.join(f'<div class="kpi"><b>{v}</b><span>{html.escape(l)}</span></div>' for v, l in kpis)}</div>

<h2>1. Extraction by document type</h2>
<div class="card"><div id="c1" class="chart"></div>
{table(['Type', 'Docs', 'Lines', 'Precision', 'Recall', 'Part no. exact', 'Qty exact', 'Unit exact (as written)', 'Qty+unit (base)', 'Customer', 'RFQ no.', 'Date'], ex_rows)}
<p class="small">Line precision/recall = extracted lines aligned to a labelled line by part number + description. Field accuracy is measured on aligned lines.
“Qty+unit (base)” compares quantities after converting “box of 100”, dozens and feet to pcs / m. A part number written inside the description instead of its own field is not counted as an error.</p></div>

<h2>2. Catalog matching by difficulty</h2>
<div class="card"><div id="c2" class="chart"></div>
{table(['Difficulty group', 'Lines', 'Top-1 correct', 'Sent to review'], mt_rows)}
<p class="small">For “not in catalog” a correct answer is “no match”. For under-specified lines (e.g. “hex bolt M8x30 stainless” - A2 or A4?) the correct behaviour is to send the line to a human, so only the review rate is shown.</p></div>

<h2>3. Threshold trade-off (the business decision)</h2>
<div class="card"><div id="c3" class="chart"></div>
<p class="small">Higher threshold = fewer lines approved automatically, fewer wrong ones among them. On this set the wrong auto-approved lines are
under-specified lines that the matcher scored just below {T}; at thresholds under ~0.82 they start to pass. The set is too clean to draw
the real-world curve: the right threshold for real documents has to be chosen on real labelled data.</p></div>

<h2>4. Validation in code: what it catches</h2>
<div class="card">
<p>Auto-approved lines, wrong ones: <b>{w['errors']} of {w['auto']}</b> with validation, <b>{wo['errors']} of {wo['auto']}</b> with validation switched off. The extractor made only
{va['extraction_error_lines']} line-level mistakes on this set ({va['of_which_flagged']} of them flagged), so this run shows little difference. To test the validators themselves I injected faults into known-good extractions (a simulation, no LLM involved):</p>
{table(['Injected fault', 'Caught, docs with text layer', 'Caught, scans (no text layer)'], fi_rows)}
<p class="small">Number/part-in-source checks need a text layer (text PDF, Excel/CSV, e-mail). On scans only structural checks work (quantity &gt; 0, known unit), so a misread digit on a scan is not caught by code - this is why scans need a lower auto-approve share or a second reader.
The “row count” check only works where the text layer has numbered rows (text PDFs).</p></div>

<h2>5. Cost and time</h2>
<div class="card">{table(['Type', 'Docs', 'Tokens in', 'Tokens out', 'Cost (list price)', 'Per doc', 'Median s / doc', 'Mean s / doc', 'Docs retried', 'Re-rank calls'], ct_rows)}
<p class="small">The run used the free tier (nothing was paid). Cost = measured tokens x list price ($0.30 in / $2.50 out per 1M tokens for this model, taken from public price lists - check the vendor page). Includes the LLM re-rank calls.
The whole test set took <b>{run['wall_seconds']} s</b> wall time with {run['workers']} parallel workers; free-tier rate limits caused {run['llm_retries']} retries ({run['retry_wait_seconds']} s of waiting summed over workers), which inflates the mean time per document. Time is per call incl. waiting.</p></div>

<h2>6. Where it breaks</h2>
<div class="card"><b>Extraction mistakes ({M['n_ex_extraction_errors']})</b>
{table(['Doc', 'Part no. (extracted)', 'Description', 'Qty/unit', 'Expected part', 'Expected qty/unit', 'Validator'], ex_err, left=3) if ex_err else '<p>none</p>'}
<p class="small">Pattern: when the document has no part-number column, the model sometimes puts the specification text into the part-number field. Unit “m coil” instead of “m” was caught by the unit check.</p>
<br><b>Matching mistakes: lines sent to review although the catalog has the item ({M['n_matching_errors']})</b>
{table(['Doc', 'Group', 'Part no.', 'Description', 'Result', 'Conf.', 'Reason (LLM)'], mt_err, left=4) if mt_err else '<p>none</p>'}
<p class="small">All these lines went to the review queue, none was approved wrongly. Four of them come from one scan where the customer name was read as “Rideline” instead of “Ridgeline”, so the customer's cross-reference list was not found - a fuzzy customer lookup is the obvious fix (not implemented).
The model re-ranker is deliberately strict; it also refused a few lines the rules had right.</p></div>

<h2>7. Method</h2>
<div class="card"><p class="small">Pipeline: intake → extraction (Gemini multimodal for PDF/scan/e-mail; Excel/CSV parsed in code, the model only maps column headers) → validation in code → catalog matching (normalised exact → customer cross-reference → fuzzy → local embeddings + attribute check → model re-rank only when ambiguous) → routing (auto-approve / review queue CSV).
The extractor never sees the ground truth or the generator. Ground truth is one JSON per document. Under-specified lines are labelled by construction (what the text discloses vs. the catalog). Not in v1: review UI, learning loop, mock ERP.</p></div>
</div>
<script>{echarts}</script>
<script>
const D={json.dumps(d)};
const pal=['#1f4e8c','#e08a1e','#3a8f6b','#8a5cc2'];
function bar(id,cats,series,max){{const c=echarts.init(document.getElementById(id));
c.setOption({{color:pal,tooltip:{{trigger:'axis'}},legend:{{top:0}},grid:{{left:50,right:20,top:40,bottom:50}},
xAxis:{{type:'category',data:cats,axisLabel:{{interval:0,fontSize:11}}}},yAxis:{{type:'value',max:max||100,axisLabel:{{formatter:'{{value}}%'}}}},
series:series.map(s=>({{name:s[0],type:'bar',data:s[1],label:{{show:true,position:'top',fontSize:10,formatter:p=>p.value==null?'':p.value}}}}))}});}}
bar('c1',D.types,[['Precision',D.ext.precision],['Recall',D.ext.recall],['Part no. exact',D.ext.part_exact],['Qty+unit exact',D.ext.qty_unit_base_exact]]);
bar('c2',D.difs,[['Top-1 correct',D.top1],['Sent to review',D.rev]]);
const s=D.sweep.filter(x=>x.error_pct!=null);const c3=echarts.init(document.getElementById('c3'));
c3.setOption({{color:['#1f4e8c','#c0392b'],tooltip:{{trigger:'axis'}},legend:{{top:0}},grid:{{left:55,right:75,top:40,bottom:45}},
xAxis:{{type:'value',min:0.5,max:1,name:'confidence threshold',nameLocation:'middle',nameGap:28}},
yAxis:[{{type:'value',name:'auto-approved, %',max:100}},{{type:'value',name:'wrong among auto, %',min:0}}],
series:[{{name:'Auto-approved lines, %',type:'line',data:s.map(x=>[x.t,x.auto_pct]),yAxisIndex:0,
markLine:{{symbol:'none',lineStyle:{{color:'#555',type:'dashed'}},label:{{formatter:'chosen '+D.T}},data:[{{xAxis:D.T}}]}}}},
{{name:'Wrong among auto-approved, %',type:'line',data:s.map(x=>[x.t,x.error_pct]),yAxisIndex:1}}]}});
</script></body></html>"""
    path = os.path.join(out_dir, 'report.html')
    open(path, 'w', encoding='utf-8').write(page)
    return path


if __name__ == '__main__':
    print(build(sys.argv[2] if len(sys.argv) > 2 else 'out', sys.argv[1] if len(sys.argv) > 1 else 'data'))
