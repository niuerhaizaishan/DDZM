<script setup lang="ts">
import { NPagination } from 'naive-ui';
import { ChevronLeft, ChevronRight } from 'lucide-vue-next';
defineProps<{ total: number; disabled?: boolean }>();
const page = defineModel<number>('page', { required: true });
const pageSize = defineModel<number>('pageSize', { default: 10 });
</script>
<template><nav class="list-pager" aria-label="记录分页"><span class="muted">共 {{ total }} 条</span><NPagination v-model:page="page" v-model:page-size="pageSize" :item-count="total" :disabled="disabled" simple><template #prev="p"><button class="game-pager-button" aria-label="上一页" :disabled="disabled || p.page <= 1"><ChevronLeft :size="18" /></button></template><template #next="p"><button class="game-pager-button" aria-label="下一页" :disabled="disabled || p.page >= p.pageCount"><ChevronRight :size="18" /></button></template></NPagination></nav></template>
