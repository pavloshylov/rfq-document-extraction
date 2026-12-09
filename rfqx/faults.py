"""Fault injection: a SIMULATION that tests the code validators (not the LLM). Known-good extraction results get
one corruption each; we count how many the validators flag. Scans have no text layer, so value checks
(number/part present in the source) are impossible there - the numbers show that honestly."""
import copy
import os
import random

from .extract import source_text
from .validate import validate

FAULTS = ['qty_changed', 'qty_zero', 'unit_garbled', 'part_char_changed', 'line_dropped']


def inject(doc, kind, rng):
    d = copy.deepcopy(doc)
    i = rng.randrange(len(d['lines']))
    ln = d['lines'][i]
    if kind == 'qty_changed':
        ln['qty'] = float(ln['qty'] or 1) * 10 + 7
    elif kind == 'qty_zero':
        ln['qty'] = 0
    elif kind == 'unit_garbled':
        ln['unit'] = 'pcz'
    elif kind == 'part_char_changed':
        p = ln.get('customer_part_no') or ''
        if not p:
            return None
        j = rng.randrange(len(p))
        ln['customer_part_no'] = p[:j] + ('Q' if p[j] != 'Q' else 'K') + p[j + 1:]
    elif kind == 'line_dropped':
        if len(d['lines']) < 3:
            return None
        del d['lines'][i]
    return d, i


def run(docs, data_dir, seed=1):
    """docs: [(gt, result)] -> {kind: {'text_layer': [caught, total], 'scan': [caught, total]}}"""
    rng = random.Random(seed)
    out = {k: {'text_layer': [0, 0], 'scan': [0, 0]} for k in FAULTS}
    for g, r in docs:
        base = {'customer': r['extraction'].get('customer'), 'rfq_no': r['extraction'].get('rfq_no'),
                'date': r['extraction'].get('date'), 'lines': [l['extracted'] for l in r['lines']]}
        path = os.path.join(data_dir, g['file'])
        src = source_text(path)
        text_layer = bool(src) and len(src.strip()) >= 40
        row_check = path.endswith('.pdf')
        base_flags, base_alerts = validate(base, src, row_check)
        if any(base_flags) or any(a.startswith('row_count') for a in base_alerts):
            continue  # only start from documents the validators consider clean
        for kind in FAULTS:
            res = inject(base, kind, rng)
            if res is None:
                continue
            d, i = res
            flags, alerts = validate(d, src, row_check)
            if kind == 'line_dropped':
                caught = any(a.startswith('row_count') for a in alerts)
            else:
                caught = bool(flags[i])
            bucket = out[kind]['text_layer' if text_layer else 'scan']
            bucket[1] += 1
            bucket[0] += int(caught)
    return out
