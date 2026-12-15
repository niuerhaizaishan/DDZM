<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { NAlert, NButton, NDrawer, NDrawerContent, NEmpty, NSpin } from 'naive-ui';
import SectionCard from '../SectionCard.vue';
import RuleFields from './RuleFields.vue';
import { getSettings, saveSettings, type RuleGameKey, type SettingsMap } from '../../api/games';
import { ruleSchema, validateRules, type Draft } from './ruleSchema';
import { useAction, useMobile } from '../../composables/workbench';
const props = defineProps<{ gameKey: RuleGameKey; section?: 'single' | 'duel' }>();
const { busy, error, run } = useAction(), mobile = useMobile();
const settings = ref<Draft | null>(null), draft = ref<Draft>({}), version = ref(0), show = ref(false);
const fields = computed(() => ruleSchema[props.gameKey].filter(f => !props.section || !f.section || f.section === props.section));
async function load() { return run(async () => { const result = await getSettings(props.gameKey); version.value = result.version; settings.value = Object.fromEntries(ruleSchema[props.gameKey].map(f => [f.key, result[f.key as keyof typeof result]])) as Draft; }); }
async function open() { if (!await load()) return; draft.value = JSON.parse(JSON.stringify(settings.value)); error.value = ''; show.value = true; }
async function save() {
  error.value = validateRules(props.gameKey, draft.value); if (error.value) return;
  await run(async () => {
    const result = await saveSettings(props.gameKey, draft.value as unknown as SettingsMap[RuleGameKey], version.value);
    version.value = result.version; settings.value = JSON.parse(JSON.stringify(draft.value)); show.value = false;
  }, '游戏规则已保存');
}
function summary(value: Draft[string]) { return typeof value === 'boolean' ? value ? '已启用' : '已停用' : String(value ?? '—'); }
function arrayRows(value: Draft[string]) { return value as Record<string,number>[]; }
onMounted(load);
</script>
<template>
  <SectionCard :title="section === 'single' ? '单人挑战规则' : section === 'duel' ? '双人对战规则' : '游戏规则'" description="开关控制新建对局，规则的生效时机沿用现有游戏逻辑。">
    <template #actions><div class="action-row"><NButton :loading="busy" :disabled="show" @click="load">刷新规则</NButton><NButton type="primary" :disabled="!settings || busy" @click="open">编辑规则</NButton></div></template>
    <NAlert v-if="gameKey === 'texas-holdem'" type="info" class="drawer-section">乱斗 / 赌命默认小盲5、大盲10，每完成3手翻倍，无前注；默认每人最多带入100，开桌金额也是本桌带入上限，其他玩家可 /加入 金额 自选带入。筹码不足支付盲注时扣除全部剩余筹码并全下，按实际投入分主池 / 边池。下方可分别设置两模式带入上限和翻倍间隔，新局冻结设置，旧局保留原规则。</NAlert>
    <NAlert v-if="error && !show" type="error">{{ error }}</NAlert><NSpin :show="busy && !show">
      <div v-if="settings" class="rule-facts"><div v-for="field in fields.filter(f => !f.children)" :key="field.key" class="rule-fact"><span>{{ field.label }}</span><strong>{{ summary(settings[field.key]!) }}</strong></div></div><NEmpty v-else description="尚未加载规则" />
      <template v-if="settings"><div v-for="field in fields.filter(f => f.children)" :key="field.key" class="rule-array"><h3>{{ field.label }}</h3><div class="rule-array-grid"><article v-for="(row,index) in arrayRows(settings[field.key]!)" :key="index"><span v-for="child in field.children" :key="child.key">{{ child.label }} <b>{{ row[child.key] }}</b></span></article></div></div></template>
    </NSpin><p v-if="settings" class="table-note">配置版本 {{ version }}</p>
  </SectionCard>
  <NDrawer v-model:show="show" placement="right" :width="mobile ? '100%' : 540" :mask-closable="!busy" :close-on-esc="!busy"><NDrawerContent title="编辑游戏规则" closable>
    <NAlert v-if="error" type="error" class="drawer-section">{{ error }}<NButton v-if="error.includes('版本冲突')" text @click="show = false; load()">关闭并刷新规则</NButton></NAlert>
    <RuleFields v-model="draft" :fields="fields" />
    <template #footer><div class="action-row"><NButton :disabled="busy" @click="show = false">取消</NButton><NButton type="primary" :loading="busy" @click="save">保存规则</NButton></div></template>
  </NDrawerContent></NDrawer>
</template>
