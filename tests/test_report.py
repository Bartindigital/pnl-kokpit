def test_report_totals(testowo, monkeypatch):
    import fx_nbp
    monkeypatch.setattr(fx_nbp, "mid", lambda c, d, fetch=None: 4.0 if c == "EUR" else 1.0)
    import reconcile
    reconcile.main()   # zapisuje data/rows_*.json + salda + braki
    import config_loader, report
    cfg = config_loader.load()
    text, months, tot = report.build_report(cfg)
    assert months == ["2026-06"]
    # przychody netto: ACME 10000 + zagr 2050 + EUR wpływ (813.01*4=3252.04)
    assert abs(tot["pn"] - (10000 + 2050 + 3252.04)) < 0.1
    # raport ma kluczowe sekcje
    assert "Rachunek wyników" in text
    assert "Marża core" in text
    assert "Wynagrodzenie" in text
