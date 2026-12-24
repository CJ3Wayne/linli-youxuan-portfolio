"""会员零售经营告警的中文展示口径。"""


ALERT_NAMES = {
    "GMV_DROP": "实付GMV下滑",
    "COUPON_REDEMPTION_DROP": "优惠券核销率偏低",
    "HIGH_VALUE_MEMBER_INACTIVE": "高价值会员沉默过多",
    "CAMPAIGN_LIFT_BELOW_ZERO": "营销活动实付差低于零",
    # 心跳不是异常，只表示质量门禁当天跑过；日报把它放在数据健康段。
    "PIPELINE_HEARTBEAT": "数据管道心跳",
}


def format_alert(rule_code, metric_value, threshold_value):
    """将内部规则编码转换为业务可读的名称、实际值和阈值。"""
    metric = float(metric_value or 0)
    threshold = float(threshold_value or 0)

    if rule_code == "GMV_DROP":
        actual = f"¥{metric:,.2f}"
        limit = f"上一交易日70%（¥{threshold * 0.70:,.2f}）"
    elif rule_code == "COUPON_REDEMPTION_DROP":
        actual = f"{metric:.2%}"
        limit = "10.00%"
    elif rule_code == "HIGH_VALUE_MEMBER_INACTIVE":
        actual = f"{metric:.0f}人"
        limit = f">{threshold:.0f}人"
    elif rule_code == "CAMPAIGN_LIFT_BELOW_ZERO":
        actual = f"¥{metric:,.2f}"
        limit = "<¥0.00"
    elif rule_code == "PIPELINE_HEARTBEAT":
        actual = f"{metric:.0f}/{threshold:.0f} 项不变量通过"
        limit = f"{threshold:.0f}/{threshold:.0f}"
    else:
        actual = f"{metric:,.2f}"
        limit = f"{threshold:,.2f}"

    name = ALERT_NAMES.get(rule_code, "未分类经营预警")
    return {
        "name": name,
        "actual": actual,
        "threshold": limit,
        "summary": f"{name}：实际值{actual}；触发阈值{limit}",
    }
