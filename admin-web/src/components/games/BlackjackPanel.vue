<script setup lang="ts">
import { computed, h, onMounted, ref, watch } from 'vue';
import { NAlert, NButton, NDataTable, NDrawer, NDrawerContent, NEmpty, NFormItem, NInputNumber, NSelect, NSwitch, NTabPane, NTabs, useDialog, type DataTableColumns } from 'naive-ui';
import SectionCard from '../SectionCard.vue';
import { api } from '../../api/client';
import { mutate } from '../../api/workbench';
import { useAction, useMobile } from '../../composables/workbench';

interface Rules { enabled:boolean; maximum_players:number; maximum_opening_guarantee:number; signup_seconds:number; between_seconds:number; delivery_seconds:number; insurance_seconds:number; action_seconds:number; rake_percent:number }
interface Player { name:string; seat:number; result:string; paid:number; payout:number; net:number; rake:number }
interface Hand { number:number; void:boolean; settled_at:string; players:Player[]; guarantee_before:number; guarantee_after:number; dealer_net:number; rake:number; void_actor?:string; void_reason?:string }
interface Game { id:string; group_chat_id:string; version:number; state:string; phase:string; number:number; stake:number; remaining:number; guarantee:number; contributed:number; table:string; hands:Hand[]; rake:number; created_at:string; has_more_hands:boolean; currency:string; reserved:number; added:number; dealer_rake:number; private_delivery:string; stats:Record<string,{name:string;hands:number;paid:number;returned:number;rake:number}> }
const { busy,error,run } = useAction(), mobile = useMobile(), dialog=useDialog();
const handPage=ref(1);
const rules=ref<Rules|null>(null), version=ref(0), tab=ref('current'), games=ref<Game[]>([]), page=ref(1), hasMore=ref(false), selected=ref<Game|null>(null), drawer=ref(false), group=ref<string|null>(null);
const groups=ref<{label:string;value:string}[]>([]);
const fields:{key:Exclude<keyof Rules,'enabled'>;label:string;min:number;max:number}[]=[
  {key:'maximum_players',label:'闲家人数上限',min:1,max:8},
  {key:'maximum_opening_guarantee',label:'开局保证金上限',min:4,max:500},
  {key:'rake_percent',label:'正净收益抽水（%）',min:0,max:100},
  {key:'signup_seconds',label:'首次报名（秒）',min:10,max:3600},
  {key:'between_seconds',label:'手间等待（秒）',min:10,max:3600},
  {key:'delivery_seconds',label:'私牌送达时限（秒）',min:10,max:3600},
  {key:'insurance_seconds',label:'保险购买窗口（秒）',min:10,max:3600},
  {key:'action_seconds',label:'每次行动（秒）',min:10,max:3600},
];
async function loadData(){
  const [config,history,groupList]=await Promise.all([
    api<Rules&{version:number}>('/api/game/blackjack/settings'),
    api<{items:Game[];has_more:boolean;version:number}>(`/api/game/blackjack/history?page=${page.value}&active_only=${tab.value==='current'}`),
    api<{items:{id:string;name:string}[]}>('/api/group-chats'),
  ]);
  const {version:v,...settings}=config; rules.value=settings; version.value=v; games.value=history.items; hasMore.value=history.has_more;
  groups.value=groupList.items.map(g=>({label:g.name,value:g.id}));
}
const load=()=>run(loadData);
async function save(){ if(!rules.value)return; await run(async()=>{ const result=await mutate<Rules&{version:number}>('/api/game/blackjack/settings','PATCH',rules.value,version.value); version.value=result.version; },'21点规则已保存，从新局生效'); }
async function inspect(row:Game){ handPage.value=1; await run(async()=>{ const response=await api<{items:Game[];version:number}>(`/api/game/blackjack/history?game_id=${row.id}`); selected.value=response.items[0]||null; version.value=response.version; drawer.value=true; }); }
async function moreHands(){ const row=selected.value;if(!row)return;await run(async()=>{ const response=await api<{items:Game[]}>(`/api/game/blackjack/history?game_id=${row.id}&hand_page=${handPage.value+1}`);const item=response.items[0];if(item){row.hands.push(...item.hands);row.has_more_hands=item.has_more_hands;handPage.value++;} }); }
function voidHand(end:boolean){ const row=selected.value;if(!row)return;
  dialog.warning({title:end?'作废当前手并结束整局':'作废当前手',content:`仅退回第${row.number}手未结算款项，此前已结算各手保留。${end?'随后返还庄家剩余保证金。':'牌局回到手间等待。'}`,positiveText:'确认作废',negativeText:'取消',onPositiveClick:async()=>{ await run(async()=>{
    await mutate(`/api/game/blackjack/${row.id}/void-hand`,'POST',{number:row.number,end},version.value); drawer.value=false; await loadData();
  },'当前手已作废'); }});
}
const columns:DataTableColumns<Game>=[
  {title:'局号 / 创建时间',key:'id',minWidth:160,render:r=>`${r.id.slice(0,8)} · ${r.created_at.slice(5,16).replace('T',' ')}`},
  {title:'群聊',key:'group_chat_id',minWidth:140,render:r=>groups.value.find(g=>g.value===r.group_chat_id)?.label||r.group_chat_id.slice(0,8)},
  {title:'阶段',key:'phase',minWidth:130,render:r=>['finished','cancelled'].includes(r.state)?'已结束':r.phase},
  {title:'当前手',key:'number',width:85}, {title:'底注',key:'stake',width:80},
  {title:'留局保证金',key:'remaining',width:110,render:r=>r.remaining??r.guarantee},
  {title:'操作',key:'actions',width:90,fixed:'right',render:r=>h(NButton,{size:'small',onClick:()=>inspect(r)},()=> '查看详情')},
];
const filtered=computed(()=>games.value.filter(g=>!group.value||g.group_chat_id===group.value).filter(g=>tab.value==='history'||!['finished','cancelled'].includes(g.state)));
const deliveryNames:Record<string,string>={pending:'待发送',leased:'发送中',failed:'发送失败，等待重试',sent:'已送达',cancelled:'已取消',no_direct_chat:'尚未建立私聊',not_started:'尚未发牌'};
const summaryColumns:DataTableColumns<{name:string;hands:number;paid:number;returned:number;rake:number}>=[{title:'玩家',key:'name',minWidth:100},{title:'有效手数',key:'hands',width:90},{title:'累计投入',key:'paid',width:90},{title:'累计返还',key:'returned',width:90},{title:'累计抽水',key:'rake',width:90}];
const handColumns:DataTableColumns<Player>=[{title:'闲家',key:'name',minWidth:100},{title:'结果',key:'result',width:90},{title:'投入',key:'paid',width:70},{title:'返还',key:'payout',width:70},{title:'抽水',key:'rake',width:70},{title:'净收益',key:'net',width:80}];
watch(tab,()=>{page.value=1;load();});
onMounted(load);
</script>
<template>
  <NAlert v-if="error" type="error" class="drawer-section">{{ error }}<NButton text @click="load">重新读取</NButton></NAlert>
  <NTabs v-model:value="tab" type="line" :animated="false">
    <NTabPane name="current" tab="当前对局"><SectionCard title="公开牌局" description="庄家暗牌在揭牌前隐藏。每手结算后等待庄家继续，手间超时自动结束。">
      <div class="blackjack-toolbar"><NSelect v-model:value="group" clearable :options="groups" placeholder="全部群聊" aria-label="筛选群聊" /><NButton :loading="busy" @click="load">刷新牌局</NButton></div>
      <NDataTable :columns="columns" :data="filtered" :scroll-x="850" :loading="busy" :row-key="r=>r.id" />
    </SectionCard></NTabPane>
    <NTabPane name="history" tab="历史与流水"><SectionCard title="牌局历史" description="每局保留逐手资金核对，作废只退款当前未结算手。返还均含本金且已扣抽水。">
      <NDataTable :columns="columns" :data="filtered" :scroll-x="850" :loading="busy" :row-key="r=>r.id" />
    </SectionCard></NTabPane>
    <NTabPane name="rules" tab="规则设置"><SectionCard title="21点规则" description="保存后从新局生效，正在进行的局使用开局时的规则和抽水。">
      <template v-if="rules"><NFormItem label="允许创建新局"><NSwitch v-model:value="rules.enabled" aria-label="允许创建新局" /></NFormItem>
        <div class="blackjack-fields"><NFormItem v-for="field in fields" :key="field.key" :label="field.label"><NInputNumber v-model:value="rules[field.key]" :min="field.min" :max="field.max" :precision="0" :show-button="false" :input-props="{'aria-label':field.label}" /></NFormItem></div>
        <p>底注为正偶数，每席预留两倍底注；人数由资金计算，最多 8 位闲家。500 仅限制开局保证金，手间单笔补充 1–99999。关闭开关后已有局可正常完成。</p>
        <NButton type="primary" :loading="busy" @click="save">保存规则</NButton>
      </template>
    </SectionCard></NTabPane>
  </NTabs>
  <div v-if="tab!=='rules'" class="blackjack-toolbar"><NButton :disabled="page===1||busy" @click="page--;load()">上一页</NButton><span>第 {{ page }} 页</span><NButton :disabled="!hasMore||busy" @click="page++;load()">下一页</NButton></div>
  <NDrawer v-model:show="drawer" :width="mobile?'100%':760"><NDrawerContent v-if="selected" title="21点牌局详情" closable>
    <NAlert v-if="error" type="error" class="drawer-section">{{ error }}<NButton text @click="inspect(selected!)">重新读取牌局</NButton></NAlert><p class="blackjack-id">局号 {{ selected.id }} · 规则版本 {{ selected.version }}</p><pre class="blackjack-table">{{ selected.table }}</pre>
    <div v-if="selected.version===2 && !['finished','cancelled'].includes(selected.state) && !['手间等待','报名中'].includes(selected.phase)" class="blackjack-toolbar"><NButton type="warning" :disabled="busy" @click="voidHand(false)">作废当前手</NButton><NButton type="error" :disabled="busy" @click="voidHand(true)">作废并结束整局</NButton></div>
    <SectionCard v-if="selected.version===2" title="整局资金流水" :description="`资金单位：${selected.currency}；累计返还包含报名退出退款。`">
      <p>初始保证金 {{ selected.guarantee }} · 追加 {{ selected.added }} · 累计转入 {{ selected.contributed }}</p>
      <p>{{ ['finished','cancelled'].includes(selected.state)?'庄家已返还':'留局保证金（尚未返还）' }} {{ selected.remaining }} · 本手赔付预留 {{ selected.reserved }}</p>
      <p>庄家累计净收益 {{ selected.remaining-selected.contributed }} · 庄家抽水 {{ selected.dealer_rake }} · 系统总抽水 {{ selected.rake }}</p>
      <p>庄家私牌：{{ deliveryNames[selected.private_delivery]||selected.private_delivery }}</p>
      <NDataTable :columns="summaryColumns" :data="Object.values(selected.stats)" :scroll-x="480" />
    </SectionCard>
    <SectionCard v-for="hand in selected.hands" :key="hand.number" :title="`第 ${hand.number} 手 · ${hand.void?'已作废':'已结算'}`" :description="`庄家本手净收益 ${hand.dealer_net} · 系统抽水 ${hand.rake}`">
      <p v-if="hand.void_actor">操作人：{{ hand.void_actor }} · 原因：{{ hand.void_reason }} · {{ hand.settled_at }}</p>
      <NDataTable :columns="handColumns" :data="hand.players" :scroll-x="480" />
      <p>流水校验：闲家投入 {{ hand.players.reduce((s,p)=>s+p.paid,0) }} + 手前保证金 {{ hand.guarantee_before }} = 闲家返还 {{ hand.players.reduce((s,p)=>s+p.payout,0) }} + 留局保证金 {{ hand.guarantee_after }} + 抽水 {{ hand.rake }}</p>
    </SectionCard><NButton v-if="selected.has_more_hands" :loading="busy" @click="moreHands">加载更早各手</NButton><NEmpty v-if="!selected.hands.length" description="还没有已结算手" />
  </NDrawerContent></NDrawer>
</template>
<style scoped>
.blackjack-toolbar{display:flex;align-items:center;gap:12px;margin:16px 0;flex-wrap:wrap}.blackjack-toolbar .n-select{max-width:240px;min-width:160px}.blackjack-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 24px}.blackjack-id{overflow-wrap:anywhere}.blackjack-table{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;line-height:1.8}.blackjack-fields .n-input-number{width:100%}@media(max-width:600px){.blackjack-fields{grid-template-columns:1fr}}
</style>
