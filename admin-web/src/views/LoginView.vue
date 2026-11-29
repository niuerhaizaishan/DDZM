<script setup lang="ts">
import { ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { NInput, NButton, NTabs, NTab, NAlert } from 'naive-ui';
import { ArrowRight, ShieldCheck, Sun, Moon, UserRound, LockKeyhole } from 'lucide-vue-next';
import { useAuthStore } from '../stores/auth';
import { useThemeStore } from '../stores/theme';
const auth = useAuthStore();
const theme = useThemeStore();
const route = useRoute();
const router = useRouter();
const mode = ref('account');
const username = ref('');
const password = ref('');
const token = ref('');
const busy = ref(false);
const error = ref(route.query.reason === 'verify' ? '无法验证当前会话，请检查服务连接或重新登录。' : '');
async function submit() {
  if (busy.value) return;
  busy.value = true; error.value = '';
  try {
    if (mode.value === 'account') await auth.login(username.value.trim(), password.value);
    else await auth.loginWithToken(token.value.trim());
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/overview';
    await router.replace(redirect.startsWith('/') && !redirect.startsWith('//') && redirect !== '/login' ? redirect : '/overview');
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '登录失败，请重试'; }
  finally { busy.value = false; password.value = ''; token.value = ''; }
}
</script>

<template>
  <div class="login-page">
    <header class="login-header"><span class="login-wordmark">DZMM<span>管理控制台</span></span><button class="icon-button" aria-label="切换外观模式" @click="theme.dark = !theme.dark"><Sun v-if="theme.dark" :size="20" /><Moon v-else :size="20" /></button></header>
    <main class="login-card">
      <div class="login-emblem"><ShieldCheck :size="28" :stroke-width="1.6" /></div>
      <p class="eyebrow">DZMM WORKSPACE</p><h1>欢迎回来</h1><p class="login-intro">登录，开始今天的管理工作。</p>
      <NTabs v-model:value="mode" role="tablist" aria-label="登录方式" type="line" justify-content="space-evenly" @update:value="error = ''"
        @keydown.left.prevent="mode = 'account'" @keydown.right.prevent="mode = 'token'">
        <NTab id="login-account" name="account" role="tab" :aria-selected="mode === 'account'" :tabindex="mode === 'account' ? 0 : -1" @keydown.enter.prevent="mode = 'account'" @keydown.space.prevent="mode = 'account'">管理员账号</NTab>
        <NTab id="login-token" name="token" role="tab" :aria-selected="mode === 'token'" :tabindex="mode === 'token' ? 0 : -1" @keydown.enter.prevent="mode = 'token'" @keydown.space.prevent="mode = 'token'">超级管理员 Token</NTab>
      </NTabs>
      <form class="login-form" role="tabpanel" :aria-labelledby="`login-${mode}`" @submit.prevent="submit">
        <template v-if="mode === 'account'">
          <label for="username">管理员账号</label><NInput v-model:value="username" :input-props="{ id: 'username', required: true, autocomplete: 'username' }" placeholder="输入管理员账号" size="large"><template #prefix><UserRound :size="17" /></template></NInput>
          <label for="password">登录密码</label><NInput v-model:value="password" type="password" show-password-on="click" :input-props="{ id: 'password', required: true, autocomplete: 'current-password' }" placeholder="输入登录密码" size="large"><template #prefix><LockKeyhole :size="17" /></template></NInput>
        </template>
        <template v-else><label for="token">超级管理员 Token</label><NInput v-model:value="token" type="password" show-password-on="click" :input-props="{ id: 'token', required: true, autocomplete: 'off' }" placeholder="输入管理员 Token" size="large"><template #prefix><LockKeyhole :size="17" /></template></NInput><p class="field-hint">使用现有管理服务的超级管理员凭据。</p></template>
        <NAlert v-if="error" type="error" :show-icon="false" role="alert">{{ error }}</NAlert>
        <NButton type="primary" size="large" attr-type="submit" block :loading="busy" :disabled="busy">登录控制台<template #icon><ArrowRight :size="18" /></template></NButton>
      </form>
      <p class="login-note"><ShieldCheck :size="13" />使用现有 DZMM 管理员身份安全登录</p>
    </main>
    <footer class="login-footer">DZMM · 让每一天的运营井然有序</footer>
  </div>
</template>
