"""Wgrywa rows_przychody/koszty/salda/braki do arkusza (idempotentnie).

Nadpisuje CAŁE zakładki Przychody/Koszty/Salda danymi ze wszystkich miesięcy -
ponowne "rozlicz miesiąc" podmienia dane, nie dubluje wierszy.
UWAGA: ręczne edycje w wierszach Przychody/Koszty są nadpisywane -
trwałe korekty rób w config.yaml (aliasy/nadpisania) lub w data/months/*/invoices.json.
"""
import json

import build_sheet as bs
import config_loader

MLAB = {"01": "STYCZEŃ", "02": "LUTY", "03": "MARZEC", "04": "KWIECIEŃ", "05": "MAJ",
        "06": "CZERWIEC", "07": "LIPIEC", "08": "SIERPIEŃ", "09": "WRZESIEŃ",
        "10": "PAŹDZIERNIK", "11": "LISTOPAD", "12": "GRUDZIEŃ"}

SEKCJE = [
    ("przychod_bez_fv", "PRZYCHODY bez faktury (ujęte po dacie wpływu)"),
    ("pozyczki_wlasciciela", "Pożyczki właściciela (zwrotne) - poza kosztami"),
    ("koszt_bez_fv_nie_wymaga", "Koszty bez FV - nie wymagają faktury (bank/podatki/ZUS/wynagrodzenie)"),
    ("faktury_nieoplacone", "Faktury NIEOPŁACONE na koniec okresu"),
    ("zwroty", "Zwroty / korekty"),
    ("finansowanie_wlasciciela", "Finansowanie właściciela - poza P&L"),
    ("payouty_bez_przypisania", "Payouty bez przypisanej faktury"),
    ("ostrzezenia", "Ostrzeżenia"),
]


def serialize(rows, headers):
    """Lista dictów -> lista list wg kolejności nagłówków (brak klucza -> '')."""
    return [[r.get(h, "") for h in headers] for r in rows]


def _pad(row, n=9):
    return list(row) + [""] * (n - len(row))


def _section(title, items):
    g = [_pad([f"{title}  ({len(items)})"])]
    for x in items:
        g.append(_pad([x]))
    g.append(_pad([""]))
    return g


def braki_grid(braki, salda, cfg):
    grid = [_pad(["SALDA SUBKONT - kontrola kompletności wyciągu (model = otwarcie + ruchy)"]),
            _pad(["Miesiąc", "Subkonto", "Otwarcie", "Wpływy", "Wypływy", "w tym FX",
                  "Saldo model", "Saldo wyciąg", "Różnica"])]
    for s in salda:
        grid.append([s["month"], s["subaccount"], s["opening"], s["inflow"], s["outflow"],
                     s["fx_net"], s["closing_model"], s["closing_statement"], s["diff"]])
    grid.append(_pad([""]))
    kbm = braki.get("koszt_brak_fv_per_month", {})
    for m, items in kbm.items():
        lab = f"{MLAB.get(m[5:7], m)} {m[:4]}"
        grid += _section(f"KOSZTY bez faktury - {lab} (do uzupełnienia)", items)
    for key, title in SEKCJE:
        grid += _section(title, braki.get(key, []))
    return grid


def push():
    cfg = config_loader.load()
    sh = bs.open_sheet(cfg)
    prz = json.loads((cfg.data_dir / "rows_przychody.json").read_text())
    kos = json.loads((cfg.data_dir / "rows_koszty.json").read_text())
    salda = json.loads((cfg.data_dir / "salda.json").read_text())
    braki = json.loads((cfg.data_dir / "braki.json").read_text())

    P, K = sh.worksheet("Przychody"), sh.worksheet("Koszty")
    P.batch_clear(["A2:U3000"])
    K.batch_clear(["A2:U3000"])
    if prz:
        P.update(serialize(prz, cfg.przychody_headers), "A2", value_input_option="USER_ENTERED")
    if kos:
        K.update(serialize(kos, cfg.koszty_headers), "A2", value_input_option="USER_ENTERED")

    R = sh.worksheet("Salda i rekoncyliacja")
    R.clear()
    R.update(braki_grid(braki, salda, cfg), "A1", value_input_option="USER_ENTERED")

    total = (sum(len(v) for v in braki.get("koszt_brak_fv_per_month", {}).values())
             + sum(len(braki.get(k, [])) for k, _ in SEKCJE))
    print(f"Wgrano: {len(prz)} przychodów, {len(kos)} kosztów, {len(salda)} sald, "
          f"{total} pozycji w rekoncyliacji")


if __name__ == "__main__":
    push()
