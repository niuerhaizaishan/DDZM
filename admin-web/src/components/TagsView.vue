<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router';
import { NDropdown } from 'naive-ui';
import { X, Pin, RotateCw, MoreHorizontal } from 'lucide-vue-next';
import { useTabsStore } from '../stores/tabs';
const route = useRoute();
const router = useRouter();
const store = useTabsStore();
const options = [
  { label: '刷新当前页', key: 'refresh' }, { label: '关闭当前页', key: 'close' },
  { label: '关闭其他页', key: 'others' }, { label: '关闭全部页', key: 'all' },
];
function close(path: string) { void router.push(store.close(path, route.path)); }
function action(key: string) {
  if (key === 'refresh') store.refresh(route.path);
  else if (key === 'close') close(route.path);
  else if (key === 'others') store.closeOthers(route.path);
  else { store.closeAll(); void router.push('/overview'); }
}
</script>

<template>
  <div class="tags-bar">
    <nav class="tags-scroll" aria-label="已打开的页面">
      <div v-for="tab in store.tabs" :key="tab.path" class="page-tag" :class="{ active: route.path === tab.path }">
        <RouterLink :to="tab.path"><Pin v-if="tab.path === '/overview'" :size="12" />{{ tab.title }}</RouterLink>
        <button v-if="tab.path !== '/overview'" :aria-label="`关闭${tab.title}`" @click="close(tab.path)"><X :size="13" /></button>
      </div>
    </nav>
    <div class="tag-actions"><button class="icon-button" aria-label="刷新当前页" @click="store.refresh(route.path)"><RotateCw :size="15" /></button>
      <NDropdown :options="options" trigger="click" @select="action"><button class="icon-button" aria-label="标签页操作"><MoreHorizontal :size="18" /></button></NDropdown>
    </div>
  </div>
</template>
