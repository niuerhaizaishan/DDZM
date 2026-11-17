# 当前分支与上游差异检查

> 本文记录同步前的差异。后续已按用户要求执行选择性同步，结果见 [同步记录](upstream-sync-2026-11-17.md)。

检查日期：2026-11-17。范围为本地工作区与已执行 `git fetch --no-tags origin` 后的 `origin/main`，不代表线上部署文件或数据库与 Git 一致。

## 1. 对比基准

| 项目 | 结果 |
| --- | --- |
| 上游仓库 | https://github.com/Czl0411/DDZM.git |
| 当前分支 | `codex/relationship-stock-exchange` |
| 当前 HEAD | `c716552d388c6e9efbf87421faefbf774c5ca5dd` |
| 上游 HEAD | `12d028fdfef858f548b491771383af362b16e357` |
| 上游最新提交 | 2026-11-17 11:47:36 +0800，`fix: unify random event rewards and rounds` |
| 共同基点 | `0414e44869222918254fa02c5f6f16d7945e3c1d` |
| 当前分支独有提交 | 6 个 |
| 上游未包含在当前分支的提交 | 15 个 |
| 本地未提交的已跟踪文件 | 27 个，暂存区为空 |
| 当前工作区相对上游的已跟踪文件差异 | 158 个文件，不含未跟踪文件 |

双方已经分叉，不能通过单纯快进更新完成同步。独有提交数表示历史关系，不等于对应提交的所有功能都只在一边存在。例如双方都有工位、荣誉相关代码，但后续实现不同。

## 2. 主要功能差异

| 功能 | 当前本地 | 上游新增或修复 | 同步时需要处理 |
| --- | --- | --- | --- |
| 股市 | 股票交易、40 支股票与板块、波动系数、可配置手续费、大盘、每页 10 支等定制 | 没有本地这套股票模块 | 完整保留本地模块和接入点 |
| 亲密关系 | 双方称谓、绑定申请、个人序号、群提醒、亲密度增长和衰减等 | 没有本地这套亲密关系模块 | 完整保留本地模块和接入点 |
| 凿与商品 | 亲密度联动；春药下一次必暴击；伟哥增加每日次数；定时补货 | 存在公共指令、仓库等文件变动 | 合并公共入口后回归验证效果和文案 |
| 随机事件 | 默认 10 轮、投稿事件奖励 6 币、全局完成奖励 6 币；接入达标者亲密度奖励 | 默认调整为 20 轮、30 币、30 币，且同步后台校验和存量数据迁移 | 保留本地“至少两人达标，达标者之间才增长”的亲密度规则；30 摸鱼币与 20 亲密度是不同奖励 |
| 游戏经济 | 尚无上游统一经济配置模块 | 新增 `club_economy.py`，统一多个游戏的摸鱼币档位和抽水后台配置 | 融合数据库结构、配置、结算和前端 |
| 游戏抽水 | 未同步最新结算修正 | 仅对正的净利润抽水，并按比例分摊、处理整数余数 | 影响实际收益，必须验证结算而不只是页面展示 |
| Club 和牛牛等 | 保留较早版本 | 玩法、前端、结算、发布链接等多处更新 | 纳入上游相关模块及其测试 |
| 赛季称号与荣誉 | 有旧 S1 称号逻辑，以及本地荣誉补发预览等改动 | 新增 `season_titles.py`，支持 `/定义赛季称号`、个人信息显示与打卡奖励；停用旧称号指令 | 两套体系有交叉，需融合历史资格、后台入口和新称号逻辑 |
| 发送队列 | 未同步最新拒绝处理 | “请稍后再试”临时拒绝最多重试 3 次，之后标记失败，防止同群队列持续阻塞；改善拒绝追踪 | 优先同步并验证队列恢复 |
| 浏览器登录 | 本地额外处理启动/导航失败后的资源清理 | 手动登录恢复与清理 Singleton 锁前的进程、端口和 profile 占用检查 | 两边都有有用改动，不能直接覆盖 `browser/session.py` |
| 工位与游戏卡片 | 已有工位功能 | 生产连接、Gamefy 身份匹配、自定义游戏卡片指令、发布链接修复 | 同步修复，避免误判为本地完全缺少工位 |

上述为源码差异。实际运行参数还受数据库配置影响，本次没有读取生产数据库确认现值；例如股票编号的线上重排属于数据变更，不能仅通过 Git 判断。

## 3. 本地未提交内容需要先整理

27 个已跟踪文件的修改包含股票、亲密度、后台、荣誉、浏览器和测试等。另有大量未跟踪的游戏工程、研究材料和临时脚本，不应整体加入一次同步提交。

至少以下两个未跟踪文件与现有功能直接相关，后续保存本地改动时需要一起纳入：

- `src/dzmm_bot/core/stock_catalog.py`：股票池与板块目录。
- `migrations/versions/20261116_110_relationship_intimacy_events.py`：亲密度相关迁移及本地迁移分支合并。

本地 `pyproject.toml` 还新增了 Gamefy 可选依赖 `PyJWT`，应按对应工程的范围判断归属，避免与本次同步混在一起。

## 4. 合并预演结果

仅对已提交的 `HEAD` 与 `origin/main` 执行 `git merge-tree`，出现 1 个冲突文件：`src/dzmm_bot/core/repository.py`，冲突位于 `CoreRepository` 的 mixin 继承列表。

进一步以共同基点、当前文件、上游文件进行逐文件三方文本预演，纳入未提交的已跟踪改动后，双方共同修改 18 个文件，其中 5 个文件出现 7 个冲突块：

| 文件 | 冲突块数量 | 主要原因 |
| --- | ---: | --- |
| `src/dzmm_bot/admin/app.py` | 1 | 本地荣誉补发与旧赛季后台类型，上游称号入口调整 |
| `src/dzmm_bot/admin/static/honors.js` | 1 | 荣誉预览状态与旧赛季配置状态调整 |
| `src/dzmm_bot/core/honors.py` | 2 | 历史称号资格、有效荣誉和管理视图逻辑变化 |
| `src/dzmm_bot/core/repository.py` | 1 | 双方新增不同 mixin |
| `tests/admin/test_honors.py` | 2 | 对应荣誉行为与后台测试变化 |

仓库继承列表需同时保留本地 `RelationshipsMixin`、`StockExchangeMixin` 与上游 `ClubEconomyMixin`、`SeasonTitlesMixin`。

文本无冲突不等于功能兼容。随机事件、小游戏统计、指令入口和收益结算都有语义上的交叉，需要专项验证。本次预演没有执行实际合并，也不等于包含全部未跟踪文件的完整集成测试。

## 5. 数据库迁移与本地语法问题

当前工作区迁移 head 为 `20261116_110`，其父节点是：

```text
20261115_109
20261111_112_company_seasons
```

上游 head 为 `20261117_115_random_event_30_20`，新增链路为：

```text
20261111_112_company_seasons
  -> 20261113_113_season_rake
  -> 20261113_114_club_niuniu
  -> 20261117_115_random_event_30_20
```

直接合并双方迁移文件后会出现两个 head，需要新增合并迁移并核对实际数据库版本，不能覆盖已经使用的迁移，也不能未经处理直接执行 `upgrade head`。

另外发现一项现有本地问题：`migrations/versions/20261010_101_department_change_cooldown.py` 第一行被增加了重复 BOM。对本地改动涉及的 20 个 Python 文件进行 AST 语法检查，只有该文件报错：

```text
invalid non-printable character U+FEFF (line 1)
```

这会阻碍迁移文件加载，需要在后续修复中清除多余 BOM。本次仅检查，未修改该文件。

## 6. 建议同步顺序

1. 按功能保存本地有效修改及必要新文件，排除其他游戏工程、研究材料和临时脚本；修复上述迁移语法问题。
2. 在隔离分支或 worktree 合并上游，解决荣誉体系与仓库继承冲突，保留股票和亲密关系定制。
3. 处理迁移双 head，确认旧数据向新配置迁移后的效果。
4. 验证发送队列与登录恢复、游戏正利润抽水、随机事件奖励和亲密度、称号兼容，以及股票/商品既有行为。
5. 验证通过后，再单独安排部署。

## 7. 上游待同步提交

按时间顺序：

```text
9d4df87d fix: preserve S1 honor issuance entry
6c198f5b fix: connect workstation game to production
cf74ee34 fix: align workstation identity with game clients
7c461e08 fix: recover browser profile during manual login
952580a8 fix: verify browser profile is unused before cleanup
986db7ad fix: stop rejected outbound queue stalls
e8238c89 feat: restore custom game card commands
7e4880c1 fix: track platform rejections and published card links
3df03175 feat: configure Club economy and season titles
9b69e1cb fix: retire legacy titles and correct Texas rake
f8f3f2d2 feat: recover published club updates
608b68ea chore: record club recovery release
2d6fbec0 fix: expose season titles in help index
cf5d9857 fix: rake only positive game profit
12d028fd fix: unify random event rewards and rounds
```

检查仅执行了远端更新、源码/Git 对比、临时合并预演及静态语法检查；没有合并、提交、运行数据库迁移或部署，也未运行完整集成测试。
