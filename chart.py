import asyncio
import io
import os
import urllib.request
from PIL import Image, ImageDraw, ImageFont
import aiohttp

W, H = 1000, 600
CANDLE_AREA_X = 60
CANDLE_AREA_Y = 60
CANDLE_AREA_W = 820
CANDLE_AREA_H = 440

TIMEFRAMES = {
    "1m":  {"label": "1м",   "limit": 80,  "cg_days": 1},
    "15m": {"label": "15м",  "limit": 80,  "cg_days": 1},
    "30m": {"label": "30м",  "limit": 80,  "cg_days": 1},
    "1h":  {"label": "1ч",   "limit": 80,  "cg_days": 1},
    "4h":  {"label": "4ч",   "limit": 80,  "cg_days": 7},
    "12h": {"label": "12ч",  "limit": 60,  "cg_days": 14},
    "1d":  {"label": "1д",   "limit": 60,  "cg_days": 30},
    "1w":  {"label": "1н",   "limit": 52,  "cg_days": 90},
    "1M":  {"label": "1мес", "limit": 24,  "cg_days": 365},
}

BINANCE_SYMBOLS = {
    "BTC": "BTCUSDT",
    "ETH": "ETHUSDT",
    "SOL": "SOLUSDT",
    "BNB": "BNBUSDT",
    "XRP": "XRPUSDT",
    "DOGE": "DOGEUSDT",
    "ADA": "ADAUSDT",
    "AVAX": "AVAXUSDT",
}

COINBASE_SYMBOLS = {
    "BTC": "BTC-USD",
    "ETH": "ETH-USD",
    "SOL": "SOL-USD",
    "BNB": "BNB-USD",
    "XRP": "XRP-USD",
    "DOGE": "DOGE-USD",
    "ADA": "ADA-USD",
    "AVAX": "AVAX-USD",
}

def _ensure_fonts():
    bold = "/tmp/nb.ttf"
    reg  = "/tmp/nr.ttf"
    urls = {
        bold: "https://raw.githubusercontent.com/googlefonts/noto-fonts/main/hinted/ttf/NotoSans/NotoSans-Bold.ttf",
        reg:  "https://raw.githubusercontent.com/googlefonts/noto-fonts/main/hinted/ttf/NotoSans/NotoSans-Regular.ttf",
    }
    for path, url in urls.items():
        if not os.path.exists(path):
            try:
                urllib.request.urlretrieve(url, path)
            except:
                pass
    return bold, reg

_BOLD, _REG = _ensure_fonts()

def f(size, bold=False):
    path = _BOLD if bold else _REG
    if os.path.exists(path):
        try:
            return ImageFont.truetype(path, size)
        except:
            pass
    for fp in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except:
                pass
    return ImageFont.load_default()


async def fetch_candles_coinbase(coin: str, timeframe: str) -> list:
    """Fetch candles from Coinbase Advanced API"""
    symbol = COINBASE_SYMBOLS.get(coin.upper())
    if not symbol:
        return []

    # Coinbase granularity in seconds
    gran_map = {
        "1m":  "ONE_MINUTE",
        "15m": "FIFTEEN_MINUTE",
        "30m": "THIRTY_MINUTE",
        "1h":  "ONE_HOUR",
        "4h":  "FOUR_HOUR",
        "12h": "TWELVE_HOUR",
        "1d":  "ONE_DAY",
        "1w":  "ONE_DAY",
        "1M":  "ONE_DAY",
    }
    granularity = gran_map.get(timeframe, "ONE_HOUR")
    limit = TIMEFRAMES.get(timeframe, {}).get("limit", 60)

    import time
    end = int(time.time())
    seconds_map = {
        "ONE_MINUTE": 60,
        "FIFTEEN_MINUTE": 900,
        "THIRTY_MINUTE": 1800,
        "ONE_HOUR": 3600,
        "FOUR_HOUR": 14400,
        "TWELVE_HOUR": 43200,
        "ONE_DAY": 86400,
    }
    secs = seconds_map.get(granularity, 3600)
    start = end - secs * limit

    url = (
        f"https://api.coinbase.com/api/v3/brokerage/market/candles"
        f"?product_id={symbol}&start={start}&end={end}&granularity={granularity}&limit={limit}"
    )

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                data = await resp.json()
                candles_raw = data.get("candles", [])
                if not candles_raw:
                    return []
                candles = []
                for c in reversed(candles_raw):
                    candles.append({
                        "open":  float(c["open"]),
                        "high":  float(c["high"]),
                        "low":   float(c["low"]),
                        "close": float(c["close"]),
                        "vol":   float(c["volume"]),
                    })
                return candles
    except Exception as e:
        return []


async def fetch_candles_binance(coin: str, timeframe: str) -> list:
    symbol = BINANCE_SYMBOLS.get(coin.upper())
    if not symbol:
        return []
    tf_map = {
        "1m": "1m", "15m": "15m", "30m": "30m",
        "1h": "1h", "4h": "4h", "12h": "12h",
        "1d": "1d", "1w": "1w", "1M": "1M",
    }
    interval = tf_map.get(timeframe, "1h")
    limit = TIMEFRAMES.get(timeframe, {}).get("limit", 60)
    url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                data = await resp.json()
                if not isinstance(data, list) or len(data) == 0:
                    return []
                return [{"open": float(c[1]), "high": float(c[2]),
                         "low": float(c[3]), "close": float(c[4]), "vol": float(c[5])}
                        for c in data]
    except:
        return []


async def fetch_candles(coin: str, timeframe: str) -> list:
    # Try Coinbase first
    candles = await fetch_candles_coinbase(coin, timeframe)
    if candles:
        return candles
    # Fallback Binance
    candles = await fetch_candles_binance(coin, timeframe)
    return candles


def _draw_chart(coin: str, timeframe: str, candles: list) -> bytes:
    img = Image.new("RGB", (W, H), (18, 22, 30))
    draw = ImageDraw.Draw(img)

    for y in range(CANDLE_AREA_Y, CANDLE_AREA_Y + CANDLE_AREA_H, 55):
        draw.line([(CANDLE_AREA_X, y), (CANDLE_AREA_X + CANDLE_AREA_W, y)],
                  fill=(35, 42, 55), width=1)
    for x in range(CANDLE_AREA_X, CANDLE_AREA_X + CANDLE_AREA_W, 80):
        draw.line([(x, CANDLE_AREA_Y), (x, CANDLE_AREA_Y + CANDLE_AREA_H)],
                  fill=(35, 42, 55), width=1)

    highs  = [c["high"]  for c in candles]
    lows   = [c["low"]   for c in candles]
    p_max  = max(highs)
    p_min  = min(lows)
    p_range = p_max - p_min or 1

    def price_to_y(price):
        ratio = (p_max - price) / p_range
        return int(CANDLE_AREA_Y + ratio * CANDLE_AREA_H)

    for i in range(6):
        price = p_min + (p_range * i / 5)
        y = price_to_y(price)
        label = f"{price:,.2f}"
        draw.text((CANDLE_AREA_X + CANDLE_AREA_W + 8, y - 8),
                  label, font=f(16), fill=(120, 130, 150))

    n = len(candles)
    cw = max(2, CANDLE_AREA_W // n - 2)

    for i, c in enumerate(candles):
        x = CANDLE_AREA_X + int(i * CANDLE_AREA_W / n)
        cx = x + cw // 2
        o_y = price_to_y(c["open"])
        h_y = price_to_y(c["high"])
        l_y = price_to_y(c["low"])
        c_y = price_to_y(c["close"])
        is_bull = c["close"] >= c["open"]
        color = (32, 178, 130) if is_bull else (220, 80, 80)
        draw.line([(cx, h_y), (cx, l_y)], fill=color, width=1)
        top_y = min(o_y, c_y)
        bot_y = max(o_y, c_y)
        if bot_y - top_y < 1:
            bot_y = top_y + 1
        draw.rectangle([x, top_y, x + cw, bot_y], fill=color)

    last_price = candles[-1]["close"]
    cur_y = price_to_y(last_price)
    draw.line([(CANDLE_AREA_X, cur_y), (CANDLE_AREA_X + CANDLE_AREA_W, cur_y)],
              fill=(0, 210, 180), width=1)
    price_label = f"{last_price:,.2f}"
    label_w = int(draw.textlength(price_label, font=f(16, bold=True))) + 12
    draw.rectangle([CANDLE_AREA_X + CANDLE_AREA_W, cur_y - 10,
                    CANDLE_AREA_X + CANDLE_AREA_W + label_w, cur_y + 10],
                   fill=(0, 180, 160))
    draw.text((CANDLE_AREA_X + CANDLE_AREA_W + 6, cur_y - 8),
              price_label, font=f(16, bold=True), fill=(0, 0, 0))

    tf_label = TIMEFRAMES.get(timeframe, {}).get("label", timeframe)
    draw.text((CANDLE_AREA_X, 18),
              f"{coin.upper()}/USDT  —  {tf_label}  —  FUTURES DEMO BOT",
              font=f(22, bold=True), fill=(200, 210, 225))

    first_price = candles[0]["open"]
    change_pct = (last_price - first_price) / first_price * 100
    change_sign = "+" if change_pct >= 0 else ""
    change_color = (32, 200, 120) if change_pct >= 0 else (220, 80, 80)
    change_text = f"{change_sign}{change_pct:.2f}%"
    tw = int(draw.textlength(change_text, font=f(20, bold=True)))
    draw.text((W - tw - 20, 18), change_text, font=f(20, bold=True), fill=change_color)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def generate_chart(coin: str, timeframe: str) -> bytes:
    candles = await fetch_candles(coin, timeframe)
    if not candles:
        return b""
    return await asyncio.get_event_loop().run_in_executor(
        None, _draw_chart, coin, timeframe, candles
    )