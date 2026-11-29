<script setup lang="ts">
import { computed, ref } from 'vue';
import { ArrowUpRight, Gamepad2, Search } from 'lucide-vue-next';
import { NAlert, NButton, NInput } from 'naive-ui';
import { games, gamePath } from '../router/catalog';
import { getCurrentGames, type PublicGame } from '../api/games';
import { useGamePolling } from '../composables/gamePolling';
const category = ref('全部'), search = ref(''), current = ref<PublicGame[]>([]), loaded = ref(false);
const {loading,error,updatedAt,refresh} = useGamePolling(async()=> { const result = await getCurrentGames(); current.value = result.items; loaded.value = true; });
const categories = ['全部','进行中',...new Set(games.map(g=>g.category))];
function count(id:string) { return current.value.filter(g=>g.game_type === id || id === 'memory_assessment' && ['memory_duel','memory_guild'].includes(g.game_type)).length; }
const filtered = computed(()=>games.filter(g=>(category.value === '全部' || category.value === '进行中' && count(g.id) > 0 || category.value === g.category) && `${g.title} ${g.description} ${g.id} ${g.id.replaceAll('_','-')}`.toLowerCase().includes(search.value.trim().toLowerCase())));
</script>
<template>
  <div class="page games-page"><header class="page-heading"><div><p class="eyebrow">PLAY / GAME CENTER</p><h1>小游戏中心</h1><p class="muted">12 款群聊小游戏，规则、内容与对局集中管理。</p></div><div class="games-total"><Gamepad2 :size="20" /><strong>12</strong><span>款玩法</span></div></header>
    <NAlert v-if="error" type="error" class="drawer-section">{{ error }}{{ loaded ? ' · 当前保留上次成功读取的状态' : ' · 当前对局状态未知' }}</NAlert>
    <div class="game-status-line"><span class="muted">{{ loaded ? `当前 ${current.length} 场对局 · 最近更新 ${updatedAt} · 每 10 秒刷新` : '正在读取当前对局…' }}</span><NButton size="small" :loading="loading" @click="refresh">刷新状态</NButton></div>
    <div class="game-toolbar"><nav class="filter-tabs" aria-label="玩法筛选"><button v-for="item in categories" :key="item" :class="{active:item === category}" :aria-pressed="item === category" @click="category = item">{{ item }}</button></nav><NInput v-model:value="search" class="game-search" placeholder="查找小游戏" clearable :input-props="{'aria-label':'查找小游戏'}"><template #prefix><Search :size="16" /></template></NInput></div>
    <div class="game-grid"><RouterLink v-for="(game,index) in filtered" :id="`game-${game.id}`" :key="game.id" :to="gamePath(game.id)" class="game-card" :class="{'game-running':count(game.id)>0}"><div class="flex-between"><span class="game-icon" :class="['indigo','green','amber','rose'][index % 4]"><component :is="game.icon" :size="25" :stroke-width="1.7" /></span><span v-if="count(game.id)" class="running-badge"><span class="status-dot" />进行中 · {{ count(game.id) }}</span><span v-else class="subtle-tag">{{ game.category }}</span></div><h2>{{ game.title }}</h2><p>{{ game.description }}</p><span class="game-card-link">管理游戏<ArrowUpRight :size="16" /></span></RouterLink></div><div v-if="!filtered.length" class="surface empty-state">{{ category === '进行中' && !error ? '当前没有匹配的进行中对局' : '没有找到匹配的小游戏，请尝试其他关键词。' }}</div>
  </div>
</template>
