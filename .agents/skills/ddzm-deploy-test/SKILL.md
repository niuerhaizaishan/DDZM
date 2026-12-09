---
name: ddzm-deploy-test
description: Codex 测试环境部署与验收
---

# Codex 测试环境部署与验收

先读取 docs/workstation-deployment.md、deploy/scripts/deploy.sh 和 docs/codex-development-workflow.md。仅对明确授权的测试环境执行。

使用 scripts/workflow/build-release.ps1 打包具体候选提交。暂存必须显式指定任务路径，候选工作区应保持干净。

运行 deploy-test.ps1。保留远程部署锁、数据库与应用备份、停写后迁移、健康检查和部署日志。失败时检查真实状态，按已有备份及迁移兼容性恢复，禁止盲目降级数据库。

Codex 用可用浏览器完成任务要求的视觉与业务验收，使用 accept-test.ps1 记录已部署且匹配候选源码树的验收证据。后台无变化的流程工具任务以本地行为验证为验收范围。
