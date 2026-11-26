"""Name layer: numerology, letter meanings, etymology.

Computes number-value, soul (vowels), personality (consonants) and
etymology from a known dictionary of Russian/Slavic/foreign names.
"""
from __future__ import annotations


def digit_sum(n: int) -> int:
    return sum(int(c) for c in str(abs(n)))


# Russian numerology letter table (Pythagorean / Cyrillic adaptation).
LETTER_VALUE = {
    "а": 1, "и": 1, "с": 1, "ъ": 1,
    "б": 2, "й": 2, "т": 2, "ы": 2,
    "в": 3, "к": 3, "у": 3, "ь": 3,
    "г": 4, "л": 4, "ф": 4, "э": 4,
    "д": 5, "м": 5, "х": 5, "ю": 5,
    "е": 6, "н": 6, "ц": 6, "я": 6,
    "ё": 7, "о": 7, "ч": 7,
    "ж": 8, "п": 8, "ш": 8,
    "з": 9, "р": 9, "щ": 9,
}

# Meaning of each letter (classic Russian letter symbolism).
LETTER_MEANING = {
    "а": ("начало, лидерство, активность", 80, 70, 65),
    "б": ("стабильность, упорство, дисциплина", 75, 60, 70),
    "в": ("творчество, общительность, импульс", 70, 70, 65),
    "г": ("рост, амбиции, энергия", 75, 65, 70),
    "д": ("инициатива, изобретательность, перемены", 75, 70, 65),
    "е": ("самовыражение, гибкость, эгоизм", 70, 70, 60),
    "ж": ("страсть, мощь, страдание", 80, 60, 70),
    "з": ("память, труд, опыт, сопротивление", 75, 60, 70),
    "и": ("романтика, идеализм, созерцание", 65, 75, 70),
    "й": ("интуиция, лёгкость, переключение", 70, 70, 60),
    "к": ("контроль, упорство, концентрация", 75, 60, 70),
    "л": ("логика, артистизм, уверенность", 70, 65, 75),
    "м": ("духовность, ответственность, красота", 70, 75, 65),
    "н": ("характер, природа, активность", 75, 65, 70),
    "о": ("выраженность, активность, эгоизм", 80, 65, 70),
    "п": ("энергия, творчество, успех", 80, 65, 75),
    "р": ("решительность, упорство, сила", 80, 60, 75),
    "с": ("сбор, накопление, контроль", 75, 60, 70),
    "т": ("дисциплина, труд, стабильность", 80, 60, 75),
    "у": ("творчество, общение, импульс", 70, 70, 65),
    "ф": ("энергия, талант, индивидуализм", 75, 70, 65),
    "х": ("характер, упорство, религия", 75, 65, 70),
    "ц": ("цель, точность, концентрация", 70, 65, 80),
    "ч": ("человек, интеллект, справедливость", 70, 70, 75),
    "ш": ("широта, масштаб, удача", 80, 65, 70),
    "щ": ("щепетильность, глубина, щедрость", 70, 70, 75),
    "ъ": ("жесткость, сила, отстранённость", 75, 55, 70),
    "ы": ("упорство, реализм, практичность", 80, 60, 75),
    "ь": ("мягкость, сглаженность, интуиция", 65, 75, 60),
    "э": ("эго, самовыражение, эксперимент", 75, 70, 65),
    "ю": ("юмор, мудрость, ответственность", 75, 70, 70),
    "я": ("явление, эго, лидерство", 80, 65, 70),
}

VOWELS = set("аеёиоуыэюя")


def parse_letters(name: str) -> dict:
    """Return letters table with value, meaning, and totals."""
    name_lower = name.lower().strip()
    letters = []
    for ch in name_lower:
        val = LETTER_VALUE.get(ch)
        if val is None:
            continue
        letters.append({"letter": ch, "value": val})
    return letters


def letter_stats(letters: list) -> dict:
    """Aggregate: total, soul, personality."""
    total = sum(l["value"] for l in letters)
    soul = sum(l["value"] for l in letters if l["letter"] in VOWELS)
    personality = sum(l["value"] for l in letters if l["letter"] not in VOWELS)
    return {
        "total": total,
        "soul": soul,
        "personality": personality,
        "total_r": digit_sum(total),
        "soul_r": digit_sum(soul),
        "personality_r": digit_sum(personality),
    }


def letter_meanings(letters: list) -> list:
    """Attach meaning to each letter."""
    out = []
    for l in letters:
        ch = l["letter"]
        desc = LETTER_MEANING.get(ch, ("—", 0, 0, 0))
        out.append({**l, "meaning": desc[0]})
    return out


# Etymology — a small dictionary of common names.
# Can be extended with any name.
ETYMOLOGY = {
    "валерий": ("лат. Valerius", "сильный, крепкий, здоровый"),
    "валентин": ("лат. Valentinus", "сильный, здоровый"),
    "дмитрий": ("греч. Demetrios", "посвящённый Деметре, богине земли"),
    "андрей": ("греч. Andreios", "мужественный, смелый"),
    "aleksandr": ("греч. Alexandros", "защитник людей"),
    "aleksandr": ("греч. Alexandros", "защитник людей"),
    "nikolay": ("греч. Nikolaos", "победа народа"),
    "sergey": ("лат. Sergius", "служитель, страж"),
    "mikhail": ("евр. Mikha'el", "кто как Бог"),
    "dmitry": ("греч. Demetrios", "посвящённый Деметре"),
}


def etymology(name: str) -> dict:
    key = name.lower().strip()
    if key in ETYMOLOGY:
        origin, meaning = ETYMOLOGY[key]
        return {"origin": origin, "meaning": meaning}
    # Fallback: search for substring matches
    for k, (origin, meaning) in ETYMOLOGY.items():
        if k[:3] in key or key[:3] in k:
            return {"origin": origin, "meaning": meaning}
    return {"origin": "неизвестно", "meaning": "информация отсутствует"}


def build(name: str) -> dict:
    letters = parse_letters(name)
    stats = letter_stats(letters)
    meanings = letter_meanings(letters)
    etym = etymology(name)
    return {
        "name": name,
        "letters": letters,
        "stats": stats,
        "meanings": meanings,
        "etymology": etym,
        "letter_count": len(letters),
    }
