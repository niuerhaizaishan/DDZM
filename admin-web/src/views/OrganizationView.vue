<script setup lang="ts">
import { computed, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue';
import { useRoute } from 'vue-router';
import { NAlert, NButton, NDrawer, NDrawerContent, NEmpty, NInput, NInputNumber, NSelect, NSwitch, NTabs, NTab, NTag, useDialog } from 'naive-ui';
import PageHeader from '../components/PageHeader.vue';
import SectionCard from '../components/SectionCard.vue';
import ListPager from '../components/ListPager.vue';
import { api } from '../api/client';
import { allPages, mutate, encode, type Rank, type Department, type Promotion, type DepartmentRequest } from '../api/workbench';
import { dateTime, useAction, useLocalPage, useMobile } from '../composables/workbench';
const route = useRoute(), dialog = useDialog(), mobile = useMobile();
const { busy, error, run } = useAction();
const tab = ref('ranks'), ranks = ref<Rank[]>([]), departments = ref<Department[]>([]), promotions = ref<Promotion[]>([]), requests = ref<DepartmentRequest[]>([]);
const version = ref<number>(), loaded = ref(false), show = ref(false), editor = ref<'rank' | 'department'>('rank');
const rankDraft = ref<Rank | null>(null), departmentDraft = ref<Department | null>(null);
const rankList = useLocalPage(ranks, (r, q) => `${r.name} ${r.level_label}`.toLowerCase().includes(q));
const departmentList = useLocalPage(departments, (r, q) => `${r.name} ${r.description}`.toLowerCase().includes(q));
const promotionList = useLocalPage(promotions, (r, q) => `${r.number} ${r.applicant_name} ${r.source_rank_name} ${r.target_rank_name} ${r.state}`.toLowerCase().includes(q));
const requestList = useLocalPage(requests, (r, q) => `${r.number} ${r.applicant_name} ${r.source_department_name} ${r.target_department_name} ${r.state}`.toLowerCase().includes(q));
const lists = { ranks: rankList, departments: departmentList, promotions: promotionList, requests: requestList };
const current = computed(() => lists[tab.value as keyof typeof lists] || rankList);
const search = computed({ get: () => current.value.search.value, set: v => { current.value.search.value = v; } });
const page = computed({ get: () => current.value.page.value, set: v => { current.value.page.value = v; } });
const allowanceOptions = [
  { value: '', label: '无津贴' }, { value: 'checkin', label: '打卡 +5（核心技术部）' }, { value: 'event', label: '事件 / 演出 +5（色色事业部）' },
  { value: 'game', label: '游戏开局与参与（小游戏娱乐部）' }, { value: 'submission', label: '投稿 +5（学院）' },
  { value: 'chat', label: '水群掉落（摸鱼吃瓜部）' }, { value: 'referral', label: '拉新 · 每人 +1（次元外联部）' }, { value: 'discipline', label: '风纪执法（风纪监察部）' },
];
const allowance = computed({ get: () => departmentDraft.value?.allowance_kind || '', set: v => { if (departmentDraft.value) departmentDraft.value.allowance_kind = v || null; } });
let controller: AbortController | undefined;
async function loadData() {
  controller?.abort(); controller = new AbortController(); const signal = controller.signal;
  const [r, d, p, a] = await Promise.all([api<Rank[]>('/api/game/ranks', { signal }), allPages<Department>('/api/game/departments', signal), allPages<Promotion>('/api/game/promotions', signal), allPages<DepartmentRequest>('/api/game/department-requests', signal)]);
  if (signal.aborted) return;
  ranks.value = r; departments.value = d.items; promotions.value = p.items; requests.value = a.items; version.value = d.version; loaded.value = true;
}
const refresh = () => run(loadData);
function openRank(rank: Rank) { rankDraft.value = { ...rank }; editor.value = 'rank'; show.value = true; }
function openDepartment(department?: Department) { departmentDraft.value = department ? { ...department } : { id: '', name: '', description: '', allowance_kind: null, enabled: true, is_default: false }; editor.value = 'department'; show.value = true; }
async function save() {
  if (version.value === undefined) { error.value = '配置版本不可用，请刷新后重试'; return; }
  if (editor.value === 'rank' && rankDraft.value) {
    const { id, name, promotion_price, checkin_reward, vote_weight, multiplayer_game_limit, has_group_management, enabled, is_board } = rankDraft.value;
    if (!name.trim() || ![promotion_price, checkin_reward, vote_weight, multiplayer_game_limit].every(Number.isInteger) || promotion_price < 0 || checkin_reward < 0 || vote_weight < 0 || multiplayer_game_limit < -1) { error.value = '请填写职位名称及有效整数，游戏次数可填 -1 表示不限'; return; }
    await run(async () => { await mutate(`/api/game/ranks/${encode(id)}`, 'PATCH', { name: name.trim(), promotion_price, checkin_reward, vote_weight, multiplayer_game_limit, has_group_management, enabled: is_board ? true : enabled }, version.value); show.value = false; await loadData(); }, '职位配置已保存');
  } else if (departmentDraft.value) {
    const { id, name, description, allowance_kind, enabled } = departmentDraft.value;
    if (!name.trim()) { error.value = '请填写部门名称'; return; }
    await run(async () => { await mutate(`/api/game/departments${id ? `/${encode(id)}` : ''}`, id ? 'PUT' : 'POST', id ? { name: name.trim(), description, allowance_kind, enabled } : { name: name.trim(), description, allowance_kind }, version.value); show.value = false; await loadData(); }, '部门配置已保存');
  }
}
function removeDepartment(department: Department) {
  if (department.is_default || version.value === undefined) return;
  dialog.warning({ title: '删除部门', content: `确认删除「${department.name}」？`, positiveText: '确认删除', negativeText: '取消', onPositiveClick: () => run(async () => { await mutate(`/api/game/departments/${encode(department.id)}`, 'DELETE', undefined, version.value); show.value = false; await loadData(); }, '部门已删除') });
}
function routeTab() { if (typeof route.query.tab === 'string' && route.query.tab in lists) tab.value = route.query.tab; }
watch(() => route.query.tab, routeTab); onMounted(() => { routeTab(); void refresh(); }); onBeforeUnmount(() => controller?.abort());
onDeactivated(() => { show.value = false; });
</script>
<template>
  <div class="page organization-page">
    <PageHeader title="职位与部门" eyebrow="ORGANIZATION / CONFIGURATION" description="维护晋升权益与部门配置，查看员工申请记录。"><NButton :loading="busy" @click="refresh">刷新数据</NButton><NButton v-if="tab === 'departments'" type="primary" :disabled="busy || !loaded" @click="openDepartment()">新增部门</NButton></PageHeader>
    <NAlert v-if="error && !show" type="error" closable @close="error = ''">{{ error }}</NAlert>
    <SectionCard title="组织配置与记录">
      <NTabs v-model:value="tab" role="tablist" type="line" animated><NTab name="ranks" role="tab" :aria-selected="tab === 'ranks'" :tabindex="tab === 'ranks' ? 0 : -1" @keydown.enter.prevent="tab = 'ranks'" @keydown.space.prevent="tab = 'ranks'">职位配置</NTab><NTab name="departments" role="tab" :aria-selected="tab === 'departments'" :tabindex="tab === 'departments' ? 0 : -1" @keydown.enter.prevent="tab = 'departments'" @keydown.space.prevent="tab = 'departments'">部门配置</NTab><NTab name="promotions" role="tab" :aria-selected="tab === 'promotions'" :tabindex="tab === 'promotions' ? 0 : -1" @keydown.enter.prevent="tab = 'promotions'" @keydown.space.prevent="tab = 'promotions'">晋升审批记录</NTab><NTab name="requests" role="tab" :aria-selected="tab === 'requests'" :tabindex="tab === 'requests' ? 0 : -1" @keydown.enter.prevent="tab = 'requests'" @keydown.space.prevent="tab = 'requests'">部门申请记录</NTab></NTabs>
      <div class="filter-row"><NInput v-model:value="search" :input-props="{ 'aria-label': '搜索组织记录' }" clearable placeholder="搜索名称、工号或状态" /></div>
      <div v-if="tab === 'ranks'" class="record-list">
        <article v-for="rank in rankList.rows.value" :key="rank.id" class="record-card"><div class="record-line"><div><h3>{{ rank.name }} <span class="record-sub">{{ rank.level_label }}</span></h3><div class="badge-row"><NTag size="small" :type="rank.enabled ? 'success' : 'default'">{{ rank.enabled ? '已启用' : '已停用' }}</NTag><NTag v-if="rank.is_board" size="small" type="info">核心董事会</NTag></div></div><NButton size="small" :disabled="busy" @click="openRank(rank)">编辑职位</NButton></div><p class="record-sub">晋升 {{ rank.promotion_price }} · 每日打卡 {{ rank.checkin_reward }} · 投票权益 {{ rank.vote_weight }} · 多人小游戏 {{ rank.multiplayer_game_limit < 0 ? '不限' : `${rank.multiplayer_game_limit} 次` }}</p><span class="record-sub">{{ rank.has_group_management ? '具备群内管理资格' : '无群内管理资格' }}</span></article>
      </div>
      <div v-else-if="tab === 'departments'" class="record-list">
        <article v-for="department in departmentList.rows.value" :key="department.id" class="record-card"><div class="record-line"><div><h3>{{ department.name }}</h3><div class="badge-row"><NTag size="small" :type="department.enabled ? 'success' : 'default'">{{ department.enabled ? '已启用' : '已停用' }}</NTag><NTag v-if="department.is_default" size="small">受保护部门</NTag><NTag v-if="department.allowance_kind" size="small" type="info">{{ allowanceOptions.find(a => a.value === department.allowance_kind)?.label || department.allowance_kind }}</NTag></div></div><NButton size="small" :disabled="busy" @click="openDepartment(department)">编辑部门</NButton></div><p class="record-sub">{{ department.description || '暂无部门说明' }}</p></article>
      </div>
      <div v-else-if="tab === 'promotions'" class="record-list"><article v-for="record in promotionList.rows.value" :key="record.number" class="record-card"><div class="record-line"><h3>#{{ record.number }} · {{ record.applicant_name }}</h3><NTag size="small">{{ record.state }}</NTag></div><p>{{ record.source_rank_name }} → {{ record.target_rank_name }}</p><p class="record-sub">{{ record.price }} 摸鱼币 · {{ dateTime(record.requested_at) }}</p></article></div>
      <div v-else class="record-list"><article v-for="record in requestList.rows.value" :key="record.number" class="record-card"><div class="record-line"><h3>#{{ record.number }} · {{ record.applicant_name }}</h3><NTag size="small">{{ record.state }}</NTag></div><p>{{ record.source_department_name }} → {{ record.target_department_name }}</p><p class="record-sub">{{ dateTime(record.requested_at) }}<span v-if="record.approver_name"> · {{ record.approver_name }} {{ record.decision }}</span></p></article></div>
      <NEmpty v-if="!current.filtered.value.length" :description="busy ? '正在读取组织数据' : '没有符合条件的记录'" />
      <ListPager v-model:page="page" :total="current.filtered.value.length" />
    </SectionCard>
    <NDrawer v-model:show="show" :width="mobile ? '100%' : 560" :mask-closable="!busy" :close-on-esc="!busy" placement="right"><NDrawerContent :title="editor === 'rank' ? `编辑职位 · ${rankDraft?.name}` : departmentDraft?.id ? `编辑部门 · ${departmentDraft.name}` : '新增部门'" :closable="!busy">
      <NAlert v-if="error" type="error" style="margin-bottom:20px">{{ error }}</NAlert>
      <div v-if="editor === 'rank' && rankDraft" class="form-stack">
        <label class="field">职位名称<NInput v-model:value="rankDraft.name" :input-props="{ 'aria-label': '职位名称' }" /></label>
        <div class="form-grid"><label class="field">晋升价格<NInputNumber v-model:value="rankDraft.promotion_price" :min="0" :precision="0" :input-props="{ 'aria-label': '晋升价格' }" /></label><label class="field">每日打卡奖励<NInputNumber v-model:value="rankDraft.checkin_reward" :min="0" :precision="0" :input-props="{ 'aria-label': '每日打卡奖励' }" /></label><label class="field">投票权益<NInputNumber v-model:value="rankDraft.vote_weight" :min="0" :precision="0" :input-props="{ 'aria-label': '投票权益' }" /></label><label class="field">多人小游戏次数<NInputNumber v-model:value="rankDraft.multiplayer_game_limit" :min="-1" :precision="0" :input-props="{ 'aria-label': '多人小游戏次数' }" /><span class="record-sub">-1 表示不限次数</span></label></div>
        <div class="switch-row">群内管理资格<NSwitch v-model:value="rankDraft.has_group_management" aria-label="群内管理资格" /></div><div class="switch-row">启用职位<NSwitch v-model:value="rankDraft.enabled" :disabled="rankDraft.is_board" :aria-disabled="rankDraft.is_board" aria-label="启用职位" /></div><NAlert v-if="rankDraft.is_board" type="info">核心董事会不可停用。</NAlert>
      </div>
      <div v-else-if="departmentDraft" class="form-stack"><label class="field">部门名称<NInput v-model:value="departmentDraft.name" :disabled="departmentDraft.is_default" :maxlength="64" :input-props="{ 'aria-label': '部门名称' }" /></label><label class="field">部门说明<NInput v-model:value="departmentDraft.description" type="textarea" :maxlength="2000" :autosize="{ minRows: 4 }" :input-props="{ 'aria-label': '部门说明' }" /></label><label class="field">部门津贴<NSelect v-model:value="allowance" :options="allowanceOptions" aria-label="部门津贴" /></label><div v-if="departmentDraft.id" class="switch-row">启用部门<NSwitch v-model:value="departmentDraft.enabled" :disabled="departmentDraft.is_default" :aria-disabled="departmentDraft.is_default" aria-label="启用部门" /></div><NAlert v-if="departmentDraft.is_default" type="info">未分配部门不可改名、停用或删除。</NAlert><NButton v-if="departmentDraft.id && !departmentDraft.is_default" type="error" secondary :disabled="busy" @click="removeDepartment(departmentDraft)">删除部门</NButton></div>
      <template #footer><div class="action-row"><NButton :disabled="busy" @click="show = false">取消</NButton><NButton type="primary" :loading="busy" @click="save">保存配置</NButton></div></template>
    </NDrawerContent></NDrawer>
  </div>
</template>
