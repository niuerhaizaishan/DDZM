export async function mountRelationships(root) {
  const $ = s => root.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const labels = {growth_enabled:'开启亲密度增长',applications_enabled:'允许新绑定申请',growth_percent:'增长概率（%）',growth_amount:'单次增长值',threshold:'绑定门槛',fee:'绑定费用',expiry_hours:'申请有效小时',relationship_limit:'每人关系上限（空为不限）',pending_limit:'发出申请上限',rebind_cooldown_hours:'重绑冷却小时'};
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
  const table=(headers,rows)=>'<table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+ (rows.length?rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join(''):'<tr><td>暂无记录</td></tr>')+'</tbody></table>';
  function render() {
    const users=Object.fromEntries(data.users.map(u=>[u.id,`${u.name} (${u.number})`])); const name=id=>esc(users[id]||id);
    const search=$('#search').value.trim().toLowerCase(), state=$('#state').value;
    const matches=r=>!search||JSON.stringify({...r,a:users[r.user_a||r.sender_id],b:users[r.user_b||r.target_id]}).toLowerCase().includes(search);
    $('#relationships').innerHTML=table(['编号','双方','双方称谓','绑定 / 解除','操作'], data.relationships.filter(matches).filter(r=>!state||state==='active'&&!r.ended_at||state==='ended'&&r.ended_at).map(r=>[esc('R'+r.id),name(r.user_a)+' / '+name(r.user_b),esc(r.title_a)+' / '+esc(r.title_b),esc(r.created_at)+'<br>'+esc(r.ended_at||'生效中'),r.ended_at?'':`<button data-action="end" data-id="${r.id}">强制解除</button>`]));
    $('#applications').innerHTML=table(['编号','方向与称谓','费用','状态 / 截止','操作'],data.applications.filter(matches).filter(r=>!state||state==='pending'&&r.status==='pending').map(r=>[esc('#'+r.id)+(r.relationship_id?'（变更）':''),name(r.sender_id)+' → '+name(r.target_id)+'<br>'+esc(r.title_sender)+' / '+esc(r.title_target),esc(r.fee)+' 币'+(r.status==='pending'?'（冻结）':r.status==='accepted'?'（已结算）':'（已退回）'),esc(r.status)+'<br>'+esc(r.expires_at),r.status==='pending'?`<button data-action="close" data-id="${r.id}">关闭并退款</button>`:'']));
    $('#intimacy').innerHTML=table(['员工一','员工二','亲密度'],data.intimacy.filter(matches).map(r=>[name(r.user_a),name(r.user_b),esc(r.value)]));
    $('#audit').innerHTML=table(['时间','操作人','操作','内容'],data.audit.map(r=>[esc(r.created_at),esc(r.actor),esc(r.action),esc(JSON.stringify(r.detail))]));
  }
  async function load() {data=await request('dashboard');$('#fields').innerHTML=Object.entries(data.settings).map(([k,v])=>`<label>${esc(labels[k])}<input name="${k}" ${typeof v==='boolean'?`type="checkbox" ${v?'checked':''}`:`type="number" value="${v??''}" min="${['growth_amount','threshold','expiry_hours','relationship_limit','pending_limit'].includes(k)?1:0}" ${['growth_amount','growth_percent','threshold'].includes(k)?'max="100"':''}`}></label>`).join('');const options='<option value="">选择员工</option>'+data.users.map(u=>`<option value="${esc(u.id)}">${esc(u.name)} (${u.number})</option>`).join('');$('#user-a').innerHTML=options;$('#user-b').innerHTML=options;render();}
  $('#search').oninput=render;$('#state').onchange=render;
  $('#settings').onsubmit=e=>{e.preventDefault();run(async()=>{const changes={};for(const [k,v] of Object.entries(data.settings)){const el=root.querySelector(`[name="${k}"]`);changes[k]=typeof v==='boolean'?el.checked:k==='relationship_limit'&&el.value===''?null:Number(el.value);}await request('settings','PATCH',changes,data.version);notice('设置已保存，正在更新页面…');await load();},{button:e.submitter || $('#settings').querySelector('button'),success:'设置保存成功。',failure:'设置保存失败，或保存后页面更新失败'});};
  $('#intimacy-form').onsubmit=e=>{e.preventDefault();run(async()=>{await request('actions','POST',{action:'intimacy',user_a:$('#user-a').value,user_b:$('#user-b').value,value:Number($('#value').value),reason:$('#reason').value});notice('亲密度已保存，正在更新页面…');await load();},{button:e.submitter || $('#intimacy-form').querySelector('button'),success:'亲密度调整保存成功。',failure:'亲密度保存失败，或保存后页面更新失败'});};
  root.addEventListener('click',e=>{const button=e.target.closest('[data-action]');if(!button)return;const reason=prompt('请输入操作原因（将留审计记录）');if(!reason)return;run(async()=>{await request('actions','POST',{action:button.dataset.action,id:Number(button.dataset.id),reason});notice('操作已完成，正在更新页面…');await load();},{button,success:button.dataset.action==='end'?'关系已解除。':'申请已关闭，冻结费用已退回。',failure:'操作失败，或操作后页面更新失败',pending:'处理中…'});});
  await run(load, {success:null, failure:'加载失败，请重新打开亲密关系页面'});
}
