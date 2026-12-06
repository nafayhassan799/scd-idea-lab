"""The token budget must not silently discard or alter supporting evidence."""

import json
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import Mock

from jobs.scoring_model.prompts import PromptTooLong, fit_messages, messages, rubrics
from services.scoring_model.engine import LocalEngine
from services.scoring_model.service import Scoring
from tests.test_scoring_model import fixture_task


class CountingTokenizer:
    def apply_chat_template(self, value, **_kwargs):
        return list(range(sum(len(item["content"]) for item in value)))


class ContextPackingTests(TestCase):
    def test_only_same_origin_exact_duplicates_can_be_removed(self):
        task = fixture_task()
        first = next(x for x in task.evidence if x.evidence_id in task.qualifying_ids)
        duplicate = first.model_copy(update={"evidence_id": "unqualified-duplicate"})
        task = task.model_copy(update={"evidence": [*task.evidence, duplicate]})
        prompt = messages(task, rubrics()[task.dimension], version="m10-structured-rubric-v2")
        original = json.loads(prompt[-1]["content"])
        without_duplicate = dict(original, records=[r for r in original["records"] if r["id"] != duplicate.evidence_id])
        expected_prompt = [prompt[0], {"role": "user", "content": json.dumps(without_duplicate, ensure_ascii=False,
                                                                                separators=(",", ":"))}]
        tokenizer = CountingTokenizer()
        budget = len(tokenizer.apply_chat_template(expected_prompt))
        packed = fit_messages(prompt, tokenizer, budget)
        data = json.loads(packed[-1]["content"])
        self.assertEqual(packed[0], prompt[0])
        self.assertEqual(data["anchors"], original["anchors"])
        self.assertEqual(data["admissible_ids"], original["admissible_ids"])
        self.assertEqual([r for r in data["records"] if r["admissible"]],
                         [r for r in original["records"] if r["admissible"]])
        self.assertNotIn(duplicate.evidence_id, [r["id"] for r in data["records"]])

    def test_nonduplicate_counterevidence_and_qualifying_quotes_are_not_dropped(self):
        task = fixture_task()
        first = next(x for x in task.evidence if x.evidence_id in task.qualifying_ids)
        other_origin = first.model_copy(update={"evidence_id": "other-origin", "independent_source_id": "other-source"})
        task = task.model_copy(update={"evidence": [first, other_origin], "qualifying_ids": [first.evidence_id]})
        prompt = messages(task, rubrics()[task.dimension], version="m10-structured-rubric-v2")
        tokenizer = CountingTokenizer()
        budget = len(tokenizer.apply_chat_template(prompt)) - 1
        with self.assertRaises(PromptTooLong):
            fit_messages(prompt, tokenizer, budget)
        self.assertEqual(fit_messages(prompt, tokenizer, budget + 1), prompt)


class ContextAbstentionTests(IsolatedAsyncioTestCase):
    async def test_oversized_admissible_prompt_abstains_before_generation(self):
        task = fixture_task()
        model = Mock()
        engine = LocalEngine(model, CountingTokenizer(), Mock(), "fixture", context=256)
        result = await Scoring(engine, None).score(task, rubrics()[task.dimension])
        self.assertEqual(result.abstention_code, "context_budget")
        self.assertIsNone(result.decision.score)
        self.assertEqual(result.decision.evidence_ids, [])
        model.generate.assert_not_called()
