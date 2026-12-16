"""Разбор строки прайса поставщика в предложение: название, регион, цена.

Поставщики пишут каждый по-своему:
  «🇷🇺Honor Turbo 8/256 green - 22,800»
  «S26 Ultra 12/256 Black 🇦🇪84000»
  «🇬🇹S26 Ultra 12/512 Black-96800»
  «🇷🇺 Яндекс Станция Миди Black — 14 500*»
  «MacBook MDHE4 Air 13 Midnight (M5, 16GB, 512GB) 2026 101800»
Общее у всех одно: цена — последнее число строки, регион — флажок.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Флажок страны — пара символов-регионов (🇷🇺 = U+1F1F7 U+1F1FA).
_FLAG_RE = re.compile("[\U0001F1E6-\U0001F1FF]{2}")
# Цена в конце строки: «22,800», «28.300», «14 500», «101800», за ней может быть «*» или «₽».
# Разделитель тысяч — ровно три цифры после него, поэтому «2026 101800» даёт 101800.
_PRICE_RE = re.compile(
    r"(?<![\d/,.])(?P<price>\d{1,3}(?:[ .,]\d{3})+|\d{3,7})"
    r"\s*\*?\s*(?:₽|руб\.?|р\.)?\s*\*?\s*$",
    re.IGNORECASE,
)
# Что остаётся между названием и ценой: «-», «—», «:».
_TAIL_RE = re.compile(r"[\s\-–—:=]+$")
# Эмодзи, маркеры и пробелы перед названием: «⌚️», «🎧», «❤️», «💻 ».
_LEAD_RE = re.compile(r"^[^\w\[(]+")
# Эмодзи после названия: «… Silver Рус 🔌». «)» и «+» (Pro+) — часть названия.
_TRAIL_RE = re.compile(r"[^\w)\]+]+$")
_SPACES_RE = re.compile(r"\s+")
_MIN_PRICE = 1000

# Заводской код Apple: MDHE4, MEH94, MWW43, Z1CY000YL.
_APPLE_CODE_RE = re.compile(r"(?<![A-Z0-9])(M[A-Z0-9]{3}\d|Z[0-9][A-Z0-9]{7})(?![A-Z0-9])")
# Память: «256GB», «1TB», «8/256», «16/1TB», «256 ГБ», голое «128».
# Голое число считается памятью, только если это типовой объём: «2024» — год, «11» — модель.
_STORAGE_RE = re.compile(
    r"(?<![\w/])(?:\d{1,2}/)?(?P<size>\d{1,4})\s*(?P<unit>gb|tb|гб|тб)(?!\w)"
    r"|(?<![\w/])\d{1,2}/(?P<slash>\d{2,4})(?P<slash_unit>tb)?(?![\w/])"
    r"|(?<![\w/.,])(?P<bare>64|128|256|512)(?![\w/.,])",
    re.IGNORECASE,
)
# Слова, которые одни поставщики пишут, а другие нет: на сравнение не влияют.
_NOISE_WORDS = {"apple", "samsung", "google", "iphone", "galaxy", "xiaomi", "huawei", "honor"}


@dataclass(frozen=True)
class Offer:
    """Предложение поставщика: одна позиция прайса."""

    name: str
    region: str
    price: int
    supplier: str = ""

    @property
    def display(self) -> str:
        return f"{self.name} {self.region}".strip()


def parse_offer(line: str, supplier: str = "") -> Offer | None:
    """Разобрать строку прайса. None — строка не товарная или без цены."""
    flags = _FLAG_RE.findall(line)
    text = _FLAG_RE.sub(" ", line)
    text = text.replace(" ", " ").replace("​", "")

    match = _PRICE_RE.search(text)
    if not match:
        return None
    price = int(re.sub(r"\D", "", match.group("price")))
    if price < _MIN_PRICE:
        return None

    name = _TAIL_RE.sub("", text[:match.start()])
    name = _LEAD_RE.sub("", name)
    name = _TRAIL_RE.sub("", name)
    name = _SPACES_RE.sub(" ", name).strip()
    if not name or not re.search(r"[^\W\d_]", name):
        return None

    region = "".join(dict.fromkeys(flags))
    return Offer(name=name, region=region, price=price, supplier=supplier)


def apple_code(name: str) -> str | None:
    """Заводской код Apple из названия, если он там есть."""
    match = _APPLE_CODE_RE.search(name)
    return match.group(1) if match else None


def storage_gb(name: str) -> int:
    """Объём накопителя в ГБ для сортировки: «8/256» -> 256, «1TB» -> 1024; нет — 0.

    Берётся наибольшее из найденного: у макбуков «16GB, 512GB» — сначала память.
    """
    sizes = [0]
    for match in _STORAGE_RE.finditer(name):
        if match.group("size"):
            tb = match.group("unit").casefold() in ("tb", "тб")
            sizes.append(int(match.group("size")) * (1024 if tb else 1))
        elif match.group("slash"):
            sizes.append(int(match.group("slash")) * (1024 if match.group("slash_unit") else 1))
        else:
            sizes.append(int(match.group("bare")))
    return max(sizes)


def series_of(name: str) -> str:
    """Название до памяти: «17 Pro 256GB Blue» -> «17 Pro». По нему строки идут блоками."""
    head = _APPLE_CODE_RE.sub("", name)
    match = _STORAGE_RE.search(head)
    head = head[:match.start()] if match else head
    # «MacBook Air 13 Midnight (M5, 16GB…» -> без незакрытой скобки
    head = re.sub(r"\s*\([^)]*$", "", head)
    return " ".join(head.split()).strip(" -,")


def offer_key(category: str, offer: Offer) -> str:
    """Ключ позиции для сравнения цен между поставщиками.

    Одна позиция — та же категория, модель, память, цвет и тот же регион.
    Если есть заводской код Apple, позицию определяет он.
    """
    code = apple_code(offer.name)
    if code:
        body = code.casefold()
    else:
        text = offer.name.casefold().replace("ё", "е")
        text = re.sub(r"wi[\-‑ ]?fi", "wifi", text)
        text = re.sub(r"(\d)\s*(?:gb|гб)\b", r"\1", text)
        text = re.sub(r"(\d)\s*(?:tb|тб)\b", r"\1tb", text)
        words = [w for w in re.split(r"[\s()\[\],]+", text) if w and w not in _NOISE_WORDS]
        body = re.sub(r"[^\w/+]", "", "".join(words))
    return f"{category.casefold()}|{body}|{offer.region}"
