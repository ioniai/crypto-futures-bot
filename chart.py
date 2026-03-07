import asyncio
import io
import aiohttp
from PIL import Image, ImageDraw, ImageFont
import os
import urllib.request

W, H = 1000, 600
CANDLE_AREA_X = 60
CANDLE_AREA_Y = 60
CANDLE_AREA_W = 820
CANDLE_AREA_H = 440

TIMEFRAMES = {
    "1m":  {"seconds": 60,      "label": "1м",   "limit": 80},
    "15m": {"seconds": 900,     "label": "15м",  "limit": 80},
    "30m": {"seconds": 1800,    "label": "30м",  "limit": 80},
    "1h":  {"seconds": 3600,    "label": "1ч",   "limit": 80},
    "4h":  {"seconds": 14400,   "label": "4ч",   "limit": 80},
    "12h": {"seconds": 43200,   "label": "12ч",  "limit": 60},
    "1d":  {"seconds": 86400,   "label": "1д",   "limit": 60},
    "1w":  {"seconds": 604800,  "label": "1н",   "limit": 52},
    "1M":  {"seconds": 2592000, "label": "1мес", "limit": 24},
}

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


async def fetch_candles(coin: str, timeframe: str) -> list:
    """Fetch OHLCV candles from Binance"""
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
                candles = []
                for c in data:
                    candles.append({
                        "open":  float(c[1]),
                        "high":  float(c[2]),
                        "low":   float(c[3]),
                        "close": float(c[4]),
                        "vol":   float(c[5]),
                    })
                return candles
    except Exception as e:
        # Fallback to CoinGecko OHLC
        return await fetch_candles_coingecko(coin, timeframe)


async def fetch_candles_coingecko(coin: str, timeframe: str) -> list:
    """Fallback: CoinGecko OHLC"""
    cg_id = COINGECKO_IDS.get(coin.upper())
    if not cg_id:
        return []

    days_map = {
        "1m": 1, "15m": 1, "30m": 1, "1h": 1,
        "4h": 7, "12h": 14, "1d": 30,
        "1w": 90, "1M": 365,
    }
    days = days_map.get(timeframe, 1)
    url = f"https://api.coingecko.com/api/v3/coins/{cg_id}/ohlc?vs_currency=usd&days={days}"

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                data = await resp.json()
                candles = []
                for c in data[-80:]:
                    candles.append({
                        "open":  c[1],
                        "high":  c[2],
                        "low":   c[3],
                        "close": c[4],
                        "vol":   0,
                    })
                return candles
    except:
        return []


def _draw_chart(coin: str, timeframe: str, candles: list) -> bytes:
    if not candles:
        return b""

    img = Image.new("RGB", (W, H), (18, 22, 30))
    draw = ImageDraw.Draw(img)

    # Grid background
    for y in range(CANDLE_AREA_Y, CANDLE_AREA_Y + CANDLE_AREA_H, 55):
        draw.line([(CANDLE_AREA_X, y), (CANDLE_AREA_X + CANDLE_AREA_W, y)],
                  fill=(35, 42, 55), width=1)
    for x in range(CANDLE_AREA_X, CANDLE_AREA_X + CANDLE_AREA_W, 80):
        draw.line([(x, CANDLE_AREA_Y), (x, CANDLE_AREA_Y + CANDLE_AREA_H)],
                  fill=(35, 42, 55), width=1)

    # Price range
    highs  = [c["high"]  for c in candles]
    lows   = [c["low"]   for c in candles]
    vols   = [c["vol"]   for c in candles]
    p_max  = max(highs)
    p_min  = min(lows)
    p_range = p_max - p_min or 1
    v_max  = max(vols) or 1

    def price_to_y(price):
        ratio = (p_max - price) / p_range
        return int(CANDLE_AREA_Y + ratio * CANDLE_AREA_H)

    # Price labels on right
    for i in range(6):
        price = p_min + (p_range * i / 5)
        y = price_to_y(price)
        label = f"{price:,.2f}"
        draw.text((CANDLE_AREA_X + CANDLE_AREA_W + 8, y - 8),
                  label, font=f(16), fill=(120, 130, 150))
        draw.line([(CANDLE_AREA_X, y), (CANDLE_AREA_X + CANDLE_AREA_W, y)],
                  fill=(30, 38, 52), width=1)

    # Volume bars at bottom
    vol_h = 60
    vol_y = CANDLE_AREA_Y + CANDLE_AREA_H + 10
    n = len(candles)
    cw = max(2, CANDLE_AREA_W // n - 2)

    for i, c in enumerate(candles):
        x = CANDLE_AREA_X + int(i * CANDLE_AREA_W / n)
        is_bull = c["close"] >= c["open"]
        vol_color = (30, 100, 60) if is_bull else (100, 30, 30)
        bar_h = int(vol_h * c["vol"] / v_max) if v_max > 0 else 2
        draw.rectangle([x, vol_y + vol_h - bar_h, x + cw, vol_y + vol_h],
                        fill=vol_color)

    # Candles
    for i, c in enumerate(candles):
        x = CANDLE_AREA_X + int(i * CANDLE_AREA_W / n)
        cx = x + cw // 2

        o_y = price_to_y(c["open"])
        h_y = price_to_y(c["high"])
        l_y = price_to_y(c["low"])
        c_y = price_to_y(c["close"])

        is_bull = c["close"] >= c["open"]
        color     = (32, 178, 130) if is_bull else (220, 80, 80)
        wick_col  = (32, 178, 130) if is_bull else (220, 80, 80)

        # Wick
        draw.line([(cx, h_y), (cx, l_y)], fill=wick_col, width=1)

        # Body
        top_y = min(o_y, c_y)
        bot_y = max(o_y, c_y)
        if bot_y - top_y < 1:
            bot_y = top_y + 1
        draw.rectangle([x, top_y, x + cw, bot_y], fill=color)

    # Current price line
    last_price = candles[-1]["close"]
    cur_y = price_to_y(last_price)
    draw.line([(CANDLE_AREA_X, cur_y), (CANDLE_AREA_X + CANDLE_AREA_W, cur_y)],
              fill=(0, 210, 180), width=1)

    # Current price label
    price_label = f"{last_price:,.2f}"
    label_w = int(draw.textlength(price_label, font=f(16, bold=True))) + 12
    draw.rectangle([CANDLE_AREA_X + CANDLE_AREA_W, cur_y - 10,
                    CANDLE_AREA_X + CANDLE_AREA_W + label_w, cur_y + 10],
                   fill=(0, 180, 160))
    draw.text((CANDLE_AREA_X + CANDLE_AREA_W + 6, cur_y - 8),
              price_label, font=f(16, bold=True), fill=(0, 0, 0))

    # Header
    tf_label = TIMEFRAMES.get(timeframe, {}).get("label", timeframe)
    draw.text((CANDLE_AREA_X, 18),
              f"{coin.upper()}/USDT  —  {tf_label}  —  FUTURES DEMO BOT",
              font=f(22, bold=True), fill=(200, 210, 225))

    # Change %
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