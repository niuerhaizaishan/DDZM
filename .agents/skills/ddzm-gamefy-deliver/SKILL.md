---
name: ddzm-gamefy-deliver
description: >-
  Develop or update a DZMM Gamefy mini-game with Codex,
  run game-specific checks and browser acceptance, then publish the accepted
  candidate to its explicitly selected formal game card with readback verification.
  Does not submit listing review or deploy a production backend.
---

# DZMM 小游戏协作交付

默认终点为正式游戏卡代码发布并回读核验，不提交上架审核。这是用户对小游戏流程的明确选择；任务已经锁定具体卡时，不逐步重复询问发布许可。请求仅限分析、原型或测试时按该请求收窄终点。

## 任务准备与分工

读取根目录 `AGENTS.md`、`rule.md`、游戏目录的 `AGENTS.md` 和该游戏的 Gamefy 技能。新游戏先读该技能的 `game-design.md`，确定核心循环、横竖屏、单人或多人、存档和结算规则。使用 SDK 或 ctx 接口前，通过 `gamefy docs` 获取当前文档并查真实签名。

项目配置见 `workflow/gamefy-projects.json`；运行规则、验收格式和命令见 [小游戏交付说明](../../../docs/gamefy-codex-workflow.md)。先运行 `gamefy_delivery.py plan --game <slug>`，明确本地工程、正式卡 ID、站点、授权 profile、后台类型和交付方式。缺少卡 ID 或站点时从绑定和当前账号状态核对，不能猜测或发布到另一张卡。

复用 `/ddzm-deliver` 的任务目录、独立 worktree 和中断恢复方式，在当前 Codex 会话中连续推进。Codex 统一负责玩法梳理、UI、视觉、浏览器验收、规则引擎、平台适配、`functions/`、`rt/`、自建后端、测试和打包。同一目录只有一个写入者。按任务范围创建分支和允许路径，不整体提交原工作区。

## 构建与验证

使用 `scripts/workflow/gamefy_delivery.py`，通过参数指定任务 worktree 的 `--repo-root`，通过 `--output-dir` 指定仓库外任务证据目录。按 `plan → build → verify` 运行；构建可能修改生成文件，必须在任务 worktree 中执行。注册表的前端检查不是后端、迁移和浏览器验收的替代品。

新增或缺少注册的工程先补真实命令；不要猜测 `npm test`。服务端函数和平台 RT 与自建 API 分开处理。自建后端只部署授权的测试环境；原正式后端需保持接口兼容。需要生产后端新能力时先向其维护者交付 PR 并等待版本就绪，再发布依赖它的正式卡。

Codex 用可用的浏览器工具检查首屏、完整核心循环、符合设计的刷新/恢复行为、错误提示与重试、手机尺寸和控制台错误，亲自查看证据截图。保持平台沙箱约束，存档使用官方 KV；读失败不能当空档覆盖，关键存档等待确认。涉及付费、分数和所有权的判定在可信服务端。

多人游戏还需在工作台预览验证真实平台房间、加入退出、刷新重连、结算和私有信息投影。本地 `gamefy dev` 的联机能力不足时记录边界，不把两个相同身份窗口当成双账号验收。发布前完成 `rt check`；发布后检查正式入口新建房间，不能拿仍运行旧逻辑的旧房间验收。

运行 `platform-check` 获取官方启动/刷新检查、RT 检查（存在 rt/server.js 时）和发布预检。该命令会访问平台和开发数据，先核对 profile 和测试身份。浏览器验收通过后，按说明写入 `gamefy-acceptance.json`；不要用空截图或未执行的场景填通过。

## 正式卡发布

用户明确指定或从工程绑定核对的卡 ID 写入任务书，调用时显式传 `--expected-card-id`。站点须在 `dzmm.json` 中明确，缺失时核对后补上，再重新验证。CLI 密钥留在本机授权存储，不写任务、仓库或发布包。

提交候选游戏代码、构建产物和发布基线后，执行 `publish`：要求本地检查、同一 profile 的平台检查、浏览器验收均匹配当前发布指纹。脚本执行 `gamefy deploy --dry-run`，然后 `gamefy deploy --yes --verify --label <版本>`，最后读取 `gamefy status --json`。不调用 `profile` 修改玩家资料，不调用 `listing submit`、`withdraw` 或重置玩家数据。

遇到 revision_conflict 时，保留本地版本，在另一个空目录拉取线上快照比较，不使用 `--force` 绕过冲突。发布超时或失败后先看 `publish.json`、线上状态和回读结果；脚本记录已尝试发布后阻止盲重试。核对后归档本轮发布记录、说明处置，再发起新一轮，不直接删除失败证据。

CLI 发布会更新 `.dzmm/lock.json`，单独保存这项基线变化，核对运行源码指纹不变。按任务原定范围 push 和创建/更新 PR；项目属于上游仓库时沿用 fork/上游约定，独立游戏没有上游交付要求时交付源码提交和发布回执即可。不要为了 PR 部署不相关的整套 DDZM 服务。

## 完成与续接

发布成功后用浏览器检查正式入口，保存平台 revision、正式卡地址、运行指纹、CLI 回读结果和新存档/旧档兼容结果。既有玩家档案不能作为测试重置对象。正式入口验收失败时明确报告，不把 CLI 上传成功当作业务验收通过。

报告分别列出：本地检查、平台预览、正式卡发布、发布后验收、自建后端/PR（适用时）和上架审核状态。任务不提交上架，但已上架的卡发布新代码可能立即影响玩家，不能将它描述为“只更新草稿”。

中断后按任务 ID 读取现场和日志再恢复；开发中的 Codex 会话按 `/ddzm-resume` 处理。游戏卡发布只根据本小游戏发布回执续接，不能照搬机器人任务的“测试服已部署所以可以发布”判断。
