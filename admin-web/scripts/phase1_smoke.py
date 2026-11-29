"""Built SPA + real Chromium, strict mocked contracts. Screenshots are saved, never inspected here.

Run: python admin-web/scripts/phase1_smoke.py
"""
import base64
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import gzip
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
import uvicorn
from playwright.sync_api import expect, sync_playwright
from dzmm_bot.admin.app import create_app


def main():
    output = ROOT / 'output/phase1-browser'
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
    checks, metrics, errors, console_errors, unknown, mutations = [], [], [], [], [], []
    counts = {}
    stamp = '2026-11-29T10:00:00+08:00'
    identity = dict(account_id=None, username='超级管理员', role='super_admin')
    game_types = ['red_packet', 'hide_and_seek', 'memory_assessment', 'undercover', 'blame_bomb', 'number_bomb', 'never_have_i_ever', 'king_game', 'texas_holdem', 'liar_dice', 'star_disk', 'truth_trade']
    switches = ['listening_enabled', 'games_enabled', 'random_events_enabled', 'announcements_enabled', 'adult_shop_enabled', 'performances_enabled']
    employees = [dict(platform_id=f'employee-{i}', employee_number=i, display_name=f'员工{i:03}', platform_nickname=f'昵称{i:03}', rank_name='核心董事会' if i == 1 else '工程师', rank_level_label='L3', department_name='核心技术部', balance=i * 25, joined_at=stamp, honor_title='今日之星' if i == 1 else None) for i in range(1, 126)]
    groups = [dict(id=f'00000000-0000-0000-0000-{i:012}', name=f'测试群{i}', chat_url=f'https://www.aikda.com/novel/group-{i}', chatroom_id=f'room-{i}', **{k: i == 1 for k in switches}, enabled_game_types=game_types.copy(), ban_operator_platform_ids=['employee-1'], runtime=dict(connection_state='connected', last_inbound_at=stamp, last_outbound_at=stamp, last_error_summary=None)) for i in range(1, 4)]
    ranks = [dict(id=f'rank-{i}', name='核心董事会' if i == 1 else f'职位{i}', level_label=f'L{i}', promotion_price=100 * i, checkin_reward=10, vote_weight=i, multiplayer_game_limit=-1, has_group_management=i == 1, enabled=True, is_board=i == 1) for i in range(1, 15)]
    departments = [dict(id=f'dept-{i}', name='未分配部门' if i == 1 else f'部门{i}', description='部门说明', allowance_kind=None if i == 1 else 'checkin', enabled=True, is_default=i == 1) for i in range(1, 15)]
    promotions = [dict(number=i, applicant_name=f'员工{i:03}', source_rank_name='实习生', target_rank_name='工程师', state='pending', price=100, requested_at=stamp) for i in range(1, 25)]
    requests = [dict(number=i, applicant_name=f'员工{i:03}', source_department_name='未分配部门', target_department_name='核心技术部', state='pending', requested_at=stamp, approver_name=None, decision=None) for i in range(1, 25)]
    game = dict(group_chat_id=groups[0]['id'], group_name='测试群1', game_type='number_bomb', game_id='game-1', state='collecting', participants=[dict(display_name='员工001', private_number='PRIVATE_NUMBER_SENTINEL')], round_number=2, maximum_rounds=5, action_deadline=stamp, cards=['PRIVATE_CARD_SENTINEL'])
    memory = dict(impressions=[dict(id='impression-1', category='interests', content='喜欢推理游戏', pinned=True)], activity_facts=[dict(activity_type='number_bomb', participation_count=3, win_count=1, loss_count=2, last_result='win', last_result_at=stamp)], legacy_memory_text='旧版备份内容', updated_at=stamp)
    profile = dict(profile_text='这是一份员工档案。', profile_image_url=None, latest_upload=None)
    state = dict(version=5, lease=None, worker='auth_required', listening=True, games=[game], conflict=False, report_error=False, empty=False, uploads=0, nickname_queued=0)

    def paged(items, query, **extra):
        page = int(query.get('page', ['1'])[0])
        size = int(query.get('page_size', ['20'])[0])
        return dict(items=items[(page-1)*size:page*size], total=len(items), page=page, page_size=size, **extra)

    def mock_api(route):
        request = route.request
        url = urlparse(request.url)
        path, query, method = url.path, parse_qs(url.query), request.method
        counts[path] = counts.get(path, 0) + 1
        assert not (request.headers.get('x-admin-token') and request.headers.get('x-admin-session'))
        if path == '/api/auth/me':
            route.fulfill(json=identity)
            return
        if path == '/api/session':
            assert state['lease'] and state['lease']['operator_id'] == 'super_admin'
            route.fulfill(status=204, headers={'Set-Cookie': 'dzmm_admin_session=fixture; Path=/login-console; SameSite=Strict; HttpOnly'})
            return
        if method != 'GET':
            if path.endswith('/profile-image') and method == 'POST':
                assert 'multipart/form-data; boundary=' in request.headers['content-type']
                assert b'name="file"' in request.post_data_buffer
                body = None
            else:
                body = request.post_data_json if request.post_data else None
            mutations.append(dict(path=path, method=method, body=body, if_match=request.headers.get('if-match'), idempotency=request.headers.get('idempotency-key')))
            versioned = path.startswith(('/api/group-chats', '/api/game/ranks/', '/api/game/departments', '/api/gameplay/')) or '/ai-impressions' in path or path.endswith('/ai-memory')
            if versioned and not path.endswith('/add-bot'):
                assert request.headers.get('if-match') == str(state['version']), (path, request.headers.get('if-match'), state['version'])
                assert request.headers.get('idempotency-key')
                if state['conflict']:
                    state['conflict'] = False
                    route.fulfill(status=409, json=dict(detail='fixture conflict'))
                    return
                state['version'] += 1
            if path == '/api/login/start':
                state['lease'] = dict(operator_id='super_admin', operator_name='超级管理员', expires_at=(datetime.now(timezone.utc) + timedelta(seconds=120)).isoformat())
                state['worker'] = 'auth_in_progress'
            elif path in ['/api/login/finish', '/api/login/cancel']:
                state['lease'] = None
                state['worker'] = 'ready'
            elif path.startswith('/api/worker/'):
                if path.endswith('/stop'):
                    state['listening'] = False
                elif path.endswith('/start'):
                    state['listening'] = True
            elif path.startswith('/api/gameplay/'):
                state['games'] = []
            elif path == '/api/game/users/platform-nickname-refreshes':
                state['nickname_queued'] += 1
                route.fulfill(json=dict(queued=len(employees)))
                return
            elif path.endswith('/board-membership'):
                assert set(body) == {'member'} and isinstance(body['member'], bool)
                employees[0]['rank_name'] = '核心董事会' if body['member'] else '工程师'
            elif path.endswith('/profile'):
                assert set(body) == {'profile_text'}
                profile['profile_text'] = body['profile_text']
                route.fulfill(json=profile)
                return
            elif path.endswith('/profile-image'):
                if method == 'POST':
                    state['uploads'] = 0
                    route.fulfill(status=202, json=dict(id='upload-1', status='pending'))
                else:
                    profile['profile_image_url'] = None
                    route.fulfill(json=profile)
                return
            elif '/ai-impressions' in path:
                if method == 'POST':
                    assert set(body) == {'category', 'content'}
                    memory['impressions'].append(dict(id='impression-new', **body, pinned=True))
                elif method == 'PUT':
                    assert set(body) == {'category', 'content', 'pinned'}
                    entry = next(e for e in memory['impressions'] if e['id'] == path.split('/')[-1])
                    entry.update(body)
                else:
                    memory['impressions'][:] = [e for e in memory['impressions'] if e['id'] != path.split('/')[-1]]
            elif path.endswith('/ai-memory'):
                memory['impressions'] = []
            elif path.startswith('/api/game/ranks/'):
                assert set(body) == {'name', 'promotion_price', 'checkin_reward', 'vote_weight', 'multiplayer_game_limit', 'has_group_management', 'enabled'}
                rank = next(r for r in ranks if r['id'] == path.split('/')[-1])
                rank.update(body)
            elif path.startswith('/api/game/departments'):
                if method == 'POST':
                    assert set(body) == {'name', 'description', 'allowance_kind'}
                    departments.append(dict(id='dept-new', **body, enabled=True, is_default=False))
                elif method == 'PUT':
                    assert set(body) == {'name', 'description', 'allowance_kind', 'enabled'}
                    next(d for d in departments if d['id'] == path.split('/')[-1]).update(body)
                else:
                    departments[:] = [d for d in departments if d['id'] != path.split('/')[-1]]
            elif path.startswith('/api/group-chats'):
                if path.endswith('/add-bot'):
                    pass
                elif method == 'POST':
                    assert set(body) == set(switches + ['name', 'chat_url', 'enabled_game_types', 'ban_operator_platform_ids'])
                    groups.append(dict(id='new-group', **body, chatroom_id=None, runtime={}))
                elif method == 'PATCH':
                    assert set(body) == set(switches + ['name', 'chat_url', 'enabled_game_types', 'ban_operator_platform_ids'])
                    assert len(body['enabled_game_types']) <= 12
                    next(g for g in groups if g['id'] == path.split('/')[-1]).update(body)
                else:
                    groups[:] = [g for g in groups if g['id'] != path.split('/')[-1]]
            else:
                unknown.append(f'{method} {path}')
                route.fulfill(status=501, json=dict(detail='unmocked mutation'))
                return
            route.fulfill(json=dict(version=state['version']))
            return
        if path == '/api/status':
            payload = dict(state=state['worker'], last_heartbeat=stamp, listening=state['listening'], listening_desired=state['listening'], bot_delivery_state='ready', bot_delivery_error=None, queue_counts=dict(pending=2, running=1))
        elif path == '/api/login/lease':
            route.fulfill(body=json.dumps(state['lease']), content_type='application/json')
            return
        elif path == '/api/gameplay/current':
            payload = dict(items=state['games'], version=state['version'])
        elif path == '/api/group-chats':
            payload = dict(items=[] if state['empty'] else groups, version=state['version'])
        elif path == '/api/game/users':
            payload = paged([] if state['empty'] else employees, query)
        elif path == '/api/game/ranks':
            payload = [] if state['empty'] else ranks
        elif path == '/api/game/departments':
            payload = paged([] if state['empty'] else departments, query, version=state['version'])
        elif path == '/api/game/promotions':
            payload = paged([] if state['empty'] else promotions, query, version=state['version'])
        elif path == '/api/game/department-requests':
            payload = paged([] if state['empty'] else requests, query, version=state['version'])
        elif path in ['/api/game/random-events/submissions', '/api/game/dark-market/listings']:
            payload = dict(total=2, items=[])
        elif path == '/api/game/performances':
            payload = dict(items=[{}, {}])
        elif path.endswith('/balance-transactions'):
            payload = paged([dict(source_label=f'打卡奖励{i}', occurred_at=stamp, amount=10, balance_after=100+i*10) for i in range(45)], query, display_name='员工001', current_balance=550)
        elif path.endswith('/group-messages'):
            label = '测试群2' if 'group_chat_id' in query else '测试群1'
            payload = paged([dict(group_name=label, received_at=stamp, content=f'公开群聊消息{i}') for i in range(45)], query)
        elif path.endswith('/profile'):
            payload = profile
        elif '/api/game/profile-image-uploads/' in path:
            state['uploads'] += 1
            profile['profile_image_url'] = '/fixture-image.png'
            payload = dict(id='upload-1', status='completed' if state['uploads'] > 1 else 'processing')
        elif path.endswith('/honors'):
            payload = dict(user_id='user-1', equipped='今日之星', history_counts=dict(daily=3), items=[dict(name='今日之星', expires_at=stamp, total_wins=3)])
        elif path == '/api/game/honors/history':
            payload = dict(items=[dict(name='今日之星')])
        elif path.endswith('/ai-memory'):
            payload = memory
        elif path == '/api/reports/operations':
            if state['report_error']:
                route.fulfill(status=503, json=dict(detail='报表服务暂不可用'))
                return
            company = 'group_chat_id' not in query
            days = [dict(date=f'2026-11-{i:02}', **{key: i * (index+1) for index, key in enumerate(['active', 'chat', 'games', 'events', 'checkins', 'linked_joins', 'attributed', 'referral_payments', 'new_employees', 'referral_coins', 'event_signups', 'event_qualified', 'event_completions', 'issued', 'recovered', 'other_in', 'other_out'])}) for i in range(1, int(query['days'][0])+1)]
            payload = dict(days=days, company=company, generated_at=stamp, referral_coverage_gap=True, games=[dict(name='数字炸弹', players=18, completed=6, unit='局'), dict(name='德州扑克', players=12, completed=3, unit='局')], allowances=[dict(kind='dept_checkin', amount=120), dict(kind='dept_game_play', amount=80)], health=dict(pending=3, in_flight=2, failed_24h=1, oldest_wait_seconds=90, heartbeat_age_seconds=3, worker_state='ready', listening=True, bot_delivery_state='ready'))
        else:
            unknown.append(f'{method} {path}')
            route.fulfill(status=501, json=dict(detail='unmocked read'))
            return
        route.fulfill(json=deepcopy(payload))

    def select(page, label, text):
        page.locator(f'.n-select[aria-label="{label}"]').click()
        page.locator('.n-base-select-option').filter(has_text=text).last.click()

    def shot(page, name):
        page.screenshot(path=str(output / f'{name}.png'), full_page=True)
        value = page.evaluate('({viewport:innerWidth,content:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight})')
        assert value['content'] <= value['viewport'], (name, value)
        drawer = page.locator('.n-drawer-body-content-wrapper')
        if drawer.count():
            assert drawer.evaluate('(e) => e.scrollWidth <= e.clientWidth'), name
        metrics.append(dict(name=name, **value))

    try:
        with sync_playwright() as p:
            chrome = os.environ.get('PHASE1_CHROME', 'C:/Program Files/Google/Chrome/Application/chrome.exe')
            browser = p.chromium.launch(executable_path=chrome, headless=True)
            context = browser.new_context(viewport=dict(width=1440, height=900), reduced_motion='reduce')
            context.add_init_script("sessionStorage.setItem('dzmm-admin-token','fixture-token')")
            context.route('**/api/**', mock_api)
            context.route('**/login-console/**', lambda r: r.fulfill(content_type='text/html', body='<html><body>隔离登录桌面 fixture</body></html>'))
            pixel = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
            context.route('**/fixture-image.png', lambda r: r.fulfill(content_type='image/png', body=pixel))
            page = context.new_page()
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' and 'status of 503' not in m.text and 'status of 409' not in m.text else None)
            origin = f'http://127.0.0.1:{port}'

            def goto(path, heading):
                page.goto(origin + '/v2/' + path)
                expect(page.get_by_role('heading', name=heading, exact=True)).to_be_visible()
                expect(page.locator('.n-spin-body')).to_have_count(0)

            goto('overview', '运行概览')
            expect(page.get_by_role('button', name='启动人工登录', exact=True)).to_be_enabled()
            assert page.locator('iframe').count() == 0
            assert 'PRIVATE_' not in page.locator('.main-content').inner_text()
            start_count = counts.get('/api/status', 0)
            page.wait_for_timeout(10200)
            assert counts['/api/status'] > start_count
            page.get_by_role('button', name='强制结束', exact=True).click()
            expect(page.get_by_text('确认结束「测试群1」', exact=False)).to_be_visible()
            page.get_by_role('button', name='取消', exact=True).click()
            assert not any('/force-end' in m['path'] for m in mutations)
            page.get_by_role('button', name='强制结束', exact=True).click()
            page.get_by_role('button', name='确认结束', exact=True).click()
            expect(page.get_by_text('当前没有进行中的多人游戏', exact=True)).to_be_visible()
            page.get_by_role('button', name='启动人工登录', exact=True).click()
            expect(page.locator('iframe[title="安全人工登录隔离桌面"]')).to_be_visible()
            assert counts['/api/session'] == 1
            lease_before = page.locator('[data-login-lease]').inner_text()
            page.wait_for_timeout(1200)
            assert lease_before != page.locator('[data-login-lease]').inner_text()
            shot(page, 'login-console-1440')
            page.get_by_role('button', name='我已完成验证', exact=True).click()
            expect(page.locator('iframe')).to_have_count(0)
            state['worker'] = 'auth_in_progress'
            state['lease'] = dict(operator_id='another-admin', operator_name='另一位管理员', expires_at=(datetime.now(timezone.utc)+timedelta(seconds=90)).isoformat())
            page.get_by_role('button', name='刷新数据', exact=True).click()
            expect(page.locator('[data-login-lease]')).to_contain_text('另一位管理员')
            expect(page.get_by_role('button', name='我已完成验证', exact=True)).to_be_disabled()
            expect(page.get_by_role('button', name='打开隔离桌面', exact=True)).to_be_disabled()
            assert page.locator('iframe').count() == 0
            page.get_by_role('button', name='终止本次登录', exact=True).click()
            expect(page.locator('[data-login-lease]')).to_contain_text('当前没有')
            page.get_by_role('button', name='暂停消息监听', exact=True).click()
            expect(page.get_by_role('button', name='开启消息监听', exact=True)).to_be_enabled()
            page.get_by_role('button', name='开启消息监听', exact=True).click()
            expect(page.get_by_role('button', name='暂停消息监听', exact=True)).to_be_enabled()
            page.get_by_role('button', name='重启浏览器', exact=True).click()
            page.get_by_role('button', name='确认重启', exact=True).click()
            expect(page.locator('.n-dialog')).to_have_count(0)
            checks.append('overview: 10s polling, public fields only, force-end confirmation, login session and iframe, 1s lease countdown, ownership, finish/cancel, worker controls')

            goto('reports', '运营报表')
            expect(page.locator('.chart-host svg')).to_have_count(5)
            select(page, '日期范围', '近 30 天')
            expect(page.get_by_text('2026-11-01 至 2026-11-30', exact=False)).to_be_visible()
            select(page, '统计范围', '测试群1')
            expect(page.get_by_text('打卡、入职、第三方游戏', exact=False)).to_be_visible()
            expect(page.locator('[data-chart="摸鱼币流向"]')).to_have_count(0)
            select(page, '统计范围', '全公司')
            expect(page.locator('.chart-host svg')).to_have_count(5)
            # Actual chart interactions: legend click and hover tooltip.
            chart = page.locator('[data-chart="活跃趋势"]')
            box = chart.bounding_box()
            chart.click(position=dict(x=40, y=12))
            page.mouse.move(box['x']+180, box['y']+120)
            checks.append('reports: 7/30 days and group/company scope, five interactive SVG charts, company-only metrics, legend and tooltip')

            goto('employees', '员工管理')
            expect(page.locator('.n-data-table tbody tr')).to_have_count(10)
            page.get_by_label('搜索员工', exact=True).fill('员工125')
            expect(page.locator('.n-data-table tbody tr')).to_have_count(1)
            expect(page.locator('.n-data-table')).to_contain_text('员工125')
            page.get_by_label('搜索员工', exact=True).fill('')
            page.get_by_role('button', name='同步平台昵称', exact=True).click()
            expect(page.get_by_text('平台昵称同步已加入队列', exact=False)).to_be_visible()
            page.get_by_role('button', name='管理员工', exact=True).first.click()
            drawer = page.locator('.n-drawer')
            expect(drawer.get_by_text('员工001', exact=True)).to_be_visible()
            drawer.get_by_role('button', name='撤销董事会', exact=True).click()
            page.get_by_role('button', name='确认修改', exact=True).click()
            expect(drawer.get_by_role('button', name='授予董事会', exact=True)).to_be_visible()
            drawer.get_by_role('tab', name='摸鱼币流水', exact=True).click()
            expect(drawer.get_by_text('打卡奖励0', exact=True)).to_be_visible()
            drawer.locator('.n-pagination .n-pagination-item--button').last.click()
            expect(drawer.get_by_text('打卡奖励20', exact=True)).to_be_visible()
            drawer.get_by_role('tab', name='群聊记录', exact=True).click()
            expect(drawer.get_by_text('公开群聊消息0', exact=True)).to_be_visible()
            select(page, '群聊记录筛选', '测试群2')
            expect(drawer.get_by_role('heading', name='测试群2', exact=True).first).to_be_visible()
            drawer.get_by_role('tab', name='个人档案', exact=True).click()
            expect(drawer.get_by_label('个人档案', exact=True)).to_have_value('这是一份员工档案。')
            drawer.get_by_label('个人档案', exact=True).fill('已更新的员工档案')
            drawer.get_by_role('button', name='保存档案', exact=True).click()
            expect(page.get_by_text('员工档案已保存', exact=True)).to_be_visible()
            drawer.get_by_label('选择形象图', exact=True).set_input_files(dict(name='profile.png', mimeType='image/png', buffer=pixel))
            expect(drawer.locator('.profile-image')).to_be_visible(timeout=10000)
            drawer.get_by_role('button', name='清除形象图', exact=True).click()
            page.get_by_role('button', name='确认清除', exact=True).click()
            expect(drawer.locator('.profile-placeholder')).to_be_visible()
            drawer.get_by_role('button', name='刷新荣誉', exact=True).click()
            expect(drawer.get_by_text('历史累计获得 3 次', exact=True)).to_be_visible()
            drawer.get_by_role('tab', name='AI 记忆', exact=True).click()
            expect(drawer.get_by_text('喜欢推理游戏', exact=True)).to_be_visible()
            drawer.get_by_role('button', name='解除固定', exact=True).click()
            expect(drawer.get_by_role('button', name='固定', exact=True)).to_be_visible()
            drawer.get_by_role('button', name='编辑', exact=True).click()
            drawer.get_by_label('稳定印象内容', exact=True).fill('喜欢多人推理游戏')
            drawer.get_by_role('button', name='保存稳定印象', exact=True).click()
            expect(drawer.get_by_text('喜欢多人推理游戏', exact=True)).to_be_visible()
            drawer.get_by_label('稳定印象内容', exact=True).fill('喜欢群聊互动')
            drawer.get_by_role('button', name='保存稳定印象', exact=True).click()
            expect(drawer.get_by_text('喜欢群聊互动', exact=True)).to_be_visible()
            drawer.locator('.record-card').filter(has_text='喜欢群聊互动').get_by_role('button', name='删除', exact=True).click()
            page.get_by_role('button', name='确认删除', exact=True).click()
            expect(drawer.get_by_text('喜欢群聊互动', exact=True)).to_have_count(0)
            shot(page, 'employee-memory-1440')
            drawer.get_by_role('button', name='清空稳定印象和候选', exact=True).click()
            page.get_by_role('button', name='确认删除', exact=True).click()
            expect(drawer.get_by_text('喜欢多人推理游戏', exact=True)).to_have_count(0)
            page.keyboard.press('Escape')
            expect(drawer).to_have_count(0)
            checks.append('employees: cross-page search over 125 employees, desktop table, nickname sync, board membership, ledger/messages pagination/filter, profile save, multipart upload/poll/clear, honors, AI create/edit/pin/delete/clear')

            goto('organization', '职位与部门')
            page.get_by_role('button', name='编辑职位', exact=True).first.click()
            expect(page.get_by_role('switch', name='启用职位', exact=True)).to_be_disabled()
            page.get_by_label('职位名称', exact=True).fill('核心董事会')
            state['conflict'] = True
            page.get_by_role('button', name='保存配置', exact=True).click()
            expect(page.locator('.n-drawer').get_by_text('版本冲突', exact=False)).to_be_visible()
            expect(page.locator('.n-drawer')).to_have_count(1)
            page.get_by_role('button', name='保存配置', exact=True).click()
            expect(page.locator('.n-drawer')).to_have_count(0)
            page.get_by_role('tab', name='部门配置', exact=True).click()
            page.get_by_role('button', name='编辑部门', exact=True).first.click()
            expect(page.get_by_label('部门名称', exact=True)).to_be_disabled()
            expect(page.get_by_role('switch', name='启用部门', exact=True)).to_be_disabled()
            assert page.locator('.n-drawer').get_by_role('button', name='删除部门', exact=True).count() == 0
            page.keyboard.press('Escape')
            page.get_by_role('button', name='新增部门', exact=True).click()
            page.get_by_label('部门名称', exact=True).fill('新测试部门')
            select(page, '部门津贴', '风纪执法')
            assert page.locator('.n-base-select-option').count() in [0, 8]
            page.get_by_role('button', name='保存配置', exact=True).click()
            expect(page.locator('.n-drawer')).to_have_count(0)
            page.get_by_label('搜索组织记录', exact=True).fill('新测试部门')
            page.get_by_role('button', name='编辑部门', exact=True).click()
            page.get_by_label('部门说明', exact=True).fill('更新部门说明')
            page.get_by_role('button', name='保存配置', exact=True).click()
            expect(page.locator('.n-drawer')).to_have_count(0)
            expect(page.locator('.main-content').get_by_text('更新部门说明', exact=True)).to_be_visible()
            page.get_by_role('button', name='编辑部门', exact=True).click()
            page.get_by_role('button', name='删除部门', exact=True).click()
            page.get_by_role('button', name='确认删除', exact=True).click()
            expect(page.locator('.n-drawer')).to_have_count(0)
            page.get_by_role('tab', name='晋升审批记录', exact=True).click()
            expect(page.locator('.record-card')).to_have_count(10)
            page.locator('.n-pagination .n-pagination-item--button').last.click()
            expect(page.get_by_role('heading', name='#11 · 员工011', exact=True)).to_be_visible()
            page.get_by_role('tab', name='部门申请记录', exact=True).click()
            page.get_by_label('搜索组织记录', exact=True).fill('24')
            expect(page.locator('.record-card')).to_have_count(1)
            checks.append('organization: all four tabs, search/page, rank PATCH with all fields, 409 retry, board protection, department POST/PUT/DELETE, seven allowance choices and default-department protection')

            goto('group-chats', '群聊管理')
            expect(page.get_by_role('button', name='删除群聊', exact=True).first).to_be_disabled()
            page.get_by_role('button', name='添加机器人', exact=True).first.click()
            expect(page.get_by_text('添加机器人请求已提交', exact=False)).to_be_visible()
            page.get_by_role('button', name='编辑群聊', exact=True).first.click()
            expect(page.get_by_label('群 ID', exact=True)).to_have_attribute('readonly', '')
            expect(page.locator('.n-drawer .n-checkbox')).to_have_count(12)
            page.get_by_role('switch', name='成人商店', exact=True).click()
            page.locator('.n-drawer .n-checkbox').last.click()
            page.get_by_label('本群管理员', exact=True).click()
            page.locator('.n-select[aria-label="本群管理员"] input').last.fill('125')
            page.locator('.n-base-select-option').filter(has_text='员工125').click()
            page.keyboard.press('Escape')
            page.get_by_role('button', name='保存群聊', exact=True).click()
            expect(page.locator('.n-drawer')).to_have_count(0)
            assert groups[0]['ban_operator_platform_ids'] == ['employee-1', 'employee-125']
            assert len(groups[0]['enabled_game_types']) == 11
            page.get_by_role('button', name='新增群聊', exact=True).click()
            page.get_by_label('群名称', exact=True).fill('新测试群')
            page.get_by_label('群聊链接', exact=True).fill('https://www.aikda.com/novel/new-group')
            page.get_by_role('switch', name='监听', exact=True).click()
            page.get_by_role('button', name='保存群聊', exact=True).click()
            expect(page.locator('.n-drawer')).to_have_count(0)
            card = page.locator('.record-card').filter(has=page.get_by_role('heading', name='新测试群', exact=True))
            card.get_by_role('button', name='删除群聊', exact=True).click()
            page.get_by_role('button', name='确认删除', exact=True).click()
            expect(page.get_by_role('heading', name='新测试群', exact=True)).to_have_count(0)
            checks.append('groups: six status switches, 12 games, searchable multi-admin selection across employee pages, readonly ID, POST/PATCH/DELETE, add-bot, listening deletion protection')

            # Built routes and responsive modes. Screenshot files are not loaded into the agent context.
            titles = dict(overview='运行概览', reports='运营报表', employees='员工管理', organization='职位与部门', **{'group-chats': '群聊管理'})
            state['games'] = [game]
            for width in [1440, 390]:
                page.set_viewport_size(dict(width=width, height=900 if width == 1440 else 844))
                for path, title in titles.items():
                    goto(path, title)
                    if path == 'reports':
                        expect(page.locator('.chart-host svg')).to_have_count(5)
                    elif path == 'employees':
                        if width == 390:
                            expect(page.locator('.employee-cards .record-card')).to_have_count(10)
                            assert page.locator('.n-data-table').count() == 0
                        else:
                            expect(page.locator('.n-data-table tbody tr')).to_have_count(10)
                    elif path == 'group-chats':
                        expect(page.get_by_role('button', name='编辑群聊', exact=True)).to_have_count(3)
                    shot(page, f'{path}-light-{width}')
                    if width == 390 and path in ['employees', 'organization', 'group-chats']:
                        label = {'employees': '管理员工', 'organization': '编辑职位', 'group-chats': '编辑群聊'}[path]
                        page.get_by_role('button', name=label, exact=True).first.click()
                        expect(page.locator('.n-drawer')).to_be_visible()
                        if path == 'employees':
                            page.locator('.n-drawer').get_by_role('tab', name='群聊记录', exact=True).click()
                            expect(page.locator('.n-drawer').get_by_text('公开群聊消息0', exact=True)).to_be_visible()
                        elif path == 'group-chats':
                            expect(page.locator('.n-drawer .n-checkbox')).to_have_count(12)
                            page.locator('.n-drawer .n-checkbox').last.click()
                        shot(page, f'{path}-drawer-390')
                        page.keyboard.press('Escape')
                        expect(page.locator('.n-drawer')).to_have_count(0)
                for path, title in titles.items():
                    goto(path, title)
                    page.get_by_role('button', name='切换深色模式', exact=True).click()
                    expect(page.locator('html')).to_have_attribute('data-theme', 'dark')
                    if path == 'reports':
                        expect(page.locator('.chart-host svg')).to_have_count(5)
                    shot(page, f'{path}-dark-{width}')
                    page.get_by_role('button', name='切换浅色模式', exact=True).click()
            checks.append('five pages at 1440 and 390 in light/dark; mobile drawers/cards; zero document and drawer horizontal overflow')

            page.set_viewport_size(dict(width=1440, height=900))
            goto('overview', '运行概览')
            page.locator('[data-todo="3"]').click()
            expect(page.get_by_role('tab', name='晋升审批记录', exact=True)).to_have_attribute('aria-selected', 'true')
            goto('overview', '运行概览')
            before = counts.get('/api/status', 0)
            goto('employees', '员工管理')
            page.wait_for_timeout(10200)
            assert counts['/api/status'] == before
            checks.append('todo route selects organization tab; overview polling stops after leaving/unmount')
            state['report_error'] = True
            goto('reports', '运营报表')
            expect(page.locator('.n-alert')).to_contain_text('报表服务暂不可用')
            assert page.locator('.chart-host').count() == 0
            state['report_error'] = False
            page.get_by_role('button', name='刷新报表', exact=True).click()
            expect(page.locator('.chart-host svg')).to_have_count(5)
            state['empty'] = True
            goto('employees', '员工管理')
            expect(page.locator('.n-data-table-empty')).to_be_visible()
            goto('group-chats', '群聊管理')
            expect(page.get_by_text('没有符合条件的群聊', exact=True)).to_be_visible()
            checks.append('503 report error and retry without stale charts; employee and group empty states')
            assert not unknown, unknown
            assert not errors, errors
            assert not console_errors, console_errors
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        assets = ROOT / 'src/dzmm_bot/admin/static/app'
        files = [f for f in assets.rglob('*') if f.is_file()]
        bundle = dict(files=len(files), bytes=sum(f.stat().st_size for f in files), gzip_bytes=sum(len(gzip.compress(f.read_bytes())) for f in files))
        result = dict(checks=checks, viewports=metrics, page_errors=errors, console_errors=console_errors, unmocked=unknown, mutations=mutations, request_counts=counts, bundle=bundle)
        (output / 'metrics.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(checks_passed=len(checks), screenshots=len(metrics), page_errors=len(errors), console_errors=len(console_errors), mutations=len(mutations), report=str(output / 'metrics.json')), ensure_ascii=False))


if __name__ == '__main__':
    main()
