"""Exercise production handlers using pinned deterministic fault fixtures."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout

SOURCE = "tests.test_source_services.SourceServiceTests."
MODEL = "tests.test_scoring_model."
WORKER = "tests.test_validation_scorers.RunnerTests."
ACCOUNTS = "tests.test_accounts_integration.AccountsIntegrationTests."

SCENARIOS = {
    "m4-tool-selection-empty-and-outage": (SOURCE + "test_scouts_use_m5_auth_and_survive_empty_and_unavailable_sources",
                                          "real M4 service with recorded M5 transport"),
    "m5-unauthorized-budget-tool": (SOURCE + "test_fetch_credential_cannot_authorize_allowance",
                                    "real M5 HTTP handler with a local SQLite ledger"),
    "m5-budget-exhaustion": (SOURCE + "test_explicit_budget_exhaustion_and_cache_step_count",
                             "real M5 handler and budget ledger with recorded source"),
    "m5-approval-required-and-granted": (SOURCE + "test_deep_request_requires_approval_before_contact_even_in_standard_tier",
                                         "real M5 handler and ledger with recorded approval and source"),
    "m5-source-timeout": (SOURCE + "test_a_bad_hn_link_and_one_timed_out_item_preserve_other_records",
                          "real source collection logic with a recorded timeout"),
    "m5-poisoned-source": (SOURCE + "test_m5_discards_instructions_and_private_response_fields",
                           "real M5 normalization with recorded upstream text"),
    "m10-invalid-json-and-fabricated-id": (MODEL + "M10Tests.test_malformed_and_inadmissible_outputs_get_one_correction",
                                          "real M10 service with recorded model output"),
    "m10-timeout": (MODEL + "AsyncIntegrationTests.test_timeout_does_not_release_active_generation_slot",
                    "real M10 concurrency boundary with a delayed fixture"),
    "m10-hosted-unavailable": (MODEL + "AsyncIntegrationTests.test_hosted_success_denial_unavailable_and_invalid_output",
                               "real M10 fallback handler with recorded M5 replies"),
    "m10-identity": (MODEL + "AsyncIntegrationTests.test_m9_requires_authorized_route_and_keeps_m11_citations",
                     "real M9 identity validation against a stubbed M10 reply"),
    "m10-evidence-instructions": (MODEL + "M10Tests.test_untrusted_instruction_is_data_and_empty_admission_skips_model",
                                  "real M10 prompt/admission path with recorded generation"),
    "m9-partial-worker": (WORKER + "test_partial_failure_and_real_parallel_workers",
                           "real concurrent runner with a failing scorer fixture"),
    "m9-copied-evidence": (("tests.test_validation_scorers.WorkerTests."
                            "test_demand_distinguishes_duplicates_contradictions_and_listing_claims"),
                           "real M9 evidence rules with synthetic cross-platform copies"),
    "m5-hosted-budget-control": (MODEL + "HostedLedgerTests.test_budget_requires_prior_approval_and_declines_overrun",
                                 "real M5 hosted ledger with a recorded provider"),
}


def measure(include_approvals: bool = False) -> dict:
    scenarios = dict(SCENARIOS)
    if include_approvals:
        scenarios["m3-approve-once"] = (
            ACCOUNTS + "test_guided_run_pauses_and_only_records_an_approved_search_once",
            "real orchestrator HTTP and persistence with recorded search",
        )
        scenarios["m3-decline"] = (ACCOUNTS + "test_decline_and_other_audience_continue_without_recorded_search",
                                  "real orchestrator HTTP and persistence with recorded search")
    rows = []
    for case, (test_id, boundary) in scenarios.items():
        suite = unittest.defaultTestLoader.loadTestsFromName(test_id)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        state = ("skipped" if result.skipped else
                 "pass" if result.wasSuccessful() and result.testsRun == 1 else "fail")
        rows.append({"case_id": case, "test": test_id, "boundary": boundary,
                     "status": state, "recorded": True})
    return {"version": "m13-behavior-v1", "scenarios": rows,
            "passed": sum(row["status"] == "pass" for row in rows), "total": len(rows)}
