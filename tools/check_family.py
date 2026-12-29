r"""Проверка связи аккаунтов внутри семьи и вкладки «Тарифы».

Зачем: у ребёнка может быть свой аккаунт (например, на телефоне), а у
родителя — семейный тариф. Родитель хочет видеть со своего компьютера
анкету ребёнка и результаты его тестов, но данные чужого аккаунта не
открываются, пока ребёнок не подтвердит приглашение кодом из письма.
Отдельно проверяется вкладка «Тарифы»: описание тарифов и оплата оттуда.

Запуск:
    .venv\\Scripts\\python.exe tools\check_family.py
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import _harness  # noqa: E402  общий каркас: сервер, клиент, счётчик провалов


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    print("=" * 60)
    print("  связь аккаунтов семьи и вкладка «Тарифы»")
    print("=" * 60)

    with _harness.Server("family") as srv:
        _harness.set_base(srv.base)
        call = _harness.call

        # Первый зарегистрированный — владелец; ему нужен отдельный аккаунт,
        # чтобы не мешал проверкам (его блокировки и лимиты не касаются).
        call("/api/auth/register", {
            "email": "vladelec@example.test", "password": "kl-Test-2026",
            "name": "Владелец", "birth_date": _harness.born_aged(40),
            "consent_data": True, "consent_news": False})

        # ------------------------------------------------- родитель и ребёнок
        print("\n-- приглашение --")
        call("/api/auth/register", {
            "email": "mat@example.test", "password": "kl-Test-2026",
            "name": "Мария", "birth_date": _harness.born_aged(40),
            "consent_data": True, "consent_news": False})
        _harness.activate(srv.db, "mat@example.test", plan="family")
        _, r, jar_mat = call("/api/auth/login", {
            "email": "mat@example.test", "password": "kl-Test-2026"})
        _harness.check((r.get("user") or {}).get("plan") == "family",
                       "у родителя семейный тариф")

        call("/api/auth/register", {
            "email": "rebenok@example.test", "password": "kl-Test-2026",
            "name": "Пётр", "birth_date": _harness.born_aged(15),
            "consent_data": True, "consent_news": False})
        _harness.activate(srv.db, "rebenok@example.test", plan="school")
        _, r, jar_kid = call("/api/auth/login", {
            "email": "rebenok@example.test", "password": "kl-Test-2026"})
        _harness.check(r.get("user") is not None, "ребёнок вошёл")

        # Анкета ребёнка с ответами тестов: это и есть данные, которые
        # родитель должен увидеть.
        body = {"name": "Пётр", "date": _harness.born_aged(15),
                "time": "09:15", "place": "Москва", "country": "RU",
                "tests": {"bigfive": {"E": 60, "N": 40, "A": 70,
                                      "C": 55, "O": 65}}}
        st, prof, _ = call("/api/profiles", body, cookie=jar_kid)
        _harness.check(st == 200, f"ребёнок сохранил анкету (код {st})")
        pid = str((prof or {}).get("id") or "")

        # До связи анкета ребёнка чужая: ни один другой аккаунт её не видит.
        st, r, _ = call(f"/api/profiles/{pid}", cookie=jar_mat)
        _harness.check(st == 404,
                       f"до подтверждения родитель анкету не видит (код {st})")

        st, r, _ = call("/api/family/invite", {"email": "rebenok@example.test"},
                        cookie=jar_mat)
        _harness.check(st == 200 and r.get("ok"),
                       f"приглашение отправлено (код {st}, {r})")
        # Письмо — только уведомление: кода в нём больше нет, а само
        # приглашение ждёт в аккаунте ребёнка.
        mail = srv.mail_text()
        _harness.check("rebenok@example.test" in mail,
                       "письмо о приглашении ушло ребёнку")
        _harness.check("family_code=" not in mail,
                       "кода в письме нет — принимать в аккаунте")

        # Свой аккаунт пригласить нельзя, чужого — тоже.
        st, r, _ = call("/api/family/invite", {"email": "mat@example.test"},
                        cookie=jar_mat)
        _harness.check(st == 400 and "собственный" in (r.get("error") or ""),
                       f"свой аккаунт не приглашается (код {st})")
        st, r, _ = call("/api/family/invite", {"email": "net@example.test"},
                        cookie=jar_mat)
        _harness.check(st == 404, f"аккаунта с такой почтой нет (код {st})")

        # Школьный тариф не приглашает: это платная возможность.
        st, r, jar_kid2 = call("/api/auth/login", {
            "email": "rebenok@example.test", "password": "kl-Test-2026"})
        st, r, _ = call("/api/family/invite", {"email": "rebenok@example.test"},
                        cookie=jar_kid2)
        _harness.check(st == 403, f"ребёнок не приглашает сам (код {st})")

        # -------------------------------------------------- принятие в аккаунте
        print("\n-- приглашение в аккаунте ребёнка --")
        st, r, _ = call("/api/family", cookie=jar_kid)
        _harness.check(bool((r or {}).get("invited")),
                       "ребёнок видит приглашение")

        # Отклонение: связь не создаётся, приглашение исчезает.
        st, r, _ = call("/api/family/decline", {}, cookie=jar_kid)
        _harness.check(st == 200 and r.get("ok"),
                       f"ребёнок отклонил приглашение (код {st})")
        st, r, _ = call("/api/family", cookie=jar_kid)
        _harness.check(not (r or {}).get("invited"),
                       "после отказа приглашения нет")
        st, r, _ = call(f"/api/profiles/{pid}", cookie=jar_mat)
        _harness.check(st == 404,
                       f"после отказа родитель анкету не видит (код {st})")
        st, r, _ = call("/api/family/accept", {}, cookie=jar_kid)
        _harness.check(st == 400, f"без приглашения принять нельзя (код {st})")

        # Родитель приглашает снова, ребёнок принимает. Отклонённое
        # приглашение удалено, поэтому это свежая строка связи.
        st, r, _ = call("/api/family/invite", {"email": "rebenok@example.test"},
                        cookie=jar_mat)
        _harness.check(st == 200 and r.get("ok") and not r.get("again"),
                       f"приглашение после отказа отправлено заново (код {st}, {r})")
        st, r, _ = call("/api/family", cookie=jar_kid)
        _harness.check(bool((r or {}).get("invited")),
                       "ребёнок снова видит приглашение")
        st, r, _ = call("/api/family/accept", {}, cookie=jar_kid)
        _harness.check(st == 200 and r.get("ok"),
                       f"ребёнок принял приглашение (код {st}, {r})")

        st, r, _ = call(f"/api/profiles/{pid}", cookie=jar_mat)
        _harness.check(st == 200,
                       f"после подтверждения родитель видит анкету (код {st})")
        _harness.check((r or {}).get("id") == pid, "это та самая анкета")

        # Результаты тестов — часть анкеты: родитель видит и их.
        tests = ((r or {}).get("tests") or {})
        _harness.check(bool(tests), "видны ответы тестов ребёнка")

        # Родитель смотрит, но не редактирует чужую анкету.
        st, r, _ = call("/api/profiles", {**body, "id": pid}, cookie=jar_mat)
        _harness.check(st == 403, f"чужую анкету родитель не перезаписывает (код {st})")

        st, r, _ = call("/api/family", cookie=jar_mat)
        kids = (r or {}).get("children") or []
        _harness.check(len(kids) == 1 and kids[0]["status"] == "confirmed",
                       "в списке семьи ребёнок подтверждён")
        _harness.check(bool((kids[0] if kids else {}).get("profile")),
                       "в списке видна карточка анкеты ребёнка")

        # Чужой аккаунт по-прежнему ничего не видит.
        call("/api/auth/register", {
            "email": "storona@example.test", "password": "kl-Test-2026",
            "name": "Сторона", "birth_date": _harness.born_aged(30),
            "consent_data": True, "consent_news": False})
        _harness.activate(srv.db, "storona@example.test", plan="family")
        _, _, jar_other = call("/api/auth/login", {
            "email": "storona@example.test", "password": "kl-Test-2026"})
        st, r, _ = call(f"/api/profiles/{pid}", cookie=jar_other)
        _harness.check(st == 404,
                       f"чужой аккаунт анкету ребёнка не видит (код {st})")

        # ------------------------------------------------------- вкладка тарифов
        print("\n-- вкладка «Тарифы» --")
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            print("  (playwright не установлен — проверка интерфейса пропущена)")
        else:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                page = browser.new_page(viewport={"width": 1400, "height": 1000})
                errs: list[str] = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.goto(srv.base + "/", wait_until="networkidle", timeout=60000)
                page.wait_for_timeout(500)
                page.click("#guestLoginLink")
                page.wait_for_timeout(300)
                page.fill("#guestLoginEmail", "mat@example.test")
                page.fill("#guestLoginPass", "kl-Test-2026")
                page.click("#guestLoginBtn")
                page.wait_for_timeout(1500)
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(1200)

                tab = page.locator('.tab[data-view="plans"]')
                _harness.check(tab.is_visible(), "вкладка «Тарифы» есть в шапке")
                tab.click()
                page.wait_for_timeout(800)
                cards = page.locator("#plansViewPick .planPickItem")
                _harness.check(cards.count() >= 2,
                               f"тарифы с описаниями показаны ({cards.count()})")
                text = page.inner_text("#plansViewPick").lower()
                _harness.check("семейный" in text and "взрослый" in text,
                               "названия тарифов на месте")
                _harness.check("₽" in text, "цены на месте")
                _harness.check(page.is_visible("#plansViewPay"),
                               "кнопка оплаты на вкладке тарифов")

                # Вкладка «Семья» у родителя: список и приглашение.
                page.locator('.tab[data-view="people"]').click()
                page.wait_for_timeout(900)
                fam = page.inner_text("#familyList")
                _harness.check("rebenok@example.test" in fam,
                               "в семье видно приглашённого ребёнка")
                _harness.check("Big Five" in fam,
                               "в семье видно, какие тесты прошёл ребёнок")
                _harness.check(page.is_visible("#familyInvite"),
                               "родителю видно поле приглашения")
                # Поле почты — короткое, а не во всю ширину блока.
                box = page.locator("#familyEmail").bounding_box() or {}
                _harness.check(box.get("width", 0) < 400,
                               f"поле почты компактное ({box.get('width', 0):.0f} px)")
                # Ошибка приглашения видна: раньше она уходила в скрытый
                # #familyMsg, и человек думал, что ничего не вышло.
                page.fill("#familyEmail", "net@example.test")
                page.click("#familyInviteBtn")
                page.wait_for_timeout(900)
                _harness.check(page.is_visible("#familyMsg"),
                               "ошибка приглашения видна в блоке семьи")
                msg_text = page.inner_text("#familyMsg")
                _harness.check("нет аккаунта" in msg_text,
                               f"причина названа ({msg_text!r})")

                # Открыть анкету ребёнка: плашка и возврат к своей анкете.
                page.locator("#familyList [data-open]").first.click()
                page.wait_for_timeout(1500)
                _harness.check(page.is_visible("#familyViewBar"),
                               "открыта анкета ребёнка — видна плашка")
                _harness.check(page.locator("#profileSubmit").is_hidden(),
                               "у чужой анкеты кнопка сохранения скрыта")
                page.click("#familyBackBtn")
                page.wait_for_timeout(1200)
                _harness.check(page.locator("#familyViewBar").count() == 0,
                               "возврат к своей анкете убирает плашку")
                _harness.check(not errs, f"ошибок в консоли нет ({errs[:3]})")
                browser.close()

        # ------------------------------------------------------------- отключение
        print("\n-- отключение связи --")
        # Родитель убирает связь: доступ к анкете ребёнка закрывается сразу,
        # сами данные остаются в его аккаунте.
        kid_id = _harness.user_id(srv.db, "rebenok@example.test")
        st, r, _ = call(f"/api/family/{kid_id}", cookie=jar_mat, method="DELETE")
        _harness.check(st == 200 and r.get("ok"),
                       f"связь отключена (код {st})")
        st, r, _ = call(f"/api/profiles/{pid}", cookie=jar_mat)
        _harness.check(st == 404,
                       f"после отключения анкета снова скрыта (код {st})")
        _harness.check("family_unlink=" in srv.mail_text(),
                       "ребёнку ушло письмо об отключении")

        # ------------------------------------------- приглашение и принятие в UI
        print("\n-- принятие приглашения в аккаунте ребёнка (интерфейс) --")
        st, r, _ = call("/api/family/invite", {"email": "rebenok@example.test"},
                        cookie=jar_mat)
        _harness.check(st == 200 and r.get("ok"),
                       f"приглашение после отключения отправлено (код {st})")
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            print("  (playwright не установлен — проверка интерфейса пропущена)")
        else:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                page = browser.new_page(viewport={"width": 1400, "height": 1000})
                errs: list[str] = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.goto(srv.base + "/", wait_until="networkidle", timeout=60000)
                page.wait_for_timeout(500)
                page.click("#guestLoginLink")
                page.wait_for_timeout(300)
                page.fill("#guestLoginEmail", "rebenok@example.test")
                page.fill("#guestLoginPass", "kl-Test-2026")
                page.click("#guestLoginBtn")
                page.wait_for_timeout(1500)
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(1200)
                # Ребёнку вкладка «Семья» не нужна: приглашение видно
                # плашкой прямо в профиле, там же кнопки «Принять» и
                # «Отклонить».
                _harness.check(page.locator('.tab[data-view="people"]').is_hidden(),
                               "у ребёнка вкладки «Семья» нет")
                _harness.check(page.is_visible("#familyInviteBar"),
                               "в профиле видна плашка приглашения")
                _harness.check(page.is_visible("#familyAcceptBtn"),
                               "ребёнок видит кнопку «Принять»")
                _harness.check(page.is_visible("#familyDeclineBtn"),
                               "ребёнок видит кнопку «Отклонить»")
                _harness.check(page.locator("#familyCode").count() == 0,
                               "клеток для кода больше нет")
                page.click("#familyAcceptBtn")
                page.wait_for_timeout(1500)
                _harness.check(page.locator("#familyInviteBar").count() == 0,
                               "после принятия плашка приглашения исчезла")
                _harness.check(not errs, f"ошибок в консоли нет ({errs[:3]})")
                browser.close()
        st, r, _ = call(f"/api/profiles/{pid}", cookie=jar_mat)
        _harness.check(st == 200,
                       f"после принятия через интерфейс анкета видна (код {st})")
        st, r, _ = call("/api/family", cookie=jar_kid)
        parent = (r or {}).get("parent") or {}
        _harness.check(parent.get("email") == "mat@example.test",
                       f"ребёнок видит подключённого родителя ({parent})")

        # Приглашать может только родитель: даже если у самого ребёнка
        # окажется семейный тариф, он не превращается в родителя и чужие
        # аккаунты приглашать не может.
        _harness.activate(srv.db, "rebenok@example.test", plan="family")
        st, r, _ = call("/api/family/invite", {"email": "storona@example.test"},
                        cookie=jar_kid)
        _harness.check(st == 403 and "ребёнок" in (r.get("error") or ""),
                       f"подключённый ребёнок не приглашает других (код {st}, {r})")
        _harness.activate(srv.db, "rebenok@example.test", plan="school")

        # ---------------------------------------------------------------- предел
        print("\n-- предел подключённых аккаунтов --")
        # Без счётчика «подключить, отключить, подключить следующего» давало
        # бы данные любому числу людей за одну оплату.
        made = 0
        for i in range(1, 9):
            email = f"sem{i}@example.test"
            st, _, _ = call("/api/auth/register", {
                "email": email, "password": "kl-Test-2026", "name": f"Человек {i}",
                "birth_date": _harness.born_aged(16),
                "consent_data": True, "consent_news": False})
            if st != 200:
                break
            made += 1
            st, r, _ = call("/api/family/invite", {"email": email}, cookie=jar_mat)
            if st != 200:
                break
        # Один ребёнок уже подключён, значит свободных мест осталось 7.
        st, r, _ = call("/api/family/invite", {"email": "storona@example.test"},
                        cookie=jar_mat)
        _harness.check(st == 403,
                       f"восьмое место закрыто (код {st}, отправлено {made})")
        _harness.check("предел" in ((r or {}).get("error") or ""),
                       f"предел назван ({(r or {}).get('error')!r})")

    return _harness.summary()


if __name__ == "__main__":
    raise SystemExit(main())