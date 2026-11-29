<script setup lang="ts">
import { computed, onBeforeUnmount, onDeactivated, ref, watch } from 'vue';
import { NAlert, NButton, NDrawer, NDrawerContent, NEmpty, NInput, NSelect, NSpin, NSwitch, NTabs, NTab, NTag, useDialog } from 'naive-ui';
import ListPager from './ListPager.vue';
import { api } from '../api/client';
import { encode, mutate, impressionCategories, type Employee, type GroupList, type Ledger, type Page, type GroupMessage, type Profile, type ImageTask, type Memory, type Impression } from '../api/workbench';
import { dateTime, employeeNo, failure, number, useAction, useMobile } from '../composables/workbench';
import { useAuthStore } from '../stores/auth';
import { games } from '../router/catalog';
interface Honors { user_id: string; equipped: string | null; history_counts: Record<string, number>; items: { name: string; expires_at: string | null; total_wins: number }[] }
interface HonorEntry {
  name: string; source?: string; week_start?: string; score?: number; active?: boolean;
  season_code?: string; revoked_at?: string; expires_at?: string; valid_from?: string;
  source_details?: { actor?: string; reason?: string; rank?: string; revoked_by?: string; revoke_reason?: string };
  season_info?: { closing_rank?: string; qualification_note?: string; status?: string; customized?: boolean; customized_at?: string; original_name?: string };
}
interface HonorHistory { items: HonorEntry[] }
function honorContext(item: HonorEntry) {
  if (item.source === 'weekly') return `统计周 ${item.week_start || '—'} · 成绩 ${number(item.score)} · ${item.active ? '当前有效' : '历史荣誉'}`;
  const details = item.source_details || {}, info = item.season_info || {};
  const context = [item.source === 'season' ? `${item.season_code || '—'} 赛季` : item.source === 'newcomer' ? '新手毕业' : '管理员授予', item.revoked_at ? '已撤回' : item.expires_at ? `${item.active ? '有效至' : '到期于'} ${dateTime(item.expires_at)}` : '永久', `授予于 ${dateTime(item.valid_from)}`];
  if (details.actor) context.push(`授予人 ${details.actor}`);
  if (details.reason) context.push(`授予原因 ${details.reason}`);
  if (item.source === 'season') {
    context.push(`结季职级 ${info.closing_rank || details.rank || '未知'}`, info.qualification_note || '资格待核对', ({ available: '可佩戴', not_qualified: '不可佩戴', revoked: '已撤回', pending: '尚未生效' } as Record<string, string>)[info.status || ''] || '状态待核对', info.customized ? `已修改 · ${dateTime(info.customized_at)} · 修改前 ${info.original_name || '—'}` : '未修改');
  }
  if (item.revoked_at) context.push(`撤回于 ${dateTime(item.revoked_at)}`, `撤回人 ${details.revoked_by || '—'}`, `撤回原因 ${details.revoke_reason || '—'}`);
  return context.join(' · ');
}
const props = defineProps<{ employee: Employee | null }>();
const show = defineModel<boolean>('show', { required: true });
const emit = defineEmits<{ updated: [] }>();
const mobile = useMobile(), auth = useAuthStore(), dialog = useDialog(), { busy, error, run } = useAction();
const tab = ref('basic'), loading = ref(false), readError = ref(''), honorError = ref('');
const ledger = ref<Ledger | null>(null), messages = ref<Page<GroupMessage> | null>(null), profile = ref<Profile | null>(null), profileText = ref('');
const memory = ref<Memory | null>(null), honors = ref<Honors | null>(null), honorHistory = ref<HonorHistory | null>(null);
const groups = ref<GroupList['items']>([]), version = ref<number>(), ledgerPage = ref(1), messagePage = ref(1), messageGroup = ref('');
const uploadTask = ref<ImageTask | null>(null), fileInput = ref<HTMLInputElement>();
const impression = ref({ id: '', category: 'expression_style', content: '', pinned: true });
const categoryOptions = impressionCategories.map(([value, label]) => ({ value, label }));
const groupOptions = computed(() => [{ label: '全部群聊', value: '' }, ...groups.value.map(g => ({ value: g.id, label: g.name }))]);
const base = computed(() => `/api/game/users/${encode(props.employee?.platform_id || '')}`);
const activityLabel = (type: string) => games.find(g => g.id === type)?.title || ({ checkin: '打卡', chat: '群聊', random_event: '随机事件' } as Record<string, string>)[type] || type;
let controller: AbortController | undefined, imageController: AbortController | undefined, honorController: AbortController | undefined, imageTimer: number | undefined;
let generation = 0;
function stopImage() { clearTimeout(imageTimer); imageController?.abort(); imageController = undefined; }
function stop() { ++generation; controller?.abort(); honorController?.abort(); stopImage(); loading.value = false; }
async function refreshHonors() {
  await run(async () => { honorController?.abort(); honorController = new AbortController(); await loadHonors(base.value, honorController.signal); });
}
async function loadHonors(path: string, signal: AbortSignal) {
  honorError.value = ''; honors.value = null; honorHistory.value = null;
  try {
    const value = await api<Honors>(`${path}/honors`, { signal });
    if (signal.aborted) return;
    honors.value = value;
    honorHistory.value = await api<HonorHistory>(`/api/game/honors/history?user_id=${encode(value.user_id)}&page_size=20`, { signal });
  } catch (e) { if (!signal.aborted) honorError.value = failure(e); }
}
async function loadTab() {
  controller?.abort(); honorController?.abort(); controller = new AbortController(); const signal = controller.signal, request = ++generation, path = base.value;
  if (!show.value || !props.employee) return;
  loading.value = true; readError.value = ''; error.value = '';
  try {
    if (tab.value === 'balance') {
      const value = await api<Ledger>(`${path}/balance-transactions?page=${ledgerPage.value}&page_size=20`, { signal });
      if (!signal.aborted) ledger.value = value;
    } else if (tab.value === 'messages') {
      const query = new URLSearchParams({ page: String(messagePage.value), page_size: '20' }); if (messageGroup.value) query.set('group_chat_id', messageGroup.value);
      const [value, groupList] = await Promise.all([api<Page<GroupMessage>>(`${path}/group-messages?${query}`, { signal }), api<GroupList>('/api/group-chats', { signal })]);
      if (!signal.aborted) { messages.value = value; groups.value = groupList.items; }
    } else if (tab.value === 'profile') {
      const honorRequest = loadHonors(path, signal);
      try { const value = await api<Profile>(`${path}/profile`, { signal }); if (!signal.aborted) { profile.value = value; profileText.value = value.profile_text; uploadTask.value = value.latest_upload; if (value.latest_upload && ['pending', 'processing'].includes(value.latest_upload.status)) void pollImage(value.latest_upload.id, path); } }
      finally { await honorRequest; }
    } else if (tab.value === 'memory') {
      const [value, groupList] = await Promise.all([api<Memory>(`${path}/ai-memory`, { signal }), api<GroupList>('/api/group-chats', { signal })]);
      if (!signal.aborted) { memory.value = value; version.value = groupList.version; }
    }
  } catch (e) { if (!signal.aborted) readError.value = failure(e); }
  finally { if (request === generation) loading.value = false; }
}
async function pollImage(id: string, path: string) {
  stopImage(); imageController = new AbortController(); const signal = imageController.signal;
  try {
    const task = await api<ImageTask>(`/api/game/profile-image-uploads/${encode(id)}`, { signal });
    if (!show.value || path !== base.value || signal.aborted) return;
    uploadTask.value = task;
    if (['pending', 'processing'].includes(task.status)) imageTimer = window.setTimeout(() => void pollImage(id, path), 1500);
    else if (task.status === 'completed') profile.value = await api<Profile>(`${path}/profile`, { signal });
  } catch (e) { if (!signal.aborted) error.value = failure(e); }
}
async function saveProfile() { if (await run(async () => { profile.value = await api<Profile>(`${base.value}/profile`, { method: 'PUT', body: { profile_text: profileText.value } }); }, '员工档案已保存')) emit('updated'); }
async function upload(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]; if (!file) return;
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 10 * 1024 * 1024) { error.value = '请选择不超过 10 MB 的 JPEG、PNG 或 WebP 图片'; return; }
  const form = new FormData(); form.append('file', file); const path = base.value;
  await run(async () => { stopImage(); const task = await api<ImageTask>(`${path}/profile-image`, { method: 'POST', body: form }); uploadTask.value = task; void pollImage(task.id, path); }, '形象图已提交处理');
  if (fileInput.value) fileInput.value.value = '';
}
function clearImage() { dialog.warning({ title: '清除形象图', content: '确认清除该员工的档案形象图？', positiveText: '确认清除', negativeText: '取消', onPositiveClick: () => run(async () => { stopImage(); profile.value = await api<Profile>(`${base.value}/profile-image`, { method: 'DELETE' }); uploadTask.value = null; }, '形象图已清除') }); }
function boardMembership() {
  const member = props.employee?.rank_name !== '核心董事会';
  dialog.warning({ title: member ? '授予董事会' : '撤销董事会', content: `确认${member ? '授予' : '撤销'}该员工的核心董事会身份？`, positiveText: '确认修改', negativeText: '取消', onPositiveClick: () => run(async () => { await mutate(`${base.value}/board-membership`, 'POST', { member }); emit('updated'); }, '董事会身份已更新') });
}
function editEntry(entry?: Impression) { impression.value = entry ? { ...entry } : { id: '', category: 'expression_style', content: '', pinned: true }; }
async function saveImpression() {
  const { id, category, content, pinned } = impression.value;
  if (!content.trim()) { error.value = '请填写稳定印象内容'; return; }
  if (version.value === undefined) return;
  await run(async () => { await mutate(`${base.value}/ai-impressions${id ? `/${encode(id)}` : ''}`, id ? 'PUT' : 'POST', id ? { category, content: content.trim(), pinned } : { category, content: content.trim() }, version.value); editEntry(); await loadTab(); }, '稳定印象已保存');
}
async function pinEntry(entry: Impression) { await run(async () => { await mutate(`${base.value}/ai-impressions/${encode(entry.id)}`, 'PUT', { category: entry.category, content: entry.content, pinned: !entry.pinned }, version.value); await loadTab(); }, '固定状态已更新'); }
function deleteEntry(entry?: Impression) { dialog.warning({ title: entry ? '删除稳定印象' : '清空 AI 记忆', content: entry ? `确认删除“${entry.content}”？` : '确认清空该员工的稳定印象和候选？旧版备份会保留。', positiveText: '确认删除', negativeText: '取消', onPositiveClick: () => run(async () => { await mutate(entry ? `${base.value}/ai-impressions/${encode(entry.id)}` : `${base.value}/ai-memory`, 'DELETE', undefined, version.value); editEntry(); await loadTab(); }, 'AI 记忆已更新') }); }
watch(() => props.employee?.platform_id, () => { stop(); tab.value = 'basic'; ledger.value = null; messages.value = null; profile.value = null; memory.value = null; honors.value = null; honorHistory.value = null; ledgerPage.value = 1; messagePage.value = 1; messageGroup.value = ''; error.value = ''; readError.value = ''; editEntry(); });
watch(show, value => { if (!value) stop(); else { tab.value = 'basic'; error.value = ''; readError.value = ''; } });
watch(tab, () => { stopImage(); void loadTab(); });
watch([ledgerPage, messagePage], () => void loadTab());
watch(messageGroup, () => { if (messagePage.value === 1) void loadTab(); else messagePage.value = 1; });
onBeforeUnmount(stop); onDeactivated(() => { show.value = false; stop(); });
</script>
<template>
  <NDrawer v-model:show="show" :width="mobile ? '100%' : 800" :mask-closable="!busy" :close-on-esc="!busy" placement="right"><NDrawerContent :title="`员工管理 · ${employee?.display_name || ''}`" :closable="!busy">
    <template v-if="employee">
      <p class="record-sub">{{ employeeNo(employee.employee_number) }} · {{ employee.platform_nickname || '平台昵称暂未获取' }}</p>
      <NTabs v-model:value="tab" role="tablist" type="line" :animated="false"><NTab name="basic" role="tab" :aria-selected="tab === 'basic'" :tabindex="tab === 'basic' ? 0 : -1" @keydown.enter.prevent="tab = 'basic'" @keydown.space.prevent="tab = 'basic'">基础信息</NTab><NTab name="balance" role="tab" :aria-selected="tab === 'balance'" :tabindex="tab === 'balance' ? 0 : -1" @keydown.enter.prevent="tab = 'balance'" @keydown.space.prevent="tab = 'balance'">摸鱼币流水</NTab><NTab name="messages" role="tab" :aria-selected="tab === 'messages'" :tabindex="tab === 'messages' ? 0 : -1" @keydown.enter.prevent="tab = 'messages'" @keydown.space.prevent="tab = 'messages'">群聊记录</NTab><NTab name="profile" role="tab" :aria-selected="tab === 'profile'" :tabindex="tab === 'profile' ? 0 : -1" @keydown.enter.prevent="tab = 'profile'" @keydown.space.prevent="tab = 'profile'">个人档案</NTab><NTab name="memory" role="tab" :aria-selected="tab === 'memory'" :tabindex="tab === 'memory' ? 0 : -1" @keydown.enter.prevent="tab = 'memory'" @keydown.space.prevent="tab = 'memory'">AI 记忆</NTab></NTabs>
      <NAlert v-if="error" type="error" style="margin:16px 0">{{ error }}</NAlert><NAlert v-if="readError" type="warning" style="margin:16px 0">{{ readError }} <NButton text @click="loadTab">重试读取</NButton></NAlert><NSpin v-if="loading" description="正在读取员工信息" />
      <template v-if="tab === 'basic'"><dl class="drawer-facts"><div><dt>员工姓名</dt><dd>{{ employee.display_name }}</dd></div><div><dt>员工工号</dt><dd>{{ employeeNo(employee.employee_number) }}</dd></div><div><dt>职位 / 级别</dt><dd>{{ employee.rank_name || '职位未分配' }} / {{ employee.rank_level_label || '—' }}</dd></div><div><dt>所属部门</dt><dd>{{ employee.department_name || '未分配部门' }}</dd></div><div><dt>摸鱼币余额</dt><dd>{{ number(employee.balance) }}</dd></div><div><dt>入职时间</dt><dd>{{ dateTime(employee.joined_at) }}</dd></div><div><dt>荣誉称号</dt><dd>{{ employee.honor_title || '未佩戴' }}</dd></div><div><dt>平台 ID</dt><dd>{{ employee.platform_id }}</dd></div></dl><NAlert type="info">当前管理接口支持查询余额与流水，暂未提供人工调整余额接口。</NAlert><div v-if="auth.isSuperAdmin" class="drawer-section"><h3>董事会身份与权限</h3><p class="record-sub">核心董事会身份由超级管理员授予或撤销。</p><NButton :disabled="busy" @click="boardMembership">{{ employee.rank_name === '核心董事会' ? '撤销董事会' : '授予董事会' }}</NButton></div></template>
      <template v-else-if="tab === 'balance' && ledger && !loading && !readError"><div class="drawer-section"><h3>当前余额 {{ number(ledger.current_balance) }} 摸鱼币</h3></div><div class="record-list"><article v-for="(entry, i) in ledger.items" :key="i" class="record-card"><div class="record-line"><div><h3>{{ entry.source_label }}</h3><span class="record-sub">{{ dateTime(entry.occurred_at) }}</span></div><div><strong :class="entry.amount >= 0 ? 'positive' : 'negative'">{{ entry.amount > 0 ? '+' : '' }}{{ number(entry.amount) }}</strong><p class="record-sub">变动后 {{ number(entry.balance_after) }}</p></div></div></article><NEmpty v-if="!ledger.items.length" description="暂无摸鱼币流水" /></div><ListPager v-model:page="ledgerPage" :page-size="20" :total="ledger.total" /></template>
      <template v-else-if="tab === 'messages'"><div class="filter-row"><NSelect v-model:value="messageGroup" :options="groupOptions" aria-label="群聊记录筛选" /></div><div v-if="!loading && !readError" class="record-list"><article v-for="(entry, i) in messages?.items || []" :key="i" class="record-card"><h3>{{ entry.group_name }}</h3><span class="record-sub">{{ dateTime(entry.received_at) }}</span><p>{{ entry.content }}</p></article><NEmpty v-if="messages && !messages.items.length" description="该范围内暂无群聊消息" /></div><ListPager v-if="messages" v-model:page="messagePage" :page-size="20" :total="messages.total" /></template>
      <template v-else-if="tab === 'profile' && !loading">
        <div v-if="profile && !readError" class="form-stack drawer-section"><label class="field">个人档案<NInput v-model:value="profileText" type="textarea" :maxlength="800" show-count :autosize="{ minRows: 5 }" :input-props="{ 'aria-label': '个人档案' }" /></label><NButton type="primary" :loading="busy" @click="saveProfile">保存档案</NButton><h3>档案形象图</h3><img v-if="profile.profile_image_url" :src="profile.profile_image_url" alt="员工档案形象图" class="profile-image"><div v-else class="profile-placeholder">尚未设置形象图</div><p v-if="uploadTask" class="record-sub">上传状态：{{ uploadTask.status }} {{ uploadTask.failure_summary }}</p><input ref="fileInput" type="file" accept="image/jpeg,image/png,image/webp" aria-label="选择形象图" :disabled="busy" @change="upload"><p class="record-sub">JPEG、PNG 或 WebP，最大 10 MB</p><div class="action-row"><NButton :disabled="busy" @click="loadTab">刷新档案与形象图</NButton><NButton type="error" secondary :disabled="busy || !profile.profile_image_url" @click="clearImage">清除形象图</NButton></div></div>
        <div class="drawer-section"><div class="record-line"><h3>荣誉与称号</h3><NButton size="small" :disabled="busy" @click="refreshHonors">刷新荣誉</NButton></div><NAlert v-if="honorError" type="warning">{{ honorError }}</NAlert><template v-if="honors"><p>当前佩戴：{{ honors.equipped || '未佩戴' }}</p><p class="record-sub">历史累计获得 {{ Object.values(honors.history_counts).reduce((a, b) => a + b, 0) }} 次</p><div class="badge-row"><NTag v-for="(item, i) in honors.items" :key="i" type="info">{{ item.name }} · {{ item.expires_at ? `累计 ${item.total_wins} 次` : '永久' }}</NTag></div><h3>最近 20 条荣誉</h3><article v-for="(item, i) in honorHistory?.items || []" :key="i" class="record-card"><h3>{{ item.name }}</h3><p class="record-sub">{{ honorContext(item) }}</p></article><NEmpty v-if="honorHistory && !honorHistory.items.length" description="暂无获奖记录" /></template></div>
      </template>
      <template v-else-if="tab === 'memory' && memory && !loading && !readError">
        <div class="record-line drawer-section"><span class="record-sub">最近更新 {{ dateTime(memory.updated_at) }}</span><NButton size="small" :disabled="busy" @click="loadTab">刷新记忆</NButton></div>
        <section v-for="[category, label] in impressionCategories" :key="category" class="drawer-section"><h3>{{ label }}</h3><div class="record-list"><article v-for="entry in memory.impressions.filter(e => e.category === category)" :key="entry.id" class="record-card"><NTag size="small" :type="entry.pinned ? 'info' : 'default'">{{ entry.pinned ? '管理员固定' : '自动维护' }}</NTag><p>{{ entry.content }}</p><div class="action-row"><NButton size="small" :disabled="busy" @click="editEntry(entry)">编辑</NButton><NButton size="small" :disabled="busy" @click="pinEntry(entry)">{{ entry.pinned ? '解除固定' : '固定' }}</NButton><NButton size="small" type="error" secondary :disabled="busy" @click="deleteEntry(entry)">删除</NButton></div></article><p v-if="!memory.impressions.some(e => e.category === category)" class="record-sub">暂无</p></div></section>
        <section class="drawer-section form-stack" data-impression-editor><h3>{{ impression.id ? '编辑稳定印象' : '新增稳定印象' }}</h3><NSelect v-model:value="impression.category" :options="categoryOptions" aria-label="印象分类" /><NInput v-model:value="impression.content" type="textarea" :input-props="{ 'aria-label': '稳定印象内容' }" placeholder="填写稳定印象内容" /><div v-if="impression.id" class="switch-row">管理员固定<NSwitch v-model:value="impression.pinned" aria-label="管理员固定" /></div><div class="action-row"><NButton type="primary" :loading="busy" @click="saveImpression">保存稳定印象</NButton><NButton v-if="impression.id" :disabled="busy" @click="editEntry()">取消编辑</NButton></div></section>
        <section class="drawer-section"><h3>已结算活动事实</h3><article v-for="(fact, i) in memory.activity_facts" :key="i" class="record-card"><h3>{{ activityLabel(fact.activity_type) }}</h3><p class="record-sub">参与 {{ fact.participation_count }} 次 · 胜 {{ fact.win_count }} · 负 {{ fact.loss_count }}</p><p class="record-sub">{{ fact.last_result }} · {{ dateTime(fact.last_result_at) }}</p></article><p v-if="!memory.activity_facts.length" class="record-sub">暂无已结算的活动事实</p></section><section class="drawer-section"><h3>旧版记忆备份</h3><p style="white-space:pre-wrap">{{ memory.legacy_memory_text || '无' }}</p></section><NButton type="error" secondary :disabled="busy" @click="deleteEntry()">清空稳定印象和候选</NButton>
      </template>
    </template>
  </NDrawerContent></NDrawer>
</template>
