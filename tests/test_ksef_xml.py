from pathlib import Path

FIX = Path(__file__).parent / "fixtures" / "fa3_example.xml"


def test_parse_cost_invoice(testowo):
    import config_loader, parse_ksef_xml
    cfg = config_loader.load()
    inv = parse_ksef_xml.parse_file(FIX, cfg)
    assert inv["kind"] == "cost"                 # NIP sprzedawcy != NIP firmy
    assert inv["number"] == "FV K1/06/2026"
    assert inv["issue_date"] == "2026-06-05"
    assert inv["seller_name"] == "Saasownia Sp. z o.o."
    assert inv["seller_nip"] == "9999999999"
    assert inv["net"] == 1000.0 and inv["vat"] == 230.0 and inv["gross"] == 1230.0
    assert inv["vat_rate"] == "23%"
    assert inv["currency"] == "PLN"
    assert inv["is_correction"] is False


def test_parse_revenue_invoice(testowo):
    """NIP sprzedawcy == NIP firmy z configu -> przychód."""
    import config_loader, parse_ksef_xml
    cfg = config_loader.load()
    xml = FIX.read_text().replace("<NIP>9999999999</NIP>", "<NIP>0000000000</NIP>", 1)
    p = testowo / "rev.xml"
    p.write_text(xml)
    inv = parse_ksef_xml.parse_file(p, cfg)
    assert inv["kind"] == "revenue"


def test_vat_np_zero_vat(testowo):
    """Faktura bez VAT (P_13_6 sprzedaż zagraniczna) -> vat_rate 'np'."""
    import config_loader, parse_ksef_xml
    cfg = config_loader.load()
    xml = (FIX.read_text()
           .replace("<P_13_1>1000.00</P_13_1>", "<P_13_6_2>2050.00</P_13_6_2>")
           .replace("<P_14_1>230.00</P_14_1>", "")
           .replace("<P_15>1230.00</P_15>", "<P_15>2050.00</P_15>"))
    p = testowo / "np.xml"
    p.write_text(xml)
    inv = parse_ksef_xml.parse_file(p, cfg)
    assert inv["net"] == 2050.0 and inv["vat"] == 0.0 and inv["gross"] == 2050.0
    assert inv["vat_rate"] == "np"
