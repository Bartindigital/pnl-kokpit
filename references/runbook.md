# Runbook miesięczny (jak rozliczyć miesiąc)

Wykonujesz, gdy użytkownik mówi "rozlicz <miesiąc>" w gotowym projekcie (jest `config.yaml`).
Wszystkie komendy w venv projektu (`source .venv/bin/activate`), z katalogu `scripts/`.
Miesiąc w formacie `YYYY-MM`.

Zasada nadrzędna: **żadna liczba nie idzie do arkusza, jeśli kontrole (`checks.py`, salda)
nie przeszły.** Przy failu zatrzymaj się, pokaż konkretny problem i propozycję naprawy.

## Wejście od użytkownika
Folder `YYYY-MM/` w projekcie:
- `YYYY-MM/koszty/` - faktury kosztowe (KSeF XML najlepiej; PDF też),
- `YYYY-MM/przychody/` - faktury przychodowe,
- `YYYY-MM/<wyciąg>.pdf|csv` - wyciąg bankowy bezpośrednio w folderze miesiąca.

## Krok 1 - wyciąg -> transakcje
```bash
python3 parse_statement.py --month YYYY-MM
```
- Bank z biblioteki (`parsers/<bank>.py`) parsuje deterministycznie.
- Jeśli bank bez parsera (exit 2) → użyj **`bank-parsing.md`** (protokół agentowy):
  sam wyekstrahuj transakcje do `data/months/YYYY-MM/statement_transactions.json`
  w kanonicznym schemacie.

## Krok 2 - oracle wyciągu (ZAWSZE, niezależnie od trybu)
Odczytaj z **podsumowania wyciągu** (zwykle strona 1): sumy obciążeń i uznań per waluta
(+ liczby operacji jeśli są) oraz salda otwarcia i zamknięcia per rachunek. Zapisz do
`data/months/YYYY-MM/statement_oracle.json`:
```json
{"sums": {"debit": {"PLN": {"total": 10541.46, "count": 215}},
          "credit": {"PLN": {"total": 10645.00, "count": 44}}},
 "balances": {"PLN": {"opening": 1000.00, "closing": 1103.54}}}
```
`count` może być `null`. `balances` per subkonto (nazwy jak w `config.bank.subkonta`,
+ "PLN-VAT" gdy split). Jeśli wyciąg nie ma podsumowania - poproś użytkownika o salda
otwarcia/zamknięcia z bankowości.

```bash
python3 checks.py statement --month YYYY-MM     # MUSI: KONTROLA statement: OK
```
Fail = parser przeoczył/zdublował pozycje (np. nieprzeczytana strona). Popraw parser/ekstrakcję.

## Krok 3 - faktury
```bash
python3 parse_ksef_xml.py --month YYYY-MM        # faktury KSeF XML (jeśli są)
python3 extract_invoices_text.py --month YYYY-MM # PDF-y -> tekst do ekstrakcji
```
**Ekstrakcja faktur PDF (agentowa):** przeczytaj każdy plik z
`data/months/YYYY-MM/invoices_text/{cost,revenue}/*.txt` i wyemituj obiekt wg schematu
(dopisz do `data/months/YYYY-MM/invoices.json`, obok faktur z XML):
```json
{"source_file": "x.pdf", "kind": "cost", "number": "FV 1/2026",
 "issue_date": "2026-06-05", "seller_name": "...", "seller_nip": "1234567890",
 "buyer_name": "...", "buyer_nip": null, "currency": "PLN",
 "net": 100.0, "vat": 23.0, "gross": 123.0, "vat_rate": "23%",
 "category": null, "charakter": null, "notes": "",
 "is_correction": false, "corrected_invoice": null}
```
- `kind`: `cost` jeśli sprzedawcą jest ktoś inny; `revenue` jeśli sprzedawcą jest firma
  (NIP == `config.firma.nip`). Dokładnie te wartości - inne odrzuci guardrail.
- `category`: zaproponuj z `config.frazy_kategorii` (dopasuj fragment); jeśli brak - `null`
  (reconcile zgadnie).
- Batchuj po ~10 faktur; przy >20 rozważ subagentów (jeden na paczkę).
```bash
python3 checks.py invoices --month YYYY-MM      # MUSI: KONTROLA invoices: OK
```
Fail = netto+VAT != brutto, brak pola net/vat, zły `kind`, albo brutto != "Kwota należności
ogółem" - popraw ekstrakcję tej faktury. Miesiąc bez ŻADNEJ faktury (koszty tylko z wyciągu)
to OK - brak `invoices.json` traktowany jest jak pusta lista.

## Krok 4 - rekoncyliacja (wszystkie miesiące naraz)
```bash
python3 reconcile.py                             # salda diff 0.00 dla każdego subkonta
```
Robi: matching FV↔płatność, statusy, kurs NBP, salda, listy braków. Zapisuje
`data/rows_przychody.json`, `rows_koszty.json`, `salda.json`, `braki.json`.
Fail (exit 1) = salda się nie spinają → wróć do kroku 1-2 tego miesiąca (wyciąg niekompletny).

## Krok 5 - arkusz
```bash
python3 build_sheet.py && python3 push_rows.py   # struktura (idempotentnie) + dane
python3 report.py                                # docs/raport-<miesiąc>.md
```
Push nadpisuje CAŁE zakładki Przychody/Koszty/Salda ze wszystkich miesięcy - ponowne
"rozlicz <miesiąc>" podmienia dane, nie dubluje.

## Po wgraniu
- Streść użytkownikowi wynik miesiąca (z `report.py`) i wypisz z `braki.json`, co warto
  przejrzeć/uzupełnić (koszty bez FV, faktury nieopłacone).
- Otwórz arkusz → Dashboard (miesiąc/kwartał/rok), Koszty wg kategorii, Salda i rekoncyliacja.

## Poprawki (trwałe vs jednorazowe)
- Zła kategoria/nazwa kontrahenta na stałe → `config.yaml` (`aliasy_kontrahentow`,
  `frazy_kategorii`) → `reconcile.py` + `push_rows.py` ponownie.
- Nietypowa data ujęcia FV / ręczne dopasowanie płatności → `config.yaml` (`nadpisania`).
- Jednorazowa korekta pola faktury → edytuj `data/months/<M>/invoices.json` → reconcile+push.
- NIE edytuj ręcznie zakładek Dashboard/Klienci/Koszty wg kategorii (przeliczane formułami).
  Dropdowny w Przychody/Koszty można zmieniać - push nadpisuje wiersze, ale nie przy każdym
  otwarciu; trwałe korekty trzymaj w configu/JSON.

## Kolejny rok
Arkusz obejmuje jeden rok kalendarzowy. Na nowy rok: nowy arkusz (nowy `sheet_key`) +
`start` na styczeń nowego roku, albo poproś o rozbudowę (poza zakresem v1).
