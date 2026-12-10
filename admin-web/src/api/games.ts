// Contract source: app.py, admin.js and star-disk.js (including app.py's installed star-disk routes).
import { api } from './client';
import { allPages, encode, mutate, type Page, type Versioned } from './workbench';

export interface RoleRule { player_count: number; civilian_count: number; undercover_count: number; whiteboard_count: number }
export interface DurationRule { player_count: number; minimum_seconds: number; maximum_seconds: number }
export interface MemoryLevel { level: number; answer_length: number; reward: number }
export interface SettingsMap {
  'texas-holdem': { enabled: boolean; minimum_players: number; maximum_players: number; minimum_buy_in: number; maximum_buy_in: number; daily_start_limit: number; signup_timeout_seconds: number; action_timeout_seconds: number; small_blind_percent: number; big_blind_percent: number; rake_percent: number; brawl_daily_start_limit: number; deathmatch_daily_start_limit: number; brawl_max_hands: number; brawl_action_timeout_seconds: number; brawl_timeout_kick_threshold: number; brawl_exit_penalty_percent: number };
  'liar-dice': { enabled: boolean; min_players: number; turn_seconds: number };
  'undercover': { enabled: boolean; vote_seconds: number; whiteboard_win_remaining: number; signup_timeout_minutes: number; roles: RoleRule[] };
  'blame-bomb': { enabled: boolean; signup_timeout_seconds: number; turn_timeout_seconds: number; durations: DurationRule[] };
  'never-have-i-ever': { enabled: boolean; signup_timeout_minutes: number; statement_timeout_seconds: number; response_timeout_seconds: number };
  'truth-trade': { enabled: boolean; question_timeout_seconds: number; answer_timeout_seconds: number; min_players: number };
  'king-game': { enabled: boolean; king_phase_timeout_seconds: number };
  'hide-and-seek': { enabled: boolean; entry_fee: number; win_reward: number; daily_limit: number; selection_timeout_minutes: number };
  'number-bomb': { enabled: boolean; signup_timeout_minutes: number; reminder_interval_seconds: number };
  'red-packet': { expiry_minutes: number; empty_probability_percent: number };
  'memory-assessment': { enabled: boolean; single_daily_limit: number; single_recall_seconds: number; single_answer_timeout_seconds: number; single_decision_timeout_seconds: number; duel_recall_seconds: number; duel_difficulty_level: number; duel_base_pool: number; duel_wrong_freeze: number; duel_wrong_limit: number; duel_signup_timeout_minutes: number; duel_answer_timeout_minutes: number; character_set: string; levels: MemoryLevel[] };
}
export type RuleGameKey = keyof SettingsMap;
export type GameKey = RuleGameKey | 'star-disk' | 'blackjack';
export type GameSettings<K extends RuleGameKey = RuleGameKey> = SettingsMap[K] & Versioned;
export async function getSettings<K extends RuleGameKey>(key: K): Promise<GameSettings<K>> {
  const result = await api<GameSettings<K>>(`/api/game/${key}/settings`);
  // Match the optional-field defaults in the legacy liar-dice/truth-trade panels.
  if (key === 'liar-dice') return { enabled: true, min_players: 2, ...result };
  if (key === 'truth-trade') return { enabled: true, ...result };
  return result;
}
export const saveSettings = <K extends RuleGameKey>(key: K, body: SettingsMap[K], version: number) => mutate<GameSettings<K>>(`/api/game/${key}/settings`, 'PATCH', body, version);

export interface PublicPlayer { display_name: string; number?: number; state?: string; stack?: number; street_contribution?: number; total_contribution?: number }
export interface PublicGame {
  group_chat_id: string; group_name: string; game_type: string; game_id: string; state: string; participants: PublicPlayer[];
  mode?: "cash" | "brawl" | "deathmatch"; hand_number?: number; brawl_max_hands?: number; forfeit_pool?: number; small_blind?: number; big_blind?: number;
  board?: string[]; pot?: number; to_call?: number; current_seat?: number; button_seat?: number; current_speaker_name?: string;
  round_number?: number; current_call?: { count: number; face: number }; responded_count?: number; expected_response_count?: number;
  signup_deadline?: string; action_deadline?: string;
}
export interface CurrentGames extends Versioned { items: PublicGame[] }
export const getCurrentGames = () => api<CurrentGames>('/api/gameplay/current', { cache: 'no-store' });
export const endGame = (game: Pick<PublicGame, 'group_chat_id' | 'game_type' | 'game_id'>, version: number) => mutate<Versioned>(`/api/gameplay/${encode(game.group_chat_id)}/${encode(game.game_type)}/${encode(game.game_id)}/force-end`, 'POST', undefined, version);
export interface UndercoverSession extends Versioned { state: string | null; player_count: number; target_player_count: number | null; queued_count: number; current_vote_round: number; vote_deadline: string | null }
export interface BlameSession { state: string | null; target_player_count: number; players: { seat_number: number; display_name: string }[]; current_holder: { seat_number: number; display_name: string } | null; incident: Incident | null; temperature: string | null }
export const getUndercover = () => api<UndercoverSession>('/api/game/undercover/session');
export const getBlame = () => api<BlameSession>('/api/game/blame-bomb/session');
export const endBlame = () => api<{ accepted: boolean }>('/api/game/blame-bomb/end', { method: 'POST' });
export interface Scene { id: string; name: string; enabled: boolean }
export interface Incident extends Scene { description: string; keywords: string[] }
export type LibraryKind = 'incidents' | 'scenes';
export const libraryPath = (kind: LibraryKind) => `/api/game/${kind === 'incidents' ? 'blame-bomb/incidents' : 'hide-and-seek/scenes'}`;
export const getLibrary = (kind: LibraryKind) => allPages<Incident | Scene>(libraryPath(kind));
export const writeLibrary = (kind: LibraryKind, method: 'POST' | 'PUT' | 'DELETE', body: unknown, version: number, id?: string) => mutate<Versioned>(libraryPath(kind) + (id ? `/${encode(id)}` : ''), method, body, version);
export interface NeverHistory {
  id: string; group_name: string; host_display_name: string; state: string; round_number: number; initial_player_count: number; finished_at: string | null; created_at: string;
  players: { number: number; display_name: string; hearts: number; state: string }[];
  rounds: { sequence: number; speaker_number: number; speaker_display_name: string; statement: string | null; statement_timed_out: boolean; responses: { player_number: number; display_name: string; choice: string }[] }[];
}
export interface GuildTeam { id: string; slot: number; name: string; series_wins: number; members: { display_name: string }[] }
export interface GuildMatch {
  id: string; group_chat_id: string; group_name: string; state: string; host_name: string; current_series_number: number; planned_series_count: number;
  teams: GuildTeam[]; created_at: string; finish_reason: string | null; champion_team_id: string | null;
  series?: { sequence: number; is_tiebreaker: boolean; team1_wins: number; team2_wins: number; team1_player: string | null; team2_player: string | null; rounds: { sequence: number; result: string; state: string }[] }[];
}
export const getGuildCurrent = () => api<{ item: GuildMatch | null } & Versioned>('/api/game/memory-assessment/guild/current');
export const getHistory = <K extends 'never' | 'guild'>(kind: K, page: number, pageSize: number) => api<Page<K extends 'never' ? NeverHistory : GuildMatch>>(`/api/game/${kind === 'never' ? 'never-have-i-ever/history' : 'memory-assessment/guild/history'}?page=${page}&page_size=${pageSize}`);
export const getGuildDetail = (id: string) => api<GuildMatch>(`/api/game/memory-assessment/guild/history/${encode(id)}`);

export interface StarRow { id: string; kind: 'aspect' | 'star' | 'light'; name: string; content: string }
export interface StarConfig { version: number; settings_version: number; enabled: boolean; penalty_notice_template: string; penalty_notice_variables: Record<string, { label: string; example: string }>; rows: StarRow[] }
export interface StarPreview { batch_id: string | null; base_version: number; errors: { sheet?: string; row?: number; column?: string; message: string; suggestion?: string }[]; changes: { id: string; before: StarRow; after: StarRow }[] }
const star = '/api/game/star-disk';
export const getStarConfig = () => api<StarConfig>(`${star}/config`);
export const saveStarSettings = (body: Pick<StarConfig, 'enabled' | 'penalty_notice_template' | 'settings_version'>) => mutate<Pick<StarConfig, 'settings_version'>>(`${star}/settings`, 'PUT', body);
export const previewStarRows = (base_version: number, rows: StarRow[]) => api<StarPreview>(`${star}/preview`, { method: 'POST', body: { base_version, rows } });
export const previewStarWorkbook = (file: File) => api<StarPreview>(`${star}/workbook/preview`, { method: 'POST', body: file, headers: { 'Content-Type': 'application/octet-stream' } });
export const publishStar = (batch: string) => mutate<{ version: number }>(`${star}/confirm/${encode(batch)}`, 'POST', {});
export async function downloadStar(template: boolean) {
  const blob = await api<Blob>(`${star}/workbook?template=${template}`, { responseType: 'blob' });
  const url = URL.createObjectURL(blob), link = document.createElement('a');
  link.href = url; link.download = template ? '星盘导入模板.xlsx' : '星盘内容.xlsx'; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
