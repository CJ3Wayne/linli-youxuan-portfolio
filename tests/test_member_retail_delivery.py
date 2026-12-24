import unittest

from scripts.member_retail_run_state import delivery_status


class DeliveryTests(unittest.TestCase):
    def _state(self):
        return {
            "run_id": "r1",
            "data_cutoff": "2026-09-18",
            "quality": {"passed": 5, "total": 5, "status": "passed"},
            "dbt_tests": "passed",
            "refresh": {"outcome": "refreshed", "run_id": "r1", "data_cutoff": "2026-09-18"},
        }

    def test_incomplete_quality_never_healthy(self):
        state = self._state()
        state["quality"] = {"passed": 4, "total": 5, "status": "failed"}
        self.assertEqual(delivery_status(state, "r1", "2026-09-18"), "blocked")

    def test_missing_run_state_is_blocked(self):
        self.assertEqual(delivery_status({}, "r1", "2026-09-18"), "blocked")

    def test_desktop_unavailable_is_degraded(self):
        state = self._state()
        state["refresh"] = {"outcome": "skipped", "run_id": "r1", "data_cutoff": "2026-09-18"}
        self.assertEqual(delivery_status(state, "r1", "2026-09-18"), "degraded")

    def test_matching_refresh_is_healthy(self):
        self.assertEqual(delivery_status(self._state(), "r1", "2026-09-18"), "healthy")


if __name__ == "__main__":
    unittest.main()
