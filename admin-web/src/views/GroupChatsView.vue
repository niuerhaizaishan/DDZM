<script setup lang="ts">
import { computed, onBeforeUnmount, onDeactivated, onMounted, ref } from 'vue';
import { NAlert, NButton, NCheckbox, NCheckboxGroup, NDrawer, NDrawerContent, NEmpty, NInput, NSelect, NSwitch, NTag, useDialog } from 'naive-ui';
import PageHeader from '../components/PageHeader.vue';
import SectionCard from '../components/SectionCard.vue';
import ListPager from '../components/ListPager.vue';
import { games } from '../router/catalog';
import { api } from '../api/client';
import { allPages, encode, groupSwitches, mutate, type Employee, type Group, type GroupList, type GroupPayload } from '../api/workbench';
import { dateTime, employeeNo, useAction, useLocalPage, useMobile } from '../composables/workbench';
const dialog = useDialog(), mobile = useMobile(), { busy, error, run } = useAction();
const items = ref<Group[]>([]), employees = ref<Employee[]>([]), version = ref<number>(), show = ref(false), employeeReady = ref(false);
const editing = ref<Group | null>(null), draft = ref<GroupPayload | null>(null);
const { search, page, filtered, rows } = useLocalPage(items, (g, q) => `${g.name} ${g.chatroom_id || ''} ${g.chat_url}`.toLowerCase().includes(q));
const employeeOptions = computed(() => {
  const options = employees.value.map(e => ({ label: `${e.display_name} · ${e.platform_nickname || '昵称未获取'} · ${employeeNo(e.employee_number)}`, value: e.platform_id }));
  for (const id of draft.value?.ban_operator_platform_ids || []) if (!options.some(o => o.value === id)) options.push({ label: `已选员工 · ${id}`, value: id });
  return options;
});
const connectionLabels: Record<string, string> = { connected: '已连接', pending: '连接中', failed: '连接失败', disabled: '已停用' };
let controller: AbortController | undefined, employeeController: AbortController | undefined;
async function loadData() { controller?.abort(); controller = new AbortController(); const value = await api<GroupList>('/api/group-chats', { signal: controller.signal }); items.value = value.items; version.value = value.version; }
const refresh = () => run(loadData);
async function open(group?: Group) {
  editing.value = group || null;
  draft.value = { name: group?.name || '', chat_url: group?.chat_url || '', listening_enabled: group?.listening_enabled ?? true, games_enabled: group?.games_enabled ?? true, random_events_enabled: group?.random_events_enabled ?? true, announcements_enabled: group?.announcements_enabled ?? true, adult_shop_enabled: group?.adult_shop_enabled ?? false, performances_enabled: group?.performances_enabled ?? false, enabled_game_types: [...(group?.enabled_game_types || games.map(g => g.id))], ban_operator_platform_ids: [...(group?.ban_operator_platform_ids || [])] };
  show.value = true; employeeReady.value = false;
  employeeController?.abort(); employeeController = new AbortController(); const signal = employeeController.signal;
  await run(async () => { const value = await allPages<Employee>('/api/game/users', signal); if (!signal.aborted) { employees.value = value.items; employeeReady.value = true; } });
}
async function save() {
  if (!draft.value || version.value === undefined || !employeeReady.value) return;
  if (!draft.value.name.trim() || !draft.value.chat_url.trim()) { error.value = '请填写群名称和群聊链接'; return; }
  const payload = { ...draft.value, name: draft.value.name.trim(), chat_url: draft.value.chat_url.trim() }, id = editing.value?.id;
  await run(async () => { await mutate(`/api/group-chats${id ? `/${encode(id)}` : ''}`, id ? 'PATCH' : 'POST', payload, version.value); show.value = false; await loadData(); }, '群聊配置已保存');
}
function remove(group: Group) {
  if (group.listening_enabled || version.value === undefined) return;
  dialog.warning({ title: '删除群聊', content: `确认删除「${group.name}」？`, positiveText: '确认删除', negativeText: '取消', onPositiveClick: () => run(async () => { await mutate(`/api/group-chats/${encode(group.id)}`, 'DELETE', undefined, version.value); show.value = false; await loadData(); }, '群聊已删除') });
}
const addBot = (group: Group) => run(async () => { await mutate(`/api/group-chats/${encode(group.id)}/add-bot`, 'POST'); }, '添加机器人请求已提交，等待 Worker 执行');
onMounted(() => void refresh()); onBeforeUnmount(() => { controller?.abort(); employeeController?.abort(); });
onDeactivated(() => { show.value = false; });
</script>
<template>
  <div class="page group-chats-page">
    <PageHeader title="群聊管理" eyebrow="ORGANIZATION / GROUP CHATS" description="配置群聊监听、玩法、公告与本群管理员。"><NButton :loading="busy" @click="refresh">刷新数据</NButton><NButton type="primary" :disabled="busy || version === undefined" @click="open()">新增群聊</NButton></PageHeader>
    <NAlert v-if="error && !show" type="error" closable @close="error = ''">{{ error }}</NAlert>
    <SectionCard title="已接入群聊" :description="`共 ${items.length} 个群聊`"><div class="filter-row"><NInput v-model:value="search" clearable placeholder="搜索群名称、群 ID 或链接" :input-props="{ 'aria-label': '搜索群聊' }" /></div>
      <div class="record-list"><article v-for="group in rows" :key="group.id" class="record-card"><div class="record-line"><div><h3>{{ group.name }}</h3><span class="record-sub">群聊 ID：{{ group.chatroom_id || '未识别' }}</span></div><NTag size="small" :type="group.runtime?.connection_state === 'connected' ? 'success' : group.runtime?.connection_state === 'failed' ? 'warning' : 'default'">{{ connectionLabels[group.runtime?.connection_state || ''] || '状态未知' }}</NTag></div>
        <div class="badge-row"><NTag v-for="[key, label] in groupSwitches" :key="key" size="small" :type="group[key] ? 'success' : 'default'">{{ label }}{{ group[key] ? '开' : '关' }}</NTag><NTag size="small" type="info">本群管理员 {{ group.ban_operator_platform_ids?.length || 0 }}</NTag><NTag size="small">允许玩法 {{ (group.enabled_game_types || games.map(g => g.id)).length }} / {{ games.length }}</NTag></div>
        <p class="record-sub">{{ group.chat_url || '未配置链接' }}</p><p class="record-sub">最近接收 {{ dateTime(group.runtime?.last_inbound_at) }} · 最近发送 {{ dateTime(group.runtime?.last_outbound_at) }}</p><NAlert v-if="group.runtime?.last_error_summary" type="warning">{{ group.runtime.last_error_summary }}</NAlert>
        <div class="action-row"><NButton size="small" :disabled="busy" @click="open(group)">编辑群聊</NButton><NButton size="small" :disabled="busy || !group.chatroom_id" @click="addBot(group)">添加机器人</NButton><NButton size="small" type="error" secondary :disabled="busy || group.listening_enabled" :title="group.listening_enabled ? '请先关闭监听再删除' : '删除群聊'" @click="remove(group)">删除群聊</NButton></div>
      </article></div><NEmpty v-if="!rows.length" :description="busy ? '正在读取群聊' : '没有符合条件的群聊'" /><ListPager v-model:page="page" :total="filtered.length" />
    </SectionCard>
    <NDrawer v-model:show="show" :width="mobile ? '100%' : 600" :mask-closable="!busy" :close-on-esc="!busy" placement="right"><NDrawerContent :title="editing ? `编辑群聊 · ${editing.name}` : '新增群聊'" :closable="!busy">
      <NAlert v-if="error" type="error" style="margin-bottom:20px">{{ error }}</NAlert><div v-if="draft" class="form-stack">
        <label class="field">群名称<NInput v-model:value="draft.name" :input-props="{ 'aria-label': '群名称' }" /></label><label class="field">群聊链接<NInput v-model:value="draft.chat_url" placeholder="粘贴平台群聊链接" :input-props="{ 'aria-label': '群聊链接' }" /></label><label class="field">群 ID · 只读<NInput :value="editing?.chatroom_id || ''" readonly placeholder="连接后自动识别" :input-props="{ 'aria-label': '群 ID' }" /></label>
        <label class="field">本群管理员<NSelect v-model:value="draft.ban_operator_platform_ids" multiple filterable :options="employeeOptions" :loading="busy && !employeeReady" :disabled="!employeeReady" placeholder="搜索员工姓名、平台昵称或工号" aria-label="本群管理员" /></label><NButton v-if="!employeeReady && !busy" @click="open(editing || undefined)">重试读取员工</NButton>
        <div><h3>群功能开关</h3><div v-for="[key, label] in groupSwitches" :key="key" class="switch-row">{{ label }}<NSwitch v-model:value="draft[key]" :aria-label="label" /></div></div>
        <div><h3>允许玩法 · {{ draft.enabled_game_types.length }} / {{ games.length }}</h3><p v-if="!draft.games_enabled" class="record-sub">游戏总开关已关闭，已选玩法会保留。</p><NCheckboxGroup v-model:value="draft.enabled_game_types"><div class="checkbox-matrix"><NCheckbox v-for="game in games" :key="game.id" :value="game.id" :label="game.title" /></div></NCheckboxGroup></div>
      </div><template #footer><div class="action-row"><NButton :disabled="busy" @click="show = false">取消</NButton><NButton type="primary" :loading="busy" :disabled="!employeeReady" @click="save">保存群聊</NButton></div></template>
    </NDrawerContent></NDrawer>
  </div>
</template>
