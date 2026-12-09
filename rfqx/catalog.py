"""Synthetic catalog of the fictional Northwind Industrial Supply (deterministic, no randomness)."""
import csv
import json

FRACTIONS = {0.5: '1/2', 0.75: '3/4', 1.0: '1', 1.25: '1-1/4', 1.5: '1-1/2', 2.0: '2'}
SIZE_CODE = {0.5: '050', 0.75: '075', 1.0: '100', 1.25: '125', 1.5: '150', 2.0: '200'}
MAT_NAME = {'A2': 'stainless steel A2 (304)', 'A4': 'stainless steel A4 (316)', '8.8Z': 'zinc plated 8.8',
            '4.8Z': 'zinc plated 4.8', '8Z': 'zinc plated class 8', 'BR': 'brass', 'SS': 'stainless steel 316',
            'GI': 'galvanised steel'}
BEARINGS = {  # designation: (bore, OD, width)
    '6000': (10, 26, 8), '6001': (12, 28, 8), '6002': (15, 32, 9), '6003': (17, 35, 10), '6004': (20, 42, 12),
    '6005': (25, 47, 12), '6006': (30, 55, 13), '6007': (35, 62, 14), '6008': (40, 68, 15), '6009': (45, 75, 16),
    '6010': (50, 80, 16),
    '6200': (10, 30, 9), '6201': (12, 32, 10), '6202': (15, 35, 11), '6203': (17, 40, 12), '6204': (20, 47, 14),
    '6205': (25, 52, 15), '6206': (30, 62, 16), '6207': (35, 72, 17), '6208': (40, 80, 18), '6209': (45, 85, 19),
    '6210': (50, 90, 20),
    '6300': (10, 35, 11), '6301': (12, 37, 12), '6302': (15, 42, 13), '6303': (17, 47, 14), '6304': (20, 52, 15),
    '6305': (25, 62, 17), '6306': (30, 72, 19), '6307': (35, 80, 21), '6308': (40, 90, 23), '6309': (45, 100, 25),
    '6310': (50, 110, 27),
}
BOLT_LEN = {'M6': [16, 20, 25, 30, 40], 'M8': [20, 25, 30, 35, 40, 50], 'M10': [25, 30, 40, 50, 60],
            'M12': [30, 40, 50, 60, 80], 'M16': [40, 50, 60, 80]}
SIZES = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]


def _inch(s):
    return FRACTIONS[s] + '"'


def build_catalog():
    rows = []

    def add(mpn, desc, category, attrs, uom='pcs', aliases=()):
        rows.append({'sku': 'NW-%05d' % (10001 + len(rows) * 7), 'mpn': mpn, 'description': desc,
                     'category': category, 'attrs': attrs, 'uom': uom, 'aliases': list(aliases)})

    for des, (bore, od, w) in BEARINGS.items():
        for seal in ('open', '2RS', 'ZZ'):
            mpn = des if seal == 'open' else f'{des}-{seal}'
            sealtxt = {'open': 'open', '2RS': 'rubber sealed (2RS)', 'ZZ': 'metal shielded (ZZ)'}[seal]
            al = [] if seal == 'open' else ['BRG%s%s' % (des, 'RS' if seal == '2RS' else 'Z')]
            add(mpn, f'Deep groove ball bearing {mpn}, {bore}x{od}x{w} mm, {sealtxt}', 'bearing',
                {'type': 'bearing', 'designation': des, 'seal': seal, 'bore': bore, 'od': od, 'width': w}, aliases=al)
    for size, lens in BOLT_LEN.items():
        for ln in lens:
            for mat in ('A2', '8.8Z') + (('A4',) if size in ('M8', 'M10') else ()):
                add(f'DIN933-{size}x{ln}-{mat}', f'Hex bolt DIN 933 {size}x{ln} mm, {MAT_NAME[mat]}', 'fastener',
                    {'type': 'hex bolt', 'std': '933', 'size': size, 'length': ln, 'material': mat})
    for size in BOLT_LEN:
        for mat in ('A2', '8Z'):
            add(f'DIN934-{size}-{mat}', f'Hex nut DIN 934 {size}, {MAT_NAME[mat]}', 'fastener',
                {'type': 'nut', 'std': '934', 'size': size, 'material': mat})
        for mat in ('A2', '8.8Z'):
            add(f'DIN125-{size}-{mat}', f'Flat washer DIN 125 for {size}, {MAT_NAME[mat]}', 'fastener',
                {'type': 'washer', 'std': '125', 'size': size, 'material': mat})
        for mat in ('A2', '4.8Z'):
            add(f'DIN975-{size}-{mat}', f'Threaded rod DIN 975 {size}, 1 m length, {MAT_NAME[mat]}', 'fastener',
                {'type': 'threaded rod', 'std': '975', 'size': size, 'material': mat}, uom='m')
    for s in SIZES:
        for mat, pn in (('BR', 16), ('BR', 25), ('SS', 40)):
            add(f'BV-{SIZE_CODE[s]}-{mat}-{pn}', f'Ball valve {_inch(s)} BSP, {MAT_NAME[mat]}, PN{pn}, full bore',
                'valve', {'type': 'ball valve', 'size_in': s, 'material': mat, 'pn': pn})
        for mat, pn in (('BR', 16), ('SS', 40)):
            add(f'CV-{SIZE_CODE[s]}-{mat}-{pn}', f'Check valve (non-return) {_inch(s)} BSP, {MAT_NAME[mat]}, PN{pn}',
                'valve', {'type': 'check valve', 'size_in': s, 'material': mat, 'pn': pn})
    for kind, code, nm in (('elbow', 'EL90', 'Elbow 90 deg female-female'), ('tee', 'TE', 'Tee female'),
                           ('nipple', 'NP', 'Hex nipple male-male'), ('union', 'UN', 'Union female-female'),
                           ('coupling', 'CP', 'Coupling (socket) female-female')):
        mats = ('BR', 'SS', 'GI') if kind in ('elbow', 'tee', 'nipple') else ('BR', 'SS')
        for s in SIZES:
            for mat in mats:
                add(f'{code}-{SIZE_CODE[s]}-{mat}', f'{nm} {_inch(s)} BSP, {MAT_NAME[mat]}', 'fitting',
                    {'type': kind, 'size_in': s, 'material': mat})
    return rows


def customers():
    """6 fictional customers; the first three have their own part-number cross-references."""
    return [
        {'name': 'Harbor Mechanical Ltd', 'rfq_fmt': 'HM-26-{:04d}', 'prefix': 'HM-', 'xref': True,
         'addr': '14 Quay Street, Portsmouth'},
        {'name': 'Tessin Pump Works GmbH', 'rfq_fmt': 'TPW/2026/{:04d}', 'prefix': 'TPW', 'xref': True,
         'addr': 'Industriestr. 8, 24103 Kiel'},
        {'name': 'Ridgeline Packaging Co.', 'rfq_fmt': 'RP-RFQ-{:04d}', 'prefix': 'RL', 'xref': True,
         'addr': '2200 Ridge Road, Columbus'},
        {'name': 'Copperfield Dairy Ltd', 'rfq_fmt': 'CD{:05d}', 'prefix': '', 'xref': False,
         'addr': 'Mill Lane 3, Taunton'},
        {'name': 'Linden Conveyor Systems', 'rfq_fmt': 'LCS-{:04d}', 'prefix': '', 'xref': False,
         'addr': 'Lindenweg 41, Bremen'},
        {'name': 'Marlow Agricultural Supply', 'rfq_fmt': 'MAS-RFQ-{:03d}', 'prefix': '', 'xref': False,
         'addr': 'Fieldside Rd, Marlow'},
    ]


def build_xrefs(catalog, rng):
    """Per customer with xref: 28 random SKUs get the customer's own part numbers."""
    out = {}
    for c in customers():
        if not c['xref']:
            continue
        skus = rng.sample(catalog, 28)
        mp = {}
        for s in skus:
            if c['prefix'] == 'TPW':
                code = 'TPW-%05d' % rng.randint(10000, 99999)
            else:
                code = c['prefix'] + '%04d' % rng.randint(1000, 9999)
            if code not in mp:
                mp[code] = s['sku']
        out[c['name']] = mp
    return out


def save_catalog(catalog, xrefs, folder):
    with open(f'{folder}/catalog.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['sku', 'mpn', 'aliases', 'description', 'category', 'uom'])
        for r in catalog:
            w.writerow([r['sku'], r['mpn'], '|'.join(r['aliases']), r['description'], r['category'], r['uom']])
    with open(f'{folder}/catalog_attrs.json', 'w', encoding='utf-8') as f:
        json.dump({r['sku']: r['attrs'] for r in catalog}, f, indent=1)
    with open(f'{folder}/customer_xrefs.json', 'w', encoding='utf-8') as f:
        json.dump(xrefs, f, indent=1, ensure_ascii=False)


def load_catalog(folder):
    with open(f'{folder}/catalog_attrs.json', encoding='utf-8') as f:
        attrs = json.load(f)
    rows = []
    with open(f'{folder}/catalog.csv', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            r['aliases'] = [a for a in r['aliases'].split('|') if a]
            r['attrs'] = attrs[r['sku']]
            rows.append(r)
    with open(f'{folder}/customer_xrefs.json', encoding='utf-8') as f:
        xrefs = json.load(f)
    return rows, xrefs
