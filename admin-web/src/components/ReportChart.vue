<script setup lang="ts">
import { computed, nextTick, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue';
import { init, use, type ECharts, type ComposeOption } from 'echarts/core';
import { BarChart, LineChart, type BarSeriesOption, type LineSeriesOption } from 'echarts/charts';
import { GridComponent, TooltipComponent, LegendComponent, DataZoomComponent, type GridComponentOption, type TooltipComponentOption, type LegendComponentOption, type DataZoomComponentOption } from 'echarts/components';
import { SVGRenderer } from 'echarts/renderers';
import { useThemeStore } from '../stores/theme';
use([BarChart, LineChart, GridComponent, TooltipComponent, LegendComponent, DataZoomComponent, SVGRenderer]);
type Option = ComposeOption<BarSeriesOption | LineSeriesOption | GridComponentOption | TooltipComponentOption | LegendComponentOption | DataZoomComponentOption>;
const props = withDefaults(defineProps<{ labels: string[]; series: { name: string; data: number[] }[]; kind?: 'line' | 'bar'; label: string }>(), { kind: 'line' });
const theme = useThemeStore(), host = ref<HTMLElement>();
let chart: ECharts | undefined, observer: ResizeObserver | undefined;
const option = computed<Option>(() => ({
  animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  backgroundColor: 'transparent', color: [theme.primary, '#14b8a6', '#f59e0b', '#ec4899', '#38bdf8'],
  textStyle: { color: theme.dark ? '#a7afc3' : '#687085', fontFamily: 'Inter, Microsoft YaHei, sans-serif' },
  tooltip: { trigger: 'axis', confine: true, renderMode: 'richText' },
  legend: { type: 'scroll', top: 0, left: 0, textStyle: { color: theme.dark ? '#c4ccdc' : '#687085', fontSize: 11 } },
  grid: { left: 48, right: 14, top: 52, bottom: 62 },
  xAxis: { type: 'category', data: props.labels, axisLine: { lineStyle: { color: theme.dark ? '#333b4b' : '#e5e7ee' } }, axisTick: { show: false }, axisLabel: { hideOverlap: true } },
  yAxis: { type: 'value', splitLine: { lineStyle: { color: theme.dark ? '#2b3343' : '#edf0f5' } }, axisLabel: { formatter: (v: number) => v >= 10000 ? `${v / 10000}万` : String(v) } },
  dataZoom: [{ type: 'inside' }, { type: 'slider', height: 16, bottom: 8, borderColor: 'transparent' }],
  series: props.series.map(s => props.kind === 'bar' ? { ...s, type: 'bar' as const, barMaxWidth: 28, itemStyle: { borderRadius: [4, 4, 0, 0] } } : { ...s, type: 'line' as const, smooth: true, showSymbol: false, lineStyle: { width: 2.5 } }),
}));
function draw() { if (host.value && host.value.clientWidth) { chart ??= init(host.value, undefined, { renderer: 'svg' }); chart.setOption(option.value, { notMerge: true }); chart.resize(); } }
function resize() { chart?.resize(); }
function start() { if (observer || !host.value) return; observer = new ResizeObserver(() => { if (chart) resize(); else draw(); }); observer.observe(host.value); window.addEventListener('resize', resize); void nextTick(draw); }
function stop() { observer?.disconnect(); observer = undefined; window.removeEventListener('resize', resize); chart?.dispose(); chart = undefined; }
watch(option, () => void nextTick(draw), { deep: true });
onMounted(start); onActivated(start); onDeactivated(stop); onBeforeUnmount(stop);
</script>
<template><div ref="host" class="chart-host" role="img" :aria-label="label" :data-chart="label" /></template>
