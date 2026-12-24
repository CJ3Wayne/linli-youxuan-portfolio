import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path

from scripts.import_member_retail_recall_feedback import read_rows


class RecallFeedbackValidationTests(unittest.TestCase):
    def write(self, rows):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", encoding="utf-8-sig", newline="", delete=False)
        with handle:
            writer = csv.DictWriter(handle, fieldnames=["动作ID", "会员ID", "快照日期", "分配日期", "负责人", "联系时间", "状态", "结果", "备注"])
            writer.writeheader()
            writer.writerows(rows)
        return Path(handle.name)

    def test_valid_row_is_normalized(self):
        path = self.write([{"动作ID": "A1", "会员ID": "M00001", "快照日期": "2026-09-18", "分配日期": "2026-09-18", "负责人": "小王", "联系时间": "2026-09-19T10:00:00", "状态": "已联系", "结果": "无回应", "备注": ""}])
        self.assertEqual(read_rows(path)[0]["action_id"], "A1")

    def test_future_contact_is_rejected(self):
        path = self.write([{"动作ID": "A1", "会员ID": "M00001", "快照日期": "2026-09-18", "分配日期": "2026-09-18", "负责人": "小王", "联系时间": "2026-09-17T10:00:00", "状态": "已联系", "结果": "无回应", "备注": ""}])
        with self.assertRaises(ValueError):
            read_rows(path)

    def test_conflicting_duplicate_is_rejected(self):
        base = {"动作ID": "A1", "会员ID": "M00001", "快照日期": "2026-09-18", "分配日期": "2026-09-18", "负责人": "小王", "联系时间": "", "状态": "待联系", "结果": "", "备注": ""}
        other = dict(base, 状态="已联系")
        with self.assertRaises(ValueError):
            read_rows(self.write([base, other]))


if __name__ == "__main__":
    unittest.main()
