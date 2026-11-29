<script setup lang="ts">
import { onMounted,ref } from 'vue';
import { NButton,NInput,NSwitch,useDialog } from 'naive-ui';
import ModulePage from '../components/business/ModulePage.vue';
import EditDrawer from '../components/business/EditDrawer.vue';
import RecordsTable from '../components/business/RecordsTable.vue';
import RecordFacts from '../components/business/RecordFacts.vue';
import SectionCard from '../components/SectionCard.vue';
import ListPager from '../components/ListPager.vue';
import { read,createWriter } from '../api/phase4';
import { clone,pickFields,type Data } from '../api/phase3';
import { birthdayFields,timeError } from '../components/business/phase4Schema';
import { validateFields,validateTimes } from '../components/business/schema';
import { useAction,useLocalPage } from '../composables/workbench';
const {busy,error,run}=useAction(),dialog=useDialog(),write=createWriter(),settings=ref<Data>(),members=ref<Data[]>([]),groups=ref<Data[]>([]),groupVersion=ref(0),draft=ref<Data>({}),show=ref(false),preview=ref('');
const {search,page,pageSize,filtered,rows}=useLocalPage(members,(r,q)=>(String(r.display_name)+' '+r.employee_number).toLowerCase().includes(q));
async function load(){const [s,m,g]=await Promise.all([read<Data>('/api/game/birthday/settings'),read<Data[]>('/api/game/birthday/members'),read<{items:Data[];version:number}>('/api/group-chats')]);settings.value=s;members.value=m;groups.value=g.items;groupVersion.value=g.version;}
function open(){draft.value=clone(pickFields(settings.value!,birthdayFields));error.value='';show.value=true;}
async function save(){error.value=validateFields(draft.value,birthdayFields)||validateTimes(draft.value.greet_times)||timeError(draft.value.preview_time)||((draft.value.greet_times as string[]).length>10?'祝福时刻最多 10 个':'');if(error.value)return;await run(async()=>{await write('/api/game/birthday/settings','PATCH',pickFields(draft.value,birthdayFields),Number(settings.value!.version));show.value=false;await load();},'生日设置已保存');}
async function greet(row:Data,dry:boolean){const perform=()=>run(async()=>{preview.value=(await write<{text:string}>('/api/game/birthday/greet','POST',{platform_id:row.platform_id,dry_run:dry,now:new Date().toISOString()})).text;},dry?'试跑完成（未发送）':'生日祝福已补发');if(dry)await perform();else dialog.warning({title:'补发生日祝福',content:'将实际发放礼金并公告。',positiveText:'确认补发',negativeText:'取消',onPositiveClick:perform});}
async function toggle(g:Data){await run(async()=>{await write('/api/game/birthday/groups/'+encodeURIComponent(String(g.id)),'PATCH',{birthdays_enabled:!g.birthdays_enabled,now:new Date().toISOString()},groupVersion.value);await load();},'群生日开关已更新');}
onMounted(()=>run(load));
</script>
<template><ModulePage title="生日祝福" description="全公司统一礼金、随礼与寿星特权；试跑渲染真实公告文案。" :busy="busy" :error="error" @refresh="run(load)"><SectionCard title="生日规则"><template #actions><NButton :disabled="busy||!settings" @click="open">编辑生日规则</NButton></template><RecordFacts v-if="settings" :data="settings" :keys="['enabled','greet_times','gift_amount','checkin_multiplier','shop_discount_percent','lottery_free_tickets','event_reward_bonus_percent','tips_enabled','tip_max_amount','tip_window_minutes']"/></SectionCard><SectionCard title="群生日公告"><div v-for="g in groups" :key="String(g.id)" class="switch-row"><span>{{g.name}}</span><NSwitch :value="Boolean(g.birthdays_enabled)" :disabled="busy" :aria-label="String(g.name)+'生日公告'" @update:value="toggle(g)"/></div></SectionCard><SectionCard title="生日名单"><NInput v-model:value="search" placeholder="搜索姓名或工号" aria-label="搜索寿星"/><RecordsTable :rows="rows" :columns="['display_name','employee_number','month',{key:'day',label:'生日（日）'},'visibility','is_today']"><template #actions="{row}"><NButton :disabled="busy" @click="greet(row,true)">试跑</NButton><NButton :disabled="busy" @click="greet(row,false)">补发</NButton></template></RecordsTable><ListPager v-model:page="page" v-model:page-size="pageSize" :total="filtered.length"/></SectionCard><SectionCard v-if="preview" title="公告示例预览"><pre class="phase4-preview">{{preview}}</pre></SectionCard><EditDrawer v-model:show="show" v-model:draft="draft" title="编辑生日规则" :fields="birthdayFields" :busy="busy" :error="error" @save="save"/></ModulePage></template>
