<script setup lang="ts">
import { onMounted,ref } from 'vue';
import { NButton,NInput,NSwitch,useDialog } from 'naive-ui';
import ModulePage from '../components/business/ModulePage.vue';
import EditDrawer from '../components/business/EditDrawer.vue';
import SectionCard from '../components/SectionCard.vue';
import ListPager from '../components/ListPager.vue';
import { adminsApi,createWriter,type Administrator } from '../api/phase4';
import { useAction,useLocalPage } from '../composables/workbench';
import { useAuthStore } from '../stores/auth';
const {busy,error,run}=useAction(),auth=useAuthStore(),dialog=useDialog(),write=createWriter();
const items=ref<Administrator[]>([]),show=ref(false),selected=ref<Administrator>(),username=ref(''),password=ref('');
const {search,page,pageSize,filtered,rows}=useLocalPage(items,(r,q)=>r.username.toLowerCase().includes(q));
async function load(){if(auth.isSuperAdmin)items.value=await adminsApi.list();}
function open(account?:Administrator){selected.value=account;username.value=account?.username||'';password.value='';error.value='';show.value=true;}
async function save(){if(password.value.length<8||(!selected.value&&(!username.value.trim()||username.value.trim().length>32))){error.value='用户名须为 1–32 字，密码至少 8 位';return;}await run(async()=>{await write('/api/admins'+(selected.value?'/'+encodeURIComponent(selected.value.id):''),selected.value?'PATCH':'POST',selected.value?{password:password.value}:{username:username.value.trim(),password:password.value});password.value='';show.value=false;await load();},'管理员账号已保存');}
function toggle(account:Administrator){dialog.warning({title:account.active?'停用管理员':'启用管理员',content:account.active?'停用将立即使该账号的全部会话失效。':'该账号将恢复登录与运营权限。',positiveText:'确认',negativeText:'取消',onPositiveClick:()=>run(async()=>{await write('/api/admins/'+encodeURIComponent(account.id),'PATCH',{active:!account.active});await load();},'账号状态已更新')});}
function remove(account:Administrator){dialog.warning({title:'删除管理员',content:`删除 ${account.username} 并立即使其全部会话失效。`,positiveText:'确认删除',negativeText:'取消',onPositiveClick:()=>run(async()=>{await write('/api/admins/'+encodeURIComponent(account.id),'DELETE');await load();},'管理员已删除')});}
onMounted(()=>run(load));
</script>
<template><ModulePage title="管理员账号" description="普通管理员账号与登录权限，仅超级管理员可管理。" :busy="busy" :error="error" @refresh="run(load)"><template #actions><NButton v-if="auth.isSuperAdmin" type="primary" :disabled="busy" @click="open()">新增管理员</NButton></template><SectionCard v-if="auth.isSuperAdmin" title="普通管理员"><NInput v-model:value="search" placeholder="搜索用户名" aria-label="搜索用户名"/><div v-for="account in rows" :key="account.id" class="record-card"><div class="record-heading"><div><h3>{{account.username}}</h3><p>{{account.active?'可登录，可运营':'已停用，所有会话已失效'}}</p></div><NSwitch :value="account.active" :disabled="busy" :aria-label="account.username+'登录权限'" @update:value="toggle(account)"/></div><div class="action-row"><NButton :disabled="busy" @click="open(account)">重置密码</NButton><NButton type="error" secondary :disabled="busy" @click="remove(account)">删除</NButton></div></div><p v-if="!filtered.length">暂无管理员</p><ListPager v-model:page="page" v-model:page-size="pageSize" :total="filtered.length"/></SectionCard><EditDrawer v-model:show="show" :title="selected?'重置管理员密码':'新增管理员'" :busy="busy" :error="error" @save="save"><div class="form-stack"><label class="field">用户名<NInput v-model:value="username" :disabled="!!selected||busy" :maxlength="32" autocomplete="off"/></label><label class="field">{{selected?'新密码':'密码'}}<NInput v-model:value="password" type="password" show-password-on="click" :disabled="busy" autocomplete="new-password" :input-props="{'aria-label':'管理员密码'}"/></label></div></EditDrawer></ModulePage></template>
