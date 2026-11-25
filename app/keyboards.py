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


def tg_emoji(emoji_id: str, fallback: str) -> str:
    """Кастомный эмодзи для текста сообщения (нужен parse_mode="HTML")."""
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'


def inline_button(text, callback_data, icon_custom_emoji_id=None):
    """Inline-кнопка с кастомным эмодзи-иконкой (Bot API: icon_custom_emoji_id)."""
    kwargs = {"text": text, "callback_data": callback_data}
    if icon_custom_emoji_id:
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
            inline_button("Поддержка", "menu_support"),
        ],
        [inline_button("Мои покупки", "menu_purchases", EMOJI_PURCHASES)],
    ])


def remove_kb():
    """Убирает старую reply-клавиатуру под полем ввода."""
    return ReplyKeyboardRemove()


def admin_kb():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="📂 Просмотр каталога"), KeyboardButton(text="💵 Выдать баланс")],
        [KeyboardButton(text="📢 Рассылка"), KeyboardButton(text="🎫 Тикеты")],
        [KeyboardButton(text="🔙 Выйти из админки")]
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
    kb.inline_keyboard.append([InlineKeyboardButton(text="➕ Добавить категорию", callback_data="admin_add_cat")])
    
    categories = get_categories()
    for cat in categories:
        kb.inline_keyboard.append([InlineKeyboardButton(text=f"📁 {cat[1]}", callback_data=f"admin_cat_{cat[0]}")])
    return kb

def admin_category_view_kb(category_id):
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    kb.inline_keyboard.append([InlineKeyboardButton(text="➕ Добавить товар", callback_data=f"admin_add_prod_{category_id}")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🗑 Удалить категорию", callback_data=f"admin_del_cat_{category_id}")])
    
    products = get_admin_products(category_id)
    for p in products:
        kb.inline_keyboard.append([
            InlineKeyboardButton(text=f"❌ {p[2]}", callback_data=f"admin_del_prod_{p[0]}_{category_id}")
        ])
        
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back_cats")])
    return kb

# === КЛИЕНТ КАТЕГОРИИ ===
def client_categories_kb():
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    categories = get_categories()
    for cat in categories:
        if get_products(cat[0]): 
            kb.inline_keyboard.append([InlineKeyboardButton(text=f"📁 {cat[1]}", callback_data=f"user_cat_{cat[0]}")])
    if kb.inline_keyboard:
        kb.inline_keyboard.append([InlineKeyboardButton(text="🏠 В меню", callback_data="menu_back")])
    return kb

def client_products_kb(category_id):
    kb = InlineKeyboardMarkup(inline_keyboard=[])
    products = get_products(category_id)
    for p in products:
        kb.inline_keyboard.append([InlineKeyboardButton(text=f"{p[2]} — {p[4]}$", callback_data=f"view_{p[0]}")])
    kb.inline_keyboard.append([InlineKeyboardButton(text="🔙 Назад", callback_data="user_back_cats")])
    return kb
