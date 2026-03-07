import aiohttp
import asyncio
import logging
from typing import Dict

logger = logging.getLogger(__name__)

_prices: Dict[str, float] = {}

BINANCE_URL = "https://api.binance.com/api/v3/ticker/price"

MOCK_PRICES = {
    "BTC": 65000.0,
    "ETH": 3200.0,
    "SOL": 145.0,
    "BNB": 580.0,
    "XRP": 0.52,
    "DOGE": 0.085,
    "ADA": 0.42,
    "AVAX": 35.0,
}

async def fetch_prices():
    from config import COINS
    try:
        async with aiohttp.ClientSession() as session:
            tasks = []
            coins_list = list(COINS.keys())
            for coin in coins_list:
                symbol = COINS[coin]["symbol"]
                tasks.append(fetch_single_price(session, symbol))
            results = await asyncio.gather(*tasks, return_exceptions=True)
            prices = {}
            for coin, result in zip(coins_list, results):
                if isinstance(result, Exception):
                    prices[coin] = _prices.get(coin, MOCK_PRICES.get(coin, 1.0))
                else:
                    prices[coin] = result
            return prices
    except Exception as e:
        logger.error(f"Price fetch error: {e}")
        return {k: _prices.get(k, v) for k, v in MOCK_PRICES.items()}

async def fetch_single_price(session, symbol):
    url = f"{BINANCE_URL}?symbol={symbol}"
    async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
        data = await resp.json()
        return float(data["price"])

async def update_prices():
    global _prices
    new_prices = await fetch_prices()
    _prices.update(new_prices)

def get_price(coin: str) -> float:
    return _prices.get(coin, MOCK_PRICES.get(coin, 0.0))

def get_all_prices() -> Dict[str, float]:
    if not _prices:
        return MOCK_PRICES.copy()
    return _prices.copy()