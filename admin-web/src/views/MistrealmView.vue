<script setup lang="ts">
import { computed,onMounted,ref } from 'vue';
import { NButton,NInput,NSelect,useDialog } from 'naive-ui';
import ModulePage from '../components/business/ModulePage.vue';
import SectionCard from '../components/SectionCard.vue';
import ListPager from '../components/ListPager.vue';
import { read,createWriter,type MistMessage } from '../api/phase4';
import { useAction,useLocalPage,dateTime } from '../composables/workbench';
const {busy,error,run}=useAction(),dialog=useDialog(),write=createWriter(),items=ref<MistMessage[]>([]),kind=ref('');
const selected=computed(()=>items.value.filter(i=>!kind.value||i.kind===kind.value));
const {search,page,pageSize,filtered,rows}=useLocalPage(selected,(r,q)=>(r.player.name+' '+r.text).toLowerCase().includes(q));
async function load(){items.value=(await read<{items:MistMessage[]}>('/api/game/mistrealm/channel')).items;}
const muted=(row:MistMessage)=>Boolean(row.player.muted_until&&new Date(row.player.muted_until)>new Date());
function remove(row:MistMessage){dialog.warning({title:'删除频道消息',content:`确认删除 ${row.player.name} 的${row.kind==='challenge'?'约战':'消息'}？`,positiveText:'确认删除',negativeText:'取消',onPositiveClick:()=>run(async()=>{await write('/api/game/mistrealm/channel/'+encodeURIComponent(row.id),'DELETE');await load();},'消息已删除')});}
async function mute(row:MistMessage){await run(async()=>{await write('/api/game/mistrealm/channel/players/'+encodeURIComponent(row.player.id),'PATCH',{mute_minutes:muted(row)?0:60});await load();},'禁言状态已更新');}
onMounted(()=>run(load));
</script>
<template><ModulePage title="雾境频道" description="管理公开发言、约战房间与玩家禁言。" :busy="busy" :error="error" @refresh="run(load)"><SectionCard title="公开聊天与约战"><div class="filter-row"><NInput v-model:value="search" placeholder="搜索玩家或消息" aria-label="搜索频道消息"/><NSelect v-model:value="kind" :options="[{value:'',label:'全部消息'},{value:'chat',label:'公开聊天'},{value:'challenge',label:'约战'}]" aria-label="消息类型"/></div><article v-for="row in rows" :key="row.id" class="record-card"><div class="record-heading"><h3>{{row.player.name}}</h3><span>{{row.deleted?'已删除':row.kind==='challenge'?'约战':'发言'}}</span></div><p class="message-content">{{row.kind==='challenge'?'约战房间 · '+row.room_status:row.text}}</p><p class="table-note">{{dateTime(String(row.created_at))}}<span v-if="muted(row)"> · 禁言至 {{dateTime(row.player.muted_until)}}</span></p><div class="action-row"><NButton v-if="!row.deleted" type="error" secondary :disabled="busy" @click="remove(row)">删除消息</NButton><NButton :disabled="busy" @click="mute(row)">{{muted(row)?'解除禁言':'禁言 1 小时'}}</NButton></div></article><p v-if="!rows.length">暂无消息</p><ListPager v-model:page="page" v-model:page-size="pageSize" :total="filtered.length"/></SectionCard></ModulePage></template>
