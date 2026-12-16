<script setup lang="ts">
import { computed, h, onMounted, ref, watch } from 'vue';
import { NAlert, NButton, NDataTable, NDrawer, NDrawerContent, NEmpty, NFormItem, NInputNumber, NSelect, NSwitch, NTabPane, NTabs, useDialog, type DataTableColumns } from 'naive-ui';
import SectionCard from '../SectionCard.vue';
import { api } from '../../api/client';
import { mutate } from '../../api/workbench';
import { useAction, useMobile } from '../../composables/workbench';

interface Rules { enabled:boolean; maximum_players:number; maximum_buy_in:number; maximum_opening_guarantee:number; signup_seconds:number; predeal_seconds:number; betting_seconds:number; reminder_seconds:number; action_seconds:number; rake_percent:number }
interface PublicHand { user_id:string; seat:number; index:number; cards:[string,number][]; amount:number; state:string; result?:string }
interface SideBet { id:string; user_id:string; seat:number; amount:number; result?:string }
interface Flow { name:string; hands:number; paid:number; returned:number; rake:number; refunded?:number; net?:number }
interface Audit { total:number; refunded:number; payout:number; rake:number; verified:boolean }
interface Player { name:string; seat:number; result:string; paid:number; payout:number; net:number; rake:number }
interface Hand { number:number; void:boolean; settled_at:string; players:Player[]; guarantee_before:number; guarantee_after:number; dealer_net:number; rake:number; void_actor?:string; void_reason?:string }
interface Game { id:string; group_chat_id:string; version:number; state:string; phase:string; number:number; stake:number; remaining:number; guarantee:number; contributed:number; table:string; hands:Hand[]; rake:number; created_at:string; has_more_hands:boolean; currency:string; reserved:number; added:number; dealer_rake:number; private_delivery:string; stats:Record<string,Flow>; public_hands?:PublicHand[]; side_bets?:SideBet[]; audit?:Audit; audit_error?:string; transactions?:{memo:string;user_id:string;amount:number;source:string}[] }
const { busy,error,run } = useAction(), mobile = useMobile(), dialog=useDialog();
const handPage=ref(1);
const rules=ref<Rules|null>(null), version=ref(0), tab=ref('current'), games=ref<Game[]>([]), page=ref(1), hasMore=ref(false), selected=ref<Game|null>(null), drawer=ref(false), group=ref<string|null>(null);
const groups=ref<{label:string;value:string}[]>([]);
const fields:{key:Exclude<keyof Rules,'enabled'>;label:string;min:number;max:number}[]=[
  {key:'maximum_buy_in',label:'闲家带入上限',min:1,max:99999},
  {key:'maximum_players',label:'闲家人数上限',min:1,max:8},
  {key:'maximum_opening_guarantee',label:'开局保证金上限',min:1,max:99999},
  {key:'rake_percent',label:'正净收益抽水（%）',min:0,max:100},
  {key:'signup_seconds',label:'首次报名（秒）',min:10,max:3600},
  {key:'reminder_seconds',label:'封盘前提醒（秒）',min:10,max:59},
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
  dialog.warning({title:row.version===3?'作废本局':end?'作废当前手并结束整局':'作废当前手',content:row.version===3?'退回庄家保证金、闲家底注和追加款、全部外围本金；已退款不重复返还。':`仅退回第${row.number}手未结算款项，此前已结算各手保留。${end?'随后返还庄家剩余保证金。':'牌局回到手间等待。'}`,positiveText:'确认作废',negativeText:'取消',onPositiveClick:async()=>{ await run(async()=>{
    const result=await mutate<{ok:boolean;pending?:boolean}>(`/api/game/blackjack/${row.id}/void-hand`,'POST',{number:row.number,end},version.value); if(result.pending)throw new Error('资金校验异常，退款待核对'); drawer.value=false; await loadData();
  },'当前手已作废'); }});
}
const columns:DataTableColumns<Game>=[
  {title:'局号 / 创建时间',key:'id',minWidth:160,render:r=>`${r.id.slice(0,8)} · ${r.created_at.slice(5,16).replace('T',' ')}`},
  {title:'群聊',key:'group_chat_id',minWidth:140,render:r=>groups.value.find(g=>g.value===r.group_chat_id)?.label||r.group_chat_id.slice(0,8)},
  {title:'阶段',key:'phase',minWidth:130,render:r=>['finished','cancelled'].includes(r.state)?'已结束':r.phase},
  {title:'当前手',key:'number',width:85}, {title:'单手金额',key:'stake',width:90,render:r=>r.version===3?'各闲家自定':r.stake},
  {title:'留局保证金',key:'remaining',width:110,render:r=>r.remaining??r.guarantee},
  {title:'操作',key:'actions',width:90,fixed:'right',render:r=>h(NButton,{size:'small',onClick:()=>inspect(r)},()=> '查看详情')},
];
const filtered=computed(()=>games.value.filter(g=>!group.value||g.group_chat_id===group.value).filter(g=>tab.value==='history'||!['finished','cancelled'].includes(g.state)));
const deliveryNames:Record<string,string>={pending:'待发送',leased:'发送中',failed:'发送失败，等待重试',sent:'已送达',cancelled:'已取消',no_direct_chat:'尚未建立私聊',not_started:'尚未发牌'};
const summaryColumns:DataTableColumns<{name:string;hands:number;paid:number;returned:number;rake:number}>=[{title:'玩家',key:'name',minWidth:100},{title:'有效手数',key:'hands',width:90},{title:'累计投入',key:'paid',width:90},{title:'累计返还',key:'returned',width:90},{title:'累计抽水',key:'rake',width:90}];
const handColumns:DataTableColumns<Player>=[{title:'闲家',key:'name',minWidth:100},{title:'结果',key:'result',width:90},{title:'投入',key:'paid',width:70},{title:'返还',key:'payout',width:70},{title:'抽水',key:'rake',width:70},{title:'净收益',key:'net',width:80}];
const resultNames:Record<string,string>={win:'胜',loss:'负',push:'和',void:'作废',active:'待行动',stood:'停牌',bust:'爆牌',twenty_one:'21点'};
function cardsText(cards:[string,number][]){const suits:Record<string,string>={spades:'♠',hearts:'♥',clubs:'♣',diamonds:'♦'};const ranks:Record<number,string>={11:'J',12:'Q',13:'K',14:'A'};return cards.map(([s,r])=>`${suits[s]||s}${ranks[r]||r}`).join(' ');}
const publicColumns:DataTableColumns<PublicHand>=[{title:'手牌',key:'seat',width:95,render:r=>{const hands=selected.value?.public_hands||[];return `闲家${r.seat}${hands.filter(h=>h.seat===r.seat).length>1?String.fromCharCode(65+r.index):''}`}},{title:'玩家',key:'user_id',minWidth:100,render:r=>selected.value?.stats[r.user_id]?.name||r.user_id.slice(0,8)},{title:'明牌',key:'cards',minWidth:140,render:r=>cardsText(r.cards)},{title:'赌注',key:'amount',width:80},{title:'状态 / 结果',key:'state',width:110,render:r=>resultNames[r.result||r.state]||r.state}];
const betColumns:DataTableColumns<SideBet>=[{title:'观众',key:'user_id',minWidth:100,render:r=>selected.value?.stats[r.user_id]?.name||r.user_id.slice(0,8)},{title:'目标',key:'seat',width:90,render:r=>`闲家${r.seat}A`},{title:'本金',key:'amount',width:90},{title:'结果',key:'result',width:85,render:r=>r.result?resultNames[r.result]:'待结算'}];
const flowColumns:DataTableColumns<Flow>=[{title:'玩家',key:'name',minWidth:100},{title:'总投入',key:'paid',width:90},{title:'总返还（含退款）',key:'returned',width:145},{title:'抽水',key:'rake',width:80},{title:'净收益',key:'net',width:90,render:r=>r.returned-r.paid}];
const transactionColumns:DataTableColumns<{memo:string;user_id:string;amount:number;source:string}>=[{title:'玩家',key:'user_id',minWidth:100,render:r=>selected.value?.stats[r.user_id]?.name||r.user_id.slice(0,8)},{title:'金额',key:'amount',width:90},{title:'类型',key:'source',minWidth:110,render:r=>({blackjack_stake:'锁款',blackjack_payout:'结算',blackjack_refund:'退款'}[r.source]||r.source)},{title:'流水关联号',key:'memo',minWidth:180,ellipsis:{tooltip:true}}];
watch(tab,()=>{page.value=1;load();});
onMounted(load);
</script>
<template>
  <NAlert v-if="error" type="error" class="drawer-section">{{ error }}<NButton text @click="load">重新读取</NButton></NAlert>
  <NTabs v-model:value="tab" type="line" :animated="false">
    <NTabPane name="current" tab="当前对局"><SectionCard title="公开牌局" description="全明牌，每次一张；外围统一封盘后，闲家依次行动。旧局继续使用原规则。">
      <div class="blackjack-toolbar"><NSelect v-model:value="group" clearable :options="groups" placeholder="全部群聊" aria-label="筛选群聊" /><NButton :loading="busy" @click="load">刷新牌局</NButton></div>
      <NDataTable :columns="columns" :data="filtered" :scroll-x="850" :loading="busy" :row-key="r=>r.id" />
    </SectionCard></NTabPane>
    <NTabPane name="history" tab="历史与流水"><SectionCard title="牌局历史" description="新局保留各手、每笔外围和资金校验；返还包含本金且已扣抽水。">
      <NDataTable :columns="columns" :data="filtered" :scroll-x="850" :loading="busy" :row-key="r=>r.id" />
    </SectionCard></NTabPane>
    <NTabPane name="rules" tab="规则设置"><SectionCard title="21点规则" description="保存后从新局生效，正在进行的局使用开局时的规则和抽水。">
      <template v-if="rules"><NFormItem label="允许创建新局"><NSwitch v-model:value="rules.enabled" aria-label="允许创建新局" /></NFormItem>
        <div class="blackjack-fields"><NFormItem v-for="field in fields" :key="field.key" :label="field.label"><NInputNumber v-model:value="rules[field.key]" :min="field.min" :max="field.max" :precision="0" :show-button="false" :input-props="{'aria-label':field.label}" /></NFormItem></div>
        <p>每位闲家报名时自定金额，默认最多8位；保证金承保额度不足时暂不加入、不扣款，可由庄家追加保证金后重试，或降低报名金额。外围仅在发牌前开放60秒，发出首张明牌后闲家开始行动。每人最多分牌3次，各手可加倍；当前两张牌无需相同即可分。关闭开关后已有局正常完成。</p>
        <NButton type="primary" :loading="busy" @click="save">保存规则</NButton>
      </template>
    </SectionCard></NTabPane>
  </NTabs>
  <div v-if="tab!=='rules'" class="blackjack-toolbar"><NButton :disabled="page===1||busy" @click="page--;load()">上一页</NButton><span>第 {{ page }} 页</span><NButton :disabled="!hasMore||busy" @click="page++;load()">下一页</NButton></div>
  <NDrawer v-model:show="drawer" :width="mobile?'100%':760"><NDrawerContent v-if="selected" title="21点牌局详情" closable>
    <NAlert v-if="error" type="error" class="drawer-section">{{ error }}<NButton text @click="inspect(selected!)">重新读取牌局</NButton></NAlert><p class="blackjack-id">局号 {{ selected.id }} · 规则版本 {{ selected.version }}</p><pre class="blackjack-table">{{ selected.table }}</pre>
    <div v-if="selected.version===2 && !['finished','cancelled'].includes(selected.state) && !['手间等待','报名中'].includes(selected.phase)" class="blackjack-toolbar"><NButton type="warning" :disabled="busy" @click="voidHand(false)">作废当前手</NButton><NButton type="error" :disabled="busy" @click="voidHand(true)">作废并结束整局</NButton></div>
    <template v-if="selected.version===3">
      <NAlert v-if="selected.audit_error" type="error">资金校验未通过：{{ selected.audit_error }}。尚未完成结算，请核对原始流水。</NAlert>
      <div v-if="!['finished','cancelled'].includes(selected.state) && selected.phase!=='待结算'" class="blackjack-toolbar"><NButton type="error" :disabled="busy" @click="voidHand(true)">作废本局并退款</NButton></div>
      <SectionCard title="资金流水" description="总返还包含此前退款。">
        <NDataTable :columns="flowColumns" :data="Object.values(selected.stats)" :scroll-x="520" />
        <p v-if="selected.audit">流水校验：返还 {{ selected.audit.payout }} ＋ 已退款 {{ selected.audit.refunded }} ＋ 抽水 {{ selected.audit.rake }} ＝ 总锁款 {{ selected.audit.total }} {{ selected.audit.verified?'✓':'' }}</p>
      </SectionCard>
      <SectionCard title="各手明牌"><NDataTable :columns="publicColumns" :data="selected.public_hands||[]" :scroll-x="520" /></SectionCard>
      <SectionCard title="外围投注"><NDataTable :columns="betColumns" :data="selected.side_bets||[]" :pagination="{pageSize:10}" :row-key="r=>r.id" :scroll-x="400" /></SectionCard>
      <SectionCard title="逐笔扣退记录"><NDataTable :columns="transactionColumns" :data="selected.transactions||[]" :pagination="{pageSize:10}" :row-key="r=>r.memo" :scroll-x="520" /></SectionCard>
    </template>
    <SectionCard v-if="selected.version===2" title="整局资金流水" :description="`资金单位：${selected.currency}；累计返还包含报名退出退款。`">
      <p>初始保证金 {{ selected.guarantee }} · 追加 {{ selected.added }} · 累计转入 {{ selected.contributed }}</p>
      <p>{{ ['finished','cancelled'].includes(selected.state)?'庄家已返还':'留局保证金（尚未返还）' }} {{ selected.remaining }} · 本手赔付预留 {{ selected.reserved }}</p>
      <p>庄家累计净收益 {{ selected.remaining-selected.contributed }} · 庄家抽水 {{ selected.dealer_rake }} · 系统总抽水 {{ selected.rake }}</p>
      <p>庄家私牌：{{ deliveryNames[selected.private_delivery]||selected.private_delivery }}</p>
      <NDataTable :columns="summaryColumns" :data="Object.values(selected.stats)" :scroll-x="480" />
    </SectionCard>
    <SectionCard v-for="hand in selected.version===3?[]:selected.hands" :key="hand.number" :title="`第 ${hand.number} 手 · ${hand.void?'已作废':'已结算'}`" :description="`庄家本手净收益 ${hand.dealer_net} · 系统抽水 ${hand.rake}`">
      <p v-if="hand.void_actor">操作人：{{ hand.void_actor }} · 原因：{{ hand.void_reason }} · {{ hand.settled_at }}</p>
      <NDataTable :columns="handColumns" :data="hand.players" :scroll-x="480" />
      <p>流水校验：闲家投入 {{ hand.players.reduce((s,p)=>s+p.paid,0) }} + 手前保证金 {{ hand.guarantee_before }} = 闲家返还 {{ hand.players.reduce((s,p)=>s+p.payout,0) }} + 留局保证金 {{ hand.guarantee_after }} + 抽水 {{ hand.rake }}</p>
    </SectionCard><NButton v-if="selected.has_more_hands" :loading="busy" @click="moreHands">加载更早各手</NButton><NEmpty v-if="selected.version!==3 && !selected.hands.length" description="还没有已结算手" />
  </NDrawerContent></NDrawer>
</template>
<style scoped>
.blackjack-toolbar{display:flex;align-items:center;gap:12px;margin:16px 0;flex-wrap:wrap}.blackjack-toolbar .n-select{max-width:240px;min-width:160px}.blackjack-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 24px}.blackjack-id{overflow-wrap:anywhere}.blackjack-table{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;line-height:1.8}.blackjack-fields .n-input-number{width:100%}@media(max-width:600px){.blackjack-fields{grid-template-columns:1fr}}
</style>
