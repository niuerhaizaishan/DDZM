export async function mountStocks(root) {
const $=s=>root.querySelector(s), esc=s=>String(s??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=v=>v==null?'待更新':Number(v).toFixed(2), key=()=>globalThis.crypto?.randomUUID?.()||(Date.now().toString(36)+"-"+Math.random().toString(36).slice(2));
const changeText=v=>v==null?'—':Number(v).toFixed(2)+'%';
let data, draft=[], paused=[], orderPage=1, fundingKey=key();
function readVolatilityMultiplier(){
  const input=$('#volatility_multiplier'), value=input.value.trim(), multiplier=Number(value);
  if(!value||!Number.isFinite(multiplier)||multiplier<0||multiplier>10)throw Error('波动系数须为 0～10 的数字，支持小数。');
  return multiplier;
}
function updateVolatilityExample(){
  try { const n=readVolatilityMultiplier();$('#volatility-example').textContent=`示例：实际上涨 / 下跌 5%，按上涨 / 下跌 ${Number((5*n).toFixed(4))}% 计算。`; }
  catch { $('#volatility-example').textContent='请输入 0～10 的波动系数，默认 1。'; }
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

async function request(url,options={}){const token=sessionStorage.getItem('dzmm-admin-token'),session=sessionStorage.getItem('dzmm-admin-session');if(!token&&!session)throw Error('请先返回管理台登录。');const r=await fetch(url,{...options,headers:{...(token?{'X-Admin-Token':token}:{'X-Admin-Session':session}),...options.headers}});const b=await r.json();if(!r.ok)throw Error(typeof b.detail==='string'?b.detail:JSON.stringify(b));return b;}
function notice(s){$('#status').style.display='block';$('#status').textContent=s;}
async function run(button,fn){button.disabled=true;try{await fn();notice('操作完成。');}catch(e){notice(e.message);}finally{button.disabled=false;}}
function table(headers,rows){return '<table><thead><tr>'+headers.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+(rows.length?rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join(''):'<tr><td colspan="'+headers.length+'">暂无记录</td></tr>')+'</tbody></table>';}
function checks(target,selected){$(target).innerHTML=data.groups.map(g=>`<label><input type="checkbox" value="${esc(g.id)}" ${selected.includes(g.id)?'checked':''}> ${esc(g.name)}</label>`).join('');}
const checked=target=>[...root.querySelectorAll(target+' input:checked')].map(x=>x.value);
async function save(changes){const {pool_balance,...settings}=data.settings;await request('/api/stocks/settings',{method:'PATCH',headers:{'Content-Type':'application/json','Idempotency-Key':key(),'If-Match':String(data.version)},body:JSON.stringify({...settings,...changes})});await load();}
function stockName(symbol){return data.stocks.find(s=>s.symbol===symbol)?.name||symbol;}
function filteredOrders(){const q=$('#order-search').value.trim().toLowerCase(),d=$('#order-date').value,a=$('#order-action').value;return data.orders.filter(o=>(!q||(o.employee+' '+o.symbol+' '+(o.name||'')).toLowerCase().includes(q))&&(!d||o.done.startsWith(d))&&(!a||o.action===a));}
function renderOrders(){const rows=filteredOrders(),pages=Math.max(1,Math.ceil(rows.length/20));orderPage=Math.min(orderPage,pages);$('#orders').innerHTML=table(['时间','员工','股票','操作','金额','手续费','扣款 / 到账'],rows.slice((orderPage-1)*20,orderPage*20).map(o=>[esc(o.done.slice(0,19)),esc(o.employee),esc(o.name||stockName(o.symbol)),esc(o.action),esc(o.action==='买入'?-o.paid:(o.gross??o.paid)),esc(o.fee||0),esc(o.paid)]));$('#orders-page').textContent=`第 ${orderPage}/${pages} 页 · 共 ${rows.length} 笔`;$('#orders-prev').disabled=orderPage===1;$('#orders-next').disabled=orderPage===pages;}
function renderStocks(){ $('#stock-list').innerHTML=table(['编号','股票','板块','真实代码','实际价','调整后涨跌','状态','操作'],draft.map((s,i)=>[esc(s.code||'保存后分配'),esc(s.name||s.symbol),esc(s.sector||'未分类'),esc(s.symbol),esc(s.price??'待更新'),esc(changeText(s.change)),paused.includes(s.symbol)?'暂停买入':'可买卖',`<button data-move="${i}" data-step="-1" ${i===0?'disabled':''}>上移</button> <button data-move="${i}" data-step="1" ${i===draft.length-1?'disabled':''}>下移</button> <button data-pause="${i}">${paused.includes(s.symbol)?'恢复买入':'暂停买入'}</button> <button data-remove="${i}" class="danger">移出</button>`]));}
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
async function load(){data=await request('/api/stocks/dashboard');draft=data.stocks.map(s=>({...s}));paused=[...(data.settings.paused_symbols||[])];const s=data.summary;$('#market').textContent=`${s.status} · 行情更新 ${s.quote_time?.slice(0,19)||'暂无'}${s.feed_error?' · '+s.feed_error:''}`;$('#metrics').innerHTML=[['今日买卖人数',s.traders],['今日成交笔数',s.trades],['今日成交总额',s.bought+s.sold],['今日手续费',s.fees],['当前持有人数',s.holders],['持有本金',s.principal],['股票现值',money(s.value)],['结算池余额',s.pool]].map(([label,value])=>`<div class="metric">${esc(label)}<strong>${esc(value)}</strong></div>`).join('');for(const id of ['enabled','buy_enabled','report_enabled'])$('#'+id).checked=data.settings[id];for(const id of ['daily_limit','holding_limit','report_time'])$('#'+id).value=data.settings[id];$('#volatility_multiplier').value=data.settings.volatility_multiplier??1;updateVolatilityExample();$('#sell_fee_percent').value=data.settings.sell_fee_percent??3;updateFeeExample();updateFeeDescriptions();checks('#groups',data.settings.group_ids);checks('#report-groups',data.settings.report_group_ids??data.settings.group_ids);const today=new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'}),report=data.reports.find(r=>r.day===today);$('#market').textContent+=' · 今日战报 '+(report?(report.deliveries.length?'已提交推送':'已生成'):'待生成');$('#pool').textContent=`当前余额 ${s.pool} 币${s.pool<200?'，余额偏低，请及时补充。':''}`;$('#funding-list').innerHTML=table(['时间','补充金额','操作编号'],data.funding.slice().reverse().map(f=>[esc(f.time.slice(0,19)),esc(f.amount),esc(f.key)]));$('#logs').innerHTML=data.log.map(l=>`<details><summary>${esc(l.time.slice(0,19))} · ${esc(l.action)}</summary><pre>${esc(JSON.stringify(l,null,2))}</pre></details>`).join('')||'暂无操作记录';const selectedDay=$('#report-day').value;$('#report-day').innerHTML=data.reports.map(r=>`<option>${esc(r.day)}</option>`).join('');if(data.reports.some(r=>r.day===selectedDay))$('#report-day').value=selectedDay;$('#send-group').innerHTML=data.groups.filter(g=>data.settings.group_ids.includes(g.id)).map(g=>`<option value="${esc(g.id)}">${esc(g.name)}</option>`).join('');renderOrders();renderStocks();renderEmployeeOptions();renderReport();}
function download(name,headers,rows){const cell=v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replaceAll('"','""')+'"';const csv='\ufeff'+[headers,...rows].map(r=>r.map(cell).join(',')).join('\r\n');const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download=name;a.click();URL.revokeObjectURL(url);}
root.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{root.querySelectorAll('nav button,.panel').forEach(x=>x.classList.remove('active'));b.classList.add('active');$('#'+b.dataset.tab).classList.add('active');});
$('#refresh').onclick=e=>run(e.target,load);
$('#save-settings').onclick=e=>run(e.target,async()=>{const changes={enabled:$('#enabled').checked,buy_enabled:$('#buy_enabled').checked,daily_limit:Number($('#daily_limit').value),holding_limit:Number($('#holding_limit').value),volatility_multiplier:readVolatilityMultiplier(),sell_fee_percent:readSellFeePercent(),group_ids:checked('#groups')};if(!confirm(`保存后立即生效：每日买入 ${data.settings.daily_limit} → ${changes.daily_limit} 币，持有本金 ${data.settings.holding_limit} → ${changes.holding_limit} 币。\n波动系数 ${data.settings.volatility_multiplier??1} → ${changes.volatility_multiplier}，已有持仓估值和后续卖出按新系数计算。\n卖出手续费率 ${data.settings.sell_fee_percent??3}% → ${changes.sell_fee_percent}%，后续卖出按新费率结算。\n交易所${changes.enabled?'开启':'暂停'}，买入${changes.buy_enabled?'开启':'暂停'}，开放 ${changes.group_ids.length} 个群。`))return;const recipients=data.settings.report_group_ids;if(recipients)changes.report_group_ids=recipients.filter(g=>changes.group_ids.includes(g));await save(changes);});
$('#volatility_multiplier').oninput=updateVolatilityExample;
$('#sell_fee_percent').oninput=updateFeeExample;
$('#save-reports').onclick=e=>run(e.target,()=>save({report_enabled:$('#report_enabled').checked,report_time:$('#report_time').value,report_group_ids:checked('#report-groups')}));
$('#stock-list').onclick=e=>{const b=e.target.closest('button');if(!b)return;if(b.dataset.move!=null){const i=Number(b.dataset.move),j=i+Number(b.dataset.step);[draft[i],draft[j]]=[draft[j],draft[i]];}if(b.dataset.pause!=null){const symbol=draft[Number(b.dataset.pause)].symbol;paused=paused.includes(symbol)?paused.filter(s=>s!==symbol):[...paused,symbol];}if(b.dataset.remove!=null){const i=Number(b.dataset.remove);if(!confirm('移出股票池？已有持仓仍可查询和卖出。保存后生效。'))return;paused=paused.filter(s=>s!==draft[i].symbol);draft.splice(i,1);}renderStocks();};
$('#add-stock').onclick=e=>run(e.target,async()=>{const code=$('#stock-code').value.trim();if(!/^(60|00|30)\d{4}$/.test(code))throw Error('请输入沪深 A 股6位代码');const symbol=(code.startsWith('6')?'sh':'sz')+code;if(draft.some(s=>s.symbol===symbol))throw Error('股票已在列表中');const q=await request('/api/stocks/lookup?symbol='+symbol);draft.push({...q,symbol,raw_change:q.change,change:q.change==null?null:String(Number(q.change)*(data.settings.volatility_multiplier??1)),code:data.stocks.find(s=>s.symbol===symbol)?.code});renderStocks();notice('已添加到草稿，点击保存股票池后生效。');});
$('#save-stocks').onclick=e=>run(e.target,()=>save({symbols:draft.map(s=>s.symbol),paused_symbols:paused}));
$('#preview-stocks').onclick=()=>{
const names=s=>{const n=(s.name||s.symbol).replace(/\s/g,'');return n.length<2?n:n[0]+'*'+n.at(-1)};
const heading=['行情更新：'+(data.summary.quote_time?.slice(0,19)||'行情时间待补齐'),data.benchmark_line||'大盘 · 沪深300：行情待补齐'];
const pageSize=data.quote_page_size||10;
const stockLines=stocks=>{const lines=[];
let previousSector=null;
for(const s of stocks){const sector=s.sector||'未分类';if(sector!==previousSector){lines.push(`--板块：${sector}--`);previousSector=sector;}const change=Number(s.change),rate=`${change>=0?'+':''}${change.toFixed(2)}%`,arrow=change>0?'↑':change<0?'↓':'➖';lines.push(s.price==null?`（${s.code||'待分配'}）行情待补齐`:`${change>0?'🔴':change<0?'🟢':'⚪'}${names(s)}（${s.code||'待分配'}） · ¥${s.price} · ${rate} ${arrow}`);}
return lines;};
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
