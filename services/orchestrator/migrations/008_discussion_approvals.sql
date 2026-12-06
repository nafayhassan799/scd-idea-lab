-- This isolated checkpoint is not a grant for the existing npm search.
CREATE TABLE IF NOT EXISTS discussion_approvals (
    run_id uuid PRIMARY KEY REFERENCES live_validation(run_id) ON DELETE CASCADE,
    plan jsonb NOT NULL,
    plan_hash text NOT NULL CHECK (plan_hash ~ '^[a-f0-9]{64}$'),
    decision text CHECK (decision IN ('approve', 'decline')),
    decided_at timestamptz,
    CHECK ((decision IS NULL) = (decided_at IS NULL))
);
