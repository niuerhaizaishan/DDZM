<script setup lang="ts">
import type { Data, Value } from '../../api/phase3';
import { labels, stateLabel } from './schema';
defineProps<{data:Data;keys?:string[]}>();
function show(value:Value) { return value==null?'—':typeof value==='boolean'?value?'是':'否':typeof value==='string'?stateLabel(value):String(value); }
</script>
<template><dl class="business-facts"><template v-for="(value,key) in data" :key="key"><div v-if="(!keys||keys.includes(String(key)))&&labels[String(key)]&&(!Array.isArray(value)||!value.some(v=>typeof v==='object'))&&!(value&&typeof value==='object'&&!Array.isArray(value))"><dt>{{labels[String(key)]}}</dt><dd>{{Array.isArray(value)?value.map(show).join('、'):show(value)}}</dd></div></template></dl></template>
