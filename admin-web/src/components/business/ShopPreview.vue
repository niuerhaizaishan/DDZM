<script setup lang="ts">
import { computed,ref,watch } from 'vue';
import { NAlert,NButton,NCheckbox } from 'naive-ui';
import SectionCard from '../SectionCard.vue';
import { downloadBlob,type ShopPreview } from '../../api/phase3';
import { labels } from './schema';
const props=defineProps<{preview:ShopPreview;busy:boolean}>();
const emit=defineEmits<{confirm:[codes:string[]];close:[]}>();
const accepted=ref<string[]>([]);
watch(()=>props.preview,()=>{accepted.value=[];});
const valid=computed(()=>props.preview.batch_id&&!props.preview.errors.length&&props.preview.warnings.every(w=>accepted.value.includes(w.code)));
const operations:Record<string,string>={create:'新增',update:'更新',unchanged:'无变化',delete:'删除',restore:'恢复',errors:'错误',error_rows:'错误行'};
const show=(value:unknown)=>value==null?'空':typeof value==='boolean'?value?'是':'否':typeof value==='object'?JSON.stringify(value):String(value);
function report(){if(!props.preview.error_report)return;const bytes=Uint8Array.from(atob(props.preview.error_report),c=>c.charCodeAt(0));downloadBlob(new Blob([bytes],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'商品错误报告.xlsx');}
</script>
<template><SectionCard title="商品操作预览" description="预览尚未写入配置，30 分钟内有效；确认时再次校验并发变化。" class="business-preview"><template #actions><NButton :disabled="busy" @click="emit('close')">关闭预览</NButton></template><p>{{Object.entries(preview.summary).map(([k,v])=>`${operations[k]||k} ${v}`).join(' · ')}}</p><NAlert v-for="(issue,i) in preview.errors" :key="i" type="error">{{issue.sheet}} 第 {{issue.row}} 行 · {{issue.column}}：{{issue.message}}<p>填写值：{{show(issue.value)}} · 建议：{{issue.suggestion}}</p></NAlert><NButton v-if="preview.error_report" @click="report">下载带标记的错误报告</NButton><div class="form-stack drawer-section"><NCheckbox v-for="warning in preview.warnings" :key="warning.code" :checked="accepted.includes(warning.code)" :disabled="busy" @update:checked="accepted=$event?[...accepted,warning.code]:accepted.filter(c=>c!==warning.code)">第 {{warning.row}} 行：{{warning.message}}</NCheckbox></div><details><summary>查看全部变更（{{preview.changes.length}} 行）</summary><article v-for="(change,i) in preview.changes" :key="i" class="record-card"><h3>第 {{change.row}} 行 · {{operations[change.operation]||change.operation}} · {{change.after.name}}</h3><p v-for="(diff,key) in change.diff" :key="key">{{labels[String(key)]||key}}：{{show(diff.before)}} → {{show(diff.after)}}</p><p class="muted">持有人 {{change.impact.holders}} · 持有量 {{change.impact.quantity}} · {{change.impact.has_active_use?'有未完成流程':'无未完成流程'}}</p></article></details><NButton type="primary" :disabled="!valid" :loading="busy" @click="emit('confirm',accepted)">确认整批执行</NButton></SectionCard></template>
