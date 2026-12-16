import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from threading import Event, Thread
from time import sleep

from dzmm_bot.auth_desktop import AuthDesktopController
from dzmm_bot.runtime.settings import Settings

from .auto_login import AutomaticPlatformLogin
from .bot_api import DzmmBotSender
from .core_client import CoreClient
from .session import BrowserSession
from .worker import BrowserWorker


_AUTH_LOGGER = logging.getLogger("dzmm_bot.browser.auth_diagnostics")
_HEARTBEAT_STALL_SECONDS = 30


def _watch_worker_progress(progress: Event) -> None:
    stalled = False
    while True:
        if progress.wait(_HEARTBEAT_STALL_SECONDS):
            progress.clear()
            if stalled:
                _AUTH_LOGGER.info("event=worker_loop_resumed")
                stalled = False
        elif not stalled:
            _AUTH_LOGGER.warning(
                "event=worker_loop_stalled threshold_seconds=%s", _HEARTBEAT_STALL_SECONDS
            )
            stalled = True


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    _AUTH_LOGGER.setLevel(logging.INFO)
    settings = Settings.from_environment()
    worker = create_worker(settings)
    progress = Event()
    Thread(target=_watch_worker_progress, args=(progress,), name="dzmm-loop-watchdog", daemon=True).start()
    while True:
        progress.set()
        worker.run_once()
        sleep(1)


def create_worker(settings: Settings) -> BrowserWorker:
    autofill_login = os.environ.get("DZMM_AUTO_LOGIN_AUTOFILL", "false").lower() == "true"
    session = BrowserSession(
        settings.browser_profile,
        settings.login_url,
        chat_url=settings.chat_url,
        cdp_port=settings.browser_cdp_port,
        full_chromium=autofill_login,
        ignored_sender_ids=(
            (settings.long_message_bot_id,)
            if settings.long_message_bot_id is not None
            else ()
        ),
    )
    worker: BrowserWorker
    desktop = AuthDesktopController(
        runtime_dir=Path("/var/lib/dzmm-browser/runtime"),
        profile_dir=settings.browser_profile,
        login_url=settings.login_url,
        login_state=lambda: worker.login_state.value,
        browser_stopped=lambda: worker.browser_stopped,
        browser_executable=_playwright_chromium_executable(),
        novnc_port=settings.novnc_port,
    )
    bot_sender = DzmmBotSender(settings.bot_api_token) if settings.bot_api_token else None
    worker = BrowserWorker(
        worker_id=os.environ.get("DZMM_WORKER_ID", "browser-worker-1"),
        core=CoreClient(
            f"http://127.0.0.1:{settings.core_api_port}", settings.core_token
        ),
        session=session,
        desktop=desktop,
        clock=lambda: datetime.now(ZoneInfo("Asia/Shanghai")),
        bot_sender=bot_sender,
        long_message_bot_id=settings.long_message_bot_id,
        outbound_concurrency=settings.outbound_concurrency,
        platform_session_probe=session.probe_platform_identity,
        platform_session_renew=session.renew_platform_session,
        automatic_login=AutomaticPlatformLogin(session) if autofill_login else None,
    )
    return worker


def _playwright_chromium_executable() -> str:
    executables = sorted(
        Path.home().glob(
            ".cache/ms-playwright/chromium-*/chrome-linux64/chrome"
        )
    )
    if not executables:
        raise RuntimeError("Playwright Chromium is not installed")
    return str(executables[-1])


if __name__ == "__main__":
    main()
