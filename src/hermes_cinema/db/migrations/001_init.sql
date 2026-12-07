-- Films known from Letterboxd or TMDB.
-- Letterboxd identity is (lb_title, lb_year): CSV exports carry no TMDB id.
CREATE TABLE films (
    id              INTEGER PRIMARY KEY,
    tmdb_id         INTEGER UNIQUE,
    lb_title        TEXT NOT NULL,
    lb_year         INTEGER,
    lb_uri          TEXT,
    title_fr        TEXT,
    original_title  TEXT,
    genres          TEXT NOT NULL DEFAULT '[]',  -- JSON array of names
    directors       TEXT NOT NULL DEFAULT '[]',  -- JSON array of names
    runtime         INTEGER,
    overview        TEXT,
    poster_path     TEXT,
    tmdb_rating     REAL,
    enriched_at     TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (lb_title, lb_year)
);

-- One row per viewing (Letterboxd diary).
CREATE TABLE diary_entries (
    id          INTEGER PRIMARY KEY,
    film_id     INTEGER NOT NULL REFERENCES films (id) ON DELETE CASCADE,
    watched_on  TEXT NOT NULL,
    logged_on   TEXT,
    rating      REAL,
    rewatch     INTEGER NOT NULL DEFAULT 0,
    liked       INTEGER NOT NULL DEFAULT 0,
    review      TEXT,
    tags        TEXT,
    source      TEXT NOT NULL CHECK (source IN ('csv', 'rss')),
    UNIQUE (film_id, watched_on)
);
CREATE INDEX idx_diary_watched_on ON diary_entries (watched_on);

-- Current per-film state (latest rating, like, watched flag).
CREATE TABLE user_films (
    film_id   INTEGER PRIMARY KEY REFERENCES films (id) ON DELETE CASCADE,
    watched   INTEGER NOT NULL DEFAULT 0,
    rating    REAL,
    liked     INTEGER NOT NULL DEFAULT 0,
    rated_on  TEXT
);

CREATE TABLE watchlist (
    film_id   INTEGER PRIMARY KEY REFERENCES films (id) ON DELETE CASCADE,
    added_on  TEXT
);

-- Cache for external data (streaming providers, showtimes, reviews).
CREATE TABLE cache (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,  -- JSON
    fetched_at  TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at  TEXT NOT NULL
);

-- One row per data refresh run, for monitoring.
CREATE TABLE source_runs (
    id           INTEGER PRIMARY KEY,
    source       TEXT NOT NULL,
    started_at   TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at  TEXT,
    status       TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'ok', 'error')),
    items        INTEGER NOT NULL DEFAULT 0,
    error        TEXT
);
CREATE INDEX idx_source_runs_source ON source_runs (source, started_at);
