ALTER TABLE live_validation
    ADD COLUMN previous_run_id uuid REFERENCES live_validation(run_id) ON DELETE SET NULL;
