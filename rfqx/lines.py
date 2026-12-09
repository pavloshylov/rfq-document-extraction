"""Synthetic RFQ line generator with ground truth. Used only by the data generator and the evaluator -
the extraction/matching code never imports it."""
import re

from .catalog import FRACTIONS, MAT_NAME
from .normalize import norm_part, unit_to_base

STAINLESS = {'A2', 'A4', 'SS'}
ZINC = {'8.8Z', '4.8Z', '8Z'}
UNIT_PCS = ['pcs', 'pcs', 'pcs', 'ea', 'pc', 'each', 'nos']
NOTES = ['urgent', 'need 3.1 certificate', 'alternative brand OK', 'ship with order 4471', 'please confirm lead time',
         'RoHS cert. required', 'for planned shutdown', 'call before delivery', 'partial delivery OK']
DIFFICULTIES = ['exact', 'format', 'xref', 'typo_abbrev', 'desc_only', 'not_in_catalog']
# which catalog attributes the generator may "disclose" in a description (generator-side logic only)
KEYS = {'bearing': ['designation', 'seal'], 'hex bolt': ['size', 'length', 'material'],
        'nut': ['size', 'material'], 'washer': ['size', 'material'], 'threaded rod': ['size', 'material'],
        'ball valve': ['size_in', 'material', 'pn'], 'check valve': ['size_in', 'material', 'pn'],
        'elbow': ['size_in', 'material'], 'tee': ['size_in', 'material'], 'nipple': ['size_in', 'material'],
        'union': ['size_in', 'material'], 'coupling': ['size_in', 'material']}
NOT_IN_CATALOG = [
    'Hydraulic hose 1/2" 2SN, 10 m coil', 'Gear oil ISO VG 220, 20 l drum', 'Hex bolt M20x80 8.8 zinc plated',
    'Ball valve 2-1/2" BSP brass PN16', 'Deep groove ball bearing 6405-2RS', 'V-belt SPB 2240',
    'Hex bolt M5x20 A2', 'Tapered roller bearing 32008', 'Butterfly valve DN100 PN16 wafer',
    'Safety gloves size 9 (pair)', 'Grease cartridge lithium EP2 400 g', 'Hex nut M24 A2',
    'Elbow 90 deg 4" BSP galvanised', 'Cable gland PG16', 'Needle roller bearing NA4905',
    'Threaded rod M20 A2 1 m', 'Pressure gauge 0-16 bar 63 mm', 'Flat washer M3 A2']


def inch_txt(s, rng, style=None):
    f = FRACTIONS[s]
    style = style or rng.choice(['q', 'q', 'in', 'dn'])
    if style == 'dn' and s in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
        return 'DN%d' % {0.5: 15, 0.75: 20, 1.0: 25, 1.25: 32, 1.5: 40, 2.0: 50}[s]
    return f + ('"' if style == 'q' else ' inch')


def _mat_word(m, rng, generic=False):
    if m in STAINLESS:
        if generic:
            return rng.choice(['stainless', 'stainless steel', 'inox'])
        return {'A2': rng.choice(['A2', 'stainless A2', 'A2-70']), 'A4': rng.choice(['A4', 'stainless A4']),
                'SS': rng.choice(['SS316', 'stainless 316', 'SS', 'stainless'])}[m]
    return {'8.8Z': rng.choice(['8.8 zinc', 'zinc plated 8.8', '8.8 ZP']), '4.8Z': rng.choice(['4.8 zinc', 'zinc plated']),
            '8Z': rng.choice(['zinc plated', 'zinc', 'ZP']), 'BR': rng.choice(['brass', 'brass', 'BR']),
            'GI': rng.choice(['galvanised', 'galv.', 'GI'])}[m]


def describe(sku, rng, disclose, generic_mat=False):
    """Render the disclosed attributes of a catalog item as a human-style description."""
    a = sku['attrs']
    t = a['type']
    d = disclose
    mat = _mat_word(a['material'], rng, generic_mat) if 'material' in d and a.get('material') else ''
    if t == 'bearing':
        seal = {'open': rng.choice(['open', 'open type']), '2RS': rng.choice(['2RS', 'sealed 2RS', 'rubber sealed']),
                'ZZ': rng.choice(['ZZ', 'shielded ZZ', 'metal shielded'])}[a['seal']] if 'seal' in d else ''
        if 'designation' in d:
            return rng.choice([f'Deep groove ball bearing {a["designation"]} {seal}', f'Ball bearing {a["designation"]} {seal}',
                               f'Bearing {a["designation"]} {seal}']).strip()
        return f'{a["bore"]}x{a["od"]}x{a["width"]} {seal} ball bearing'.replace('  ', ' ')
    size = a.get('size') or (inch_txt(a['size_in'], rng) if 'size_in' in d or 'size' in d else '')
    if t == 'hex bolt':
        ln = f'x{a["length"]}' if 'length' in d else ''
        s = a['size'] + ln
        return rng.choice([f'Hex bolt {s} {mat}', f'{s} hex bolt {mat}', f'Screw hex head DIN933 {s} {mat}',
                           f'Bolt {s.replace("x", " x ")} {mat}']).replace('  ', ' ').strip()
    if t == 'nut':
        return rng.choice([f'Hex nut {a["size"]} {mat}', f'Nut {a["size"]} DIN934 {mat}']).strip()
    if t == 'washer':
        return rng.choice([f'Flat washer {a["size"]} {mat}', f'Washer {a["size"]} DIN125 {mat}']).strip()
    if t == 'threaded rod':
        return rng.choice([f'Threaded rod {a["size"]} {mat}, 1 m', f'Studding {a["size"]} {mat} 1m']).strip()
    pn = f'PN{a["pn"]}' if 'pn' in d and 'pn' in a else ''
    if pn and rng.random() < 0.2:
        pn = f'{a["pn"]} bar'
    sz = inch_txt(a['size_in'], rng)
    if t == 'ball valve':
        return rng.choice([f'Ball valve {sz} {mat} {pn}', f'{sz} {mat} ball valve {pn}']).replace('  ', ' ').strip()
    if t == 'check valve':
        return rng.choice([f'Check valve {sz} {mat} {pn}', f'Non-return valve {sz} {mat} {pn}']).replace('  ', ' ').strip()
    nm = {'elbow': 'Elbow 90°', 'tee': 'Tee', 'nipple': 'Hex nipple', 'union': 'Union', 'coupling': 'Coupling'}[t]
    return rng.choice([f'{nm} {sz} {mat}', f'{sz} {mat} {nm.lower()}']).replace('  ', ' ').strip()


def generic_desc(sku, rng):
    t = sku['attrs']['type']
    base = {'bearing': 'Ball bearing', 'hex bolt': 'Hex bolt', 'nut': 'Hex nut', 'washer': 'Washer',
            'threaded rod': 'Threaded rod', 'ball valve': 'Ball valve', 'check valve': 'Check valve',
            'elbow': 'Elbow', 'tee': 'Tee', 'nipple': 'Nipple', 'union': 'Union', 'coupling': 'Coupling'}[t]
    return rng.choice([base, base, base + ' (as before)', base + ' - spare', 'Spare ' + base.lower()])


def abbreviate(text, rng):
    for a, b in [(r'stainless steel|stainless', ['SS', 'stnl', 'S/S']), (r'galvanised|galv\.', ['galv', 'GI']),
                 (r'brass', ['brs', 'BRS']), (r'Ball bearing|Deep groove ball bearing|Bearing|ball bearing', ['BRG', 'brg']),
                 (r'Ball valve|ball valve', ['Ball vlv', 'BLL VLV']), (r'Hex bolt|hex bolt', ['HX BLT', 'hex blt']),
                 (r'Elbow|elbow', ['ELB', 'elb']), (r'Coupling|coupling', ['CPLG']), (r'zinc plated|zinc', ['ZP', 'zp'])]:
        if re.search(a, text) and rng.random() < 0.8:
            text = re.sub(a, rng.choice(b), text, count=1)
    return text


def part_variant(sku, rng):
    m = sku['mpn']
    a = sku['attrs']
    if a['type'] == 'bearing':
        if a['seal'] == '2RS':
            return rng.choice([f'{a["designation"]} 2RS1', f'{a["designation"]}2RS', f'{a["designation"]}-2rs', f'{a["designation"]} 2RSH'])
        if a['seal'] == 'ZZ':
            return rng.choice([f'{a["designation"]} 2Z', f'{a["designation"]}ZZ', f'{a["designation"]}-zz', f'{a["designation"]} ZZ'])
        return m
    return rng.choice([m.replace('-', ' '), m.replace('-', '/'), m.lower(), m.replace('-', '').replace('x', 'X'),
                       m.replace('-', ' ').upper()])


def make_typo(sku, rng, taken):
    m = sku['mpn']
    for _ in range(50):
        chars = list(m)
        idx = [i for i, c in enumerate(chars) if c.isalnum()]
        i = rng.choice(idx[1:])
        op = rng.choice(['del', 'swap', 'dup', 'sub'])
        if op == 'del':
            del chars[i]
        elif op == 'swap' and i + 1 < len(chars) and chars[i + 1].isalnum():
            chars[i], chars[i + 1] = chars[i + 1], chars[i]
        elif op == 'dup':
            chars.insert(i, chars[i])
        elif op == 'sub' and chars[i].isdigit():
            chars[i] = str((int(chars[i]) + rng.choice([1, 2, 3])) % 10)
        else:
            continue
        t = ''.join(chars)
        if norm_part(t) not in taken and norm_part(t) != norm_part(m):
            return t
    return m + 'X'


def qty_unit(sku, rng, unit_style):
    a = sku['attrs']
    t = a['type']
    if sku['uom'] == 'm':
        q = rng.choice([5, 10, 20, 30])
        if rng.random() < 0.25:
            return q * 3, 'ft'
        return q, 'm'
    if t in ('hex bolt', 'nut', 'washer'):
        r = rng.random()
        if r < 0.3:
            return rng.randint(1, 10), rng.choice(['box of 100', 'box of 100', 'pack of 50', 'box of 250'])
        return rng.choice([50, 100, 200, 250, 500, 1000]), unit_style
    if t == 'bearing':
        if rng.random() < 0.12:
            return rng.randint(1, 5), 'box of 10'
        return rng.choice([2, 4, 6, 8, 10, 12, 20, 25, 50]), unit_style
    if t in ('ball valve', 'check valve'):
        return rng.choice([1, 2, 3, 4, 5, 6, 10, 12, 20]), unit_style
    return rng.choice([4, 5, 8, 10, 12, 20, 24, 50, 100]), unit_style


def disclosure(sku, rng, partial):
    keys = list(KEYS[sku['attrs']['type']])
    if sku['attrs']['type'] == 'bearing' and rng.random() < 0.4:
        d = {'bore', 'od', 'width', 'seal'}
    else:
        d = set(keys)
    if partial:
        droppable = [k for k in ('material', 'pn', 'seal', 'length') if k in d]
        if droppable:
            d.discard(rng.choice(droppable))
    return d


def candidates_for(catalog, disclosed_attrs, generic_mat):
    """Generator-side ground truth for ambiguity: catalog items consistent with what the text discloses."""
    out = []
    for c in catalog:
        a = c['attrs']
        ok = True
        for k, v in disclosed_attrs.items():
            if k == 'material':
                if generic_mat:
                    ok &= (a.get('material') in STAINLESS) if v in STAINLESS else (a.get('material') in ZINC if v in ZINC else a.get('material') == v)
                else:
                    ok &= a.get('material') == v
            else:
                ok &= a.get(k) == v
        if ok:
            out.append(c['sku'])
    return out


def make_line(rng, catalog, xrefs, customer, difficulty, unit_style, taken):
    """Returns the printed fields + ground truth for one RFQ line."""
    by_sku = {c['sku']: c for c in catalog}
    cust_xref = xrefs.get(customer['name'], {})
    if difficulty == 'xref' and not cust_xref:
        difficulty = 'exact'
    ambiguous = False
    if difficulty == 'not_in_catalog':
        desc = rng.choice(NOT_IN_CATALOG)
        q = rng.choice([1, 2, 4, 5, 10, 20])
        u = 'm' if 'coil' in desc or 'Threaded' in desc else unit_style
        return {'customer_part_no': '', 'description': desc, 'qty': q, 'unit': u, 'gt_sku': None,
                'difficulty': difficulty, 'ambiguous': False}
    if difficulty == 'xref':
        code = rng.choice(sorted(cust_xref))
        sku = by_sku[cust_xref[code]]
        part = code
        desc = generic_desc(sku, rng) if rng.random() < 0.5 else describe(sku, rng, {'size', 'size_in'} & set(KEYS[sku['attrs']['type']]))
    else:
        sku = rng.choice(catalog)
        if difficulty == 'exact':
            part = sku['mpn']
            desc = describe(sku, rng, set(KEYS[sku['attrs']['type']])) if rng.random() < 0.5 else generic_desc(sku, rng)
        elif difficulty == 'format':
            part = part_variant(sku, rng)
            desc = generic_desc(sku, rng) if rng.random() < 0.5 else describe(sku, rng, set(KEYS[sku['attrs']['type']]))
        elif difficulty == 'typo_abbrev':
            part = make_typo(sku, rng, taken)
            desc = abbreviate(describe(sku, rng, set(KEYS[sku['attrs']['type']])), rng)
        else:  # desc_only
            part = ''
            partial = rng.random() < 0.25
            d = disclosure(sku, rng, partial)
            generic = sku['attrs'].get('material') in STAINLESS and rng.random() < 0.3
            desc = describe(sku, rng, d, generic_mat=generic)
            disc = {k: v for k, v in sku['attrs'].items() if k in d}
            if 'material' in disc and generic:
                pass
            if sku['attrs']['type'] == 'bearing' and 'bore' in d:
                disc.update({k: sku['attrs'][k] for k in ('bore', 'od', 'width')})
            cands = candidates_for(catalog, {**{'type': sku['attrs']['type']}, **disc}, generic)
            ambiguous = len(cands) > 1
            if ambiguous:
                difficulty = 'ambiguous'
    q, u = qty_unit(sku, rng, unit_style)
    return {'customer_part_no': part, 'description': desc, 'qty': q, 'unit': u, 'gt_sku': sku['sku'],
            'difficulty': difficulty, 'ambiguous': ambiguous}


def finish_gt(line):
    b = unit_to_base(line['qty'], line['unit'])
    line['qty_base'], line['unit_base'] = (b if b else (None, None))
    return line
