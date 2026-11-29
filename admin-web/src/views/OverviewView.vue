<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, onActivated, onDeactivated, ref } from 'vue';
import { NButton, NAlert, NEmpty, NTag, useDialog } from 'naive-ui';
import SectionCard from '../components/SectionCard.vue';
import { api } from '../api/client';
import { mutate, encode, type Lease, type GameplayList, type Gameplay } from '../api/workbench';
import { useAction, dateTime } from '../composables/workbench';
import { games } from '../router/catalog';
import { Activity, ArrowUpRight, CheckCircle2, Clock3, ListTodo, Radio, RefreshCw, ChevronRight } from 'lucide-vue-next';
import { useAuthStore } from '../stores/auth';
import { fetchStatus, fetchTodo, todoSources } from '../api/overview';
import type { OperationalStatus } from '../api/client';

const auth = useAuthStore();
const dialog = useDialog();
const { busy, error: actionError, run } = useAction();
const lease = ref<Lease | null>(null), leaseError = ref(''), gameError = ref('');
const gameplay = ref<GameplayList | null>(null);
const now = ref(Date.now()), consoleSrc = ref('');
const leaseKnown = ref(false);
const ownsLease = computed(() => Boolean(lease.value && lease.value.operator_id === (auth.isSuperAdmin ? 'super_admin' : auth.identity?.account_id)));
const remaining = computed(() => lease.value ? Math.max(0, Math.ceil((Date.parse(lease.value.expires_at) - now.value) / 1000)) : 0);
const inProgress = computed(() => status.value?.state === 'auth_in_progress');
const verificationRequired = computed(() => status.value?.state === 'auth_required' || status.value?.bot_delivery_state === 'captcha_required');
const names: Record<string, string> = { ...Object.fromEntries(games.map(g => [g.id, g.title])), memory_duel: '记忆考核对战', memory_guild: '记忆考核公会赛', random_event: '随机事件', conflict: '玩法状态冲突' };
const states: Record<string, string> = { signup: '报名中', collecting: '报数中', active: '进行中', in_progress: '进行中', awaiting_continue: '等待继续', waiting_continue: '等待继续', waiting_opponent: '等待对手', configuring: '配置队伍中', waiting_lineup: '等待选手', ready: '等待开题', showing: '题目展示中', awaiting_answer: '等待作答', answering: '作答中', waiting_round_start: '等待下一小局', waiting_series: '等待下一场', awaiting_statement: '等待发言', awaiting_responses: '等待回应', free_punishment: '自由惩罚', tipping: '打赏中', conflict: '状态冲突', awaiting_spin: '等待转盘', awaiting_pick: '等待选人', penalty_paused: '投票暂停中', timed_out: '超时待继续' };
let polling: number | undefined, ticking: number | undefined;
let lastRefresh = 0;
let active = false;
let loginController: AbortController | undefined;
async function openConsole() {
  if (!leaseKnown.value || !ownsLease.value || !inProgress.value || consoleSrc.value) return;
  await api<void>('/api/session', { method: 'POST', signal: loginController?.signal });
  if (active && ownsLease.value && inProgress.value) consoleSrc.value = '/login-console/';
}
function reconcileConsole() {
  if (!inProgress.value || !ownsLease.value || !leaseKnown.value) consoleSrc.value = '';
}
async function loginAction(action: 'start' | 'finish' | 'cancel') {
  await run(async () => {
    loginController?.abort(); loginController = new AbortController();
    const signal = loginController.signal;
    await mutate(`/api/login/${action}`, 'POST');
    if (action !== 'start') consoleSrc.value = '';
    await refresh();
    if (action === 'start') {
      for (let attempt = 0; attempt < 24 && active && !signal.aborted; attempt++) {
        if (inProgress.value && ownsLease.value) { await openConsole(); return; }
        await new Promise<void>(resolve => {
          const cancel = () => { clearTimeout(id); resolve(); };
          const id = window.setTimeout(() => { signal.removeEventListener('abort', cancel); resolve(); }, 500);
          signal.addEventListener('abort', cancel, { once: true });
        });
        if (!signal.aborted) await refresh();
      }
      if (active && !signal.aborted) throw new Error('登录桌面启动超时，请刷新后重试');
    }
  }, '操作指令已提交');
}
function restart() {
  dialog.warning({ title: '重启浏览器', content: '确认重启浏览器？浏览器连接将中断，Worker 将重新连接。', positiveText: '确认重启', negativeText: '取消', onPositiveClick: () => run(async () => { await mutate('/api/worker/restart', 'POST'); await refresh(); }, '重启指令已提交') });
}
async function listener(action: 'start' | 'stop') { await run(async () => { await mutate(`/api/worker/${action}`, 'POST'); await refresh(); }, '监听指令已提交'); }
function forceEnd(item: Gameplay) {
  const version = gameplay.value?.version;
  if (version === undefined) return;
  dialog.warning({ title: '强制结束游戏', content: `确认结束「${item.group_name}」的${names[item.game_type] || item.game_type}？`, positiveText: '确认结束', negativeText: '取消', onPositiveClick: () => run(async () => {
    await mutate(`/api/gameplay/${encode(item.group_chat_id)}/${encode(item.game_type)}/${encode(item.game_id)}/force-end`, 'POST', undefined, version); await refresh();
  }, '当前游戏已结束') });
}

const status = ref<OperationalStatus | null>(null);
const error = ref('');
const loading = ref(false);
const updated = ref('');
const todos = ref(todoSources.map(source => ({ ...source, count: null as number | null, error: '' })));
let controller: AbortController | undefined;
const knownTodos = computed(() => todos.value.filter(t => t.count !== null));
const todoTotal = computed(() => knownTodos.value.reduce((sum, t) => sum + t.count!, 0));
const queueTotal = computed(() => {
  const counts = status.value?.queue_counts;
  return counts && Object.values(counts).every(n => Number.isFinite(n) && n >= 0) ? Object.values(counts).reduce((a, b) => a + b, 0) : null;
});
function heartbeat(value?: string | null) {
  if (!value) return '未知';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false });
}
function failure(cause: unknown) { return cause instanceof Error ? cause.message : '暂时无法连接服务'; }
async function refresh() {
  if (loading.value) return;
  loading.value = true; error.value = ''; leaseError.value = ''; gameError.value = '';
  todos.value.forEach(t => { t.count = null; t.error = ''; });
  controller = new AbortController();
  const signal = controller.signal;
  await Promise.allSettled([
    fetchStatus(signal).then(value => { status.value = value; }).catch(cause => { if (!signal.aborted) { status.value = null; error.value = failure(cause); } }),
    api<Lease | null>('/api/login/lease', { signal }).then(value => { lease.value = value; leaseKnown.value = true; }).catch(cause => { if (!signal.aborted) { leaseKnown.value = false; leaseError.value = failure(cause); } }),
    api<GameplayList>('/api/gameplay/current', { signal }).then(value => { gameplay.value = value; }).catch(cause => { if (!signal.aborted) gameError.value = failure(cause); }),
    ...todos.value.map(async item => {
      try { item.count = await fetchTodo(item, signal); }
      catch (cause) { if (!signal.aborted) item.error = failure(cause); }
    }),
  ]);
  reconcileConsole();
  if (!signal.aborted && leaseKnown.value && inProgress.value && ownsLease.value && !consoleSrc.value && !busy.value) {
    try { await openConsole(); } catch (cause) { actionError.value = failure(cause); }
  }
  if (!signal.aborted) { lastRefresh = Date.now(); updated.value = new Date().toLocaleTimeString('zh-CN', { hour12: false }); loading.value = false; }
}
function start() {
  if (active) return;
  active = true;
  if (!status.value || Date.now() - lastRefresh >= 10000) void refresh();
  polling = window.setInterval(() => void refresh(), 10000);
  ticking = window.setInterval(() => { now.value = Date.now(); }, 1000);
}
function stop() {
  active = false; clearInterval(polling); clearInterval(ticking); controller?.abort(); loginController?.abort(); loading.value = false; consoleSrc.value = '';
}
onMounted(start); onActivated(start); onDeactivated(stop); onBeforeUnmount(stop);
</script>

<template>
  <div class="page overview-page">
    <header class="page-heading"><div><p class="eyebrow">WORKSPACE / OVERVIEW</p><h1>运行概览</h1><p class="muted">{{ auth.identity?.username }}，欢迎回来。这里是当前服务状态与待办事项。</p></div>
      <NButton :loading="loading" @click="refresh"><template #icon><RefreshCw :size="16" /></template>刷新数据</NButton>
    </header>
    <NAlert v-if="error" type="warning" title="运行状态暂不可用" :show-icon="true">{{ error }}</NAlert>
    <NAlert v-if="actionError" type="error" closable @close="actionError = ''">{{ actionError }}</NAlert>
    <section class="metric-grid" aria-label="服务指标">
      <article class="metric-card"><div class="metric-label">核心运行状态<span class="metric-icon indigo"><Activity :size="20" /></span></div><strong>{{ loading ? '读取中' : status?.state || '未知' }}</strong><span class="metric-detail"><span class="status-dot" :class="{ unknown: !status?.state }" />核心服务实时响应</span></article>
      <article class="metric-card"><div class="metric-label">群消息监听<span class="metric-icon green"><Radio :size="20" /></span></div><strong>{{ status?.listening === true ? '监听中' : status?.listening === false ? '已暂停' : '未知' }}</strong><span class="metric-detail">期望状态：{{ status?.listening_desired === true ? '开启' : status?.listening_desired === false ? '关闭' : '未知' }}</span></article>
      <article class="metric-card"><div class="metric-label">队列任务<span class="metric-icon amber"><Clock3 :size="20" /></span></div><strong>{{ queueTotal ?? '未知' }}<small v-if="queueTotal !== null">项</small></strong><span class="metric-detail">来自服务端 queue_counts</span></article>
      <article class="metric-card"><div class="metric-label">待处理事项<span class="metric-icon rose"><ListTodo :size="20" /></span></div><strong>{{ loading ? '读取中' : knownTodos.length === todos.length ? todoTotal : '未知' }}<small v-if="!loading && knownTodos.length === todos.length">项</small></strong><span class="metric-detail">{{ knownTodos.length === todos.length ? '5 类审批与审核汇总' : `${knownTodos.length}/5 类已读取，已知 ${todoTotal} 项` }}</span></article>
    </section>
    <div class="overview-columns">
      <section class="surface todo-panel"><header class="section-heading"><div><h2>待办工作台</h2><p class="muted">逐项核对，让重要的事情及时推进。</p></div><span class="subtle-tag">{{ loading ? '读取中' : '实时数据' }}</span></header>
        <RouterLink v-for="(item, index) in todos" :key="item.endpoint" :to="item.path" class="todo-row" :data-todo="index">
          <span class="todo-number">0{{ index + 1 }}</span><span class="todo-copy"><strong>{{ item.title }}</strong><small v-if="item.error" class="error-text" :title="item.error">读取失败 · {{ item.error }}</small><small v-else>{{ item.count === 0 ? '当前没有待处理记录' : '前往对应模块处理' }}</small></span><span class="todo-count" :class="{ unknown: item.count === null }">{{ loading && item.count === null ? '…' : item.count ?? '未知' }}</span><ChevronRight :size="16" />
        </RouterLink>
      </section>
      <div class="overview-side">
        <section class="surface"><header class="section-heading"><h2>服务信息</h2><CheckCircle2 :size="18" class="muted" /></header><dl class="service-facts"><div><dt>最近心跳</dt><dd>{{ heartbeat(status?.last_heartbeat) }}</dd></div><div><dt>机器人投递</dt><dd>{{ status?.bot_delivery_state || '未知' }}</dd></div><div><dt>本次读取</dt><dd>{{ updated || '尚未完成' }}</dd></div></dl><NAlert v-if="status?.bot_delivery_error" type="warning" :show-icon="false">{{ status.bot_delivery_error }}</NAlert></section>
        <section class="quick-panel"><span class="quick-icon"><Activity :size="22" /></span><h2>从一个小行动开始</h2><p>查看玩法配置、管理群聊，或进入小游戏中心。</p><RouterLink to="/games">打开小游戏中心<ArrowUpRight :size="17" /></RouterLink></section>
      </div>
    </div>
    <SectionCard title="当前进行中多人游戏" description="仅展示公开进度与参与者，不展示底牌和私密数字。">
      <template #actions><NTag size="small" :bordered="false">{{ gameplay?.items.length ?? '—' }} 场进行中</NTag></template>
      <NAlert v-if="gameError" type="warning">{{ gameError }}</NAlert>
      <div v-else-if="gameplay?.items.length" class="workbench-columns">
        <article v-for="item in gameplay.items" :key="`${item.group_chat_id}:${item.game_type}:${item.game_id}`" class="record-card">
          <div class="record-line"><div><h3>{{ names[item.game_type] || item.game_type }}</h3><span class="record-sub">{{ item.group_name }}</span></div><NTag size="small" type="info">{{ states[item.state] || item.state }}</NTag></div>
          <p class="record-sub">{{ item.participants.length }} 人 · {{ item.participants.map(p => p.display_name).join('、') || '暂无参与者' }}</p>
          <p v-if="item.game_type === 'number_bomb'" class="record-sub">第 {{ item.round_number ?? 0 }} / {{ item.maximum_rounds || '不限' }} 轮</p>
          <p class="record-sub">阶段截止：{{ dateTime(item.tipping_deadline || item.signup_deadline || item.action_deadline || item.next_reminder_at) }}</p>
          <p v-if="item.state === 'tipping'" class="record-sub">已打赏 {{ item.tip_total ?? 0 }} 摸鱼币</p>
          <NButton size="small" type="error" secondary :disabled="busy || !!gameError" @click="forceEnd(item)">强制结束</NButton>
        </article>
      </div><NEmpty v-else-if="gameplay" description="当前没有进行中的多人游戏" /><p v-else class="muted">正在读取游戏状态…</p>
    </SectionCard>
    <SectionCard title="安全人工登录" description="通过隔离桌面完成验证，再交回常驻 Worker。">
      <div class="steps-grid">
        <div class="login-step" :class="{ active: verificationRequired && !inProgress }"><b>1 · 启动登录</b><span class="record-sub">需要验证时申请操作租约</span></div>
        <div class="login-step" :class="{ active: inProgress }"><b>2 · 完成验证</b><span class="record-sub">在下方隔离桌面中操作</span></div>
        <div class="login-step" :class="{ active: status?.state === 'ready' && !verificationRequired }"><b>3 · 确认完成</b><span class="record-sub">完成后恢复常驻浏览器</span></div>
      </div>
      <NAlert v-if="leaseError" type="warning">租约读取失败：{{ leaseError }}</NAlert>
      <p v-else class="record-sub" data-login-lease>{{ lease ? `当前由 ${lease.operator_name} 操作，剩余 ${remaining} 秒。${ownsLease ? '你可完成或终止本次登录。' : '任何管理员均可终止本次登录。'}` : '当前没有人工登录操作。' }}</p>
      <div class="action-row">
        <NButton type="primary" :disabled="busy || !leaseKnown || !verificationRequired || !!lease" @click="loginAction('start')">启动人工登录</NButton>
        <NButton :disabled="busy || !leaseKnown || !inProgress || !ownsLease" @click="run(openConsole)">打开隔离桌面</NButton>
        <NButton :disabled="busy || !leaseKnown || !inProgress || !ownsLease" @click="loginAction('finish')">我已完成验证</NButton>
        <NButton type="error" secondary :disabled="busy || !leaseKnown || !lease" @click="loginAction('cancel')">终止本次登录</NButton>
      </div>
      <iframe v-if="consoleSrc" :src="consoleSrc" title="安全人工登录隔离桌面" class="login-console" referrerpolicy="same-origin" />
    </SectionCard>
    <SectionCard title="浏览器与消息监听" description="操作提交后等待 Worker 心跳确认。">
      <div class="action-row"><NButton :disabled="busy || !status || inProgress" @click="restart">重启浏览器</NButton><NButton :disabled="busy || status?.listening_desired !== false" @click="listener('start')">开启消息监听</NButton><NButton :disabled="busy || status?.listening_desired !== true" @click="listener('stop')">暂停消息监听</NButton></div>
    </SectionCard>
  </div>
</template>
