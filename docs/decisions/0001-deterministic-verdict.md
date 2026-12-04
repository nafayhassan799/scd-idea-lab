# Keep verdict calculation in M11

**Status** — Proposed for team review.

The validation workers produce six evidence-backed scores. M11 takes those scores, the student's profile, and the facts needed for the hard gates. It returns a decision from a versioned rule file. The profile, idea, rules and model or rubric versions travel with the result so the team can explain and reproduce a run.

The Guide offers example JSON, while the Description defines the gates and score behavior. We use validated Python models for the contract and publish their schemas through OpenAPI. This lets the gateway and scoring services integrate against the same fixtures and names. Weight and score comparisons use exact arithmetic for the received decimal values, which keeps threshold and sensitivity decisions independent of display rounding.

The first boundary tests reproduce the 70.5 portfolio example and exercise missing evidence, failed gates and confidence near the cutoff. The online scoring pipeline still needs evaluation on independently labelled ideas. The team will review threshold precedence, the interpretation of profile hours and abstention payloads before locking the contract.

**AI use** — Codex drafted the implementation and this record. Student review is pending.
