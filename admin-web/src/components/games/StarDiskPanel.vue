<script setup lang="ts">
import { computed, h, nextTick, onMounted, ref, watch } from 'vue';
import { NAlert, NButton, NDataTable, NDrawer, NDrawerContent, NEmpty, NInput, NSelect, NSwitch, NTabPane, NTabs, type DataTableColumns, type InputInst } from 'naive-ui';
import { animateGameTabs, tabAttributes } from './tabAttributes';
import SectionCard from '../SectionCard.vue';
import GameSessions from './GameSessions.vue';
import { downloadStar, getStarConfig, previewStarRows, previewStarWorkbook, publishStar, saveStarSettings, type StarConfig, type StarPreview, type StarRow } from '../../api/games';
import { useAction, useMobile } from '../../composables/workbench';
const {busy,error,run} = useAction(), mobile = useMobile();
const lightIcons: Record<string,string> = {BLUE:'🔵',YELLOW:'🟡',RED:'🔴'};
const config = ref<StarConfig|null>(null), tab = ref('settings'), kind = ref<StarRow['kind']>('aspect'), selectedId = ref(''), rowName = ref(''), rowContent = ref(''), drawer = ref(false);
const enabled = ref(false), notice = ref(''), noticeInput = ref<InputInst|null>(null), settingsShow = ref(false);
const preview = ref<StarPreview|null>(null), previewSource = ref<'editor'|'workbook'>('editor'), file = ref<File|null>(null), publishedVersion = ref<number|null>(null);
let generation = 0;
function discard() { generation++; preview.value = null; }
async function loadData() { const result = await getStarConfig(); config.value = result; enabled.value = result.enabled; notice.value = result.penalty_notice_template; discard(); }
const load = ()=>run(loadData);
const rows = computed(()=>config.value?.rows.filter(r=>r.kind === kind.value) || []);
const selected = computed(()=>config.value?.rows.find(r=>r.id === selectedId.value));
const kindOptions = [{label:'四象',value:'aspect'},{label:'二十八星宿',value:'star'},{label:'灯色',value:'light'}];
const noticeExample = computed(()=>notice.value.replace(/{{|}}|\{([^{}]+)\}/g,(token,variable:string)=>token === '{{' ? '{' : token === '}}' ? '}' : config.value?.penalty_notice_variables[variable]?.example ?? token));
async function insertVariable(key:string) {
  const el = noticeInput.value?.textareaElRef, token = `{${key}}`, start = el?.selectionStart ?? notice.value.length, end = el?.selectionEnd ?? start;
  notice.value = notice.value.slice(0,start) + token + notice.value.slice(end); await nextTick(); noticeInput.value?.focus(); el?.setSelectionRange(start + token.length,start + token.length);
}
function openRow(row:StarRow) { discard(); selectedId.value = row.id; rowName.value = row.name; rowContent.value = row.content; error.value = ''; drawer.value = true; }
async function readPreview(source:'editor'|'workbook') {
  if (!config.value) return;
  discard(); previewSource.value = source; const current = generation;
  await run(async()=> {
    let result:StarPreview;
    if (source === 'editor') {
      if (!rowName.value.trim() || !rowContent.value.trim()) throw new Error('请填写名称与内容');
      const updated = config.value!.rows.map(r=>r.id === selectedId.value ? {...r,name:rowName.value,content:rowContent.value} : r);
      result = await previewStarRows(config.value!.version,updated);
    } else {
      if (!file.value || !file.value.name.toLowerCase().endsWith('.xlsx')) throw new Error('请选择 .xlsx 文件');
      if (file.value.size > 5*1024*1024) throw new Error('Excel 文件不能超过 5 MB');
      result = await previewStarWorkbook(file.value);
    }
    if (current === generation) preview.value = result;
  });
}
async function publish() { const batch = preview.value?.batch_id; if (!batch || preview.value?.errors.length) return; await run(async()=> { const result = await publishStar(batch); publishedVersion.value = result.version; discard(); drawer.value = false; await loadData(); },'内容已发布，从新局生效'); }
async function saveSettings() { if (!config.value) return; await run(async()=> { const result = await saveStarSettings({enabled:enabled.value,penalty_notice_template:notice.value,settings_version:config.value!.settings_version}); config.value!.settings_version = result.settings_version; config.value!.enabled = enabled.value; config.value!.penalty_notice_template = notice.value; settingsShow.value = false; },'星盘设置已保存'); }
function chooseFile(event:Event) { file.value = (event.target as HTMLInputElement).files?.[0] || null; discard(); }
const columns:DataTableColumns<StarRow> = [{title:'编号',key:'id',width:100},{title:'名称',key:'name',width:160,render:row=>(lightIcons[row.id]||'')+row.name},{title:'内容',key:'content',minWidth:240},{title:'操作',key:'action',width:110,render:row=>h(NButton,{size:'small',onClick:()=>openRow(row)},()=> '预览编辑')}];
watch([rowName,rowContent,kind,file],discard); onMounted(load);
</script>
<template>
  <NAlert type="info" class="drawer-section">4–8 人报名开局；开局后 /退出 仅本人离席，编号保留，剩余至少 3 人可继续，少于 3 人结束。当前玩家或已选目标离席会取消本轮安排，发送 /继续 推进。星象与灯色按已发布版本抽取：🔵 蓝灯、🟡 黄灯、🔴 红灯。</NAlert>
  <NAlert v-if="error && !drawer && !settingsShow" type="error" class="drawer-section">{{ error }}<NButton v-if="error.includes('版本冲突')" text @click="load">重新读取星盘版本</NButton></NAlert>
  <NAlert v-if="publishedVersion" type="success" class="drawer-section">已发布内容版本 {{ publishedVersion }}，从新局生效，现有对局继续使用原版本。</NAlert>
  <NTabs v-model:value="tab" type="line" :animated="animateGameTabs">
    <NTabPane name="settings" :tab-props="tabAttributes('settings', tab)" tab="对局设置与当前对局" display-directive="show:lazy"><SectionCard title="对局设置" :description="config ? `内容版本 ${config.version} · 设置版本 ${config.settings_version}` : '正在读取设置'">
      <template #actions><div class="action-row"><NButton :loading="busy" @click="load">刷新星盘</NButton><NButton type="primary" :disabled="!config || busy" @click="settingsShow = true">编辑设置</NButton></div></template>
      <template v-if="config"><div class="rule-facts"><div class="rule-fact"><span>游戏状态</span><strong>{{ config.enabled ? '已启用' : '已停用' }}</strong></div><div class="rule-fact"><span>内容条目</span><strong>{{ config.rows.length }}</strong></div></div><h3>投票通过公告</h3><p class="notice-preview">{{ config.penalty_notice_template }}</p></template><NEmpty v-else description="尚未加载星盘配置" />
    </SectionCard><GameSessions game-key="star-disk" /></NTabPane>
    <NTabPane name="content" :tab-props="tabAttributes('content', tab)" tab="星盘内容编辑" display-directive="show:lazy"><SectionCard title="星盘内容" description="选择分类并编辑条目，预览差异后发布到新局。"><div class="filter-row"><NSelect v-model:value="kind" :options="kindOptions" aria-label="星盘分类" /></div><NDataTable v-if="!mobile" :columns="columns" :data="rows" :scroll-x="650" :row-key="r=>r.id" /><div v-else class="record-list"><article v-for="row in rows" :key="row.id" class="record-card"><h3>{{ row.id }} · {{ lightIcons[row.id] }}{{ row.name }}</h3><p>{{ row.content }}</p><NButton :disabled="busy" @click="openRow(row)">预览编辑</NButton></article></div></SectionCard></NTabPane>
    <NTabPane name="excel" :tab-props="tabAttributes('excel', tab)" tab="Excel 导入与导出" display-directive="show:lazy"><SectionCard title="Excel 工作簿" description="支持 .xlsx，最大 5 MB。导入后先检查错误与差异，再发布到新局。"><div class="action-row"><NButton :loading="busy" :disabled="!config" @click="run(()=>downloadStar(false))">导出内容</NButton><NButton :loading="busy" :disabled="!config" @click="run(()=>downloadStar(true))">下载模板</NButton></div><label class="field workbook-file">选择 Excel 文件<input type="file" accept=".xlsx" aria-label="选择 Excel 文件" :disabled="busy" @change="chooseFile" /></label><p class="muted">{{ file?.name || '尚未选择文件' }}</p><NButton type="primary" :disabled="!file || !config || busy" :loading="busy" @click="readPreview('workbook')">预览导入</NButton></SectionCard></NTabPane>
  </NTabs>
  <SectionCard v-if="preview && previewSource === 'workbook' && tab === 'excel'" title="导入预览与差异"><NAlert v-for="(issue,i) in preview.errors" :key="i" type="error">{{ [issue.sheet,issue.row && `第 ${issue.row} 行`,issue.column,issue.message,issue.suggestion].filter(Boolean).join(' · ') }}</NAlert><article v-for="change in preview.changes" :key="change.id" class="diff-card"><h3>{{ change.id }}</h3><p class="diff-before">发布前　{{ change.before.name }}　{{ change.before.content }}</p><p class="diff-after">发布后　{{ change.after.name }}　{{ change.after.content }}</p></article><p v-if="!preview.errors.length && !preview.changes.length" class="muted">内容与当前版本相同。</p><NButton type="primary" :disabled="!preview.batch_id || !!preview.errors.length" :loading="busy" @click="publish">发布到新局</NButton></SectionCard>
  <NDrawer v-model:show="drawer" :width="mobile ? '100%' : 640" :mask-closable="!busy" :close-on-esc="!busy" @after-leave="discard"><NDrawerContent title="星盘条目 · 预览编辑" closable><NAlert v-if="error" type="error" class="drawer-section">{{ error }}<NButton v-if="error.includes('版本冲突')" text @click="drawer = false; load()">关闭并重新读取版本</NButton></NAlert><div class="form-stack"><p class="muted">{{ selectedId }} · 编辑后需预览并发布到新局</p><label class="field">名称<NInput v-model:value="rowName" :disabled="busy" :input-props="{'aria-label':'星盘条目名称'}" /></label><label class="field">内容<NInput v-model:value="rowContent" :disabled="busy" type="textarea" :maxlength="selected?.kind === 'star' ? 300 : 120" :input-props="{'aria-label':'星盘条目内容'}" /></label><NButton :disabled="busy" @click="readPreview('editor')">预览修改</NButton><template v-if="preview && previewSource === 'editor'"><NAlert v-for="(issue,i) in preview.errors" :key="i" type="error">{{ [issue.message,issue.suggestion].filter(Boolean).join(' · ') }}</NAlert><article v-for="change in preview.changes" :key="change.id" class="diff-card"><h3>{{ change.id }}</h3><p class="diff-before">发布前　{{ change.before.name }}　{{ change.before.content }}</p><p class="diff-after">发布后　{{ change.after.name }}　{{ change.after.content }}</p></article><p v-if="!preview.changes.length && !preview.errors.length">内容与当前版本相同。</p></template></div><template #footer><div class="action-row"><NButton :disabled="busy" @click="drawer = false">关闭</NButton><NButton type="primary" :loading="busy" :disabled="!preview?.batch_id || !!preview.errors.length || previewSource !== 'editor'" @click="publish">发布到新局</NButton></div></template></NDrawerContent></NDrawer>
  <NDrawer v-model:show="settingsShow" :width="mobile ? '100%' : 560" :mask-closable="!busy" :close-on-esc="!busy"><NDrawerContent title="星盘对局设置" closable><NAlert v-if="error" type="error" class="drawer-section">{{ error }}<NButton v-if="error.includes('版本冲突')" text @click="settingsShow = false; load()">关闭并重新读取版本</NButton></NAlert><div class="form-stack"><div class="switch-row"><span>启用游戏</span><NSwitch v-model:value="enabled" aria-label="启用星盘游戏" /></div><label class="field">投票通过公告模板<NInput ref="noticeInput" v-model:value="notice" type="textarea" :input-props="{'aria-label':'投票通过公告模板'}" /></label><div class="action-row"><NButton v-for="(info,key) in config?.penalty_notice_variables" :key="key" size="small" :title="info.label" @click="insertVariable(String(key))">{{ '{' + key + '}' }}</NButton></div><h3>示例预览</h3><p class="notice-preview">{{ noticeExample }}</p></div><template #footer><div class="action-row"><NButton :disabled="busy" @click="settingsShow = false">取消</NButton><NButton type="primary" :loading="busy" @click="saveSettings">保存设置</NButton></div></template></NDrawerContent></NDrawer>
</template>
