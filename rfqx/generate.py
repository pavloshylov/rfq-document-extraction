"""Generate the synthetic test set: catalog, ~60 RFQ documents and ground truth (fixed seed -> same files)."""
import json
import os
import random
import shutil
from datetime import date, timedelta

from . import lines as L
from . import render as R
from .catalog import build_catalog, build_xrefs, customers, save_catalog
from .normalize import norm_part

SEED = 20261208
PLAN = [('pdf', 20), ('scan', 15), ('xlsx', 8), ('csv', 7), ('email', 10)]
WEIGHTS = [('exact', 20), ('format', 17), ('xref', 24), ('typo_abbrev', 12), ('desc_only', 26), ('not_in_catalog', 6)]
PLURAL = {'bearing': 'Ball bearings', 'hex bolt': 'Hex bolts', 'nut': 'Hex nuts', 'washer': 'Washers',
          'threaded rod': 'Threaded rods', 'ball valve': 'Ball valves', 'check valve': 'Check valves',
          'elbow': 'Elbows', 'tee': 'Tees', 'nipple': 'Nipples', 'union': 'Unions', 'coupling': 'Couplings'}
LAYOUTS = ['A', 'B', 'C', 'D']
EMAIL_STYLES = ['bullets', 'prose', 'pipes', 'forward']


def _pick(rng, weights):
    tot = sum(w for _, w in weights)
    x = rng.uniform(0, tot)
    for k, w in weights:
        x -= w
        if x <= 0:
            return k
    return weights[-1][0]


def build_doc(rng, catalog, xrefs, taken, idx, dtype, n):
    cust = rng.choice(customers())
    d0 = date(2026, 10, 5) + timedelta(days=rng.randint(0, 53))
    date_style = rng.choice(['iso', 'dmy_dots', 'dmy_mon'])
    unit_style = rng.choice(L.UNIT_PCS)
    n_lines = rng.randint(5, 11)
    gt = []
    for _ in range(n_lines):
        diff = _pick(rng, WEIGHTS)
        ln = L.make_line(rng, catalog, xrefs, cust, diff, unit_style, taken)
        gt.append(ln)
    req_mode = rng.choice([None, None, 'all', 'some'])
    rows = []
    cat = {c['sku']: c for c in catalog}
    i = 0
    multi_ok = dtype in ('pdf', 'scan', 'email', 'xlsx', 'csv')
    while i < len(gt):
        a = gt[i]
        no = len(rows) + 1
        merged = None
        if (multi_ok and i + 1 < len(gt) and rng.random() < 0.09 and a['gt_sku'] and gt[i + 1]['gt_sku']
                and a['difficulty'] in ('exact', 'format') and gt[i + 1]['difficulty'] in ('exact', 'format')
                and a['unit'] == gt[i + 1]['unit']):
            b = gt[i + 1]
            b['qty'] = a['qty']
            ta, tb = cat[a['gt_sku']]['attrs']['type'], cat[b['gt_sku']]['attrs']['type']
            if ta == tb:
                merged = [a, b]
        grp = merged or [a]
        ta = cat[a['gt_sku']]['attrs']['type'] if merged else None
        r = {'no': no, 'part': ' / '.join(g['customer_part_no'] for g in grp) if merged else a['customer_part_no'],
             'desc': PLURAL[ta] if merged else a['description'],
             'qty': a['qty'], 'unit': a['unit'], 'qty_s': str(int(a['qty']) if float(a['qty']) == int(a['qty']) else a['qty']),
             'note': rng.choice(L.NOTES) if rng.random() < 0.2 else None, 'req_txt': None, 'req_date': None}
        if req_mode == 'all' or (req_mode == 'some' and rng.random() < 0.5):
            rd = d0 + timedelta(days=rng.randint(10, 40))
            r['req_date'] = rd.isoformat()
            r['req_txt'] = R.fmt_date(r['req_date'], date_style)
        for g in grp:
            g['line_no'] = no
            g['description'] = r['desc']
            g['notes'] = r['note']
            g['requested_date'] = r['req_date']
            L.finish_gt(g)
            if merged:
                g['merged_row'] = True
        rows.append(r)
        i += len(grp)
    doc = {'id': f'{dtype}_{idx:02d}', 'type': dtype, 'customer': cust, 'customer_name': cust['name'],
           'rfq_no': cust['rfq_fmt'].format(rng.randint(100, 9999) if '{:03d}' not in cust['rfq_fmt'] else rng.randint(100, 999)),
           'date': d0.isoformat(), 'date_txt': R.fmt_date(d0.isoformat(), date_style), 'rows': rows, 'gt_lines': gt,
           'rfq_in_body': False}
    return doc


DEV_PLAN = [('pdf', 8), ('scan', 6), ('xlsx', 3), ('csv', 3), ('email', 5)]


def generate(out_dir, seed=SEED, clean=True, plan=None):
    rng = random.Random(seed)
    if clean and os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    for sub in ('docs', 'ground_truth'):
        os.makedirs(os.path.join(out_dir, sub), exist_ok=True)
    catalog = build_catalog()
    xrefs = build_xrefs(catalog, random.Random(7))  # the customers' cross-references are the same in every set
    save_catalog(catalog, xrefs, out_dir)
    taken = {norm_part(c['mpn']) for c in catalog} | {norm_part(a) for c in catalog for a in c['aliases']}
    taken |= {norm_part(k) for m in xrefs.values() for k in m}
    meta = []
    for dtype, count in (plan or PLAN):
        for k in range(1, count + 1):
            doc = build_doc(rng, catalog, xrefs, taken, k, dtype, count)
            subtype = ''
            base = os.path.join(out_dir, 'docs', doc['id'])
            rs = rng.randint(0, 10 ** 6)
            if dtype in ('pdf', 'scan'):
                layout = LAYOUTS[(k - 1) % 4]
                subtype = layout
                if dtype == 'pdf':
                    path = base + '.pdf'
                    R.render_pdf(doc, path, layout)
                else:
                    tmp = base + '_tmp.pdf'
                    R.render_pdf(doc, tmp, layout, handwritten=True)
                    as_pdf = k % 2 == 0
                    path = base + ('.pdf' if as_pdf else '.jpg')
                    R.make_scan(tmp, path, rs, as_pdf, 'RECEIVED ' + R.fmt_date(doc['date'], 'dmy_mon').upper()[:6])
                    os.remove(tmp)
            elif dtype in ('xlsx', 'csv'):
                import numpy as np
                hdr = R.HEADERS[(k - 1) % len(R.HEADERS)]
                subtype = hdr['name']
                path = base + '.' + dtype
                R.render_table_file(doc, path, dtype, hdr, np.random.default_rng(rs))
            else:
                style = EMAIL_STYLES[(k - 1) % 4]
                subtype = style
                doc['rfq_in_body'] = style == 'bullets' and k % 2 == 0
                path = base + '.eml'
                R.render_eml(doc, path, style)
            gt = {'doc_id': doc['id'], 'file': os.path.relpath(path, out_dir).replace('\\', '/'), 'type': dtype,
                  'subtype': subtype, 'customer': doc['customer_name'], 'rfq_no': doc['rfq_no'], 'date': doc['date'],
                  'lines': doc['gt_lines']}
            with open(os.path.join(out_dir, 'ground_truth', doc['id'] + '.json'), 'w', encoding='utf-8') as f:
                json.dump(gt, f, indent=1, ensure_ascii=False)
            meta.append({'doc_id': doc['id'], 'type': dtype, 'subtype': subtype, 'lines': len(doc['gt_lines'])})
    return meta


if __name__ == '__main__':
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else 'data'
    if len(sys.argv) > 2 and sys.argv[2] == 'dev':
        m = generate(out, seed=SEED + 1, plan=DEV_PLAN)
    else:
        m = generate(out)
    print(len(m), 'documents,', sum(x['lines'] for x in m), 'lines ->', out)
