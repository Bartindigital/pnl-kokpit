import yaml


def test_reconcile_full(testowo, monkeypatch):
    import fx_nbp
    monkeypatch.setattr(fx_nbp, "mid", lambda c, d, fetch=None: 4.0 if c == "EUR" else 1.0)
    import reconcile
    rows_p, rows_k, salda, braki = reconcile.main()

    # PRZYCHODY: FV ACME (opłacona), FV zagraniczna (payout Stripe), wpływ EUR bez FV
    assert len(rows_p) == 3
    acme = next(r for r in rows_p if r["Klient"] == "ACME Software")
    assert acme["Status"] == "Opłacona" and acme["Netto PLN"] == 10000.0
    zagr = next(r for r in rows_p if "FZ-LLC" in r["Klient"])
    assert zagr["Status"] == "Opłacona" and zagr["Kanał płatności"] == "Stripe"
    eur = next(r for r in rows_p if r["Waluta"] == "EUR")
    assert eur["Brak FV?"] is True and eur["Brutto PLN"] == 4000.0

    # KOSZTY: FV SaaS (opłacona), FV księgowość (czeka), paliwo, rachunek bez VAT,
    # wynagrodzenie, opłata bankowa, zwrot (ujemny), prowizja Stripe
    assert len(rows_k) == 8
    wyn = next(r for r in rows_k if r["Kategoria"] == "Wynagrodzenie właściciela")
    assert wyn["Netto PLN"] == 3000.0 and wyn["Status"] == "Opłacona"
    fee = next(r for r in rows_k if r["Kategoria"] == "Prowizje płatnicze")
    assert fee["Netto PLN"] == 50.0
    zwrot = next(r for r in rows_k if r["Brutto PLN"] < 0)
    assert zwrot["Brutto PLN"] == -100.0
    kow = next(r for r in rows_k if "KOWALSKA" in r["Dostawca"].upper())
    assert kow["VAT"] == 0 and kow["Netto"] == 200.0
    paliwo = next(r for r in rows_k if r["Kategoria"] == "Paliwo")
    assert paliwo["Netto"] == 500.0 and paliwo["Brak FV?"] is True
    ksieg = next(r for r in rows_k if r["Kategoria"] == "Księgowość")
    assert ksieg["Status"] == "Czeka"

    # SALDA spinają się co do grosza
    assert all(abs(s["diff"]) < 0.005 for s in salda)

    # BRAKI
    assert len(braki["pozyczki_wlasciciela"]) == 1
    assert len(braki["finansowanie_wlasciciela"]) == 1
    assert any("K2" in x for x in braki["faktury_nieoplacone"])


def test_charakter_column_present_when_enabled(testowo, monkeypatch):
    import fx_nbp
    monkeypatch.setattr(fx_nbp, "mid", lambda c, d, fetch=None: 4.0 if c == "EUR" else 1.0)
    import reconcile
    rows_p, rows_k, salda, braki = reconcile.main()
    assert all("Charakter" in r for r in rows_k)


def test_charakter_column_absent_when_disabled(testowo, monkeypatch):
    p = testowo / "config.yaml"
    d = yaml.safe_load(p.read_text())
    d["moduly"]["charakter"] = False
    p.write_text(yaml.safe_dump(d, allow_unicode=True))
    import fx_nbp
    monkeypatch.setattr(fx_nbp, "mid", lambda c, d, fetch=None: 4.0 if c == "EUR" else 1.0)
    import reconcile
    rows_p, rows_k, salda, braki = reconcile.main()
    assert all("Charakter" not in r for r in rows_k)
