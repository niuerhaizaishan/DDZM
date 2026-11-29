<script setup lang="ts">
import { useQueuedRead } from '../composables/business';
import { tabAttributes } from '../components/games/tabAttributes';
import { computed,onMounted,ref,watch } from 'vue';
import { NAlert,NButton,NEmpty,NSelect,NTabPane,NTabs,useDialog } from 'naive-ui';
import PageHeader from '../components/PageHeader.vue';
import SectionCard from '../components/SectionCard.vue';
import BusinessFields from '../components/business/BusinessFields.vue';
import RecordFacts from '../components/business/RecordFacts.vue';
import GamePager from '../components/games/GamePager.vue';
import { allowanceFields,fineFields,validateFields } from '../components/business/schema';
import { clone,getConfig,saveConfig,getFines,revokeFine,pickFields,type Data } from '../api/phase3';
import { api } from '../api/client';
import type { Page } from '../api/workbench';
import { useAction } from '../composables/workbench';
const {busy,error,run}=useAction(), dialog=useDialog(),tab=ref('allowance'),allowance=ref<Data>({}),fine=ref<Data>({}),allowanceVersion=ref(0),fineVersion=ref(0),loaded=ref(false),ranks=ref<{id:string;name:string;level_label:string;sort_order:number}[]>([]),records=ref<Page<Data>>(),page=ref(1),size=ref(20);
const refresh=useQueuedRead(busy,run);
const fields=computed(()=>{const f=clone(fineFields); f.find(f=>f.key==='rank_quotas')!.options=ranks.value.map(r=>({label:`${r.level_label} ${r.name}`,value:r.id}));return f;});
async function readRecords(){records.value=await getFines(page.value,size.value);}
async function read(){const [a,f,r]=await Promise.all([getConfig('department-allowances/settings'),getConfig('discipline-fine/settings'),api<typeof ranks.value>('/api/game/ranks')]);allowance.value=pickFields(a,allowanceFields);fine.value=pickFields(f,fineFields);allowanceVersion.value=a.version;fineVersion.value=f.version;ranks.value=r; const defaults:Record<number,number>={1:0,2:1,3:2,4:3,5:3,6:5,7:5,8:8,9:8,10:10,11:20};const quotas=fine.value.rank_quotas as Data;for(const rank of r)quotas[rank.id]??=defaults[rank.sort_order]??0;await readRecords();loaded.value=true;}
async function save(isFine:boolean){const draft=isFine?fine.value:allowance.value, schema=isFine?fields.value:allowanceFields;error.value=validateFields(draft,schema);if(error.value)return;await run(async()=>{const result=await saveConfig(isFine?'discipline-fine/settings':'department-allowances/settings',pickFields(draft,schema),isFine?fineVersion.value:allowanceVersion.value);fineVersion.value=result.version;allowanceVersion.value=result.version;},'配置已保存');}
function revoke(record:Data){dialog.warning({title:'确认撤销罚款',content:'将全额退还实扣摸鱼币，不追回执法者已得抽成。',positiveText:'确认撤销',negativeText:'取消',onPositiveClick:()=>run(async()=>{await revokeFine(String(record.id));await readRecords();},'罚款已撤销')});}
watch(page,()=>refresh(readRecords));watch(size,()=>{page.value=1;refresh(readRecords);});onMounted(()=>refresh(read));
</script>
<template><div class="page business-page"><PageHeader title="部门津贴" description="按部门津贴绑定发放；津贴与风纪执法抽成共享每日封顶。"><NButton :loading="busy" @click="run(read)">重新加载</NButton></PageHeader><NAlert v-if="error" type="error">{{error}}<NButton v-if="error.includes('版本冲突')" text @click="run(read)">刷新配置</NButton></NAlert><NTabs v-model:value="tab" type="line" class="business-tabs"><NTabPane name="allowance" :tab-props="tabAttributes('allowance',tab)" tab="津贴设置"><SectionCard key="allowance" title="津贴参数与触发条件"><BusinessFields v-if="loaded" v-model="allowance" :fields="allowanceFields" :disabled="busy"/><div class="action-row drawer-section"><NButton type="primary" :loading="busy" :disabled="!loaded" @click="save(false)">保存津贴设置</NButton></div></SectionCard></NTabPane><NTabPane name="fine" :tab-props="tabAttributes('fine',tab)" tab="风纪罚款"><SectionCard key="fine" title="风纪罚款设置" description="余额不足时扣到 0；职级配额为 0 时无执法权限。"><BusinessFields v-if="loaded" v-model="fine" :fields="fields" :disabled="busy"/><div class="action-row drawer-section"><NButton type="primary" :loading="busy" :disabled="!loaded" @click="save(true)">保存罚款设置</NButton></div></SectionCard><SectionCard title="罚款记录"><div class="business-filter"><NSelect v-model:value="size" aria-label="每页条数" :options="[10,20,50,100].map(v=>({label:`每页 ${v} 条`,value:v}))"/></div><article v-for="(record,i) in records?.items" :key="i" class="record-card"><RecordFacts :data="record"/><NButton v-if="!record.revoked_at" type="error" secondary :disabled="busy" @click="revoke(record)">撤销罚款</NButton><p v-else class="muted">已撤销</p></article><NEmpty v-if="!records?.items.length" description="暂无罚款记录"/><GamePager v-model:page="page" v-model:page-size="size" :total="records?.total||0" :disabled="busy"/></SectionCard></NTabPane></NTabs></div></template>
