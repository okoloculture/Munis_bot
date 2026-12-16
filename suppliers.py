"""Каталог из нескольких поставщиков: по каждой позиции берётся самая низкая цена.

Каждый поставщик ведёт прайс в своём публичном канале. Бот читает их через
веб-превью t.me/s/, разбирает строки в предложения (offers.py), раскладывает
по категориям канала (catalog_rules.yaml) и по одинаковым позициям оставляет
самое дешёвое. Позиция — модель, память, цвет и регион: «17 256GB Black 🇮🇳»
и «17 256GB Black 🇺🇸» — разные позиции.

Результат — те же Category, что раньше строились из одного опта, со строками
вида «название флажок - цена»: наценка, таблицы и навигация работают как были.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

from catalog import Category, CategoryPart, normalize_key
from catalog_rules import Rule, classify
from offers import Offer, offer_key, parse_offer, series_of, storage_gb
from tme_scraper import ChannelMessage

log = logging.getLogger(__name__)

# Так прежний опт помечал пустую категорию; rich-таблица покажет «Цена по запросу».
EMPTY_MARKER = "Товары не найдены"


@dataclass(frozen=True)
class MergeStats:
    offers: int
    positions: int
    compared: int


def live_messages(
    messages: Iterable[ChannelMessage], *, fresh_days: int, now: datetime | None = None,
) -> list[ChannelMessage]:
    """Посты, цены из которых актуальны.

    Прайс поставщики ведут правкой одних и тех же постов, поэтому
    отредактированный пост живой, сколько бы ему ни было. Неотредактированный —
    новость или акция: его цены верим только первые fresh_days дней.
    """
    now = now or datetime.now(timezone.utc)
    border = now - timedelta(days=fresh_days)
    return [
        message for message in messages
        if message.edited or (message.posted_at is not None and message.posted_at >= border)
    ]


def collect_offers(
    supplier: str, messages: Iterable[ChannelMessage], rules: tuple[Rule, ...],
) -> list[tuple[str, Offer]]:
    """Все предложения поставщика, разложенные по категориям: [(категория, предложение)]."""
    result = []
    for message in messages:
        for line in message.text.split("\n"):
            offer = parse_offer(line, supplier)
            if offer is None:
                continue
            placed = classify(offer, rules)
            if placed is None:
                continue
            category, name = placed
            result.append((category, replace(offer, name=name)))
    return result


def cheapest(offers: Iterable[tuple[str, Offer]]) -> tuple[dict[str, list[Offer]], MergeStats]:
    """Оставить по каждой позиции самое дешёвое предложение.

    Возвращает {категория: [предложения]} и статистику: сколько позиций
    нашлось больше чем у одного поставщика.
    """
    best: dict[str, tuple[str, Offer]] = {}
    suppliers_by_key: dict[str, set[str]] = {}
    total = 0
    for category, offer in offers:
        total += 1
        key = offer_key(category, offer)
        suppliers_by_key.setdefault(key, set()).add(offer.supplier)
        current = best.get(key)
        if current is None or offer.price < current[1].price:
            best[key] = (category, offer)

    by_category: dict[str, list[Offer]] = {}
    for category, offer in best.values():
        by_category.setdefault(category, []).append(offer)
    compared = sum(1 for names in suppliers_by_key.values() if len(names) > 1)
    return by_category, MergeStats(offers=total, positions=len(best), compared=compared)


def _natural(text: str) -> list[object]:
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", text.casefold())]


def category_lines(offers: Sequence[Offer]) -> list[str]:
    """Строки категории: модели блоками, внутри — по памяти, затем по цвету и региону."""
    ordered = sorted(
        offers,
        key=lambda o: (_natural(series_of(o.name)), storage_gb(o.name), _natural(o.display)),
    )
    lines: list[str] = []
    previous = None
    for offer in ordered:
        series = series_of(offer.name).casefold()
        if previous is not None and series != previous:
            lines.append("")
        previous = series
        lines.append(f"{offer.display} - {offer.price}")
    return lines


def build_supplier_categories(
    offers_by_category: dict[str, list[Offer]], titles: Iterable[str],
) -> dict[str, Category]:
    """Category для каждой категории правил; пустая получает пометку «Товары не найдены».

    Пустую категорию важно отдать, а не пропустить: иначе в канале так и
    останется пост со старыми ценами.
    """
    categories: dict[str, Category] = {}
    for title in dict.fromkeys(titles):
        lines = category_lines(offers_by_category.get(title, [])) or [EMPTY_MARKER]
        part = CategoryPart(message_id=0, part_no=1, declared_total=1, lines=tuple(lines))
        categories[normalize_key(title)] = Category(title=title, key=normalize_key(title), parts=[part])
    return categories


def merge_suppliers(
    pages: dict[str, list[ChannelMessage]], rules: tuple[Rule, ...], *, fresh_days: int,
    now: datetime | None = None,
) -> dict[str, Category]:
    """Собрать каталог из прочитанных каналов поставщиков {канал: сообщения}."""
    offers: list[tuple[str, Offer]] = []
    for supplier, messages in pages.items():
        live = live_messages(messages, fresh_days=fresh_days, now=now)
        found = collect_offers(supplier, live, rules)
        log.info(
            "Поставщик @%s: постов %d (актуальных %d), позиций для каналов %d",
            supplier, len(messages), len(live), len(found),
        )
        offers.extend(found)

    by_category, stats = cheapest(offers)
    log.info(
        "Сведено: предложений %d -> позиций %d, у нескольких поставщиков %d",
        stats.offers, stats.positions, stats.compared,
    )
    return build_supplier_categories(by_category, (rule.category for rule in rules))
