-- VoiceHR v0 Schema Initialisation

CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY,
  candidate_name TEXT NOT NULL,
  candidate_email TEXT NOT NULL,
  language TEXT NOT NULL CHECK (language IN ('en', 'fr')),
  token TEXT NOT NULL UNIQUE,
  report_token TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'created',
  retry_count INTEGER DEFAULT 0,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  expires_at DATETIME NOT NULL,
  completed_at DATETIME
);

CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL FOREIGN KEY REFERENCES sessions(id),
  report_token TEXT NOT NULL UNIQUE,
  overall_score REAL,
  overall_result TEXT,
  data JSON NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS notifications (
  id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL,
  recipient TEXT NOT NULL,
  status TEXT NOT NULL,
  sent_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sessions_token ON sessions(token);
CREATE INDEX IF NOT EXISTS idx_sessions_report_token ON sessions(report_token);
