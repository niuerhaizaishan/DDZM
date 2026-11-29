<script setup lang="ts">
import { computed, h, onMounted, ref } from 'vue';
import { NAlert, NButton, NDataTable, NDrawer, NDrawerContent, NEmpty, NInput, NSwitch, NTag, useDialog, type DataTableColumns } from 'naive-ui';
import SectionCard from '../SectionCard.vue';
import ListPager from './GamePager.vue';
import { getLibrary, writeLibrary, type Incident, type LibraryKind, type Scene } from '../../api/games';
import { useAction, useLocalPage, useMobile } from '../../composables/workbench';
const props = defineProps<{ kind: LibraryKind }>();
const {busy,error,run} = useAction(), mobile = useMobile(), dialog = useDialog();
const items = ref<(Scene|Incident)[]>([]), version = ref(0), ready = ref(false), show = ref(false), editing = ref<Scene|Incident|null>(null);
const name = ref(''), description = ref(''), keywords = ref(''), enabled = ref(true);
const title = computed(()=>props.kind === 'incidents' ? '事故卡库' : '地点库');
const {search,page,pageSize,filtered,rows} = useLocalPage(items,(item,q)=>`${item.name} ${'description' in item ? item.description + ' ' + item.keywords.join(' ') : ''}`.toLowerCase().includes(q));
const enabledCount = computed(()=>items.value.filter(i=>i.enabled).length);
async function loadData() { const result = await getLibrary(props.kind); items.value = result.items; version.value = result.version!; ready.value = true; }
const load = ()=>run(loadData);
function open(item?: Scene|Incident) { editing.value = item || null; name.value = item?.name || ''; description.value = item && 'description' in item ? item.description : ''; keywords.value = item && 'keywords' in item ? item.keywords.join('\n') : ''; enabled.value = item?.enabled ?? true; error.value = ''; show.value = true; }
function payload(item: Scene|Incident) { return {name:item.name,enabled:!item.enabled,...('description' in item ? {description:item.description,keywords:item.keywords} : {})}; }
async function save() {
  if (!name.value.trim()) { error.value = '请填写名称'; return; }
  const incident = props.kind === 'incidents';
  const words = keywords.value.split('\n').map(w=>w.trim()).filter(Boolean);
  if (incident && (!description.value.trim() || !words.length)) { error.value = '请填写事故描述与至少一个关键词'; return; }
  const body = {name:name.value.trim(),...(incident ? {description:description.value.trim(),keywords:words} : {}),...(editing.value ? {enabled:enabled.value} : {})};
  await run(async()=> { await writeLibrary(props.kind,editing.value?'PUT':'POST',body,version.value,editing.value?.id); show.value = false; await loadData(); },'已保存');
}
function toggle(item: Scene|Incident) { void run(async()=> { await writeLibrary(props.kind,'PUT',payload(item),version.value,item.id); await loadData(); },'启用状态已更新'); }
function remove(item: Scene|Incident) { dialog.warning({ title:'删除确认',content:`确认删除「${item.name}」？`,positiveText:'确认删除',negativeText:'取消',onPositiveClick:()=>run(async()=> { await writeLibrary(props.kind,'DELETE',undefined,version.value,item.id); await loadData(); },'已删除') }); }
function actions(item: Scene|Incident) { return h('div',{class:'action-row'},[h(NButton,{size:'small',disabled:busy.value,onClick:()=>open(item)},()=> '编辑'),h(NButton,{size:'small',disabled:busy.value,onClick:()=>toggle(item)},()=>item.enabled?'停用':'启用'),h(NButton,{size:'small',type:'error',secondary:true,disabled:busy.value,onClick:()=>remove(item)},()=> '删除')]); }
const columns = computed<DataTableColumns<Scene|Incident>>(()=>[
  {title:'名称',key:'name',minWidth:150},...(props.kind === 'incidents' ? [{title:'描述',key:'description',minWidth:200},{title:'关键词',key:'keywords',minWidth:150,render:(item:Scene|Incident)=>'keywords' in item ? item.keywords.join('、') : ''}] : []),
  {title:'状态',key:'enabled',width:90,render:item=>h(NTag,{type:item.enabled?'success':'default',size:'small'},()=>item.enabled?'启用':'停用')}, {title:'操作',key:'actions',width:230,render:actions},
]);
onMounted(load);
</script>
<template>
  <SectionCard :title="title" :description="kind === 'scenes' ? '每局随机抽取 7 个启用地点；请至少保留 7 个启用地点。' : '关键词每行一个；启用的事故卡可供新局抽取。'">
    <template #actions><div class="action-row"><NButton :loading="busy" :disabled="show" @click="load">刷新列表</NButton><NButton type="primary" :disabled="!ready || busy" @click="open()">{{ kind === 'incidents' ? '新增事故卡' : '新增地点' }}</NButton></div></template>
    <NAlert v-if="error && !show" type="error">{{ error }}</NAlert><NAlert v-if="kind === 'scenes' && ready" :type="enabledCount < 7 ? 'warning' : 'info'">当前启用 {{ enabledCount }} 个地点{{ enabledCount < 7 ? '，不足 7 个，玩家无法开始新局。' : '，已满足新局要求。' }}</NAlert>
    <div class="filter-row"><NInput v-model:value="search" clearable :placeholder="`搜索${title}`" :input-props="{'aria-label':`搜索${title}`}" /></div>
    <NDataTable v-if="!mobile" :columns="columns" :data="rows" :loading="busy" :row-key="r=>r.id" :scroll-x="kind === 'incidents' ? 830 : 500" />
    <div v-else class="record-list"><article v-for="item in rows" :key="item.id" class="record-card"><div class="record-line"><h3>{{ item.name }}</h3><NTag :type="item.enabled ? 'success' : 'default'">{{ item.enabled ? '启用' : '停用' }}</NTag></div><template v-if="'description' in item"><p>{{ item.description }}</p><p class="record-sub">关键词：{{ item.keywords.join('、') }}</p></template><div class="action-row"><NButton size="small" :disabled="busy" @click="open(item)">编辑</NButton><NButton size="small" :disabled="busy" @click="toggle(item)">{{ item.enabled ? '停用' : '启用' }}</NButton><NButton size="small" type="error" secondary :disabled="busy" @click="remove(item)">删除</NButton></div></article><NEmpty v-if="!rows.length" description="暂无匹配记录" /></div>
    <ListPager :disabled="busy" v-model:page="page" v-model:page-size="pageSize" :total="filtered.length" />
  </SectionCard>
  <NDrawer v-model:show="show" :width="mobile ? '100%' : 520" :mask-closable="!busy" :close-on-esc="!busy"><NDrawerContent :title="`${editing ? '编辑' : '新增'}${kind === 'incidents' ? '事故卡' : '地点'}`" closable><NAlert v-if="error" type="error" class="drawer-section">{{ error }}<NButton v-if="error.includes('版本冲突')" text @click="show = false; load()">关闭并刷新列表</NButton></NAlert><div class="form-stack"><label class="field">名称<NInput v-model:value="name" :maxlength="kind === 'scenes' ? 64 : undefined" :input-props="{'aria-label':'名称'}" /></label><template v-if="kind === 'incidents'"><label class="field">事故描述<NInput v-model:value="description" type="textarea" :input-props="{'aria-label':'事故描述'}" /></label><label class="field">关键词（每行一个）<NInput v-model:value="keywords" type="textarea" :input-props="{'aria-label':'关键词（每行一个）'}" /></label></template><div v-if="editing" class="switch-row"><span>启用</span><NSwitch v-model:value="enabled" aria-label="启用条目" /></div></div><template #footer><div class="action-row"><NButton :disabled="busy" @click="show = false">取消</NButton><NButton type="primary" :loading="busy" @click="save">保存{{ kind === 'incidents' ? '事故卡' : '地点' }}</NButton></div></template></NDrawerContent></NDrawer>
</template>
