CREATE TABLE validation_claim_challenges (
    run_id uuid NOT NULL REFERENCES validation_runs(id) ON DELETE CASCADE,
    dimension text NOT NULL,
    review jsonb NOT NULL,
    reviewed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, dimension)
);
