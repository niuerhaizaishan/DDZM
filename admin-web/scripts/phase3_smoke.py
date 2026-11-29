"""Built Phase 3 SPA, real Chromium, strict mocked app.py/admin.js contracts.

Screenshots are only written to output/phase3-browser for Antigravity.
Run with project-compatible FastAPI/Starlette; never changes backend or legacy assets.
"""
import ast
from copy import deepcopy
from io import BytesIO
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
from urllib.parse import parse_qs, unquote, urlparse
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
import uvicorn
from openpyxl import Workbook
from playwright.sync_api import expect, sync_playwright
from dzmm_bot.admin.app import create_app


def main():
    output = ROOT / 'output/phase3-browser'
    output.mkdir(parents=True, exist_ok=True)
    app = create_app('smoke-only', object(), repository=object(), profile_upload_dir=output / 'uploads')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error'))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(.05)
    assert server.started
    stamp = '2026-11-29T15:00:00+08:00'
    group = dict(id='group-1', name='研发群', listening_enabled=True, random_events_enabled=True, announcements_enabled=True, chatroom_id='chat-1')
    ranks = [dict(id='rank-1',name='员工',level_label='LV1',sort_order=1),dict(id='rank-2',name='主管',level_label='LV2',sort_order=2)]
    config = {
        'settings':dict(currency_name='摸鱼币',onboarding_bonus=20,checkin_reward=5,weekly_attendance_reward=10,season_title_minimum_rank_order=8,season_title_daily_reward=5,company_story_novel_url=''),
        'profile-settings':dict(edit_cost=10,shared_labor=100),
        'activity-settings':dict(rules=[dict(level=i,character_threshold=i*100,reward=i) for i in range(1,11)],report_times=['12:00','22:00']),
        'dark-market/settings':dict(enabled=True,announcement_group_id='group-1',duration_hours=12,fee_percent=5,disclosure_duration_value=1,disclosure_duration_unit='day',push_enabled=True,push_times=['12:00'],rank_limits=[dict(rank_id=r['id'],daily_limit=i+1,level_label=r['level_label']) for i,r in enumerate(ranks)]),
        'company-lottery/settings':dict(enabled=True,red_pool=20,red_count=4,blue_pool=10,ticket_price=5,head_prize=1000,second_prize=500,third_prize=100,fourth_prize=20,fifth_prize=5,pool_ceiling=10000,pool_seed=1000,per_person_cap=2000,max_tickets_per_day=10,max_tickets_per_round=100,draw_hour=22,draw_minute=0,close_offset_minutes=30,notify_offset_minutes=10,draft_timeout_minutes=10,welfare_enabled=True,welfare_per_person=1,welfare_min_tenure_hours=24),
        'department-allowances/settings':dict(checkin_amount=1,event_amount=1,game_host_amount=1,game_play_amount=1,game_play_step=3,submission_amount=1,chat_drop_percent=5,chat_drop_amount=1,chat_drop_cooldown_seconds=30,referral_amount=1,daily_cap=5),
        'discipline-fine/settings':dict(enabled=True,amount=2,kickback_percent=10,rank_quotas={'rank-1':0,'rank-2':2},cooldown_minutes=30,target_daily_limit=5),
        'performances/settings':dict(maximum_duration_minutes=360),
        'random-events/settings':dict(schedule_times=['12:00','18:00'],signup_notice_template='报名 {可选身份}',signup_timeout_minutes=10,reminder_interval_minutes=2,signup_allowed_commands=['/加入','/退出'],in_progress_allowed_commands=['/退出'],blocked_message='活动进行中',submission_enabled=True,submission_draft_timeout_minutes=30,submission_max_participants=8,submission_default_target_rounds=3,submission_default_event_reward=5,global_completion_reward=5,submission_approval_reward=10,tipping_duration_seconds=60,vote_enabled=True,vote_close_offset_minutes=5,vote_broadcast_interval_minutes=2,vote_random_candidates=3,vote_ad_slot_limit=1,vote_fallback_minutes=10,vote_allow_change=True,signup_notice_group_ids=['group-1'],signup_invite_urls={'group-1':'https://example.com/invite'}),
    }
    # Enforce required setting body fields against app.py AST, not a duplicate frontend schema.
    required = {}
    tree = ast.parse((ROOT/'src/dzmm_bot/admin/app.py').read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            continue
        for d in node.decorator_list:
            if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='patch' and d.args and isinstance(d.args[0],ast.Constant):
                path=d.args[0].value
                for assignment in node.body:
                    if isinstance(assignment,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='required' for t in assignment.targets):
                        required[path]=set(ast.literal_eval(assignment.value))
    clubs=[dict(game=g,coin_stakes=[10,50,100],rake_percent=5) for g in ['mahjong','chess','doudizhu','drawguess','texas','zhajinhua','blackjack','niuniu']]
    effects=dict(types=[dict(code='none',label='无效果',fields=[],defaults={}),dict(code='gift',label='礼物赠送',fields=['reward'],defaults={'reward':5}),dict(code='adult_scene',label='成人场景',fields=['template','recipient_count'],defaults={'template':'office','recipient_count':1})],templates=[dict(code='office',label='办公室',effect_type='adult_scene')],parameter_labels={'reward':'奖励','template':'场景模板','recipient_count':'参与人数'})
    def product(i):
        return dict(id=f'item-{i}',public_number=i,configuration_version=1,system_key=None,name=f'商品{i:03}',description=f'商品说明{i}',price=10,stock=20,enabled=True,unlimited_stock=False,category='礼物赠送' if i%2 else '功能道具',daily_purchase_limit=3,minimum_rank_order=None,effect_type='gift',effect_config={'reward':5},deleted_at=None,holders=2,quantity=3,has_active_use=False)
    products=[product(i) for i in range(1,26)]
    activity=dict(purchases=[dict(user_name='购买者',item_number=1,item_name='商品001',group_name='研发群',price=10,created_at=stamp)],uses=[dict(user_name='使用者',item_number=1,item_name='商品001',state='completed',group_name='研发群',created_at=stamp,result={'reward':5})],consents=[dict(session_number=1,participant_name='授权者',decision='同意',decided_at=stamp)],scene_jobs=[dict(id='job-1',session_number=1,item_name='场景卡',owner_name='玩家甲',group_name='研发群',status='failed',attempt_count=2,failure_summary='超时')],common_states=[dict(id='state-1',session_number=1,owner_name='玩家甲',target_name='玩家乙',group_name='研发群',state='active',content='常识内容',ends_at=stamp)])
    market=[dict(id=f'listing-{i}',public_number=i,name=f'交易{i}',state=s,seller_display_name='卖家',seller_employee_number=1,seller_platform_id='seller-1',current_bidder_display_name='买家',starting_price=10,created_at=stamp,ends_at=stamp,final_amount=20,fee_amount=1,receipt_deadline=stamp,purpose='用途',details='完整商品信息',gender='匿名',buyer_display_name='买家',buyer_employee_number=2,buyer_platform_id='buyer-1',receipt_started_at=stamp,receipt_resolved_at=None,complaint_requested_at=stamp,complaint_reviewed_at=None,complaint_reviewed_by=None,complaint_decision=None,complaint_refund_amount=None,complaint_penalty_amount=None,disclosure_state='pending',seller_choice=None,buyer_choice=None,bids=[dict(bidder_display_name='买家',bidder_platform_id='buyer-1',amount=20,state='active',created_at=stamp)],balance_transactions=[dict(source_label='竞价冻结',amount=-20,display_name='买家',employee_number=2,occurred_at=stamp)]) for i,s in enumerate(['active','complaint_pending','sold','unsold','force_delisted','awaiting_receipt','complained'],1)]
    lottery=dict(pool_balance=1000,adjustment_balance=100,rounds=[dict(round_number=2,state='open',tickets_sold=2,gross_amount=10,draw_at=stamp,close_at=stamp,pool_opening=1000,pool_overflow=0,pool_closing=1000,winner_count=0,payable=0,paid_total=0,answer='PRIVATE_UNDRAWN_ANSWER',salt='PRIVATE_UNDRAWN_SALT'),dict(round_number=1,state='drawn',tickets_sold=10,gross_amount=50,draw_at=stamp,close_at=stamp,pool_opening=1000,pool_overflow=0,pool_closing=980,winner_count=1,payable=20,paid_total=20,answer='01 02 03 04 + 05',salt='published-salt')],ledger=[dict(account='pool',kind='manual',amount=100,balance_after=1000,round_number=2,created_at=stamp,note='管理员注资')],prizes=[dict(round_number=1,display_name='中奖者',tier='fourth',ticket='01 02 03 04 + 05',merited_amount=20,prize_amount=20,settled_at=stamp)],employees=[dict(display_name='员工甲',tickets=10,cost=50,prize=20,net=-30)])
    fines=[dict(id=f'fine-{i}',created_at=stamp,group_name='研发群',issuer_display_name='执法者',target_display_name='被罚者',amount=2,kickback=1,reason='违规',via_reply=True,revoked_at=None) for i in range(1,24)]
    scenes=[dict(id=f'scene-{i}',name=f'场景{i:03}',signup_text='欢迎报名',reward=5,target_rounds=3,enabled=True,seats=[dict(role='主持人',capacity=1),dict(role='员工',capacity=2)],events=[dict(name='咖啡事故',opening_text='{主持人} 组织抢救')]) for i in range(1,104)]
    schedules=[dict(id=f'schedule-{i}',group_chat_id='group-1',scene_name='场景001',event_name=f'事件{i}',scheduled_at=stamp,status='pending' if i<3 else 'in_progress') for i in range(1,4)]
    history=[dict(id=f'history-{i}',group_chat_id='group-1',scene_name=f'历史场景{i}',event_name='历史事件',scheduled_at=stamp,status='ended',has_details=True) for i in range(1,24)]
    submissions=[dict(id=f'sub-{i}',number=i,status='pending',display_name='投稿者',employee_number=3,content=dict(scene_name=f'玩家场景{i}',signup_text='欢迎',participant_count=3,roles=[dict(role='演员',capacity=3)],events=[dict(name='玩家事件',opening_text='{演员}开场')]),target_rounds=3,event_reward=5,approval_reward=10,rejection_reason=None) for i in range(1,24)]
    def performance(i,state,notice=False):
        return dict(id=f'performance-{i}',title=f'公演{i}',state=state,owner_display_name='演出发起人',participant_names=['演员甲','演员乙'],introduction='公演介绍',scheduled_at=stamp,started_at=stamp if state in ['performing','completed'] else None,pre_notice_sent_at=stamp if notice else None,reviewed_at=stamp,reviewed_by='管理员',rejection_reason=None,cancellation_reason=None,cover_url=None,tips=[dict(sender_display_name='观众',recipient_display_name='演员',amount=5,created_at=stamp)],audit_events=[dict(event_type='created',actor='发起人',created_at=stamp)],extension=dict(id=f'extension-{i}',state='pending',original_scheduled_at=stamp,proposed_scheduled_at=stamp) if i in [3,4] else None)
    performances=[performance(1,'pending_review'),performance(2,'pending_review'),performance(3,'approved',True),performance(4,'performing',False),performance(5,'completed')]
    def new_poll():
        return dict(status='open',scheduled_at=stamp,closes_at=stamp,winner_position=None,total_votes=3,fallback_reason=None,candidates=[dict(position=i,scene_name=f'候选{i}',author_name='官方',seat_summary='3 人',votes=4-i,voters=['投票人甲'],vacant=False,source='random') for i in [1,2]])
    state=dict(version=5,profile_version=2,role='super_admin',conflict=False,fail_read=None,poll=new_poll(),import_error=False)
    checks,metrics,mutations,errors,console_errors,unknown=[],[],[],[],[],[]
    layout_checks=[]
    batches={}
    def paged(items,q,**extra):
        page,size=int(q.get('page',['1'])[0]),int(q.get('page_size',['20'])[0])
        return dict(items=deepcopy(items[(page-1)*size:page*size]),total=len(items),page=page,page_size=size,**extra)
    def mock(route):
        req=route.request; url=urlparse(req.url); path=unquote(url.path); method=req.method;q=parse_qs(url.query)
        try:
            assert req.headers.get('x-admin-token')=='fixture-token' and 'x-admin-session' not in req.headers
            if path=='/api/auth/me':
                route.fulfill(json=dict(account_id=None,username='测试管理员',role=state['role']));return
            key=path.removeprefix('/api/game/')
            if method=='GET' and state['fail_read']==key:
                route.fulfill(status=503,json=dict(detail='模拟读取失败'));return
            if method!='GET':
                content_type=req.headers.get('content-type','');body=req.post_data_json if content_type.startswith('application/json') else None
                is_config=method=='PATCH' and key in config and key!='profile-settings'
                versioned=is_config or key=='club/economy-settings' or key.startswith('random-events/scenes') or key.startswith('random-events/today') or key.startswith('random-events/vote/') or key.endswith('/force-delist')
                if versioned:
                    assert req.headers.get('if-match')==str(state['version']),(key,req.headers.get('if-match'),state['version'])
                    assert req.headers.get('idempotency-key'),key
                    if state['conflict']:
                        state['conflict']=False;route.fulfill(status=409,json=dict(detail='模拟并发修改，请刷新'));return
                elif not key.startswith('shop/changes') and key!='shop/excel/preview' and not key.endswith('/revoke'):
                    assert req.headers.get('idempotency-key'),key
                    assert 'if-match' not in req.headers,key
                mutations.append(dict(path=path,method=method,body=body,content_type=content_type,if_match=req.headers.get('if-match'),role=state['role']))
                if key in config:
                    assert method=='PATCH'
                    if key=='profile-settings':
                        assert set(body)=={'edit_cost','shared_labor','version'} and body['version']==state['profile_version'];state['profile_version']+=1
                        config[key].update({k:v for k,v in body.items() if k!='version'})
                        route.fulfill(json=dict(**config[key],version=state['profile_version']));return
                    assert required.get(path,set())<=set(body)<=set(config[key]),(key,body)
                    config[key].update(body);state['version']+=1
                    route.fulfill(json=dict(**config[key],version=state['version']));return
                if key=='club/economy-settings':
                    assert set(body)=={'game','coin_stakes','rake_percent'}
                    next(c for c in clubs if c['game']==body['game']).update(body);state['version']+=1
                    route.fulfill(json=dict(items=clubs,version=state['version']));return
                if key in ['shop/changes/preview','shop/excel/preview']:
                    if key=='shop/excel/preview':
                        assert content_type.startswith('multipart/form-data; boundary=')
                        assert b'PK' in req.post_data_buffer and b'name="file"' in req.post_data_buffer and b'name="synchronize_stock"' in req.post_data_buffer
                        assert b'\r\ntrue\r\n' in req.post_data_buffer
                        rows=[dict(row=2,operation='update',public_number=1,id='item-1',configuration_version=products[0]['configuration_version'],system_key=None,base_stock=products[0]['stock'],values={'name':'Excel 导入名称'})]
                    else:
                        assert set(body)=={'rows','synchronize_stock'};rows=body['rows']
                        for row in rows:
                            assert set(row)<= {'row','operation','public_number','id','configuration_version','system_key','base_stock','values'}
                            if row['operation']=='create':assert set(row['values'])=={'name','description','price','stock','enabled','unlimited_stock','category','daily_purchase_limit','minimum_rank_order','effect_type','effect_config'}
                            if state['role']=='admin':
                                assert row['operation'] not in ['delete','restore']
                                if row['operation']=='update':
                                    old=next(p for p in products if p['public_number']==row['public_number']);assert row['values']['effect_type']==old['effect_type'] and row['values']['effect_config']==old['effect_config']
                    batch=str(uuid4());batches[batch]=rows
                    changes=[]
                    for row in rows:
                        before=next((p for p in products if p['public_number']==row['public_number']),{})
                        after={**before,**row['values']};changes.append(dict(row=row['row'],operation=row['operation'],public_number=row['public_number'],after=after,diff={k:dict(before=before.get(k),after=v) for k,v in row['values'].items() if v!=before.get(k)},impact=dict(holders=2,quantity=3,has_active_use=False)))
                    issues=[dict(sheet='商品列表',row=2,column='price',value=-1,message='价格无效',suggestion='请填 0–999')] if state['import_error'] else []
                    route.fulfill(json=dict(batch_id=None if issues else batch,summary=dict(create=sum(r['operation']=='create' for r in rows),update=sum(r['operation']=='update' for r in rows),delete=sum(r['operation']=='delete' for r in rows),restore=sum(r['operation']=='restore' for r in rows),unchanged=0,errors=len(issues),error_rows=len(issues)),errors=issues,warnings=[] if issues else [dict(code='impact',row=2,message='变更将影响未使用物品')],changes=changes));return
                if key.startswith('shop/changes/') and key.endswith('/confirm'):
                    assert set(body)=={'acknowledgements'} and body['acknowledgements']==['impact']
                    for row in batches.pop(key.split('/')[2]):
                        if row['operation']=='create':
                            p=product(len(products)+1);p.update(row['values']);products.append(p)
                        else:
                            p=next(p for p in products if p['public_number']==row['public_number']);p.update(row['values']);p['configuration_version']+=1
                            if row['operation'] in ['delete','restore']:p['deleted_at']=stamp if row['operation']=='delete' else None
                    route.fulfill(json=dict(count=1));return
                if key.startswith('shop/scene-jobs/'):
                    activity['scene_jobs'][0]['status']='queued';route.fulfill(json=dict(accepted=True));return
                if key.startswith('shop/common-states/'):
                    activity['common_states'][0]['state']='ended';route.fulfill(json=dict(accepted=True));return
                if key.startswith('dark-market/listings/'):
                    item=next(x for x in market if x['id']==key.split('/')[2]);item['state']='force_delisted' if key.endswith('force-delist') else 'complained' if key.endswith('approve') else 'sold'
                    if versioned:state['version']+=1
                    route.fulfill(json=dict(**item,version=state['version']));return
                if key=='company-lottery/pool':
                    assert set(body)=={'account','amount'};lottery['pool_balance' if body['account']=='pool' else 'adjustment_balance']+=body['amount'];route.fulfill(json=lottery);return
                if key=='company-lottery/draw':
                    lottery['rounds'][0].update(state='drawn',answer='11 12 13 14 + 02',salt='new-published-salt');route.fulfill(json=lottery['rounds'][0]);return
                if key.endswith('/revoke'):
                    next(x for x in fines if x['id']==key.split('/')[2])['revoked_at']=stamp;route.fulfill(json=dict(accepted=True));return
                if key.startswith('random-events/scenes'):
                    if method=='POST':
                        assert set(body)=={'name','signup_text','reward','target_rounds','seats','events'};scenes.append(dict(**body,id=str(uuid4()),enabled=True))
                    elif method=='PUT':
                        assert set(body)=={'name','signup_text','reward','target_rounds','seats','events','enabled'};next(x for x in scenes if x['id']==key.split('/')[-1]).update(body)
                    else:scenes[:]=[s for s in scenes if s['id']!=key.split('/')[-1]]
                    state['version']+=1;route.fulfill(json=dict(version=state['version']));return
                if key.startswith('random-events/today'):
                    if method=='POST' and key=='random-events/today':
                        assert set(body)=={'group_chat_id','scene_id','event_name','scheduled_at'};assert body['scheduled_at'].endswith('+08:00');schedules.append(dict(id=str(uuid4()),status='pending',scene_name='新增场景',**body))
                    elif method=='PATCH':assert set(body)=={'scheduled_at'};next(x for x in schedules if x['id']==key.split('/')[2]).update(body)
                    elif method=='DELETE':schedules[:]=[s for s in schedules if s['id']!=key.split('/')[2]]
                    else:next(x for x in schedules if x['id']==key.split('/')[2])['status']='signup'
                    state['version']+=1;route.fulfill(json=dict(version=state['version']));return
                if key.startswith('random-events/vote/'):
                    state['poll']['status']='cancelled' if key.endswith('cancel') else 'closed'
                    if body:assert set(body)=={'winner_position'};state['poll']['winner_position']=body['winner_position'] or 1
                    state['version']+=1;route.fulfill(json=dict(poll=state['poll'],version=state['version']));return
                if key.startswith('random-events/submissions/'):
                    item=next(x for x in submissions if x['id']==key.split('/')[2])
                    if method=='PATCH':assert set(body)=={'content'} and set(body['content'])=={'scene_name','signup_text','participant_count','roles','events'};item['content']=body['content']
                    else:item['status']='approved' if key.endswith('approve') else 'rejected'
                    if key.endswith('reject'):assert body['reason'].strip()
                    route.fulfill(json=item);return
                if key.startswith('performances/') or key.startswith('performance-extensions/'):
                    ext=key.startswith('performance-extensions/');id=key.split('/')[1];action=key.split('/')[-1]
                    item=next(x for x in performances if (x['extension'] or {}).get('id')==id) if ext else next(x for x in performances if x['id']==id)
                    if ext or action=='cancel':assert not item['pre_notice_sent_at'] or state['role']=='super_admin'
                    if action in ['reject','cancel']:assert set(body)=={'reason'} and body['reason'].strip()
                    if ext:item['extension']['state']='approved' if action=='approve' else 'rejected'
                    else:item['state']={'approve':'approved','reject':'rejected','cancel':'cancelled'}[action]
                    route.fulfill(json=item);return
                unknown.append(f'{method} {path}');route.fulfill(status=501,json=dict(detail='unmocked write'));return
            payload=None
            if path=='/api/group-chats':payload=dict(items=[group],version=state['version'])
            elif key=='ranks':payload=ranks
            elif key in config:payload=dict(**config[key],version=state['profile_version'] if key=='profile-settings' else state['version'])
            elif key=='club/economy-settings':payload=dict(items=clubs,version=state['version'])
            elif key=='shop/catalog':assert set(q)=={'include_deleted'};payload=dict(items=[p for p in products if q['include_deleted']==['true'] or not p['deleted_at']],effects=effects)
            elif key=='shop/activity':assert q=={'limit':['100']};payload=activity
            elif key.startswith('shop/excel/'):
                workbook=Workbook();stream=BytesIO();workbook.save(stream);workbook.close();route.fulfill(body=stream.getvalue(),content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');return
            elif key=='dark-market/listings':
                assert set(q)<= {'status','page','page_size'};payload=paged([x for x in market if not q.get('status') or x['state']==q['status'][0]],q)
            elif key.startswith('dark-market/listings/'):payload=next(x for x in market if x['id']==key.split('/')[-1])
            elif key=='company-lottery/overview':payload=lottery
            elif key=='discipline-fine/records':payload=paged(fines,q)
            elif key=='random-events/scenes':assert set(q)=={'page','page_size'};payload=paged(scenes,q,version=state['version'])
            elif key=='random-events/today':payload=dict(items=schedules,version=state['version'])
            elif key=='random-events/vote':payload=dict(poll=state['poll'])  # Legacy has no config version; use today's version.
            elif key=='random-events/history':
                assert set(q)<={'status','group_chat_id','start_date','end_date','page','page_size'};payload=paged([x for x in history if not q.get('status') or x['status']==q['status'][0]],q)
            elif key.endswith('/details'):payload=dict(items=[dict(display_name='发言玩家',content='玩家发言正文',occurred_at=stamp)],tips=[dict(sender_display_name='观众',recipient_display_name='演员',amount=5,created_at=stamp)])
            elif key=='random-events/submissions':payload=paged([x for x in submissions if not q.get('status') or x['status']==q['status'][0]],q)
            elif key.startswith('random-events/submissions/'):payload=next(x for x in submissions if x['id']==key.split('/')[-1])
            elif key=='performances':payload=dict(items=performances,version=state['version'])
            elif key.endswith('/messages'):payload=paged([dict(display_name='演员甲',employee_number=1,created_at=stamp,content=f'演出正文{i}',content_type='text') for i in range(1,24)],q,title='公演记录',started_at=stamp,ended_at=stamp)
            if payload is None:unknown.append(f'{method} {path}');route.fulfill(status=501,json=dict(detail='unmocked read'))
            else:route.fulfill(json=deepcopy(payload))
        except Exception as e:
            errors.append(f'MOCK {method} {path}: {type(e).__name__} {e}')
            route.fulfill(status=500,json=dict(detail=str(e) or type(e).__name__))

    def check(name):checks.append(name)
    def shot(page,name):
        page.screenshot(path=str(output/f'{name}.png'),full_page=True)
        metric=page.evaluate('({viewport:innerWidth,content:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight})')
        assert metric['content']<=metric['viewport'],(name,metric)
        for drawer in page.locator('.n-drawer-body-content-wrapper').all():assert drawer.evaluate('(e)=>e.scrollWidth<=e.clientWidth'),name
        assert 'PRIVATE_' not in page.locator('body').inner_text(),name
        metrics.append(dict(name=name,**metric))
    def wait(page):
        page.wait_for_function("!document.querySelector('.n-button--loading')")
        page.wait_for_timeout(120)
        metric=page.evaluate('({viewport:innerWidth,content:document.documentElement.scrollWidth})')
        assert metric['content']<=metric['viewport'],metric
        for drawer in page.locator('.n-drawer-body-content-wrapper').all():assert drawer.evaluate('(e)=>e.scrollWidth<=e.clientWidth')
        layout_checks.append(metric)
    def button(page,name):return page.get_by_role('button',name=name,exact=True)
    def tab(page,name):
        target=page.get_by_role('tab',name=name,exact=True)
        if not target.count():
            print(json.dumps(dict(missing_tab=name,tabs=page.locator('[role=tab]').all_text_contents(),alerts=page.locator('.n-alert').all_text_contents()),ensure_ascii=False))
        target.click();wait(page)
    def close(page):
        page.locator('.n-drawer-header button').click();expect(page.locator('.n-drawer')).to_have_count(0)
    def save_rule(page,title,width):
        button(page,'编辑'+title).click();expect(page.locator('.n-drawer')).to_be_visible();wait(page);shot(page,f'{title}-drawer-{width}')
        if title=='事件规则':
            checkbox=page.get_by_role('checkbox',name='/余额',exact=True).first
            checkbox.click()
        button(page,'保存配置').click();expect(page.locator('.n-drawer')).to_have_count(0);wait(page)
    def confirm_dialog(page,name='确认执行'):
        button(page,name).click();expect(page.locator('.n-dialog')).to_have_count(0);wait(page)
    def risk_confirm(page):
        expect(button(page,'确认整批执行')).to_be_disabled();page.get_by_text('第 2 行：变更将影响未使用物品',exact=True).click();button(page,'确认整批执行').click();wait(page)
    def select(page,label,text):
        page.get_by_label(label,exact=True).click();page.locator('.n-base-select-option').filter(has=page.get_by_text(text,exact=True)).click();wait(page)
    report={}
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get('PHASE3_CHROME','C:/Program Files/Google/Chrome/Application/chrome.exe'),headless=True)
            for width,height in [(1440,900),(390,844)]:
                write_start=len(mutations)
                state['role']='super_admin'
                context=browser.new_context(viewport=dict(width=width,height=height),reduced_motion='reduce',accept_downloads=True)
                context.add_init_script("sessionStorage.setItem('dzmm-admin-token','fixture-token')")
                context.route('**/api/**',mock)
                page=context.new_page();page.set_default_timeout(12000)
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('console',lambda m:console_errors.append(m.text) if m.type=='error' and not any(f'status of {s}' in m.text for s in [409,503]) else None)
                def goto(path):page.goto(f'http://127.0.0.1:{port}/v2/{path}');page.wait_for_selector('h1');wait(page)
                goto('settings');save_rule(page,'经济规则',width);save_rule(page,'个人档案设置',width)
                tab(page,'Club 场次与抽水');button(page,'编辑麻将').click();wait(page);shot(page,f'club-{width}');button(page,'保存场次').click();wait(page)
                tab(page,'日活跃度与收益榜');save_rule(page,'日活跃度与收益榜',width);check(f'{width} settings all tabs, three version contracts, club')
                # Conflict preserves draft, errors do not close drawer or overwrite.
                tab(page,'经济与个人档案');button(page,'编辑经济规则').click();page.get_by_label('货币名称',exact=True).fill('冲突草稿');state['conflict']=True;button(page,'保存配置').click();expect(page.get_by_text('版本冲突',exact=False).first).to_be_visible();expect(page.get_by_label('货币名称',exact=True)).to_have_value('冲突草稿');shot(page,f'conflict-{width}');button(page,'关闭并刷新').click();wait(page);check(f'{width} 409 draft preserved')
                goto('shop');shot(page,f'shop-{width}');page.get_by_label('搜索商品').fill('商品023');expect(page.get_by_role('heading',name='#23 商品023')).to_be_visible();page.get_by_label('搜索商品').fill('');tab(page,'功能道具');expect(page.get_by_role('heading',name='#2 商品002')).to_be_visible();tab(page,'全部分类');
                button(page,'编辑商品').first.click();wait(page);shot(page,f'shop-edit-{width}');page.get_by_label('名称',exact=True).fill(f'编辑商品{width}');button(page,'预览保存').click();wait(page);shot(page,f'shop-preview-{width}');risk_confirm(page)
                tab(page,'上架商品');page.get_by_label('名称',exact=True).fill(f'新商品{width}');page.get_by_label('描述',exact=True).fill('完整上架说明');select(page,'效果类型','成人场景');expect(page.get_by_label('场景模板',exact=True)).to_be_visible();page.get_by_label('参与人数',exact=True).fill('2');shot(page,f'shop-dynamic-effect-{width}');button(page,'预览上架').click();wait(page);assert mutations[-1]['body']['rows'][0]['values']['effect_config']=={'template':'office','recipient_count':2};risk_confirm(page)
                with page.expect_download() as dl:button(page,'Excel 导出').click()
                assert dl.value.suggested_filename
                with page.expect_download() as dl:button(page,'模板下载').click()
                page.get_by_text('导入时覆盖已有库存',exact=True).click()
                wb=Workbook();stream=BytesIO();wb.save(stream);wb.close()
                page.locator('input[type=file]').set_input_files(dict(name='products.xlsx',mimeType='application/octet-stream',buffer=stream.getvalue()));wait(page);risk_confirm(page)
                state['import_error']=True;page.locator('input[type=file]').set_input_files(dict(name='bad.xlsx',mimeType='application/octet-stream',buffer=stream.getvalue()));wait(page);expect(button(page,'确认整批执行')).to_be_disabled();shot(page,f'shop-import-errors-{width}');state['import_error']=False;button(page,'关闭预览').click()
                button(page,'编辑商品').first.click();button(page,'预览删除').click();wait(page);risk_confirm(page);page.get_by_text('显示及导出已删除商品',exact=True).click();wait(page);button(page,'商品详情').first.click();button(page,'预览恢复').click();wait(page);risk_confirm(page)
                tab(page,'购买与使用');expect(page.get_by_text('购买者',exact=True)).to_be_visible();shot(page,f'shop-activity-{width}')
                activity['scene_jobs'][0]['status']='failed';activity['common_states'][0]['state']='active';button(page,'刷新商店').click();wait(page);tab(page,'成人卡任务');button(page,'失败重试').click();wait(page);button(page,'强制结束').click();button(page,'取消').click();expect(button(page,'强制结束')).to_be_visible();button(page,'强制结束').click();confirm_dialog(page,'确认结束');check(f'{width} shop categories/search/create/edit/delete/restore/excel/errors/tasks')
                goto('dark-market');save_rule(page,'交易所规则',width);button(page,'交易详情').first.click();wait(page);expect(page.get_by_text('报价链',exact=True)).to_be_visible();shot(page,f'market-chain-{width}');close(page)
                for option in ['竞价中','待确认收货','投诉审核中','已成交','投诉成立','已流拍','强制下架','全部状态']:select(page,'交易状态',option)
                market[0]['state']='active';market[1]['state']='complaint_pending';button(page,'刷新交易').click();wait(page);button(page,'强制下架').first.click();confirm_dialog(page);button(page,'投诉成立').first.click();confirm_dialog(page);market[1]['state']='complaint_pending';button(page,'刷新交易').click();wait(page);button(page,'驳回投诉').first.click();confirm_dialog(page);check(f'{width} market filters, bids, delist, both complaint decisions')
                goto('company-lottery');save_rule(page,'彩票规则',width);page.get_by_label('注资金额',exact=True).fill('100');button(page,'确认注资').click();wait(page);select(page,'注资账户','调节金');button(page,'确认注资').click();wait(page)
                tab(page,'期次记录');shot(page,f'lottery-rounds-{width}');assert 'PRIVATE_' not in page.locator('body').inner_text();tab(page,'奖池流水');expect(page.get_by_text('管理员注资',exact=True)).to_be_visible();tab(page,'中奖与员工统计');expect(page.get_by_text('中奖者',exact=True)).to_be_visible();tab(page,'现场操作');lottery['rounds'][0]['state']='open';button(page,'刷新彩票').click();wait(page);button(page,'手动开奖').click();button(page,'取消').click();button(page,'手动开奖').click();confirm_dialog(page,'确认开奖');check(f'{width} lottery four tabs, hidden draw, both deposits, draw confirmation')
                goto('department-allowance');button(page,'保存津贴设置').click();wait(page);tab(page,'风纪罚款');button(page,'保存罚款设置').click();wait(page);assert mutations[-1]['path']=='/api/game/discipline-fine/settings',mutations[-1];shot(page,f'allowance-fines-{width}');button(page,'下一页').click();wait(page);button(page,'撤销罚款').first.click();confirm_dialog(page,'确认撤销');check(f'{width} allowance, quotas, fine paging and revoke')
                state['poll']=new_poll();schedules[:]=[dict(id=f'schedule-{i}',group_chat_id='group-1',scene_name='场景001',event_name=f'事件{i}',scheduled_at=stamp,status='pending' if i<3 else 'in_progress') for i in range(1,4)]
                goto('events');shot(page,f'events-today-{width}');button(page,'立刻截止').click();confirm_dialog(page);page.get_by_label('当选候选序号',exact=True).fill('2');button(page,'改判当选').click();confirm_dialog(page);state['poll']=new_poll();button(page,'刷新事件').click();wait(page);button(page,'作废本期').click();confirm_dialog(page)
                button(page,'调整时间').first.click();wait(page);shot(page,f'events-schedule-{width}');button(page,'保存场次').click();wait(page);button(page,'立即触发').first.click();confirm_dialog(page);button(page,'移除').first.click();confirm_dialog(page)
                button(page,'补充今日事件').click();wait(page);select(page,'事件群聊','研发群');select(page,'事件场景','场景001');select(page,'事件模板','咖啡事故');button(page,'保存场次').click();wait(page)
                button(page,'玩家发言详情').first.click();wait(page);expect(page.get_by_text('玩家发言正文',exact=True)).to_be_visible();shot(page,f'event-dialogue-{width}');close(page)
                tab(page,'历史随机事件');select(page,'历史状态','已结束');select(page,'历史群聊','研发群');page.get_by_label('起始日期').fill('2026-11-01');wait(page);page.get_by_label('结束日期').fill('2026-11-29');wait(page);button(page,'下一页').click();wait(page);shot(page,f'events-history-{width}');button(page,'玩家发言详情').first.click();wait(page);close(page)
                tab(page,'场景库');page.get_by_label('搜索场景').fill('场景103');expect(page.get_by_role('heading',name='场景103')).to_be_visible();page.get_by_label('搜索场景').fill('');button(page,'编辑场景').first.click();wait(page);shot(page,f'events-scene-{width}');button(page,'插入 {主持人}').last.click();button(page,'保存场景').click();wait(page);button(page,'停用').first.click();wait(page);button(page,'启用').first.click();wait(page)
                button(page,'新增场景').click();page.get_by_label('名称',exact=True).fill(f'新场景{width}');page.get_by_label('报名公告',exact=True).fill('欢迎报名');page.get_by_label('事件名称',exact=True).fill('事件标题');page.get_by_label('正式开场白',exact=True).fill('开场内容');button(page,'保存场景').click();wait(page);page.get_by_label('搜索场景').fill(f'新场景{width}');button(page,'删除场景').click();confirm_dialog(page,'确认删除')
                tab(page,'玩家投稿');button(page,'审核投稿').first.click();wait(page);shot(page,f'events-submission-{width}');button(page,'保存修改').click();wait(page);button(page,'通过投稿').click();confirm_dialog(page,'确认审核');button(page,'审核投稿').first.click();page.get_by_label('投稿拒绝原因').fill('内容需调整');button(page,'拒绝投稿').click();confirm_dialog(page,'确认审核');tab(page,'事件规则');save_rule(page,'事件规则',width);check(f'{width} events all five tabs, vote actions, schedule CRUD, history/details, scene CRUD, submissions, matrix')
                # Replenish performances so every width exercises each mutation.
                performances[:]=[performance(1,'pending_review'),performance(2,'pending_review'),performance(3,'approved',True),performance(4,'performing',False),performance(5,'completed')]
                goto('performances');save_rule(page,'最长时长',width);button(page,'审核通过').first.click();button(page,'提交处理').click();confirm_dialog(page);button(page,'拒绝预约').first.click();page.get_by_label('处理原因').fill('不符合要求');button(page,'提交处理').click();confirm_dialog(page)
                tab(page,'未来与进行中');button(page,'批准延期').first.click();button(page,'提交处理').click();confirm_dialog(page);button(page,'拒绝延期').first.click();page.get_by_label('处理原因').fill('时间不合适');button(page,'提交处理').click();confirm_dialog(page);page.locator('.record-card').filter(has=page.get_by_role('heading',name='公演3',exact=True)).get_by_role('button',name='强制取消',exact=True).click();page.get_by_label('处理原因').fill('管理员取消');button(page,'提交处理').click();confirm_dialog(page);button(page,'演出消息记录').first.click();wait(page);button(page,'下一页').last.click();wait(page);shot(page,f'performance-messages-{width}');close(page);tab(page,'历史');shot(page,f'performances-history-{width}');check(f'{width} performances three tabs, review/cancel/extensions/messages')
                # A normal admin may edit products, but cannot change effects/delete/restore,
                # or cancel/review extensions after the pre-notice was sent.
                state['role']='admin';performances[:]=[performance(3,'approved',True),performance(4,'performing',False)]
                goto('shop');button(page,'编辑商品').first.click();expect(page.get_by_label('效果类型',exact=True).locator('.n-base-selection--disabled')).to_have_count(1);expect(page.get_by_label('奖励',exact=True)).to_be_disabled();expect(button(page,'预览删除')).to_have_count(0);shot(page,f'admin-shop-permissions-{width}');page.get_by_label('名称',exact=True).fill('普通管理员编辑');button(page,'预览保存').click();wait(page);risk_confirm(page);tab(page,'上架商品');expect(page.get_by_label('效果类型',exact=True).locator('.n-base-selection--disabled')).to_have_count(1)
                goto('performances');tab(page,'未来与进行中');card=page.locator('.record-card').filter(has=page.get_by_role('heading',name='公演3',exact=True));expect(card.get_by_role('button',name='强制取消',exact=True)).to_have_count(0);expect(card.get_by_role('button',name='批准延期',exact=True)).to_have_count(0);shot(page,f'admin-performance-permissions-{width}');check(f'{width} ordinary vs super admin permissions')
                state['fail_read']='settings';goto('settings');expect(page.get_by_text('模拟读取失败',exact=False).first).to_be_visible();state['fail_read']=None;button(page,'重试').first.click();wait(page);check(f'{width} read failure and retry')
                paths={m['path'] for m in mutations[write_start:]}
                expected=['settings','profile-settings','activity-settings','club/economy-settings','dark-market/settings','company-lottery/settings','company-lottery/pool','company-lottery/draw','department-allowances/settings','discipline-fine/settings','random-events/settings','random-events/scenes','random-events/today','random-events/vote/close','random-events/vote/cancel','performances/settings','performances/performance-1/approve','performances/performance-2/reject','performances/performance-3/cancel','performance-extensions/extension-3/approve','performance-extensions/extension-4/reject','shop/excel/preview','shop/changes/preview','shop/scene-jobs/job-1/retry','shop/common-states/state-1/end']
                assert {('/api/game/'+path) for path in expected}<=paths,sorted({('/api/game/'+path) for path in expected}-paths)
                assert not page.locator('.n-alert--error').count()
                context.close()
            browser.close()
        assert not errors,errors
        assert not console_errors,console_errors
        assert not unknown,unknown
    finally:
        report=dict(checks=checks,metrics=metrics,layout_checks=layout_checks,mutations=mutations,page_errors=errors,console_errors=console_errors,unknown=unknown)
        (output/'metrics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        server.should_exit=True
    print(json.dumps(dict(checks_passed=len(checks),screenshots=len(metrics),layout_checks=len(layout_checks),mutations=len(mutations),page_errors=len(errors),console_errors=len(console_errors),report=str(output/'metrics.json')),ensure_ascii=False))


if __name__=='__main__':main()
