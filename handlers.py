import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, BufferedInputFile, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from config import COINS, LEVERAGES, OWNER_ID, STARTING_BALANCE
from database import (get_user, create_user, get_user_positions, open_position,
                      close_position, get_position, update_user_balance,
                      update_user_stats, add_balance, get_all_users, get_global_stats)
from prices import get_price, get_all_prices
from keyboards import (main_menu_kb, coins_kb, direction_kb, leverage_kb,
                       position_actions_kb, positions_list_kb, back_to_main_kb,
                       confirm_close_kb, admin_kb)
from pnl_image import generate_pnl_image, generate_position_pnl_image
from price_updater import calc_pnl, calc_pnl_pct
from chart import generate_chart, TIMEFRAMES, BINANCE_SYMBOLS, fetch_candles_coinbase, fetch_candles_binance

logger = logging.getLogger(__name__)
router = Router()

class TradeState(StatesGroup):
    waiting_amount = State()
    waiting_tp = State()
    waiting_sl = State()

class AdminState(StatesGroup):
    waiting_target = State()
    waiting_amount = State()

async def ensure_user(message: Message):
    user = await get_user(message.from_user.id)
    if not user:
        await create_user(
            message.from_user.id,
            message.from_user.username or "",
            message.from_user.first_name or "Трейдер"
        )
        user = await get_user(message.from_user.id)
    return user

def calc_liquidation_price(direction, entry_price, leverage):
    if direction == "LONG":
        return entry_price * (1 - 0.95 / leverage)
    else:
        return entry_price * (1 + 0.95 / leverage)

def pos_detail_kb(pos_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📊 PnL карточка", callback_data=f"pnl:{pos_id}"),
            InlineKeyboardButton(text="🚪 Закрыть", callback_data=f"close_pos:{pos_id}"),
        ],
        [
            InlineKeyboardButton(text="🔄 Обновить", callback_data=f"pos_detail:{pos_id}"),
        ],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="positions")]
    ])

def chart_tf_kb(coin: str, current_tf: str):
    tfs = [
        ("1м", "1m"), ("15м", "15m"), ("30м", "30m"),
        ("1ч", "1h"), ("4ч", "4h"), ("12ч", "12h"),
        ("1д", "1d"), ("1н", "1w"), ("1мес", "1M"),
    ]
    rows = []
    row = []
    for label, tf in tfs:
        text = f"✅ {label}" if tf == current_tf else label
        row.append(InlineKeyboardButton(text=text, callback_data=f"chart:{coin}:{tf}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)

    coins = list(BINANCE_SYMBOLS.keys())
    coin_row = []
    for c in coins:
        text = f"✅ {c}" if c == coin else c
        coin_row.append(InlineKeyboardButton(text=text, callback_data=f"chart:{c}:{current_tf}"))
        if len(coin_row) == 4:
            rows.append(coin_row)
            coin_row = []
    if coin_row:
        rows.append(coin_row)

    rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user = await ensure_user(message)
    name = message.from_user.first_name or "Трейдер"
    text = (
        f"🚀 <b>Добро пожаловать в Futures Demo Bot!</b>\n\n"
        f"👋 Привет, <b>{name}</b>!\n\n"
        f"💎 <b>Что это такое?</b>\n"
        f"Демо-торговля криптофьючерсами на игровые деньги.\n"
        f"Реальные цены, реальные эмоции — без риска!\n\n"
        f"💰 Твой стартовый баланс: <b>${user['balance']:.2f}</b>\n\n"
        f"📊 Доступные монеты:\n"
        + "\n".join([f"  {info['emoji']} <b>{coin}</b> — {info['name']}"
                     for coin, info in COINS.items()])
        + "\n\n⚡️ Выбери действие ниже:"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=main_menu_kb())

@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("🎮 <b>Главное меню</b>", parse_mode="HTML", reply_markup=main_menu_kb())

@router.callback_query(F.data == "main_menu")
async def cb_main_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("🎮 <b>Главное меню</b>", parse_mode="HTML", reply_markup=main_menu_kb())

@router.callback_query(F.data == "trade")
async def cb_trade(call: CallbackQuery):
    user = await get_user(call.from_user.id)
    if not user:
        await create_user(call.from_user.id, call.from_user.username or "", call.from_user.first_name or "")
        user = await get_user(call.from_user.id)
    prices = get_all_prices()
    text = (
        f"📊 <b>Выбери монету для торговли</b>\n\n"
        f"💰 Твой баланс: <b>${user['balance']:.2f}</b>\n\n"
        f"<b>Текущие цены:</b>\n"
    )
    for coin, info in COINS.items():
        price = prices.get(coin, 0)
        text += f"  {info['emoji']} <b>{coin}</b>: ${price:,.4f}\n"
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=coins_kb())

@router.callback_query(F.data.startswith("coin:"))
async def cb_coin(call: CallbackQuery):
    coin = call.data.split(":")[1]
    info = COINS[coin]
    price = get_price(coin)
    text = (
        f"{info['emoji']} <b>{coin} / USDT</b>\n\n"
        f"💵 Текущая цена: <b>${price:,.4f}</b>\n\n"
        f"🎯 Выбери направление:\n\n"
        f"📈 <b>LONG</b> — ставишь на рост\n"
        f"📉 <b>SHORT</b> — ставишь на падение"
    )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=direction_kb(coin))

@router.callback_query(F.data.startswith("dir:"))
async def cb_direction(call: CallbackQuery):
    _, coin, direction = call.data.split(":")
    info = COINS[coin]
    price = get_price(coin)
    dir_emoji = "📈" if direction == "LONG" else "📉"
    text = (
        f"{info['emoji']} <b>{coin}</b> — {dir_emoji} {direction}\n\n"
        f"💵 Цена входа: <b>${price:,.4f}</b>\n\n"
        f"⚡️ <b>Выбери плечо:</b>\n\n"
        f"💡 Чем больше плечо — тем выше прибыль И риск!\n"
        f"  x1 — безопасно\n"
        f"  x10 — рискованно\n"
        f"  x100 — экстрим! 🔥"
    )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=leverage_kb(coin, direction))

@router.callback_query(F.data.startswith("lev:"))
async def cb_leverage(call: CallbackQuery, state: FSMContext):
    parts = call.data.split(":")
    coin = parts[1]
    direction = parts[2]
    leverage = int(parts[3])
    info = COINS[coin]
    price = get_price(coin)
    liq_price = calc_liquidation_price(direction, price, leverage)
    liq_pct = abs((liq_price - price) / price) * 100
    await state.update_data(coin=coin, direction=direction, leverage=leverage,
                             chat_id=call.message.chat.id)
    await state.set_state(TradeState.waiting_amount)
    user = await get_user(call.from_user.id)
    balance = user["balance"] if user else 0
    text = (
        f"{info['emoji']} <b>{coin}</b> | {'📈' if direction == 'LONG' else '📉'} {direction} | ⚡️ x{leverage}\n\n"
        f"💵 Примерная цена входа: <b>${price:,.4f}</b>\n"
        f"💀 Примерная ликвидация: <b>${liq_price:,.4f}</b> ({liq_pct:.1f}%)\n\n"
        f"💰 Твой баланс: <b>${balance:.2f}</b>\n\n"
        f"📝 <b>Введи сумму маржи (в $):</b>\n"
        f"<i>Например: 100 или 50.5</i>\n\n"
        f"⚠️ Не больше баланса!"
    )
    await call.message.edit_text(text, parse_mode="HTML")

@router.message(TradeState.waiting_amount)
async def process_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text.strip().replace(",", "."))
        if amount <= 0:
            raise ValueError
    except:
        await message.answer("❌ Введи корректную сумму! Например: <b>100</b>", parse_mode="HTML")
        return
    user = await get_user(message.from_user.id)
    if not user or user["balance"] < amount:
        await message.answer(
            f"❌ Недостаточно средств!\n💰 Твой баланс: <b>${user['balance'] if user else 0:.2f}</b>",
            parse_mode="HTML"
        )
        return
    data = await state.get_data()
    await state.update_data(amount=amount)
    await state.set_state(TradeState.waiting_tp)
    direction = data["direction"]
    coin = data["coin"]
    leverage = data["leverage"]
    current_price = get_price(coin)
    if direction == "LONG":
        tp_example = f"${current_price * 1.05:,.4f}"
    else:
        tp_example = f"${current_price * 0.95:,.4f}"
    text = (
        f"✅ Маржа: <b>${amount:.2f}</b>\n"
        f"📊 Размер позиции: <b>${amount * leverage:.2f}</b>\n\n"
        f"🎯 <b>Введи тейк профит (цена):</b>\n"
        f"<i>Например: {tp_example}</i>\n\n"
        f"Или напиши <b>0</b> чтобы пропустить"
    )
    await message.answer(text, parse_mode="HTML")

@router.message(TradeState.waiting_tp)
async def process_tp(message: Message, state: FSMContext):
    try:
        tp = float(message.text.strip().replace(",", "."))
        if tp < 0:
            raise ValueError
    except:
        await message.answer("❌ Введи корректную цену! Например: <b>70000</b> или <b>0</b>", parse_mode="HTML")
        return
    await state.update_data(take_profit=tp)
    await state.set_state(TradeState.waiting_sl)
    data = await state.get_data()
    coin = data["coin"]
    direction = data["direction"]
    current_price = get_price(coin)
    if direction == "LONG":
        sl_example = f"${current_price * 0.97:,.4f}"
    else:
        sl_example = f"${current_price * 1.03:,.4f}"
    text = (
        f"🛑 <b>Введи стоп лосс (цена):</b>\n"
        f"<i>Например: {sl_example}</i>\n\n"
        f"Или напиши <b>0</b> чтобы пропустить"
    )
    await message.answer(text, parse_mode="HTML")

@router.message(TradeState.waiting_sl)
async def process_sl(message: Message, state: FSMContext):
    try:
        sl = float(message.text.strip().replace(",", "."))
        if sl < 0:
            raise ValueError
    except:
        await message.answer("❌ Введи корректную цену! Например: <b>63000</b> или <b>0</b>", parse_mode="HTML")
        return
    data = await state.get_data()
    await state.clear()
    coin = data["coin"]
    direction = data["direction"]
    leverage = data["leverage"]
    entry_price = get_price(coin)
    amount = data["amount"]
    take_profit = data.get("take_profit", 0)
    chat_id = data.get("chat_id", message.chat.id)
    liq_price = calc_liquidation_price(direction, entry_price, leverage)
    user = await get_user(message.from_user.id)
    if not user or user["balance"] < amount:
        await message.answer("❌ Недостаточно средств!", parse_mode="HTML")
        return
    await update_user_balance(message.from_user.id, user["balance"] - amount)
    pos_id = await open_position(
        user_id=message.from_user.id,
        chat_id=chat_id,
        coin=coin,
        direction=direction,
        leverage=leverage,
        entry_price=entry_price,
        amount=amount * leverage,
        margin=amount,
        take_profit=take_profit,
        stop_loss=sl,
        liquidation_price=liq_price
    )
    info = COINS[coin]
    liq_pct = abs((liq_price - entry_price) / entry_price) * 100
    tp_str = f"${take_profit:,.4f}" if take_profit > 0 else "❌ Не задан"
    sl_str = f"${sl:,.4f}" if sl > 0 else "❌ Не задан"
    text = (
        f"✅ <b>ПОЗИЦИЯ ОТКРЫТА!</b> #{pos_id}\n\n"
        f"{info['emoji']} <b>{coin}/USDT</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"{'📈' if direction == 'LONG' else '📉'} Направление: <b>{direction}</b>\n"
        f"⚡️ Плечо: <b>x{leverage}</b>\n"
        f"📥 Цена входа: <b>${entry_price:,.4f}</b>\n"
        f"💰 Маржа: <b>${amount:.2f}</b>\n"
        f"📊 Размер: <b>${amount * leverage:.2f}</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"🎯 Тейк профит: <b>{tp_str}</b>\n"
        f"🛑 Стоп лосс: <b>{sl_str}</b>\n"
        f"💀 Ликвидация: <b>${liq_price:,.4f}</b> ({liq_pct:.1f}%)\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"💳 Баланс: <b>${user['balance'] - amount:.2f}</b>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=pos_detail_kb(pos_id))

@router.callback_query(F.data == "positions")
async def cb_positions(call: CallbackQuery):
    positions = await get_user_positions(call.from_user.id)
    if not positions:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📊 Торговать", callback_data="trade")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]
        ])
        await call.message.edit_text(
            "📭 <b>У тебя нет открытых позиций</b>\n\nНажми 📊 Торговать чтобы открыть первую!",
            parse_mode="HTML", reply_markup=kb
        )
        return
    prices = get_all_prices()
    text = f"💼 <b>Твои открытые позиции ({len(positions)}):</b>\n\n"
    for pos in positions:
        coin = pos["coin"]
        current_price = prices.get(coin, 0)
        pnl = calc_pnl(pos["direction"], pos["entry_price"], current_price,
                        pos["amount"], pos["leverage"])
        pnl_pct = calc_pnl_pct(pnl, pos["margin"])
        pnl_str = f"+${pnl:.2f}" if pnl >= 0 else f"-${abs(pnl):.2f}"
        pnl_pct_str = f"+{pnl_pct:.2f}%" if pnl_pct >= 0 else f"{pnl_pct:.2f}%"
        emoji_pnl = "🟢" if pnl >= 0 else "🔴"
        info = COINS.get(coin, {})
        dir_icon = "📈" if pos["direction"] == "LONG" else "📉"
        text += (
            f"{info.get('emoji','🪙')} <b>{coin}</b> {dir_icon} x{pos['leverage']}\n"
            f"  💵 ${pos['entry_price']:,.4f} → ${current_price:,.4f}\n"
            f"  {emoji_pnl} PnL: <b>{pnl_str} ({pnl_pct_str})</b>\n\n"
        )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=positions_list_kb(positions))

@router.callback_query(F.data.startswith("pos_detail:"))
async def cb_pos_detail(call: CallbackQuery):
    pos_id = int(call.data.split(":")[1])
    pos = await get_position(pos_id)
    if not pos or pos["user_id"] != call.from_user.id:
        await call.answer("❌ Позиция не найдена", show_alert=True)
        return
    if pos["status"] != "open":
        await call.answer("❌ Позиция уже закрыта", show_alert=True)
        return
    coin = pos["coin"]
    current_price = get_price(coin)
    pnl = calc_pnl(pos["direction"], pos["entry_price"], current_price,
                    pos["amount"], pos["leverage"])
    pnl_pct = calc_pnl_pct(pnl, pos["margin"])
    info = COINS.get(coin, {})
    pnl_str = f"+${pnl:.2f}" if pnl >= 0 else f"-${abs(pnl):.2f}"
    pnl_pct_str = f"+{pnl_pct:.2f}%" if pnl_pct >= 0 else f"{pnl_pct:.2f}%"
    emoji_pnl = "🟢" if pnl >= 0 else "🔴"
    tp_str = f"${pos['take_profit']:,.4f}" if pos['take_profit'] > 0 else "❌"
    sl_str = f"${pos['stop_loss']:,.4f}" if pos['stop_loss'] > 0 else "❌"
    text = (
        f"📊 <b>Позиция #{pos_id}</b>\n\n"
        f"{info.get('emoji','🪙')} <b>{coin}/USDT</b> | {'📈' if pos['direction'] == 'LONG' else '📉'} {pos['direction']} | ⚡️ x{pos['leverage']}\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"📥 Вход: <b>${pos['entry_price']:,.4f}</b>\n"
        f"📍 Текущая: <b>${current_price:,.4f}</b>\n"
        f"💀 Ликвидация: <b>${pos['liquidation_price']:,.4f}</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"🎯 ТП: <b>{tp_str}</b>\n"
        f"🛑 СЛ: <b>{sl_str}</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"💰 Маржа: <b>${pos['margin']:.2f}</b>\n"
        f"📊 Размер: <b>${pos['amount']:.2f}</b>\n"
        f"{emoji_pnl} PnL: <b>{pnl_str} ({pnl_pct_str})</b>"
    )
    await call.answer("🔄 Обновлено!")
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=pos_detail_kb(pos_id))

@router.callback_query(F.data.startswith("pnl:"))
async def cb_pnl(call: CallbackQuery):
    pos_id = int(call.data.split(":")[1])
    pos = await get_position(pos_id)
    if not pos or pos["user_id"] != call.from_user.id:
        await call.answer("❌ Позиция не найдена", show_alert=True)
        return
    if pos["status"] != "open":
        await call.answer("❌ Позиция закрыта", show_alert=True)
        return
    await call.answer("⏳ Генерирую PnL карточку...")
    coin = pos["coin"]
    current_price = get_price(coin)
    pnl = calc_pnl(pos["direction"], pos["entry_price"], current_price,
                    pos["amount"], pos["leverage"])
    pnl_pct = calc_pnl_pct(pnl, pos["margin"])
    try:
        img_bytes = await generate_position_pnl_image(
            coin, pos["direction"], pos["leverage"],
            pos["entry_price"], current_price, pnl, pnl_pct, pos["margin"]
        )
        pnl_str = f"+${pnl:.2f}" if pnl >= 0 else f"-${abs(pnl):.2f}"
        caption = (
            f"📊 <b>PnL карточка — {coin} {'📈' if pos['direction'] == 'LONG' else '📉'} x{pos['leverage']}</b>\n"
            f"Текущий PnL: <b>{pnl_str}</b>"
        )
        await call.message.answer_photo(
            photo=BufferedInputFile(img_bytes, filename="pnl.png"),
            caption=caption, parse_mode="HTML",
            reply_markup=pos_detail_kb(pos_id)
        )
    except Exception as e:
        logger.error(f"PnL image error: {e}")
        await call.answer("❌ Ошибка генерации картинки", show_alert=True)

@router.callback_query(F.data.startswith("close_pos:"))
async def cb_close_pos(call: CallbackQuery):
    pos_id = int(call.data.split(":")[1])
    pos = await get_position(pos_id)
    if not pos or pos["status"] != "open":
        await call.answer("❌ Позиция уже закрыта", show_alert=True)
        return
    if pos["user_id"] != call.from_user.id:
        await call.answer("❌ Это не твоя позиция!", show_alert=True)
        return
    coin = pos["coin"]
    current_price = get_price(coin)
    pnl = calc_pnl(pos["direction"], pos["entry_price"], current_price,
                    pos["amount"], pos["leverage"])
    pnl_pct = calc_pnl_pct(pnl, pos["margin"])
    pnl_str = f"+${pnl:.2f}" if pnl >= 0 else f"-${abs(pnl):.2f}"
    text = (
        f"❓ <b>Закрыть позицию #{pos_id}?</b>\n\n"
        f"🪙 {coin} | {pos['direction']} x{pos['leverage']}\n"
        f"💵 Текущая цена: <b>${current_price:,.4f}</b>\n"
        f"📊 PnL при закрытии: <b>{pnl_str} ({pnl_pct:.2f}%)</b>\n\n"
        f"⚠️ Это действие нельзя отменить!"
    )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=confirm_close_kb(pos_id))

@router.callback_query(F.data.startswith("confirm_close:"))
async def cb_confirm_close(call: CallbackQuery):
    pos_id = int(call.data.split(":")[1])
    pos = await get_position(pos_id)
    if not pos or pos["status"] != "open":
        await call.answer("❌ Позиция уже закрыта", show_alert=True)
        return
    if pos["user_id"] != call.from_user.id:
        await call.answer("❌ Это не твоя позиция!", show_alert=True)
        return
    coin = pos["coin"]
    current_price = get_price(coin)
    pnl = calc_pnl(pos["direction"], pos["entry_price"], current_price,
                    pos["amount"], pos["leverage"])
    pnl_pct = calc_pnl_pct(pnl, pos["margin"])
    margin = pos["margin"]
    await close_position(pos_id, current_price, pnl, "closed")
    user = await get_user(call.from_user.id)
    new_balance = max(0, user["balance"] + margin + pnl)
    await update_user_balance(call.from_user.id, new_balance)
    await update_user_stats(call.from_user.id, pnl, pnl > 0)
    try:
        img_bytes = await generate_pnl_image(
            coin, pos["direction"], pos["leverage"],
            pos["entry_price"], current_price, pnl, pnl_pct, margin
        )
        pnl_str = f"+${pnl:.2f}" if pnl >= 0 else f"-${abs(pnl):.2f}"
        caption = (
            f"✅ <b>ПОЗИЦИЯ ЗАКРЫТА #{pos_id}</b>\n\n"
            f"🪙 {coin} {'📈' if pos['direction'] == 'LONG' else '📉'} x{pos['leverage']}\n"
            f"📥 Вход: <b>${pos['entry_price']:,.4f}</b>\n"
            f"📤 Выход: <b>${current_price:,.4f}</b>\n"
            f"{'🟢' if pnl >= 0 else '🔴'} PnL: <b>{pnl_str} ({pnl_pct:.2f}%)</b>\n"
            f"💳 Новый баланс: <b>${new_balance:.2f}</b>"
        )
        await call.message.answer_photo(
            photo=BufferedInputFile(img_bytes, filename="pnl.png"),
            caption=caption, parse_mode="HTML", reply_markup=main_menu_kb()
        )
        await call.message.delete()
    except Exception as e:
        logger.error(f"Close error: {e}")
        await call.message.edit_text(f"✅ Позиция #{pos_id} закрыта.", reply_markup=main_menu_kb())

@router.callback_query(F.data == "balance")
async def cb_balance(call: CallbackQuery):
    user = await get_user(call.from_user.id)
    if not user:
        await create_user(call.from_user.id, call.from_user.username or "", call.from_user.first_name or "")
        user = await get_user(call.from_user.id)
    open_positions = await get_user_positions(call.from_user.id)
    locked_margin = sum(p["margin"] for p in open_positions)
    text = (
        f"💰 <b>Твой баланс</b>\n\n"
        f"💵 Свободный баланс: <b>${user['balance']:.2f}</b>\n"
        f"🔒 Заблокировано: <b>${locked_margin:.2f}</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"📊 Всего сделок: <b>{user['total_trades']}</b>\n"
        f"🟢 Прибыльных: <b>{user['winning_trades']}</b>\n"
        f"🔴 Убыточных: <b>{user['losing_trades']}</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"📈 Общий PnL: <b>{'+'if user['total_pnl']>=0 else ''}${user['total_pnl']:.2f}</b>\n"
        f"🏆 Лучшая сделка: <b>+${user['biggest_win']:.2f}</b>\n"
        f"💀 Худшая сделка: <b>${user['biggest_loss']:.2f}</b>"
    )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=back_to_main_kb())

@router.callback_query(F.data == "market")
async def cb_market(call: CallbackQuery):
    prices = get_all_prices()
    text = "📈 <b>Рынок — Live цены</b>\n\n"
    for coin, info in COINS.items():
        price = prices.get(coin, 0)
        text += f"{info['emoji']} <b>{coin}/USDT</b>: <code>${price:,.4f}</code>\n"
    text += "\n⏱ Обновляется каждые 5 секунд"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="market")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]
    ])
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb)

@router.callback_query(F.data == "history")
async def cb_history(call: CallbackQuery):
    closed = await get_user_positions(call.from_user.id, status="closed")
    liquidated = await get_user_positions(call.from_user.id, status="liquidated")
    all_closed = list(closed) + list(liquidated)
    all_closed.sort(key=lambda x: x["closed_at"] or 0, reverse=True)
    if not all_closed:
        await call.message.edit_text(
            "📭 <b>История пуста</b>\n\nУ тебя пока нет закрытых сделок.",
            parse_mode="HTML", reply_markup=back_to_main_kb()
        )
        return
    text = f"📉 <b>История сделок</b> (последние {min(10, len(all_closed))})\n\n"
    for pos in all_closed[:10]:
        coin = pos["coin"]
        info = COINS.get(coin, {})
        dir_icon = "📈" if pos["direction"] == "LONG" else "📉"
        pnl = pos["pnl"] or 0
        pnl_str = f"+${pnl:.2f}" if pnl >= 0 else f"-${abs(pnl):.2f}"
        emoji_pnl = "🟢" if pnl >= 0 else "🔴" if pos["status"] == "closed" else "💥"
        status_str = "ЛИКВИДАЦИЯ" if pos["status"] == "liquidated" else "Закрыта"
        text += (
            f"{info.get('emoji','🪙')} <b>{coin}</b> {dir_icon} x{pos['leverage']} | {emoji_pnl} <b>{pnl_str}</b>\n"
            f"  {pos['entry_price']:,.4f} → {pos['close_price']:,.4f} | {status_str}\n\n"
        )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=back_to_main_kb())

@router.callback_query(F.data == "stats")
async def cb_stats(call: CallbackQuery):
    global_stats = await get_global_stats()
    users = await get_all_users()
    text = "🏆 <b>Общая статистика бота</b>\n\n"
    if global_stats:
        text += (
            f"👥 Трейдеров: <b>{global_stats['total_users']}</b>\n"
            f"📊 Всего сделок: <b>{global_stats['total_trades'] or 0}</b>\n"
            f"🟢 Прибыльных: <b>{global_stats['total_wins'] or 0}</b>\n"
            f"🔴 Убыточных: <b>{global_stats['total_losses'] or 0}</b>\n"
            f"📈 Суммарный PnL: <b>{'+'if (global_stats['total_pnl_sum'] or 0)>=0 else ''}${(global_stats['total_pnl_sum'] or 0):.2f}</b>\n"
            f"🏅 Лучшая сделка: <b>+${global_stats['biggest_win'] or 0:.2f}</b>\n"
            f"💀 Худшая сделка: <b>${global_stats['biggest_loss'] or 0:.2f}</b>\n\n"
        )
    text += "🎖 <b>Топ трейдеры:</b>\n\n"
    for i, user in enumerate(users[:10], 1):
        medal = ["🥇", "🥈", "🥉"][i-1] if i <= 3 else f"{i}."
        name = user["first_name"] or user["username"] or "Аноним"
        pnl = user["total_pnl"] or 0
        balance = user["balance"] or 0
        trades = user["total_trades"] or 0
        wins = user["winning_trades"] or 0
        losses = user["losing_trades"] or 0
        pnl_str = f"+${pnl:.2f}" if pnl >= 0 else f"-${abs(pnl):.2f}"
        pnl_emoji = "🟢" if pnl >= 0 else "🔴"
        text += (
            f"{medal} <b>{name}</b>\n"
            f"   💰 Баланс: <b>${balance:.2f}</b>\n"
            f"   {pnl_emoji} PnL: <b>{pnl_str}</b>\n"
            f"   📊 Сделок: <b>{trades}</b> (🟢{wins} / 🔴{losses})\n\n"
        )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=back_to_main_kb())

@router.callback_query(F.data == "help")
async def cb_help(call: CallbackQuery):
    text = (
        "❓ <b>Как пользоваться ботом</b>\n\n"
        "🎮 Это <b>демо-торговля</b> на игровые деньги.\n"
        "Реальные цены с CoinGecko в реальном времени!\n\n"
        "📖 <b>Основы:</b>\n"
        "• <b>LONG</b> — прибыль если цена растёт\n"
        "• <b>SHORT</b> — прибыль если цена падает\n"
        "• <b>Плечо</b> — умножает прибыль И убыток\n"
        "• <b>Маржа</b> — сумма которую ты рискуешь\n\n"
        "🎯 <b>Тейк профит</b> — автозакрытие в прибыли\n"
        "🛑 <b>Стоп лосс</b> — автозакрытие в убытке\n"
        "💀 <b>Ликвидация</b> — потеря всей маржи\n\n"
        "⚡️ <b>Пример:</b>\n"
        "Маржа $100 + плечо x10 = позиция $1000\n"
        "Цена выросла 1% → прибыль $10 (10%)\n"
        "Цена упала 10% → ликвидация!\n\n"
        "💡 <b>Команды:</b>\n"
        "/start — главное меню\n"
        "/menu — главное меню\n"
        "/stats — статистика чата\n"
        "/fc BTC 1h — график свечей"
    )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=back_to_main_kb())

@router.message(Command("stats"))
async def cmd_stats(message: Message):
    global_stats = await get_global_stats()
    users = await get_all_users()
    text = "🏆 <b>Статистика чата</b>\n\n"
    if global_stats:
        total = (global_stats['total_wins'] or 0) + (global_stats['total_losses'] or 0)
        wr = ((global_stats['total_wins'] or 0) / total * 100) if total > 0 else 0
        text += (
            f"👥 Участников: <b>{global_stats['total_users']}</b>\n"
            f"📊 Сделок закрыто: <b>{global_stats['total_trades'] or 0}</b>\n"
            f"✅ Винрейт: <b>{wr:.1f}%</b>\n"
            f"💰 Суммарный PnL: <b>{'+'if (global_stats['total_pnl_sum'] or 0)>=0 else ''}${(global_stats['total_pnl_sum'] or 0):.2f}</b>\n\n"
        )
    text += "🎖 <b>Топ-10 трейдеров:</b>\n\n"
    for i, user in enumerate(users[:10], 1):
        medal = ["🥇", "🥈", "🥉"][i-1] if i <= 3 else f"<b>{i}.</b>"
        name = user["first_name"] or user["username"] or "Аноним"
        pnl = user["total_pnl"] or 0
        balance = user["balance"] or 0
        trades = user["total_trades"] or 0
        wins = user["winning_trades"] or 0
        losses = user["losing_trades"] or 0
        pnl_str = f"+${pnl:.2f}" if pnl >= 0 else f"-${abs(pnl):.2f}"
        pnl_emoji = "🟢" if pnl >= 0 else "🔴"
        text += (
            f"{medal} <b>{name}</b>\n"
            f"   💰 Баланс: <b>${balance:.2f}</b>\n"
            f"   {pnl_emoji} PnL: <b>{pnl_str}</b>\n"
            f"   📊 Сделок: <b>{trades}</b> (🟢{wins} / 🔴{losses})\n\n"
        )
    await message.answer(text, parse_mode="HTML", reply_markup=back_to_main_kb())

@router.message(Command("fc"))
async def cmd_fc(message: Message):
    parts = message.text.strip().split()
    coin = parts[1].upper() if len(parts) > 1 else "BTC"
    tf   = parts[2].lower() if len(parts) > 2 else "1h"

    if coin not in BINANCE_SYMBOLS:
        await message.answer(
            f"❌ Монета <b>{coin}</b> не найдена!\n"
            f"Доступны: {', '.join(BINANCE_SYMBOLS.keys())}",
            parse_mode="HTML"
        )
        return

    if tf not in TIMEFRAMES:
        await message.answer(
            f"❌ Тайм-фрейм <b>{tf}</b> не найден!\n"
            f"Доступны: 1m 15m 30m 1h 4h 12h 1d 1w 1M",
            parse_mode="HTML"
        )
        return

    msg = await message.answer("⏳ Загружаю график...")

    try:
        cb = await fetch_candles_coinbase(coin, tf)
        bn = await fetch_candles_binance(coin, tf)

        if not cb and not bn:
            await msg.edit_text(
                f"❌ Оба API недоступны!\n"
                f"Coinbase: 0 свечей\n"
                f"Binance: 0 свечей",
                parse_mode="HTML"
            )
            return

        img = await generate_chart(coin, tf)
        if not img:
            await msg.edit_text("❌ Не удалось построить график.")
            return

        await msg.delete()
        await message.answer_photo(
            photo=BufferedInputFile(img, filename="chart.png"),
            caption=f"📊 <b>{coin}/USDT</b> — {TIMEFRAMES[tf]['label']}",
            parse_mode="HTML",
            reply_markup=chart_tf_kb(coin, tf)
        )
    except Exception as e:
        await msg.edit_text(f"❌ Ошибка: <code>{e}</code>", parse_mode="HTML")

@router.callback_query(F.data.startswith("chart:"))
async def cb_chart(call: CallbackQuery):
    _, coin, tf = call.data.split(":")
    await call.answer("⏳ Загружаю...")
    try:
        img = await generate_chart(coin, tf)
        if not img:
            await call.answer("❌ Ошибка загрузки данных", show_alert=True)
            return
        await call.message.delete()
        await call.message.answer_photo(
            photo=BufferedInputFile(img, filename="chart.png"),
            caption=f"📊 <b>{coin}/USDT</b> — {TIMEFRAMES[tf]['label']}",
            parse_mode="HTML",
            reply_markup=chart_tf_kb(coin, tf)
        )
    except Exception as e:
        await call.answer(f"❌ Ошибка: {e}", show_alert=True)

@router.message(Command("admin"))
async def cmd_admin(message: Message):
    if message.from_user.id != OWNER_ID:
        await message.answer("❌ Нет доступа")
        return
    text = (
        "👑 <b>Панель администратора</b>\n\n"
        "Ты можешь выдавать игровые деньги\n"
        "себе и любым участникам без ограничений!"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=admin_kb())

@router.callback_query(F.data == "admin_give")
async def cb_admin_give(call: CallbackQuery, state: FSMContext):
    if call.from_user.id != OWNER_ID:
        await call.answer("❌ Нет доступа", show_alert=True)
        return
    await state.set_state(AdminState.waiting_target)
    await call.message.edit_text(
        "👑 <b>Выдача денег</b>\n\n"
        "Введи Telegram ID получателя\n"
        "(или напиши <b>me</b> для себя):",
        parse_mode="HTML"
    )

@router.message(AdminState.waiting_target)
async def admin_target(message: Message, state: FSMContext):
    if message.from_user.id != OWNER_ID:
        await state.clear()
        return
    text = message.text.strip()
    if text.lower() == "me":
        target_id = message.from_user.id
    else:
        try:
            target_id = int(text)
        except:
            await message.answer("❌ Неверный ID. Введи числовой ID или 'me'")
            return
    user = await get_user(target_id)
    if not user:
        await message.answer(f"❌ Пользователь {target_id} не найден в боте")
        return
    await state.update_data(target_id=target_id)
    await state.set_state(AdminState.waiting_amount)
    name = user["first_name"] or user["username"] or "Неизвестный"
    await message.answer(
        f"✅ Получатель: <b>{name}</b> (ID: {target_id})\n"
        f"💰 Текущий баланс: <b>${user['balance']:.2f}</b>\n\n"
        f"Введи сумму для выдачи:",
        parse_mode="HTML"
    )

@router.message(AdminState.waiting_amount)
async def admin_amount(message: Message, state: FSMContext):
    if message.from_user.id != OWNER_ID:
        await state.clear()
        return
    try:
        amount = float(message.text.strip().replace(",", "."))
    except:
        await message.answer("❌ Неверная сумма")
        return
    data = await state.get_data()
    target_id = data["target_id"]
    await state.clear()
    await add_balance(target_id, amount, f"Admin grant from {message.from_user.id}")
    user = await get_user(target_id)
    name = user["first_name"] or user["username"] or "Неизвестный"
    sign = "+" if amount >= 0 else ""
    await message.answer(
        f"✅ <b>Выдача успешна!</b>\n\n"
        f"👤 Получатель: <b>{name}</b>\n"
        f"💵 Сумма: <b>{sign}${amount:.2f}</b>\n"
        f"💰 Новый баланс: <b>${user['balance']:.2f}</b>",
        parse_mode="HTML", reply_markup=admin_kb()
    )