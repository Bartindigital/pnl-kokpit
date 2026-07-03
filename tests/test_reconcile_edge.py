"""Testy reprodukujące bugi znalezione w review (regresja)."""
import json
import shutil

import yaml


def _set_month(proj, month, txs, oracle, invs):
    md = proj / "data" / "months"
    if md.exists():
        shutil.rmtree(md)
    d = md / month
    d.mkdir(parents=True, exist_ok=True)
    (d / "statement_transactions.json").write_text(json.dumps(txs, ensure_ascii=False))
    (d / "statement_oracle.json").write_text(json.dumps(oracle, ensure_ascii=False))
    if invs is not None:
        (d / "invoices.json").write_text(json.dumps(invs, ensure_ascii=False))


def _pln_only(fx):
    return lambda c, d, fetch=None: 1.0


def _inv(**kw):
    base = dict(source_file="x.xml", kind="cost", number="FV X", issue_date="2026-06-01",
                seller_name="Dostawca", seller_nip="9999999999", buyer_name="Testowo",
                buyer_nip="0000000000", currency="PLN", net=100.0, vat=23.0, gross=123.0,
                vat_rate="23%", category=None, charakter=None, notes="",
                is_correction=False, corrected_invoice=None)
    base.update(kw)
    return base


def test_owner_surname_collision_keeps_income(testowo, monkeypatch):
    """Bug A: klient 'TESTOWY BUD' (zawiera nazwisko właściciela 'Testowy') nie może
    zostać uznany za finansowanie właściciela - przychód musi zostać."""
    import fx_nbp
    monkeypatch.setattr(fx_nbp, "mid", _pln_only(fx_nbp))
    txs = [{"id": "2026-06:0", "date": "2026-06-10", "counterparty": "TESTOWY BUD SP Z O O",
            "title": "za usługę", "direction": "credit", "amount": 1000.0, "currency": "PLN",
            "balance_after": None, "subaccount": "PLN", "is_fx": False, "page": 1}]
    oracle = {"sums": {"credit": {"PLN": {"total": 1000.0, "count": 1}}},
              "balances": {"PLN": {"opening": 0.0, "closing": 1000.0}}}
    _set_month(testowo, "2026-06", txs, oracle, [])
    import reconcile
    rows_p, rows_k, salda, braki = reconcile.main()
    assert len(rows_p) == 1 and rows_p[0]["Brak FV?"] is True
    assert braki["finansowanie_wlasciciela"] == []


def test_late_payment_not_double_counted(testowo, monkeypatch):
    """Bug C: faktura opłacona >60 dni po wystawieniu nie może być policzona 2x
    (raz memoriałowo, raz jako koszt bez FV)."""
    import fx_nbp
    monkeypatch.setattr(fx_nbp, "mid", _pln_only(fx_nbp))
    txs = [{"id": "2026-04:0", "date": "2026-04-15", "counterparty": "SAASOWNIA SP Z O O",
            "title": "FV K1", "direction": "debit", "amount": -1230.0, "currency": "PLN",
            "balance_after": None, "subaccount": "PLN", "is_fx": False, "page": 1}]
    oracle = {"sums": {"debit": {"PLN": {"total": 1230.0, "count": 1}}},
              "balances": {"PLN": {"opening": 5000.0, "closing": 3770.0}}}
    invs = [_inv(number="FV K1", issue_date="2026-01-05", seller_name="Saasownia Sp. z o.o.",
                 net=1000.0, vat=230.0, gross=1230.0)]
    _set_month(testowo, "2026-04", txs, oracle, invs)
    import reconcile
    rows_p, rows_k, salda, braki = reconcile.main()
    assert len(rows_k) == 1, f"oczekiwano 1 kosztu, jest {len(rows_k)} (podwójne liczenie?)"
    assert rows_k[0]["Status"] == "Opłacona"
    assert not any(r["Brak FV?"] is True for r in rows_k)
    assert all(abs(s["diff"]) < 0.005 for s in salda)


def test_stripe_one_payout_covers_two_invoices(testowo, monkeypatch):
    """Bug D: jeden payout pokrywający dwie faktury -> obie 'Opłacona', prowizja policzona raz."""
    import fx_nbp
    monkeypatch.setattr(fx_nbp, "mid", _pln_only(fx_nbp))
    p = testowo / "config.yaml"
    d = yaml.safe_load(p.read_text())
    d["moduly"]["stripe"]["klienci"] = ["Klient FZ"]
    p.write_text(yaml.safe_dump(d, allow_unicode=True))
    txs = [{"id": "2026-06:0", "date": "2026-06-28", "counterparty": "STRIPE PAYMENTS",
            "title": "payout", "direction": "credit", "amount": 2000.0, "currency": "PLN",
            "balance_after": None, "subaccount": "PLN", "is_fx": False, "page": 1}]
    oracle = {"sums": {"credit": {"PLN": {"total": 2000.0, "count": 1}}},
              "balances": {"PLN": {"opening": 0.0, "closing": 2000.0}}}
    invs = [_inv(kind="revenue", number="FV Z1", issue_date="2026-06-10", seller_name="Testowo",
                 seller_nip="0000000000", buyer_name="Klient FZ", buyer_nip=None,
                 net=1000.0, vat=0.0, gross=1000.0, vat_rate="np"),
            _inv(kind="revenue", number="FV Z2", issue_date="2026-06-12", seller_name="Testowo",
                 seller_nip="0000000000", buyer_name="Klient FZ", buyer_nip=None,
                 net=1050.0, vat=0.0, gross=1050.0, vat_rate="np")]
    _set_month(testowo, "2026-06", txs, oracle, invs)
    import reconcile
    rows_p, rows_k, salda, braki = reconcile.main()
    stripe_rows = [r for r in rows_p if "Klient FZ" in r["Klient"]]
    assert len(stripe_rows) == 2
    assert all(r["Status"] == "Opłacona" for r in stripe_rows)
    fee = [r for r in rows_k if r["Kategoria"] == "Prowizje płatnicze"]
    assert len(fee) == 1 and fee[0]["Netto PLN"] == 50.0
