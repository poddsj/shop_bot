from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardRemove,
)
from app.database import get_categories, get_products, get_admin_products

# === ID кастомных эмодзи (tg-emoji) ===
EMOJI_HELLO = "5345827101910016551"       # приветствие
EMOJI_SUCCESS = "5348568648254529148"     # успех / подтверждение
EMOJI_CATALOG = "5348473175426508545"     # каталог
EMOJI_PROFILE = "5348085180965888383"     # профиль
EMOJI_WALLET = "5348042428861427522"      # баланс / пополнение
EMOJI_PURCHASES = "5346047231868842344"   # покупки
EMOJI_WARN = "5348518573230833874"        # предупреждение
EMOJI_SUPPORT = "5348564293157695085"     # написание тикета
EMOJI_MENU = "5348302330217407740"        # вернуться в меню
EMOJI_CATEGORIES = "5346207434148980520"  # папки / категории
EMOJI_SEARCH = "5348055635885861226"      # лупа / просмотр
EMOJI_SOUND = "5348262829403188108"       # громкоговоритель / рассылка
EMOJI_TICKETS = "5348438721198860908"     # диалог / тикет
EMOJI_ADD = "5348275546801352924"         # плюс / добавление
EMOJI_DELETE = "5346162259682960806"      # крестик / удаление / отмена

# Аварийный выключатель: если бот не имеет доступа к кастомным эмодзи,
# достаточно поставить False — везде останутся обычные (fallback) эмодзи.
USE_CUSTOM_EMOJI = True

# Подписи админских reply-кнопок. В reply-клавиатуре Telegram НЕ разбирает
# HTML/tg-emoji, поэтому здесь только обычные эмодзи, а на эти же константы
# опираются фильтры F.text в app/handlers/admin.py.
BTN_ADMIN_CATALOG = "🔍 Просмотр каталога"
BTN_ADMIN_BALANCE = "💵 Выдать баланс"
BTN_ADMIN_BROADCAST = "📢 Рассылка"
BTN_ADMIN_TICKETS = "🎫 Тикеты"
BTN_ADMIN_EXIT = "🏠 Выйти из админки"


def tg_emoji(emoji_id: str, fallback: str) -> str:
    """Кастомный эмодзи для текста сообщения (нужен parse_mode="HTML")."""
    if not USE_CUSTOM_EMOJI:
        return fallback
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'


def inline_button(text, callback_data, icon_custom_emoji_id=None):
    """Inline-кнопка с кастомным эмодзи-иконкой (Bot API: icon_custom_emoji_id)."""
    kwargs = {"text": text, "callback_data": callback_data}
    if icon_custom_emoji_id and USE_CUSTOM_EMOJI:
        kwargs["icon_custom_emoji_id"] = icon_custom_emoji_id
    return InlineKeyboardButton(**kwargs)


def main_kb():
    """Главное меню — кнопки в диалоге (inline), с кастомными эмодзи."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            inline_button("Каталог", "menu_catalog", EMOJI_CATALOG),
            inline_button("Профиль", "menu_profile", EMOJI_PROFILE),
        ],
        [
            inline_button("Пополнить", "menu_topup", EMOJI_WALLET),
            inline_button("Поддержка", "menu_support", EMOJI_SUPPORT),
        ],
        [inline_button("Мои покупки", "menu_purchases", EMOJI_PURCHASES)],
    ])


def back_to_menu_kb():
    """Экран раздела: единственная кнопка «вернуться в меню»."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [inline_button("Вернуться в меню", "menu_back", EMOJI_MENU)]
    ])


def remove_kb():
    """Убирает старую reply-клавиатуру под полем ввода."""
    return ReplyKeyboardRemove()


def admin_kb():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text=BTN_ADMIN_CATALOG), KeyboardButton(text=BTN_ADMIN_BALANCE)],
        [KeyboardButton(text=BTN_ADMIN_BROADCAST), KeyboardButton(text=BTN_ADMIN_TICKETS)],
        [KeyboardButton(text=BTN_ADMIN_EXIT)],
    ], resize_keyboard=True)


def privacy_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [inline_button("Я согласен с политикой", "accept_privacy", EMOJI_SUCCESS)]
    ])


def payment_kb(invoice_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [inline_button("Я оплатил", f"check_pay_{invoice_id}", EMOJI_SUCCESS)]
    ])


# === АДМИН КАТЕГОРИИ ===
def admin_categories_kb():
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    kb.inline_keyboard.append([inline_button("Добавить категорию", "admin_add_cat", EMOJI_ADD)])

    for cat in get_categories():
        kb.inline_keyboard.append([
            inline_button(str(cat[1]), f"admin_cat_{cat[0]}", EMOJI_CATEGORIES)
        ])
    return kb


def admin_category_view_kb(category_id):
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    kb.inline_keyboard.append([
        inline_button("Добавить товар", f"admin_add_prod_{category_id}", EMOJI_ADD)
    ])
    kb.inline_keyboard.append([
        inline_button("Удалить категорию", f"admin_del_cat_{category_id}", EMOJI_DELETE)
    ])

    for p in get_admin_products(category_id):
        kb.inline_keyboard.append([
            inline_button(str(p[2]), f"admin_del_prod_{p[0]}_{category_id}", EMOJI_DELETE)
        ])

    kb.inline_keyboard.append([
        inline_button("Назад", "admin_back_cats", EMOJI_MENU)
    ])
    return kb


# === КЛИЕНТ КАТЕГОРИИ ===
def client_categories_kb():
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for cat in get_categories():
        if get_products(cat[0]):
            kb.inline_keyboard.append([
                inline_button(str(cat[1]), f"user_cat_{cat[0]}", EMOJI_CATEGORIES)
            ])
    if kb.inline_keyboard:
        kb.inline_keyboard.append([
            inline_button("Вернуться в меню", "menu_back", EMOJI_MENU)
        ])
    return kb


def client_products_kb(category_id):
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for p in get_products(category_id):
        kb.inline_keyboard.append([
            inline_button(f"{p[2]} — {p[4]}$", f"view_{p[0]}", EMOJI_SEARCH)
        ])
    kb.inline_keyboard.append([
        inline_button("Назад", "user_back_cats", EMOJI_MENU)
    ])
    kb.inline_keyboard.append([
        inline_button("Вернуться в меню", "menu_back", EMOJI_MENU)
    ])
    return kb
