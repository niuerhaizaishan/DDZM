import {
  Activity, BarChart3, Gamepad2, Sparkles, Theater, SlidersHorizontal, ShoppingBag,
  TrendingUp, Store, Ticket, Wallet, Sprout, Heart, Flame, Cake, Armchair, Cloud,
  Users, Network, Award, MessagesSquare, Terminal, Bot, ShieldCheck,
  Gift, Search, Brain, CircleHelp, Bomb, Hash, Spade, Dices, Crown, Orbit, MessageCircle,
} from 'lucide-vue-next';
import type { Component } from 'vue';

export interface Module { path: string; title: string; group: string; icon: Component; legacy: string; superOnly?: boolean }
export const groups = ['概览', '玩法与活动', '经济与交易', '社交与日常', '组织与成员', '机器人与系统'];
export const modules: Module[] = [
  { path: '/overview', title: '运行概览', group: groups[0]!, icon: Activity, legacy: 'overview' },
  { path: '/reports', title: '运营报表', group: groups[0]!, icon: BarChart3, legacy: 'operations-reports' },
  { path: '/games', title: '小游戏中心', group: groups[1]!, icon: Gamepad2, legacy: 'settings' },
  { path: '/events', title: '随机事件', group: groups[1]!, icon: Sparkles, legacy: 'events' },
  { path: '/performances', title: '公演预约', group: groups[1]!, icon: Theater, legacy: 'performances' },
  { path: '/settings', title: '经济与活跃规则', group: groups[2]!, icon: SlidersHorizontal, legacy: 'settings' },
  { path: '/shop', title: '物品与商店', group: groups[2]!, icon: ShoppingBag, legacy: 'shop' },
  { path: '/stocks', title: '股市管理', group: groups[2]!, icon: TrendingUp, legacy: 'stocks' },
  { path: '/dark-market', title: '暗网交易所', group: groups[2]!, icon: Store, legacy: 'dark-market' },
  { path: '/company-lottery', title: '公司双色球', group: groups[2]!, icon: Ticket, legacy: 'company-lottery' },
  { path: '/department-allowance', title: '部门津贴', group: groups[2]!, icon: Wallet, legacy: 'department-allowance' },
  { path: '/newcomer', title: '新手任务', group: groups[3]!, icon: Sprout, legacy: 'newcomer' },
  { path: '/relationships', title: '亲密关系', group: groups[3]!, icon: Heart, legacy: 'relationships' },
  { path: '/estrus', title: '凿与发情值', group: groups[3]!, icon: Flame, legacy: 'estrus' },
  { path: '/birthday', title: '生日祝福', group: groups[3]!, icon: Cake, legacy: 'birthday' },
  { path: '/workstation', title: '工位管理', group: groups[3]!, icon: Armchair, legacy: 'workstation' },
  { path: '/mistrealm', title: '雾境频道', group: groups[3]!, icon: Cloud, legacy: 'mistrealm' },
  { path: '/employees', title: '员工管理', group: groups[4]!, icon: Users, legacy: 'employees' },
  { path: '/organization', title: '职位与部门', group: groups[4]!, icon: Network, legacy: 'organization' },
  { path: '/honors', title: '称号与荣誉', group: groups[4]!, icon: Award, legacy: 'honors' },
  { path: '/group-chats', title: '群聊管理', group: groups[4]!, icon: MessagesSquare, legacy: 'group-chats' },
  { path: '/commands', title: '指令库', group: groups[5]!, icon: Terminal, legacy: 'commands' },
  { path: '/ai-assistant', title: 'AI 总监事', group: groups[5]!, icon: Bot, legacy: 'ai-assistant' },
  { path: '/qq-bridge', title: 'QQ 互通', group: groups[5]!, icon: MessagesSquare, legacy: 'qq-bridge', superOnly: true },
  { path: '/admins', title: '管理员账号', group: groups[5]!, icon: ShieldCheck, legacy: 'admins', superOnly: true },
];

export const games = [
  { id: 'red_packet', title: '随机运气红包', category: '休闲互动', icon: Gift, legacy: 'settings', description: '群聊红包与抢红包玩法。' },
  { id: 'hide_and_seek', title: '躲猫猫', category: '休闲互动', icon: Search, legacy: 'hide-and-seek', description: '摸鱼时间，寻找藏起来的同事。' },
  { id: 'memory_assessment', title: '记忆考核', category: '益智推理', icon: Brain, legacy: 'memory-assessment', description: '记住线索，挑战你的记忆力。' },
  { id: 'undercover', title: '谁是卧底', category: '益智推理', icon: CircleHelp, legacy: 'undercover', description: '描述、推理与投票，找出卧底。' },
  { id: 'blame_bomb', title: '甩锅游戏', category: '休闲互动', icon: Bomb, legacy: 'blame-bomb', description: '传递工作中的那一口锅。' },
  { id: 'number_bomb', title: '蹦蹦数字炸弹', category: '益智推理', icon: Hash, legacy: 'settings', description: '缩小数字范围，避开危险答案。' },
  { id: 'blackjack', title: '21 点', category: '棋牌博弈', icon: Spade, legacy: 'settings', description: '全明牌单张发牌，支持分牌加倍与外围，结算核对资金。' },
  { id: 'texas_holdem', title: '德州扑克', category: '棋牌博弈', icon: Spade, legacy: 'texas-holdem', description: '管理牌局，查看进行中的对局。' },
  { id: 'never_have_i_ever', title: '我有你没有', category: '社交聚会', icon: MessageCircle, legacy: 'settings', description: '分享经历，发现彼此的不同。' },
  { id: 'king_game', title: '国王游戏', category: '社交聚会', icon: Crown, legacy: 'settings', description: '国王发布任务，成员共同参与。' },
  { id: 'star_disk', title: '色色星盘', category: '社交聚会', icon: Orbit, legacy: 'star-disk', description: '转动星盘，开启群聊互动。' },
  { id: 'liar_dice', title: '大话骰子', category: '棋牌博弈', icon: Dices, legacy: 'liar-dice', description: '叫点与开骰之间的心理博弈。' },
  { id: 'truth_trade', title: '真心换真心', category: '社交聚会', icon: Heart, legacy: 'truth-trade', description: '用一个真心问题换一个真心回答。' },
] as const;
export const gamePath = (id: string) => `/games/${id.replaceAll('_', '-')}`;
