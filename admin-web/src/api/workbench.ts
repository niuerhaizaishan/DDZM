// Contracts transcribed from admin/app.py and static/admin.js. No invented search parameters.
import { api } from './client';
import { createUuid } from '../utils/uuid';
export interface Page<T> { items: T[]; total: number; page: number; page_size: number; version?: number }
export interface Versioned { version: number }
export const encode = encodeURIComponent;
export const configHeaders = (version: number) => ({ 'If-Match': String(version), 'Idempotency-Key': createUuid() });
export const mutate = <T = Versioned>(path: string, method: string, body?: unknown, version?: number) => api<T>(path, {
  method, body, headers: version === undefined ? { 'Idempotency-Key': createUuid() } : configHeaders(version),
});
export async function allPages<T>(path: string, signal?: AbortSignal): Promise<Page<T>> {
  const items: T[] = [];
  let result: Page<T>;
  for (let page = 1; ; page++) {
    result = await api<Page<T>>(`${path}${path.includes('?') ? '&' : '?'}page=${page}&page_size=100`, { signal });
    items.push(...result.items);
    if (items.length >= result.total || result.items.length < 100) break;
  }
  return { ...result, items };
}
export interface Employee {
  platform_id: string; employee_number: number; display_name: string; platform_nickname: string | null;
  rank_name: string | null; rank_level_label: string | null; department_name: string | null;
  balance: number; joined_at: string | null; honor_title?: string | null;
}
export interface BalanceEntry { source_label: string; occurred_at: string; amount: number; balance_after: number }
export interface Ledger extends Page<BalanceEntry> { display_name: string; current_balance: number }
export interface GroupMessage { group_name: string; received_at: string; content: string }
export interface ImageTask { id: string; status: string; failure_summary?: string | null }
export interface Profile { profile_text: string; profile_image_url: string | null; latest_upload: ImageTask | null }
export const impressionCategories = [
  ['expression_style', '表达方式'], ['group_interaction', '群聊互动'], ['humor_style', '幽默风格'],
  ['interests', '长期兴趣'], ['supervisor_interaction', '与总监事互动'], ['boundaries', '互动边界'],
] as const;
export interface Impression { id: string; category: string; content: string; pinned: boolean }
export interface Memory {
  impressions: Impression[]; legacy_memory_text: string; updated_at: string | null;
  activity_facts: { activity_type: string; participation_count: number; win_count: number; loss_count: number; last_result: string; last_result_at: string }[];
}
export interface Rank {
  id: string; name: string; level_label: string; promotion_price: number; checkin_reward: number;
  vote_weight: number; multiplayer_game_limit: number; has_group_management: boolean; enabled: boolean; is_board: boolean;
}
export interface Department { id: string; name: string; description: string; allowance_kind: string | null; enabled: boolean; is_default: boolean }
export interface Promotion { number: number; applicant_name: string; source_rank_name: string; target_rank_name: string; state: string; price: number; requested_at: string }
export interface DepartmentRequest { number: number; applicant_name: string; source_department_name: string; target_department_name: string; state: string; requested_at: string; approver_name?: string; decision?: string }
export const groupSwitches = [
  ['listening_enabled', '监听'], ['games_enabled', '游戏'], ['random_events_enabled', '随机事件'],
  ['announcements_enabled', '公告'], ['adult_shop_enabled', '成人商店'], ['performances_enabled', '公演预约'],
] as const;
export type GroupSwitch = typeof groupSwitches[number][0];
export type GroupPayload = Record<GroupSwitch, boolean> & { name: string; chat_url: string; enabled_game_types: string[]; ban_operator_platform_ids: string[] };
export interface Group extends GroupPayload {
  id: string; chatroom_id: string | null;
  runtime?: { connection_state: string; last_inbound_at: string | null; last_outbound_at: string | null; last_error_summary: string | null };
}
export interface GroupList extends Versioned { items: Group[] }
export interface Lease { operator_id: string; operator_name: string; expires_at: string }
export interface Gameplay {
  group_chat_id: string; group_name: string; game_type: string; game_id: string; state: string;
  participants: { display_name: string; reported?: boolean; state?: string; hearts?: number }[];
  round_number?: number; maximum_rounds?: number; mode?: string;
  tipping_deadline?: string; signup_deadline?: string; action_deadline?: string; next_reminder_at?: string; tip_total?: number;
}
export interface GameplayList extends Versioned { items: Gameplay[] }
export interface ReportDay {
  date: string; active: number; chat: number; games: number; events: number; checkins: number;
  linked_joins: number; attributed: number; referral_payments: number; new_employees: number; referral_coins: number;
  event_signups: number; event_qualified: number; event_completions: number; issued: number; recovered: number; other_in: number; other_out: number;
}
export type ReportKey = Exclude<keyof ReportDay, 'date'>;
export interface OperationsReport {
  days: ReportDay[]; company: boolean; generated_at: string; referral_coverage_gap: boolean;
  games: { name: string; players: number; completed: number; unit: string }[];
  allowances: { kind: string; amount: number }[];
  health: { pending: number; in_flight: number; failed_24h: number; oldest_wait_seconds: number | null; heartbeat_age_seconds: number | null; worker_state: string; listening: boolean | null; bot_delivery_state: string };
}
