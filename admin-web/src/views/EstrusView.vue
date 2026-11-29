<script setup lang="ts">
import { computed,onMounted,ref } from 'vue';
import { NButton } from 'naive-ui';
import ModulePage from '../components/business/ModulePage.vue';
import EditDrawer from '../components/business/EditDrawer.vue';
import RecordFacts from '../components/business/RecordFacts.vue';
import SectionCard from '../components/SectionCard.vue';
import { read,createWriter } from '../api/phase4';
import { clone,pickFields,type Data } from '../api/phase3';
import { estrusFields } from '../components/business/phase4Schema';
import { validateFields } from '../components/business/schema';
import { useAction } from '../composables/workbench';
const {busy,error,run}=useAction(),write=createWriter(),settings=ref<Data>(),ranks=ref<Data[]>([]),draft=ref<Data>({}),show=ref(false);
const fields=computed(()=>{const fields=clone(estrusFields);fields.find(f=>f.key==='chopper_rank_quotas')!.options=ranks.value.map(r=>({value:String(r.id),label:r.level_label+' '+r.name}));const linked=draft.value.coins_linked&&draft.value.target_fixed_coins==null&&draft.value.chopper_fixed_coins==null;for(const f of fields){if(/^coin_p/.test(f.key))f.disabled=draft.value.target_fixed_coins!=null;if(/^chopper_coin_p/.test(f.key))f.disabled=draft.value.chopper_fixed_coins!=null||Boolean(linked);}return fields;});
async function load(){const [s,r]=await Promise.all([read<Data>('/api/game/estrus/settings'),read<Data[]>('/api/game/ranks')]);settings.value=s;ranks.value=r;}
function open(){draft.value=clone(pickFields(settings.value!,estrusFields));const quotas=(draft.value.chopper_rank_quotas||={}) as Data;for(const rank of ranks.value)quotas[String(rank.id)]??=Number(rank.sort_order)>=11?20:Number(rank.sort_order);error.value='';show.value=true;}
async function save(){error.value=validateFields(draft.value,fields.value);for(const prefix of ['heat_p',...(draft.value.target_fixed_coins==null?['coin_p']:[]),...(draft.value.chopper_fixed_coins==null&&!(draft.value.coins_linked&&draft.value.target_fixed_coins==null)?['chopper_coin_p']:[])])if([0,1,2].reduce((a,i)=>a+Number(draft.value[prefix+i]),0)!==100)error.value='各组概率三档之和必须等于 100';if(error.value)return;await run(async()=>{await write('/api/game/estrus/settings','PATCH',pickFields(draft.value,fields.value),Number(settings.value!.version));show.value=false;await load();},'凿与发情值设置已保存');}
onMounted(()=>run(load));
</script>
<template><ModulePage title="凿与发情值" description="管理额度、发情值、固定或随机摸鱼币模式。固定金额留空即使用随机概率。" :busy="busy" :error="error" @refresh="run(load)"><SectionCard title="玩法状态与额度"><template #actions><NButton :disabled="busy||!settings" @click="open">编辑玩法规则</NButton></template><RecordFacts v-if="settings" :data="settings" :keys="['enabled','combo_chop_enabled','chop_cooldown_seconds','target_daily_limit','climax_threshold','g_spot_percent','g_spot_heat_bonus','target_fixed_coins','chopper_fixed_coins','coins_linked']"/><div v-for="r in ranks" :key="String(r.id)" class="switch-row"><span>{{r.level_label}} {{r.name}}</span><span>{{(settings?.chopper_rank_quotas as Data)?.[String(r.id)]??(Number(r.sort_order)>=11?20:r.sort_order)}} 次 / 日</span></div></SectionCard><EditDrawer v-model:show="show" v-model:draft="draft" title="编辑玩法规则" :fields="fields" :busy="busy" :error="error" @save="save"/></ModulePage></template>
