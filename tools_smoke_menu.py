import asyncio
import sys
from unittest.mock import AsyncMock, MagicMock

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMessage

from app.keyboards import (
    main_kb, remove_kb, privacy_kb, payment_kb, back_to_menu_kb, admin_kb,
)
from app.ui import send_main_menu, WELCOME_TEXT


def check_request_serialization():
    """Убедимся, что icon_custom_emoji_id реально уходит в запрос Telegram."""
    import json
    import pydantic

    req = SendMessage(chat_id=1, text="hi", reply_markup=main_kb())
    dumped = req.model_dump(warnings=False)
    payload = json.loads(json.dumps(dumped, default=str))
    print("reply_markup:", payload["reply_markup"])
    icons = [
        b.get("icon_custom_emoji_id")
        for row in payload["reply_markup"]["inline_keyboard"]
        for b in row
    ]
    print("icons:", icons)
    assert any(icons), "icon_custom_emoji_id не попал в запрос!"


async def check_send_main_menu_removes_reply_kb():
    sent = MagicMock()
    sent.edit_reply_markup = AsyncMock()
    message = MagicMock()
    message.answer = AsyncMock(return_value=sent)

    await send_main_menu(message)

    kwargs = message.answer.await_args.kwargs
    text = message.answer.await_args.args[0]
    print("answer kwargs:", {k: type(v).__name__ for k, v in kwargs.items()})
    print("parse_mode:", kwargs.get("parse_mode"))
    assert isinstance(kwargs["reply_markup"], type(remove_kb())), "должна убираться reply-клавиатура"
    assert kwargs["parse_mode"] == "HTML"
    assert "<tg-emoji" in text
    sent.edit_reply_markup.assert_awaited_once()


async def check_send_main_menu_fallback():
    """Если edit_reply_markup упал — меню всё равно должно появиться."""
    sent = MagicMock()
    sent.edit_reply_markup = AsyncMock(
        side_effect=TelegramBadRequest(method=MagicMock(), message="boom")
    )
    message = MagicMock()
    message.answer = AsyncMock(return_value=sent)

    await send_main_menu(message)
    assert message.answer.await_count == 2
    assert isinstance(message.answer.await_args.kwargs["reply_markup"], type(main_kb()))
    print("fallback ok")


def check_back_to_menu_kb():
    """Экран раздела: ровно одна кнопка «Вернуться в меню» с icon_custom_emoji_id."""
    payload = back_to_menu_kb().model_dump(exclude_none=True)
    rows = payload["inline_keyboard"]
    print("back_to_menu_kb:", rows)
    assert len(rows) == 1 and len(rows[0]) == 1, "должна быть ровно одна кнопка"
    button = rows[0][0]
    assert button["callback_data"] == "menu_back"
    assert button["text"] == "Вернуться в меню"
    assert button.get("icon_custom_emoji_id")
    assert "<tg-emoji" not in button["text"], "в тексте кнопки не должно быть HTML"


def check_admin_kb_is_plain_text():
    """Reply-клавиатура не разбирает HTML — в подписях не должно быть tg-emoji."""
    payload = admin_kb().model_dump(exclude_none=True)
    labels = [b["text"] for row in payload["keyboard"] for b in row]
    print("admin_kb labels:", labels)
    for label in labels:
        assert "<tg-emoji" not in label, f"HTML в reply-кнопке: {label}"


def check_welcome_text_has_no_menu_word():
    print("WELCOME_TEXT:", WELCOME_TEXT)
    assert "Меню:" not in WELCOME_TEXT
    assert "<tg-emoji" in WELCOME_TEXT


async def main():
    check_request_serialization()
    await check_send_main_menu_removes_reply_kb()
    await check_send_main_menu_fallback()
    check_back_to_menu_kb()
    check_admin_kb_is_plain_text()
    check_welcome_text_has_no_menu_word()
    print("\nprivacy_kb:", privacy_kb().model_dump(exclude_none=True))
    print("payment_kb:", payment_kb(42).model_dump(exclude_none=True))


asyncio.run(main())
