<script setup lang="ts">
import { computed, ref } from 'vue';
import { NTabPane, NTabs } from 'naive-ui';
import GameDetailLayout from '../layouts/GameDetailLayout.vue';
import GameRulesPanel from '../components/games/GameRulesPanel.vue';
import GameSessions from '../components/games/GameSessions.vue';
import GameLibrary from '../components/games/GameLibrary.vue';
import GameHistory from '../components/games/GameHistory.vue';
import BlackjackPanel from '../components/games/BlackjackPanel.vue';
import StarDiskPanel from '../components/games/StarDiskPanel.vue';
import { games } from '../router/catalog';
import { animateGameTabs, tabAttributes } from '../components/games/tabAttributes';
import type { GameKey } from '../api/games';
const props = defineProps<{ gameKey: GameKey }>();
const activeTab = ref(props.gameKey === 'memory-assessment' ? 'single' : props.gameKey === 'hide-and-seek' ? 'scenes' : 'current');
const game = computed(()=>games.find(g=>g.id.replaceAll('_','-') === props.gameKey)!);
</script>
<template>
  <GameDetailLayout :title="game.title" :category="game.category" :description="game.description">
    <BlackjackPanel v-if="gameKey === 'blackjack'" />
    <StarDiskPanel v-else-if="gameKey === 'star-disk'" />
    <NTabs v-else-if="gameKey === 'memory-assessment'" v-model:value="activeTab" type="line" :animated="animateGameTabs"><NTabPane name="single" :tab-props="tabAttributes('single', activeTab)" tab="单人规则" display-directive="show:lazy"><GameRulesPanel game-key="memory-assessment" section="single" /></NTabPane><NTabPane name="duel" :tab-props="tabAttributes('duel', activeTab)" tab="双人对战规则" display-directive="show:lazy"><GameRulesPanel game-key="memory-assessment" section="duel" /></NTabPane><NTabPane name="guild" :tab-props="tabAttributes('guild', activeTab)" tab="公会赛当前" display-directive="show:lazy"><GameSessions game-key="memory-assessment" guild /></NTabPane><NTabPane name="history" :tab-props="tabAttributes('history', activeTab)" tab="公会赛历史" display-directive="show:lazy"><GameHistory kind="guild" /></NTabPane></NTabs>
    <NTabs v-else-if="gameKey === 'blame-bomb'" v-model:value="activeTab" type="line" :animated="animateGameTabs"><NTabPane name="current" :tab-props="tabAttributes('current', activeTab)" tab="当前对局" display-directive="show:lazy"><GameSessions game-key="blame-bomb" /></NTabPane><NTabPane name="incidents" :tab-props="tabAttributes('incidents', activeTab)" tab="事故卡库" display-directive="show:lazy"><GameLibrary kind="incidents" /></NTabPane><NTabPane name="rules" :tab-props="tabAttributes('rules', activeTab)" tab="游戏规则" display-directive="show:lazy"><GameRulesPanel game-key="blame-bomb" /></NTabPane></NTabs>
    <NTabs v-else-if="gameKey === 'undercover'" v-model:value="activeTab" type="line" :animated="animateGameTabs"><NTabPane name="current" :tab-props="tabAttributes('current', activeTab)" tab="当前对局（脱敏）" display-directive="show:lazy"><GameSessions game-key="undercover" /></NTabPane><NTabPane name="rules" :tab-props="tabAttributes('rules', activeTab)" tab="游戏规则" display-directive="show:lazy"><GameRulesPanel game-key="undercover" /></NTabPane></NTabs>
    <NTabs v-else-if="gameKey === 'hide-and-seek'" v-model:value="activeTab" type="line" :animated="animateGameTabs"><NTabPane name="scenes" :tab-props="tabAttributes('scenes', activeTab)" tab="地点库" display-directive="show:lazy"><GameLibrary kind="scenes" /></NTabPane><NTabPane name="rules" :tab-props="tabAttributes('rules', activeTab)" tab="游戏规则" display-directive="show:lazy"><GameRulesPanel game-key="hide-and-seek" /></NTabPane></NTabs>
    <template v-else><GameRulesPanel :game-key="gameKey" /><GameSessions v-if="['texas-holdem','liar-dice','truth-trade'].includes(gameKey)" :game-key="gameKey" /><GameHistory v-if="gameKey === 'never-have-i-ever'" kind="never" /></template>
  </GameDetailLayout>
</template>
