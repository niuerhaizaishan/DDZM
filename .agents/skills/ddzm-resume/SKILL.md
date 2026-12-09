---
name: ddzm-resume
description: Codex 任务续接
---

# Codex 任务续接

运行 python -X utf8 scripts/workflow/workflow_status.py resume --task-id <任务ID>。读取同一任务目录的 task.json、state.json、brief.md（存在时）及验证、部署或发布回执。

确认实际分支、未提交改动和正在执行的进程，再从未完成阶段继续。同一任务复用 worktree。推送或发布结果不明时，先核对远程提交、已有 PR 或游戏卡 revision，保留原回执，再决定重试。
