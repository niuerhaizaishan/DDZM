import type { RuleGameKey } from '../../api/games';
export interface Field { key: string; label: string; min?: number; max?: number; type?: 'boolean' | 'text'; children?: Field[]; fixed?: boolean; section?: 'single' | 'duel' }
const n = (key: string, label: string, min: number, max: number): Field => ({ key, label, min, max });
const enabled: Field = { key: 'enabled', label: '启用游戏', type: 'boolean' };
const signup = n('signup_timeout_minutes', '报名超时（分钟）', 1, 60);
export const ruleSchema: Record<RuleGameKey, Field[]> = {
  'texas-holdem': [enabled, n('minimum_players','最少人数',2,9), n('maximum_players','最多人数',2,9), n('minimum_buy_in','最少带入',1,99999), n('maximum_buy_in','最多带入',1,99999), n('daily_start_limit','每日发起上限',1,100), n('signup_timeout_seconds','报名超时（秒）',10,3600), n('action_timeout_seconds','行动超时（秒）',10,3600), n('small_blind_percent','标准模式小盲注（%）',1,100), n('big_blind_percent','标准模式大盲注（%）',1,100), n('rake_percent','抽水（%）',0,100), n('brawl_minimum_buy_in','乱斗 / 赌命最少带入',1,99999), n('brawl_maximum_buy_in','乱斗带入上限',1,99999), n('deathmatch_maximum_buy_in','赌命带入上限',1,99999), n('brawl_blind_increase_hands','乱斗每几手盲注翻倍',1,100), n('deathmatch_blind_increase_hands','赌命每几手盲注翻倍',1,100), n('brawl_daily_start_limit','乱斗每日发起上限',1,100), n('deathmatch_daily_start_limit','赌命每日发起上限',1,100), n('brawl_max_hands','乱斗默认手数上限（0 不限）',0,100), n('brawl_action_timeout_seconds','乱斗 / 赌命行动时限（秒）',10,3600), n('brawl_timeout_kick_threshold','累计超时踢出次数（0 关闭）',0,10), n('brawl_exit_penalty_percent','退赛 / 踢出扣原始带入（%）',0,100)],
  'liar-dice': [enabled, n('min_players','最少开局人数',2,10), n('turn_seconds','回合超时（秒）',30,600)],
  'undercover': [enabled, n('vote_seconds','投票时长（秒）',1,3600), signup, n('whiteboard_win_remaining','白板胜利人数阈值',2,8), { key:'roles',label:'角色配比',children:[{...n('player_count','局人数',4,8),fixed:true},n('civilian_count','平民',0,8),n('undercover_count','卧底',0,8),n('whiteboard_count','白板',0,8)] }],
  'blame-bomb': [enabled, n('signup_timeout_seconds','报名时限（秒）',1,3600), n('turn_timeout_seconds','操作时限（秒）',1,3600), { key:'durations',label:'各人数爆炸时限',children:[{...n('player_count','局人数',1,99),fixed:true},n('minimum_seconds','最短秒数',1,3600),n('maximum_seconds','最长秒数',1,3600)] }],
  'never-have-i-ever': [enabled, signup, n('statement_timeout_seconds','发言超时（秒）',1,600), n('response_timeout_seconds','回应超时（秒）',1,600)],
  'truth-trade': [enabled, n('question_timeout_seconds','提问超时（秒）',30,3600), n('answer_timeout_seconds','回答超时（秒）',30,3600), n('min_players','最少开局人数',2,10)],
  'king-game': [enabled,n('king_phase_timeout_seconds','国王公开时限（秒）',1,3600)],
  'hide-and-seek': [enabled,n('entry_fee','被发现扣除',0,999),n('win_reward','胜利奖励',0,999),n('daily_limit','每日可玩次数',1,99),n('selection_timeout_minutes','选择超时（分钟）',1,60)],
  'number-bomb': [enabled,signup,n('reminder_interval_seconds','提醒间隔（秒）',5,300)],
  'red-packet': [n('expiry_minutes','红包过期（分钟）',1,60),n('empty_probability_percent','空包概率（%）',0,30)],
  'memory-assessment': [enabled,
    ...[n('single_daily_limit','单人每日次数',1,99),n('single_recall_seconds','单人展示（秒）',1,60),n('single_answer_timeout_seconds','单人作答超时（秒）',1,600),n('single_decision_timeout_seconds','答对后选择超时（秒）',1,600)].map(f=>({...f,section:'single' as const})),
    ...[n('duel_recall_seconds','对战展示（秒）',1,60),n('duel_difficulty_level','对战难度等级',1,20),n('duel_base_pool','每人基础奖池',1,999),n('duel_wrong_freeze','答错冻结金额',1,999),n('duel_wrong_limit','答错上限',1,99),n('duel_signup_timeout_minutes','等待加入超时（分钟）',1,60),n('duel_answer_timeout_minutes','作答超时（分钟）',1,60)].map(f=>({...f,section:'duel' as const})),
    {key:'character_set',label:'随机字符集（单人和对战共用）',type:'text'},
    {key:'levels',label:'等级规则（单人和对战共用）',children:[{key:'level',label:'等级',fixed:true},{key:'answer_length',label:'字符数'},{key:'reward',label:'奖励'}]},
  ],
};
export type Draft = Record<string, boolean | number | string | Record<string, number>[]>;
function validNumber(value: unknown, field: Field): value is number {
  return typeof value === 'number' && Number.isInteger(value)
    && (field.min === undefined || value >= field.min)
    && (field.max === undefined || value <= field.max);
}
export function validateRules(key: RuleGameKey, draft: Draft): string {
  for (const field of ruleSchema[key]) {
    if (field.children) {
      const rows = draft[field.key] as Record<string, number>[];
      if (!rows?.length) return `请填写${field.label}`;
      for (const row of rows) for (const child of field.children) if (!validNumber(row[child.key], child)) return `${field.label}中的${child.label}需为有效整数并符合允许范围`;
    } else if (field.type === 'text') { if (!String(draft[field.key]).trim() || String(draft[field.key]).length > 200) return `${field.label}需为 1–200 字符`; }
    else if (field.type !== 'boolean') { if (!validNumber(draft[field.key], field)) return `${field.label}需为 ${field.min}–${field.max} 的整数`; }
  }
  if (key === 'texas-holdem' && (Number(draft.minimum_players) > Number(draft.maximum_players) || Number(draft.minimum_buy_in) > Number(draft.maximum_buy_in) || Number(draft.small_blind_percent) >= Number(draft.big_blind_percent))) return '最少人数、带入不能大于上限；小盲注必须小于大盲注';
  if (key === 'texas-holdem' && (Number(draft.brawl_minimum_buy_in) > Number(draft.brawl_maximum_buy_in) || Number(draft.brawl_minimum_buy_in) > Number(draft.deathmatch_maximum_buy_in))) return '乱斗和赌命的最少带入不能大于上限';
  if (key === 'undercover' && (draft.roles as Record<string,number>[]).some(r => r.civilian_count! + r.undercover_count! + r.whiteboard_count! !== r.player_count)) return '每档角色人数之和必须等于局人数';
  if (key === 'blame-bomb' && (draft.durations as Record<string,number>[]).some(r => r.minimum_seconds! > r.maximum_seconds!)) return '最短时限不能大于最长时限';
  return '';
}
