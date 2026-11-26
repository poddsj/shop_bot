"""Финальная проверка: чистая БД, полный цикл каталога, экраны и меню."""

import asyncio
import os
import shutil

from aiogram import Bot, Dispatcher, types
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import MemoryStorage

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "_fresh_check.db")
for p in (DB, DB + "-journal"):
    if os.path.exists(p):
        os.remove(p)
os.environ["DB_PATH"] = DB
os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("ADMIN_IDS", "5")

from app.database import (  # noqa: E402
    init_db, add_category, add_product, register_user, agree_to_privacy, get_db,
)

init_db()

tables = {
    r[0] for r in get_db().execute("select name from sqlite_master where type='table'")
}
assert {"users", "categories", "products", "purchases", "tickets", "payments"} <= tables, tables
print("таблицы:", sorted(tables))

cols = {r[1] for r in get_db().execute("PRAGMA table_info(products)")}
assert {"category_id", "photo_id", "file_id", "file_type", "stock"} <= cols, cols
print("products columns:", sorted(cols))

cols = {r[1] for r in get_db().execute("PRAGMA table_info(users)")}
assert "agreed_to_privacy" in cols
cols = {r[1] for r in get_db().execute("PRAGMA table_info(payments)")}
assert "client_invoice_id" in cols
cols = {r[1] for r in get_db().execute("PRAGMA table_info(purchases)")}
assert "delivery_status" in cols
print("миграции: users/payments/purchases OK")

# --- наполняем каталог ---
add_category("Steam")
add_category("Discord")
cat_id = get_db().execute("select id from categories where name='Steam'").fetchone()[0]
add_product(cat_id, "Steam $10", "Подарочная карта", 9.0, None, "file-1", "document", 5)

UID = 777
register_user(UID, "probe")
agree_to_privacy(UID)

import app.handlers.user as user_module  # noqa: E402

BOT = Bot(token="1:x")


class Recorder(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls = []

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        import datetime

        cid = getattr(method, "chat_id", None) or 1
        mid = getattr(method, "message_id", None) or 1
        return types.Message(
            message_id=mid,
            date=datetime.datetime.now(),
            chat=types.Chat(id=int(cid), type="private"),
            text=getattr(method, "text", None),
        ).as_(bot)

    async def stream_content(self, *a, **kw):  # pragma: no cover
        yield b""

    async def close(self):
        pass


DP = None


def dispatcher(session):
    global DP
    BOT.session = session
    if DP is None:
        DP = Dispatcher(storage=MemoryStorage())
        DP.include_router(user_module.router)
    return DP


def cb_update(data):
    import datetime

    return types.Update(
        update_id=1,
        callback_query=types.CallbackQuery(
            id="cb",
            from_user=types.User(id=UID, is_bot=False, first_name="U"),
            chat_instance="ci",
            data=data,
            message=types.Message(
                message_id=10,
                date=datetime.datetime.now(),
                chat=types.Chat(id=UID, type="private"),
                text="old",
            ),
        ),
    )


async def run(data):
    session = Recorder()
    await dispatcher(session).feed_update(BOT, cb_update(data))
    return session.calls


def buttons(calls):
    for c in calls:
        kb = getattr(c, "reply_markup", None)
        if kb is not None and getattr(kb, "inline_keyboard", None):
            return [b for row in kb.inline_keyboard for b in row]
    return []


def edit_text(calls):
    for c in calls:
        if type(c).__name__ == "EditMessageText":
            return c.text
    return None


_TG_EMOJI = __import__("re").compile(r"<tg-emoji[^>]*>.*?</tg-emoji>", __import__("re").S)
_EMOJI_CHAR = __import__("re").compile(
    "[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\u2b00-\u2bff]"
)


def bare_emoji(text):
    """Эмодзи, стоящие вне тегов <tg-emoji> (значит, остались жёстко прописанными)."""
    return _EMOJI_CHAR.findall(_TG_EMOJI.sub("", text))


async def main():
    # каталог -> категории -> товары -> товар
    calls = await run("menu_catalog")
    text = edit_text(calls)
    bs = buttons(calls)
    print("\nmenu_catalog:", [(b.text, b.callback_data) for b in bs])
    assert "Выберите категорию" in text
    assert any(b.callback_data == f"user_cat_{cat_id}" for b in bs)
    assert bs[-1].callback_data == "menu_back"
    assert all(b.icon_custom_emoji_id for b in bs)

    calls = await run(f"user_cat_{cat_id}")
    bs = buttons(calls)
    print("user_cat:", [(b.text, b.callback_data) for b in bs])
    assert any(b.callback_data.startswith("view_") for b in bs)
    cbs = [b.callback_data for b in bs]
    assert "user_back_cats" in cbs and "menu_back" in cbs
    assert cbs[-1] == "menu_back"

    prod_id = get_db().execute("select id from products limit 1").fetchone()[0]
    calls = await run(f"view_{prod_id}")
    bs = buttons(calls)
    print("view_product:", [(b.text, b.callback_data) for b in bs])
    print("  text:", edit_text(calls).replace("\n", " | "))
    assert [b.callback_data for b in bs] == [
        f"confirm_buy_{prod_id}", "user_back_cats", "menu_back"
    ]
    assert "<tg-emoji" in edit_text(calls)
    assert not bare_emoji(edit_text(calls)), "остался жёстко прописанный эмодзи"

    for screen in ("menu_profile", "menu_purchases", "menu_topup", "menu_support"):
        calls = await run(screen)
        bs = buttons(calls)
        assert len(bs) == 1 and bs[0].callback_data == "menu_back", (screen, bs)
        print(f"{screen}: одна кнопка menu_back OK")

    calls = await run("menu_back")
    bs = buttons(calls)
    assert {b.callback_data for b in bs} == {
        "menu_catalog", "menu_profile", "menu_topup", "menu_support", "menu_purchases"
    }
    assert "TRINADTAC SHOP" in edit_text(calls) and "Меню:" not in edit_text(calls)
    print("\nmenu_back: приветствие + полное меню OK")

    print("\nВСЁ ЗЕЛЁНОЕ")


asyncio.run(main())
