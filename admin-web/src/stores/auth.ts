import { computed, ref } from 'vue';
import { defineStore } from 'pinia';
import { api, clearCredentials, hasCredentials, type Identity, type LoginResponse } from '../api/client';

export const useAuthStore = defineStore('auth', () => {
  const identity = ref<Identity | null>(null);
  const isSuperAdmin = computed(() => identity.value?.role === 'super_admin');
  let restoration: Promise<void> | undefined;

  function accept(value: Identity, key: 'dzmm-admin-token' | 'dzmm-admin-session', credential: string) {
    clearCredentials();
    sessionStorage.setItem(key, credential);
    sessionStorage.setItem('dzmm-admin-identity', JSON.stringify(value));
    identity.value = value;
  }
  function clear() { identity.value = null; clearCredentials(); }
  async function login(username: string, password: string) {
    const result = await api<LoginResponse>('/api/auth/login', { method: 'POST', body: { username, password }, anonymous: true });
    const { session_token, ...value } = result;
    accept(value, 'dzmm-admin-session', session_token);
  }
  async function loginWithToken(token: string) {
    const value = await api<Identity>('/api/auth/me', { token });
    accept(value, 'dzmm-admin-token', token);
  }
  async function restore() {
    if (identity.value || !hasCredentials()) return;
    restoration ??= api<Identity>('/api/auth/me').then(value => {
      identity.value = value;
      sessionStorage.setItem('dzmm-admin-identity', JSON.stringify(value));
    }).finally(() => { restoration = undefined; });
    await restoration;
  }
  async function logout() {
    try { await api<void>('/api/auth/logout', { method: 'POST' }); }
    finally { clear(); }
  }
  return { identity, isSuperAdmin, login, loginWithToken, restore, logout, clear };
});
