"""Общие помощники отображения меню (inline-кнопки в диалоге)."""

import logging

from aiogram import types
from aiogram.exceptions import TelegramBadRequest

from app.keyboards import (
    EMOJI_CATALOG,
    EMOJI_HELLO,
    EMOJI_PROFILE,
    main_kb,
    remove_kb,
    tg_emoji,
)

WELCOME_TEXT = (
    f'{tg_emoji(EMOJI_HELLO, "👋")} Добро пожаловать в <b>TRINADTAC SHOP</b>!\n\n'
    f'{tg_emoji(EMOJI_CATALOG, "🛍")} Каталог — просмотр товаров\n'
    f'{tg_emoji(EMOJI_PROFILE, "👤")} Профиль — баланс и история'
)


async def send_main_menu(message: types.Message, text: str = WELCOME_TEXT):
    """Показывает главное меню inline и убирает старую reply-клавиатуру.

    ReplyKeyboardRemove нельзя отправить вместе с inline-разметкой, поэтому
    сообщение сначала отправляется без клавиатуры, а затем ему добавляется
    inline-меню через edit_reply_markup (это не создаёт второго уведомления).
    """
    sent = await message.answer(text, parse_mode="HTML", reply_markup=remove_kb())
    try:
        await sent.edit_reply_markup(reply_markup=main_kb())
    except TelegramBadRequest:
        # Подпись-заглушка без слова «Меню», чтобы гость не увидел лишний текст.
        logging.exception("Не удалось прикрепить inline-меню")
        await message.answer(
            "Выберите раздел:", parse_mode="HTML", reply_markup=main_kb()
        )
    return sent


async def show_screen(callback: types.CallbackQuery, text: str, keyboard=None):
    """Заменяет текущее меню-сообщение новым экраном."""
    await callback.answer()
    kwargs = {
        "text": text,
        "parse_mode": "HTML",
        "reply_markup": keyboard,
        "disable_web_page_preview": True,
    }
    try:
        await callback.message.edit_text(**kwargs)
    except TelegramBadRequest:
        # Сообщение нельзя отредактировать (например, это фото) — шлём новое.
        await callback.message.answer(**kwargs)
