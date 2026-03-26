# LOTTY — Платформа A/B-тестирования

Внутренняя платформа A/B-тестирования, спроектированная для высокой производительности, надёжности и простоты интеграции.

## Быстрый старт

### Docker (рекомендуется)

1. **Сборка и запуск**:
```bash
docker compose up -d --build
```
API будет доступен по адресу `http://localhost:80`.

### Локальная разработка

1. **Установка зависимостей**:
```bash
pip install -r requirements.txt
```
2. **Настройка БД (опционально, приложение инициализирует БД автоматически при запуске)**:
```bash
# SQLite-база создаётся автоматически
```
3. **Запуск приложения**:
```bash
uvicorn src.main:app --reload
```
4. **Тестирование, форматирование и линтинг**:
```bash
pytest tests/ -v           # Запуск тестов
ruff format src/ tests/    # Форматирование кода
ruff check src/ tests/     # Линтинг кода
```

## Архитектура

Система следует модульной монолитной архитектуре.

### C4-диаграммы

- [C4 Context — системный контекст](docs/c4_context.mermaid)
- [C4 Container — контейнеры](docs/c4_container.mermaid)
- [C4 Component — компоненты критичного пути](docs/c4_component.mermaid)

## Отслеживание событий и метрик (B4, B5, B6)

Пороги метрик работают как guardrail-ограждения. Они сопоставляют простые условия, вычисляемые через SQL, с собранными событиями.

Пример правила для остановки эксперимента:
- **Условие**: `SELECT CASE WHEN COUNT(*) > 0 THEN 1 ELSE 0 END as triggered FROM events e JOIN user_experiments ue ON e.user_id=ue.user_id WHERE e.what='ERROR' AND ue.experiment_id=?`
- **Действие**: `STOP_EXPERIMENT <experiment_id>`

## Эксплуатационная готовность

- **Проверка liveness**: `GET /health` (возвращает HTTP 200, если процесс жив)
- **Проверка readiness**: `GET /ready` (проверяет доступность БД)
- **Метрики**: `GET /metrics` (только для Admin). Возвращает количество активных экспериментов, общее число событий и пользователей, счётчики HTTP-запросов, частоту ошибок и бизнес-метрики.
- **Логирование**: структурированные JSON-логи выводятся в stdout и сохраняются в таблицу `history` для аудита.

Пример лога:
```json
{"level": "INFO", "type": "CREATE_EXPERIMENT", "time": "2026-02-21 00:00:00,000", "details": {"id": "...", "name": "test", "_timestamp": 1234567890}}
```

## Ключевые возможности

- **Feature-флаги**: типы Boolean, String, Number.
- **Эксперименты**: мультивариантное тестирование, распределение трафика, таргетинг.
- **Отслеживание событий**: кастомные события, логика атрибуции.
- **Guardrails**: автоматическая пауза эксперимента при деградации метрик.
- **Отчётность**: результаты экспериментов в реальном времени с фильтрацией по периоду и фиксацией решений.
- **Уведомления**: email (SMTP/msmtp) и Telegram Bot API.
- **Автопилот**: автоматическая раскатка экспериментов с контролем безопасности.
- **Insights UI**: React SPA для визуализации отчётов (`/insights`).

## Карта репозитория

```
myprodfinal/
├── src/
│   ├── main.py              # Точка входа: startup, health, ready, /sql
│   ├── features.py          # Feature flags: decide, evaluate, assign
│   ├── experiments.py       # Эксперименты: CRUD, жизненный цикл, решение
│   ├── events.py            # Приём событий, типы событий
│   ├── metrics.py           # Метрики: CRUD, refresh, отчёты
│   ├── guardrails.py        # Guardrail-правила: check_rules, /rule
│   ├── notify.py            # Уведомления: email, Telegram
│   ├── autopilot.py         # Автопилот: рамп-планы, продвижение, откат
│   ├── users.py             # Авторизация: токены, роли, approvers
│   ├── utils.py             # Инфраструктура: БД, query, логирование, конфиг
│   └── scheme.sql           # Схема БД (12 таблиц, 4 индекса)
├── tests/
│   ├── conftest.py          # Фикстуры: движок БД, клиент
│   ├── test_full_flow.py    # E2E: фича → эксперимент → вариант → событие → отчёт
│   ├── test_b3_lifecycle.py # Жизненный цикл: состояния, одобрения, права
│   ├── test_b4_events.py    # События: валидация, дедупликация, атрибуция
│   ├── test_b5_b6.py        # Guardrails + фильтрация отчётов
│   ├── test_endpoints.py    # Health, ready, metrics
│   ├── test_comprehensive.py # Расширенные тесты (68 проверок)
│   └── e2e.nu               # E2E smoke-тест (nushell, 27 проверок)
├── ui/                      # React SPA (Vite + TypeScript + Tailwind)
├── docs/
│   ├── c4_context.mermaid   # C4 L1: системный контекст
│   ├── c4_container.mermaid # C4 L2: контейнеры
│   ├── c4_component.mermaid # C4 L3: компоненты (критичный путь)
│   ├── matrix.csv           # Матрица соответствия: критерий → код → тест
│   ├── adr.md               # Записи архитектурных решений
│   ├── limitations.md       # Известные ограничения и упрощения
│   └── test_report.md       # Отчёт по тестированию с покрытием
├── mock.sql                 # Демо-данные (4 пользователя, 4 эксперимента, события)
├── Dockerfile               # Продакшн-образ (multi-stage)
├── docker-compose.yml       # Запуск одной командой
├── requirements.txt         # Python-зависимости
└── pyproject.toml           # Конфигурация проекта, ruff
```

### Критичный путь (decide → event → report/guardrail)

1. **Decide:** `GET /feature` → `features.py:evaluate_feature` → `assign_user_to_experiment` → вариант + `decision_id`
2. **Event:** `POST /events` → `events.py:add_events` → валидация → вставка → `refresh_metrics` + `check_rules`
3. **Guardrail:** `check_rules` → SQL-условия → `STOP_EXPERIMENT` → пауза → `log_history`
4. **Report:** `GET /report/{id}` → `metrics.py:get_report` → метрики по вариантам с фильтрацией по времени

## Предустановленные данные

При запуске система загружает демо-данные из `mock.sql`:
- **4 пользователя**: admin (lotty@example.com / admin123), experimenter, approver, viewer
- **4 эксперимента**: LAUNCHED (button_color), COMPLETED (search_algorithm), DRAFT (show_recommendations), REVIEW (checkout_layout)
- **42 события**: EXPOSURE, CONVERSION, CLICK, ERROR
- **Guardrail-правила**, подписки на уведомления, история аудита

## Переменные окружения

| Переменная | Описание | Значение по умолчанию |
|---|---|---|
| `PROD_SECRET` | Секрет для подписи токенов | `lotty_prod_secret_2026` |
| `SMTP_PASSWORD` | Пароль SMTP для отправки email | — |
| `TELEGRAM_BOT_TOKEN` | Токен Telegram Bot API | — |

## Использование AI-агентов

При разработке проекта активно использовался AI-агент (Claude Code) в качестве инструмента ускорения разработки.

**Разделение ответственности:**

- **Архитектура и проектные решения** — принимались мной: выбор стека (FastAPI + SQLite + React), модульная структура, схема БД, жизненный цикл экспериментов, система guardrails поверх SQL-условий, автопилот как расширение правил.
- **Ядро проекта** написано мной — ключевые модули (`features.py`, `experiments.py`, `events.py`, `metrics.py`, `scheme.sql`), после чего AI-агент итерировал над кодом под плотным надсмотром.
- **AI-агент** использовался для: генерации boilerplate-кода, написания тестов, создания демо-данных, Docker-конфигурации, документации и UI-компонентов.

**Процесс работы** в целом следовал подходу, описанному в [How I Use Claude Code](https://boristane.com/blog/how-i-use-claude-code/): задачи формулировались как конкретные промпты с контекстом, результат ревьюился и корректировался вручную, а AI-агент работал в рамках чётко очерченных границ — без самостоятельных архитектурных решений.
