"""QQ Open Platform transport. This worker owns only QQ credentials and sends."""

from base64 import b64decode
from datetime import datetime, timedelta, timezone
import json
import logging
import os
import re
from time import monotonic, sleep
from urllib.parse import quote, urlsplit

import httpx
from websocket import WebSocketException, WebSocketTimeoutException, create_connection


LOG = logging.getLogger(__name__)
QQ_API = "https://api.bot.qq.com"
QQ_GATEWAY_HOSTS = {"api.bot.qq.com", "api.sgroup.qq.com", "sandbox.api.sgroup.qq.com"}
MESSAGE_EVENTS = {"GROUP_MESSAGE_CREATE", "GROUP_AT_MESSAGE_CREATE", "C2C_MESSAGE_CREATE"}
QQ_FACE = re.compile(r"<faceType=[^>\n]*>|<emoji:\d+>")
QQ_BINDING_CODE = re.compile(r"[/／][绑綁]定\s*qq\s+[A-Z2-7]{10}\b", re.IGNORECASE)


def _display_name(profile: dict, *fields: str) -> str:
    for field in fields:
        value = profile.get(field)
        if isinstance(value, str) and value.strip():
            return " ".join(value.split())[:128]
    return ""


def _render_qq_text(text: str) -> str:
    def face_label(tag: re.Match) -> str:
        ext = re.search(r'\bext="([^"]*)"', tag[0])
        if ext and len(ext[1]) <= 2048:
            try:
                decoded = json.loads(b64decode(ext[1], validate=True).decode("utf-8"))
                label = decoded.get("text") if isinstance(decoded, dict) else None
                if isinstance(label, str) and label.strip(" []"):
                    return f"[{' '.join(label.strip(' []').split())[:48]}]"
            except ValueError:
                pass
        return "[表情]"

    text = re.sub(r"<qqbot-at-everyone\s*/>", "@全体成员", text)
    return QQ_FACE.sub(face_label, text)


def _quoted_preview(content: str) -> str:
    header = re.match(r"\s*===\s*消息\s*\d+\s*===", content)
    if header:
        direct_message = re.split(
            r"\[关联消息\]|===\s*消息\s*\d+\s*===", content[header.end():], maxsplit=1,
        )[0]
        content = direct_message.partition("[消息内容]")[2].partition("[消息类型]")[0]
    if QQ_BINDING_CODE.search(content):
        return ""
    return " ".join(_render_qq_text(content).split())[:4000]


def _image_labels(attachments: list) -> list[str]:
    return [
        "[图片]" for attachment in attachments
        if isinstance(attachment, dict) and str(attachment.get("content_type", "")).startswith("image/")
    ]


class QQApiError(Exception):
    def __init__(self, code: int | str):
        super().__init__(f"QQ API rejected the request ({code})")


class QQWorker:
    def __init__(self, app_id: str, secret: str, qq: httpx.Client, core: httpx.Client):
        self.app_id = app_id
        self.secret = secret
        self.qq = qq
        self.core = core
        self.token: str | None = None
        self.token_until = 0.0
        self.session_id: str | None = None
        self.sequence: int | None = None

    def authorization(self) -> str:
        if self.token is None or self.token_until <= monotonic():
            payload = self.qq.post("/app/getAppAccessToken", json={
                "appId": self.app_id, "clientSecret": self.secret,
            }).raise_for_status().json()
            if payload.get("code") or not payload.get("access_token"):
                raise QQApiError(payload.get("code", "missing-access-token"))
            self.token = payload["access_token"]
            self.token_until = monotonic() + max(1, int(payload["expires_in"]) - 60)
        return f"QQBot {self.token}"

    def send(self, path: str, text: str, message_id: str | None = None, *, reference: str = "") -> None:
        payload = {"msg_type": 0, "content": text}
        if message_id is not None:
            payload.update(msg_id=message_id, msg_seq=1)
        if reference:
            payload["message_reference"] = {"message_id": reference}
        response = self.qq.post(path, headers={"Authorization": self.authorization()}, json=payload)
        if response.status_code == 401:
            self.token = None
        body = response.json()
        error_code = body.get("err_code") or body.get("code")
        if message_id is not None and error_code == 40054005:
            return
        if error_code or not response.is_success or not body.get("id"):
            raise QQApiError(error_code or response.status_code)

    def handle_message(self, kind: str, data: dict) -> None:
        if kind not in MESSAGE_EVENTS or data.get("message_type", 0) not in (0, 103):
            return
        author = data.get("author")
        if not isinstance(author, dict) or author.get("bot"):
            return
        direct = kind == "C2C_MESSAGE_CREATE"
        room = None if direct else data.get("group_openid")
        openid = author.get("user_openid" if direct else "member_openid") or author.get("id")
        message_id = data.get("id")
        text = data.get("content", "")
        if not (isinstance(openid, str) and isinstance(message_id, str) and isinstance(text, str)):
            return
        if not direct and not room:
            return
        stamp = data.get("timestamp")
        if stamp:
            try:
                received = datetime.fromisoformat(stamp)
            except (TypeError, ValueError):
                return
            if received.tzinfo is None or received < datetime.now(timezone.utc) - timedelta(minutes=5):
                return
        scene_ext = (data.get("message_scene") or {}).get("ext") or []
        index = next((item[8:] for item in scene_ext if isinstance(item, str) and item.startswith("msg_idx=")), "")
        quoted_text = None
        mentions = {}
        if not direct:
            text = text.lstrip()
            for mention in data.get("mentions") or []:
                if not isinstance(mention, dict):
                    continue
                ids = [
                    value for key in ("member_openid", "user_openid", "id")
                    if isinstance(value := mention.get(key), str) and 0 < len(value) <= 128
                ]
                if not ids:
                    continue
                name = _display_name(mention, "nickname", "username")
                is_bot = mention.get("is_you")
                if is_bot and not name:
                    name = "QQ 机器人"
                for alias in ids:
                    mentions[alias] = {"openid": ids[0], "display_name": name}
                    if is_bot:
                        text = text.removeprefix(f"<@{alias}>").removeprefix(f"<@!{alias}>").lstrip()
            if not text.lstrip().startswith(("/", "／")):
                text = _render_qq_text(text)
                images = _image_labels(data.get("attachments") or [])
                text = " ".join([text.rstrip(), *images]).lstrip()
                if data.get("message_type") == 103 or any(
                    isinstance(item, str) and item.startswith("ref_msg_idx=") for item in scene_ext
                ):
                    quoted = next((item for item in data.get("msg_elements") or [] if isinstance(item, dict)), {})
                    original = quoted.get("content")
                    quoted_text = _quoted_preview(original) if isinstance(original, str) else ""
                    if not quoted_text and _image_labels(quoted.get("attachments") or []):
                        quoted_text = "[图片]"
        event_id = f"{message_id}:{index}"[:255]
        event = {
            "message_id": event_id, "openid": openid, "room": room,
            "display_name": _display_name(author, "member_nickname", "nickname", "username"),
            "text": text[:4000],
            "quoted_text": quoted_text,
            "mentions": mentions,
        }
        result = self.core.post("/internal/qq/events", json=event).raise_for_status().json()
        reply = result.get("reply")
        if reply:
            destination = quote(openid if direct else room, safe="")
            scope = "users" if direct else "groups"
            try:
                self.send(
                    f"/v2/{scope}/{destination}/messages", reply, message_id,
                    reference=index if not direct and result.get("code") else "",
                )
            except QQApiError as error:
                LOG.warning("QQ command reply rejected: %s", error)

    def deliver_batch(self) -> None:
        batch = self.core.post("/internal/qq/relay/claim").raise_for_status().json()
        if not batch:
            return
        path = f"/v2/groups/{quote(batch['room'], safe='')}/messages"
        status = "sent"
        try:
            self.send(path, batch["text"])
        except QQApiError as error:
            LOG.warning("QQ relay rejected: %s", error)
            status = "failed"
        except (httpx.HTTPError, ValueError):
            # A transport failure can occur after QQ accepted the send.
            status = "unknown"
        self.core.post(
            f"/internal/qq/relay/{batch['id']}/finish", json={"status": status}
        ).raise_for_status()

    def gateway_connection(self) -> None:
        auth = self.authorization()
        url = self.qq.get("/gateway", headers={"Authorization": auth}).raise_for_status().json()["url"]
        gateway = urlsplit(url)
        if gateway.scheme != "wss" or gateway.hostname not in QQ_GATEWAY_HOSTS:
            raise ValueError("QQ gateway returned an unexpected address")
        socket = create_connection(url, timeout=8)
        try:
            hello = json.loads(socket.recv())
            if hello["op"] != 10:
                raise ValueError("QQ gateway did not send Hello")
            interval = hello["d"]["heartbeat_interval"] / 1000
            if self.session_id is None:
                socket.send(json.dumps({
                    "op": 2, "d": {"token": auth, "intents": 1 << 25, "shard": [0, 1], "properties": {}},
                }))
            else:
                socket.send(json.dumps({
                    "op": 6, "d": {"token": auth, "session_id": self.session_id, "seq": self.sequence},
                }))
            next_heartbeat = monotonic() + interval
            next_send = monotonic()
            waiting_ack = False
            ready = False
            socket.settimeout(0.5)
            while True:
                now = monotonic()
                if now >= next_heartbeat:
                    if waiting_ack:
                        raise TimeoutError("QQ heartbeat was not acknowledged")
                    socket.send(json.dumps({"op": 1, "d": self.sequence}))
                    waiting_ack = True
                    next_heartbeat = now + interval
                if ready and now >= next_send:
                    try:
                        self.deliver_batch()
                        next_send = monotonic() + 1
                    except httpx.HTTPError:
                        LOG.warning("QQ relay could not reach Core")
                        next_send = monotonic() + 5
                try:
                    raw = socket.recv()
                except WebSocketTimeoutException:
                    continue
                if not raw:
                    self.session_id = None
                    self.sequence = None
                    return
                packet = json.loads(raw)
                op = packet["op"]
                if op == 11:
                    waiting_ack = False
                elif op == 1:
                    socket.send(json.dumps({"op": 1, "d": self.sequence}))
                elif op == 7:
                    return
                elif op == 9:
                    if not packet.get("d"):
                        self.session_id = None
                        self.sequence = None
                    return
                elif op == 0:
                    kind, data = packet["t"], packet["d"]
                    if kind == "READY":
                        self.session_id = data["session_id"]
                        ready = True
                        LOG.info("QQ gateway connected")
                    elif kind == "RESUMED":
                        ready = True
                    else:
                        self.handle_message(kind, data)
                    self.sequence = packet.get("s", self.sequence)
        finally:
            socket.close()

    def run(self) -> None:
        delay = 2
        while True:
            started = monotonic()
            try:
                self.gateway_connection()
            except (httpx.HTTPError, WebSocketException, TimeoutError, ValueError, KeyError, QQApiError) as error:
                LOG.warning("QQ worker reconnecting after %s", type(error).__name__)
            if monotonic() - started > 30:
                delay = 2
            sleep(delay)
            delay = min(delay * 2, 30)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    app_id = os.environ["DZMM_QQ_APP_ID"]
    secret = os.environ["DZMM_QQ_APP_SECRET"]
    core_port = int(os.environ.get("DZMM_CORE_API_PORT", "18120"))
    if not app_id or not secret:
        raise ValueError("DZMM_QQ_APP_ID and DZMM_QQ_APP_SECRET are required")
    with (
        httpx.Client(base_url=QQ_API, timeout=5, trust_env=False) as qq,
        httpx.Client(
            base_url=f"http://127.0.0.1:{core_port}", timeout=5, trust_env=False,
            headers={"X-Core-Token": os.environ["DZMM_CORE_TOKEN"]},
        ) as core,
    ):
        QQWorker(app_id, secret, qq, core).run()


if __name__ == "__main__":
    main()
