import unittest

from nmem_bench.benchmarks.locomo import extract_questions
from nmem_bench.evaluation.llm_judge import (
    DEFAULT_JUDGE_PROMPT,
    TEMPORAL_JUDGE_PROMPT,
    _select_prompt,
)


class LoCoMoCategoryTest(unittest.TestCase):
    def test_loaded_question_types_follow_dataset_ids(self):
        sample = {
            "sample_id": "fixture",
            "qa": [{"question": "?", "category": n} for n in (1, 2, 3, 4, 5, 9)],
        }
        self.assertEqual(
            [(q.category, q.question_type) for q in extract_questions(sample)],
            [
                (1, "multi-hop"),
                (2, "temporal"),
                (3, "open-domain"),
                (4, "single-hop"),
                (5, "adversarial"),
                (9, "category-9"),
            ],
        )

    def test_only_temporal_questions_get_date_prompt(self):
        self.assertEqual(_select_prompt("", 2), TEMPORAL_JUDGE_PROMPT)
        self.assertEqual(_select_prompt("open-domain", 3), DEFAULT_JUDGE_PROMPT)
        self.assertEqual(_select_prompt("temporal-reasoning", 0), TEMPORAL_JUDGE_PROMPT)
