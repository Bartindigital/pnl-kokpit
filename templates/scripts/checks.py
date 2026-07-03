"""Kontrole must-pass: oracle wyciągu, guardrail faktur, salda subkont.

Żadna liczba nie trafia do arkusza, jeśli te kontrole nie przechodzą.
CLI:
  python3 scripts/checks.py statement --month YYYY-MM
  python3 scripts/checks.py invoices  --month YYYY-MM
Exit 0 = OK, 1 = są błędy (wypisane po polsku).
"""
import argparse
import json
import re
import sys
from collections import defaultdict

import config_loader

TOTAL = re.compile(r"Kwota należności ogółem:?\s*([\d    .,]+?)\s+(PLN|EUR|GBP|USD|CHF)")


def _num(s):
    for ch in "    ":
        s = s.replace(ch, "")
    return float(s.replace(",", "."))


# ---------- wyciąg vs oracle ----------
def check_statement(txs, oracle):
    """Suma |amount| i liczba operacji per (direction, currency) == oracle. Lista błędów.
    Iteruje po SUMIE kluczy parsera i oracle - para obecna w oracle, ale nie u parsera
    (parser przeoczył całą walutę/kierunek) też jest wychwytywana."""
    errs = []
    sums = oracle.get("sums") or {}
    agg = defaultdict(lambda: [0.0, 0])
    for t in txs:
        agg[(t["direction"], t["currency"])][0] += abs(t["amount"])
        agg[(t["direction"], t["currency"])][1] += 1
    pairs = set(agg) | {(d, c) for d, cs in sums.items() for c in (cs or {})}
    for (direction, cur) in sorted(pairs):
        gsum, gcnt = agg.get((direction, cur), [0.0, 0])
        o = (sums.get(direction) or {}).get(cur)
        if o is None:
            errs.append(f"Oracle nie zna pary {direction}/{cur} - uzupełnij podsumowanie "
                        f"wyciągu (mamy {gcnt} operacji na {round(gsum, 2)})")
            continue
        if abs(gsum - o["total"]) > 0.05:
            errs.append(f"Suma {direction}/{cur}: parser {round(gsum, 2)} != wyciąg "
                        f"{o['total']} (różnica {round(gsum - o['total'], 2)})")
        if o.get("count") is not None and gcnt != o["count"]:
            errs.append(f"Liczba operacji {direction}/{cur}: parser {gcnt} != wyciąg {o['count']}")
    return errs


# ---------- faktury ----------
REQUIRED_INV = ["number", "issue_date", "gross", "currency", "kind", "net", "vat"]


def check_invoices(invs, texts_dir=None):
    """netto+VAT==brutto; pola wymagane; kind w {cost,revenue}; dla PDF z tekstem
    brutto == Kwota należności ogółem."""
    errs = []
    for i in invs:
        sf = i.get("source_file", "?")
        for f in REQUIRED_INV:
            if i.get(f) in (None, ""):
                errs.append(f"{sf}: brak pola '{f}'")
        if i.get("kind") not in ("cost", "revenue"):
            errs.append(f"{sf}: kind='{i.get('kind')}' spoza {{cost, revenue}}")
        if i.get("net") is None or i.get("vat") is None or i.get("gross") is None:
            continue
        if abs(i["net"] + i["vat"] - i["gross"]) > 0.05:
            errs.append(f"{sf}: netto+VAT != brutto ({i['net']}+{i['vat']} != {i['gross']})")
        if texts_dir is not None:
            stem = re.sub(r"\.(pdf|PDF)$", "", sf)
            # tekst w podkatalogu per kind (invoices_text/<kind>/), fallback do płaskiego
            cand = [texts_dir / str(i.get("kind", "")) / (stem + ".txt"),
                    texts_dir / (stem + ".txt")]
            txt_path = next((p for p in cand if p.exists()), None)
            if txt_path:
                m = TOTAL.search(txt_path.read_text())
                if m and abs(_num(m.group(1)) - i["gross"]) > 0.02:
                    errs.append(f"{sf}: brutto {i['gross']} != 'Kwota należności ogółem' "
                                f"{_num(m.group(1))} z faktury")
    return errs


# ---------- salda ----------
def check_salda(txs_by_month, oracles_by_month, subkonta):
    """Per miesiąc per subkonto: opening + suma(amount) == closing (z oracle).
    Zwraca (salda_rows, errors, warnings). Ciągłość closing(M)==opening(M+1) -> warning."""
    errs = []
    warns = []
    rows = []
    prev_closing = {}
    for month in sorted(txs_by_month):
        txs = txs_by_month[month]
        oracle = oracles_by_month.get(month) or {}
        balances = oracle.get("balances") or {}
        for sub in subkonta:
            st = [t for t in txs if t["subaccount"] == sub]
            if not st and sub not in balances:
                continue
            bal = balances.get(sub)
            if bal is None:
                errs.append(f"{month} {sub}: brak salda otwarcia/zamknięcia w oracle")
                continue
            opening = round(bal["opening"], 2)
            closing_stmt = round(bal["closing"], 2)
            inflow = round(sum(t["amount"] for t in st if t["amount"] > 0), 2)
            outflow = round(sum(t["amount"] for t in st if t["amount"] < 0), 2)
            fx_net = round(sum(t["amount"] for t in st if t.get("is_fx")), 2)
            closing_model = round(opening + inflow + outflow, 2)
            diff = round(closing_model - closing_stmt, 2)
            if abs(diff) >= 0.005:
                errs.append(f"{month} {sub}: saldo model {closing_model} != wyciąg "
                            f"{closing_stmt} (różnica {diff}) - wyciąg sparsowany niekompletnie")
            if sub in prev_closing and abs(prev_closing[sub] - opening) >= 0.005:
                warns.append(f"UWAGA: {month} {sub}: otwarcie {opening} != zamknięcie "
                             f"poprzedniego miesiąca {prev_closing[sub]}")
            prev_closing[sub] = closing_stmt
            rows.append({"month": month, "subaccount": sub, "opening": opening,
                         "inflow": inflow, "outflow": outflow, "fx_net": fx_net,
                         "closing_model": closing_model, "closing_statement": closing_stmt,
                         "diff": diff})
    return rows, errs, warns


# ---------- CLI ----------
def _load_month(cfg, month, name):
    p = cfg.months_dir / month / name
    if not p.exists():
        sys.exit(f"Brak {p} - najpierw uruchom parsowanie")
    return json.loads(p.read_text())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("co", choices=["statement", "invoices"])
    ap.add_argument("--month", required=True, help="YYYY-MM")
    a = ap.parse_args()
    cfg = config_loader.load()
    if a.co == "statement":
        txs = _load_month(cfg, a.month, "statement_transactions.json")
        oracle = _load_month(cfg, a.month, "statement_oracle.json")
        errs = check_statement(txs, oracle)
    else:
        # miesiąc bez ŻADNEJ faktury (koszty tylko z wyciągu) -> brak pliku = pusta lista, OK
        p = cfg.months_dir / a.month / "invoices.json"
        invs = json.loads(p.read_text()) if p.exists() else []
        texts_dir = cfg.months_dir / a.month / "invoices_text"
        errs = check_invoices(invs, texts_dir if texts_dir.is_dir() else None)
    if errs:
        print(f"KONTROLA {a.co} - {len(errs)} PROBLEM(ów):")
        for e in errs:
            print("  -", e)
        sys.exit(1)
    print(f"KONTROLA {a.co}: OK")


if __name__ == "__main__":
    main()
