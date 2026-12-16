"""Правила раскладки позиций поставщиков по категориям канала (catalog_rules.yaml)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from offers import Offer

# «[Z1MK0011R] Pro 14 …» -> «Z1MK0011R Pro 14 …»: квадратные скобки вокруг кода лишние.
_BRACKETED_CODE_RE = re.compile(r"\[(\w+)\]")
# Слова строчными у части поставщиков («pura 90s», «black»): в таблице — с заглавной.
_LOWER_WORD_RE = re.compile(r"(?<![\w/+-])([a-z])([a-z]{2,})\b")
_KEEP_LOWER = {"mm", "with", "and", "for", "lte", "gps"}


def _capitalize(name: str) -> str:
    def fix(match: re.Match[str]) -> str:
        word = match.group(0)
        return word if word in _KEEP_LOWER else word[0].upper() + word[1:]
    return _LOWER_WORD_RE.sub(fix, name)


class RulesError(ValueError):
    """Файл правил задан некорректно."""


@dataclass(frozen=True)
class Rule:
    category: str
    match: re.Pattern[str]
    strip: re.Pattern[str] | None = None
    prefix: str = ""

    def display(self, name: str) -> str:
        """Название в общем для всех поставщиков виде."""
        name = _BRACKETED_CODE_RE.sub(r"\1", name)
        if self.strip is not None:
            name = self.strip.sub("", name, count=1).strip()
        if self.prefix and not name.casefold().startswith(self.prefix.strip().casefold()):
            name = f"{self.prefix}{name}"
        return _capitalize(name)


def _compile(pattern: object, where: str) -> re.Pattern[str]:
    if not isinstance(pattern, str) or not pattern:
        raise RulesError(f"{where}: нужна непустая строка")
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise RulesError(f"{where}: некорректный шаблон: {exc}") from exc


def parse_rules(raw: object) -> tuple[Rule, ...]:
    if not isinstance(raw, list) or not raw:
        raise RulesError("Правила категорий должны быть непустым списком")
    rules = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise RulesError(f"Правило {index}: нужен словарь {{category, match}}")
        category = item.get("category")
        if not isinstance(category, str) or not category.strip():
            raise RulesError(f"Правило {index}: нужен непустой 'category'")
        strip = item.get("strip")
        prefix = item.get("prefix") or ""
        if not isinstance(prefix, str):
            raise RulesError(f"Правило {index}: 'prefix' должен быть строкой")
        rules.append(Rule(
            category=category.strip(),
            match=_compile(item.get("match"), f"Правило {index} ({category}).match"),
            strip=_compile(strip, f"Правило {index} ({category}).strip") if strip else None,
            prefix=prefix,
        ))
    return tuple(rules)


def load_rules(path: Path) -> tuple[Rule, ...]:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RulesError(f"Не удалось прочитать правила категорий {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise RulesError(f"Ошибка YAML в {path}: {exc}") from exc
    return parse_rules(raw)


def classify(offer: Offer, rules: tuple[Rule, ...]) -> tuple[str, str] | None:
    """(категория, название в общем виде) или None, если позиция каналам не нужна."""
    for rule in rules:
        if rule.match.search(offer.name):
            return rule.category, rule.display(offer.name)
    return None
