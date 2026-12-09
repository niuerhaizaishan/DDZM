---
name: ddzm-deliver
description: Codex 端到端交付
---

# Codex 端到端交付

读取 AGENTS.md、rule.md、受影响模块文档和 docs/codex-development-workflow.md。Codex 负责需求、前后端实现、测试、审查、浏览器验收和任务授权范围内的交付。

1. 检查已有任务与 worktree。同一任务复用，独立任务运行 scripts/workflow/new-task.ps1，默认从 development_base 创建。
2. 在任务目录记录需求、验收条件和工作位置，frontend_owner 使用 codex。
3. 直接使用当前 Codex 会话实现与修复。按改动风险安排多视角独立审查，审查者读取关联调用逻辑。
4. 运行 scripts/workflow/verify.py，保留真实退出码、JUnit 和仓库外日志。数据库任务使用隔离 PostgreSQL。
5. UI 或业务入口有变化时实际浏览器验收。部署仅在任务需要且已授权时执行，读取部署文档并使用部署锁。
6. 提交候选代码后复验同一干净源码树，再整合开发基线。需要上游交付时执行完整验证并创建 draft PR，跟进真实 CI 状态。

修复持续推进，遇到需求歧义、环境目标不明或不可逆数据操作时明确询问。小游戏任务读取 ddzm-gamefy-deliver。完成报告使用项目统一格式。
