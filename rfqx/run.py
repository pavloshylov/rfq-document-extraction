"""CLI: python -m rfqx.run --data data --out out  (extract -> validate -> match -> route -> export)."""
import argparse
import json
import os
import re
import time
import warnings
from concurrent.futures import ThreadPoolExecutor

warnings.filterwarnings('ignore')


def load_env(path):
    if path and os.path.exists(path):
        m = re.search(r'^GEMINI_API_KEY=(.+)$', open(path, encoding='utf-8').read(), re.M)
        if m:
            os.environ['GEMINI_API_KEY'] = m.group(1).strip().strip('"')


def process_doc(gt, args, llm, matcher):
    from .extract import extract_file, source_text
    from .normalize import unit_to_base
    from .validate import validate
    path = os.path.join(args.data, gt['file'])
    cache = os.path.join(args.out, 'extracted', gt['doc_id'] + '.json')
    t0 = time.time()
    if os.path.exists(cache) and not args.force:
        c = json.load(open(cache, encoding='utf-8'))
        ext, usage = c['extraction'], c['usage']
        src = source_text(path)
    else:
        ext, usage, src = extract_file(path, llm)
        json.dump({'extraction': ext, 'usage': usage}, open(cache, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    flags, alerts = validate(ext, src, use_row_check=path.endswith('.pdf'))
    lines = []
    for e, f in zip(ext['lines'], flags):
        m = matcher.match(ext.get('customer'), e.get('customer_part_no'), e.get('description'))
        b = unit_to_base(e['qty'], e.get('unit')) if e.get('qty') else None
        lines.append({'extracted': e, 'flags': f, 'match': m, 'qty_base': b[0] if b else None,
                      'unit_base': b[1] if b else None})
    llm_in = sum(l['match'].get('llm_usage', {}).get('in', 0) for l in lines)
    llm_out = sum(l['match'].get('llm_usage', {}).get('out', 0) for l in lines)
    llm_calls = sum(1 for l in lines if l['match'].get('llm_used'))
    res = {'doc_id': gt['doc_id'], 'type': gt['type'], 'file': gt['file'], 'extraction': {k: v for k, v in ext.items() if k != 'lines'},
           'alerts': alerts, 'lines': lines,
           'usage': {'extract_in': usage['in'], 'extract_out': usage['out'], 'extract_sec': usage['sec'],
                     'extract_tries': usage['tries'], 'rerank_calls': llm_calls, 'rerank_in': llm_in, 'rerank_out': llm_out,
                     'wall_sec': round(time.time() - t0, 2)}}
    json.dump(res, open(os.path.join(args.out, 'results', gt['doc_id'] + '.json'), 'w', encoding='utf-8'), indent=1,
              ensure_ascii=False)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default='data')
    ap.add_argument('--out', default='out')
    ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--threshold', type=float, default=0.85)
    ap.add_argument('--limit', type=int)
    ap.add_argument('--force', action='store_true', help='ignore cached extraction')
    ap.add_argument('--no-llm-rerank', action='store_true')
    ap.add_argument('--env-file', default='.env')
    ap.add_argument('--model')
    args = ap.parse_args()
    load_env(args.env_file)
    from .catalog import load_catalog
    from .llm import LLM
    from .match import Matcher
    from .route import export
    for sub in ('extracted', 'results'):
        os.makedirs(os.path.join(args.out, sub), exist_ok=True)
    llm = LLM(args.model) if args.model else LLM()
    catalog, xrefs = load_catalog(args.data)
    matcher = Matcher(catalog, xrefs, llm=None if args.no_llm_rerank else llm)
    gts = [json.load(open(os.path.join(args.data, 'ground_truth', f), encoding='utf-8'))
           for f in sorted(os.listdir(os.path.join(args.data, 'ground_truth')))]
    # the pipeline only reads file path/type from the ground-truth json - never the expected lines
    gts = [{'doc_id': g['doc_id'], 'file': g['file'], 'type': g['type']} for g in gts][:args.limit]
    t0 = time.time()
    with ThreadPoolExecutor(args.workers) as ex:
        results = list(ex.map(lambda g: process_doc(g, args, llm, matcher), gts))
    wall = time.time() - t0
    approved, queue = export(results, args.out, {c['sku']: c for c in catalog}, args.threshold)
    summary = {'model': llm.model, 'date': time.strftime('%Y-%m-%d'), 'docs': len(results), 'workers': args.workers,
               'wall_seconds': round(wall, 1), 'llm_retries': llm.retries, 'retry_wait_seconds': round(llm.wait_s, 1),
               'approved': len(approved), 'review': len(queue)}
    json.dump(summary, open(os.path.join(args.out, 'run_summary.json'), 'w'), indent=1)
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
