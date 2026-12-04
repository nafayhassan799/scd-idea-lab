ALTER TABLE validation_run_events ADD COLUMN recorded_at timestamptz;
ALTER TABLE validation_run_events ALTER COLUMN recorded_at SET DEFAULT clock_timestamp();
