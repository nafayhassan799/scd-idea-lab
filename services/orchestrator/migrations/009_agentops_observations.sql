CREATE TABLE agentops_producer_steps (
    run_id uuid NOT NULL REFERENCES validation_runs(id) ON DELETE CASCADE,
    step_id text NOT NULL,
    occurred_at timestamptz NOT NULL,
    event jsonb NOT NULL,
    PRIMARY KEY (run_id, step_id)
);

CREATE INDEX agentops_producer_steps_time ON agentops_producer_steps (run_id, occurred_at, step_id);

CREATE TABLE agentops_drift_reports (
    run_id text PRIMARY KEY,
    observed_at timestamptz NOT NULL,
    summary jsonb NOT NULL
);

CREATE INDEX agentops_drift_reports_time ON agentops_drift_reports (observed_at DESC, run_id DESC);
