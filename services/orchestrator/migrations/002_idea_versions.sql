ALTER TABLE validation_runs
    ADD COLUMN idea_id uuid,
    ADD COLUMN idea_version integer,
    ADD COLUMN fixture text;

-- All runs before this migration came from the two original recorded fixtures.
UPDATE validation_runs
SET idea_id = id, idea_version = 1, fixture = CASE
    WHEN request->'estimated_effort' <> 'null'::jsonb THEN 'portfolio'
    ELSE 'thin-evidence'
END;

ALTER TABLE validation_runs
    ALTER COLUMN idea_id SET NOT NULL,
    ALTER COLUMN idea_version SET NOT NULL,
    ALTER COLUMN fixture SET NOT NULL,
    ADD CONSTRAINT validation_runs_positive_version CHECK (idea_version > 0),
    ADD CONSTRAINT validation_runs_idea_version UNIQUE (idea_id, idea_version);
