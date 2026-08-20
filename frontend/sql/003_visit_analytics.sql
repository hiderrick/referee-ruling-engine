CREATE TABLE IF NOT EXISTS visit_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    path text NOT NULL CHECK (char_length(path) BETWEEN 1 AND 2048),
    visitor_hash text
);

-- Collapse earlier pre-release category columns without losing visit rows.
ALTER TABLE visit_events
    DROP COLUMN IF EXISTS crawler_name,
    DROP COLUMN IF EXISTS visitor_type;

DROP INDEX IF EXISTS visit_events_type_occurred_at_idx;
DROP INDEX IF EXISTS visit_events_human_visitor_idx;

CREATE INDEX IF NOT EXISTS visit_events_occurred_at_idx
    ON visit_events (occurred_at DESC);

CREATE INDEX IF NOT EXISTS visit_events_path_occurred_at_idx
    ON visit_events (path, occurred_at DESC);

CREATE INDEX IF NOT EXISTS visit_events_visitor_hash_idx
    ON visit_events (visitor_hash, occurred_at DESC)
    WHERE visitor_hash IS NOT NULL;
