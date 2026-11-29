<script setup lang="ts">
import { computed,onMounted,ref } from 'vue';
import { NButton,NInput,useDialog } from 'naive-ui';
import ModulePage from '../components/business/ModulePage.vue';
import EditDrawer from '../components/business/EditDrawer.vue';
import RecordsTable from '../components/business/RecordsTable.vue';
import RecordFacts from '../components/business/RecordFacts.vue';
import SectionCard from '../components/SectionCard.vue';
import ListPager from '../components/ListPager.vue';
import { read,createWriter,type KnowledgeCard } from '../api/phase4';
import { clone,pickFields,type Data } from '../api/phase3';
import { aiFields,knowledgeFields,knowledgeTopics,requireText } from '../components/business/phase4Schema';
import { validateFields } from '../components/business/schema';
import { useAction,useLocalPage } from '../composables/workbench';
const {busy,error,run}=useAction(),dialog=useDialog(),write=createWriter(),settings=ref<Data>(),cards=ref<KnowledgeCard[]>([]),version=ref(0),draft=ref<Data>({}),show=ref(false),mode=ref<'settings'|'card'>('settings'),selected=ref('');
const {search,page,pageSize,filtered,rows}=useLocalPage(cards,(r,q)=>(r.title+' '+r.content+' '+r.keywords.join(' ')).toLowerCase().includes(q));
const fields=computed(()=>{if(mode.value==='card')return knowledgeFields;const f=clone(aiFields);f.find(f=>f.key==='quotas')!.children![0]!.options=(settings.value?.quotas as Data[]||[]).map(q=>({value:String(q.rank_id),label:q.rank_level_label+' '+q.rank_name}));return f;});
async function load(){const [s,k]=await Promise.all([read<Data>('/api/ai-assistant/settings'),read<{items:KnowledgeCard[];version:number}>('/api/ai-knowledge-cards')]);settings.value=s;cards.value=k.items;version.value=Math.max(Number(s.version),k.version);}
function open(card?:KnowledgeCard){mode.value='card';selected.value=card?.id||'';draft.value=card?clone(pickFields(card,knowledgeFields)):{topic:'economy',title:'',keywords:[],content:'',enabled:true,priority:100};error.value='';show.value=true;}
function openSettings(){mode.value='settings';draft.value=clone(pickFields(settings.value!,aiFields));draft.value.quotas=(draft.value.quotas as Data[]).map(q=>({rank_id:q.rank_id!,daily_limit:q.daily_limit!}));error.value='';show.value=true;}
async function save(){error.value=validateFields(draft.value,fields.value)||requireText(draft.value,mode.value==='card'?['title','content']:['persona','system_prompt']);if(error.value)return;await run(async()=>{await write(mode.value==='settings'?'/api/ai-assistant/settings':'/api/ai-knowledge-cards'+(selected.value?'/'+encodeURIComponent(selected.value):''),mode.value==='settings'?'PATCH':selected.value?'PUT':'POST',pickFields(draft.value,fields.value),version.value);show.value=false;await load();},'AI 配置已保存');}
async function toggle(card:KnowledgeCard){await run(async()=>{await write('/api/ai-knowledge-cards/'+encodeURIComponent(card.id),'PUT',{...pickFields(card,knowledgeFields),enabled:!card.enabled},version.value);await load();},'知识卡状态已更新');}
function remove(card:KnowledgeCard){dialog.warning({title:'删除知识卡',content:`确认删除“${card.title}”？`,positiveText:'确认删除',negativeText:'取消',onPositiveClick:()=>run(async()=>{await write('/api/ai-knowledge-cards/'+encodeURIComponent(card.id),'DELETE',undefined,version.value);await load();},'知识卡已删除')});}
onMounted(()=>run(load));
</script>
<template><ModulePage title="AI 总监事" description="人设、触发词、职位配额与玩法知识卡。" :busy="busy" :error="error" @refresh="run(load)"><SectionCard title="总监事配置"><template #actions><NButton :disabled="busy||!settings" @click="openSettings">编辑总监事配置</NButton></template><RecordFacts v-if="settings" :data="settings" :keys="['enabled','trigger_prefixes','persona','max_response_chars','timeout_seconds','memory_enabled','batch_message_threshold','max_entries_per_category']"/><RecordsTable :rows="settings?.quotas as Data[]||[]" :columns="['rank_name','rank_level_label',{key:'daily_limit',label:'每日调用上限'}]"/></SectionCard><SectionCard title="玩法知识卡"><template #actions><NButton type="primary" :disabled="busy||!settings" @click="open()">新增知识卡</NButton></template><NInput v-model:value="search" placeholder="搜索标题、关键词或内容" aria-label="搜索知识卡"/><article v-for="card in rows" :key="card.id" class="record-card"><div class="record-heading"><h3>{{card.title}}</h3><span>{{card.enabled?'已启用':'已停用'}}</span></div><p>{{knowledgeTopics.find(t=>t.value===card.topic)?.label||card.topic}} · 优先级 {{card.priority}}</p><p>{{card.keywords.join('、')}}</p><details><summary>查看知识内容</summary><p class="message-content">{{card.content}}</p></details><div class="action-row"><NButton :disabled="busy" @click="open(card)">编辑</NButton><NButton :disabled="busy" @click="toggle(card)">{{card.enabled?'停用':'启用'}}</NButton><NButton type="error" secondary :disabled="busy" @click="remove(card)">删除</NButton></div></article><p v-if="!rows.length">暂无知识卡</p><ListPager v-model:page="page" v-model:page-size="pageSize" :total="filtered.length"/></SectionCard><EditDrawer v-model:show="show" v-model:draft="draft" :title="mode==='settings'?'编辑总监事配置':selected?'编辑知识卡':'新增知识卡'" :fields="fields" :busy="busy" :error="error" @save="save"/></ModulePage></template>
