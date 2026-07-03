import json

from pathlib import Path

MONTH = "2026-06"


def _load(proj, name):
    return json.loads((proj / "data" / "months" / MONTH / name).read_text())


def test_check_statement_ok(testowo):
    import checks
    txs = _load(testowo, "statement_transactions.json")
    oracle = _load(testowo, "statement_oracle.json")
    assert checks.check_statement(txs, oracle) == []


def test_check_statement_bad_sum(testowo):
    import checks
    txs = _load(testowo, "statement_transactions.json")
    oracle = _load(testowo, "statement_oracle.json")
    oracle["sums"]["debit"]["PLN"]["total"] = 9999.99
    errs = checks.check_statement(txs, oracle)
    assert errs and any("debit" in e and "PLN" in e for e in errs)


def test_check_statement_bad_count(testowo):
    import checks
    txs = _load(testowo, "statement_transactions.json")
    oracle = _load(testowo, "statement_oracle.json")
    oracle["sums"]["credit"]["PLN"]["count"] = 99
    errs = checks.check_statement(txs, oracle)
    assert errs and any("liczba" in e.lower() for e in errs)


def test_check_statement_missing_oracle_key(testowo):
    import checks
    txs = _load(testowo, "statement_transactions.json")
    oracle = _load(testowo, "statement_oracle.json")
    del oracle["sums"]["credit"]["EUR"]
    errs = checks.check_statement(txs, oracle)
    assert errs and any("EUR" in e for e in errs)


def test_check_statement_parser_missing_pair(testowo):
    """Bug F: para obecna w oracle, ale nie u parsera (parser przeoczył walutę) -> błąd."""
    import checks
    txs = _load(testowo, "statement_transactions.json")
    oracle = _load(testowo, "statement_oracle.json")
    txs = [t for t in txs if t["currency"] != "EUR"]   # parser gubi całe EUR
    errs = checks.check_statement(txs, oracle)
    assert errs and any("EUR" in e for e in errs)


def test_check_invoices_ok(testowo):
    import checks
    invs = _load(testowo, "invoices.json")
    assert checks.check_invoices(invs) == []


def test_check_invoices_missing_net(testowo):
    """Bug J: brak net/vat musi być błędem guardrailu (reconcile inaczej crashuje)."""
    import checks
    invs = _load(testowo, "invoices.json")
    invs[0]["net"] = None
    errs = checks.check_invoices(invs)
    assert errs and any("net" in e for e in errs)


def test_check_invoices_bad_kind(testowo):
    """Bug L: kind spoza {cost, revenue} musi być błędem (inaczej faktura znika cicho)."""
    import checks
    invs = _load(testowo, "invoices.json")
    invs[0]["kind"] = "koszt"
    errs = checks.check_invoices(invs)
    assert errs and any("kind" in e for e in errs)


def test_check_invoices_bad_sum(testowo):
    import checks
    invs = _load(testowo, "invoices.json")
    invs[0]["vat"] = 9999.0
    errs = checks.check_invoices(invs)
    assert errs and any("netto" in e.lower() for e in errs)


def test_check_invoices_missing_field(testowo):
    import checks
    invs = _load(testowo, "invoices.json")
    invs[0]["gross"] = None
    errs = checks.check_invoices(invs)
    assert errs


def test_check_salda_ok(testowo):
    import checks, config_loader
    cfg = config_loader.load()
    txs = _load(testowo, "statement_transactions.json")
    oracle = _load(testowo, "statement_oracle.json")
    salda, errs, warns = checks.check_salda({MONTH: txs}, {MONTH: oracle}, cfg.subkonta)
    assert errs == []
    assert len(salda) == 3
    pln = next(s for s in salda if s["subaccount"] == "PLN")
    assert abs(pln["diff"]) < 0.005
    assert pln["opening"] == 10000.0 and pln["closing_statement"] == 24130.0


def test_check_salda_missing_balance(testowo):
    import checks, config_loader
    cfg = config_loader.load()
    txs = _load(testowo, "statement_transactions.json")
    oracle = _load(testowo, "statement_oracle.json")
    del oracle["balances"]["PLN"]
    salda, errs, warns = checks.check_salda({MONTH: txs}, {MONTH: oracle}, cfg.subkonta)
    assert errs and any("PLN" in e for e in errs)


def test_check_salda_diff_nonzero(testowo):
    import checks, config_loader
    cfg = config_loader.load()
    txs = _load(testowo, "statement_transactions.json")
    oracle = _load(testowo, "statement_oracle.json")
    oracle["balances"]["PLN"]["closing"] = 99999.0
    salda, errs, warns = checks.check_salda({MONTH: txs}, {MONTH: oracle}, cfg.subkonta)
    assert errs and any("PLN" in e for e in errs)
