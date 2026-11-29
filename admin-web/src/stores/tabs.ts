import { ref } from 'vue';
import { defineStore } from 'pinia';

export interface PageTab { path: string; title: string }
export const useTabsStore = defineStore('tabs', () => {
  const tabs = ref<PageTab[]>([{ path: '/overview', title: '运行概览' }]);
  const revisions = ref<Record<string, number>>({});
  function open(tab: PageTab) {
    if (!tabs.value.some(t => t.path === tab.path)) tabs.value.push(tab);
  }
  function close(path: string, current: string): string {
    if (path === '/overview') return current;
    const index = tabs.value.findIndex(t => t.path === path);
    tabs.value = tabs.value.filter(t => t.path !== path);
    return path === current ? (tabs.value[Math.max(0, index - 1)]?.path ?? '/overview') : current;
  }
  function closeOthers(current: string) { tabs.value = tabs.value.filter(t => t.path === '/overview' || t.path === current); }
  function closeAll() { tabs.value = tabs.value.filter(t => t.path === '/overview'); }
  function refresh(path: string) { revisions.value[path] = (revisions.value[path] || 0) + 1; }
  return { tabs, revisions, open, close, closeOthers, closeAll, refresh };
});
