<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { NAlert, NButton, NDataTable, NEmpty, NSelect, NProgress, NSpin, type DataTableColumns } from 'naive-ui';
import { RefreshCw } from 'lucide-vue-next';
import PageHeader from '../components/PageHeader.vue';
import SectionCard from '../components/SectionCard.vue';
import ReportChart from '../components/ReportChart.vue';
import { api } from '../api/client';
import type { GroupList, OperationsReport, ReportDay, ReportKey } from '../api/workbench';
import { dateTime, failure, number } from '../composables/workbench';
const report = ref<OperationsReport | null>(null), groups = ref<GroupList['items']>([]);
const days = ref(7), group = ref(''), loading = ref(false), error = ref(''), groupError = ref('');
let controller: AbortController | undefined;
const groupController = new AbortController();
const groupOptions = computed(() => [{ label: '全公司', value: '' }, ...groups.value.map(g => ({ label: g.name, value: g.id }))]);
const dayOptions = [{ label: '近 7 天', value: 7 }, { label: '近 30 天', value: 30 }];
async function load() {
  controller?.abort(); const request = new AbortController(); controller = request;
  loading.value = true; error.value = '';
  try {
    const query = new URLSearchParams({ days: String(days.value) });
    if (group.value) query.set('group_chat_id', group.value);
    const value = await api<OperationsReport>(`/api/reports/operations?${query}`, { signal: request.signal });
    if (!request.signal.aborted) report.value = value;
  } catch (e) { if (!request.signal.aborted) error.value = failure(e); }
  finally { if (!request.signal.aborted) loading.value = false; }
}
const total = (key: ReportKey) => report.value?.days.reduce((sum, day) => sum + (day[key] ?? 0), 0) ?? 0;
const labels = computed(() => report.value?.days.map(d => d.date.slice(5)) || []);
const activity = computed<[ReportKey, string][]>(() => [['active', '日活跃'], ['chat', '群发言'], ['games', '游戏'], ['events', '随机事件'], ...(report.value?.company ? [['checkins', '打卡'] as [ReportKey, string]] : [])]);
const referrals = computed<[ReportKey, string][]>(() => [['linked_joins', '链接入群'], ['attributed', '识别邀请人'], ['referral_payments', '津贴到账'], ...(report.value?.company ? [['new_employees', '新入职'] as [ReportKey, string]] : [])]);
const economy: [ReportKey, string][] = [['issued', '系统发放'], ['recovered', '系统回收']];
const series = (keys: [ReportKey, string][]) => keys.map(([key, name]) => ({ name, data: report.value?.days.map(d => d[key] ?? 0) || [] }));
const columns = computed<DataTableColumns<ReportDay>>(() => [{ title: '北京时间', key: 'date', width: 120, fixed: 'left' }, ...[...activity.value, ...referrals.value, ['referral_coins', '拉新津贴'], ['event_signups', '报名人次'], ['event_qualified', '达标人次'], ['event_completions', '领奖人次'], ...(report.value?.company ? economy : [])].map(([key, title]) => ({ key: key!, title: title!, width: 110, render: (row: ReportDay) => number(row[key as ReportKey]) }))]);
const maxPlayers = computed(() => Math.max(1, ...report.value?.games.map(g => g.players) || []));
const allowanceLabels: Record<string, string> = { dept_checkin: '打卡', dept_event: '演出', dept_game_host: '开局', dept_game_play: '游戏参与', dept_chat: '群聊', dept_referral: '拉新', dept_dark_market: '暗网成交', dept_submission: '投稿', dept_fine: '罚款抽成' };
const workerLabels: Record<string, string> = { ready: '已登录', auth_required: '待验证', auth_in_progress: '验证中' };
const deliveryLabels: Record<string, string> = { ready: '正常', captcha_required: '需要验证', unconfigured: '未配置' };
const seconds = (v: number | null) => v == null ? '—' : `${number(v)} 秒`;
watch([days, group], load);
onMounted(() => { void load(); void api<GroupList>('/api/group-chats', { signal: groupController.signal }).then(v => { groups.value = v.items; }).catch(e => { if (!groupController.signal.aborted) groupError.value = failure(e); }); });
onBeforeUnmount(() => { controller?.abort(); groupController.abort(); });
</script>
<template>
  <div class="page reports-page">
    <PageHeader title="运营报表" eyebrow="WORKSPACE / REPORTS" description="按北京时间汇总活跃、拉新、玩法与摸鱼币流向。"><NButton :loading="loading" @click="load"><template #icon><RefreshCw :size="16" /></template>刷新报表</NButton></PageHeader>
    <div class="filter-row"><NSelect v-model:value="group" aria-label="统计范围" :options="groupOptions" :disabled="!!groupError" /><NSelect v-model:value="days" aria-label="日期范围" :options="dayOptions" /></div>
    <NAlert v-if="groupError" type="warning">群聊范围读取失败：{{ groupError }}</NAlert>
    <NAlert v-if="error" type="error" title="报表读取失败">{{ error }}<NButton text @click="load">重新读取</NButton></NAlert>
    <NSpin v-if="loading" description="正在读取报表" />
    <template v-else-if="report && !error">
      <p class="record-sub">{{ report.days[0]?.date }} 至 {{ report.days.at(-1)?.date }} · 更新于 {{ dateTime(report.generated_at) }}</p>
      <section class="metric-grid" aria-label="运营摘要">
        <article class="metric-card"><div class="metric-label">今日日活</div><strong>{{ number(report.days.at(-1)?.active) }}</strong><span class="metric-detail">按员工去重 · 今日至当前</span></article>
        <article class="metric-card"><div class="metric-label">链接入群</div><strong>{{ number(total('linked_joins')) }}</strong><span class="metric-detail">所选日期内的邀请链接入群</span></article>
        <article class="metric-card"><div class="metric-label">拉新津贴</div><strong>{{ number(total('referral_coins')) }}</strong><span class="metric-detail">摸鱼币 · {{ total('referral_payments') }} 笔</span></article>
        <article class="metric-card"><div class="metric-label">随机事件领奖率</div><strong>{{ total('event_signups') ? `${(100 * total('event_completions') / total('event_signups')).toFixed(1)}%` : '—' }}</strong><span class="metric-detail">{{ total('event_signups') }} 报名 · {{ total('event_qualified') }} 达标 · {{ total('event_completions') }} 领奖</span></article>
      </section>
      <div class="chart-grid">
        <SectionCard class="wide" title="活跃趋势" description="图例可切换系列，拖动底部滑块查看日期。"><ReportChart label="活跃趋势" :labels="labels" :series="series(activity)" /></SectionCard>
        <SectionCard title="入职与拉新"><NAlert v-if="report.referral_coverage_gap" type="warning">11 月 20–24 日链接入群记录可能不完整。</NAlert><ReportChart label="入职与拉新" kind="bar" :labels="labels" :series="series(referrals)" /></SectionCard>
        <SectionCard title="游戏热度" description="内置对局及已记录的第三方轮次。"><ReportChart v-if="report.games.length" label="游戏热度" kind="bar" :labels="report.games.map(g => g.name)" :series="[{ name: '参与人数', data: report.games.map(g => g.players) }, { name: '已完成', data: report.games.map(g => g.completed) }]" /><NEmpty v-else description="这段时间没有已完成的游戏" /><div v-for="game in report.games" :key="game.name" class="ranking-row"><div class="record-line"><span>{{ game.name }}</span><span class="record-sub">{{ game.players }} 人 · {{ game.completed }} {{ game.unit }}</span></div><NProgress type="line" :percentage="100 * game.players / maxPlayers" :show-indicator="false" /></div></SectionCard>
        <SectionCard v-if="report.company" title="摸鱼币流向" :description="`净发放 ${number(total('issued') - total('recovered'))} · 其他入账 ${number(total('other_in'))} · 其他出账 ${number(total('other_out'))}`"><ReportChart label="摸鱼币流向" kind="bar" :labels="labels" :series="series(economy)" /></SectionCard>
        <SectionCard v-if="report.company" title="部门津贴"><NEmpty v-if="!report.allowances.length" description="这段时间没有津贴发放" /><div v-for="item in report.allowances" :key="item.kind" class="ranking-row"><div class="record-line"><span>{{ allowanceLabels[item.kind] || item.kind }}</span><strong>{{ number(item.amount) }} 摸鱼币</strong></div><NProgress type="line" :percentage="100 * item.amount / Math.max(1, ...report.allowances.map(a => a.amount))" :show-indicator="false" /></div></SectionCard>
        <SectionCard class="wide" title="消息通道快照" description="当前队列与近 24 小时失败统计。"><ReportChart label="消息通道快照" kind="bar" :labels="['待发送', '发送中', '近 24 小时失败']" :series="[{ name: '消息数', data: [report.health.pending, report.health.in_flight, report.health.failed_24h] }]" /><div class="health-grid"><div class="record-sub">最久等待<strong>{{ seconds(report.health.oldest_wait_seconds) }}</strong></div><div class="record-sub">最近 Worker 心跳<strong>{{ seconds(report.health.heartbeat_age_seconds) }}前</strong></div><div class="record-sub">浏览器登录<strong>{{ workerLabels[report.health.worker_state] || '未知' }}</strong></div><div class="record-sub">公司监听 / Bot 长消息<strong>{{ report.health.listening == null ? '未知' : report.health.listening ? '已开启' : '已停止' }} / {{ deliveryLabels[report.health.bot_delivery_state] || '待检测' }}</strong></div></div></SectionCard>
      </div>
      <p v-if="!report.company" class="record-sub">打卡、入职、第三方游戏与摸鱼币流水按公司统计，请选择全公司查看。</p>
      <SectionCard title="逐日明细"><NDataTable :columns="columns" :data="[...report.days].reverse()" :scroll-x="120 + (columns.length - 1) * 110" :pagination="{ pageSize: 10 }" size="small" :bordered="false" /></SectionCard>
    </template>
  </div>
</template>
