"""Catalog matching: normalised exact match (MPN / alias / customer cross-reference) -> fuzzy part number ->
semantic search on the description (local embeddings) + attribute check -> LLM re-rank only when ambiguous ->
one confidence per line."""
import re
from typing import List, Optional

import numpy as np
from pydantic import BaseModel
from rapidfuzz import fuzz, process

from .normalize import attr_compare, norm_part, parse_attrs

# weights/thresholds (tuned on the separate dev set, see README)
W = {'exact': 0.97, 'exact_conflict': 0.45, 'fuzzy_id': 0.5, 'fuzzy_sem': 0.2, 'fuzzy_attr': 0.3,
     'desc_sem': 0.35, 'desc_attr': 0.65, 'few_attr_penalty': 0.7, 'margin_full': 0.10, 'fuzzy_cutoff': 80,
     'no_match_below': 0.45, 'llm_trigger': 0.85, 'llm_weight': 0.5}
LLM_LEVEL = {'high': 0.95, 'medium': 0.7, 'low': 0.4}


class Pick(BaseModel):
    sku: Optional[str] = None
    confidence: str
    reason: str


class Matcher:
    def __init__(self, catalog, xrefs, llm=None, embed_model='BAAI/bge-small-en-v1.5'):
        from fastembed import TextEmbedding
        self.cat = catalog
        self.by_sku = {c['sku']: c for c in catalog}
        self.llm = llm
        self.id_map = {}  # normalised id -> [sku]
        for c in catalog:
            for i in [c['mpn']] + c['aliases']:
                self.id_map.setdefault(norm_part(i), []).append(c['sku'])
        self.ids = list(self.id_map)
        self.xref = {cust: {norm_part(k): v for k, v in m.items()} for cust, m in xrefs.items()}
        self.emb = TextEmbedding(embed_model)
        self.cat_vec = np.array(list(self.emb.embed([c['description'] for c in catalog])))
        self.cat_vec /= np.linalg.norm(self.cat_vec, axis=1, keepdims=True)

    def _sem(self, text):
        v = np.array(list(self.emb.embed([text])))[0]
        v /= np.linalg.norm(v)
        return np.clip(self.cat_vec @ v, 0, 1)

    def _embedded_ids(self, desc):
        """Part number written inside the description (e.g. 'Bearing 6205-2RS 25x52x15')."""
        toks = re.findall(r'[A-Za-z0-9./+-]+', desc or '')
        hits = []
        for n in (1, 2, 3):
            for i in range(len(toks) - n + 1):
                k = norm_part(''.join(toks[i:i + n]))
                if len(k) >= 4 and k in self.id_map and re.search(r'\d', k):
                    hits.extend(self.id_map[k])
        return set(hits)

    def match(self, customer, part, desc, use_llm=True):
        part, desc = (part or '').strip(), (desc or '').strip()
        text = f'{part} {desc}'.strip()
        pn = norm_part(part)
        xhit = self.xref.get(customer, {}).get(pn) if pn else None
        mhit = set(self.id_map.get(pn, [])) if pn else set()
        fuzzy = {}
        if pn and not xhit and not mhit:
            for k, sc, _ in process.extract(pn, self.ids, scorer=fuzz.ratio, limit=8, score_cutoff=W['fuzzy_cutoff']):
                for s in self.id_map[k]:
                    fuzzy[s] = max(fuzzy.get(s, 0), sc / 100)
        # attributes come from the description. The part-number field only adds attributes when it is NOT an
        # identifier (known or near-miss): e.g. a spec such as '50x80x16' typed into the part column.
        parsed = parse_attrs(desc)
        if not (xhit or mhit or fuzzy):
            parsed = {**parse_attrs(part), **parsed}
        if not pn:
            for sku in self._embedded_ids(desc):
                mpn_n = norm_part(self.by_sku[sku]['mpn'])
                # '6001' written in free text while 6001-2RS / 6001-ZZ exist and no seal is stated: ambiguous
                if not parsed.get('seal') and any(i != mpn_n and i.startswith(mpn_n) for i in self.ids):
                    continue
                mhit.add(sku)
        sem = self._sem(desc or part)
        scored = []
        for i, c in enumerate(self.cat):
            sku = c['sku']
            nm, conf = attr_compare(parsed, c['attrs'])
            total = nm + len(conf)
            frac = nm / total if total else 0.3
            how = None
            if sku == xhit or sku in mhit:
                how = 'xref' if sku == xhit else 'exact'
                s = W['exact'] if not conf else W['exact_conflict']
            elif sku in fuzzy:
                how = 'fuzzy'
                s = W['fuzzy_id'] * fuzzy[sku] + W['fuzzy_sem'] * sem[i] + W['fuzzy_attr'] * frac
                if total == 0:
                    s *= W['few_attr_penalty']
            else:
                how = 'semantic'
                s = W['desc_sem'] * sem[i] + W['desc_attr'] * frac
                if total < 2:
                    s *= W['few_attr_penalty']
            if conf and how in ('fuzzy', 'semantic'):
                s = 0.25 * sem[i] + (0.2 * fuzzy.get(sku, 0))
            scored.append({'sku': sku, 'score': float(s), 'how': how, 'conflicts': conf, 'matched_attrs': nm})
        scored.sort(key=lambda x: -x['score'])
        top = scored[:5]
        s1 = top[0]['score']
        s2 = next((x['score'] for x in scored[1:] if not x['conflicts']), 0.0)
        if top[0]['how'] in ('exact', 'xref') and not top[0]['conflicts']:
            conf_v = s1
        else:
            conf_v = s1 * (0.7 + 0.3 * min(1.0, (s1 - s2) / W['margin_full']))
        tie = s2 > 0 and (s1 - s2) < 0.02 and top[0]['how'] not in ('exact', 'xref')
        res = {'tie': tie, 'sku': top[0]['sku'], 'confidence': round(conf_v, 4), 'method': top[0]['how'], 'llm_used': False,
               'reason': None, 'candidates': [{'sku': x['sku'], 'mpn': self.by_sku[x['sku']]['mpn'],
                                               'score': round(x['score'], 3), 'how': x['how'], 'conflicts': x['conflicts']}
                                              for x in top], 'parsed': {k: sorted(v) if isinstance(v, set) else v for k, v in parsed.items()}}
        if s1 < W['no_match_below']:
            res.update(sku=None, confidence=round(min(conf_v, 0.3), 4), reason='no catalog item fits the line')
            if not (self.llm and use_llm):
                return res
        if self.llm and use_llm and conf_v < W['llm_trigger'] and s1 >= 0.3:
            res = self._rerank(customer, part, desc, res)
        return res

    def _rerank(self, customer, part, desc, res):
        cands = '\n'.join(f'- {c["sku"]}: {self.by_sku[c["sku"]]["mpn"]} | {self.by_sku[c["sku"]]["description"]}'
                          for c in res['candidates'])
        prompt = (f'RFQ line from customer "{customer}":\nPart number: {part or "(none)"}\nDescription: {desc or "(none)"}\n\n'
                  f'Catalog candidates:\n{cands}\n\n'
                  'Pick the candidate that satisfies EVERY specification written in the line (size, length, material, '
                  'pressure class, seal type, standard). Do not guess a specification the line leaves open: if two or more '
                  'candidates remain possible, or none fits, answer sku=null. Give a one-sentence reason. '
                  'Size equivalences: DN15 = 1/2", DN20 = 3/4", DN25 = 1", DN32 = 1-1/4", DN40 = 1-1/2", DN50 = 2" (BSP); '
                  'SS316 / 316 stainless = stainless steel 316; ZP = zinc plated. '
                  'confidence = high only if exactly one candidate fits everything stated.')
        try:
            out, usage = self.llm.call([prompt], Pick, system='You match customer RFQ lines to a product catalog. Be strict.')
        except Exception as e:  # keep the algorithmic result
            res['reason'] = f'llm_error: {str(e)[:80]}'
            return res
        res['llm_usage'] = usage
        res['llm_used'] = True
        res['reason'] = out.get('reason')
        sku = out.get('sku')
        valid = {c['sku']: c for c in res['candidates']}
        if sku is None or sku not in valid:
            res['sku'] = None
            res['confidence'] = round(min(res['confidence'], 0.3), 4)
            res['method'] = 'llm_none'
        else:
            algo = valid[sku]['score'] if not valid[sku]['conflicts'] else 0.0
            lvl = LLM_LEVEL.get(out.get('confidence'), 0.4)
            res['sku'] = sku
            res['confidence'] = round((1 - W['llm_weight']) * algo + W['llm_weight'] * lvl, 4)
            res['method'] = 'llm_rerank'
            if res.get('tie'):  # the attributes leave two items equally possible; the LLM has no extra information
                res['confidence'] = min(res['confidence'], 0.8)
        return res
