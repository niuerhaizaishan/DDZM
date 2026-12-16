import base64
import logging
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import re
from threading import get_ident
from time import time
from typing import Callable, Protocol
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from dzmm_bot.runtime.contracts import (
    GroupChatTarget,
    InboundMessage,
    LoginState,
    MessageReference,
)
from dzmm_bot.dzmm_source import DzmmMessageSource

from .aikda_socket import (
    AikdaAuthenticationError,
    AikdaSocketGateway,
    AikdaTransportError,
)


_TRPC_REQUEST_TIMEOUT_MS = 5_000
_PLATFORM_METADATA_PROCEDURES = {"user.getChatroomUser", "chatroom.getMembers", "chat.listAll"}
_NEW_LOGIN_REASONS = {
    "session_expired": "session_expired",
    "session_not_found": "session_no_longer_exists",
    "refresh_token_not_found": "refresh_token_unavailable",
    "refresh_token_already_used": "refresh_token_already_used",
    "user_banned": "platform_account_blocked",
}


@dataclass(frozen=True)
class PlatformSessionObservation:
    outcome: str
    status: int | None = None
    access_seconds_left: int | None = None
    platform_code: str | None = None

    @property
    def new_login_reason(self) -> str | None:
        return _NEW_LOGIN_REASONS.get(self.platform_code or "")

    @property
    def usable(self) -> bool:
        return self.outcome == "valid" and (
            self.access_seconds_left is None or self.access_seconds_left > 0
        )


class ImageUploadRejectedError(RuntimeError):
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"Aikda image upload failed (HTTP {status_code})")


class ChatGateway(Protocol):
    def configure_group_rooms(
        self, targets: tuple[GroupChatTarget, ...]
    ) -> None: ...

    def group_room_states(self) -> dict[str, tuple[str, str | None]]: ...

    def read_new(
        self, direct_chatroom_ids: tuple[str, ...] = ()
    ) -> list[InboundMessage]: ...

    def maintain_recovery(
        self, direct_chatroom_ids: tuple[str, ...] = ()
    ) -> None: ...

    def send(
        self, text: str, *, message_id: str | None = None,
        reference: MessageReference | None = None,
    ) -> str: ...

    def send_to(
        self, chatroom_id: str, text: str, *, message_id: str | None = None,
        reference: MessageReference | None = None,
    ) -> str: ...

    def send_share(
        self, share_type: str, resource_id: str, *, message_id: str | None = None,
        reference: MessageReference | None = None,
    ) -> str: ...

    def send_share_to(
        self, chatroom_id: str, share_type: str, resource_id: str,
        *, message_id: str | None = None, reference: MessageReference | None = None,
    ) -> str: ...

    def send_image(
        self, image_url: str, *, alt: str = "image", message_id: str | None = None,
        reference: MessageReference | None = None,
    ) -> str: ...

    def send_image_to(
        self, chatroom_id: str, image_url: str, *, alt: str = "image",
        message_id: str | None = None, reference: MessageReference | None = None,
    ) -> str: ...

    def upload_image(self, path: Path, mime_type: str) -> dict: ...

    def add_bot_to_chatroom(self, chatroom_id: str, bot_id: str) -> None: ...

    def remove_member(self, chatroom_id: str, member_id: str) -> None: ...

    def lookup_platform_nickname(
        self, chatroom_id: str, platform_user_id: str
    ) -> str | None: ...

    def retract(self, message_id: str, *, chatroom_id: str | None = None) -> None: ...

    def is_authenticated(self) -> bool: ...

    def close(self) -> None: ...


class BrowserSession:
    def __init__(
        self,
        profile_path: Path,
        login_url: str | None,
        *,
        chat_url: str | None = None,
        cdp_port: int = 19222,
        playwright_factory: Callable | None = None,
        socket_factory: Callable | None = None,
        ignored_sender_ids: tuple[str, ...] = (),
        full_chromium: bool = False,
    ) -> None:
        if cdp_port != 19222:
            raise ValueError("browser CDP port must be the isolated port 19222")
        self.profile_path = profile_path
        self.login_url = login_url
        self.chat_url = chat_url
        self.cdp_port = cdp_port
        self._playwright_factory = playwright_factory or _start_playwright
        self._socket_factory = socket_factory
        self._ignored_sender_ids = ignored_sender_ids
        self._full_chromium = full_chromium
        self._playwright = None
        self._context = None
        self._gateway = None
        self._attached = False
        self._context_thread_id: int | None = None
        self._upload_cookie_header = ""
        self._group_targets: tuple[GroupChatTarget, ...] = ()
        self._group_targets_configured = False

    def configure_group_chats(
        self, targets: tuple[GroupChatTarget, ...]
    ) -> None:
        self._group_targets = targets
        self._group_targets_configured = True
        if targets and self.chat_url is None:
            self.chat_url = targets[0].chat_url
        if self._gateway is not None:
            self._gateway.configure_group_rooms(targets)

    def attach_existing(self) -> ChatGateway:
        if self._gateway is not None:
            return self._gateway
        self._playwright = self._playwright_factory()
        browser = self._playwright.chromium.connect_over_cdp(
            f"http://127.0.0.1:{self.cdp_port}"
        )
        self._context = browser.contexts[0]
        self._attached = True
        self._gateway = self._new_gateway()
        if self._group_targets_configured:
            self._gateway.configure_group_rooms(self._group_targets)
        self._open_group_chat()
        return self._gateway

    def start_headless(self) -> ChatGateway:
        if self._gateway is not None:
            return self._gateway
        self.profile_path.mkdir(parents=True, exist_ok=True)
        self._playwright = self._playwright_factory()
        try:
            self._context = self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_path),
                headless=True,
                args=[
                    "--remote-debugging-address=127.0.0.1",
                    f"--remote-debugging-port={self.cdp_port}",
                    "--restore-last-session",
                ],
                **({"channel": "chromium"} if self._full_chromium else {}),
            )
            page = next(
                (
                    restored
                    for restored in self._context.pages
                    if restored.url != "about:blank"
                ),
                self._context.pages[0],
            )
            if self.login_url and (
                page.url == "about:blank" or _location(page.url) == _location(self.login_url)
            ):
                landing_url = self.chat_url or f"{_origin(self.login_url)}/chat"
                origin = _origin(self.login_url)
                if _origin(landing_url) == origin and self._stored_auth_session(origin) is not None:
                    page.goto(landing_url)
                elif page.url == "about:blank":
                    page.goto(self.login_url)
            self._gateway = self._new_gateway()
            if self._group_targets_configured:
                self._gateway.configure_group_rooms(self._group_targets)
            self._open_group_chat()
            return self._gateway
        except Exception:
            # A failed navigation (for example a transient TLS outage) can
            # leave Playwright's dispatcher loop alive.  Clean up the
            # partially-created session so the next retry can start a fresh
            # sync Playwright instance instead of reporting that it is being
            # used inside an asyncio loop.
            try:
                if self._context is not None:
                    self._context.close()
            finally:
                if self._playwright is not None:
                    self._playwright.stop()
                self._gateway = None
                self._context = None
                self._playwright = None
                self._attached = False
            raise

    def _open_group_chat(self) -> None:
        if self.chat_url is None or self._gateway is None:
            return
        if not self._page_is_authenticated():
            return
        page = self._active_page()
        if page.url != self.chat_url:
            page.goto(self.chat_url)

    def platform_cookie_seconds_left(self) -> int | None:
        """Inspect the browser cookie without issuing a platform request."""
        url = self.chat_url or self.login_url
        if not url:
            return None
        saved = self._stored_auth_session(_origin(url))
        expiry = _access_token_expiry(saved) if saved else None
        return expiry - int(time()) if expiry is not None else None

    def probe_platform_identity(self) -> PlatformSessionObservation:
        return self._sample_platform_session(token_endpoint=False)

    def open_login_page(self, *, clear_session: bool = False):
        if self.login_url is None:
            raise ValueError("Missing platform login URL")
        if self._context is None:
            self.start_headless()
        page = self._active_page()
        if clear_session:
            self._context.clear_cookies(
                name=re.compile(r"^sb-[a-zA-Z0-9-]+-auth-token(?:\.\d+)?$"),
                domain=re.compile(r"^\.?(?:www\.)?aikda\.com$"),
            )
            self._upload_cookie_header = ""
        if clear_session or page.url != self.login_url:
            page.goto(self.login_url, wait_until="domcontentloaded", timeout=8000)
        return page

    def renew_platform_session(self) -> PlatformSessionObservation:
        # Use the site's normal browser flow, leaving refresh-token ownership in the page.
        token = self._sample_platform_session(token_endpoint=True)
        logging.getLogger("dzmm_bot.browser.auth_diagnostics").info(
            "event=platform_token_response outcome=%s status=%s access_seconds_left=%s platform_code=%s",
            token.outcome, token.status, token.access_seconds_left, token.platform_code,
        )
        if token.new_login_reason is not None:
            return token
        identity = self.probe_platform_identity()
        if identity.usable or identity.new_login_reason is not None:
            return identity
        if identity.outcome == "auth_rejected" and identity.access_seconds_left is not None:
            platform_url = self.chat_url or self.login_url
            if platform_url is not None:
                page = self._active_page()
                origin = _origin(platform_url)
                if _origin(page.url) == origin:
                    landing_url = self.chat_url or f"{origin}/chat"
                    page.goto(landing_url, wait_until="domcontentloaded", timeout=8000)
                    return self.probe_platform_identity()
        return identity

    def _sample_platform_session(self, *, token_endpoint: bool) -> PlatformSessionObservation:
        platform_url = self.chat_url or self.login_url
        if platform_url is None or self._context is None or not self._context.pages:
            return PlatformSessionObservation("browser_unavailable")
        page = self._active_page()
        expected_origin = _origin(platform_url)
        if _origin(page.url) != expected_origin:
            return PlatformSessionObservation("unexpected_origin")
        result = page.evaluate(
            _IDENTITY_PROBE_SCRIPT, {"expectedOrigin": expected_origin, "tokenEndpoint": token_endpoint}
        )
        saved = self._stored_auth_session(expected_origin)
        expires_at = _access_token_expiry(saved) if saved else None
        seconds_left = expires_at - int(time()) if expires_at is not None else None
        outcome = result["outcome"]
        if (
            not token_endpoint
            and self.login_url is not None
            and _location(page.url) == _location(self.login_url)
            and outcome in {"auth_rejected", "identity_missing"}
            and not result.get("code")
        ):
            outcome = "sign_in_required"
        observation = PlatformSessionObservation(outcome, result["status"], seconds_left, result.get("code"))
        if observation.usable and self.chat_url is not None:
            self._cookies()
        return observation

    def _new_gateway(self) -> ChatGateway:
        if self.chat_url is None:
            return _PlaywrightGateway(self._context, self.login_url)
        self._context_thread_id = get_ident()
        self._upload_cookie_header = self._cookies()
        return AikdaSocketGateway(
            self.chat_url,
            token_provider=self._token,
            request=self._request,
            upload=self._upload_image,
            cookie_provider=self._cookies,
            socket_factory=self._socket_factory,
            ignored_sender_ids=self._ignored_sender_ids,
        )

    def _token(self) -> str:
        try:
            return self._active_page().evaluate(_TOKEN_SCRIPT)
        except Exception as error:
            classified = _platform_request_error(error)
            cached = self._stored_auth_session()
            if isinstance(classified, AikdaTransportError) and cached is not None:
                token = cached.get("access_token")
                if isinstance(token, str) and token:
                    return token
            raise classified from error

    def _request(self, procedure: str, payload: dict | None = None) -> dict:
        if procedure in _PLATFORM_METADATA_PROCEDURES:
            return self._request_platform_metadata(procedure, payload)
        try:
            return self._active_page().evaluate(
                _TRPC_SCRIPT,
                {
                    "procedure": procedure,
                    "payload": payload,
                    "method": "POST" if procedure in {"chatroom.addBot", "groupChat.removeMember"} else "GET",
                    "timeoutMs": _TRPC_REQUEST_TIMEOUT_MS,
                },
            )
        except Exception as error:
            classified = _platform_request_error(error)
            cached = self._stored_auth_session()
            if (
                procedure == "user.getMe"
                and isinstance(classified, AikdaTransportError)
                and cached is not None
            ):
                user = cached.get("user")
                if isinstance(user, dict) and isinstance(user.get("id"), str):
                    return user
            raise classified from error

    def _request_platform_metadata(
        self, procedure: str, payload: dict | None
    ) -> dict:
        origin = _origin(self.chat_url)
        try:
            response = httpx.get(
                f"{origin}/api/trpc/{procedure}",
                params={"input": json.dumps({"json": payload})},
                headers={
                    "Cookie": self._upload_cookie_header,
                    "Origin": origin,
                    "Referer": self.chat_url,
                },
                timeout=_TRPC_REQUEST_TIMEOUT_MS / 1000,
            )
            if not response.is_success:
                raise RuntimeError(f"Aikda {procedure} request failed status={response.status_code}")
            body = response.json()
        except (httpx.HTTPError, RuntimeError, ValueError) as error:
            raise _platform_request_error(error) from error
        return body.get("result", {}).get("data", {}).get("json", body)

    def _stored_auth_session(self, origin: str | None = None) -> dict | None:
        if self._context is None:
            return None
        cookies = self._context.cookies([origin]) if origin else self._context.cookies()
        for cookie in cookies:
            name = cookie.get("name", "")
            value = cookie.get("value", "")
            if not (
                name.startswith("sb-")
                and name.endswith("-auth-token")
                and value.startswith("base64-")
            ):
                continue
            try:
                encoded = value.removeprefix("base64-")
                decoded = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
                session = json.loads(decoded)
            except (ValueError, TypeError, json.JSONDecodeError):
                continue
            if isinstance(session, dict):
                return session
        return None

    def _upload_image(
        self, path: Path, mime_type: str, chatroom_id: str
    ) -> dict:
        if get_ident() != self._context_thread_id:
            return self._upload_image_http(path, mime_type, chatroom_id)
        response = self._context.request.post(
            f"{_origin(self.chat_url)}/api/trpc/chatroom.uploadImage",
            multipart={
                "file": {
                    "name": path.name,
                    "mimeType": mime_type,
                    "buffer": path.read_bytes(),
                },
                "chatroomId": chatroom_id,
            },
        )
        if not response.ok:
            raise ImageUploadRejectedError(response.status)
        body = response.json()
        return body.get("result", {}).get("data", {}).get("json", body)

    def _upload_image_http(
        self, path: Path, mime_type: str, chatroom_id: str
    ) -> dict:
        origin = _origin(self.chat_url)
        response = httpx.post(
            f"{origin}/api/trpc/chatroom.uploadImage",
            headers={
                "Cookie": self._upload_cookie_header,
                "Origin": origin,
                "Referer": self.chat_url,
            },
            files={"file": (path.name, path.read_bytes(), mime_type)},
            data={"chatroomId": chatroom_id},
            timeout=90.0,
        )
        if not response.is_success:
            raise ImageUploadRejectedError(response.status_code)
        body = response.json()
        return body.get("result", {}).get("data", {}).get("json", body)

    def _cookies(self) -> str:
        origin = _origin(self.chat_url)
        cookies = self._context.cookies([origin])
        cookie_header = "; ".join(
            f"{cookie['name']}={cookie['value']}"
            for cookie in cookies
            if cookie.get("name") and cookie.get("value")
        )
        self._upload_cookie_header = cookie_header
        return cookie_header

    def _active_page(self):
        return next(
            (page for page in self._context.pages if "/chat" in page.url),
            self._context.pages[0],
        )

    def _page_is_authenticated(self) -> bool:
        if not self._context.pages or self.login_url is None:
            return False
        return _location(self._active_page().url) != _location(self.login_url)

    def stop(self) -> None:
        try:
            if self._gateway is not None and self.chat_url is not None:
                self._gateway.close()
        finally:
            try:
                if self._context is not None and not self._attached:
                    self._context.close()
            finally:
                try:
                    if self._playwright is not None:
                        self._playwright.stop()
                finally:
                    self._gateway = None
                    self._context = None
                    self._attached = False
                    self._playwright = None

    def login_state(self) -> LoginState:
        if self._gateway is None:
            return LoginState.AUTH_REQUIRED
        return (
            LoginState.READY
            if self._gateway.is_authenticated()
            else LoginState.AUTH_REQUIRED
        )


class _PlaywrightGateway:
    def __init__(self, context, login_url: str | None) -> None:
        self._context = context
        self._login_url = login_url

    def configure_group_rooms(
        self, targets: tuple[GroupChatTarget, ...]
    ) -> None:
        if len(targets) > 1:
            raise NotImplementedError("multiple groups require the Aikda socket gateway")

    def group_room_states(self) -> dict[str, tuple[str, str | None]]:
        return {}

    def read_new(
        self, direct_chatroom_ids: tuple[str, ...] = ()
    ) -> list[InboundMessage]:
        page = self._active_page()
        return [
            InboundMessage(
                message.message_id,
                message.sender,
                message.text,
                datetime.now(ZoneInfo("Asia/Shanghai")),
            )
            for message in DzmmMessageSource(page).read_new()
        ]

    def maintain_recovery(
        self, direct_chatroom_ids: tuple[str, ...] = ()
    ) -> None:
        raise NotImplementedError("direct messages require the Aikda socket gateway")

    def send(
        self, text: str, *, message_id: str | None = None,
        reference: MessageReference | None = None,
    ) -> str:
        page = self._active_page()
        editor = page.locator("textarea, [contenteditable='true']").last
        editor.fill(text)
        editor.press("Enter")
        return f"dzmm:{int(time() * 1000)}"

    def send_to(
        self, chatroom_id: str, text: str, *, message_id: str | None = None,
        reference: MessageReference | None = None,
    ) -> str:
        raise NotImplementedError("direct messages require the Aikda socket gateway")

    def send_image(
        self, image_url: str, *, alt: str = "image", message_id: str | None = None,
        reference: MessageReference | None = None,
    ) -> str:
        raise NotImplementedError("images require the Aikda socket gateway")

    def send_image_to(
        self, chatroom_id: str, image_url: str, *, alt: str = "image",
        message_id: str | None = None, reference: MessageReference | None = None,
    ) -> str:
        raise NotImplementedError("images require the Aikda socket gateway")

    def upload_image(self, path: Path, mime_type: str) -> dict:
        raise NotImplementedError("image upload requires the Aikda socket gateway")

    def retract(self, message_id: str, *, chatroom_id: str | None = None) -> None:
        raise NotImplementedError("message retraction requires the Aikda socket gateway")

    def _active_page(self):
        return next((page for page in self._context.pages if "/chat" in page.url), self._context.pages[0])

    def is_authenticated(self) -> bool:
        if not self._context.pages:
            return False
        if self._login_url is None:
            return False
        return _location(self._context.pages[0].url) != _location(self._login_url)

    def close(self) -> None:
        self._context.close()


def _location(url: str) -> tuple[str, str]:
    parsed = urlsplit(url)
    return parsed.netloc, parsed.path.rstrip("/")


def _origin(url: str | None) -> str:
    if url is None:
        raise ValueError("chat URL is required for socket authentication")
    parsed = urlsplit(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _platform_request_error(error: Exception) -> RuntimeError:
    detail = str(error)
    for status in (401, 403):
        if f"status={status}" in detail:
            return AikdaAuthenticationError(detail, status_code=status)
    return AikdaTransportError(detail or type(error).__name__)


def _access_token_expiry(session: dict) -> int | None:
    expiry = session.get("expires_at")
    if type(expiry) is int:
        return expiry
    token = session.get("access_token")
    if not isinstance(token, str) or token.count(".") != 2:
        return None
    try:
        claims = token.split(".")[1]
        decoded = base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4))
        payload = json.loads(decoded)
    except (ValueError, TypeError):
        return None
    # This timestamp is a scheduling hint. Only the platform can validate the session.
    expiry = payload.get("exp") if isinstance(payload, dict) else None
    return expiry if type(expiry) is int else None


def _start_playwright():
    from playwright.sync_api import sync_playwright

    return sync_playwright().start()


_IDENTITY_PROBE_SCRIPT = """async ({expectedOrigin, tokenEndpoint}) => {
  if (location.origin !== expectedOrigin) {
    return {outcome: 'unexpected_origin', status: null};
  }
  let response;
  try {
    const path = tokenEndpoint ? '/api/auth/token' : '/api/trpc/user.getMe?input=%7B%22json%22%3Anull%7D';
    response = await fetch(path, {
      cache: 'no-store', redirect: 'manual', signal: AbortSignal.timeout(2500),
    });
    const status = response.status;
    if (response.type === 'opaqueredirect') return {outcome: 'redirected', status: null};
    const body = await response.json().catch(() => null);
    const envelope = Array.isArray(body) ? body[0] : body;
    const code = envelope?.error_code ?? envelope?.code ?? envelope?.error?.json?.data?.code ?? envelope?.error?.data?.code;
    const sessionCodes = ['session_expired', 'session_not_found', 'refresh_token_not_found',
                          'refresh_token_already_used', 'user_banned'];
    if (sessionCodes.includes(code)) return {outcome: 'auth_rejected', status, code};
    if (status === 401 || status === 403) return {outcome: 'auth_rejected', status};
    if (!response.ok) return {outcome: 'upstream_http_error', status};
    if (code === 'UNAUTHORIZED' || code === 'FORBIDDEN') {
      return {outcome: 'auth_rejected', status};
    }
    if (!envelope) return {outcome: 'invalid_response', status};
    const observed = tokenEndpoint ? envelope.access_token : (envelope?.result?.data?.json ?? envelope?.json)?.id;
    const valid = typeof observed === 'string' && observed.trim().length > 0;
    return {outcome: valid ? 'valid' : tokenEndpoint ? 'token_missing' : 'identity_missing', status};
  } catch (error) {
    const outcome = error.name === 'TimeoutError' || error.name === 'AbortError'
      ? 'timeout' : error.name === 'SyntaxError' ? 'invalid_response' : 'transport_error';
    return {outcome, status: response?.status ?? null};
  }
}"""


_TOKEN_SCRIPT = """async () => {
  const response = await fetch('/api/auth/token');
  if (response.status === 401 || response.status === 403) {
    throw new Error(`Aikda access token unavailable status=${response.status}`);
  }
  const body = await response.json();
  if (!response.ok || !body.access_token) {
    throw new Error('Aikda access token unavailable');
  }
  return body.access_token;
}"""


_TRPC_SCRIPT = """async ({ procedure, payload, method, timeoutMs }) => {
  const input = { json: payload ?? null };
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const url = method === 'POST'
      ? `/api/trpc/${procedure}`
      : `/api/trpc/${procedure}?input=${encodeURIComponent(JSON.stringify(input))}`;
    const response = await fetch(url, {
      method,
      headers: method === 'POST' ? { 'content-type': 'application/json' } : undefined,
      body: method === 'POST' ? JSON.stringify(input) : undefined,
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(`Aikda ${procedure} request failed status=${response.status}`);
    }
    const body = await response.json();
    return body?.result?.data?.json ?? body?.json ?? body?.[0]?.result?.data?.json;
  } finally {
    clearTimeout(timeout);
  }
}"""
