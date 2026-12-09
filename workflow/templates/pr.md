## 修改内容
- **触发条件**：{{TRIGGER}}
- **原行为**：{{BEFORE}}
- **现在行为**：{{AFTER}}
- **范围说明**：{{SCOPE}}

## 验证结果
- **提交 SHA**：`{{HEAD_SHA}}`（源码 Tree SHA：`{{TREE_SHA}}`）
- **本地自动化测试**：
{{VERIFY_SUMMARY}}
- **多视角独立审查**：
{{REVIEW_SUMMARY}}
- **测试环境部署与业务验收**：
{{ACCEPTANCE_SUMMARY}}

## 部署说明
- **数据库迁移**：{{MIGRATION_NOTES}}
- **配置 / 依赖 / 静态资源变化**：{{CONFIG_DEP_NOTES}}
- **服务重启顺序**：`dzmm-core.service`（就绪检查 `/healthz`）→ `dzmm-admin-web.service` / `dzmm-browser-worker.service` / `dzmm-ai-worker.service`

## 兼容与回滚
- **旧代码与新数据库兼容性**：{{COMPAT_NOTES}}
- **回滚路径**：{{ROLLBACK_NOTES}}
- **剩余非阻塞限制**：{{NON_BLOCKING_NOTES}}
