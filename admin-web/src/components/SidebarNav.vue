<script setup lang="ts">
import { computed, ref } from 'vue';
import { useRoute } from 'vue-router';
import { ChevronDown } from 'lucide-vue-next';
import { groups, modules } from '../router/catalog';
import { useAuthStore } from '../stores/auth';

defineProps<{ collapsed?: boolean }>();
const emit = defineEmits<{ navigate: [] }>();
const route = useRoute();
const auth = useAuthStore();
const folded = ref<string[]>([]);
const visible = computed(() => modules.filter(m => !m.superOnly || auth.isSuperAdmin));
function toggle(group: string) {
  folded.value = folded.value.includes(group) ? folded.value.filter(g => g !== group) : [...folded.value, group];
}
</script>

<template>
  <nav class="sidebar-nav" aria-label="管理菜单" :class="{ 'icon-nav': collapsed }">
    <section v-for="group in groups" :key="group" class="nav-group">
      <button v-if="!collapsed" class="group-toggle" :aria-expanded="!folded.includes(group)" @click="toggle(group)">
        <span>{{ group }}</span><ChevronDown :size="13" :class="{ rotated: folded.includes(group) }" />
      </button>
      <div v-if="collapsed || !folded.includes(group)">
        <RouterLink v-for="item in visible.filter(m => m.group === group)" :key="item.path" :to="item.path"
          class="nav-link" :class="{ selected: route.path === item.path || item.path === '/games' && route.path.startsWith('/games/') }" :title="collapsed ? `${item.group} · ${item.title}` : undefined"
          :aria-label="item.title" @click="emit('navigate')">
          <component :is="item.icon" :size="18" :stroke-width="1.7" />
          <span v-if="!collapsed">{{ item.title }}</span>
        </RouterLink>
      </div>
    </section>
  </nav>
</template>
