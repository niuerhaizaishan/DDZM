# Phase 1 交付记录

分支：`codex/20261129-admin-soybean`。本次仅修改 V2 前端、浏览器验证脚本、说明及生成的 V2 静态产物；保留工作区原有 Phase 0 改动，没有修改后端接口或旧版页面，没有 push 或部署。

## 已实现与接口边界

- 运行概览：公开多人游戏进度、带确认和版本校验的强制结束、1–2–3 人工登录、租约归属与每秒倒计时、Cookie 授权的隔离桌面、浏览器重启确认、监听控制、10 秒轮询及卸载/停用清理、待办 V2 跳转和组织记录 Tab 定位。
- 运营报表：公司/群聊及 7/30 天筛选；指标、活跃/拉新/游戏/摸鱼币/消息通道五类 ECharts 图表；排行、津贴、健康状态和逐日表格；浅深主题、resize、错误重试及组件释放。只注册所需图表、组件和 SVG renderer，按路由加载并拆分图表包。
- 员工管理：桌面表格、手机卡片、跨接口分页搜索、本地分页、昵称同步；大抽屉内查看基础信息、分页流水、按群筛选分页消息、档案编辑、形象图上传/轮询/清除、荣誉及历史刷新、AI 记忆新增/编辑/固定/解除固定/删除/清空、超级管理员董事会操作。单独刷新荣誉会保留尚未保存的档案文本。
- 职位与部门：四个 Tab、搜索分页、完整职位权益编辑、核心董事会停用保护、部门增删改、7 种津贴及无津贴、默认部门保护、两种申请记录。
- 群聊管理：六项状态、连接状态和时间、本群管理员及玩法数量；新增/编辑/删除、添加 Bot、员工搜索多选管理员、只读群 ID、六项开关与十二款玩法。

**未实现的接口能力：人工调整员工余额。** `app.py` 没有该管理写入接口，`admin.js` 员工行也没有该功能。现有 `/api/integration/coins/*` 使用独立集成鉴权。按禁止修改后端、禁止猜接口的边界，抽屉接入真实余额及流水并显示缺少管理接口的说明，没有伪造可用按钮。

字段、路径和方法沿用现有接口；员工和组织接口没有搜索参数，通过已有分页接口读取后搜索，没有添加未定义参数。个人荣誉展示沿用旧版调用的荣誉辅助脚本，部门津贴沿用旧版表单已有选项。

## 新增文件

- `admin-web/src/views/ReportsView.vue`
- `admin-web/src/views/EmployeesView.vue`
- `admin-web/src/views/OrganizationView.vue`
- `admin-web/src/views/GroupChatsView.vue`
- `admin-web/src/components/EmployeeDrawer.vue`
- `admin-web/src/components/ReportChart.vue`
- `admin-web/src/components/PageHeader.vue`
- `admin-web/src/components/SectionCard.vue`
- `admin-web/src/components/ListPager.vue`
- `admin-web/src/api/workbench.ts`
- `admin-web/src/composables/workbench.ts`
- `admin-web/src/styles/workbench.css`
- `admin-web/scripts/phase1_smoke.py`
- `docs/phase1-delivery.md`

## 修改文件

- `admin-web/src/views/OverviewView.vue`：补全业务与生命周期。
- `admin-web/src/views/GamesHubView.vue`：输入框无障碍名称传给实际输入元素。
- `admin-web/src/api/client.ts`：支持 FormData，保留认证、401 和 409 行为。
- `admin-web/src/api/overview.ts`：组织待办定位到对应 Tab。
- `admin-web/src/router/index.ts`：注册四个新页面的路由懒加载。
- `admin-web/src/layouts/AdminLayout.vue`：页脚阶段标识。
- `admin-web/src/main.ts`：加载共享业务样式。
- `admin-web/vite.config.ts`：拆分图表核心与 renderer。
- `admin-web/package.json`、`admin-web/pnpm-lock.yaml`：ECharts 6.1.0。
- `admin-web/scripts/smoke.py`：原工作台回归提供新业务页面所需模拟响应。
- `admin-web/README.md`：实现、接口边界与验证说明。
- `src/dzmm_bot/admin/static/app/`：34 个生成文件。

## 验证结果

- `pnpm typecheck`：通过。
- `pnpm build`：通过，无超过 500 kB 的分块警告。产物写入 `src/dzmm_bot/admin/static/app/`。
- 产物：1,484,127 bytes；逐文件 Python gzip 汇总 488,042 bytes；入口 JS 371,980 bytes；最大 JS 分块 398,613 bytes。
- `pytest tests/admin/test_v2_spa.py tests/admin/test_package_data.py`：26 passed，1 skipped。跳过项为 Windows 当前缺少创建符号链接权限。
- 额外旧版回归 `pytest tests/admin/test_app.py tests/admin/test_auth_desktop.py`：210 passed，3 skipped。
- 原 Phase 0 浏览器回归：9 组检查通过，0 脚本异常。
- Phase 1 真实 Chrome + 严格模拟接口：8 组检查通过，26 次写入，0 未定义接口调用，0 脚本异常，0 控制台异常。
- 五页在 1440/390、浅色/深色检查：页面与抽屉横向溢出均为 0；手机员工使用卡片，桌面使用 NDataTable。检查包括角色/租约限制、确认流程、配置版本冲突、图片 multipart 上传与处理、分页筛选、报表 503 重试及空态。

浏览器结果：`output/phase1-browser/metrics.json`。共 25 张截图，总计 3,032,335 bytes，文件模式为 `<page>-<light|dark>-<1440|390>.png`，另有登录桌面、员工记忆和三个移动端抽屉截图。截图仅保存，没有读入 Codex 会话；视觉验收由 Antigravity 完成。这些检查使用模拟接口，不代表生产服务连通性验收。

Windows 系统临时目录发生权限错误时，本次将当前进程 `TEMP`/`TMP` 指向 `output/phase1-temp/` 后运行相同构建和测试命令，没有更改系统配置或申请权限。
