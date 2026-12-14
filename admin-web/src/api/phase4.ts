// Contracts: admin/app.py, newcomer_management.py, workstation_management.py and
// static/{admin,stocks,relationships,newcomer,workstation-admin,honors}.js.
import { api, ApiError } from './client';
import { createUuid } from '../utils/uuid';
import type { Data } from './phase3';
import { encode, type Page, type Versioned } from './workbench';
import { query } from './phase3';

export interface NamedUser extends Data { id: string; name: string; number: number }
export interface StockDashboard extends Data { push_group_ids: string[]; quote_push_deliveries: Data[]; version: number; settings: Data; summary: Data; stocks: Data[]; employees: NamedUser[]; holdings: Data[]; orders: Data[]; reports: Data[]; groups: Data[]; funding: Data[]; log: Data[]; benefit_usage: Data[] }
export interface Naming extends Data { profiles: Data[]; applications: Data[]; available_count: number }
export interface Relationships extends Data { version: number; settings: Data; users: NamedUser[]; relationships: Data[]; applications: Data[]; intimacy: Data[]; audit: Data[] }
export interface NewcomerSettings extends Data { settings: Data & {version:number; task_labels:Data; instructions:Data; routes:Data}; task_groups: {name:string;tasks:string[]}[]; task_numbers:Data; available_routes:Data; completion_conditions:Data; groups:Data[] }
export interface NewcomerPlayers extends Data { items:Data[]; has_more:boolean }
export interface WorkstationSettings extends Data { version:number; revision:string; settlement_revision:string; rules:Data; settlement:Data; projection:Data }
export interface WorkstationDetail extends Data { revision:string; workstation:Data & {progression:Data & {growth:Data;components:Data[]}} }
export interface WorkstationPreview extends Data { revision:string; before:Data; after:Data }
export interface HonorConfig extends Data { version:number; configuration:Data & {rules:Data[]}; definitions:Data[] }
export interface HonorPreview extends Data { entries:Data[]; week_start:string; can_settle:boolean; preview_digest:string; expected_revision:number; mode:string }
export interface CommandTemplate extends Data { scenario:string; label:string; template:string; variables:string[] }
export interface Command extends Data { command:string; description:string; enabled:boolean; is_custom:boolean; reply_type:string; reply_value:string; templates:CommandTemplate[]; version:number; push_group_ids:string[]; push_routing_supported:boolean }
export interface CustomCommandBody { command:string; description:string; enabled:boolean; reply_type:string; content:string|null; upload_task_id:string|null; old_command?:string }
export interface ImageJob { id:string; status:string; result_url?:string; failure_summary?:string }
export interface Administrator { id:string; username:string; active:boolean; created_at:string }
export interface MistMessage extends Data { id:string; kind:string; text:string; deleted:boolean; player:Data & {id:string;name:string;muted_until:string|null} }
export interface KnowledgeCard extends Data { id:string;topic:string;title:string;keywords:string[];content:string;enabled:boolean;priority:number }

export const read = <T>(path:string, signal?:AbortSignal) => api<T>(path,{cache:'no-store',signal});
// Keep an operation's key after uncertain network/5xx outcomes. A retry of the
// same body must not double-fund, reissue awards or repeat a workstation action.
export function createWriter() {
  const pending=new Map<string,string>();
  return async <T=Data>(path:string,method:string,body?:unknown,version?:number):Promise<T> => {
    const fingerprint=JSON.stringify([path,method,body,version]);
    const key=pending.get(fingerprint)||createUuid();pending.set(fingerprint,key);
    try {
      const result=await api<T>(path,{method,body,headers:{'Idempotency-Key':key,...(version===undefined?{}:{'If-Match':String(version)})}});
      pending.delete(fingerprint);return result;
    } catch(e) { if(e instanceof ApiError && e.status<500)pending.delete(fingerprint);throw e; }
  };
}
export const stocksApi={dashboard:()=>read<StockDashboard>('/api/stocks/dashboard'),naming:()=>read<Naming>('/api/stocks/naming'),restock:()=>read<Data & Versioned>('/api/stocks/naming/restock')};
export const relationshipApi={dashboard:()=>read<Relationships>('/api/relationships/dashboard')};
export const newcomerApi={settings:()=>read<NewcomerSettings>('/api/game/newcomer/settings'),players:(search:string,page:number)=>read<NewcomerPlayers>('/api/game/newcomer/players?'+query({query:search,page,page_size:20})),player:(id:string)=>read<Data>('/api/game/newcomer/players/'+encode(id)),outages:()=>read<{items:Data[]}>('/api/game/newcomer/outages')};
export const workstationApi={settings:()=>read<WorkstationSettings>('/api/game/workstation/settings'),overview:()=>read<Data>('/api/game/workstation/overview'),list:(resource:string,search:string,page:number)=>read<Page<Data>>('/api/game/workstation/'+resource+'?'+query({query:search,page,page_size:20})),player:(number:number)=>read<WorkstationDetail>('/api/game/workstation/players/'+number)};
export const honorApi={config:()=>read<HonorConfig>('/api/game/honors/config'),preview:(week:string,backfill=false)=>read<HonorPreview>(`/api/game/honors/${backfill?'backfill/preview':'preview'}?week_start=${encode(week)}`),periods:(page:number)=>read<Page<Data>>('/api/game/honors/periods?'+query({page,page_size:10})),history:(filters:Record<string,string|number>)=>read<Page<Data>>('/api/game/honors/history?'+query(filters)),employees:(search:string)=>read<{items:Data[]}>('/api/game/honors/employees?query='+encode(search))};
export const commandsApi={list:()=>read<Command[]>('/api/game/commands'),upload:(file:File)=>{const body=new FormData();body.append('file',file);return api<ImageJob>('/api/game/custom-command-images',{method:'POST',body});},job:(id:string,signal?:AbortSignal)=>read<ImageJob>('/api/game/custom-command-images/'+encode(id),signal)};
export const adminsApi={list:()=>read<Administrator[]>('/api/admins')};
