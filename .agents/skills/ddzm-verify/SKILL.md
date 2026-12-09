---
name: ddzm-verify
description: Codex 验证与审查
---

# Codex 验证与审查

读取 docs/codex-development-workflow.md 和 workflow/test-matrix.json。

运行 python -X utf8 scripts/workflow/verify.py --task-id <任务ID> --modules <模块>。最终上游 PR 验证使用 --full。缺少隔离 PostgreSQL 时先运行 isolated-postgres.ps1，任务验证自动加载私有连接配置。使用 --allow-skip-postgres 进行局部诊断时，结果仍明确标为不完整。

对复杂或高风险改动，安排并行独立审查，分别检查行为正确性、数据与权限安全、兼容性与维护成本。Codex 汇总发现并修复，随后复跑受影响检查。只有真实执行过的测试和浏览器场景才能记为通过。
