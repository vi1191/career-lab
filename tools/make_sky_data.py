"""Builds data/sky_stars.json and data/sky_lines.json for the Космос tab.

Why a generator instead of a hand-typed table: the whole point of the space
view is that the sky is the real one. Typing a few hundred RA/Dec pairs by
hand would put stars in the wrong places, and a wrong sky is worse than no
sky at all. So the numbers come from published catalogues and are only
reshaped here:

  * positions, magnitudes and B-V colours — d3-celestial "stars.6.json"
    (Yale Bright Star / Hipparcos derivatives);
  * proper names, Bayer designations and constellation membership —
    d3-celestial "starnames.json";
  * constellation figures — d3-celestial "constellations.lines.json",
    whose vertices are the actual star positions.

Sources are CC-BY 4.0 / public-data licensed; see THIRD_PARTY_NOTICES.md.

Usage (needs the raw files in C:\\Temp\\sky, see README):
    python tools/make_sky_data.py
"""
from __future__ import annotations

import json
import math
import os
import sys

RAW = os.environ.get("SKY_RAW", r"C:\Temp\sky")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data")

# Magnitude cut. 4.6 keeps a sky that looks like a moonless city-suburb sky
# without pushing the browser past a thousand sprites.
MAG_LIMIT = 4.6

# Constellation figures we ship. Everything the zodiac passes through (the
# console highlights them), plus the figures a Moscow observer actually knows.
KEEP = [
    # zodiac band
    "Ari", "Tau", "Gem", "Cnc", "Leo", "Vir", "Lib", "Sco", "Oph", "Sgr",
    "Cap", "Aqr", "Psc",
    # famous northern sky
    "Ori", "CMa", "CMi", "UMa", "UMi", "Cas", "Cyg", "Lyr", "Aql", "Boo",
    "Aur", "Per", "And", "Peg", "Cep", "Dra", "CrB", "Her", "Gru", "Pav",
    "Lac", "Vul", "Del", "Tri", "Lep", "Mon", "Hya", "Cnc", "Sex", "Peg",
]

RU = {
    "Ari": "Овен", "Tau": "Телец", "Gem": "Близнецы", "Cnc": "Рак",
    "Leo": "Лев", "Vir": "Дева", "Lib": "Весы", "Sco": "Скорпион",
    "Oph": "Змееносец", "Sgr": "Стрелец", "Cap": "Козерог",
    "Aqr": "Водолей", "Psc": "Рыбы", "Ori": "Орион",
    "CMa": "Большой Пёс", "CMi": "Малый Пёс",
    "UMa": "Большая Медведица", "UMi": "Малая Медведица",
    "Cas": "Кассиопея", "Cyg": "Лебедь", "Lyr": "Лира",
    "Aql": "Орёл", "Boo": "Волопас", "Aur": "Возничий",
    "Per": "Персей", "And": "Андромеда", "Peg": "Пегас",
    "Cep": "Цефей", "Dra": "Дракон", "CrB": "Северная Корона",
    "Her": "Геркулес", "Gru": "Журавль", "Pav": "Павлин",
    "Lac": "Ящерица", "Vul": "Лисичка", "Del": "Дельфин",
    "Tri": "Треугольник", "Lep": "Заяц", "Mon": "Единорог",
    "Hya": "Гидра", "Sex": "Секстант", "Sge": "Стрела",
    "Cet": "Кит", "Eri": "Эридан", "Phe": "Феникс",
    "PsA": "Южная Рыба", "Aur2": "", "Cen": "Центавр",
    "Car": "Киль", "Vel": "Паруса", "Cru": "Южный Крест",
    "Crv": "Ворон", "Com": "Волосы Вероники", "CVn": "Гончие Псы",
    "LMi": "Малый Лев", "Lyn": "Рысь", "Lup": "Волк",
    "Nor": "Наугольник", "Cra": "Южная Корона", "TrA": "Южный Треугольник",
    "Ara": "Жертвенник", "Cir": "Циркуль", "Pup": "Корма",
    "Pyx": "Компас", "Col": "Голубь", "Dor": "Золотая Рыба",
    "Vol": "Летучая Рыба", "Mus": "Муха", "Hyi": "Южная Гидра",
    "Ret": "Сетка", "Cae": "Резец", "For": "Печь", "Hor": "Часы",
    "Tel": "Телескоп", "Pic": "Живописец", "Scl": "Скульптор",
    "Sct": "Щит", "Ser": "Змея", "Equ": "Конская Голова",
    "Ind": "Индеец", "Oct": "Октант", "Aps": "Райская Птица",
    "Cha": "Хамелеон", "Tuc": "Тукан", "Ant": "Насос",
    "Cam": "Жираф", "CrA": "Южная Корона",
}

# Genitive case, so "alpha Orionis" reads as Russian rather than as a label.
RU_GEN = {
    "Ari": "Овна", "Tau": "Тельца", "Gem": "Близнецов", "Cnc": "Рака",
    "Leo": "Льва", "Vir": "Девы", "Lib": "Весов", "Sco": "Скорпиона",
    "Oph": "Змееносца", "Sgr": "Стрельца", "Cap": "Козерога",
    "Aqr": "Водолея", "Psc": "Рыб", "Ori": "Ориона",
    "CMa": "Большого Пса", "CMi": "Малого Пса",
    "UMa": "Большой Медведицы", "UMi": "Малой Медведицы",
    "Cas": "Кассиопеи", "Cyg": "Лебедя", "Lyr": "Лиры",
    "Aql": "Орла", "Boo": "Волопаса", "Aur": "Возничего",
    "Per": "Персея", "And": "Андромеды", "Peg": "Пегаса",
    "Cep": "Цефея", "Dra": "Дракона", "CrB": "Северной Короны",
    "Her": "Геркулеса", "Gru": "Журавля", "Pav": "Павлина",
    "Lac": "Ящерицы", "Vul": "Лисички", "Del": "Дельфина",
    "Tri": "Треугольника", "Lep": "Зайца", "Mon": "Единорога",
    "Hya": "Гидры", "Sex": "Секстанта", "Sge": "Стрелы",
    "Cet": "Кита", "Eri": "Эридана", "Phe": "Феникса",
    "PsA": "Южной Рыбы", "Cen": "Центавра", "Car": "Киля",
    "Vel": "Парусов", "Cru": "Южного Креста", "Crv": "Ворона",
    "Com": "Волос Вероники", "CVn": "Гончих Псов",
    "LMi": "Малого Льва", "Lyn": "Рыси", "Lup": "Волка",
    "Nor": "Наугольника", "Cra": "Южной Короны",
    "TrA": "Южного Треугольника", "Ara": "Жертвенника",
    "Cir": "Циркуля", "Pup": "Кормы", "Pyx": "Компаса",
    "Col": "Голубя", "Dor": "Золотой Рыбы", "Vol": "Летучей Рыбы",
    "Mus": "Мухи", "Hyi": "Южной Гидры", "Ret": "Сетки",
    "Cae": "Резца", "For": "Печи", "Hor": "Часов",
    "Tel": "Телескопа", "Pic": "Живописца", "Scl": "Скульптора",
    "Sct": "Щита", "Ser": "Змеи", "Equ": "Конской Головы",
    "Ind": "Индейца", "Oct": "Октанта", "Aps": "Райской Птицы",
    "Cha": "Хамелеона", "Tuc": "Тукана", "Ant": "Насоса",
    "Cam": "Жирафа",
}

# Proper names in Russian. Only names a person can meet in a book or a planetarium
# app are translated; everything else falls back to «α Ориона», which is honest
# and unambiguous.
RU_NAME = {
    'Acamar': 'Акамар',
    'Achernar': 'Ахернар',
    'Acrab': 'Акраб',
    'Acrux': 'Акрукс',
    'Acubens': 'Акубенс',
    'Adhafera': 'Адафера',
    'Adhara': 'Адара',
    'Adhil': 'Адхиль',
    'Ain': 'Аин',
    'Albaldah': 'Альбалда',
    'Albali': 'Альбали',
    'Albireo': 'Альбирео',
    'Alchiba': 'Альчия',
    'Alcyone': 'Альциона',
    'Aldebaran': 'Альдебаран',
    'Aldib': 'Алиди',
    'Algedi': 'Альгети',
    'Algenib': 'Альгениб',
    'Algieba': 'Альгиеба',
    'Algol': 'Мирфак Альголя',
    'Algorab': 'Алгораб',
    'Alhena': 'Альгена',
    'Alioth': 'Алиот',
    'Alkaid': 'Алкаид',
    'Almach': 'Альмаах',
    'Alnasl': 'Алнасл',
    'Alnilam': 'Альнилам',
    'Alnitak': 'Альнитак',
    'Alniyat': 'Альният',
    'Alphard': 'Альфард',
    'Alphecca': 'Альфекка',
    'Alpheratz': 'Альферрац',
    'Alrescha': 'Альриша',
    'Alrischa': 'Альриша',
    'Alsephina': 'Альсепина',
    'Alshain': 'Альшейн',
    'Altair': 'Альтаир',
    'Alula': 'Алула',
    'Alwaid': 'Альваид',
    'Alzirr': 'Альрир',
    'Antares': 'Антарес',
    'Aornan': 'Аорнан',
    'Arcturus': 'Арктур',
    'Arneb': 'Арнеб',
    'Ascella': 'Аселя',
    'Asellus Australis': 'Аксобиль',
    'Aspidiske': 'Аспидиске',
    'Atik': 'Атик',
    'Atlas': 'Атлас',
    'Auva': 'Аува',
    'Avior': 'Авиор',
    'Baten Kaitos': 'Батен Кайтос',
    'Beid': 'Бейд',
    'Bellatrix': 'Беллатрикс',
    'Betelgeuse': 'Бетельгейзе',
    'Canopus': 'Канопус',
    'Capella': 'Капелла',
    'Caph': 'Каф',
    'Castor': 'Кастор',
    'Cebalrai': 'Цебалрай',
    'Celaeno': 'Келено',
    'Chertan': 'Чертан',
    'Cujam': 'Куджам',
    'Cursa': 'Курса',
    'Dabih': 'Даби',
    'Deneb': 'Денеб',
    'Deneb Algedi': 'Денеб Альгеди',
    'Deneb Cygni': 'Денеб',
    'Deneb Kaitos': 'Денеб Кайтос',
    'Denebola': 'Денебола',
    'Diadem': 'Диома',
    'Diphda': 'Дифда',
    'Dschubba': 'Джуфба',
    'Dubhe': 'Дубхе',
    'Edasich': 'Эдзич',
    'Electra': 'Электра',
    'Elnath': 'Эльнат',
    'Eta Leo': 'Эта Льва',
    'Fomalhaut': 'Фомальгаут',
    'Fumalsamakah': 'Фумальсамака',
    'Gacrux': 'Гакрукс',
    'Giedi': 'Геди',
    'Gienah': 'Дженба',
    'Gorgonea Tertia': 'Горгона',
    'Hadar': 'Ахмар',
    'Hamal': 'Хамаль',
    'Han': 'Хан',
    'Hyadum': 'Гиада',
    'Izar': 'Изар',
    'Kang': 'Канг',
    'Kaus Australis': 'Каус Австралис',
    'Kaus Media': 'Каус Медиа',
    'Keid': 'Кейд',
    'Khambalia': 'Хамбалия',
    'Kochab': 'Коцаб',
    'Kornephoros': 'Корнефор',
    'Kraz': 'Краз',
    'Lesath': 'Лесат',
    'Luyten': 'Лейтен',
    'Maasym': 'Маасим',
    'Maia': 'Майя',
    'Marfik': 'Марфик',
    'Markab': 'Маркаб',
    'Markeb': 'Маркеб',
    'Mebsuta': 'Мebсута',
    'Megrez': 'Мегрец',
    'Meissa': 'Мейсса',
    'Menkar': 'Менкар',
    'Menkib': 'Менкиб',
    'Merak': 'Мерак',
    'Merope': 'Меропа',
    'Mesarthim': 'Месартим',
    'Miaplacidus': 'Миаплацид',
    'Mimosa': 'Мимоза',
    'Minelauva': 'Минелаува',
    'Minkar': 'Минкар',
    'Mira': 'Мира',
    'Mirach': 'Мирах',
    'Mirfak': 'Мирфак',
    'Mirzam': 'Мирзам',
    'Mizar': 'Мицар',
    'Nashira': 'Нашира',
    'Navi': 'Нави',
    'Nekkar': 'Неккар',
    'Nihal': 'Нихаль',
    'Nunki': 'Нунки',
    'Nusakan': 'Нушкан',
    'Phecda': 'Фекда',
    'Pherkad': 'Феркад',
    'Pleione': 'Плеиона',
    'Polaris': 'Полярная звезда',
    'Pollux': 'Поллукс',
    'Porrima': 'Поррима',
    'Procyon': 'Процион',
    'Propus': 'Пропус',
    'Raja': 'Раджа',
    'Rana': 'Рана',
    'Rasalas': 'Расалас',
    'Rasalgethi': 'Расальгетти',
    'Rasalhague': 'Расальхаге',
    'Regor': 'Регор',
    'Regulus': 'Регул',
    'Revati': 'Ревати',
    'Rigel': 'Ригель',
    'Rigil Kentaurus': 'Альфа Центавра',
    'Ruchbah': 'Рухба',
    'Sabik': 'Сабик',
    'Sadalbari': 'Садальбари',
    'Sadalmelik': 'Садалмелик',
    'Sadalsuud': 'Садалсууд',
    'Sadr': 'Садир',
    'Saiph': 'Саиф',
    'Sargas': 'Сергас',
    'Sarin': 'Сарин',
    'Scheat': 'Шеат',
    'Schedar': 'Шедар',
    'Segin': 'Сегин',
    'Seginus': 'Сегин',
    'Shaula': 'Шаула',
    'Sheliak': 'Шелиак',
    'Sheratan': 'Шератан',
    'Sirius': 'Сириус',
    'Skat': 'Скат',
    'Spica': 'Спика',
    'Sterope': 'Стеропа',
    'Suhail': 'Сухайл',
    'Sulafat': 'Сулафат',
    'Syrma': 'Сирма',
    'Talitha': 'Талифа',
    'Tania': 'Тания',
    'Tarazed': 'Таразед',
    'Taygeta': 'Тайгета',
    'Tejat': 'Тейят',
    'Theemin': 'Темин',
    'Toliman': 'Толиман',
    'Tureis': 'Турейс',
    'Tyl': 'Тиль',
    'Vega': 'Вега',
    'Vindemiatrix': 'Виндемиатрикс',
    'Wasat': 'Васат',
    'Wezen': 'Везен',
    'Yed Posterior': 'Йед Постериор',
    'Yed Prior': 'Йед Прайор',
    'Yildun': 'Йилдун',
    'Zaniah': 'Зания',
    'Zaurak': 'Заурак',
    'Zavijava': 'Завийава',
    'Zeta Her': 'Зета Геркулеса',
    'Zeta Lyr': 'Зета Лиры',
    'Zeta Tau': 'Зета Тельца',
    'Zosma': 'Зосма',
}


# Some stars are known by a role rather than a name — the UI shows it as a badge.
ROLE = {
    "Polaris": "указывает на север",
    "Sirius": "самая яркая звезда ночного неба",
    "Canopus": "вторая по яркости",
    "Arcturus": "ярчайшая звезда северного неба",
    "Vega": "бывшая Полярная звезда (около 12 000 до н. э.)",
    "Betelgeuse": "красный сверхгигант, может вспыхнуть как сверхновая",
    "Antares": "«соперник Марса»",
    "Aldebaran": "глаз Тельца",
    "Regulus": "«сердце Льва»",
    "Spica": "связана с жатвой и урожаем",
    "Fomalhaut": "у неё первый разглядели экзопланету",
    "Algol": "«дьявольская» — затмевается каждые 2,9 суток",
    "Rigel": "голубой сверхгигант",
    "Achernar": "самая «сплюснутая» звезда",
    "Deneb": "одна из самых дальних звёзд первой величины",
    "Capella": "четвёрная система",
    "Mizar": "классический тест на зрение (рядом Алькор)",
    "Pollux": "у неё нашли первую подтверждённую экзопланету",
    "Altair": "вращается почти погранично быстро",
    "Sirius": "самая яркая звезда ночного неба",
}

ZODIAC_ABBR = ["Ari", "Tau", "Gem", "Cnc", "Leo", "Vir", "Lib", "Sco",
               "Sgr", "Cap", "Aqr", "Psc"]

# One or two sentences per figure: what it is, and the one thing worth knowing.
# Kept short on purpose — the card is read at a glance, not studied.
CON_NOTE = {
    "Ari": "Овен — маленькое созвездие, но именно с него 2000 лет назад "
           "начинался зодиакальный круг. Его ярчайшая звезда — Гамаль "
           "(«баран» по-арабски).",
    "Tau": "Телец — с V-образной мордой и красным глазом Альдебараном. "
           "В его плече — Плеяды, самое известное звёздное скопление неба.",
    "Gem": "Близнецы — две параллельные цепочки звёзд, увенчанные Кастором "
           "и Поллуксом. Солнце проходит через них в июне.",
    "Cnc": "Рак — самое неприметное зодиакальное созвездие: ярчайшая звезда "
           "едва достигает 4-й величины. Зато внутри — рассеянное скопление Ясли.",
    "Leo": "Лев — узнаётся по «серпу» из звёзд и Регулу, «сердцу Льва». "
           "Регул лежит почти точно на эклиптике.",
    "Vir": "Дева — второе по величине созвездие неба. Спика, её главная "
           "звезда, — «колос» в руке богини жатвы.",
    "Lib": "Весы — единственное зодиакальное созвездие, изображающее предмет, "
           "а не существо. Когда-то это были клешни Скорпиона.",
    "Sco": "Скорпион — фигура с хвостом и красным Антаресом, «соперником "
           "Марса»: их цвет и блеск похожи.",
    "Oph": "Змееносец — тринадцатое зодиакальное созвездие, которое астрология "
           "пропускает: Солнце идёт через него в конце ноября.",
    "Sgr": "Стрелец — в его сторону смотрит центр Галактики. Самая плотная "
           "часть Млечного Пути видна именно здесь.",
    "Cap": "Козерог — небольшое созвездие с «улыбкой» из слабых звёзд. "
           "Тропик Козерога назван в его честь.",
    "Aqr": "Водолей — «человек с кувшином». Его звёзды образуют длинную "
           "изломанную цепочку, похожую на струю воды.",
    "Psc": "Рыбы — две рыбы, связанные лентой. Точка весеннего равноденствия "
           "сейчас находится здесь.",
    "Ori": "Орион — самое узнаваемое созвездие зимы: три звезды пояса, "
           "красная Бетельгейзе и голубой Ригель. В его «мече» — туманность "
           "Ориона, видимая глазом.",
    "CMa": "Большой Пёс — дом Сириуса, ярчайшей звезды ночного неба. "
           "По-гречески «Сейриос» значит «палящий».",
    "CMi": "Малый Пёс — всего две яркие звезды, Процион и Гомейса. "
           "Процион восходит чуть раньше Сириуса — «предваряет» его.",
    "UMa": "Большая Медведица — семь звёзд «ковша», которые знают все. "
           "Две крайние указывают прямо на Полярную звезду.",
    "UMi": "Малая Медведица — «ковшик» поменьше, на конце ручки которого "
           "стоит Полярная звезда: она почти не двигается за ночь.",
    "Cas": "Кассиопея — W-образная фигура, видимая круглый год в северном "
           "полушарии. Лежит по другую сторону Полярной звезды от ковша.",
    "Cyg": "Лебедь — «Северный Крест» вдоль Млечного Пути. Денеб, его хвост, "
           "входит в «летне-осенний треугольник».",
    "Lyr": "Лира — маленькое созвездие с Вегой, одной из ярчайших звёзд неба. "
           "Около 12 000 лет назад Вега была Полярной звездой.",
    "Aql": "Орёл — Альфа Орла вместе с Вегой и Денебом образует летний "
           "треугольник. Звезда летит очень быстро: 26 км/с.",
    "Boo": "Волопас — «пастух», гонящий Большую Медведицу по небу. "
           "Арктур, его главная звезда, — ярчайшая в северном полушарии.",
    "Aur": "Возничий — пятиугольник с Капеллой, шестой по яркости звездой "
           "неба. Капелла — на самом деле четыре звезды.",
    "Per": "Персей — герой мифа, спасающий Андромеду. В нём Алголь, "
           "«дьявольская звезда», которая мигает каждые 2,9 суток.",
    "And": "Андромеда — цепочка звёзд, ведущая к туманности Андромеды, "
           "самой далёкой галактике, видимой невооружённым глазом.",
    "Peg": "Пегас — крылатый конь. Его «Большой квадрат» из четырёх звёзд "
           "служит ориентиром осеннего неба.",
    "Cep": "Цефей — «царь», муж Кассиопеи. Содержит Гранат-звезду, одну "
           "из крупнейших известных звёзд.",
    "Dra": "Дракон — длинная изогнутая цепочка, обвивающая Малую Медведицу. "
           "В его голове когда-то находилась Полярная звезда.",
    "CrB": "Северная Корона — дуга из семи звёзд, похожая на венец. "
           "Гемма, её жемчужина, — красивая двойная звезда.",
    "Her": "Геркулес — «коленопреклонённый» герой. Здесь находится солнечный "
           "апекс — точка, к которой летит Солнце.",
    "Gru": "Журавль — одно из «южных» созвездий, видимое у нас лишь низко "
           "над горизонтом осенью.",
    "Pav": "Павлин — южное созвездие с яркой звездой Пикок. "
           "В нём — один из красивейших звёздных шаровых кластеров.",
    "Lac": "Ящерица — маленькое созвездие между Лебедем и Андромедой, "
           "без ярких звёзд, но с богатыми звёздными полями.",
    "Vul": "Лисичка — слабое созвездие в Млечном Пути. "
           "В нём — туманность Гантель, видимая в бинокль.",
    "Del": "Дельфин — крошечный ромбик из пяти звёзд рядом с Орлом. "
           "Похож на дельфина, прыгающего из воды.",
    "Tri": "Треугольник — маленькая фигура из трёх звёзд между Андромедой "
           "и Овном. Внутри — спиральная галактика M33.",
    "Lep": "Заяц — «сидит» у ног Ориона. Небольшое созвездие из слабых звёзд.",
    "Mon": "Единорог — бледная фигура в Млечном Пути внутри зимнего "
           "треугольника Орион—Большой Пёс—Малый Пёс.",
    "Hya": "Гидра — самое длинное созвездие неба: тянется почти через "
           "четверть неба. Её голова — компактная группа из пяти звёзд.",
    "Sex": "Секстант — маленькое тусклое созвездие на небесном экваторе. "
           "Названо в честь измерительного прибора.",
}


def load(name):
    with open(os.path.join(RAW, name), encoding="utf-8") as fh:
        return json.load(fh)


def bv_to_hex(bv) -> str:
    """B-V colour index -> sRGB hex. Piecewise fit of Kruszewski's table."""
    try:
        x = float(bv)
    except (TypeError, ValueError):
        x = 0.6
    x = max(-0.4, min(3.0, x))
    if x < 0.0:
        r, g, b = 130, 150, 255
    elif x < 0.5:
        t = x / 0.5
        r, g, b = 130 + t * (255 - 130), 150 + t * (255 - 150), 255
    elif x < 1.0:
        t = (x - 0.5) / 0.5
        r, g, b = 255, 255 - t * 55, 255 - t * 120
    elif x < 1.5:
        t = (x - 1.0) / 0.5
        r, g, b = 255, 200 - t * 70, 135 - t * 60
    else:
        t = min(1.0, (x - 1.5) / 1.5)
        r, g, b = 255 - t * 30, 130 - t * 50, 75 - t * 25
    return "#{:02x}{:02x}{:02x}".format(int(r), int(g), int(b))


def hue_word(bv) -> str:
    """Colour index -> the word a person uses for that star's colour."""
    try:
        x = float(bv)
    except (TypeError, ValueError):
        return "белая"
    if x < -0.05:
        return "голубая"
    if x < 0.30:
        return "голубовато-белая"
    if x < 0.60:
        return "белая"
    if x < 0.85:
        return "жёлтая"
    if x < 1.30:
        return "оранжевая"
    return "красная"


def ru_label(name: str, bayer: str, con: str) -> str:
    if name in RU_NAME and RU_NAME[name]:
        return RU_NAME[name]
    if bayer:
        gen = RU_GEN.get(con, RU.get(con, con))
        return f"{bayer} {gen}"
    return name or ""


def main() -> int:
    stars_raw = load("stars.6.json")
    names_raw = load("starnames.json")
    lines_raw = load("const.lines.json")

    # Stars that are vertices of a figure are kept whatever their magnitude:
    # a line ending in mid-air looks broken.
    used = set()
    for feat in lines_raw["features"]:
        for line in feat["geometry"]["coordinates"]:
            for ra, dec in line:
                used.add((round(ra, 3), round(dec, 3)))

    # Brightness rank is counted over the whole catalogue, so the UI can say
    # honestly "6-я по яркости" rather than "6-я из показанных".
    allmags = sorted(f["properties"]["mag"] for f in stars_raw["features"]
                     if f.get("properties", {}).get("mag") is not None)

    def rank_of(mag):
        return sum(1 for m in allmags if m < mag) + 1

    out_stars = []
    seen = set()
    for feat in stars_raw["features"]:
        hip = feat.get("id")
        props = feat.get("properties") or {}
        ra, dec = feat["geometry"]["coordinates"]
        mag = props.get("mag")
        if mag is None or mag > MAG_LIMIT:
            continue
        key = (round(ra, 3), round(dec, 3))
        nm = names_raw.get(str(hip)) or {}
        con = nm.get("c") or ""
        keep_named = bool(nm.get("name")) and mag <= 3.6
        if not (key in used or con in KEEP or keep_named):
            continue
        if key in seen:
            continue
        seen.add(key)
        en = nm.get("name") or ""
        bayer = nm.get("bayer") or ""
        ru = ru_label(en, bayer, con)
        if not ru:
            continue
        out_stars.append({
            "id": f"hip{hip}",
            "en": en,
            "ru": ru,
            "bayer": bayer,
            "const": con,
            "const_ru": RU.get(con, con),
            # Catalogue RA arrives signed for a handful of southern entries;
            # the scene rotates on RA, so keep it in 0..360.
            "ra": round(ra % 360.0, 4),
            "dec": round(dec, 4),
            "mag": round(mag, 2),
            "bv": props.get("bv"),
            "color": bv_to_hex(props.get("bv")),
            "rank": rank_of(mag),
            "hue": hue_word(props.get("bv")),
            "figure": key in used,
        })

    out_stars.sort(key=lambda s: s["mag"])

    out_lines = []
    keep = list(dict.fromkeys(KEEP))
    by_id = {f["id"]: f for f in lines_raw["features"]}
    for abbr in keep:
        feat = by_id.get(abbr)
        if not feat:
            print(f"  ! нет фигуры для {abbr}")
            continue
        geo = feat["geometry"]
        multi = geo["coordinates"] if geo["type"] == "MultiLineString" else [geo["coordinates"]]
        out_lines.append({
            "key": abbr,
            "ru": RU.get(abbr, abbr),
            "en": abbr,
            "color": "#7ea6e8",
            "zodiac": abbr in ZODIAC_ABBR,
            "rank": (feat.get("properties") or {}).get("rank"),
            "note": CON_NOTE.get(abbr, ""),
            "lines": [[[round(a % 360.0, 4), round(b, 4)] for a, b in line] for line in multi],
        })

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "sky_stars.json"), "w", encoding="utf-8") as fh:
        json.dump(out_stars, fh, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(OUT, "sky_lines.json"), "w", encoding="utf-8") as fh:
        json.dump(out_lines, fh, ensure_ascii=False, separators=(",", ":"))

    print(f"звёзд: {len(out_stars)}  (ярче {MAG_LIMIT}m, из них фигурных {sum(1 for s in out_stars if s['figure'])})")
    print(f"созвездий: {len(out_lines)}  (зодиакальных {sum(1 for c in out_lines if c['zodiac'])})")
    print(f"sky_stars.json  {os.path.getsize(os.path.join(OUT,'sky_stars.json'))/1024:.0f} KB")
    print(f"sky_lines.json  {os.path.getsize(os.path.join(OUT,'sky_lines.json'))/1024:.0f} KB")

    for anchor, ra, dec in (("hip32349", 101.287, -16.716),     # Sirius
                            ("hip27989", 88.793, 7.407),         # Betelgeuse
                            ("hip11767", 37.954, 89.264)):       # Polaris
        row = next((s for s in out_stars if s["id"] == anchor), None)
        if not row:
            print(f"  ! якорь {anchor} не попал в выборку")
            continue
        if abs(row["ra"] - ra) > 0.05 or abs(row["dec"] - dec) > 0.05:
            print(f"  ! якорь {anchor} разошёлся: {row['ra']} {row['dec']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
