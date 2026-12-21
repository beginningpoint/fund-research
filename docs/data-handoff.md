# 基金研究 · 数据入库与交接

联调版 0.3.0。先在空 MySQL 8 库执行 [建表脚本](../db/schema.sql)，或用 Python 初始化，二选一。脚本中主外键、精度、索引、空值、唯一约束可直接查阅。总纲中的 12 组数据拆成 28 张物理表；下列写入边界避免多个模块覆盖同一字段。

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

- fund_snapshot：metrics 和 risk_3y 分别存 1y、3y，windows 按 1m、3m、6m、1y、3y、risk_1y、risk_3y 保存实际交易区间与覆盖状态。外部打分应在快照刷新后按批次写入，新净值日会清空旧评分。前端分页核对 meta.snapshot_id（最近一次成功发布时间）。
- fund_company.performance：以 1y、3y 为键。每个值提供 as_of_date、period_start、period_end、equity_fund_count、fixed_income_fund_count、equity_average_return、fixed_income_average_return、aggregation_method、share_class_policy、classification_policy、weight_date 及 metric_windows。只展示当前发布日数据，缺失不代算。
- fund_manager：career_start 为从业起始日期，tenure_return 为数据组给出的任职年化收益，representative_ids 为有序基金 ID 数组。在管规模只在所有当前任职基金有同一期规模时相加。跨组独立权限另行对接。
