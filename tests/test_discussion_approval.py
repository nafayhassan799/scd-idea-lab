"""The future approval checkpoint must bind the exact discussion scope."""

from unittest import TestCase

from pydantic import ValidationError

from contracts.discussion_approval import DiscussionPlan, require_matching_approval
from contracts.guidance import BudgetDecision
from contracts.validation import LiveBrief


class DiscussionApprovalTests(TestCase):
    def plan(self):
        return DiscussionPlan.model_validate({
            "scope": {"kind": "run", "id": "test-run"}, "topic": "scheduling",
            "card_id": "card-fixture", "product_source_id": "github:fixture/product",
            "targets": [
                {"operation": "github_issue", "repository": "fixture/product", "number": 7},
                {"operation": "hn_comment", "item_id": 42},
            ],
        })

    def test_approval_is_bound_to_scope_and_each_exact_destination(self):
        plan = self.plan()
        fingerprint = plan.fingerprint()
        require_matching_approval(plan, "approve", fingerprint)
        for field, value in (("topic", "planning"), ("card_id", "other"),
                             ("product_source_id", "other-source")):
            changed = plan.model_copy(update={field: value})
            with self.subTest(field=field), self.assertRaises(ValueError):
                require_matching_approval(changed, "approve", fingerprint)
        changed = self.plan().model_dump()
        changed["targets"][1]["item_id"] = 43
        with self.assertRaises(ValueError):
            require_matching_approval(DiscussionPlan.model_validate(changed), "approve", fingerprint)
        changed = self.plan().model_dump()
        changed["scope"]["id"] = "another-run"
        with self.assertRaises(ValueError):
            require_matching_approval(DiscussionPlan.model_validate(changed), "approve", fingerprint)
        for decision in (None, "decline"):
            with self.assertRaises(ValueError):
                require_matching_approval(plan, decision, fingerprint)

    def test_duplicate_and_over_budget_targets_are_rejected(self):
        raw = self.plan().model_dump()
        raw["targets"].append(raw["targets"][0])
        with self.assertRaises(ValidationError):
            DiscussionPlan.model_validate(raw)
        raw = self.plan().model_dump()
        raw["targets"][0]["repository"] = "fixture/.."
        with self.assertRaises(ValidationError):
            DiscussionPlan.model_validate(raw)
        raw["targets"] = [{"operation": "hn_comment", "item_id": i} for i in range(1, 7)]
        with self.assertRaises(ValidationError):
            DiscussionPlan.model_validate(raw)

    def test_legacy_live_and_budget_messages_do_not_gain_optional_fields(self):
        brief = LiveBrief(audience="student clubs", feature="scheduling")
        self.assertNotIn("discussion", brief.model_dump(mode="json"))
        self.assertEqual(BudgetDecision(decision="approve").model_dump(mode="json"), {"decision": "approve"})
        raw = self.plan().model_dump(exclude={"scope"})
        with self.assertRaises(ValidationError):
            LiveBrief(audience="student clubs", feature="scheduling", public_search="booking tools", discussion=raw)
