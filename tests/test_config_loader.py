import pytest
import yaml


def test_load_and_derived(testowo):
    import config_loader
    cfg = config_loader.load()
    assert cfg.firma["nazwa"] == "Testowo Sp. z o.o."
    assert cfg.rok == 2026 and cfg.months[0] == "2026-01" and len(cfg.months) == 12
    assert cfg.subkonta == ["PLN", "EUR", "PLN-VAT"]
    assert cfg.domyslny_vat_pct == 23
    assert cfg.mod("charakter") == {}
    assert cfg.mod("stripe")["klienci"] == ["Klient Zagraniczny FZ-LLC"]
    assert cfg.mod("kategorie_prywatne") == {"lista": ["Zdrowie"]}
    assert "Charakter" in cfg.koszty_headers
    assert cfg.koszty_headers[-1] == "Notatki"
    assert cfg.months_dir.is_dir()


def test_charakter_off_removes_column(testowo):
    import config_loader
    p = testowo / "config.yaml"
    d = yaml.safe_load(p.read_text())
    d["moduly"]["charakter"] = False
    p.write_text(yaml.safe_dump(d, allow_unicode=True))
    cfg = config_loader.load()
    assert "Charakter" not in cfg.koszty_headers
    assert cfg.mod("charakter") is None


def test_missing_required_field(testowo):
    import config_loader
    p = testowo / "config.yaml"
    d = yaml.safe_load(p.read_text())
    del d["firma"]["nip"]
    p.write_text(yaml.safe_dump(d, allow_unicode=True))
    with pytest.raises(config_loader.ConfigError):
        config_loader.load()


def test_fraza_kategorii_spoza_listy(testowo):
    import config_loader
    p = testowo / "config.yaml"
    d = yaml.safe_load(p.read_text())
    d["frazy_kategorii"]["cosik"] = "Nieistniejąca kategoria"
    p.write_text(yaml.safe_dump(d, allow_unicode=True))
    with pytest.raises(config_loader.ConfigError):
        config_loader.load()


def test_brak_kategorii_inne(testowo):
    """Bug G: 'Inne' (kategoria zapasowa reconcile) musi być na liście."""
    import config_loader
    p = testowo / "config.yaml"
    d = yaml.safe_load(p.read_text())
    d["kategorie"] = [k for k in d["kategorie"] if k != "Inne"]
    p.write_text(yaml.safe_dump(d, allow_unicode=True))
    with pytest.raises(config_loader.ConfigError):
        config_loader.load()


def test_wynagrodzenie_kategoria_wymagana(testowo):
    """Bug G: moduł wynagrodzenia wymaga kategorii 'Wynagrodzenie właściciela'."""
    import config_loader
    p = testowo / "config.yaml"
    d = yaml.safe_load(p.read_text())
    d["kategorie"] = [k for k in d["kategorie"] if k != "Wynagrodzenie właściciela"]
    p.write_text(yaml.safe_dump(d, allow_unicode=True))
    with pytest.raises(config_loader.ConfigError):
        config_loader.load()
