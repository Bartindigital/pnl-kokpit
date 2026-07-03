"""Parser wyciągu ING Business (PDF) -> lista transakcji w schemacie kanonicznym.

KONTRAKT PARSERA BANKU (obowiązuje każdy moduł w parsers/):
    parse(path: Path, cfg) -> list[dict]
Każda transakcja:
    {"id": int,                # rosnący indeks (dispatcher przepisuje na "YYYY-MM:<i>")
     "date": "YYYY-MM-DD",
     "counterparty": str,      # kontrahent
     "title": str,             # tytuł operacji
     "direction": "debit"|"credit",
     "amount": float,          # ZE ZNAKIEM (debit ujemny)
     "currency": "PLN",
     "balance_after": float|None,   # saldo po operacji (None gdy bank nie podaje)
     "subaccount": str,        # nazwa subkonta wg cfg.bank.subkonta (końcówka rachunku)
     "is_fx": bool,            # wymiana walut (tylko salda, poza P&L)
     "page": int|None}
Po parsowaniu ZAWSZE musi przejść `checks.py statement` wobec oracle
z podsumowania wyciągu (references/bank-parsing.md w skillu pnl-kokpit).

Format ING: rekord zaczyna się linią-datą (^DD-MM-YYYY$). W bloku rekordu:
- linia 'obciążenie'|'uznanie' = kierunek,
- pierwsza linia-kwota po kierunku = kwota, druga = saldo po operacji,
- linia z maską "..." = rachunek firmy; końcówka 4-cyfrowa -> subkonto,
- FX wykrywane z tytułu: 'kurs transakcji R ... FX <ID>'.
"""
import re

SPACES = "    "  # nbsp, narrow-nbsp, thin, zwykła spacja
AMT = re.compile(r"^-?[\d" + SPACES + r"]*,\d{2}\s+(PLN|EUR|GBP|USD|CHF)$")
DATE = re.compile(r"^\d{2}-\d{2}-\d{4}$")
ACCT_TAIL = re.compile(r"(\d{4})\s*$")
FX = re.compile(r"kurs transakcji\s+([\d.,]+).*?FX\s+(\d+)", re.S)


def _num(s: str) -> float:
    for ch in SPACES:
        s = s.replace(ch, "")
    return float(s.replace(",", "."))


def _amt_parts(line: str):
    cur = line.split()[-1]
    val = _num(line[: line.rfind(cur)])
    return val, cur


def parse_lines(lines, subkonta_map):
    """Czysta funkcja: lista (tekst, strona) -> lista transakcji."""
    idxs = [i for i, (t, _) in enumerate(lines) if DATE.match(t)]
    txs, tid = [], 0
    for k, start in enumerate(idxs):
        end = idxs[k + 1] if k + 1 < len(idxs) else len(lines)
        texts = [t for t, _ in lines[start:end]]
        page = lines[start][1]

        dir_j = None
        direction = None
        for j, t in enumerate(texts):
            if t in ("obciążenie", "uznanie"):
                direction = "debit" if t == "obciążenie" else "credit"
                dir_j = j
                break
        if direction is None:
            continue

        amt_lines = [t for t in texts[dir_j + 1:] if AMT.match(t)]
        if len(amt_lines) < 2:
            continue
        amount, cur = _amt_parts(amt_lines[0])
        balance, _ = _amt_parts(amt_lines[1])
        amount = -abs(amount) if direction == "debit" else abs(amount)

        # Rachunek firmy = jedyna linia z maską "..." (konto banku);
        # kontrahent ma pełny numer.
        rach_tail = None
        for t in reversed(texts):
            if "..." in t:
                m = ACCT_TAIL.search(t)
                if m:
                    rach_tail = m.group(1)
                    break
        if rach_tail is None:  # fallback: znana końcówka gdziekolwiek
            for t in reversed(texts):
                m = ACCT_TAIL.search(t)
                if m and m.group(1) in subkonta_map:
                    rach_tail = m.group(1)
                    break
        subacc = subkonta_map.get(rach_tail, "PLN-VAT" if cur == "PLN" else cur)

        counterparty = texts[1] if len(texts) > 1 else ""
        title = " ".join(texts[2:dir_j]) if dir_j and dir_j > 2 else ""
        fxm = FX.search(" ".join(texts))
        d = texts[0]
        txs.append({
            "id": tid,
            "date": f"{d[6:10]}-{d[3:5]}-{d[0:2]}",
            "counterparty": counterparty,
            "title": title,
            "direction": direction,
            "amount": round(amount, 2),
            "currency": cur,
            "balance_after": round(balance, 2),
            "subaccount": subacc or cur,
            "is_fx": bool(fxm),
            "fx_rate": _num(fxm.group(1)) if fxm else None,
            "page": page,
        })
        tid += 1
    return txs


def parse(path, cfg):
    import fitz
    doc = fitz.open(path)
    lines = []
    for pno in range(doc.page_count):
        for ln in doc[pno].get_text().splitlines():
            t = ln.strip()
            if t:
                lines.append((t, pno + 1))
    return parse_lines(lines, cfg.subkonta_map)
