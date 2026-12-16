"""Recovery preserves routing and requires confirmed platform identity."""
import json
import logging
from types import SimpleNamespace

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from dzmm_bot.browser.auto_login import AutomaticPlatformLogin
from dzmm_bot.browser.aikda_socket import AikdaTransportError
from dzmm_bot.browser.main import _watch_worker_progress
from dzmm_bot.browser.session import BrowserSession, PlatformSessionObservation
from dzmm_bot.browser.worker import BrowserWorker
from dzmm_bot.runtime.contracts import LoginState
from tests.browser.test_worker import FakeCore, FakeDesktop, FakeGateway, FakeSession, NOW


def worker_context(**kwargs):
    gateway = FakeGateway()
    session = FakeSession(gateway)
    core = FakeCore()
    sleeps = []
    worker = BrowserWorker(worker_id="recovery-test", core=core, session=session,
                           desktop=FakeDesktop(), clock=lambda: NOW, sleep=sleeps.append, **kwargs)
    return worker, gateway, session, sleeps


def test_transport_retries_back_off_without_erasing_login_and_reset_on_recovery():
    worker, gateway, session, sleeps = worker_context()
    gateway.authentication_error = AikdaTransportError("synthetic network outage")
    for _ in range(4):
        worker.run_once()
    assert sleeps == [2, 5, 10, 10]
    assert session.stops == 0
    gateway.authentication_error = None
    worker.run_once()
    assert worker.login_state is LoginState.READY
    gateway.authentication_error = AikdaTransportError("second outage")
    worker.run_once()
    assert sleeps[-1] == 2


def test_transient_identity_probe_is_retried_without_forcing_login():
    clock = [100.0]
    calls = []
    def probe():
        calls.append(clock[0])
        return PlatformSessionObservation("identity_missing", status=200)
    worker, _, session, _ = worker_context(platform_session_probe=probe, monotonic=lambda: clock[0])
    worker._probe_platform_session()
    clock[0] += 30
    worker._probe_platform_session()
    assert len(calls) == 1 and session.stops == 0
    clock[0] += 31
    worker._probe_platform_session()
    assert len(calls) == 2 and worker.login_state is LoginState.READY


def test_token_renewal_has_cooldown_and_confirmed_expiry_requires_login():
    clock = [100.0]
    calls = []
    def renew():
        calls.append(clock[0])
        return PlatformSessionObservation("valid", status=200, access_seconds_left=3600)
    worker, _, _, _ = worker_context(platform_session_renew=renew, monotonic=lambda: clock[0])
    assert worker._attempt_platform_renewal("auth_rejected")
    clock[0] += 10
    assert not worker._attempt_platform_renewal("auth_rejected")
    assert len(calls) == 1
    clock[0] += 46
    assert worker._attempt_platform_renewal("auth_rejected")
    expired, _, session, _ = worker_context(platform_session_probe=lambda: PlatformSessionObservation(
        "auth_rejected", status=401, platform_code="session_expired"
    ))
    expired._probe_platform_session()
    assert session.stops == 1 and expired.login_state is LoginState.AUTH_REQUIRED


class LoginPage:
    def __init__(self, *, verification=False, same_origin=True, autofill=True, destination=None):
        self.url = "https://www.aikda.com/sign-in"
        self.verification, self.same_origin, self.autofill = verification, same_origin, autofill
        self.destination = destination or "https://www.aikda.com/chat"
        self.submissions = 0

    def locator(self, selector):
        page = self
        class Locator:
            def all(self): return [SimpleNamespace(is_visible=lambda: True)] if page.verification else []
            def filter(self, **kwargs): return self
            def locator(self, selector): return self
            def count(self): return 1
            def evaluate(self, script): return page.same_origin
            def click(self, **kwargs):
                page.submissions += 1
                page.url = page.destination
        return Locator()

    def wait_for_function(self, *args, **kwargs):
        if not self.autofill:
            raise PlaywrightTimeout("synthetic missing browser autofill")

    def wait_for_url(self, *args, **kwargs): pass


@pytest.mark.parametrize("options,expected", [
    ({"verification": True}, "verification_required"),
    ({"same_origin": False}, "unexpected_form_destination"),
    ({"autofill": False}, "autofill_not_available"),
    ({"destination": "https://verification.example.invalid/"}, "external_verification_required"),
    ({}, "authenticated"),
])
def test_automatic_login_checks_browser_form_and_never_retries_a_failed_attempt(tmp_path, options, expected):
    page = LoginPage(**options)
    session = SimpleNamespace(profile_path=tmp_path, login_url=page.url,
        open_login_page=lambda **kwargs: page,
        probe_platform_identity=lambda: PlatformSessionObservation("valid", status=200))
    login = AutomaticPlatformLogin(session)
    assert login.attempt() == expected
    submitted = page.submissions
    assert login.attempt() == "manual_login_or_cooldown_required"
    assert page.submissions == submitted
    checkpoint = json.loads((tmp_path / ".dzmm-auto-login-attempt.json").read_text())
    assert set(checkpoint) == {"outcome", "recorded_at"}
    login.acknowledge_manual_recovery()
    assert not (tmp_path / ".dzmm-auto-login-attempt.json").exists()


def test_automatic_login_refuses_an_untrusted_login_page(tmp_path):
    session = SimpleNamespace(profile_path=tmp_path, login_url="https://untrusted.example.invalid/sign-in")
    assert AutomaticPlatformLogin(session).attempt() == "unsupported_login_url"
    assert not list(tmp_path.iterdir())


def test_watchdog_logs_one_stall_until_progress_resumes(caplog):
    from dzmm_bot.browser import main
    main._AUTH_LOGGER.disabled = False
    outcomes = iter([False, False, True, False])
    progress = SimpleNamespace(wait=lambda timeout: next(outcomes), clear=lambda: None)
    with caplog.at_level(logging.INFO, logger=main._AUTH_LOGGER.name), pytest.raises(StopIteration):
        _watch_worker_progress(progress)
    assert caplog.text.count("event=worker_loop_stalled") == 2
    assert caplog.text.count("event=worker_loop_resumed") == 1


def test_usable_platform_renewal_refreshes_cookies_without_reconnecting(tmp_path):
    browser = BrowserSession(tmp_path, "https://www.aikda.com/sign-in", chat_url="https://www.aikda.com/chat")
    page = SimpleNamespace(
        url="https://www.aikda.com/chat",
        evaluate=lambda *args: {"outcome": "valid", "status": 200},
    )
    browser._context = SimpleNamespace(
        pages=[page],
        cookies=lambda urls: [{"name": "synthetic", "value": "renewed"}],
    )
    browser._stored_auth_session = lambda *args: None
    browser._upload_cookie_header = "synthetic=before"
    assert browser._sample_platform_session(token_endpoint=True).usable
    assert browser._upload_cookie_header == "synthetic=renewed"
