<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue';
import { NConfigProvider, NMessageProvider, NDialogProvider, darkTheme, zhCN, dateZhCN } from 'naive-ui';
import { useThemeStore } from './stores/theme';
import { useAuthStore } from './stores/auth';
import { useTabsStore } from './stores/tabs';
import { router } from './router';
import ApiFeedback from './components/ApiFeedback.vue';

const theme = useThemeStore();
function unauthorized() {
  useAuthStore().clear();
  useTabsStore().closeAll();
  if (router.currentRoute.value.name !== 'login') {
    void router.replace({ name: 'login', query: { redirect: router.currentRoute.value.fullPath } });
  }
}
onMounted(() => window.addEventListener('admin:unauthorized', unauthorized));
onBeforeUnmount(() => window.removeEventListener('admin:unauthorized', unauthorized));
</script>

<template>
  <NConfigProvider :theme="theme.dark ? darkTheme : null" :theme-overrides="theme.overrides" :locale="zhCN" :date-locale="dateZhCN">
    <NMessageProvider><NDialogProvider><ApiFeedback /><RouterView /></NDialogProvider></NMessageProvider>
  </NConfigProvider>
</template>
