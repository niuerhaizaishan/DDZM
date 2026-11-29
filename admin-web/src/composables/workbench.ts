import { computed, onBeforeUnmount, onMounted, ref, watch, type Ref } from 'vue';
import { useMessage } from 'naive-ui';
export const failure = (e: unknown) => e instanceof Error ? e.message : '请求失败，请重试';
export const dateTime = (value?: string | null) => value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '—';
export const number = (value?: number | null) => value == null ? '—' : value.toLocaleString('zh-CN');
export const employeeNo = (value: number) => `#${String(value).padStart(4, '0')}`;
export function useAction() {
  const busy = ref(false), error = ref('');
  const message = useMessage();
  async function run(operation: () => Promise<unknown>, success?: string) {
    if (busy.value) return false;
    busy.value = true; error.value = '';
    try { await operation(); if (success) message.success(success); return true; }
    catch (e) { error.value = failure(e); return false; }
    finally { busy.value = false; }
  }
  return { busy, error, run };
}
export function useMobile() {
  const mobile = ref(window.innerWidth < 768);
  const resize = () => { mobile.value = window.innerWidth < 768; };
  onMounted(() => window.addEventListener('resize', resize));
  onBeforeUnmount(() => window.removeEventListener('resize', resize));
  return mobile;
}
export function useLocalPage<T>(items: Ref<T[]>, matches: (item: T, search: string) => boolean) {
  const search = ref(''), page = ref(1), pageSize = ref(10);
  const filtered = computed(() => items.value.filter(item => matches(item, search.value.trim().toLowerCase())));
  const rows = computed(() => filtered.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value));
  watch([search, pageSize], () => { page.value = 1; });
  watch(() => filtered.value.length, length => { page.value = Math.max(1, Math.min(page.value, Math.ceil(length / pageSize.value))); });
  return { search, page, pageSize, filtered, rows };
}
