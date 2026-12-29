# 经营数据分析与自动化运营工作流

> **在线互动展示页**：[https://linli-youxuan-portfolio.pages.dev/](https://linli-youxuan-portfolio.pages.dev/)  
> **数据边界声明**：本项目全部业务数据均由固定种子合成脚本生成（社区零售模拟场景），旨在完整展示**数据整理与口径统一、阻断式质量体检、Power BI 多页业务看板、多维交互分析、配对活动评估与飞书自动化日报**的端到端工作流与业务功能，不代表真实企业业绩。

---

## 一、在线展示页核心内容

打开 [展示网页](https://linli-youxuan-portfolio.pages.dev/)（同时支持下载本仓库后离线双击 `index.html` 直接运行，零外部依赖）：

- **首屏主舞台 · Power BI 5 页 2× 超清实机成果**：1360px 满幅呈现 5 页浅色现代商务风格 Power BI Desktop 实机看板（经营总览、会员运营、营销活动效果、优惠券策略与行动名单、商品与门店深度分析），支持「单页精讲（含业务问题／设计看点／决策动作 3 栏解读）」「五页全景」与全屏 4K 放大查看。
- **一、自动化数据分析工作流**：支持一键切换「日常巡检全流程」「账实不符拦截」「业绩下滑预警」3 种业务情景，清晰呈现 6 步处理轨道、核查记录表及各环节痛点与产出。
- **二、在线交互分析演示**：
  - **经营总览拆解**：6 城 × 4 品类交叉筛选，指标卡、月度双轴环比图、城市排名条与品类占比堆叠条即时联动重算。
  - **会员分层与动态召回**：拖动「沉默判定天数」与「高风险近90天消费门槛」实时重算 600 名模拟会员分层，支持风险筛选、搜索与**一键导出 UTF-8 BOM 中文 Excel 召回名单 CSV**。
  - **营销活动效果评估**：调节单券面额、核销率与复购带动率，实时对比 300 对实验组与对照组实付表现、预算进度并自动输出扩量／止损建议。
  - **触达跟进与复盘校验**：展示召回转化漏斗与一线回执填报三情景整批校验拦截演示。
- **三、飞书自动经营日报与异常预警**：清爽双列交互布局，左侧自由勾选异常与看板刷新条件，右侧实时演示红／灰／绿三态飞书交互日报卡片（含 2×3 灰底 KPI 宫格与防假绿校验机制）。
- **四、核心指标口径说明与跨行业复用**：5 组常见分析误区与严谨口径对照表，以及社区零售、综合电商、SaaS 订阅、教育与本地生活 4 套行业复用矩阵。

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
  G --> H["业务交付产物<br/>5页看板 · 召回CSV · 飞书三态卡片"]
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
| **自动化上线与安全** | 固定随机种子 `20260914` 可逐笔复算；GitHub Actions 自动部署至 Cloudflare Pages；数据库口令走 `.env`，飞书 Webhook 仅读进程环境变量 | 零密钥入库，推送 `main` 即自动更新线上展示页 |

---

## 四、仓库目录结构

```text
linli-youxuan-portfolio/
├── index.html                                  # 经营数据分析与自动化运营工作流单文件展示页
├── .github/workflows/deploy-cloudflare-pages.yml # 自动构建并部署至 Cloudflare Pages
├── images/
│   ├── powerbi/                                # 5页 Power BI Desktop 2× 超清实机原图
│   └── feishu/                                 # 新版飞书经营日报红/绿双态实机推送存档图
├── dbt/
│   ├── dbt_project.yml                         # dbt 工程配置与业务参数变量（沉默天数/高价值门槛）
│   ├── profiles.example.yml                    # 脱敏 dbt 连接配置模板（环境变量注入）
│   ├── models/member_retail/
│   │   ├── sources.yml                         # PostgreSQL 贴源表声明
│   │   ├── staging/                            # 10 个清洗层视图 SQL
│   │   └── marts/                              # 13 个维度/事实/实验/召回建模表 SQL + schema.yml
│   └── tests/                                  # 13 个自定义业务断言 SQL
├── scripts/                                    # 数据生成、门禁、日报、名单导出、回执校验与刷新脚本
├── tests/                                      # Python 自动化单元测试套件（6 个核心测试模块）
├── docs/                                       # 数据字典、看板视觉契约、飞书推送规范与业务解读
├── samples/                                    # 脱敏样例产物（日报 Markdown / 新版飞书卡片 JSON / 召回名单样例）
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
