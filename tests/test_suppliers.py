from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from catalog import normalize_key
from catalog_rules import RulesError, classify, load_rules, parse_rules
from offers import parse_offer
from suppliers import EMPTY_MARKER, live_messages, merge_suppliers
from tme_scraper import ChannelMessage

RULES = load_rules(Path(__file__).resolve().parent.parent / "catalog_rules.yaml")
NOW = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)


def msg(mid: int, text: str, *, edited: bool = True, age_days: int = 30) -> ChannelMessage:
    return ChannelMessage(
        message_id=mid, text=text, edited=edited, posted_at=NOW - timedelta(days=age_days),
    )


def place(line: str) -> tuple[str, str] | None:
    offer = parse_offer(line)
    return classify(offer, RULES) if offer else None


@pytest.mark.parametrize(("line", "category", "name"), [
    ("🇮🇳 17e 256GB Black - 65000", "iPhone 17e \\ 17", "17e 256GB Black"),
    ("🇯🇵18 Pro Max 256GB Silver - 120000", "iPhone 18 Pro Max", "18 Pro Max 256GB Silver"),
    ("S26 Ultra 12/256 Black 🇦🇪84000", "Samsung", "Galaxy S26 Ultra 12/256 Black"),
    ("⌚️Watch Ultra 47mm Silver-26000", "Samsung", "Galaxy Watch Ultra 47mm Silver"),
    ("Apple Watch Ultra 3 49 Black MF1H4 56300", "Ultra Watch", "Watch Ultra 3 49 Black MF1H4"),
    ("🇷🇺Pura 90s Pro Max 12/256 Pink Gold-62500", "Huawei", "Huawei Pura 90s Pro Max 12/256 Pink Gold"),
    ("🇪🇺Note 17 Pro Max 5G 8/512 Purple-34500", "Xiaomi", "Redmi Note 17 Pro Max 5G 8/512 Purple"),
    ("🇷🇺Honor Turbo 8/256 green - 22,800", "Honor", "Honor Turbo 8/256 Green"),
    ("🇮🇳 Air 13 Midnight (M4, 16GB, 1TB) Z1CY000YL — 148.500", "MacBook Neo \\ Air",
     "MacBook Air 13 Midnight (M4, 16GB, 1TB) Z1CY000YL"),
    ("iPad mini 8 128GB Midnight WI-FI MJ6F4 63300", "iPad Mini \\ 10 \\ 11",
     "iPad Mini 8 128GB Midnight WI-FI MJ6F4"),
])
def test_rules_place_supplier_lines(line, category, name):
    assert place(line) == (category, name)


@pytest.mark.parametrize("line", [
    " 🛡 +12 месяцев -10.000",
    "Champion LM4222 18800",
    "Xiaomi Robot Vacuum X20 25000",
    "AirPods 4 Левое ухо - 4500",
    "MacBook Pro 16 Leather Sleeve - 20000",
    "🇷🇺Tecno Spark Go 3 3/64 black - 9,400",
])
def test_rules_drop_lines_channels_do_not_sell(line):
    assert place(line) is None


def test_invalid_rules_are_reported():
    with pytest.raises(RulesError):
        parse_rules([{"category": "X", "match": "("}])


def test_old_untouched_posts_are_not_trusted():
    messages = [
        msg(1, "catalog", edited=True, age_days=300),
        msg(2, "old promo", edited=False, age_days=30),
        msg(3, "fresh promo", edited=False, age_days=1),
    ]
    assert [m.message_id for m in live_messages(messages, fresh_days=3, now=NOW)] == [1, 3]


def test_merge_keeps_cheapest_per_position_and_region():
    pages = {
        "a": [msg(1, "🇮🇳 17 256GB Black - 73400\n🇺🇸 17 256GB Black - 70000")],
        "b": [msg(5, "🇮🇳iPhone 17 256GB Black-72000\n🇮🇳 17 512GB Black - 90000")],
    }
    categories = merge_suppliers(pages, RULES, fresh_days=3, now=NOW)
    lines = categories[normalize_key("iPhone 17e \\ 17")].lines
    assert lines == [
        "17 256GB Black 🇮🇳 - 72000",
        "17 256GB Black 🇺🇸 - 70000",
        "17 512GB Black 🇮🇳 - 90000",
    ]


def test_categories_without_offers_are_marked_empty():
    categories = merge_suppliers({"a": [msg(1, "🇮🇳 17 256GB Black - 73400")]}, RULES, fresh_days=3, now=NOW)
    assert categories[normalize_key("iPhone 13")].lines == [EMPTY_MARKER]


def test_models_go_in_blocks():
    pages = {"a": [msg(1, "🇮🇳 17 256GB Black - 1000\n🇮🇳 17e 256GB Black - 2000\n🇮🇳 17 512GB Black - 3000")]}
    lines = merge_suppliers(pages, RULES, fresh_days=3, now=NOW)[normalize_key("iPhone 17e \\ 17")].lines
    assert lines == ["17 256GB Black 🇮🇳 - 1000", "17 512GB Black 🇮🇳 - 3000", "", "17e 256GB Black 🇮🇳 - 2000"]
