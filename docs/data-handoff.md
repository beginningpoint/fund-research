# 基金研究 · 数据入库与交接

联调版 0.4.0。先在空 MySQL 8 库执行 [建表脚本](../db/schema.sql)，或用 Python 初始化，二选一。脚本中主外键、精度、索引、空值、唯一约束可直接查阅。总纲中的 12 组数据拆成 29 张物理表；下列写入边界避免多个模块覆盖同一字段。

## 数据团队的交付顺序

1. 先写 fund_company、fund_manager、benchmark，再写 fund 和 fund_tenure。每种基金份额使用一个稳定 fund_id；fund_code 是独立字符串，保留前导零，不能转整数。公司和经理名称允许重复。任职结束时写 end_date，当前任职用 NULL。多经理各存一行。
2. fund_nav 每份额、每交易日一行，unit_nav 为单位净值，adjusted_nav 为含分红再投资的复权净值。benchmark_quote 按基准、交易日唯一。fund_size 按报告期末存人民币元，并填真实披露日。日期均按上海自然日，时间戳以 UTC 写入 DATETIME。基金类型、风险、申赎状态用 [YAML](api/openapi.yaml) 的枚举值。source_name 填来源，禁止混入 DEMO。
3. holding_report 是报告主表，asset_allocation、industries 分别使用 Holdings 对应数组结构，权重是六位小数字符串。fund_holding 按报告和证券代码一行，代码带市场后缀；最多返回权重最高的 10 条。announcement 使用纯文本及真实来源 URL。fund_attribution 按实际首末数据日精确匹配；style_exposures 采用 Attribution 中的数组格式。
4. fund_snapshot 每个份额一行。外部计算负责 metrics 中的同类排名、风险调整指标、集中度、经理、行业、归因等扩展值，键名及类型参见 Metrics；radar 是维度到 0–100 分的对象，例：{"return":"75.00","defense":"62.00","stability":null,"size":null,"experience":null}。缺失值使用 null。数据团队先验证数值口径及所属日期；不要把上一期的排名、归因或评分直接沿用到新一期。同步输入和审批业务不共用写账号。
5. 入库完成后再由管理员触发 POST /api/v1/sync-jobs，job_type=sync。它读取本地已导入数据，按不晚于今日的最新净值日发布快照，不负责联网抓取。recompute 只重算已发布日期以内的数据。任务串行，记录在 sync_job、sync_log、sync_state。成功才更新全局日期，失败时保留原发布日期。行情与披露数据请使用受控的批量导入窗口；不提供外部导入任务的跨表回滚。
6. 返回值与数据源核对：至少验证一只正常、多经理、新成立、暂无披露、复杂、迷你基金；检查指标小数、代码、报告期、日期错位、空值排序和回撤正负号。真实数据未随本后端交付。

## 首批计算口径（候选，待数据团队确认）

- 所有金额按元，API 输出两位；净值和指数四位；费率、收益、波动率、配置权重用比例字符串六位，0.050000 表示 5%。展示舍入为四舍五入。迷你基判断为最近已披露规模小于 50,000,000 元，缺失时为 null。四季平均不足四期不输出。
- 固定期限收益以截至日向前平移相应月数，再取不晚于目标日的最后一条净值作基准。缺少基准日历史时为空。区间默认最近一年，首尾均含，取实际交易日；超额为同期累计收益之差，基准缺点不填补。区间收益曲线从首个数据点归零。
- 回撤序列 = 当日复权净值 / 区间历史峰值 − 1。最大回撤返回非负幅度；回撤发生日取第一次最深谷底，恢复日取该谷底后首次回到原峰值的日期，无回撤为 unknown。固定周期（1y、3y）历史不足时仍展示可用曲线，风险指标为 null。起止日期须成对指定，与 metric_period 互斥。实际区间见 period_start/end，覆盖状态看 metric_windows。年化收益需覆盖 365 个自然日；波动率用日收益样本标准差乘 √252，下行风险以 0 为目标。无风险利率和多因子模型尚未约定，不虚构缺失指标。
- 每日批处理刷新 fund_snapshot 中的净值、日涨跌、期限收益、回撤、波动、下行、年化、卡玛、超额及披露规模；其他指标由数据模块同批维护。预警扫描读取近一年 max_drawdown、annualized_volatility、最新已披露 latest_size_cny 和 rating；空值不触发。同一基金和规则只保留一条未解除的预警，出库同步关闭。

## 后端业务表与预留出口

app_user、user_session 由服务管理。watchlist 以用户和基金为联合主键。library_application 通过 pending_fund 唯一限制重复申请，决定后清空该列，保留历史。fund_library 只存当前在库记录；审批、出入库和 audit_log 事务提交。alert_rule、fund_alert 与后台扫描共同使用。业务库禁止前端或其他组直写。

library_history 以 library_entry_id 标识每次在库批次。出库仅移除当前在库记录，保留原申请、批次与预警证据。research_portfolio、portfolio_member 保存本人筛选条件及有序快照。diagnosis_cache 按基金、发布日、模型版本存储 JSON，result 可含 report_id 和 due_diligence_summary；无同日报告时不复用历史诊断。

## 新增数据接口

- fund_snapshot：metrics 和 risk_3y 分别存 1y、3y，windows 按 1m、3m、6m、1y、3y、risk_1y、risk_3y 保存实际交易区间与覆盖状态。同步或重算只替换本地计算字段。外部数据应按批次更新，具体约定见下文。前端分页核对 meta.snapshot_id（最近一次成功发布时间）。
- fund_company.performance：以 1y、3y 为键。每个值提供 as_of_date、period_start、period_end、equity_fund_count、fixed_income_fund_count、equity_average_return、fixed_income_average_return、aggregation_method、share_class_policy、classification_policy、weight_date 及 metric_windows。只展示当前发布日数据，缺失不代算。
- fund_manager：career_start 为从业起始日期，tenure_return 为数据组给出的任职年化收益，representative_ids 为有序基金 ID 数组。在管规模只在所有当前任职基金有同一期规模时相加。跨组独立权限另行对接。

## 0.4 外部指标与版本

- 数据组负责写入 fund_snapshot.metrics / risk_3y 中的 sharpe、peer_percentile 等外部字段、peer_category、peer_count、radar 与 scoring_version。使用同一批次的 external_as_of_date 标注外部指标日期；该日期可为空，不能以同步日代替。列表和画像中的基金摘要、概览、业绩分别返回此日期。展示方应在日期不一致时标明各自日期。
- 新净值日、历史不足和同日重算都保留外部字段，包括 0 和 null。外部数据过期或需撤回时由提供方明确覆盖或清除。后端负责固定期限收益、年化收益、超额收益、波动率、最大回撤及发生日、恢复日及状态、下行风险和 Calmar；只更新这些本地字段。数据组更新 JSON 时请按键合并，避免覆盖其他来源。
- 评分版本优先取 fund_snapshot.scoring_version，未填时使用服务端环境变量 SCORING_VERSION。五维评分仅用于默认 1y 概览。归因版本取匹配统计起止日的 fund_attribution.model_version，其次使用 ATTRIBUTION_MODEL_VERSION。仅在同一部署内使用统一版本时设置默认值。未知版本返回 null，不从模型名猜测，未匹配到归因记录也不标注版本。

## 0.4 场内 ETF 与基准指数 K 线

| 示例请求（需会话） | 数据源 |
| --- | --- |
| GET /api/v1/funds/demo-04/kline?period=day&start_date=2026-12-14&end_date=2026-12-18 | fund.is_listed_etf=true，使用 etf_quote.fund_id |
| GET /api/v1/benchmarks/b1/kline?period=week | benchmark_quote.benchmark_id，基准 ID 见基金概览或首页 |

基金类型 index_etf 同时覆盖普通指数基金，不能代替场内资格。只有明确标记 is_listed_etf=true 才查场内行情。两张表按标的和 trade_date 唯一，写入未复权 open_price、high、low、close、volume，不从净值或收益率推导。价格/点位返回四位小数，成交量返回两位小数，ETF 以份计；基准沿用供应方统一成交量口径，不能确认时传 null。

period 可选 day（默认）、week（周一为首日）、month。起止日期成对、首尾包含，默认最近 12 个月。查询不越过全局发布日；首尾周或月仅按查询范围内的交易日计算。bars 按时间升序，period_start 和 date 为首末实际交易日。取首开、最高、最低、末收和成交量之和。无交易记录的日期不填补。

- ready：有效行情。partial：部分柱缺失或缺量；任一天缺量时本柱 volume 为 null，真实零量仍是 "0.00"。
- 已入库记录的开高低收缺项或不合法时跳过该周期。没有有效柱时 status=unavailable、bars=[]；不适用或未确认上市的产品返回 unsupported。
- 查询参数错误返回 400，未登录返回 401，标的不存在返回 404。日、周、月均返回相同结构；图表和技术指标由前端使用 bars 计算与展示。
