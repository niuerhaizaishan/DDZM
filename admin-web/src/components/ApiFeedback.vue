<script setup lang="ts">
import { onMounted, onBeforeUnmount } from 'vue';
import { useMessage } from 'naive-ui';
const message = useMessage();
function conflict(event: Event) { message.warning((event as CustomEvent<string>).detail, { duration: 6000 }); }
onMounted(() => window.addEventListener('admin:conflict', conflict));
onBeforeUnmount(() => window.removeEventListener('admin:conflict', conflict));
</script>
<template><span hidden /></template>
