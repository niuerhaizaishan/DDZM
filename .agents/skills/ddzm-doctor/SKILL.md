---
name: ddzm-doctor
description: Codex 环境诊断
---

# Codex 环境诊断

运行 python -X utf8 scripts/workflow/workflow_status.py doctor。检查工具、pytest、GitHub 授权、远程仓库、开发基线和 Git 代理。该诊断独立于业务测试结果。

真实本机配置位于仓库外 project.local.json。按 workflow/project.example.json 配置 development_base、worktrees_root 和测试环境，凭据保存在私有配置中。报告失败或警告，修复授权范围内的环境问题。
