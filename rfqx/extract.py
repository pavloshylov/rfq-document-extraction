"""Document -> structured JSON. PDF/scan/image: Gemini multimodal; Excel/CSV: pandas-style parsing with the
LLM only mapping unknown headers; e-mail: Gemini on the text. Output follows one fixed schema."""
import csv
import email
import io
import os
from typing import List, Optional

from google.genai import types
from pydantic import BaseModel

from .normalize import parse_date, split_multi_part, split_qty_unit


class Line(BaseModel):
    line_no: Optional[int] = None
    customer_part_no: Optional[str] = None
    description: Optional[str] = None
    qty: Optional[float] = None
    unit: Optional[str] = None
    requested_date: Optional[str] = None
    notes: Optional[str] = None


class RFQ(BaseModel):
    customer: Optional[str] = None
    rfq_no: Optional[str] = None
    date: Optional[str] = None
    lines: List[Line]


class ColumnMap(BaseModel):
    header_row: int
    line_no_col: Optional[int] = None
    part_col: Optional[int] = None
    description_col: Optional[int] = None
    qty_col: Optional[int] = None
    unit_col: Optional[int] = None
    requested_date_col: Optional[int] = None
    notes_col: Optional[int] = None
    customer: Optional[str] = None
    rfq_no: Optional[str] = None
    date: Optional[str] = None


SYSTEM = (
    'You extract request-for-quotation (RFQ) data from a document sent by a customer to a supplier. '
    'Rules: (1) Copy text exactly as written - do not correct typos, do not expand abbreviations, do not normalise '
    'part numbers. (2) Output one line object per requested item. If one printed row lists several items (e.g. two part '
    'numbers), output one line per item with the same line_no and the quantity/unit that applies to it. '
    '(3) qty is the number only; unit is the unit text exactly as written (e.g. "pcs", "box of 100", "m"); if quantity '
    'and unit are in one cell ("5 box of 100") split them. (4) customer is the company that sends the RFQ, never the '
    'supplier (Northwind Industrial Supply). (5) Dates as YYYY-MM-DD; numeric dates with dots are day.month.year. '
    '(6) Use null for anything that is not present. (7) Put handwritten or typed remarks of a line into notes. '
    '(8) Ignore stamps and signatures. Do not invent items.')
MAP_SYSTEM = (
    'You get the first rows of a spreadsheet/CSV with a request for quotation (RFQ); rows are numbered from 0 and '
    'cells separated by " | ". Identify which row holds the column headers and which column index holds each field '
    '(use null if absent; headers may be in other languages). If quantity and unit share one column, set qty_col to it '
    'and unit_col to null. Also read customer (the company sending the RFQ, not Northwind Industrial Supply), rfq_no and '
    'date (YYYY-MM-DD) from the rows above the header if present.')


def _mime(path):
    ext = os.path.splitext(path)[1].lower()
    return {'.pdf': 'application/pdf', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png'}[ext]


def read_table(path):
    """Raw cell grid (list of list of str/number) of an xlsx/csv file."""
    if path.lower().endswith('.xlsx'):
        from openpyxl import load_workbook
        ws = load_workbook(path, data_only=True).active
        return [[c for c in row] for row in ws.iter_rows(values_only=True)]
    with open(path, encoding='utf-8', newline='') as f:
        txt = f.read()
    delim = ';' if txt.count(';') > txt.count(',') else ','
    return list(csv.reader(io.StringIO(txt), delimiter=delim))


def _cell(row, i):
    if i is None or i >= len(row) or row[i] is None or str(row[i]).strip() == '':
        return None
    return row[i]


def extract_table(path, llm):
    grid = read_table(path)
    head = '\n'.join(f'{i}: ' + ' | '.join('' if c is None else str(c) for c in r) for i, r in enumerate(grid[:14]))
    cm, usage = llm.call([head], ColumnMap, system=MAP_SYSTEM)
    lines = []
    for r in grid[cm['header_row'] + 1:]:
        if all(c is None or str(c).strip() == '' for c in r):
            continue
        part, desc = _cell(r, cm['part_col']), _cell(r, cm['description_col'])
        if part is None and desc is None:
            continue
        qv, unit = _cell(r, cm['qty_col']), _cell(r, cm['unit_col'])
        if isinstance(qv, (int, float)):
            qty = float(qv)
        else:
            qty, u2 = split_qty_unit(qv)
            unit = unit or u2
        ln = _cell(r, cm['line_no_col'])
        try:
            ln = int(float(ln)) if ln is not None else None
        except ValueError:
            ln = None
        rd = parse_date(_cell(r, cm['requested_date_col']))
        note = _cell(r, cm['notes_col'])
        for p in (split_multi_part(part) if part is not None else [None]):
            lines.append({'line_no': ln, 'customer_part_no': None if p is None else str(p).strip(),
                          'description': None if desc is None else str(desc).strip(), 'qty': qty,
                          'unit': None if unit is None else str(unit).strip(), 'requested_date': rd,
                          'notes': None if note is None else str(note).strip()})
    src = '\n'.join(' '.join('' if c is None else str(c) for c in r) for r in grid)
    return {'customer': cm['customer'], 'rfq_no': cm['rfq_no'], 'date': parse_date(cm['date']) or cm['date'],
            'lines': lines}, usage, src


def extract_email(path, llm):
    with open(path, 'rb') as f:
        msg = email.message_from_binary_file(f)
    body = msg.get_payload(decode=True).decode('utf-8', 'replace')
    text = f'Subject: {msg["Subject"]}\nDate: {msg["Date"]}\nFrom: {msg["From"]}\n\n{body}'
    out, usage = llm.call([text + '\n\n(Take the document date from the Date header.)'], RFQ, system=SYSTEM)
    return out, usage, text


def extract_file(path, llm):
    """-> (result dict, usage dict, source text or None when the document has no text layer)"""
    ext = os.path.splitext(path)[1].lower()
    if ext in ('.xlsx', '.csv'):
        return extract_table(path, llm)
    if ext == '.eml':
        return extract_email(path, llm)
    with open(path, 'rb') as f:
        data = f.read()
    out, usage = llm.call([types.Part.from_bytes(data=data, mime_type=_mime(path)),
                           'Extract the RFQ from this document.'], RFQ, system=SYSTEM)
    return out, usage, pdf_text(path) if ext == '.pdf' else None


def pdf_text(path):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        return '\n'.join((p.extract_text() or '') for p in pdf.pages)


def source_text(path):
    """Text layer of the source (None for scans/images) - used by the validators."""
    ext = os.path.splitext(path)[1].lower()
    if ext == '.pdf':
        return pdf_text(path)
    if ext in ('.xlsx', '.csv'):
        return '\n'.join(' '.join('' if c is None else str(c) for c in r) for r in read_table(path))
    if ext == '.eml':
        with open(path, 'rb') as f:
            msg = email.message_from_binary_file(f)
        return f'{msg["Subject"]}\n' + msg.get_payload(decode=True).decode('utf-8', 'replace')
    return None
