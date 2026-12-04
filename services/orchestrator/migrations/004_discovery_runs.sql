CREATE TABLE discovery_runs (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    niche text NOT NULL,
    profile_version integer NOT NULL CHECK (profile_version > 0),
    record jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE discovery_ideas (
    discovery_id uuid NOT NULL REFERENCES discovery_runs(id) ON DELETE CASCADE,
    validation_id uuid NOT NULL REFERENCES validation_runs(id) ON DELETE CASCADE,
    candidate jsonb NOT NULL,
    position integer NOT NULL CHECK (position >= 0),
    PRIMARY KEY (discovery_id, validation_id),
    UNIQUE (discovery_id, position)
);
