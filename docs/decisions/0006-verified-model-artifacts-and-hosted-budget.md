# 0006 Verified model artifacts and budgeted scoring fallback

Status accepted for Phase 5.

The course requires actual adapter training over six rubric dimensions, a standalone scoring service and a hosted fallback. The training and serving concerns should stay separate so image CI needs no weights or GPU. M11 retains the verdict.

Pin Qwen2.5‑1.5B‑Instruct by revision and per-file digests. Train against a family-disjoint, versioned set of synthetic examples using response-only chat-template loss. Keep reviewer assignments and pending human verdict labels explicit. Preserve the trained adapter and training records outside the image and verify them before loading or merging. Ship an offline M10 image with a read-only model mount. Keep base-only runs limited to evaluation.

M9 keeps its deterministic backend available and verifies the configured M10 deployment plus actual route identity before accepting a score. M10 rejects unsupported citations, retries invalid local content once, then requests the fixed M5 hosted route only when configured. M5 alone owns provider credentials, atomically reserves approved request, token and cost budgets, and reconciles recorded usage. Ambiguous outcomes retain the reservation and cannot be replayed at the provider. A failed or unavailable path returns an explicit abstention.

This architecture admits a small local pilot and a reproducible free-GPU workout while keeping automated tests independent of external inference. Candidate metrics are preliminary until the student hand checks. Runtime resource limits, counterevidence and sparse sources can lead to abstention. Hosted evaluation requires a real authorized provider and budget.
