"""Снимки страниц интерфейса (для проверки и материалов главы 4): сервер на рабочей БД + Edge через Playwright.

Запуск: python backend/scripts/screenshots.py <папка> /network "/network#project=RBTS Bus 2 (глава 3, проверка)" ...
Действие после «#»: project=<название проекта> или click=<CSS-селектор>.
Нужны: pip install playwright; браузер Microsoft Edge (есть в Windows).
"""

import os
import sys
import threading
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from app.api.main import create_app  # noqa: E402
from app.config import get_settings  # noqa: E402

PORT = 8777
WAIT = int(os.environ.get("SHOT_WAIT", "1500"))  # ожидание после загрузки страницы, мс


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    pages = sys.argv[2:] or ["/network"]
    server = uvicorn.Server(uvicorn.Config(create_app(get_settings()), host="127.0.0.1", port=PORT,
                                           log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(150):
        try:
            httpx.get(f"http://127.0.0.1:{PORT}/api/health")
            break
        except httpx.HTTPError:
            time.sleep(0.2)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1500, "height": 900})
        errors: list[str] = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        for spec in pages:
            path, _, action = spec.partition("#")
            page.goto(f"http://127.0.0.1:{PORT}{path}")
            page.wait_for_timeout(WAIT)
            if action.startswith("project="):
                page.select_option("select[aria-label='Проект']", label=action.split("=", 1)[1])
                page.wait_for_timeout(WAIT)
            if action.startswith("click="):
                page.click(action.split("=", 1)[1])
                page.wait_for_timeout(600)
            name = (path.strip("/") or "root") + ("_" + action.split("=")[0] if action else "")
            page.screenshot(path=str(out / f"{name}.png"), full_page=True)
            print("снимок", name)
        print("ошибки в консоли:", errors[:5])
        browser.close()
    server.should_exit = True


if __name__ == "__main__":
    main()
