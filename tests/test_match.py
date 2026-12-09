import random

import pytest

from rfqx.catalog import build_catalog, build_xrefs


@pytest.fixture(scope='module')
def matcher():
    from rfqx.match import Matcher
    cat = build_catalog()
    return Matcher(cat, build_xrefs(cat, random.Random(7)), llm=None), cat


def mpn(cat, sku):
    return next(c['mpn'] for c in cat if c['sku'] == sku)


def test_exact_and_format_variants(matcher):
    m, cat = matcher
    for p in ['6205-2RS', '6205 2RS1', '62052RS']:
        r = m.match('X', p, 'bearing', use_llm=False)
        assert mpn(cat, r['sku']) == '6205-2RS' and r['confidence'] >= 0.9


def test_m8x30_not_confused_with_m8x35(matcher):
    m, cat = matcher
    r = m.match('X', '', 'M8x30 A2 hex bolt', use_llm=False)
    assert mpn(cat, r['sku']) == 'DIN933-M8x30-A2' and r['confidence'] >= 0.85
    r = m.match('X', '', 'M8x35 A2 hex bolt', use_llm=False)
    assert mpn(cat, r['sku']) == 'DIN933-M8x35-A2'


def test_open_specification_goes_to_review(matcher):
    m, cat = matcher
    r = m.match('X', '', 'Hex bolt M8x30 stainless', use_llm=False)  # A2 or A4?
    assert r['confidence'] < 0.85
    r = m.match('X', '', 'Ball valve 1/2" brass', use_llm=False)  # PN16 or PN25?
    assert r['confidence'] < 0.85


def test_typo_in_part_number_confirmed_by_description(matcher):
    m, cat = matcher
    r = m.match('X', 'DIN933-M8x3-A2', 'hex bolt M8x30 A2', use_llm=False)
    assert mpn(cat, r['sku']) == 'DIN933-M8x30-A2'


def test_item_not_in_catalog_is_not_matched(matcher):
    m, cat = matcher
    for d in ['Hex bolt M20x80 8.8 zinc plated', 'Gear oil ISO VG 220, 20 l drum', 'Ball valve 2-1/2" BSP brass PN16']:
        r = m.match('X', '', d, use_llm=False)
        assert r['sku'] is None, d
