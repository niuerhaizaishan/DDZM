<script setup lang="ts">
import { h, onBeforeUnmount, onMounted, ref } from 'vue';
import { NAlert, NButton, NDataTable, NEmpty, NInput, NTag, type DataTableColumns } from 'naive-ui';
import PageHeader from '../components/PageHeader.vue';
import SectionCard from '../components/SectionCard.vue';
import ListPager from '../components/ListPager.vue';
import EmployeeDrawer from '../components/EmployeeDrawer.vue';
import { allPages, mutate, type Employee } from '../api/workbench';
import { dateTime, employeeNo, number, useAction, useLocalPage, useMobile } from '../composables/workbench';
const { busy, error, run } = useAction(), mobile = useMobile();
const items = ref<Employee[]>([]), selected = ref<Employee | null>(null), show = ref(false);
const { search, page, pageSize, rows, filtered } = useLocalPage(items, (e, q) => `${e.display_name} ${e.platform_nickname || ''} ${employeeNo(e.employee_number)} ${e.employee_number} ${e.rank_name || ''} ${e.department_name || ''} ${e.honor_title || ''}`.toLowerCase().includes(q));
let controller: AbortController | undefined;
async function loadData() {
  controller?.abort(); controller = new AbortController(); const result = await allPages<Employee>('/api/game/users', controller.signal); items.value = result.items;
  if (selected.value) selected.value = items.value.find(e => e.platform_id === selected.value!.platform_id) || selected.value;
}
const refresh = () => run(loadData);
function open(employee: Employee) { selected.value = employee; show.value = true; }
const columns: DataTableColumns<Employee> = [
  { title: '员工', key: 'display_name', minWidth: 185, render: e => h('div', [h('strong', e.display_name), h('div', { class: 'record-sub' }, `${employeeNo(e.employee_number)} · ${e.platform_nickname || '昵称未获取'}`), e.honor_title ? h(NTag, { size: 'small', type: 'info' }, { default: () => e.honor_title }) : null]) },
  { title: '职位 / 部门', key: 'rank_name', minWidth: 180, render: e => h('div', [h('span', `${e.rank_name || '职位未分配'} · ${e.rank_level_label || '—'}`), h('div', { class: 'record-sub' }, e.department_name || '未分配部门')]) },
  { title: '摸鱼币', key: 'balance', width: 100, sorter: (a, b) => a.balance - b.balance, render: e => number(e.balance) },
  { title: '入职时间', key: 'joined_at', minWidth: 170, render: e => dateTime(e.joined_at) },
  { title: '操作', key: 'actions', width: 100, fixed: 'right', render: e => h(NButton, { size: 'small', onClick: () => open(e) }, { default: () => '管理员工' }) },
];
async function syncNicknames() { await run(async () => { const result = await mutate<{ queued: number }>('/api/game/users/platform-nickname-refreshes', 'POST'); if (!Number.isInteger(result.queued)) throw new Error('服务未返回同步队列数量'); }, '平台昵称同步已加入队列，稍后刷新查看'); }
onMounted(() => void refresh()); onBeforeUnmount(() => controller?.abort());
</script>
<template>
  <div class="page employees-page">
    <PageHeader title="员工管理" eyebrow="ORGANIZATION / EMPLOYEES" description="管理员工档案、群聊记录、摸鱼币流水与 AI 记忆。"><NButton :loading="busy" @click="refresh">刷新数据</NButton><NButton type="primary" :disabled="busy" @click="syncNicknames">同步平台昵称</NButton></PageHeader>
    <NAlert v-if="error" type="error" closable @close="error = ''">{{ error }}</NAlert>
    <SectionCard title="员工名册" :description="`共 ${items.length} 位员工`"><div class="filter-row"><NInput v-model:value="search" clearable :input-props="{ 'aria-label': '搜索员工' }" placeholder="搜索姓名、昵称、工号、职位或部门" /></div>
      <NDataTable v-if="!mobile" :columns="columns" :data="rows" :loading="busy" :row-key="e => e.platform_id" :bordered="false" :scroll-x="800" />
      <div v-else class="record-list employee-cards"><article v-for="employee in rows" :key="employee.platform_id" class="record-card"><div class="record-line"><div><h3>{{ employee.display_name }}</h3><span class="record-sub">{{ employeeNo(employee.employee_number) }} · {{ employee.platform_nickname || '昵称未获取' }}</span></div><strong>{{ number(employee.balance) }} 摸鱼币</strong></div><div class="badge-row"><NTag size="small">{{ employee.rank_name || '职位未分配' }}</NTag><NTag size="small">{{ employee.department_name || '未分配部门' }}</NTag><NTag v-if="employee.honor_title" size="small" type="info">{{ employee.honor_title }}</NTag></div><p class="record-sub">入职 {{ dateTime(employee.joined_at) }}</p><NButton block @click="open(employee)">管理员工</NButton></article><NEmpty v-if="!rows.length" :description="busy ? '正在读取员工' : '没有符合条件的员工'" /></div>
      <ListPager v-model:page="page" v-model:page-size="pageSize" :total="filtered.length" />
    </SectionCard>
    <EmployeeDrawer v-model:show="show" :employee="selected" @updated="refresh" />
  </div>
</template>
