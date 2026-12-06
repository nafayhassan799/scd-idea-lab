ALTER TABLE discussion_approvals ADD COLUMN IF NOT EXISTS started boolean NOT NULL DEFAULT false;
