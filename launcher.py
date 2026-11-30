"""Career Lab launcher: double-click safe, no console window.

Run by `Career Lab.lnk` via pythonw.exe. It answers three questions:

1. Is the server already answering on PORT?  -> just open the browser.
2. Is the port held by a zombie that does not answer? -> kill it, then start.
3. Otherwise -> start `app.py` detached, wait until it answers, open browser.

Everything is logged to careerlab.log next to this file, because pythonw.exe
has no console and a silent failure is exactly the bug this file exists to fix.
"""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8010
URL = f"http://127.0.0.1:{PORT}/"
LOG = os.path.join(HERE, "careerlab.log")
APP = os.path.join(HERE, "app.py")


def log(msg: str) -> None:
    try:
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except OSError:
        pass


def answering(timeout: float = 2.0) -> bool:
    """True if something on PORT serves HTTP."""
    import urllib.request
    try:
        with urllib.request.urlopen(URL, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def port_busy() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=0.5):
            return True
    except OSError:
        return False


def stale_pids() -> list[int]:
    """PIDs listening on PORT, parsed from netstat (no external deps)."""
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"],
                         capture_output=True, text=True, errors="replace")
    pids: set[int] = set()
    for line in out.stdout.splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[0].upper() != "tcp":
            continue
        if parts[1].endswith(f":{PORT}") and parts[3].upper() == "listen":
            try:
                pids.add(int(parts[-1]))
            except ValueError:
                pass
    return sorted(p for p in pids if p > 4)


def kill(pids: list[int]) -> None:
    for pid in pids:
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                           capture_output=True)
            log(f"killed stale pid {pid}")
        except OSError as exc:
            log(f"could not kill {pid}: {exc}")


def start_server() -> None:
    py = os.path.join(HERE, ".venv", "Scripts", "pythonw.exe")
    if not os.path.exists(py):
        py = "pythonw.exe"
    flags = 0
    if os.name == "nt":
        # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP — the child must not
        # inherit our (nonexistent) console nor keep us waiting.
        flags = 0x00000008 | 0x00000200
    subprocess.Popen([py, APP, "--no-browser"],
                     cwd=HERE, close_fds=True, creationflags=flags,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log("server spawned")


def main() -> int:
    if answering():
        log("already running, opening browser")
        webbrowser.open(URL)
        return 0

    if port_busy():
        log("port held but not answering — clearing stale instance")
        kill(stale_pids())
        time.sleep(1.0)

    start_server()

    for _ in range(20):          # up to ~10 s
        time.sleep(0.5)
        if answering():
            log("server up, opening browser")
            webbrowser.open(URL)
            return 0

    log("FAILED to come up; see careerlab.log tail from app.py")
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            0,
            "Не удалось запустить Career Lab на http://127.0.0.1:8010/\n\n"
            f"Подробности: {LOG}",
            "Career Lab", 0x10)
    except Exception:
        pass
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:                       # noqa: BLE001
        log(f"launcher crashed: {exc!r}")
        raise
