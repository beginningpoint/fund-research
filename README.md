# 智投顾 · 基金研究工作台后端

T4 首批联调版 0.2.0-rc.1，FastAPI + Pydantic 2 + SQLAlchemy 2 + MySQL 8。包含 24 个接口、27 张表、Swagger UI 离线资源和独立测试。契约由收到的 0.1.0-draft 修订，仍待前端与数据负责人确认。这里是后端和接口调试页，业务前端由前端组接入。

## 第一次运行

Windows 装好 Python 3.11+ 后双击 **run-demo.cmd**。首次运行会创建 .venv 并联网安装依赖。默认访问 [接口调试页](http://127.0.0.1:8000/docs)。保持首次启动的窗口打开，按 Ctrl+C 停止。重复启动会识别已有的基金研究服务，显示访问地址，按回车关闭重复窗口即可。

如果 8000 被其他程序占用，演示模式会顺序尝试 8001–8009，请以窗口显示的实际地址为准，并同步修改前端代理端口。也可用 `.\.venv\Scripts\python.exe -m app demo --port 8010` 指定单个端口。MySQL 的 serve 模式仍使用指定端口，默认 8000。

在 POST /auth/login 选择 Try it out，输入下面的 JSON 并 Execute。登录后浏览器自动携带 HttpOnly 会话 Cookie，不用填 Authorize。切换身份时重新登录，或使用另一个浏览器窗口的独立隐私会话。

```json
{"username":"researcher","password":"Demo1234!"}
```

演示账号 researcher、researcher2、admin 共用上面的演示密码。demo 模式仅监听 127.0.0.1，使用 runtime/demo.sqlite；重复启动会保留个人操作。测试账号只用于演示库。所有示例均为人工数据。

1. 研究员调用 GET /funds，按 fund_code 或名称搜索。demo-01（代码 000001）有两位经理、持仓、公告和示例归因。demo-03 为复杂产品，demo-04 已入库并有规模预警，demo-05 无完整一年记录，demo-06 暂无净值。
2. PUT /watchlist/demo-01，提交 `{"note":"继续观察"}`；重复提交更新备注。GET /watchlist 返回当前用户清单。
3. POST /library-applications，提交 `{"fund_id":"demo-01","request_type":"entry","reason":"联调测试","due_diligence":"已检查模拟资料"}`，复制返回的 data.application_id。
4. 切换 admin，POST /library-applications/{application_id}/decision，提交 `{"decision":"approved"}`，查看 GET /funds?in_library=true 和 /audit-logs。再次审批应为 409。要恢复样本，可用研究员提交 exit 申请再由管理员通过。
5. admin 调用 POST /sync-jobs，提交 `{"job_type":"sync"}`，用 data.job_id 查看 /sync-jobs/{job_id} 和 /logs。202 表示入队，完成以 succeeded 为准。

## 前后端接入

- 根地址 http://127.0.0.1:8000/api/v1。推荐 Vite 将 /api 原样代理到 http://127.0.0.1:8000。跨端口直连需使用相同主机名、启用 Axios withCredentials；WEB_ORIGINS 以逗号分隔，默认允许 localhost 和 127.0.0.1 的 5173 端口。写请求检查 Origin，会话 SameSite=Strict，8 小时失效，退出立即作废。HTTPS 下设置 SECURE_COOKIE=1。
- [唯一接口契约](docs/api/openapi.yaml) · [请求与响应示例](docs/api/examples.json) · [MySQL DDL](db/schema.sql) · [数据团队交接说明](docs/data-handoff.md)。运行后也可取 /openapi.yaml 和 /openapi.json。前端按 YAML 生成类型；登录示例请使用本文的测试账号，JSON 的 request_body:null 表示省略凭据示例。
- 返回统一为 code、message、data、trace_id、timestamp，错误增加 details。成功取 response.data.data；400 查询参数错误、401 未登录、403 权限不足、404 不存在或非本人申请、409 状态冲突/复杂产品禁入、422 表单错误。管理员看全部审批；研究员首页待审批数为 0、待审批数组为空，个人申请在 /library-applications 查看。管理员不能提交申请或修改关注。审批禁止自审。
- 这版修正关注和审批示例、无回撤时的恢复状态、非负筛选、条件必填；增加 Overview 和 Performance 的实际区间、基金列表和公告分页的 meta。下游请同步新 YAML。与旧版 Spring Boot 端口 8090、裸响应和 X-User-Id 约定不兼容。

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

默认用独立临时 SQLite 文件。仅对专用空测试库可设置 T4_TEST_DATABASE_URL 指向 MySQL，测试会写入模拟数据、申请、审计、任务等。测试核对 OpenAPI 3.1、示例与实际 24 个操作的响应，覆盖角色隔离、冲突、并发审批和任务失败保留已发布数据。建表定义在 app/models.py，修改后用 `python -m app export` 刷新 DDL；已有数据库需单独迁移。

这里验证的是本地服务。未接入队友的 React 页面或真实数据管线，未执行 WebRunner 性能压测。公司/经理独立列表、对比、待研组合导出、预警管理、AI 诊断和跨组出口按原稿留到后续批次。Swagger UI 5.36.0 资源来自 swagger-ui-dist，许可证见 static/swagger。
