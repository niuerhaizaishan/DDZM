# DDZM 项目开发规则（Codex）

本项目由 Codex 统一负责开发与交付。现有文档、脚本和技能中的代理角色分工以本文件为准。

## 1. 必读业务与模块约定
- 开始任何任务前，必须先读取根目录 [rule.md](rule.md) 及受影响子目录下的文档与局部 `AGENTS.md`（不依赖客户端自动发现）。
- 涉及部署与数据库迁移时，必须核对 [docs/workstation-deployment.md](docs/workstation-deployment.md) 与 [deploy/scripts/deploy.sh](deploy/scripts/deploy.sh)。

## 2. 职责与权限边界
- **Codex 统一负责**需求拆解、必要的任务书编写、前后端实现、行为测试、失败定位、多视角审查、浏览器视觉与业务验收、审查修复，以及用户授权范围内的测试环境部署、push 到 `fork`、向上游创建或更新 PR。
- **前后端开发**均由 Codex 承担，涵盖视觉/UI/布局/样式、后端、API、数据库迁移、多人 `rt/` 协议、已有页面逻辑 Bugfix 与打包脚本。
- 使用任务书 `brief.md` 时，`frontend_owner` 标注为 `codex`。用户可以调整具体任务安排。
- Codex 根据任务需要直接使用可用的实现、审查、测试和浏览器工具，遵循当前会话的权限与沙箱设置。
- **单一写入者**同一 worktree 同一时间只允许一个写入者。

## 3. 代码、测试与安全约束
- 禁止把凭据、服务器私网地址、真实用户数据、`.env`、浏览器登录态或运行日志提交到 Git 或小游戏公开包。
- 涉及余额、结算、奖励、权限或数据库迁移的改动，必须补充真实行为验证，不能仅检查源码字符串。
- 涉及 PostgreSQL 用例时，必须提供隔离的 `MISTREALM_TEST_DATABASE_URL`，不能把跳过（skipped）当作通过。
- 遵守输出精简纪律，禁止将大日志、整份大文件或宽泛 grep 原样输出到 stdout。
- Codex 负责视觉与业务验收，按需要查看截图并记录验收结果，输出中仅保留必要证据。

## 4. Git 与交付约定
- 个人 fork 远程为 `fork`（`niuerhaizaishan/DDZM`），上游远程为 `origin`（`Czl0411/DDZM`）。
- 所有任务必须在独立 worktree 的 `codex/<task-id>-<slug>` 分支进行，绝不自动清理、stash 或整体提交原工作区的未提交文件。
- Codex 在用户授权的交付范围内执行测试环境部署、fork 推送和上游 PR 创建或更新。
- 生产环境凭据不进入本工作流，上游维护者负责 PR 合并与生产环境发布。

## 5. DZMM 小游戏交付
- 小游戏开发和发布先读取目标小游戏的局部 `AGENTS.md` 和平台文档。项目交付技能 `.agents/skills/ddzm-gamefy-deliver/SKILL.md` 与 `docs/gamefy-codex-workflow.md` 可用时一并读取，任务隔离、实现、审查、验收与发布由 Codex 统一执行。
- 用户已确定小游戏默认交付至正式游戏卡代码发布并回读核验，不提交上架审核。具体任务需锁定卡 ID、站点与授权 profile，纯分析或原型请求按实际范围执行。
- 游戏卡发布与自建后端生产部署分别处理，后端仍由上游维护者部署，未就绪的新生产 API 不能直接让正式卡依赖。
