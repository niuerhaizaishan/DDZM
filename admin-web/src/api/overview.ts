import { api, type OperationalStatus, type PagedCount, type PerformanceList } from './client';

export const fetchStatus = (signal?: AbortSignal) => api<OperationalStatus>('/api/status', { signal });
export const todoSources = [
  { title: '随机事件投稿', path: '/events', endpoint: '/api/game/random-events/submissions?status=pending&page=1&page_size=1' },
  { title: '公演预约审核', path: '/performances', endpoint: '/api/game/performances?state=pending_review', list: true },
  { title: '暗网投诉审核', path: '/dark-market', endpoint: '/api/game/dark-market/listings?status=complaint_pending&page=1&page_size=1' },
  { title: '职位晋升申请', path: '/organization?tab=promotions', endpoint: '/api/game/promotions?state=pending&page=1&page_size=1' },
  { title: '部门加入申请', path: '/organization?tab=requests', endpoint: '/api/game/department-requests?state=pending&page=1&page_size=1' },
] as const;
export async function fetchTodo(source: typeof todoSources[number], signal?: AbortSignal) {
  const result = await api<PagedCount | PerformanceList>(source.endpoint, { signal });
  const total = 'list' in source
    ? ('items' in result && Array.isArray(result.items) ? result.items.length : null)
    : ('total' in result ? result.total : null);
  if (typeof total !== 'number' || !Number.isInteger(total) || total < 0) throw new Error('服务未返回有效计数');
  return total;
}
