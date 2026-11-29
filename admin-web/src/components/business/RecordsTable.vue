<script setup lang="ts">
import { NEmpty,NTable } from 'naive-ui';
import type { Data,Value } from '../../api/phase3';
import { labels,stateLabel } from './schema';
defineProps<{rows:Data[];columns:(string|{key:string;label:string})[];label?:string}>();
const key=(c:string|{key:string})=>typeof c==='string'?c:c.key;
function display(v:Value|undefined):string {if(v==null||v==='')return '—';if(typeof v==='boolean')return v?'是':'否';if(Array.isArray(v))return v.map(display).join('、');if(typeof v==='object')return Object.entries(v).map(([k,val])=>`${labels[k]||k}：${display(val)}`).join('；');return typeof v==='string'?stateLabel(v):String(v);}
</script>
<template><div v-if="rows.length" class="table-scroll" role="region" :aria-label="label||'数据列表'" tabindex="0"><NTable :single-line="false"><thead><tr><th v-for="c in columns" :key="key(c)">{{typeof c==='string'?(labels[c]||c):c.label}}</th><th v-if="$slots.actions">操作</th></tr></thead><tbody><tr v-for="(row,i) in rows" :key="String(row.id??row.command??i)"><td v-for="c in columns" :key="key(c)"><slot :name="key(c)" :row="row">{{display(row[key(c)])}}</slot></td><td v-if="$slots.actions"><div class="action-row"><slot name="actions" :row="row"/></div></td></tr></tbody></NTable></div><NEmpty v-else description="暂无记录"/></template>
