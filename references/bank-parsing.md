# Protokół nieznanego banku (agent + oracle)

Gdy `parse_statement.py` zwraca exit 2 ("bank bez parsera"), sam wyekstrahuj transakcje.
Zawsze z twardą kontrolą sum (oracle) - to gwarantuje, że nic nie zgubiłeś ani nie zdublował.

## 1. Obejrzyj plik
- PDF: zrzuć tekst (`python3 -c "import fitz; print(''.join(p.get_text() for p in fitz.open('YYYY-MM/wyciag.pdf')))"`).
- CSV: pokaż nagłówki i kilka wierszy.
Zrozum układ: gdzie data, kwota (znak!), waluta, kontrahent, tytuł, rachunek/subkonto, saldo.

## 2. Wyekstrahuj transakcje (schemat kanoniczny)
Zapisz listę do `data/months/YYYY-MM/statement_transactions.json`:
```json
{"id": "YYYY-MM:0", "date": "YYYY-MM-DD", "counterparty": "...", "title": "...",
 "direction": "debit", "amount": -123.45, "currency": "PLN",
 "balance_after": 1000.00, "subaccount": "PLN", "is_fx": false, "page": 1}
```
Reguły:
- `amount` ZE ZNAKIEM (obciążenie ujemne, uznanie dodatnie).
- `direction`: "debit" (obciążenie) / "credit" (uznanie).
- `subaccount`: dopasuj końcówkę numeru rachunku do `config.bank.subkonta`. Nieznana
  końcówka w PLN przy split payment → "PLN-VAT"; inaczej → waluta.
- `is_fx: true` dla wymian walut (przewalutowania) - trafiają tylko do sald, poza P&L.
- `balance_after`: saldo po operacji jeśli jest; jeśli CSV go nie ma - `null`.
- `id`: MUSI być globalnie unikalny między WSZYSTKIMI miesiącami (reconcile spłaszcza
  wszystkie miesiące i konsumuje transakcje po `id`). Przy ręcznej ekstrakcji ZAWSZE
  prefiksuj miesiącem: `"YYYY-MM:0"`, `"YYYY-MM:1"`, ... Nie numeruj od 0 osobno w każdym
  miesiącu. (Parser z biblioteki może zwracać int - dispatcher normalizuje na `"YYYY-MM:<i>"`.)

## 3. Oracle - NIEZALEŻNIE od ekstrakcji pozycji
To jest sedno kontroli: oracle bierzesz z PODSUMOWANIA wyciągu (inne miejsce niż lista
operacji), więc realnie weryfikuje kompletność. Zapisz `statement_oracle.json` (schemat
w `runbook.md` krok 2): sumy debit/credit per waluta (+count jeśli jest), salda
otwarcia/zamknięcia per subkonto.

```bash
python3 checks.py statement --month YYYY-MM
```
Musi być OK. Jeśli nie - popraw ekstrakcję (najczęściej: pominięta strona, sklejone
kwoty, zła interpretacja znaku, wliczony/pominięty wiersz salda).

## 4. Dopiero po OK - dalej pipeline
Wróć do `runbook.md` krok 3 (faktury) i dalej.

## 5. Napisz deterministyczny parser (po pierwszym udanym miesiącu)
Gdy ekstrakcja się zgadza, utrwal ją jako `parsers/<bank>.py` wg kontraktu:
```python
def parse(path, cfg) -> list[dict]   # transakcje w schemacie kanonicznym, id int rosnący
```
Wzorzec: `parsers/ing.py` (rozdziel czystą funkcję parsującą tekst/wiersze od I/O, żeby
dało się ją przetestować). Zweryfikuj: wynik `parse()` na tym samym pliku daje te same
transakcje co Twoja ręczna ekstrakcja i przechodzi oracle. Od kolejnego miesiąca
`parse_statement.py` zadziała automatycznie.

## 6. Podziel się parserem
Zaproponuj użytkownikowi PR do repo skilla `pnl-kokpit` z nowym `parsers/<bank>.py`
(SAM parser, bez żadnych danych z wyciągu). Inni użytkownicy tego banku skorzystają od razu.
