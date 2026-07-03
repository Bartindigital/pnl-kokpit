"""Dispatcher parsera wyciągu: parsers/<bank>.py -> data/months/M/statement_transactions.json.

Wyciąg leży BEZPOŚREDNIO w folderze miesiąca (YYYY-MM/*.pdf|csv);
faktury w podfolderach koszty/ i przychody/.
"""
import argparse
import importlib.util
import json
import sys

import config_loader


def find_statement(cfg, month):
    mdir = cfg.root / month
    if not mdir.is_dir():
        sys.exit(f"Brak folderu {mdir} - utwórz go i wrzuć wyciąg + faktury")
    cands = sorted(p for p in mdir.iterdir()
                   if p.is_file() and p.suffix.lower() in (".pdf", ".csv"))
    if not cands:
        sys.exit(f"Nie znalazłem wyciągu (PDF/CSV) bezpośrednio w {mdir}")
    if len(cands) > 1:
        print(f"UWAGA: kilka plików w {mdir}, biorę pierwszy: {cands[0].name}")
    return cands[0]


def load_parser(cfg):
    bank = str(cfg.bank.get("nazwa", "")).lower()
    path = cfg.root / "parsers" / f"{bank}.py"
    if not path.exists():
        print(f"Bank '{bank}' bez parsera w parsers/ - użyj protokołu agentowego "
              f"(references/bank-parsing.md w skillu pnl-kokpit)")
        sys.exit(2)
    spec = importlib.util.spec_from_file_location(bank, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", required=True, help="YYYY-MM")
    a = ap.parse_args()
    cfg = config_loader.load()
    src = find_statement(cfg, a.month)
    txs = load_parser(cfg).parse(src, cfg)
    if not txs:
        sys.exit(f"Parser nie znalazł żadnych transakcji w {src.name} - sprawdź plik")
    for i, t in enumerate(txs):
        t["id"] = f"{a.month}:{i}"
    out = cfg.months_dir / a.month
    out.mkdir(parents=True, exist_ok=True)
    (out / "statement_transactions.json").write_text(
        json.dumps(txs, ensure_ascii=False, indent=2))
    print(f"{src.name}: {len(txs)} transakcji -> {out / 'statement_transactions.json'}")


if __name__ == "__main__":
    main()
