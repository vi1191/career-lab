# Атрибуция сторонних материалов

В приложении используются только свободные материалы. Ниже — что именно
и под какими условиями.

## Астрономические данные звёздного неба

Файлы `web/data/sky.json`, `stars.6.json`, `land.json`, `land.geojson`,
`mw.json`, `constellations.json`, `constellations.lines.json`
в формате проекта **[d3-celestial](https://github.com/ofrohn/d3-celestial)**.

> Copyright (c) 2015, Olaf Frohn
> All rights reserved.
>
> Redistribution and use in source and binary forms, with or without
> modification, are permitted provided that the following conditions are
> met: Redistributions of source code must retain the above copyright
> notice, this list of conditions and the following disclaimer.
> Redistributions in binary form must reproduce the above copyright notice,
> this list of conditions and the following disclaimer in the documentation
> and/or other materials provided with the distribution.
> Neither the name of the copyright holder nor the names of its contributors
> may be used to endorse or promote products derived from this software
> without specific prior written permission.
>
> THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
> AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
> IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
> ARE DISCLAIMED.

Файл `web/data/sky_meta.json` — собственные тексты автора приложения.

### Первоисточники этих данных

| Данные | Первоисточник | Условие |
|---|---|---|
| Каталог звёзд (`stars.6.json`, `mw.json`) | Yale Bright Star Catalogue | общественное достояние |
| Очертания суши (`land.json`, `land.geojson`) | Natural Earth | общественное достояние |
| Границы и линии созвездий | IAU / d3-celestial | свободное использование |

## Карта

- **Leaflet 1.9.4** — подключается с CDN `unpkg.com`.
  License: BSD-2-Clause, Copyright (c) 2010-2023 Vladimir Agafonkin, CloudMade.
  https://github.com/Leaflet/Leaflet/blob/main/LICENSE
- **Плиты карты** — © участники [OpenStreetMap](https://www.openstreetmap.org/copyright),
  лицензия ODbL. Атрибуция выводится на карте в интерфейсе приложения.
- **Геокодинг городов** — сервис [Nominatim](https://nominatim.openstreetmap.org),
  © участники OpenStreetMap, лицензия ODbL. Приложение соблюдает
  правило частоты запросов (не чаще 1 запроса в 1,1 секунды),
  кэширует ответы в `data/place_cache.json` и работает автономно
  после первого обращения.

## Психологические методики

- **IPIP-50** (большая пятёрка) — опросник проекта IPIP
  (https://ipip.ori.org), опубликован авторами как общественное
  достояние с явным разрешением свободного использования.
- **RIASEC-опросник приложения** — 60 утверждений сформулированы
  автором приложения самостоятельно. Типология RIASEC как модель
  (Дж. Холланд) является идеей и объектом авторского права не является;
  защищённые бланки SDS/RIASEC-Rz в приложении не используются.

## Расчётные формулы

- Астрономические вычисления построены по алгоритмам из книги
  Jean Meeus "Astronomical Algorithms" (2nd ed., 1998).
  Сам алгоритм и формулы объектом авторского права не являются;
  текст книги в репозитории отсутствует.
- Элементы орбит планет — набор кеплеровских элементов JPL
  (E. M. Standish, NASA JPL). Числовые коэффициенты являются
  научными данными и свободно распространяются.

## Справочник профессий

- Названия профессий — общеупотребительные термины классификаторов
  занятости (ОКЗ / ISCO-08). Отдельные названия объектом
  авторского права не являются.
- Веса требований по 12 осям и RIASEC, формулировки типовых задач,
  уровни входа и роста — собственные эвристики автора приложения.
- Тексты описаний и агрегированные зарплаты, ранее полученные из
  открытых вакансий career.hh.ru, **удалены из репозитория**:
  автоматический сбор и перепубликация текстов вакансий противоречат
  условиям использования hh.ru.

## Имена

Краткие сведения об этимологии имён (`core/name.py`) — нейтральные
фактические справки в собственной формулировке приложения.
