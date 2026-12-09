"""Evaluation against ground truth: extraction P/R and field accuracy by document type, matching accuracy by
difficulty, auto-approve risk, threshold trade-off, validation on/off, cost and time, error examples."""
import json
import os
import re
import statistics
from collections import defaultdict

from rapidfuzz import fuzz

from .llm import cost_usd
from .normalize import unit_to_base
from .route import route_line


def _plain(s):
    return re.sub(r'[^A-Z0-9]', '', str(s or '').upper())


def align(gt_lines, ext_lines):
    """Greedy one-to-one alignment of GT lines to extracted lines by part-number + description similarity."""
    cand = []
    for i, g in enumerate(gt_lines):
        for j, e in enumerate(ext_lines):
            # compare part + description together: the part number may legitimately sit in the description
            # (e-mails), and two items of one printed row differ only in the part number
            gt_txt = f"{g['customer_part_no']} {g['description']}".lower()
            ex_txt = f"{e.get('customer_part_no') or ''} {e.get('description') or ''}".lower()
            sc = fuzz.token_sort_ratio(gt_txt, ex_txt)
            if sc >= 60:
                cand.append((sc, i, j))
    cand.sort(reverse=True)
    usedg, usede, pairs = set(), set(), {}
    for sc, i, j in cand:
        if i in usedg or j in usede:
            continue
        usedg.add(i)
        usede.add(j)
        pairs[j] = i  # extracted idx -> gt idx
    return pairs


def load(data_dir, out_dir):
    docs = []
    for f in sorted(os.listdir(os.path.join(out_dir, 'results'))):
        r = json.load(open(os.path.join(out_dir, 'results', f), encoding='utf-8'))
        g = json.load(open(os.path.join(data_dir, 'ground_truth', f), encoding='utf-8'))
        docs.append((g, r))
    return docs


def line_records(docs):
    """One record per extracted line with alignment, field checks and match correctness."""
    recs, lost = [], []
    for g, r in docs:
        ext = [l['extracted'] for l in r['lines']]
        pairs = align(g['lines'], ext)
        for j, l in enumerate(r['lines']):
            e = l['extracted']
            rec = {'doc': g['doc_id'], 'type': g['type'], 'j': j, 'ext': e, 'flags': l['flags'], 'match': l['match'],
                   'aligned': j in pairs, 'gt': g['lines'][pairs[j]] if j in pairs else None}
            if rec['gt']:
                t = rec['gt']
                gp, ep = _plain(t['customer_part_no']), _plain(e.get('customer_part_no'))
                # part number kept in the description instead of its own field is not counted as an error
                rec['part_ok'] = gp == ep or (not ep and gp in _plain(e.get('description')))
                b = unit_to_base(e['qty'], e.get('unit')) if e.get('qty') else None
                rec['qty_unit_ok'] = bool(b) and t['unit_base'] == b[1] and abs(t['qty_base'] - b[0]) < 0.01
                rec['qty_ok'] = e.get('qty') is not None and abs(float(e['qty']) - float(t['qty'])) < 1e-9
                rec['unit_ok'] = (e.get('unit') or '').strip().lower() == (t['unit'] or '').strip().lower()
                rec['date_ok'] = (e.get('requested_date') or None) == (t.get('requested_date') or None)
                pred = l['match']['sku']
                rec['sku_ok'] = (pred == t['gt_sku']) if t['gt_sku'] else pred is None
                rec['ambiguous'] = t['ambiguous']
                rec['difficulty'] = t['difficulty']
                rec['e2e_ok'] = rec['sku_ok'] and rec['qty_unit_ok'] and not t['ambiguous']
            recs.append(rec)
        got = set(pairs.values())
        for i, t in enumerate(g['lines']):
            if i not in got:
                lost.append({'doc': g['doc_id'], 'type': g['type'], 'gt': t})
    return recs, lost


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def evaluate(data_dir, out_dir, threshold=0.85):
    docs = load(data_dir, out_dir)
    recs, lost = line_records(docs)
    M = {'threshold': threshold}
    types = ['pdf', 'scan', 'xlsx', 'csv', 'email']
    # ---- extraction by document type
    ex = {}
    for ty in types + ['all']:
        sel = [d for d in docs if ty == 'all' or d[0]['type'] == ty]
        gtn = sum(len(g['lines']) for g, _ in sel)
        en = sum(len(r['lines']) for _, r in sel)
        rr = [x for x in recs if ty == 'all' or x['type'] == ty]
        tp = [x for x in rr if x['aligned']]
        hdr = [(g, r) for g, r in sel]
        ex[ty] = {'docs': len(sel), 'gt_lines': gtn, 'extracted_lines': en, 'tp': len(tp),
                  'precision': pct(len(tp), en), 'recall': pct(len(tp), gtn),
                  'part_exact': pct(sum(x['part_ok'] for x in tp), len(tp)),
                  'qty_exact': pct(sum(x['qty_ok'] for x in tp), len(tp)),
                  'unit_exact': pct(sum(x['unit_ok'] for x in tp), len(tp)),
                  'qty_unit_base_exact': pct(sum(x['qty_unit_ok'] for x in tp), len(tp)),
                  'req_date_exact': pct(sum(x['date_ok'] for x in tp), len(tp)),
                  'customer_ok': pct(sum((r['extraction'].get('customer') == g['customer']) for g, r in hdr), len(hdr)),
                  'rfq_no_ok': pct(sum((r['extraction'].get('rfq_no') == g['rfq_no']) for g, r in hdr), len(hdr)),
                  'date_ok': pct(sum((r['extraction'].get('date') == g['date']) for g, r in hdr), len(hdr))}
    M['extraction'] = ex
    # ---- matching by difficulty (aligned lines)
    al = [x for x in recs if x['aligned']]
    mt = {}
    for dif in ['exact', 'format', 'xref', 'typo_abbrev', 'desc_only', 'not_in_catalog', 'ambiguous', 'all']:
        sel = [x for x in al if dif == 'all' or x['difficulty'] == dif]
        if dif == 'ambiguous':
            rev = [x for x in sel if route_line(x['match'], x['flags'], threshold)[0] == 'review']
            mt[dif] = {'lines': len(sel), 'top1_correct': None, 'top1_pct': None,
                       'sent_to_review_pct': pct(len(rev), len(sel))}
            continue
        if dif == 'all':
            sel = [x for x in al if x['difficulty'] != 'ambiguous']
        rev = [x for x in sel if route_line(x['match'], x['flags'], threshold)[0] == 'review']
        mt[dif] = {'lines': len(sel), 'top1_correct': sum(x['sku_ok'] for x in sel), 'top1_pct': pct(sum(x['sku_ok'] for x in sel), len(sel)),
                   'sent_to_review_pct': pct(len(rev), len(sel))}
    M['matching'] = mt

    # ---- routing and risk
    def route_stats(T, use_val=True):
        auto, errs = [], []
        for x in recs:
            r, _ = route_line(x['match'], x['flags'], T, use_val)
            if r != 'auto':
                continue
            auto.append(x)
            if not x['aligned']:
                errs.append((x, 'spurious line (not in ground truth)'))
            elif x['ambiguous']:
                errs.append((x, 'ambiguous line auto-approved'))
            elif not x['sku_ok']:
                errs.append((x, 'wrong catalog item'))
            elif not x['qty_unit_ok']:
                errs.append((x, 'wrong quantity/unit'))
        n = len(recs)
        return {'auto': len(auto), 'auto_pct': pct(len(auto), n), 'errors': len(errs),
                'error_pct': pct(len(errs), len(auto)), 'review': n - len(auto)}, errs
    main, errs = route_stats(threshold)
    off, errs_off = route_stats(threshold, use_val=False)
    M['routing'] = {'lines': len(recs), 'with_validation': main, 'without_validation': off,
                    'error_causes_with_validation': _count([c for _, c in errs]),
                    'error_causes_without_validation': _count([c for _, c in errs_off])}
    M['sweep'] = []
    for i in range(50, 101, 2):
        T = i / 100
        s, _ = route_stats(T)
        M['sweep'].append({'t': T, **s})
    # what the validators caught: lines with extraction errors vs flags
    bad = [x for x in recs if (not x['aligned']) or (x['aligned'] and not (x['qty_unit_ok'] and x['part_ok']))]
    flagged = [x for x in recs if x['flags']]
    M['validation'] = {'extraction_error_lines': len(bad), 'of_which_flagged': sum(1 for x in bad if x['flags']),
                       'flagged_lines': len(flagged), 'flagged_but_correct': sum(1 for x in flagged if x not in bad),
                       'flag_counts': _count([f for x in flagged for f in x['flags']]),
                       'doc_alerts': _count([a.split('(')[0] for _, r in docs for a in r['alerts']]),
                       'row_count_alert_docs': sum(1 for _, r in docs if any(a.startswith('row_count') for a in r['alerts'])),
                       'docs_with_lost_lines': len({l['doc'] for l in lost})}
    # ---- cost and time
    u = [r['usage'] for _, r in docs]
    tin = sum(x['extract_in'] + x['rerank_in'] for x in u)
    tout = sum(x['extract_out'] + x['rerank_out'] for x in u)
    cost = {}
    for ty in types + ['all']:
        sel = [(g, r) for g, r in docs if ty == 'all' or g['type'] == ty]
        ti = sum(r['usage']['extract_in'] + r['usage']['rerank_in'] for _, r in sel)
        to = sum(r['usage']['extract_out'] + r['usage']['rerank_out'] for _, r in sel)
        secs = [r['usage']['extract_sec'] for _, r in sel]
        cost[ty] = {'docs': len(sel), 'tokens_in': ti, 'tokens_out': to, 'usd_list_price': round(cost_usd(ti, to), 4),
                    'usd_per_doc': round(cost_usd(ti, to) / max(1, len(sel)), 5),
                    'extract_sec_median': round(statistics.median(secs), 1), 'extract_sec_mean': round(statistics.mean(secs), 1),
                    'retried_docs': sum(1 for _, r in sel if r['usage']['extract_tries'] > 1),
                    'rerank_calls': sum(r['usage']['rerank_calls'] for _, r in sel)}
    M['cost_time'] = cost
    M['catalog_note'] = {'lines_total': len(recs)}
    # ---- examples of errors
    def brief(x):
        e = x['ext']
        return {'doc': x['doc'], 'part': e.get('customer_part_no'), 'desc': e.get('description'), 'qty': e.get('qty'),
                'unit': e.get('unit')}
    ex_ext = []
    for x in al:
        if not (x['part_ok'] and x['qty_unit_ok']):
            t = x['gt']
            ex_ext.append({**brief(x), 'expected_part': t['customer_part_no'], 'expected_qty': t['qty'], 'expected_unit': t['unit'],
                           'flags': x['flags']})
    ex_match = []
    for x in al:
        if not x['ambiguous'] and not x['sku_ok']:
            ex_match.append({**brief(x), 'difficulty': x['difficulty'], 'predicted': x['match']['candidates'][0]['mpn'] if x['match']['sku'] else None,
                             'expected_sku': x['gt']['gt_sku'], 'confidence': x['match']['confidence'],
                             'routed': route_line(x['match'], x['flags'], threshold)[0], 'llm_reason': x['match'].get('reason')})
    M['examples'] = {'extraction': ex_ext[:40], 'matching': ex_match[:60],
                     'auto_errors': [{**brief(x), 'cause': c, 'confidence': x['match']['confidence']} for x, c in errs][:40],
                     'lost_lines': [{'doc': l['doc'], 'part': l['gt']['customer_part_no'], 'desc': l['gt']['description']} for l in lost][:30]}
    from . import faults
    M['fault_injection'] = faults.run(docs, data_dir)
    M['n_ex_extraction_errors'] = len(ex_ext)
    M['n_lost_lines'] = len(lost)
    M['n_matching_errors'] = len(ex_match)
    return M


def _count(items):
    d = defaultdict(int)
    for i in items:
        d[i] += 1
    return dict(d)


if __name__ == '__main__':
    import sys
    data, out = sys.argv[1], sys.argv[2]
    T = float(sys.argv[3]) if len(sys.argv) > 3 else 0.85
    m = evaluate(data, out, T)
    json.dump(m, open(os.path.join(out, 'metrics.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    e = m['extraction']['all']
    print('extraction all:', {k: e[k] for k in ('precision', 'recall', 'part_exact', 'qty_unit_base_exact')})
    print('matching:', {k: (v['top1_pct'], v['sent_to_review_pct']) for k, v in m['matching'].items()})
    print('routing:', m['routing']['with_validation'], 'noval:', m['routing']['without_validation'])
    print('causes:', m['routing']['error_causes_with_validation'])
