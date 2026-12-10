"""Phase 2: built SPA in real Chromium, strict mocked legacy contracts.

Screenshots are saved for Antigravity; this script checks DOM and request contracts only.
Run from repo root: python admin-web/scripts/phase2_smoke.py
"""
from copy import deepcopy
from io import BytesIO
import ast
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
import uvicorn
from openpyxl import Workbook
from playwright.sync_api import expect, sync_playwright
from dzmm_bot.admin.app import create_app


def main():
    output = ROOT / 'output/phase2-browser'
    output.mkdir(parents=True, exist_ok=True)
    app = create_app('smoke-only', object(), repository=object(), profile_upload_dir=output / 'uploads')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error'))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(.05)
    assert server.started
    stamp = '2026-11-29T14:00:00+08:00'
    settings = {
        'texas-holdem': dict(enabled=True, minimum_players=2, maximum_players=9, minimum_buy_in=10, maximum_buy_in=1000, daily_start_limit=10, signup_timeout_seconds=120, action_timeout_seconds=60, small_blind_percent=1, big_blind_percent=2, rake_percent=20, brawl_minimum_buy_in=50, brawl_maximum_buy_in=200, brawl_daily_start_limit=1, brawl_blind_increase_hands=2, deathmatch_daily_start_limit=1, brawl_max_hands=20, brawl_small_blind_percent=5, brawl_big_blind_percent=10, brawl_action_timeout_seconds=60, brawl_timeout_kick_threshold=3, brawl_exit_penalty_percent=50),
        'liar-dice': dict(enabled=True, min_players=2, turn_seconds=60),
        'undercover': dict(enabled=True, vote_seconds=90, whiteboard_win_remaining=3, signup_timeout_minutes=5, roles=[dict(player_count=i, civilian_count=i-2, undercover_count=1, whiteboard_count=1) for i in range(4,9)]),
        'blame-bomb': dict(enabled=True, signup_timeout_seconds=120, turn_timeout_seconds=30, durations=[dict(player_count=i, minimum_seconds=60, maximum_seconds=180) for i in range(3,9)]),
        'never-have-i-ever': dict(enabled=True, signup_timeout_minutes=5, statement_timeout_seconds=60, response_timeout_seconds=60),
        'truth-trade': dict(enabled=True, question_timeout_seconds=120, answer_timeout_seconds=120, min_players=2),
        'king-game': dict(enabled=True, king_phase_timeout_seconds=120),
        'hide-and-seek': dict(enabled=True, entry_fee=5, win_reward=10, daily_limit=3, selection_timeout_minutes=5),
        'number-bomb': dict(enabled=True, signup_timeout_minutes=5, reminder_interval_seconds=30),
        'red-packet': dict(expiry_minutes=10, empty_probability_percent=5),
        'memory-assessment': dict(enabled=True, single_daily_limit=5, single_recall_seconds=5, single_answer_timeout_seconds=60, single_decision_timeout_seconds=60, duel_recall_seconds=5, duel_difficulty_level=2, duel_base_pool=20, duel_wrong_freeze=5, duel_wrong_limit=3, duel_signup_timeout_minutes=5, duel_answer_timeout_minutes=5, character_set='ABC123', levels=[dict(level=i, answer_length=i+2, reward=i*5) for i in range(1,5)]),
    }
    titles = {'texas-holdem':'德州扑克','liar-dice':'大话骰子','undercover':'谁是卧底','blame-bomb':'甩锅游戏','never-have-i-ever':'我有你没有','star-disk':'色色星盘','truth-trade':'真心换真心','king-game':'国王游戏','hide-and-seek':'躲猫猫','number-bomb':'蹦蹦数字炸弹','red-packet':'随机运气红包','memory-assessment':'记忆考核'}
    # Check ordinary PATCH field sets against the app.py source itself.
    tree = ast.parse((ROOT / 'src/dzmm_bot/admin/app.py').read_text(encoding='utf-8'))
    required_by_game = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute) or decorator.func.attr != 'patch' or not decorator.args:
                continue
            path = decorator.args[0]
            if not isinstance(path, ast.Constant) or not isinstance(path.value,str):
                continue
            for key in settings:
                if path.value == f'/api/game/{key}/settings':
                    for assignment in node.body:
                        if isinstance(assignment,ast.Assign) and any(isinstance(t,ast.Name) and t.id == 'required' for t in assignment.targets):
                            required_by_game[key] = set(ast.literal_eval(assignment.value))
    for key, fields in required_by_game.items():
        assert fields <= set(settings[key]) <= fields | {'enabled'}
    incidents = [dict(id=f'incident-{i}',name=f'事故卡{i:03}',description=f'项目延期事故描述{i}',keywords=['延期',f'关键词{i}'],enabled=True) for i in range(1,106)]
    scenes = [dict(id=f'scene-{i}',name=f'办公地点{i:03}',enabled=i<9) for i in range(1,106)]
    def make_game(key):
        return dict(group_chat_id=f'group/{key}',group_name=f'测试群 · {titles[key]}',game_type=key.replace('-','_'),game_id=f'game/{key}',state='active',participants=[dict(number=1,display_name='公开玩家甲',state='active',stack=100,street_contribution=2,total_contribution=10,hole_cards=['PRIVATE_HOLE_CARDS']),dict(number=2,display_name='公开玩家乙',state='active',stack=200,street_contribution=2,total_contribution=20)],board=['A♠','K♥','7♦'],pot=30,to_call=2,current_seat=1,button_seat=2,round_number=2,current_call=dict(count=3,face=6),current_speaker_name='公开玩家甲',responded_count=1,expected_response_count=2,action_deadline=stamp,signup_deadline=stamp,secret='PRIVATE_GAME_SECRET')
    games = [make_game(key) for key in ['texas-holdem','liar-dice','truth-trade','star-disk','undercover','blame-bomb']]
    teams = [dict(id=f'team-{i}',slot=i,name=f'队伍{i}',series_wins=2-i,members=[dict(display_name=f'队员{i}')]) for i in (1,2)]
    def match(i):
        return dict(id=f'match/{i}',group_chat_id='guild/group',group_name='公会赛测试群',state='finished',host_name='主持人',current_series_number=3,planned_series_count=3,teams=deepcopy(teams),created_at=stamp,finish_reason='比赛结束',champion_team_id='team-1',series=[dict(sequence=1,is_tiebreaker=False,team1_wins=2,team2_wins=1,team1_player='选手甲',team2_player='选手乙',rounds=[dict(sequence=1,result='won',state='finished'),dict(sequence=2,result='draw',state='finished')])])
    guild_history = [match(i) for i in range(1,24)]
    guild_current = match(0)
    guild_current['state'] = 'waiting_lineup'
    games.append(dict(group_chat_id=guild_current['group_chat_id'],group_name=guild_current['group_name'],game_type='memory_guild',game_id=guild_current['id'],state='waiting_lineup',participants=[]))
    never_history = [dict(id=f'never-{i}',group_name=f'历史群{i}',host_display_name='发起人',state='finished',round_number=2,initial_player_count=3,finished_at=stamp,created_at=stamp,players=[dict(number=1,display_name='玩家甲',hearts=3,state='eliminated')],rounds=[dict(sequence=1,speaker_number=1,speaker_display_name='玩家甲',statement='我去过海边',statement_timed_out=False,responses=[dict(player_number=2,display_name='玩家乙',choice='deduct')])]) for i in range(1,24)]
    star = dict(version=3,settings_version=2,enabled=True,penalty_notice_template='{玩家编号}号 {玩家昵称} 的投票通过',penalty_notice_variables={'玩家编号':dict(label='玩家编号',example='1'),'玩家昵称':dict(label='玩家昵称',example='示例玩家')},rows=[dict(id=f'{prefix}{i:02}',kind=kind,name=f'{label}{i}',content=f'{label}原始内容{i}') for kind,prefix,label,count in [('aspect','A','四象',4),('star','N','星宿',28),('light','L','灯色',3)] for i in range(1,count+1)])
    blame = dict(state='active',target_player_count=3,players=[dict(seat_number=1,display_name='持锅玩家')],current_holder=dict(seat_number=1,display_name='持锅玩家'),incident=deepcopy(incidents[0]),temperature='温热')
    undercover = dict(state='voting',player_count=6,target_player_count=6,queued_count=2,current_vote_round=2,vote_deadline=stamp,word='PRIVATE_UNDERCOVER_WORD',roles=['PRIVATE_UNDERCOVER_ROLE'])
    workbook = Workbook()
    stream = BytesIO()
    workbook.save(stream)
    workbook_bytes = stream.getvalue()
    workbook.close()
    state = dict(version=5, games=games, guild=guild_current, conflict=False, fail_read=None, import_error=False, empty_history=False, preview_rows=None)
    checks, metrics, mutations, errors, console_errors, unknown = [], [], [], [], [], []
    counts, batches = {}, {}

    def paged(items, query, **extra):
        page, size = int(query.get('page',['1'])[0]), int(query.get('page_size',['20'])[0])
        return dict(items=deepcopy(items[(page-1)*size:page*size]),total=len(items),page=page,page_size=size,**extra)

    def mock_api(route):
        request = route.request
        url = urlparse(request.url)
        path, method, query = url.path, request.method, parse_qs(url.query)
        counts[path] = counts.get(path,0)+1
        assert request.headers.get('x-admin-token') == 'fixture-token'
        assert 'x-admin-session' not in request.headers
        if path == '/api/auth/me':
            route.fulfill(json=dict(account_id=None,username='测试管理员',role='super_admin'))
            return
        if method == 'GET' and state['fail_read'] == path:
            route.fulfill(status=503,json=dict(detail='模拟读取失败'))
            return
        if method != 'GET':
            body = request.post_data_json if request.headers.get('content-type','').startswith('application/json') else None
            if path.startswith('/api/game/star-disk/'):
                assert 'if-match' not in request.headers
            elif path != '/api/game/blame-bomb/end':
                assert request.headers.get('if-match') == str(state['version']), (path,request.headers.get('if-match'),state['version'])
                assert request.headers.get('idempotency-key')
                if state['conflict']:
                    state['conflict'] = False
                    route.fulfill(status=409,json=dict(detail='模拟版本冲突'))
                    return
            mutations.append(dict(path=path,method=method,body=body,version=request.headers.get('if-match')))
            if path.endswith('/settings') and '/star-disk/' not in path:
                key = path.split('/')[3]
                compatibility = {'brawl_minimum_buy_in', 'brawl_maximum_buy_in', 'brawl_blind_increase_hands', 'brawl_small_blind_percent', 'brawl_big_blind_percent'} if key == 'texas-holdem' else set()
                assert method == 'PATCH' and set(body) == set(settings[key]) - compatibility, (key,body)
                settings[key] = {**settings[key], **body}
                state['version'] += 1
                route.fulfill(json=dict(**body,version=state['version']))
                return
            for collection,items in [('blame-bomb/incidents',incidents),('hide-and-seek/scenes',scenes)]:
                prefix = '/api/game/'+collection
                if path == prefix or path.startswith(prefix+'/'):
                    kind = collection.split('/')[1]
                    fields = {'name','description','keywords'} if kind == 'incidents' else {'name'}
                    if method == 'POST':
                        assert path == prefix and set(body) == fields
                        items.append(dict(**body,id=str(uuid4()),enabled=True))
                    elif method == 'PUT':
                        assert set(body) == fields | {'enabled'}
                        item = next(i for i in items if i['id'] == path.split('/')[-1])
                        item.update(body)
                    else:
                        assert method == 'DELETE' and body is None
                        items[:] = [i for i in items if i['id'] != path.split('/')[-1]]
                    state['version'] += 1
                    route.fulfill(json=dict(version=state['version']))
                    return
            if path == '/api/game/blame-bomb/end':
                assert method == 'POST' and body is None
                blame['state'] = None
                route.fulfill(json=dict(accepted=True))
                return
            if path.startswith('/api/gameplay/') and path.endswith('/force-end'):
                assert method == 'POST' and '%2F' in request.url
                if 'memory_guild' in path:
                    state['guild'] = None
                state['games'] = [g for g in state['games'] if g['game_type'] not in ('memory_guild' if 'memory_guild' in path else path.split('/')[4],)]
                state['version'] += 1
                route.fulfill(json=dict(version=state['version']))
                return
            if path == '/api/game/star-disk/settings':
                assert method == 'PUT' and set(body) == {'enabled','penalty_notice_template','settings_version'}
                assert body['settings_version'] == star['settings_version']
                assert request.headers.get('idempotency-key')
                star.update(body)
                star['settings_version'] += 1
                route.fulfill(json=deepcopy(star))
                return
            if path in ('/api/game/star-disk/preview','/api/game/star-disk/workbook/preview'):
                assert method == 'POST'
                if path.endswith('/workbook/preview'):
                    assert body is None and request.headers['content-type'] == 'application/octet-stream'
                    assert request.post_data_buffer == workbook_bytes
                    updated = deepcopy(star['rows'])
                    updated[4]['content'] = 'Excel 导入后的星宿内容'
                else:
                    assert set(body) == {'base_version','rows'} and body['base_version'] == star['version']
                    assert len(body['rows']) == 35
                    updated = body['rows']
                batch = str(uuid4())
                issues = [dict(sheet='星宿',row=2,column='内容',message='模拟导入内容错误',suggestion='请修正内容')] if state['import_error'] else []
                changes = [dict(id=before['id'],before=before,after=after) for before,after in zip(star['rows'],updated) if before != after]
                batches[batch] = updated
                route.fulfill(json=dict(batch_id=None if issues else batch,base_version=star['version'],errors=issues,changes=changes))
                return
            if path.startswith('/api/game/star-disk/confirm/'):
                assert method == 'POST' and body == {} and request.headers.get('idempotency-key')
                star['rows'] = batches.pop(path.split('/')[-1])
                star['version'] += 1
                route.fulfill(json=dict(version=star['version']))
                return
            unknown.append(f'{method} {path}')
            route.fulfill(status=501,json=dict(detail='unmocked mutation'))
            return
        payload = None
        if path.endswith('/settings') and '/star-disk/' not in path:
            key = path.split('/')[3]
            if key in settings:
                payload = dict(**deepcopy(settings[key]),version=state['version'])
        elif path == '/api/gameplay/current':
            payload = dict(items=state['games'],version=state['version'])
        elif path == '/api/game/undercover/session':
            payload = dict(**undercover,version=state['version'])
        elif path == '/api/game/blame-bomb/session':
            payload = blame
        elif path == '/api/game/blame-bomb/incidents':
            assert set(query) == {'page','page_size'}
            payload = paged(incidents,query,version=state['version'])
        elif path == '/api/game/hide-and-seek/scenes':
            assert set(query) == {'page','page_size'}
            payload = paged(scenes,query,version=state['version'])
        elif path == '/api/game/never-have-i-ever/history':
            payload = paged([] if state['empty_history'] else never_history,query)
        elif path == '/api/game/memory-assessment/guild/current':
            payload = dict(item=state['guild'],version=state['version'])
        elif path == '/api/game/memory-assessment/guild/history':
            payload = paged(guild_history,query)
        elif path.startswith('/api/game/memory-assessment/guild/history/'):
            payload = deepcopy(guild_history[0])
        elif path == '/api/game/star-disk/config':
            payload = star
        elif path == '/api/game/star-disk/workbook':
            assert set(query) == {'template'} and query['template'][0] in ('true','false')
            route.fulfill(body=workbook_bytes,content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="star.xlsx"'})
            return
        if payload is None:
            unknown.append(f'{method} {path}')
            route.fulfill(status=501,json=dict(detail='unmocked read'))
        else:
            route.fulfill(json=deepcopy(payload))

    def shot(page,name):
        page.screenshot(path=str(output / f'{name}.png'),full_page=True)
        metric = page.evaluate('({viewport:innerWidth,content:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight})')
        assert metric['content'] <= metric['viewport'], (name,metric)
        for drawer in page.locator('.n-drawer-body-content-wrapper').all():
            assert drawer.evaluate('(e)=>e.scrollWidth<=e.clientWidth'), name
        assert 'PRIVATE_' not in page.locator('body').inner_text()
        metrics.append(dict(name=name,**metric))

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get('PHASE2_CHROME','C:/Program Files/Google/Chrome/Application/chrome.exe'),headless=True)
            for width,height in [(1440,900),(390,844)]:
                state['games'] = deepcopy(games)
                state['guild'] = deepcopy(guild_current)
                blame['state'] = 'active'
                context = browser.new_context(viewport=dict(width=width,height=height),reduced_motion='reduce',accept_downloads=True)
                context.add_init_script("sessionStorage.setItem('dzmm-admin-token','fixture-token')")
                context.route('**/api/**',mock_api)
                page = context.new_page()
                page.set_default_timeout(12000)
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('console',lambda m:console_errors.append(m.text) if m.type == 'error' and not any(f'status of {code}' in m.text for code in [409,503]) else None)
                origin = f'http://127.0.0.1:{port}/v2/'
                def goto(key):
                    page.goto(origin + 'games/' + key)
                    expect(page.get_by_role('heading',name=titles[key],exact=True)).to_be_visible()
                    expect(page.locator('.n-spin-body')).to_have_count(0)
                def tab(name):
                    page.get_by_role('tab',name=name,exact=True).click()
                def close_drawer():
                    page.locator('.n-drawer').get_by_role('button',name='关闭',exact=True).last.click()
                    expect(page.locator('.n-drawer')).to_have_count(0)

                page.goto(origin + 'games')
                expect(page.locator('.game-card')).to_have_count(12)
                expect(page.locator('.game-running')).to_have_count(7)
                page.get_by_role('button',name='进行中',exact=True).click()
                expect(page.locator('.game-card')).to_have_count(7)
                page.get_by_role('button',name='棋牌博弈',exact=True).click()
                expect(page.locator('.game-card')).to_have_count(2)
                page.get_by_role('button',name='全部',exact=True).click()
                page.get_by_role('textbox',name='查找小游戏').fill('星盘')
                expect(page.locator('.game-card')).to_have_count(1)
                page.get_by_role('textbox',name='查找小游戏').fill('')
                state['games'] = [g for g in state['games'] if g['game_type'] != 'texas_holdem']
                page.wait_for_timeout(10200)
                expect(page.locator('.game-running')).to_have_count(6)
                state['games'] = deepcopy(games)
                page.get_by_role('button',name='刷新状态',exact=True).click()
                expect(page.locator('.game-running')).to_have_count(7)
                shot(page,f'hub-{width}')
                checks.append(f'{width}: hub all/running/category/search/polling')

                # Enter each card through SPA links and retain separate TagsView entries.
                for key,title in titles.items():
                    page.locator(f'.game-card[href="/v2/games/{key}"]').click()
                    expect(page.get_by_role('heading',name=title,exact=True)).to_be_visible()
                    expect(page.locator('.tags-scroll').get_by_role('link',name=title,exact=True)).to_be_visible()
                    page.get_by_role('link',name='返回小游戏中心',exact=True).click()
                assert page.locator('.tags-scroll .page-tag').count() == 14
                checks.append(f'{width}: 12 card routes and separate TagsView entries')

                for key in settings:
                    goto(key)
                    if key in ('undercover','blame-bomb','hide-and-seek'):
                        tab('游戏规则')
                    expect(page.get_by_role('button',name='编辑规则',exact=True)).to_be_enabled()
                    shot(page,f'{key}-{width}')
                    page.get_by_role('button',name='编辑规则',exact=True).click()
                    drawer = page.locator('.n-drawer')
                    expect(drawer).to_be_visible()
                    numeric = drawer.locator('.n-input-number input:not([disabled])').first
                    value = int(numeric.input_value()) + 1
                    numeric.fill(str(value))
                    numeric.press('Tab')
                    if key == 'memory-assessment':
                        drawer.get_by_role('button',name='新增等级',exact=True).click()
                        drawer.get_by_role('button',name='移除末级',exact=True).click()
                    shot(page,f'{key}-drawer-{width}')
                    before = len(mutations)
                    drawer.get_by_role('button',name='保存规则',exact=True).click()
                    expect(page.locator('.n-drawer')).to_have_count(0)
                    assert len(mutations) == before+1
                    assert mutations[-1]['method'] == 'PATCH'
                    if key == 'memory-assessment':
                        tab('双人对战规则')
                        page.get_by_role('button',name='编辑规则',exact=True).click()
                        drawer = page.locator('.n-drawer')
                        expect(drawer.get_by_text('对战展示（秒）',exact=True)).to_be_visible()
                        assert drawer.get_by_text('单人每日次数',exact=True).count() == 0
                        drawer.get_by_role('button',name='保存规则',exact=True).click()
                        expect(page.locator('.n-drawer')).to_have_count(0)
                        shot(page,f'memory-duel-{width}')
                    checks.append(f'{width}: {key} read + rule drawer PATCH')

                # Library search crosses API page boundaries; desktop tables/mobile cards.
                for key,tab_name,new_button,item_name in [('blame-bomb','事故卡库','新增事故卡','事故卡'),('hide-and-seek','地点库','新增地点','地点')]:
                    goto(key)
                    tab(tab_name)
                    expect(page.get_by_role('button',name=new_button,exact=True)).to_be_enabled()
                    search = page.get_by_role('textbox',name='搜索'+tab_name)
                    search.fill('105')
                    expect(page.get_by_text(('事故卡' if key == 'blame-bomb' else '办公地点')+'105',exact=True)).to_be_visible()
                    search.fill('')
                    shot(page,f'{key}-library-{width}')
                    page.get_by_role('button',name='下一页',exact=True).click()
                    expect(page.get_by_text(('事故卡' if key == 'blame-bomb' else '办公地点')+'011',exact=True)).to_be_visible()
                    page.get_by_role('button',name=new_button,exact=True).click()
                    drawer = page.locator('.n-drawer')
                    drawer.get_by_role('textbox',name='名称',exact=True).fill(f'新增验收{item_name}{width}')
                    if key == 'blame-bomb':
                        drawer.get_by_role('textbox',name='事故描述',exact=True).fill('验收事故说明')
                        drawer.get_by_role('textbox',name='关键词（每行一个）',exact=True).fill('验收\n关键词')
                    drawer.get_by_role('button',name='保存'+item_name,exact=True).click()
                    expect(page.locator('.n-drawer')).to_have_count(0)
                    search.fill(f'新增验收{item_name}{width}')
                    page.get_by_role('button',name='编辑',exact=True).click()
                    drawer = page.locator('.n-drawer')
                    drawer.get_by_role('textbox',name='名称',exact=True).fill(f'更新验收{item_name}{width}')
                    drawer.get_by_role('button',name='保存'+item_name,exact=True).click()
                    expect(page.locator('.n-drawer')).to_have_count(0)
                    search.fill(f'更新验收{item_name}{width}')
                    page.get_by_role('button',name='停用',exact=True).click()
                    expect(page.get_by_role('button',name='启用',exact=True)).to_be_visible()
                    page.get_by_role('button',name='启用',exact=True).click()
                    expect(page.get_by_role('button',name='停用',exact=True)).to_be_visible()
                    page.get_by_role('button',name='删除',exact=True).click()
                    page.get_by_role('button',name='确认删除',exact=True).click()
                    expect(page.get_by_role('button',name='编辑',exact=True)).to_have_count(0)
                    checks.append(f'{width}: {key} global search/page/create/edit/toggle/delete')

                goto('blame-bomb')
                before = len(mutations)
                page.get_by_role('button',name='强制结束并退款',exact=True).click()
                page.get_by_role('button',name='取消',exact=True).click()
                assert len(mutations) == before
                page.get_by_role('button',name='强制结束并退款',exact=True).click()
                page.get_by_role('button',name='确认结束并退款',exact=True).click()
                expect(page.get_by_role('button',name='强制结束并退款',exact=True)).to_be_disabled()
                checks.append(f'{width}: blame end/refund confirmation and cancel')

                goto('never-have-i-ever')
                page.get_by_role('button',name='查看逐轮记录',exact=True).first.click()
                expect(page.get_by_text('我去过海边',exact=True)).to_be_visible()
                shot(page,f'never-history-detail-{width}')
                close_drawer()
                page.get_by_role('button',name='下一页',exact=True).click()
                expect(page.get_by_text('历史群21',exact=False)).to_be_visible()
                checks.append(f'{width}: never history page and round/response details')

                goto('memory-assessment')
                tab('公会赛当前')
                shot(page,f'memory-guild-current-{width}')
                page.get_by_role('button',name='强制结束',exact=True).click()
                page.get_by_role('button',name='确认结束',exact=True).click()
                expect(page.get_by_text('暂无进行中的公会赛',exact=True)).to_be_visible()
                tab('公会赛历史')
                page.get_by_role('button',name='下一页',exact=True).click()
                expect(page.get_by_role('button',name='查看详情',exact=True)).to_have_count(3)
                page.get_by_role('button',name='查看详情',exact=True).first.click()
                expect(page.get_by_text('选手甲 VS 选手乙',exact=True)).to_be_visible()
                shot(page,f'memory-guild-detail-{width}')
                close_drawer()
                checks.append(f'{width}: guild current/force end/history page/series detail')

                goto('star-disk')
                page.get_by_role('button',name='编辑设置',exact=True).click()
                drawer = page.locator('.n-drawer')
                drawer.get_by_role('textbox',name='投票通过公告模板').fill('投票通过：')
                drawer.get_by_role('button',name='{玩家昵称}',exact=True).click()
                expect(drawer.get_by_text('投票通过：示例玩家',exact=True)).to_be_visible()
                shot(page,f'star-settings-{width}')
                drawer.get_by_role('button',name='保存设置',exact=True).click()
                expect(page.locator('.n-drawer')).to_have_count(0)
                tab('星盘内容编辑')
                for label,count in [('四象',4),('二十八星宿',28),('灯色',3)]:
                    page.locator('.n-select[aria-label="星盘分类"]').click()
                    page.locator('.n-base-select-option').filter(has_text=label).last.click()
                    expect(page.get_by_role('button',name='预览编辑',exact=True)).to_have_count(count)
                page.get_by_role('button',name='预览编辑',exact=True).first.click()
                drawer = page.locator('.n-drawer')
                drawer.get_by_role('textbox',name='星盘条目内容').fill(f'验收内容{width}')
                drawer.get_by_role('button',name='预览修改',exact=True).click()
                expect(drawer.get_by_role('button',name='发布到新局',exact=True)).to_be_enabled()
                # Editing invalidates a previously previewed batch.
                drawer.get_by_role('textbox',name='星盘条目内容').fill(f'最终验收内容{width}')
                expect(drawer.get_by_role('button',name='发布到新局',exact=True)).to_be_disabled()
                drawer.get_by_role('button',name='预览修改',exact=True).click()
                expect(drawer.get_by_role('button',name='发布到新局',exact=True)).to_be_enabled()
                shot(page,f'star-content-preview-{width}')
                drawer.get_by_role('button',name='发布到新局',exact=True).click()
                expect(page.locator('.n-drawer')).to_have_count(0)
                tab('Excel 导入与导出')
                for button in ['导出内容','下载模板']:
                    with page.expect_download() as download:
                        page.get_by_role('button',name=button,exact=True).click()
                    assert download.value.suggested_filename.endswith('.xlsx')
                page.get_by_label('选择 Excel 文件',exact=True).set_input_files(dict(name='星盘验收.xlsx',mimeType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',buffer=workbook_bytes))
                state['import_error'] = True
                page.get_by_role('button',name='预览导入',exact=True).click()
                expect(page.get_by_text('星宿 · 第 2 行 · 内容 · 模拟导入内容错误 · 请修正内容',exact=True)).to_be_visible()
                expect(page.get_by_role('button',name='发布到新局',exact=True)).to_be_disabled()
                state['import_error'] = False
                page.get_by_role('button',name='预览导入',exact=True).click()
                expect(page.get_by_role('button',name='发布到新局',exact=True)).to_be_enabled()
                shot(page,f'star-excel-preview-{width}')
                page.get_by_role('button',name='发布到新局',exact=True).click()
                expect(page.get_by_role('heading',name='导入预览与差异',exact=True)).to_have_count(0)
                checks.append(f'{width}: star 3 tabs/settings variables/content kinds/preview invalidation/export/template/raw Excel errors+preview+publish')

                # Each global command opens the V2 detail directly.
                for key,title in titles.items():
                    page.keyboard.press('Control+k')
                    page.locator('.command-input input').fill(title)
                    page.locator('.command-results button').first.click()
                    expect(page).to_have_url(origin+'games/'+key)
                    expect(page.get_by_role('heading',name=title,exact=True)).to_be_visible()
                checks.append(f'{width}: all 12 Ctrl+K commands')

                goto('number-bomb')
                page.get_by_role('button',name='编辑规则',exact=True).click()
                state['conflict'] = True
                page.locator('.n-drawer').get_by_role('button',name='保存规则',exact=True).click()
                expect(page.locator('.n-drawer').get_by_text('版本冲突：',exact=False)).to_be_visible()
                page.locator('.n-drawer').get_by_role('button',name='关闭并刷新规则',exact=True).click()
                expect(page.locator('.n-drawer')).to_have_count(0)
                state['fail_read'] = '/api/game/number-bomb/settings'
                page.get_by_role('button',name='刷新规则',exact=True).click()
                expect(page.get_by_text('模拟读取失败',exact=True)).to_be_visible()
                state['fail_read'] = None
                page.get_by_role('button',name='刷新规则',exact=True).click()
                expect(page.get_by_text('模拟读取失败',exact=True)).to_have_count(0)
                checks.append(f'{width}: configuration 409 preserved draft + 503 retry')
                page.get_by_role('button',name='切换深色模式',exact=True).click()
                shot(page,f'detail-dark-{width}')
                page.get_by_role('link',name='返回小游戏中心',exact=True).click()
                shot(page,f'hub-dark-{width}')
                context.close()
            browser.close()
        assert not unknown, unknown
        assert not errors, errors
        assert not console_errors, console_errors
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        report = dict(checks=checks,metrics=metrics,mutations=mutations,requests=counts,page_errors=errors,console_errors=console_errors,unknown=unknown)
        (output / 'metrics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(checks_passed=len(checks),screenshots=len(metrics),mutations=len(mutations),page_errors=len(errors),console_errors=len(console_errors),report=str(output / 'metrics.json')),ensure_ascii=False))


if __name__ == '__main__':
    main()
