"""Deterministyczny parser faktur KSeF XML (schemat FA(2)/FA(3)) -> schemat Faktury.

Preferowane źródło faktur: XML z KSeF parsuje się bez ekstrakcji agentowej.
Kierunek (koszt/przychód) z porównania NIP sprzedawcy z NIP-em firmy (config.yaml).
Parser czyta namespace-agnostycznie (FA(2) i FA(3) różnią się namespace'em).
Weryfikowany na strukturze schematu; guardraile `checks.py invoices`
(netto+VAT=brutto) i tak łapią każdy rozjazd.

Kwoty: suma pól P_13_* = netto, P_14_* (bez *W - kwoty w PLN dla faktur
walutowych liczymy kursem NBP jednolicie dla całego kokpitu) = VAT,
P_15 = brutto ("Kwota należności ogółem").

CLI: python3 scripts/parse_ksef_xml.py --month YYYY-MM
Zbiera *.xml z <root>/M/koszty/, M/przychody/ i M/ -> dopisuje do
data/months/M/invoices.json (nadpisuje pozycje o tym samym source_file).
"""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET

import config_loader

# P_13_x -> stawka VAT (FA(2)/FA(3)): _1=23/22%, _2=8/7%, _3=5%,
# _4/_5=0% (krajowa/WDT), _6*=np (poza terytorium/eksport usług), _7=zw
RATE_BY_SUFFIX = {"1": "23%", "2": "8%", "3": "5%", "4": "0%", "5": "0%",
                  "6": "np", "7": "zw", "8": "0%", "9": "0%", "10": "0%", "11": "np"}


def _strip(tag):
    return tag.split("}")[-1]


def _walk(el):
    yield el
    for ch in el:
        yield from _walk(ch)


def _text(root, name):
    for el in _walk(root):
        if _strip(el.tag) == name and (el.text or "").strip():
            return el.text.strip()
    return None


def _child(root, name):
    for el in _walk(root):
        if _strip(el.tag) == name:
            return el
    return None


def _f(s):
    return float(str(s).replace(",", ".").replace(" ", ""))


def parse_file(path, cfg):
    root = ET.parse(path).getroot()
    fa = _child(root, "Fa")
    if fa is None:
        raise ValueError(f"{path}: brak elementu Fa - to nie jest faktura KSeF?")

    p1 = _child(root, "Podmiot1")
    p2 = _child(root, "Podmiot2")
    seller_nip = _text(p1, "NIP") if p1 is not None else None
    seller_name = _text(p1, "Nazwa") if p1 is not None else ""
    buyer_nip = _text(p2, "NIP") if p2 is not None else None
    buyer_name = _text(p2, "Nazwa") if p2 is not None else ""

    net_by_rate, vat_sum = {}, 0.0
    for el in _walk(fa):
        t = _strip(el.tag)
        if not (el.text or "").strip():
            continue
        m = re.fullmatch(r"P_13_(\d+)(?:_\d+)?", t)
        if m:
            net_by_rate[m.group(1)] = net_by_rate.get(m.group(1), 0.0) + _f(el.text)
            continue
        m = re.fullmatch(r"P_14_(\d+)(?:_\d+)?", t)
        if m and not t.endswith("W"):
            vat_sum += _f(el.text)

    net = round(sum(net_by_rate.values()), 2)
    vat = round(vat_sum, 2)
    gross_txt = _text(fa, "P_15")
    gross = round(_f(gross_txt), 2) if gross_txt else round(net + vat, 2)

    if net_by_rate:
        dominant = max(net_by_rate.items(), key=lambda kv: abs(kv[1]))[0]
        vat_rate = RATE_BY_SUFFIX.get(dominant, "23%")
    else:
        vat_rate = "np"

    rodzaj = _text(fa, "RodzajFaktury") or ""
    is_corr = rodzaj.upper().startswith("KOR")

    own_nip = re.sub(r"\D", "", str(cfg.firma["nip"]))
    kind = "revenue" if (seller_nip and re.sub(r"\D", "", seller_nip) == own_nip) else "cost"

    return {"source_file": path.name if hasattr(path, "name") else str(path),
            "kind": kind,
            "number": _text(fa, "P_2") or "",
            "issue_date": _text(fa, "P_1") or "",
            "seller_name": seller_name, "seller_nip": seller_nip,
            "buyer_name": buyer_name, "buyer_nip": buyer_nip,
            "currency": _text(fa, "KodWaluty") or "PLN",
            "net": net, "vat": vat, "gross": gross, "vat_rate": vat_rate,
            "category": None, "charakter": None, "notes": "",
            "is_correction": is_corr,
            "corrected_invoice": _text(fa, "NrFaKorygowanej") if is_corr else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", required=True, help="YYYY-MM")
    a = ap.parse_args()
    cfg = config_loader.load()
    mdir = cfg.root / a.month
    if not mdir.is_dir():
        sys.exit(f"Brak folderu {mdir}")
    xmls = (sorted((mdir / "koszty").glob("*.xml")) if (mdir / "koszty").is_dir() else []) \
        + (sorted((mdir / "przychody").glob("*.xml")) if (mdir / "przychody").is_dir() else []) \
        + sorted(mdir.glob("*.xml"))
    out_dir = cfg.months_dir / a.month
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "invoices.json"
    invs = json.loads(out.read_text()) if out.exists() else []
    parsed = []
    for p in xmls:
        try:
            parsed.append(parse_file(p, cfg))
        except Exception as e:
            sys.exit(f"Błąd parsowania {p.name}: {e}")
    names = {i["source_file"] for i in parsed}
    invs = [i for i in invs if i["source_file"] not in names] + parsed
    out.write_text(json.dumps(invs, ensure_ascii=False, indent=2))
    print(f"KSeF XML: {len(parsed)} faktur ({sum(1 for i in parsed if i['kind']=='cost')} koszt, "
          f"{sum(1 for i in parsed if i['kind']=='revenue')} przychód) -> {out}")


if __name__ == "__main__":
    main()
