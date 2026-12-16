import pytest

from offers import Offer, apple_code, offer_key, parse_offer, series_of, storage_gb


@pytest.mark.parametrize(("line", "name", "region", "price"), [
    ("🇷🇺Honor Turbo 8/256 green - 22,800", "Honor Turbo 8/256 green", "🇷🇺", 22800),
    ("S26 Ultra 12/256 Black 🇦🇪84000", "S26 Ultra 12/256 Black", "🇦🇪", 84000),
    ("🇬🇹S26 Ultra 12/512 Black-96800", "S26 Ultra 12/512 Black", "🇬🇹", 96800),
    ("🇷🇺 Яндекс Станция Миди Black — 14 500*", "Яндекс Станция Миди Black", "🇷🇺", 14500),
    ("🇪🇺Poco F9 Pro 12/512 Black - 54.100", "Poco F9 Pro 12/512 Black", "🇪🇺", 54100),
    ("MacBook MDHE4 Air 13 Midnight (M5, 16GB, 512GB) 2026 101800",
     "MacBook MDHE4 Air 13 Midnight (M5, 16GB, 512GB) 2026", "", 101800),
    ("⌚️Watch Ultra 47mm Silver-26000", "Watch Ultra 47mm Silver", "", 26000),
    ("🇸🇬 [Z1MK0011R] Pro 14 M5 Pro Max (18c CPU/40c GPU/128/8Tb) Silver Рус 🔌 — 878000",
     "[Z1MK0011R] Pro 14 M5 Pro Max (18c CPU/40c GPU/128/8Tb) Silver Рус", "🇸🇬", 878000),
])
def test_parse_offer_reads_every_supplier_format(line, name, region, price):
    offer = parse_offer(line)
    assert (offer.name, offer.region, offer.price) == (name, region, price)


@pytest.mark.parametrize("line", [
    "Блок 5w 1A Usb -по запросу",
    "17/12/2026",
    "iPhone: 17",
    " 🛡 +1 месяц -1.000 НОВИНКА",
    "Pixel 11",
    "Ray Ban Meta Wayfarer GEN2 M-29500 extra",
])
def test_parse_offer_skips_lines_without_trailing_price(line):
    assert parse_offer(line) is None


def test_parse_offer_ignores_tiny_numbers():
    assert parse_offer("🛡 +6 месяцев-500") is None


def test_same_position_from_different_suppliers_shares_key():
    a = Offer(name="Galaxy S25 FE 8/256 JetBlack", region="🇮🇳", price=1)
    b = Offer(name="Galaxy S25 FE 8/256 Jet Black", region="🇮🇳", price=2)
    assert offer_key("Samsung", a) == offer_key("Samsung", b)


def test_region_makes_a_different_position():
    a = Offer(name="17 256GB Black", region="🇮🇳", price=1)
    b = Offer(name="17 256GB Black", region="🇺🇸", price=1)
    assert offer_key("iPhone 17", a) != offer_key("iPhone 17", b)


def test_apple_code_decides_the_position():
    a = Offer(name="MacBook MDHE4 Air 13 Midnight (M5, 16GB, 512GB) 2026", region="", price=1)
    b = Offer(name="MacBook Air 13 Midnight M5 16/512 MDHE4", region="", price=1)
    assert apple_code(a.name) == "MDHE4"
    assert offer_key("MacBook", a) == offer_key("MacBook", b)


@pytest.mark.parametrize(("name", "gb"), [
    ("17 Pro 256GB Blue", 256),
    ("Galaxy S26 Ultra 16/1TB Black", 1024),
    ("Google Pixel 11 512 Obsidian", 512),
    ("iPad Air 11 (M2) 2024 1Tb LTE Blue", 1024),
    ("MacBook Air 13 (M5, 16GB, 512GB) 2026", 512),
    ("AirPods 4 ANC", 0),
])
def test_storage_gb(name, gb):
    assert storage_gb(name) == gb


def test_series_of_drops_memory_and_open_brackets():
    assert series_of("17 Pro 256GB Blue") == "17 Pro"
    assert series_of("MacBook MDH74 Air 13 Silver (M5, 16GB, 512GB)") == "MacBook Air 13 Silver"
