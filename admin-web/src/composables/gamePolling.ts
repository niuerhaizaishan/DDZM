import { onActivated, onDeactivated, onBeforeUnmount, onMounted, ref } from 'vue';
import { failure } from './workbench';

// Poll only while a cached page is visible; never refresh a configuration draft.
export function useGamePolling(read: () => Promise<void>) {
  const loading = ref(false), error = ref(''), updatedAt = ref('');
  let timer: ReturnType<typeof setInterval> | undefined;
  async function refresh() {
    if (loading.value) return;
    loading.value = true;
    try { await read(); error.value = ''; updatedAt.value = new Date().toLocaleTimeString('zh-CN'); }
    catch (e) { error.value = failure(e); }
    finally { loading.value = false; }
  }
  function stop() { if (timer) clearInterval(timer); timer = undefined; }
  function start() { if (timer) return; void refresh(); timer = setInterval(() => { if (!document.hidden) void refresh(); }, 10000); }
  onMounted(start); onActivated(start); onDeactivated(stop); onBeforeUnmount(stop);
  return { loading, error, updatedAt, refresh };
}
