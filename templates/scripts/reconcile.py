"""Rekoncyliacja: statement_transactions.json + invoices.json (wszystkie miesiące)
-> data/rows_przychody.json, rows_koszty.json, salda.json, braki.json.

Model (patrz references/model-finansowy.md w skillu pnl-kokpit):
- Przychód/koszt memoriałowo wg daty wystawienia faktury.
- Wyciąg = status zapłaty + wynik gotówkowy + kontrola sald + flaga braku FV.
- Wpływ klienta bez faktury w arkuszu -> przychód po dacie wpływu, flaga "bez FV".
- Obciążenie bez faktury -> koszt z kategorią wg fraz, flaga "bez FV".
- FX i przelewy własne / rachunek VAT -> tylko salda, poza P&L.
- Wpływ od właściciela -> finansowanie, poza P&L. Wynagrodzenie -> osobna kategoria.
- Wypłata z bankomatu -> pożyczka właściciela (zwrotna), poza kosztami.
- Kurs -> PLN: średni NBP z dnia. Pozycje bez FV: netto szacowane domyślną stawką VAT.

Wiersze produkowane jako dict-y kluczowane nagłówkami z config_loader.
"""
import datetime as dt
import json
import re
import sys
from collections import defaultdict

import checks
import config_loader
import fx_nbp

_STOP = {"sp", "z", "o", "s", "a", "spółka", "spolka", "ograniczoną", "ograniczona",
         "odpowiedzialnością", "odpowiedzialnoscia", "firma", "handlowa", "the", "polska"}


def month(d):
    return d[:7]


def _tokens(name):
    """Zbiór słów-tokenów nazwy (lowercase, bez interpunkcji) - do dopasowań
    po całych słowach zamiast po podłańcuchu (unika kolizji typu 'nowak' w 'phu nowak')."""
    return set(re.sub(r"[^0-9a-ząćęłńóśźż ]", " ", (name or "").lower()).split())


def _key_token(name):
    words = [w for w in _tokens(name) if len(w) > 1 and w not in _STOP]
    return sorted(words)[0] if words else ""


def _digit_groups(s):
    """Maksymalne ciągi cyfr - NIP dopasowujemy jako całą grupę, nie podłańcuch
    (żeby nie trafić w numer rachunku zawierający te cyfry)."""
    return set(re.findall(r"\d+", s or ""))


def load_months(cfg):
    """Zwraca (txs_flat, invs_flat, txs_by_month, oracles_by_month)."""
    txs_by_month, oracles_by_month = {}, {}
    txs_flat, invs_flat = [], []
    if not cfg.months_dir.is_dir():
        sys.exit("Brak data/months - najpierw sparsuj wyciąg i faktury")
    for mdir in sorted(cfg.months_dir.iterdir()):
        if not mdir.is_dir():
            continue
        m = mdir.name
        st = mdir / "statement_transactions.json"
        if st.exists():
            txs = json.loads(st.read_text())
            txs_by_month[m] = txs
            txs_flat.extend(txs)
        orc = mdir / "statement_oracle.json"
        if orc.exists():
            oracles_by_month[m] = json.loads(orc.read_text())
        inv = mdir / "invoices.json"
        if inv.exists():
            invs_flat.extend(json.loads(inv.read_text()))
    return txs_flat, invs_flat, txs_by_month, oracles_by_month


def reconcile(cfg):
    txs, invs, txs_by_month, oracles_by_month = load_months(cfg)
    consumed = set()
    firm_token = _key_token(cfg.firma["nazwa"])
    own_nip = re.sub(r"\D", "", str(cfg.firma["nip"]))
    owner_parts = [w for w in re.sub(r"[^a-ząćęłńóśźż ]", " ",
                   cfg.firma["wlasciciel"].lower()).split() if len(w) > 1]

    mod_wyn = cfg.mod("wynagrodzenie_wlasciciela")
    mod_bank = cfg.mod("pozyczka_bankomat")
    mod_stripe = cfg.mod("stripe")
    has_wyn = mod_wyn is not None
    has_bank = mod_bank is not None
    has_stripe = mod_stripe is not None
    kategorie_prywatne = set((cfg.mod("kategorie_prywatne") or {}).get("lista", []))
    dv = cfg.domyslny_vat_pct
    wyn_kat = "Wynagrodzenie właściciela"

    # ---------- helpery ----------
    def to_pln(amount, currency, date):
        if currency == "PLN":
            return round(amount, 2), 1.0
        rate = fx_nbp.mid(currency, date)
        return round(amount * rate, 2), rate

    def est_split(gross):
        net = round(gross / (1 + dv / 100), 2)
        return net, round(gross - net, 2)

    def sub_for(currency):
        return currency if currency in cfg.subkonta else "PLN"

    def is_internal(t):
        if t["subaccount"] == "PLN-VAT":
            return True
        blob = (t["counterparty"] + " " + t["title"]).lower().replace(" ", "")
        if "rvat" in blob:
            return True
        cp_tokens = _tokens(t["counterparty"])
        # firm_token jako całe słowo (nie podłańcuch) - i tylko jeśli dostatecznie
        # rozróżnialny (>=3 znaki), by uniknąć kolizji z krótkim wyrazem w nazwie klienta
        if firm_token and len(firm_token) >= 3 and firm_token in cp_tokens:
            return True
        # NIP jako cała grupa cyfr (nie podłańcuch numeru rachunku)
        if own_nip and own_nip in _digit_groups(t["counterparty"]):
            return True
        return False

    def is_owner(name):
        """Wpływ/wypływ właściciela: WSZYSTKIE części imienia i nazwiska jako całe słowa
        (nie sam podłańcuch nazwiska - 'Nowak' nie łapie 'PHU NOWAK Firma')."""
        if not owner_parts:
            return False
        toks = _tokens(name)
        return all(p in toks for p in owner_parts)

    def guess_kat(text):
        low = (text or "").lower()
        for frag, kat in cfg.frazy_kategorii.items():
            if frag in low:
                return kat
        return "Inne"

    def clean_client(name):
        n = (name or "").strip().strip('"')
        low = n.lower()
        for frag, nice in cfg.aliasy.items():
            if frag in low:
                return nice
        n = re.sub(r"\s+SP[ÓO]ŁKA Z OGRANICZON.*", " Sp. z o.o.", n, flags=re.I)
        return n

    def find_tx(currency, gross, direction, date_from, name=None, days=60):
        d0 = dt.date.fromisoformat(date_from)
        cand = []
        for t in txs:
            if t["id"] in consumed or t.get("is_fx"):
                continue
            if t["direction"] != direction or t["currency"] != currency:
                continue
            dd = (dt.date.fromisoformat(t["date"]) - d0).days
            if -3 <= dd <= days:
                cand.append(t)
        exact = [t for t in cand if abs(abs(t["amount"]) - gross) <= 0.6]
        if exact:
            return min(exact, key=lambda t: abs((dt.date.fromisoformat(t["date"]) - d0).days))
        tok = _key_token(name)
        if tok:
            fuzzy = [t for t in cand if tok in t["counterparty"].lower()
                     and abs(abs(t["amount"]) - gross) <= max(5.0, 0.03 * gross)]
            if fuzzy:
                return min(fuzzy, key=lambda t: abs(abs(t["amount"]) - gross))
        return None

    def manual_pay(inv_number):
        for mp in cfg.nadpisania_platnosci:
            if mp.get("invoice") != inv_number:
                continue
            for t in txs:
                if t["id"] in consumed:
                    continue
                if (t["date"] == mp.get("pay_date")
                        and abs(abs(t["amount"]) - mp.get("pay_amount", 0)) < 0.02
                        and str(mp.get("pay_frag", "")).lower() in t["counterparty"].lower()):
                    return t
        return None

    def p_row(**kw):
        return {h: kw.get(_slug(h), "") for h in cfg.przychody_headers}

    def k_row(**kw):
        return {h: kw.get(_slug(h), "") for h in cfg.koszty_headers}

    rows_przychody, rows_koszty = [], []
    braki_przychody, refunds_log, financing = [], [], []
    pozyczki, koszt_nofv_info = [], []
    payouty_bez = []
    braki_koszt_m = defaultdict(list)

    # ---------- PRZYCHODY z faktur ----------
    stripe_klienci = [c.lower() for c in (mod_stripe or {}).get("klienci", [])]
    kat_prowizji = (mod_stripe or {}).get("kategoria_prowizji", "Prowizje płatnicze")
    stripe_payouts = sorted([t for t in txs if t["direction"] == "credit" and not t.get("is_fx")
                             and "stripe" in (t["counterparty"] + t["title"]).lower()],
                            key=lambda x: x["date"]) if has_stripe else []
    stripe_settle = []   # (row_index, issue_date, brutto_pln, nr_fv)

    for i in [x for x in invs if x["kind"] == "revenue"]:
        cur = i["currency"]
        issue = cfg.nadpisania_daty.get(i["number"], i["issue_date"])
        klient = clean_client(i.get("buyer_name", ""))
        netto_pln, rate = to_pln(i["net"], cur, issue)
        brutto_pln, _ = to_pln(i["gross"], cur, issue)
        nota = i.get("notes", "") or ""
        if i.get("is_correction"):
            nota = (f"KOREKTA do FV {i.get('corrected_invoice') or '?'} - {nota}").strip(" -")
            rows_przychody.append(p_row(
                data_wystawienia=issue, miesiac=month(issue), klient=klient, nr_fv=i["number"],
                brak_fv=False, kanal_platnosci="Przelew", subkonto=sub_for(cur), waluta=cur,
                netto=i["net"], vat_pct=i.get("vat_rate", ""), vat=i["vat"], brutto=i["gross"],
                kurs_nbp=rate, netto_pln=netto_pln, brutto_pln=brutto_pln, status="Korekta",
                notatki=nota))
            continue
        is_stripe_client = klient.lower() in stripe_klienci or any(
            sc in klient.lower() for sc in stripe_klienci)
        if has_stripe and is_stripe_client:
            rows_przychody.append(p_row(
                data_wystawienia=issue, miesiac=month(issue), klient=klient, nr_fv=i["number"],
                brak_fv=False, kanal_platnosci="Stripe", subkonto=sub_for(cur), waluta=cur,
                netto=i["net"], vat_pct=i.get("vat_rate", "np"), vat=i["vat"], brutto=i["gross"],
                kurs_nbp=rate, netto_pln=netto_pln, brutto_pln=brutto_pln, status="Czeka",
                notatki=nota))
            stripe_settle.append((len(rows_przychody) - 1, issue, brutto_pln, i["number"]))
            continue
        pay = find_tx(cur, i["gross"], "credit", issue, name=i.get("buyer_name", ""))
        status, data_zap = ("Opłacona", pay["date"]) if pay else ("Czeka", "")
        if pay:
            consumed.add(pay["id"])
        rows_przychody.append(p_row(
            data_wystawienia=issue, miesiac=month(issue), klient=klient, nr_fv=i["number"],
            brak_fv=False, kanal_platnosci="Przelew", subkonto=sub_for(cur), waluta=cur,
            netto=i["net"], vat_pct=i.get("vat_rate", "23%"), vat=i["vat"], brutto=i["gross"],
            kurs_nbp=rate, netto_pln=netto_pln, brutto_pln=brutto_pln, status=status,
            data_zaplaty=data_zap, notatki=nota))

    # Rozliczenie faktur Stripe: AGREGACJA per miesiąc wystawienia. Jeden payout może
    # pokrywać wiele faktur, a payout bywa w kolejnym miesiącu (okno do +45 dni).
    # Prowizja = suma brutto faktur - suma dopasowanych payoutów (raz na grupę).
    stripe_fee_rows = []
    by_month = defaultdict(list)
    for entry in stripe_settle:
        by_month[month(entry[1])].append(entry)
    for m, group in sorted(by_month.items()):
        d0 = dt.date.fromisoformat(min(g[1] for g in group))
        pays = sorted((t for t in stripe_payouts if t["id"] not in consumed
                       and -3 <= (dt.date.fromisoformat(t["date"]) - d0).days <= 45),
                      key=lambda t: t["date"])
        sum_brutto = round(sum(g[2] for g in group), 2)
        picked, acc = [], 0.0
        for po in pays:
            picked.append(po)
            acc += po["amount"]
            if acc >= sum_brutto - 0.5:
                break
        if not picked:
            continue
        for po in picked:
            consumed.add(po["id"])
        last_date = picked[-1]["date"]
        for idx, issue, brutto_pln, fv in group:
            rows_przychody[idx]["Status"] = "Opłacona"
            rows_przychody[idx]["Data zapłaty"] = last_date
        fee = round(sum_brutto - round(sum(p["amount"] for p in picked), 2), 2)
        if fee > 0.5:
            klient = rows_przychody[group[0][0]]["Klient"]
            fvs = ", ".join(g[3] for g in group)
            stripe_fee_rows.append((klient, fvs, fee, picked[-1]))

    # ---------- KOSZTY z faktur ----------
    for i in [x for x in invs if x["kind"] == "cost"]:
        cur = i["currency"]
        issue = cfg.nadpisania_daty.get(i["number"], i["issue_date"])
        netto_pln, rate = to_pln(i["net"], cur, issue)
        brutto_pln, _ = to_pln(i["gross"], cur, issue)
        pay = manual_pay(i["number"]) or find_tx(cur, i["gross"], "debit", issue,
                                                 name=i.get("seller_name", ""))
        status, data_zap = ("Opłacona", pay["date"]) if pay else ("Czeka", "")
        if pay:
            consumed.add(pay["id"])
        kat = i.get("category") or guess_kat(i.get("seller_name", "") + " " + (i.get("notes") or ""))
        char = i.get("charakter") or ("Prywatny" if kat in kategorie_prywatne else "Firmowy")
        rows_koszty.append(k_row(
            data=issue, miesiac=month(issue), kategoria=kat,
            dostawca=clean_client(i.get("seller_name", "")), nr_dokumentu=i["number"],
            brak_fv=False, subkonto=sub_for(cur), waluta=cur, netto=i["net"],
            vat_pct=i.get("vat_rate", "23%"), vat=i["vat"], brutto=i["gross"], kurs_nbp=rate,
            netto_pln=netto_pln, brutto_pln=brutto_pln, status=status, vat_do_odliczenia=True,
            charakter=char, notatki=i.get("notes", "") or ""))

    # Prowizje Stripe
    for klient, fv, fee, po in stripe_fee_rows:
        rows_koszty.append(k_row(
            data=po["date"], miesiac=month(po["date"]), kategoria=kat_prowizji, dostawca="Stripe",
            brak_fv=False, subkonto="PLN", waluta="PLN", netto=fee, vat_pct="np", vat=0,
            brutto=fee, kurs_nbp=1.0, netto_pln=fee, brutto_pln=fee, status="Opłacona",
            vat_do_odliczenia=False, charakter="Firmowy",
            notatki=f"Prowizja od płatności {klient} (FV {fv})"))

    # ---------- Wynagrodzenie właściciela (agregacja /miesiąc) ----------
    if has_wyn:
        wage_frazy = [f.lower() for f in mod_wyn.get("frazy", ["wynagrodzenie"])]
        wage = defaultdict(lambda: [0.0, []])
        for t in txs:
            if t["direction"] != "debit" or t.get("is_fx"):
                continue
            blob = (t["counterparty"] + " " + t["title"]).lower()
            if any(f in blob for f in wage_frazy) and is_owner(blob):
                wage[month(t["date"])][0] += abs(t["amount"])
                wage[month(t["date"])][1].append(t["id"])
        for m, (amt, ids) in sorted(wage.items()):
            consumed.update(ids)
            amt = round(amt, 2)
            rows_koszty.append(k_row(
                data=f"{m}-01", miesiac=m, kategoria=wyn_kat, dostawca=cfg.firma["wlasciciel"],
                brak_fv=False, subkonto="PLN", waluta="PLN", netto=amt, vat_pct="np", vat=0,
                brutto=amt, kurs_nbp=1.0, netto_pln=amt, brutto_pln=amt, status="Opłacona",
                vat_do_odliczenia=False, charakter="Firmowy",
                notatki=f"Suma {len(ids)} przelewów w {m}"))

    # ---------- Druga runda matchingu: faktury 'Czeka' vs niezkonsumowane płatności ----------
    # Bez okna czasowego. Faktura opłacona później niż okno find_tx (np. net-90) nie
    # sparowała się w 1. rundzie; bez tego jej płatność zostałaby zaksięgowana PONOWNIE
    # jako koszt/przychód "bez FV" -> ciche podwójne liczenie (salda tego nie łapią).
    def late_match(rows, direction, date_key, paydate_key):
        for r in rows:
            if r.get("Status") != "Czeka":
                continue
            pay = find_tx(r["Waluta"], r["Brutto"], direction, r[date_key], days=100000)
            if pay:
                consumed.add(pay["id"])
                r["Status"] = "Opłacona"
                if paydate_key and paydate_key in r:
                    r[paydate_key] = pay["date"]
    late_match(rows_przychody, "credit", "Data wystawienia", "Data zapłaty")
    late_match(rows_koszty, "debit", "Data", None)

    # ---------- PRZYCHODY z wyciągu (wpływy bez FV) ----------
    for t in txs:
        if t["id"] in consumed or t.get("is_fx") or t["direction"] != "credit":
            continue
        if is_internal(t):
            consumed.add(t["id"])
            continue
        if is_owner(t["counterparty"]):
            consumed.add(t["id"])
            financing.append(f"{t['date']} +{t['amount']} {t['currency']} - dopłata/finansowanie właściciela")
            continue
        blob = (t["counterparty"] + " " + t["title"]).lower()
        if has_stripe and "stripe" in blob:
            consumed.add(t["id"])
            payouty_bez.append(f"{t['date']} +{t['amount']} PLN - payout Stripe bez przypisanej faktury")
            continue
        if "zwrot" in blob or "refund" in blob:
            continue  # obsłużone niżej jako korekta kosztu
        cur, amt = t["currency"], t["amount"]
        brutto_pln, rate = to_pln(amt, cur, t["date"])
        net, vat = est_split(amt)
        net_pln, _ = to_pln(net, cur, t["date"])
        consumed.add(t["id"])
        rows_przychody.append(p_row(
            data_wystawienia=t["date"], miesiac=month(t["date"]),
            klient=clean_client(t["counterparty"]), brak_fv=True, kanal_platnosci="Przelew",
            subkonto=t["subaccount"], waluta=cur, netto=net, vat_pct=f"{dv}% szac.", vat=vat,
            brutto=amt, kurs_nbp=rate, netto_pln=net_pln, brutto_pln=brutto_pln,
            status="Opłacona", data_zaplaty=t["date"],
            notatki="Wpływ z wyciągu bez faktury w arkuszu"))
        braki_przychody.append(f"{t['date']} {clean_client(t['counterparty'])} +{amt} {cur} (bez FV)")

    # ---------- KOSZTY z wyciągu (obciążenia bez FV) + zwroty ----------
    _bank_default = ["wypłata gotówki", "bankomat", "planet cash", "wyplata gotowki"]
    bank_frazy = [f.lower() for f in (mod_bank or {}).get("frazy", _bank_default)] if has_bank else []
    for t in txs:
        if t["id"] in consumed or t.get("is_fx"):
            continue
        if is_internal(t):
            consumed.add(t["id"])
            continue
        blob = (t["counterparty"] + " " + t["title"]).lower()
        cur = t["currency"]
        if t["direction"] == "credit" and ("zwrot" in blob or "refund" in blob):
            amt = t["amount"]
            brutto_pln, rate = to_pln(amt, cur, t["date"])
            net, vat = est_split(amt)
            net_pln, _ = to_pln(net, cur, t["date"])
            consumed.add(t["id"])
            rows_koszty.append(k_row(
                data=t["date"], miesiac=month(t["date"]), kategoria=guess_kat(blob),
                dostawca=t["counterparty"][:50], brak_fv=True, subkonto=t["subaccount"], waluta=cur,
                netto=-net, vat_pct=f"{dv}% szac.", vat=-vat, brutto=-amt, kurs_nbp=rate,
                netto_pln=-net_pln, brutto_pln=-brutto_pln, status="Opłacona",
                vat_do_odliczenia=False, charakter="Firmowy",
                notatki="ZWROT/korekta: " + t["title"][:90]))
            refunds_log.append(f"{t['date']} {t['counterparty'][:35]} +{amt} {cur} (zwrot)")
            continue
        if t["direction"] != "debit":
            continue
        amt = abs(t["amount"])
        if bank_frazy and any(f in blob for f in bank_frazy):
            consumed.add(t["id"])
            pozyczki.append(f"{t['date']} {t['counterparty'][:35]} {amt} {cur} (wypłata gotówki)")
            continue
        kat = guess_kat(blob)
        no_vat_vendor = next((v for v in cfg.dostawcy_bez_vat if v in blob), None)
        if kat in cfg.kategorie_bez_vat or no_vat_vendor:
            net, vat, vrate = amt, 0, ("zw" if kat in cfg.kategorie_bez_vat else "np")
        else:
            net, vat = est_split(amt)
            vrate = f"{dv}% szac."
        brutto_pln, rate = to_pln(amt, cur, t["date"])
        net_pln, _ = to_pln(net, cur, t["date"])
        needs_fv = kat not in cfg.kategorie_bez_fv
        char = "Prywatny" if kat in kategorie_prywatne else "Firmowy"
        consumed.add(t["id"])
        rows_koszty.append(k_row(
            data=t["date"], miesiac=month(t["date"]), kategoria=kat,
            dostawca=t["counterparty"][:50], brak_fv=needs_fv, subkonto=t["subaccount"], waluta=cur,
            netto=net, vat_pct=vrate, vat=vat, brutto=amt, kurs_nbp=rate, netto_pln=net_pln,
            brutto_pln=brutto_pln, status="Opłacona", vat_do_odliczenia=False, charakter=char,
            notatki=t["title"][:90]))
        line = f"{t['date']} {t['counterparty'][:35]} {amt} {cur} -> {kat}"
        if needs_fv:
            braki_koszt_m[month(t["date"])].append(line)
        else:
            koszt_nofv_info.append(line)

    # ---------- SALDA ----------
    salda, salda_errs, salda_warns = checks.check_salda(txs_by_month, oracles_by_month, cfg.subkonta)

    unpaid = ([f"FV {r['Nr dokumentu']} {r['Kategoria']} {r['Brutto']} {r['Waluta']} (koszt nieopłacony)"
               for r in rows_koszty if r["Status"] == "Czeka"]
              + [f"FV {r['Nr FV']} {r['Klient']} {r['Brutto']} {r['Waluta']} (przychód nieopłacony)"
                 for r in rows_przychody if r["Status"] not in ("Opłacona", "Korekta")])

    braki = {"koszt_brak_fv_per_month": {m: braki_koszt_m[m] for m in sorted(braki_koszt_m)},
             "przychod_bez_fv": braki_przychody,
             "faktury_nieoplacone": unpaid,
             "koszt_bez_fv_nie_wymaga": koszt_nofv_info,
             "pozyczki_wlasciciela": pozyczki,
             "zwroty": refunds_log,
             "finansowanie_wlasciciela": financing,
             "payouty_bez_przypisania": payouty_bez,
             "ostrzezenia": salda_warns}

    return rows_przychody, rows_koszty, salda, braki, salda_errs


def _slug(header):
    """Nagłówek kolumny -> nazwa argumentu (bez znaków diakrytycznych/spacji)."""
    return _SLUGS[header]


_SLUGS = {
    "Data wystawienia": "data_wystawienia", "Miesiąc": "miesiac", "Klient": "klient",
    "Projekt": "projekt", "Nr FV": "nr_fv", "Brak FV?": "brak_fv",
    "Kanał płatności": "kanal_platnosci", "Subkonto": "subkonto", "Waluta": "waluta",
    "Netto": "netto", "VAT %": "vat_pct", "VAT": "vat", "Brutto": "brutto",
    "Kurs NBP": "kurs_nbp", "Netto PLN": "netto_pln", "Brutto PLN": "brutto_pln",
    "Status": "status", "Data zapłaty": "data_zaplaty", "Notatki": "notatki",
    "Data": "data", "Kategoria": "kategoria", "Dostawca": "dostawca",
    "Nr dokumentu": "nr_dokumentu", "VAT do odliczenia": "vat_do_odliczenia",
    "Charakter": "charakter",
}


def main():
    cfg = config_loader.load()
    rows_p, rows_k, salda, braki, salda_errs = reconcile(cfg)
    (cfg.data_dir / "rows_przychody.json").write_text(json.dumps(rows_p, ensure_ascii=False, indent=2))
    (cfg.data_dir / "rows_koszty.json").write_text(json.dumps(rows_k, ensure_ascii=False, indent=2))
    (cfg.data_dir / "salda.json").write_text(json.dumps(salda, ensure_ascii=False, indent=2))
    (cfg.data_dir / "braki.json").write_text(json.dumps(braki, ensure_ascii=False, indent=2))
    print(f"Przychody: {len(rows_p)} | Koszty: {len(rows_k)}")
    for s in salda:
        flag = "OK" if abs(s["diff"]) < 0.005 else "DIFF!"
        print(f"  saldo {s['month']} {s['subaccount']}: model {s['closing_model']} "
              f"vs wyciąg {s['closing_statement']} diff {s['diff']} {flag}")
    if salda_errs:
        print("BŁĘDY SALD (wyciąg niekompletny):")
        for e in salda_errs:
            print("  -", e)
        sys.exit(1)
    return rows_p, rows_k, salda, braki


if __name__ == "__main__":
    main()
