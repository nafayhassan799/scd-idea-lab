ALTER TABLE validation_guidance
    ADD COLUMN mode text NOT NULL DEFAULT 'recorded' CHECK (mode IN ('recorded', 'live')),
    DROP CONSTRAINT validation_guidance_check,
    ADD CONSTRAINT validation_guidance_decision_check
        CHECK (approval IS NULL OR mode = 'live' OR (audience IS NOT NULL AND audience = 'student-clubs'));

CREATE TABLE live_validation (
    run_id uuid PRIMARY KEY REFERENCES validation_runs(id) ON DELETE CASCADE,
    scoring_request jsonb NOT NULL,
    public_search text,
    scout_started boolean NOT NULL DEFAULT false,
    scoring_result jsonb
);
