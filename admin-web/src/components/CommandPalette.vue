<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue';
import { useRouter } from 'vue-router';
import { NModal, NInput } from 'naive-ui';
import type { InputInst } from 'naive-ui';
import { Search, CornerDownLeft } from 'lucide-vue-next';
import { games, gamePath, modules } from '../router/catalog';
import { useAuthStore } from '../stores/auth';

const show = defineModel<boolean>('show', { default: false });
const query = ref('');
const active = ref(0);
const input = ref<InputInst | null>(null);
const auth = useAuthStore();
const router = useRouter();
const results = computed(() => [
  ...modules.filter(m => !m.superOnly || auth.isSuperAdmin).map(m => ({ id: m.path, title: m.title, hint: m.group, icon: m.icon, path: m.path })),
  ...games.map(g => ({ id: g.id, title: g.title, hint: `小游戏 · ${g.category}`, icon: g.icon, path: gamePath(g.id) })),
].filter(item => `${item.title} ${item.hint} ${item.id}`.toLowerCase().includes(query.value.trim().toLowerCase())));
function select(index: number) {
  const result = results.value[index];
  if (result) { show.value = false; void router.push(result.path); }
}
function keydown(event: KeyboardEvent) {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault();
    const length = results.value.length;
    active.value = length ? (active.value + (event.key === 'ArrowDown' ? 1 : -1) + length) % length : 0;
    document.getElementById(`command-${active.value}`)?.scrollIntoView({ block: 'nearest' });
  } else if (event.key === 'Enter') { event.preventDefault(); select(active.value); }
}
watch(query, () => { active.value = 0; });
watch(show, async value => { if (value) { query.value = ''; active.value = 0; await nextTick(); input.value?.focus(); } });
</script>

<template>
  <NModal v-model:show="show" :auto-focus="true" class="command-modal" @after-enter="input?.focus()">
    <div class="command-panel" role="dialog" aria-modal="true" aria-label="全局命令面板" @keydown.capture="keydown">
      <div class="command-input"><NInput ref="input" v-model:value="query" placeholder="搜索模块、小游戏…" size="large" aria-label="搜索模块和小游戏"
        role="combobox" aria-controls="command-results" :aria-expanded="true" :input-props="{ 'aria-activedescendant': `command-${active}` }">
        <template #prefix><Search :size="20" /></template>
      </NInput><kbd>ESC</kbd></div>
      <div id="command-results" class="command-results" role="listbox" aria-label="搜索结果">
        <button v-for="(item, index) in results" :id="`command-${index}`" :key="item.id" role="option"
          :aria-selected="index === active" :class="{ active: index === active }" @mouseenter="active = index" @click="select(index)">
          <component :is="item.icon" :size="20" /><span>{{ item.title }}<small>{{ item.hint }}</small></span><CornerDownLeft :size="15" />
        </button>
        <p v-if="!results.length" class="empty-state">没有找到匹配的模块或小游戏</p>
      </div>
      <footer class="muted">↑ ↓ 选择 · Enter 打开 <span>{{ results.length }} 个结果</span></footer>
    </div>
  </NModal>
</template>
