<script setup lang="ts">
import { NButton, NInput, NInputNumber, NSwitch } from 'naive-ui';
import type { Draft, Field } from './ruleSchema';
defineProps<{ fields: Field[] }>();
const draft = defineModel<Draft>({ required: true });
function rows(key: string) { return draft.value[key] as Record<string, number>[]; }
function addLevel() { const levels = rows('levels'), last = levels.at(-1); levels.push({level:levels.length + 1,answer_length:last?.answer_length || 1,reward:last?.reward || 0}); }
</script>
<template>
  <div class="form-stack">
    <template v-for="field in fields" :key="field.key">
      <div v-if="field.type === 'boolean'" class="switch-row"><span>{{ field.label }}</span><NSwitch :value="Boolean(draft[field.key])" :aria-label="field.label" @update:value="draft[field.key] = $event" /></div>
      <label v-else-if="field.type === 'text'" class="field">{{ field.label }}<NInput :value="String(draft[field.key] ?? '')" :maxlength="200" :input-props="{ 'aria-label': field.label }" @update:value="draft[field.key] = $event" /></label>
      <div v-else-if="field.children" class="nested-rule"><h3>{{ field.label }}</h3><article v-for="(row, index) in rows(field.key)" :key="index" class="nested-rule-row"><label v-for="child in field.children" :key="child.key" class="field">{{ child.label }}<NInputNumber :value="row[child.key]" :min="child.min" :max="child.max" :precision="0" :disabled="child.fixed" :aria-label="`${field.label} ${index + 1} ${child.label}`" @update:value="row[child.key] = $event as number" /></label></article></div>
      <label v-else class="field">{{ field.label }}<NInputNumber :value="draft[field.key] as number" :min="field.min" :max="field.max" :precision="0" :aria-label="field.label" @update:value="draft[field.key] = $event as number" /></label>
      <div v-if="field.key === 'levels'" class="action-row"><NButton @click="addLevel">新增等级</NButton><NButton :disabled="rows('levels').length <= 1" @click="rows('levels').pop()">移除末级</NButton></div>
    </template>
  </div>
</template>
