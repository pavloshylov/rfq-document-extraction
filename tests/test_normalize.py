from rfqx.normalize import (attr_compare, norm_part, parse_attrs, parse_date, split_multi_part, split_qty_unit,
                            unit_to_base)


def test_bearing_variants_normalise_to_one_key():
    assert len({norm_part(x) for x in ['6205-2RS', '6205 2RS1', '62052RS', '6205-2rs', '6205 2RSH']}) == 1
    assert norm_part('6205-ZZ') == norm_part('6205 2Z') == norm_part('6205ZZ')
    assert norm_part('6205') != norm_part('6205-2RS')


def test_fastener_separators_and_case():
    assert norm_part('DIN933-M8x30-A2') == norm_part('din 933 m8X30 a2') == norm_part('DIN933/M8x30/A2')
    assert norm_part('') == '' and norm_part(None) == ''


def test_units_and_pack_conversion():
    assert unit_to_base(5, 'box of 100') == (500.0, 'pcs')
    assert unit_to_base(2, 'dozen') == (24.0, 'pcs')
    assert unit_to_base(30, 'ft') == (9.144, 'm')
    assert unit_to_base(10, 'Stk') == (10.0, 'pcs')
    assert unit_to_base(3, 'bottles') is None and unit_to_base(3, '') is None


def test_split_helpers():
    assert split_qty_unit('5 box of 100') == (5.0, 'box of 100')
    assert split_qty_unit('12') == (12.0, None)
    assert split_multi_part('6205-2RS / 6206-2RS') == ['6205-2RS', '6206-2RS']
    assert split_multi_part('M8 / M10') == ['M8 / M10']  # too short to be two part numbers


def test_dates():
    assert parse_date('14.11.2026') == '2026-11-14'
    assert parse_date('3 Nov 2026') == '2026-11-03'
    assert parse_date('2026-11-02') == '2026-11-02'
    assert parse_date('soon') is None


def test_attribute_parser_inch_dn_metric():
    a = parse_attrs('Ball valve 1-1/2" brass PN16')
    assert a['type'] == 'ball valve' and a['size_in'] == 1.5 and a['pn'] == 16 and 'BRASS' in a['materials']
    assert parse_attrs('DN25 SS316 tee')['size_in'] == 1.0
    b = parse_attrs('Hex bolt M8 x 30 A2')
    assert (b['size'], b['length']) == ('M8', 30) and b['type'] == 'hex bolt'
    assert parse_attrs('25x52x15 rubber sealed ball bearing')['seal'] == '2RS'


def test_m8x30_is_not_m8x35():
    cand35 = {'type': 'hex bolt', 'size': 'M8', 'length': 35, 'material': 'A2', 'std': '933'}
    cand30 = dict(cand35, length=30)
    p = parse_attrs('M8x30 A2 hex bolt')
    assert 'length' in attr_compare(p, cand35)[1]
    assert attr_compare(p, cand30)[1] == []


def test_generic_stainless_fits_a2_and_a4_but_explicit_a2_does_not_fit_a4():
    p = parse_attrs('Hex bolt M8x30 stainless')
    assert attr_compare(p, {'type': 'hex bolt', 'size': 'M8', 'length': 30, 'material': 'A2'})[1] == []
    assert attr_compare(p, {'type': 'hex bolt', 'size': 'M8', 'length': 30, 'material': 'A4'})[1] == []
    q = parse_attrs('Hex bolt M8x30 A2')
    assert 'material' in attr_compare(q, {'type': 'hex bolt', 'size': 'M8', 'length': 30, 'material': 'A4'})[1]
