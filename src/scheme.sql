CREATE TABLE IF NOT EXISTS features (
  name TEXT PRIMARY KEY,
  default_value TEXT,
  type TEXT CHECK (type IN ('string', 'number', 'bool'))
);

CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email TEXT UNIQUE,
  password_hash TEXT,
  role TEXT CHECK (
    role IN ('Admin', 'Experimenter', 'Approver', 'Viewer')
  )
);

-- Experiments table
CREATE TABLE IF NOT EXISTS experiments (
  id TEXT PRIMARY KEY, -- UUID
  feature_name TEXT REFERENCES features (name),
  name TEXT UNIQUE,
  state TEXT DEFAULT 'DRAFT' CHECK (
    state IN (
      'DRAFT',
      'REVIEW',
      'APPROVED',
      'LAUNCHED',
      'PAUSED',
      'COMPLETED',
      'ARCHIVE',
      'REJECTED'
    )
  ),
  version INTEGER DEFAULT 1,
  fraction REAL DEFAULT 1.0, -- Fraction of users participating (0.0 to 1.0)
  owner TEXT REFERENCES users (id), -- The user who created the experiment
  targeting TEXT DEFAULT '1', -- SQL condition for user eligibility, inserted as SELECT 1 FROM users WHERE {condition}
  outcome TEXT CHECK (outcome IS NULL OR outcome IN ('rollout', 'rollback', 'no effect')),
  justification TEXT
);

CREATE TABLE IF NOT EXISTS experimenter_approvers (
  experimenter_id TEXT REFERENCES users (id),
  approver_id TEXT REFERENCES users (id),
  PRIMARY KEY (experimenter_id, approver_id)
);

CREATE TABLE IF NOT EXISTS approves (
  id TEXT PRIMARY KEY,
  approver TEXT REFERENCES users (id),
  experiment TEXT REFERENCES experiments (id),
  UNIQUE (approver, experiment)
);

-- Experiment Variants table
CREATE TABLE IF NOT EXISTS experiment_variant (
  id TEXT PRIMARY KEY, -- UUID
  experiment_id TEXT REFERENCES experiments (id),
  value TEXT, -- The value of the feature for this variant
  -- Fraction of users within the experiment getting this variant
  fraction REAL
);

-- User Assignments (Stickiness)
CREATE TABLE IF NOT EXISTS user_experiments (
  user_id TEXT, -- UUID
  experiment_id TEXT REFERENCES experiments (id),
  variant_id TEXT REFERENCES experiment_variant (id),
  assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  main_metric TEXT REFERENCES metrics (id),
  status TEXT DEFAULT 'ENABLED' CHECK (status IN ('ENABLED', 'ARCHIVED')),
  PRIMARY KEY (user_id, experiment_id)
);

CREATE TABLE IF NOT EXISTS event_types (
  name TEXT PRIMARY KEY,
  description TEXT, -- human readable
  required_parameters TEXT, -- JSON like {"err_code": "int"}
  should_be_shown INT DEFAULT 1 -- BOOL - the event shown must precede it
);

-- Events table
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY, -- UUID
  user_id TEXT, -- UUID
  ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  where_url TEXT, -- Renamed from 'where' to avoid SQL keyword conflict
  what TEXT REFERENCES event_types (name),
  parameters TEXT,
  decision_id TEXT,
  UNIQUE (user_id, what, where_url, ts)
);

CREATE INDEX IF NOT EXISTS idx_events_ts ON events (ts);
CREATE INDEX IF NOT EXISTS idx_user_experiments ON user_experiments (experiment_id, user_id);
CREATE INDEX IF NOT EXISTS idx_events_decision ON events (decision_id);
CREATE INDEX IF NOT EXISTS idx_events_user ON events (user_id);

-- Metrics table
CREATE TABLE IF NOT EXISTS metrics (
  id TEXT PRIMARY KEY, -- UUID
  experiment_id TEXT REFERENCES experiments (id),
  value TEXT, -- Current value
  name TEXT, -- Human-readable metric name for display
  description TEXT, -- SQL code that gets the metric
  start_time TEXT, -- Not sure if that is fine to store it
  duration TEXT,
  main BOOLEAN DEFAULT 0,
  attribution TEXT DEFAULT 'ANY' CHECK (attribution IN ('ANY', 'CONFIRMED_EXPOSURE'))
);

-- Rules table
CREATE TABLE IF NOT EXISTS rules (
  id TEXT PRIMARY KEY, -- UUID
  condition TEXT, -- Logic description
  action TEXT, -- Action description (STOP, ROLLBACK, etc.)
  parameters TEXT, -- JSON parameters for condition
  cooldown_minutes INTEGER DEFAULT 0, -- Rate limit: min minutes between firings (0 = no limit)
  last_notified_at TIMESTAMP, -- Last time this rule sent a notification
  template TEXT, -- Custom message template with {experiment_id}, {value}, {condition} placeholders
  UNIQUE (condition, action)
);

CREATE TABLE IF NOT EXISTS history (
  id TEXT PRIMARY KEY, -- UUID
  timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
  type TEXT NOT NULL, -- what happened
  details TEXT -- json
);

-- Autopilot ramp plans
CREATE TABLE IF NOT EXISTS ramp_plans (
  id TEXT PRIMARY KEY,
  experiment_id TEXT UNIQUE REFERENCES experiments (id),
  steps TEXT NOT NULL,
  safety_action TEXT DEFAULT 'PAUSE' CHECK (safety_action IN ('PAUSE', 'ROLLBACK_STEP', 'STOP')),
  observation_minutes INTEGER DEFAULT 60,
  current_step INTEGER DEFAULT 0,
  active INTEGER DEFAULT 1,
  last_step_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Notification subscriptions
CREATE TABLE IF NOT EXISTS notification_subscriptions (
  id TEXT PRIMARY KEY,
  user_email TEXT NOT NULL,
  channel TEXT NOT NULL CHECK (channel IN ('email', 'telegram')),
  target TEXT NOT NULL,
  verified INTEGER DEFAULT 0,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (user_email, channel)
);

-- Email verification codes for telegram bot flow
CREATE TABLE IF NOT EXISTS verification_codes (
  email TEXT NOT NULL,
  code TEXT NOT NULL,
  expires_at TIMESTAMP NOT NULL,
  used INTEGER DEFAULT 0,
  PRIMARY KEY (email, code)
);

INSERT INTO
  event_types (name, description, required_parameters)
VALUES
  ('EXPOSURE', 'User saw the variant', '{}') ON CONFLICT DO NOTHING;

INSERT INTO
  event_types (name, description, required_parameters)
VALUES
  (
    'CONVERSION',
    'User performed target action',
    '{}'
  ) ON CONFLICT DO NOTHING;
