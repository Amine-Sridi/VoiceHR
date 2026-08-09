import sqlite3

DB_PATH = "voicehr.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS interviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token TEXT UNIQUE NOT NULL,
            candidate_name TEXT NOT NULL,
            candidate_email TEXT NOT NULL,
            language TEXT NOT NULL CHECK(language IN ('en', 'fr')),
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'active', 'completed', 'inconclusive')),
            vapi_call_id TEXT,
            retry_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            started_at TEXT,
            completed_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS recordings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            interview_id INTEGER NOT NULL,
            recording_path TEXT,
            transcript_path TEXT,
            duration_seconds INTEGER,
            ended_reason TEXT,
            raw_transcript TEXT,
            FOREIGN KEY (interview_id) REFERENCES interviews(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            interview_id INTEGER NOT NULL UNIQUE,
            report_token TEXT UNIQUE NOT NULL,
            overall_score INTEGER,
            cefr_level TEXT,
            confidence TEXT,
            inconclusive INTEGER NOT NULL DEFAULT 0,
            fluency_score INTEGER,
            vocabulary_score INTEGER,
            grammar_score INTEGER,
            pronunciation_score INTEGER,
            comprehension_score INTEGER,
            strengths TEXT,
            concerns TEXT,
            evidence TEXT,
            candidate_speaking_time INTEGER,
            word_count INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY (interview_id) REFERENCES interviews(id)
        )
    """)

    conn.commit()
    conn.close()
