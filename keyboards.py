from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from config import COINS, LEVERAGES

def main_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📊 Торговать", callback_data="trade"),
            InlineKeyboardButton(text="💼 Позиции", callback_data="positions"),
        ],
        [
            InlineKeyboardButton(text="📈 Рынок", callback_data="market"),
            InlineKeyboardButton(text="💰 Баланс", callback_data="balance"),
        ],
        [
            InlineKeyboardButton(text="📉 История", callback_data="history"),
            InlineKeyboardButton(text="🏆 Статистика", callback_data="stats"),
        ],
        [
            InlineKeyboardButton(text="❓ Помощь", callback_data="help"),
        ]
    ])

def coins_kb():
    rows = []
    items = list(COINS.items())
    for i in range(0, len(items), 2):
        row = []
        for coin, info in items[i:i+2]:
            row.append(InlineKeyboardButton(
                text=f"{info['emoji']} {coin}",
                callback_data=f"coin:{coin}"
            ))
        rows.append(row)
    rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def direction_kb(coin):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📈 LONG (Лонг)", callback_data=f"dir:{coin}:LONG"),
            InlineKeyboardButton(text="📉 SHORT (Шорт)", callback_data=f"dir:{coin}:SHORT"),
        ],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="trade")]
    ])

def leverage_kb(coin, direction):
    rows = []
    row = []
    for lev in LEVERAGES:
        row.append(InlineKeyboardButton(
            text=f"x{lev}",
            callback_data=f"lev:{coin}:{direction}:{lev}"
        ))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data=f"coin:{coin}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def position_actions_kb(pos_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📊 PnL карточка", callback_data=f"pnl:{pos_id}"),
            InlineKeyboardButton(text="🚪 Закрыть", callback_data=f"close_pos:{pos_id}"),
        ],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="positions")]
    ])

def positions_list_kb(positions):
    rows = []
    for pos in positions:
        coin = pos["coin"]
        direction = pos["direction"]
        leverage = pos["leverage"]
        emoji = COINS.get(coin, {}).get("emoji", "🪙")
        dir_icon = "📈" if direction == "LONG" else "📉"
        rows.append([InlineKeyboardButton(
            text=f"{dir_icon} {emoji}{coin} x{leverage}",
            callback_data=f"pos_detail:{pos['id']}"
        )])
    rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def back_to_main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Главное меню", callback_data="main_menu")]
    ])

def confirm_close_kb(pos_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да, закрыть", callback_data=f"confirm_close:{pos_id}"),
            InlineKeyboardButton(text="❌ Отмена", callback_data=f"pos_detail:{pos_id}"),
        ]
    ])

def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💵 Выдать деньги", callback_data="admin_give")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="main_menu")]
    ])