import unittest

from scripts.member_retail_alerts import format_alert
from scripts.member_retail_daily_report import display_severity


class AlertPresentationTests(unittest.TestCase):
    def test_high_value_rule_has_chinese_value_and_threshold(self):
        item = format_alert("HIGH_VALUE_MEMBER_INACTIVE", 24, 40)
        self.assertEqual(item["name"], "高价值会员沉默过多")
        self.assertIn("24人", item["actual"])
        self.assertIn(">40人", item["threshold"])

    def test_negative_campaign_lift_threshold(self):
        item = format_alert("CAMPAIGN_LIFT_BELOW_ZERO", -1, 0)
        self.assertIn("<¥0.00", item["threshold"])

    def test_daily_report_severity_is_chinese(self):
        self.assertEqual(display_severity("warning"), "预警")
        self.assertEqual(display_severity("critical"), "严重")


if __name__ == "__main__":
    unittest.main()
