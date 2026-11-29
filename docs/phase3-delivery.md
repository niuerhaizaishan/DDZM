# Phase 3：经济、交易与大型活动

前端工程在 `admin-web/`，构建产物在 `src/dzmm_bot/admin/static/app/`。本阶段保留工作区原有改动，未修改后端接口或旧版 HTML/JS，未 push、未部署。截图仅保存文件供 Antigravity 审图，未读取到 Codex 图像上下文。

## 7 个模块覆盖

| 页面 | 已实现 |
| --- | --- |
| SettingsView | 经济与个人档案、Club 场次与抽水、日活跃与收益榜 3 个 Tab；独立规则抽屉；8 类 Club 档位；10 级门槛、奖励与推送时段 |
| ShopView | 商品分类、全目录搜索分页、详情与编辑抽屉；预览后新增/修改/删除/恢复；逐项风险确认、错误阻断及错误报告；Excel 导出/模板/文件预览；两种导入选项；购买/使用/授权记录；生成任务重试、常识状态确认结束；动态效果字段与超管权限 |
| DarkMarketView | 规则摘要与抽屉；唯一播报群、交易时长、手续费、公开确认期限、定时推送、各职位额度；全部 7 种状态与分页；交易详情、完整报价链、资金流水、投诉成立/驳回与确认强制下架 |
| CompanyLotteryView | 4 项摘要；规则抽屉；奖池/调节金注资、二次确认开奖、期次、账本、中奖及员工累计统计 4 个 Tab；未开奖号码与盐不渲染 |
| DepartmentAllowanceView | 津贴/风纪罚款 2 个 Tab；全部面额、触发参数、每日封顶；职级执法次数、罚款/抽成/冷却/上限；记录分页与确认撤销；本页连续保存同步配置版本 |
| EventsView | 今日/历史/场景库/投稿/规则 5 个 Tab；候选、投票人、立即截止、指定/改判、作废；今日搜索分页、补充/调时/触发/删除、发言与打赏抽屉；历史状态/群/日期分页；全场景搜索、增改启停删除、角色席位、公告和开场变量；投稿编辑/通过/拒绝；两阶段指令矩阵及跨群通知 |
| PerformancesView | 最长时长抽屉；待审/未来进行中/历史 3 个 Tab；通过、拒绝、取消/结束/结算、延期审批；原因与二次确认；公告后超管限制；消息分页抽屉、安全图片链接、打赏与审计 |

所有 Tab 提供键盘语义；手机抽屉全宽。筛选读取可排队，快速连续变更筛选不会被上一请求的忙碌状态丢弃。

## 接口核对

唯一接口契约来源：`src/dzmm_bot/admin/app.py`、`src/dzmm_bot/admin/static/admin.js`。

- 通用配置、Club、场景与今日场次写入、投票处理、暗网强制下架按对应路由携带 `If-Match` / `Idempotency-Key`。409 保留编辑内容，提供刷新或重新预览路径，不自动覆盖。
- 档案设置提交 `edit_cost + shared_labor + version`，使用独立请求体版本。
- 注资、开奖、投诉、投稿、任务和公演动作使用各自的幂等接口。罚款撤销沿用现有 POST，无新增版本条件。
- 商品编辑按旧版提交行号、操作、公开编号、商品 ID、配置版本、系统标识、原库存及明确字段集。确认只提交服务端批次 ID 与风险确认代码。
- **Excel 上传以仓库为准：`POST /api/game/shop/excel/preview` 使用 multipart FormData，包含原始文件二进制 `file` 和 `synchronize_stock`。** 此接口不接受整段 JSON 或裸 `application/octet-stream` 请求体；未改后端以迎合任务书中的表述。
- 商品效果、删除和恢复仅超管可操作；普通管理员编辑商品保留原效果。公演已发预告后的取消及延期审核沿用超管限制。

## 文件

- `admin-web/src/api/phase3.ts`：接口、请求/响应类型、二进制导入、下载、版本与批次操作。
- `admin-web/src/views/{Settings,Shop,DarkMarket,CompanyLottery,DepartmentAllowance,Events,Performances}View.vue`。
- `admin-web/src/components/business/`：规则卡片、递归表单、事实展示、商品编辑器与预览确认。
- `admin-web/src/composables/business.ts`、`styles/business.css`。
- `admin-web/src/router/index.ts`、`main.ts`、`layouts/AdminLayout.vue`：路由、样式入口与阶段标记。
- `admin-web/scripts/phase3_smoke.py`：真实 Chromium + 严格模拟接口，依照后端 AST 核对配置字段及请求条件；截图与 DOM 指标检查。
- `src/dzmm_bot/admin/static/app/`：构建产物。

## 验证与复现

最终结果：

- `pnpm typecheck` / `pnpm build` 均成功，产物位于指定目录。
- 指定 pytest：**46 passed、1 skipped**；跳过项为已有 Windows 符号链接权限用例。
- 旧版 `tests/admin/test_app.py`：**193 passed**。
- 浏览器：**20 组检查、104 次写入、256 次页面/抽屉布局检查、56 张截图**。1440 / 390 两端横向溢出均为 0，页面脚本异常与非预期控制台错误均为 0；没有未模拟的接口调用。额外覆盖动态效果模板与人数、指令矩阵修改、超管操作已发预告的公演，以及普通管理员的禁止操作。

运行记录与状态：`output/phase3-checks.json`、`output/phase3-{typecheck,build,pytest,legacy-pytest,browser-run}.log`。

浏览器机器可读报告：`output/phase3-browser/metrics.json`，截图同目录。覆盖 1440×900 与 390×844、两类管理员、各模块读写/Tab/抽屉、冲突草稿、读取失败重试、未开奖数据隐藏、导入错误与风险确认。报告列出真实发送的写请求及所有页面/抽屉布局测量；图像视觉验收由 Antigravity 完成。

本机默认安装 FastAPI 0.163.1 / Starlette 1.10.0，其中 TestClient 使用 `httpx2`，与仓库捕获的 `httpx.HTTPStatusError` 不一致，会让原有商店冲突回归测试抛异常。本次使用 `output/phase3-python/` 内隔离的 FastAPI 0.128.0 / Starlette 0.50.0 跑测试，未修改项目依赖、后端或测试断言。

```powershell
# 隔离兼容测试依赖；若已有兼容环境，可跳过安装与 PYTHONPATH 的第一段。
python -m pip install --target output/phase3-python --no-deps fastapi==0.128.0 starlette==0.50.0
$env:TEMP = "$PWD\output\phase3-temp"
$env:TMP = $env:TEMP
$env:PYTHONPATH = "$PWD\output\phase3-python;$PWD\src"
pnpm --dir admin-web typecheck
pnpm --dir admin-web build
python admin-web/scripts/phase3_smoke.py
python -m pytest tests/admin/test_v2_spa.py tests/admin/test_package_data.py tests/admin/test_shop_excel.py -q
python -m pytest tests/admin/test_app.py -q
```

浏览器默认使用本机 Chrome，可通过 `PHASE3_CHROME` 指定可执行文件。`output/phase3-source-hashes.json` 记录了阶段开始时后端与旧版文件的 SHA-256，用于核对这些文件未被本阶段改动。
