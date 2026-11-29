import { defineConfig, presetWind3 } from 'unocss';

export default defineConfig({
  presets: [presetWind3()],
  theme: {
    colors: { primary: 'var(--primary)', canvas: 'var(--canvas)', surface: 'var(--surface)' },
  },
  shortcuts: { 'flex-center': 'flex items-center justify-center', 'flex-between': 'flex items-center justify-between' },
});
