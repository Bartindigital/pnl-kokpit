LINES = [  # (tekst, strona) - rekord uznania EUR, obciążenia PLN i FX
    ("03-06-2026", 1), ("ACME GMBH", 1), ("FV 12/2026", 1), ("uznanie", 1),
    ("1 000,00 EUR", 1), ("5 000,00 EUR", 1), ("PL12 3456 ... 2222", 1),
    ("04-06-2026", 1), ("ORLEN STACJA 123", 1), ("Paliwo 95", 1), ("obciążenie", 1),
    ("-200,00 PLN", 1), ("800,00 PLN", 1), ("PL98 7654 ... 1111", 1),
    ("05-06-2026", 2), ("WYMIANA WALUT", 2),
    ("kurs transakcji 4,2500 FX 12345", 2), ("uznanie", 2),
    ("425,00 PLN", 2), ("1 225,00 PLN", 2), ("PL98 7654 ... 1111", 2),
]


def test_parse_lines(testowo):
    import ing
    txs = ing.parse_lines(LINES, {"1111": "PLN", "2222": "EUR"})
    assert len(txs) == 3
    a, b, c = txs
    assert a["date"] == "2026-06-03" and a["direction"] == "credit"
    assert a["amount"] == 1000.0 and a["currency"] == "EUR" and a["subaccount"] == "EUR"
    assert a["balance_after"] == 5000.0
    assert a["counterparty"] == "ACME GMBH" and a["title"] == "FV 12/2026"
    assert b["amount"] == -200.0 and b["subaccount"] == "PLN" and b["direction"] == "debit"
    assert b["page"] == 1
    assert c["is_fx"] is True and c["fx_rate"] == 4.25 and c["amount"] == 425.0


def test_parse_lines_vat_split_fallback(testowo):
    """Rachunek o nieznanej końcówce w PLN -> PLN-VAT (rachunek VAT)."""
    import ing
    lines = [("05-06-2026", 1), ("TESTOWO SP Z O O", 1), ("przelew rVAT", 1),
             ("uznanie", 1), ("100,00 PLN", 1), ("100,00 PLN", 1),
             ("PL11 2222 ... 9999", 1)]
    txs = ing.parse_lines(lines, {"1111": "PLN"})
    assert txs[0]["subaccount"] == "PLN-VAT"
