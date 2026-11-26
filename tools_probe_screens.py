"""Офлайн-проба: экраны разделов и возврат в меню (без сети)."""

import asyncio
import json
import os
import shutil
import tempfile

from aiogram import Bot, Dispatcher, types
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import MemoryStorage

# Работаем на копии базы, чтобы не менять боевые данные.
_src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "shop.db")
_tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_probe_copy.db")
for _p in (_tmp, _tmp + "-journal"):
    if os.path.exists(_p):
        os.remove(_p)
if os.path.exists(_src):
    shutil.copy2(_src, _tmp)
os.environ["DB_PATH"] = _tmp
os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("ADMIN_IDS", "5")

from app.database import init_db  # noqa: E402

init_db()

from app.database import agree_to_privacy, register_user  # noqa: E402

PROBE_UID = 777
register_user(PROBE_UID, "probe_user")
agree_to_privacy(PROBE_UID)

import app.handlers.user as user_module  # noqa: E402

BOT = Bot(token="1:x")


class Recorder(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls = []

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        name = type(method).__name__
        if name in ("GetMe",):
            return types.User(id=1, is_bot=True, first_name="t", username="t_bot")
        cid = getattr(method, "chat_id", None) or 1
        mid = getattr(method, "message_id", None) or 1
        return types.Message(
            message_id=mid,
            date=__import__("datetime").datetime.now(),
            chat=types.Chat(id=int(cid), type="private"),
            text=getattr(method, "text", None),
        ).as_(bot)

    async def stream_content(self, *a, **kw):  # pragma: no cover
        yield b""

    async def close(self):
        pass


_DP = None


def build_dispatcher(session):
    """Роутер можно подключить только один раз — Dispatcher создаём единожды."""
    global _DP
    BOT.session = session
    if _DP is None:
        _DP = Dispatcher(storage=MemoryStorage())
        _DP.include_router(user_module.router)
    return _DP


def callback_update(data, user_id=777):
    return types.Update(
        update_id=1,
        callback_query=types.CallbackQuery(
            id="cb1",
            from_user=types.User(id=user_id, is_bot=False, first_name="U"),
            chat_instance="ci",
            data=data,
            message=types.Message(
                message_id=10,
                date=__import__("datetime").datetime.now(),
                chat=types.Chat(id=user_id, type="private"),
                text="old",
            ),
        ),
    )


def markup_buttons(markup):
    return [b for row in markup.inline_keyboard for b in row]


async def run(data):
    session = Recorder()
    dp = build_dispatcher(session)
    await dp.feed_update(BOT, callback_update(data))
    return session.calls


async def main():
    for screen in ("menu_profile", "menu_purchases", "menu_topup", "menu_support", "menu_catalog"):
        calls = await run(screen)
        names = [type(c).__name__ for c in calls]
        edit = next((c for c in calls if type(c).__name__ == "EditMessageText"), None)
        kb = getattr(edit, "reply_markup", None)
        buttons = markup_buttons(kb) if kb else []
        print(f"\n{screen}: {names}")
        print("  кнопки:", [(b.text, b.callback_data) for b in buttons])
        print("  текст:", (edit.text[:70] + "...") if edit else None)
        assert len(buttons) == 1, f"{screen}: ожидалась ровно одна кнопка"
        assert buttons[0].callback_data == "menu_back"
        assert buttons[0].icon_custom_emoji_id
        assert "<tg-emoji" in edit.text and edit.parse_mode == "HTML"
        assert "Меню:" not in edit.text

    calls = await run("menu_back")
    edit = next(c for c in calls if type(c).__name__ == "EditMessageText")
    buttons = markup_buttons(edit.reply_markup)
    print("\nmenu_back:", [type(c).__name__ for c in calls])
    print("  кнопки:", [b.callback_data for b in buttons])
    print("  текст:", repr(edit.text))
    callbacks = {b.callback_data for b in buttons}
    assert callbacks == {
        "menu_catalog", "menu_profile", "menu_topup", "menu_support", "menu_purchases"
    }, "возврат в меню должен показывать полное меню"
    assert "TRINADTAC SHOP" in edit.text
    assert "Меню:" not in edit.text
    assert "<tg-emoji" in edit.text

    print("\nOK: все экраны показывают только «Вернуться в меню», menu_back — приветствие.")


asyncio.run(main())
