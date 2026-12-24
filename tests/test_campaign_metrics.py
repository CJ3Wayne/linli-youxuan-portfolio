"""活动指标的确定性计算基准。

用途：把"券不被重复扣减"这件事固化成一个可重算的断言，防止回归到
`incremental_revenue - coupon_cost`（那会得到 894.70 而非 1,590.70）。

**这不是对被测 SQL 的替代验证**：SQL 侧由
`dbt/tests/assert_member_retail_coupon_accounting.sql` 在真实数据上断言，
两者互补——这里保证公式本身对，那里保证落库结果对。
"""
from __future__ import annotations

import unittest
from decimal import Decimal as D


class CampaignMetricOracleTests(unittest.TestCase):
    """冻结样本：实验组 300 人实付 61,777.34；对照组 300 人实付 60,186.64；券让利 696.00。"""

    PAID_T = D("61777.34")
    PAID_C = D("60186.64")
    N_T = D("300")
    N_C = D("300")
    COUPON = D("696")

    def test_coupon_not_deducted_twice(self):
        """增量 = 组内人均差 × 实验组人数 = 1,590.70，不能再减一次券成本。"""
        lift = (self.PAID_T / self.N_T - self.PAID_C / self.N_C) * self.N_T
        self.assertEqual(lift.quantize(D("0.01")), D("1590.70"))
        # 重复扣减会得到 894.70——这里显式证明两者不等，避免回归时"看起来也像个数"
        self.assertNotEqual((lift - self.COUPON).quantize(D("0.01")), lift.quantize(D("0.01")))

    def test_lift_per_coupon_yuan(self):
        """每 1 元券让利对应的实付差 ≈ 2.29（显示为倍数，不是百分比）。"""
        lift = (self.PAID_T / self.N_T - self.PAID_C / self.N_C) * self.N_T
        self.assertEqual((lift / self.COUPON).quantize(D("0.01")), D("2.29"))

    def test_unequal_group_sizes_do_not_inflate_lift(self):
        """人数不等时按人均差折算：实验 100 人实付 1,000、对照 200 人实付 2,000 → 人均相同，增量 0。"""
        lift = (D("1000") / D("100") - D("2000") / D("200")) * D("100")
        self.assertEqual(lift.quantize(D("0.01")), D("0.00"))

    def test_zero_coupon_yield_is_undefined_not_zero(self):
        """零券让利时倍数为"未定义"，不能补成 0（0 会被读成"没效果"）。"""
        with self.assertRaises(ZeroDivisionError):
            _ = D("1590.70") / D("0")

    def test_rounding_is_applied_once(self):
        """不能用已 round 到两位的人均值再相减——那会累积误差。"""
        exact = (self.PAID_T / self.N_T - self.PAID_C / self.N_C) * self.N_T
        naive = (D("205.92") - D("200.62")) * self.N_T  # 用已 round 的人均值
        self.assertEqual(exact.quantize(D("0.01")), D("1590.70"))
        self.assertNotEqual(naive.quantize(D("0.01")), exact.quantize(D("0.01")))


if __name__ == "__main__":
    unittest.main()
