"""Zrzut tekstu z faktur PDF -> data/months/M/invoices_text/*.txt + manifest.

Do ekstrakcji agentowej (faktury bez XML z KSeF) - patrz references/runbook.md
w skillu pnl-kokpit. Faktury: <root>/M/koszty/*.pdf i <root>/M/przychody/*.pdf.
"""
import argparse
import json
import sys

import config_loader


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", required=True, help="YYYY-MM")
    a = ap.parse_args()
    import fitz
    cfg = config_loader.load()
    mdir = cfg.root / a.month
    if not mdir.is_dir():
        sys.exit(f"Brak folderu {mdir}")
    out_dir = cfg.months_dir / a.month / "invoices_text"
    manifest = []
    for kind, sub in [("cost", "koszty"), ("revenue", "przychody")]:
        folder = mdir / sub
        if not folder.is_dir():
            continue
        # podkatalog per rodzaj - bez tego koszt i przychód o tym samym stemie
        # nadpisałyby swój .txt (cicha kolizja nazw)
        kind_dir = out_dir / kind
        kind_dir.mkdir(parents=True, exist_ok=True)
        for p in sorted(folder.glob("*.pdf")):
            txt = "".join(pg.get_text() for pg in fitz.open(p))
            out = kind_dir / (p.stem + ".txt")
            out.write_text(txt)
            manifest.append({"source_file": p.name, "kind": kind,
                             "text_path": str(out), "chars": len(txt)})
    (cfg.months_dir / a.month / "invoices_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"dumped {len(manifest)} ({sum(1 for m in manifest if m['kind'] == 'cost')} koszt, "
          f"{sum(1 for m in manifest if m['kind'] == 'revenue')} przychód)")


if __name__ == "__main__":
    main()
