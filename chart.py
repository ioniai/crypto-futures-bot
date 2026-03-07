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
    "1m":  {"label": "1м",   "yf_interval": "1m",  "yf_range": "1d"},
    "15m": {"label": "15м",  "yf_interval": "15m", "yf_range": "5d"},
    "30m": {"label": "30м",  "yf_interval": "30m", "yf_range": "5d"},
    "1h":  {"label": "1ч",   "yf_interval": "1h",  "yf_range": "1mo"},
    "4h":  {"label": "4ч",   "yf_interval": "1h",  "yf_range": "3mo"},
    "12h": {"label": "12ч",  "yf_interval": "1d",  "yf_range": "6mo"},
    "1d":  {"label": "1д",   "yf_interval": "1d",  "yf_range": "1y"},
    "1w":  {"label": "1н",   "yf_interval": "1wk", "yf_range": "2y"},
    "1M":  {"label": "1мес", "yf_interval": "1mo", "yf_range": "5y"},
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

YAHOO_SYMBOLS = {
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


async def fetch_candles(coin: str, timeframe: str) -> list:
    symbol = YAHOO_SYMBOLS.get(coin.upper())
    if not symbol:
        return []

    tf_info = TIMEFRAMES.get(timeframe, {})
    interval = tf_info.get("yf_interval", "1h")
    range_ = tf_info.get("yf_range", "1mo")

    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval={interval}&range={range_}&includePrePost=false"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                data = await resp.json()
                result = data.get("chart", {}).get("result", [])
                if not result:
                    return []

                r = result[0]
                timestamps = r.get("timestamp", [])
                ohlcv = r.get("indicators", {}).get("quote", [{}])[0]

                opens  = ohlcv.get("open", [])
                highs  = ohlcv.get("high", [])
                lows   = ohlcv.get("low", [])
                closes = ohlcv.get("close", [])
                vols   = ohlcv.get("volume", [])

                candles = []
                for i in range(len(timestamps)):
                    try:
                        o = opens[i]
                        h = highs[i]
                        l = lows[i]
                        c = closes[i]
                        v = vols[i] if vols else 0
                        if None in (o, h, l, c):
                            continue
                        candles.append({
                            "open":  float(o),
                            "high":  float(h),
                            "low":   float(l),
                            "close": float(c),
                            "vol":   float(v or 0),
                        })
                    except:
                        continue

                return candles[-80:]
    except Exception as e:
        return []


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
    vols   = [c["vol"]   for c in candles]
    p_max  = max(highs)
    p_min  = min(lows)
    p_range = p_max - p_min or 1
    v_max  = max(vols) or 1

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

    vol_h = 60
    vol_y = CANDLE_AREA_Y + CANDLE_AREA_H + 10
    for i, c in enumerate(candles):
        x = CANDLE_AREA_X + int(i * CANDLE_AREA_W / n)
        is_bull = c["close"] >= c["open"]
        vol_color = (30, 100, 60) if is_bull else (100, 30, 30)
        bar_h = int(vol_h * c["vol"] / v_max) if v_max > 0 else 2
        draw.rectangle([x, vol_y + vol_h - bar_h, x + cw, vol_y + vol_h], fill=vol_color)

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