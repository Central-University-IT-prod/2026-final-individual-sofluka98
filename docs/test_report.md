# Отчёт о тестировании

## Результаты прогона

- **Дата**: 2026-02-24
- **Python**: 3.14.3
- **pytest**: 8.4.2
- **Тесты**: 77 пройдено, 0 провалено

## Команды запуска

```bash
# Юнит- и интеграционные тесты с покрытием
pytest tests/ -v --cov=src

# E2E smoke-тест (требует docker compose up -d)
nu tests/e2e.nu

# Линтинг и форматирование
ruff check src/ tests/
ruff format src/ tests/
```

## Покрытие кода

| Модуль | Строк | Пропущено | Покрытие |
|--------|-------|-----------|----------|
| src/autopilot.py | 69 | 10 | 86% |
| src/events.py | 50 | 2 | 96% |
| src/experiments.py | 121 | 18 | 85% |
| src/features.py | 80 | 10 | 88% |
| src/guardrails.py | 55 | 8 | 85% |
| src/main.py | 53 | 14 | 74% |
| src/metrics.py | 71 | 5 | 93% |
| src/notify.py | 82 | 18 | 78% |
| src/users.py | 59 | 10 | 83% |
| src/utils.py | 76 | 12 | 84% |
| **ИТОГО** | **856** | **137** | **84%** |

## Наборы тестов

### Базовые тесты (9)

| Тест | Описание |
|------|----------|
| test_full_flow.py::test_health_check | Проверка /health |
| test_full_flow.py::test_full_experiment_flow | Сквозной путь: фича → эксперимент → событие → отчёт |
| test_b3_lifecycle.py::test_b3_experiment_lifecycle | Жизненный цикл: DRAFT → REVIEW → APPROVED → LAUNCHED |
| test_b4_events.py::test_b4_events_validation | Валидация типов и полей событий |
| test_b4_events.py::test_b4_deduplication | Дедупликация событий через UNIQUE constraint |
| test_b4_events.py::test_b4_attribution | Атрибуция конверсий через decision_id |
| test_b5_b6.py::test_b5_guardrails | Guardrail: создание правила, срабатывание, пауза |
| test_b5_b6.py::test_b6_report_filters | Фильтрация отчётов по периоду |
| test_endpoints.py::test_health_ready_metrics | Health, ready, metrics эндпоинты |

### Расширенные тесты (68)

Покрывают: авторизацию и роли, CRUD экспериментов, все переходы состояний, одобрения (approver groups), feature-флаги (default, targeting, детерминированность), события (валидация, дедупликация, batch), guardrails (STOP, INCREASE_ROLLOUT, NOTIFY, NOTIFY_OWNER), отчёты (варианты, метрики, CSV, сегментация, data_quality), автопилот (ramp_advance, ramp_safety), уведомления (subscribe, verify, email mock, telegram mock), SQL-эндпоинт.

### E2E smoke-тест (27 проверок)

Nushell-скрипт `tests/e2e.nu` — запускается после `docker compose up -d`. Проверяет: health/ready, аутентификацию (admin + viewer), список экспериментов, детали эксперимента, feature-флаги, batch decide, события, отчёты, CSV-экспорт, сегментацию, системные метрики, guardrails, уведомления, управление ролями, автопилот.

## Примечания

- Статистическая значимость в отчётах использует заглушки (mock p-value = 0.05, CI = ±10%) — задокументировано в [limitations.md](limitations.md)
- Покрытие `src/main.py` ниже из-за middleware и startup-кода
