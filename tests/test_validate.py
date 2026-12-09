from rfqx.validate import table_row_count, validate

SRC = 'RFQ 12\n1 6205-2RS Bearing 50 pcs\n2 DIN933-M8x30-A2 Bolt 5 box of 100\n3 Elbow 12 pcs\n' + 'x' * 40


def doc(lines):
    return {'customer': 'A', 'rfq_no': '1', 'date': '2026-11-02', 'lines': lines}


def L(part='6205-2RS', desc='Bearing', qty=50, unit='pcs', no=1):
    return {'line_no': no, 'customer_part_no': part, 'description': desc, 'qty': qty, 'unit': unit}


def test_clean_line_has_no_flags():
    f, a = validate(doc([L()]), SRC)
    assert f == [[]] and a == []


def test_invalid_quantity_and_unit():
    f, _ = validate(doc([L(qty=0), L(qty=None), L(unit='bottles'), L(unit=None)]), SRC)
    assert 'qty_invalid' in f[0] and 'qty_invalid' in f[1] and 'unit_unknown' in f[2] and 'unit_unknown' in f[3]


def test_number_must_exist_in_text_layer():
    f, _ = validate(doc([L(qty=500)]), SRC)
    assert 'qty_not_in_source' in f[0]
    f, _ = validate(doc([L(part='6205-2R5')]), SRC)
    assert 'part_not_in_source' in f[0]


def test_no_text_layer_skips_source_checks():
    f, _ = validate(doc([L(qty=500)]), None)
    assert f == [[]]


def test_empty_line():
    f, _ = validate(doc([L(part='', desc='')]), SRC)
    assert 'empty_line' in f[0]


def test_row_count_check():
    assert table_row_count(SRC) == 3
    _, a = validate(doc([L(no=1), L(no=2)]), SRC, use_row_check=True)
    assert any(x.startswith('row_count_mismatch') for x in a)
    _, a = validate(doc([L(no=1), L(no=2), L(no=3)]), SRC, use_row_check=True)
    assert not any(x.startswith('row_count') for x in a)
