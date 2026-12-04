ALTER TABLE validation_runs DROP CONSTRAINT validation_runs_status_check;
ALTER TABLE validation_runs ADD CONSTRAINT validation_runs_status_check
    CHECK (status IN ('queued', 'running', 'waiting_clarification', 'waiting_approval', 'completed', 'failed'));

CREATE TABLE validation_guidance (
    run_id uuid PRIMARY KEY REFERENCES validation_runs(id) ON DELETE CASCADE,
    budget jsonb NOT NULL,
    audience text CHECK (audience IN ('student-clubs', 'other')),
    approval text CHECK (approval IN ('approve', 'decline')),
    CHECK (approval IS NULL OR (audience IS NOT NULL AND audience = 'student-clubs'))
);
