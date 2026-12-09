"""Validation in plain code (not in the LLM). Every flag is a reason to send the line to human review."""
import re

from .normalize import parse_date, unit_to_base

LINE_FLAGS = ('qty_invalid', 'unit_unknown', 'empty_line', 'qty_not_in_source', 'part_not_in_source')


def _numbers(text):
    out = set()
    for m in re.finditer(r'\d+(?:[.,]\d+)?', text or ''):
        out.add(float(m.group(0).replace(',', '.')))
    return out


def _plain(s):
    return re.sub(r'[^A-Z0-9]', '', str(s).upper())


def has_text_layer(src):
    return bool(src) and len(src.strip()) >= 40


def table_row_count(src):
    """Number of numbered table rows (1, 2, 3 ...) found in a text layer - the 'rows of the table' check."""
    exp = 1
    for ln in src.splitlines():
        m = re.match(r'^\s*(\d{1,2})[.)]?\s+\S', ln)
        if m and int(m.group(1)) == exp:
            exp += 1
    return exp - 1


def validate(doc, src, use_row_check=False):
    """doc: extraction result dict. src: text layer of the source (or None for scans).
    Returns (per-line flag lists, document-level alerts)."""
    text_ok = has_text_layer(src)
    nums = _numbers(src) if text_ok else set()
    plain_src = _plain(src) if text_ok else ''
    flags = []
    for ln in doc['lines']:
        f = []
        q = ln.get('qty')
        if q is None or not isinstance(q, (int, float)) or q <= 0:
            f.append('qty_invalid')
        if unit_to_base(q if q else 1, ln.get('unit')) is None:
            f.append('unit_unknown')
        if not (ln.get('customer_part_no') or '').strip() and not (ln.get('description') or '').strip():
            f.append('empty_line')
        if text_ok:
            if isinstance(q, (int, float)) and q > 0 and float(q) not in nums:
                f.append('qty_not_in_source')
            p = _plain(ln.get('customer_part_no') or '')
            if p and p not in plain_src:
                f.append('part_not_in_source')
        flags.append(f)
    alerts = []
    if not doc.get('customer'):
        alerts.append('customer_missing')
    if not doc.get('rfq_no'):
        alerts.append('rfq_no_missing')
    if not parse_date(doc.get('date')):
        alerts.append('date_missing_or_unparsed')
    if use_row_check and text_ok:
        rows = table_row_count(src)
        distinct = len({l.get('line_no') for l in doc['lines']})
        if rows and distinct != rows:
            alerts.append(f'row_count_mismatch(table={rows},extracted={distinct})')
    return flags, alerts
