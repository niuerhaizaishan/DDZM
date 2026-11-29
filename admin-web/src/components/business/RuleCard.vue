<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { NAlert,NButton,NDrawer,NDrawerContent,NEmpty } from 'naive-ui';
import SectionCard from '../SectionCard.vue';
import BusinessFields from './BusinessFields.vue';
import RecordFacts from './RecordFacts.vue';
import { validateFields } from './schema';
import { clone,getConfig,saveConfig,pickFields,type Data,type Field } from '../../api/phase3';
import { useAction,useMobile } from '../../composables/workbench';
const props=defineProps<{path:string;title:string;fields:Field[];description?:string;bodyVersion?:boolean;validate?:(draft:Data)=>string}>();
const emit=defineEmits<{saved:[]}>();
const {busy,error,run}=useAction(), mobile=useMobile();
const data=ref<Data|null>(null),draft=ref<Data>({}),show=ref(false),version=ref(0);
function displayFields(value:Data,fields:Field[]):Data {const result={...value};for(const f of fields){if(f.kind==='select')result[f.key]=f.options?.find(o=>o.value===value[f.key])?.label??value[f.key]!;else if(f.kind==='checks')result[f.key]=(value[f.key] as string[]||[]).map(v=>f.options?.find(o=>o.value===v)?.label||v);}return result;}
async function load() { return run(async()=>{ const result=await getConfig(props.path); data.value=result; version.value=result.version; }); }
async function open() { if(!await load())return; draft.value=clone(pickFields(data.value!,props.fields)); show.value=true; }
async function save() { error.value=validateFields(draft.value,props.fields)||props.validate?.(draft.value)||''; if(error.value)return; await run(async()=>{const body=pickFields(draft.value,props.fields); if(props.bodyVersion)body.version=version.value; const result=await saveConfig(props.path,body,props.bodyVersion?undefined:version.value); data.value={...draft.value,...result}; version.value=result.version;show.value=false;emit('saved');},'配置已保存'); }
onMounted(load);
</script>
<template><SectionCard :title="title" :description="description"><template #actions><NButton :loading="busy" :disabled="show" @click="open">编辑{{title}}</NButton></template><NAlert v-if="error&&!show" type="error">{{error}}<NButton text @click="load">重试</NButton></NAlert><template v-if="data"><RecordFacts :data="displayFields(data,fields)" :keys="fields.map(f=>f.key)"/><div v-for="field in fields.filter(f=>f.children||f.kind==='map')" :key="field.key"><h3>{{field.label}}</h3><div v-if="Array.isArray(data[field.key])" class="rule-array-grid"><article v-for="(row,i) in data[field.key] as Data[]" :key="i"><RecordFacts :data="displayFields(row,field.children||[])" :keys="field.children?.map(f=>f.key)"/></article></div><p v-else>{{Object.entries(data[field.key]||{}).map(([k,v])=>`${field.options?.find(o=>o.value===k)?.label||k}：${v}`).join(' · ')}}</p></div><p class="table-note">配置版本 {{version}}</p></template><NEmpty v-else description="尚未加载配置"/></SectionCard>
<NDrawer v-model:show="show" placement="right" :width="mobile?'100%':560" :mask-closable="!busy" :close-on-esc="!busy"><NDrawerContent :title="'编辑'+title" closable><NAlert v-if="error" type="error">{{error}}<NButton v-if="error.includes('版本冲突')" text @click="show=false;load()">关闭并刷新</NButton></NAlert><BusinessFields v-model="draft" :fields="fields" :disabled="busy"/><template #footer><NButton :disabled="busy" @click="show=false">取消</NButton><NButton type="primary" :loading="busy" @click="save">保存配置</NButton></template></NDrawerContent></NDrawer></template>
