<script setup lang="ts">
import { tabAttributes } from '../components/games/tabAttributes';
import { computed,onMounted,ref } from 'vue';
import { NAlert,NButton,NDrawer,NDrawerContent,NTabPane,NTabs } from 'naive-ui';
import PageHeader from '../components/PageHeader.vue';
import SectionCard from '../components/SectionCard.vue';
import RuleCard from '../components/business/RuleCard.vue';
import BusinessFields from '../components/business/BusinessFields.vue';
import { activityFields,clubFields,economyFields,profileFields,validateTimes,validateFields } from '../components/business/schema';
import { getClubs,saveConfig,asData,type ClubRule,type Data } from '../api/phase3';
import { useAction,useMobile } from '../composables/workbench';
const tab=ref('economy'), clubs=ref<ClubRule[]>([]),version=ref(0),draft=ref<Data>({}),game=ref(''),show=ref(false),mobile=useMobile();
const {busy,error,run}=useAction();
const names:Record<string,string>={mahjong:'麻将',chess:'象棋',doudizhu:'斗地主',drawguess:'你画我猜',texas:'德州扑克',zhajinhua:'炸金花',blackjack:'21 点',niuniu:'斗牛'};
async function readClubs() { const result=await getClubs();clubs.value=result.items;version.value=result.version; }
async function open(item:ClubRule) { if(!await run(readClubs))return; const latest=clubs.value.find(c=>c.game===item.game)!; draft.value=asData(latest);game.value=item.game;show.value=true; }
const valid=computed(()=>{const stakes=draft.value.coin_stakes as number[]||[];return stakes.length>=1&&stakes.length<=6&&stakes.every((n,i)=>Number.isInteger(n)&&n>=1&&n<=99999&&(!i||n>stakes[i-1]!));});
async function save() {error.value=validateFields(draft.value,clubFields);if(error.value)return; if(!valid.value){error.value='档位需为 1–6 个递增且不重复的整数（1–99999）';return;}await run(async()=>{await saveConfig('club/economy-settings',{game:game.value,coin_stakes:draft.value.coin_stakes!,rake_percent:draft.value.rake_percent!},version.value);show.value=false;await readClubs();},'Club 规则已保存');}
function activityValidate(d:Data) { const e=validateTimes(d.report_times); if(e)return e;const rules=d.rules as Data[];return rules.length!==10||rules.some((r,i)=>Number(r.level)!==i+1||(i>0&&Number(r.character_threshold)<=Number(rules[i-1]!.character_threshold)))?'需保留 10 级且有效字数门槛逐级递增':''; }
onMounted(()=>run(readClubs));
</script>
<template><div class="page business-page"><PageHeader title="经济与活跃规则" description="管理摸鱼币、个人档案、Club 场次与每日活跃收益。"/><NTabs v-model:value="tab" type="line" class="business-tabs">
<NTabPane name="economy" :tab-props="tabAttributes('economy',tab)" tab="经济与个人档案" display-directive="show:lazy"><RuleCard path="settings" title="经济规则" :fields="economyFields"/><RuleCard path="profile-settings" title="个人档案设置" :fields="profileFields" body-version/></NTabPane>
<NTabPane name="club" :tab-props="tabAttributes('club',tab)" tab="Club 场次与抽水" display-directive="show:lazy"><SectionCard title="Club 摸鱼币场" description="档位为递增且不重复的正整数，结算抽水按游戏分别设置。"><NAlert v-if="error&&!show" type="error">{{error}}</NAlert><div class="business-grid"><article v-for="item in clubs" :key="item.game" class="record-card"><h3>{{names[item.game]||item.game}}</h3><p>可选档位 {{item.coin_stakes.join(' / ')}}</p><p class="muted">结算抽水 {{item.rake_percent}}%</p><div class="action-row"><NButton :disabled="busy" @click="open(item)">编辑{{names[item.game]||item.game}}</NButton></div></article></div></SectionCard></NTabPane>
<NTabPane name="activity" :tab-props="tabAttributes('activity',tab)" tab="日活跃度与收益榜" display-directive="show:lazy"><RuleCard path="activity-settings" title="日活跃度与收益榜" :fields="activityFields" :validate="activityValidate"/></NTabPane></NTabs>
<NDrawer v-model:show="show" placement="right" :width="mobile?'100%':520" :mask-closable="!busy"><NDrawerContent :title="'编辑'+(names[game]||game)+'场次'" closable><NAlert v-if="error" type="error">{{error}}</NAlert><BusinessFields v-model="draft" :fields="clubFields"/><template #footer><NButton :disabled="busy" @click="show=false">取消</NButton><NButton type="primary" :loading="busy" @click="save">保存场次</NButton></template></NDrawerContent></NDrawer></div></template>
