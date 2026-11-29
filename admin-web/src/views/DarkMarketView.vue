<script setup lang="ts">
import { useQueuedRead } from '../composables/business';
import { computed,onMounted,ref,watch } from 'vue';
import { NAlert,NButton,NDrawer,NDrawerContent,NEmpty,NSelect,NTag,useDialog } from 'naive-ui';
import PageHeader from '../components/PageHeader.vue';
import SectionCard from '../components/SectionCard.vue';
import RuleCard from '../components/business/RuleCard.vue';
import RecordFacts from '../components/business/RecordFacts.vue';
import GamePager from '../components/games/GamePager.vue';
import { marketFields,stateLabel,validateTimes } from '../components/business/schema';
import { getConfig,getMarket,getMarketDetail,marketAction,type MarketListing,type Data,clone } from '../api/phase3';
import { api } from '../api/client';
import { type Group,type Page } from '../api/workbench';
import { useAction,useMobile } from '../composables/workbench';
const {busy,error,run}=useAction(),dialog=useDialog(),mobile=useMobile();
const refresh=useQueuedRead(busy,run);
const status=ref(''),page=ref(1),size=ref(20),list=ref<Page<MarketListing>>(),detail=ref<MarketListing>(),show=ref(false),groups=ref<Group[]>([]);
const ranks=ref<{id:string;name:string;level_label:string}[]>([]);
const statuses=['active','awaiting_receipt','complaint_pending','sold','complained','unsold','force_delisted'];
const fields=computed(()=>{const f=clone(marketFields);f.find(f=>f.key==='announcement_group_id')!.options=groups.value.filter(g=>g.listening_enabled&&g.chatroom_id&&!(g as Group&{deleted_at?:string}).deleted_at).map(g=>({label:g.name,value:g.id}));f.find(f=>f.key==='rank_limits')!.children!.find(f=>f.key==='rank_id')!.options=ranks.value.map(r=>({label:`${r.level_label} ${r.name}`,value:r.id}));return f;});
async function read() {list.value=await getMarket(status.value,page.value,size.value);}
async function open(item:MarketListing) {await run(async()=>{detail.value=await getMarketDetail(item.id);show.value=true;});}
function act(item:MarketListing,action:'force-delist'|'complaint/approve'|'complaint/reject') { dialog.warning({title:action==='force-delist'?'确认强制下架':action.endsWith('approve')?'确认投诉成立':'确认驳回投诉',content:action==='force-delist'?'商品将停止竞价，相关资金按交易规则退回。':action.endsWith('approve')?'将执行退款与卖家处罚，请核对交易和报价链。':'驳回后将按正常交易流程结算。',positiveText:'确认执行',negativeText:'取消',onPositiveClick:()=>run(async()=>{const version=action==='force-delist'?(await getConfig('dark-market/settings')).version:undefined;await marketAction(item.id,action,version); await read();if(show.value)detail.value=await getMarketDetail(item.id);},'交易已处理')}); }
function validate(d:Data) { if(d.enabled&&!d.announcement_group_id)return '启用前请选择唯一播报群';const unit=({minute:1,hour:60,day:1440} as Record<string,number>)[String(d.disclosure_duration_unit)]||0;if(Number(d.disclosure_duration_value)*unit>43200)return '公开确认时长不可超过 30 天';if(d.push_enabled){if(!d.announcement_group_id)return '定时推送需配置播报群';return validateTimes(d.push_times);}return ''; }
watch(status,()=>{page.value=1;refresh(read);});watch(size,()=>{page.value=1;refresh(read);});watch(page,()=>refresh(read));
onMounted(()=>run(async()=>{const [g,r]=await Promise.all([api<{items:Group[]}>('/api/group-chats'),api<typeof ranks.value>('/api/game/ranks')]);groups.value=g.items;ranks.value=r;await read();}));
</script>
<template><div class="page business-page"><PageHeader title="暗网交易所" description="核对交易、报价链与收货投诉，管理交易所规则。"><NButton :loading="busy" @click="run(read)">刷新交易</NButton></PageHeader><RuleCard path="dark-market/settings" title="交易所规则" :fields="fields" :validate="validate"/>
<SectionCard title="交易记录"><div class="business-filter"><NSelect v-model:value="status" aria-label="交易状态" :options="[{label:'全部状态',value:''},...statuses.map(v=>({label:stateLabel(v),value:v}))]"/><NSelect v-model:value="size" aria-label="每页条数" :options="[10,20,50,100].map(v=>({label:`每页 ${v} 条`,value:v}))"/></div><NAlert v-if="error" type="error">{{error}}</NAlert><div class="record-list"><article v-for="item in list?.items" :key="item.id" class="record-card"><div class="record-line"><h3>#{{item.public_number}} {{item.name}}</h3><NTag>{{stateLabel(item.state)}}</NTag></div><RecordFacts :data="item" :keys="['seller_display_name','seller_employee_number','current_bidder_display_name','starting_price','final_amount','fee_amount','created_at','ends_at','receipt_deadline']"/><div class="action-row"><NButton :disabled="busy" @click="open(item)">交易详情</NButton><NButton v-if="item.state==='active'" type="error" secondary :disabled="busy" @click="act(item,'force-delist')">强制下架</NButton><template v-if="item.state==='complaint_pending'"><NButton type="error" secondary :disabled="busy" @click="act(item,'complaint/approve')">投诉成立</NButton><NButton :disabled="busy" @click="act(item,'complaint/reject')">驳回投诉</NButton></template></div></article><NEmpty v-if="!list?.items.length" description="没有符合条件的交易"/></div><GamePager v-model:page="page" v-model:page-size="size" :total="list?.total||0" :disabled="busy"/></SectionCard>
<NDrawer v-model:show="show" placement="right" :width="mobile?'100%':680"><NDrawerContent title="交易与报价链" closable><template v-if="detail"><NAlert v-if="error" type="error">{{error}}</NAlert><RecordFacts :data="detail"/><h3>报价链</h3><article v-for="(bid,i) in detail.bids" :key="i" class="record-card"><strong>第 {{i+1}} 次报价</strong><RecordFacts :data="bid"/></article><NEmpty v-if="!detail.bids?.length" description="暂无报价"/><h3>相关余额流水</h3><article v-for="(entry,i) in detail.balance_transactions as Data[]||[]" :key="i" class="record-card"><RecordFacts :data="entry"/></article><div class="action-row" v-if="detail.state==='complaint_pending'"><NButton type="error" :disabled="busy" @click="act(detail,'complaint/approve')">投诉成立</NButton><NButton :disabled="busy" @click="act(detail,'complaint/reject')">驳回投诉</NButton></div></template></NDrawerContent></NDrawer></div></template>
