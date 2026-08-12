# Database

VoiceHR uses a single SQLite file (`voicehr.db`) in the project root. Three tables cover the entire data model. All queries use parameterized placeholders (`?`) — no string interpolation.

---

## Schema

### `interviews`

One row per generated invite link.

```sql
CREATE TABLE IF NOT EXISTS interviews (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    token           TEXT    UNIQUE NOT NULL,       -- UUID v4, sent to candidate
    candidate_name  TEXT    NOT NULL,
    candidate_email TEXT    NOT NULL,
    language        TEXT    NOT NULL CHECK(language IN ('en', 'fr')),
    status          TEXT    NOT NULL DEFAULT 'pending'
                            CHECK(status IN ('pending','active','completed','inconclusive','error')),
    retry_count     INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    expires_at      TEXT    NOT NULL,              -- ISO 8601, now + 7 days
    started_at      TEXT,                          -- set when WebSocket opens
    ended_at        TEXT                           -- set when pipeline closes
);
```

**Status lifecycle:**

```
pending → active → completed
                 → inconclusive
                 → error
         → pending  (retry, retry_count + 1)
```

---

### `recordings`

One row per completed interview session. Stores paths and the raw transcript.

```sql
CREATE TABLE IF NOT EXISTS recordings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    interview_id    INTEGER NOT NULL REFERENCES interviews(id),
    audio_path      TEXT,                          -- storage/recordings/{id}.wav
    transcript_path TEXT,                          -- storage/transcripts/{id}.json
    transcript_json TEXT,                          -- full transcript stored inline too
    duration_seconds INTEGER,
    word_count      INTEGER,
    speaking_ratio  REAL,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);
```

The transcript is stored both as a JSON file on disk (`transcript_path`) and inline in `transcript_json`. The inline copy makes the evaluator query simpler; the file copy is the source of truth for large transcripts.

---

### `reports`

One row per evaluated interview. Contains all scores and the secure report token.

```sql
CREATE TABLE IF NOT EXISTS reports (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    interview_id    INTEGER NOT NULL REFERENCES interviews(id),
    report_token    TEXT    UNIQUE NOT NULL,       -- UUID v4, sent to admin only
    overall_score   INTEGER,
    cefr_level      TEXT    CHECK(cefr_level IN ('A2','B1','B2','C1')),
    confidence      TEXT    CHECK(confidence IN ('Low','Medium','High')),
    inconclusive    INTEGER NOT NULL DEFAULT 0,    -- boolean: 0 or 1
    dimensions_json TEXT,                          -- JSON object, all 5 dimensions
    strengths_json  TEXT,                          -- JSON array
    concerns_json   TEXT,                          -- JSON array
    stats_json      TEXT,                          -- JSON object
    evaluator       TEXT    DEFAULT 'ollama',      -- 'ollama' or 'claude'
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);
```

---

## init_db()

Called once on FastAPI startup. Safe to call repeatedly (uses `CREATE TABLE IF NOT EXISTS`).

```python
# backend/database.py
import sqlite3

DB_PATH = "voicehr.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS interviews ( ... );
        CREATE TABLE IF NOT EXISTS recordings ( ... );
        CREATE TABLE IF NOT EXISTS reports    ( ... );
    """)
    conn.commit()
    conn.close()

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
```

---

## Common Queries

### Create an interview

```python
conn.execute("""
    INSERT INTO interviews (token, candidate_name, candidate_email, language, expires_at)
    VALUES (?, ?, ?, ?, ?)
""", (token, name, email, language, expires_at))
conn.commit()
```

### Validate a token

```python
row = conn.execute("""
    SELECT * FROM interviews
    WHERE token = ?
      AND expires_at > datetime('now')
      AND status = 'pending'
""", (token,)).fetchone()
```

### Mark interview active

```python
conn.execute("""
    UPDATE interviews
    SET status = 'active', started_at = datetime('now')
    WHERE token = ?
""", (token,))
```

### Save recording + transcript

```python
conn.execute("""
    INSERT INTO recordings
        (interview_id, audio_path, transcript_path, transcript_json,
         duration_seconds, word_count, speaking_ratio)
    VALUES (?, ?, ?, ?, ?, ?, ?)
""", (interview_id, audio_path, transcript_path,
      json.dumps(transcript), duration, word_count, ratio))
```

### Save report

```python
conn.execute("""
    INSERT INTO reports
        (interview_id, report_token, overall_score, cefr_level, confidence,
         inconclusive, dimensions_json, strengths_json, concerns_json, stats_json, evaluator)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
""", (interview_id, report_token, score, cefr, confidence,
      1 if inconclusive else 0,
      json.dumps(dimensions), json.dumps(strengths),
      json.dumps(concerns), json.dumps(stats), "ollama"))
```

### Fetch full report for API

```python
row = conn.execute("""
    SELECT r.*, i.candidate_name, i.language, i.ended_at,
           rec.audio_path, rec.transcript_json
    FROM reports r
    JOIN interviews i   ON i.id = r.interview_id
    JOIN recordings rec ON rec.interview_id = r.interview_id
    WHERE r.report_token = ?
""", (report_token,)).fetchone()
```

### Admin fallback list

```python
rows = conn.execute("""
    SELECT i.candidate_name, i.language, i.ended_at,
           r.cefr_level, r.overall_score, r.report_token
    FROM reports r
    JOIN interviews i ON i.id = r.interview_id
    ORDER BY r.created_at DESC
""").fetchall()
```

---

## Column Reference

### interviews

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | Auto PK |
| `token` | TEXT | UUID v4, unique, sent to candidate |
| `candidate_name` | TEXT | |
| `candidate_email` | TEXT | |
| `language` | TEXT | `'en'` or `'fr'` |
| `status` | TEXT | `pending` / `active` / `completed` / `inconclusive` / `error` |
| `retry_count` | INTEGER | Max 1 retry allowed |
| `created_at` | TEXT | ISO 8601, UTC |
| `expires_at` | TEXT | ISO 8601, UTC — 7 days after `created_at` |
| `started_at` | TEXT | Set when WebSocket opens |
| `ended_at` | TEXT | Set when pipeline closes |

### recordings

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | Auto PK |
| `interview_id` | INTEGER | FK → interviews.id |
| `audio_path` | TEXT | `storage/recordings/{interview_id}.wav` |
| `transcript_path` | TEXT | `storage/transcripts/{interview_id}.json` |
| `transcript_json` | TEXT | Full transcript inline (JSON string) |
| `duration_seconds` | INTEGER | Total call length |
| `word_count` | INTEGER | Candidate words only |
| `speaking_ratio` | REAL | Candidate speaking time / total time |

### reports

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER | Auto PK |
| `interview_id` | INTEGER | FK → interviews.id |
| `report_token` | TEXT | UUID v4, unique, sent to admin only |
| `overall_score` | INTEGER | 0–100 |
| `cefr_level` | TEXT | `A2` / `B1` / `B2` / `C1` |
| `confidence` | TEXT | `Low` / `Medium` / `High` |
| `inconclusive` | INTEGER | Boolean: `0` or `1` |
| `dimensions_json` | TEXT | Serialised dict of 5 dimension objects |
| `strengths_json` | TEXT | Serialised list of strength objects |
| `concerns_json` | TEXT | Serialised list of concern objects |
| `stats_json` | TEXT | Serialised stats object |
| `evaluator` | TEXT | `'ollama'` or `'claude'` |
| `created_at` | TEXT | ISO 8601, UTC |

---

## Rules

- **Always enable foreign keys** with `PRAGMA foreign_keys = ON` on every connection — SQLite disables them by default.
- **Never interpolate variables into SQL.** Always use `?` placeholders.
- **JSON columns** are stored as TEXT. Deserialise with `json.loads()` before returning from API routes.
- **One recording and one report per interview.** Gate inserts with a check on `interview_id` uniqueness in both tables.
