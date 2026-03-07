import asyncio
import logging
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile

from prices import update_prices, get_price
from database import (get_all_open_positions, close_position, update_user_balance,
                      update_user_stats, get_user, mark_liquidation_warned)
from config import PRICE_UPDATE_INTERVAL, LIQUIDATION_WARNING

logger = logging.getLogger(__name__)

async def price_updater_task(bot: Bot):
    await update_prices()
    await asyncio.sleep(2)
    while True:
        try:
            await update_prices()
            await check_positions(bot)
        except Exception as e:
            logger.error(f"Price updater error: {e}")
        await asyncio.sleep(PRICE_UPDATE_INTERVAL)

def calc_pnl(direction, entry_price, current_price, amount, leverage):
    """amount = маржа × плечо (размер позиции)"""
    if direction == "LONG":
        pnl_pct = (current_price - entry_price) / entry_price
    else:
        pnl_pct = (entry_price - current_price) / entry_price
    return pnl_pct * amount

def calc_pnl_pct(pnl, margin):
    """Процент прибыли/убытка относительно маржи"""
    if margin <= 0:
        return 0
    return (pnl / margin) * 100

def calc_margin_loss_pct(direction, entry_price, current_price, leverage):
    if direction == "LONG":
        pnl_pct = (current_price - entry_price) / entry_price
    else:
        pnl_pct = (entry_price - current_price) / entry_price
    return -pnl_pct * leverage

async def check_positions(bot: Bot):
    positions = await get_all_open_positions()
    for pos in positions:
        pos_id = pos["id"]
        user_id = pos["user_id"]
        chat_id = pos["chat_id"]
        coin = pos["coin"]
        direction = pos["direction"]
        leverage = pos["leverage"]
        entry_price = pos["entry_price"]
        amount = pos["amount"]
        margin = pos["margin"]
        take_profit = pos["take_profit"]
        stop_loss = pos["stop_loss"]
        liquidation_price = pos["liquidation_price"]

        current_price = get_price(coin)
        if current_price <= 0:
            continue

        pnl = calc_pnl(direction, entry_price, current_price, amount, leverage)
        margin_loss = calc_margin_loss_pct(direction, entry_price, current_price, leverage)

        if take_profit and take_profit > 0:
            if direction == "LONG" and current_price >= take_profit:
                await execute_close(bot, pos_id, user_id, chat_id, coin, direction,
                                    entry_price, current_price, amount, leverage, margin, pnl, "take_profit")
                continue
            elif direction == "SHORT" and current_price <= take_profit:
                await execute_close(bot, pos_id, user_id, chat_id, coin, direction,
                                    entry_price, current_price, amount, leverage, margin, pnl, "take_profit")
                continue

        if stop_loss and stop_loss > 0:
            if direction == "LONG" and current_price <= stop_loss:
                await execute_close(bot, pos_id, user_id, chat_id, coin, direction,
                                    entry_price, current_price, amount, leverage, margin, pnl, "stop_loss")
                continue
            elif direction == "SHORT" and current_price >= stop_loss:
                await execute_close(bot, pos_id, user_id, chat_id, coin, direction,
                                    entry_price, current_price, amount, leverage, margin, pnl, "stop_loss")
                continue

        if direction == "LONG" and current_price <= liquidation_price:
            await execute_liquidation(bot, pos_id, user_id, chat_id, coin, direction,
                                      entry_price, current_price, amount, leverage, margin)
            continue
        elif direction == "SHORT" and current_price >= liquidation_price:
            await execute_liquidation(bot, pos_id, user_id, chat_id, coin, direction,
                                      entry_price, current_price, amount, leverage, margin)
            continue

        if margin_loss >= LIQUIDATION_WARNING and not pos["warned_liquidation"]:
            await send_liquidation_warning(bot, pos_id, user_id, chat_id, coin,
                                           direction, current_price, liquidation_price, margin_loss, pnl)

async def execute_close(bot, pos_id, user_id, chat_id, coin, direction,
                        entry_price, close_price, amount, leverage, margin, pnl, reason):
    await close_position(pos_id, close_price, pnl, "closed")
    user = await get_user(user_id)
    if user:
        new_balance = max(0, user["balance"] + margin + pnl)
        await update_user_balance(user_id, new_balance)
        await update_user_stats(user_id, pnl, pnl > 0)
    else:
        new_balance = 0

    from config import COINS
    emoji = COINS.get(coin, {}).get("emoji", "🪙")
    pnl_pct = calc_pnl_pct(pnl, margin)
    pnl_str = f"+${pnl:.2f}" if pnl >= 0 else f"-${abs(pnl):.2f}"
    pnl_pct_str = f"+{pnl_pct:.2f}%" if pnl_pct >= 0 else f"{pnl_pct:.2f}%"
    color_emoji = "🟢" if pnl >= 0 else "🔴"
    dir_emoji = "📈" if direction == "LONG" else "📉"
    header = "🎯 <b>ТЕЙК ПРОФИТ ДОСТИГНУТ!</b>" if reason == "take_profit" else "🛑 <b>СТОП ЛОСС СРАБОТАЛ</b>"

    text = (
        f"{header}\n\n"
        f"<a href='tg://user?id={user_id}'>👤 Трейдер</a>\n\n"
        f"{dir_emoji} {coin} {emoji} | {direction} x{leverage}\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"📥 Вход: <b>${entry_price:,.4f}</b>\n"
        f"📤 Закрытие: <b>${close_price:,.4f}</b>\n"
        f"💰 PnL: <b>{color_emoji} {pnl_str} ({pnl_pct_str})</b>\n"
        f"💼 Маржа: <b>${margin:.2f}</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"💳 Новый баланс: <b>${new_balance:.2f}</b>"
    )
    try:
        from pnl_image import generate_pnl_image
        pnl_img = await generate_pnl_image(coin, direction, leverage,
                                            entry_price, close_price, pnl, pnl_pct, margin)
        await bot.send_photo(chat_id, photo=BufferedInputFile(pnl_img, filename="pnl.png"),
                             caption=text, parse_mode="HTML")
    except Exception as e:
        logger.error(f"Send close notification error: {e}")
        await bot.send_message(chat_id, text, parse_mode="HTML")

async def execute_liquidation(bot, pos_id, user_id, chat_id, coin, direction,
                               entry_price, current_price, amount, leverage, margin):
    pnl = -margin
    await close_position(pos_id, current_price, pnl, "liquidated")
    user = await get_user(user_id)
    if user:
        await update_user_stats(user_id, pnl, False)

    from config import COINS
    emoji = COINS.get(coin, {}).get("emoji", "🪙")
    dir_emoji = "📈" if direction == "LONG" else "📉"

    text = (
        f"💥 <b>ЛИКВИДАЦИЯ!</b> 💥\n\n"
        f"<a href='tg://user?id={user_id}'>👤 Трейдер</a> — твоя позиция была ликвидирована!\n\n"
        f"{dir_emoji} {coin} {emoji} | {direction} x{leverage}\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"📥 Вход: <b>${entry_price:,.4f}</b>\n"
        f"💀 Цена ликвидации: <b>${current_price:,.4f}</b>\n"
        f"💸 Потеряно: <b>-${margin:.2f}</b> (вся маржа)\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"😭 <i>Маржа сгорела дотла. RIP позиция.</i>"
    )
    try:
        await bot.send_message(chat_id, text, parse_mode="HTML")
    except Exception as e:
        logger.error(f"Liquidation notification error: {e}")

async def send_liquidation_warning(bot, pos_id, user_id, chat_id, coin,
                                    direction, current_price, liquidation_price, margin_loss, pnl):
    await mark_liquidation_warned(pos_id)
    from config import COINS
    emoji = COINS.get(coin, {}).get("emoji", "🪙")
    pct_to_liq = abs((liquidation_price - current_price) / current_price) * 100

    text = (
        f"⚠️ <b>ВНИМАНИЕ! ОПАСНОСТЬ ЛИКВИДАЦИИ!</b> ⚠️\n\n"
        f"<a href='tg://user?id={user_id}'>👤</a> Твоя позиция приближается к ликвидации!\n\n"
        f"🪙 {coin} {emoji} | {direction}\n"
        f"📍 Текущая цена: <b>${current_price:,.4f}</b>\n"
        f"💀 Цена ликвидации: <b>${liquidation_price:,.4f}</b>\n"
        f"📏 Осталось: <b>{pct_to_liq:.2f}%</b> до ликвидации\n"
        f"📉 Потеря маржи: <b>{margin_loss*100:.1f}%</b>\n\n"
        f"💡 <i>Добавь маржу или закрой позицию!</i>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🚪 Закрыть позицию", callback_data=f"close_pos:{pos_id}")
    ]])
    try:
        await bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=kb)
    except Exception as e:
        logger.error(f"Warning notification error: {e}")