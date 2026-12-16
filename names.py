"""Названия позиций для клиента: тип техники в начале, лишняя спецификация убрана.

Опт пишет так, как удобно оптовику: у айфонов нет слова iPhone («17e 256GB …»),
у макбуков впереди заводской код и полная конфигурация ядер
(«MHFD4 Neo Citrus A18 Pro (6/5/8/256)»). Розничному покупателю нужно
«MacBook Neo Citrus A18 Pro 8/256 (MHFD4)»: что это, какая память, а код —
в конце, для менеджера. Включается ключом tidy_names в конфиге канала.
"""

from __future__ import annotations

import re

# Заводской код Apple в начале строки и конфигурация в скобках в конце:
# CPU/GPU/RAM/SSD. Покупателю из неё нужны только память и накопитель.
_MAC_RE = re.compile(
    r"^(?P<code>[A-Z0-9]{5})\s+(?P<model>.+?)\s*"
    r"\((?:[^/()]+/){2}(?P<ram>[^/()]+)/(?P<ssd>[^/()]+)\)\s*$"
)

# Вид поставщиков: «MacBook MDHE4 Air 13 Midnight (M5, 16GB, 512GB) 2026»,
# «Air 13 Midnight (M4, 16GB, 1TB) Z1CY000YL». Код где угодно, в скобках чип, память, SSD.
_MAC_SPEC_RE = re.compile(
    r"\(\s*(?P<chip>[AM]\d+(?:\s+(?:Pro|Max|Ultra))?)\s*,\s*(?P<ram>\d+)\s*GB\s*,"
    r"\s*(?P<ssd>\d+)\s*(?P<unit>GB|TB)[^)]*\)",
    re.IGNORECASE,
)
_MAC_CODE_RE = re.compile(r"(?<![A-Z0-9])(?:M[A-Z0-9]{3}\d|Z[0-9][A-Z0-9]{7})(?:-[A-Z0-9]{9})?(?![A-Z0-9])")
_YEAR_RE = re.compile(r"\s(?:19|20)\d{2}\b")
_FLAG_RE = re.compile("[\U0001F1E6-\U0001F1FF]{2}")

# Категория -> тип техники, который ставится в начало названия, если его там нет.
# У брендовых категорий (Samsung, Xiaomi, Google…) тип и так есть в строке.
_TYPE_BY_CATEGORY = (
    ("iphone", "iPhone"),
    ("macbook", "MacBook"),
    ("ipad", "iPad"),
    ("watch", "Apple Watch"),
)


def product_type(category_title: str) -> str | None:
    """Тип техники для категории или None, если добавлять нечего."""
    lowered = category_title.casefold()
    # «Samsung Galaxy Watch» — не Apple Watch: у Samsung тип уже есть в строке.
    if "samsung" in lowered or "galaxy" in lowered:
        return None
    for marker, kind in _TYPE_BY_CATEGORY:
        if lowered.startswith(marker) or f" {marker}" in lowered:
            return kind
    return None


def _with_type(name: str, kind: str) -> str:
    # «Watch S11» уже говорит, что это часы: достраиваем до «Apple Watch S11»,
    # а не ставим тип второй раз.
    last_word = kind.split()[-1]
    if name.casefold().startswith(kind.casefold()):
        return name
    if name.casefold().startswith(last_word.casefold()):
        return f"{kind}{name[len(last_word):]}"
    return f"{kind} {name}"


def _tidy_supplier_mac(name: str) -> str:
    """«MacBook MDHE4 Air 13 Midnight (M5, 16GB, 512GB) 2026» -> «MacBook Air 13 Midnight M5 16/512 (MDHE4)»."""
    spec = _MAC_SPEC_RE.search(name)
    code = _MAC_CODE_RE.search(name)
    if not spec or not code:
        return name
    ssd = spec["ssd"] + ("TB" if spec["unit"].upper() == "TB" else "")
    rest = name[:spec.start()] + " " + name[spec.end():]
    rest = _MAC_CODE_RE.sub(" ", rest)
    rest = _YEAR_RE.sub(" ", rest)
    flags = "".join(_FLAG_RE.findall(rest))
    rest = " ".join(_FLAG_RE.sub(" ", rest).split())
    return f"{rest} {spec['chip']} {spec['ram']}/{ssd} ({code.group(0)}) {flags}".strip()


def tidy_name(category_title: str, name: str) -> str:
    """Привести название позиции к виду «Тип Модель … Память (Код)»."""
    mac = _MAC_RE.match(name)
    if mac:
        name = f"{mac['model']} {mac['ram']}/{mac['ssd']} ({mac['code']})"
    elif "macbook" in category_title.casefold():
        name = _tidy_supplier_mac(name)

    kind = product_type(category_title)
    return _with_type(name, kind) if kind else name
