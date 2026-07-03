"""Generuje docs/raport-<ostatni-miesiąc>.md z artefaktów rekoncyliacji.

Rachunek wyników per miesiąc, top kategorie, salda, liczby braków.
Moduły (wynagrodzenie, marża core) uwzględniane warunkowo wg config.yaml.
"""
import json
from collections import defaultdict

import config_loader


def f(x):
    return f"{x:,.2f}".replace(",", " ").replace(".", ",")


def build_report(cfg):
    P = json.loads((cfg.data_dir / "rows_przychody.json").read_text())
    K = json.loads((cfg.data_dir / "rows_koszty.json").read_text())
    S = json.loads((cfg.data_dir / "salda.json").read_text())
    B = json.loads((cfg.data_dir / "braki.json").read_text())

    has_wyn = cfg.mod("wynagrodzenie_wlasciciela") is not None
    has_char = cfg.mod("charakter") is not None
    months = sorted({r["Miesiąc"] for r in P + K if r.get("Miesiąc")})

    pn = defaultdict(float); kn = defaultdict(float)
    wyn = defaultdict(float); pryw = defaultdict(float)
    pop = defaultdict(float); kop = defaultdict(float)
    for r in P:
        m = r.get("Miesiąc")
        pn[m] += r.get("Netto PLN") or 0
        if r.get("Status") == "Opłacona":
            pop[m] += r.get("Netto PLN") or 0
    for r in K:
        m = r.get("Miesiąc")
        kn[m] += r.get("Netto PLN") or 0
        if has_wyn and r.get("Kategoria") == "Wynagrodzenie właściciela":
            wyn[m] += r.get("Netto PLN") or 0
        if has_char and r.get("Charakter") in ("Prywatny", "Mieszany"):
            pryw[m] += r.get("Netto PLN") or 0
        if r.get("Status") == "Opłacona":
            kop[m] += r.get("Netto PLN") or 0

    kat = defaultdict(float)
    for r in K:
        kat[r.get("Kategoria", "Inne")] += r.get("Netto PLN") or 0

    L = [f"# {cfg.firma['nazwa']} - P&L raport\n"]
    L.append("Kokpit kasowy z faktur + wyciągu. Przychód/koszt memoriałowo (data wystawienia FV); "
             "wpływy bez faktury po dacie wpływu. Wszystkie subkonta spinają się co do grosza.\n")

    hdr = "| Miesiąc | Przychody netto | Koszty netto | Zysk operacyjny"
    sep = "|---|--:|--:|--:"
    if has_wyn:
        hdr += " (przed wynagr.) | Wynagrodzenie | Zysk po wynagr."
        sep += "|--:|--:"
    hdr += " | Wynik gotówkowy |"
    sep += "|--:|"
    L.append("## Rachunek wyników (PLN, netto)\n")
    L.append(hdr)
    L.append(sep)
    tot = defaultdict(float)
    for m in months:
        opex = kn[m] - wyn[m] - pryw[m]
        zpre = pn[m] - opex
        zpost = zpre - wyn[m]
        cash = pop[m] - kop[m]
        line = f"| {m} | {f(pn[m])} | {f(kn[m])} | {f(zpre)}"
        if has_wyn:
            line += f" | {f(wyn[m])} | {f(zpost)}"
        line += f" | {f(cash)} |"
        L.append(line)
        for k, v in [("pn", pn[m]), ("kn", kn[m]), ("zpre", zpre), ("wyn", wyn[m]),
                     ("zpost", zpost), ("cash", cash)]:
            tot[k] += v
    total_line = f"| **RAZEM** | **{f(tot['pn'])}** | **{f(tot['kn'])}** | **{f(tot['zpre'])}**"
    if has_wyn:
        total_line += f" | **{f(tot['wyn'])}** | **{f(tot['zpost'])}**"
    total_line += f" | **{f(tot['cash'])}** |"
    L.append(total_line + "\n")

    if cfg.marza_core:
        mc = cfg.marza_core
        wyklucz = set(mc.get("wyklucz_kategorie", []))
        # Każdy wiersz wykluczany najwyżej RAZ: prywatny/mieszany LUB w wykluczonej kategorii
        # (nie sumuj dwóch nachodzących agregatów - to samo co mc_wyl w build_sheet).
        wyl = 0.0
        for r in K:
            priv = has_char and r.get("Charakter") in ("Prywatny", "Mieszany")
            if priv or r.get("Kategoria") in wyklucz:
                wyl += r.get("Netto PLN") or 0
        marza = tot["pn"] - (tot["kn"] - wyl)
        pct = (marza / tot["pn"] * 100) if tot["pn"] else 0
        L.append(f"**{mc.get('nazwa', 'Marża core')} (okres):** {f(marza)} PLN = {pct:.1f}% "
                 f"przychodów - przychód minus koszty core (bez: "
                 f"{', '.join(mc.get('wyklucz_kategorie', []))}"
                 f"{' i kosztów prywatnych' if has_char else ''}).\n")

    L.append("## Koszty wg kategorii (netto, cały okres)\n")
    L.append("| Kategoria | Netto PLN | % |")
    L.append("|---|--:|--:|")
    tk = sum(v for v in kat.values() if v) or 1
    for k, v in sorted(kat.items(), key=lambda x: -x[1])[:8]:
        if v:
            L.append(f"| {k} | {f(v)} | {v / tk * 100:.1f}% |")
    L.append("")

    L.append("## Salda subkont (kontrola wobec wyciągu)\n")
    L.append("| Miesiąc | Subkonto | Saldo wyciąg | Różnica model-wyciąg |")
    L.append("|---|---|--:|--:|")
    for s in S:
        L.append(f"| {s['month']} | {s['subaccount']} | {f(s['closing_statement'])} | {f(s['diff'])} |")
    L.append("")

    kbm = B.get("koszt_brak_fv_per_month", {})
    L.append("## Do uzupełnienia / uwagi\n")
    L.append(f"- Koszty bez faktury: " + (", ".join(f"{m}: {len(v)}" for m, v in kbm.items()) or "brak"))
    L.append(f"- Przychody bez faktury (po dacie wpływu): {len(B.get('przychod_bez_fv', []))}")
    L.append(f"- Faktury nieopłacone: {len(B.get('faktury_nieoplacone', []))}")
    L.append(f"- Pożyczki właściciela (zwrotne, poza kosztami): {len(B.get('pozyczki_wlasciciela', []))}")
    if B.get("ostrzezenia"):
        L.append(f"- Ostrzeżenia: {'; '.join(B['ostrzezenia'])}")
    return "\n".join(L), months, tot


def main():
    cfg = config_loader.load()
    text, months, tot = build_report(cfg)
    docs = cfg.root / "docs"
    docs.mkdir(exist_ok=True)
    last = months[-1] if months else "raport"
    out = docs / f"raport-{last}.md"
    out.write_text(text)
    print(f"Raport zapisany: {out}")
    print(f"  Przychody netto: {f(tot['pn'])} | Koszty netto: {f(tot['kn'])} | "
          f"Zysk operacyjny: {f(tot['zpre'])}")


if __name__ == "__main__":
    main()
