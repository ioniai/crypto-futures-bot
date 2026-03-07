import os

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = int(os.environ.get("OWNER_ID", "0"))

if not BOT_TOKEN:
    raise ValueError("❌ Не задан BOT_TOKEN! Добавь его в Variables на Railway.")
if not OWNER_ID:
    raise ValueError("❌ Не задан OWNER_ID! Добавь его в Variables на Railway.")

STARTING_BALANCE = 1000.0

COINS = {
    "BTC": {"name": "Bitcoin", "emoji": "₿", "symbol": "BTCUSDT"},
    "ETH": {"name": "Ethereum", "emoji": "⟠", "symbol": "ETHUSDT"},
    "SOL": {"name": "Solana", "emoji": "◎", "symbol": "SOLUSDT"},
    "BNB": {"name": "BNB", "emoji": "🔶", "symbol": "BNBUSDT"},
    "XRP": {"name": "XRP", "emoji": "✕", "symbol": "XRPUSDT"},
    "DOGE": {"name": "Dogecoin", "emoji": "🐕", "symbol": "DOGEUSDT"},
    "ADA": {"name": "Cardano", "emoji": "₳", "symbol": "ADAUSDT"},
    "AVAX": {"name": "Avalanche", "emoji": "🔺", "symbol": "AVAXUSDT"},
}

LEVERAGES = [1, 2, 3, 5, 10, 20, 50, 100]

LIQUIDATION_THRESHOLD = 0.95
LIQUIDATION_WARNING = 0.80

PRICE_UPDATE_INTERVAL = 5

DB_PATH = "futures_bot.db"