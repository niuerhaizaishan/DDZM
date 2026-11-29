<script setup lang="ts">
import { computed } from 'vue';
import { NAlert,NInputNumber,NSelect } from 'naive-ui';
import BusinessFields from './BusinessFields.vue';
import { field } from './schema';
import type { Data,Effects,ShopValues } from '../../api/phase3';
const props=defineProps<{effects:Effects;ranks:{label:string;value:number}[];superAdmin:boolean;disabled?:boolean}>();
const model=defineModel<ShopValues>({required:true});
const fields=computed(()=>[field('name',{kind:'text'}),field('description',{kind:'textarea'}),field('price',{max:999}),field('stock',{max:99999}),field('unlimited_stock',{kind:'boolean'}),field('category',{kind:'text'}),field('daily_purchase_limit',{nullable:true,max:99}),field('minimum_rank_order',{kind:'select',options:props.ranks,nullable:true}),field('enabled',{kind:'boolean'})]);
const data=computed({get:()=>model.value as unknown as Data,set:v=>{model.value=v as unknown as ShopValues;}});
const effect=computed(()=>props.effects.types.find(e=>e.code===(model.value.effect_type||'none')));
function change(code:string){if(!props.superAdmin)return;model.value.effect_type=code==='none'?null:code;model.value.effect_config={...props.effects.types.find(e=>e.code===code)?.defaults};}
</script>
<template><div class="form-stack"><BusinessFields v-model="data" :fields="fields" :disabled="disabled"/><NAlert v-if="!superAdmin" type="info">商品效果配置仅超级管理员可修改。</NAlert><label class="field">效果类型<NSelect :value="model.effect_type||'none'" :options="effects.types.map(e=>({label:e.label,value:e.code}))" :disabled="disabled||!superAdmin" aria-label="效果类型" @update:value="change"/></label><label v-for="key in effect?.fields||[]" :key="key" class="field">{{effects.parameter_labels[key]||key}}<NSelect v-if="key==='template'" :value="model.effect_config[key] as string" :options="effects.templates.filter(t=>t.effect_type===effect?.code).map(t=>({label:t.label,value:t.code}))" :disabled="disabled||!superAdmin" :aria-label="effects.parameter_labels[key]||key" @update:value="model.effect_config[key]=$event"/><NInputNumber v-else :value="model.effect_config[key] as number|null" :min="['quota','recipient_count','duration_minutes'].includes(key)?1:0" :max="({quota:999,recipient_count:5,duration_minutes:10080} as Record<string,number>)[key]||99999" :precision="0" :disabled="disabled||!superAdmin" :input-props="{'aria-label':effects.parameter_labels[key]||key}" @update:value="model.effect_config[key]=$event"/></label></div></template>
