# Model finansowy (zasady i edge case'y)

Ten kokpit to zarządcze P&L kasowo-memoriałowe. Nie zastępuje księgowości - odzwierciedla
realne finanse firmy, żeby właściciel widział gotówkę, marżę i strukturę kosztów.

## Zasady główne
- **Memoriałowo wg daty wystawienia faktury** (`issue_date`). Faktura z datą czerwcową
  wchodzi do czerwca, niezależnie od tego, kiedy zapłacona.
- **Wyciąg** służy do: statusu zapłaty, wyniku gotówkowego, kontroli sald i flagi "brak FV".
- **Wpływ klienta bez faktury w arkuszu** → przychód po DACIE WPŁYWU (jedyna pewna data bez
  faktury), flaga "bez FV". Typowo: faktury są w księgowości, my ich nie mamy w plikach.
- **Obciążenie bez faktury** → koszt z kategorią zgadywaną z `frazy_kategorii`, flaga "bez FV"
  (chyba że kategoria jest w `kategorie_bez_fv` - wtedy nie wymaga faktury).
- **Netto z pozycji bez FV** szacowane stawką `domyslny_vat` (np. 23%): netto = brutto/1.23.
- **Kurs → PLN**: średni NBP (tabela A) z dnia transakcji (cache `data/fx_cache.json`).
- **FX (przewalutowania)** i **przelewy własne / rachunek VAT (split payment)** → tylko salda,
  poza P&L.
- **VAT na dashboardzie jest poglądowy** (realny liczy księgowość). Podatki/ZUS to osobna
  kategoria kosztów (ujęcie kasowe).

## Moduły (konfigurowalne)
- **Wynagrodzenie właściciela**: przelewy z frazą wynagrodzenia + nazwiskiem właściciela,
  agregowane per miesiąc, osobna kategoria. Dashboard pokazuje zysk PRZED i PO nim.
  - W sp. z o.o.: to realny koszt (umowa/powołanie). W JDG: "wypłata właściciela" nie jest
    kosztem podatkowym - w kokpicie pokazujemy ją ZARZĄDCZO jako osobną pozycję, żeby widać
    było, ile firma zarabia przed i po Twoim wynagrodzeniu. Nie mieszać z wynikiem podatkowym.
- **Charakter** (Firmowy/Prywatny/Mieszany): pozwala liczyć zysk bez pozycji prywatnych.
- **Marża core**: przychód minus koszty core, z wyłączeniem wybranych kategorii
  (np. auto, paliwo) i - jeśli moduł charakter włączony - kosztów prywatnych/mieszanych.
  To "ile realnie zarabiam na działalności podstawowej".
- **Pożyczka z bankomatu**: wypłaty gotówki firmową kartą traktujemy jako pożyczkę
  właściciela (zwrotną), POZA kosztami; osobny tracker w rekoncyliacji.
- **Stripe**: payout = wypłata po prowizji. Przychód księgujemy z faktury klienta,
  prowizję (brutto FV - payout) jako osobny koszt.

## Edge case'y
- **Zwroty**: uznanie z "zwrot"/"refund" → koszt UJEMNY (koryguje kategorię kosztu).
- **Faktury korygujące** (`is_correction`): status "Korekta", zwykle delta ~0, ślad audytowy.
- **Sprzedaż poza UE** (np. klient w Dubaju): VAT "np" (odwrotne obciążenie / poza terytorium),
  brutto = netto. W KSeF: pola P_13_6*.
- **Rachunki od osób prywatnych / działalności nierejestrowanej**: bez VAT ("np"). Wpisz
  takich dostawców do `dostawcy_bez_vat` (fragment nazwy) - reconcile ustawi VAT 0.
- **Kategorie zwolnione z VAT** (`kategorie_bez_vat`, np. usługi medyczne): stawka "zw", VAT 0.
- **Wpływ od właściciela**: dopłata/finansowanie firmy, POZA P&L (nie przychód).
- **Faktura nieopłacona na koniec okresu**: ujęta memoriałowo (jest w wyniku), status "Czeka";
  kasowo pojawi się przy zapłacie. Trafia na listę braków do pilnowania.

## Słowniczek (dla nietechnicznych)
- **Memoriałowo** = liczymy w momencie wystawienia faktury (nie zapłaty). **Kasowo** = w momencie
  wpływu/wypływu pieniędzy. Wynik gotówkowy = kasowo.
- **Netto / brutto / VAT**: brutto = netto + VAT. Firma "przepuszcza" VAT (nie jest jej
  przychodem ani kosztem docelowo) - dlatego wynik liczymy na netto.
- **Split payment / rachunek VAT (PLN-VAT)**: osobne subkonto na VAT; przelewy między nim a
  kontem głównym to transfery własne, nie koszt/przychód.
- **Subkonto**: wyodrębniony rachunek (PLN, EUR, GBP, PLN-VAT). Salda każdego pilnujemy osobno.
- **Payout**: zbiorcza wypłata od operatora płatności (np. Stripe) po potrąceniu prowizji.
