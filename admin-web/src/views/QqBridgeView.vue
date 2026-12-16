<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { NAlert, NButton, NStatistic } from 'naive-ui';
import PageHeader from '../components/PageHeader.vue';
import SectionCard from '../components/SectionCard.vue';
import BusinessFields from '../components/business/BusinessFields.vue';
import { api } from '../api/client';
import { pickFields, type Data, type Field } from '../api/phase3';
import { validateFields } from '../components/business/schema';
import { useAction } from '../composables/workbench';

const { busy, error, run } = useAction();
const loaded = ref(false), available = ref(false), draft = ref<Data>({}), status = ref<Data>({});
const groups = ref<{ id: string; name: string; listening_enabled: boolean }[]>([]);
const fields = computed<Field[]>(() => [
  { key: 'enabled', label: '启用 QQ 绑定与指令', kind: 'boolean' },
  { key: 'relay_enabled', label: '开启双向消息互通', kind: 'boolean' },
  { key: 'group_chat_id', label: 'DZ 互通群', kind: 'select', options: groups.value.map(g => ({ label: `${g.name}${g.listening_enabled ? '' : '（未监听）'}`, value: g.id })) },
  { key: 'qq_group', label: 'QQ 群 OpenID', kind: 'text' },
  { key: 'batch_seconds', label: '聊天合并等待（秒）', min: 1, max: 60 },
  { key: 'batch_size', label: '每批最多消息条数', min: 1, max: 20 },
  { key: 'minute_limit', label: '每分钟发送上限', min: 1, max: 20 },
  { key: 'daily_limit', label: '每日发送上限', min: 1, max: 1000 },
  { key: 'minute_reserve', label: '每分钟公告预留额度', min: 0, max: 19 },
  { key: 'daily_reserve', label: '每日公告预留额度', min: 0, max: 999 },
]);
const metrics = [
  ['pending', '等待发送'], ['expired', '最近一天已过期'],
  ['minute_used', 'QQ 本分钟已用'], ['daily_used', 'QQ 今日已用'],
  ['dz_minute_used', 'DZ 本分钟已用'], ['dz_daily_used', 'DZ 今日已用'],
] as const;

async function read() {
  const [settings, rooms] = await Promise.all([
    api<Data>('/api/qq-bridge'),
    api<{ items: typeof groups.value }>('/api/group-chats'),
  ]);
  groups.value = rooms.items;
  status.value = settings;
  available.value = settings.available === true;
  draft.value = pickFields(settings, fields.value);
  loaded.value = true;
}
async function save() {
  error.value = validateFields(draft.value, fields.value);
  if (error.value) return;
  if (draft.value.enabled && !String(draft.value.qq_group || '').trim()) error.value = '启用时请填写 QQ 群 OpenID。';
  else if (draft.value.relay_enabled && !draft.value.enabled) error.value = '请先启用 QQ 绑定与指令。';
  else if (Number(draft.value.minute_reserve) >= Number(draft.value.minute_limit)
    || Number(draft.value.daily_reserve) >= Number(draft.value.daily_limit)) error.value = '公告预留额度需要小于发送上限。';
  if (error.value) return;
  await run(async () => {
    const saved = await api<Data>('/api/qq-bridge', { method: 'PUT', body: pickFields(draft.value, fields.value) });
    status.value = saved;
    draft.value = pickFields(saved, fields.value);
  }, 'QQ 互通设置已保存');
}
onMounted(() => run(read));
</script>

<template>
  <div class="page business-page">
    <PageHeader title="QQ 互通" description="绑定员工身份，在 QQ 与指定 DZ 群之间合并转发聊天，并共享已支持的指令和游戏。">
      <NButton :loading="busy" @click="run(read)">重新加载</NButton>
    </PageHeader>
    <NAlert v-if="error" type="error">{{ error }}</NAlert>
    <NAlert v-if="loaded && !available" type="warning">QQ 接入服务尚未配置，当前不能启用互通。请先完成 QQ 服务连接配置。</NAlert>
    <SectionCard v-if="loaded && available" title="发送概况" description="双向聊天分别计数；公告使用预留额度，超过有效期的聊天不会补发。">
      <div class="qq-metrics"><NStatistic v-for="[key, label] in metrics" :key="key" :label="label" :value="Number(status[key] || 0)" /></div>
    </SectionCard>
    <SectionCard title="绑定与转发设置" description="切换互通群后，旧群排队中的聊天不会带到新群；关闭消息互通仍可保留 QQ 绑定和基础指令。">
      <BusinessFields v-if="loaded && available" v-model="draft" :fields="fields" :disabled="busy" />
      <div class="action-row drawer-section"><NButton type="primary" :loading="busy" :disabled="!loaded || !available" @click="save">保存互通设置</NButton></div>
    </SectionCard>
  </div>
</template>

<style scoped>
.qq-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 20px; }
</style>
