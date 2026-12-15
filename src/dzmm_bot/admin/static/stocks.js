export async function mountStocks(root) {
const $=s=>root.querySelector(s), esc=s=>String(s??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=v=>v==null?'待更新':Number(v).toFixed(2), key=()=>globalThis.crypto?.randomUUID?.()||(Date.now().toString(36)+"-"+Math.random().toString(36).slice(2));
const changeText=v=>v==null?'—':Number(v).toFixed(2)+'%';
let data, namingData, restockData, draft=[], paused=[], orderPage=1, fundingKey=key();
let selectedProfile;
function readVolatilityMultiplier(){
  const input=$('#volatility_multiplier'), value=input.value.trim(), multiplier=Number(value);
  if(!value||!Number.isFinite(multiplier)||multiplier<0||multiplier>10)throw Error('波动系数须为 0～10 的数字，支持小数。');
  return multiplier;
}
function updateVolatilityExample(){
  try { const n=readVolatilityMultiplier();$('#volatility-example').textContent=`示例：实际上涨 / 下跌 5%，按上涨 / 下跌 ${Number((5*n).toFixed(4))}% 计算。`; }
  catch { $('#volatility-example').textContent='请输入 0～10 的波动系数，默认 3。'; }
}
function readSellFeePercent(){
  const value=$('#sell_fee_percent').value.trim(), rate=Number(value);
  if(!value||!Number.isFinite(rate)||rate<0||rate>100)throw Error('卖出手续费率须为 0～100 的数字，支持小数。');
  return rate;
}
function updateFeeExample(){
  try { const rate=readSellFeePercent(), paid=Math.floor(100-rate);$('#fee-example').textContent=`示例：卖出总额 100 币，手续费 ${100-paid} 币，到账 ${paid} 币。`; }
  catch { $('#fee-example').textContent='请输入 0～100 的手续费率，默认 3%。'; }
}
function updateFeeDescriptions(){
  const rate=data.settings.sell_fee_percent??3;
  $('#fee-summary').textContent=`卖出收取 ${rate}% 手续费，扣费后到账向下取整。当天买入下个交易日可卖，卖出不恢复当日买入额度。`;
  $('#holdings-fee-hint').textContent=`现值尚未扣除卖出手续费（当前费率 ${rate}%），扣费后到账向下取整。钱包补币、扣币请使用现有钱包管理。`;
}

async function request(url, options = {}) {
  const token = sessionStorage.getItem('dzmm-admin-token');
  const session = sessionStorage.getItem('dzmm-admin-session');
  if (!token && !session) throw Error('请先返回管理台登录。');
  const response = await fetch(url, {
    ...options,
    headers: { ...(token ? {'X-Admin-Token': token} : {'X-Admin-Session': session}), ...options.headers },
  });
  const body = await response.json();
  if (!response.ok) {
    let detail = body.detail;
    if (typeof detail === 'string' && detail.startsWith('{')) {
      try { detail = JSON.parse(detail).detail ?? detail; } catch {}
    }
    throw Error(typeof detail === 'string' ? detail : detail?.message ?? JSON.stringify(detail));
  }
  return body;
}
function notice(s){$('#status').style.display='block';$('#status').textContent=s;}
async function run(button,fn,success='操作完成。'){button.disabled=true;try{await fn();notice(success);}catch(e){notice(e.message);}finally{button.disabled=false;}}
function table(headers,rows){return '<table><thead><tr>'+headers.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+(rows.length?rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join(''):'<tr><td colspan="'+headers.length+'">暂无记录</td></tr>')+'</tbody></table>';}
function checks(target,selected){$(target).innerHTML=data.groups.map(g=>`<label><input type="checkbox" value="${esc(g.id)}" ${selected.includes(g.id)?'checked':''}> ${esc(g.name)}</label>`).join('');}
const checked=target=>[...root.querySelectorAll(target+' input:checked')].map(x=>x.value);
async function save(changes){const {pool_balance,...settings}=data.settings;await request('/api/stocks/settings',{method:'PATCH',headers:{'Content-Type':'application/json','Idempotency-Key':key(),'If-Match':String(data.version)},body:JSON.stringify({...settings,...changes})});await load();}
function stockName(symbol){return data.stocks.find(s=>s.symbol===symbol)?.name||symbol;}
function filteredOrders(){const q=$('#order-search').value.trim().toLowerCase(),d=$('#order-date').value,a=$('#order-action').value;return data.orders.filter(o=>(!q||(o.employee+' '+o.symbol+' '+(o.name||'')).toLowerCase().includes(q))&&(!d||o.done.startsWith(d))&&(!a||o.action===a));}
function renderOrders(){const rows=filteredOrders(),pages=Math.max(1,Math.ceil(rows.length/20));orderPage=Math.min(orderPage,pages);$('#orders').innerHTML=table(['时间','员工','股票','操作','金额','手续费','扣款 / 到账'],rows.slice((orderPage-1)*20,orderPage*20).map(o=>[esc(o.done.slice(0,19)),esc(o.employee),esc(o.name||stockName(o.symbol)),esc(o.action),esc(o.action==='买入'?-o.paid:(o.gross??o.paid)),esc(o.fee||0),esc(o.paid)]));$('#orders-page').textContent=`第 ${orderPage}/${pages} 页 · 共 ${rows.length} 笔`;$('#orders-prev').disabled=orderPage===1;$('#orders-next').disabled=orderPage===pages;}
function renderStocks() {
  $('#stock-list').innerHTML = table(['编号', '股名', '行情标的', '实际价', '调整后涨跌', '最大股东', '当前总持仓', '持仓人数', '状态', '操作'],
    draft.map((stock, index) => {
      const isPaused = paused.includes(stock.symbol);
      return [esc(stock.code), esc(stock.name),
        esc([stock.underlying_name, stock.symbol].filter(Boolean).join(' · ')),
        esc(stock.price ?? '待更新'), esc(changeText(stock.change)), esc(stock.current_holder_name?stock.current_holder_name+' · '+Number(stock.largest_holder_shares??0).toFixed(4)+'股':'暂无'),esc(Number(stock.holding_shares??0).toFixed(4)+'股'),esc(stock.holder_count??0), isPaused ? '暂停买入' : '可买卖',
        `<button data-pause="${index}">${isPaused ? '恢复买入' : '暂停买入'}</button>`];
    }));
}

const namingStatuses = {
  completed: '已冠名', awaiting_confirmation: '待本人确认', pending: '待本人确认',
  approved: '已冠名', rejected: '已退回', cancelled: '已取消',
};
function renderNaming() {
  const {profiles, applications, available_count} = namingData;
  $('#naming-count').textContent = `剩余可冠名 ${available_count} 支`;
  $('#naming-applications').innerHTML = table(
    ['编号', '股名', '冠名者', '收藏品', '提交时间', '状态', '介绍'],
    applications.map(app => [
      esc(app.code), esc(app.name), esc(app.owner_name), esc(app.gift),
      esc(app.submitted_at?.slice(0, 19).replace('T', ' ')),
      esc(namingStatuses[app.status] ?? app.status),
      esc(app.description || '—'),
    ]),
  );
  $('#naming-profiles').innerHTML = table(
    ['编号', '股名', '冠名者', '收藏品', '当前最大股东', '今日权益持有人', '操作'],
    profiles.map(profile => {
      const stock = data.stocks.find(entry => entry.code === profile.code);
      const benefit = stock?.benefit_holder_name;
      return [
        esc(profile.code), esc(profile.name), esc(profile.owner_name || '—'), esc(profile.gift || '—'),
        esc(stock?.current_holder_name ?? '—'),
        esc(benefit ? `${benefit}（${stock.benefit_used ? '已使用' : '可用'}）` : '—'),
        profile.name === '未冠名' ? '等待玩家冠名' : `<button data-profile="${esc(profile.code)}">编辑</button>`,
      ];
    }),
  );
  $('#benefit-history').innerHTML = table(['时间', '股票', '使用者', '冠名者'],
    (data.benefit_usage ?? []).map(entry => [
      esc(entry.time?.slice(0, 19).replace('T', ' ')), esc(`${entry.code} ${entry.stock_name}`),
      esc(entry.holder_name), esc(entry.owner_name),
    ]));
}

async function loadNaming() {
  namingData = await request('/api/stocks/naming');
  renderNaming();
  await loadCardRestock();
}

async function loadCardRestock() {
  restockData = await request('/api/stocks/naming/restock', {cache:'no-store'});
  $('#naming-restock-quantity').value = restockData.daily_quantity;
  $('#naming-restock-time').value = restockData.restock_time;
  $('#save-naming-restock').disabled = false;
}

function openProfile(profile) {
  selectedProfile = profile;
  const fixedProfile = Number(profile.code) <= 4;
  $('#profile-heading').textContent = `编辑 ${profile.code} ${profile.name}`;
  $('#profile-name').value = profile.name;
  $('#profile-name').readOnly = fixedProfile;
  $('#profile-owner').innerHTML = '<option value="">待绑定</option>' + data.employees.map(employee =>
    `<option value="${esc(employee.id)}">${esc(employee.name)} · ${esc(employee.number)}</option>`
  ).join('');
  $('#profile-owner').value = profile.owner_user_id || '';
  $('#profile-owner').disabled = !fixedProfile;
  $('#profile-gift').value = profile.gift;
  $('#profile-description').value = profile.description;
  $('#naming-profile-form').hidden = false;
}
function renderEmployeeOptions(){const q=$('#employee-search').value.trim();const prior=$('#employee').value;$('#employee').innerHTML=data.employees.filter(u=>!q||u.name.includes(q)||String(u.number).includes(q)).map(u=>`<option value="${esc(u.id)}">${esc(u.name)} · ${esc(u.number)}</option>`).join('');if([...$('#employee').options].some(o=>o.value===prior))$('#employee').value=prior;renderHoldings();}
function renderHoldings(){
  const uid=$('#employee').value,u=data.employees.find(u=>u.id===uid),positions=data.holdings.filter(p=>p.user===uid);
  if(!u){$('#employee-info').textContent='未找到员工';$('#holding-list').innerHTML='';return;}
  const complete=positions.every(p=>p.value!=null),principal=positions.reduce((a,p)=>a+p.amount,0),value=complete?positions.reduce((a,p)=>a+Number(p.value),0):null,profit=complete?positions.reduce((a,p)=>a+Number(p.profit),0):null;
  $('#employee-info').textContent=`${u.name} · 钱包 ${u.balance} 币 · 今日已买 ${u.daily_bought}/${data.settings.daily_limit} 币 · 本金额度占用 ${principal}/${data.settings.holding_limit} 币 · 现值 ${money(value)} 币 · 盈亏 ${money(profit)} 币`;
  $('#holding-list').innerHTML=table(['股票','剩余成本','现值','盈亏','可卖金额','买入日期','买入价格','持仓编号'],positions.map(p=>[esc((p.name||stockName(p.symbol))+'（'+p.code+'）'),esc(money(p.cost_basis??p.amount)),esc(money(p.value)),esc(money(p.profit)),esc(p.can_sell?money(p.value):'下个交易日可卖'),esc(p.date),esc(p.price),esc('H'+p.id)]));
}
const statuses={pending:'待发送',leased:'发送中',sent:'已发送',failed:'失败',held_performance:'等待群活动结束',unknown:'记录不可用'};
function renderReport(){const r=data.reports.find(r=>r.day===$('#report-day').value);$('#report-preview').textContent=r?.text||'暂无已生成战报；交易日收盘后自动生成。';$('#send-report').disabled=!r;$('#deliveries').innerHTML=table(['接收群','提交时间','状态','尝试次数'],(r?.deliveries||[]).map(d=>[esc(data.groups.find(g=>g.id===d.group)?.name||d.group),esc(d.time.slice(0,19)),esc(statuses[d.status]||d.status),esc(d.attempts)]));}
async function load(){data=await request('/api/stocks/dashboard');draft=data.stocks.map(s=>({...s}));paused=[...(data.settings.paused_symbols||[])];const s=data.summary;$('#market').textContent=`${s.status} · 行情更新 ${s.quote_time?.slice(0,19)||'暂无'}${s.feed_error?' · '+s.feed_error:''}`;$('#metrics').innerHTML=[['今日买卖人数',s.traders],['今日成交笔数',s.trades],['今日成交总额',s.bought+s.sold],['今日手续费',s.fees],['当前持有人数',s.holders],['持有本金',s.principal],['股票现值',money(s.value)],['结算池余额',s.pool]].map(([label,value])=>`<div class="metric">${esc(label)}<strong>${esc(value)}</strong></div>`).join('');for(const id of ['enabled','buy_enabled','report_enabled'])$('#'+id).checked=data.settings[id];for(const id of ['daily_limit','holding_limit','report_time'])$('#'+id).value=data.settings[id];$('#volatility_multiplier').value=data.settings.volatility_multiplier??3;updateVolatilityExample();$('#sell_fee_percent').value=data.settings.sell_fee_percent??3;updateFeeExample();updateFeeDescriptions();checks('#groups',data.settings.group_ids);checks('#report-groups',data.push_group_ids??data.settings.report_group_ids??[]);$('#quote_push_enabled').checked=data.settings.quote_push_enabled??false;$('#quote_push_times').value=(data.settings.quote_push_times??['09:30','10:30','11:20','13:00','14:00','14:50']).join(', ');$('#quote-deliveries').innerHTML=table(['计划时点','接收群','状态'],(data.quote_push_deliveries??[]).slice(-50).reverse().map(d=>[esc(d.slot),esc(data.groups.find(g=>g.id===d.group)?.name??d.group),esc(d.status)]));const today=new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'}),report=data.reports.find(r=>r.day===today);$('#market').textContent+=' · 今日战报 '+(report?(report.deliveries.length?'已提交推送':'已生成'):'待生成');$('#pool').textContent=`当前余额 ${s.pool} 币${s.pool<200?'，余额偏低，请及时补充。':''}`;$('#funding-list').innerHTML=table(['时间','补充金额','操作编号'],data.funding.slice().reverse().map(f=>[esc(f.time.slice(0,19)),esc(f.amount),esc(f.key)]));$('#logs').innerHTML=data.log.map(l=>`<details><summary>${esc(l.time.slice(0,19))} · ${esc(l.action)}</summary><pre>${esc(JSON.stringify(l,null,2))}</pre></details>`).join('')||'暂无操作记录';const selectedDay=$('#report-day').value;$('#report-day').innerHTML=data.reports.map(r=>`<option>${esc(r.day)}</option>`).join('');if(data.reports.some(r=>r.day===selectedDay))$('#report-day').value=selectedDay;$('#send-group').innerHTML=data.groups.filter(g=>(data.push_group_ids??data.settings.report_group_ids??[]).includes(g.id)).map(g=>`<option value="${esc(g.id)}">${esc(g.name)}</option>`).join('');renderOrders();renderStocks();renderEmployeeOptions();renderReport();await loadNaming();}
function download(name,headers,rows){const cell=v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replaceAll('"','""')+'"';const csv='\ufeff'+[headers,...rows].map(r=>r.map(cell).join(',')).join('\r\n');const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download=name;a.click();URL.revokeObjectURL(url);}
root.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{root.querySelectorAll('nav button,.panel').forEach(x=>x.classList.remove('active'));b.classList.add('active');$('#'+b.dataset.tab).classList.add('active');});
$('#refresh').onclick=e=>run(e.target,load);
$('#save-settings').onclick=e=>run(e.target,async()=>{const changes={enabled:$('#enabled').checked,buy_enabled:$('#buy_enabled').checked,daily_limit:Number($('#daily_limit').value),holding_limit:Number($('#holding_limit').value),volatility_multiplier:readVolatilityMultiplier(),sell_fee_percent:readSellFeePercent(),group_ids:checked('#groups')};if(!confirm(`保存后立即生效：每日买入 ${data.settings.daily_limit} → ${changes.daily_limit} 币，持有本金 ${data.settings.holding_limit} → ${changes.holding_limit} 币。\n波动系数 ${data.settings.volatility_multiplier??3} → ${changes.volatility_multiplier}，已有持仓估值和后续卖出按新系数计算。\n卖出手续费率 ${data.settings.sell_fee_percent??3}% → ${changes.sell_fee_percent}%，后续卖出按新费率结算。\n交易所${changes.enabled?'开启':'暂停'}，买入${changes.buy_enabled?'开启':'暂停'}，开放 ${changes.group_ids.length} 个群。`))return;await save(changes);});
$('#volatility_multiplier').oninput=updateVolatilityExample;
$('#sell_fee_percent').oninput=updateFeeExample;
$('#save-reports').onclick=e=>run(e.target,()=>save({report_enabled:$('#report_enabled').checked,report_time:$('#report_time').value,report_group_ids:checked('#report-groups'),quote_push_enabled:$('#quote_push_enabled').checked,quote_push_times:$('#quote_push_times').value.split(/[,，\s]+/).filter(Boolean)}));
$('#stock-list').onclick = event => {
  const button = event.target.closest('button[data-pause]');
  if (!button) return;
  const symbol = draft[Number(button.dataset.pause)].symbol;
  paused = paused.includes(symbol) ? paused.filter(value => value !== symbol) : [...paused, symbol];
  renderStocks();
};
$('#save-stocks').onclick = event => run(event.target, () => save({paused_symbols: paused}), '买入状态已保存。');

$('#naming-profiles').onclick = event => {
  const button = event.target.closest('button[data-profile]');
  if (button) openProfile(namingData.profiles.find(profile => profile.code === button.dataset.profile));
};
$('#profile-close').onclick = () => { $('#naming-profile-form').hidden = true; };
$('#naming-restock-form').onsubmit = event => {
  event.preventDefault();
  return run(event.submitter, async () => {
    const value = $('#naming-restock-quantity').value.trim();
    const quantity = Number(value), time = $('#naming-restock-time').value;
    if (!value || !Number.isInteger(quantity) || quantity < 0 || quantity > 999999) throw Error('补货数量须为 0～999999 的整数。');
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) throw Error('请填写有效的北京时间。');
    await request('/api/stocks/naming/restock', {
      method:'PATCH', headers:{'Content-Type':'application/json','Idempotency-Key':key(),'If-Match':String(restockData.version)},
      body:JSON.stringify({daily_quantity:quantity,restock_time:time}),
    });
    await load();
  }, '冠名卡补货设置已保存。');
};
$('#naming-profile-form').onsubmit = event => {
  event.preventDefault();
  return run(event.submitter, async () => {
    await request('/api/stocks/naming/profiles/' + encodeURIComponent(selectedProfile.code), {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json', 'Idempotency-Key': key(), 'If-Match': String(data.version),
      },
      body: JSON.stringify({
        name: $('#profile-name').value.trim(),
        ...($('#profile-owner').disabled || $('#profile-owner').value === (selectedProfile.owner_user_id || '')
          ? {} : {owner_user_id: $('#profile-owner').value || null}),
        gift: $('#profile-gift').value.trim(),
        description: $('#profile-description').value.trim(),
      }),
    });
    $('#naming-profile-form').hidden = true;
    await load();
  }, '冠名资料已保存。');
};
$('#preview-stocks').onclick=()=>{
const heading=[data.benchmark_line||'大盘 · 沪深300：行情待补齐'];
const pageSize=data.quote_page_size||10;
const stockLines = stocks => stocks.map(stock => {
  const label = stock.name + '（' + stock.code + '）';
  if (stock.price == null || stock.change == null) return label + '行情待补齐';
  const change = Number(stock.change);
  const rate = (change >= 0 ? '+' : '') + change.toFixed(2) + '%';
  const arrow = change > 0 ? '↑' : change < 0 ? '↓' : '➖';
  const mark = change > 0 ? '🔴' : change < 0 ? '🟢' : '⚪';
  return mark + label + ' · ¥' + stock.price + ' · ' + rate + ' ' + arrow;
});
const total=draft.length,pages=[];
for(let start=0;start<total;start+=pageSize)pages.push(draft.slice(start,start+pageSize));
$('#stock-preview').hidden=false;
$('#stock-preview').textContent=pages.map((stocks,index)=>{const page=index+1,navigation=page<pages.length?`下一页：/股市 ${page+1}`:'首页：/股市 1',title=`📈 第${page}/${pages.length}页 · 查询${data.query_time} · 摸鱼交易所`;return [title,...heading,...stockLines(stocks),`第${page}/${pages.length}页 · 本页${stocks.length}支 · 共${total}支 · ${navigation}`].join('\n');}).join('\n\n');
};
for(const id of ['order-search','order-date','order-action'])$('#'+id).oninput=()=>{orderPage=1;renderOrders();};$('#orders-prev').onclick=()=>{orderPage--;renderOrders();};$('#orders-next').onclick=()=>{orderPage++;renderOrders();};$('#employee-search').oninput=renderEmployeeOptions;$('#employee').onchange=renderHoldings;$('#report-day').onchange=renderReport;
$('#export-orders').onclick=()=>download('股票成交记录.csv',['时间','员工','股票','操作','金额','手续费','扣款或到账'],filteredOrders().map(o=>[o.done,o.employee,o.symbol,o.action,o.gross??-o.paid,o.fee||0,o.paid]));
$('#export-holdings').onclick=()=>download('员工持仓.csv',['员工','股票','本金','现值','盈亏','买入日期'],data.holdings.filter(p=>p.user===$('#employee').value).map(p=>[p.employee,p.symbol,p.amount,p.value,p.profit,p.date]));
$('#send-report').onclick=e=>run(e.target,async()=>{const day=$('#report-day').value,group=$('#send-group').value;if(!group)throw Error('请选择接收群');if(!confirm(`将 ${day} 战报发送至所选群。若已发送会再次补发，是否继续？`))return;const k=key();await request('/api/stocks/reports/send',{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':k},body:JSON.stringify({day,group,key:k,confirm_resend:true})});await load();});
$('#fund').onclick=e=>run(e.target,async()=>{const amount=Number($('#fund-amount').value);if(!Number.isInteger(amount)||amount<1||amount>100000)throw Error('请输入1至100000的整数');if(!confirm(`为结算池补充 ${amount} 币？`))return;await request('/api/stocks/fund',{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':fundingKey},body:JSON.stringify({amount,key:fundingKey})});fundingKey=key();await load();});
await load().catch(e=>notice(e.message));
}
if (document.querySelector("#market")) mountStocks(document);
