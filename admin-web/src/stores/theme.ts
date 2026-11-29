import { computed, ref, watch } from 'vue';
import { defineStore } from 'pinia';
import type { GlobalThemeOverrides } from 'naive-ui';

export const colorPresets = [
  { name: '靛蓝', color: '#4F46E5' }, { name: '翠绿', color: '#059669' },
  { name: '石墨黑', color: '#475569' }, { name: '玫瑰红', color: '#E11D48' },
] as const;
function saved(): { dark?: boolean; primary?: string; tags?: boolean } {
  try { return JSON.parse(localStorage.getItem('dzmm-admin-theme') || '{}') ?? {}; }
  catch { return {}; }
}
export const useThemeStore = defineStore('theme', () => {
  const initial = saved();
  const dark = ref(initial.dark === true);
  const primary = ref(colorPresets.some(p => p.color === initial.primary) ? initial.primary! : '#4F46E5');
  const tags = ref(initial.tags !== false);
  const overrides = computed<GlobalThemeOverrides>(() => ({ common: {
    primaryColor: primary.value, primaryColorHover: primary.value, primaryColorPressed: primary.value,
    primaryColorSuppl: primary.value, borderRadius: '10px',
    fontFamily: 'Inter, "PingFang SC", "Microsoft YaHei", sans-serif',
    bodyColor: dark.value ? '#10131C' : '#F6F7FB',
  } }));
  watch([dark, primary, tags], () => {
    document.documentElement.dataset.theme = dark.value ? 'dark' : 'light';
    document.documentElement.style.setProperty('--primary', primary.value);
    document.documentElement.style.colorScheme = dark.value ? 'dark' : 'light';
    localStorage.setItem('dzmm-admin-theme', JSON.stringify({ dark: dark.value, primary: primary.value, tags: tags.value }));
  }, { immediate: true });
  return { dark, primary, tags, overrides };
});
