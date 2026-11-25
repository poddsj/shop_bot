import asyncio
import html
import logging
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from aiogram import Router, types, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from app.states import UserStates
from app.keyboards import (
    main_kb, payment_kb, client_categories_kb, client_products_kb, privacy_kb,
    tg_emoji, EMOJI_PROFILE, EMOJI_WALLET, EMOJI_PURCHASES, EMOJI_WARN,
)
from app.database import (
    register_user, get_user, get_purchases, get_products,
    purchase_product, mark_purchase_delivered, refund_undelivered_purchase, create_ticket, create_payment, get_payment, settle_payment, get_db,
    check_privacy_agreement, agree_to_privacy, PRODUCT_COLUMNS,
)
from app.services.xrocket import create_xrocket_invoice, check_xrocket_payment
from app.config import ADMIN_IDS, PRIVACY_POLICY
from app.ui import WELCOME_TEXT, send_main_menu, show_screen

router = Router()
bot = None
bg_tasks = set()

PRIVACY_REQUIRED_TEXT = f'{tg_emoji(EMOJI_WARN, "⚠️")} Сначала примите политику конфиденциальности.'


async def _require_privacy(event):
    """Пускает дальше только согласившихся с политикой."""
    if check_privacy_agreement(event.from_user.id):
        return True
    if isinstance(event, types.CallbackQuery):
        await event.answer("Сначала примите политику конфиденциальности.", show_alert=True)
        if event.message:
            await event.message.answer(
                PRIVACY_REQUIRED_TEXT, parse_mode="HTML", reply_markup=privacy_kb()
            )
    else:
        await event.answer(
            PRIVACY_REQUIRED_TEXT, parse_mode="HTML", reply_markup=privacy_kb()
        )
    return False


async def _show(event, text, keyboard):
    """Редактирует меню-сообщение для callback или отправляет новое для текста."""
    if isinstance(event, types.CallbackQuery):
        await show_screen(event, text, keyboard)
    else:
        await event.answer(text, parse_mode="HTML", reply_markup=keyboard)


async def _render_catalog(event, state):
    await state.clear()
    kb = client_categories_kb()
    text = "🛍 Выберите категорию:" if kb.inline_keyboard else "Каталог пуст. Загляните позже!"
    await _show(event, text, kb if kb.inline_keyboard else main_kb())


async def _render_profile(event, state):
    await state.clear()
    user = get_user(event.from_user.id)
    purchases = get_purchases(event.from_user.id)
    history = "\n".join([f"• {p[3]} — {p[4]}$ ({p[5][:10]})" for p in purchases[:10]]) or "Покупок пока нет"
    username = f"@{user[1]}" if user[1] and user[1] != "unknown" else "не указан"
    text = (
        f'{tg_emoji(EMOJI_PROFILE, "👤")} Ваш профиль:\n\n'
        f"ID: {user[0]}\n"
        f"Username: {username}\n"
        f'{tg_emoji(EMOJI_WALLET, "💰")} Баланс: {user[2]:.2f} $\n\n'
        f'{tg_emoji(EMOJI_PURCHASES, "📦")} Последние покупки:\n{history}'
    )
    await _show(event, text, main_kb())


async def _render_purchases(event, state):
    await state.clear()
    purchases = get_purchases(event.from_user.id)
    if not purchases:
        text = "📦 У вас пока нет покупок."
    else:
        text = "📦 История покупок:\n\n" + "\n".join(
            [f"• {p[3]} — {p[4]}$ ({p[5][:16]})" for p in purchases]
        )
    await _show(event, text, main_kb())


async def _prompt_topup(event, state):
    await state.clear()
    await state.set_state(UserStates.waiting_topup_amount)
    await _show(event, "💰 Введите сумму пополнения в USD (минимум 1$):", main_kb())


async def _prompt_support(event, state):
    await state.clear()
    await state.set_state(UserStates.waiting_support)
    await _show(event, "🆘 Опишите вашу проблему — админ ответит вам в этом чате:", main_kb())


async def _render_main_menu(event, state):
    await state.clear()
    if isinstance(event, types.CallbackQuery):
        await show_screen(event, WELCOME_TEXT, main_kb())
    else:
        await send_main_menu(event)

@router.message(CommandStart())
async def start(message: types.Message, state: FSMContext):
    await state.clear()
    register_user(message.from_user.id, message.from_user.username or "unknown")
    
    if not check_privacy_agreement(message.from_user.id):
        await message.answer(
            PRIVACY_POLICY,
            parse_mode="HTML",
            reply_markup=privacy_kb()
        )
    else:
        await send_main_menu(message)

@router.callback_query(F.data == "accept_privacy")
async def process_privacy_accept(callback: types.CallbackQuery, state: FSMContext):
    register_user(callback.from_user.id, callback.from_user.username or "unknown")
    agree_to_privacy(callback.from_user.id)
    await show_screen(
        callback,
        tg_emoji("5348568648254529148", "✅") + " Спасибо! Вы успешно зарегистрированы.\n\n" + WELCOME_TEXT,
        main_kb(),
    )

# === Кнопки главного меню (inline) ===
@router.callback_query(F.data == "menu_catalog")
async def menu_catalog(callback: types.CallbackQuery, state: FSMContext):
    if await _require_privacy(callback):
        await _render_catalog(callback, state)

@router.callback_query(F.data == "menu_profile")
async def menu_profile(callback: types.CallbackQuery, state: FSMContext):
    if await _require_privacy(callback):
        await _render_profile(callback, state)

@router.callback_query(F.data == "menu_purchases")
async def menu_purchases(callback: types.CallbackQuery, state: FSMContext):
    if await _require_privacy(callback):
        await _render_purchases(callback, state)

@router.callback_query(F.data == "menu_topup")
async def menu_topup(callback: types.CallbackQuery, state: FSMContext):
    if await _require_privacy(callback):
        await _prompt_topup(callback, state)

@router.callback_query(F.data == "menu_support")
async def menu_support(callback: types.CallbackQuery, state: FSMContext):
    if await _require_privacy(callback):
        await _prompt_support(callback, state)

@router.callback_query(F.data == "menu_back")
async def menu_back(callback: types.CallbackQuery, state: FSMContext):
    await _render_main_menu(callback, state)

# === Те же экраны, но с текстовых кнопок (совместимость) ===
@router.message(F.text == "👤 Профиль", StateFilter("*"))
async def profile(message: types.Message, state: FSMContext):
    if await _require_privacy(message):
        await _render_profile(message, state)

@router.message(F.text == "📦 Мои покупки", StateFilter("*"))
async def my_purchases(message: types.Message, state: FSMContext):
    if await _require_privacy(message):
        await _render_purchases(message, state)

@router.message(F.text == "🛍 Каталог", StateFilter("*"))
async def catalog(message: types.Message, state: FSMContext):
    if await _require_privacy(message):
        await _render_catalog(message, state)

# Коллбеки для каталога
@router.callback_query(F.data.startswith("user_cat_"))
async def user_open_category(callback: types.CallbackQuery):
    if not await _require_privacy(callback):
        return
    try:
        cat_id = int(callback.data.split("_")[2])
    except (ValueError, IndexError):
        await callback.answer("Некорректная категория", show_alert=True)
        return
    kb = client_products_kb(cat_id)
    await callback.answer()
    try:
        await callback.message.edit_text("🛍 Выберите товар:", reply_markup=kb)
    except TelegramBadRequest:
        await callback.message.answer("🛍 Выберите товар:", reply_markup=kb)

@router.callback_query(F.data == "user_back_cats")
async def user_back_categories(callback: types.CallbackQuery):
    if not await _require_privacy(callback):
        return
    kb = client_categories_kb()
    await callback.answer()
    try:
        await callback.message.edit_text(
            "🛍 Выберите категорию:", reply_markup=kb if kb.inline_keyboard else main_kb()
        )
    except TelegramBadRequest:
        pass

@router.callback_query(F.data.startswith("view_"))
async def view_product(callback: types.CallbackQuery):
    if not await _require_privacy(callback):
        return
    try:
        product_id = int(callback.data.split("_")[1])
    except (ValueError, IndexError):
        await callback.answer("Некорректный товар", show_alert=True)
        return
    conn = get_db()
    c = conn.cursor()
    c.execute(f"SELECT {PRODUCT_COLUMNS} FROM products WHERE id = ?", (product_id,))
    product = c.fetchone()
    conn.close()

    if not product:
        await callback.answer("Товар не найден", show_alert=True)
        return

    # Индексы: 0-id, 1-cat_id, 2-name, 3-desc, 4-price, 5-photo, 6-file, 7-type, 8-stock
    text = (
        f"📦 <b>{html.escape(str(product[2]))}</b>\n\n"
        f"{html.escape(str(product[3] or ''))}\n\n"
        f"💰 Цена: {product[4]:.2f}$\n📊 В наличии: {product[8]} шт."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Купить", callback_data=f"confirm_buy_{product_id}")],
        [InlineKeyboardButton(text="🔙 К категориям", callback_data="user_back_cats")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_view")],
    ])

    await callback.answer()
    if product[5]:  # photo_id
        await callback.message.answer_photo(
            photo=product[5], caption=text, parse_mode="HTML", reply_markup=kb
        )
        try:
            await callback.message.delete()
        except TelegramBadRequest:
            pass
    else:
        try:
            await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.answer(text, parse_mode="HTML", reply_markup=kb)

@router.callback_query(F.data == "cancel_view")
async def cancel_view(callback: types.CallbackQuery):
    await callback.answer()
    try:
        await callback.message.delete()
    except TelegramBadRequest:
        pass
    await callback.message.answer(
        WELCOME_TEXT, parse_mode="HTML", reply_markup=main_kb()
    )

@router.callback_query(F.data.startswith("confirm_buy_"))
async def confirm_buy(callback: types.CallbackQuery):
    if not await _require_privacy(callback):
        return
    try:
        product_id = int(callback.data.split("_")[2])
    except (ValueError, IndexError):
        await callback.answer("Некорректный товар", show_alert=True)
        return

    result, product, purchase_id = purchase_product(callback.from_user.id, product_id)
    if result == "out_of_stock":
        await callback.answer("Товара нет в наличии!", show_alert=True)
        return
    if result == "invalid_product":
        await callback.answer("У товара некорректная цена. Обратитесь в поддержку.", show_alert=True)
        return
    if result == "insufficient_funds":
        user = get_user(callback.from_user.id)
        balance = user[2] if user else 0
        await callback.answer(f"Недостаточно средств!\nВаш баланс: {balance:.2f}$\nЦена: {product[4]:.2f}$", show_alert=True)
        return

    await callback.answer("Покупка оформлена")
    try:
        await callback.message.delete()
    except TelegramBadRequest:
        pass

    try:
        if not bot:
            raise RuntimeError("Bot instance is not initialised")
        if product[7] == "document":
            await bot.send_document(callback.from_user.id, document=product[6], caption=f"✅ Спасибо за покупку!\nТовар: {product[2]}")
        elif product[7] == "video":
            await bot.send_video(callback.from_user.id, video=product[6], caption=f"✅ Спасибо за покупку!\nТовар: {product[2]}")
        elif product[7] == "text":
            await bot.send_message(callback.from_user.id, f"✅ Спасибо за покупку!\n\nТовар: {product[2]}\n\nВаш товар:\n{product[6]}")
        else:
            raise ValueError(f"Unsupported product type: {product[7]}")
    except Exception:
        logging.exception("Delivery failed for purchase %s", purchase_id)
        refunded = refund_undelivered_purchase(purchase_id)
        notice = (
            f"Не удалось выдать товар. Деньги возвращены на баланс, остаток восстановлен. ID покупки: {purchase_id}."
            if refunded else
            f"Покупка записана, но выдать товар не удалось автоматически. ID покупки: {purchase_id}. Обратитесь в поддержку."
        )
        try:
            await callback.bot.send_message(callback.from_user.id, notice)
        except Exception:
            logging.exception("Could not notify user %s about purchase %s", callback.from_user.id, purchase_id)
        return

    mark_purchase_delivered(purchase_id)
    try:
        await callback.bot.send_message(
            callback.from_user.id, WELCOME_TEXT, parse_mode="HTML", reply_markup=main_kb()
        )
    except Exception:
        logging.exception("Could not return menu to user %s", callback.from_user.id)

@router.message(F.text == "💰 Пополнить", StateFilter("*"))
async def topup(message: types.Message, state: FSMContext):
    if await _require_privacy(message):
        await _prompt_topup(message, state)

@router.message(UserStates.waiting_topup_amount)
async def process_topup(message: types.Message, state: FSMContext):
    try:
        decimal_amount = Decimal(message.text.replace(",", ".").strip()).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if not decimal_amount.is_finite() or decimal_amount < Decimal("1") or decimal_amount > Decimal("100000"):
            await message.answer("Введите сумму от 1$ до 100000$.")
            return
        amount = float(decimal_amount)
    except (InvalidOperation, ValueError, AttributeError):
        await message.answer("Введите число (например: 5 или 10):")
        return
        
    await state.clear()
    wait_msg = await message.answer("⏳ Создаем счет для оплаты...")
    
    invoice_id, client_inv_id, link = await create_xrocket_invoice(amount, message.from_user.id)
    
    if not invoice_id or not link:
        await wait_msg.edit_text("❌ Ошибка создания счёта. Попробуйте позже.")
        return
        
    try:
        create_payment(message.from_user.id, invoice_id, client_inv_id, amount)
    except Exception:
        logging.exception("Failed to save xRocket invoice %s", invoice_id)
        await wait_msg.edit_text("❌ Не удалось зарегистрировать счёт. Не оплачивайте его; повторите попытку позже.")
        return
    
    await wait_msg.edit_text(
        f"💰 Счёт на {amount:.2f}$ создан!\n\n"
        f"👉 <a href='{html.escape(str(link), quote=True)}'>Оплатить по ссылке</a>\n\n"
        f"После оплаты нажмите кнопку ниже (или подождите 1-2 минуты).",
        parse_mode="HTML",
        reply_markup=payment_kb(invoice_id)
    )
    
    task = asyncio.create_task(poll_payment(invoice_id, client_inv_id, message.from_user.id, amount))
    bg_tasks.add(task)
    task.add_done_callback(bg_tasks.discard)

# ... (функции check_pay и poll_payment остаются без изменений) ...

@router.callback_query(F.data.startswith("check_pay_"))
async def manual_check_payment(callback: types.CallbackQuery):
    if not await _require_privacy(callback):
        return
    invoice_id = callback.data.removeprefix("check_pay_").strip()
    await callback.answer("Проверяем...")
    
    payment = get_payment(invoice_id)
    if not payment or payment[1] != callback.from_user.id:
        await callback.message.answer("❌ Платёж не найден.", reply_markup=main_kb())
        return
        
    if payment[5] == "paid": 
        await callback.message.answer("✅ Этот платёж уже был зачислен ранее!", reply_markup=main_kb())
        return

    client_inv_id = payment[3]
    
    status = "unknown"
    for _ in range(5):
        status = await check_xrocket_payment(invoice_id, client_inv_id)
        if status == "paid":
            break
        await asyncio.sleep(2)
        
    if status == "paid":
        settled = settle_payment(invoice_id)
        if settled:
            user_id, amount = settled
            user = get_user(user_id)
            balance = user[2] if user else 0
            await callback.message.answer(
                f"✅ Оплата подтверждена! Баланс пополнен на {amount:.2f}$.\nТекущий баланс: {balance:.2f}$",
                reply_markup=main_kb()
            )
            try:
                await callback.message.delete()
            except TelegramBadRequest:
                pass
        else:
            await callback.answer("Платёж уже обработан", show_alert=True)
    else:
        await callback.message.answer(
            f"❌ Оплата пока не найдена.\nСтатус от xRocket: <code>{html.escape(str(status))}</code>\nID инвойса: <code>{html.escape(str(invoice_id))}</code>\n\n"
            f"Если вы точно оплатили, подождите 1-2 минуты и нажмите кнопку ещё раз.",
            parse_mode="HTML",
            reply_markup=main_kb(),
        )

async def poll_payment(invoice_id, client_inv_id, user_id, amount):
    for _ in range(360):
        await asyncio.sleep(5)
        status = await check_xrocket_payment(invoice_id, client_inv_id)
        
        if status == "paid":
            settled = settle_payment(invoice_id)
            if settled:
                settled_user_id, settled_amount = settled
                user = get_user(settled_user_id)
                if bot and user:
                    await bot.send_message(
                        settled_user_id,
                        f"✅ Баланс пополнен на {settled_amount:.2f}$!\nТекущий баланс: {user[2]:.2f}$",
                    )
            return
            
        elif status in ("expired", "cancelled"):
            if bot:
                await bot.send_message(user_id, "❌ Время ожидания оплаты истекло. Создайте новый счёт.")
            return
            
    if bot:
        await bot.send_message(user_id, "⏰ Время ожидания оплаты истекло. Если вы оплатили — обратитесь в поддержку.")

@router.message(F.text == "🆘 Поддержка", StateFilter("*"))
async def support(message: types.Message, state: FSMContext):
    if await _require_privacy(message):
        await _prompt_support(message, state)

@router.message(UserStates.waiting_support)
async def process_support(message: types.Message, state: FSMContext):
    create_ticket(message.from_user.id, message.text or "")
    await state.clear()
    await message.answer("✅ Обращение отправлено! Админ ответит вам здесь.", reply_markup=main_kb())
    if bot:
        for admin_id in ADMIN_IDS:
            try:
                await bot.send_message(admin_id, f"🎫 Новый тикет от @{message.from_user.username or message.from_user.id}:\n\n{message.text}")
            except Exception:
                logging.exception("Failed to notify admin %s about a new ticket", admin_id)