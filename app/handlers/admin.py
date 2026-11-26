import asyncio
import html
import logging
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from aiogram import Router, types, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup

from app.states import AdminStates
from app.keyboards import (
    admin_kb, admin_categories_kb, admin_category_view_kb, inline_button, tg_emoji,
    EMOJI_CATEGORIES, EMOJI_SUCCESS, EMOJI_WALLET, EMOJI_TICKETS, EMOJI_WARN,
    EMOJI_SOUND, EMOJI_SEARCH, EMOJI_DELETE,
    BTN_ADMIN_CATALOG, BTN_ADMIN_BALANCE, BTN_ADMIN_BROADCAST, BTN_ADMIN_TICKETS,
    BTN_ADMIN_EXIT,
)
from app.ui import send_main_menu
from app.database import (
    get_user, update_balance, add_product, get_tickets, 
    reply_ticket, get_all_users, get_db, add_category, delete_category, delete_product
)
from app.config import ADMIN_IDS

router = Router()
# Every message/callback handled by this router requires an admin Telegram ID.
router.message.filter(F.from_user.id.in_(ADMIN_IDS))
router.callback_query.filter(F.from_user.id.in_(ADMIN_IDS))
bot = None

@router.message(Command("admin"))
async def admin_panel(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        await message.answer(
            f'{tg_emoji(EMOJI_WARN, "⛔")} Доступ запрещён.', parse_mode="HTML"
        )
        return
    await state.clear()
    await message.answer(
        f'{tg_emoji(EMOJI_SEARCH, "🔧")} Админ-панель:', parse_mode="HTML", reply_markup=admin_kb()
    )

# ========== ПРОСМОТР КАТАЛОГА (КАТЕГОРИИ) ==========
@router.message(F.text == BTN_ADMIN_CATALOG, StateFilter("*"))
async def admin_catalog_view(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS: return
    await state.clear()
    await message.answer(
        f'{tg_emoji(EMOJI_CATEGORIES, "📂")} Управление категориями:', parse_mode="HTML",
        reply_markup=admin_categories_kb(),
    )

@router.callback_query(F.data == "admin_back_cats")
async def admin_back_to_cats(callback: types.CallbackQuery):
    await callback.message.edit_text(
        f'{tg_emoji(EMOJI_CATEGORIES, "📂")} Управление категориями:', parse_mode="HTML",
        reply_markup=admin_categories_kb(),
    )

@router.callback_query(F.data == "admin_add_cat")
async def admin_add_category_prompt(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.answer("Введите название новой категории:")
    await state.set_state(AdminStates.waiting_category_name)

@router.message(AdminStates.waiting_category_name)
async def admin_add_category_save(message: types.Message, state: FSMContext):
    name = html.escape(message.text or "")
    add_category(message.text)
    await state.clear()
    await message.answer(
        f'{tg_emoji(EMOJI_SUCCESS, "✅")} Категория «{name}» добавлена!', parse_mode="HTML",
        reply_markup=admin_kb(),
    )
    await message.answer(
        f'{tg_emoji(EMOJI_CATEGORIES, "📂")} Управление категориями:', parse_mode="HTML",
        reply_markup=admin_categories_kb(),
    )

@router.callback_query(F.data.startswith("admin_cat_"))
async def admin_open_category(callback: types.CallbackQuery):
    try:
        cat_id = int(callback.data.split("_")[2])
    except (ValueError, IndexError):
        await callback.answer("Некорректная категория", show_alert=True)
        return
    await callback.message.edit_text(
        f'{tg_emoji(EMOJI_CATEGORIES, "📂")} Товары в категории:', parse_mode="HTML",
        reply_markup=admin_category_view_kb(cat_id),
    )

@router.callback_query(F.data.startswith("admin_del_cat_"))
async def admin_delete_category(callback: types.CallbackQuery):
    try:
        cat_id = int(callback.data.split("_")[3])
    except (ValueError, IndexError):
        await callback.answer("Некорректная категория", show_alert=True)
        return
    delete_category(cat_id)
    await callback.answer("Категория и её товары удалены.", show_alert=True)
    await callback.message.edit_text(
        f'{tg_emoji(EMOJI_CATEGORIES, "📂")} Управление категориями:', parse_mode="HTML",
        reply_markup=admin_categories_kb(),
    )

@router.callback_query(F.data.startswith("admin_del_prod_"))
async def admin_delete_product(callback: types.CallbackQuery):
    # Берем последние два элемента (ID товара и ID категории)
    parts = callback.data.split("_")
    try:
        prod_id = int(parts[-2])
        cat_id = int(parts[-1])
    except (ValueError, IndexError):
        await callback.answer("Некорректный товар", show_alert=True)
        return
    
    delete_product(prod_id)
    await callback.answer("Товар удален.", show_alert=True)
    await callback.message.edit_text(
        f'{tg_emoji(EMOJI_CATEGORIES, "📂")} Товары в категории:', parse_mode="HTML",
        reply_markup=admin_category_view_kb(cat_id),
    )

# ========== ДОБАВЛЕНИЕ ТОВАРА (ВНУТРИ КАТЕГОРИИ) ==========
@router.callback_query(F.data.startswith("admin_add_prod_"))
async def add_product_start(callback: types.CallbackQuery, state: FSMContext):
    try:
        cat_id = int(callback.data.split("_")[3])
    except (ValueError, IndexError):
        await callback.answer("Некорректная категория", show_alert=True)
        return
    await state.update_data(cat_id=cat_id)
    await callback.message.answer("Введите название товара:")
    await state.set_state(AdminStates.waiting_product_name)

@router.message(AdminStates.waiting_product_name)
async def add_product_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("Введите описание товара (краткое):")
    await state.set_state(AdminStates.waiting_product_desc)

@router.message(AdminStates.waiting_product_desc)
async def add_product_desc(message: types.Message, state: FSMContext):
    await state.update_data(desc=message.text)
    await message.answer("Введите цену в USD (например: 9.99):")
    await state.set_state(AdminStates.waiting_product_price)

@router.message(AdminStates.waiting_product_price)
async def add_product_price(message: types.Message, state: FSMContext):
    try:
        decimal_price = Decimal(message.text.replace(",", ".").strip()).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if not decimal_price.is_finite() or decimal_price < Decimal("0.01") or decimal_price > Decimal("100000"):
            await message.answer("Цена должна быть от 0.01$ до 100000$:")
            return
        price = float(decimal_price)
    except (InvalidOperation, ValueError, AttributeError):
        await message.answer("Введите число:")
        return
    await state.update_data(price=price)
    await message.answer("Отправьте фотографию товара (или напишите 'нет', если без фото):")
    await state.set_state(AdminStates.waiting_product_photo)

@router.message(AdminStates.waiting_product_photo, F.photo | F.text)
async def add_product_photo(message: types.Message, state: FSMContext):
    if message.photo:
        photo_id = message.photo[-1].file_id
    else:
        photo_id = None
    await state.update_data(photo_id=photo_id)
    await message.answer("Отправьте сам товар (файл-документ, видео или текст).\nЭто получит пользователь после покупки:")
    await state.set_state(AdminStates.waiting_product_file)

@router.message(AdminStates.waiting_product_file)
async def add_product_file(message: types.Message, state: FSMContext):
    file_id = None
    file_type = None
    
    if message.document:
        file_id = message.document.file_id
        file_type = "document"
    elif message.video:
        file_id = message.video.file_id
        file_type = "video"
    elif message.text:
        file_id = message.text 
        file_type = "text"
    else:
        await message.answer("Пожалуйста, отправьте файл (документ, видео) или текст.")
        return

    await state.update_data(file_id=file_id, file_type=file_type)
    await message.answer("Введите количество на складе (целое число):")
    await state.set_state(AdminStates.waiting_product_stock)

@router.message(AdminStates.waiting_product_stock)
async def add_product_stock(message: types.Message, state: FSMContext):
    try:
        stock = int(message.text)
        if stock < 0 or stock > 1000000:
            await message.answer("Остаток должен быть от 0 до 1000000:")
            return
    except (ValueError, TypeError):
        await message.answer("Введите целое число:")
        return
    data = await state.get_data()
    
    add_product(
        data["cat_id"], data["name"], data["desc"], data["price"], 
        data["photo_id"], data["file_id"], data["file_type"], stock
    )
    await state.clear()
    await message.answer(
        f'{tg_emoji(EMOJI_SUCCESS, "✅")} Товар «{html.escape(str(data["name"]))}» добавлен!',
        parse_mode="HTML", reply_markup=admin_kb(),
    )
    await message.answer(
        f'{tg_emoji(EMOJI_CATEGORIES, "📂")} Товары в категории:', parse_mode="HTML",
        reply_markup=admin_category_view_kb(data["cat_id"]),
    )

# ========== ОСТАЛЬНЫЕ ФУНКЦИИ (БАЛАНС, РАССЫЛКА, ТИКЕТЫ) ==========
@router.message(F.text == BTN_ADMIN_BALANCE, StateFilter("*"))
async def admin_give_balance_start(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS: return
    await state.clear()
    await message.answer("Введите Telegram ID пользователя, которому нужно выдать баланс:")
    await state.set_state(AdminStates.waiting_balance_user_id)

@router.message(AdminStates.waiting_balance_user_id)
async def admin_give_balance_user(message: types.Message, state: FSMContext):
    try:
        target_id = int(message.text)
    except ValueError:
        await message.answer("ID должен состоять только из цифр. Попробуйте снова:")
        return
        
    user = get_user(target_id)
    if not user:
        await message.answer("Пользователь с таким ID не найден в базе.")
        await state.clear()
        return

    await state.update_data(target_id=target_id)
    await message.answer(f"Пользователь найден. Его баланс: {user[2]:.2f}$\nВведите сумму для выдачи:")
    await state.set_state(AdminStates.waiting_balance_amount)

@router.message(AdminStates.waiting_balance_amount)
async def admin_give_balance_amount(message: types.Message, state: FSMContext):
    try:
        decimal_amount = Decimal(message.text.replace(",", ".").strip()).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if not decimal_amount.is_finite() or decimal_amount <= 0 or decimal_amount > Decimal("1000000"):
            await message.answer("Сумма должна быть больше нуля и не больше 1000000$.")
            return
        amount = float(decimal_amount)
    except (InvalidOperation, ValueError, AttributeError):
        await message.answer("Введите число.")
        return

    data = await state.get_data()
    target_id = data["target_id"]
    
    update_balance(target_id, amount)
    updated_user = get_user(target_id)
    
    await message.answer(
        f'{tg_emoji(EMOJI_SUCCESS, "✅")} Баланс пользователя {target_id} пополнен на {amount:.2f}$.\n'
        f"Новый баланс: {updated_user[2]:.2f}$",
        parse_mode="HTML",
        reply_markup=admin_kb()
    )
    await state.clear()

    if bot:
        try:
            await bot.send_message(
                target_id,
                f'{tg_emoji(EMOJI_WALLET, "💰")} Вам зачислен баланс: +{amount:.2f}$!\n'
                f"Текущий баланс: {updated_user[2]:.2f}$",
                parse_mode="HTML",
            )
        except Exception:
            logging.exception("Failed to notify user %s about balance top-up", target_id)

@router.message(F.text == BTN_ADMIN_BROADCAST, StateFilter("*"))
async def broadcast_start(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS: return
    await state.clear()
    await message.answer("Введите текст для рассылки всем пользователям:")
    await state.set_state(AdminStates.waiting_broadcast)

@router.message(AdminStates.waiting_broadcast)
async def broadcast_send(message: types.Message, state: FSMContext):
    await state.clear()
    users = get_all_users()
    await message.answer(
        f'{tg_emoji(EMOJI_SOUND, "📢")} Начинаю фоновую рассылку для {len(users)} пользователей...',
        parse_mode="HTML", reply_markup=admin_kb(),
    )
    if bot:
        task = asyncio.create_task(process_broadcast(bot, message.text, message.from_user.id, users))
        from app.handlers.user import bg_tasks
        bg_tasks.add(task)
        task.add_done_callback(bg_tasks.discard)

async def process_broadcast(bot_instance, text, admin_id, users):
    success, blocked, errors = 0, 0, 0
    for uid in users:
        try:
            await bot_instance.send_message(uid, text)
            success += 1
        except Exception as e:
            if "blocked" in str(e).lower() or "chat not found" in str(e).lower():
                blocked += 1
            else:
                errors += 1
        await asyncio.sleep(0.1)

    report = (
        f'{tg_emoji(EMOJI_SUCCESS, "✅")} <b>Рассылка завершена!</b>\n\n'
        f'{tg_emoji(EMOJI_SOUND, "📨")} Всего: {len(users)}\n'
        f'{tg_emoji(EMOJI_SUCCESS, "✅")} Доставлено: {success}\n'
        f'{tg_emoji(EMOJI_WARN, "🚫")} Блок: {blocked}\n'
        f'{tg_emoji(EMOJI_WARN, "⚠️")} Ошибки: {errors}'
    )
    try:
        await bot_instance.send_message(admin_id, report, parse_mode="HTML")
    except Exception:
        logging.exception("Failed to send broadcast report to admin %s", admin_id)

@router.message(F.text == BTN_ADMIN_TICKETS, StateFilter("*"))
async def list_tickets(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS: return
    await state.clear()
    tickets = get_tickets('open')
    if not tickets:
        await message.answer(
            f'{tg_emoji(EMOJI_WARN, "⚠️")} Нет открытых тикетов.', parse_mode="HTML"
        )
        return
    for t in tickets:
        await message.answer(
            f'{tg_emoji(EMOJI_TICKETS, "🎫")} Тикет #{t[0]}\n'
            f"От: {t[1]}\n"
            f"Сообщение: {html.escape(str(t[2]))}\n"
            f"Дата: {t[5][:16]}",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [inline_button("Ответить", f"reply_{t[0]}", EMOJI_SEARCH)]
            ])
        )

@router.callback_query(F.data.startswith("reply_"))
async def reply_ticket_start(callback: types.CallbackQuery, state: FSMContext):
    try:
        ticket_id = int(callback.data.split("_")[1])
    except (ValueError, IndexError):
        await callback.answer("Некорректный тикет", show_alert=True)
        return
    await state.update_data(ticket_id=ticket_id)
    await callback.message.answer("Введите ответ для пользователя:")
    await state.set_state(AdminStates.waiting_ticket_reply)

@router.message(AdminStates.waiting_ticket_reply)
async def reply_ticket_send(message: types.Message, state: FSMContext):
    data = await state.get_data()
    ticket_id = data["ticket_id"]
    conn = get_db()
    try:
        c = conn.cursor()
        c.execute("SELECT user_id FROM tickets WHERE id = ?", (ticket_id,))
        row = c.fetchone()
    finally:
        conn.close()
    if not row:
        await message.answer(
            f'{tg_emoji(EMOJI_WARN, "⚠️")} Тикет уже не найден.', parse_mode="HTML",
            reply_markup=admin_kb(),
        )
        await state.clear()
        return
    user_id = row[0]
    reply_ticket(ticket_id, message.text)

    if bot:
        try:
            await bot.send_message(
                user_id,
                f'{tg_emoji(EMOJI_SOUND, "📩")} Ответ поддержки:\n\n{html.escape(str(message.text))}',
                parse_mode="HTML",
            )
        except Exception:
            logging.exception("Failed to deliver ticket %s reply to user %s", ticket_id, user_id)
            await message.answer(
                f'{tg_emoji(EMOJI_WARN, "⚠️")} Тикет сохранён, но отправить ответ пользователю не удалось.',
                parse_mode="HTML", reply_markup=admin_kb(),
            )
            await state.clear()
            return
    await message.answer(
        f'{tg_emoji(EMOJI_SUCCESS, "✅")} Ответ отправлен.', parse_mode="HTML",
        reply_markup=admin_kb(),
    )
    await state.clear()

@router.message(F.text == BTN_ADMIN_EXIT, StateFilter("*"))
async def exit_admin(message: types.Message, state: FSMContext):
    await state.clear()
    await send_main_menu(message)