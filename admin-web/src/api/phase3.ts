// Contract source: admin/app.py and static/admin.js. Keep body versions separate from If-Match.
import { api } from './client';
import { allPages, encode, mutate, type Page, type Versioned } from './workbench';
export type Scalar = string | number | boolean | null;
export type Value = Scalar | Value[] | { [key: string]: Value };
export interface Data { [key: string]: Value }
export interface Field { key: string; label: string; kind?: 'text' | 'textarea' | 'boolean' | 'list' | 'numbers' | 'rows' | 'select' | 'checks' | 'map' | 'object' | 'values'; min?: number; max?: number; precision?: number; nullable?: boolean; disabled?: boolean; options?: { label: string; value: string | number }[]; children?: Field[]; fixed?: boolean; variables?: string[]; initial?: Data }
export interface Economy extends Versioned { currency_name: string; onboarding_bonus: number; checkin_reward: number; weekly_attendance_reward: number; season_title_minimum_rank_order: number; season_title_daily_reward: number; company_story_novel_url: string }
export interface ProfileSettings extends Versioned { edit_cost: number; shared_labor: number }
export interface ActivitySettings extends Versioned { rules: {level: number; character_threshold: number; reward: number}[]; report_times: string[] }
export interface ClubRule { game: string; coin_stakes: number[]; rake_percent: number }
export interface ShopValues { name: string; description: string; price: number; stock: number; enabled: boolean; unlimited_stock: boolean; category: string | null; daily_purchase_limit: number | null; minimum_rank_order: number | null; effect_type: string | null; effect_config: Record<string, string | number | null> }
export interface ShopItem extends ShopValues { id: string; public_number: number; configuration_version: number; system_key: string | null; deleted_at: string | null; holders: number; quantity: number; has_active_use: boolean }
export interface Effects { types: {code: string; label: string; fields: string[]; defaults: Record<string, string | number>}[]; templates: {code: string; label: string; effect_type: string}[]; parameter_labels: Record<string,string> }
export interface ShopRow { row: number; operation: 'create' | 'update' | 'delete' | 'restore'; public_number: number | null; id?: string; configuration_version?: number; system_key?: string | null; base_stock?: number; values: Partial<ShopValues> }
export interface ShopPreview { batch_id: string | null; summary: Record<string, number>; errors: {sheet: string; row: number; column: string; value: Value; message: string; suggestion: string}[]; warnings: {code: string; row: number; message: string}[]; changes: {row: number; operation: string; public_number: number | null; after: ShopValues; diff: Record<string,{before: Value; after: Value}>; impact: {holders: number; quantity: number; has_active_use: boolean}}[]; error_report?: string }
export interface ShopActivity { purchases: Data[]; uses: Data[]; consents: Data[]; scene_jobs: Data[]; common_states: Data[] }
export interface MarketListing extends Data { id: string; public_number: number; name: string; state: string; bids: Data[] }
export interface LotteryRound extends Data { round_number: number; state: string; answer: string | null; salt: string | null }
export interface LotteryOverview { rounds: LotteryRound[]; ledger: Data[]; prizes: Data[]; employees: Data[]; pool_balance?: number; adjustment_balance?: number }
export interface Scene { id: string; name: string; signup_text: string; reward: number; target_rounds: number; enabled: boolean; seats: {role: string; capacity: number}[]; events: {name: string; opening_text: string}[] }
export interface Schedule { id: string; group_chat_id: string; scene_name: string; event_name: string; scheduled_at: string; status: string; has_details?: boolean; is_cross_day?: boolean }
export interface Submission { id: string; number: number; status: string; display_name: string; employee_number: number; content: {scene_name: string; signup_text: string; participant_count: number; roles: Scene['seats']; events: Scene['events']}; target_rounds: number; event_reward: number; approval_reward: number; rejection_reason: string | null }
export interface Vote { status: string; scheduled_at: string; closes_at: string; winner_position: number | null; total_votes: number; fallback_reason: string | null; candidates: {position: number; scene_name: string; author_name: string; seat_summary: string; votes: number; voters: string[]; vacant: boolean; source: string}[] }
export interface Performance { id: string; title: string; state: string; owner_display_name: string; participant_names: string[]; introduction: string; scheduled_at: string; started_at: string | null; pre_notice_sent_at: string | null; reviewed_at: string | null; reviewed_by: string | null; rejection_reason: string | null; cancellation_reason: string | null; cover_url: string | null; tips: Data[]; audit_events: Data[]; extension: {id: string; state: string; original_scheduled_at: string; proposed_scheduled_at: string} | null }
const base = '/api/game/';
export const getConfig = (path: string) => api<Data & Versioned>(base + path, {cache:'no-store'});
export const saveConfig = (path: string, body: Data, version?: number) => mutate<Data & Versioned>(base + path, 'PATCH', body, version);
export const getClubs = () => api<{items: ClubRule[]} & Versioned>(base+'club/economy-settings');
export const getCatalog = (deleted: boolean) => api<{items: ShopItem[]; effects: Effects}>(base+`shop/catalog?include_deleted=${deleted}`);
export const getShopActivity = () => api<ShopActivity>(base+'shop/activity?limit=100');
export const previewShop = (rows: ShopRow[], synchronize_stock: boolean) => api<ShopPreview>(base+'shop/changes/preview',{method:'POST',body:{rows,synchronize_stock}});
export const importShop = (file: File, sync: boolean) => { const body = new FormData(); body.append('file',file); body.append('synchronize_stock',String(sync)); return api<ShopPreview>(base+'shop/excel/preview',{method:'POST',body}); };
export const confirmShop = (batch: string, acknowledgements: string[]) => api<{count:number}>(base+`shop/changes/${encode(batch)}/confirm`,{method:'POST',body:{acknowledgements}});
export const shopTask = (kind:'scene-jobs'|'common-states', id:string) => mutate(base+`shop/${kind}/${encode(id)}/${kind==='scene-jobs'?'retry':'end'}`,'POST');
export function downloadBlob(blob: Blob, name: string) { const url=URL.createObjectURL(blob), a=document.createElement('a'); a.href=url; a.download=name; a.click(); setTimeout(()=>URL.revokeObjectURL(url),1000); }
export const downloadShop = async (template:boolean, deleted:boolean) => downloadBlob(await api<Blob>(base+`shop/excel/${template?'template':'export'}?include_deleted=${deleted}`,{responseType:'blob'}),template?'商品模板.xlsx':'商品.xlsx');
export function query(values: Record<string,string|number>) { return new URLSearchParams(Object.entries(values).filter(([,v])=>v!=='').map(([k,v])=>[k,String(v)])).toString(); }
export const getMarket = (status:string,page:number,size:number) => api<Page<MarketListing>>(base+'dark-market/listings?'+query({status,page,page_size:size}));
export const getMarketDetail = (id:string) => api<MarketListing>(base+'dark-market/listings/'+encode(id));
export const marketAction = (id:string, action:'force-delist'|'complaint/approve'|'complaint/reject',version?:number) => mutate(base+`dark-market/listings/${encode(id)}/${action}`,'POST',undefined,version);
export const getLottery = () => api<LotteryOverview>(base+'company-lottery/overview');
export const depositLottery = (account:'pool'|'adjustment',amount:number) => mutate(base+'company-lottery/pool','POST',{account,amount});
export const drawLottery = () => mutate(base+'company-lottery/draw','POST');
export const getFines = (page:number,size:number) => api<Page<Data>>(base+`discipline-fine/records?page=${page}&page_size=${size}`);
export const revokeFine = (id:string) => api(base+`discipline-fine/records/${encode(id)}/revoke`,{method:'POST'});
export const getScenes = () => allPages<Scene>(base+'random-events/scenes');
export const writeScene = (id:string|undefined,body:Omit<Scene,'id'|'enabled'> & {enabled?:boolean},version:number) => mutate(base+'random-events/scenes'+(id?'/'+encode(id):''),id?'PUT':'POST',body,version);
export const deleteScene = (id:string,version:number) => mutate(base+'random-events/scenes/'+encode(id),'DELETE',undefined,version);
export const getToday = () => api<{items: Schedule[]} & Versioned>(base+'random-events/today');
export const getEventHistory = (filters:Record<string,string|number>) => api<Page<Schedule>>(base+'random-events/history?'+query(filters));
export const getEventDetails = (id:string) => api<{items:Data[];tips:Data[]}>(base+`random-events/today/${encode(id)}/details`);
export const writeSchedule = (id:string|undefined,body:{scheduled_at:string;group_chat_id?:string;scene_id?:string;event_name?:string},version:number) => mutate(base+'random-events/today'+(id?'/'+encode(id):''),id?'PATCH':'POST',body,version);
export const scheduleAction = (id:string,action:'trigger'|'delete',version:number) => mutate(base+`random-events/today/${encode(id)}`+(action==='trigger'?'/trigger':''),action==='trigger'?'POST':'DELETE',undefined,version);
export const getVote = () => api<{poll:Vote|null} & Versioned>(base+'random-events/vote');
export const writeVote = (cancel:boolean,position:number|null,version:number) => mutate(base+'random-events/vote/'+(cancel?'cancel':'close'),'POST',cancel?undefined:{winner_position:position},version);
export const getSubmissions = (status:string,page:number,size:number) => api<Page<Submission>>(base+'random-events/submissions?'+query({status,page,page_size:size}));
export const getSubmission = (id:string) => api<Submission>(base+'random-events/submissions/'+encode(id));
export const writeSubmission = (id:string,action:'edit'|'approve'|'reject',content?:Submission['content'],reason?:string) => mutate(base+`random-events/submissions/${encode(id)}`+(action==='edit'?'':'/'+action),action==='edit'?'PATCH':'POST',action==='edit'?{content}:action==='reject'?{reason}:undefined);
export const getPerformances = () => api<{items:Performance[]} & Versioned>(base+'performances',{cache:'no-store'});
export const performanceAction = (id:string,action:'approve'|'reject'|'cancel',reason?:string,extension=false) => mutate(base+`${extension?'performance-extensions':'performances'}/${encode(id)}/${action}`,'POST',reason?{reason}:extension?{}:undefined);
export const getPerformanceMessages = (id:string,page:number,size:number) => api<Page<Data> & {title:string;started_at:string|null;ended_at:string|null}>(base+`performances/${encode(id)}/messages?page=${page}&page_size=${size}`);
export const asData = (value: object):Data => JSON.parse(JSON.stringify(value));
export const clone = <T>(value:T):T => JSON.parse(JSON.stringify(value));
export const pickFields = (data:Data, fields:Field[]):Data => Object.fromEntries(fields.filter(f=>data[f.key]!==undefined).map(f=>[f.key,f.kind==='rows'&&f.children ? (data[f.key] as Data[]).map(row=>pickFields(row,f.children!)) : data[f.key]! ]));
