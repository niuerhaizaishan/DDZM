"""DOM-only Phase 0 browser checks against the built SPA; APIs are explicitly mocked.

Run from the repository root: python admin-web/scripts/smoke.py
Requires the repository's Playwright dependency and locally installed Chrome.
Screenshots and metrics are written to output/phase0-browser/ for Antigravity.
"""
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import uvicorn
from playwright.sync_api import expect, sync_playwright
from dzmm_bot.admin.app import create_app


def main():
    output = ROOT / "output/phase0-browser"
    output.mkdir(parents=True, exist_ok=True)
    app = create_app("smoke-only", object(), repository=object(), profile_upload_dir=output / "uploads")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    assert server.started, "Local fixture server did not start"
    checks = []
    metrics = []
    errors = []
    counts = {"status": 0, "logout": 0}
    captured = []
    api_mode = {"status": 200}
    identity = {"account_id": "smoke-id", "username": "operator", "role": "admin"}

    def mock_api(route):
        request = route.request
        path = urlparse(request.url).path
        headers = request.headers
        captured.append((path, headers.get("x-admin-token"), headers.get("x-admin-session")))
        if path == "/api/auth/login":
            route.fulfill(json={**identity, "session_token": "valid-session"})
        elif path == "/api/auth/me":
            if headers.get("x-admin-token") == "valid-super":
                route.fulfill(json={"account_id": None, "username": "超级管理员", "role": "super_admin"})
            elif headers.get("x-admin-session") == "valid-session":
                route.fulfill(json=identity)
            else:
                route.fulfill(status=401, json={"detail": "invalid credentials"})
        elif path == "/api/auth/logout":
            counts["logout"] += 1
            route.fulfill(status=204)
        elif path == "/api/login/lease":
            route.fulfill(body="null", content_type="application/json")
        elif path == "/api/game/ranks":
            route.fulfill(json=[])
        elif path == "/api/group-chats":
            route.fulfill(json={"items": [], "version": 1})
        elif path == "/api/reports/operations":
            # Phase 1 routes now render their real components during this shell regression.
            keys = ["active", "chat", "games", "events", "checkins", "linked_joins", "attributed",
                    "referral_payments", "new_employees", "referral_coins", "event_signups",
                    "event_qualified", "event_completions", "issued", "recovered", "other_in", "other_out"]
            route.fulfill(json={"days": [{"date": "2026-11-29", **dict.fromkeys(keys, 0)}],
                                "company": True, "generated_at": "2026-11-29T10:00:00+08:00",
                                "referral_coverage_gap": False, "games": [], "allowances": [],
                                "health": {"pending": 0, "in_flight": 0, "failed_24h": 0,
                                           "oldest_wait_seconds": None, "heartbeat_age_seconds": 1,
                                           "worker_state": "ready", "listening": True, "bot_delivery_state": "ready"}})
        elif path == "/api/status":
            counts["status"] += 1
            if api_mode["status"] != 200:
                route.fulfill(status=api_mode["status"], json={"detail": "configuration changed"})
                return
            route.fulfill(json={"state": "ready", "last_heartbeat": "2026-11-29T10:00:00+08:00", "listening": True,
                                "listening_desired": True, "bot_delivery_state": "ready", "bot_delivery_error": None,
                                "queue_counts": {"pending": 2, "running": 1}})
        elif path == "/api/game/performances":
            route.fulfill(json={"items": [{}, {}, {}], "version": 1})
        elif path == "/api/game/dark-market/listings":
            route.fulfill(status=503, json={"detail": "upstream unavailable"})
        else:
            route.fulfill(json={"total": 2, "items": [], "version": 1})

    try:
        with sync_playwright() as p:
            chrome = os.environ.get("PHASE0_CHROME", "C:/Program Files/Google/Chrome/Application/chrome.exe")
            browser = p.chromium.launch(executable_path=chrome, headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
            context.route("**/api/**", mock_api)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            origin = f"http://127.0.0.1:{port}"
            page.goto(origin + "/v2/overview")
            expect(page.get_by_role("heading", name="欢迎回来")).to_be_visible()
            page.locator("#username").fill("operator")
            page.locator("#password").fill("password")
            page.get_by_role("button", name="登录控制台").click()
            expect(page.get_by_role("heading", name="运行概览", exact=True)).to_be_visible()
            expect(page.locator('[data-todo="2"] .todo-count')).to_have_text("未知")
            assert page.locator(".sidebar-nav .nav-link").count() == 23
            checks.append("account login; 23 ordinary-admin routes; partial failures remain unknown")

            assert page.locator('.nav-link[href="/v2/admins"]').count() == 0
            page.goto(origin + "/v2/admins")
            expect(page.get_by_role("heading", name="运行概览", exact=True)).to_be_visible()
            before = counts["status"]
            page.locator('.nav-link[href="/v2/games"]').click()
            expect(page.locator(".game-card")).to_have_count(12)
            page.get_by_role("button", name="棋牌博弈", exact=True).click()
            expect(page.locator(".game-card")).to_have_count(2)
            page.locator('.nav-link[href="/v2/commands"]').click()
            expect(page.get_by_role("heading", name="指令库", exact=True)).to_be_visible()
            page.locator('.tags-scroll a[href="/v2/games"]').click()
            expect(page.locator(".game-card")).to_have_count(2)
            page.locator('.tags-scroll a[href="/v2/overview"]').click()
            assert counts["status"] == before
            page.get_by_role("button", name="刷新当前页", exact=True).click()
            expect(page.locator('[data-todo="2"] .todo-count')).to_have_text("未知")
            assert counts["status"] == before + 1
            assert page.get_by_role("button", name="关闭运行概览", exact=True).count() == 0
            checks.append("tab state cached; overview pinned; refresh reloads API data")

            page.keyboard.press("Control+k")
            expect(page.locator(".command-panel")).to_be_visible()
            expect(page.locator('.command-results [role="option"]')).to_have_count(35)
            search_input = page.get_by_role("combobox").locator("input")
            expect(search_input).to_be_focused()
            search_input.fill("大话骰子")
            expect(page.locator('.command-results [role="option"]')).to_have_count(1)
            search_input.press("Enter")
            expect(page.locator("#game-liar_dice")).to_have_class("game-card highlighted")
            checks.append("Ctrl+K searches routes and all 12 games; Enter opens highlighted game")

            for width in [1440, 1024, 768, 390]:
                page.set_viewport_size({"width": width, "height": 900 if width > 390 else 844})
                page.goto(origin + "/v2/overview")
                expect(page.get_by_role("heading", name="运行概览", exact=True)).to_be_visible()
                if width < 768:
                    page.get_by_role("button", name="打开导航菜单").click()
                    expect(page.locator(".mobile-sidebar")).to_be_visible()
                    page.locator('.mobile-sidebar .nav-link[href="/v2/games"]').click()
                    expect(page.locator(".mobile-sidebar")).to_have_count(0)
                result = page.evaluate("({viewport:innerWidth, content:document.documentElement.scrollWidth, height:document.documentElement.scrollHeight})")
                assert result["content"] <= result["viewport"], result
                metrics.append(result)
                page.screenshot(path=str(output / f"light-{width}.png"), full_page=True)
            checks.append("1440 / 1024 / 768 / 390: no horizontal overflow; mobile drawer navigates and closes")

            page.set_viewport_size({"width": 1440, "height": 900})
            page.get_by_role("button", name="主题配置", exact=True).click()
            page.get_by_role("button", name="深色", exact=True).click()
            page.get_by_role("button", name="翠绿", exact=True).click()
            page.get_by_role("switch", name="显示多标签栏").click()
            page.keyboard.press("Escape")
            page.reload()
            expect(page.locator("html")).to_have_attribute("data-theme", "dark")
            expect(page.locator(".tags-bar")).to_have_count(0)
            assert page.evaluate("localStorage.getItem('dzmm-admin-theme')") == '{"dark":true,"primary":"#059669","tags":false}'
            page.screenshot(path=str(output / "dark-1440.png"), full_page=True)
            checks.append("dark mode, primary preset and tags preference persist after reload")

            page.get_by_role("button", name="当前管理员与退出登录").click()
            page.get_by_text("退出登录", exact=True).click()
            expect(page.get_by_role("heading", name="欢迎回来")).to_be_visible()
            assert counts["logout"] == 1
            assert page.evaluate("sessionStorage.getItem('dzmm-admin-session')") is None
            page.get_by_role("tab", name="超级管理员 Token").click()
            page.locator("#token").fill("bad-token")
            page.get_by_role("button", name="登录控制台").click()
            expect(page.get_by_role("alert")).to_contain_text("invalid credentials")
            page.locator("#token").fill("valid-super")
            page.get_by_role("button", name="登录控制台").click()
            expect(page.get_by_role("heading", name="运行概览", exact=True)).to_be_visible()
            expect(page.locator(".sidebar-nav .nav-link")).to_have_count(24)
            page.locator('.nav-link[href="/v2/admins"]').click()
            expect(page.get_by_role("heading", name="管理员账号", exact=True)).to_be_visible()
            checks.append("logout revokes session; invalid token error; validated super-admin sees 24 routes")

            # Open every Phase 0 module, including the role-restricted page.
            links = page.locator(".sidebar-nav .nav-link").evaluate_all("items => items.map(a => ({href:a.getAttribute('href'),title:a.getAttribute('aria-label')}))")
            for link in links:
                href = link["href"]
                page.locator(f'.sidebar-nav .nav-link[href="{href}"]').click()
                expect(page.locator(".main-content h1")).to_have_text(link["title"])
            checks.append("all 24 menu destinations render without 404")

            # The old page still uses its existing button-driven navigation.
            with page.expect_popup() as popup_info:
                page.get_by_role("link", name="进入旧版对应页").click()
            popup = popup_info.value
            expect(popup.locator('button[data-view="admins"]')).to_have_class("nav-item active")
            popup.close()
            checks.append("legacy shortcut opens the existing page and selects its corresponding menu")

            page.locator('.sidebar-nav .nav-link[href="/v2/overview"]').click()
            api_mode["status"] = 409
            page.get_by_role("button", name="刷新数据").click()
            expect(page.locator(".n-message").filter(has_text="版本冲突")).to_be_visible()
            api_mode["status"] = 401
            page.get_by_role("button", name="刷新数据").click()
            expect(page.get_by_role("heading", name="欢迎回来")).to_be_visible()
            assert page.evaluate("sessionStorage.getItem('dzmm-admin-token')") is None
            assert all(not (token and session) for _, token, session in captured)
            checks.append("global conflict notice; unauthorized clears credentials; no dual auth headers")
            assert not errors, errors
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        report = {"checks": checks, "viewports": metrics, "page_errors": errors, "request_counts": counts}
        (output / "metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"checks_passed": len(checks), "page_errors": len(errors), "report": str(output / "metrics.json")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
