import unittest

from scripts.evaluate_member_retail_experiment import validate_pair_rows


def row(member, group, pair=0):
    return {"campaign_id": "C001", "member_id": member, "experiment_group": group, "pair_id": pair}


class ExperimentEvaluationTests(unittest.TestCase):
    def test_complete_pair_passes(self):
        result = validate_pair_rows([row("M00001", "treatment"), row("M00002", "control")])
        self.assertEqual(result["pairs"], 1)

    def test_missing_side_fails(self):
        with self.assertRaises(ValueError):
            validate_pair_rows([row("M00001", "treatment")])

    def test_duplicate_assignment_fails(self):
        with self.assertRaises(ValueError):
            validate_pair_rows([row("M00001", "treatment"), row("M00001", "control")])


if __name__ == "__main__":
    unittest.main()
