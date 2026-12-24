# 经营数据分析与自动化运营工作流（邻里优选模拟验证场景）

> **在线互动能力控制台**：[https://linli-youxuan-portfolio.pages.dev/](https://linli-youxuan-portfolio.pages.dev/)  
> **数据边界声明**：本项目全部业务数据均由固定种子合成脚本生成，旨在完整展示**数据仓库分层建模、阻断式质量门禁、多维交互分析、配对实验评估与飞书自动化触达**的端到端工程与业务能力，不代表真实企业业绩。

---

## 一、在线展示页核心互动能力

打开 [展示网页](https://linli-youxuan-portfolio.pages.dev/)（同时支持下载本仓库后离线双击 `index.html` 直接运行，零外部依赖，支持暗/亮双主题切换）：

1. **全链路自动化管道模拟器**：一键演练「正常日全链路跑批」「会计金额不平硬阻断（熔断下游）」「Power BI 未刷新降级提示（灰卡防假绿）」，实时滚动终端日志并支持点击 7 个节点查看规则。
2. **多维交互式 BI 看板沙盒 ＋ Power BI 实机对照**：
   - **经营总览**：6 城 × 4 品类多维联动筛选，KPI、月度双轴环比图、城市单色系渐变排名图与品类细环图即时重算。
   - **会员 RFM 动态召回引擎**：拖动「沉默判定天数」与「近90天实付门槛」滑块实时重算 600 名会员分层与优先级，支持搜索过滤并**一键导出 UTF-8 BOM 中文 CSV 召回名单**。
   - **A/B 配对实验与券策略推演**：调节单券面额、核销率与复购带动率，自动验证“实付已扣券、不重复扣让利”的会计口径并实时输出运营策略诊断。
   - **召回执行闭环实验室**：交互式测试中文回执 CSV 整批原子校验、外键拦截与 `action_id` 幂等回填。
   - **Power BI 实机成品墙**：一键切换审阅 4 页 Power BI Desktop 实机高清交付截图。
3. **飞书经营日报与三态告警演练舱**：自由注入 4 类经营异常、模型刷新态与门禁心跳态，实时渲染红/灰/绿三态飞书交互卡片并同步生成真实 Webhook JSON 载荷。
4. **dbt 数据血缘图谱与核心源码透视**：点击节点高亮上下游依赖关系，直接在线审阅核心 SQL 与 Python 源码。
5. **跨行业工作流迁移蓝图**：一键切换社区零售、综合电商、B2B SaaS、教育与本地生活 4 套行业适配方案。

---

## 二、全链路系统架构

```mermaid
flowchart LR
  A["固定种子合成数据<br/>generate_member_retail_data.py"] --> B["PostgreSQL 贴源层<br/>raw_ext (10张表)"]
  B --> C["dbt 清洗层<br/>staging (10个视图)"]
  C --> D["dbt 指标应用层<br/>marts (13张维/事实表)"]
  D --> E{"阻断式质量门禁<br/>5不变量 + 4告警 + 心跳"}
  E -- "任一不变量失败 (exit 1)" --> X["熔断拦截<br/>不出日报与召回名单"]
  E -- "5/5 全部通过" --> F["dbt 业务断言测试<br/>30项测试"]
  F --> G["Power BI 模型刷新<br/>Tabular Editor + TMSL"]
  G --> H["业务交付产物<br/>4页看板 · 召回CSV · 飞书三态卡片"]
  H --> I["一线运营回填<br/>幂等回执 → 7/30天观察复盘"]
```

---

## 三、核心工程与业务亮点

| 维度 | 具体实现 | 解决的核心痛点 |
|---|---|---|
| **指标口径治理** | `mr_fct_member_rfm.sql` 采用 `LEFT JOIN` 保留未首购会员；`mr_fct_campaign_experiment_results.sql` 先按券聚合再关联、采用 ITT 全分派口径且不重复扣除券让利 | 杜绝内连接吞掉零购买会员、一对多联接放大 GMV、同一笔优惠重复扣减等经典分析错误 |
| **阻断式质量门禁** | `run_member_retail_data_quality.py` 强制校验 5 项会计与唯一性不变量，不通过直接退出非零并更新状态机为 `blocked` | 防止脏数据进入经营日报与运营触达名单 |
| **防假阴性机制** | 每日必落一行 `PIPELINE_HEARTBEAT` 心跳；Power BI 未运行时记录 `refresh_state=skipped`，飞书卡片自动标灰 | 避免“门禁没跑”或“看板停在旧缓存”被误读为“今天一切绿色健康” |
| **执行反馈闭环** | `import_member_retail_recall_feedback.py` 整批原子校验日期与外键，以 `action_id` 幂等更新，下游自动统计联系后 7/30 天转化 | 打通“看数 → 导出名单 → 一线触达 → 回填复盘”最后一公里 |
| **安全与可复现** | 固定随机种子 `20260914` 可逐笔复算；数据库口令走 `.env`，飞书 Webhook 仅读当次进程环境变量 | 零密钥入库，避免误向生产群自动发消息 |

---

## 四、仓库目录结构

```text
linli-youxuan-portfolio/
├── index.html                                  # 互动能力控制台单文件展示页（Cloudflare Pages 入口）
├── images/
│   ├── powerbi/                                # 4页 Power BI Desktop 实机高清截图
│   └── feishu/                                 # 飞书经营日报有预警 / 无预警实机推送截图
├── dbt/
│   ├── dbt_project.yml                         # dbt 工程配置与业务参数变量（沉默天数/高价值门槛）
│   ├── profiles.example.yml                    # 脱敏 dbt 连接配置模板（环境变量注入）
│   ├── models/member_retail/
│   │   ├── sources.yml                         # PostgreSQL 贴源表声明
│   │   ├── staging/                            # 10 个清洗层视图 SQL
│   │   └── marts/                              # 13 个维度/事实/实验/召回建模表 SQL + schema.yml
│   └── tests/                                  # 13 个自定义业务断言 SQL
├── scripts/
│   ├── sql/                                    # 5 个 PostgreSQL 建表与告警规则 SQL
│   ├── db_connection.py                        # 统一数据库连接串解析模块
│   ├── generate_member_retail_data.py          # 固定种子合成数据生成器（bootstrap / daily）
│   ├── run_member_retail_data_quality.py       # 5 项阻断门禁 + 4 项经营告警 + 心跳落库
│   ├── member_retail_alerts.py                 # 告警业务中文口径格式化
│   ├── member_retail_daily_report.py           # 日报生成 + 飞书红/灰/绿三态卡片构造与显式推送
│   ├── member_retail_run_state.py              # 流水线状态机与交付准入校验
│   ├── evaluate_member_retail_experiment.py    # 会员级 300 对配对实验完整性自测
│   ├── export_member_retail_recall_list.py     # 待召回行动名单导出（UTF-8 BOM CSV）
│   ├── import_member_retail_recall_feedback.py # 召回回执整批校验与幂等事务导入
│   ├── refresh_powerbi.py / .ps1 / .csx        # Power BI Desktop 模型检测与 TMSL 刷新脚本
│   ├── run_member_retail_pipeline.ps1          # 每日 09:00 端到端串联编排脚本
│   └── register_daily_task.ps1                 # Windows 计划任务注册脚本
├── tests/                                      # Python 自动化单元测试套件（6 个核心测试模块）
├── docs/                                       # 数据字典、看板视觉契约、飞书推送规范与业务解读
├── samples/                                    # 脱敏样例产物（日报 Markdown / 飞书卡片 JSON / 召回名单样例）
├── .env.example                                # 环境变量配置模板（无真实口令）
└── requirements.txt                            # Python 与 dbt 依赖清单
```

---

## 五、本地复现指引（可选）

1. **离线体验互动展示页**：直接用任意现代浏览器打开根目录 `index.html` 即可体验全部交互能力。
2. **本地运行完整数据管道**：
   ```powershell
   # 1) 准备环境变量
   Copy-Item .env.example .env
   # 填入本地 PostgreSQL 15 凭据，并复制 dbt/profiles.example.yml 为 dbt/profiles.yml

   # 2) 安装依赖并初始化合成基线数据
   pip install -r requirements.txt
   python scripts/generate_member_retail_data.py --mode bootstrap --run-date 2026-09-14 --seed 20260914

   # 3) 运行 dbt 建模、阻断式质量门禁与断言测试
   dbt run --select tag:member_retail --project-dir dbt --profiles-dir dbt
   python scripts/run_member_retail_data_quality.py
   dbt test --select tag:member_retail --project-dir dbt --profiles-dir dbt

   # 4) 运行 Python 单元测试
   pytest tests/
   ```
