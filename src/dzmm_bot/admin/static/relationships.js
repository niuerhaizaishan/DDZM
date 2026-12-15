export async function mountRelationships(root) {
  const $ = s => root.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fields = {
    growth_enabled: {label:'开启亲密度增长'},
    applications_enabled: {label:'允许新绑定申请'},
    chop_intimacy_gain: {label:'普通凿', unit:'点', max:100},
    critical_intimacy_gain: {label:'暴击', unit:'点', max:100},
    climax_intimacy_gain: {label:'高潮额外增长', unit:'点', max:100},
    game_intimacy_gain: {label:'游戏每轮 / 手', unit:'点', max:100},
    random_event_intimacy_gain: {label:'随机事件达标奖励', unit:'点', max:100},
    bound_daily_decay: {label:'绑定后每日衰减', unit:'点', max:100},
    daily_decay: {label:'绑定前每日衰减', unit:'点', max:100},
    break_decay_step: {label:'断凿递增衰减', unit:'点', max:100},
    auto_end_threshold: {label:'自动解除阈值', unit:'点', max:100, hint:'亲密度低于此值时自动解除关系'},
    spring_daily_restock_quantity: {label:'春药每次补货库存', unit:'份', max:999999},
    viagra_daily_restock_quantity: {label:'伟哥每次补货库存', unit:'份', max:999999},
    restock_times: {label:'每日补货时间', hint:'北京时间，多个 HH:MM 用逗号分隔；最多24个，例如 09:00,14:00'},
    threshold: {label:'绑定所需亲密度', unit:'点', min:1, max:100},
    fee: {label:'绑定费用', unit:'摸鱼币', max:999999},
    expiry_hours: {label:'申请有效期', unit:'小时', min:1, max:720},
    relationship_limit: {label:'每人关系上限', unit:'条', min:1, max:10000, hint:'留空表示不限；不影响已有关系'},
    pending_limit: {label:'待处理申请上限', unit:'份 / 人', min:1, max:100},
    rebind_cooldown_hours: {label:'重新绑定冷却', unit:'小时', max:720},
    growth_percent: {label:'兼容增长概率', unit:'%', max:100},
    growth_amount: {label:'兼容单次增长值', unit:'点', max:100},
  };
  const groups = [
    {title:'亲密度增长', description:'按触发类型设置增长值，亲密度最高为 100。', keys:['chop_intimacy_gain','critical_intimacy_gain','climax_intimacy_gain','game_intimacy_gain','random_event_intimacy_gain']},
    {title:'每日衰减', description:'曾绑定的双方在解除后仍按日衰减。连续断凿时在基础衰减上逐日递增。', keys:['daily_decay','bound_daily_decay','break_decay_step','auto_end_threshold']},
    {title:'商品与定时补货', description:'春药、伟哥分别设置每次补货库存，互不影响；到点将库存恢复为各自设置的数量，不累计。价格统一在商品管理中编辑，补货时间为北京时间。', keys:['spring_daily_restock_quantity','viagra_daily_restock_quantity','restock_times']},
    {title:'关系绑定', description:'设置申请门槛、费用和数量限制。', keys:['threshold','fee','expiry_hours','relationship_limit','pending_limit','rebind_cooldown_hours']},
  ];
  let data;
  const key = () => {
    if (typeof globalThis.crypto?.randomUUID === 'function') return globalThis.crypto.randomUUID();
    const bytes = new Uint8Array(16);
    if (typeof globalThis.crypto?.getRandomValues === 'function') {
      globalThis.crypto.getRandomValues(bytes);
    } else {
      for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
    }
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    const hex = Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
    return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
  };
  async function request(path, method='GET', body, version) {
    const token=sessionStorage.getItem('dzmm-admin-token'), session=sessionStorage.getItem('dzmm-admin-session');
    const response=await fetch('/api/relationships/'+path,{method,headers:{...(token?{'X-Admin-Token':token}:{'X-Admin-Session':session}),...(body?{'Content-Type':'application/json','Idempotency-Key':key()}:{}),...(version!=null?{'If-Match':String(version)}:{})},body:body?JSON.stringify(body):undefined});
    let result;
    try { result = await response.json(); }
    catch { throw Error(response.ok ? '服务器返回格式异常，请重新打开页面后确认结果。' : `请求失败（${response.status}），请稍后重试。`); }
    if (!response.ok) {
      const detail = result.detail;
      const message = typeof detail === 'string' ? detail : detail?.message || (Array.isArray(detail) ? detail.map(v => v.msg).join('；') : result.message);
      throw Error(message || `请求失败（${response.status}），请检查填写内容后重试。`);
    }
    return result;
  }
  function notice(message, kind='success') {
    const status = $('#status');
    status.hidden = false;
    status.dataset.kind = kind;
    status.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    status.textContent = message;
  }
  async function run(fn, {button, success='保存成功。', failure='保存失败', pending='保存中…'}={}) {
    if (button?.disabled) return;
    const original = button?.textContent;
    if (button) { button.disabled = true; button.textContent = pending; }
    try { await fn(); if (success) notice(success); }
    catch(e) { notice(`${failure}：${e.message || '网络异常，请稍后重试。'}`, 'error'); }
    finally { if (button) { button.disabled = false; button.textContent = original; } }
  }
  const table=(headers,rows)=>'<table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+ (rows.length?rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join(''):`<tr><td colspan="${headers.length}" class="rel-empty">暂无记录</td></tr>`)+'</tbody></table>';
  function render() {
    const users=Object.fromEntries(data.users.map(u=>[u.id,`${u.name} (${u.number})`])); const name=id=>esc(users[id]||id);
    const search=$('#search').value.trim().toLowerCase(), state=$('#state').value;
    const matches=r=>!search||JSON.stringify({...r,a:users[r.user_a||r.sender_id],b:users[r.user_b||r.target_id]}).toLowerCase().includes(search);
    $('#relationships').innerHTML=table(['编号','双方','双方称谓','绑定 / 解除','操作'], data.relationships.filter(matches).filter(r=>!state||state==='active'&&!r.ended_at||state==='ended'&&r.ended_at).map(r=>[esc('R'+r.id),name(r.user_a)+' / '+name(r.user_b),esc(r.title_a)+' / '+esc(r.title_b),esc(r.created_at)+'<br>'+esc(r.ended_at||'生效中'),r.ended_at?'':`<button data-action="end" data-id="${r.id}">强制解除</button>`]));
    $('#applications').innerHTML=table(['编号','方向与称谓','费用','状态 / 截止','操作'],data.applications.filter(matches).filter(r=>!state||state==='pending'&&r.status==='pending').map(r=>[esc('#'+r.id)+(r.relationship_id?'（变更）':''),name(r.sender_id)+' → '+name(r.target_id)+'<br>'+esc(r.title_sender)+' / '+esc(r.title_target),esc(r.fee)+' 币'+(r.status==='pending'?'（冻结）':r.status==='accepted'?'（已结算）':'（已退回）'),esc(r.status)+'<br>'+esc(r.expires_at),r.status==='pending'?`<button data-action="close" data-id="${r.id}">关闭并退款</button>`:'']));
    $('#intimacy').innerHTML=table(['员工一','员工二','亲密度'],data.intimacy.filter(matches).map(r=>[name(r.user_a),name(r.user_b),esc(r.value)]));
    $('#audit').innerHTML=table(['时间','操作人','操作','内容'],data.audit.map(r=>[esc(r.created_at),esc(r.actor),esc(r.action),esc(JSON.stringify(r.detail))]));
  }
  function field(key) {
    if (!(key in data.settings)) return '';
    const value = data.settings[key], spec = fields[key] || {label:key};
    if (typeof value === 'boolean') return `<label class="rel-switch"><input name="${esc(key)}" type="checkbox" ${value?'checked':''}><span>${esc(spec.label)}</span></label>`;
    const hint = spec.hint ? `<small id="rel-hint-${esc(key)}">${esc(spec.hint)}</small>` : '';
    const attrs = spec.hint ? `aria-describedby="rel-hint-${esc(key)}"` : '';
    const input = key === 'restock_times'
      ? `<input name="${key}" type="text" value="${esc((value || []).join(', '))}" required ${attrs}>`
      : `<input name="${esc(key)}" type="number" value="${esc(value ?? '')}" min="${spec.min ?? 0}" ${spec.max != null ? `max="${spec.max}"` : ''} step="1" ${key === 'relationship_limit' ? 'placeholder="不限"' : 'required'} ${attrs}>`;
    return `<label class="rel-field"><span>${esc(spec.label)}</span><span class="rel-input">${input}${spec.unit ? `<span class="rel-unit">${esc(spec.unit)}</span>` : ''}</span>${hint}</label>`;
  }
  function settingsFields() {
    const toggleKeys = ['growth_enabled','applications_enabled'];
    const advancedKeys = ['growth_percent','growth_amount'];
    const known = new Set([...toggleKeys, ...advancedKeys, 'restock_time', 'daily_restock_quantity', 'stock_naming_daily_restock_quantity', 'stock_naming_restock_time', ...groups.flatMap(group => group.keys)]);
    const otherKeys = Object.keys(data.settings).filter(key => !known.has(key));
    return `<div class="rel-switches">${toggleKeys.map(field).join('')}</div>`
      + groups.map(group => `<fieldset class="rel-settings-group"><legend>${group.title}</legend><p class="rel-help">${group.description}</p><div class="rel-fields-grid">${group.keys.map(field).join('')}</div></fieldset>`).join('')
      + `<details class="rel-advanced"><summary>高级与兼容设置</summary><p class="rel-help">兼容原有增长参数；一般情况下使用上方按类型配置的增长值。</p><div class="rel-fields-grid">${[...advancedKeys, ...otherKeys].map(field).join('')}</div></details>`;
  }
  async function load() {
    data = await request('dashboard');
    $('#fields').innerHTML = settingsFields();
    const options='<option value="">选择员工</option>'+data.users.map(u=>`<option value="${esc(u.id)}">${esc(u.name)} (${u.number})</option>`).join('');
    $('#user-a').innerHTML=options;
    $('#user-b').innerHTML=options;
    render();
  }
  $('#search').oninput=render;$('#state').onchange=render;
  $('#settings').onsubmit=e=>{e.preventDefault();run(async()=>{const changes={};for(const [k,v] of Object.entries(data.settings)){const el=root.querySelector(`[name="${k}"]`);if(!el)continue;changes[k]=typeof v==='boolean'?el.checked:k==='relationship_limit'&&el.value===''?null:k==='restock_times'?el.value.split(/[,，\s]+/).filter(Boolean):Number(el.value);}await request('settings','PATCH',changes,data.version);notice('设置已保存，正在更新页面…');await load();},{button:e.submitter || $('#settings').querySelector('button'),success:'设置保存成功。',failure:'设置保存失败，或保存后页面更新失败'});};
  $('#intimacy-form').onsubmit=e=>{e.preventDefault();run(async()=>{await request('actions','POST',{action:'intimacy',user_a:$('#user-a').value,user_b:$('#user-b').value,value:Number($('#value').value),reason:$('#reason').value});notice('亲密度已保存，正在更新页面…');await load();},{button:e.submitter || $('#intimacy-form').querySelector('button'),success:'亲密度调整保存成功。',failure:'亲密度保存失败，或保存后页面更新失败'});};
  root.addEventListener('click',e=>{const button=e.target.closest('[data-action]');if(!button)return;const reason=prompt('请输入操作原因（将留审计记录）');if(!reason)return;run(async()=>{await request('actions','POST',{action:button.dataset.action,id:Number(button.dataset.id),reason});notice('操作已完成，正在更新页面…');await load();},{button,success:button.dataset.action==='end'?'关系已解除。':'申请已关闭，冻结费用已退回。',failure:'操作失败，或操作后页面更新失败',pending:'处理中…'});});
  await run(load, {success:null, failure:'加载失败，请重新打开亲密关系页面'});
}

if (document.querySelector('.relationship-admin')) mountRelationships(document);
