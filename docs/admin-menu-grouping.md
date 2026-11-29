# DZMM 管理控制台 V2 菜单

Phase 0 按任务书落实的菜单版本。工程唯一目录为 `admin-web/src/router/catalog.ts`，同时供路由、侧边栏、面包屑、命令面板使用。

| 分组 | 模块与路由 |
| --- | --- |
| 概览 | 运行概览 `/overview`；运营报表 `/reports` |
| 玩法与活动 | 小游戏中心 `/games`；随机事件 `/events`；公演预约 `/performances` |
| 经济与交易 | 经济与活跃规则 `/settings`；物品与商店 `/shop`；股市管理 `/stocks`；暗网交易所 `/dark-market`；公司双色球 `/company-lottery`；部门津贴 `/department-allowance` |
| 社交与日常 | 新手任务 `/newcomer`；亲密关系 `/relationships`；凿与发情值 `/estrus`；生日祝福 `/birthday`；工位管理 `/workstation`；雾境频道 `/mistrealm` |
| 组织与成员 | 员工管理 `/employees`；职位与部门 `/organization`；称号与荣誉 `/honors`；群聊管理 `/group-chats` |
| 机器人与系统 | 指令库 `/commands`；AI 总监事 `/ai-assistant`；管理员账号 `/admins`（仅超级管理员） |

以上为前端路由，实际访问时带 `/v2` 前缀。共 24 个模块；普通管理员隐藏管理员账号入口并禁止进入该路由。

小游戏以 `src/dzmm_bot/core/group_games.py` 的 12 项为准：发红包、摸鱼躲猫猫、记忆考核、谁是卧底、甩锅游戏、蹦蹦数字炸弹、德州扑克、我有你没有、国王游戏、色色星盘、大话骰子、真心换真心。命令面板支持搜索并定位到对应卡片。

旧版菜单没有独立 URL 路由。V2 快捷链接在同源新窗口加载旧版后点击其已有菜单，保留旧版 HTML、JS 与接口行为。没有独立旧版菜单的发红包、蹦蹦数字炸弹、我有你没有、国王游戏，进入旧版玩法配置页。
