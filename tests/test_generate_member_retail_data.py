import unittest
from decimal import Decimal

from scripts.generate_member_retail_data import build_bootstrap_records, build_daily_records


class GenerateMemberRetailDataTests(unittest.TestCase):
    def test_same_seed_creates_same_records_and_balanced_amounts(self):
        first = build_bootstrap_records(seed=20260914, member_count=80, history_days=180)
        second = build_bootstrap_records(seed=20260914, member_count=80, history_days=180)

        self.assertEqual(first, second)
        self.assertTrue(first["members"])
        self.assertTrue(first["transactions"])
        self.assertTrue(
            all(
                row["paid_amount"] == row["gross_amount"] - row["discount_amount"]
                for row in first["transactions"]
            )
        )
        redeemed_coupon_ids = [row["coupon_id"] for row in first["coupon_redemptions"]]
        self.assertEqual(len(redeemed_coupon_ids), len(set(redeemed_coupon_ids)))
        item_paid_by_transaction = {}
        for row in first["transaction_items"]:
            item_paid_by_transaction[row["transaction_id"]] = item_paid_by_transaction.get(row["transaction_id"], 0) + row["paid_amount"]
        self.assertTrue(all(row["paid_amount"] == item_paid_by_transaction[row["transaction_id"]] for row in first["transactions"]))

    def test_daily_records_keep_each_product_line_and_balance_transaction(self):
        transactions, items = build_daily_records(
            __import__("random").Random(7),
            __import__("datetime").date(2026, 9, 16),
            [f"M{i:03d}" for i in range(1, 11)],
            ["S001"],
            [("P001", Decimal("12.00")), ("P002", Decimal("8.50")), ("P003", Decimal("6.00"))],
        )
        self.assertTrue(any(item_no > 1 for _, item_no, *_ in items))
        paid_by_transaction = {}
        for transaction_id, _, _, _, _, _, paid_amount in items:
            paid_by_transaction[transaction_id] = paid_by_transaction.get(transaction_id, Decimal("0.00")) + paid_amount
        self.assertTrue(all(paid_amount == paid_by_transaction[transaction_id] for transaction_id, *_, paid_amount in transactions))


if __name__ == "__main__":
    unittest.main()
