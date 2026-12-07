PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS shows (
    id INTEGER PRIMARY KEY,
    source_url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    author TEXT, director TEXT, description TEXT, language TEXT, premiere_text TEXT,
    duration_text TEXT, duration_minutes INTEGER, age_recommendation TEXT,
    cast_json TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(cast_json)),
    team_json TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(team_json)),
    poster_source_url TEXT, poster_path TEXT, poster_hash TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    last_seen_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS performances (
    id INTEGER PRIMARY KEY,
    show_id INTEGER NOT NULL REFERENCES shows(id) ON DELETE CASCADE,
    start_at TEXT NOT NULL, end_at TEXT, venue TEXT, source_url TEXT,
    performance_type TEXT, status TEXT, last_seen_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS performance_slot
    ON performances(show_id, start_at, COALESCE(venue, ''));
CREATE INDEX IF NOT EXISTS calendar_order ON performances(start_at);
CREATE INDEX IF NOT EXISTS performance_source ON performances(source_url);
