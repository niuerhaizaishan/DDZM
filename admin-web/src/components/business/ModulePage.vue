<script setup lang="ts">
import { NAlert,NButton } from 'naive-ui';
import PageHeader from '../PageHeader.vue';
defineProps<{title:string;description?:string;busy:boolean;error:string}>();defineEmits<{refresh:[]}>();
</script>
<template><div class="page business-page phase4-page"><PageHeader :title="title" :description="description"><slot name="actions"/><NButton :loading="busy" @click="$emit('refresh')">重新加载</NButton></PageHeader><NAlert v-if="error" type="error" role="alert">{{error}}<NButton text :disabled="busy" @click="$emit('refresh')">刷新重试</NButton></NAlert><slot/></div></template>
