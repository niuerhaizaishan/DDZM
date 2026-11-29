<script setup lang="ts">
import { NButton, NCheckbox, NInput, NInputNumber, NSelect, NSwitch } from 'naive-ui';
import { ref } from 'vue';
import { clone, type Data, type Field } from '../../api/phase3';
defineProps<{fields:Field[];disabled?:boolean}>();
const model=defineModel<Data>({required:true});
const targets=ref<Record<string,InstanceType<typeof NInput>>>({});
const textLists=ref<Record<string,string>>({});
function rows(key:string) { return (model.value[key] ||= []) as Data[]; }
function map(key:string) { return (model.value[key] ||= {}) as Data; }
function add(field:Field) { rows(field.key).push(clone(field.initial || Object.fromEntries((field.children||[]).map(f=>[f.key,f.kind==='text'||f.kind==='textarea'?'':f.min??0])))); }
function insert(key:string,token:string) { const input=targets.value[key]?.textareaElRef; if(input) { const start=input.selectionStart,end=input.selectionEnd; model.value[key]=String(model.value[key]||'').slice(0,start)+token+String(model.value[key]||'').slice(end); input.focus(); setTimeout(()=>input.setSelectionRange(start+token.length,start+token.length)); } else model.value[key]=String(model.value[key]||'')+token; }
</script>
<template><div class="form-stack business-fields">
  <template v-for="field in fields" :key="field.key">
    <fieldset v-if="field.kind==='object'"><legend>{{field.label}}</legend><BusinessFields :model-value="map(field.key)" :fields="field.children||[]" :disabled="disabled||field.disabled" @update:model-value="model[field.key]=$event"/></fieldset>
    <fieldset v-else-if="field.kind==='values'"><legend>{{field.label}}</legend><label v-for="(_,i) in (model[field.key] as (string|number)[]||[])" :key="i" class="field">{{field.options?.[i]?.label||`${field.label} ${i+1}`}}<NInput v-if="field.children?.[0]?.kind==='text'" :value="String((model[field.key] as string[])[i])" :disabled="disabled||field.disabled" @update:value="(model[field.key] as string[])[i]=$event"/><NInputNumber v-else :value="Number((model[field.key] as number[])[i])" :min="field.min" :max="field.max" :precision="field.precision??0" :disabled="disabled||field.disabled||field.options?.[i]?.value==='readonly'" @update:value="(model[field.key] as (number|null)[])[i]=$event"/></label></fieldset>
    <div v-else-if="field.kind==='boolean'" class="switch-row"><span>{{field.label}}</span><NSwitch :value="Boolean(model[field.key])" :disabled="disabled||field.disabled" :aria-label="field.label" @update:value="model[field.key]=$event" /></div>
    <fieldset v-else-if="field.kind==='rows'"><legend>{{field.label}}</legend><div v-for="(_,i) in rows(field.key)" :key="i" class="record-card"><BusinessFields v-model="rows(field.key)[i]!" :fields="field.children||[]" :disabled="disabled" /><NButton v-if="!field.fixed" :disabled="disabled" size="small" @click="rows(field.key).splice(i,1)">移除{{field.label}} {{i+1}}</NButton></div><NButton v-if="!field.fixed" :disabled="disabled" @click="add(field)">新增{{field.label}}</NButton></fieldset>
    <fieldset v-else-if="field.kind==='checks'"><legend>{{field.label}}</legend><div class="checkbox-matrix"><NCheckbox v-for="option in field.options" :key="option.value" :disabled="disabled" :checked="(model[field.key] as (string|number)[]||[]).includes(option.value)" @update:checked="model[field.key]=$event?[...((model[field.key]||[]) as string[]),option.value] as string[]:((model[field.key]||[]) as string[]).filter(v=>v!==option.value)">{{option.label}}</NCheckbox></div></fieldset>
    <fieldset v-else-if="field.kind==='map'"><legend>{{field.label}}</legend><label v-for="option in field.options || Object.keys(map(field.key)).map(k=>({value:k,label:k}))" :key="option.value" class="field">{{option.label}}<NInputNumber v-if="field.children?.[0]?.kind!=='text'" :value="Number(map(field.key)[option.value]||0)" :min="field.min" :max="field.max" :precision="0" :disabled="disabled" :input-props="{'aria-label':option.label}" @update:value="map(field.key)[option.value]=$event"/><NInput v-else :value="String(map(field.key)[option.value]||'')" :disabled="disabled" :input-props="{'aria-label':option.label}" @update:value="map(field.key)[option.value]=$event" /></label></fieldset>
    <label v-else class="field">{{field.label}}
      <NSelect v-if="field.kind==='select'" :value="model[field.key] as string|number|null" :options="field.options" :disabled="disabled||field.fixed" :clearable="field.nullable" :aria-label="field.label" @update:value="model[field.key]=$event"/>
      <NInput v-else-if="field.kind==='text'||field.kind==='textarea'" :ref="el=>{if(el) targets[field.key]=el as InstanceType<typeof NInput>}" :value="String(model[field.key]??'')" :type="field.kind==='textarea'?'textarea':'text'" :autosize="field.kind==='textarea'?{minRows:3,maxRows:12}:undefined" :disabled="disabled||field.fixed" :input-props="{'aria-label':field.label}" @update:value="model[field.key]=$event"/>
      <NInput v-else-if="field.kind==='list'||field.kind==='numbers'" :value="textLists[field.key]??((model[field.key]||[]) as string[]).join(', ')" :disabled="disabled" :input-props="{'aria-label':field.label}" placeholder="用逗号分隔" @update:value="textLists[field.key]=$event;model[field.key]=$event.split(/[,，\n]/).map(v=>v.trim()).filter(Boolean).map(v=>field.kind==='numbers'?Number(v):v)"/>
      <NInputNumber v-else :value="model[field.key] as number|null" :min="field.min" :max="field.max" :precision="field.precision??0" :disabled="disabled||field.fixed||field.disabled" :input-props="{'aria-label':field.label}" @update:value="model[field.key]=$event"/>
      <span v-if="field.variables?.length" class="action-row"><NButton v-for="token in field.variables" :key="token" size="small" :disabled="disabled" @click.prevent="insert(field.key,token)">插入 {{token}}</NButton></span>
    </label>
  </template>
</div></template>
