import base64
from datetime import datetime
import json
from pathlib import Path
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
            )
            page = next(
                (
                    restored
                    for restored in self._context.pages
                    if restored.url != "about:blank"
                ),
                self._context.pages[0],
            )
            if self.login_url and page.url == "about:blank":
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

    def _stored_auth_session(self) -> dict | None:
        if self._context is None:
            return None
        for cookie in self._context.cookies():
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
                decoded = base64.b64decode(encoded + "=" * (-len(encoded) % 4))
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
    if "status=401" in detail or "status=403" in detail:
        return AikdaAuthenticationError(detail)
    return AikdaTransportError(detail or type(error).__name__)


def _start_playwright():
    from playwright.sync_api import sync_playwright

    return sync_playwright().start()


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
