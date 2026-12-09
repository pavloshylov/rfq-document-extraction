import json
import os

from rfqx.catalog import build_catalog, load_catalog
from rfqx.generate import generate

SMALL = [('pdf', 2), ('scan', 2), ('xlsx', 1), ('csv', 1), ('email', 2)]


def _files(d):
    out = {}
    for root, _, fs in os.walk(d):
        for f in fs:
            p = os.path.join(root, f)
            out[os.path.relpath(p, d)] = p
    return out


def test_same_seed_same_files(tmp_path):
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    generate(a, seed=5, plan=SMALL)
    generate(b, seed=5, plan=SMALL)
    fa, fb = _files(a), _files(b)
    assert fa.keys() == fb.keys() and len(fa) > 10
    for k in fa:
        if k.endswith('.xlsx'):  # zip timestamps differ; compare the cells
            from openpyxl import load_workbook
            va = [list(r) for r in load_workbook(fa[k]).active.iter_rows(values_only=True)]
            vb = [list(r) for r in load_workbook(fb[k]).active.iter_rows(values_only=True)]
            assert va == vb, k
        else:
            assert open(fa[k], 'rb').read() == open(fb[k], 'rb').read(), k


def test_different_seed_differs(tmp_path):
    generate(str(tmp_path / 'a'), seed=5, plan=SMALL)
    generate(str(tmp_path / 'b'), seed=6, plan=SMALL)
    ga = json.load(open(tmp_path / 'a' / 'ground_truth' / 'pdf_01.json', encoding='utf-8'))
    gb = json.load(open(tmp_path / 'b' / 'ground_truth' / 'pdf_01.json', encoding='utf-8'))
    assert ga != gb


def test_ground_truth_is_consistent_with_catalog(tmp_path):
    d = str(tmp_path / 'g')
    generate(d, seed=9, plan=SMALL)
    cat, xrefs = load_catalog(d)
    skus = {c['sku'] for c in cat}
    assert len(cat) == len(build_catalog()) and len(skus) == len(cat)
    n = 0
    for f in os.listdir(os.path.join(d, 'ground_truth')):
        g = json.load(open(os.path.join(d, 'ground_truth', f), encoding='utf-8'))
        assert os.path.exists(os.path.join(d, g['file']))
        for line in g['lines']:
            n += 1
            assert line['gt_sku'] is None or line['gt_sku'] in skus
            assert line['qty_base'] is not None and line['qty'] > 0
            if line['difficulty'] == 'not_in_catalog':
                assert line['gt_sku'] is None
    assert n > 20
    for m in xrefs.values():
        assert set(m.values()) <= skus
