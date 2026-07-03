import yaml


def _disable_all_modules(proj):
    p = proj / "config.yaml"
    d = yaml.safe_load(p.read_text())
    d["moduly"] = {"wynagrodzenie_wlasciciela": False, "charakter": False,
                   "pozyczka_bankomat": False, "stripe": False,
                   "klienci": False, "vat_poglad": False}
    d["marza_core"]["enabled"] = False
    d["waluty"] = ["PLN"]
    p.write_text(yaml.safe_dump(d, allow_unicode=True))


def test_dashboard_grid_full(testowo):
    import build_sheet as bs, config_loader
    cfg = config_loader.load()
    grid, fmt = bs.dashboard_grid(cfg)
    labels = [row[0] for row in grid]
    assert "PRZYCHODY netto" in labels
    assert "ZYSK PO wynagrodzeniu właściciela" in labels
    assert "WYNIK GOTÓWKOWY (netto)" in labels
    assert any(l.startswith("Marża core") for l in labels)
    # moduły włączone jako gołe true (charakter, vat_poglad) muszą dać wiersze
    assert "- Koszty prywatne/mieszane (netto)" in labels
    assert "VAT należny (pogląd)" in labels
    # k_oper odejmuje ORAZ wynagrodzenie ORAZ prywatne (dwa odjęcia)
    r_koper = labels.index("- Koszty operacyjne (netto)") + 1
    assert grid[r_koper - 1][1].count("-") == 2

    # formuła 'c' odwołuje się do DYNAMICZNYCH numerów wierszy (nie zaszytych)
    r_zp = labels.index("ZYSK PO wynagrodzeniu właściciela") + 1
    assert grid[r_zp - 1][1].startswith("=B")
    # kwartał Q1 (kolumna N, indeks 13) = SUM miesięcy
    r_pn = labels.index("PRZYCHODY netto") + 1
    assert grid[r_pn - 1][13] == f"=SUM(B{r_pn}:D{r_pn})"
    # nagłówek: Metryka + 12 miesięcy + Q1..Q4 + ROK
    assert grid[1][0] == "Metryka (PLN)"
    assert grid[1][1] == "2026-01" and grid[1][12] == "2026-12"
    assert grid[1][17] == "ROK 2026"


def test_marza_core_no_double_count(testowo):
    """Bug B: mc_wyl przy włączonym module charakter wyklucza kategorie tylko dla wierszy
    NIE-prywatnych (Charakter<>Prywatny), żeby nie odjąć kosztu dwa razy."""
    import build_sheet as bs, config_loader
    cfg = config_loader.load()
    grid, fmt = bs.dashboard_grid(cfg)
    labels = [row[0] for row in grid]
    r = next(i for i, l in enumerate(labels) if l.startswith("- Koszty wyłączone z marży"))
    formula = grid[r][1]
    assert '<>Prywatny' in formula and '<>Mieszany' in formula


def test_dashboard_grid_minimal(testowo):
    import build_sheet as bs, config_loader
    _disable_all_modules(testowo)
    cfg = config_loader.load()
    grid, fmt = bs.dashboard_grid(cfg)
    labels = [row[0] for row in grid]
    assert "ZYSK PO wynagrodzeniu właściciela" not in labels
    assert not any(l.startswith("Marża core") for l in labels)
    assert "VAT należny (pogląd)" not in labels
    assert "- Koszty prywatne/mieszane (netto)" not in labels
    # zysk operacyjny bez dopisku o wynagrodzeniu
    assert "ZYSK OPERACYJNY" in labels
    # rdzeń zostaje
    assert "PRZYCHODY netto" in labels and "WYNIK GOTÓWKOWY (netto)" in labels


def test_tabs_for(testowo):
    import build_sheet as bs, config_loader
    cfg = config_loader.load()
    assert "Klienci" in bs.tabs_for(cfg)
    _disable_all_modules(testowo)
    cfg2 = config_loader.load()
    assert "Klienci" not in bs.tabs_for(cfg2)
    assert bs.tabs_for(cfg2)[0] == "Dashboard"
    assert bs.tabs_for(cfg2)[-1] == "Listy"


def test_dropdown_specs_charakter(testowo):
    import build_sheet as bs, config_loader
    cfg = config_loader.load()
    specs = bs.dropdown_specs(cfg)
    assert any(s["header"] == "Charakter" for s in specs)
    _disable_all_modules(testowo)
    cfg2 = config_loader.load()
    specs2 = bs.dropdown_specs(cfg2)
    assert not any(s["header"] == "Charakter" for s in specs2)


def test_listy_grid(testowo):
    import build_sheet as bs, config_loader
    cfg = config_loader.load()
    grid = bs.listy_grid(cfg)
    assert grid[0][0] == "Statusy"
    # kolumna Kategorie zawiera kategorie z configu
    kat_col = grid[0].index("Kategorie")
    col_vals = [row[kat_col] for row in grid[1:]]
    assert "Paliwo" in col_vals
