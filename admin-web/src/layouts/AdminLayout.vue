<script setup lang="ts">
import { computed, defineComponent, h, onBeforeUnmount, onMounted, ref, watch, type Component, type VNode } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { NDrawer, NDropdown, useMessage } from 'naive-ui';
import { PanelLeftClose, PanelLeftOpen, Menu, Search, Sun, Moon, Settings2, ChevronRight, ChevronDown, Command, ShieldCheck } from 'lucide-vue-next';
import SidebarNav from '../components/SidebarNav.vue';
import TagsView from '../components/TagsView.vue';
import ThemeDrawer from '../components/ThemeDrawer.vue';
import CommandPalette from '../components/CommandPalette.vue';
import { useAuthStore } from '../stores/auth';
import { useThemeStore } from '../stores/theme';
import { useTabsStore } from '../stores/tabs';

const auth = useAuthStore();
const theme = useThemeStore();
const tabs = useTabsStore();
const route = useRoute();
const router = useRouter();
const message = useMessage();
const collapsed = ref(false);
const mobile = ref(window.innerWidth < 768);
const mobileOpen = ref(false);
const themeOpen = ref(false);
const commandOpen = ref(false);
const userOptions = [{ label: '退出登录', key: 'logout' }];
function cacheName(path: string) { return `Page_${path.replace(/\W/g, '_')}_${tabs.revisions[path] || 0}`; }
const cacheKeys = computed(() => tabs.tabs.map(tab => cacheName(tab.path)));
// Include names are unique per route/revision, allowing close and refresh to evict cached views.
const wrappers = new Map<string, Component>();
function cached(component: VNode, path: string) {
  const key = cacheName(path);
  if (!wrappers.has(key)) wrappers.set(key, defineComponent({ name: key, setup: () => () => h(component.type as Component, component.props) }));
  for (const name of wrappers.keys()) if (!cacheKeys.value.includes(name)) wrappers.delete(name);
  return wrappers.get(key)!;
}
watch(() => route.path, () => {
  if (route.meta.title) tabs.open({ path: route.path, title: String(route.meta.title) });
  mobileOpen.value = false;
}, { immediate: true });
function resize() { mobile.value = window.innerWidth < 768; if (!mobile.value) mobileOpen.value = false; }
function keydown(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); commandOpen.value = !commandOpen.value; }
}
async function logout() {
  try { await auth.logout(); }
  catch { message.warning('本地会话已清除，服务端退出请求未完成。'); }
  finally { tabs.closeAll(); await router.replace('/login'); }
}
onMounted(() => { window.addEventListener('resize', resize); window.addEventListener('keydown', keydown); });
onBeforeUnmount(() => { window.removeEventListener('resize', resize); window.removeEventListener('keydown', keydown); });
</script>

<template>
  <div class="admin-shell" :class="{ 'sidebar-collapsed': collapsed }">
    <aside v-if="!mobile" class="desktop-sidebar">
      <RouterLink to="/overview" class="brand" aria-label="DZMM 管理控制台首页"><span class="brand-symbol">D<span>·</span></span>
        <span v-if="!collapsed" class="brand-copy">DZMM<small>管理控制台</small></span>
      </RouterLink>
      <SidebarNav :collapsed="collapsed" />
      <div class="sidebar-footer"><span class="status-dot" /><span v-if="!collapsed">管理工作台 <span class="phase-label">V2</span></span></div>
    </aside>
    <div class="workspace">
      <header class="topbar">
        <div class="topbar-left">
          <button class="icon-button" :aria-label="mobile ? '打开导航菜单' : collapsed ? '展开侧边栏' : '折叠侧边栏'"
            @click="mobile ? mobileOpen = true : collapsed = !collapsed">
            <Menu v-if="mobile" :size="21" /><PanelLeftOpen v-else-if="collapsed" :size="20" /><PanelLeftClose v-else :size="20" />
          </button>
          <nav class="breadcrumbs" aria-label="面包屑"><span>{{ route.meta.group }}</span><ChevronRight :size="13" /><strong>{{ route.meta.title }}</strong></nav>
        </div>
        <div class="topbar-right">
          <button class="search-trigger" aria-label="全局搜索 Ctrl+K" @click="commandOpen = true"><Search :size="16" /><span>搜索模块与小游戏</span><kbd>Ctrl K</kbd></button>
          <button class="icon-button" aria-label="主题配置" @click="themeOpen = true"><Settings2 :size="19" /></button>
          <button class="icon-button" :aria-label="theme.dark ? '切换浅色模式' : '切换深色模式'" @click="theme.dark = !theme.dark"><Sun v-if="theme.dark" :size="19" /><Moon v-else :size="19" /></button>
          <span class="topbar-divider" />
          <NDropdown trigger="click" :options="userOptions" @select="logout"><button class="identity-button" aria-label="当前管理员与退出登录">
            <span class="avatar"><ShieldCheck :size="18" /></span><span class="identity-copy">{{ auth.identity?.username }}<small>{{ auth.isSuperAdmin ? '超级管理员' : '管理员' }}</small></span><ChevronDown :size="13" />
          </button></NDropdown>
        </div>
      </header>
      <TagsView v-if="theme.tags" />
      <main id="main-content" class="main-content">
        <RouterView v-slot="{ Component, route: pageRoute }">
          <KeepAlive :include="cacheKeys"><component :is="cached(Component, pageRoute.path)" v-if="Component" :key="`${pageRoute.path}:${tabs.revisions[pageRoute.path] || 0}`" /></KeepAlive>
        </RouterView>
      </main>
      <footer class="workspace-footer"><span>DZMM 管理控制台</span><span class="footer-shortcut"><Command :size="12" /> Ctrl K 快速跳转</span><span>Phase 3</span></footer>
    </div>
    <NDrawer v-model:show="mobileOpen" placement="left" :width="272" :auto-focus="true" aria-label="移动端导航">
      <div class="mobile-sidebar"><RouterLink to="/overview" class="brand" @click="mobileOpen = false"><span class="brand-symbol">D<span>·</span></span><span class="brand-copy">DZMM<small>管理控制台</small></span></RouterLink><SidebarNav @navigate="mobileOpen = false" /></div>
    </NDrawer>
    <ThemeDrawer v-model:show="themeOpen" /><CommandPalette v-model:show="commandOpen" />
  </div>
</template>
