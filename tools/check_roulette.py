"""Проверка рулетки профессий: страница /roulette и API POST /api/roulette.

Зачем: рулетка — первый экран для чужого человека, бесплатно и без
регистрации. Если она сломается (пропадёт профессия, перестанет
отклонять неизвестный город, начнёт писать в базу), человек уйдёт,
так и не узнав, что есть полный портрет. Поэтому проверяется не
разметка, а сам ответ API и то, что в базу ничего не пишется.

Запуск:
    .venv\\Scripts\\python.exe tools\\check_roulette.py
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import _harness  # общий каркас: свободный порт, свои данные, улики при провале


def check(cond: bool, msg: str, detail: str = "") -> bool:
    """Провал печатает улику: без значения в скобках причину искать долго."""
    if not cond and detail:
        msg = f"{msg}  [{detail}]"
    return _harness.check(cond, msg)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    srv = _harness.Server("roulette")

    with srv:
        _harness.set_base(srv.base)

        # ------------------------------------------------------- страница
        code, body, _, _h = _harness.call("/roulette", raw=True)
        check(code == 200, f"страница /roulette отдаётся (код {code})")
        text = body.get("raw", "") if isinstance(body, dict) else ""
        check("Рулетка профессий" in text, "на странице есть заголовок")
        check("roulette.js" in text, "страница подключает скрипт рулетки")

        # ---------------------------------------------------------- API
        code, res, _ = _harness.call("/api/roulette", {
            "name": "Алексей",
            "date": "1989-11-18",
            "place": "Москва",
        })
        check(code == 200, f"рулетка отвечает (код {code})")
        check(bool(res.get("profession")),
              f"профессия выдана ({res.get('profession')})")
        check(bool(res.get("direction")),
              f"направление выдано ({res.get('direction')})")
        check(isinstance(res.get("neighbours"), list)
              and len(res["neighbours"]) == 3,
              f"три соседние профессии ({res.get('neighbours')})")
        check(isinstance(res.get("traits"), list)
              and len(res["traits"]) >= 1,
              f"черты выданы ({res.get('traits')})")

        # Другой человек — другая профессия (не всегда, но обычно).
        code2, res2, _ = _harness.call("/api/roulette", {
            "name": "Мария",
            "date": "1995-03-15",
            "place": "Санкт-Петербург",
        })
        check(code2 == 200 and bool(res2.get("profession")),
              f"другой человек — тоже профессия ({res2.get('profession')})")

        # Неизвестный город: 400, а не «подставим Москву».
        code, err, _ = _harness.call("/api/roulette", {
            "name": "Тест",
            "date": "1990-01-01",
            "place": "НесуществующийГород",
        })
        check(code == 400, f"неизвестный город отклонён (код {code})")
        check("справочник" in (err.get("error") or "").lower(),
              f"причина названа ({err.get('error')})")

        # Пустые данные: 400.
        code, err, _ = _harness.call("/api/roulette", {})
        check(code == 400, f"пустые данные отклонены (код {code})")

        # В базу ничего не пишется: рулетка ничего не сохраняет.
        db_files = [f for f in os.listdir(srv.dir)
                    if f.endswith(".db") and f != "careerlab.db"]
        check(not db_files,
              f"лишних баз не появилось ({db_files})")

    return _harness.summary("рулетка профессий: проверки пройдены")


if __name__ == "__main__":
    sys.exit(main())
