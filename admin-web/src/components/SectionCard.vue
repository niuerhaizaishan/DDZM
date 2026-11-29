<script setup lang="ts">defineProps<{ title: string; description?: string }>();</script>
<template><section class="surface section-card"><header class="section-heading"><div><h2>{{ title }}</h2><p v-if="description" class="muted">{{ description }}</p></div><slot name="actions" /></header><div class="section-body"><slot /></div></section></template>
