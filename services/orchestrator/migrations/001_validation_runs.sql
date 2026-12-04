CREATE TABLE validation_runs (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title text NOT NULL,
    idea text NOT NULL,
    profile_version integer NOT NULL CHECK (profile_version > 0),
    request jsonb NOT NULL,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    result jsonb,
    error text,
    event_count integer NOT NULL DEFAULT 1 CHECK (event_count > 0),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    lease_id uuid,
    lease_until timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'running') = (lease_id IS NOT NULL AND lease_until IS NOT NULL)),
    CHECK ((status = 'completed') = (result IS NOT NULL)),
    CHECK ((status = 'failed') = (error IS NOT NULL))
);

CREATE INDEX validation_runs_history ON validation_runs (owner_id, created_at DESC, id DESC);
CREATE INDEX validation_runs_work ON validation_runs (created_at, id)
    WHERE status IN ('queued', 'running');

CREATE TABLE validation_run_events (
    run_id uuid NOT NULL REFERENCES validation_runs(id) ON DELETE CASCADE,
    sequence integer NOT NULL CHECK (sequence > 0),
    event jsonb NOT NULL,
    PRIMARY KEY (run_id, sequence)
);
