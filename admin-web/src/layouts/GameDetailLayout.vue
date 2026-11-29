<script setup lang="ts">
import { ArrowLeft } from 'lucide-vue-next';
defineProps<{ title: string; category: string; description: string }>();
</script>
<template><div class="page game-detail-page"><nav class="game-breadcrumb" aria-label="游戏面包屑"><RouterLink to="/games">小游戏中心</RouterLink><span>/</span><strong>{{ title }}</strong></nav><header class="page-heading"><div><p class="eyebrow">{{ category }}</p><h1>{{ title }}</h1><p class="muted">{{ description }}</p></div><RouterLink to="/games" class="game-back"><ArrowLeft :size="16" />返回小游戏中心</RouterLink></header><slot /></div></template>
