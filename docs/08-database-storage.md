# Module 08 — Database & Storage

## Purpose

Provides persistent state for all VoiceHR data: session lifecycle, interview metadata, evaluation reports, and notification history. Uses SQLite for structured data and the local filesystem for binary files (recordings and transcripts).

---

## Responsibilities

- Initialize and migrate the SQLite schema on server start.
- Expose a thin data-access layer (DAL) used by all other modules.
- Store and retrieve session records, report JSON references, and notification logs.
- Serve filesystem paths for recordings and transcripts to the appropriate modules.
- Enforce data integrity through constraints and transactions.

---

## SQLite Schema

### `sessions`

Core record created when the admin generates an interview link.

```sql
CREATE TABLE sessions (
  session_id        TEXT PRIMARY KEY,          -- UUID v4
  interview_token   TEXT NOT NULL UNIQUE,       -- URL-safe random token (32 bytes)
  candidate_name    TEXT NOT NULL,
  candidate_email   TEXT NOT NULL,
  language          TEXT NOT NULL CHECK(language IN ('en', 'fr')),
  status            TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN (
                      'pending',       -- link generated, not yet opened
                      'in_progress',   -- interview active
                      'interrupted',   -- disconnected, retry available
                      'completed',     -- interview finished, awaiting eval
                      'evaluated',     -- report generated
                      'expired',       -- link TTL exceeded
                      'inconclusive'   -- insufficient data
                    )),
  retry_used        INTEGER NOT NULL DEFAULT 0 CHECK(retry_used IN (0, 1)),
  consent_given_at  DATETIME,
  started_at        DATETIME,
  completed_at      DATETIME,
  expires_at        DATETIME NOT NULL,
  recording_path    TEXT,
  transcript_path   TEXT,
  duration_ms       INTEGER,
  candidate_ms      INTEGER,
  word_count        INTEGER,
  tasks_completed   INTEGER DEFAULT 0,
  created_at        DATETIME NOT NULL DEFAULT (datetime('now'))
);
```

### `reports`

One row per evaluated session. The full JSON is stored on disk; this table stores the summary fields for fast lookups.

```sql
CREATE TABLE reports (
  report_id       TEXT PRIMARY KEY,           -- UUID v4
  session_id      TEXT NOT NULL UNIQUE REFERENCES sessions(session_id),
  report_token    TEXT NOT NULL UNIQUE,        -- URL-safe token for report page access
  result          TEXT NOT NULL,               -- "Strong B2", "B2", "B1-B2", "Below B2", "Inconclusive"
  overall_score   INTEGER,                     -- 0–100, NULL if inconclusive
  confidence      TEXT CHECK(confidence IN ('High', 'Medium', 'Low')),
  report_path     TEXT NOT NULL,               -- path to JSON report file on disk
  generated_at    DATETIME NOT NULL DEFAULT (datetime('now'))
);
```

### `notifications`

Delivery log for admin emails.

```sql
CREATE TABLE notifications (
  notification_id TEXT PRIMARY KEY,           -- UUID v4
  session_id      TEXT NOT NULL REFERENCES sessions(session_id),
  sent_at         DATETIME NOT NULL,
  status          TEXT NOT NULL CHECK(status IN ('sent', 'failed')),
  error_message   TEXT
);
```

---

## Indexes

```sql
CREATE INDEX idx_sessions_token    ON sessions(interview_token);
CREATE INDEX idx_sessions_status   ON sessions(status);
CREATE INDEX idx_sessions_expires  ON sessions(expires_at);
CREATE INDEX idx_reports_token     ON reports(report_token);
```

---

## Data Access Layer (DAL)

All database interaction goes through a single `db.js` (Node) or `db.py` (Python) module. No raw SQL outside this file.

### Key functions

```
// Sessions
createSession(data)              → session record
getSessionByToken(token)         → session | null
getSessionById(id)               → session | null
updateSessionStatus(id, status)  → void
markSessionStarted(id)           → void
markSessionCompleted(id, meta)   → void   // meta: duration_ms, candidate_ms, word_count, tasks_completed
markSessionInterrupted(id)       → void
markRetryUsed(id)                → void

// Reports
createReport(data)               → report record
getReportByToken(token)          → report | null
getReportBySessionId(id)         → report | null

// Notifications
logNotification(sessionId, status, error?)  → void

// Expiry
expireOldSessions()              → count   // called on a schedule or at startup
```

---

## Filesystem Layout

```
/data/
  voicehr.db              ← SQLite database file
  recordings/
    {session_id}.webm
    {session_id}.mp3
  transcripts/
    {session_id}.json
  reports/
    {session_id}.json
```

All directories are created on server start if they do not exist.

The `/data` directory is configurable via the `DATA_DIR` environment variable, defaulting to `./data` relative to the project root.

---

## Session Expiry

Sessions expire 7 days after `created_at`. Expiry is enforced at two points:

1. **On token validation** (`GET /api/sessions/{token}/status`): if `expires_at < now()`, status is returned as `"expired"` regardless of the stored value.
2. **Background cleanup** (optional): a scheduled job (daily or at startup) runs `expireOldSessions()` to flip `status = 'expired'` for all sessions past their TTL.

```sql
UPDATE sessions
SET status = 'expired'
WHERE status IN ('pending', 'in_progress', 'interrupted')
  AND expires_at < datetime('now');
```

---

## Transactions

Operations that touch multiple tables use explicit transactions:

- `markSessionCompleted` + filesystem path writes
- `createReport` + `updateSessionStatus('evaluated')`
- `logNotification` is always a standalone insert (no rollback needed)

---

## Migrations

Schema migrations are applied via numbered SQL files run in order on startup:

```
/db/migrations/
  001_initial_schema.sql
  002_add_word_count.sql
  ...
```

A `schema_migrations` table tracks applied versions:

```sql
CREATE TABLE IF NOT EXISTS schema_migrations (
  version  INTEGER PRIMARY KEY,
  applied_at DATETIME NOT NULL DEFAULT (datetime('now'))
);
```

---

## Dependencies

Used by all other modules. Has no runtime dependencies on other VoiceHR modules.

External dependency: `better-sqlite3` (Node) or `sqlite3` (Python) driver.

---

## Out of Scope (v0)

- Multi-tenancy or per-company data isolation.
- Data encryption at rest.
- Automated backups.
- Database replication or WAL configuration tuning.
- Long-term data retention policy.
