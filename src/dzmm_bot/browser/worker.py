from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo
import json
import logging
from threading import Event, Lock
from time import monotonic as default_monotonic, sleep as default_sleep
from typing import Protocol
from uuid import UUID, uuid5

from socketio.exceptions import TimeoutError as SocketTimeoutError

from dzmm_bot.runtime.contracts import (
    DirectChatRoom,
    GroupChatRuntimeUpdate,
    GroupChatTarget,
    InboundMessage,
    LoginState,
    MessageReference,
)
from dzmm_bot.runtime.outbound import group_message_chunks

from .auto_login import AutomaticPlatformLogin
from .bot_api import DzmmBotSendError
from .black_history_card import render_black_history_card
from .workstation_image import render_workstation_image
from .core_client import CorePort, OutboundClaim, WorkerCommand
from .aikda_socket import (
    AikdaAuthenticationError,
    AikdaMemberRemovalRejectedError,
    AikdaMessageRejectedError,
    AikdaTransportError,
)
from .session import BrowserSession, ChatGateway, ImageUploadRejectedError, PlatformSessionObservation


_LOGGER = logging.getLogger(__name__)
_AUTH_LOGGER = logging.getLogger("dzmm_bot.browser.auth_diagnostics")
_DIRECT_ENTRY_COMMANDS = {
    "/上架暗网",
    "/取消上架",
    "/确认",
    "/报价",
    "/公开",
    "/不公开",
    "/确认收货",
    "/投诉",
    "/股市",
    "/我的持仓",
    "/我的持股",
    "/查看暗网",
    "/登陆暗网",
    "/登录暗网",
    "/暗网",
    "/我的公演预约",
    "/取消公演预约",
    "/延期",
    "/公司的故事集",
    "/删除黑历史",
    "/下一页",
    "/推荐昵称",
}
_DIRECT_ENTRY_COMMANDS.update({'/新手', '/新手替换', '/新手选择', '/新手方向', '/新手教学', '/新手模拟'})
_DIRECT_ENTRY_COMMANDS.update({'/关系申请', '/关系详情', '/撤回绑定', '/确认解除关系', '/绑定关系', '/亲密度', '/我的亲密度', '/同意绑定', '/解除关系', '/我的关系', '/拒绝绑定', '/修改关系'})
_OUTBOUND_BATCH_SIZE = 20
_OUTBOUND_BATCH_BUDGET_SECONDS = 2.0
_GROUP_TARGET_SYNC_INTERVAL_SECONDS = 5.0
_RECONNECT_DELAYS_SECONDS = (2, 5, 10)
_PLATFORM_PROBE_INTERVAL_SECONDS = 300
_PLATFORM_PROBE_FAILURE_INTERVAL_SECONDS = 60
_ACCESS_EXPIRY_MARGIN_SECONDS = 60
_PROACTIVE_RENEWAL_MARGIN_SECONDS = 120
_PLATFORM_RENEWAL_COOLDOWN_SECONDS = 45
_NATIVE_REFRESH_WINDOW_SECONDS = 95
_RENEWAL_FALLBACK_SECONDS = 35
_MAX_PLATFORM_DENIALS = 3
_AUTO_LOGIN_REASONS = {
    "session_expired",
    "session_no_longer_exists",
    "refresh_token_unavailable",
    "refresh_token_already_used",
    "repeated_auth_rejection_unclassified",
    "platform_sign_in_page",
    "platform_identity_missing",
}
_MANUAL_AUTH_COMMANDS = {"start_auth", "finish_auth", "cancel_auth"}
_BROWSER_SEND_INTERVAL_SECONDS = 1.0
_MAIN_ACCOUNT_TOKEN_CAPACITY = 1
_MAIN_ACCOUNT_TOKEN_REFILL_SECONDS = 2.0
_RATE_LIMIT_RETRY_DELAY_SECONDS = 60
_MAX_TEMPORARY_REJECTIONS = 3


class MainAccountSendDeferred(RuntimeError):
    def __init__(self, retry_delay_seconds: int) -> None:
        self.retry_delay_seconds = retry_delay_seconds


class ManualDesktop(Protocol):
    def start(self) -> None: ...

    def stop(self) -> None: ...


class BotSender(Protocol):
    def send_to(self, chatroom_id: str, text: str) -> str: ...


class BrowserWorker:
    def __init__(
        self,
        *,
        worker_id: str,
        core: CorePort,
        session: BrowserSession,
        desktop: ManualDesktop,
        clock: Callable[[], datetime] = lambda: datetime.now(ZoneInfo("Asia/Shanghai")),
        monotonic: Callable[[], float] = default_monotonic,
        sleep: Callable[[float], None] = default_sleep,
        lease_seconds: int = 30,
        bot_sender: BotSender | None = None,
        long_message_bot_id: str | None = None,
        outbound_concurrency: int = 4,
        platform_session_probe: Callable[[], PlatformSessionObservation] | None = None,
        platform_session_renew: Callable[[], PlatformSessionObservation] | None = None,
        automatic_login: AutomaticPlatformLogin | None = None,
    ) -> None:
        if not 1 <= outbound_concurrency <= 16:
            raise ValueError("outbound_concurrency must be between 1 and 16")
        self._worker_id = worker_id
        self._core = core
        self._session = session
        self._desktop = desktop
        self._clock = clock
        self._monotonic = monotonic
        self._sleep = sleep
        self._lease_seconds = lease_seconds
        self._bot_sender = bot_sender
        self._long_message_bot_id = long_message_bot_id
        self._bot_delivery_status = (
            ("unknown", None) if bot_sender is not None else ("unconfigured", None)
        )
        self._gateway: ChatGateway | None = None
        self._listening = True
        self._login_state = LoginState.READY
        self._seen_message_ids: set[str] = set()
        self._auth_loss_reported = False
        self._auth_backoff = 1
        self._reconnect_attempt = 0
        self._platform_session_probe = platform_session_probe
        self._platform_session_renew = platform_session_renew
        self._automatic_login = automatic_login
        self._automatic_login_attempted = False
        self._manual_recovery_pending = False
        self._next_platform_probe_at = 0.0
        self._next_platform_renewal_at = 0.0
        self._access_token_expires_at: float | None = None
        self._next_cookie_check_at = 0.0
        self._platform_renewal_blocked: str | None = None
        self._consecutive_platform_denials = 0
        self._manual_auth_confirmed = False
        self._inbound_executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="dzmm-inbound"
        )
        self._outbound_executor = ThreadPoolExecutor(
            max_workers=outbound_concurrency, thread_name_prefix="dzmm-outbound"
        )
        self._metadata_executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="dzmm-platform-metadata"
        )
        self._metadata_future: Future[None] | None = None
        self._outbound_concurrency = outbound_concurrency
        self._outbound_futures: dict[str, Future[None]] = {}
        self._browser_send_lock = Lock()
        self._next_browser_send_at = 0.0
        self._main_account_send_lock = Lock()
        self._main_account_send_tokens = float(_MAIN_ACCOUNT_TOKEN_CAPACITY)
        self._main_account_tokens_updated_at = self._monotonic()
        self._main_account_cooldown_until = 0.0
        self._temporary_rejection_counts: dict[UUID, int] = {}
        self._paused_messages: list[InboundMessage] = []
        self._paused_messages_lock = Lock()
        self._group_targets: tuple[GroupChatTarget, ...] = ()
        self._next_group_target_sync_at: datetime | None = None
        self._next_gender_sync_at: datetime | None = None
        self._disabled_group_updates: list[GroupChatRuntimeUpdate] = []
        self._group_connected_at: dict[str, datetime] = {}
        self._group_last_inbound_at: dict[str, datetime] = {}
        self._group_last_outbound_at: dict[str, datetime] = {}
        self._gateway_reconnect_requested = Event()

    @property
    def login_state(self) -> LoginState:
        return self._login_state

    @property
    def browser_stopped(self) -> bool:
        return self._gateway is None

    def run_once(self) -> None:
        now = self._clock()
        self._sync_group_targets(now)
        self._reconnect_gateway_if_requested()
        command = self._core.claim_command(
            self._worker_id, now, self._lease_seconds
        )
        if command is not None:
            self._execute_command(command)

        transport_ready = True
        if self._login_state is not LoginState.AUTH_IN_PROGRESS and not self._platform_renewal_blocked:
            try:
                gateway = self._ensure_gateway()
                authenticated = gateway.is_authenticated()
            except AikdaAuthenticationError as error:
                self._recover_browser_session("authentication_check_rejected", error.status_code)
            except AikdaTransportError as error:
                self._report_group_runtime(now)
                self._wait_for_reconnect("authentication check", error, now)
                return
            except Exception:
                _LOGGER.exception("browser transport check failed")
                transport_ready = False
            else:
                if authenticated or self._manual_auth_confirmed:
                    if authenticated and self._login_state is LoginState.AUTH_REQUIRED:
                        _AUTH_LOGGER.info("event=authentication_recovered worker=%s", self._worker_id)
                        self._next_platform_probe_at = 0.0
                    self._login_state = LoginState.READY
                    self._auth_loss_reported = False
                    self._auth_backoff = 1
                else:
                    self._recover_browser_session("gateway_not_authenticated")

        self._report_group_runtime(now)

        self._sync_listener_state()
        self._flush_paused_messages()

        if self._login_state is LoginState.AUTH_REQUIRED:
            if self._attempt_automatic_login():
                return
            self._run_daily_jobs(now)
            if self._gateway is not None:
                self._probe_platform_session()
            delay = self._auth_backoff
            self._auth_backoff = min(self._auth_backoff * 2, 2)
            self._sleep(delay)
            return
        if self._login_state is LoginState.AUTH_IN_PROGRESS:
            self._run_daily_jobs(now)
            return
        if not transport_ready:
            self._run_daily_jobs(now)
            return

        gateway = self._ensure_gateway()
        self._start_outbound_if_idle(gateway)
        self._process_profile_image_cleanup()
        self._process_profile_image_upload(gateway)
        self._process_custom_command_image_cleanup()
        self._process_custom_command_image_upload(gateway)
        if self._listening:
            try:
                direct_targets = self._core.direct_inbound_chatroom_ids()
                messages = gateway.read_new(direct_targets)
            except NotImplementedError:
                self._listening = False
                messages = []
            except AikdaAuthenticationError as error:
                self._recover_browser_session("message_read_rejected", error.status_code)
                self._sync_listener_state()
                return
            except AikdaTransportError as error:
                gateway.close()
                self._wait_for_reconnect("message read", error, now)
                return
            except Exception:
                _LOGGER.exception("browser message read failed")
                gateway.close()
                self._run_daily_jobs(now)
                return
            for message in messages:
                if message.platform_message_id in self._seen_message_ids:
                    continue
                self._queue_inbound(message)
                self._seen_message_ids.add(message.platform_message_id)

        self._run_daily_jobs(now)

        if self._metadata_future is None or self._metadata_future.done():
            self._metadata_future = self._metadata_executor.submit(
                self._refresh_platform_metadata, gateway
            )

        recall = self._core.claim_outbound_recall(
            self._worker_id, self._clock(), self._lease_seconds
        )
        if recall is not None:
            try:
                gateway.retract(
                    recall.platform_sent_id,
                    chatroom_id=recall.destination_chatroom_id,
                )
            except Exception:
                _LOGGER.exception("outbound retraction failed: %s", recall.id)
                self._core.fail_outbound_recall(
                    recall.id,
                    self._worker_id,
                    recall.lease_token,
                    self._clock(),
                )
            else:
                self._core.confirm_outbound_recalled(
                    recall.id,
                    self._worker_id,
                    recall.lease_token,
                    self._clock(),
                )

        if self._reconnect_attempt:
            _LOGGER.info("browser connection recovered")
            self._reconnect_attempt = 0
        self._maintain_recovery(gateway)
        self._probe_platform_session()

    def _probe_platform_session(self) -> None:
        if self._platform_session_probe is None or self._platform_renewal_blocked:
            return
        started = self._monotonic()
        if (
            self._login_state is LoginState.READY
            and self._access_token_expires_at is not None
            and self._access_token_expires_at - started <= _PROACTIVE_RENEWAL_MARGIN_SECONDS
        ):
            # Leave the page's refresh window free of overlapping auth requests.
            left = self._access_token_expires_at - started
            if (
                _RENEWAL_FALLBACK_SECONDS < left <= _NATIVE_REFRESH_WINDOW_SECONDS
                and not self._consecutive_platform_denials
                and self._platform_session_renew is not None
            ):
                if started < self._next_cookie_check_at:
                    return
                self._next_cookie_check_at = started + 5
                try:
                    cached = self._session.platform_cookie_seconds_left()
                except Exception as error:
                    _AUTH_LOGGER.warning("event=platform_cookie_check_failed error=%s", type(error).__name__)
                    cached = None
                if cached is not None and 0 < cached <= left + 5:
                    return
                # Verify the identity before accepting a new cookie or declaring loss.
                _AUTH_LOGGER.info(
                    "event=platform_cookie_change worker=%s previous_seconds=%d access_seconds_left=%s",
                    self._worker_id, left, cached,
                )
                self._next_platform_probe_at = 0.0
            else:
                self._attempt_platform_renewal("access_token_near_expiry")
            if self._platform_renewal_blocked:
                self._recover_browser_session(self._platform_renewal_blocked)
                return
        if started < self._next_platform_probe_at:
            return
        try:
            observation = self._platform_session_probe()
        except Exception as error:
            observation = PlatformSessionObservation(type(error).__name__)
        finished = self._monotonic()
        interval = (
            _PLATFORM_PROBE_INTERVAL_SECONDS if observation.usable
            else _PLATFORM_PROBE_FAILURE_INTERVAL_SECONDS
        )
        remaining = observation.access_seconds_left
        if observation.usable and remaining is not None:
            self._access_token_expires_at = finished + remaining
        if remaining is not None and remaining > _ACCESS_EXPIRY_MARGIN_SECONDS:
            interval = min(interval, remaining - _ACCESS_EXPIRY_MARGIN_SECONDS)
        self._next_platform_probe_at = finished + interval
        _AUTH_LOGGER.log(
            logging.INFO if observation.usable else logging.WARNING,
            "event=platform_session_probe worker=%s outcome=%s status=%s access_seconds_left=%s platform_code=%s elapsed_ms=%d",
            self._worker_id, observation.outcome, observation.status, remaining,
            observation.platform_code, (finished - started) * 1000,
        )
        if observation.usable and self._manual_recovery_pending:
            self._manual_recovery_pending = False
            self._automatic_login_attempted = False
            if self._automatic_login is not None:
                try:
                    self._automatic_login.acknowledge_manual_recovery()
                except OSError:
                    _AUTH_LOGGER.warning("event=automatic_login_checkpoint_reset_failed worker=%s", self._worker_id)
        if observation.outcome != "auth_rejected":
            self._consecutive_platform_denials = 0
        if observation.new_login_reason:
            self._platform_renewal_blocked = observation.new_login_reason
        elif (
            observation.outcome == "identity_missing"
            and observation.status == 200
            and self._automatic_login is not None
        ):
            self._platform_renewal_blocked = "platform_identity_missing"
        elif (
            observation.outcome == "sign_in_required"
            and self._automatic_login is not None
        ):
            self._platform_renewal_blocked = "platform_sign_in_page"
        elif observation.outcome == "auth_rejected" and self._platform_session_renew is not None:
            reason = "access_token_expired" if remaining is not None and remaining <= 0 else "auth_rejected_unclassified"
            if self._attempt_platform_renewal(reason):
                self._consecutive_platform_denials = 0
            else:
                self._consecutive_platform_denials += 1
                if self._consecutive_platform_denials >= _MAX_PLATFORM_DENIALS and not self._platform_renewal_blocked:
                    self._platform_renewal_blocked = "repeated_auth_rejection_unclassified"
        elif observation.outcome == "valid" and remaining is not None and remaining <= _PROACTIVE_RENEWAL_MARGIN_SECONDS:
            self._attempt_platform_renewal("access_token_near_expiry")
        if self._platform_renewal_blocked:
            self._recover_browser_session(self._platform_renewal_blocked, observation.status)

    def _attempt_automatic_login(self) -> bool:
        if (
            self._automatic_login is None
            or self._automatic_login_attempted
            or self._platform_renewal_blocked not in _AUTO_LOGIN_REASONS
        ):
            return False
        self._automatic_login_attempted = True
        _AUTH_LOGGER.info(
            "event=automatic_login_started worker=%s reason=%s",
            self._worker_id, self._platform_renewal_blocked,
        )
        try:
            if self._platform_renewal_blocked == "platform_identity_missing":
                outcome = self._automatic_login.attempt(clear_session=True)
            else:
                outcome = self._automatic_login.attempt()
        except Exception as error:
            outcome = type(error).__name__
        _AUTH_LOGGER.log(
            logging.INFO if outcome == "authenticated" else logging.WARNING,
            "event=automatic_login_result worker=%s outcome=%s", self._worker_id, outcome,
        )
        if outcome != "authenticated":
            return False

        self._gateway = self._configure_gateway(self._session.start_headless())
        self._platform_renewal_blocked = None
        self._consecutive_platform_denials = 0
        self._next_platform_probe_at = 0.0
        self._next_platform_renewal_at = 0.0
        self._access_token_expires_at = None
        self._auth_loss_reported = False
        self._auth_backoff = 1
        self._automatic_login_attempted = False
        self._login_state = LoginState.READY
        self._sync_listener_state()
        return True

    def _attempt_platform_renewal(self, reason: str) -> bool:
        if self._platform_session_renew is None or self._platform_renewal_blocked:
            return False
        started = self._monotonic()
        if started < self._next_platform_renewal_at:
            return False
        self._next_platform_renewal_at = started + _PLATFORM_RENEWAL_COOLDOWN_SECONDS
        try:
            observation = self._platform_session_renew()
        except Exception as error:
            observation = PlatformSessionObservation(type(error).__name__)
        finished = self._monotonic()
        previous_expiry = self._access_token_expires_at
        expiry_advanced = None
        if observation.usable and observation.access_seconds_left is not None:
            self._access_token_expires_at = finished + observation.access_seconds_left
            if previous_expiry is not None:
                expiry_advanced = self._access_token_expires_at > previous_expiry + 5
        self._platform_renewal_blocked = observation.new_login_reason
        _AUTH_LOGGER.log(
            logging.INFO if observation.usable else logging.WARNING,
            "event=platform_session_renewal worker=%s reason=%s outcome=%s status=%s access_seconds_left=%s expiry_advanced=%s platform_code=%s elapsed_ms=%d",
            self._worker_id, reason, observation.outcome, observation.status,
            observation.access_seconds_left, expiry_advanced, observation.platform_code,
            (finished - started) * 1000,
        )
        if observation.usable and (expiry_advanced is not False or reason != "access_token_near_expiry"):
            self._next_platform_probe_at = 0.0
        return observation.usable

    def _wait_for_reconnect(
        self, stage: str, error: AikdaTransportError, now: datetime
    ) -> None:
        delay = _RECONNECT_DELAYS_SECONDS[self._reconnect_attempt]
        self._reconnect_attempt = min(
            self._reconnect_attempt + 1, len(_RECONNECT_DELAYS_SECONDS) - 1
        )
        _LOGGER.warning(
            "browser reconnect pending stage=%s error=%s retry_in=%ss",
            stage,
            type(error).__name__,
            delay,
        )
        self._listening = False
        self._sync_listener_state()
        self._probe_platform_session()
        self._run_daily_jobs(now)
        self._sleep(delay)

    def _run_daily_jobs(self, now: datetime) -> None:
        try:
            self._core.run_daily_jobs(now)
        except Exception:
            _LOGGER.exception("daily jobs failed")

    def _refresh_platform_metadata(self, gateway: ChatGateway) -> None:
        self._process_platform_nickname_refresh(gateway)
        self._sync_platform_genders(gateway)

    def _process_platform_nickname_refresh(self, gateway: ChatGateway) -> None:
        try:
            claim = self._core.claim_platform_nickname_refresh(self._clock())
            if claim is None:
                return
            nickname = gateway.lookup_platform_nickname(
                claim.chatroom_id, claim.platform_id
            )
            self._core.complete_platform_nickname_refresh(
                claim.platform_id, nickname, self._clock()
            )
        except Exception:
            _LOGGER.warning("platform nickname refresh failed", exc_info=True)

    def _sync_platform_genders(self, gateway: ChatGateway) -> None:
        """平台性别回填（每 6 小时一次）：getMembers gender → core，
        core 只回填 users.gender='unknown'，显式 /设置性别 优先。"""
        now = self._clock()
        if self._next_gender_sync_at is not None and now < self._next_gender_sync_at:
            return
        # 先拨快节流再尝试：平台故障时不逐轮重试
        self._next_gender_sync_at = now + timedelta(hours=6)
        genders: dict[str, str] = {}
        for target in self._group_targets:
            try:
                found = gateway.member_genders(target.chatroom_id)
            except Exception:
                _LOGGER.exception(
                    "member gender lookup failed chatroom=%s", target.chatroom_id
                )
                continue
            genders.update(found)
        if not genders:
            return
        try:
            self._core.sync_platform_genders(genders)
        except Exception:
            _LOGGER.exception("platform gender sync failed")

    def _process_profile_image_upload(self, gateway: ChatGateway) -> None:
        claim = self._core.claim_profile_image_upload(
            self._worker_id, self._clock(), self._lease_seconds
        )
        if claim is None:
            return
        path = Path(claim.temp_path)
        reported = False
        try:
            result = gateway.upload_image(path, claim.mime_type)
            image_url = result.get("url") if isinstance(result, dict) else None
            if not isinstance(image_url, str) or not image_url:
                raise ValueError("upload response missing image URL")
            reported = self._core.complete_profile_image_upload(
                claim.id, self._worker_id, claim.lease_token,
                image_url, self._clock(),
            )
        except Exception:
            _LOGGER.exception("profile image upload failed: %s", claim.id)
            try:
                reported = self._core.fail_profile_image_upload(
                    claim.id, self._worker_id, claim.lease_token,
                    "upload_failed", self._clock(),
                )
            except Exception:
                _LOGGER.exception("profile image upload failure report failed: %s", claim.id)
        finally:
            if reported:
                path.unlink(missing_ok=True)

    def _process_profile_image_cleanup(self) -> None:
        claim = self._core.claim_profile_image_cleanup(
            self._worker_id, self._clock(), self._lease_seconds
        )
        if claim is None:
            return
        try:
            Path(claim.temp_path).unlink(missing_ok=True)
        except OSError:
            _LOGGER.exception("profile image temp cleanup failed: %s", claim.id)
            return
        self._core.complete_profile_image_cleanup(
            claim.id, self._worker_id, claim.lease_token, self._clock()
        )

    def _process_custom_command_image_upload(self, gateway: ChatGateway) -> None:
        claim = self._core.claim_custom_command_image_upload(
            self._worker_id, self._clock(), self._lease_seconds
        )
        if claim is None:
            return
        path = Path(claim.temp_path)
        reported = False
        try:
            result = gateway.upload_image(path, claim.mime_type)
            image_url = result.get("url") if isinstance(result, dict) else None
            if not isinstance(image_url, str) or not image_url:
                raise ValueError("upload response missing image URL")
            reported = self._core.complete_custom_command_image_upload(
                claim.id, self._worker_id, claim.lease_token,
                image_url, self._clock(),
            )
        except Exception as exc:
            _LOGGER.exception("custom command image upload failed: %s", claim.id)
            summary = (
                f"平台上传返回 HTTP {exc.status_code}"
                if isinstance(exc, ImageUploadRejectedError) else "upload_failed"
            )
            try:
                reported = self._core.fail_custom_command_image_upload(
                    claim.id, self._worker_id, claim.lease_token,
                    summary, self._clock(),
                )
            except Exception:
                _LOGGER.exception("custom command image upload failure report failed: %s", claim.id)
        finally:
            if reported:
                path.unlink(missing_ok=True)

    def _process_custom_command_image_cleanup(self) -> None:
        claim = self._core.claim_custom_command_image_cleanup(
            self._worker_id, self._clock(), self._lease_seconds
        )
        if claim is None:
            return
        try:
            Path(claim.temp_path).unlink(missing_ok=True)
        except OSError:
            _LOGGER.exception("custom command image temp cleanup failed: %s", claim.id)
            return
        self._core.complete_custom_command_image_cleanup(
            claim.id, self._worker_id, claim.lease_token, self._clock()
        )

    def _queue_inbound(self, message: InboundMessage) -> None:
        if not self._listening:
            with self._paused_messages_lock:
                self._paused_messages.append(message)
            return
        self._inbound_executor.submit(self._dispatch_inbound, message)

    def _flush_paused_messages(self) -> None:
        if not self._listening:
            return
        with self._paused_messages_lock:
            messages, self._paused_messages = self._paused_messages, []
        for message in messages:
            self._queue_inbound(message)

    def _dispatch_inbound(self, message: InboundMessage) -> None:
        if message.source_type == "group" and message.chatroom_id is not None:
            self._group_last_inbound_at[message.chatroom_id] = self._clock()
        if message.source_type == "direct" and message.chatroom_id is not None:
            self._core.sync_direct_chats(
                [DirectChatRoom(message.sender_platform_id, message.chatroom_id)],
                self._clock(),
            )
            content = message.content.strip()
            command = content.split(maxsplit=1)[0] if content else ""
            if (
                content != "/投稿 随机事件"
                and command not in _DIRECT_ENTRY_COMMANDS
                and message.chatroom_id not in self._core.direct_inbound_chatroom_ids()
            ):
                return
        self._core.submit_inbound(message)

    def _start_outbound_if_idle(self, gateway: ChatGateway) -> None:
        for delivery_key, future in tuple(self._outbound_futures.items()):
            if not future.done():
                continue
            del self._outbound_futures[delivery_key]
            try:
                future.result()
            except Exception:
                _LOGGER.exception(
                    "outbound delivery task failed: %s", delivery_key
                )
        while len(self._outbound_futures) < self._outbound_concurrency:
            outbound = self._core.claim_outbound(
                self._worker_id,
                self._clock(),
                self._lease_seconds,
                tuple(self._outbound_futures),
            )
            if outbound is None:
                return
            delivery_key = outbound.delivery_key
            self._outbound_futures[delivery_key] = self._outbound_executor.submit(
                self._drain_outbound, gateway, outbound
            )

    def _drain_outbound(self, gateway: ChatGateway, outbound) -> None:
        started_at = self._monotonic()
        sent_count = 0
        while sent_count < _OUTBOUND_BATCH_SIZE:
            if self._monotonic() - started_at >= _OUTBOUND_BATCH_BUDGET_SECONDS:
                return
            if outbound is None:
                outbound = self._core.claim_outbound(
                    self._worker_id,
                    self._clock(),
                    self._lease_seconds,
                    required_delivery_key=delivery_key,
                )
                if outbound is None:
                    return
            delivery_key = outbound.delivery_key
            if not self._send_one_outbound(gateway, outbound):
                return
            sent_count += 1
            outbound = None

    def _send_one_outbound(self, gateway: ChatGateway, outbound) -> bool:
        try:
            if outbound.delivery_kind == "direct":
                platform_sent_id = self._send_with_main_account_tokens(
                    lambda: self._send_outbound(gateway, outbound)
                )
            else:
                platform_sent_id = self._send_outbound(gateway, outbound)
        except MainAccountSendDeferred as error:
            self._core.release_outbound(
                outbound.id,
                self._worker_id,
                outbound.lease_token,
                self._clock(),
                retry_delay_seconds=error.retry_delay_seconds,
            )
            return False
        except SocketTimeoutError:
            _LOGGER.warning("outbound acknowledgement timed out: %s", outbound.id)
            self._gateway_reconnect_requested.set()
            if (
                outbound.delivery_kind == "liar_dice_hand"
                and outbound.attempt_count >= 2
            ):
                self._core.mark_outbound_failed(
                    outbound.id,
                    self._worker_id,
                    outbound.lease_token,
                    self._clock(),
                )
            else:
                self._core.release_outbound(
                    outbound.id,
                    self._worker_id,
                    outbound.lease_token,
                    self._clock(),
                )
            return False
        except AikdaMessageRejectedError as error:
            _LOGGER.warning(
                "outbound send rejected: %s: %s", outbound.id, error
            )
            if outbound.is_dark_market_list:
                self._temporary_rejection_counts.pop(outbound.id, None)
                self._core.mark_outbound_failed(
                    outbound.id,
                    self._worker_id,
                    outbound.lease_token,
                    self._clock(),
                )
            elif "请稍后再试" in str(error):
                rejection_count = (
                    self._temporary_rejection_counts.get(outbound.id, 0) + 1
                )
                if rejection_count >= _MAX_TEMPORARY_REJECTIONS:
                    self._temporary_rejection_counts.pop(outbound.id, None)
                    self._core.mark_outbound_failed(
                        outbound.id,
                        self._worker_id,
                        outbound.lease_token,
                        self._clock(),
                    )
                else:
                    self._temporary_rejection_counts[outbound.id] = rejection_count
                    self._core.release_outbound(
                        outbound.id,
                        self._worker_id,
                        outbound.lease_token,
                        self._clock(),
                        retry_delay_seconds=_RATE_LIMIT_RETRY_DELAY_SECONDS,
                    )
            else:
                self._temporary_rejection_counts.pop(outbound.id, None)
                self._core.mark_outbound_failed(
                    outbound.id,
                    self._worker_id,
                    outbound.lease_token,
                    self._clock(),
                )
            return False
        except DzmmBotSendError as error:
            _LOGGER.warning("Bot API outbound send failed: %s: %s", outbound.id, error)
            self._core.mark_outbound_failed(
                outbound.id,
                self._worker_id,
                outbound.lease_token,
                self._clock(),
            )
            return False
        except Exception as error:
            if "请勿发送重复内容" in str(error):
                _LOGGER.warning("outbound content rejected as duplicate: %s", outbound.id)
                self._core.mark_outbound_failed(
                    outbound.id,
                    self._worker_id,
                    outbound.lease_token,
                    self._clock(),
                )
                return False
            _LOGGER.exception("outbound send failed: %s", outbound.id)
            self._gateway_reconnect_requested.set()
            self._core.release_outbound(
                outbound.id,
                self._worker_id,
                outbound.lease_token,
                self._clock(),
            )
            return False
        self._temporary_rejection_counts.pop(outbound.id, None)
        self._core.confirm_sent(
            outbound.id,
            self._worker_id,
            outbound.lease_token,
            platform_sent_id,
            self._clock(),
        )
        if outbound.destination_chatroom_id is not None:
            self._group_last_outbound_at[
                outbound.destination_chatroom_id
            ] = self._clock()
        return True

    def _sync_group_targets(self, now: datetime) -> None:
        if (
            self._next_group_target_sync_at is not None
            and now < self._next_group_target_sync_at
        ):
            return
        self._next_group_target_sync_at = now + timedelta(
            seconds=_GROUP_TARGET_SYNC_INTERVAL_SECONDS
        )
        try:
            targets = self._core.group_chat_targets()
            previous = {
                target.group_chat_id: target for target in self._group_targets
            }
            current_targets = {target.group_chat_id: target for target in targets}
            self._session.configure_group_chats(targets)
        except Exception:
            _LOGGER.exception("group chat target synchronization failed")
            return
        self._disabled_group_updates.extend(
            GroupChatRuntimeUpdate(group_id, "disabled")
            for group_id in previous.keys() - current_targets.keys()
        )
        self._group_targets = targets
        if self._gateway is not None:
            self._gateway.configure_group_rooms(targets)
        self._report_group_runtime(now)

    def _report_group_runtime(self, now: datetime) -> None:
        states: dict[str, tuple[str, str | None]] = {}
        if self._gateway is not None:
            try:
                states = self._gateway.group_room_states()
            except Exception:
                _LOGGER.exception("group chat runtime state read failed")
        updates = list(self._disabled_group_updates)
        for target in self._group_targets:
            state, error = states.get(target.chatroom_id, ("pending", None))
            if self._login_state is not LoginState.READY and state == "connected":
                state = "pending"
            if state == "connected":
                connected_at = self._group_connected_at.setdefault(
                    target.chatroom_id, now
                )
            else:
                connected_at = self._group_connected_at.get(target.chatroom_id)
            updates.append(
                GroupChatRuntimeUpdate(
                    target.group_chat_id,
                    state,
                    last_connected_at=connected_at,
                    last_inbound_at=self._group_last_inbound_at.get(
                        target.chatroom_id
                    ),
                    last_outbound_at=self._group_last_outbound_at.get(
                        target.chatroom_id
                    ),
                    last_error_summary=error,
                )
            )
        if not updates:
            return
        try:
            accepted = self._core.sync_group_chat_runtime(
                self._worker_id, tuple(updates), now
            )
        except Exception:
            _LOGGER.exception("group chat runtime synchronization failed")
            return
        if accepted:
            self._disabled_group_updates.clear()

    def _send_outbound(self, gateway: ChatGateway, outbound) -> str:
        platform_message_id = str(outbound.id)
        reference = self._outbound_reference(outbound)
        text = outbound.text
        if outbound.content_type == "history_image":
            payload = json.loads(text)
            image_url = payload["image_url"]
            image_alt = payload.get("image_alt") or "黑历史"
            failure_text = "这条黑历史图片已经失效，暂时无法查看。"
            if outbound.destination_chatroom_id is not None:
                def send_image() -> str:
                    try:
                        return gateway.send_image_to(
                            outbound.destination_chatroom_id,
                            image_url,
                            alt=image_alt,
                            message_id=platform_message_id,
                            reference=reference,
                        )
                    except AikdaMessageRejectedError as error:
                        if "请稍后再试" in str(error):
                            raise
                        return gateway.send_to(
                            outbound.destination_chatroom_id,
                            failure_text,
                            message_id=platform_message_id,
                            reference=reference,
                        )
                if outbound.delivery_kind == "direct":
                    return self._send_direct_with_interval(send_image)
                return self._send_with_main_account_tokens(send_image)
            def send_group_image() -> str:
                try:
                    return gateway.send_image(
                        image_url,
                        alt=image_alt,
                        message_id=platform_message_id,
                        reference=reference,
                    )
                except AikdaMessageRejectedError as error:
                    if "请稍后再试" in str(error):
                        raise
                    return gateway.send(
                        failure_text,
                        message_id=platform_message_id,
                        reference=reference,
                    )
            return self._send_with_main_account_tokens(send_group_image)
        if outbound.content_type in {"history_card", "workstation"}:
            payload = json.loads(text)
            is_workstation = outbound.content_type == "workstation"
            image_alt = f"{payload['display_name']}的工位（工号：{payload['employee_number']}）" if is_workstation else "黑历史"
            with TemporaryDirectory(prefix="dzmm-black-history-") as directory:
                path = Path(directory) / "card.png"
                renderer = render_workstation_image if is_workstation else render_black_history_card
                renderer(payload, path)
                upload = gateway.upload_image(path, "image/png")
                image_url = upload.get("url")
                if not isinstance(image_url, str) or not image_url:
                    raise RuntimeError("black history card upload missing URL")
                if outbound.destination_chatroom_id is not None:
                    send_image = lambda: gateway.send_image_to(
                        outbound.destination_chatroom_id,
                        image_url,
                        alt=image_alt,
                        message_id=platform_message_id,
                        reference=reference,
                    )
                    if outbound.delivery_kind == "direct":
                        return self._send_direct_with_interval(send_image)
                    return self._send_with_main_account_tokens(send_image)
                return self._send_with_main_account_tokens(
                    lambda: gateway.send_image(
                        image_url,
                        alt=image_alt,
                        message_id=platform_message_id,
                        reference=reference,
                    )
                )
        if outbound.content_type in {"novel", "group_invite", "character"}:
            if outbound.destination_chatroom_id is not None:
                send_share = lambda: gateway.send_share_to(
                    outbound.destination_chatroom_id,
                    outbound.content_type,
                    text,
                    message_id=platform_message_id,
                    reference=reference,
                )
                if outbound.delivery_kind == "direct":
                    return self._send_direct_with_interval(send_share)
                return self._send_with_main_account_tokens(send_share)
            return self._send_with_main_account_tokens(
                lambda: gateway.send_share(
                    outbound.content_type,
                    text,
                    message_id=platform_message_id,
                    reference=reference,
                )
            )
        if outbound.content_type == "image":
            if outbound.image_url is None:
                raise RuntimeError("image outbound missing URL")
            if outbound.destination_chatroom_id is not None:
                send_image = lambda: gateway.send_image_to(
                    outbound.destination_chatroom_id,
                    outbound.image_url,
                    alt=outbound.image_alt or "image",
                    message_id=platform_message_id,
                    reference=reference,
                )
                if outbound.delivery_kind == "direct":
                    return self._send_direct_with_interval(send_image)
                return self._send_with_main_account_tokens(send_image)
            return self._send_with_main_account_tokens(
                lambda: gateway.send_image(
                    outbound.image_url,
                    alt=outbound.image_alt or "image",
                    message_id=platform_message_id,
                    reference=reference,
                )
            )
        if (
            self._bot_sender is not None
            and outbound.destination_chatroom_id is not None
            and outbound.delivery_kind == "group"
            and outbound.recall_after_seconds is None
        ):
            if self._bot_delivery_status[0] != "captcha_required":
                try:
                    message_id = self._bot_sender.send_to(
                        outbound.destination_chatroom_id, text
                    )
                    self._bot_delivery_status = ("ready", None)
                    return message_id
                except DzmmBotSendError as error:
                    if str(error).strip().lower() == "captcha_required":
                        self._bot_delivery_status = (
                            "captcha_required",
                            "captcha_required",
                        )
                    _LOGGER.warning(
                        "Bot API group send failed for %s (%s); falling back to browser sender",
                        outbound.destination_chatroom_id,
                        error,
                    )
            def send_browser_chunks() -> str:
                platform_message_id = ""
                for index, chunk in enumerate(group_message_chunks(text)):
                    platform_message_id = gateway.send_to(
                        outbound.destination_chatroom_id,
                        chunk,
                        message_id=str(uuid5(outbound.id, f"browser-fallback:{index}")),
                        reference=reference if index == 0 else None,
                    )
                return platform_message_id

            return self._send_with_main_account_tokens(send_browser_chunks)
        if (
            outbound.delivery_kind == "group"
            and outbound.group_chat_id is not None
            and outbound.destination_chatroom_id is None
        ):
            raise RuntimeError("group outbound missing destination chatroom")
        if outbound.destination_chatroom_id is not None:
            send_text = lambda: gateway.send_to(
                outbound.destination_chatroom_id,
                text,
                message_id=platform_message_id,
                reference=reference,
            )
            if outbound.delivery_kind == "direct":
                return self._send_direct_with_interval(send_text)
            return self._send_with_main_account_tokens(send_text)
        return self._send_with_main_account_tokens(
            lambda: gateway.send(
                text, message_id=platform_message_id, reference=reference
            )
        )

    def _send_direct_with_interval(self, send: Callable[[], str]) -> str:
        with self._browser_send_lock:
            delay = self._next_browser_send_at - self._monotonic()
            if delay > 0:
                self._sleep(delay)
            try:
                return send()
            finally:
                self._next_browser_send_at = (
                    self._monotonic() + _BROWSER_SEND_INTERVAL_SECONDS
                )

    def _send_with_main_account_tokens(self, send: Callable[[], str]) -> str:
        with self._main_account_send_lock:
            now = self._monotonic()
            if now < self._main_account_cooldown_until:
                raise MainAccountSendDeferred(
                    max(1, ceil(self._main_account_cooldown_until - now))
                )
            elapsed = max(0.0, now - self._main_account_tokens_updated_at)
            refill_rate = 1 / _MAIN_ACCOUNT_TOKEN_REFILL_SECONDS
            self._main_account_send_tokens = min(
                float(_MAIN_ACCOUNT_TOKEN_CAPACITY),
                self._main_account_send_tokens + elapsed * refill_rate,
            )
            self._main_account_tokens_updated_at = now
            if self._main_account_send_tokens < 1:
                delay = (1 - self._main_account_send_tokens) * _MAIN_ACCOUNT_TOKEN_REFILL_SECONDS
                raise MainAccountSendDeferred(max(1, ceil(delay)))
            self._main_account_send_tokens -= 1
            try:
                return send()
            except AikdaMessageRejectedError as error:
                if "请稍后再试" in str(error):
                    self._main_account_cooldown_until = max(
                        self._main_account_cooldown_until,
                        self._monotonic() + _RATE_LIMIT_RETRY_DELAY_SECONDS,
                    )
                raise

    @staticmethod
    def _outbound_reference(outbound) -> MessageReference | None:
        if (
            outbound.reference_message_id is None
            or outbound.reference_sender_platform_id is None
            or outbound.reference_content_type is None
        ):
            return None
        return MessageReference(
            message_id=outbound.reference_message_id,
            sender_platform_id=outbound.reference_sender_platform_id,
            content_type=outbound.reference_content_type,
            text=outbound.reference_text,
        )

    def _maintain_recovery(self, gateway: ChatGateway) -> None:
        try:
            gateway.maintain_recovery(
                self._core.direct_inbound_chatroom_ids()
            )
        except NotImplementedError:
            return
        except Exception:
            _LOGGER.exception("message recovery maintenance failed")

    def _reconnect_gateway_if_requested(self) -> None:
        if not self._gateway_reconnect_requested.is_set():
            return
        try:
            if self._gateway is not None:
                self._gateway.close()
        except Exception:
            _LOGGER.exception("socket reconnect teardown failed")
        finally:
            self._gateway_reconnect_requested.clear()

    def _ensure_gateway(self) -> ChatGateway:
        if self._gateway is None:
            self._gateway = self._configure_gateway(self._session.start_headless())
        return self._gateway

    def _configure_gateway(self, gateway: ChatGateway) -> ChatGateway:
        handler = getattr(gateway, "set_message_handler", None)
        if handler is not None:
            handler(self._queue_inbound)
        return gateway

    def _sync_listener_state(self) -> None:
        desired = self._core.heartbeat(
            self._worker_id,
            self._login_state,
            self._listening,
            self._clock(),
            account_display_name=(
                None
                if self._gateway is None
                else getattr(self._gateway, "account_display_name", None)
            ),
            bot_delivery_state=self._bot_delivery_status[0],
            bot_delivery_error=self._bot_delivery_status[1],
        )
        self._listening = desired and self._login_state is LoginState.READY

    def _transition_to_auth_required(self) -> None:
        self._login_state = LoginState.AUTH_REQUIRED
        self._access_token_expires_at = None
        self._reconnect_attempt = 0
        self._listening = False
        if not self._auth_loss_reported:
            self._core.record_audit(
                "authentication_lost", self._worker_id, self._clock()
            )
            self._auth_loss_reported = True

    def _recover_browser_session(self, reason: str, status_code: int | None = None) -> None:
        if self._auth_loss_reported:
            return
        if self._attempt_platform_renewal(reason):
            return
        _AUTH_LOGGER.warning(
            "event=authentication_lost worker=%s from_state=%s reason=%s status=%s",
            self._worker_id, self._login_state.value, self._platform_renewal_blocked or reason, status_code,
        )
        self._session.stop()
        self._gateway = None
        self._manual_auth_confirmed = False
        self._transition_to_auth_required()

    def _execute_command(self, command: WorkerCommand) -> None:
        status = "completed"
        auth_command_started = None
        if command.command in _MANUAL_AUTH_COMMANDS:
            auth_command_started = self._monotonic()
            _AUTH_LOGGER.info(
                "event=manual_auth_started worker=%s command=%s from_state=%s",
                self._worker_id, command.command, self._login_state.value,
            )
        try:
            if command.command == "pause_listening":
                self._listening = False
            elif command.command == "resume_listening":
                self._listening = True
            elif command.command == "restart_browser":
                self._session.stop()
                self._gateway = self._configure_gateway(self._session.start_headless())
            elif command.command == "start_auth":
                self._session.stop()
                self._gateway = None
                self._login_state = LoginState.AUTH_REQUIRED
                self._desktop.start()
                self._login_state = LoginState.AUTH_IN_PROGRESS
                self._listening = False
                self._manual_auth_confirmed = False
            elif command.command == "finish_auth":
                self._gateway = self._configure_gateway(self._session.attach_existing())
                self._login_state = LoginState.READY
                self._listening = True
                self._bot_delivery_status = (
                    ("unknown", None)
                    if self._bot_sender is not None
                    else ("unconfigured", None)
                )
                self._auth_loss_reported = False
                self._auth_backoff = 1
                self._manual_auth_confirmed = True
                self._next_platform_probe_at = 0.0
                self._next_platform_renewal_at = 0.0
                self._access_token_expires_at = None
                self._platform_renewal_blocked = None
                self._consecutive_platform_denials = 0
                self._manual_recovery_pending = True
            elif command.command == "cancel_auth":
                try:
                    self._session.stop()
                finally:
                    self._gateway = None
                    self._desktop.stop()
                    self._login_state = LoginState.AUTH_REQUIRED
                    self._listening = True
                    self._manual_auth_confirmed = False
            elif command.command == "retract_test":
                gateway = self._ensure_gateway()
                platform_message_id = gateway.send("【撤回验证】这条消息会立即撤回。")
                gateway.retract(platform_message_id)
                _LOGGER.info("worker retraction test succeeded: %s", platform_message_id)
            elif command.command.startswith("add_bot:"):
                if not self._long_message_bot_id:
                    raise ValueError("long message bot ID is not configured")
                chatroom_id = command.command.removeprefix("add_bot:")
                if not chatroom_id:
                    raise ValueError("target chatroom ID is missing")
                self._ensure_gateway().add_bot_to_chatroom(
                    chatroom_id, self._long_message_bot_id
                )
            elif command.command.startswith("ban:"):
                request_id = UUID(command.command.removeprefix("ban:"))
                execution = self._core.begin_group_ban_execution(request_id, self._clock())
                if execution is not None:
                    chatroom_id, member_id = execution
                    outcome, detail = "succeeded", None
                    try:
                        self._ensure_gateway().remove_member(chatroom_id, member_id)
                    except (AikdaMemberRemovalRejectedError, AikdaAuthenticationError, ValueError) as error:
                        outcome, detail = "failed", str(error)
                    except Exception as error:
                        _LOGGER.exception("group member removal result uncertain: %s", request_id)
                        outcome, detail = "uncertain", str(error)
                    self._core.complete_group_ban_execution(
                        request_id, outcome, detail, self._clock()
                    )
            else:
                raise ValueError(f"unsupported worker command: {command.command}")
        except Exception as error:
            if auth_command_started is None:
                _LOGGER.exception("worker command failed: %s", command.command)
            else:
                _AUTH_LOGGER.warning(
                    "event=manual_auth_failed worker=%s command=%s error=%s",
                    self._worker_id, command.command, type(error).__name__,
                )
            if command.command.startswith("ban:"):
                # Let the lease expire: Core will mark an already-started attempt
                # uncertain on reclaim, without sending the platform mutation again.
                return
            status = "failed"
        self._core.complete_command(
            command.id,
            self._worker_id,
            command.lease_token,
            status,
            self._clock(),
        )
        if auth_command_started is not None:
            _AUTH_LOGGER.info(
                "event=manual_auth_finished worker=%s command=%s result=%s state=%s elapsed_ms=%d",
                self._worker_id, command.command, status, self._login_state.value,
                (self._monotonic() - auth_command_started) * 1000,
            )
