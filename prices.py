import aiohttp
import asyncio
import logging
from typing import Dict

logger = logging.getLogger(__name__)

_prices: Dict[str, float] = {}

COINGECKO_URL = "https://api.coingecko.com/api/v3/simple/price"

COINGECKO_IDS = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "BNB": "binancecoin",
    "XRP": "ripple",
    "DOGE": "dogecoin",
    "ADA": "cardano",
    "AVAX": "avalanche-2",
}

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

async def fetch_prices() -> Dict[str, float]:
    try:
        ids = ",".join(COINGECKO_IDS.values())
        url = f"{COINGECKO_URL}?ids={ids}&vs_currencies=usd"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status != 200:
                    raise Exception(f"HTTP {resp.status}")
                data = await resp.json()
                prices = {}
                for coin, gecko_id in COINGECKO_IDS.items():
                    if gecko_id in data and "usd" in data[gecko_id]:
                        prices[coin] = float(data[gecko_id]["usd"])
                    else:
                        prices[coin] = _prices.get(coin, MOCK_PRICES.get(coin, 1.0))
                return prices
    except Exception as e:
        logger.error(f"CoinGecko fetch error: {e}")
        return {k: _prices.get(k, v) for k, v in MOCK_PRICES.items()}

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