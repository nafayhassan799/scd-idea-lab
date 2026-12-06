# Independent student evaluation packet

All forms are blank and incomplete. Work independently; do not inspect or share the other student's judgments until both have finished. Keep private evidence and credentials out of Git.

1. Each student completes their `retrieval.json`: 10 independently written queries, the same pinned real index revision, pooled keyword/vector/hybrid results and 0?3 relevance judgments with reasons. Do not set `declared_independent` to true until that is true. Run `python -m jobs.evaluation validate-retrieval <irtaza-file> <nafay-file>` only after both are complete.
2. Each student opens their own `scoring-worksheet.md` and scores 30 assigned cases without opening candidate labels. Transfer scores or abstentions, confidence, admitted IDs and notes into their own `scoring-form.json`. After both finish, reconcile and combine into the evaluation importer schema; the shared blank `scoring-template.json` shows its expected shape. Never mark AI-generated candidate labels as human review.
3. Each student independently creates 150 new scoring contributions, using `contribution-index.md` to track original example IDs, distinct families and provenance. Follow the exact importable JSONL contract, duplicate checks and partition separation in `docs/model-dataset.md`; the index alone does not constitute 150 contributions.
4. Each student independently completes their own `verdict-worksheet.md` against the case information, with reasons and evidence. Keep tuning and final partitions separate from scoring-model training; reconcile only after both finish. Produce the before/after confusion matrices only after real judgments and tuning.
5. Preserve the two independent submissions, timestamps, index/model/rubric revisions and any disagreement log. Never write credentials or private user data to the repository. Hosted comparison remains pending until provider and budget are explicitly authorized.

The worksheets are identical only where both students must assess the same verdict cases; separate files make independent completion possible.
