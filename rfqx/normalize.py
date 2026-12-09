"""Deterministic helpers: part-number normalisation, attribute parser, unit/qty and date handling.
No LLM is used here - everything is plain, testable code."""
import re
from datetime import date, datetime

# ---------------------------------------------------------------- part numbers
_SEAL_SYN = {'2RS1': '2RS', '2RSH': '2RS', '2RSR': '2RS', '2RS': '2RS', '2RZ': '2RS',
             '2Z': 'ZZ', '2ZR': 'ZZ', 'ZZ': 'ZZ', 'ZZC3': 'ZZ'}


def norm_part(s):
    """6205-2RS = 6205 2RS1 = 62052RS = 6205-2rs ; DIN933-M8x30-A2 = DIN 933 M8X30 A2 ..."""
    if not s:
        return ''
    t = re.sub(r'[^A-Z0-9]', '', str(s).upper())
    m = re.match(r'^(6[0-3]\d{2})([A-Z0-9]*)$', t)
    if m and m.group(2) in _SEAL_SYN:
        return m.group(1) + _SEAL_SYN[m.group(2)]
    return t


def split_multi_part(cell):
    """'6205-2RS / 6206-2RS' -> two part numbers (only when both sides look like part numbers)."""
    if not cell:
        return []
    parts = [p.strip() for p in re.split(r'\s*(?:/|\+|;|&|\band\b)\s*', str(cell)) if p.strip()]
    if len(parts) > 1 and all(re.search(r'\d', p) and len(re.sub(r'\W', '', p)) >= 4 for p in parts):
        return parts
    return [str(cell).strip()]


# ---------------------------------------------------------------- units
ALLOWED_BASE = ('pcs', 'm', 'kg')
_PACK = re.compile(r'^(?:box|bx|pack|pk|pkt|carton|ctn|case|bag)\s*(?:of|/|x|-)?\s*(\d+)$')


def unit_to_base(qty, unit):
    """(qty, 'box of 100') -> (500.0, 'pcs'); returns None if the unit is unknown."""
    if qty is None:
        return None
    u = (unit or '').strip().lower().replace('.', '')
    if u == '':
        return None
    m = _PACK.match(u)
    if m:
        return float(qty) * int(m.group(1)), 'pcs'
    if u in ('pcs', 'pc', 'ea', 'each', 'unit', 'units', 'nos', 'no', 'pieces', 'piece', 'st', 'stk', 'stück'):
        return float(qty), 'pcs'
    if u in ('doz', 'dozen', 'dz'):
        return float(qty) * 12, 'pcs'
    if u in ('m', 'mtr', 'mtrs', 'metre', 'metres', 'meter', 'meters'):
        return float(qty), 'm'
    if u in ('ft', 'feet', 'foot'):
        return round(float(qty) * 0.3048, 3), 'm'
    if u in ('kg', 'kgs'):
        return float(qty), 'kg'
    if u in ('lb', 'lbs'):
        return round(float(qty) * 0.45359237, 3), 'kg'
    return None


def split_qty_unit(text):
    """'50 pcs' / '5 box of 100' / '12' -> (qty, unit|None)"""
    if text is None:
        return None, None
    m = re.match(r'^\s*(\d+(?:[.,]\d+)?)\s*(.*)$', str(text))
    if not m:
        return None, None
    return float(m.group(1).replace(',', '.')), (m.group(2).strip() or None)


# ---------------------------------------------------------------- dates
_MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']


def parse_date(v):
    if v is None or v == '':
        return None
    if isinstance(v, (datetime, date)):
        return v.strftime('%Y-%m-%d')
    s = str(v).strip()
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})', s)
    if m:
        return f'{m.group(1)}-{m.group(2)}-{m.group(3)}'
    m = re.match(r'^(\d{1,2})[./](\d{1,2})[./](\d{4})$', s)
    if m:
        return f'{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}'
    m = re.match(r'^(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?,?\s+(\d{4})$', s)
    if m and m.group(2).lower() in _MONTHS:
        return f'{m.group(3)}-{_MONTHS.index(m.group(2).lower()) + 1:02d}-{int(m.group(1)):02d}'
    return None


# ---------------------------------------------------------------- attributes
_FRAC = {'1/2': 0.5, '3/4': 0.75, '1': 1.0, '1-1/4': 1.25, '1-1/2': 1.5, '2': 2.0}
_DN = {15: 0.5, 20: 0.75, 25: 1.0, 32: 1.25, 40: 1.5, 50: 2.0}
_TYPES = [  # (regex, type)
    (r'\b(?:non[- ]?return|check|nrv)\b', 'check valve'),
    (r'\bball\s*(?:valve|vlv)\b|\bb(?:a)?ll\s*v(?:al)?v?e?\b', 'ball valve'),
    (r'\b(?:valve|vlv)\b', 'valve'),
    (r'\b(?:bearing|bearings|brg|brgs)\b', 'bearing'),
    (r'\b(?:threaded\s*rod|studding|all[- ]?thread|rod)\b', 'threaded rod'),
    (r'\b(?:bolt|bolts|blt|screw|screws)\b', 'hex bolt'),
    (r'\bnuts?\b', 'nut'),
    (r'\b(?:washer|washers|wshr)\b', 'washer'),
    (r'\b(?:elbow|elb|ell)\b', 'elbow'),
    (r'\btee\b', 'tee'),
    (r'\b(?:nipple|nip)\b', 'nipple'),
    (r'\bunion\b', 'union'),
    (r'\b(?:coupling|cplg|socket)\b', 'coupling'),
]
_MAT = [
    (r'\bA2(?:-70)?\b|\b304\b', 'A2'), (r'\bA4(?:-80)?\b|\b316\b', 'A4'),
    (r'\bstainless\b|\bstnl\b|\binox\b|\bs/s\b|\bSS\b|\bsst\b|\bstainl\b', 'STAINLESS'),
    (r'\bzinc\b|\bzp\b|\bzn\b|\bplated\b', 'ZINC'),
    (r'\bgalv\w*\b|\bgi\b|\bhdg\b', 'GALV'), (r'\bbrass\b|\bbrs\b|\bbr\b', 'BRASS'),
    (r'\b8\.8\b', '8.8'), (r'\b4\.8\b', '4.8'),
]
SPECIFIC_MAT = {'A2', 'A4', '8.8', '4.8', 'BRASS'}
_CAND_MAT = {'A2': {'A2', 'STAINLESS'}, 'A4': {'A4', 'STAINLESS'}, 'SS': {'STAINLESS', 'A4'},
             '8.8Z': {'8.8', 'ZINC', 'GALV'}, '4.8Z': {'4.8', 'ZINC', 'GALV'}, '8Z': {'8.8', 'ZINC', 'GALV'},
             'BR': {'BRASS'}, 'GI': {'GALV', 'ZINC'}}


def parse_inch(t):
    """Pipe size in inches; sizes that the catalog does not stock (2-1/2", 4") are returned too, so that the
    attribute check can reject every catalog item instead of silently ignoring the size."""
    m = re.search(r'\bDN\s?(\d{2,3})\b', t, re.I)
    if m:
        return _DN.get(int(m.group(1)), -float(m.group(1)))
    m = re.search(r'(?<![\d/.])(\d)\s*[- ]\s*(\d)/(\d)(?![\d/])', t)
    if m and int(m.group(3)):
        return int(m.group(1)) + int(m.group(2)) / int(m.group(3))
    m = re.search(r'(?<![\d/.-])(\d)/(2|4|8)(?![\d/])', t)
    if m:
        return int(m.group(1)) / int(m.group(2))
    m = re.search(r'(?<![\d.])(\d\.\d{1,2})\s*(?:"|”|in\b|inch)', t, re.I)
    if m:
        return float(m.group(1))
    m = re.search(r'(?<![\d/.-])(\d{1,2})\s*(?:"|”|\'\'|in\b|inch(?:es)?\b)', t, re.I)
    if m:
        return float(m.group(1))
    return None


def parse_attrs(text):
    """Extract comparable attributes from free text (part number + description)."""
    t = ' ' + (text or '') + ' '
    a = {}
    for rx, typ in _TYPES:
        if re.search(rx, t, re.I):
            a['type'] = typ
            break
    m = re.search(r'\bM\s?(\d{1,2})\s*[x×*]\s*(\d{1,3})\b', t, re.I)
    if m:
        a['size'] = 'M' + m.group(1)
        a['length'] = int(m.group(2))
    else:
        m = re.search(r'\bM\s?(\d{1,2})\b', t, re.I)
        if m:
            a['size'] = 'M' + m.group(1)
    m = re.search(r'(?<!\d)(\d{1,3})\s*[x×*]\s*(\d{1,3})\s*[x×*]\s*(\d{1,2})(?!\d)', t, re.I)
    if m:
        a['bore'], a['od'], a['width'] = int(m.group(1)), int(m.group(2)), int(m.group(3))
    m = re.search(r'(?<!\d)(6[0-3]\d{2})(?!\d)', t)
    if m:
        a['designation'] = m.group(1)
    if re.search(r'2\s?RS|\bRS\d?\b|rubber', t, re.I):
        a['seal'] = '2RS'
    elif re.search(r'\bZZ\b|\b2Z\b|shield|\bmetal\b', t, re.I):
        a['seal'] = 'ZZ'
    elif re.search(r'\bopen\b', t, re.I):
        a['seal'] = 'open'
    m = re.search(r'\bDIN\s*-?\s*(\d{3})\b', t, re.I)
    if m:
        a['std'] = m.group(1)
    else:
        m = re.search(r'\bISO\s*-?\s*(4017|4032|7089)\b', t, re.I)
        if m:
            a['std'] = {'4017': '933', '4032': '934', '7089': '125'}[m.group(1)]
    inch = parse_inch(t)
    if inch is not None and 'size' not in a:
        a['size_in'] = inch
    m = re.search(r'\bPN\s?(\d{2})\b', t, re.I) or re.search(r'\b(\d{2})\s?bar\b', t, re.I)
    if m:
        a['pn'] = int(m.group(1))
    mats = {tok for rx, tok in _MAT if re.search(rx, t, re.I)}
    if mats:
        a['materials'] = mats
    return a


def attr_compare(p, c):
    """Compare parsed line attributes p with candidate attributes c -> (n_match, conflicts[list of names])."""
    match, conf = 0, []

    def chk(name, ok):
        nonlocal match
        if ok:
            match += 1
        else:
            conf.append(name)

    if 'type' in p:
        ct = c.get('type')
        chk('type', p['type'] == ct or (p['type'] == 'valve' and ct in ('ball valve', 'check valve')))
    for k in ('designation', 'seal', 'bore', 'od', 'width', 'size', 'length', 'size_in', 'pn'):
        if k in p:
            if k in c:
                chk(k, p[k] == c[k])
            elif k in ('size', 'length', 'size_in', 'designation', 'bore', 'od', 'width'):
                chk(k, False)  # candidate has no such attribute (e.g. M8 given for a ball valve)
    if 'std' in p:
        chk('std', c.get('std') == p['std'])
    if 'materials' in p:
        sat = _CAND_MAT.get(c.get('material'), set())
        L = p['materials']
        spec = L & SPECIFIC_MAT
        if spec:
            ok = spec <= sat
        else:
            ok = bool(L & sat)
        chk('material', ok if c.get('material') else False)
    return match, conf
