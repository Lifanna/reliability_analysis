# Интерфейс — инструкция для разработчика

React 19 + TypeScript (строгий режим), Vite, ESLint + Prettier, Vitest + Testing Library. Node.js 22.

```
npm ci                 # зависимости
npm run dev            # http://localhost:5173, запросы /api — на сервер (start.bat, порт 8000)
npm run build          # сборка в dist/ (её раздаёт сервер на http://localhost:8000)
npm test               # тесты
npm run lint           # ESLint;  npx prettier --check src
npm run gen:api        # типы API из src/api/openapi.json (выгрузка: python ../backend/scripts/export_openapi.py)
```

Структура: `src/api` — клиент сервера; `src/app` — маршруты, разметка, выбор проекта; `src/features/*` — разделы
(компоненты, контексты, типы); `src/shared` — общие компоненты и форматирование (десятичная запятая).
