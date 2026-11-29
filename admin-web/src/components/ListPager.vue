<script setup lang="ts">
import { NPagination } from 'naive-ui';
defineProps<{ total: number }>();
const page = defineModel<number>('page', { required: true });
const pageSize = defineModel<number>('pageSize', { default: 10 });
</script>
<template><div class="list-pager"><span class="muted">共 {{ total }} 条</span><NPagination v-model:page="page" v-model:page-size="pageSize" :item-count="total" :page-slot="5" simple /></div></template>
