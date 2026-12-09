"""Render synthetic RFQ documents: text PDF (4 layouts), scans (rendered + noise/rotation/blur/stamp),
Excel/CSV (5 header variants) and e-mails (4 styles). Fully deterministic for a given rng."""
import csv
import io
import os
from datetime import datetime
from xml.sax.saxutils import escape

import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
HAND = 'Helvetica-Oblique'
for _p in (r'C:\Windows\Fonts\Inkfree.ttf', r'C:\Windows\Fonts\segoesc.ttf'):
    if os.path.exists(_p):
        pdfmetrics.registerFont(TTFont('Hand', _p))
        HAND = 'Hand'
        break


def fmt_date(iso, style):
    y, m, d = iso.split('-')
    if style == 'dmy_dots' and int(d) > 12:
        return f'{d}.{m}.{y}'
    if style == 'iso':
        return iso
    return f'{int(d)} {MON[int(m) - 1]} {y}'


def qty_txt(r):
    q = r['qty']
    q = int(q) if float(q) == int(q) else q
    return f'{q} {r["unit"]}'


def _P(text, font='Helvetica', size=8.5, **kw):
    return Paragraph(escape(str(text)), ParagraphStyle('x', fontName=font, fontSize=size, leading=size + 2, **kw))


def render_pdf(doc, path, layout, handwritten=False):
    rows, cust = doc['rows'], doc['customer']
    nfont = HAND if handwritten else 'Helvetica-Oblique'
    nsize = 11 if handwritten else 8
    story = []
    title = {'A': 'REQUEST FOR QUOTATION', 'B': 'Quote request', 'C': 'RFQ', 'D': 'Inquiry'}[layout]
    hf = {'A': 'Helvetica-Bold', 'B': 'Times-Bold', 'C': 'Helvetica-Bold', 'D': 'Courier-Bold'}[layout]
    bf = {'A': 'Helvetica', 'B': 'Times-Roman', 'C': 'Helvetica', 'D': 'Courier'}[layout]
    story.append(_P(title, hf, 17, spaceAfter=6))
    story.append(_P(cust['name'], hf, 11))
    story.append(_P(cust['addr'], bf, 9, spaceAfter=6))
    lab = {'A': ('RFQ No.', 'Date'), 'B': ('Our reference', 'Issued'), 'C': ('RFQ #', 'Date'), 'D': ('Ref', 'Date')}[layout]
    story.append(_P(f'{lab[0]}: {doc["rfq_no"]}      {lab[1]}: {doc["date_txt"]}', bf, 10))
    story.append(_P('To: Northwind Industrial Supply - Sales Desk', bf, 9, spaceBefore=3, spaceAfter=8))
    story.append(_P('Please quote price and lead time for the items below.', bf, 9, spaceAfter=8))
    has_req = any(r['req_txt'] for r in rows)
    has_note = any(r['note'] for r in rows)
    if layout == 'D':
        for r in rows:
            t = f'{r["no"]}. {r["part"] + " - " if r["part"] else ""}{r["desc"]} - {qty_txt(r)}'
            if r['req_txt']:
                t += f' (need by {r["req_txt"]})'
            xml = escape(t)
            if r['note']:
                xml += f' <font name="{nfont}" size="{nsize}" color="#223377">  {escape(r["note"])}</font>'
            story.append(Paragraph(xml, ParagraphStyle('d', fontName='Courier', fontSize=9, leading=13, spaceAfter=4)))
    else:
        if layout == 'A':
            head = ['Line', 'Part No.', 'Description', 'Qty', 'UoM'] + (['Need by'] if has_req else []) + (['Notes'] if has_note else [])
            widths = [11, 34, 58, 12, 20] + ([22] if has_req else []) + ([28] if has_note else [])
        elif layout == 'B':
            head = ['Pos', 'Your Ref', 'Item', 'Order Qty', 'Unit'] + (['Delivery'] if has_req else []) + (['Remarks'] if has_note else [])
            widths = [10, 34, 58, 16, 18] + ([24] if has_req else []) + ([26] if has_note else [])
        else:
            head = ['#', 'Item', 'Quantity'] + (['Required'] if has_req else [])
            widths = [10, 110, 28] + ([26] if has_req else [])
        data = [[_P(h, 'Helvetica-Bold', 8.5) for h in head]]
        for r in rows:
            if layout == 'A':
                cells = [r['no'], r['part'], r['desc'], r['qty_s'], r['unit']]
            elif layout == 'B':
                cells = [r['no'], r['part'], r['desc'], r['qty_s'], r['unit']]
            else:
                xml = f'<b>{escape(r["part"])}</b><br/>{escape(r["desc"])}' if r['part'] else escape(r['desc'])
                if r['note']:
                    xml += f'<br/><font name="{nfont}" size="{nsize}" color="#223377">{escape(r["note"])}</font>'
                cells = [r['no'], Paragraph(xml, ParagraphStyle('c', fontName='Helvetica', fontSize=8.5, leading=10.5)),
                         qty_txt(r)]
            cells = [c if not isinstance(c, (str, int)) else _P(c, bf, 8.5) for c in cells]
            if has_req:
                cells.append(_P(r['req_txt'] or '', bf, 8.5))
            if layout != 'C' and has_note:
                cells.append(_P(r['note'] or '', nfont, nsize + 0.5 if handwritten else 8))
            data.append(cells)
        t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
        st = [('VALIGN', (0, 0), (-1, -1), 'TOP'), ('BOTTOMPADDING', (0, 0), (-1, -1), 4), ('TOPPADDING', (0, 0), (-1, -1), 4)]
        if layout == 'A':
            st += [('GRID', (0, 0), (-1, -1), 0.5, colors.black), ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#dddddd'))]
        elif layout == 'B':
            st += [('LINEBELOW', (0, 0), (-1, 0), 1, colors.black)] + [('BACKGROUND', (0, i), (-1, i), colors.HexColor('#f1f1f1'))
                                                                      for i in range(2, len(data), 2)]
        else:
            st += [('LINEBELOW', (0, 0), (-1, -1), 0.3, colors.grey)]
        t.setStyle(TableStyle(st))
        story.append(t)
    story.append(Spacer(1, 10 * mm))
    story.append(_P(f'Best regards, purchasing department, {cust["name"]}', bf, 9))
    SimpleDocTemplate(path, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
                      invariant=1, title=f'RFQ {doc["rfq_no"]}').build(story)


def make_scan(pdf_path, out_path, rng_seed, as_pdf, stamp_text):
    """Rasterise a PDF page and degrade it: paper tint, rotation, blur, noise, stamp."""
    import fitz
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    rs = np.random.default_rng(rng_seed)
    page = fitz.open(pdf_path)[0]
    pix = page.get_pixmap(dpi=120)
    img = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    # stamp
    try:
        fnt = ImageFont.truetype(r'C:\Windows\Fonts\arialbd.ttf', 34)
    except OSError:
        fnt = ImageFont.load_default()
    layer = Image.new('RGBA', img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    sx = int(rs.integers(int(img.width * .3), int(img.width * .62)))
    sy = int(rs.integers(int(img.height * .5), int(img.height * .75))) if rs.random() < .7 else int(rs.integers(int(img.height * .02), int(img.height * .06)))
    d.rectangle([sx, sy, sx + 330, sy + 64], outline=(190, 30, 40, 150), width=4)
    d.text((sx + 14, sy + 12), stamp_text, font=fnt, fill=(190, 30, 40, 150))
    layer = layer.rotate(float(rs.uniform(-12, 12)), expand=False)
    img = Image.alpha_composite(img.convert('RGBA'), layer).convert('RGB')
    tint = rs.uniform(0.93, 0.99)
    arr = np.asarray(img).astype(np.float32) * np.array([tint, tint * 0.985, tint * 0.95])
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    img = img.rotate(float(rs.uniform(-2.8, 2.8)), resample=Image.BICUBIC, expand=True, fillcolor=(205, 205, 200))
    img = img.filter(ImageFilter.GaussianBlur(float(rs.uniform(0.5, 1.1))))
    arr = np.asarray(img).astype(np.float32)
    arr += rs.normal(0, float(rs.uniform(6, 13)), arr.shape)
    gx = np.linspace(rs.uniform(-12, 0), rs.uniform(0, 12), arr.shape[1])[None, :, None]  # uneven lighting
    img = Image.fromarray(np.clip(arr + gx, 0, 255).astype(np.uint8))
    if not as_pdf:
        img.save(out_path, 'JPEG', quality=72)
    else:
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfgen import canvas
        buf = io.BytesIO()
        img.save(buf, 'JPEG', quality=72)
        buf.seek(0)
        c = canvas.Canvas(out_path, pagesize=A4, invariant=1)
        c.drawImage(ImageReader(buf), 0, 0, width=A4[0], height=A4[1])
        c.save()


HEADERS = [
    {'name': 'std', 'cols': ['Item', 'Part Number', 'Description', 'Qty', 'UOM', 'Required Date', 'Comments']},
    {'name': 'mfr', 'cols': ['Pos.', 'Mfr Part #', 'Item Description', 'Order Qty', 'Unit', 'Delivery', 'Remarks']},
    {'name': 'sap', 'cols': ['Ln', 'Material', 'Material Description', 'Quantity & UM', 'Need-by']},
    {'name': 'de', 'cols': ['Nr.', 'Artikelnr.', 'Bezeichnung', 'Menge', 'ME', 'Wunschtermin', 'Bemerkung']},
    {'name': 'short', 'cols': ['No', 'Code', 'Name', 'Qty Req.', 'UOM']},
]


def table_rows(doc, hdr):
    """Rows of the table for the given header variant (list of lists of cell values)."""
    cols = hdr['cols']
    out = []
    for r in doc['rows']:
        q = int(r['qty']) if float(r['qty']) == int(r['qty']) else r['qty']
        d = r['req_date']
        vals = {'Item': r['no'], 'Pos.': r['no'], 'Ln': r['no'], 'Nr.': r['no'], 'No': r['no'],
                'Part Number': r['part'], 'Mfr Part #': r['part'], 'Material': r['part'], 'Artikelnr.': r['part'], 'Code': r['part'],
                'Description': r['desc'], 'Item Description': r['desc'], 'Material Description': r['desc'],
                'Bezeichnung': r['desc'], 'Name': r['desc'],
                'Qty': q, 'Order Qty': q, 'Menge': q, 'Qty Req.': q, 'UOM': r['unit'], 'Unit': r['unit'], 'ME': r['unit'],
                'Quantity & UM': f'{q} {r["unit"]}',
                'Required Date': r['req_txt'], 'Delivery': r['req_txt'], 'Need-by': r['req_txt'], 'Wunschtermin': r['req_txt'],
                'Comments': r['note'], 'Remarks': r['note'], 'Bemerkung': r['note']}
        out.append([vals[c] if vals[c] is not None else '' for c in cols])
    return out


def meta_rows(doc, rs):
    c, n, d = doc['customer']['name'], doc['rfq_no'], doc['date_txt']
    style = rs.integers(0, 3)
    if style == 0:
        return [['Request for quotation'], ['Customer:', c], ['RFQ No:', n], ['Date:', d], []]
    if style == 1:
        return [[c], [f'RFQ {n} / {d}'], []]
    return [['Anfrage / RFQ'], ['Firma', c], ['Anfrage-Nr.', n], ['Datum', d]]


def render_table_file(doc, path, kind, hdr, rs):
    meta = meta_rows(doc, rs)
    body = [hdr['cols']] + table_rows(doc, hdr)
    if kind == 'xlsx':
        from openpyxl import Workbook
        wb = Workbook()
        wb.properties.created = datetime(2026, 1, 1)
        wb.properties.modified = datetime(2026, 1, 1)
        ws = wb.active
        ws.title = 'RFQ'
        for r in meta + body:
            ws.append(r)
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = 22
        wb.save(path)
    else:
        delim = [',', ';'][int(rs.integers(0, 2))]
        with open(path, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f, delimiter=delim)
            for r in meta + body:
                w.writerow(r)


# ---------------------------------------------------------------- e-mail
def render_eml(doc, path, style):
    from email.message import EmailMessage
    cust = doc['customer']
    rows = doc['rows']
    dom = cust['name'].split()[0].lower() + '.example'
    first = {'Harbor': 'Tom Reeve', 'Tessin': 'Anke Brandt', 'Ridgeline': 'Dana Whitfield', 'Copperfield': 'Sam Pryce',
             'Linden': 'Jonas Keller', 'Marlow': 'Ellen Marsh'}[cust['name'].split()[0]]

    def item(r):
        p = f'{r["part"]} ' if r['part'] else ''
        d = f'({r["desc"]})' if r['part'] and style == 'prose' else r['desc']
        s = f'{qty_txt(r)} {p}{d}'.strip()
        if r['req_txt']:
            s += f', needed by {r["req_txt"]}'
        if r['note']:
            s += f' - {r["note"]}'
        return s
    sig = f'\nKind regards\n{first}\nPurchasing, {cust["name"]}\n{cust["addr"]}\n'
    if style == 'bullets':
        body = ('Dear Northwind Sales team,\n\nplease send us your quotation (price and lead time) for the following items'
                f'{", our ref " + doc["rfq_no"] if doc["rfq_in_body"] else ""}:\n\n'
                + '\n'.join(f'{r["no"]}) {item(r)}' for r in rows) + '\n' + sig)
    elif style == 'prose':
        parts = [item(r) for r in rows]
        body = ('Hi,\n\ncould you quote us ' + '; '.join(parts[:-1]) + ('; and ' if len(parts) > 1 else '') + parts[-1]
                + '.\nWe need prices for all of it, thanks.\n' + sig)
    elif style == 'pipes':
        body = ('Hello,\n\nplease quote:\n\nLine | Part no. | Description | Qty\n'
                + '\n'.join(f'{r["no"]} | {r["part"] or "-"} | {r["desc"]} | {qty_txt(r)}'
                            + (f' | by {r["req_txt"]}' if r['req_txt'] else '') + (f' | {r["note"]}' if r['note'] else '') for r in rows)
                + '\n' + sig)
    else:  # forwarded
        body = ('FYI - please handle, customer asked for prices.\n\n---------- Forwarded message ---------\n'
                f'From: {first} <purchasing@{dom}>\nSubject: enquiry\n\n'
                + '\n'.join(f'> {r["no"]}. {item(r)}' for r in rows) + '\n>\n' + '\n'.join('> ' + s for s in sig.strip().split('\n'))
                + '\n\nThanks,\nSales assistant\n')
    m = EmailMessage()
    m['From'] = f'{first} <purchasing@{dom}>'
    m['To'] = 'sales@northwind-industrial.example'
    subj = f'RFQ {doc["rfq_no"]}' if not doc['rfq_in_body'] or style == 'forward' else 'Request for quotation'
    m['Subject'] = subj + ' - ' + ('bearings and fasteners' if len(rows) % 2 else 'valves, fittings, spares')
    from email.utils import format_datetime
    from datetime import timezone
    y, mo, d = (int(x) for x in doc['date'].split('-'))
    m['Date'] = format_datetime(datetime(y, mo, d, 9, 30, tzinfo=timezone.utc))
    m['Message-ID'] = f'<{doc["id"]}@{dom}>'
    m.set_content(body)
    with open(path, 'wb') as f:
        f.write(bytes(m))
