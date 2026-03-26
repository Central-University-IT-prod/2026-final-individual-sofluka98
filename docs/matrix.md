
| ID задания | ID критерия | Проблема/риск | Где реализовано | Как проверяется | Какие данные нужны | Статус |
|---|---|---|---|---|---|---|
| 3.4 | B2-1 | При отсутствии активного эксперимента система возвращает не default | src/main.py:evaluate_feature | test_create_feature | Feature without experiment | Done |
| 3.4 | B2-4 | Система должна быть детерминированной | src/main.py:assign_user_to_experiment (hashing) | test_experiment_lifecycle | User ID + Exp ID | Done |
| 6.4 | B5-4 | Система должна выполнять выбранное действие после срабатывания guardrail | src/main.py:check_rules | test_guardrail_trigger (implied) | Metric > Threshold | Done |
| 5.4 | B6-2 | Система должна показывать отчёт в разрезе вариантов | src/main.py:get_report | test_experiment_lifecycle | Event with decision_id | Done |
