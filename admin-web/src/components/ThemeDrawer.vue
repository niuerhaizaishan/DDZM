<script setup lang="ts">
import { NDrawer, NDrawerContent, NSwitch } from 'naive-ui';
import { Sun, Moon, Check } from 'lucide-vue-next';
import { colorPresets, useThemeStore } from '../stores/theme';
const show = defineModel<boolean>('show', { default: false });
const theme = useThemeStore();
</script>

<template>
  <NDrawer v-model:show="show" :width="320" :auto-focus="true">
    <NDrawerContent title="主题配置" closable>
      <div class="theme-section"><h3>外观模式</h3>
        <div class="mode-options">
          <button :class="{ chosen: !theme.dark }" @click="theme.dark = false"><Sun :size="22" />浅色</button>
          <button :class="{ chosen: theme.dark }" @click="theme.dark = true"><Moon :size="22" />深色</button>
        </div>
      </div>
      <div class="theme-section"><h3>品牌主色</h3><div class="color-options">
        <button v-for="preset in colorPresets" :key="preset.color" :style="{ background: preset.color }"
          :aria-label="preset.name" :title="preset.name" :aria-pressed="theme.primary === preset.color" @click="theme.primary = preset.color">
          <Check v-if="theme.primary === preset.color" :size="18" />
        </button>
      </div></div>
      <div class="theme-section flex-between"><span>显示多标签栏</span><NSwitch v-model:value="theme.tags" aria-label="显示多标签栏" /></div>
      <p class="muted">偏好会保存在当前浏览器，下次访问时自动恢复。</p>
    </NDrawerContent>
  </NDrawer>
</template>
