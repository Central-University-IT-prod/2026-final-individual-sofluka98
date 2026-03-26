-- ============================================================
-- LOTTY — Платформа A/B-тестирования: демо-данные
-- Идемпотентный: безопасно запускать повторно (ON CONFLICT DO NOTHING)
-- ============================================================

-- ======================== Пользователи ========================
-- Пароли: admin123, exp123, app123, view123
INSERT INTO users (id, email, password_hash, role) VALUES
  ('u-admin-001',  'lotty@example.com',        '$2b$12$8mavxYk2pN2sOvSsahPqQ.fY6l7gqWSrTp2Vh36BO1BbX0hIxebAm', 'Admin'),
  ('u-exp-001',    'experimenter@example.com',  '$2b$12$11jSxd7HEDUl2icev3rhIuTe3Eb0OKljBrSrV.gYbW37SA7d3mU0q', 'Experimenter'),
  ('u-app-001',    'approver@example.com',      '$2b$12$ko.VNreU3I7y3r8mpv/N1u69ojk71lQmrxj3BaISjM6oEQF7fULg6', 'Approver'),
  ('u-view-001',   'viewer@example.com',        '$2b$12$PDmqH7aoTuZNB11laKyc4OcrtF3YNbdTLaeN6IXlbVxGLLF3TB6Du', 'Viewer')
ON CONFLICT DO NOTHING;

-- Группа одобрителей: approver может одобрять эксперименты experimenter'а
INSERT INTO experimenter_approvers (experimenter_id, approver_id) VALUES
  ('u-exp-001', 'u-app-001')
ON CONFLICT DO NOTHING;

-- ======================== Типы событий ========================
-- EXPOSURE и CONVERSION уже создаются в scheme.sql
INSERT INTO event_types (name, description, required_parameters, should_be_shown) VALUES
  ('CLICK',       'Пользователь кликнул по элементу',       '{}', 1),
  ('ERROR',       'Клиентская ошибка',                       '{}', 1),
  ('LATENCY',     'Замер задержки ответа',                   '{}', 1),
  ('ADD_FAVORITE','Пользователь добавил в избранное',        '{}', 1),
  ('PURCHASE',    'Пользователь совершил покупку',           '{}', 1),
  ('PAGE_VIEW',   'Пользователь просмотрел страницу',       '{}', 0)
ON CONFLICT DO NOTHING;

-- ======================== Фичи ========================
INSERT INTO features (name, default_value, type) VALUES
  ('button_color',        'green',  'string'),
  ('search_algorithm',    'v1',     'string'),
  ('show_recommendations','false',  'bool'),
  ('checkout_layout',     'classic','string')
ON CONFLICT DO NOTHING;

-- ======================== Эксперименты ========================

-- 1. button_color A/B тест — LAUNCHED (основной сценарий из task.md)
INSERT INTO experiments (id, feature_name, name, state, version, fraction, owner, targeting) VALUES
  ('exp-btn-001', 'button_color', 'Button Color: Blue vs Red', 'LAUNCHED', 3, 0.2, 'u-exp-001', '1=1')
ON CONFLICT DO NOTHING;

-- 2. search_algorithm тест — COMPLETED с решением о раскатке
INSERT INTO experiments (id, feature_name, name, state, version, fraction, owner, targeting, outcome, justification) VALUES
  ('exp-search-001', 'search_algorithm', 'Search V2 Ranking', 'COMPLETED', 2, 0.5, 'u-exp-001', '1=1', 'rollout', 'V2 показал +12% конверсии без деградации задержки и частоты ошибок. Раскатываем на 100%.')
ON CONFLICT DO NOTHING;

-- 3. recommendations — DRAFT (ещё не на ревью)
INSERT INTO experiments (id, feature_name, name, state, version, fraction, owner, targeting) VALUES
  ('exp-rec-001', 'show_recommendations', 'Show Recommendations Block', 'DRAFT', 1, 0.1, 'u-exp-001', '1=1')
ON CONFLICT DO NOTHING;

-- 4. checkout_layout — REVIEW (ожидает одобрения)
INSERT INTO experiments (id, feature_name, name, state, version, fraction, owner, targeting) VALUES
  ('exp-chk-001', 'checkout_layout', 'New Checkout Layout', 'REVIEW', 1, 0.3, 'u-exp-001', '1=1')
ON CONFLICT DO NOTHING;

-- ======================== Варианты ========================

-- button_color варианты (blue 50%, red 50% в пределах 20% фракции эксперимента)
INSERT INTO experiment_variant (id, experiment_id, value, fraction) VALUES
  ('var-btn-blue', 'exp-btn-001', 'blue', 0.5),
  ('var-btn-red',  'exp-btn-001', 'red',  0.5)
ON CONFLICT DO NOTHING;

-- search_algorithm варианты
INSERT INTO experiment_variant (id, experiment_id, value, fraction) VALUES
  ('var-search-v1', 'exp-search-001', 'v1', 0.5),
  ('var-search-v2', 'exp-search-001', 'v2', 0.5)
ON CONFLICT DO NOTHING;

-- recommendations варианты
INSERT INTO experiment_variant (id, experiment_id, value, fraction) VALUES
  ('var-rec-on',  'exp-rec-001', 'true',  0.5),
  ('var-rec-off', 'exp-rec-001', 'false', 0.5)
ON CONFLICT DO NOTHING;

-- checkout варианты
INSERT INTO experiment_variant (id, experiment_id, value, fraction) VALUES
  ('var-chk-new',     'exp-chk-001', 'modern',  0.5),
  ('var-chk-classic', 'exp-chk-001', 'classic', 0.5)
ON CONFLICT DO NOTHING;

-- ======================== Одобрения ========================

-- Admin одобрил button_color эксперимент (score=2, достаточно)
INSERT INTO approves (id, approver, experiment) VALUES
  ('appr-001', 'u-admin-001', 'exp-btn-001')
ON CONFLICT DO NOTHING;

-- Approver одобрил button_color эксперимент
INSERT INTO approves (id, approver, experiment) VALUES
  ('appr-002', 'u-app-001', 'exp-btn-001')
ON CONFLICT DO NOTHING;

-- Admin одобрил search эксперимент
INSERT INTO approves (id, approver, experiment) VALUES
  ('appr-003', 'u-admin-001', 'exp-search-001')
ON CONFLICT DO NOTHING;

-- ======================== Метрики ========================

-- button_color метрики
INSERT INTO metrics (id, experiment_id, name, description, main, attribution) VALUES
  ('met-btn-conv', 'exp-btn-001', 'Конверсия', 'COUNT(DISTINCT CASE WHEN e.what=''CONVERSION'' THEN e.user_id END) * 1.0 / NULLIF(COUNT(DISTINCT CASE WHEN e.what=''EXPOSURE'' THEN e.user_id END), 0)', 1, 'CONFIRMED_EXPOSURE'),
  ('met-btn-err',  'exp-btn-001', 'Доля ошибок', 'COUNT(CASE WHEN e.what=''ERROR'' THEN 1 END) * 1.0 / NULLIF(COUNT(*), 0)', 0, 'ANY')
ON CONFLICT DO NOTHING;

-- search метрики
INSERT INTO metrics (id, experiment_id, name, description, main, attribution) VALUES
  ('met-search-conv', 'exp-search-001', 'Конверсия', 'COUNT(DISTINCT CASE WHEN e.what=''CONVERSION'' THEN e.user_id END) * 1.0 / NULLIF(COUNT(DISTINCT CASE WHEN e.what=''EXPOSURE'' THEN e.user_id END), 0)', 1, 'CONFIRMED_EXPOSURE'),
  ('met-search-lat',  'exp-search-001', 'Средняя задержка (мс)', 'AVG(CAST(json_extract(e.parameters, ''$.latency_ms'') AS REAL))', 0, 'ANY')
ON CONFLICT DO NOTHING;

-- ======================== Назначения пользователей (стикинг) ========================

-- 20 симулированных пользователей, назначенных на варианты button_color
INSERT INTO user_experiments (user_id, experiment_id, variant_id, assigned_at, status) VALUES
  ('user-001', 'exp-btn-001', 'var-btn-blue', '2026-02-20 10:00:00', 'ENABLED'),
  ('user-002', 'exp-btn-001', 'var-btn-red',  '2026-02-20 10:01:00', 'ENABLED'),
  ('user-003', 'exp-btn-001', 'var-btn-blue', '2026-02-20 10:02:00', 'ENABLED'),
  ('user-004', 'exp-btn-001', 'var-btn-red',  '2026-02-20 10:03:00', 'ENABLED'),
  ('user-005', 'exp-btn-001', 'var-btn-blue', '2026-02-20 10:04:00', 'ENABLED'),
  ('user-006', 'exp-btn-001', 'var-btn-red',  '2026-02-20 10:05:00', 'ENABLED'),
  ('user-007', 'exp-btn-001', 'var-btn-blue', '2026-02-20 10:06:00', 'ENABLED'),
  ('user-008', 'exp-btn-001', 'var-btn-red',  '2026-02-20 10:07:00', 'ENABLED'),
  ('user-009', 'exp-btn-001', 'var-btn-blue', '2026-02-20 10:08:00', 'ENABLED'),
  ('user-010', 'exp-btn-001', 'var-btn-red',  '2026-02-20 10:09:00', 'ENABLED'),
  ('user-011', 'exp-btn-001', 'var-btn-blue', '2026-02-20 11:00:00', 'ENABLED'),
  ('user-012', 'exp-btn-001', 'var-btn-red',  '2026-02-20 11:01:00', 'ENABLED'),
  ('user-013', 'exp-btn-001', 'var-btn-blue', '2026-02-20 11:02:00', 'ENABLED'),
  ('user-014', 'exp-btn-001', 'var-btn-red',  '2026-02-20 11:03:00', 'ENABLED'),
  ('user-015', 'exp-btn-001', 'var-btn-blue', '2026-02-20 11:04:00', 'ENABLED'),
  ('user-016', 'exp-btn-001', 'var-btn-red',  '2026-02-20 11:05:00', 'ENABLED'),
  ('user-017', 'exp-btn-001', 'var-btn-blue', '2026-02-20 11:06:00', 'ENABLED'),
  ('user-018', 'exp-btn-001', 'var-btn-red',  '2026-02-20 11:07:00', 'ENABLED'),
  ('user-019', 'exp-btn-001', 'var-btn-blue', '2026-02-20 12:00:00', 'ENABLED'),
  ('user-020', 'exp-btn-001', 'var-btn-red',  '2026-02-20 12:01:00', 'ENABLED')
ON CONFLICT DO NOTHING;

-- Назначения для search эксперимента (завершён)
INSERT INTO user_experiments (user_id, experiment_id, variant_id, assigned_at, status) VALUES
  ('user-001', 'exp-search-001', 'var-search-v2', '2026-02-10 09:00:00', 'ENABLED'),
  ('user-002', 'exp-search-001', 'var-search-v1', '2026-02-10 09:01:00', 'ENABLED'),
  ('user-003', 'exp-search-001', 'var-search-v2', '2026-02-10 09:02:00', 'ENABLED'),
  ('user-004', 'exp-search-001', 'var-search-v1', '2026-02-10 09:03:00', 'ENABLED'),
  ('user-005', 'exp-search-001', 'var-search-v2', '2026-02-10 09:04:00', 'ENABLED'),
  ('user-006', 'exp-search-001', 'var-search-v1', '2026-02-10 09:05:00', 'ENABLED'),
  ('user-007', 'exp-search-001', 'var-search-v2', '2026-02-10 09:06:00', 'ENABLED'),
  ('user-008', 'exp-search-001', 'var-search-v1', '2026-02-10 09:07:00', 'ENABLED'),
  ('user-009', 'exp-search-001', 'var-search-v2', '2026-02-10 09:08:00', 'ENABLED'),
  ('user-010', 'exp-search-001', 'var-search-v1', '2026-02-10 09:09:00', 'ENABLED')
ON CONFLICT DO NOTHING;

-- ======================== События ========================
-- Эксперимент button_color: события EXPOSURE + CONVERSION с decision_id

-- Экспозиции синего варианта
INSERT INTO events (id, user_id, ts, where_url, what, parameters, decision_id) VALUES
  ('ev-001', 'user-001', '2026-02-20 10:00:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"ios","country":"RU"}',     'exp-btn-001:var-btn-blue:user-001'),
  ('ev-002', 'user-003', '2026-02-20 10:02:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-blue:user-003'),
  ('ev-003', 'user-005', '2026-02-20 10:04:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"ios","country":"KZ"}',     'exp-btn-001:var-btn-blue:user-005'),
  ('ev-004', 'user-007', '2026-02-20 10:06:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-blue:user-007'),
  ('ev-005', 'user-009', '2026-02-20 10:08:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"ios","country":"RU"}',     'exp-btn-001:var-btn-blue:user-009'),
  ('ev-006', 'user-011', '2026-02-20 11:00:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"web","country":"RU"}',     'exp-btn-001:var-btn-blue:user-011'),
  ('ev-007', 'user-013', '2026-02-20 11:02:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"ios","country":"KZ"}',     'exp-btn-001:var-btn-blue:user-013'),
  ('ev-008', 'user-015', '2026-02-20 11:04:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-blue:user-015'),
  ('ev-009', 'user-017', '2026-02-20 11:06:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"ios","country":"RU"}',     'exp-btn-001:var-btn-blue:user-017'),
  ('ev-010', 'user-019', '2026-02-20 12:00:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"web","country":"KZ"}',     'exp-btn-001:var-btn-blue:user-019')
ON CONFLICT DO NOTHING;

-- Экспозиции красного варианта
INSERT INTO events (id, user_id, ts, where_url, what, parameters, decision_id) VALUES
  ('ev-011', 'user-002', '2026-02-20 10:01:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-red:user-002'),
  ('ev-012', 'user-004', '2026-02-20 10:03:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"ios","country":"RU"}',     'exp-btn-001:var-btn-red:user-004'),
  ('ev-013', 'user-006', '2026-02-20 10:05:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"android","country":"KZ"}', 'exp-btn-001:var-btn-red:user-006'),
  ('ev-014', 'user-008', '2026-02-20 10:07:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"ios","country":"RU"}',     'exp-btn-001:var-btn-red:user-008'),
  ('ev-015', 'user-010', '2026-02-20 10:09:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"web","country":"RU"}',     'exp-btn-001:var-btn-red:user-010'),
  ('ev-016', 'user-012', '2026-02-20 11:01:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-red:user-012'),
  ('ev-017', 'user-014', '2026-02-20 11:03:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"ios","country":"KZ"}',     'exp-btn-001:var-btn-red:user-014'),
  ('ev-018', 'user-016', '2026-02-20 11:05:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-red:user-016'),
  ('ev-019', 'user-018', '2026-02-20 11:07:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"web","country":"RU"}',     'exp-btn-001:var-btn-red:user-018'),
  ('ev-020', 'user-020', '2026-02-20 12:01:01', '/checkout', 'EXPOSURE', '{"screen":"checkout","platform":"ios","country":"RU"}',     'exp-btn-001:var-btn-red:user-020')
ON CONFLICT DO NOTHING;

-- Конверсии синего варианта (7 из 10 = 70% конверсия)
INSERT INTO events (id, user_id, ts, where_url, what, parameters, decision_id) VALUES
  ('ev-021', 'user-001', '2026-02-20 10:00:30', '/checkout', 'CONVERSION', '{"screen":"checkout","platform":"ios","country":"RU"}',     'exp-btn-001:var-btn-blue:user-001'),
  ('ev-022', 'user-003', '2026-02-20 10:02:45', '/checkout', 'CONVERSION', '{"screen":"checkout","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-blue:user-003'),
  ('ev-023', 'user-005', '2026-02-20 10:04:20', '/checkout', 'CONVERSION', '{"screen":"checkout","platform":"ios","country":"KZ"}',     'exp-btn-001:var-btn-blue:user-005'),
  ('ev-024', 'user-007', '2026-02-20 10:06:15', '/checkout', 'CONVERSION', '{"screen":"checkout","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-blue:user-007'),
  ('ev-025', 'user-011', '2026-02-20 11:00:25', '/checkout', 'CONVERSION', '{"screen":"checkout","platform":"web","country":"RU"}',     'exp-btn-001:var-btn-blue:user-011'),
  ('ev-026', 'user-015', '2026-02-20 11:04:30', '/checkout', 'CONVERSION', '{"screen":"checkout","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-blue:user-015'),
  ('ev-027', 'user-019', '2026-02-20 12:00:40', '/checkout', 'CONVERSION', '{"screen":"checkout","platform":"web","country":"KZ"}',     'exp-btn-001:var-btn-blue:user-019')
ON CONFLICT DO NOTHING;

-- Конверсии красного варианта (4 из 10 = 40% конверсия)
INSERT INTO events (id, user_id, ts, where_url, what, parameters, decision_id) VALUES
  ('ev-028', 'user-002', '2026-02-20 10:01:30', '/checkout', 'CONVERSION', '{"screen":"checkout","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-red:user-002'),
  ('ev-029', 'user-004', '2026-02-20 10:03:25', '/checkout', 'CONVERSION', '{"screen":"checkout","platform":"ios","country":"RU"}',     'exp-btn-001:var-btn-red:user-004'),
  ('ev-030', 'user-010', '2026-02-20 10:09:35', '/checkout', 'CONVERSION', '{"screen":"checkout","platform":"web","country":"RU"}',     'exp-btn-001:var-btn-red:user-010'),
  ('ev-031', 'user-018', '2026-02-20 11:07:20', '/checkout', 'CONVERSION', '{"screen":"checkout","platform":"web","country":"RU"}',     'exp-btn-001:var-btn-red:user-018')
ON CONFLICT DO NOTHING;

-- Some click events
INSERT INTO events (id, user_id, ts, where_url, what, parameters, decision_id) VALUES
  ('ev-032', 'user-001', '2026-02-20 10:00:15', '/checkout', 'CLICK', '{"element":"buy_button","platform":"ios","country":"RU"}',     'exp-btn-001:var-btn-blue:user-001'),
  ('ev-033', 'user-003', '2026-02-20 10:02:20', '/checkout', 'CLICK', '{"element":"buy_button","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-blue:user-003'),
  ('ev-034', 'user-002', '2026-02-20 10:01:15', '/checkout', 'CLICK', '{"element":"buy_button","platform":"android","country":"RU"}', 'exp-btn-001:var-btn-red:user-002'),
  ('ev-035', 'user-006', '2026-02-20 10:05:12', '/checkout', 'CLICK', '{"element":"buy_button","platform":"android","country":"KZ"}', 'exp-btn-001:var-btn-red:user-006')
ON CONFLICT DO NOTHING;

-- A couple of error events (red variant has more errors)
INSERT INTO events (id, user_id, ts, where_url, what, parameters, decision_id) VALUES
  ('ev-036', 'user-008', '2026-02-20 10:07:10', '/checkout', 'ERROR', '{"code":"500","message":"payment_timeout","platform":"ios"}',       'exp-btn-001:var-btn-red:user-008'),
  ('ev-037', 'user-016', '2026-02-20 11:05:10', '/checkout', 'ERROR', '{"code":"503","message":"service_unavailable","platform":"android"}','exp-btn-001:var-btn-red:user-016')
ON CONFLICT DO NOTHING;

-- Search experiment events (completed)
INSERT INTO events (id, user_id, ts, where_url, what, parameters, decision_id) VALUES
  ('ev-040', 'user-001', '2026-02-10 09:00:01', '/search', 'EXPOSURE',   '{"platform":"ios","country":"RU","latency_ms":"120"}',     'exp-search-001:var-search-v2:user-001'),
  ('ev-041', 'user-002', '2026-02-10 09:01:01', '/search', 'EXPOSURE',   '{"platform":"android","country":"RU","latency_ms":"95"}',  'exp-search-001:var-search-v1:user-002'),
  ('ev-042', 'user-003', '2026-02-10 09:02:01', '/search', 'EXPOSURE',   '{"platform":"ios","country":"KZ","latency_ms":"110"}',     'exp-search-001:var-search-v2:user-003'),
  ('ev-043', 'user-001', '2026-02-10 09:00:30', '/search', 'CONVERSION', '{"platform":"ios","country":"RU"}',                        'exp-search-001:var-search-v2:user-001'),
  ('ev-044', 'user-003', '2026-02-10 09:02:30', '/search', 'CONVERSION', '{"platform":"ios","country":"KZ"}',                        'exp-search-001:var-search-v2:user-003')
ON CONFLICT DO NOTHING;

-- ======================== Guardrail Rules ========================

-- Error rate guardrail for button_color experiment
INSERT INTO rules (id, condition, action, parameters, cooldown_minutes, template) VALUES
  ('rule-err-001',
   'SELECT CASE WHEN COUNT(CASE WHEN e.what=''ERROR'' THEN 1 END) * 1.0 / NULLIF(COUNT(*), 0) > 0.05 THEN 1 ELSE 0 END FROM events e JOIN user_experiments ue ON e.user_id = ue.user_id WHERE ue.experiment_id = :eid',
   'STOP_EXPERIMENT exp-btn-001',
   '{"eid": "exp-btn-001"}',
   30,
   'Error rate exceeded 5% for experiment {experiment_id}. Current value: {value}. Pausing experiment.')
ON CONFLICT DO NOTHING;

-- Notify owner about high latency
INSERT INTO rules (id, condition, action, parameters, cooldown_minutes, template) VALUES
  ('rule-lat-001',
   'SELECT CASE WHEN AVG(CAST(json_extract(e.parameters, ''$.latency_ms'') AS REAL)) > 200 THEN 1 ELSE 0 END FROM events e JOIN user_experiments ue ON e.user_id = ue.user_id WHERE ue.experiment_id = :eid AND json_extract(e.parameters, ''$.latency_ms'') IS NOT NULL',
   'NOTIFY_OWNER exp-btn-001',
   '{"eid": "exp-btn-001"}',
   60,
   'Latency alert for {experiment_id}: average latency {value}ms exceeds 200ms threshold.')
ON CONFLICT DO NOTHING;

-- ======================== Notification Subscriptions ========================

INSERT INTO notification_subscriptions (id, user_email, channel, target, verified) VALUES
  ('nsub-001', 'lotty@example.com',       'email',    'lotty@example.com',       1),
  ('nsub-002', 'experimenter@example.com', 'email',    'experimenter@example.com', 1)
ON CONFLICT DO NOTHING;

-- ======================== History (audit log) ========================

INSERT INTO history (id, timestamp, type, details) VALUES
  ('hist-001', '2026-02-19 09:00:00', 'CREATE_EXPERIMENT',
   '{"id":"exp-btn-001","name":"Button Color: Blue vs Red","feature":"button_color","fraction":0.2,"owner":"u-exp-001","variants":[{"value":"blue","fraction":0.5},{"value":"red","fraction":0.5}]}'),
  ('hist-002', '2026-02-19 10:00:00', 'UPDATE_EXPERIMENT_STATE',
   '{"id":"exp-btn-001","state":"REVIEW","user":"u-exp-001"}'),
  ('hist-003', '2026-02-19 11:00:00', 'UPDATE_EXPERIMENT_STATE',
   '{"id":"exp-btn-001","state":"APPROVED","user":"u-admin-001"}'),
  ('hist-004', '2026-02-20 09:00:00', 'UPDATE_EXPERIMENT_STATE',
   '{"id":"exp-btn-001","state":"LAUNCHED","user":"u-exp-001"}'),
  ('hist-005', '2026-02-10 08:00:00', 'CREATE_EXPERIMENT',
   '{"id":"exp-search-001","name":"Search V2 Ranking","feature":"search_algorithm","fraction":0.5,"owner":"u-exp-001"}'),
  ('hist-006', '2026-02-10 09:00:00', 'UPDATE_EXPERIMENT_STATE',
   '{"id":"exp-search-001","state":"LAUNCHED","user":"u-exp-001"}'),
  ('hist-007', '2026-02-15 18:00:00', 'DECISION',
   '{"experiment_id":"exp-search-001","outcome":"rollout","justification":"V2 показал +12% конверсии без деградации задержки и частоты ошибок. Раскатываем на 100%.","user":"u-exp-001"}'),
  ('hist-008', '2026-02-15 18:00:01', 'UPDATE_EXPERIMENT_STATE',
   '{"id":"exp-search-001","state":"COMPLETED","user":"u-exp-001"}')
ON CONFLICT DO NOTHING;
