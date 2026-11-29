# Phase 2：小游戏中心与 12 款小游戏

交付为本地代码和构建产物，未 push、未部署。Antigravity 负责视觉验收；本次未读取任何截图。

## 范围与接口契约

- 新增 `/v2/games/:gameKey`，统一详情壳、面包屑、返回中心按钮、独立 TagsView 标签及 12 个 Ctrl+K 命令。详情页保持小游戏中心菜单高亮。
- 中心支持全部、进行中、分类与关键词筛选。真实当前对局接口是 **`GET /api/gameplay/current`**；仓库没有任务书中提到的 `/api/game/current`。每 10 秒刷新，缓存页停用后停止定时器；失败明确提示状态未知或保留旧数据。
- 普通规则使用各游戏 `GET /api/game/<gameKey>/settings` 与 `PATCH`，提交严格字段集，携带 `If-Match` 和 `Idempotency-Key`。编辑前读取当前版本；409 保留草稿，提供关闭并刷新操作，不自动重试覆盖。
- 事故卡和地点库接口没有搜索参数；使用现有 `page/page_size` 遍历读取后在前端全库搜索、分页。新增、编辑、删除分别沿用 POST、PUT、DELETE。地点库显示启用总数和至少 7 个地点提示。
- 星盘沿用 `app.py` 安装的管理路由与 `star-disk.js`：设置 PUT 使用 `settings_version`，内容 POST 预览使用 `base_version + rows`，发布使用服务端 `batch_id`；Excel 使用原始二进制 `application/octet-stream`，不使用 JSON 或 multipart。编辑或更换文件会废弃旧预览，错误预览禁止发布。导出和模板通过带身份头的 Blob 下载。
- 当前牌局及卧底信息只渲染旧版公开字段；不渲染底牌、词语、私密角色等额外响应字段。甩锅结束沿用独立 `/api/game/blame-bomb/end`，显示结束并退回全部保证金的二次确认。其他支持的强制结束操作沿用版本化 `/api/gameplay/{group_chat_id}/{game_type}/{game_id}/force-end`。
- 未更改后端、旧版 HTML/JS 或既有测试。工作区原有 Phase 1 未提交改动予以保留。

## 12 款覆盖核对

| 路由键 | 覆盖能力 |
| --- | --- |
| `texas-holdem` | 开关、人数/带入上下限、每日发起、报名/行动超时、小盲/大盲/抽水；公共牌、底池、跟注、庄位、行动位、玩家公开筹码与强制结束 |
| `liar-dice` | 开关、最少人数、回合时限；按群搜索当前对局、叫骰、行动位、参与者、截止时间、强制结束 |
| `undercover` | 当前脱敏状态/人数/候场/投票轮次/截止时间；规则 Tab、开关、报名与投票时限、白板阈值、4–8 人角色配比抽屉 |
| `blame-bomb` | 当前状态、事故、持锅者、参与者、温度、确认结束退款；事故卡全库搜索/分页/新增/编辑/启停/确认删除；各人数时限规则抽屉 |
| `never-have-i-ever` | 开关和三项超时；历史分页、玩家心数/状态、逐轮发言、超时与回应明细 |
| `star-disk` | 设置与当前对局、公告变量在光标处插入和示例；四象/28 星宿/灯色分类与条目抽屉、差异预览发布；Excel 导出/模板/上传/错误与差异展示/发布到新局 |
| `truth-trade` | 开关、提问/回答时限、最少人数；按群当前状态、行动位、回答进度、参与者、截止时间、强制结束 |
| `king-game` | 规则摘要、开关及国王公开时限抽屉 |
| `hide-and-seek` | 地点全库搜索/分页/新增/编辑/启停/确认删除、至少 7 个启用地点提示；开关、扣除/奖励、每日次数、选择超时规则抽屉 |
| `number-bomb` | 规则摘要、开关、报名超时和提醒间隔抽屉 |
| `red-packet` | 规则摘要、过期时间与空包概率抽屉 |
| `memory-assessment` | 单人、双人规则 Tab 及完整字段抽屉；共享字符集和可增减的等级奖励；当前公会赛、队伍/成员/比分/主持人与确认强制结束；历史分页、冠军/结束原因、逐场/逐小局对阵明细 |

## 新增及修改文件

- `admin-web/src/api/games.ts`：全部小游戏 Typed API；`api/client.ts` 扩展二进制上传和 Blob 下载，保留现有鉴权及错误处理。
- `admin-web/src/views/GamesHubView.vue`、`GameDetailView.vue`、`layouts/GameDetailLayout.vue`。
- `admin-web/src/components/games/`：`GameRulesPanel.vue`、`RuleFields.vue`、`ruleSchema.ts`、`GameSessions.vue`、`GameLibrary.vue`、`GameHistory.vue`、`GamePager.vue`、`StarDiskPanel.vue`、`tabAttributes.ts`。
- `admin-web/src/composables/gamePolling.ts`、`styles/games.css`、`main.ts`。
- `admin-web/src/router/catalog.ts`、`router/index.ts`、`components/CommandPalette.vue`、`components/SidebarNav.vue`、`layouts/AdminLayout.vue`。
- `admin-web/scripts/phase2_smoke.py`：严格模拟接口的真实浏览器验证；普通配置字段集额外对照 `app.py` AST。
- `src/dzmm_bot/admin/static/app/`：最终构建产物。

## 验证

- `pnpm typecheck`、`pnpm build` 通过，产物输出到指定 `static/app/`。
- 指定 pytest：**42 passed，1 skipped**。跳过项为 Windows 缺少创建符号链接权限的已有防穿越测试。
- 旧版 `tests/admin/test_app.py`：**193 passed**。
- 原 Phase 1 浏览器脚本：**8 组检查、25 张截图、26 次写入，脚本/非预期控制台错误均为 0**。
- Phase 2 真实 Chromium + 严格模拟接口：**42 组检查、68 张截图、62 次写入**。覆盖 1440 / 390、12 款读取与保存、Tab、全部卡片及命令路由、实时刷新、全库搜索与分页、增删改启停、退款取消与确认、公会赛、星盘内容/公告/Excel 预览发布、409/503、浅深主题。页面和抽屉横向溢出均为 0，脚本与非预期控制台错误均为 0；主动模拟的 409/503 资源错误不计入非预期控制台错误。
- 截图与机器可读结果：`output/phase2-browser/`、`output/phase2-browser/metrics.json`。重点截图包括 `hub-{1440,390}.png`、各游戏 `*-drawer-{1440,390}.png`、`star-excel-preview-{1440,390}.png`、`memory-guild-detail-{1440,390}.png`。浏览器模拟验收不替代生产服务及视觉验收。

复现时在 PowerShell 中将 `TEMP`、`TMP` 设为工作区内可写目录（本机系统临时目录不可写），再执行：

```powershell
pnpm --dir admin-web typecheck
pnpm --dir admin-web build
python admin-web/scripts/phase2_smoke.py
python -m pytest tests/admin/test_v2_spa.py tests/admin/test_package_data.py tests/admin/test_star_disk_management.py -q
```
