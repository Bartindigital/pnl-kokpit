"""Buduje strukturę arkusza P&L z config.yaml: zakładki, dropdowny, formuły, format.

Dashboard sterowany configiem: rdzeń zawsze (przychody, koszty, zysk operacyjny,
wynik gotówkowy, marża %); bloki warunkowe wg modułów (wynagrodzenie właściciela,
koszty prywatne, VAT pogląd, marża core). Numery wierszy nadawane dynamicznie -
formuły odwołują się do wyliczonych wierszy, nie zaszytych na sztywno.

Idempotentny: nie kasuje danych w Przychody/Koszty (tylko nagłówki + walidacje);
zakładki przeliczeniowe (Dashboard, Klienci, Koszty wg kategorii) przebudowywane.
"""
import config_loader

HDR_ROW = 2
DATA_START = 3
MONTH_COLS = [chr(66 + i) for i in range(12)]   # B..M
QUARTER_COLS = ["N", "O", "P", "Q", "R"]         # Q1..Q4 + ROK
QSUM = {"N": "B{r}:D{r}", "O": "E{r}:G{r}", "P": "H{r}:J{r}", "Q": "K{r}:M{r}", "R": "B{r}:M{r}"}


def _letter(i0):
    return chr(65 + i0)


def pcol(cfg, name):
    return _letter(cfg.przychody_headers.index(name))


def kcol(cfg, name):
    return _letter(cfg.koszty_headers.index(name))


def _mcell(col):
    return f"{col}${HDR_ROW}"


def _sif(sheet, valcol, crit):
    s = f"SUMIFS({sheet}!${valcol}:${valcol}"
    for c, v in crit:
        s += f",{sheet}!${c}:${c},{v}"
    return s + ")"


# ---------- Dashboard ----------
def dashboard_spec(cfg):
    """Lista wierszy dashboardu (None = pusty). Każdy: key, label, kind, fn.
    kind 'f': fn(col, R) -> formuła (bez '='); miesiące B..M, kwartały = SUM.
    kind 'pct': fn = (num_key, den_key)."""
    mod_wyn = cfg.mod("wynagrodzenie_wlasciciela") is not None
    mod_char = cfg.mod("charakter") is not None
    mod_vat = cfg.mod("vat_poglad") is not None
    mc = cfg.marza_core

    pN = pcol(cfg, "Netto PLN"); pB = pcol(cfg, "Brutto PLN")
    pM = pcol(cfg, "Miesiąc"); pS = pcol(cfg, "Status")
    kN = kcol(cfg, "Netto PLN"); kB = kcol(cfg, "Brutto PLN")
    kM = kcol(cfg, "Miesiąc"); kK = kcol(cfg, "Kategoria")
    kS = kcol(cfg, "Status"); kVAT = kcol(cfg, "VAT do odliczenia")
    kChar = kcol(cfg, "Charakter") if "Charakter" in cfg.koszty_headers else None

    rows = []

    def add(key, label, kind, fn):
        rows.append({"key": key, "label": label, "kind": kind, "fn": fn})

    def blank():
        rows.append(None)

    add("p_netto", "PRZYCHODY netto", "f",
        lambda c, R: _sif("Przychody", pN, [(pM, _mcell(c))]))
    add("p_brutto", "PRZYCHODY brutto", "f",
        lambda c, R: _sif("Przychody", pB, [(pM, _mcell(c))]))
    add("p_zapl", "- Zapłacone (netto)", "f",
        lambda c, R: _sif("Przychody", pN, [(pM, _mcell(c)), (pS, '"Opłacona"')]))
    add("p_czeka", "- Czeka (netto)", "f",
        lambda c, R: _sif("Przychody", pN, [(pM, _mcell(c)), (pS, '"Czeka"')]))
    add("p_przet", "- Przeterminowane (netto)", "f",
        lambda c, R: _sif("Przychody", pN, [(pM, _mcell(c)), (pS, '"Przeterminowana"')]))
    add("p_liczba", "Liczba FV", "f",
        lambda c, R: f"COUNTIFS(Przychody!${pM}:${pM},{_mcell(c)})")
    blank()
    add("k_netto", "KOSZTY netto", "f",
        lambda c, R: _sif("Koszty", kN, [(kM, _mcell(c))]))
    add("k_brutto", "KOSZTY brutto", "f",
        lambda c, R: _sif("Koszty", kB, [(kM, _mcell(c))]))
    if mod_wyn:
        add("k_wyn", "- Wynagrodzenie właściciela (netto)", "f",
            lambda c, R: _sif("Koszty", kN, [(kM, _mcell(c)),
                                             (kK, '"Wynagrodzenie właściciela"')]))
    if mod_char and kChar:
        add("k_pryw", "- Koszty prywatne/mieszane (netto)", "f",
            lambda c, R: (_sif("Koszty", kN, [(kM, _mcell(c)), (kChar, '"Prywatny"')]) + "+"
                          + _sif("Koszty", kN, [(kM, _mcell(c)), (kChar, '"Mieszany"')])))

    def k_oper(c, R):
        s = f"{c}{R['k_netto']}"
        if "k_wyn" in R:
            s += f"-{c}{R['k_wyn']}"
        if "k_pryw" in R:
            s += f"-{c}{R['k_pryw']}"
        return s
    add("k_oper", "- Koszty operacyjne (netto)", "f", k_oper)
    blank()

    zysk_label = ("ZYSK OPERACYJNY (przed wynagrodzeniem właściciela)"
                  if mod_wyn else "ZYSK OPERACYJNY")
    add("zysk_pre", zysk_label, "f",
        lambda c, R: f"{c}{R['p_netto']}-{c}{R['k_oper']}")
    if mod_wyn:
        add("zysk_post", "ZYSK PO wynagrodzeniu właściciela", "f",
            lambda c, R: f"{c}{R['zysk_pre']}-{c}{R['k_wyn']}")
    add("marza_pct", "Marża operacyjna %", "pct", ("zysk_pre", "p_netto"))
    blank()
    add("cash_p", "Przychody opłacone (netto)", "f",
        lambda c, R: f"{c}{R['p_zapl']}")
    add("cash_k", "Koszty opłacone (netto)", "f",
        lambda c, R: _sif("Koszty", kN, [(kM, _mcell(c)), (kS, '"Opłacona"')]))
    add("cash", "WYNIK GOTÓWKOWY (netto)", "f",
        lambda c, R: f"{c}{R['cash_p']}-{c}{R['cash_k']}")
    if mod_vat:
        blank()
        add("vat_nal", "VAT należny (pogląd)", "f",
            lambda c, R: f"{c}{R['p_brutto']}-{c}{R['p_netto']}")
        add("vat_nali", "VAT naliczony (pogląd)", "f",
            lambda c, R: (_sif("Koszty", kB, [(kM, _mcell(c)), (kVAT, "TRUE")]) + "-"
                          + _sif("Koszty", kN, [(kM, _mcell(c)), (kVAT, "TRUE")])))
        add("vat_saldo", "Saldo VAT (pogląd)", "f",
            lambda c, R: f"{c}{R['vat_nal']}-{c}{R['vat_nali']}")
    if mc:
        nazwa = mc.get("nazwa", "Marża core")
        wyklucz = mc.get("wyklucz_kategorie", [])
        blank()

        def mc_wyl(c, R):
            # Wyklucz każdy koszt najwyżej RAZ: część prywatna/mieszana jest już w k_pryw,
            # więc per-kategoria sumujemy tylko wiersze NIE-prywatne (inaczej podwójne odejmowanie).
            parts = []
            if "k_pryw" in R:
                parts.append(f"{c}{R['k_pryw']}")
            for cat in wyklucz:
                crit = [(kM, _mcell(c)), (kK, '"' + cat + '"')]
                if mod_char and kChar:
                    crit += [(kChar, '"<>Prywatny"'), (kChar, '"<>Mieszany"')]
                parts.append(_sif("Koszty", kN, crit))
            return "+".join(parts) if parts else "0"
        etykieta_wyl = "+".join(wyklucz) + ("+prywatne" if "Charakter" in cfg.koszty_headers else "")
        add("mc_wyl", f"- Koszty wyłączone z marży ({etykieta_wyl})", "f", mc_wyl)
        add("mc", f"{nazwa} (przychód - koszty core)", "f",
            lambda c, R: f"{c}{R['p_netto']}-({c}{R['k_netto']}-{c}{R['mc_wyl']})")
        add("mc_pct", f"{nazwa} %", "pct", ("mc", "p_netto"))
    return rows


def dashboard_grid(cfg):
    """Zwraca (grid 2D A..R, fmt dict). Numery wierszy nadawane dynamicznie."""
    spec = dashboard_spec(cfg)
    R = {}
    rownum = DATA_START
    for e in spec:
        if e is not None:
            e["row"] = rownum
            R[e["key"]] = rownum
        rownum += 1
    last_row = rownum - 1

    ncols = 18  # A..R
    grid = [["" for _ in range(ncols)] for _ in range(last_row)]
    grid[0][0] = (f"{cfg.firma['nazwa']} - P&L kokpit kasowy (PLN). "
                  f"Liczone z zakładek Przychody i Koszty.")
    hdr = ["Metryka (PLN)"] + cfg.months + ["Q1", "Q2", "Q3", "Q4", f"ROK {cfg.rok}"]
    for j, v in enumerate(hdr):
        grid[1][j] = v

    money_rows, pct_rows, bold_rows = [], [], []
    for e in spec:
        if e is None:
            continue
        r = e["row"]
        grid[r - 1][0] = e["label"]
        if e["kind"] == "pct":
            num, den = e["fn"]
            pct_rows.append(r)
            for ci, c in enumerate(MONTH_COLS + QUARTER_COLS):
                grid[r - 1][1 + ci] = f'=IF({c}{R[den]}=0,"",{c}{R[num]}/{c}{R[den]})'
            continue
        money_rows.append(r)
        for ci, c in enumerate(MONTH_COLS):
            grid[r - 1][1 + ci] = "=" + e["fn"](c, R)
        for qi, qc in enumerate(QUARTER_COLS):
            grid[r - 1][13 + qi] = f"=SUM({QSUM[qc].format(r=r)})"
        if e["key"] in ("zysk_pre", "zysk_post", "cash", "mc"):
            bold_rows.append(r)

    fmt = {"money_rows": money_rows, "pct_rows": pct_rows, "bold_rows": bold_rows,
           "last_row": last_row}
    return grid, fmt


# ---------- Listy ----------
def listy_grid(cfg):
    cols = [("Statusy", cfg.statusy), ("Kategorie", cfg.kategorie),
            ("Charakter", cfg.charakter_values), ("Subkonta", cfg.subkonta),
            ("Waluty", cfg.waluty), ("Stawki VAT", cfg.stawki_vat)]
    width = max(len(v) for _, v in cols)
    grid = [[c[0] for c in cols]]
    for i in range(width):
        grid.append([(c[1][i] if i < len(c[1]) else "") for c in cols])
    return grid


def listy_col_letter(cfg, name):
    order = ["Statusy", "Kategorie", "Charakter", "Subkonta", "Waluty", "Stawki VAT"]
    return _letter(order.index(name))


# ---------- Klienci ----------
def klienci_formulas(cfg):
    cKl = pcol(cfg, "Klient"); cN = pcol(cfg, "Netto PLN")
    cB = pcol(cfg, "Brutto PLN"); cSt = pcol(cfg, "Status")
    header = ["Klient", "Liczba FV", "Przychód netto PLN", "Przychód brutto PLN",
              "Zapłacone (netto)", "Zaległe (netto)"]
    formulas = [
        f'=IFERROR(SORT(UNIQUE(FILTER(Przychody!{cKl}2:{cKl},Przychody!{cKl}2:{cKl}<>""))),"")',
        f'=ARRAYFORMULA(IF(A2:A="","",COUNTIF(Przychody!{cKl}:{cKl},A2:A)))',
        f'=ARRAYFORMULA(IF(A2:A="","",SUMIF(Przychody!{cKl}:{cKl},A2:A,Przychody!{cN}:{cN})))',
        f'=ARRAYFORMULA(IF(A2:A="","",SUMIF(Przychody!{cKl}:{cKl},A2:A,Przychody!{cB}:{cB})))',
        f'=MAP(A2:A,LAMBDA(k,IF(k="","",SUMIFS(Przychody!{cN}:{cN},Przychody!{cKl}:{cKl},k,'
        f'Przychody!{cSt}:{cSt},"Opłacona"))))',
        '=ARRAYFORMULA(IF(A2:A="","",C2:C-E2:E))',
    ]
    return header, formulas


# ---------- Koszty wg kategorii ----------
def kategorie_grid(cfg):
    cKat = kcol(cfg, "Kategoria"); cN = kcol(cfg, "Netto PLN"); cMc = kcol(cfg, "Miesiąc")
    header = ["Kategoria \\ Miesiąc"] + cfg.months + ["ROK", "% udziału"]
    grid = [header]
    nrows = len(cfg.kategorie)
    sr = 2 + nrows          # wiersz SUMA
    for i, kat in enumerate(cfg.kategorie):
        r = 2 + i
        line = [kat]
        for mcol in MONTH_COLS:
            line.append(f"=SUMIFS(Koszty!${cN}:${cN},Koszty!${cKat}:${cKat},$A{r},"
                        f"Koszty!${cMc}:${cMc},{mcol}$1)")
        line.append(f"=SUM(B{r}:M{r})")
        line.append(f'=IF($N${sr}=0,"",N{r}/$N${sr})')
        grid.append(line)
    suma = ["SUMA"]
    for mcol in MONTH_COLS + ["N"]:
        suma.append(f"=SUM({mcol}2:{mcol}{sr - 1})")
    suma.append("")
    grid.append(suma)
    return grid


# ---------- tabs / dropdowns ----------
def tabs_for(cfg):
    tabs = ["Dashboard", "Przychody", "Koszty"]
    if cfg.mod("klienci") is not None:
        tabs.append("Klienci")
    tabs += ["Koszty wg kategorii", "Salda i rekoncyliacja", "Listy"]
    return tabs


def dropdown_specs(cfg):
    P, K = cfg.przychody_headers, cfg.koszty_headers
    specs = []
    for name in ["Status", "Subkonto", "Waluta", "VAT %"]:
        specs.append({"sheet": "Przychody", "header": name, "col": P.index(name)})
    specs.append({"sheet": "Przychody", "header": "Brak FV?", "col": P.index("Brak FV?"), "bool": True})
    for name in ["Status", "Kategoria", "Subkonto", "Waluta", "VAT %"]:
        specs.append({"sheet": "Koszty", "header": name, "col": K.index(name)})
    specs.append({"sheet": "Koszty", "header": "Brak FV?", "col": K.index("Brak FV?"), "bool": True})
    specs.append({"sheet": "Koszty", "header": "VAT do odliczenia",
                  "col": K.index("VAT do odliczenia"), "bool": True})
    if "Charakter" in K:
        specs.append({"sheet": "Koszty", "header": "Charakter", "col": K.index("Charakter")})
    return specs


# ---------- gspread (live) ----------
def client(cfg):
    import gspread
    return gspread.service_account(filename=cfg.gsa_json)


def open_sheet(cfg):
    return client(cfg).open_by_key(cfg.sheet_key)


def _listy_range_for(cfg, header):
    vals = {"Status": cfg.statusy, "Kategoria": cfg.kategorie, "Subkonto": cfg.subkonta,
            "Waluta": cfg.waluty, "VAT %": cfg.stawki_vat, "Charakter": cfg.charakter_values}
    listy_name = {"Status": "Statusy", "Kategoria": "Kategorie", "Subkonto": "Subkonta",
                  "Waluta": "Waluty", "VAT %": "Stawki VAT", "Charakter": "Charakter"}[header]
    col = listy_col_letter(cfg, listy_name)
    n = len(vals[header])
    return f"=Listy!{col}2:{col}{1 + n}"


def _dv_range(sheet_id, col0, formula, end=500):
    return {"setDataValidation": {
        "range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": end,
                  "startColumnIndex": col0, "endColumnIndex": col0 + 1},
        "rule": {"condition": {"type": "ONE_OF_RANGE",
                               "values": [{"userEnteredValue": formula}]},
                 "showCustomUi": True, "strict": False}}}


def _dv_bool(sheet_id, col0, end=500):
    return {"setDataValidation": {
        "range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": end,
                  "startColumnIndex": col0, "endColumnIndex": col0 + 1},
        "rule": {"condition": {"type": "BOOLEAN"}}}}


def ensure_tabs(sh, cfg):
    tabs = tabs_for(cfg)
    have = {w.title: w for w in sh.worksheets()}
    for t in tabs:
        if t not in have:
            sh.add_worksheet(title=t, rows=500, cols=30)
    have = {w.title: w for w in sh.worksheets()}
    for title, ws in list(have.items()):
        if title not in tabs:
            sh.del_worksheet(ws)
    t = {w.title: w for w in sh.worksheets()}
    sh.reorder_worksheets([t[x] for x in tabs])
    return t


def main():
    cfg = config_loader.load()
    if not cfg.sheet_key:
        raise SystemExit("Brak arkusz.sheet_key w config.yaml - najpierw setup Google (wizard)")
    sh = open_sheet(cfg)
    tabs = ensure_tabs(sh, cfg)

    tabs["Listy"].clear()
    tabs["Listy"].update(listy_grid(cfg), "A1")

    for name, headers in [("Przychody", cfg.przychody_headers), ("Koszty", cfg.koszty_headers)]:
        tabs[name].update([headers], "A1")
        tabs[name].freeze(rows=1)

    # dropdowny
    reqs = []
    for s in dropdown_specs(cfg):
        sid = tabs[s["sheet"]].id
        if s.get("bool"):
            reqs.append(_dv_bool(sid, s["col"]))
        else:
            reqs.append(_dv_range(sid, s["col"], _listy_range_for(cfg, s["header"])))
    sh.batch_update({"requests": reqs})

    # Dashboard
    grid, fmt = dashboard_grid(cfg)
    D = tabs["Dashboard"]
    D.clear()
    D.update(grid, "A1", value_input_option="USER_ENTERED")
    D.freeze(rows=2, cols=1)
    MONEY = {"numberFormat": {"type": "NUMBER", "pattern": "#,##0.00"}}
    PCT = {"numberFormat": {"type": "PERCENT", "pattern": "0.0%"}}
    BOLD = {"textFormat": {"bold": True}}
    D.format(f"A1:R{HDR_ROW}", BOLD)
    for r in fmt["money_rows"]:
        D.format(f"B{r}:R{r}", MONEY)
    for r in fmt["pct_rows"]:
        D.format(f"B{r}:R{r}", PCT)
    for r in fmt["bold_rows"]:
        D.format(f"A{r}:R{r}", BOLD)

    # Klienci
    if "Klienci" in tabs:
        KL = tabs["Klienci"]
        header, formulas = klienci_formulas(cfg)
        KL.clear()
        KL.update([header], "A1")
        KL.update([formulas], "A2", value_input_option="USER_ENTERED")
        KL.freeze(rows=1)
        KL.format("A1:F1", BOLD)
        KL.format("C2:F200", MONEY)

    # Koszty wg kategorii
    KAT = tabs["Koszty wg kategorii"]
    kgrid = kategorie_grid(cfg)
    KAT.clear()
    KAT.update(kgrid, "A1", value_input_option="USER_ENTERED")
    KAT.freeze(rows=1, cols=1)
    KAT.format("A1:O1", BOLD)
    KAT.format(f"B2:N{len(kgrid)}", MONEY)
    KAT.format(f"O2:O{len(kgrid)}", PCT)

    print("Arkusz zbudowany. Zakładki:", [w.title for w in sh.worksheets()])


if __name__ == "__main__":
    main()
