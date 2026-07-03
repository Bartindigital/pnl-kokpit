def test_serialize_order_and_missing(testowo):
    import push_rows, config_loader
    cfg = config_loader.load()
    rows = [{"Data": "2026-06-08", "Kategoria": "Paliwo", "Netto": 500.0,
             "Brak FV?": True, "Charakter": "Firmowy"}]
    out = push_rows.serialize(rows, cfg.koszty_headers)
    assert out[0][cfg.koszty_headers.index("Data")] == "2026-06-08"
    assert out[0][cfg.koszty_headers.index("Kategoria")] == "Paliwo"
    assert out[0][cfg.koszty_headers.index("Brak FV?")] is True
    # brakujące klucze -> pusty string
    assert out[0][cfg.koszty_headers.index("Dostawca")] == ""


def test_braki_grid_sections(testowo):
    import push_rows, config_loader
    cfg = config_loader.load()
    salda = [{"month": "2026-06", "subaccount": "PLN", "opening": 10000.0, "inflow": 19925.0,
              "outflow": -5695.0, "fx_net": 425.0, "closing_model": 24230.0,
              "closing_statement": 24230.0, "diff": 0.0}]
    braki = {"koszt_brak_fv_per_month": {"2026-06": ["2026-06-12 ORLEN 615 PLN -> Paliwo"]},
             "przychod_bez_fv": ["2026-06-25 EXPORT +1000 EUR"],
             "faktury_nieoplacone": ["FV K2 Księgowość 615 PLN"],
             "koszt_bez_fv_nie_wymaga": [],
             "pozyczki_wlasciciela": ["2026-06-15 PLANET CASH 500 PLN"],
             "zwroty": [], "finansowanie_wlasciciela": ["2026-06-05 +5000 PLN"],
             "payouty_bez_przypisania": [], "ostrzezenia": []}
    grid = push_rows.braki_grid(braki, salda, cfg)
    flat = "\n".join(" ".join(str(c) for c in row) for row in grid)
    assert "Subkonto" in flat and "PLN" in flat
    assert "KOSZTY bez faktury" in flat
    assert "Pożyczki właściciela" in flat
    assert "ORLEN" in flat
    assert "PLANET CASH" in flat
