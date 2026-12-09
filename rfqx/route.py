"""Routing: confidence >= threshold and no validation flag -> auto-approved, otherwise -> human review queue."""
import csv

DEFAULT_THRESHOLD = 0.85


def route_line(match, flags, threshold=DEFAULT_THRESHOLD, use_validation=True):
    """-> ('auto' | 'review', [reasons])"""
    reasons = []
    if use_validation and flags:
        reasons.append('validation: ' + ', '.join(flags))
    if match['sku'] is None:
        c = match.get('candidates') or []
        near = [x for x in c[:3] if c and x['score'] >= c[0]['score'] - 0.03 and not x['conflicts']]
        if c and c[0]['score'] >= 0.45 and len(near) > 1:
            reasons.append(f'ambiguous: {len(near)}+ catalog items fit equally (spec incomplete)')
        else:
            reasons.append('no catalog item fits the line')
    elif match['confidence'] < threshold:
        reasons.append(f'low confidence ({match["confidence"]:.2f} < {threshold:.2f})')
    return ('review' if reasons else 'auto'), reasons


def export(results, out_dir, catalog_by_sku, threshold=DEFAULT_THRESHOLD):
    """Write approved_lines.csv (+ .xlsx) and review_queue.csv from per-document results."""
    approved, queue = [], []
    for d in results:
        for ln in d['lines']:
            r, reasons = route_line(ln['match'], ln['flags'], threshold)
            e = ln['extracted']
            if r == 'auto':
                c = catalog_by_sku[ln['match']['sku']]
                approved.append({'doc_id': d['doc_id'], 'customer': d['extraction'].get('customer'),
                                 'rfq_no': d['extraction'].get('rfq_no'), 'line_no': e.get('line_no'),
                                 'sku': c['sku'], 'mpn': c['mpn'], 'description': c['description'],
                                 'qty': ln['qty_base'], 'unit': ln['unit_base'], 'confidence': ln['match']['confidence'],
                                 'match_method': ln['match']['method']})
            else:
                cands = '; '.join(f'{c["mpn"]} ({c["score"]})' for c in ln['match']['candidates'][:3])
                queue.append({'doc_id': d['doc_id'], 'customer': d['extraction'].get('customer'),
                              'rfq_no': d['extraction'].get('rfq_no'), 'line_no': e.get('line_no'),
                              'customer_part_no': e.get('customer_part_no'), 'description': e.get('description'),
                              'qty': e.get('qty'), 'unit': e.get('unit'), 'reason': ' | '.join(reasons),
                              'top_candidates': cands, 'llm_note': ln['match'].get('reason')})
    for name, rows in (('approved_lines', approved), ('review_queue', queue)):
        with open(f'{out_dir}/{name}.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ['empty'])
            w.writeheader()
            w.writerows(rows)
    try:
        import pandas as pd
        pd.DataFrame(approved).to_excel(f'{out_dir}/approved_lines.xlsx', index=False)
    except Exception:
        pass
    return approved, queue
