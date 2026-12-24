# -*- coding: utf-8 -*-
"""Добавить в data/symbol_conditions.json разметку оставшихся символов:
8 фаз Луны, 12 животных, 5 стихий, инь/ян, 4 сезона, 11 чисел имени.

Правила (как в tools/check_conditions.py):
  - 12 шкал у каждого символа, значения 0..100;
  - 2-4 пика (>=75) и 2-4 провала (<=30);
  - пик по шкале не более чем у 40% символов;
  - средние по шкалам 40-60.
"""
import json
from pathlib import Path

AXES = ["team_solo", "freedom_regulation", "risk_stability", "publicity", "structure_pref",
        "motive_service", "motive_status", "motive_knowledge", "motive_money",
        "motive_creation", "motive_challenge", "motive_lifestyle"]


def c(**kw):
    """Собрать 12 шкал: заданные + нейтральные 50."""
    base = {ax: 50 for ax in AXES}
    base.update(kw)
    return base


SYMBOLS = {
    # ------------------------------------------------------------- фазы Луны
    "moon_Новолуние": c(motive_knowledge=80, motive_creation=78, freedom_regulation=75,
                        publicity=25, motive_status=25, team_solo=30),
    "moon_Молодая растущая": c(motive_challenge=80, motive_creation=78, risk_stability=75,
                               publicity=25, structure_pref=25, motive_service=30),
    "moon_Первая четверть": c(motive_challenge=85, risk_stability=80, motive_status=75,
                              publicity=30, motive_service=25, structure_pref=30),
    "moon_Растущая": c(motive_money=80, motive_status=78, motive_creation=75,
                       publicity=25, motive_service=30, structure_pref=30),
    "moon_Полнолуние": c(publicity=85, motive_knowledge=80, motive_status=78,
                         team_solo=25, structure_pref=30, motive_money=30),
    "moon_Убывающая": c(motive_service=82, motive_knowledge=75, team_solo=75,
                        publicity=25, motive_money=25, motive_challenge=30),
    "moon_Последняя четверть": c(motive_knowledge=78, structure_pref=75, motive_challenge=75,
                                 publicity=25, motive_money=30, motive_creation=30),
    "moon_Старая убывающая": c(motive_knowledge=80, team_solo=78, motive_lifestyle=75,
                               publicity=20, motive_status=25, motive_money=25),

    # ------------------------------------------------------------- животные
    "animal_Крыса": c(motive_money=82, motive_knowledge=75, freedom_regulation=75,
                      publicity=25, structure_pref=25, motive_service=30),
    "animal_Бык": c(risk_stability=85, structure_pref=80, motive_money=75,
                    publicity=25, motive_creation=25, freedom_regulation=30),
    "animal_Тигр": c(motive_challenge=85, risk_stability=80, motive_status=75,
                     publicity=30, structure_pref=25, motive_service=30),
    "animal_Кролик": c(motive_lifestyle=80, motive_service=75, structure_pref=75,
                       publicity=25, motive_challenge=25, risk_stability=30),
    "animal_Дракон": c(motive_status=88, publicity=80, motive_creation=78,
                       motive_service=25, structure_pref=30, motive_money=30),
    "animal_Змея": c(motive_knowledge=85, team_solo=80, freedom_regulation=75,
                     publicity=20, motive_service=25, motive_challenge=30),
    "animal_Лошадь": c(freedom_regulation=88, motive_challenge=75, motive_creation=75,
                       structure_pref=25, publicity=30, motive_service=30),
    "animal_Коза": c(motive_creation=85, motive_lifestyle=80, motive_service=75,
                     motive_challenge=25, risk_stability=25, motive_status=30),
    "animal_Обезьяна": c(motive_creation=80, publicity=75, motive_challenge=75,
                         structure_pref=25, risk_stability=30, motive_service=30),
    "animal_Петух": c(publicity=85, motive_status=80, structure_pref=75,
                      motive_service=25, freedom_regulation=30, motive_knowledge=30),
    "animal_Собака": c(motive_service=88, team_solo=75, structure_pref=75,
                       publicity=25, motive_status=25, motive_money=30),
    "animal_Свинья": c(motive_money=80, motive_lifestyle=78, motive_service=75,
                       publicity=25, motive_challenge=25, structure_pref=30),

    # ------------------------------------------------------------- стихии
    "element_Дерево": c(motive_service=78, motive_creation=75, team_solo=75,
                        risk_stability=25, publicity=30, motive_status=30),
    "element_Огонь": c(motive_challenge=85, publicity=80, risk_stability=78,
                       structure_pref=25, motive_service=30, motive_lifestyle=25),
    "element_Земля": c(risk_stability=85, structure_pref=82, motive_money=78,
                       publicity=25, motive_creation=25, freedom_regulation=30),
    "element_Металл": c(structure_pref=88, motive_knowledge=75, motive_status=75,
                        motive_creation=25, freedom_regulation=25, motive_lifestyle=30),
    "element_Вода": c(motive_service=80, team_solo=75, motive_knowledge=75,
                      publicity=25, motive_status=25, risk_stability=30),

    # ------------------------------------------------------------- инь / ян
    "yinyang_ян": c(motive_challenge=82, publicity=78, risk_stability=75,
                    motive_service=25, motive_lifestyle=25, structure_pref=30),
    "yinyang_инь": c(motive_service=80, motive_lifestyle=78, team_solo=75,
                     publicity=20, motive_status=25, motive_challenge=25),

    # ------------------------------------------------------------- сезоны
    "season_весна": c(motive_creation=80, motive_challenge=75, team_solo=75,
                      structure_pref=25, risk_stability=30, motive_status=30),
    "season_лето": c(publicity=82, motive_status=78, motive_challenge=75,
                     motive_service=25, structure_pref=30, motive_lifestyle=30),
    "season_осень": c(motive_money=80, motive_knowledge=75, structure_pref=75,
                      publicity=25, motive_creation=30, motive_challenge=30),
    "season_зима": c(motive_knowledge=82, team_solo=80, motive_lifestyle=75,
                     publicity=20, motive_challenge=25, motive_status=25),

    # ------------------------------------------------------------- числа имени
    "name_number_1": c(motive_status=82, freedom_regulation=80, publicity=78,
                       motive_service=25, structure_pref=25, motive_money=30),
    "name_number_2": c(team_solo=85, motive_service=78, motive_lifestyle=75,
                       publicity=25, motive_status=25, motive_challenge=30),
    "name_number_3": c(motive_creation=85, publicity=80, motive_challenge=75,
                       structure_pref=25, motive_knowledge=30, motive_service=30),
    "name_number_4": c(structure_pref=88, risk_stability=82, motive_money=75,
                       publicity=25, motive_creation=25, freedom_regulation=30),
    "name_number_5": c(freedom_regulation=88, motive_challenge=78, risk_stability=75,
                       structure_pref=25, publicity=30, motive_service=30),
    "name_number_6": c(motive_service=85, motive_lifestyle=78, structure_pref=75,
                       publicity=25, motive_challenge=25, motive_status=30),
    "name_number_7": c(motive_knowledge=88, team_solo=80, freedom_regulation=75,
                       publicity=20, motive_status=25, motive_money=30),
    "name_number_8": c(motive_money=88, motive_status=82, risk_stability=78,
                       publicity=25, motive_service=25, motive_lifestyle=30),
    "name_number_9": c(motive_service=88, team_solo=75, motive_knowledge=75,
                       motive_money=25, motive_status=25, publicity=30),
    "name_number_11": c(motive_knowledge=85, motive_creation=80, publicity=75,
                        structure_pref=25, motive_money=25, risk_stability=30),
    "name_number_22": c(motive_status=85, structure_pref=80, motive_money=78,
                        publicity=30, motive_service=30, motive_lifestyle=25),
}

RATIONALE = {
    # фазы Луны
    "moon_Новолуние": "Начало цикла: импульс к новому, скрытое знание, работа в одиночку. Знания и творчество, за кадром.",
    "moon_Молодая растущая": "Рост и энергия: энтузиазм, первые действия. Вызов и творчество, без рамок и публичности.",
    "moon_Первая четверть": "Решение и препятствия: борьба, действие, преодоление. Вызов, риск, статус; служение и порядок отходят.",
    "moon_Растущая": "Набор силы: расширение, накопление. Деньги, статус, творчество; забота и рамки не важны.",
    "moon_Полнолуние": "Кульминация и ясность: всё видно, отношения и партнёрство. Публичность, знания, статус; деньги и порядок отходят.",
    "moon_Убывающая": "Отдача и деление: наставничество, упрощение. Служение, знания, работа с людьми; публичность и деньги отходят.",
    "moon_Последняя четверть": "Отбор и пересмотр: очищение, критика, отпустить лишнее. Знания, порядок, вызов; деньги и творчество отходят.",
    "moon_Старая убывающая": "Завершение цикла: уединение, мудрость, итоги. Знания, одиночная работа, баланс; публичность и статус отходят.",

    # животные
    "animal_Крыса": "Ум и адаптивность: выживание, деньги, коммуникация. Деньги, знания, свобода; публичность и порядок отходят.",
    "animal_Бык": "Трудолюбие и упорство: стабильность, надёжность, материальное. Стабильность, порядок, деньги; публичность и творчество отходят.",
    "animal_Тигр": "Храбрость и азарт: лидерство, риск, борьба. Вызов, риск, статус; публичность и служение отходят.",
    "animal_Кролик": "Дипломатия и осторожность: баланс, красота, спокойствие. Баланс, служение, порядок; вызов и риск отходят.",
    "animal_Дракон": "Величие и харизма: власть, масштаб, творчество. Статус, публичность, творчество; служение и деньги отходят.",
    "animal_Змея": "Мудрость и тайна: стратегия, глубина, интуиция. Знания, одиночная работа, свобода; публичность и служение отходят.",
    "animal_Лошадь": "Свобода и движение: скорость, путешествия, перемены. Свобода, вызов, творчество; порядок и служение отходят.",
    "animal_Коза": "Творчество и гармония: искусство, забота, мир. Творчество, баланс, служение; вызов и риск отходят.",
    "animal_Обезьяна": "Остроумие и игра: изобретательность, коммуникация, хитрость. Творчество, публичность, вызов; порядок и риск отходят.",
    "animal_Петух": "Слава и точность: внимание, дисциплина, соревнование. Публичность, статус, порядок; служение и знания отходят.",
    "animal_Собака": "Верность и защита: дружба, честность, служение. Служение, команда, порядок; публичность и статус отходят.",
    "animal_Свинья": "Изобилие и комфорт: удовольствие, щедрость, честность. Деньги, баланс, служение; вызов и порядок отходят.",

    # стихии
    "element_Дерево": "Рост и гибкость: развитие, семья, сообщество. Служение, творчество, команда; риск и статус отходят.",
    "element_Огонь": "Энергия и страсть: лидерство, импульс, действие. Вызов, публичность, риск; порядок и служение отходят.",
    "element_Земля": "Стабильность и труд: материальное, надёжность, основа. Стабильность, порядок, деньги; публичность и творчество отходят.",
    "element_Металл": "Порядок и система: точность, справедливость, дисциплина. Порядок, знания, статус; творчество и свобода отходят.",
    "element_Вода": "Эмоции и глубина: интуиция, адаптивность, забота. Служение, одиночная работа, знания; публичность и статус отходят.",

    # инь / ян
    "yinyang_ян": "Активность и свет: действие, экспансия, лидерство. Вызов, публичность, риск; служение и баланс отходят.",
    "yinyang_инь": "Принятие и тень: забота, глубина, спокойствие. Служение, баланс, одиночная работа; публичность и статус отходят.",

    # сезоны
    "season_весна": "Обновление и рост: начало, вдохновение, молодость. Творчество, вызов, команда; порядок и риск отходят.",
    "season_лето": "Расцвет и энергия: масштаб, достижения, публичность. Публичность, статус, вызов; служение и баланс отходят.",
    "season_осень": "Урожай и результат: сбор, зрелость, завершение. Деньги, знания, порядок; публичность и творчество отходят.",
    "season_зима": "Покой и интроспекция: уединение, мудрость, глубина. Знания, одиночная работа, баланс; публичность и вызов отходят.",

    # числа имени
    "name_number_1": "Лидер и независимость: воля, начало, первое лицо. Статус, свобода, публичность; служение и порядок отходят.",
    "name_number_2": "Партнёр и дипломат: сотрудничество, чувствительность, такт. Команда, служение, баланс; вызов и статус отходят.",
    "name_number_3": "Творец и самовыражение: общение, радость, креатив. Творчество, публичность, вызов; порядок и знания отходят.",
    "name_number_4": "Строитель и система: труд, надёжность, порядок. Порядок, стабильность, деньги; публичность и творчество отходят.",
    "name_number_5": "Свобода и перемены: движение, приключения, адаптивность. Свобода, вызов, риск; порядок и публичность отходят.",
    "name_number_6": "Забота и гармония: семья, ответственность, служение. Служение, баланс, порядок; вызов и статус отходят.",
    "name_number_7": "Мудрец и аналитик: тайна, исследования, уединение. Знания, одиночная работа, свобода; публичность и статус отходят.",
    "name_number_8": "Власть и результат: карьера, деньги, влияние. Деньги, статус, риск; служение и баланс отходят.",
    "name_number_9": "Гуманист и завершение: широта, служение человечеству. Служение, команда, знания; деньги и статус отходят.",
    "name_number_11": "Вдохновитель и учитель: озарение, интуиция, мастерство. Знания, творчество, публичность; деньги и риск отходят.",
    "name_number_22": "Великий строитель: масштаб, реализация, власть над материей. Статус, порядок, деньги; публичность и баланс отходят.",
}


def main():
    path = Path(__file__).parent.parent / "data" / "symbol_conditions.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    syms = data["symbols"]

    added = 0
    for key, cond in SYMBOLS.items():
        if key in syms:
            continue
        syms[key] = {
            "name": key.split("_", 1)[1],
            "conditions": cond,
            "rationale": RATIONALE.get(key, ""),
        }
        added += 1

    data["description"] = "Условия и мотивация работы по символам: арканы, знаки, планеты, фазы Луны, животные, стихии, инь/ян, сезоны, числа имени"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Добавлено символов: {added}, всего: {len(syms)}")


if __name__ == "__main__":
    main()
