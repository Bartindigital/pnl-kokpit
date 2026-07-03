"""Ładuje i waliduje config.yaml projektu - jedyne źródło konfiguracji skryptów.

Root projektu = katalog zawierający config.yaml, szukany od CWD w górę.
Nadpisanie do testów/automatyzacji: zmienna środowiskowa PNL_PROJECT.
"""
import os
from pathlib import Path

import yaml

STATUSY = ["Opłacona", "Czeka", "Przeterminowana", "Częściowa", "Korekta"]
CHARAKTER = ["Firmowy", "Prywatny", "Mieszany"]
STAWKI_VAT = ["23%", "8%", "5%", "0%", "np", "zw"]

PRZYCHODY_HEADERS = ["Data wystawienia", "Miesiąc", "Klient", "Projekt", "Nr FV",
    "Brak FV?", "Kanał płatności", "Subkonto", "Waluta", "Netto", "VAT %", "VAT",
    "Brutto", "Kurs NBP", "Netto PLN", "Brutto PLN", "Status", "Data zapłaty", "Notatki"]
KOSZTY_HEADERS_BASE = ["Data", "Miesiąc", "Kategoria", "Dostawca", "Nr dokumentu",
    "Brak FV?", "Subkonto", "Waluta", "Netto", "VAT %", "VAT", "Brutto", "Kurs NBP",
    "Netto PLN", "Brutto PLN", "Status", "VAT do odliczenia"]


class ConfigError(Exception):
    pass


def _req(d, path_parts, kind=None):
    cur = d
    for p in path_parts:
        if not isinstance(cur, dict) or p not in cur or cur[p] in (None, ""):
            raise ConfigError(f"config.yaml: brak wymaganego pola '{'.'.join(path_parts)}'")
        cur = cur[p]
    if kind and not isinstance(cur, kind):
        raise ConfigError(f"config.yaml: pole '{'.'.join(path_parts)}' ma zły typ")
    return cur


def find_root(start=None):
    env = os.environ.get("PNL_PROJECT")
    if env:
        p = Path(env).expanduser().resolve()
        if not (p / "config.yaml").exists():
            raise ConfigError(f"PNL_PROJECT={p} nie zawiera config.yaml")
        return p
    d = Path(start or Path.cwd()).resolve()
    for p in [d, *d.parents]:
        if (p / "config.yaml").exists():
            return p
    raise ConfigError("Nie znaleziono config.yaml - uruchom w katalogu projektu "
                      "albo ustaw PNL_PROJECT")


class Config:
    def __init__(self, root: Path):
        self.root = root
        raw = yaml.safe_load((root / "config.yaml").read_text())
        if not isinstance(raw, dict):
            raise ConfigError("config.yaml jest pusty albo uszkodzony")
        self.raw = raw
        self.firma = _req(raw, ["firma"], dict)
        for f in ["nazwa", "nip", "wlasciciel", "forma"]:
            _req(raw, ["firma", f])
        self.start = str(_req(raw, ["start"]))
        if len(self.start) != 7 or self.start[4] != "-":
            raise ConfigError("config.yaml: 'start' musi mieć format YYYY-MM")
        self.rok = int(self.start[:4])
        self.months = [f"{self.rok}-{m:02d}" for m in range(1, 13)]
        ark = _req(raw, ["arkusz"], dict)
        self.sheet_key = ark.get("sheet_key", "") or ""
        self.gsa_json = str(Path(str(ark.get("gsa_json",
                            "~/.config/pnl-kokpit/gsa.json"))).expanduser())
        self.bank = _req(raw, ["bank"], dict)
        self.subkonta_map = {str(k): str(v) for k, v in (self.bank.get("subkonta") or {}).items()}
        if not self.subkonta_map:
            raise ConfigError("config.yaml: bank.subkonta - podaj min. jedną końcówkę rachunku")
        names = list(dict.fromkeys(self.subkonta_map.values()))
        if self.bank.get("vat_split"):
            names.append("PLN-VAT")
        self.subkonta = names
        self.waluty = list(raw.get("waluty") or ["PLN"])
        if "PLN" not in self.waluty:
            self.waluty.insert(0, "PLN")
        dv = str(raw.get("domyslny_vat", "23%")).rstrip("%")
        try:
            self.domyslny_vat_pct = int(dv)
        except ValueError:
            raise ConfigError("config.yaml: 'domyslny_vat' musi być stawką typu \"23%\"")
        self.kategorie = list(_req(raw, ["kategorie"], list))
        self.frazy_kategorii = {str(k).lower(): v
                                for k, v in (raw.get("frazy_kategorii") or {}).items()}
        for fraza, kat in self.frazy_kategorii.items():
            if kat not in self.kategorie:
                raise ConfigError(f"config.yaml: frazy_kategorii['{fraza}'] -> '{kat}' "
                                  f"nie ma na liście 'kategorie'")
        self.kategorie_bez_fv = set(raw.get("kategorie_bez_fv") or [])
        self.kategorie_bez_vat = set(raw.get("kategorie_bez_vat") or [])
        self._moduly = raw.get("moduly") or {}
        mc = raw.get("marza_core") or {}
        self.marza_core = mc if mc.get("enabled") else None
        if self.marza_core:
            for kat in self.marza_core.get("wyklucz_kategorie", []):
                if kat not in self.kategorie:
                    raise ConfigError(f"config.yaml: marza_core.wyklucz_kategorie: '{kat}' "
                                      f"nie ma na liście 'kategorie'")
        # Kategorie emitowane przez reconcile MUSZĄ być na liście 'kategorie' - inaczej
        # koszt trafi na Dashboard, ale zniknie z zakładki "Koszty wg kategorii".
        kat_set = set(self.kategorie)
        if "Inne" not in kat_set:
            raise ConfigError("config.yaml: lista 'kategorie' musi zawierać 'Inne' "
                              "(kategoria zapasowa dla pozycji bez dopasowania)")
        if self.mod("wynagrodzenie_wlasciciela") is not None \
                and "Wynagrodzenie właściciela" not in kat_set:
            raise ConfigError("config.yaml: moduł wynagrodzenie_wlasciciela włączony, "
                              "ale brak kategorii 'Wynagrodzenie właściciela' na liście 'kategorie'")
        _stripe = self.mod("stripe")
        if _stripe is not None:
            kp = _stripe.get("kategoria_prowizji", "Prowizje płatnicze")
            if kp not in kat_set:
                raise ConfigError(f"config.yaml: moduł stripe: kategoria prowizji '{kp}' "
                                  f"nie ma na liście 'kategorie'")
        self.aliasy = {str(k).lower(): v
                       for k, v in (raw.get("aliasy_kontrahentow") or {}).items()}
        self.dostawcy_bez_vat = [str(x).lower() for x in (raw.get("dostawcy_bez_vat") or [])]
        nad = raw.get("nadpisania") or {}
        self.nadpisania_daty = nad.get("daty_faktur") or {}
        self.nadpisania_platnosci = nad.get("platnosci") or []
        self.statusy = STATUSY
        self.charakter_values = CHARAKTER
        self.stawki_vat = STAWKI_VAT
        self.przychody_headers = list(PRZYCHODY_HEADERS)
        self.koszty_headers = list(KOSZTY_HEADERS_BASE)
        if self.mod("charakter") is not None:
            self.koszty_headers.append("Charakter")
        self.koszty_headers.append("Notatki")
        self.data_dir = root / "data"
        self.months_dir = self.data_dir / "months"

    def mod(self, name):
        """Konfiguracja modułu albo None gdy wyłączony. `true` -> {}, lista -> {'lista': ...}."""
        v = self._moduly.get(name)
        if v is True:
            return {}
        if isinstance(v, dict) and v.get("enabled", True):
            return v
        if isinstance(v, list):
            return {"lista": v}
        return None


def load(start=None) -> Config:
    cfg = Config(find_root(start))
    cfg.months_dir.mkdir(parents=True, exist_ok=True)
    return cfg
