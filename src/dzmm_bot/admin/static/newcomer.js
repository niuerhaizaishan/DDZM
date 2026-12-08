export async function mountNewcomer(root) {
  const $ = selector => root.querySelector(selector);
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const time = value => value ? new Intl.DateTimeFormat('zh-CN', {timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).format(new Date(value)) : '—';
  const stages = ['入职报到', '了解公司', '升职加薪', '真正摸鱼'];
  let settings, page = 1, hasMore = false, selected = null, canModerate = false;
  let taskGroups = [];
  let taskNumbers = {};
  const taskNumber = id => taskNumbers[id] ?? id;
  function notice(text) { $('#notice').hidden = false; $('#notice').textContent = text; }
  async function request(resource, options = {}) {
    const token = sessionStorage.getItem('dzmm-admin-token');
    const session = sessionStorage.getItem('dzmm-admin-session');
    if (!token && !session) throw Error('请先返回管理台登录。');
    const url = resource.startsWith('/') ? resource : '/api/game/newcomer/' + resource;
    const response = await fetch(url, {...options, headers:{...(token ? {'X-Admin-Token':token} : {'X-Admin-Session':session}), ...options.headers}});
    const body = await response.json();
    if (!response.ok) throw Error(typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail ?? body));
    return body;
  }
  function requestId() {
    if (crypto.randomUUID) return crypto.randomUUID();
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 15) | 64; bytes[8] = (bytes[8] & 63) | 128;
    const hex = [...bytes].map(value => value.toString(16).padStart(2, '0')).join('');
    return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join('-');
  }
  const post = (resource, body, extra = {}) => request(resource, {method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':requestId(),...extra},body:JSON.stringify(body)});
  function permissions() {
    for (const control of root.querySelectorAll('#outage-form input, #outage-form button')) control.disabled = !canModerate;
    if ($('#retry')) $('#retry').disabled = !canModerate;
  }
  async function run(button, operation) {
    button.disabled = true;
    try { await operation(); } catch (error) { notice(error.message); } finally { button.disabled = false; }
  }
  function table(headers, rows) {
    return '<table><thead><tr>' + headers.map(x => '<th>' + esc(x) + '</th>').join('') + '</tr></thead><tbody>' + (rows.length ? rows.map(row => '<tr>' + row.map(x => '<td>' + x + '</td>').join('') + '</tr>').join('') : '<tr><td colspan="' + headers.length + '">暂无记录</td></tr>') + '</tbody></table>';
  }
  function groupState() { $('#groups').hidden = $('#all-groups').checked; }
  function summary() {
    const count = Object.keys(settings?.task_labels ?? {}).length;
    const total = count * Number($('#task_reward').value) + taskGroups.length * Number($('#stage_reward').value) + Number($('#graduation_reward').value);
    $('#reward-summary').textContent = `${count}项任务 · ${taskGroups.length}个阶段 · 按时完成共${total}摸鱼币及毕业称号（有效期一个月）`;
  }
  async function loadSettings() {
    const data = await request('settings'); settings = data.settings;
    taskNumbers = data.task_numbers ?? {};
    taskGroups = data.task_groups;
    for (const key of ['enabled','welcome_enabled','guide_enabled']) $('#' + key).checked = settings[key];
    for (const key of ['hours','task_reward','stage_reward','graduation_reward','title','welcome_text']) $('#' + key).value = settings[key];
    $('#blocked_name_prefixes').value = settings.blocked_name_prefixes.join('\n');
    $('#program-status').textContent = settings.enabled ? '新手挑战已开启' : '新手挑战待开启';
    $('#settings-version').textContent = `规则版本 ${settings.version} · 开放起点 ${time(settings.starts_at)}`;
    $('#all-groups').checked = settings.group_ids.length === 0;
    $('#groups').innerHTML = data.groups.map(g => `<label><input type="checkbox" value="${esc(g.id)}" ${settings.group_ids.includes(g.id) ? 'checked' : ''}> ${esc(g.name)}</label>`).join('');
    $('#task-rules').textContent = Object.values(data.available_routes).some(routes => routes.length > 1)
      ? '可为支持的任务开启实操替代或条件教学。'
      : '按任务条件判定。游戏或活动未开放时，等开放后再完成。';
    const taskRow = id => {
      const checked = route => settings.routes[id].includes(route) ? 'checked' : '';
      const routes = data.available_routes?.[id];
      const number = esc(taskNumber(id));
      const condition = data.completion_conditions?.[id];
      return `<tr data-task="${esc(id)}"><td>${number}</td><td><input data-name type="text" maxlength="64" required value="${esc(settings.task_labels[id])}" aria-label="${number}任务名称"></td><td><textarea data-instruction maxlength="500" required aria-label="${number}引导文案">${esc(settings.instructions[id])}</textarea>${condition ? `<p class="muted">实际完成条件：${esc(condition)}</p>` : ''}</td><td class="routes">按任务条件${routes?.includes('alternative') ? `<label><input data-route="alternative" type="checkbox" ${checked('alternative')}> 实操替代</label>` : ''}${routes?.includes('teaching') ? `<label><input data-route="teaching" type="checkbox" ${checked('teaching')}> 条件教学</label>` : ''}</td></tr>`;
    };
    $('#tasks').innerHTML = taskGroups.map(({name, tasks}, index) =>
      `<tr class="task-stage"><th colspan="4">第${index + 1}阶段 · ${esc(name)}</th></tr>` + tasks.map(taskRow).join('')
    ).join('');
    groupState(); summary();
  }
  async function loadPlayers() {
    const data = await request('players?' + new URLSearchParams({query:$('#query').value.trim(),page:String(page),page_size:'20'}));
    hasMore = data.has_more;
    $('#players').innerHTML = table(['员工','进度','当前阶段','截止（北京时间）','已获奖励','操作'], data.items.map(p => [esc(`${p.name} #${p.employee_number}`),esc(`${p.completed.length}/${Object.keys(p.task_labels).length}`),esc(p.graduated ? '已毕业' : p.expired ? '已超时' : ((p.stages ?? stages)[p.stage-1] ?? '已完成')),esc(time(p.deadline)),esc(p.earned + '币'),`<button type="button" data-player="${esc(p.user_id)}">查看详情</button>`]));
    $('#page-label').textContent = `第${page}页`; $('#previous').disabled = page === 1; $('#next').disabled = !hasMore;
  }
  async function showPlayer(id) {
    const p = await request('players/' + encodeURIComponent(id)); selected = id;
    const numbers = p.task_numbers ?? taskNumbers;
    const playerTaskNumber = taskId => numbers[taskId] ?? taskId;
    const tasks = [...p.tasks].sort((a, b) =>
      playerTaskNumber(a.task_id).localeCompare(playerTaskNumber(b.task_id), 'zh-CN', {numeric:true}));
    const taskRows = tasks.map(t => [
      esc(`${playerTaskNumber(t.task_id)} ${p.task_labels[t.task_id]}`),
      esc({primary:'原任务',alternative:'实操替代',teaching:'教学'}[t.method] ?? t.method),
      esc(time(t.occurred_at)), esc(t.evidence),
    ]);
    const paid = new Set(p.paid);
    const rewardRows = p.rewards.map(r => [
      esc((paid.has(r.reward_key) ? '' : '旧版 · ') + (r.reward_key.startsWith('task:')
        ? `任务 ${playerTaskNumber(r.reward_key.slice(5))}`
        : r.reward_key.replace(/^v2:/, ''))),
      esc(r.amount), esc(time(r.paid_at)), esc(r.transaction_id),
    ]);
    $('#detail').hidden = false;
    $('#detail').innerHTML = `<h3>${esc(p.name)} #${esc(p.employee_number)}</h3><p>开始 ${esc(time(p.started_at))} · 截止 ${esc(time(p.deadline))} · 已补时 ${esc(p.extension_seconds)}秒 · 已获 ${esc(p.earned)}币</p><div class="scroll">${table(['任务','完成方式','完成时间','业务凭据'], taskRows)}</div><h3>奖励记录</h3><div class="scroll">${table(['奖励','金额','到账时间','流水编号'], rewardRows)}</div><p>补发会重新核对已满足的任务并补齐应得奖励，操作留有审计记录。</p><button id="retry" type="button">核对应得奖励并补发</button>`;
    $('#retry').addEventListener('click', event => run(event.currentTarget, async () => { const result = await post(`players/${id}/retry`, {}); await showPlayer(id); await loadPlayers(); notice(result.messages.length ? result.messages.join('\n') : '核对完成，应得奖励均已到账。'); }));
    permissions();
  }
  async function loadOutages() {
    const data = await request('outages');
    $('#outages').innerHTML = table(['故障开始','故障结束','说明','受影响人数','操作人','登记时间'], data.items.map(o => [esc(time(o.start)),esc(time(o.end)),esc(o.reason),esc(o.affected_count),esc(o.actor),esc(time(o.created_at))]));
  }
  async function load() {
    const identity = await request('/api/auth/me');
    canModerate = identity.role === 'super_admin'; permissions();
    await Promise.all([loadSettings(),loadPlayers(),loadOutages()]);
  }
  $('#refresh').addEventListener('click', event => run(event.currentTarget, load));
  $('#all-groups').addEventListener('change', groupState);
  for (const key of ['task_reward','stage_reward','graduation_reward']) $('#' + key).addEventListener('input', summary);
  $('#settings-form').addEventListener('submit', event => {
    event.preventDefault(); run(event.submitter, async () => {
      const changes = {};
      for (const key of ['enabled','welcome_enabled','guide_enabled']) changes[key] = $('#' + key).checked;
      for (const key of ['hours','task_reward','stage_reward','graduation_reward']) changes[key] = Number($('#' + key).value);
      for (const key of ['title','welcome_text']) changes[key] = $('#' + key).value;
      changes.blocked_name_prefixes = $('#blocked_name_prefixes').value.split(/\r?\n/).map(value => value.trim()).filter(Boolean);
      changes.group_ids = $('#all-groups').checked ? [] : [...root.querySelectorAll('#groups input:checked')].map(x => x.value);
      if (!$('#all-groups').checked && !changes.group_ids.length) throw Error('请选择适用群，或选择所有已启用监听的群。');
      changes.task_labels = {}; changes.instructions = {}; changes.routes = {};
      for (const row of root.querySelectorAll('#tasks tr[data-task]')) { const id = row.dataset.task; changes.task_labels[id] = row.querySelector('[data-name]').value; changes.instructions[id] = row.querySelector('[data-instruction]').value; changes.routes[id] = ['primary', ...[...row.querySelectorAll('[data-route]:checked')].map(x => x.dataset.route)]; }
      await post('settings', changes, {'If-Match':String(settings.version)}); await loadSettings(); notice('新手任务设置已保存。');
    });
  });
  $('#search-form').addEventListener('submit', event => { event.preventDefault(); page = 1; run(event.submitter, loadPlayers); });
  $('#previous').addEventListener('click', event => { if (page > 1) { page--; run(event.currentTarget, loadPlayers); } });
  $('#next').addEventListener('click', event => { if (hasMore) { page++; run(event.currentTarget, loadPlayers); } });
  $('#players').addEventListener('click', event => { const button = event.target.closest('[data-player]'); if (button) run(button, () => showPlayer(button.dataset.player)); });
  $('#outage-form').addEventListener('submit', event => {
    event.preventDefault(); run(event.submitter, async () => {
      const payload = {start:$('#outage-start').value + '+08:00',end:$('#outage-end').value + '+08:00',reason:$('#outage-reason').value.trim()};
      const result = await post('outages',payload); await Promise.all([loadOutages(),loadPlayers()]); if (selected) await showPlayer(selected); notice(`故障已登记，已调整${result.affected_count}名新人的截止时间。`);
    });
  });
  permissions();
  await load();
}

if (document.querySelector('#settings-form') && !document.querySelector('#app-shell')) {
  mountNewcomer(document).catch(error => { const notice = document.querySelector('#notice'); notice.hidden = false; notice.textContent = error.message; });
}
