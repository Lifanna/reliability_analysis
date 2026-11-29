"""Выгрузить описание API (OpenAPI) для генерации типов клиента: frontend/src/api/openapi.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.api.main import create_app  # noqa: E402
from app.config import Settings  # noqa: E402

app = create_app(Settings(database_url="sqlite://", frontend_dir=Path("нет")), init_db=False)
out = ROOT / "frontend" / "src" / "api" / "openapi.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=1), encoding="utf-8")
print(f"OpenAPI: {out}")
