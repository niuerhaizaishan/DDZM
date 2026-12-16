from dataclasses import dataclass, field
from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
import subprocess
import os


def test_qq_bridge_configuration_is_super_admin_only(client, core, admin_repository, monkeypatch):
    calls = []
    monkeypatch.setattr(core, "qq_bridge_settings", lambda: {"available": True}, raising=False)
    monkeypatch.setattr(core, "update_qq_bridge_settings", lambda body: calls.append(body) or body, raising=False)
    path = "/api/qq-bridge"
    assert client.get(path).status_code == 401
    assert client.put(path, json={"enabled": True}).status_code == 401
    admin_repository.create_account("qq-config-reader", "synthetic-admin-password")
    login = client.post("/api/auth/login", json={"username": "qq-config-reader", "password": "synthetic-admin-password"})
    session = {"X-Admin-Session": login.json()["session_token"]}
    assert client.get(path, headers=session).status_code == 403
    assert client.put(path, headers=session, json={"enabled": True}).status_code == 403
    assert calls == []
    super_headers = {"X-Admin-Token": "admin-secret"}
    assert client.get(path, headers=super_headers).json() == {"available": True}
    assert client.put(path, headers=super_headers, json={"enabled": True}).status_code == 200
    assert calls == [{"enabled": True}]

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.websockets import WebSocketDisconnect


def test_command_push_configuration_authorization_version_and_idempotency(client, core, headers, monkeypatch):
    from uuid import uuid4
    calls = []
    def save(command, group_ids):
        calls.append((command, group_ids))
        return {"command": command, "push_group_ids": group_ids}
    monkeypatch.setattr(core, "set_game_command_push_groups", save, raising=False)
    path = "/api/game/command-push-groups"
    body = {"command": "/部门", "push_group_ids": [str(uuid4())]}
    assert client.patch(path, json=body).status_code == 401
    assert client.patch(path, headers={"X-Admin-Token": "admin-secret"}, json=body).status_code == 422
    assert client.patch(path, headers=headers, json={**body, "command": "/余额"}).status_code == 422
    first = client.patch(path, headers=headers, json=body)
    assert first.status_code == 200 and first.json()["version"] == 1
    assert client.patch(path, headers=headers, json=body).json() == first.json()
    assert calls == [(body["command"], body["push_group_ids"])]
    stale = {**headers, "Idempotency-Key": "another-request"}
    assert client.patch(path, headers=stale, json=body).status_code == 409
    assert len(calls) == 1


def test_command_push_configuration_forwards_core_validation_error(client, core, headers, monkeypatch):
    def reject(*args):
        response = httpx.Response(422, json={"detail": "接收群已停用"}, request=httpx.Request("PATCH", "http://core/internal/game/command-push-groups"))
        response.raise_for_status()
    monkeypatch.setattr(core, "set_game_command_push_groups", reject, raising=False)
    result = client.patch("/api/game/command-push-groups", headers=headers, json={"command": "/部门", "push_group_ids": []})
    assert result.status_code == 422 and "接收群已停用" in result.text


def test_texas_brawl_settings_node_render_open_and_save_validation():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed for the Texas settings runtime test")
    script_path = Path(__file__).resolve().parents[2] / "src/dzmm_bot/admin/static/admin.js"
    scenario = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
function section(startMarker, endMarker) {
  const start = source.indexOf(startMarker);
  const end = source.indexOf(endMarker, start);
  assert.ok(start >= 0 && end > start);
  return source.slice(start, end);
}
const nodes = new Map();
function element(selector) {
  if (!nodes.has(selector)) nodes.set(selector, {
    value: '', checked: false, innerHTML: '',
    focus() { this.focused = true; },
  });
  return nodes.get(selector);
}
const modal = {hidden: true, addEventListener(event, fn) { this[event] = fn; }};
const settings = {
  enabled: true, minimum_players: 2, maximum_players: 9,
  minimum_buy_in: 20, maximum_buy_in: 200, daily_start_limit: 1,
  signup_timeout_seconds: 120, action_timeout_seconds: 120,
  small_blind_percent: 5, big_blind_percent: 10, rake_percent: 20,
  brawl_minimum_buy_in: 60, brawl_maximum_buy_in: 240,
  brawl_daily_start_limit: 3, brawl_blind_increase_hands: 7, version: 1,
  deathmatch_daily_start_limit: 1,
  brawl_max_hands: 20,
  brawl_small_blind_percent: 5,
  brawl_big_blind_percent: 10,
  brawl_action_timeout_seconds: 60,
  brawl_timeout_kick_threshold: 3,
  brawl_exit_penalty_percent: 50,

};
const fields = {
  brawl_minimum_buy_in: '#texas-holdem-brawl-minimum-buy-in',
  brawl_maximum_buy_in: '#texas-holdem-brawl-maximum-buy-in',
  brawl_daily_start_limit: '#texas-holdem-brawl-daily-start-limit',
  brawl_blind_increase_hands: '#texas-holdem-brawl-blind-increase-hands',
  deathmatch_daily_start_limit: '#texas-holdem-deathmatch-daily-start-limit',
  brawl_max_hands: '#texas-holdem-brawl-max-hands',
  brawl_small_blind_percent: '#texas-holdem-brawl-small-blind-percent',
  brawl_big_blind_percent: '#texas-holdem-brawl-big-blind-percent',
  brawl_action_timeout_seconds: '#texas-holdem-brawl-action-timeout-seconds',
  brawl_timeout_kick_threshold: '#texas-holdem-brawl-timeout-kick-threshold',
  brawl_exit_penalty_percent: '#texas-holdem-brawl-exit-penalty-percent',

};
const requests = [], results = [];
let loads = 0;
const context = vm.createContext({
  document: {querySelector: element}, texasHoldemSettingsModal: modal,
  texasHoldemSettings: settings, clubEconomySettings: [], configurationVersion: 1,
  loadTexasHoldemSettings: async () => { loads++; return settings; },
  setResult: (...args) => results.push(args),
  configurationHeaders: () => ({'X-Configuration-Version': '1'}),
  runMutation: async (button, label, fn) => fn(),
  requestGame: async (url, options) => {
    requests.push({url, options});
    return {...JSON.parse(options.body), version: 2};
  },
  closeTexasHoldemSettingsModal: () => { modal.hidden = true; },
});
vm.runInContext(section('function renderTexasHoldemSettings(', '\nconst clubEconomyGameNames'), context);
vm.runInContext(section('async function openTexasHoldemSettingsModal(', '\nasync function openClubEconomySettingsModal'), context);
vm.runInContext(section('texasHoldemSettingsModal.addEventListener("click",', '\nclubEconomySettingsModal.addEventListener'), context);
async function save() {
  await modal.click({target: {id: 'save-texas-holdem-settings', closest: () => null}});
}
(async () => {
  context.renderTexasHoldemSettings(settings);
  const html = element('#texas-holdem-settings-card').innerHTML;
  assert.ok(html.includes('1–200') && html.includes('3 次') && html.includes('5 / 10') && html.includes('加注增量至少10') && html.includes('20') && html.includes('60 秒'));
  await context.openTexasHoldemSettingsModal();
  assert.equal(loads, 0);
  assert.equal(modal.hidden, false);
  assert.equal(element('#texas-holdem-minimum-players').focused, true);
  for (const [key, selector] of Object.entries(fields)) assert.equal(Number(element(selector).value), settings[key]);
  context.texasHoldemSettings = null;
  await context.openTexasHoldemSettingsModal();
  assert.equal(loads, 1);
  const invalid = [
    ['brawl_minimum_buy_in', '0'], ['brawl_minimum_buy_in', '241'],
    ['brawl_minimum_buy_in', '60.5'], ['brawl_minimum_buy_in', ''],
    ['brawl_maximum_buy_in', '59'], ['brawl_maximum_buy_in', '100000'],
    ['brawl_maximum_buy_in', 'NaN'], ['brawl_maximum_buy_in', '240.5'],
    ['brawl_daily_start_limit', '0'], ['brawl_daily_start_limit', '101'],
    ['brawl_daily_start_limit', '3.5'],
    ['brawl_blind_increase_hands', '0'], ['brawl_blind_increase_hands', '101'],
    ['brawl_blind_increase_hands', '7.5'],
    ['deathmatch_daily_start_limit','0'], ['deathmatch_daily_start_limit','101'],
    ['brawl_max_hands','101'], ['brawl_max_hands','-1'], ['brawl_small_blind_percent','10'],
    ['brawl_small_blind_percent','0'], ['brawl_small_blind_percent','100'], ['brawl_small_blind_percent','11'], ['brawl_small_blind_percent','5.5'], ['brawl_small_blind_percent','true'], ['brawl_big_blind_percent','5'], ['brawl_big_blind_percent','0'], ['brawl_big_blind_percent','101'], ['brawl_big_blind_percent','false'], ['brawl_action_timeout_seconds','9'],
    ['brawl_timeout_kick_threshold','11'], ['brawl_timeout_kick_threshold',''], ['brawl_exit_penalty_percent','101'],
  ];
  for (const [key, value] of invalid) {
    element(fields[key]).value = value;
    await save();
    assert.equal(requests.length, 0, `${key}=${value} must not be saved`);
    assert.equal(results.at(-1)[1], 'error');
    assert.equal(modal.hidden, false);
    element(fields[key]).value = String(settings[key]);
  }
  for (const valid of [
    {brawl_minimum_buy_in: 70, brawl_maximum_buy_in: 350, brawl_daily_start_limit: 4, brawl_blind_increase_hands: 8,
     deathmatch_daily_start_limit: 9, brawl_max_hands: 25, brawl_small_blind_percent: 6, brawl_big_blind_percent: 12,
     brawl_action_timeout_seconds: 75, brawl_timeout_kick_threshold: 4, brawl_exit_penalty_percent: 60},
    {brawl_minimum_buy_in: 10, brawl_maximum_buy_in: 99999, brawl_daily_start_limit: 100, brawl_blind_increase_hands: 100,
     deathmatch_daily_start_limit: 100, brawl_max_hands: 0, brawl_small_blind_percent: 99, brawl_big_blind_percent: 100,
     brawl_action_timeout_seconds: 10, brawl_timeout_kick_threshold: 0, brawl_exit_penalty_percent: 0},
  ]) {
    for (const [key, value] of Object.entries(valid)) element(fields[key]).value = String(value);
    await save();
    const request = requests.at(-1);
    assert.equal(request.url, '/api/game/texas-holdem/settings');
    assert.equal(request.options.method, 'PATCH');
    assert.equal(request.options.headers['X-Configuration-Version'], '1');
    const payload = JSON.parse(request.options.body);
    for (const [key, value] of Object.entries(valid)) assert.equal(payload[key], value);
    assert.equal(context.configurationVersion, 2);
    assert.equal(modal.hidden, true);
    assert.equal(results.at(-1)[1], 'success');
    assert.ok(element('#texas-holdem-settings-card').innerHTML.includes("1–200"));
    const rendered = element('#texas-holdem-settings-card').innerHTML;
    assert.ok(rendered.includes("5 / 10"));
    assert.ok(rendered.includes(`${valid.brawl_action_timeout_seconds} 秒`));
    assert.ok(rendered.includes(`原始带入 ${valid.brawl_exit_penalty_percent}%`));
    if (valid.brawl_max_hands === 0) assert.ok(rendered.includes('不限'));
    if (valid.brawl_timeout_kick_threshold === 0) {
      assert.ok(rendered.includes('关闭自动踢出'));
      assert.ok(!rendered.includes('关闭 次踢出'));
    } else {
      assert.ok(rendered.includes(`连续 ${valid.brawl_timeout_kick_threshold} 次踢出`));
    }
    await context.openTexasHoldemSettingsModal();
    for (const [key, value] of Object.entries(valid)) assert.equal(Number(element(fields[key]).value), value);
    context.closeTexasHoldemSettingsModal();
  }
  assert.equal(requests.length, 2);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    result = subprocess.run([node, "-e", scenario, str(script_path)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr


def _page(items, page, page_size):
    total = len(items)
    start = (page - 1) * page_size
    return {
        "items": items[start : start + page_size],
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": (total + page_size - 1) // page_size,
    }


def assign_super_login_lease(core):
    core.manual_login_lease = {
        "operator_id": "super_admin",
        "operator_name": "超级管理员",
        "expires_at": "2026-08-05T12:03:00+08:00",
    }


@dataclass
class FakeCore:
    login_state_value: str = "ready"
    bot_delivery_state: str = "unknown"
    bot_delivery_error: str | None = None
    commands: list[str] = field(default_factory=list)
    command_definitions: list[dict] = field(
        default_factory=lambda: [
            {
                "command": "/打卡",
                "description": "每日领取 5 摸鱼币",
                "enabled": True,
                "templates": [
                    {
                        "scenario": "checked_in",
                        "label": "打卡成功",
                        "template": "打卡成功，领取 {打卡奖励} 摸鱼币。",
                        "variables": ["{昵称}", "{余额}", "{打卡奖励}", "{日期}"],
                    }
                ],
            }
        ]
    )
    employees: list[dict] = field(default_factory=list)
    platform_nickname_refresh_requests: int = 0
    random_event_vote_report: dict | None = None
    random_event_vote_closes: list = field(default_factory=list)
    random_event_vote_cancels: int = 0
    balance_ledgers: dict[str, dict] = field(default_factory=dict)
    balance_ledger_requests: list[tuple[str, int, int]] = field(default_factory=list)
    integration_calls: list[tuple[str, object]] = field(default_factory=list)
    employee_group_messages: dict[str, dict] = field(default_factory=dict)
    employee_group_message_requests: list[tuple[str, int, int, str | None]] = field(
        default_factory=list
    )
    items: list[dict] = field(default_factory=list)
    shop_activity: dict = field(
        default_factory=lambda: {
            "purchases": [],
            "uses": [],
            "consents": [],
            "scene_jobs": [],
            "common_states": [],
        }
    )
    template_error: bool = False
    game_settings: dict = field(
        default_factory=lambda: {
            "currency_name": "摸鱼币",
            "onboarding_bonus": 0,
            "checkin_reward": 5,
            "weekly_attendance_reward": 5,
            "season_title_minimum_rank_order": 8,
            "season_title_daily_reward": 5,
            "company_story_novel_url": None,
            "reset_time_label": "北京时间 00:00",
        }
    )
    profile_settings: dict = field(
        default_factory=lambda: {"edit_cost": 10, "shared_labor": 5, "version": 0}
    )
    personal_profiles: dict[str, str] = field(default_factory=dict)
    personal_profile_images: dict[str, str | None] = field(default_factory=dict)
    profile_uploads: dict[str, dict] = field(default_factory=dict)
    last_profile_upload: dict | None = None
    custom_command_uploads: dict[str, dict] = field(default_factory=dict)
    last_custom_command_upload: dict | None = None
    activity_settings: dict = field(
        default_factory=lambda: {
            "rules": [
                {
                    "level": level,
                    "character_threshold": level * 10,
                    "reward": level,
                }
                for level in range(1, 11)
            ],
            "report_times": ["12:00", "16:00", "20:00", "23:59"],
        }
    )
    number_bomb_settings: dict = field(
        default_factory=lambda: {
            "enabled": True,
            "signup_timeout_minutes": 2,
            "reminder_interval_seconds": 15,
        }
    )
    texas_holdem_settings: dict = field(
        default_factory=lambda: {
            "enabled": True,
            "minimum_players": 2,
            "maximum_players": 9,
            "minimum_buy_in": 20,
            "maximum_buy_in": 200,
            "daily_start_limit": 1,
            "brawl_minimum_buy_in": 50,
            "brawl_maximum_buy_in": 200,
            "brawl_daily_start_limit": 1,
            "brawl_blind_increase_hands": 2,
            "deathmatch_daily_start_limit": 1,
            "brawl_max_hands": 20,
            "brawl_small_blind_percent": 5,
            "brawl_big_blind_percent": 10,
            "brawl_action_timeout_seconds": 60,
            "brawl_timeout_kick_threshold": 3,
            "brawl_exit_penalty_percent": 50,

            "signup_timeout_seconds": 120,
            "action_timeout_seconds": 120,
            "small_blind_percent": 5,
            "big_blind_percent": 10,
            "rake_percent": 20,
        }
    )
    club_economy_settings: dict = field(
        default_factory=lambda: {
            "items": [
                {"game": game, "coin_stakes": [5, 10, 20], "rake_percent": 20}
                for game in (
                    "mahjong", "chess", "doudizhu", "drawguess",
                    "texas", "zhajinhua", "blackjack", "niuniu",
                )
            ]
        }
    )

    dark_market_settings: dict = field(
        default_factory=lambda: {
            "enabled": True,
            "announcement_group_id": "00000000-0000-0000-0000-000000000001",
            "duration_hours": 3,
            "fee_percent": 5,
            "disclosure_duration_value": 10,
            "disclosure_duration_unit": "minute",
            "version": 0,
            "rank_limits": [
                {
                    "rank_id": f"00000000-0000-0000-0000-{level:012d}",
                    "rank_name": f"职位 {level}",
                    "level_label": f"LV{level}",
                    "daily_limit": level if level <= 5 else -1,
                }
                for level in range(1, 12)
            ],
        }
    )
    company_lottery_draws: list[dict] = field(default_factory=list)
    company_lottery_deposits: list[dict] = field(default_factory=list)
    company_lottery_settings: dict = field(
        default_factory=lambda: {
            "enabled": True,
            "red_pool": 10,
            "red_count": 4,
            "blue_pool": 6,
            "ticket_price": 2,
            "head_prize": 100,
            "second_prize": 50,
            "third_prize": 15,
            "fourth_prize": 5,
            "fifth_prize": 1,
            "pool_ceiling": 200,
            "pool_seed": 100,
            "per_person_cap": 100,
            "max_tickets_per_day": 5,
            "max_tickets_per_round": 2000,
            "draw_hour": 22,
            "draw_minute": 0,
            "close_offset_minutes": 10,
            "notify_offset_minutes": 5,
            "draft_timeout_minutes": 15,
            "welfare_enabled": True,
            "welfare_per_person": 1,
            "welfare_min_tenure_hours": 0,
            "combinations": 1260,
        }
    )
    company_lottery_overview: dict = field(
        default_factory=lambda: {
            "group_chat_id": "00000000-0000-0000-0000-000000000001",
            "group_name": "主群聊",
            "enabled": True,
            "pool_balance": 100,
            "adjustment_balance": 0,
            "employee_count": 2,
            "current_round_number": 1,
            "rounds": [
                {
                    "round_number": 1,
                    "state": "open",
                    "open_at": "2026-09-14T12:00:00+08:00",
                    "close_at": "2026-09-14T21:50:00+08:00",
                    "draw_at": "2026-09-14T22:00:00+08:00",
                    "drawn_at": None,
                    "tickets_sold": 0,
                    "gross_amount": 0,
                    "winner_count": 0,
                    "payable": 0,
                    "paid_total": 0,
                    "pool_opening": 100,
                    "pool_overflow": 0,
                    "pool_closing": 100,
                    "answer": None,
                    "salt": None,
                }
            ],
            "ledger": [
                {
                    "created_at": "2026-09-14T11:00:00+08:00",
                    "account": "pool",
                    "kind": "deposit",
                    "amount": 100,
                    "balance_after": 100,
                    "round_number": None,
                    "note": "首期启动奖池",
                }
            ],
            "prizes": [],
            "employees": [
                {
                    "display_name": "小明",
                    "tickets": 0,
                    "cost": 0,
                    "prize": 0,
                    "net": 0,
                }
            ],
        }
    )
    dark_market_listings: list[dict] = field(
        default_factory=lambda: [
            {
                "id": "00000000-0000-0000-0000-000000000901",
                "public_number": 1,
                "seller_platform_id": "seller-platform",
                "seller_display_name": "后台卖家",
                "seller_employee_number": 1,
                "buyer_platform_id": None,
                "buyer_display_name": None,
                "buyer_employee_number": None,
                "current_bidder_platform_id": "buyer-platform",
                "current_bidder_display_name": "后台买家",
                "name": "旧怀表",
                "purpose": "查看时间",
                "details": "停在午夜",
                "gender": "private",
                "starting_price": 10,
                "duration_hours_snapshot": 3,
                "fee_percent_snapshot": 5,
                "state": "active",
                "ends_at": "2026-08-24T18:00:00+08:00",
                "final_amount": None,
                "fee_amount": None,
                "receipt_started_at": None,
                "receipt_deadline": None,
                "receipt_resolved_at": None,
                "complaint_requested_at": None,
                "complaint_reviewed_at": None,
                "complaint_reviewed_by": None,
                "complaint_decision": None,
                "created_at": "2026-08-24T15:00:00+08:00",
                "finished_at": None,
                "disclosure_state": None,
                "disclosure_deadline": None,
                "seller_choice": None,
                "buyer_choice": None,
                "bids": [
                    {
                        "id": "00000000-0000-0000-0000-000000000902",
                        "bidder_platform_id": "buyer-platform",
                        "bidder_display_name": "后台买家",
                        "amount": 20,
                        "state": "current",
                        "created_at": "2026-08-24T15:30:00+08:00",
                        "refunded_at": None,
                        "settled_at": None,
                    }
                ],
            }
        ]
    )
    red_packet_settings: dict = field(
        default_factory=lambda: {
            "expiry_minutes": 10,
            "empty_probability_percent": 5,
        }
    )
    red_packet_settings_requests: list[dict] = field(default_factory=list)
    gameplay_current: dict = field(
        default_factory=lambda: {
            "items": [{
                "group_chat_id": "00000000-0000-0000-0000-000000000001",
                "group_name": "主群聊",
                "game_type": "number_bomb",
                "game_id": "00000000-0000-0000-0000-000000000099",
                "state": "collecting",
                "participants": [
                    {"number": 1, "display_name": "甲", "reported": True},
                    {"number": 2, "display_name": "乙", "reported": False},
                ],
                "signup_deadline": None,
                "next_reminder_at": "2026-08-11T12:00:15+08:00",
                "skip_enabled": True,
            }],
        }
    )
    forced_gameplays: list[tuple[str, str, str]] = field(default_factory=list)
    memory_guild_current: dict = field(
        default_factory=lambda: {"item": None}
    )
    memory_guild_history: dict = field(
        default_factory=lambda: {
            "items": [], "total": 0, "page": 1, "page_size": 20
        }
    )
    memory_guild_details: dict[str, dict] = field(default_factory=dict)
    ai_assistant_settings: dict = field(
        default_factory=lambda: {
            "enabled": False,
            "trigger_prefixes": ["@总监事"],
            "persona": "你是摸鱼公司群的美女总监事。",
            "system_prompt": "保持简短。",
            "over_limit_reply": "今日额度已用完。",
            "failure_reply": "总监事暂时无法回复。",
            "max_response_chars": 600,
            "timeout_seconds": 20,
            "quotas": [
                {
                    "rank_id": f"rank-{level}",
                    "rank_name": f"职位 {level}",
                    "rank_level_label": f"LV{level}",
                    "daily_limit": level,
                }
                for level in range(1, 12)
            ],
        }
    )
    ai_player_memories: dict = field(default_factory=dict)
    ai_knowledge_cards: list[dict] = field(default_factory=list)
    random_event_settings: dict = field(
        default_factory=lambda: {
            "schedule_times": ["00:00", "02:00", "10:00", "14:00", "16:00", "20:00"],
            "signup_notice_template": "可选身份：{可选身份}",
            "signup_timeout_minutes": 15,
            "reminder_interval_minutes": 5,
            "signup_allowed_commands": ["/加入", "/退出"],
            "in_progress_allowed_commands": ["/退出"],
            "blocked_message": "当前有随机事件发生，监事不会处理。",
            "submission_enabled": True,
            "submission_draft_timeout_minutes": 30,
            "submission_max_participants": 99,
            "submission_default_target_rounds": 15,
            "submission_default_event_reward": 30,
            "global_completion_reward": 30,
            "submission_approval_reward": 10,
            "tipping_duration_seconds": 120,
        }
    )
    random_event_scenes: list[dict] = field(default_factory=list)
    random_event_submissions: list[dict] = field(default_factory=list)
    today_random_events: list[dict] = field(default_factory=list)
    random_event_history: list[dict] = field(default_factory=list)
    random_event_history_requests: list[tuple] = field(default_factory=list)
    hide_and_seek_settings: dict = field(
        default_factory=lambda: {
            "enabled": True,
            "entry_fee": 1,
            "win_reward": 3,
            "daily_limit": 2,
            "selection_timeout_minutes": 2,
        }
    )
    hide_and_seek_scenes: list[dict] = field(default_factory=list)
    memory_assessment_settings: dict = field(
        default_factory=lambda: {
            "enabled": True,
            "single_daily_limit": 1,
            "single_recall_seconds": 3,
            "single_answer_timeout_seconds": 15,
            "single_decision_timeout_seconds": 15,
            "duel_recall_seconds": 3,
            "duel_difficulty_level": 5,
            "duel_base_pool": 5,
            "duel_wrong_freeze": 1,
            "duel_wrong_limit": 10,
            "duel_signup_timeout_minutes": 2,
            "duel_answer_timeout_minutes": 10,
            "character_set": "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
            "levels": [
                {"level": level, "answer_length": level * 2 + 3, "reward": level}
                for level in range(1, 6)
            ],
        }
    )
    undercover_settings: dict = field(
        default_factory=lambda: {
            "enabled": True,
            "vote_seconds": 120,
            "whiteboard_win_remaining": 3,
            "signup_timeout_minutes": 2,
            "roles": [
                {"player_count": 4, "civilian_count": 3, "undercover_count": 1, "whiteboard_count": 0},
                {"player_count": 5, "civilian_count": 3, "undercover_count": 1, "whiteboard_count": 1},
                {"player_count": 6, "civilian_count": 4, "undercover_count": 1, "whiteboard_count": 1},
                {"player_count": 7, "civilian_count": 4, "undercover_count": 2, "whiteboard_count": 1},
                {"player_count": 8, "civilian_count": 5, "undercover_count": 2, "whiteboard_count": 1},
            ],
        }
    )
    undercover_session: dict = field(
        default_factory=lambda: {
            "state": None,
            "target_player_count": 0,
            "player_count": 0,
            "queued_count": 0,
            "current_vote_round": 0,
            "vote_deadline": None,
        }
    )
    blame_bomb_settings: dict = field(
        default_factory=lambda: {
            "enabled": True,
            "signup_timeout_seconds": 120,
            "turn_timeout_seconds": 30,
            "durations": [
                {
                    "player_count": player_count,
                    "minimum_seconds": player_count * 10,
                    "maximum_seconds": player_count * 20,
                }
                for player_count in range(2, 11)
            ],
        }
    )
    blame_incidents: list[dict] = field(default_factory=list)
    blame_bomb_session: dict = field(
        default_factory=lambda: {
            "state": None,
            "target_player_count": 0,
            "players": [],
            "incident": None,
            "current_holder": None,
            "temperature": None,
        }
    )
    manual_login_lease: dict | None = None
    ai_assistant_settings_request: dict | None = None
    group_chats: list[dict] = field(default_factory=list)
    bot_add_requests: list[str] = field(default_factory=list)
    performance_settings: dict = field(
        default_factory=lambda: {"maximum_duration_minutes": 360}
    )
    performances: list[dict] = field(default_factory=list)
    performance_messages: dict[str, dict] = field(default_factory=dict)

    def status(self):
        return {
            "state": "healthy",
            "last_heartbeat": "2026-08-04T12:00:00Z",
            "listening": True,
            "listening_desired": True,
            "bot_delivery_state": self.bot_delivery_state,
            "bot_delivery_error": self.bot_delivery_error,
            "queue_counts": {"inbound": 2, "outbound": 1},
            "raw_cookies": "must-not-leak",
            "profile_path": "/secret/profile",
        }

    def list_group_chats(self, include_deleted=False):
        if include_deleted:
            return self.group_chats
        return [item for item in self.group_chats if item.get("deleted_at") is None]

    def operations_report(self, days, group_chat_id):
        return {"days": days, "group_chat_id": group_chat_id}

    def create_group_chat(self, group):
        saved = {
            "id": f"00000000-0000-0000-0000-{len(self.group_chats) + 1:012d}",
            **{key: value for key, value in group.items() if key != "now"},
            "chatroom_id": group["chat_url"].split("c=", 1)[1],
            "created_at": group["now"],
            "updated_at": group["now"],
            "deleted_at": None,
            "runtime": None,
        }
        self.group_chats.append(saved)
        return saved

    def update_group_chat(self, group_id, group):
        record = next(item for item in self.group_chats if item["id"] == group_id)
        record.update({key: value for key, value in group.items() if key != "now"})
        record["updated_at"] = group["now"]
        return record

    def delete_group_chat(self, group_id, now):
        record = next(item for item in self.group_chats if item["id"] == group_id)
        record.update(
            {
                "listening_enabled": False,
                "games_enabled": False,
                "random_events_enabled": False,
                "announcements_enabled": False,
                "deleted_at": now,
                "updated_at": now,
            }
        )
        return record

    def add_bot_to_group(self, group_id):
        self.bot_add_requests.append(group_id)
        return {
            "id": "00000000-0000-0000-0000-000000000099",
            "command": f"add_bot:{group_id}",
            "status": "pending",
        }

    def get_performance_settings(self):
        return self.performance_settings

    def set_performance_settings(self, settings):
        self.performance_settings = settings
        return settings

    def list_performances(self, state_filter=None):
        if state_filter is None:
            return self.performances
        return [item for item in self.performances if item["state"] == state_filter]

    def list_performance_messages(self, performance_id, page, page_size):
        return self.performance_messages[performance_id]

    def approve_performance(self, performance_id, actor, now):
        item = next(item for item in self.performances if item["id"] == performance_id)
        item["state"] = "approved"
        return item

    def reject_performance(self, performance_id, actor, reason, now):
        item = next(item for item in self.performances if item["id"] == performance_id)
        item.update(state="rejected", rejection_reason=reason)
        return item

    def cancel_performance(self, performance_id, actor, reason, now, force=False):
        item = next(item for item in self.performances if item["id"] == performance_id)
        item.update(state="cancelled", cancellation_reason=reason)
        return item

    def review_performance_extension(
        self, request_id, approve, actor, reason, now, allow_post_preview
    ):
        item = next(
            item
            for item in self.performances
            if item.get("extension", {}).get("id") == request_id
        )
        item["extension"]["state"] = "approved" if approve else "rejected"
        if approve:
            item["scheduled_at"] = item["extension"]["proposed_scheduled_at"]
        return item

    def login_state(self):
        return self.login_state_value

    def get_manual_login_lease(self):
        return self.manual_login_lease

    def start_manual_login(self, operator_id, operator_name):
        self.manual_login_lease = {
            "operator_id": operator_id,
            "operator_name": operator_name,
            "expires_at": "2026-08-05T12:03:00+08:00",
        }
        self.commands.append("start_auth")
        return self.manual_login_lease

    def finish_manual_login(self, operator_id, operator_name):
        if self.manual_login_lease is None or self.manual_login_lease["operator_id"] != operator_id:
            request = httpx.Request("POST", "http://core/internal/admin/login/finish")
            response = httpx.Response(409, text="manual login is not owned by actor", request=request)
            raise httpx.HTTPStatusError("forbidden", request=request, response=response)
        self.manual_login_lease = None
        self.commands.append("finish_auth")
        return {"accepted": True}

    def cancel_manual_login(self):
        cancelled = self.manual_login_lease is not None
        self.manual_login_lease = None
        if cancelled:
            self.commands.append("cancel_auth")
        return {"accepted": cancelled}

    def enqueue_command(self, command):
        self.commands.append(command)
        return {"id": "command-1", "command": command, "status": "pending"}

    def list_game_commands(self):
        return self.command_definitions

    def create_custom_command(self, payload):
        record = {
            "command": payload["command"], "description": payload["description"],
            "enabled": payload["enabled"], "is_custom": True,
            "reply_type": payload["reply_type"], "reply_value": payload["content"],
            "templates": [],
        }
        self.command_definitions.append(record)
        return record

    def update_custom_command(self, payload):
        record = next(item for item in self.command_definitions if item["command"] == payload["old_command"])
        record.update(
            command=payload["command"], description=payload["description"],
            enabled=payload["enabled"], reply_type=payload["reply_type"],
            reply_value=payload["content"],
        )
        return record

    def delete_custom_command(self, old_command):
        self.command_definitions = [
            item for item in self.command_definitions if item["command"] != old_command
        ]
        return {"deleted": True}

    def set_game_command_enabled(self, command, enabled):
        record = next(item for item in self.command_definitions if item["command"] == command)
        record["enabled"] = enabled
        return record

    def set_game_command_template(self, command, scenario, template):
        if self.template_error:
            request = httpx.Request("PATCH", "http://core/internal/game/command-templates")
            response = httpx.Response(422, text="invalid template", request=request)
            raise httpx.HTTPStatusError("invalid template", request=request, response=response)
        record = next(item for item in self.command_definitions if item["command"] == command)
        reply = next(item for item in record["templates"] if item["scenario"] == scenario)
        reply["template"] = template
        return reply

    def list_game_users(self, page, page_size, query="", platform_ids=None):
        employees = [
            row for row in self.employees
            if (platform_ids is None or row["platform_id"] in platform_ids)
            and query in row["display_name"]
        ]
        return _page(employees, page, page_size)

    def request_platform_nickname_refresh_all(self):
        self.platform_nickname_refresh_requests += 1
        return {"queued": len(self.employees)}

    def list_balance_transactions(self, platform_id, page, page_size):
        self.balance_ledger_requests.append((platform_id, page, page_size))
        return self.balance_ledgers[platform_id]

    def list_employee_group_messages(
        self, platform_id, page, page_size, group_chat_id=None
    ):
        self.employee_group_message_requests.append(
            (platform_id, page, page_size, group_chat_id)
        )
        return self.employee_group_messages[platform_id]

    def list_game_items(self, page, page_size):
        return _page(self.items, page, page_size)

    def create_game_item(self, item):
        item = {**item, "enabled": True}
        self.items.append(item)
        return item

    def update_game_item(self, public_number, item):
        return {"public_number": public_number, **item}

    def get_shop_activity(self, limit=100):
        return self.shop_activity

    def retry_shop_scene_job(self, job_id):
        return {"accepted": True, "job_id": job_id}

    def end_shop_common_state(self, state_id):
        return {"accepted": True, "state_id": state_id}

    def list_ranks(self):
        return getattr(self, "ranks", [])

    def update_rank(self, rank_id, rank):
        index = next(
            index for index, item in enumerate(self.ranks) if item["id"] == rank_id
        )
        saved = {**self.ranks[index], **rank}
        self.ranks[index] = saved
        return saved

    def list_departments(self, page, page_size):
        return _page(getattr(self, "departments", []), page, page_size)

    def create_department(self, department):
        saved = {
            **department,
            "id": f"department-{len(getattr(self, 'departments', [])) + 1}",
            "is_default": False,
            "enabled": True,
        }
        self.departments = [*getattr(self, "departments", []), saved]
        return saved

    def update_department(self, department_id, department):
        index = next(
            index
            for index, item in enumerate(self.departments)
            if item["id"] == department_id
        )
        saved = {**self.departments[index], **department}
        self.departments[index] = saved
        return saved

    def delete_department(self, department_id):
        self.departments = [
            item for item in self.departments if item["id"] != department_id
        ]
        return {"accepted": True}

    def list_promotions(self, state, page, page_size):
        records = getattr(self, "promotions", [])
        if state is not None:
            records = [item for item in records if item["state"] == state]
        return _page(records, page, page_size)

    def list_department_requests(self, state, page, page_size):
        records = getattr(self, "department_requests", [])
        if state is not None:
            records = [item for item in records if item["state"] == state]
        return _page(records, page, page_size)

    def set_board_membership(self, platform_id, member):
        return {"platform_id": platform_id, "member": member}

    def get_birthday_settings(self):
        return {
            "enabled": False,
            "greet_times": ["09:00", "12:00", "17:00"],
            "preview_enabled": True,
            "preview_time": "18:00",
            "gift_amount": 66,
            "same_day_backfill": True,
            "edit_limit_per_year": 1,
            "checkin_multiplier": 2,
            "shop_discount_percent": 90,
            "lottery_free_tickets": 1,
            "event_reward_bonus_percent": 10,
            "tips_enabled": True,
            "tip_max_amount": 100,
            "tip_window_minutes": 30,
            "anniversary_enabled": True,
            "greet_template": "t1",
            "preview_template": "t2",
            "tips_summary_template": "t3",
        }

    def set_birthday_settings(self, settings):
        return settings

    def get_game_settings(self):
        return self.game_settings

    def set_game_settings(self, settings):
        self.game_settings = {**settings, "reset_time_label": "北京时间 00:00"}
        return self.game_settings

    def get_profile_settings(self):
        return self.profile_settings

    def set_profile_settings(self, settings):
        if settings["version"] != self.profile_settings["version"]:
            raise httpx.HTTPStatusError(
                "conflict",
                request=httpx.Request("PATCH", "http://core/profile-settings"),
                response=httpx.Response(409, json={"detail": "conflict"}),
            )
        self.profile_settings = {
            "edit_cost": settings["edit_cost"],
            "shared_labor": settings["shared_labor"],
            "version": settings["version"] + 1,
        }
        return self.profile_settings

    def get_personal_profile(self, platform_id):
        if platform_id == "missing":
            raise httpx.HTTPStatusError(
                "not found",
                request=httpx.Request("GET", "http://core/profile"),
                response=httpx.Response(404, json={"detail": "not found"}),
            )
        return {
            "platform_id": platform_id,
            "display_name": "档案员工",
            "profile_text": self.personal_profiles.get(platform_id, ""),
            "profile_image_url": self.personal_profile_images.get(platform_id),
            "profile_version": 0,
            "latest_upload": None,
        }

    def set_personal_profile(self, platform_id, profile_text):
        self.personal_profiles[platform_id] = profile_text
        return self.get_personal_profile(platform_id)

    def create_profile_image_upload(self, platform_id, upload):
        self.last_profile_upload = upload
        task = {
            "id": "upload-1", "platform_id": platform_id, "status": "pending",
            "result_url": None, "failure_summary": None,
            "expected_profile_version": 1,
        }
        self.profile_uploads[task["id"]] = task
        return task

    def get_profile_image_upload(self, task_id):
        return self.profile_uploads[task_id]

    def create_custom_command_image_upload(self, upload):
        self.last_custom_command_upload = upload
        task = {"id": "custom-upload-1", "status": "pending", "result_url": None,
                "failure_summary": None}
        self.custom_command_uploads[task["id"]] = task
        return task

    def get_custom_command_image_upload(self, task_id):
        return self.custom_command_uploads[task_id]

    def clear_profile_image(self, platform_id):
        self.personal_profile_images[platform_id] = None
        return self.get_personal_profile(platform_id)

    def get_ai_assistant_settings(self):
        return self.ai_assistant_settings

    def set_ai_assistant_settings(self, settings):
        self.ai_assistant_settings_request = settings
        current = {
            quota["rank_id"]: quota
            for quota in self.ai_assistant_settings["quotas"]
        }
        self.ai_assistant_settings = {
            **settings,
            "quotas": [
                {
                    **current[quota["rank_id"]],
                    "daily_limit": quota["daily_limit"],
                }
                for quota in settings["quotas"]
            ],
        }
        return self.ai_assistant_settings

    def list_ai_knowledge_cards(self):
        return self.ai_knowledge_cards

    def create_ai_knowledge_card(self, card):
        saved = {"id": f"card-{len(self.ai_knowledge_cards) + 1}", **card}
        self.ai_knowledge_cards.append(saved)
        return saved

    def update_ai_knowledge_card(self, card_id, card):
        index = next(
            index for index, item in enumerate(self.ai_knowledge_cards)
            if item["id"] == card_id
        )
        self.ai_knowledge_cards[index] = {"id": card_id, **card}
        return self.ai_knowledge_cards[index]

    def delete_ai_knowledge_card(self, card_id):
        self.ai_knowledge_cards = [
            item for item in self.ai_knowledge_cards if item["id"] != card_id
        ]
        return {"accepted": True}

    def get_ai_player_memory(self, platform_id):
        return self.ai_player_memories.setdefault(
            platform_id,
            {
                "platform_id": platform_id,
                "display_name": "记忆玩家",
                "impressions": [],
                "activity_facts": [],
                "legacy_memory_text": "",
                "updated_at": None,
            },
        )

    def create_ai_player_impression(self, platform_id, impression):
        memory = self.get_ai_player_memory(platform_id)
        saved = {
            "id": f"impression-{len(memory['impressions']) + 1}",
            **impression,
            "source": "admin",
            "pinned": True,
        }
        memory["impressions"].append(saved)
        return saved

    def update_ai_player_impression(self, platform_id, entry_id, impression):
        memory = self.get_ai_player_memory(platform_id)
        index = next(
            index
            for index, entry in enumerate(memory["impressions"])
            if entry["id"] == entry_id
        )
        memory["impressions"][index] = {
            **memory["impressions"][index],
            **impression,
            "source": "admin",
        }
        return memory["impressions"][index]

    def delete_ai_player_impression(self, platform_id, entry_id):
        memory = self.get_ai_player_memory(platform_id)
        memory["impressions"] = [
            entry for entry in memory["impressions"] if entry["id"] != entry_id
        ]
        return {"accepted": True}

    def clear_ai_player_memory(self, platform_id):
        self.get_ai_player_memory(platform_id)["impressions"] = []
        return {"accepted": True}

    def get_activity_settings(self):
        return self.activity_settings

    def set_activity_settings(self, settings):
        self.activity_settings = settings
        return self.activity_settings

    def get_number_bomb_settings(self):
        return self.number_bomb_settings

    def set_number_bomb_settings(self, settings):
        self.number_bomb_settings = settings
        return self.number_bomb_settings

    def get_texas_holdem_settings(self):
        return self.texas_holdem_settings

    def set_texas_holdem_settings(self, settings):
        self.texas_holdem_settings = settings
        return self.texas_holdem_settings



    def get_club_economy_settings(self):
        return self.club_economy_settings

    def set_club_economy_settings(self, settings):
        self.club_economy_settings["items"] = [
            settings if item["game"] == settings["game"] else item
            for item in self.club_economy_settings["items"]
        ]
        return settings

    def get_dark_market_settings(self):
        return self.dark_market_settings

    def set_dark_market_settings(self, settings):
        self.dark_market_settings = {
            **settings,
            "version": settings["expected_version"] + 1,
            "rank_limits": [
                {
                    **item,
                    "rank_name": next(
                        existing["rank_name"]
                        for existing in self.dark_market_settings["rank_limits"]
                        if existing["rank_id"] == item["rank_id"]
                    ),
                    "level_label": next(
                        existing["level_label"]
                        for existing in self.dark_market_settings["rank_limits"]
                        if existing["rank_id"] == item["rank_id"]
                    ),
                }
                for item in settings["rank_limits"]
            ],
        }
        self.dark_market_settings.pop("expected_version", None)
        return self.dark_market_settings

    def list_dark_market_listings(self, status_filter, page, page_size):
        items = self.dark_market_listings
        if status_filter:
            items = [item for item in items if item["state"] == status_filter]
        return _page(items, page, page_size)

    def get_dark_market_listing(self, listing_id):
        return next(item for item in self.dark_market_listings if item["id"] == listing_id)

    def force_delist_dark_market_listing(self, listing_id):
        item = self.get_dark_market_listing(listing_id)
        if item["state"] != "active":
            return {"status": "already_ended"}
        item["state"] = "force_delisted"
        return {"status": "force_delisted"}

    def review_dark_market_complaint(self, listing_id, approve, actor, now):
        item = self.get_dark_market_listing(listing_id)
        if item["state"] != "complaint_pending":
            return {"status": "already_reviewed"}
        item.update(
            state="complained" if approve else "sold",
            complaint_reviewed_at=now,
            complaint_reviewed_by=actor,
            complaint_decision="approved" if approve else "rejected",
        )
        return {"status": "approved" if approve else "rejected"}

    def get_company_lottery_settings(self):
        return self.company_lottery_settings

    def set_company_lottery_settings(self, settings):
        self.company_lottery_settings = settings
        return self.company_lottery_settings

    def get_company_lottery_overview(self):
        return self.company_lottery_overview

    def draw_company_lottery_round(self, actor, now):
        self.company_lottery_draws.append({"actor": actor, "now": now})
        return {
            "round_number": 1,
            "answer": "03  07  09  10　　🔵 05",
            "winner_count": 1,
            "paid_total": 100,
            "pool_balance": 2,
            "adjustment_balance": 0,
            "next_round_number": 2,
        }

    def deposit_company_lottery_pool(self, account, amount, actor, now):
        self.company_lottery_deposits.append(
            {
                "account": account,
                "amount": amount,
                "actor": actor,
                "now": now,
            }
        )
        return {"pool_balance": 100, "adjustment_balance": amount}

    def get_red_packet_settings(self):
        return self.red_packet_settings

    def set_red_packet_settings(self, settings):
        self.red_packet_settings_requests.append(settings)
        self.red_packet_settings = settings
        return self.red_packet_settings

    def integration_match(self, payload):
        self.integration_calls.append(("match", payload))
        return {"status": "matched", "matches": [{"platform_id": "plat-1"}]}

    def integration_balance(self, platform_id):
        self.integration_calls.append(("balance", platform_id))
        return {"platform_id": platform_id, "balance": 7}

    def integration_game_quota(self, platform_id):
        self.integration_calls.append(("quota", platform_id))
        return {"unlimited": True, "used_today_total": 0}

    def integration_complete_game_round(self, payload):
        self.integration_calls.append(("game_round", payload))
        return {"ok": True, "allowance_amount": 1}

    def integration_grant(self, payload):
        self.integration_calls.append(("grant", payload))
        return {"ok": True, "balance_after": 12}

    def integration_deduct(self, payload):
        self.integration_calls.append(("deduct", payload))
        return {"ok": True, "balance_after": 2}

    def get_current_gameplay(self):
        return self.gameplay_current

    def force_end_gameplay(self, group_chat_id, game_type, game_id):
        self.forced_gameplays.append((group_chat_id, game_type, game_id))
        return {"accepted": True}

    def get_memory_guild_current(self):
        return self.memory_guild_current

    def list_memory_guild_history(self, page, page_size):
        return {
            **self.memory_guild_history,
            "page": page,
            "page_size": page_size,
        }

    def get_memory_guild_detail(self, match_id):
        return self.memory_guild_details[match_id]

    def get_random_event_settings(self):
        return self.random_event_settings

    def set_random_event_settings(self, settings):
        self.random_event_settings = settings
        return self.random_event_settings

    def list_random_event_submissions(self, status_filter, page, page_size):
        items = self.random_event_submissions
        if status_filter:
            items = [item for item in items if item["status"] == status_filter]
        return _page(items, page, page_size)

    def random_event_submission(self, submission_id):
        return next(
            item for item in self.random_event_submissions if item["id"] == submission_id
        )

    def update_random_event_submission(self, submission_id, content, now):
        item = self.random_event_submission(submission_id)
        item["content"] = content
        return item

    def approve_random_event_submission(self, submission_id, reviewer, now):
        item = self.random_event_submission(submission_id)
        item["status"] = "approved"
        item["reviewer"] = reviewer
        return item

    def reject_random_event_submission(self, submission_id, reviewer, reason, now):
        item = self.random_event_submission(submission_id)
        item["status"] = "rejected"
        item["reviewer"] = reviewer
        item["rejection_reason"] = reason
        return item

    def list_random_event_scenes(self, page, page_size):
        return _page(self.random_event_scenes, page, page_size)

    def create_random_event_scene(self, scene):
        saved = {**scene, "id": f"scene-{len(self.random_event_scenes) + 1}", "enabled": True}
        self.random_event_scenes.append(saved)
        return saved

    def update_random_event_scene(self, scene_id, scene):
        index = next(
            index
            for index, item in enumerate(self.random_event_scenes)
            if item["id"] == scene_id
        )
        saved = {**scene, "id": scene_id}
        self.random_event_scenes[index] = saved
        return saved

    def delete_random_event_scene(self, scene_id):
        self.random_event_scenes = [
            scene for scene in self.random_event_scenes if scene["id"] != scene_id
        ]
        return {"accepted": True}

    def list_today_random_events(self):
        return self.today_random_events

    def list_random_event_history(
        self, status_filter, group_chat_id, start_date, end_date, page, page_size
    ):
        self.random_event_history_requests.append(
            (status_filter, group_chat_id, start_date, end_date, page, page_size)
        )
        return _page(self.random_event_history, page, page_size)

    def reschedule_random_event(self, schedule_id, scheduled_at):
        schedule = next(item for item in self.today_random_events if item["id"] == schedule_id)
        schedule["scheduled_at"] = scheduled_at
        return schedule

    def create_today_random_event(self, event):
        created = {
            "id": f"schedule-{len(self.today_random_events) + 1}",
            "group_chat_id": event["group_chat_id"],
            "event_date": "2026-08-04",
            "scheduled_at": event["scheduled_at"],
            "status": "pending",
            "scene_name": "茶水间",
            "event_name": event["event_name"],
            "is_cross_day": False,
        }
        self.today_random_events.append(created)
        return created

    def delete_today_random_event(self, schedule_id):
        before = len(self.today_random_events)
        self.today_random_events = [
            event for event in self.today_random_events if event["id"] != schedule_id
        ]
        return {"accepted": len(self.today_random_events) != before}

    def random_event_vote(self):
        return {"poll": self.random_event_vote_report}

    def close_random_event_vote(self, winner_position=None):
        if self.random_event_vote_report is not None:
            self.random_event_vote_report["status"] = "closed"
            self.random_event_vote_report["winner_position"] = winner_position
            self.random_event_vote_report["fallback_reason"] = (
                None if winner_position is None else "manual"
            )
        self.random_event_vote_closes.append(winner_position)
        return {"poll": self.random_event_vote_report}

    def cancel_random_event_vote(self):
        if self.random_event_vote_report is not None:
            self.random_event_vote_report["status"] = "cancelled"
        self.random_event_vote_cancels += 1
        return {"poll": self.random_event_vote_report}

    def get_hide_and_seek_settings(self):
        return self.hide_and_seek_settings

    def set_hide_and_seek_settings(self, settings):
        self.hide_and_seek_settings = settings
        return self.hide_and_seek_settings

    def get_memory_assessment_settings(self):
        return self.memory_assessment_settings

    def set_memory_assessment_settings(self, settings):
        self.memory_assessment_settings = settings
        return self.memory_assessment_settings

    def get_undercover_settings(self):
        return self.undercover_settings

    def set_undercover_settings(self, settings):
        self.undercover_settings = settings
        return self.undercover_settings

    def get_undercover_session(self):
        return self.undercover_session

    def get_blame_bomb_settings(self):
        return self.blame_bomb_settings

    def set_blame_bomb_settings(self, settings):
        self.blame_bomb_settings = settings
        return settings

    def list_blame_incidents(self, page, page_size):
        return _page(self.blame_incidents, page, page_size)

    def create_blame_incident(self, incident):
        saved = {
            **incident,
            "id": f"blame-incident-{len(self.blame_incidents) + 1}",
            "enabled": True,
        }
        self.blame_incidents.append(saved)
        return saved

    def update_blame_incident(self, incident_id, incident):
        index = next(
            index
            for index, item in enumerate(self.blame_incidents)
            if item["id"] == incident_id
        )
        saved = {**incident, "id": incident_id}
        self.blame_incidents[index] = saved
        return saved

    def delete_blame_incident(self, incident_id):
        self.blame_incidents = [
            item for item in self.blame_incidents if item["id"] != incident_id
        ]
        return {"accepted": True}

    def get_blame_bomb_session(self):
        return self.blame_bomb_session

    def end_blame_bomb_session(self):
        self.blame_bomb_session = {
            **self.blame_bomb_session,
            "state": None,
            "players": [],
            "incident": None,
            "current_holder": None,
            "temperature": None,
        }
        return {"accepted": True}

    def list_hide_and_seek_scenes(self, page, page_size):
        return _page(self.hide_and_seek_scenes, page, page_size)

    def create_hide_and_seek_scene(self, scene):
        saved = {
            **scene,
            "id": f"hide-scene-{len(self.hide_and_seek_scenes) + 1}",
            "enabled": True,
        }
        self.hide_and_seek_scenes.append(saved)
        return saved

    def update_hide_and_seek_scene(self, scene_id, scene):
        index = next(
            index
            for index, item in enumerate(self.hide_and_seek_scenes)
            if item["id"] == scene_id
        )
        saved = {**scene, "id": scene_id}
        self.hide_and_seek_scenes[index] = saved
        return saved

    def delete_hide_and_seek_scene(self, scene_id):
        before = len(self.hide_and_seek_scenes)
        self.hide_and_seek_scenes = [
            scene for scene in self.hide_and_seek_scenes if scene["id"] != scene_id
        ]
        return {"accepted": len(self.hide_and_seek_scenes) != before}


class FakeConsole:
    def __init__(self):
        self.requests = []

    def get(self, path):
        self.requests.append(path)
        content = {
            "/vnc.html": b'<script src="app/ui.js"></script>',
            "/app/ui.js": b"export const ui = true;",
        }.get(path, b"not found")
        status_code = 200 if path in {"/vnc.html", "/app/ui.js"} else 404
        return httpx.Response(
            status_code,
            content=content,
            headers={
                "content-type": (
                    "text/html; charset=utf-8"
                    if path == "/vnc.html"
                    else "text/javascript"
                )
            },
            request=httpx.Request("GET", f"http://127.0.0.1:16080{path}"),
        )


class FakeUpstreamWebSocket:
    def __init__(self):
        self._frames = iter([b"server-frame"])
        self.sent = []
        self.subprotocol = "binary"

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return next(self._frames)
        except StopIteration:
            raise StopAsyncIteration

    async def send(self, data):
        self.sent.append(data)


class FakeWebSocketConnection:
    def __init__(self):
        self.paths = []
        self.upstream = FakeUpstreamWebSocket()

    def connect(self, path, *, subprotocols=None):
        self.paths.append((path, subprotocols))
        upstream = self.upstream

        class Connection:
            async def __aenter__(self):
                return upstream

            async def __aexit__(self, *args):
                return None

        return Connection()


@pytest.fixture
def core():
    return FakeCore()


@pytest.fixture
def console():
    return FakeConsole()


@pytest.fixture
def websocket_connection():
    return FakeWebSocketConnection()


@pytest.fixture
def admin_repository():
    from dzmm_bot.admin.repository import AdminRepository
    from dzmm_bot.core.schema import Base

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return AdminRepository(sessionmaker(engine, expire_on_commit=False))


@pytest.fixture
def client(core, console, websocket_connection, admin_repository):
    from dzmm_bot.admin.app import create_app

    return TestClient(
        create_app(
            "admin-secret",
            core,
            repository=admin_repository,
            console_client=console,
            websocket_connector=websocket_connection.connect,
        )
    )


@pytest.fixture
def headers():
    return {
        "X-Admin-Token": "admin-secret",
        "Idempotency-Key": "test-request",
        "If-Match": "0",
    }


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/status"),
        ("post", "/api/worker/start"),
        ("post", "/api/worker/stop"),
        ("post", "/api/worker/restart"),
        ("post", "/api/login/start"),
        ("post", "/api/login/finish"),
        ("post", "/api/session"),
        ("patch", "/api/game/command-templates"),
        ("get", "/api/game/settings"),
        ("get", "/api/game/activity-settings"),
        ("patch", "/api/game/activity-settings"),
        ("get", "/login-console"),
    ],
)
def test_admin_routes_require_admin_token(client, method, path):
    assert client.request(method, path).status_code == 401


def test_health_is_public_and_discloses_no_configuration(client):
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_admin_group_chat_crud_uses_configuration_versioning(client, headers):
    created = client.post(
        "/api/group-chats",
        headers={
            **headers,
            "Idempotency-Key": "group-create",
            "If-Match": "0",
        },
        json={
            "name": "第二群",
            "chat_url": "https://www.aikda.com/chat?c=group-2",
            "listening_enabled": True,
            "games_enabled": True,
            "enabled_game_types": ["number_bomb"],
            "random_events_enabled": False,
            "announcements_enabled": True,
        },
    )

    assert created.status_code == 201
    assert created.json()["version"] == 1
    group_id = created.json()["id"]
    listed = client.get("/api/group-chats", headers=headers)
    assert listed.json()["version"] == 1
    assert listed.json()["items"][0]["name"] == "第二群"
    assert listed.json()["items"][0].get("enabled_game_types") == ["number_bomb"]

    updated = client.patch(
        f"/api/group-chats/{group_id}",
        headers={
            **headers,
            "Idempotency-Key": "group-update",
            "If-Match": "1",
        },
        json={"games_enabled": False, "enabled_game_types": ["texas_holdem"]},
    )
    deleted = client.delete(
        f"/api/group-chats/{group_id}",
        headers={
            **headers,
            "Idempotency-Key": "group-delete",
            "If-Match": "2",
        },
    )

    assert updated.json()["version"] == 2
    assert updated.json()["games_enabled"] is False
    assert updated.json().get("enabled_game_types") == ["texas_holdem"]
    assert deleted.json()["version"] == 3
    assert deleted.json()["deleted_at"] is not None


def test_admin_queues_adding_the_existing_bot_to_a_group(client, core, headers):
    group_id = "00000000-0000-0000-0000-000000000001"

    response = client.post(f"/api/group-chats/{group_id}/add-bot", headers=headers)

    assert response.status_code == 202
    assert core.bot_add_requests == [group_id]
    assert response.json()["command"] == f"add_bot:{group_id}"


def test_admin_page_contains_multi_group_controls(client):
    page = client.get("/legacy/").text
    script = client.get("/static/admin.js").text

    assert 'data-view="group-chats"' in page
    assert 'id="group-chat-list"' in page
    assert 'id="group-chat-name"' in page
    assert 'id="group-chat-url"' in page
    for switch in ("listening", "games", "random-events", "announcements"):
        assert f'id="group-chat-{switch}-enabled"' in page
    for game_type in (
        "red-packet",
        "hide-and-seek",
        "memory-assessment",
        "undercover",
        "blame-bomb",
        "number-bomb",
        "texas-holdem",
    ):
        assert f'id="group-chat-game-{game_type}"' in page
    assert 'requestGame("/api/group-chats"' in script
    assert 'data-add-group-chat-bot' in script
    assert '/api/group-chats/${addBot.dataset.addGroupChatBot}/add-bot' in script
    assert 'data-employee-group-messages' in script


def test_admin_group_ban_operator_selector(client, headers):
    page = client.get("/legacy/").text
    script = client.get("/static/admin.js").text
    assert 'id="group-chat-ban-operators"' in page
    assert 'id="group-chat-selected-admins"' in page
    assert "本群管理员" in page
    assert "当前仅授权 /ban" in page
    assert 'ban_operator_platform_ids' in script
    assert 'employee.display_name' in script
    assert 'employee.platform_nickname' in script
    assert 'employee.employee_number' in script


def test_group_admin_selection_stays_visible_while_searching():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed for the group admin UI regression test")
    script_path = Path(__file__).resolve().parents[2] / "src/dzmm_bot/admin/static/admin.js"
    scenario = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const start = source.indexOf('let groupBanEmployees =');
const end = source.indexOf('\nfunction openGroupChatModal', start);
const eventStart = source.indexOf('document.querySelector("#group-chat-ban-operator-search").addEventListener("input",');
const eventEnd = source.indexOf('\ngroupChatModal.addEventListener', eventStart);
assert.ok(start >= 0 && end > start && eventStart >= 0 && eventEnd > eventStart);
const nodes = new Map();
function node(selector) {
  if (!nodes.has(selector)) nodes.set(selector, {
    value: '', innerHTML: '', listeners: {},
    addEventListener(event, callback) { this.listeners[event] = callback; },
  });
  return nodes.get(selector);
}
const context = vm.createContext({
  document: {querySelector: node},
  escapeHtml: (value) => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;'),
  formatEmployeeNumber: (value) => `#${String(value).padStart(4, '0')}`,
  AbortController,
  URLSearchParams,
  clearTimeout: () => {},
  setTimeout: (callback) => { pendingSearch = callback; },
  renderPagination: () => {},
  requestGame: async (url) => {
    const params = new URL(url, 'http://example.invalid').searchParams;
    assert.equal(params.get('query'), '乙');
    return {items: [{platform_id: 'two', display_name: '阿乙', employee_number: 2}]};
  },
});
let pendingSearch;
vm.runInContext(source.slice(start, end), context);
vm.runInContext(source.slice(eventStart, eventEnd), context);
(async () => {
  vm.runInContext(`groupBanEmployees = [
  {platform_id: 'one', display_name: '阿甲', platform_nickname: '甲', employee_number: 1},
  {platform_id: 'two', display_name: '阿乙', platform_nickname: '乙', employee_number: 2},
]; groupBanSelectedIds = new Set(['one']);
groupBanSelectedEmployees.set('one', groupBanEmployees[0]); renderGroupBanOperators();`, context);
assert.ok(node('#group-chat-selected-admins').innerHTML.includes('阿甲'));
assert.ok(node('#group-chat-ban-operators').innerHTML.includes('type="checkbox"'));
node('#group-chat-ban-operators').listeners.change({target: {
  type: 'checkbox', value: 'two', checked: true, matches: () => true,
}});
assert.equal(vm.runInContext('groupBanSelectedIds.size', context), 2);
node('#group-chat-ban-operator-search').value = '乙';
node('#group-chat-ban-operator-search').listeners.input();
assert.ok(pendingSearch);
pendingSearch();
await new Promise(setImmediate);
assert.ok(!node('#group-chat-ban-operators').innerHTML.includes('阿甲'));
assert.ok(node('#group-chat-selected-admins').innerHTML.includes('阿甲'));
assert.ok(node('#group-chat-selected-admins').innerHTML.includes('阿乙'));
node('#group-chat-selected-admins').listeners.click({target: {
  closest: () => ({dataset: {removeGroupAdmin: 'one'}}),
}});
assert.equal(vm.runInContext('groupBanSelectedIds.has("one")', context), false);
assert.equal(vm.runInContext('groupBanSelectedIds.has("two")', context), true);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    result = subprocess.run(
        [node, "-e", scenario, str(script_path)], capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_group_admin_save_uses_current_checked_ids():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed for the group admin UI regression test")
    script_path = Path(__file__).resolve().parents[2] / "src/dzmm_bot/admin/static/admin.js"
    scenario = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const start = source.indexOf('document.querySelector("#save-group-chat").addEventListener("click",');
const end = source.indexOf('\ndocument.querySelector("#group-chat-list").addEventListener', start);
assert.ok(start >= 0 && end > start);
const nodes = new Map();
function node(selector) {
  if (!nodes.has(selector)) nodes.set(selector, {
    value: '', checked: false, listeners: {},
    addEventListener(event, callback) { this.listeners[event] = callback; },
  });
  return nodes.get(selector);
}
let saved;
const context = vm.createContext({
  document: {querySelector: node},
  groupChatModal: {dataset: {groupId: 'group-1'}},
  groupGameOptions: [],
  groupBanSelectedIds: new Set(['two']),
  configurationHeaders: () => ({}),
  runMutation: async (button, label, callback) => callback(),
  requestGame: async (path, options) => {
    saved = {path, body: JSON.parse(options.body)};
    return {version: 2};
  },
  closeGroupChatModal() {}, loadGroupChats: async () => {}, setResult() {},
});
vm.runInContext(source.slice(start, end), context);
node('#save-group-chat').listeners.click({currentTarget: node('#save-group-chat')}).then(() => {
  assert.equal(saved.path, '/api/group-chats/group-1');
  assert.equal(JSON.stringify(saved.body.ban_operator_platform_ids), '["two"]');
}).catch(error => { console.error(error); process.exitCode = 1; });
"""
    result = subprocess.run(
        [node, "-e", scenario, str(script_path)], capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_admin_page_contains_performance_management(client):
    page = client.get("/legacy/").text
    script = client.get("/static/admin.js").text

    assert 'data-view="performances"' in page
    assert 'id="performance-list"' in page
    assert 'id="group-chat-performances-enabled"' in page
    assert 'requestGame("/api/game/performances"' in script
    assert 'id="performance-messages-modal"' in page
    assert "data-performance-messages" in script
    assert "/messages?" in script
    assert "requestId !== performanceMessagesRequestId" in script
    assert "performanceMessagesModal.dataset.performanceId !== performanceId" in script


def test_admin_relays_performance_message_history(client, headers, core):
    performance_id = "00000000-0000-0000-0000-000000000777"
    core.performance_messages[performance_id] = {
        "reservation_id": performance_id,
        "title": "夜航",
        "started_at": "2026-08-27T12:00:00+08:00",
        "ended_at": None,
        "items": [
            {
                "id": "00000000-0000-0000-0000-000000000778",
                "display_name": "演员甲",
                "employee_number": 2,
                "content": "第一幕",
                "content_type": "text",
                "image_url": None,
                "image_alt": None,
                "image_width": None,
                "image_height": None,
                "created_at": "2026-08-27T12:00:01+08:00",
            }
        ],
        "page": 1,
        "page_size": 20,
        "total": 1,
        "pages": 1,
    }

    response = client.get(
        f"/api/game/performances/{performance_id}/messages?page=1&page_size=20",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["items"][0]["display_name"] == "演员甲"


def test_admin_page_contains_dark_market_complaint_review_actions(client):
    page = client.get("/legacy/").text
    script = client.get("/static/admin.js").text

    assert '<option value="complaint_pending">投诉审核中</option>' in page
    assert "data-dark-market-complaint-action" in script
    assert "/complaint/approve" in script
    assert "/complaint/reject" in script
    assert "投诉退款" in script
    assert "卖家罚款" in script
    assert "相关余额流水" in script
    assert 'item.state === "complained" ? "无"' in script


def test_admin_can_review_dark_market_complaint(client, headers, core):
    item = core.dark_market_listings[0]
    item.update(
        state="complaint_pending",
        complaint_requested_at="2026-08-24T19:00:00+08:00",
    )

    response = client.post(
        f"/api/game/dark-market/listings/{item['id']}/complaint/approve",
        headers={**headers, "Idempotency-Key": "approve-dark-complaint"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert item["state"] == "complained"
    assert item["complaint_reviewed_by"] == "超级管理员"


def test_admin_can_approve_pending_performance(client, headers, core):
    core.performances.append(
        {
            "id": "00000000-0000-0000-0000-000000000777",
            "owner_display_name": "发起人",
            "group_chat_id": "00000000-0000-0000-0000-000000000001",
            "title": "夜航",
            "introduction": "简介",
            "scheduled_at": "2026-08-27T12:00:00+08:00",
            "participant_names": ["演员甲"],
            "cover_url": None,
            "state": "pending_review",
        }
    )

    response = client.post(
        "/api/game/performances/00000000-0000-0000-0000-000000000777/approve",
        headers={**headers, "Idempotency-Key": "approve-performance"},
    )

    assert response.status_code == 200
    assert response.json()["state"] == "approved"


def test_admin_can_approve_performance_postponement(client, headers, core):
    core.performances.append(
        {
            "id": "00000000-0000-0000-0000-000000000777",
            "scheduled_at": "2026-08-27T12:00:00+08:00",
            "state": "approved",
            "extension": {
                "id": "00000000-0000-0000-0000-000000000778",
                "proposed_scheduled_at": "2026-08-27T13:00:00+08:00",
                "state": "pending",
            },
        }
    )

    response = client.post(
        "/api/game/performance-extensions/00000000-0000-0000-0000-000000000778/approve",
        headers={**headers, "Idempotency-Key": "approve-postponement"},
        json={},
    )

    assert response.status_code == 200
    assert response.json()["extension"]["state"] == "approved"


def test_admin_proxies_categorized_ai_impression_crud(client, headers):
    created = client.post(
        "/api/game/users/player/ai-impressions",
        headers={
            **headers,
            "Idempotency-Key": "impression-create",
            "If-Match": "0",
        },
        json={"category": "expression_style", "content": "偏好先给结论"},
    )

    assert created.status_code == 201
    assert created.json()["pinned"] is True
    entry_id = created.json()["id"]
    updated = client.put(
        f"/api/game/users/player/ai-impressions/{entry_id}",
        headers={
            **headers,
            "Idempotency-Key": "impression-update",
            "If-Match": str(created.json()["version"]),
        },
        json={
            "category": "expression_style",
            "content": "偏好分步骤",
            "pinned": False,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["pinned"] is False

    deleted = client.delete(
        f"/api/game/users/player/ai-impressions/{entry_id}",
        headers={
            **headers,
            "Idempotency-Key": "impression-delete",
            "If-Match": str(updated.json()["version"]),
        },
    )
    assert deleted.json()["accepted"] is True
    assert client.get(
        "/api/game/users/player/ai-memory", headers=headers
    ).json()["impressions"] == []


def test_admin_proxies_versioned_ai_knowledge_card_crud(client, headers):
    listed = client.get("/api/ai-knowledge-cards", headers=headers)
    payload = {
        "topic": "economy",
        "title": "金币说明",
        "keywords": ["金币"],
        "content": "动态金额以实时数据为准。",
        "enabled": True,
        "priority": 50,
    }
    created = client.post(
        "/api/ai-knowledge-cards",
        headers={**headers, "Idempotency-Key": "card-create", "If-Match": str(listed.json()["version"])},
        json=payload,
    )

    assert created.status_code == 200
    assert created.json()["version"] == 1
    card_id = created.json()["id"]
    updated = client.put(
        f"/api/ai-knowledge-cards/{card_id}",
        headers={**headers, "Idempotency-Key": "card-update", "If-Match": "1"},
        json={**payload, "title": "金币与余额"},
    )
    assert updated.json()["version"] == 2
    removed = client.delete(
        f"/api/ai-knowledge-cards/{card_id}",
        headers={**headers, "Idempotency-Key": "card-delete", "If-Match": "2"},
    )
    assert removed.json() == {"accepted": True, "version": 3}


def test_admin_renders_structured_ai_memory_controls(client, headers):
    page = client.get("/legacy", headers=headers).text
    script = client.get("/static/admin.js", headers=headers).text

    assert 'id="ai-memory-batch-threshold"' in page
    assert 'id="ai-memory-max-entries"' in page
    assert 'id="ai-memory-candidate-expiry-days"' in page
    assert 'id="employee-memory-impressions"' in page
    assert 'id="employee-memory-activity-facts"' in page
    assert "data-impression-category" in script
    assert "memory_text:" not in script


def test_ai_assistant_page_contains_knowledge_card_editor(client, headers):
    page = client.get("/legacy", headers=headers).text
    script = client.get("/static/admin.js", headers=headers).text

    assert 'id="ai-knowledge-card-list"' in page
    assert 'id="ai-knowledge-card-modal"' in page
    assert 'id="ai-knowledge-card-topic"' in page
    assert 'id="ai-knowledge-card-keywords"' in page
    assert '"/api/ai-knowledge-cards"' in script


def test_regular_admin_authenticates_but_cannot_manage_administrators(
    client, admin_repository
):
    admin_repository.create_account("alice", "strong-password")

    login = client.post(
        "/api/auth/login", json={"username": "alice", "password": "strong-password"}
    )

    assert login.status_code == 200
    assert login.json()["account_id"]
    session_headers = {"X-Admin-Session": login.json()["session_token"]}
    assert client.get("/api/status", headers=session_headers).status_code == 200
    assert client.get("/api/admins", headers=session_headers).status_code == 403


def test_super_admin_creates_an_account_once_for_a_retried_request(client, headers):
    request_headers = {**headers, "Idempotency-Key": "create-bob"}

    first = client.post(
        "/api/admins",
        headers=request_headers,
        json={"username": "bob", "password": "strong-password"},
    )
    second = client.post(
        "/api/admins",
        headers=request_headers,
        json={"username": "bob", "password": "strong-password"},
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json() == first.json()
    assert [account["username"] for account in client.get("/api/admins", headers=headers).json()] == ["bob"]


def test_super_admin_retries_account_update_without_repeating_side_effects(
    client, headers, admin_repository
):
    account = admin_repository.create_account("bob", "strong-password")
    request_headers = {**headers, "Idempotency-Key": "disable-bob"}

    first = client.patch(
        f"/api/admins/{account.id}", headers=request_headers, json={"active": False}
    )
    second = client.patch(
        f"/api/admins/{account.id}", headers=request_headers, json={"active": False}
    )

    assert first.status_code == 200
    assert second.json() == first.json()
    assert second.json()["active"] is False


def test_any_admin_can_cancel_manual_login(client, admin_repository, core):
    admin_repository.create_account("alice", "strong-password")
    core.manual_login_lease = {
        "operator_id": "super_admin",
        "operator_name": "超级管理员",
        "expires_at": "2026-08-05T12:03:00+08:00",
    }
    session_token = client.post(
        "/api/auth/login", json={"username": "alice", "password": "strong-password"}
    ).json()["session_token"]

    response = client.post(
        "/api/login/cancel",
        headers={"X-Admin-Session": session_token, "Idempotency-Key": "cancel-login"},
    )

    assert response.status_code == 202
    assert core.commands[-1] == "cancel_auth"


def test_only_login_operator_can_open_console(client, admin_repository, core):
    account = admin_repository.create_account("alice", "strong-password")
    core.manual_login_lease = {
        "operator_id": "super_admin",
        "operator_name": "超级管理员",
        "expires_at": "2026-08-05T12:03:00+08:00",
    }
    session_token = client.post(
        "/api/auth/login", json={"username": "alice", "password": "strong-password"}
    ).json()["session_token"]

    response = client.post("/api/session", headers={"X-Admin-Session": session_token})

    assert response.status_code == 409
    assert account.username == "alice"


def test_admin_dashboard_serves_its_login_and_style_assets(client):
    page = client.get("/legacy/")
    stylesheet = client.get("/static/admin.css")
    refined_stylesheet = client.get("/static/admin-refined.css")

    assert page.status_code == 200
    assert 'id="login-screen"' in page.text
    assert 'id="dashboard"' in page.text
    assert 'data-action="/api/login/start"' in page.text
    assert 'id="login-console-frame"' in page.text
    assert stylesheet.status_code == 200
    assert "--surface" in stylesheet.text
    assert '/static/admin-refined.css' in page.text
    assert refined_stylesheet.status_code == 200
    assert refined_stylesheet.headers["content-type"].startswith("text/css")
    assert refined_stylesheet.headers["cache-control"] == "no-store"
    assert refined_stylesheet.text.replace("\r\n", "\n") == Path("src/dzmm_bot/admin/static/admin-refined.css").read_text(encoding="utf-8")


def test_admin_exposes_mistrealm_channel_moderation(client, headers):
    page = client.get("/legacy/")
    overview = client.get("/api/game/mistrealm/channel", headers=headers)
    invalid_mute = client.patch(
        "/api/game/mistrealm/channel/players/00000000-0000-0000-0000-000000000001",
        headers=headers,
        json={"mute_minutes": 10081},
    )

    assert 'data-view="mistrealm"' in page.text
    assert overview.status_code == 200
    assert overview.json() == {"items": []}
    assert invalid_mute.status_code == 422


def test_admin_uses_a_grouped_desktop_console_shell(client):
    page = client.get("/legacy/").text
    stylesheet = Path("src/dzmm_bot/admin/static/admin.css").read_text(encoding="utf-8")

    assert 'id="page-breadcrumb"' in page
    assert 'id="page-context"' in page
    assert 'class="nav-group"' in page
    assert 'id="employee-pagination"' in page
    assert 'id="random-event-settings-modal"' in page
    assert 'id="notification-region"' in page
    assert 'data-view="undercover"' in page
    assert ".side-nav-shell" in stylesheet
    assert ".sidebar-footer" in stylesheet


def test_admin_script_maps_navigation_views_to_console_page_context():
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert "const pageContext" in script
    assert "function setPageContext(view)" in script
    assert "undercover:" in script
    assert "organization:" in script


def test_admin_styles_define_console_data_and_modal_patterns():
    stylesheet = Path("src/dzmm_bot/admin/static/admin.css").read_text(encoding="utf-8")

    assert ".page-context" in stylesheet
    assert ".data-list > .data-row" in stylesheet
    assert ".template-modal-actions" in stylesheet
    assert "position: sticky" in stylesheet


def test_admin_dashboard_exposes_game_navigation_and_proxies_game_data(
    client, headers
):
    page = client.get("/legacy/")
    commands = client.get("/api/game/commands", headers=headers)
    disabled = client.patch(
        "/api/game/commands",
        headers=headers,
        json={"command": "/打卡", "enabled": False},
    )
    item = client.post(
        "/api/game/items",
        headers=headers,
        json={"name": "工位午睡券", "description": "眯十分钟。", "price": 5, "stock": 3},
    )

    assert 'id="nav-commands"' in page.text
    assert 'id="nav-employees"' in page.text
    assert 'id="nav-shop"' in page.text
    assert commands.json()[0]["command"] == "/打卡"
    assert disabled.json()["enabled"] is False
    assert item.status_code == 201


def test_admin_custom_command_api_versions_and_reloads(client, headers, core):
    payload = {
        "command": "/公告", "description": "公告", "enabled": True,
        "reply_type": "text", "content": "今天开会", "upload_task_id": None,
    }
    created = client.post("/api/game/custom-commands", headers=headers, json=payload)
    assert created.status_code == 201
    assert created.json()["reply_value"] == "今天开会"
    assert created.json()["version"] == 1
    assert client.post(
        "/api/game/custom-commands", headers=headers, json=payload
    ).json() == created.json()
    assert len(core.command_definitions) == 2
    listed = client.get("/api/game/commands", headers=headers).json()
    assert next(row for row in listed if row["command"] == "/公告")["version"] == 1
    assert next(row for row in listed if row["command"] == "/打卡")["templates"]
    updated = client.put(
        "/api/game/custom-commands",
        headers={**headers, "If-Match": "1", "Idempotency-Key": "update-command"},
        json={**payload, "old_command": "/公告", "command": "/通知", "content": "明天开会"},
    )
    assert updated.status_code == 200
    assert (updated.json()["command"], updated.json()["version"]) == ("/通知", 2)
    removed = client.request(
        "DELETE", "/api/game/custom-commands",
        headers={**headers, "If-Match": "2", "Idempotency-Key": "delete-command"},
        json={"old_command": "/通知"},
    )
    assert removed.status_code == 200
    assert removed.json() == {"deleted": True, "version": 3}
    assert [row["command"] for row in client.get("/api/game/commands", headers=headers).json()] == ["/打卡"]


def test_admin_custom_command_api_rejects_stale_version(client, headers):
    payload = {
        "command": "/公告", "description": "公告", "enabled": True,
        "reply_type": "text", "content": "今天开会",
    }
    first = client.post("/api/game/custom-commands", headers=headers, json=payload)
    assert first.status_code == 201
    stale = client.post(
        "/api/game/custom-commands",
        headers={**headers, "Idempotency-Key": "another-request"},
        json={**payload, "command": "/第二条"},
    )
    assert stale.status_code == 409


def test_admin_custom_command_image_upload_and_rejects_invalid_file(
    tmp_path, core, console, websocket_connection, admin_repository, headers,
):
    from dzmm_bot.admin.app import create_app

    client = TestClient(create_app(
        "admin-secret", core, repository=admin_repository,
        console_client=console, websocket_connector=websocket_connection.connect,
        profile_upload_dir=tmp_path,
    ))
    valid = client.post(
        "/api/game/custom-command-images", headers=headers,
        files={"file": ("custom.png", b"\x89PNG\r\n\x1a\nimage-data", "image/png")},
    )
    assert valid.status_code == 202
    assert client.get(
        "/api/game/custom-command-images/custom-upload-1", headers=headers,
    ).json()["status"] == "pending"
    saved = Path(core.last_custom_command_upload["temp_path"])
    assert saved.read_bytes().startswith(b"\x89PNG")
    for data, mime in ((b"not-png", "image/png"),
                       (b"\x89PNG\r\n\x1a\n" + b"x" * (10 * 1024 * 1024), "image/png")):
        response = client.post(
            "/api/game/custom-command-images", headers=headers,
            files={"file": ("bad.png", data, mime)},
        )
        assert response.status_code == 422
    assert list(tmp_path.iterdir()) == [saved]


def test_custom_command_ui_has_editor_and_five_reply_types(client, headers):
    page = client.get("/legacy", headers=headers).text
    script = client.get("/static/admin.js", headers=headers).text
    assert 'id="add-custom-command"' in page
    assert 'id="custom-command-modal"' in page
    assert 'id="custom-command-image-file"' in page
    for reply_type in ("text", "image", "group_invite", "novel", "character"):
        assert f'value="{reply_type}"' in page
    assert "https://www.aikda.com/chat?card=" in script
    assert 'data-custom-command-action="edit"' in script
    assert 'data-custom-command-action="delete"' in script
    assert '"/api/game/custom-commands"' in script
    assert '"/api/game/custom-command-images"' in script


def test_custom_command_upload_does_not_overwrite_reopened_editor():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed for the async UI regression test")
    script_path = Path(__file__).resolve().parents[2] / "src/dzmm_bot/admin/static/admin.js"
    scenario = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const start = source.indexOf('async function uploadCustomCommandImage(file) {');
const end = source.indexOf('\nasync function requestGame(', start);
const functionSource = source.slice(start, end);
let releaseStatus;
let notifyStatus;
const statusStarted = new Promise(resolve => { notifyStatus = resolve; });
const context = {
  customCommandUploadGeneration: 0,
  customCommandModal: {dataset: {uploading: 'false'}},
  customCommandImageStatus: {textContent: ''},
  customCommandImagePreview: {src: '', hidden: true},
  customCommandImageTaskId: null,
  customCommandImageUrl: null,
  updateCustomCommandFields() {},
  FormData: class { append() {} },
  requestGame(path) {
    if (path === '/api/game/custom-command-images') return Promise.resolve({id: 'old-task'});
    notifyStatus();
    return new Promise(resolve => { releaseStatus = resolve; });
  },
};
(async () => {
  const upload = vm.runInNewContext(functionSource + '; uploadCustomCommandImage({})', context);
  await statusStarted;
  context.customCommandUploadGeneration += 1;
  context.customCommandModal.dataset.uploading = 'false';
  context.customCommandImageUrl = 'https://cdn.example.com/new.png';
  context.customCommandImagePreview.src = context.customCommandImageUrl;
  releaseStatus({status: 'completed', result_url: 'https://cdn.example.com/old.png'});
  await upload;
  assert.equal(context.customCommandImageUrl, 'https://cdn.example.com/new.png');
  assert.equal(context.customCommandImageTaskId, null);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    result = subprocess.run(
        [node, "-e", scenario, str(script_path)], capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_admin_proxies_paginated_employee_and_item_pages(client, headers, core):
    core.employees = [
        {
            "platform_id": f"user-{index}",
            "display_name": f"员工{index}",
            "employee_number": index + 1,
            "balance": 5,
            "joined_at": "2026-08-05T09:00:00+08:00",
        }
        for index in range(21)
    ]
    core.items = [
        {
            "name": f"午休券{index}",
            "description": "可安心休息十分钟。",
            "price": 5,
            "stock": 1,
            "enabled": True,
        }
        for index in range(21)
    ]

    employees = client.get("/api/game/users?page=2&page_size=20", headers=headers)
    items = client.get("/api/game/items?page=2&page_size=20", headers=headers)

    assert employees.json()["page"] == 2
    assert employees.json()["items"][0]["display_name"] == "员工20"
    assert employees.json()["items"][0]["employee_number"] == 21
    filtered = client.get("/api/game/users", params={"query": "20", "platform_ids": "user-20"}, headers=headers)
    assert [row["platform_id"] for row in filtered.json()["items"]] == ["user-20"]
    assert items.json()["page_size"] == 20
    assert items.json()["items"][0]["name"] == "午休券20"


def test_admin_can_queue_platform_nickname_refresh(client, headers, core):
    response = client.post("/api/game/users/platform-nickname-refreshes", headers=headers)

    assert response.status_code == 202
    assert response.json() == {"queued": 0}
    assert core.platform_nickname_refresh_requests == 1


def test_admin_proxies_shop_activity_and_controls(client, headers):
    activity = client.get("/api/game/shop/activity", headers=headers)
    retried = client.post(
        "/api/game/shop/scene-jobs/job-1/retry", headers=headers
    )
    ended = client.post(
        "/api/game/shop/common-states/state-1/end", headers=headers
    )

    assert activity.status_code == 200
    assert activity.json()["scene_jobs"] == []
    assert retried.json()["job_id"] == "job-1"
    assert ended.json()["state_id"] == "state-1"


def test_admin_proxies_employee_balance_ledger(client, headers, core):
    core.balance_ledgers["user-1"] = {
        "platform_id": "user-1",
        "display_name": "员工1",
        "current_balance": 12,
        "items": [
            {
                "id": "00000000-0000-0000-0000-000000000001",
                "amount": -3,
                "source": "shop",
                "source_label": "商店购买",
                "occurred_at": "2026-08-14T09:00:00+08:00",
                "balance_after": 12,
            }
        ],
        "page": 2,
        "page_size": 20,
        "total": 21,
        "pages": 2,
    }

    response = client.get(
        "/api/game/users/user-1/balance-transactions?page=2&page_size=20",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["items"][0]["source_label"] == "商店购买"
    assert core.balance_ledger_requests == [("user-1", 2, 20)]
    assert client.get(
        "/api/game/users/user-1/balance-transactions"
    ).status_code == 401
    assert client.get(
        "/api/game/users/user-1/balance-transactions?page=0", headers=headers
    ).status_code == 422


def test_admin_proxies_employee_group_message_filter(client, headers, core):
    group_id = "00000000-0000-0000-0000-000000000002"
    core.employee_group_messages["user-1"] = {
        "platform_id": "user-1",
        "display_name": "员工1",
        "items": [],
        "page": 2,
        "page_size": 20,
        "total": 0,
        "pages": 0,
    }

    response = client.get(
        "/api/game/users/user-1/group-messages",
        params={"page": 2, "page_size": 20, "group_chat_id": group_id},
        headers=headers,
    )

    assert response.status_code == 200
    assert core.employee_group_message_requests == [
        ("user-1", 2, 20, group_id)
    ]


def test_admin_proxies_rank_department_and_promotion_pages_with_board_boundary(
    client, headers, core, admin_repository
):
    core.ranks = [{"id": "rank-1", "name": "实习生", "level_label": "LV1"}]
    core.departments = [
        {
            "id": "department-1",
            "name": "未分配部门",
            "description": "",
            "is_default": True,
            "enabled": True,
        }
    ]
    core.promotions = [{"number": 1, "applicant_name": "小明", "state": "pending"}]
    core.department_requests = [{"number": 1, "applicant_name": "小明", "state": "pending"}]
    admin_repository.create_account("alice", "strong-password")
    session_token = client.post(
        "/api/auth/login", json={"username": "alice", "password": "strong-password"}
    ).json()["session_token"]

    ranks = client.get("/api/game/ranks", headers=headers)
    departments = client.get(
        "/api/game/departments?page=1&page_size=20", headers=headers
    )
    promotions = client.get(
        "/api/game/promotions?state=pending&page=1&page_size=20", headers=headers
    )
    department_requests = client.get(
        "/api/game/department-requests?state=pending&page=1&page_size=20",
        headers=headers,
    )
    forbidden = client.post(
        "/api/game/users/user-1/board-membership",
        headers={"X-Admin-Session": session_token},
        json={"member": True},
    )
    granted = client.post(
        "/api/game/users/user-1/board-membership",
        headers={**headers, "Idempotency-Key": "grant-board"},
        json={"member": True},
    )

    assert ranks.json()[0]["name"] == "实习生"
    assert departments.json()["items"][0]["name"] == "未分配部门"
    assert promotions.json()["items"][0]["number"] == 1
    assert department_requests.json()["items"][0]["number"] == 1
    assert forbidden.status_code == 403
    assert granted.status_code == 200
    assert granted.json()["board_member"] is True


def test_admin_dashboard_exposes_pagination_and_mutation_controls(client):
    page = client.get("/legacy/").text
    script = client.get("/static/admin.js").text

    assert 'id="employee-pagination"' in page
    assert 'id="shop-pagination"' in page
    assert 'id="settings-weekly-attendance-reward"' in page
    assert 'id="nav-organization"' in page
    assert 'id="rank-modal"' in page
    assert 'id="department-modal"' in page
    assert 'id="department-request-list"' in page
    assert "runMutation" in script
    assert "renderPagination" in script
    assert "formatEmployeeNumber" in script
    assert "employee.employee_number" in script
    assert 'new URLSearchParams({page, page_size: pageSizeFor("employees"), query})' in script
    assert "/api/game/shop/catalog?include_deleted=" in script
    assert 'renderLocalPagination(document.querySelector("#shop-pagination")' in script
    assert "data-item-description" in script
    assert 'description: row.querySelector("[data-item-description]").value.trim()' in script
    assert '"保存中…"' in script
    assert '"校验中…"' in script
    assert "previewShopRows" in script
    assert "请填写场景名称、报名公告和每个事件的名称、开场白" in script
    assert "weekly_attendance_reward" in script
    assert "/api/game/ranks" in script
    assert "/api/game/departments" in script
    assert "/api/game/promotions" in script
    assert "/api/game/department-requests" in script


def test_admin_accepts_the_browser_item_form_json_body(client, headers):
    response = client.post(
        "/api/game/items",
        headers={**headers, "Content-Type": "text/plain;charset=UTF-8"},
        content=(
            '{"name":"午休券","description":"可安心休息十分钟。",'
            '"price":5,"stock":1}'
        ),
    )

    assert response.status_code == 201
    assert response.json()["name"] == "午休券"


def test_admin_updates_an_existing_item_description(client, headers):
    response = client.patch(
        "/api/game/items/7",
        headers=headers,
        json={
            "description": "使用后增加一次小游戏发起次数。",
            "enabled": True,
            "minimum_rank_order": None,
            "unlimited_stock": True,
            "stock": 0,
            "price": 5,
            "category": None,
            "daily_purchase_limit": None,
        },
    )

    assert response.status_code == 200
    assert response.json()["description"] == "使用后增加一次小游戏发起次数。"


@pytest.mark.parametrize("game", ["liar-dice", "truth-trade"])
def test_admin_proxies_dice_truth_controls_with_versioning(client, headers, core, monkeypatch, game):
    settings = {"turn_seconds": 120, "enabled": True, "min_players": 2} if game == "liar-dice" else {"question_timeout_seconds": 300, "answer_timeout_seconds": 600, "enabled": True, "min_players": 2}
    method = game.replace("-", "_")

    def save(updated):
        settings.update(updated)
        return settings.copy()

    monkeypatch.setattr(core, f"get_{method}_settings", lambda: settings.copy(), raising=False)
    monkeypatch.setattr(core, f"set_{method}_settings", save, raising=False)
    initial = client.get(f"/api/game/{game}/settings", headers=headers)
    assert initial.json() == {**settings, "version": 0}
    payload = {**settings, "enabled": False, "min_players": 4}
    updated = client.patch(f"/api/game/{game}/settings", headers=headers, json=payload)
    assert updated.status_code == 200
    assert updated.json() == {**payload, "version": 1}
    conflict = client.patch(f"/api/game/{game}/settings", headers={**headers, "Idempotency-Key": "stale-config"}, json={**payload, "enabled": True})
    assert conflict.status_code == 409
    assert settings["enabled"] is False


@pytest.fixture
def estrus_core_settings(core, monkeypatch):
    settings = {
        "enabled": True,
        "climax_threshold": 100,
        "heat_p0": 50,
        "heat_p1": 30,
        "heat_p2": 20,
        "coin_p0": 50,
        "coin_p1": 30,
        "coin_p2": 20,
        "chop_cooldown_seconds": 0,
        "chopper_rank_quotas": {},
        "combo_chop_enabled": False,
        "g_spot_percent": 10,
        "g_spot_heat_bonus": 20,
        "heat_value_0": 0,
        "heat_value_1": 5,
        "heat_value_2": 10,
        "chopper_coin_p0": 50,
        "chopper_coin_p1": 30,
        "chopper_coin_p2": 20,
        "coins_linked": True,
        "target_daily_limit": 0,
        "chopper_fixed_coins": None,
        "target_fixed_coins": None,
    }

    def set_settings(updated):
        settings.update(updated)
        return settings.copy()

    monkeypatch.setattr(core, "get_estrus_settings", lambda: settings.copy(), raising=False)
    monkeypatch.setattr(core, "set_estrus_settings", set_settings, raising=False)
    return settings


def test_admin_proxies_estrus_deductions_and_limits_with_versioning(client, headers, estrus_core_settings):
    initial = client.get("/api/game/estrus/settings", headers=headers)
    payload = {
        **estrus_core_settings,
        "chopper_coin_p0": 10,
        "chopper_coin_p1": 20,
        "chopper_coin_p2": 70,
        "coins_linked": False,
        "target_daily_limit": 8,
    }

    response = client.patch("/api/game/estrus/settings", headers=headers, json=payload)

    assert initial.status_code == 200
    assert initial.json()["coins_linked"] is True
    assert initial.json()["target_daily_limit"] == 0
    assert response.status_code == 200
    assert response.json() == {**payload, "version": 1}
    assert estrus_core_settings == payload
    assert client.get("/api/game/estrus/settings", headers=headers).json() == response.json()

    stale = client.patch(
        "/api/game/estrus/settings",
        headers={**headers, "Idempotency-Key": "stale-estrus-settings"},
        json={**payload, "target_daily_limit": 9},
    )
    assert stale.status_code == 409
    assert estrus_core_settings == payload


@pytest.mark.parametrize(
    "missing_field",
    ["chopper_coin_p0", "chopper_coin_p1", "chopper_coin_p2", "coins_linked", "target_daily_limit",
     "chopper_rank_quotas", "combo_chop_enabled", "g_spot_percent", "g_spot_heat_bonus",
     "heat_value_0", "heat_value_1", "heat_value_2"],
)
def test_admin_rejects_incomplete_estrus_settings(client, headers, estrus_core_settings, missing_field):
    payload = estrus_core_settings.copy()
    del payload[missing_field]

    response = client.patch("/api/game/estrus/settings", headers=headers, json=payload)

    assert response.status_code == 422


@pytest.mark.parametrize(("deduction", "gain"), [(5, 7), (0, 0), (None, None)])
def test_admin_proxies_estrus_fixed_amounts(client, headers, estrus_core_settings, deduction, gain):
    payload = {
        **estrus_core_settings,
        "chopper_fixed_coins": deduction,
        "target_fixed_coins": gain,
    }

    response = client.patch("/api/game/estrus/settings", headers=headers, json=payload)

    assert response.status_code == 200
    assert response.json() == {**payload, "version": 1}
    assert response.json()["coins_linked"] is True
    assert client.get("/api/game/estrus/settings", headers=headers).json() == response.json()


def test_admin_estrus_fixed_fields_are_optional(client, headers, estrus_core_settings):
    payload = {
        key: value for key, value in estrus_core_settings.items()
        if key not in {"chopper_fixed_coins", "target_fixed_coins"}
    }

    response = client.patch("/api/game/estrus/settings", headers=headers, json=payload)

    assert response.status_code == 200
    assert response.json()["chopper_fixed_coins"] is None
    assert response.json()["target_fixed_coins"] is None
    assert response.json()["coins_linked"] is True


def test_admin_estrus_panel_exposes_deductions_linking_and_target_limit(client):
    script = client.get("/static/admin.js").text

    assert '"estrus-target-daily-limit"' in script
    assert 'id="estrus-coins-linked"' in script
    for probability in (0, 1, 2):
        assert f'"estrus-chopper-coin-p{probability}"' in script
        assert f"chopper_coin_p{probability}: Number" in script
    assert "coins_linked: document.querySelector" in script
    assert "target_daily_limit: Number" in script
    assert ".disabled = chopperFixed || linkedRandom" in script
    assert 'id="estrus-chopper-fixed"' in script
    assert 'id="estrus-target-fixed"' in script
    assert '"estrus-chopper-fixed-coins"' in script
    assert '"estrus-target-fixed-coins"' in script
    assert "chopper_fixed_coins: document.querySelector" in script
    assert "target_fixed_coins: document.querySelector" in script
    assert 'id="estrus-combo"' in script
    assert "combo_chop_enabled: document.querySelector" in script
    assert '"estrus-g-spot-percent"' in script
    assert '"estrus-g-spot-bonus"' in script
    assert "g_spot_percent: Number" in script
    assert "g_spot_heat_bonus: Number" in script
    for heat_value in (0, 1, 2):
        assert f'"estrus-heat-v{heat_value}"' in script
        assert f"heat_value_{heat_value}: Number" in script
    assert "data-estrus-quota" in script
    assert "chopper_rank_quotas: rankQuotas" in script
    assert ".disabled = targetFixed || chopperFixed" in script


def test_admin_proxies_birthday_settings_and_rejects_missing_greet_times(client, headers):
    initial = client.get("/api/game/birthday/settings", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["greet_times"] == ["09:00", "12:00", "17:00"]

    payload = {
        "enabled": True,
        "greet_times": ["09:00", "12:00", "17:00"],
        "preview_enabled": False,
        "preview_time": "18:00",
        "gift_amount": 66,
        "same_day_backfill": True,
        "edit_limit_per_year": 1,
        "checkin_multiplier": 2,
        "shop_discount_percent": 90,
        "lottery_free_tickets": 1,
        "event_reward_bonus_percent": 10,
        "tips_enabled": True,
        "tip_max_amount": 100,
        "tip_window_minutes": 30,
        "anniversary_enabled": True,
        "greet_template": "t1",
        "preview_template": "t2",
        "tips_summary_template": "t3",
    }
    saved = client.patch(
        "/api/game/birthday/settings",
        headers={**headers, "Idempotency-Key": "birthday-settings-1"},
        json=payload,
    )
    assert saved.status_code == 200
    assert saved.json()["greet_times"] == ["09:00", "12:00", "17:00"]
    assert saved.json()["enabled"] is True

    # 回归：greet_times 改版后 required 清单必须同步（曾漏改导致线上保存 422）
    stale = {**payload, "greet_time": "09:00"}
    del stale["greet_times"]
    rejected = client.patch("/api/game/birthday/settings", headers=headers, json=stale)
    assert rejected.status_code == 422


def test_admin_proxies_game_settings(client, headers, core):
    initial = client.get("/api/game/settings", headers=headers)
    updated = client.patch(
        "/api/game/settings",
        headers=headers,
        json={
            "currency_name": "工分",
            "onboarding_bonus": 3,
            "checkin_reward": 7,
            "weekly_attendance_reward": 9,
        },
    )

    assert initial.json()["currency_name"] == "摸鱼币"
    assert updated.json()["currency_name"] == "工分"
    assert updated.json()["version"] == 1
    assert core.game_settings["checkin_reward"] == 7
    assert core.game_settings["weekly_attendance_reward"] == 9


def test_admin_game_settings_modal_includes_company_story_novel_url(client):
    page = client.get("/legacy/").text

    assert 'id="settings-company-story-novel-url"' in page


def test_admin_proxies_profile_settings_and_employee_profile(client, headers, core):
    initial = client.get("/api/game/profile-settings", headers=headers)
    updated = client.patch(
        "/api/game/profile-settings",
        headers={**headers, "Idempotency-Key": "profile-settings-1"},
        json={"edit_cost": 12, "shared_labor": 8, "version": 0},
    )
    shown = client.get("/api/game/users/profile-user/profile", headers=headers)
    saved = client.put(
        "/api/game/users/profile-user/profile",
        headers=headers,
        json={"profile_text": "管理员填写"},
    )
    cleared = client.put(
        "/api/game/users/profile-user/profile",
        headers=headers,
        json={"profile_text": ""},
    )

    assert initial.json() == {"edit_cost": 10, "shared_labor": 5, "version": 0}
    assert updated.json() == {"edit_cost": 12, "shared_labor": 8, "version": 1}
    assert shown.json()["profile_text"] == ""
    assert saved.json()["profile_text"] == "管理员填写"
    assert cleared.json()["profile_text"] == ""
    assert core.personal_profiles["profile-user"] == ""


def test_admin_rejects_invalid_personal_profile_payloads(client, headers):
    assert client.patch(
        "/api/game/profile-settings",
        headers=headers,
        json={"edit_cost": -1, "shared_labor": 5, "version": 0},
    ).status_code == 422
    assert client.put(
        "/api/game/users/profile-user/profile",
        headers=headers,
        json={"profile_text": "字" * 801},
    ).status_code == 422


def test_admin_exposes_personal_profile_controls(client):
    page = client.get("/legacy/").text
    script = client.get("/static/admin.js").text

    assert 'id="profile-settings-card"' in page
    assert 'id="edit-profile-settings"' in page
    assert 'id="profile-settings-edit-cost"' in page
    assert 'id="profile-settings-shared-labor"' in page
    assert 'id="employee-profile-text"' in page
    assert 'id="employee-profile-image"' in page
    assert 'id="employee-profile-image-file"' in page
    assert 'id="upload-employee-profile-image"' in page
    assert 'id="clear-employee-profile-image"' in page
    assert 'maxlength="800"' in page
    assert 'data-personal-profile=' in script
    assert '"/api/game/profile-settings"' in script
    assert '`/api/game/users/${platformId}/profile`' in script
    assert 'Idempotency-Key' in script


def test_admin_exposes_employee_balance_ledger_modal(client):
    page = client.get("/legacy/").text
    script = client.get("/static/admin.js").text

    assert 'id="employee-balance-ledger-modal"' in page
    assert 'id="employee-balance-ledger-summary"' in page
    assert 'id="employee-balance-ledger-list"' in page
    assert 'id="employee-balance-ledger-pagination"' in page
    assert "历史流水从 2026-08-05 起记录" in page
    assert 'data-balance-ledger=' in script
    assert '`/api/game/users/${platformId}/balance-transactions?page=${page}&page_size=20`' in script
    assert "formatSignedAmount" in script
    assert "当前余额" in script
    assert "暂无摸鱼币流水记录" in script
    assert "上一页" in script
    assert "下一页" in script
    assert "读取摸鱼币流水失败" in script
    assert "employeeBalanceLedgerRequestId" in script
    assert 'renderPagination(document.querySelector("#employee-balance-ledger-pagination")' in script


def test_admin_uploads_and_clears_employee_profile_image(
    tmp_path, core, console, websocket_connection, admin_repository, headers
):
    from dzmm_bot.admin.app import create_app

    upload_dir = tmp_path / "profile-uploads"
    client = TestClient(create_app(
        "admin-secret", core, repository=admin_repository,
        console_client=console, websocket_connector=websocket_connection.connect,
        profile_upload_dir=upload_dir,
    ))
    core.personal_profiles["profile-user"] = "个人介绍"

    uploaded = client.post(
        "/api/game/users/profile-user/profile-image",
        headers=headers,
        files={"file": ("profile.png", b"\x89PNG\r\n\x1a\nimage-data", "image/png")},
    )
    task_id = uploaded.json()["id"]
    status_response = client.get(
        f"/api/game/profile-image-uploads/{task_id}", headers=headers
    )
    cleared = client.delete(
        "/api/game/users/profile-user/profile-image", headers=headers
    )

    assert uploaded.status_code == 202
    assert status_response.json()["status"] == "pending"
    assert cleared.status_code == 200
    saved_path = Path(core.last_profile_upload["temp_path"])
    assert saved_path.parent == upload_dir
    assert saved_path.read_bytes() == b"\x89PNG\r\n\x1a\nimage-data"
    if os.name != "nt":  # Windows does not expose POSIX chmod bits.
        assert upload_dir.stat().st_mode & 0o777 == 0o700
        assert saved_path.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize(
    ("filename", "content_size", "mime_type"),
    [
        ("profile.gif", 3, "image/gif"),
        ("profile.png", 12, "image/png"),
        ("profile.png", 10 * 1024 * 1024 + 1, "image/png"),
    ],
)
def test_admin_rejects_invalid_profile_image_upload(
    tmp_path, core, console, websocket_connection, admin_repository, headers,
    filename, content_size, mime_type,
):
    from dzmm_bot.admin.app import create_app

    client = TestClient(create_app(
        "admin-secret", core, repository=admin_repository,
        console_client=console, websocket_connector=websocket_connection.connect,
        profile_upload_dir=tmp_path,
    ))

    response = client.post(
        "/api/game/users/profile-user/profile-image",
        headers=headers,
        files={"file": (filename, b"x" * content_size, mime_type)},
    )

    assert response.status_code == 422
    assert list(tmp_path.iterdir()) == []


def test_admin_rejects_stale_configuration_write(client, headers):
    first = client.patch(
        "/api/game/settings",
        headers=headers,
        json={
            "currency_name": "工分",
            "onboarding_bonus": 3,
            "checkin_reward": 7,
            "weekly_attendance_reward": 9,
        },
    )
    second = client.patch(
        "/api/game/settings",
        headers={**headers, "Idempotency-Key": "stale-settings"},
        json={
            "currency_name": "银元",
            "onboarding_bonus": 3,
            "checkin_reward": 7,
            "weekly_attendance_reward": 9,
        },
    )

    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json()["detail"]["version"] == 1


def test_admin_proxies_activity_settings(client, headers, core):
    initial = client.get("/api/game/activity-settings", headers=headers)
    updated = client.patch(
        "/api/game/activity-settings",
        headers=headers,
        json={
            "rules": core.activity_settings["rules"],
            "report_times": ["09:30", "18:00"],
        },
    )

    assert initial.json()["report_times"] == ["12:00", "16:00", "20:00", "23:59"]
    assert updated.json()["report_times"] == ["09:30", "18:00"]


def test_admin_proxies_hide_and_seek_scene_creation_with_version_and_idempotency(
    client, headers, core
):
    initial = client.get("/api/game/hide-and-seek/settings", headers=headers)
    response = client.post(
        "/api/game/hide-and-seek/scenes",
        headers={
            **headers,
            "If-Match": str(initial.json()["version"]),
            "Idempotency-Key": "hide-scene-1",
        },
        json={"name": "打印区"},
    )

    assert response.status_code == 201
    assert core.hide_and_seek_scenes[0]["name"] == "打印区"
    assert "version" in response.json()


def test_admin_proxies_memory_assessment_settings_with_versioning(client, headers, core):
    initial = client.get("/api/game/memory-assessment/settings", headers=headers)
    response = client.patch(
        "/api/game/memory-assessment/settings",
        headers={
            **headers,
            "If-Match": str(initial.json()["version"]),
            "Idempotency-Key": "memory-assessment-settings-1",
        },
        json={
            **core.memory_assessment_settings,
            "single_recall_seconds": 4,
            "single_answer_timeout_seconds": 12,
            "single_decision_timeout_seconds": 13,
            "duel_base_pool": 6,
        },
    )

    assert initial.status_code == 200
    assert response.status_code == 200
    assert response.json()["single_recall_seconds"] == 4
    assert response.json()["single_answer_timeout_seconds"] == 12
    assert response.json()["single_decision_timeout_seconds"] == 13
    assert response.json()["duel_base_pool"] == 6
    assert response.json()["version"] == 1


def test_admin_proxies_undercover_settings_and_public_session(client, headers, core):
    initial = client.get("/api/game/undercover/settings", headers=headers)
    response = client.patch(
        "/api/game/undercover/settings",
        headers={
            **headers,
            "If-Match": str(initial.json()["version"]),
            "Idempotency-Key": "undercover-settings-1",
        },
        json={
            **core.undercover_settings,
            "vote_seconds": 90,
        },
    )
    session = client.get("/api/game/undercover/session", headers=headers)

    assert initial.status_code == 200
    assert response.status_code == 200
    assert response.json()["vote_seconds"] == 90
    assert response.json()["version"] == 1
    assert session.status_code == 200
    assert session.json()["state"] is None
    assert "roles" not in session.json()


def test_admin_proxies_blame_bomb_configuration_cards_and_session(
    client, headers, core
):
    initial = client.get("/api/game/blame-bomb/settings", headers=headers)
    updated = client.patch(
        "/api/game/blame-bomb/settings",
        headers={
            **headers,
            "If-Match": str(initial.json()["version"]),
            "Idempotency-Key": "blame-settings-1",
        },
        json={**core.blame_bomb_settings, "turn_timeout_seconds": 20},
    )
    created = client.post(
        "/api/game/blame-bomb/incidents",
        headers={
            **headers,
            "If-Match": str(updated.json()["version"]),
            "Idempotency-Key": "blame-incident-1",
        },
        json={
            "name": "咖啡事故",
            "description": "咖啡泼到了报表",
            "keywords": ["咖啡", "报表"],
        },
    )
    incident_id = created.json()["id"]
    changed = client.put(
        f"/api/game/blame-bomb/incidents/{incident_id}",
        headers={
            **headers,
            "If-Match": str(created.json()["version"]),
            "Idempotency-Key": "blame-incident-2",
        },
        json={
            "name": "会议事故",
            "description": "会议材料发错了",
            "keywords": ["会议", "材料"],
            "enabled": False,
        },
    )
    cards = client.get("/api/game/blame-bomb/incidents", headers=headers)
    session = client.get("/api/game/blame-bomb/session", headers=headers)
    ended = client.post("/api/game/blame-bomb/end", headers=headers)
    deleted = client.delete(
        f"/api/game/blame-bomb/incidents/{incident_id}",
        headers={
            **headers,
            "If-Match": str(changed.json()["version"]),
            "Idempotency-Key": "blame-incident-3",
        },
    )

    assert initial.status_code == 200
    assert updated.json()["turn_timeout_seconds"] == 20
    assert created.status_code == 201
    assert changed.json()["enabled"] is False
    assert cards.json()["items"][0]["name"] == "会议事故"
    assert session.json()["state"] is None
    assert ended.json() == {"accepted": True}
    assert deleted.json()["accepted"] is True


def test_admin_exposes_blame_bomb_management_surface(client):
    page = client.get("/legacy/").text
    script = client.get("/static/admin.js").text

    assert 'data-view="blame-bomb"' in page
    assert 'id="blame-bomb-settings-card"' in page
    assert 'id="blame-bomb-session-card"' in page
    assert 'id="blame-incident-list"' in page
    assert 'id="edit-blame-bomb-settings"' in page
    assert 'id="create-blame-incident"' in page
    assert '"/api/game/blame-bomb/settings"' in script
    assert '"/api/game/blame-bomb/session"' in script
    assert '["/甩锅游戏", "/甩锅游戏"]' in script
    assert "explosion_deadline" not in script
    assert "turn_deadline" not in script


def test_admin_page_exposes_activity_settings_modal(client):
    page = client.get("/legacy/").text
    script = client.get("/static/admin.js").text

    assert 'id="edit-activity-settings"' in page
    assert 'id="activity-settings-modal"' in page
    assert "openActivitySettingsModal" in script
    assert "/api/game/activity-settings" in script


def test_admin_relay_updates_a_command_template(client, headers, core):
    response = client.patch(
        "/api/game/command-templates",
        headers=headers,
        json={
            "command": "/打卡",
            "scenario": "checked_in",
            "template": "{昵称} +{打卡奖励}",
        },
    )

    assert response.status_code == 200
    assert response.json()["template"] == "{昵称} +{打卡奖励}"
    assert core.command_definitions[0]["templates"][0]["template"] == "{昵称} +{打卡奖励}"


def test_admin_relay_rejects_a_template_without_required_fields(client, headers):
    response = client.patch(
        "/api/game/command-templates", headers=headers, json={"command": "/余额"}
    )

    assert response.status_code == 422


def test_admin_relay_forwards_core_template_validation_failure(client, headers, core):
    core.template_error = True

    response = client.patch(
        "/api/game/command-templates",
        headers=headers,
        json={
            "command": "/打卡",
            "scenario": "checked_in",
            "template": "{商店列表}",
        },
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "invalid template"}


def test_command_library_keeps_template_scenarios_inside_a_modal(client):
    """Fails if scenario cards return to the command-library main page."""
    page = client.get("/legacy/")
    script = client.get("/static/admin.js")

    assert 'id="template-modal"' in page.text
    assert 'id="template-modal-scenario"' in page.text
    assert 'id="template-modal-input"' in page.text
    assert "data-command-templates" in script.text
    assert "data-variable" in script.text
    assert "closeTemplateModal" in script.text
    assert "/api/game/command-templates" in script.text


def test_admin_page_exposes_game_settings_navigation_and_modal(client):
    page = client.get("/legacy/").text
    script = client.get("/static/admin.js").text

    assert 'data-view="settings"' in page
    assert 'id="settings-view"' in page
    assert 'id="settings-modal"' in page
    assert "/api/game/settings" in script


def test_gameplay_settings_is_not_hidden_with_the_overview_view(client):
    """Fails if the gameplay settings view is nested inside the overview view."""

    class ViewParentParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.stack = []
            self.parents = {}

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if attributes.get("id") == "settings-view":
                self.parents["settings-view"] = self.stack[-1] if self.stack else None
            self.stack.append((tag, attributes))

        def handle_endtag(self, tag):
            for index in range(len(self.stack) - 1, -1, -1):
                if self.stack[index][0] == tag:
                    del self.stack[index:]
                    return

    parser = ViewParentParser()
    parser.feed(client.get("/legacy/").text)

    assert parser.parents["settings-view"] == (
        "div",
        {"class": "dashboard-views"},
    )


def test_status_returns_only_safe_operational_fields(client, headers):
    response = client.get("/api/status", headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "state": "healthy",
        "last_heartbeat": "2026-08-04T12:00:00Z",
        "listening": True,
        "listening_desired": True,
        "bot_delivery_state": "unknown",
        "bot_delivery_error": None,
        "queue_counts": {"inbound": 2, "outbound": 1},
    }
    assert "cookie" not in response.text.lower()
    assert "profile" not in response.text.lower()


def test_operations_report_requires_auth_and_relays_filters(client, headers):
    endpoint = "/api/reports/operations"
    group = "00000000-0000-0000-0000-000000000001"
    assert client.get(endpoint).status_code == 401
    response = client.get(endpoint, headers=headers, params={"days": 7, "group_chat_id": group})
    assert response.status_code == 200
    assert response.json() == {"days": "7", "group_chat_id": group}
    assert client.get(endpoint, headers=headers, params={"days": 3}).status_code == 422
    assert 'data-view="operations-reports"' in client.get("/legacy/").text


def test_concrete_core_client_uses_aggregate_status_endpoint():
    from dzmm_bot.admin.core_client import CoreClient

    def handle(request):
        assert request.headers["X-Core-Token"] == "core-secret"
        assert request.url.path == "/internal/status"
        return httpx.Response(
            200,
            json={
                "state": "auth_required",
                "last_heartbeat": "2026-08-04T12:00:00Z",
                "queue_counts": {
                    "inbound_accepted": 3,
                    "outbound_pending": 2,
                    "worker_commands_pending": 1,
                },
            },
        )

    transport = httpx.MockTransport(handle)
    http_client = httpx.Client(
        base_url="http://127.0.0.1:18120",
        headers={"X-Core-Token": "core-secret"},
        transport=transport,
    )

    assert CoreClient("unused", "unused", client=http_client).status() == {
        "state": "auth_required",
        "last_heartbeat": "2026-08-04T12:00:00Z",
        "queue_counts": {
            "inbound_accepted": 3,
            "outbound_pending": 2,
            "worker_commands_pending": 1,
        },
    }


def test_concrete_core_client_requests_employee_balance_ledger_page():
    from dzmm_bot.admin.core_client import CoreClient

    def handle(request):
        assert request.headers["X-Core-Token"] == "core-secret"
        assert request.url.path == "/internal/game/users/user-1/balance-transactions"
        assert dict(request.url.params) == {"page": "2", "page_size": "20"}
        return httpx.Response(200, json={"items": [], "total": 0})

    transport = httpx.MockTransport(handle)
    http_client = httpx.Client(
        base_url="http://127.0.0.1:18120",
        headers={"X-Core-Token": "core-secret"},
        transport=transport,
    )

    result = CoreClient("unused", "unused", client=http_client).list_balance_transactions(
        "user-1", 2, 20
    )

    assert result == {"items": [], "total": 0}


def test_concrete_core_client_requests_memory_guild_history_page():
    from dzmm_bot.admin.core_client import CoreClient

    def handle(request):
        assert request.url.path == "/internal/game/memory-assessment/guild/history"
        assert dict(request.url.params) == {"page": "2", "page_size": "10"}
        return httpx.Response(
            200,
            json={"items": [], "total": 0, "page": 2, "page_size": 10},
        )

    client = CoreClient(
        "unused",
        "unused",
        client=httpx.Client(
            base_url="http://127.0.0.1:18120",
            transport=httpx.MockTransport(handle),
        ),
    )

    assert client.list_memory_guild_history(2, 10)["page"] == 2


def test_concrete_core_client_gets_and_sets_texas_holdem_settings():
    from dzmm_bot.admin.core_client import CoreClient

    settings = {
        "enabled": True,
        "minimum_players": 2,
        "maximum_players": 9,
        "minimum_buy_in": 20,
        "maximum_buy_in": 200,
        "daily_start_limit": 1,
        "signup_timeout_seconds": 120,
        "action_timeout_seconds": 120,
        "small_blind_percent": 5,
        "big_blind_percent": 10,
    }
    methods = []

    def handle(request):
        assert request.headers["X-Core-Token"] == "core-secret"
        assert request.url.path == "/internal/game/texas-holdem/settings"
        methods.append(request.method)
        if request.method == "PATCH":
            assert json.loads(request.content) == settings
        return httpx.Response(200, json=settings)

    http_client = httpx.Client(
        base_url="http://127.0.0.1:18120",
        headers={"X-Core-Token": "core-secret"},
        transport=httpx.MockTransport(handle),
    )
    core = CoreClient("unused", "unused", client=http_client)

    assert core.get_texas_holdem_settings() == settings
    assert core.set_texas_holdem_settings(settings) == settings
    assert methods == ["GET", "PATCH"]




def test_concrete_core_client_gets_and_sets_club_economy_settings():
    from dzmm_bot.admin.core_client import CoreClient

    listing = {"items": [{"game": "mahjong", "coin_stakes": [5, 10, 20], "rake_percent": 20}]}
    update = {"game": "mahjong", "coin_stakes": [10, 50], "rake_percent": 15}

    def handle(request):
        assert request.headers["X-Core-Token"] == "core-secret"
        assert request.url.path == "/internal/game/club/economy-settings"
        if request.method == "PATCH":
            assert json.loads(request.content) == update
            return httpx.Response(200, json=update)
        return httpx.Response(200, json=listing)

    core = CoreClient(
        "unused", "unused",
        client=httpx.Client(
            base_url="http://127.0.0.1:18120",
            headers={"X-Core-Token": "core-secret"},
            transport=httpx.MockTransport(handle),
        ),
    )

    assert core.get_club_economy_settings() == listing
    assert core.set_club_economy_settings(update) == update

def test_concrete_core_client_uses_dark_market_contract_paths():
    from dzmm_bot.admin.core_client import CoreClient

    calls = []

    def handle(request):
        calls.append((request.method, request.url.path, dict(request.url.params)))
        if request.url.path.endswith("/force-delist"):
            return httpx.Response(200, json={"status": "force_delisted"})
        if "/complaint/" in request.url.path:
            return httpx.Response(200, json={"status": "approved"})
        if request.url.path.endswith("/settings"):
            return httpx.Response(200, json={"enabled": True, "version": 0})
        if request.url.path.endswith("/listings"):
            return httpx.Response(200, json={"items": [], "total": 0})
        return httpx.Response(200, json={"id": "listing-1"})

    http_client = httpx.Client(
        base_url="http://127.0.0.1:18120",
        headers={"X-Core-Token": "core-secret"},
        transport=httpx.MockTransport(handle),
    )
    core = CoreClient("unused", "unused", client=http_client)
    core.get_dark_market_settings()
    core.set_dark_market_settings({"enabled": True, "expected_version": 0})
    core.list_dark_market_listings("active", 2, 10)
    core.get_dark_market_listing("listing-1")
    core.force_delist_dark_market_listing("listing-1")
    core.review_dark_market_complaint(
        "listing-1", True, "董事甲", "2026-08-26T12:00:00+08:00"
    )

    assert calls == [
        ("GET", "/internal/game/dark-market/settings", {}),
        ("PATCH", "/internal/game/dark-market/settings", {}),
        (
            "GET",
            "/internal/game/dark-market/listings",
            {"page": "2", "page_size": "10", "status": "active"},
        ),
        ("GET", "/internal/game/dark-market/listings/listing-1", {}),
        (
            "POST",
            "/internal/game/dark-market/listings/listing-1/force-delist",
            {},
        ),
        (
            "POST",
            "/internal/game/dark-market/listings/listing-1/complaint/approve",
            {},
        ),
    ]


def test_novnc_websocket_connector_targets_only_loopback():
    from dzmm_bot.admin.core_client import NoVNCWebSocketConnector

    calls = []
    expected_connection = object()

    def connect(uri, *, subprotocols=None):
        calls.append((uri, subprotocols))
        return expected_connection

    connector = NoVNCWebSocketConnector(port=16080, connect=connect)

    assert connector("/websockify", subprotocols=["binary"]) is expected_connection
    assert calls == [
        ("ws://127.0.0.1:16080/websockify", ["binary"]),
    ]


@pytest.mark.parametrize(
    ("action", "command"),
    [
        ("start", "resume_listening"),
        ("stop", "pause_listening"),
        ("restart", "restart_browser"),
    ],
)
def test_worker_actions_create_durable_core_commands(
    client, headers, core, action, command
):
    response = client.post(f"/api/worker/{action}", headers=headers)

    assert response.status_code == 202
    assert response.json() == {
        "id": "command-1",
        "command": command,
        "status": "pending",
    }
    assert core.commands == [command]


def test_login_start_creates_only_durable_command_when_auth_required(
    client, headers, core
):
    core.login_state_value = "auth_required"

    response = client.post("/api/login/start", headers=headers)

    assert response.status_code == 202
    assert core.commands == ["start_auth"]


def test_login_start_allows_shared_verification_when_bot_requires_captcha(
    client, headers, core
):
    core.login_state_value = "ready"
    core.bot_delivery_state = "captcha_required"
    core.bot_delivery_error = "captcha_required"

    response = client.post("/api/login/start", headers=headers)

    assert response.status_code == 202
    assert core.commands == ["start_auth"]


def test_admin_page_shows_bot_delivery_status(client):
    page = client.get("/legacy/")

    assert 'id="bot-delivery-state"' in page.text
    assert 'id="bot-delivery-help"' in page.text


def test_login_start_rejects_other_states(client, headers, core):
    core.login_state_value = "ready"

    response = client.post("/api/login/start", headers=headers)

    assert response.status_code == 409
    assert core.commands == []


def test_login_finish_creates_only_durable_command_during_auth(
    client, headers, core
):
    core.login_state_value = "auth_in_progress"
    core.manual_login_lease = {
        "operator_id": "super_admin",
        "operator_name": "超级管理员",
        "expires_at": "2026-08-05T12:03:00+08:00",
    }

    response = client.post("/api/login/finish", headers=headers)

    assert response.status_code == 202
    assert core.commands == ["finish_auth"]


def test_login_console_is_proxied_only_during_auth(
    client, headers, core, console
):
    blocked = client.get("/login-console", headers=headers)
    core.login_state_value = "auth_in_progress"
    assign_super_login_lease(core)
    client.post("/api/session", headers=headers)
    allowed = client.get("/login-console")

    assert blocked.status_code == 401
    assert allowed.status_code == 200
    assert 'src="app/ui.js"' in allowed.text
    assert console.requests == ["/vnc.html"]


def test_console_rejects_token_without_current_console_session(client, headers, core):
    core.login_state_value = "auth_in_progress"
    assign_super_login_lease(core)

    response = client.get("/login-console", headers=headers)

    assert response.status_code == 401


def test_admin_token_creates_httponly_console_session_without_url_secret(
    client, headers, core
):
    core.manual_login_lease = {
        "operator_id": "super_admin",
        "operator_name": "超级管理员",
        "expires_at": "2026-08-05T12:03:00+08:00",
    }
    response = client.post("/api/session", headers=headers)

    assert response.status_code == 204
    cookie = response.headers["set-cookie"]
    assert "dzmm_admin_session=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Path=/login-console" in cookie
    assert "admin-secret" not in cookie
    assert "admin-secret" not in response.headers.get("location", "")


def test_console_session_authenticates_root_and_relative_assets(
    client, headers, core, console
):
    core.manual_login_lease = {
        "operator_id": "super_admin",
        "operator_name": "超级管理员",
        "expires_at": "2026-08-05T12:03:00+08:00",
    }
    client.post("/api/session", headers=headers)
    core.login_state_value = "auth_in_progress"

    root = client.get("/login-console")
    asset = client.get("/login-console/app/ui.js")

    assert root.status_code == 200
    assert root.url.path == "/login-console/"
    assert root.url.params["path"] == "login-console/websockify"
    assert asset.status_code == 200
    assert asset.text == "export const ui = true;"
    assert console.requests == ["/vnc.html", "/app/ui.js"]


def test_console_root_forces_authenticated_novnc_websocket_path(
    client, headers, core
):
    assign_super_login_lease(core)
    client.post("/api/session", headers=headers)
    core.login_state_value = "auth_in_progress"

    response = client.get("/login-console/?path=websockify")

    assert response.status_code == 200
    assert response.url.params["path"] == "login-console/websockify"


def test_console_root_redirects_duplicate_attacker_first_path(
    client, headers, core, console
):
    assign_super_login_lease(core)
    client.post("/api/session", headers=headers)
    core.login_state_value = "auth_in_progress"

    response = client.get(
        "/login-console/?path=attacker&path=login-console%2Fwebsockify",
        follow_redirects=False,
    )

    assert response.status_code == 307
    assert response.headers["location"] == (
        "/login-console/?path=login-console%2Fwebsockify"
    )
    assert console.requests == []


def test_console_assets_reject_session_when_auth_is_not_active(
    client, headers, core
):
    assign_super_login_lease(core)
    client.post("/api/session", headers=headers)
    core.login_state_value = "ready"

    assert client.get("/login-console/app/ui.js").status_code == 409


def test_console_asset_proxy_preserves_upstream_not_found(client, headers, core):
    assign_super_login_lease(core)
    client.post("/api/session", headers=headers)
    core.login_state_value = "auth_in_progress"

    response = client.get("/login-console/missing.js")

    assert response.status_code == 404
    assert response.text == "not found"


def test_console_websocket_requires_session_and_active_auth(
    client, headers, core, websocket_connection
):
    core.login_state_value = "auth_in_progress"
    with pytest.raises(WebSocketDisconnect) as missing_session:
        with client.websocket_connect("/login-console/websockify"):
            pass
    assert missing_session.value.code == 4401

    assign_super_login_lease(core)
    client.post("/api/session", headers=headers)
    core.login_state_value = "ready"
    with pytest.raises(WebSocketDisconnect) as wrong_state:
        with client.websocket_connect("/login-console/websockify"):
            pass
    assert wrong_state.value.code == 4409

    core.login_state_value = "auth_in_progress"
    with client.websocket_connect(
        "/login-console/websockify", subprotocols=["binary"]
    ) as websocket:
        assert websocket.accepted_subprotocol == "binary"
        assert websocket.receive_bytes() == b"server-frame"

    assert websocket_connection.paths == [("/websockify", ["binary"])]


def test_index_contains_status_fields_and_only_declared_actions(client):
    response = client.get("/legacy/")

    assert response.status_code == 200
    assert "last-heartbeat" in response.text
    assert "queue-counts" in response.text
    assert "listener-state" in response.text
    assert "listener-help" in response.text
    assert "群聊平台适配器尚未配置" not in response.text

    class ListenerControlParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.controls = {}

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            control_id = attributes.get("id")
            if control_id in {"start-listening", "pause-listening"}:
                self.controls[control_id] = attributes

    parser = ListenerControlParser()
    parser.feed(response.text)
    assert parser.controls == {
        "start-listening": {
            "id": "start-listening",
            "data-action": "/api/worker/start",
            "type": "button",
        },
        "pause-listening": {
            "id": "pause-listening",
            "data-action": "/api/worker/stop",
            "type": "button",
        },
    }
    for path in (
        "/api/worker/start",
        "/api/worker/stop",
        "/api/worker/restart",
        "/api/login/start",
        "/api/login/finish",
    ):
        assert path in response.text


def test_admin_configures_random_event_settings_and_creates_scene(client, headers, core):
    notice_groups = ["3f80687e-6cfc-4323-a5ed-18ef2e603ec3"]
    invite_urls = {notice_groups[0]: "https://www.aikda.com/invite/event-code"}
    settings = client.patch(
        "/api/game/random-events/settings",
        headers=headers,
        json={
            "schedule_times": ["10:00", "14:00"],
            "signup_notice_template": "可选身份：{可选身份}",
            "signup_timeout_minutes": 15,
            "reminder_interval_minutes": 5,
            "signup_allowed_commands": ["/加入", "/退出"],
            "in_progress_allowed_commands": ["/退出"],
            "blocked_message": "当前有随机事件发生，监事不会处理。",
            "submission_enabled": True,
            "submission_draft_timeout_minutes": 45,
            "submission_max_participants": 88,
            "submission_default_target_rounds": 15,
            "submission_default_event_reward": 30,
            "global_completion_reward": 30,
            "submission_approval_reward": 11,
            "tipping_duration_seconds": 180,
            "vote_enabled": True,
            "vote_close_offset_minutes": 15,
            "vote_broadcast_interval_minutes": 45,
            "vote_random_candidates": 4,
            "vote_ad_slot_limit": 2,
            "vote_fallback_minutes": 20,
            "vote_allow_change": False,
            "signup_notice_group_ids": notice_groups,
            "signup_invite_urls": invite_urls,
        },
    )
    scene = client.post(
        "/api/game/random-events/scenes",
        headers={**headers, "Idempotency-Key": "scene-create", "If-Match": "1"},
        json={
            "name": "茶水间",
            "signup_text": "今天的公司茶水间随机事件来啦，快点加入吧。",
            "openings": ["咖啡机突然发出一声巨响。"],
            "reward": 30,
            "target_rounds": 15,
            "seats": [{"role": "员工", "capacity": 2}],
        },
    )

    assert settings.status_code == 200
    assert settings.json()["version"] == 1
    assert core.random_event_settings["submission_draft_timeout_minutes"] == 45
    assert core.random_event_settings["global_completion_reward"] == 30
    assert core.random_event_settings["tipping_duration_seconds"] == 180
    assert core.random_event_settings["vote_enabled"] is True
    assert core.random_event_settings["vote_close_offset_minutes"] == 15
    assert core.random_event_settings["vote_broadcast_interval_minutes"] == 45
    assert core.random_event_settings["vote_random_candidates"] == 4
    assert core.random_event_settings["vote_ad_slot_limit"] == 2
    assert core.random_event_settings["vote_fallback_minutes"] == 20
    assert core.random_event_settings["vote_allow_change"] is False
    assert core.random_event_settings["signup_notice_group_ids"] == notice_groups
    assert core.random_event_settings["signup_invite_urls"] == invite_urls
    assert scene.status_code == 201
    assert scene.json()["name"] == "茶水间"
    assert scene.json()["openings"] == ["咖啡机突然发出一声巨响。"]
    assert client.get("/api/game/random-events/scenes", headers=headers).json()["items"]


def test_admin_random_event_submission_review_is_visible_and_actionable(
    client, headers, core
):
    core.random_event_submissions.append(
        {
            "id": "submission-1",
            "number": "RE-0001",
            "status": "pending",
            "content": {
                "scene_name": "夜班文件失踪案",
                "signup_text": "夜班文件不见了，快来报名。",
                "participant_count": 2,
                "roles": [
                    {"name": "调查员", "capacity": 1},
                    {"name": "目击者", "capacity": 1},
                ],
                "events": [
                    {"name": "档案室", "opening_text": "{调查员}开始寻找文件。"}
                ],
            },
            "target_rounds": 15,
            "event_reward": 30,
            "approval_reward": 10,
            "submitter": {"display_name": "投稿人", "employee_number": 15},
            "submitted_at": "2026-08-15T10:00:00+08:00",
            "reviewer": None,
            "rejection_reason": None,
        }
    )

    listed = client.get(
        "/api/game/random-events/submissions?status=pending", headers=headers
    )
    approved = client.post(
        "/api/game/random-events/submissions/submission-1/approve",
        headers={**headers, "Idempotency-Key": "approve-submission-1"},
    )

    assert listed.status_code == 200
    assert listed.json()["items"][0]["number"] == "RE-0001"
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"


def test_random_event_submission_admin_controls_are_rendered(client):
    page = client.get("/legacy/").text

    assert 'data-management-tab="submissions"' in page
    assert 'id="random-event-submission-list"' in page
    assert 'id="random-event-submission-modal"' in page
    assert 'id="random-event-submission-enabled"' in page


def test_random_event_history_controls_are_rendered(client):
    page = client.get("/legacy/").text
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'data-management-tab="history"' in page
    assert 'id="random-event-history-list"' in page
    assert 'id="random-event-history-status"' in page
    assert 'id="random-event-history-group"' in page
    assert 'id="random-event-history-start-date"' in page
    assert 'id="random-event-history-end-date"' in page
    assert 'id="random-event-history-page-size"' in page
    assert "/api/game/random-events/history" in script
    assert "/api/group-chats?include_deleted=true" in script
    assert "randomEventHistoryRequestId" in script


def test_random_event_scene_validation_identifies_missing_fields(client, headers):
    response = client.post(
        "/api/game/random-events/scenes",
        headers=headers,
        json={"name": "茶水间"},
    )

    assert response.status_code == 422
    assert "signup_text" in response.json()["detail"]


def test_admin_can_add_and_remove_today_random_event(client, headers):
    group_id = "3f80687e-6cfc-4323-a5ed-18ef2e603ec3"
    payload = {
        "scene_id": "scene-1",
        "event_name": "咖啡事故",
        "scheduled_at": "2026-08-04T21:00:00+08:00",
    }
    missing_group = client.post("/api/game/random-events/today", headers=headers, json=payload)
    assert missing_group.status_code == 422

    created = client.post(
        "/api/game/random-events/today",
        headers={**headers, "Idempotency-Key": "event-create", "If-Match": "0"},
        json={**payload, "group_chat_id": group_id},
    )

    assert created.status_code == 200
    assert created.json()["status"] == "pending"
    assert created.json()["group_chat_id"] == group_id
    deleted = client.delete(
        f"/api/game/random-events/today/{created.json()['id']}",
        headers={
            **headers,
            "Idempotency-Key": "event-delete",
            "If-Match": str(created.json()["version"]),
        },
    )
    assert deleted.json()["accepted"] is True


def test_admin_proxies_random_event_history_filters(core, client, headers):
    core.random_event_history.append(
        {
            "id": "history-1",
            "group_chat_id": "group-1",
            "event_date": "2026-08-01",
            "scheduled_at": "2026-08-01T20:00:00+08:00",
            "status": "ended",
            "scene_name": "茶水间",
            "event_name": "咖啡事故",
            "is_cross_day": False,
            "has_details": True,
        }
    )

    response = client.get(
        "/api/game/random-events/history",
        headers=headers,
        params={
            "status": "ended",
            "group_chat_id": "group-1",
            "start_date": "2026-08-01",
            "end_date": "2026-08-02",
            "page": 1,
            "page_size": 10,
        },
    )

    assert response.status_code == 200
    assert response.json()["items"][0]["has_details"] is True
    assert core.random_event_history_requests == [
        ("ended", "group-1", "2026-08-01", "2026-08-02", 1, 10)
    ]


def test_random_event_scene_modal_uses_split_copy_fields(client):
    page = client.get("/legacy/").text

    assert 'id="random-event-scene-signup"' in page
    assert 'id="random-event-scene-openings"' in page


def test_random_event_settings_modal_exposes_command_permissions(client):
    page = client.get("/legacy/").text
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'id="random-event-blocked-message"' in page
    assert 'id="random-event-tipping-duration"' in page
    assert 'id="random-event-signup-notice-groups"' in page
    assert "开放报名、正式开演和开放打赏时，各向所选群聊发送一次提醒。" in page
    assert 'id="random-event-signup-invite-urls"' in page
    assert 'id="random-event-signup-command-permissions"' in page
    assert 'id="random-event-progress-command-permissions"' in page
    assert "tipping_duration_seconds" in script
    assert 'tipping: "打赏中"' in script
    assert "tipping_deadline" in script
    assert "tip_total" in script


def test_admin_exposes_hide_and_seek_configuration_surface(client):
    page = client.get("/legacy/").text
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'data-view="hide-and-seek"' in page
    assert 'id="hide-and-seek-view"' in page
    assert 'id="hide-and-seek-settings-modal"' in page
    assert "loadHideAndSeek" in script
    assert '"/api/game/hide-and-seek/settings"' in script


def test_admin_exposes_memory_assessment_configuration_surface(client):
    page = client.get("/legacy/").text
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'data-view="memory-assessment"' in page
    assert 'id="memory-assessment-settings-modal"' in page
    assert "loadMemoryAssessment" in script
    assert '"/api/game/memory-assessment/settings"' in script


def test_admin_exposes_undercover_configuration_surface(client):
    page = client.get("/legacy/").text
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'data-view="undercover"' in page
    assert 'id="undercover-view"' in page
    assert 'id="undercover-settings-modal"' in page
    assert "loadUndercover" in script
    assert '"/api/game/undercover/settings"' in script
    assert '"/api/game/undercover/session"' in script


def test_admin_serves_and_saves_ai_assistant_settings(client, headers, core):
    response = client.get("/api/ai-assistant/settings", headers=headers)

    assert response.status_code == 200
    assert response.json()["trigger_prefixes"] == ["@总监事"]
    assert "key" not in response.text.lower()

    saved = client.patch(
        "/api/ai-assistant/settings",
        headers={
            **headers,
            "Idempotency-Key": "ai-settings-save-1",
            "If-Match": str(response.json()["version"]),
        },
        json={
            **{key: value for key, value in response.json().items() if key != "version"},
            "enabled": True,
            "trigger_prefixes": ["@总监事", "/总监事", "/饭饭"],
        },
    )

    assert saved.status_code == 200
    assert saved.json()["enabled"] is True
    assert core.ai_assistant_settings["enabled"] is True
    assert core.ai_assistant_settings["trigger_prefixes"] == [
        "@总监事", "/总监事", "/饭饭"
    ]
    assert all(
        set(quota) == {"rank_id", "daily_limit"}
        for quota in core.ai_assistant_settings_request["quotas"]
    )


def test_admin_exposes_ai_assistant_configuration_surface(client):
    page = client.get("/legacy/").text
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'data-view="ai-assistant"' in page
    assert 'id="ai-assistant-settings-modal"' in page
    assert "每日调用上限" in page
    assert 'id="ai-assistant-trigger-prefixes"' in page
    assert 'id="ai-assistant-max-chars" type="number" min="1" max="10000"' in page
    assert '"/api/ai-assistant/settings"' in script


def test_admin_static_assets_disable_browser_cache(client):
    response = client.get("/static/admin.js")

    assert response.headers["cache-control"] == "no-store"


def test_admin_serves_random_event_submission_url_helper_without_cache(client):
    response = client.get("/static/admin_urls.js")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.headers["cache-control"] == "no-store"


def test_admin_index_disables_browser_cache(client):
    response = client.get("/legacy/")

    assert response.headers["cache-control"] == "no-store"


def test_admin_uses_standard_toast_notifications(client):
    page = client.get("/legacy/").text
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'id="notification-region"' in page
    assert "showNotification" in script


def test_status_refresh_does_not_show_a_success_notification():
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")
    refresh = script.split("async function refresh()", 1)[1].split(
        "async function submitAction", 1
    )[0]

    assert 'setResult("状态已更新", "success")' not in refresh


def test_random_event_details_modal_keeps_header_visible_and_scrolls_entries(client):
    page = client.get("/legacy/").text
    stylesheet = Path("src/dzmm_bot/admin/static/admin.css").read_text(encoding="utf-8")

    assert 'class="template-modal-card event-details-modal-card"' in page
    assert ".event-details-modal-card" in stylesheet
    assert "#random-event-details-list" in stylesheet
    assert "overflow-y: auto" in stylesheet


def test_random_event_rules_modal_uses_internal_scroll_for_long_settings(client):
    page = client.get("/legacy/").text
    stylesheet = Path("src/dzmm_bot/admin/static/admin.css").read_text(encoding="utf-8")

    assert 'class="template-modal-card random-event-settings-modal-card"' in page
    assert ".random-event-settings-modal-card" in stylesheet
    assert "max-height: calc(100vh - 40px)" in stylesheet
    assert "overflow-y: auto" in stylesheet


def test_random_event_scene_script_submits_openings_list():
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert "signup_text: signupText" in script
    assert "openings" in script


def test_random_event_scene_script_renders_role_variable_buttons():
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert "renderRandomEventSceneOpeningVariables" in script
    assert "data-random-event-role-variable" in script


def test_random_event_script_offers_template_and_today_actions():
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert "data-random-event-name" in script
    assert "data-trigger-random-event" in script
    assert "openRandomEventDetailsModal" in script


def test_admin_account_list_bypasses_browser_cache():
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'requestGame("/api/admins", {cache: "no-store"})' in script


def test_admin_styles_define_unified_management_components():
    stylesheet = Path("src/dzmm_bot/admin/static/admin.css").read_text(encoding="utf-8")

    for selector in (
        ".management-tabs",
        ".management-tab",
        ".management-pane",
        ".list-toolbar",
        ".list-scroll",
        ".page-size-select",
        ".data-table",
        ".status-badge",
    ):
        assert selector in stylesheet
    assert "max-height" in stylesheet
    assert "overflow-y: auto" in stylesheet


def test_admin_groups_management_content_into_tabs_and_bounded_lists(client):
    page = client.get("/legacy/").text

    assert 'data-management-tabs="events"' in page
    assert 'data-management-tab="today"' in page
    assert 'data-management-pane="scenes"' in page
    assert 'class="list-scroll"' in page
    assert 'class="list-toolbar"' in page


def test_admin_script_supports_tabs_and_configurable_page_sizes():
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert "function initializeManagementTabs()" in script
    assert "function renderPageSizeControl(" in script
    assert "const pageSizeOptions = [5, 10, 15, 20, 50]" in script
    assert "function renderLocalPagination(" in script


def test_admin_script_supports_management_filters_and_status_badges():
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert "function initializeListFilters()" in script
    assert "function statusBadge(" in script
    assert 'data-list-filter="commands"' in Path("src/dzmm_bot/admin/templates/index.html").read_text(encoding="utf-8")
    assert 'data-list-filter="employees"' in Path("src/dzmm_bot/admin/templates/index.html").read_text(encoding="utf-8")
    assert 'data-list-filter="random-event-scenes"' in Path("src/dzmm_bot/admin/templates/index.html").read_text(encoding="utf-8")
    assert 'data-list-page-size="shop"' in Path("src/dzmm_bot/admin/templates/index.html").read_text(encoding="utf-8")
    assert 'data-list-page-size="ranks"' in Path("src/dzmm_bot/admin/templates/index.html").read_text(encoding="utf-8")


def test_admin_employee_ui_supports_platform_nickname_refresh():
    page = Path("src/dzmm_bot/admin/templates/index.html").read_text(encoding="utf-8")
    script = Path("src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'id="refresh-platform-nicknames"' in page
    assert "employee.platform_nickname" in script
    assert '"/api/game/users/platform-nickname-refreshes"' in script


def test_admin_updates_random_event_scene_with_named_events(client, headers):
    created = client.post(
        "/api/game/random-events/scenes",
        headers=headers,
        json={
            "name": "茶水间",
            "signup_text": "报名",
            "events": [{"name": "咖啡事故", "opening_text": "开场"}],
            "reward": 30,
            "target_rounds": 15,
            "seats": [{"role": "员工", "capacity": 1}],
        },
    )
    scene = created.json()

    updated = client.put(
        f"/api/game/random-events/scenes/{scene['id']}",
        headers={
            **headers,
            "Idempotency-Key": "test-request-update",
            "If-Match": str(scene["version"]),
        },
        json={**scene, "events": [{"name": "新事件", "opening_text": "新开场"}]},
    )

    assert created.status_code == 201
    assert updated.status_code == 200
    assert updated.json()["events"][0]["name"] == "新事件"


def test_admin_proxies_versioned_number_bomb_settings(client, headers, core):
    initial = client.get("/api/game/number-bomb/settings", headers=headers)
    updated = client.patch(
        "/api/game/number-bomb/settings",
        headers={
            **headers,
            "If-Match": str(initial.json()["version"]),
            "Idempotency-Key": "number-bomb-timeout-1",
        },
        json={
            "enabled": False,
            "signup_timeout_minutes": 3,
            "reminder_interval_seconds": 20,
        },
    )

    assert initial.json()["signup_timeout_minutes"] == 2
    assert updated.json()["enabled"] is False
    assert updated.json()["reminder_interval_seconds"] == 20
    assert updated.json()["version"] == initial.json()["version"] + 1
    assert core.number_bomb_settings == {
        "enabled": False,
        "signup_timeout_minutes": 3,
        "reminder_interval_seconds": 20,
    }


def test_admin_proxies_versioned_texas_holdem_settings(client, headers, core):
    initial = client.get("/api/game/texas-holdem/settings", headers=headers)
    payload = {
        **core.texas_holdem_settings,
        "enabled": False,
        "signup_timeout_seconds": 180,
        "action_timeout_seconds": 90,
    }
    updated = client.patch(
        "/api/game/texas-holdem/settings",
        headers={
            **headers,
            "If-Match": str(initial.json()["version"]),
            "Idempotency-Key": "texas-holdem-settings-1",
        },
        json=payload,
    )

    assert updated.status_code == 200
    assert updated.json()["enabled"] is False
    assert updated.json()["action_timeout_seconds"] == 90
    assert core.texas_holdem_settings == {**payload,"deathmatch_maximum_buy_in":100,"deathmatch_blind_increase_hands":3}


def test_admin_rejects_invalid_texas_holdem_settings_before_relay(client, headers, core):
    initial = client.get("/api/game/texas-holdem/settings", headers=headers)
    original = dict(core.texas_holdem_settings)
    invalid = {**original, "minimum_players": 8, "maximum_players": 3}

    response = client.patch(
        "/api/game/texas-holdem/settings",
        headers={
            **headers,
            "If-Match": str(initial.json()["version"]),
            "Idempotency-Key": "texas-holdem-settings-invalid",
        },
        json=invalid,
    )

    assert response.status_code == 422
    assert core.texas_holdem_settings == original








def test_admin_proxies_versioned_club_economy_settings(client, headers, core):
    initial = client.get("/api/game/club/economy-settings", headers=headers)
    assert initial.status_code == 200
    assert len(initial.json()["items"]) == 8
    payload = {"game": "mahjong", "coin_stakes": [10, 50, 100], "rake_percent": 15}

    updated = client.patch(
        "/api/game/club/economy-settings",
        headers={
            **headers,
            "If-Match": str(initial.json()["version"]),
            "Idempotency-Key": "club-economy-mahjong-1",
        },
        json=payload,
    )

    assert updated.status_code == 200
    assert updated.json()["coin_stakes"] == [10, 50, 100]
    assert core.club_economy_settings["items"][0] == payload

@pytest.mark.parametrize(
    "payload",
    [
        {"game": "unknown", "coin_stakes": [5], "rake_percent": 20},
        {"game": "mahjong", "coin_stakes": [10, 5], "rake_percent": 20},
        {"game": "mahjong", "coin_stakes": [5, 5], "rake_percent": 20},
        {"game": "mahjong", "coin_stakes": [1, 2, 3, 4, 5, 6, 7], "rake_percent": 20},
        {"game": "mahjong", "coin_stakes": [5], "rake_percent": 101},
    ],
)
def test_admin_rejects_invalid_club_economy_settings(client, headers, core, payload):
    initial = client.get("/api/game/club/economy-settings", headers=headers)
    original = json.loads(json.dumps(core.club_economy_settings))
    response = client.patch(
        "/api/game/club/economy-settings",
        headers={
            **headers,
            "If-Match": str(initial.json()["version"]),
            "Idempotency-Key": f"club-economy-invalid-{payload['game']}-{payload['rake_percent']}",
        },
        json=payload,
    )
    assert response.status_code == 422
    assert core.club_economy_settings == original

def test_admin_proxies_dark_market_settings_history_and_force_delist(
    client, headers, core
):
    initial = client.get("/api/game/dark-market/settings", headers=headers)
    assert initial.status_code == 200
    payload = {
        "enabled": True,
        "announcement_group_id": "00000000-0000-0000-0000-000000000001",
        "duration_hours": 4,
        "fee_percent": 8,
        "disclosure_duration_value": 2,
        "disclosure_duration_unit": "day",
        "push_enabled": True,
        "push_times": ["20:00", "10:00", "10:00"],
        "rank_limits": [
            {"rank_id": item["rank_id"], "daily_limit": 2}
            for item in initial.json()["rank_limits"]
        ],
    }
    updated = client.patch(
        "/api/game/dark-market/settings",
        headers={
            **headers,
            "If-Match": str(initial.json()["version"]),
            "Idempotency-Key": "dark-market-settings-1",
        },
        json=payload,
    )
    assert updated.status_code == 200
    assert updated.json()["fee_percent"] == 8
    assert core.dark_market_settings["push_times"] == ["10:00", "20:00"]
    assert core.dark_market_settings["push_enabled"] is True
    assert core.dark_market_settings["duration_hours"] == 4
    assert core.dark_market_settings["disclosure_duration_value"] == 2
    assert core.dark_market_settings["disclosure_duration_unit"] == "day"

    listed = client.get(
        "/api/game/dark-market/listings?status=active&page=1&page_size=20",
        headers=headers,
    )
    assert listed.status_code == 200
    assert listed.json()["items"][0]["seller_display_name"] == "后台卖家"
    assert listed.json()["items"][0]["seller_employee_number"] == 1
    listing_id = listed.json()["items"][0]["id"]
    detail = client.get(
        f"/api/game/dark-market/listings/{listing_id}", headers=headers
    )
    assert detail.json()["bids"][0]["bidder_display_name"] == "后台买家"

    removed = client.post(
        f"/api/game/dark-market/listings/{listing_id}/force-delist",
        headers={
            **headers,
            "If-Match": str(updated.json()["version"]),
            "Idempotency-Key": "dark-market-delist-1",
        },
    )
    replay = client.post(
        f"/api/game/dark-market/listings/{listing_id}/force-delist",
        headers={
            **headers,
            "If-Match": str(updated.json()["version"]),
            "Idempotency-Key": "dark-market-delist-1",
        },
    )
    assert removed.json()["status"] == "force_delisted"
    assert replay.json() == removed.json()


def test_admin_rejects_invalid_dark_market_settings_before_relay(
    client, headers, core
):
    initial = client.get("/api/game/dark-market/settings", headers=headers)
    original = dict(core.dark_market_settings)
    response = client.patch(
        "/api/game/dark-market/settings",
        headers={
            **headers,
            "If-Match": str(initial.json()["version"]),
            "Idempotency-Key": "dark-market-invalid",
        },
        json={
            "enabled": True,
            "announcement_group_id": None,
            "duration_hours": 25,
            "fee_percent": 0,
            "disclosure_duration_value": 31,
            "disclosure_duration_unit": "day",
            "rank_limits": [],
        },
    )
    assert response.status_code == 422
    assert core.dark_market_settings == original


def test_admin_proxies_company_lottery_settings_overview_and_actions(
    client, headers, core
):
    assert client.get("/api/game/company-lottery/settings").status_code == 401
    initial = client.get("/api/game/company-lottery/settings", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["combinations"] == 1260
    assert "version" in initial.json()

    payload = {
        key: value
        for key, value in core.company_lottery_settings.items()
        if key != "combinations"
    }
    payload.update({"pool_seed": 40, "fifth_prize": 3, "welfare_per_person": 2})
    write_headers = {
        **headers,
        "If-Match": str(initial.json()["version"]),
        "Idempotency-Key": "company-lottery-settings-1",
    }
    updated = client.patch(
        "/api/game/company-lottery/settings", headers=write_headers, json=payload
    )

    assert updated.status_code == 200
    assert updated.json()["pool_seed"] == 40
    assert updated.json()["fifth_prize"] == 3
    assert core.company_lottery_settings == payload

    replayed = client.patch(
        "/api/game/company-lottery/settings", headers=write_headers, json=payload
    )
    assert replayed.json() == updated.json()

    overview = client.get(
        "/api/game/company-lottery/overview",
        headers=headers,
    )
    assert overview.status_code == 200
    assert overview.json()["enabled"] is True
    assert overview.json()["pool_balance"] == 100
    assert overview.json()["rounds"][0]["state"] == "open"
    assert overview.json()["ledger"][0]["kind"] == "deposit"

    drawn = client.post(
        "/api/game/company-lottery/draw",
        headers={**headers, "Idempotency-Key": "company-lottery-draw-1"},
    )
    assert drawn.status_code == 200
    assert drawn.json()["round_number"] == 1
    assert drawn.json()["next_round_number"] == 2
    assert core.company_lottery_draws[0]["actor"]

    deposited = client.post(
        "/api/game/company-lottery/pool",
        headers={**headers, "Idempotency-Key": "company-lottery-pool-1"},
        json={"account": "adjustment", "amount": 25},
    )
    assert deposited.status_code == 200
    assert deposited.json()["adjustment_balance"] == 25
    assert core.company_lottery_deposits[0]["account"] == "adjustment"
    assert core.company_lottery_deposits[0]["amount"] == 25


def test_admin_rejects_invalid_company_lottery_settings_before_relay(
    client, headers, core
):
    initial = client.get("/api/game/company-lottery/settings", headers=headers)
    original = dict(core.company_lottery_settings)
    base = {
        key: value for key, value in original.items() if key != "combinations"
    }
    for invalid in (
        {**base, "red_count": 3},
        {**base, "red_count": 11},
        {**base, "draw_hour": 24},
        {**base, "max_tickets_per_day": 0},
        {**base, "close_offset_minutes": 5, "notify_offset_minutes": 5},
        {**base, "red_pool": 5, "red_count": 6},
        {**base, "enabled": "yes"},
        {**base, "extra": 1},
    ):
        response = client.patch(
            "/api/game/company-lottery/settings",
            headers={
                **headers,
                "If-Match": str(initial.json()["version"]),
                "Idempotency-Key": "company-lottery-settings-invalid",
            },
            json=invalid,
        )
        assert response.status_code == 422
    assert core.company_lottery_settings == original

    assert (
        client.post(
            "/api/game/company-lottery/pool"
            "?group_chat_id=00000000-0000-0000-0000-000000000001",
            headers={**headers, "Idempotency-Key": "company-lottery-pool-invalid"},
            json={"account": "wallet", "amount": 10},
        ).status_code
        == 422
    )
    assert core.company_lottery_deposits == []


def test_admin_page_contains_company_lottery_controls(client, headers):
    page = client.get("/legacy/").text
    script = client.get("/static/admin.js").text

    for marker in (
        'id="nav-company-lottery"',
        'data-view="company-lottery"',
        'id="company-lottery-view"',
        'id="company-lottery-settings-card"',
        'id="company-lottery-rounds"',
        'id="company-lottery-ledger"',
        'id="company-lottery-prizes"',
        'id="company-lottery-employees"',
        'id="company-lottery-settings-modal"',
        'id="save-company-lottery-settings"',
        'id="edit-company-lottery-settings"',
        'id="refresh-company-lottery"',
        'id="company-lottery-draw"',
        'id="company-lottery-pool-deposit"',
    ):
        assert marker in page

    for marker in (
        "/api/game/company-lottery/settings",
        "/api/game/company-lottery/overview",
        "/api/game/company-lottery/draw",
        "/api/game/company-lottery/pool",
        "renderCompanyLotterySettings",
        "loadCompanyLottery",
    ):
        assert marker in script


def test_admin_proxies_versioned_red_packet_settings_idempotently(
    client, headers, core
):
    assert client.get("/api/game/red-packet/settings").status_code == 401
    initial = client.get("/api/game/red-packet/settings", headers=headers)
    write_headers = {
        **headers,
        "If-Match": str(initial.json()["version"]),
        "Idempotency-Key": "red-packet-settings-1",
    }
    payload = {"expiry_minutes": 20, "empty_probability_percent": 8}
    updated = client.patch(
        "/api/game/red-packet/settings", headers=write_headers, json=payload
    )
    replayed = client.patch(
        "/api/game/red-packet/settings", headers=write_headers, json=payload
    )

    assert initial.json() == {
        "expiry_minutes": 10,
        "empty_probability_percent": 5,
        "version": 0,
    }
    assert updated.json() == {
        "expiry_minutes": 20,
        "empty_probability_percent": 8,
        "version": 1,
    }
    assert replayed.json() == updated.json()
    assert core.red_packet_settings_requests == [payload]


@pytest.mark.parametrize(
    "payload",
    (
        {"expiry_minutes": 0, "empty_probability_percent": 5},
        {"expiry_minutes": 61, "empty_probability_percent": 5},
        {"expiry_minutes": 10, "empty_probability_percent": -1},
        {"expiry_minutes": 10, "empty_probability_percent": 31},
        {"expiry_minutes": 10},
        {
            "expiry_minutes": 10,
            "empty_probability_percent": 5,
            "unknown": True,
        },
    ),
)
def test_admin_rejects_invalid_red_packet_settings(client, headers, payload):
    assert client.patch(
        "/api/game/red-packet/settings", headers=headers, json=payload
    ).status_code == 422


def test_red_packet_settings_surface_has_controls_and_api_contract():
    root = Path(__file__).resolve().parents[2]
    page = (root / "src/dzmm_bot/admin/templates/index.html").read_text(encoding="utf-8")
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert "随机运气红包" in page
    assert 'id="red-packet-settings-card"' in page
    assert 'id="edit-red-packet-settings"' in page
    assert 'id="red-packet-expiry-minutes"' in page
    assert 'id="red-packet-empty-probability"' in page
    assert 'id="save-red-packet-settings"' in page
    assert '"/api/game/red-packet/settings"' in script
    assert "expiry_minutes < 1 || expiry_minutes > 60" in script
    assert (
        "empty_probability_percent < 0 || empty_probability_percent > 30"
        in script
    )


def test_number_bomb_settings_surface_has_new_controls_and_gameplay_card():
    root = Path(__file__).resolve().parents[2]
    page = (root / "src/dzmm_bot/admin/templates/index.html").read_text(encoding="utf-8")
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'id="number-bomb-settings-card"' in page
    assert 'id="edit-number-bomb-settings"' in page
    assert 'id="gameplay-current-card"' in page
    assert 'id="force-end-current-game"' in page
    assert 'id="number-bomb-enabled"' in page
    assert 'id="number-bomb-signup-minutes"' in page
    assert 'id="number-bomb-reminder-seconds"' in page
    assert 'id="number-bomb-timeout-minutes"' not in page
    assert 'id="memory-assessment-signup-timeout"' in page
    assert 'id="undercover-signup-timeout"' in page
    assert "/api/game/number-bomb/settings" in script
    assert "/api/gameplay/current" in script
    assert 'id="group-chat-game-never-have-i-ever"' in page


def test_texas_holdem_admin_surface_has_settings_and_public_table_state():
    root = Path(__file__).resolve().parents[2]
    page = (root / "src/dzmm_bot/admin/templates/index.html").read_text(encoding="utf-8")
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'data-view="texas-holdem"' in page
    assert 'id="texas-holdem-settings-card"' in page
    assert 'id="texas-holdem-session-card"' in page
    assert 'id="edit-texas-holdem-settings"' in page
    assert 'id="texas-holdem-enabled"' in page
    assert 'id="texas-holdem-rake"' in page
    assert 'id="save-texas-holdem-settings"' in page
    assert "底牌不会出现在管理端" in page
    assert "/api/game/texas-holdem/settings" in script
    assert 'document.querySelector("#texas-holdem-rake").value = settings.rake_percent' in script
    assert 'rake_percent: Number(document.querySelector("#texas-holdem-rake").value)' in script
    assert '.filter((item) => item.game_type === "texas_holdem")' in script
    assert "games.map((game) =>" in script
    assert "hole_cards" not in script
    for key in ("minimum-buy-in", "maximum-buy-in", "daily-start-limit", "blind-increase-hands"):
        assert f'id="texas-holdem-brawl-{key}"' in page
        assert f'#texas-holdem-brawl-{key}' in script
    for key in ("deathmatch-daily-start-limit", "brawl-max-hands", "brawl-small-blind-percent", "brawl-big-blind-percent",
                "brawl-action-timeout-seconds", "brawl-timeout-kick-threshold", "brawl-exit-penalty-percent"):
        assert f'id="texas-holdem-{key}"' in page
        assert f'#texas-holdem-{key}' in script
    assert '乱斗 / 赌命小盲比例（%）<input id="texas-holdem-brawl-small-blind-percent" type="number" min="1" max="99"' in page
    assert '乱斗 / 赌命大盲比例（%）<input id="texas-holdem-brawl-big-blind-percent" type="number" min="2" max="100"' in page


@pytest.mark.parametrize("field,value", [
    ("brawl_minimum_buy_in", 0), ("brawl_maximum_buy_in", 49),
    ("brawl_maximum_buy_in", 100000), ("brawl_daily_start_limit", 0),
    ("brawl_daily_start_limit", 101), ("brawl_blind_increase_hands", 0),
    ("brawl_blind_increase_hands", 101), ("brawl_daily_start_limit", True),
    ("brawl_minimum_buy_in", "50")])
def test_admin_brawl_settings_reject_invalid_values(client, headers, core, field, value):
    initial = client.get("/api/game/texas-holdem/settings", headers=headers).json()
    before = dict(core.texas_holdem_settings)
    response = client.patch("/api/game/texas-holdem/settings", headers={
        **headers, "If-Match": str(initial["version"]), "Idempotency-Key": f"bad-brawl-{field}-{value}"},
        json={**before, field: value})
    assert response.status_code == 422
    assert core.texas_holdem_settings == before


def test_admin_brawl_settings_update_and_legacy_patch_preserve_current_values(client, headers, core):
    initial = client.get("/api/game/texas-holdem/settings", headers=headers).json()
    assert {key: initial[key] for key in ("brawl_minimum_buy_in", "brawl_maximum_buy_in", "brawl_daily_start_limit", "brawl_blind_increase_hands")} == {
        "brawl_minimum_buy_in": 50, "brawl_maximum_buy_in": 200, "brawl_daily_start_limit": 1, "brawl_blind_increase_hands": 2}
    payload = {**core.texas_holdem_settings, "brawl_minimum_buy_in": 70, "brawl_maximum_buy_in": 350,
        "brawl_daily_start_limit": 3, "brawl_blind_increase_hands": 10}
    changed = client.patch("/api/game/texas-holdem/settings", headers={
        **headers, "If-Match": str(initial["version"]), "Idempotency-Key": "brawl-new-settings"}, json=payload)
    assert changed.status_code == 200
    legacy = {key: value for key, value in payload.items() if not key.startswith("brawl_") and key != "rake_percent"}
    legacy["daily_start_limit"] = 2
    response = client.patch("/api/game/texas-holdem/settings", headers={
        **headers, "If-Match": str(changed.json()["version"]), "Idempotency-Key": "brawl-legacy-settings"}, json=legacy)
    assert response.status_code == 200
    assert all(response.json()[key] == value for key, value in payload.items() if key.startswith("brawl_") or key == "rake_percent")
    assert response.json()["daily_start_limit"] == 2


@pytest.mark.parametrize("mode,max_hands,expected_mode", [
    ("brawl", 20, "乱斗（第 6/20 手）"),
    ("brawl", 0, "乱斗（第 6/不限 手）"),
    ("deathmatch", 0, "赌命（第 6 手）"),
    ("cash", 20, "标准模式"),
])
def test_admin_brawl_actual_public_card_rendering(mode, max_hands, expected_mode):
    root = Path(__file__).resolve().parents[2]
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required for public card rendering behavior")
    start = script.index("function renderTexasHoldemSession(")
    end = script.index("function renderTurnGameSessions(", start)
    payload = {"items": [{"game_type": "texas_holdem", "group_name": "测试群", "game_id": "test-game",
        "state": "preflop", "mode": mode, "hand_number": 6, "forfeit_pool": 51,
        "brawl_max_hands": max_hands, "small_blind": 5, "big_blind": 10,
        "participants": [{"number": 1, "display_name": "甲", "state": "active", "stack": 100},
            {"number": 2, "display_name": "乙", "state": "eliminated", "stack": 0},
            {"number": 3, "display_name": "丙", "state": "withdrawn", "stack": 0},
            {"number": 4, "display_name": "丁", "state": "kicked", "stack": 0, "consecutive_timeouts": 3}],
        "hole_cards": ["SECRET_CARD"]}]}
    program = (
        "const card = {innerHTML: ''}; const document = {querySelector: () => card};"
        "const escapeHtml = value => String(value ?? ''); const formatHeartbeat = value => value;"
        + script[start:end] + "renderTexasHoldemSession(" + json.dumps(payload, ensure_ascii=False)
        + ");process.stdout.write(card.innerHTML);")
    result = subprocess.run([node, "-"], input=program, text=True, encoding="utf-8", capture_output=True, check=True)
    for expected in (expected_mode, "罚金池 51", "存活", "淘汰", "退赛", "超时踢出", "累计超时 3 次", "比例盲注 5/10"):
        assert expected in result.stdout
    assert "SECRET_CARD" not in result.stdout




def test_club_economy_admin_surface_has_all_game_controls():
    root = Path(__file__).resolve().parents[2]
    page = (root / "src/dzmm_bot/admin/templates/index.html").read_text(encoding="utf-8")
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'id="club-economy-settings-card"' in page
    assert 'id="club-economy-settings-modal"' in page
    assert 'id="club-economy-stakes"' in page
    assert 'id="club-economy-rake"' in page
    assert "/api/game/club/economy-settings" in script
    for label in (
        "摸鱼麻将", "群聊象棋", "斗地主", "你画我猜", "德州扑克",
        "炸金花", "21 点", "斗牛",
    ):
        assert label in script

def test_memory_guild_admin_surface_has_current_history_and_force_end_controls():
    root = Path(__file__).resolve().parents[2]
    page = (root / "src/dzmm_bot/admin/templates/index.html").read_text(encoding="utf-8")
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'data-management-tab="guild-current"' in page
    assert 'data-management-tab="guild-history"' in page
    assert 'id="memory-guild-current-card"' in page
    assert 'id="memory-guild-history-list"' in page
    assert "/api/game/memory-assessment/guild/current" in script
    assert "/api/game/memory-assessment/guild/history" in script
    assert 'data-game-type="memory_guild"' in script
    assert "🏆" in script


def test_number_bomb_admin_surface_shows_tournament_progress_points_and_retirement():
    root = Path(__file__).resolve().parents[2]
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert 'item.mode === "points_tournament"' in script
    assert "participant.total_points" in script
    assert 'participant.state === "retired"' in script
    assert "item.maximum_rounds" in script


def test_admin_relays_current_gameplay_and_versioned_force_end(client, headers, core):
    current = client.get("/api/gameplay/current", headers=headers)
    ended = client.post(
        "/api/gameplay/00000000-0000-0000-0000-000000000001/number_bomb/00000000-0000-0000-0000-000000000099/force-end",
        headers={
            **headers,
            "If-Match": str(current.json()["version"]),
            "Idempotency-Key": "force-game-1",
        },
    )

    assert current.status_code == 200
    assert current.json()["items"][0]["participants"][1]["reported"] is False
    assert ended.json()["accepted"] is True
    assert ended.json()["version"] == current.json()["version"] + 1
    assert core.forced_gameplays == [
        (
            "00000000-0000-0000-0000-000000000001",
            "number_bomb",
            "00000000-0000-0000-0000-000000000099",
        )
    ]


def test_admin_relays_memory_guild_current_history_and_detail(
    client, headers, core
):
    match_id = "00000000-0000-0000-0000-000000000123"
    core.memory_guild_current = {"item": {"id": match_id, "state": "answering"}}
    core.memory_guild_history = {
        "items": [{"id": match_id, "state": "finished"}],
        "total": 1,
        "page": 1,
        "page_size": 20,
    }
    core.memory_guild_details[match_id] = {
        "id": match_id,
        "teams": [{"name": "红队"}, {"name": "蓝队"}],
        "series": [],
    }

    current = client.get(
        "/api/game/memory-assessment/guild/current", headers=headers
    )
    history = client.get(
        "/api/game/memory-assessment/guild/history?page=2&page_size=10",
        headers=headers,
    )
    detail = client.get(
        f"/api/game/memory-assessment/guild/history/{match_id}",
        headers=headers,
    )

    assert current.json()["item"]["state"] == "answering"
    assert history.json()["page"] == 2
    assert history.json()["page_size"] == 10
    assert detail.json()["teams"][0]["name"] == "红队"


def test_admin_can_read_and_steer_the_random_event_vote(core, client, headers):
    core.random_event_vote_report = {
        "id": "poll-1",
        "status": "open",
        "group_name": "主群聊",
        "scheduled_at": "2026-08-04T21:00:00+08:00",
        "opened_at": "2026-08-04T18:00:00+08:00",
        "closes_at": "2026-08-04T20:50:00+08:00",
        "closed_at": None,
        "winner_position": None,
        "fallback_reason": None,
        "total_votes": 2,
        "candidates": [
            {
                "position": 1,
                "source": "random",
                "vacant": False,
                "scene_name": "茶水间",
                "event_name": "咖啡事故",
                "seat_summary": "主持 × 1",
                "reward": 30,
                "target_rounds": 15,
                "votes": 2,
                "voters": ["投票甲", "投票乙"],
            },
            {
                "position": 4,
                "source": "ad_slot",
                "vacant": True,
                "scene_name": None,
                "event_name": None,
                "seat_summary": None,
                "reward": None,
                "target_rounds": None,
                "votes": 0,
                "voters": [],
            },
        ],
    }

    report = client.get("/api/game/random-events/vote", headers=headers).json()

    assert report["poll"]["total_votes"] == 2
    assert report["poll"]["candidates"][0]["voters"] == ["投票甲", "投票乙"]
    assert report["poll"]["candidates"][1]["vacant"] is True

    closed = client.post(
        "/api/game/random-events/vote/close",
        headers={**headers, "Idempotency-Key": "vote-close", "If-Match": "0"},
        json={"winner_position": 3},
    )

    assert closed.status_code == 200
    assert closed.json()["poll"]["winner_position"] == 3
    assert core.random_event_vote_closes == [3]

    cancelled = client.post(
        "/api/game/random-events/vote/cancel",
        headers={**headers, "Idempotency-Key": "vote-cancel", "If-Match": "1"},
    )

    assert cancelled.json()["poll"]["status"] == "cancelled"
    assert core.random_event_vote_cancels == 1
def test_integration_endpoints_require_key_and_forward(core, console, websocket_connection, admin_repository):
    from dzmm_bot.admin.app import create_app

    client = TestClient(
        create_app(
            "admin-secret",
            core,
            repository=admin_repository,
            console_client=console,
            websocket_connector=websocket_connection.connect,
            integration_api_key="integration-secret",
        )
    )
    key_headers = {"X-Api-Key": "integration-secret"}

    no_key = client.post("/api/integration/users/match", json={"name": "小明"})
    wrong_key = client.post(
        "/api/integration/users/match",
        headers={"X-Api-Key": "wrong"},
        json={"name": "小明"},
    )
    assert no_key.status_code == 401
    assert wrong_key.status_code == 401

    matched = client.post(
        "/api/integration/users/match", headers=key_headers, json={"name": "小明"}
    )
    assert matched.status_code == 200
    assert matched.json()["status"] == "matched"

    balance = client.get(
        "/api/integration/users/plat-1/balance", headers=key_headers
    )
    assert balance.status_code == 200
    assert balance.json()["balance"] == 7

    granted = client.post(
        "/api/integration/coins/grant",
        headers=key_headers,
        json={
            "platform_id": "plat-1",
            "amount": 5,
            "reason": "x",
            "idempotency_key": "admin-grant-001",
        },
    )
    assert granted.status_code == 200
    assert granted.json()["ok"] is True

    deducted = client.post(
        "/api/integration/coins/deduct",
        headers=key_headers,
        json={
            "platform_id": "plat-1",
            "amount": 5,
            "reason": "x",
            "idempotency_key": "admin-deduct-01",
            "allow_partial": True,
        },
    )
    assert deducted.status_code == 200
    assert deducted.json()["balance_after"] == 2

    assert [name for name, _ in core.integration_calls] == [
        "match",
        "balance",
        "grant",
        "deduct",
    ]


def test_integration_endpoints_disabled_without_key(core, console, websocket_connection, admin_repository):
    from dzmm_bot.admin.app import create_app

    client = TestClient(
        create_app(
            "admin-secret",
            core,
            repository=admin_repository,
            console_client=console,
            websocket_connector=websocket_connection.connect,
        )
    )

    response = client.get("/api/integration/users/plat-1/balance")

    assert response.status_code == 503

def test_integration_game_quota_and_round_routes(core, console, websocket_connection, admin_repository):
    from dzmm_bot.admin.app import create_app

    client = TestClient(
        create_app(
            "admin-secret",
            core,
            repository=admin_repository,
            console_client=console,
            websocket_connector=websocket_connection.connect,
            integration_api_key="integration-secret",
        )
    )

    no_key = client.get("/api/integration/users/plat-1/game-quota")
    found = client.get(
        "/api/integration/users/plat-1/game-quota",
        headers={"X-Api-Key": "integration-secret"},
    )

    assert no_key.status_code == 401
    assert found.status_code == 200
    assert found.json()["unlimited"] is True
    path = "/api/integration/games/rounds"
    payload = {"platform_id": "plat-1", "game_id": "game-1", "round_id": "round-1"}
    assert client.post(path, json=payload).status_code == 401
    recorded = client.post(path, headers={"X-Api-Key": "integration-secret"}, json=payload)
    assert recorded.status_code == 200
    assert recorded.json()["allowance_amount"] == 1
    assert core.integration_calls == [("quota", "plat-1"), ("game_round", payload)]


def test_stock_admin_auth_and_forwarding(client, core, headers):
    core.get_stock_dashboard = lambda: {"summary": {"trades": 2}, "groups": []}
    assert client.get("/api/stocks/dashboard").status_code == 401
    response = client.get("/api/stocks/dashboard", headers=headers)
    assert response.status_code == 200
    assert response.json()["summary"]["trades"] == 2
    sent = []
    core.send_stock_report = lambda request: (sent.append(request) or {"queued": True})
    payload = {"day": "2026-11-13", "group": "one", "key": "send"}
    result = client.post("/api/stocks/reports/send", json=payload, headers=headers)
    assert result.status_code == 200
    assert sent[0]["_actor"] == "超级管理员"
    client.post("/api/stocks/reports/send", json=payload, headers=headers)
    assert len(sent) == 1
    page = client.get("/legacy/stocks")
    assert page.status_code == 200
    assert "员工持仓" in page.text
    assert "textarea" not in page.text


def test_stock_naming_admin_history_and_profile_update(client, core, headers):
    edited = []
    core.get_stock_dashboard = lambda: {}
    core.get_stock_naming = lambda: {"available_count": 15, "applications": [], "profiles": []}
    core.edit_stock_naming = lambda code, request: (
        edited.append((code, request)) or {"code": code, **request}
    )
    application_id = "3fc702a0-edbb-4f42-badf-6d264830dd12"
    review_url = f"/api/stocks/naming/applications/{application_id}"
    assert client.get("/api/stocks/naming").status_code == 401
    assert client.get("/api/stocks/naming", headers=headers).json()["available_count"] == 15
    assert client.post(review_url, headers=headers, json={"approve": True}).status_code == 404
    page = client.get("/legacy/stocks")
    assert "冠名记录" in page.text
    assert "review-approve" not in page.text
    version = client.get("/api/stocks/dashboard", headers=headers).json()["version"]
    edit = client.patch("/api/stocks/naming/profiles/001",
                        headers={**headers, "Idempotency-Key": "edit", "If-Match": str(version)},
                        json={"name": "彻夜长硬", "gift": "专属纪念章", "description": "介绍"})
    assert edit.status_code == 200
    assert edited[0][0] == "001"
    assert edited[0][1]["_actor"] == "超级管理员"


def test_relationship_admin_routes_permissions_versioning_and_replay(client, core, headers):
    core.get_relationship_dashboard = lambda: {'settings': {'growth_amount': 1, 'relationship_limit': None}, 'relationships': []}
    saved = []
    core.set_relationship_settings = lambda request: saved.append(request) or request
    core.relationship_action = lambda request: saved.append(request) or {'ok': True}
    assert client.get('/api/relationships/dashboard').status_code == 401
    assert client.post('/api/relationships/actions', json={}).status_code == 401
    assert client.get('/api/relationships/dashboard', headers=headers).status_code == 200
    response = client.patch('/api/relationships/settings', headers=headers, json={'growth_amount': 3})
    assert response.status_code == 200
    assert saved[-1]['growth_amount'] == 3
    assert '_actor' in saved[-1]
    action_headers = {**headers, 'Idempotency-Key': 'relationship-close'}
    for _ in range(2):
        assert client.post('/api/relationships/actions', headers=action_headers,
            json={'action': 'close', 'id': 1, 'reason': '测试'}).status_code == 200
    assert len(saved) == 2
    page = client.get('/legacy/relationships')
    assert page.status_code == 200
    assert page.headers['cache-control'] == 'no-store'
    script = client.get('/static/relationships.js')
    assert script.headers['cache-control'] == 'no-store'
    from hashlib import sha256
    assert page.headers['x-relationships-version'] == sha256(script.content).hexdigest()[:16]
    assert 'growth_amount' in script.text

@pytest.mark.parametrize("field,value", [
    ("deathmatch_daily_start_limit",0),("deathmatch_daily_start_limit",101),
    ("brawl_max_hands",-1),("brawl_max_hands",101),("brawl_small_blind_percent",0),
    ("brawl_small_blind_percent",100),("brawl_small_blind_percent",10),
    ("brawl_small_blind_percent",11),("brawl_big_blind_percent",5),
    ("brawl_big_blind_percent",0),("brawl_big_blind_percent",101),
    ("brawl_small_blind_percent",True),("brawl_small_blind_percent",False),
    ("brawl_big_blind_percent",True),("brawl_big_blind_percent",False),
    ("brawl_action_timeout_seconds",9),("brawl_action_timeout_seconds",3601),
    ("brawl_timeout_kick_threshold",-1),("brawl_timeout_kick_threshold",11),
    ("brawl_exit_penalty_percent",-1),("brawl_exit_penalty_percent",101),
    ("deathmatch_daily_start_limit",True),("brawl_max_hands","20"),
])
def test_admin_v3_texas_settings_validate_before_relay(client,headers,core,field,value):
    path = "/api/game/texas-holdem/settings"
    initial = client.get(path,headers=headers).json()
    before = dict(core.texas_holdem_settings)
    response = client.patch(path,headers={**headers,"If-Match":str(initial["version"]),
        "Idempotency-Key":f"v3-bad-{field}-{value}"},json={**before,field:value})
    assert response.status_code == 422 and core.texas_holdem_settings == before


def test_admin_v3_texas_legacy_payload_preserves_current_config(client,headers,core):
    path = "/api/game/texas-holdem/settings"
    initial = client.get(path,headers=headers).json()
    updates = {"deathmatch_daily_start_limit":5,"brawl_max_hands":0,"brawl_small_blind_percent":99,
        "brawl_big_blind_percent":100,"brawl_action_timeout_seconds":70,
        "brawl_timeout_kick_threshold":0,"brawl_exit_penalty_percent":30}
    payload = {**core.texas_holdem_settings,**updates}
    changed = client.patch(path,headers={**headers,"If-Match":str(initial["version"]),
        "Idempotency-Key":"v3-new"},json=payload)
    assert changed.status_code == 200
    legacy = {k:v for k,v in payload.items() if k not in updates}
    response = client.patch(path,headers={**headers,"If-Match":str(changed.json()["version"]),
        "Idempotency-Key":"v3-legacy"},json=legacy)
    assert response.status_code == 200
    assert all(response.json()[k] == v for k,v in updates.items())


def test_blackjack_admin_relay_requires_version_and_idempotency(client, core, headers):
    saved=[]
    core.get_blackjack_settings=lambda:{"enabled":True,"action_seconds":90}
    core.set_blackjack_settings=lambda body:(saved.append(body) or body)
    core.blackjack_history=lambda page,game_id=None,hand_page=1,active_only=False:{"items":[],"page":page,"has_more":False}
    core.void_blackjack_hand=lambda game_id,body:(saved.append((game_id,body)) or {"ok":True})
    endpoint="/api/game/blackjack/settings"
    assert client.get(endpoint).status_code==401
    version=client.get(endpoint,headers=headers).json()["version"]
    assert client.patch(endpoint,headers={"X-Admin-Token":"admin-secret"},json={"enabled":False}).status_code==422
    write={**headers,"If-Match":str(version),"Idempotency-Key":"blackjack-settings-1"}
    response=client.patch(endpoint,headers=write,json={"enabled":False})
    assert response.status_code==200
    assert client.patch(endpoint,headers=write,json={"enabled":False}).json()==response.json()
    assert len(saved)==1
    assert client.get("/api/game/blackjack/history",headers=headers).status_code==200
    void="/api/game/blackjack/test-game/void-hand"
    assert client.post(void,json={"number":1}).status_code==401
    response=client.post(void,headers={**headers,"If-Match":str(response.json()["version"]),"Idempotency-Key":"blackjack-void-1"},json={"number":1,"end":False})
    assert response.status_code==200 and saved[-1][0]=="test-game" and saved[-1][1]["number"]==1 and saved[-1][1]["actor"]
