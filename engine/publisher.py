from __future__ import annotations
import json
import requests
from engine.config import env

API = "https://api.telegram.org/bot{token}/{method}"


def _call(method: str, data: dict, files: dict | None = None) -> dict:
    token = env("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set")
    r = requests.post(API.format(token=token, method=method), data=data, files=files, timeout=60)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {j.get('description')}")
    return j["result"]


def send(post, image: str | None, chat_id: str, buttons: list | None = None) -> int:
    body = post.to_html()
    base = {"chat_id": chat_id, "parse_mode": "HTML"}
    if buttons:
        base["reply_markup"] = json.dumps({"inline_keyboard": buttons})
    if image:
        with open(image, "rb") as f:
            if len(body) <= 1000:                       # photo captions are limited to 1024 chars
                res = _call("sendPhoto", {**base, "caption": body}, {"photo": f})
                return res["message_id"]
            _call("sendPhoto", {"chat_id": chat_id}, {"photo": f})
    res = _call("sendMessage", {**base, "text": body, "disable_web_page_preview": "true"})
    return res["message_id"]


def alert_admin(text: str) -> None:
    chat = env("TELEGRAM_ADMIN_CHAT_ID")
    if chat and env("TELEGRAM_BOT_TOKEN"):
        try:
            _call("sendMessage", {"chat_id": chat, "text": text})
        except Exception as e:  # noqa: BLE001
            print(f"[publisher] admin alert failed: {e}")


def send_plain(chat_id: str, text: str) -> int:
    return _call("sendMessage", {"chat_id": chat_id, "text": text, "disable_web_page_preview": "true"})["message_id"]


def edit(chat_id: str, message_id: int, post) -> None:
    try:
        _call("editMessageText", {"chat_id": chat_id, "message_id": message_id, "parse_mode": "HTML",
                                  "text": post.to_html(), "disable_web_page_preview": "true"})
    except RuntimeError as e:
        if "not modified" not in str(e):
            raise


def reply(chat_id: str, message_id: int, post) -> int:
    return _call("sendMessage", {"chat_id": chat_id, "parse_mode": "HTML", "text": post.to_html(),
                                 "disable_web_page_preview": "true",
                                 "reply_parameters": json.dumps({"message_id": message_id, "allow_sending_without_reply": True})})["message_id"]


def member_count(chat_id: str) -> int:
    return _call("getChatMemberCount", {"chat_id": chat_id})


def edit_photo(chat_id: str, message_id: int, caption_post, image_path: str) -> None:
    """Replace the picture AND caption of an existing photo message (used for live signal status updates)."""
    media = {"type": "photo", "media": "attach://photo", "caption": caption_post.to_html(), "parse_mode": "HTML"}
    try:
        with open(image_path, "rb") as f:
            _call("editMessageMedia", {"chat_id": chat_id, "message_id": message_id, "media": json.dumps(media)}, {"photo": f})
    except RuntimeError as e:
        if "not modified" not in str(e):
            raise


def edit_caption(chat_id: str, message_id: int, caption_post) -> None:
    try:
        _call("editMessageCaption", {"chat_id": chat_id, "message_id": message_id, "parse_mode": "HTML",
                                     "caption": caption_post.to_html()})
    except RuntimeError as e:
        if "not modified" not in str(e):
            raise
