# DZMM 小游戏 Codex 交付工作流

用户选择的默认终点是正式游戏卡代码发布并回读核验，不提交上架审核。测试卡可以按具体任务使用，但不是默认交付终点。本流程与 DDZM 后端的测试部署和上游 PR 共用协作方式，游戏发布有独立的版本和验收记录。

## 使用入口

在 Codex 项目中使用新技能：

```text
/ddzm-gamefy-deliver 钓鱼续作：完善图鉴筛选，验收后发布正式卡，不提交上架
/ddzm-gamefy-deliver 幽街商人：修复断线回桌，保留既有存档，发布正式卡
```

根目录 `.agents/skills/ddzm-gamefy-deliver/SKILL.md` 为入口。未被客户端即时发现时，直接要求 Codex 读取该文件即可。本文的命令、注册表和技能已经创建；平台发布尚未执行，首次真实任务仍需核对本机授权 profile 和具体卡绑定。

## 分工和交付顺序

Codex 统一负责玩法梳理、验收标准、视觉/UI、规则、接口、多人协议、存档和结算、测试、构建与浏览器验收。同一任务持续使用对应的独立 worktree，同一时间只允许一个写入者。

```text
玩法与任务书
→ 确认工程、卡 ID、站点、profile 和后端类型
→ Codex 实现 UI、规则和接口
→ 构建、相关测试和独立审查
→ 本地与平台预览验收
→ 提交候选版本
→ 正式卡发布和逐文件回读
→ 正式入口验收
→ 保存源码、平台 revision 和交付回执
```

源代码仍按项目要求提交：在 DDZM 上游维护范围内的变更走 fork/PR；独立小游戏按它的源码仓库交付。生产后端由其维护者部署，正式卡发布由本小游戏流程推进。两者不同步时先检查协议兼容；正式卡依赖尚未部署的生产 API 时，停在依赖等待状态，不将测试后端地址直接带到正式卡。

“不提交上架”表示不调用上架审核操作，不表示新代码对玩家不可见。已上架的游戏更新代码后可能立即影响玩家。

## 工程登记与命令

[工程注册表](../workflow/gamefy-projects.json) 已登记八个工程的配置：fishing-sequel、ghost-merchant、lottery-shop、chess、doudizhu、drawguess、club、mistrealm。注册表的卡 ID 来自既有本地绑定。登记不代表当前 checkout 已包含该工程源码。开始前核对工程目录与 dzmm.json，缺失的工程应先从已确认来源迁入任务分支，再运行 plan。卡 ID 仍需与当前账号和线上绑定核对。站点缺失的工程须核对并补齐 `dzmm.json` 后再做平台操作。

UNO、绯夜等工程使用独立发布构建器，需要先生成正确的 API 地址、游戏 UUID 和工坊包，再将实际发布目录及检查方式登记接入；本轮没有把未配置的模板冒充可直接发布的工程。

以下命令以 chess 为例，该工程已包含在开发基线中，站点与 profile 仍需核对。`--repo-root` 必须指向该任务的 worktree；输出目录在仓库外。`verified-profile` 应替换为已确认账号和站点的本机 Gamefy 授权 profile，不填写账号密码。

```powershell
$tool = Join-Path (Get-Location) 'scripts/workflow/gamefy_delivery.py'
$wt = Join-Path $env:USERPROFILE '.codex/worktrees/<任务ID>/DDZM'
$run = 'D:\Deepseek\DDZM-automation\runs\<任务ID>\gamefy'

python -X utf8 $tool plan --game chess --repo-root $wt
python -X utf8 $tool build --game chess --repo-root $wt --output-dir $run
python -X utf8 $tool verify --game chess --repo-root $wt --output-dir $run
python -X utf8 $tool platform-check --game chess --repo-root $wt --output-dir $run `
  --expected-card-id 3761638 --site <已核对站点> --profile verified-profile
```

工具的默认仓库来自它自身位置；使用任务 worktree 时显式传参，防止检查原目录。构建与测试输出保存为独立日志和 JSON 摘要。`verify` 只运行注册表列出的本地检查，不能替代后端专项测试和浏览器验收。`platform-check` 使用官方 CLI，包含联网和开发数据行为；未登录时按 CLI 浏览器授权流程处理，不索要或复制开发者密钥。

## 浏览器验收记录

Codex 根据实际验收填写任务输出目录中的 `gamefy-acceptance.json`。从 `verify.json` 复制 `game`、`project_root` 和 `fingerprint`，检查项全部通过才写 `passed: true`；失败、阻塞、未覆盖事项写入任务说明。

```json
{
  "game": "fishing-sequel",
  "project_root": "<本轮实际游戏目录绝对路径>",
  "fingerprint": "<verify.json 中的 fingerprint>",
  "passed": true,
  "verifier": "Codex",
  "checks": {
    "startup": true,
    "main_loop": true,
    "save_reload": true,
    "failure_retry": true,
    "mobile_layout": true
  },
  "evidence_paths": ["<已经存在的截图或验收报告绝对路径>"]
}
```

`save_reload` 按游戏既定设计验证：需要恢复的游戏核对完整状态，有意刷新重开的游戏核对重开和历史记录规则。不得为了统一模板改变玩法。

自建后端的游戏还要附上 `backend` 对象，至少包含 `formal_compatible: true`、`api_base_url` 和已核实的 `version`，并在证据文件说明生产 API 的兼容验收。这里记录地址和版本，不包含令牌、数据库连接串或玩家私密数据。

多人游戏额外记录真实平台身份、建房/入房、隐藏信息、重连和结算的验收范围。两个同账号窗口不能记作双账号通过。涉及云存档、购买或扣款的测试使用专用测试身份和存档，不重置作者或真实玩家的数据。

## 正式卡发布

候选代码提交完成后执行：

```powershell
python -X utf8 $tool publish --game chess --repo-root $wt --output-dir $run `
  --expected-card-id 4014516 --site https://www.dzmm.ai `
  --profile verified-profile --label '图鉴筛选修复'
```

脚本在任何平台写入前检查卡 ID、站点、显式 profile、候选提交、同一发布指纹的本地检查与平台检查，以及已有浏览器证据。平台 CLI 执行顺序为 `deploy --dry-run`、`deploy --yes --verify --label`、`status --json`。没有上架、下架、资料修改和数据重置命令。

发布指纹覆盖 `dzmm.json`、publish、functions、rt 以及注册表指定的构建源目录，记录每个文件的 SHA-256。有构建步骤的工程还必须有匹配当前指纹的构建回执，避免源代码改了而生成文件未更新。`.dzmm/lock.json` 是独立发布基线，CLI 更新它后应作为元数据单独提交，避免将源码与平台版本失去关联。脚本会拒绝发布未提交的游戏文件。

脚本用任务锁防止同一证据目录并发操作，并对站点与卡 ID 使用跨任务发布锁。发布前先写入尝试记录；网络超时或进程异常后，先核对线上状态和回读结果，不能直接重发。revision_conflict 时保留本地版本，在新目录 pull 线上快照比较；不强制覆盖。

`publish.json` 中 `passed: true` 表示 CLI 预检、发布回读及状态读取成功，不能替代正式入口的人工或浏览器验收。发布后再检查首屏、主要操作、旧存档兼容和新建多人房间，按实际结果写最终回执。

## 接入既有协作流程

复用 `new-task.ps1` 创建或查找任务，在当前 Codex 会话直接实现，使用 `workflow_status.py resume` 读取现场续接。任务书明确游戏、卡 ID、profile 引用、UI 归属和发布终点。小游戏专用检查与证据保存在任务的 `gamefy` 子目录，避免混淆机器人测试环境的 `acceptance.json`。

对需要上游 PR 的游戏，先完成对应业务与部署验收，再按原流程生成 PR；小游戏发布后的 lock 元数据单独提交并说明运行源码指纹不变。纯平台函数/RT 游戏不需要为了发布游戏重启 DDZM 的所有后端服务。

正式入口验收失败时，报告线上现状和影响，保留之前发布版本与备份。需要回退时比较正式 revision，选择已验证的兼容代码重新通过官方 CLI 发布，不能依靠直接删除线上文件或清空玩家数据恢复。

## 交付报告

每次交付列出游戏及正式卡地址、源码提交、发布指纹、平台 revision、本地检查、预览验收、CLI 回读、正式入口验收，以及自建后端/PR 状态。上架审核单列为“本任务未提交”，已有上架状态以 `gamefy status` 为准。

本轮仅安装工作流与本地工具；首次真卡发布需要具体任务、核对过的 profile 和完整验收记录，不能将本地脚本验证描述为已验证线上发布。
