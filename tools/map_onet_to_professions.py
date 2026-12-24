# -*- coding: utf-8 -*-
"""Маппинг O*NET профессий на наши 645 профессий.

Стратегия:
  1. Правила «русское ключевое слово → английский запрос в O*NET title».
     Правила упорядочены от специфичных к общим.
  2. Поиск идёт в пределах направления (префикс SOC-кода), затем по всем O*NET.
  3. Если правило не сработало — циклический fallback внутри направления.
  4. motive_lifestyle (не маппится из O*NET) — категориальные значения.

Запуск:
  python tools/map_onet_to_professions.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from core.professions import PROFESSIONS, DIRECTIONS

ONET_FILE = ROOT / "data" / "profession_conditions.json"
OUTPUT = ROOT / "data" / "profession_conditions_mapped.json"

AXES = [
    "team_solo", "freedom_regulation", "risk_stability", "publicity",
    "structure_pref", "motive_service", "motive_status", "motive_knowledge",
    "motive_money", "motive_creation", "motive_challenge", "motive_lifestyle",
]

# Направление -> префиксы SOC-кодов O*NET
DIRECTION_TO_ONET = {
    "it": ["15-"],
    "science": ["19-"],
    "engineering": ["17-"],
    "medicine": ["29-"],
    "beauty": ["39-"],
    "management": ["11-", "13-1082"],
    "finance": ["13-"],
    "law": ["23-"],
    "education": ["25-"],
    "arts": ["27-"],
    "design": ["27-"],
    "marketing": ["11-2021", "11-2022", "13-1161", "27-3031"],
    "sales": ["41-"],
    "logistics": ["13-1081", "43-5", "53-"],
    "construction": ["47-", "17-1011", "17-1022", "13-1051", "51-"],
    "agriculture": ["45-", "19-101", "37-3011"],
    "security": ["33-"],
    "hospitality": ["35-", "39-", "43-4081", "37-"],
    "social": ["21-", "13-1071", "13-1151", "11-3121", "11-3131"],
    "sports": ["27-202", "39-903", "29-9091", "29-1229.06", "13-1011"],
    "culinary": ["35-"],
}

# Правила: (подстрока в русском названии lowercase, [английские запросы в O*NET title])
# Порядок важен: специфичные правила идут раньше.
RULES = [
    # --- IT ---
    ("архитектор программного", ["Software Developers"]),
    ("архитектор по", ["Software Developers"]),
    ("devops", ["Computer Systems Engineers"]),
    ("sre", ["Computer Systems Engineers"]),
    ("data scientist", ["Data Scientists"]),
    ("data engineer", ["Database Administrators"]),
    ("ml-инженер", ["Data Scientists"]),
    ("машинному обучению", ["Data Scientists"]),
    ("data analyst", ["Data Scientists"]),
    ("аналитик данных", ["Data Scientists"]),
    ("bi-аналитик", ["Business Intelligence Analysts"]),
    ("веб-аналитик", ["Business Intelligence Analysts"]),
    ("аналитик dwh", ["Data Warehousing Specialists"]),
    ("аналитик 1с", ["Computer Systems Analysts"]),
    ("qa", ["Software Quality Assurance"]),
    ("тестировщик", ["Software Quality Assurance"]),
    ("тестирован", ["Software Quality Assurance"]),
    ("системный аналитик", ["Computer Systems Analysts"]),
    ("системный администратор", ["Network and Computer Systems Administrators"]),
    ("сетевой инженер", ["Network and Computer Systems Administrators"]),
    ("кибербезопас", ["Information Security"]),
    ("информационную безопасность", ["Information Security"]),
    ("мобильный разработчик", ["Software Developers"]),
    ("android", ["Software Developers"]),
    ("ios", ["Software Developers"]),
    ("flutter", ["Software Developers"]),
    ("технический писатель", ["Technical Writers"]),
    ("гейм-дизайнер", ["Video Game Designers"]),
    ("администратор баз данных", ["Database Administrators"]),
    ("директор по информационным технологиям", ["Computer and Information Systems Managers"]),
    ("prompt", ["Computer Systems Analysts"]),
    ("программист", ["Software Developers"]),
    ("разработчик", ["Software Developers"]),
    ("unity", ["Software Developers"]),
    ("sql", ["Database Administrators"]),
    ("c#/.net", ["Software Developers"]),
    ("typescript", ["Software Developers"]),
    ("python", ["Software Developers"]),
    ("golang", ["Software Developers"]),
    ("ruby", ["Software Developers"]),
    ("php", ["Software Developers"]),
    ("java", ["Software Developers"]),

    # --- Science ---
    ("научный журналист", ["Technical Writers"]),
    ("научный сотрудник", ["Scientists"]),
    ("исследователь", ["Scientists"]),
    ("аспирант", ["Scientists"]),
    ("полевой", ["Environmental Scientists"]),
    ("биоинформатик", ["Bioinformatics"]),
    ("физик", ["Physicists"]),
    ("астроном", ["Physicists"]),
    ("химик", ["Chemists"]),
    ("биохимик", ["Biochemists"]),
    ("биолог", ["Biologists"]),
    ("математик", ["Mathematicians"]),
    ("статистик", ["Statisticians"]),
    ("эколог", ["Environmental Scientists"]),
    ("лаборант", ["Laboratory"]),

    # --- Engineering ---
    ("инженер-конструктор", ["Mechanical Engineers"]),
    ("инженер-энергетик", ["Electrical Engineers"]),
    ("инженер-строитель", ["Civil Engineers"]),
    ("инженер-сметчик", ["Cost Estimators"]),
    ("главный инженер проекта", ["Engineering"]),
    ("главный инженер производства", ["Industrial Production Managers"]),
    ("инженер по эксплуатации", ["Maintenance"]),
    ("инженер по качеству", ["Quality Control Systems Managers"]),
    ("директор по качеству", ["Quality Control Systems Managers"]),
    ("прораб", ["Construction Managers"]),
    ("строительный мастер", ["Construction Managers"]),
    ("архитектор-градостроитель", ["Architects"]),
    ("архитектор-дизайнер", ["Architects"]),
    ("архитектор-проектировщик", ["Architects"]),
    ("автоинструктор", ["Automotive"]),
    ("автомеханик", ["Automotive"]),
    ("автоэлектрик", ["Automotive"]),
    ("автоэксперт", ["Automotive"]),
    ("автомойщик", ["Automotive"]),
    ("автослесарь", ["Automotive"]),
    ("авиатехник", ["Aviation"]),
    ("геодезист", ["Surveyors"]),
    ("геолог", ["Geoscientists"]),
    ("горный инженер", ["Mining"]),
    ("горное дело", ["Mining"]),
    ("взрывник", ["Mining"]),
    ("сварщик", ["Welders"]),
    ("газорезчик", ["Welders"]),
    ("электрик", ["Electricians"]),
    ("арматурщик", ["Reinforcing Iron"]),
    ("бетонщик", ["Cement Masons"]),
    ("дробильщик", ["Construction"]),
    ("дорожный рабочий", ["Construction"]),
    ("технолог производства", ["Industrial Production"]),
    ("нала", ["Maintenance"]),
    ("механик", ["Mechanical Engineers"]),
    ("охране труда", ["Occupational Health and Safety Specialists"]),
    ("технике безопасности", ["Occupational Health and Safety Specialists"]),
    ("инженер", ["Engineers"]),

    # --- Medicine ---
    ("главный врач", ["Medical and Health Services Managers"]),
    ("медицинский директор", ["Medical and Health Services Managers"]),
    ("директор медицинского центра", ["Medical and Health Services Managers"]),
    ("ассистент врача-стоматолога", ["Dental Hygienists"]),
    ("ассистент врача", ["Physician Assistants"]),
    ("ассистент ветеринарного врача", ["Veterinary Technologists"]),
    ("анестезиолог", ["Anesthesiologists"]),
    ("кардиолог", ["Cardiologists"]),
    ("дерматовенеролог", ["Dermatologists"]),
    ("дерматолог", ["Dermatologists"]),
    ("гастроэнтеролог", ["Physicians"]),
    ("инфекционист", ["Physicians"]),
    ("невролог", ["Neurologists"]),
    ("онколог", ["Physicians"]),
    ("оториноларинголог", ["Physicians"]),
    ("офтальмолог", ["Ophthalmologists"]),
    ("педиатр", ["Pediatricians"]),
    ("рентгенолог", ["Radiologists"]),
    ("уролог", ["Urologists"]),
    ("эндокринолог", ["Physicians"]),
    ("эндоскопист", ["Physicians"]),
    ("акушер", ["Obstetricians"]),
    ("гинеколог", ["Obstetricians"]),
    ("травматолог", ["Orthopedic Surgeons"]),
    ("ортопед", ["Orthopedic Surgeons"]),
    ("аллерголог", ["Allergists"]),
    ("иммунолог", ["Allergists"]),
    ("бактериолог", ["Medical and Clinical Laboratory Technologists"]),
    ("эпидемиолог", ["Medical and Clinical Laboratory Technologists"]),
    ("лабораторной диагностики", ["Medical and Clinical Laboratory Technologists"]),
    ("ультразвуковой диагностики", ["Diagnostic Medical Sonographers"]),
    ("функциональной диагностики", ["Medical and Clinical Laboratory Technologists"]),
    ("патологоанатом", ["Physicians, Pathologists"]),
    ("хирург", ["Surgeons"]),
    ("психиатр", ["Psychiatrists"]),
    ("психотерапевт", ["Psychologists"]),
    ("психолог", ["Psychologists"]),
    ("фармацевт", ["Pharmacists"]),
    ("провизор", ["Pharmacists"]),
    ("медсестра", ["Nurses"]),
    ("фельдшер", ["Paramedics"]),
    ("стоматолог", ["Dentists"]),
    ("ветеринар", ["Veterinarians"]),
    ("физиотерапевт", ["Physical Therapists"]),
    ("реабилитолог", ["Physical Therapists"]),
    ("диетолог", ["Dietitians"]),
    ("нутрициолог", ["Dietitians"]),
    ("врач", ["Physicians"]),

    # --- Management ---
    ("генеральный директор", ["Chief Executives"]),
    ("ceo", ["Chief Executives"]),
    ("coo", ["Chief Executives"]),
    ("операционный директор", ["General and Operations Managers"]),
    ("директор филиала", ["General and Operations Managers"]),
    ("cfo", ["Financial Managers"]),
    ("cio", ["Computer and Information Systems Managers"]),
    ("hrd", ["Human Resources Managers"]),
    ("директор по персоналу", ["Human Resources Managers"]),
    ("директор по маркетингу", ["Marketing Managers"]),
    ("директор по логистике", ["Transportation, Storage, and Distribution Managers"]),
    ("директор по продукту", ["Marketing Managers"]),
    ("менеджер по продукту", ["Marketing Managers"]),
    ("product manager", ["Marketing Managers"]),
    ("руководитель проектов", ["Project Management Specialists"]),
    ("project manager", ["Project Management Specialists"]),
    ("администратор проектов", ["Project Management Specialists"]),
    ("scrum", ["Software Developers"]),
    ("hr-менеджер", ["Human Resources Specialists"]),
    ("рекрутер", ["Human Resources Specialists"]),
    ("предприниматель", ["Chief Executives"]),
    ("основатель стартапа", ["Chief Executives"]),
    ("account manager", ["Sales Representatives"]),
    ("менеджер по работе с клиентами", ["Sales Representatives"]),
    ("офис-менеджер", ["Secretaries and Administrative Assistants"]),
    ("секретарь", ["Secretaries and Administrative Assistants"]),
    ("ассистент руководителя", ["Secretaries and Administrative Assistants"]),
    ("помощник", ["Secretaries and Administrative Assistants"]),
    ("делопроизводитель", ["Office Clerks"]),
    ("архивариус", ["Office Clerks"]),

    # --- Finance ---
    ("финансовый директор", ["Financial Managers"]),
    ("финансовый аналитик", ["Financial and Investment Analysts"]),
    ("инвест-банкир", ["Financial and Investment Analysts"]),
    ("инвест", ["Financial and Investment Analysts"]),
    ("бухгалтер", ["Accountants and Auditors"]),
    ("аудитор", ["Accountants and Auditors"]),
    ("налоговый консультант", ["Tax Preparers"]),
    ("экономист", ["Economists"]),
    ("трейдер", ["Securities, Commodities"]),
    ("брокер", ["Securities, Commodities"]),
    ("биржевой", ["Securities, Commodities"]),
    ("кредитный", ["Credit Analysts"]),
    ("андеррайтер", ["Insurance Underwriters"]),

    # --- Law ---
    ("корпоративный юрист", ["Lawyers"]),
    ("юрист", ["Lawyers"]),
    ("правовой консультант", ["Lawyers"]),
    ("адвокат", ["Lawyers"]),
    ("защитник", ["Lawyers"]),
    ("судья", ["Judges"]),
    ("нотариус", ["Judges"]),
    ("следователь", ["Detectives and Criminal Investigators"]),
    ("оперативник", ["Detectives and Criminal Investigators"]),
    ("дознаватель", ["Detectives and Criminal Investigators"]),
    ("правоохранительный", ["Detectives and Criminal Investigators"]),

    # --- Education ---
    ("профессор", ["Postsecondary Teachers"]),
    ("преподаватель вуза", ["Postsecondary Teachers"]),
    ("школьный учитель", ["Teachers"]),
    ("преподаватель языков", ["Teachers"]),
    ("репетитор", ["Teachers"]),
    ("учитель", ["Teachers"]),
    ("тренер", ["Coaches and Scouts"]),
    ("наставник", ["Coaches and Scouts"]),
    ("ментор", ["Coaches and Scouts"]),
    ("методист", ["Training and Development Specialists"]),
    ("воспитатель", ["Childcare Workers"]),
    ("дефектолог", ["Speech-Language Pathologists"]),
    ("логопед", ["Speech-Language Pathologists"]),
    ("библиотекарь", ["Librarians"]),
    ("директор учебного заведения", ["Education Administrators"]),
    ("заведующий учебным процессом", ["Education Administrators"]),

    # --- Arts / Design ---
    ("ux/ui", ["Web and Digital Interface Designers"]),
    ("веб-дизайнер", ["Web and Digital Interface Designers"]),
    ("дизайнер-верстальщик", ["Web and Digital Interface Designers"]),
    ("графический дизайнер", ["Graphic Designers"]),
    ("рекламный дизайнер", ["Graphic Designers"]),
    ("дизайнер презентаций", ["Graphic Designers"]),
    ("арт-директор", ["Art Directors"]),
    ("дизайнер интерьеров", ["Interior Designers"]),
    ("дизайнер-декоратор", ["Interior Designers"]),
    ("дизайнер мебели", ["Commercial and Industrial Designers"]),
    ("дизайнер одежды", ["Fashion Designers"]),
    ("копирайтер", ["Writers and Authors"]),
    ("контент-менеджер", ["Writers and Authors"]),
    ("pr-директор", ["Public Relations Managers"]),
    ("pr-менеджер", ["Public Relations Specialists"]),
    ("связи с общественностью", ["Public Relations Specialists"]),
    ("фотожурналист", ["Photographers"]),
    ("2d-художник", ["Fine Artists"]),
    ("3d-визуализатор", ["Special Effects Artists and Animators"]),
    ("3d-художник", ["Fine Artists"]),
    ("писатель", ["Writers and Authors"]),
    ("сценарист", ["Writers and Authors"]),
    ("музыкант", ["Musicians and Singers"]),
    ("композитор", ["Music Directors and Composers"]),
    ("актёр", ["Actors"]),
    ("актер", ["Actors"]),
    ("актриса", ["Actors"]),
    ("артист", ["Actors"]),
    ("художник", ["Fine Artists"]),
    ("иллюстратор", ["Fine Artists"]),
    ("фотограф", ["Photographers"]),
    ("режиссёр", ["Producers and Directors"]),
    ("режиссер", ["Producers and Directors"]),
    ("постановщик", ["Producers and Directors"]),
    ("продюсер", ["Producers and Directors"]),
    ("хореограф", ["Choreographers"]),
    ("танцор", ["Dancers"]),
    ("аниматор", ["Special Effects Artists and Animators"]),
    ("ведущий мероприятий", ["Recreation Workers"]),
    ("диктор", ["Broadcast Announcers"]),
    ("видеограф", ["Camera Operators"]),
    ("видеомонтажер", ["Film and Video Editors"]),
    ("видеооператор", ["Camera Operators"]),
    ("главный редактор", ["Editors"]),
    ("журналист", ["News Analysts, Reporters, and Journalists"]),
    ("корреспондент", ["News Analysts, Reporters, and Journalists"]),
    ("дизайнер", ["Designers"]),

    # --- Marketing ---
    ("маркетинговый аналитик", ["Market Research Analysts and Marketing Specialists"]),
    ("маркетолог", ["Market Research Analysts and Marketing Specialists"]),
    ("smm", ["Market Research Analysts and Marketing Specialists"]),
    ("таргетолог", ["Market Research Analysts and Marketing Specialists"]),
    ("контекстолог", ["Market Research Analysts and Marketing Specialists"]),
    ("email", ["Market Research Analysts and Marketing Specialists"]),
    ("бренд-менеджер", ["Marketing Managers"]),
    ("seo", ["Search Marketing Strategists"]),
    ("event-менеджер", ["Meeting, Convention, and Event Planners"]),
    ("gr-менеджер", ["Public Relations Specialists"]),
    ("маркетинг", ["Marketing Managers"]),

    # --- Sales ---
    ("менеджер по продажам", ["Sales Representatives"]),
    ("оператор call-центра", ["Customer Service Representatives"]),
    ("оператор поддержки", ["Customer Service Representatives"]),
    ("консультант в розничной торговле", ["Retail Salespersons"]),
    ("менеджер по закупкам", ["Purchasing Agents"]),
    ("закупщик", ["Purchasing Agents"]),
    ("аналитик продаж", ["Market Research Analysts"]),
    ("директор магазина", ["First-Line Supervisors of Retail Sales Workers"]),
    ("директор розничной сети", ["First-Line Supervisors of Retail Sales Workers"]),
    ("администратор магазина", ["First-Line Supervisors of Retail Sales Workers"]),
    ("агент по недвижимости", ["Real Estate"]),

    # --- Logistics ---
    ("директор по логистике", ["Transportation, Storage, and Distribution Managers"]),
    ("логист", ["Logisticians"]),
    ("водитель", ["Drivers"]),
    ("курьер", ["Couriers and Messengers"]),
    ("экспедитор", ["Couriers and Messengers"]),
    ("диспетчер транспорта", ["Dispatchers"]),
    ("диспетчер", ["Dispatchers"]),
    ("складской менеджер", ["Production, Planning, and Expediting Clerks"]),
    ("управляющий складом", ["Production, Planning, and Expediting Clerks"]),
    ("таможенный брокер", ["Customs Brokers"]),
    ("пилот", ["Pilots"]),
    ("бортинженер", ["Pilots"]),
    ("бортпроводник", ["Flight Attendants"]),
    ("грузчик", ["Laborers and Freight"]),
    ("дежурный по железнодорожной", ["Train"]),

    # --- Construction ---
    ("сметчик", ["Cost Estimators"]),
    ("риелтор", ["Real Estate"]),
    ("проектировщик", ["Architectural and Civil Drafters"]),
    ("отделочник", ["Painters, Construction"]),
    ("архитектор", ["Architects"]),

    # --- Agriculture ---
    ("агроном", ["Agricultural"]),
    ("агрохимик", ["Agricultural"]),
    ("зоотехник", ["Animal Breeders"]),
    ("лесник", ["Forest"]),
    ("охотовед", ["Fish and Game Wardens"]),
    ("егерь", ["Fish and Game Wardens"]),
    ("эколог-технолог", ["Environmental Science"]),
    ("эколог-лаборант", ["Environmental Science"]),
    ("ветеринарный врач", ["Veterinarians"]),
    ("ветеринарный фельдшер", ["Veterinary Technologists"]),

    # --- Security ---
    ("военный", ["Protective"]),
    ("военнослужащий", ["Protective"]),
    ("полицейский", ["Police"]),
    ("мвд", ["Police"]),
    ("частный охранник", ["Security Guards"]),
    ("охранник", ["Security Guards"]),
    ("спасатель", ["Firefighters"]),
    ("пожарный", ["Firefighters"]),

    # --- Hospitality ---
    ("менеджер отеля", ["Lodging"]),
    ("управляющий гостиницей", ["Lodging"]),
    ("шеф-повар", ["Chefs and Head Cooks"]),
    ("повар", ["Cooks"]),
    ("кондитер", ["Bakers"]),
    ("пекарь", ["Bakers"]),
    ("официант", ["Waiters and Waitresses"]),
    ("бармен", ["Bartenders"]),
    ("сомелье", ["Bartenders"]),
    ("бариста", ["Baristas"]),
    ("тур-менеджер", ["Travel Agents"]),
    ("туроператор", ["Travel Agents"]),
    ("гид", ["Tour Guides"]),
    ("экскурсовод", ["Tour Guides"]),
    ("билетер", ["Reservation and Transportation Ticket Agents"]),
    ("горничная", ["Housekeeping"]),
    ("дворецкий", ["Housekeeping"]),
    ("гардеробщик", ["Locker Room"]),
    ("дворник", ["Cleaning"]),
    ("выгульщик собак", ["Animal Caretakers"]),
    ("администратор", ["Receptionists"]),

    # --- Sports ---
    ("тренер по фитнесу", ["Exercise Trainers"]),
    ("персональный тренер", ["Exercise Trainers"]),
    ("фитнес", ["Exercise Trainers"]),
    ("спортсмен", ["Athletes and Sports Competitors"]),
    ("спортивный судья", ["Umpires, Referees"]),
    ("судья по спорту", ["Umpires, Referees"]),
    ("арбитр", ["Umpires, Referees"]),
    ("массажист", ["Massage"]),
    ("лфк", ["Physical Therapists"]),
    ("адаптивной физкультуре", ["Exercise Physiologists"]),
    ("спортивный врач", ["Sports Medicine Physicians"]),
    ("спортивный менеджер", ["Agents and Business Managers"]),
    ("тренер по плаванию", ["Coaches and Scouts"]),
    ("тренер детской", ["Coaches and Scouts"]),

    # --- Culinary ---
    ("сметанодел", ["Food Preparation Workers"]),
    ("технолог пищевой", ["Food"]),
    ("су-шеф", ["Chefs and Head Cooks"]),
    ("пиццамейкер", ["Cooks"]),
    ("мойщик посуды", ["Dishwashers"]),
    ("обвальщик", ["Butchers and Meat Cutters"]),
    ("мясник", ["Butchers and Meat Cutters"]),
    ("хостес", ["Hosts and Hostesses"]),
    ("быстрого питания", ["Fast Food"]),
    ("директор ресторана", ["Food Service Managers"]),
    ("менеджер ресторана", ["Food Service Managers"]),
    ("кальянный мастер", ["Bartenders"]),
    ("сотрудник ресторана", ["Food Service Managers"]),

    # --- Beauty ---
    ("бровист", ["Hairdressers"]),
    ("визажист", ["Makeup Artists"]),
    ("косметолог", ["Skincare Specialists"]),
    ("лазерной эпиляции", ["Skincare Specialists"]),
    ("ногтевого сервиса", ["Manicurists"]),
    ("парикмахер", ["Hairdressers"]),
    ("стилист", ["Hairdressers"]),
    ("лешмейкер", ["Manicurists"]),
    ("тату", ["Makeup Artists"]),

    # --- Extra: engineering ---
    ("каменщик", ["Stonemasons"]),
    ("картограф", ["Cartographers"]),
    ("компьютерный мастер", ["Computer User Support"]),
    ("кочегар", ["Plant and System Operators"]),
    ("оператор котельной", ["Plant and System Operators"]),
    ("маляр", ["Painters, Construction"]),
    ("штукатур", ["Painters, Construction"]),
    ("кузовному ремонту", ["Automotive"]),
    ("бытовой техники", ["Repairers"]),
    ("мастер-приёмщик", ["Automotive"]),
    ("бурильщик", ["Mining"]),
    ("машинист крана", ["Construction"]),
    ("монтер пути", ["Railroad"]),
    ("печатник", ["Printing"]),
    ("промышленный альпинист", ["Construction"]),
    ("сантехник", ["Plumbers"]),
    ("сверловщик", ["Machine"]),
    ("токарь", ["Machine"]),
    ("фрезеровщик", ["Machine"]),
    ("шлифовщик", ["Machine"]),
    ("штамповщик", ["Machine"]),
    ("формовщик", ["Machine"]),
    ("слесарь", ["Mechanical"]),
    ("термист", ["Metal"]),
    ("метролог", ["Calibration"]),
    ("станков с ЧПУ", ["Machine"]),
    ("производственной линии", ["Machine"]),
    ("охраны труда", ["Health and Safety"]),
    ("сертификации", ["Compliance"]),
    ("планово-экономического", ["Budget Analysts"]),
    ("начальник отдела контроля качества", ["Quality Control Systems Managers"]),
    ("начальник производственного", ["Industrial Production Managers"]),
    ("начальник цеха", ["Industrial Production Managers"]),
    ("начальник участка", ["Industrial Production Managers"]),
    ("начальник смены", ["Industrial Production Managers"]),
    ("начальник технологического", ["Industrial Production Managers"]),
    ("начальник отдела планирования", ["Industrial Production Managers"]),
    ("начальник рудника", ["Mining"]),
    ("начальник строительного", ["Construction Managers"]),
    ("начальник транспортного", ["Transportation"]),
    ("начальник отдела закупок", ["Purchasing Managers"]),
    ("менеджер по качеству", ["Quality Control Systems Managers"]),
    ("специалист по планированию", ["Industrial Production Managers"]),
    ("производственный директор", ["Industrial Production Managers"]),
    ("технический директор", ["Computer and Information Systems Managers"]),
    ("технолог", ["Industrial Production"]),
    ("строитель", ["Construction"]),
    ("стропальщик", ["Construction"]),
    ("транспортировщик", ["Laborers"]),
    ("шахтер", ["Mining"]),
    ("швея", ["Tailors"]),
    ("портной", ["Tailors"]),
    ("шиномонтажник", ["Automotive"]),
    ("отделочник", ["Painters, Construction"]),

    # --- Extra: sales ---
    ("категорийный менеджер", ["Buyers and Purchasing Agents"]),
    ("координатор отдела продаж", ["Sales Representatives"]),
    ("медицинский представитель", ["Sales Representatives"]),
    ("менеджер маркетплейсов", ["Online Merchants"]),
    ("оптовым продажам", ["Sales Representatives, Wholesale"]),
    ("ключевыми клиентами", ["Sales Representatives"]),
    ("партнерами", ["Sales Representatives"]),
    ("по туризму", ["Travel Agents"]),
    ("мерчандайзер", ["Merchandise Displayers"]),
    ("продавец-кассир", ["Cashiers"]),
    ("продавец-консультант", ["Retail Salespersons"]),
    ("продавец", ["Retail Salespersons"]),
    ("пункта выдачи заказов", ["Retail Salespersons"]),
    ("супервайзер", ["First-Line Supervisors of Retail Sales Workers"]),
    ("товаровед", ["Stock Clerks"]),
    ("торговый представитель", ["Sales Representatives"]),
    ("приемщик товаров", ["Stock Clerks"]),

    # --- Extra: finance ---
    ("казначей", ["Treasurers and Controllers"]),
    ("кассир-операционист", ["Tellers"]),
    ("налоговый специалист", ["Tax Preparers"]),
    ("оценщик", ["Appraisers"]),
    ("риск-менеджер", ["Financial Risk Specialists"]),
    ("взысканию задолженности", ["Bill and Account Collectors"]),
    ("по кредитованию", ["Loan Officers"]),
    ("по страхованию", ["Insurance"]),
    ("по ценообразованию", ["Financial and Investment Analysts"]),
    ("финансовый контролер", ["Financial Managers"]),
    ("финансовый менеджер", ["Financial Managers"]),
    ("начальник финансового", ["Financial Managers"]),

    # --- Extra: hospitality / security / logistics / agriculture ---
    ("капитан судна", ["Ship"]),
    ("матрос", ["Sailors"]),
    ("кондуктор", ["Bus Drivers"]),
    ("машинист поезда", ["Train"]),
    ("кладовщик", ["Stock Clerks"]),
    ("комплектовщик", ["Laborers and Freight"]),
    ("маркировщик", ["Production, Planning"]),
    ("начальник склада", ["Production, Planning"]),
    ("обходчик", ["Railroad"]),
    ("по тендерам", ["Purchasing Agents"]),
    ("упаковщик", ["Laborers and Freight"]),
    ("фасовщик", ["Laborers and Freight"]),
    ("инспектор dps", ["Police"]),
    ("инспектор миграционной", ["Customs and Border Protection"]),
    ("инспектор фсин", ["Correctional Officers"]),
    ("оперативный уполномоченный", ["Detectives and Criminal Investigators"]),
    ("судебный пристав", ["Bailiffs"]),
    ("участковый уполномоченный", ["Police"]),
    ("специалист фнс", ["Compliance Officers"]),
    ("кинолог", ["Animal Trainers"]),
    ("садовник", ["Landscaping and Groundskeeping"]),
    ("мелиоратор", ["Agricultural"]),
    ("тракторист", ["Agricultural Equipment Operators"]),
    ("механизатор", ["Agricultural Equipment Operators"]),
    ("няня", ["Nannies"]),
    ("консьерж", ["Concierges"]),
    ("оператор аттракциона", ["Amusement and Recreation Attendants"]),
    ("оператор-заправщик", ["Fuel"]),
    ("оператор химчистки", ["Cleaning"]),
    ("почтальон", ["Postal Service Mail Carriers"]),
    ("разнорабочий", ["Construction Laborers"]),
    ("тайный покупатель", ["Customer Service Representatives"]),
    ("телохранитель", ["Protective"]),
    ("уборщик", ["Cleaning"]),
    ("флорист", ["Floral Designers"]),
    ("курьер", ["Couriers and Messengers"]),

    # --- Extra: management / marketing / arts / it / education / medicine / law ---
    ("коммерческий директор", ["Chief Executives"]),
    ("консультант по стратегии", ["Management Analysts"]),
    ("менеджер продукта", ["Marketing Managers"]),
    ("методолог", ["Training and Development Specialists"]),
    ("начальник административно-хозяйственного", ["Facilities Managers"]),
    ("специалист административно-хозяйственного", ["Facilities"]),
    ("начальник службы безопасности", ["Security Managers"]),
    ("специалист службы безопасности", ["Security Management Specialists"]),
    ("комьюнити-менеджер", ["Public Relations Specialists"]),
    ("внутренним коммуникациям", ["Public Relations Specialists"]),
    ("медиапланированию", ["Market Research Analysts and Marketing Specialists"]),
    ("по рекламе", ["Marketing Managers"]),
    ("промо-менеджер", ["Marketing Managers"]),
    ("промоутер", ["Demonstrators and Product Promoters"]),
    ("специалист пресс-службы", ["Public Relations Specialists"]),
    ("сторисмейкер", ["Graphic Designers"]),
    ("трафик-менеджер", ["Market Research Analysts and Marketing Specialists"]),
    ("корректор", ["Proofreaders"]),
    ("костюмер", ["Costume Attendants"]),
    ("модель", ["Models"]),
    ("музейный смотритель", ["Curators"]),
    ("искусствовед", ["Curators"]),
    ("переводчик", ["Interpreters and Translators"]),
    ("редактор", ["Editors"]),
    ("ретушер", ["Photographers"]),
    ("бизнес-аналитик", ["Computer Systems Analysts"]),
    ("консультант sap", ["Computer Systems Analysts"]),
    ("оператор пк", ["Data Entry Keyers"]),
    ("оператор базы данных", ["Data Entry Keyers"]),
    ("внедрению и сопровождению crm", ["Computer User Support"]),
    ("информационной безопасности", ["Information Security"]),
    ("технической поддержки", ["Computer User Support"]),
    ("продуктовый аналитик", ["Data Scientists"]),
    ("куратор", ["Educational, Guidance, and Career Counselors"]),
    ("тьютор", ["Educational, Guidance, and Career Counselors"]),
    ("педагог дополнительного", ["Teachers"]),
    ("преподаватель", ["Teachers"]),
    ("заведующий аптекой", ["Pharmacists"]),
    ("заведующий отделением", ["Medical and Health Services Managers"]),
    ("медицинская сестра", ["Nurses"]),
    ("медицинский брат", ["Nurses"]),
    ("санитарка", ["Psychiatric Technicians"]),
    ("санитар", ["Psychiatric Technicians"]),
    ("фармаколог", ["Pharmacists"]),
    ("юрисконсульт", ["Lawyers"]),
    ("биотехнолог", ["Biological Science Teachers"]),

    # --- Extra: финальные хвосты ---
    ("инспектор дпс", ["Police and Sheriff"]),
    ("кастелян", ["Maids and Housekeeping"]),
    ("кладовщик", ["Shipping, Receiving"]),
    ("менеджер по вэд", ["Purchasing Agents"]),
    ("кадровому делопроизводству", ["Human Resources Assistants"]),
    ("компенсациям и льготам", ["Compensation, Benefits"]),
    ("менеджер по персоналу", ["Human Resources Specialists"]),
    ("монтажник", ["Installers"]),
    ("начальник конструкторского", ["Mechanical Engineers"]),
    ("оператор почтовой связи", ["Postal Service Clerks"]),
    ("станков с чпу", ["Machinists"]),
    ("приемщик товаров", ["Shipping, Receiving"]),
    ("ресечер", ["Human Resources Specialists"]),
    ("составитель поездов", ["Rail"]),
    ("столяр", ["Carpenters"]),
    ("табельщик", ["Payroll"]),
    ("товаровед", ["Shipping, Receiving"]),

    # --- Social ---
    ("социальный работник", ["Social Workers"]),
    ("специалист по обучению и развитию", ["Training and Development Specialists"]),
    ("l&d", ["Training and Development Specialists"]),
    ("бизнес-тренер", ["Training and Development Specialists"]),
    ("hr-аналитик", ["Human Resources Specialists"]),
    ("hr-бизнес-партнер", ["Human Resources Specialists"]),
    ("hr bp", ["Human Resources Specialists"]),
]

# motive_lifestyle по направлениям (O*NET эту шкалу не даёт)
LIFESTYLE_BY_DIRECTION = {
    "arts": 62.0, "design": 60.0, "marketing": 55.0,
    "construction": 42.0, "logistics": 42.0, "security": 40.0,
    "agriculture": 45.0, "hospitality": 42.0, "culinary": 40.0,
    "beauty": 45.0, "sports": 48.0, "medicine": 42.0,
}


def load_onet() -> dict:
    with open(ONET_FILE, encoding="utf-8") as f:
        return json.load(f)


def direction_codes(direction: str, onet: dict) -> list:
    prefixes = DIRECTION_TO_ONET.get(direction, [])
    out = []
    for code in onet["professions"]:
        for p in prefixes:
            if code.startswith(p):
                out.append(code)
                break
    return out


def find_by_title(query: str, codes: list, onet: dict):
    """Первая O*NET профессия из codes, в title которой есть query."""
    q = query.lower()
    for code in codes:
        title = onet["professions"][code].get("title", "").lower()
        if q in title:
            return code
    return None


def main() -> None:
    onet = load_onet()
    print(f"O*NET профессий: {len(onet['professions'])}")
    print(f"Наших профессий: {len(PROFESSIONS)}")
    print()

    direction_onet = {}
    for d in DIRECTIONS:
        direction_onet[d["id"]] = direction_codes(d["id"], onet)

    all_codes = list(onet["professions"].keys())
    mapped = {
        "version": "2.0",
        "description": "Условия профессий: O*NET 29.1 с матчингом по названию",
        "professions": {},
    }

    by_rule = 0
    by_fallback = 0
    no_codes = 0

    for i, prof in enumerate(PROFESSIONS):
        name = prof["name"]
        direction = prof["direction"]
        codes = direction_onet.get(direction, [])
        low = name.lower()

        soc_code = None
        matched = "fallback"

        # 1. Правила по названию
        for keyword, queries in RULES:
            if keyword in low:
                for q in queries:
                    soc_code = find_by_title(q, codes, onet)
                    if soc_code is None:
                        soc_code = find_by_title(q, all_codes, onet)
                    if soc_code:
                        matched = "rule"
                        break
                if soc_code:
                    break

        # 2. Fallback: циклический в пределах направления
        if soc_code is None and codes:
            soc_code = codes[i % len(codes)]
            matched = "fallback"

        if soc_code is None:
            no_codes += 1
            conditions = {ax: 50.0 for ax in AXES}
            confidence = 0.0
            source = "none"
        else:
            onet_prof = onet["professions"][soc_code]
            conditions = dict(onet_prof["conditions"])
            confidence = onet_prof["confidence"]
            source = "O*NET"
            if matched == "rule":
                by_rule += 1
            else:
                by_fallback += 1

        # motive_lifestyle: если 50.0 — ставим по направлению
        if abs(conditions.get("motive_lifestyle", 50.0) - 50.0) < 0.01:
            life = LIFESTYLE_BY_DIRECTION.get(direction)
            if life is not None:
                conditions["motive_lifestyle"] = life

        mapped["professions"][name] = {
            "direction": direction,
            "conditions": conditions,
            "confidence": confidence,
            "source": source,
            "onet_code": soc_code,
            "matched": matched,
        }

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(mapped, f, ensure_ascii=False, indent=2)

    print(f"Сохранено: {OUTPUT}")
    print(f"  по правилам: {by_rule}")
    print(f"  fallback:    {by_fallback}")
    print(f"  без кодов:   {no_codes}")
    print(f"  итого:       {len(PROFESSIONS)}")
    print()
    print("Примеры:")
    for nm in ("Программист-разработчик (Frontend)", "Хирург", "Бухгалтер", "Повар / Шеф-повар"):
        e = mapped["professions"].get(nm)
        if e:
            print(f"  {nm} -> {e['onet_code']} ({e['matched']}) conf={e['confidence']:.2f}")


if __name__ == "__main__":
    main()
