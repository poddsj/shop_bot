import asyncio
import sys
from unittest.mock import AsyncMock, MagicMock

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMessage

from app.keyboards import main_kb, remove_kb, privacy_kb, payment_kb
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


async def main():
    check_request_serialization()
    await check_send_main_menu_removes_reply_kb()
    await check_send_main_menu_fallback()
    print("\nWELCOME_TEXT:")
    print(WELCOME_TEXT)
    print("\nprivacy_kb:", privacy_kb().model_dump(exclude_none=True))
    print("payment_kb:", payment_kb(42).model_dump(exclude_none=True))


asyncio.run(main())
