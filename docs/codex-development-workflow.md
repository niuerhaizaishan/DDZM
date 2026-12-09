# Codex 开发流程

Codex 负责需求澄清、前后端实现、测试、审查、实际验收和任务授权范围内的交付。根目录 AGENTS.md 是职责与安全边界的入口。

## 开发基线与任务

上游 origin/main 表示已合并版本。development_base 表示当前开发主线，默认是 codex/20261209-bot-features-next。fork 保存个人分支。基线名称由 workflow/project.example.json 声明，本机 project.local.json 可覆盖。

独立交付的功能、Bug 和紧急修复各自使用任务分支与 worktree。同一任务的补充需求、测试、审查返修和验收持续复用。查询与讨论使用当前环境。创建前检查现有任务，同一 worktree 同时只有一个写入者。基线工作区用于整合验收通过的任务和回归。

工作区默认在 %USERPROFILE%/.codex/worktrees/<任务ID>/DDZM。创建后由 Codex 将路径关联当前聊天。脚本创建任务后保留 task.json 中的实际路径，变更默认目录不会改变旧任务位置。

```powershell
& ./scripts/workflow/new-task.ps1 -Slug stock-fix -Title '修复股市问题' -Modules core -DryRun
& ./scripts/workflow/new-task.ps1 -Slug stock-fix -Title '修复股市问题' -Modules core
```

同一 TaskId 和标题再次执行会返回已有任务，避免重复创建。需要新任务时使用独立 TaskId。DryRun 用于检查计划。

## 任务记录与续接

本机配置和证据保存在仓库外，默认 D:/Deepseek/DDZM-automation。真实环境地址、数据库连接、日志和截图保留在该目录。

每个任务只有一个 runs/<任务ID> 目录。

| 文件 | 用途 |
| --- | --- |
| task.json | 需求标题、基线、分支、worktree、验收条件和修改范围 |
| state.json | 当前阶段、提交、验证和交付回执的位置 |
| brief.md | 复杂任务的需求说明，小任务可在聊天中描述需求 |
| checks/ | 原始日志、JUnit 和验证摘要 |
| release.json、acceptance.json | 适用时记录候选包、测试部署和验收 |

恢复前读取现场，检查正在运行的进程和未提交内容，再继续未完成阶段。

```powershell
python -X utf8 scripts/workflow/workflow_status.py resume --task-id <任务ID>
```

## 验证与审查

环境诊断检查工具、授权、远程、基线与本地代理连通性。

```powershell
python -X utf8 scripts/workflow/workflow_status.py doctor
```

测试统一通过以下入口运行。模块及真实命令登记在 workflow/test-matrix.json。新增模块时核对目录和可执行命令。

```powershell
python -X utf8 scripts/workflow/verify.py --task-id <任务ID> --modules workflow deploy
python -X utf8 scripts/workflow/verify.py --task-id <任务ID> --full
```

日常开发运行受影响模块与关联回归，向上游交付 PR 前执行完整验证。每次结果记录候选提交、源码树、工作区指纹、通过数、失败数、错误数和跳过数。验证期间源码变化会使本次结果失效。日志与 JUnit 保存到任务目录，终端只输出摘要。

passed 表示执行的检查完整通过。partial 表示存在跳过或主动省略的 PostgreSQL 检查。blocked 表示缺少环境、模块或依赖。failed 表示检查失败或验证期间源码发生变化。依据报告逐项处理缺口，不能将跳过项计入通过数。

余额、结算、奖励、权限和迁移需要真实行为验证。UI 需要实际浏览器检查相关操作、布局和错误路径。复杂或高风险改动由 Codex 安排独立审查，检查行为、数据与权限、兼容性和维护成本。

最终验证应针对已经提交的干净源码树。候选打包只能暂存明确的任务路径。PR 工具要求已经执行完整验证，结果匹配当前干净源码树，新建 PR 默认使用 draft。完整执行中存在跳过项时保留 partial 状态，并将实际通过、失败和跳过数量写入 draft PR。失败或阻塞项需先处理。

## 隔离 PostgreSQL

已有隔离数据库时，通过进程环境设置 MISTREALM_TEST_DATABASE_URL。也可在明确配置的测试 SSH 环境创建任务专用数据库与角色，使用仅监听本地回环地址的 SSH 隧道。

```powershell
& ./scripts/workflow/isolated-postgres.ps1 -TaskId <任务ID>
python -X utf8 scripts/workflow/verify.py --task-id <任务ID> --modules postgres
& ./scripts/workflow/isolated-postgres.ps1 -TaskId <任务ID> -Stop
```

连接凭据写入任务目录内 postgres.local.json，验证入口自动读取。结束后删除专用数据库、角色、隧道和连接配置，保留验证结果。重复启动会提示复用或先停止现有实例。每项破坏性 PostgreSQL 迁移测试使用独立 schema，并在结束时回收，避免测试间污染。

--allow-skip-postgres 可用于局部诊断，结果仍会标为 partial。真实数据库验收需要补齐实际执行结果。

## 测试部署与发布

任务需要且已授权测试部署时，读取 docs/workstation-deployment.md 和 deploy/scripts/deploy.sh，依次使用以下入口。

```powershell
& ./scripts/workflow/build-release.ps1 -TaskId <任务ID> -StagePaths @('src/目标模块', 'tests/目标模块')
& ./scripts/workflow/deploy-test.ps1 -TaskId <任务ID> -DryRun
& ./scripts/workflow/deploy-test.ps1 -TaskId <任务ID>
```

部署工具使用远程锁、校验候选归档、备份数据库与应用，停写后迁移，启动后检查 healthz。测试验收绑定已部署的干净候选源码树，并记录 Codex 实际执行的检查及证据。生产发布与 PR 合并由上游维护者执行。

本地工具和文档任务以 CLI 行为测试为验收范围。小游戏按 docs/gamefy-codex-workflow.md 发布到已锁定的正式卡，保存发布指纹与回读回执。任务范围决定适用的交付步骤。

## 整合与收尾

任务提交和验证完成后，在干净基线工作区检查依赖并整合。基线保持与预期源码树一致，保存任务提交和整合提交。执行授权范围内的 fork 备份或 PR 交付。上游交付检查已有 PR，避免重复提交仍在评审的前置功能。

结束报告包含改动、提交、测试通过/失败/跳过、实际验收、交付位置和待办。实现、验证、部署和远程交付分别说明。

归档前先运行盘点。

```powershell
python -X utf8 scripts/workflow/workflow_status.py inventory --output <仓库外目录>/inventory.json
```

盘点列出任务归属、未提交数量、相对开发基线的独有提交，以及包含 HEAD 的本地远程跟踪引用。远程跟踪引用可能过期，处理归档前仍需核对远程状态。archive-candidate 表示工作区干净且提交已包含在开发基线中，清理前还要确认忽略文件和本机证据的保存位置。

已有未跟踪内容按有效源码、素材、临时产物和敏感配置逐项确认。原工作区的内容保持可追溯，任务只暂存明确属于自己的文件。可归档工作区经确认后逐项移除，分支和证据按交付需要保留。
