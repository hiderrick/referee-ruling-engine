ALTER TABLE visit_events
    ADD COLUMN IF NOT EXISTS is_automated boolean;

-- Before this column existed, only automated requests had no visitor hash.
-- Limiting the backfill to NULL values keeps this migration safe to rerun.
UPDATE visit_events
SET is_automated = (visitor_hash IS NULL)
WHERE is_automated IS NULL;

ALTER TABLE visit_events
    ALTER COLUMN is_automated SET DEFAULT false,
    ALTER COLUMN is_automated SET NOT NULL;

CREATE INDEX IF NOT EXISTS visit_events_human_occurred_at_idx
    ON visit_events (occurred_at DESC)
    WHERE NOT is_automated;
