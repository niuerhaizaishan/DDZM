<script setup lang="ts">
import { NAlert,NButton,NDrawer,NDrawerContent } from 'naive-ui';
import BusinessFields from './BusinessFields.vue';
import type { Data,Field } from '../../api/phase3';
import { useMobile } from '../../composables/workbench';
defineProps<{title:string;fields?:Field[];busy:boolean;error?:string;submitLabel?:string;disabled?:boolean}>();
const show=defineModel<boolean>('show',{required:true}),draft=defineModel<Data>('draft',{default:()=>({})}),mobile=useMobile();
defineEmits<{save:[]}>();
</script>
<template><NDrawer v-model:show="show" placement="right" :width="mobile?'100%':640" :mask-closable="!busy" :close-on-esc="!busy"><NDrawerContent :title="title" :closable="!busy"><NAlert v-if="error" type="error" role="alert">{{error}}</NAlert><BusinessFields v-if="fields" v-model="draft" :fields="fields" :disabled="busy"/><slot/><template #footer><div class="action-row"><NButton :disabled="busy" @click="show=false">取消</NButton><NButton type="primary" :loading="busy" :disabled="disabled" @click="$emit('save')">{{submitLabel||'保存'}}</NButton></div></template></NDrawerContent></NDrawer></template>
