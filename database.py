import aiosqlite
import time
from config import DB_PATH, STARTING_BALANCE

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                balance REAL DEFAULT 1000.0,
                total_pnl REAL DEFAULT 0.0,
                total_trades INTEGER DEFAULT 0,
                winning_trades INTEGER DEFAULT 0,
                losing_trades INTEGER DEFAULT 0,
                biggest_win REAL DEFAULT 0.0,
                biggest_loss REAL DEFAULT 0.0,
                created_at INTEGER DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                chat_id INTEGER,
                coin TEXT,
                direction TEXT,
                leverage INTEGER,
                entry_price REAL,
                amount REAL,
                margin REAL,
                take_profit REAL,
                stop_loss REAL,
                liquidation_price REAL,
                status TEXT DEFAULT 'open',
                opened_at INTEGER,
                closed_at INTEGER,
                close_price REAL,
                pnl REAL DEFAULT 0.0,
                warned_liquidation INTEGER DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                type TEXT,
                amount REAL,
                description TEXT,
                created_at INTEGER
            )
        """)
        await db.commit()

async def get_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            return await cursor.fetchone()

async def create_user(user_id: int, username: str, first_name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username, first_name, balance, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, username, first_name, STARTING_BALANCE, int(time.time()))
        )
        await db.commit()

async def update_user_balance(user_id: int, new_balance: float):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET balance = ? WHERE user_id = ?", (new_balance, user_id))
        await db.commit()

async def update_user_stats(user_id: int, pnl: float, won: bool):
    async with aiosqlite.connect(DB_PATH) as db:
        user = await get_user(user_id)
        if not user:
            return
        new_total_pnl = user["total_pnl"] + pnl
        new_total_trades = user["total_trades"] + 1
        new_winning = user["winning_trades"] + (1 if won else 0)
        new_losing = user["losing_trades"] + (0 if won else 1)
        new_biggest_win = max(user["biggest_win"], pnl) if won else user["biggest_win"]
        new_biggest_loss = min(user["biggest_loss"], pnl) if not won else user["biggest_loss"]
        await db.execute("""
            UPDATE users SET 
                total_pnl = ?, total_trades = ?, winning_trades = ?,
                losing_trades = ?, biggest_win = ?, biggest_loss = ?
            WHERE user_id = ?
        """, (new_total_pnl, new_total_trades, new_winning, new_losing,
              new_biggest_win, new_biggest_loss, user_id))
        await db.commit()

async def add_balance(user_id: int, amount: float, description: str = "Admin grant"):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
        await db.execute(
            "INSERT INTO transactions (user_id, type, amount, description, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, "grant", amount, description, int(time.time()))
        )
        await db.commit()

async def get_all_users():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users ORDER BY total_pnl DESC") as cursor:
            return await cursor.fetchall()

async def open_position(user_id, chat_id, coin, direction, leverage,
                        entry_price, amount, margin, take_profit, stop_loss, liquidation_price):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("""
            INSERT INTO positions (user_id, chat_id, coin, direction, leverage, entry_price,
                amount, margin, take_profit, stop_loss, liquidation_price, status, opened_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?)
        """, (user_id, chat_id, coin, direction, leverage, entry_price,
              amount, margin, take_profit, stop_loss, liquidation_price, int(time.time())))
        await db.commit()
        return cursor.lastrowid

async def get_position(pos_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM positions WHERE id = ?", (pos_id,)) as cursor:
            return await cursor.fetchone()

async def get_user_positions(user_id: int, status: str = "open"):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM positions WHERE user_id = ? AND status = ? ORDER BY opened_at DESC",
            (user_id, status)
        ) as cursor:
            return await cursor.fetchall()

async def get_all_open_positions():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM positions WHERE status = 'open'") as cursor:
            return await cursor.fetchall()

async def close_position(pos_id: int, close_price: float, pnl: float, status: str = "closed"):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            UPDATE positions SET status = ?, close_price = ?, pnl = ?, closed_at = ?
            WHERE id = ?
        """, (status, close_price, pnl, int(time.time()), pos_id))
        await db.commit()

async def mark_liquidation_warned(pos_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE positions SET warned_liquidation = 1 WHERE id = ?", (pos_id,))
        await db.commit()

async def get_global_stats():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT 
                COUNT(*) as total_users,
                SUM(total_trades) as total_trades,
                SUM(winning_trades) as total_wins,
                SUM(losing_trades) as total_losses,
                SUM(total_pnl) as total_pnl_sum,
                MAX(biggest_win) as biggest_win,
                MIN(biggest_loss) as biggest_loss
            FROM users
        """) as cursor:
            return await cursor.fetchone()

async def get_closed_positions_count():
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM positions WHERE status != 'open'") as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0