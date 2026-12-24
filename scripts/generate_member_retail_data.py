"""生成并装载中文会员零售平台的可复现合成数据。"""

from __future__ import annotations

import argparse
import random
import sys
from decimal import Decimal, ROUND_HALF_UP
from datetime import date, timedelta
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values

try:  # 作为脚本运行时从 scripts 目录导入；作为 tests 包导入时走包路径。
    from db_connection import dsn
except ModuleNotFoundError:  # pragma: no cover - 仅测试/包导入路径
    from scripts.db_connection import dsn

DB_DSN = dsn()
CITIES = ["杭州", "苏州", "南京", "宁波", "合肥", "无锡"]
CATEGORIES = {"生鲜食品": ["有机牛奶", "阳光橙", "精选鸡蛋"], "休闲零食": ["海盐饼干", "坚果礼盒", "原味薯片"], "家居清洁": ["洗衣凝珠", "厨房纸巾", "洗洁精"], "个护美妆": ["氨基酸洁面", "滋润护手霜", "漱口水"]}

# 会员活跃分层：约 40% 只在一个自然月内买过（一次性客），30% 活跃 2~3 个月，
# 30% 长期活跃。此前每个会员都被随机撒在 180 天里，几乎人人跨月，
# 跨月复购率恒为 99%，指标没有区分度。分层比例必须在实验组与对照组内部
# 各自成立，否则「活跃月数」会混淆实验组与对照组的可比性。
PROFILE_SHARES = {"长期活跃": 0.30, "短期活跃": 0.30}
PROFILE_MONTH_SPAN = {"单次活跃": (1, 1), "短期活跃": (2, 3), "长期活跃": (4, 7)}
PROFILE_TX_RANGE = {"单次活跃": (2, 4), "短期活跃": (4, 7), "长期活跃": (8, 16)}
# 召回活动：8 月一整月，发完券只做一次核销判定，核销后再按概率触发一次
# 小额到店。两次概率都留在模块顶层，方便预演脚本扫参数。
CAMPAIGN_ID = "C001"
CAMPAIGN_NAME = "夏日会员召回券"
CAMPAIGN_START = date(2026, 8, 1)
CAMPAIGN_END = date(2026, 8, 31)
CAMPAIGN_BUDGET = Decimal("3000.00")
COUPON_AMOUNT = Decimal("8.00")
# 每张券最多核销一次。0.55 是"每一次到店使用券"的独立概率（不是人群核销率）：
# 实验组 300 人里只有约 1/3 在 8 月有到店，逐次判定后整体核销率约 32%，
# 落在会员券常见的 15%~35% 区间。校准目标：8 月组间实付差 ≈ 券成本 × (150%~400%)
# 增量 ROI；扫 0.20/0.35/0.55/0.75 时 ROI 都稳定在 205%~212%，说明分子分母同向、
# 参数只影响活动体量，不影响结论方向。
COUPON_REDEEM_PROBABILITY = 0.55
COUPON_DRIVEN_REPEAT_PROBABILITY = 0.60
HISTORY_START = date(2026, 3, 1)
# 业务日历按 T-1 推进：09:00 的管道加载的是昨天已经完整结束的那个交易日。
# 允许生成"今天"会写出半个交易日的日报与环比，也会让趋势图的末月被
# 少数几天代表成一整个月。
BUSINESS_DATA_LAG_DAYS = 1


def latest_business_day() -> date:
    return date.today() - timedelta(days=BUSINESS_DATA_LAG_DAYS)


def money(value: float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def month_windows(start: date, end: date) -> list[list[date]]:
    """把业务日历按自然月切块，每块只保留 [start, end] 内的实际日期。

    末月通常是不完整月（跑到系统当天为止），交易日期只能落在这些真实日子上，
    否则月度趋势的最后一根柱子会被少数几天代表成一整个月。
    """
    windows: list[list[date]] = []
    cursor = start.replace(day=1)
    while cursor <= end:
        days = []
        day = max(cursor, start)
        while day.month == cursor.month and day <= end:
            days.append(day)
            day += timedelta(days=1)
        if days:
            windows.append(days)
        cursor = date(cursor.year + (cursor.month == 12), (cursor.month % 12) + 1, 1)
    return windows


def assign_activity_profiles(
    slot_count: int, rng: random.Random, month_count: int
) -> list[tuple[str, list[int]]]:
    """按 40/30/30 分层给出 slot_count 份（分层，活跃月份）组合。"""
    long_count = round(slot_count * PROFILE_SHARES["长期活跃"])
    short_count = round(slot_count * PROFILE_SHARES["短期活跃"])
    profiles = (
        ["长期活跃"] * long_count
        + ["短期活跃"] * short_count
        + ["单次活跃"] * (slot_count - long_count - short_count)
    )
    rng.shuffle(profiles)

    plan: list[tuple[str, list[int]]] = []
    for profile in profiles:
        low, high = PROFILE_MONTH_SPAN[profile]
        span = min(rng.randint(low, high), month_count)
        # 随机抽月份而非轮换连续窗口：连续窗口会让早期月份只有"起点=该月"的会员
        # 覆盖、后期月份被各起点累积，月度规模呈爬坡曲线，看起来像人为增长。
        months = sorted(rng.sample(range(month_count), span))
        plan.append((profile, months))
    return plan


def build_slot_transactions(
    rng: random.Random,
    profile: str,
    active_windows: list[list[date]],
    products: list[dict],
    stores: list[dict],
) -> list[dict]:
    """生成一个槽位的基础交易（不含任何券效应），实验组与对照组共用同一份。

    每个声明的活跃月先保底一笔，剩下的按该月可用天数加权分配：保底保证
    "活跃月数"等于"实际有交易的月数"，跨月复购率才精确等于分层比例；按天数
    加权保证不完整的末月不会被少数几天撑成和其他月份一样高。
    """
    low, high = PROFILE_TX_RANGE[profile]
    count = rng.randint(low, high)
    day_pool = [day for window in active_windows for day in window]
    rows: list[dict] = []
    for ordinal in range(count):
        tx_date = (
            rng.choice(active_windows[ordinal])
            if ordinal < len(active_windows)
            else rng.choice(day_pool)
        )
        selected = [(product, rng.randint(1, 3)) for product in rng.sample(products, rng.randint(1, 3))]
        gross = sum(product["list_price"] * quantity for product, quantity in selected)
        discount = money(gross * Decimal("0.05")) if rng.random() < 0.3 else Decimal("0.00")
        rows.append(
            {
                "transaction_date": tx_date,
                "store_id": rng.choice(stores)["store_id"],
                "gross_amount": money(gross),
                "discount_amount": min(money(discount), money(gross)),
                "lines": selected,
            }
        )
    return rows


def append_transaction(
    transactions: list[dict], items: list[dict], transaction_id: str, member_id: str, row: dict
) -> None:
    """把一条交易与其明细落进待装载列表。

    整单折扣挂在金额最大的那行上：挂最后一行时，一旦该行金额小于折扣
    （大 basket 的 5% 折扣完全可能超过一件低价商品），明细合计就不再等于
    整单实付，质量门禁的"交易与明细实付金额平衡"会失败。
    """
    list_amounts = [money(product["list_price"] * quantity) for product, quantity in row["lines"]]
    discount = row["discount_amount"]
    carrier = max(range(len(list_amounts)), key=lambda i: list_amounts[i]) if list_amounts else -1
    applied = min(discount, list_amounts[carrier]) if carrier >= 0 else Decimal("0.00")
    paid_total = money(row["gross_amount"] - applied)
    transactions.append(
        {
            "transaction_id": transaction_id,
            "member_id": member_id,
            "store_id": row["store_id"],
            "transaction_date": row["transaction_date"],
            "gross_amount": row["gross_amount"],
            "discount_amount": applied,
            "paid_amount": paid_total,
        }
    )
    for item_no, (product, quantity) in enumerate(row["lines"], 1):
        list_amount = money(product["list_price"] * quantity)
        item_discount = applied if item_no - 1 == carrier else Decimal("0.00")
        items.append(
            {
                "transaction_id": transaction_id,
                "item_no": item_no,
                "product_id": product["product_id"],
                "quantity": quantity,
                "list_amount": list_amount,
                "discount_amount": item_discount,
                "paid_amount": money(list_amount - item_discount),
            }
        )


def build_bootstrap_records(
    seed: int, member_count: int = 600, end_day: date | None = None,
    history_days: int | None = None,
) -> dict[str, list[dict]]:
    rng = random.Random(seed)
    start_day = HISTORY_START
    if history_days is not None:
        end_day = start_day + timedelta(days=max(1, history_days) - 1)
    if end_day is None or end_day < start_day:
        end_day = date(2026, 8, 27)
    month_windows_ = month_windows(start_day, end_day)
    campaign_days = [
        day
        for window in month_windows_
        for day in window
        if CAMPAIGN_START <= day <= CAMPAIGN_END
    ]
    stores = [{"store_id": f"S{index:03d}", "store_name": f"邻里优选{city}{index}店", "city": city, "store_type": "社区店" if index % 2 else "旗舰店", "opened_date": date(2024, 1, 1)} for index, city in enumerate(CITIES, 1)]
    products = []
    for category, names in CATEGORIES.items():
        for name in names:
            index = len(products) + 1
            products.append({"product_id": f"P{index:03d}", "product_name": name, "category_name": category, "list_price": money(rng.uniform(8, 88))})
    members = [{"member_id": f"M{index:05d}", "member_name": f"会员{index:05d}", "city": rng.choice(CITIES), "member_level": rng.choices(["普通", "银卡", "金卡"], [65, 25, 10])[0], "registered_date": start_day - timedelta(days=rng.randint(30, 400))} for index in range(1, member_count + 1)]
    campaigns = [{"campaign_id": CAMPAIGN_ID, "campaign_name": CAMPAIGN_NAME, "start_date": CAMPAIGN_START, "end_date": CAMPAIGN_END, "budget_amount": float(CAMPAIGN_BUDGET)}]
    campaign_members, coupons, exposures, transactions, items, redemptions = [], [], [], [], [], []

    treatment_members = [m for m in members if int(m["member_id"][1:]) % 2 == 1]
    control_members = [m for m in members if int(m["member_id"][1:]) % 2 == 0]

    # 同一个槽位的基础交易会被复制到实验组和对照组各一份，两组的会员数、
    # 活跃月份、交易次数、金额和常规折扣因此完全相同；组间唯一差异是券。
    # 原实现让两组各自独立抽样，实测券效应设为 0 时组间仍差 ¥4,763（伪增量，
    # ROI 227%），也就是说此前对外报告的"增量收入"里绝大部分是抽样噪声。
    slot_count = min(len(treatment_members), len(control_members))
    for slot, (profile, month_indexes) in enumerate(
        assign_activity_profiles(slot_count, rng, len(month_windows_))
    ):
        active_windows = [month_windows_[i] for i in month_indexes]
        base_rows = build_slot_transactions(rng, profile, active_windows, products, stores)
        for group, member in (("control", control_members[slot]), ("treatment", treatment_members[slot])):
            campaign_members.append({"campaign_id": CAMPAIGN_ID, "member_id": member["member_id"], "experiment_group": group})
            # 逐行复制而不是浅拷贝列表：实验组会把核销那一行的折扣改成 ¥8，
            # 浅拷贝会同时改写对照组共享的字典，两组基线就不再相等了。
            rows = [dict(row) for row in base_rows]
            if group == "control":
                for ordinal, row in enumerate(rows):
                    append_transaction(transactions, items, f"T{member['member_id'][1:]}{ordinal:02d}", member["member_id"], row)
                continue
            coupons.append({"coupon_id": f"CP{member['member_id'][1:]}", "campaign_id": CAMPAIGN_ID, "member_id": member["member_id"], "coupon_amount": COUPON_AMOUNT, "issued_date": CAMPAIGN_START, "expiry_date": CAMPAIGN_END})
            exposures.append({"exposure_id": f"E{member['member_id'][1:]}", "campaign_id": CAMPAIGN_ID, "member_id": member["member_id"], "exposure_date": date(2026, 8, 2), "channel": "App推送"})
            campaign_indexes = [i for i, row in enumerate(rows) if CAMPAIGN_START <= row["transaction_date"] <= CAMPAIGN_END]
            redeemed_index = next(
                (i for i in campaign_indexes if rng.random() < COUPON_REDEEM_PROBABILITY), None
            )
            if redeemed_index is not None:
                row = rows[redeemed_index]
                row["discount_amount"] = min(COUPON_AMOUNT, row["gross_amount"])
            for ordinal, row in enumerate(rows):
                transaction_id = f"T{member['member_id'][1:]}{ordinal:02d}"
                append_transaction(transactions, items, transaction_id, member["member_id"], row)
                if ordinal == redeemed_index:
                    # 取落库后交易上的实际折扣，而不是券面额：折扣超过单行最大
                    # 金额时 append_transaction 会截断，核销记录必须与实付一致。
                    redemptions.append({"coupon_id": f"CP{member['member_id'][1:]}", "transaction_id": transaction_id, "redeemed_date": row["transaction_date"], "redeemed_amount": transactions[-1]["discount_amount"]})
            # 券的因果效应：核销会员中以 COUPON_DRIVEN_REPEAT_PROBABILITY 的概率
            # 多产生一次小额到店。只算一次、且只算小篮子，避免把整篮消费全部
            # 归因为活动增量——那会把 ROI 推到几百 percent 的不现实区间。
            if redeemed_index is not None and campaign_days and rng.random() < COUPON_DRIVEN_REPEAT_PROBABILITY:
                product = min(products, key=lambda p: p["list_price"]) if rng.random() < 0.5 else rng.choice(products)
                rows.append(
                    {
                        "transaction_date": rng.choice(campaign_days),
                        "store_id": rng.choice(stores)["store_id"],
                        "gross_amount": money(product["list_price"]),
                        "discount_amount": Decimal("0.00"),
                        "lines": [(product, 1)],
                    }
                )
                append_transaction(transactions, items, f"T{member['member_id'][1:]}{len(rows) - 1:02d}", member["member_id"], rows[-1])
    return {"members": members, "stores": stores, "products": products, "campaigns": campaigns, "campaign_members": campaign_members, "coupons": coupons, "promotion_exposures": exposures, "transactions": transactions, "transaction_items": items, "coupon_redemptions": redemptions}


def ensure_schema(cursor) -> None:
    sql_dir = Path(__file__).parent / "sql"
    for name in ("init-member-retail-schema.sql", "create-member-retail-tables.sql"):
        cursor.execute((sql_dir / name).read_text(encoding="utf-8"))


def load_bootstrap(records: dict[str, list[dict]], run_date: date) -> None:
    columns = {"members": ["member_id", "member_name", "city", "member_level", "registered_date"], "stores": ["store_id", "store_name", "city", "store_type", "opened_date"], "products": ["product_id", "product_name", "category_name", "list_price"], "campaigns": ["campaign_id", "campaign_name", "start_date", "end_date", "budget_amount"], "campaign_members": ["campaign_id", "member_id", "experiment_group"], "coupons": ["coupon_id", "campaign_id", "member_id", "coupon_amount", "issued_date", "expiry_date"], "promotion_exposures": ["exposure_id", "campaign_id", "member_id", "exposure_date", "channel"], "transactions": ["transaction_id", "member_id", "store_id", "transaction_date", "gross_amount", "discount_amount", "paid_amount"], "transaction_items": ["transaction_id", "item_no", "product_id", "quantity", "list_amount", "discount_amount", "paid_amount"], "coupon_redemptions": ["coupon_id", "transaction_id", "redeemed_date", "redeemed_amount"]}
    conn = psycopg2.connect(DB_DSN)
    try:
        with conn.cursor() as cursor:
            ensure_schema(cursor)
            cursor.execute("TRUNCATE raw_ext.coupon_redemptions, raw_ext.promotion_exposures, raw_ext.coupons, raw_ext.campaign_members, raw_ext.transaction_items, raw_ext.transactions, raw_ext.campaigns, raw_ext.products, raw_ext.stores, raw_ext.members, raw_ext.sim_run_log CASCADE")
            # 重刷历史等于换一条业务日历，旧告警的 alert_date 会指向已不存在的
            # 交易日，规则阈值也会拿旧口径的历史值当基线。告警层下一次运行会
            # 重新生成，所以重建时必须一起清掉。
            cursor.execute(
                """
                do $$ begin
                    if to_regclass('monitoring.alert_events') is not null then
                        execute 'delete from monitoring.alert_events';
                    end if;
                end $$;
                """
            )
            for table, fields in columns.items():
                execute_values(cursor, f"INSERT INTO raw_ext.{table} ({', '.join(fields)}) VALUES %s", [tuple(row[field] for field in fields) for row in records[table]])
            cursor.execute("INSERT INTO raw_ext.sim_run_log (run_date, mode, inserted_transactions, inserted_items, status) VALUES (%s, 'bootstrap', %s, %s, 'success')", (run_date, len(records["transactions"]), len(records["transaction_items"])))
        conn.commit()
    finally:
        conn.close()


def build_daily_records(rng: random.Random, run_date: date, members: list[tuple[str, float]], stores: list[str], products: list[tuple[str, Decimal]]) -> tuple[list[tuple], list[tuple]]:
    transactions, items = [], []
    # Keep daily volume in the same order of magnitude as the bootstrap
    # history (about 17 orders/day).  A fixed 220 orders/day creates an
    # artificial month-end spike and makes trend visuals misleading.
    daily_count = max(8, min(len(members), int(round(rng.gauss(17, 4)))))
    # 加权抽样：权重取已有活跃月数的平方，日增因此主要落在长期活跃会员身上。
    # 等概率抽样会在几十个自然日内把"单次活跃"会员推成跨月会员，
    # 让 bootstrap 建立的复购分布被日更慢慢抹平。
    normalized_members = [m if isinstance(m, (tuple, list)) else (m, 1.0) for m in members]
    member_ids = rng.choices(
        [member_id for member_id, _ in normalized_members],
        weights=[weight for _, weight in normalized_members],
        k=daily_count,
    )
    for index, member_id in enumerate(dict.fromkeys(member_ids), 1):
        tx_id = f"D{run_date:%Y%m%d}{index:04d}"
        chosen = [(product_id, price, rng.randint(1, 2)) for product_id, price in rng.sample(products, rng.randint(1, 3))]
        gross = money(sum(price * quantity for _, price, quantity in chosen))
        discount = money(gross * Decimal('0.05')) if rng.random() < .25 else Decimal('0.00')
        # 折扣挂金额最大的一行并截断到该行：挂最后一行时，5% 整单折扣完全可能
        # 超过一件低价商品，写出负数实付；明细与整单的差额也会让报表对不平。
        carrier = max(range(len(chosen)), key=lambda i: chosen[i][1] * chosen[i][2])
        applied = min(discount, money(chosen[carrier][1] * chosen[carrier][2]))
        transactions.append((tx_id, member_id, rng.choice(stores), run_date, gross, applied, money(gross - applied)))
        for item_no, (product_id, price, quantity) in enumerate(chosen, 1):
            list_amount = money(price * quantity)
            item_discount = applied if item_no - 1 == carrier else Decimal('0.00')
            items.append((tx_id, item_no, product_id, quantity, list_amount, item_discount, money(list_amount - item_discount)))
    return transactions, items


ACTIVITY_WEIGHT_SQL = """
select m.member_id,
       power(greatest(coalesce(a.active_months, 0), 1)::numeric, 2)::float as weight
from raw_ext.members m
left join (
    select member_id,
           count(distinct extract(year from transaction_date)::int * 12
                 + extract(month from transaction_date)::int) as active_months
    from raw_ext.transactions
    group by member_id
) a using (member_id)
"""


def load_daily(run_date: date, seed: int) -> int:
    rng = random.Random(seed + run_date.toordinal())
    with psycopg2.connect(DB_DSN) as conn, conn.cursor() as cur:
        ensure_schema(cur)
        cur.execute("select 1 from raw_ext.sim_run_log where run_date=%s and status='success'", (run_date,))
        if cur.fetchone():
            print(f"[member-retail] {run_date}已生成，跳过")
            return 2
        # bootstrap 只在 sim_run_log 里留最后一天一行记录，整条历史却都已装载。
        # 补跑一个落在历史区间内的日期时，只看 sim_run_log 会判定"没跑过"，
        # 于是给已有交易的日子再叠一批，那天凭空翻倍且没有任何断言会报警。
        cur.execute("select count(*) from raw_ext.transactions where transaction_date=%s", (run_date,))
        existing = cur.fetchone()[0]
        if existing:
            print(f"[member-retail] {run_date}已有 {existing} 笔交易，跳过重复装载")
            return 2
        cur.execute("select store_id from raw_ext.stores order by store_id")
        stores = [row[0] for row in cur.fetchall()]
        cur.execute(ACTIVITY_WEIGHT_SQL)
        members = [(row[0], row[1]) for row in cur.fetchall()]
        cur.execute("select product_id,list_price from raw_ext.products order by product_id")
        products = cur.fetchall()
        transactions, items = build_daily_records(rng, run_date, members, stores, products)
        execute_values(cur, "insert into raw_ext.transactions values %s", transactions)
        execute_values(cur, "insert into raw_ext.transaction_items values %s", items)
        cur.execute("insert into raw_ext.sim_run_log(run_date,mode,inserted_transactions,inserted_items,status) values(%s,'daily',%s,%s,'success')", (run_date,len(transactions),len(items)))
    print(f"[member-retail] 日增完成：{len(transactions)}笔交易")
    return 0


def resolve_run_date(explicit: str, mode: str) -> date:
    """确定本次生成的目标业务日期。

    daily 模式不传 --run-date 时自动续接业务日历（库中最新交易日 +1），
    支持无人值守管道按业务日期自然推进；上限是 T-1，绝不生成今天或未来的
    交易日，否则补跑会把业务日期推到系统日期之后（库内曾出现 09-21 的数据
    而当天是 09-19），数据截至标识、告警时效和"最近刷新"全部自相矛盾。
    """
    ceiling = latest_business_day()
    if explicit:
        requested = date.fromisoformat(explicit)
        if requested > ceiling:
            print(f"[member-retail] 业务日期 {requested} 超过 T-1 上限，改用 {ceiling}")
            return ceiling
        return requested
    if mode == "bootstrap":
        return ceiling
    try:
        with psycopg2.connect(DB_DSN) as conn, conn.cursor() as cur:
            cur.execute("select max(transaction_date) from raw_ext.transactions")
            latest = cur.fetchone()[0]
    except psycopg2.Error:
        # 首次运行还没有 raw_ext.transactions，从上限那天开始
        latest = None
    if not latest:
        return ceiling
    return min(latest + timedelta(days=1), ceiling)


def main() -> int:
    parser = argparse.ArgumentParser(description="生成中文会员零售合成数据")
    parser.add_argument("--run-date", default="", help="目标业务日期 YYYY-MM-DD，默认自动续接")
    parser.add_argument("--seed", type=int, default=20260914)
    parser.add_argument("--mode", choices=["bootstrap", "daily"], default="bootstrap")
    args = parser.parse_args()
    run_date = resolve_run_date(args.run_date, args.mode)
    if args.mode == "daily": return load_daily(run_date, args.seed)
    records = build_bootstrap_records(args.seed, end_day=run_date); load_bootstrap(records, run_date)
    print(f"[member-retail] bootstrap完成：{len(records['transactions'])}笔交易，{len(records['transaction_items'])}条明细")
    return 0


if __name__ == "__main__":
    sys.exit(main())
