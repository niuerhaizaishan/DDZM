# DZMM Admin V2 · Phase 2

采用 [Soybean Admin](https://github.com/soybeanjs/soybean-admin) 的 Vue 3、Naive UI、Pinia、UnoCSS 技术组合与管理工作台结构，按 DZMM 现有接口独立搭建。本阶段负责工程骨架与交互；视觉规范和最终审图由 Antigravity 主导。

## 本地运行

Node.js 22.12+，pnpm 11.22.0。仓库根目录启动既有 FastAPI 服务（默认 8000 端口），再执行：

```sh
cd admin-web
pnpm install
pnpm dev
```

打开 `http://127.0.0.1:5173/v2/`。可在未提交的 `.env.local` 中设置 `ADMIN_API_TARGET=http://127.0.0.1:8000`。代理同时覆盖 API、登录控制台 WebSocket 和旧版根页面/静态资源。

```sh
pnpm typecheck
pnpm build
```

构建会清空并写入 `../src/dzmm_bot/admin/static/app/`，不会清理同级旧版资源。生产由原 FastAPI 服务直接提供 `/v2/`，不需要额外前端服务。pnpm 工作区仅允许 `esbuild` 安装脚本。

## 接入约定

- `src/api/client.ts`：泛型请求、FastAPI 错误信息、401 登出、409 全局提示。请求仅发送一种现有会话头。账号登录和 Token 验证的错误保留在登录卡片内。
- `src/stores/auth.ts`：通过现有 `/api/auth/login`、`/api/auth/me`、`/api/auth/logout` 登录、恢复和退出；复用旧版 `sessionStorage` 的三项键。不会把 Token 存入 `localStorage`。
- `src/router/catalog.ts`：24 个模块与 12 款小游戏目录，超管入口按已验证身份筛选。路由使用 `/v2/` history base。
- `src/stores/tabs.ts`：固定运行概览、页面缓存、关闭与刷新；标签状态按当前登录生命周期维护。
- `src/stores/theme.ts`：外观、4 个主色预设、多标签栏开关，存入 `localStorage` 的 `dzmm-admin-theme`。
- `src/api/overview.ts`：运行状态与 5 类待办真实接口。分页结果用 `total`，公演全量结果用 `items.length`；失败或无效结构显示未知，部分结果不作为完整总数。
- `src/utils/legacy.ts`：同源旧版菜单桥接，不改动旧版文件；浏览器需允许用户点击打开新窗口。

Phase 1 已接入运行概览、运营报表、员工管理、职位与部门、群聊管理。Phase 2 完成小游戏中心和全部 12 款游戏详情，卡片、TagsView 与 Ctrl+K 直接进入 `/v2/games/:gameKey`；其他未迁移模块继续使用旧版管理入口。小游戏分类是导航分类，进行中状态来自 `/api/gameplay/current`。

- `src/api/workbench.ts`：按现有接口定义业务类型、分页读取与带 `If-Match` / `Idempotency-Key` 的配置写入。员工与组织接口不支持搜索参数，因此分页读取后在前端搜索、分页。
- `PageHeader`、`SectionCard`、`ListPager` 与 `composables/workbench.ts`：后续页面可复用的页头、区块、分页、操作反馈及响应式逻辑。
- `ReportChart`：仅注册 ECharts 折线、柱状图、SVG 渲染与所需交互组件；报表按路由加载，支持主题切换、resize 和组件释放。
- 概览每 10 秒刷新，租约每秒更新倒计时；卸载或退出缓存页时清理定时器。登录 iframe 仅在本人租约且状态为 `auth_in_progress` 时，经 `/api/session` 授权后打开。
- 员工抽屉承接旧版的流水、群聊记录、档案、图片上传与状态轮询、荣誉刷新、AI 印象新增/编辑/固定/删除/清空、超级管理员董事会操作。

**接口边界：** `app.py` 和旧版员工行均无人工调整余额的管理接口。抽屉展示现有余额和分页流水，并明确提示该能力尚缺接口；不调用使用独立集成鉴权的 `/api/integration/coins/*`，不新增或修改后端行为。部门津贴选项沿用旧版表单的 7 种类型；新增部门请求只发送后端实际接收的名称、说明与津贴类型。

## 验证

在仓库根目录运行：

```sh
python -m pytest tests/admin/test_v2_spa.py tests/admin/test_package_data.py -q
python admin-web/scripts/smoke.py
python admin-web/scripts/phase1_smoke.py
python admin-web/scripts/phase2_smoke.py
```

新增路由覆盖入口、history 回退、静态 MIME、缺失资源、构建缺失与路径穿越防护。原有 `/`、`/static/*`、`/api/*`、`/login-console/*` 未调整。

浏览器脚本使用明确模拟的接口响应验证登录、权限、缓存、搜索、旧版桥接、401/409 与主题交互，默认使用已安装的 Windows Chrome（可用 `PHASE0_CHROME` 指定其他 Chromium 路径）。截图与客观宽度数据写入 `output/phase0-browser/`，由 Antigravity 审图；该脚本不代表生产接口可用性验收。

Phase 1 使用已构建的 SPA、真实 Chromium 与严格模拟接口校验读写方法、字段及版本头。结果、请求摘要和截图保存在 `output/phase1-browser/`，可通过 `PHASE1_CHROME` 指定浏览器。覆盖 1440 / 390、浅深主题、抽屉、分页、登录归属、图片处理、409、503、空态与定时器释放；截图由 Antigravity 审查，不由脚本判断视觉质量。

若 Windows 构建出现系统临时目录清理权限错误，可在当前 PowerShell 进程中将 `TEMP`、`TMP` 指向工作区内可写临时目录，再运行相同构建命令。

Phase 2 的逐游戏覆盖、接口版本约定与文件清单见 [交付记录](../docs/phase2-delivery.md)。浏览器截图和 DOM/请求检查结果写入 `output/phase2-browser/`，由 Antigravity 审图。
