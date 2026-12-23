# 智投顾 · 基金研究工作台后端

T4 后端 0.3.0，FastAPI + Pydantic 2 + SQLAlchemy 2 + MySQL 8。提供 47 个接口（45 个 JSON、2 个 Excel 下载）、28 张表、离线 Swagger UI 和自动化测试。演示环境包含 6 只模拟基金。

## 与 lyx 前端联调

按 [lyx 分支 a4e1873](https://github.com/beginningpoint/fund-research/tree/a4e1873e54998c7457856e7658dc870e2fb02b4f/fund-research-workbench) 的 services 核对。请以本服务的 /openapi.json 为准。前端若通过 Vite 代理，要同时转发 /api 和 /openapi.json。分支里静态 YAML 的部分响应禁止额外字段，但页面会读取分页 meta、active_alert_fund_count 等新增信息；若使用严格校验，请更新契约。前端原有本地组合、对比和表格导出需要显式切换到服务端接口。

| 功能 | 路径（均在 /api/v1 下） | 约定 |
| --- | --- | --- |
| 基金筛选 | GET /funds、/funds/export | 32 个查询参数；导出沿用条件与排序，忽略分页。默认 1y，支持 3y，固定收益期限独立，空值排最后。 |
| 公司、经理 | GET /companies、/managers | 使用 company_id、manager_id 在基金列表反查。 |
| 画像 | GET /funds/{fund_id}/portrait | 一次返回概况、走势、业绩、持仓、归因和公告首屏；可单独调用各页签。 |
| 关注、对比 | /watchlist、POST /comparison | 关注按人隔离；对比 2–4 只不同基金，按共同净值日对齐，同报告期对比前十持仓。 |
| 待研组合 | /portfolios、GET /portfolios/{portfolio_id}/export | 用 fund_ids 或不含分页的 criteria 保存有序快照，更新携带 version。组合说明 description 最多 500 字，省略保留原值，空字符串清空，不接受 null。 |
| 出入库 | /library-applications、/fund-library、/fund-library/history | 按批次记录入库、出库和关联预警；审批需传 comment，通过可为空字符串，驳回须写原因。 |
| 风险 | /alert-rules、/alerts、POST /alerts/scan | 管理员增改、停启、归档、扫描、解除；研究员可查看预警并发起出库。 |
| 诊断 | GET /funds/{fund_id}/diagnosis | 仅读取当前发布日缓存；没有报告则返回 unavailable。 |

## 第一次运行

Windows 装好 Python 3.11+ 后双击 **run-demo.cmd**。首次运行会创建 .venv 并联网安装依赖。默认访问 [接口调试页](http://127.0.0.1:8000/docs)。保持首次启动的窗口打开，按 Ctrl+C 停止。重复启动会识别已有的基金研究服务，显示访问地址，按回车关闭重复窗口即可。

如果 8000 被其他程序占用，演示模式会顺序尝试 8001–8009，请以窗口显示的实际地址为准，并同步修改前端代理端口。也可用 `.\.venv\Scripts\python.exe -m app demo --port 8010` 指定单个端口。MySQL 的 serve 模式仍使用指定端口，默认 8000。

在 POST /auth/login 选择 Try it out，输入下面的 JSON 并 Execute。登录后浏览器自动携带 HttpOnly 会话 Cookie，不用填 Authorize。切换身份时重新登录，或使用另一个浏览器窗口的独立隐私会话。

```json
{"username":"researcher","password":"Demo1234!"}
```

演示账号 researcher、researcher2、admin 共用上面的演示密码。demo 模式仅监听 127.0.0.1，使用 runtime/demo-v03.sqlite（保留旧版演示文件）；重复启动会保留个人操作。测试账号只用于演示库。所有示例均为人工数据。

1. 研究员调用 GET /funds，按 fund_code 或名称搜索。demo-01（代码 000001）有两位经理、持仓、公告和示例归因。demo-03 为复杂产品，demo-04 已入库并有规模预警，demo-05 无完整一年记录，demo-06 暂无净值。
2. PUT /watchlist/demo-01，提交 `{"note":"继续观察"}`；重复提交更新备注。GET /watchlist 返回当前用户清单。
3. POST /library-applications，提交 `{"fund_id":"demo-01","request_type":"entry","reason":"联调测试","due_diligence":"已检查模拟资料"}`，复制返回的 data.application_id。
4. 切换 admin，POST /library-applications/{application_id}/decision，提交 `{"decision":"approved","comment":""}`，查看 GET /funds?in_library=true 和 /audit-logs。再次审批应为 409。要恢复样本，可用研究员提交 exit 申请再由管理员通过。
5. admin 调用 POST /sync-jobs，提交 `{"job_type":"sync"}`，用 data.job_id 查看 /sync-jobs/{job_id} 和 /logs。202 表示入队，完成以 succeeded 为准。

## 前后端接入

- 根地址 http://127.0.0.1:8000/api/v1。推荐 Vite 将 /api 原样代理到 http://127.0.0.1:8000。跨端口直连需使用相同主机名、启用 Axios withCredentials；WEB_ORIGINS 以逗号分隔，默认允许 localhost 和 127.0.0.1 的 5173 端口。写请求检查 Origin，会话 SameSite=Strict，8 小时失效，退出立即作废。HTTPS 下设置 SECURE_COOKIE=1。
- [唯一接口契约](docs/api/openapi.yaml) · [请求与响应示例](docs/api/examples.json) · [MySQL DDL](db/schema.sql) · [数据团队交接说明](docs/data-handoff.md)。运行后也可取 /openapi.yaml 和 /openapi.json。前端按 YAML 生成类型；登录示例请使用本文的测试账号，JSON 的 request_body:null 表示省略凭据示例。
- 返回统一为 code、message、data、trace_id、timestamp，错误增加 details。成功取 response.data.data；400 查询参数错误、401 未登录、403 权限不足、404 不存在或非本人申请、409 状态冲突/复杂产品禁入、422 表单错误。管理员看全部审批；研究员首页待审批数为 null、待审批数组为空，个人申请在 /library-applications 查看。管理员不能提交申请或修改关注。审批禁止自审。
- 入库申请对复杂产品返回 409，分类未核验返回 503，审批时复核。出库可以关联 alert_id、library_entry_id。解除预警不出库，出库通过关闭未解除预警。未解除的同基金同规则不会重复触发。
- 规则示例：POST /alert-rules 提交 {"metric_key":"latest_size_cny","comparison":"lt","threshold":"50000000.00","enabled":true}，再 POST /alerts/scan。回撤、波动率用六位比例字符串，评级仅支持 eq。PUT 传完整内容及当前 version，DELETE 传 ?version=当前版本，旧版本返回 409。

## MySQL 联调

在独立空库中运行，推荐 MySQL 8.0.16+、utf8mb4_bin。创建数据库后，选择用 db/schema.sql 建表或执行 init，二者只需一种。下方为 PowerShell 示例，替换连接信息，密码特殊字符先做 URL 编码。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DATABASE_URL = 'mysql+pymysql://USER:PASSWORD@127.0.0.1:3306/fund_research?charset=utf8mb4'
.\.venv\Scripts\python.exe -m app init
.\.venv\Scripts\python.exe -m app create-user --username analyst --role researcher
.\.venv\Scripts\python.exe -m app create-user --username reviewer --role admin
.\.venv\Scripts\python.exe -m app serve
```

空的专用测试库也可用 `python -m app seed-demo` 代替创建账号和导入数据。serve 默认只监听回环地址。任务由单服务进程后台执行，重启中断且确认已停服后，运行 `python -m app recover` 将遗留任务标为失败，再启动服务并重新提交。不要在任务运行时执行 recover。

## 验证与范围

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

默认用独立临时 SQLite 文件。仅对专用空测试库可设置 T4_TEST_DATABASE_URL 指向 MySQL，测试会写入模拟数据、申请、审计、任务等。测试核对 OpenAPI 3.1、示例与实际 47 个操作的响应，覆盖角色隔离、冲突、并发审批和任务失败保留已发布数据。建表定义在 app/models.py，修改后用 `python -m app export` 刷新 DDL；已有数据库需单独迁移。

已使用 e54c825 原版 MySQL 表结构的环境应停服备份后执行一次 [升级脚本](db/upgrade-0.2-to-0.3.sql)，再提交 recompute 重算快照。不要对旧库直接执行建表脚本。

验证范围为独立 SQLite 和 MySQL 8 测试库。真实数据采集、量化模型、AI 报告生成、跨组授权及浏览器端到端联调另行对接。Swagger UI 5.36.0 资源来自 swagger-ui-dist，许可证见 static/swagger。
