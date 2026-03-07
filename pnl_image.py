import asyncio
import io
import urllib.request
from PIL import Image, ImageDraw, ImageFont

W, H = 1000, 520

def _download_font():
    """Download font if not available"""
    import os, tempfile
    
    # Try system fonts first
    system_fonts = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for fp in system_fonts:
        if os.path.exists(fp):
            return fp, fp
    
    # Download from Google Fonts
    bold_path = "/tmp/font_bold.ttf"
    reg_path = "/tmp/font_reg.ttf"
    
    if not os.path.exists(bold_path):
        urllib.request.urlretrieve(
            "https://github.com/google/fonts/raw/main/apache/roboto/Roboto-Bold.ttf",
            bold_path
        )
    if not os.path.exists(reg_path):
        urllib.request.urlretrieve(
            "https://github.com/google/fonts/raw/main/apache/roboto/Roboto-Regular.ttf",
            reg_path
        )
    return bold_path, reg_path

try:
    _BOLD_PATH, _REG_PATH = _download_font()
except:
    _BOLD_PATH, _REG_PATH = None, None

def f(size, bold=False):
    path = _BOLD_PATH if bold else _REG_PATH
    if path:
        try:
            return ImageFont.truetype(path, size)
        except:
            pass
    # Fallback — scale default font
    try:
        from PIL import ImageFont
        font = ImageFont.load_default(size=size)
        return font
    except:
        return ImageFont.load_default()


def _draw_candles_3d(draw, profit):
    base_x = 530
    base_y = 390
    cw = 55
    gap = 22
    depth = 16

    heights   = [100, 150, 85, 175, 220]
    wicks_top = [25, 20, 30, 15, 18]
    wicks_bot = [10, 12,  8, 10, 14]

    area_pts = [(base_x - 40, base_y)]
    for i, h in enumerate(heights):
        cx = base_x + i * (cw + gap)
        area_pts.append((cx + cw // 2, base_y - h))
    area_pts.append((base_x + len(heights) * (cw + gap) + 20, base_y))
    draw.polygon(area_pts, fill=(10, 35, 110))

    pts = area_pts[1:-1]
    for i in range(len(pts) - 1):
        draw.line([pts[i], pts[i+1]], fill=(255, 255, 255), width=3)

    last_cx = base_x + (len(heights)-1) * (cw + gap) + cw // 2
    last_top = base_y - heights[-1]
    draw.ellipse([last_cx-8, last_top-8, last_cx+8, last_top+8], fill=(60, 120, 255))
    draw.ellipse([last_cx-4, last_top-4, last_cx+4, last_top+4], fill=(180, 210, 255))

    for i, h in enumerate(heights):
        cx = base_x + i * (cw + gap)
        top_y = base_y - h
        bot_y = base_y

        top_face   = (200, 205, 215)
        front_face = (155, 160, 170)
        right_face = (100, 105, 115)
        wick_color = (170, 175, 185)

        wick_x = cx + cw // 2
        draw.line([(wick_x, top_y - wicks_top[i]), (wick_x, top_y)], fill=wick_color, width=3)
        draw.line([(wick_x, bot_y), (wick_x, bot_y + wicks_bot[i])], fill=wick_color, width=3)
        draw.rectangle([cx, top_y, cx + cw, bot_y], fill=front_face)
        draw.polygon([
            (cx, top_y), (cx + depth, top_y - depth),
            (cx + cw + depth, top_y - depth), (cx + cw, top_y),
        ], fill=top_face)
        draw.polygon([
            (cx + cw, top_y), (cx + cw + depth, top_y - depth),
            (cx + cw + depth, bot_y - depth), (cx + cw, bot_y),
        ], fill=right_face)
        draw.line([(cx, top_y), (cx + cw, top_y)], fill=(220, 225, 235), width=2)


def _generate_card(coin, direction, leverage, entry_price, close_price, pnl, pnl_pct, margin, is_open=False):
    profit = pnl >= 0
    sign = "+" if profit else ""

    img = Image.new("RGB", (W, H), (0, 0, 0))
    draw = ImageDraw.Draw(img)

    for y in range(H):
        v = max(0, 18 - int(18 * y / H))
        draw.line([(0, y), (W, y)], fill=(v, v, v + 5))

    _draw_candles_3d(draw, profit)

    draw.text((60, 60), f"{coin}/USDT  Бессрочный", font=f(30, bold=True), fill=(230, 230, 230))

    dir_label = "Лонг" if direction == "LONG" else "Шорт"
    dir_color = (50, 205, 90) if direction == "LONG" else (215, 55, 55)
    draw.text((60, 108), dir_label, font=f(26, bold=True), fill=dir_color)
    sep_x = 60 + int(draw.textlength(dir_label, font=f(26, bold=True)))
    draw.text((sep_x + 14, 108), f"|  {leverage}X", font=f(26), fill=(140, 140, 155))

    pnl_pct_text = f"{sign}{pnl_pct:.2f}%"
    pnl_color = (30, 215, 95) if profit else (215, 55, 55)
    draw.text((60, 155), pnl_pct_text, font=f(115, bold=True), fill=pnl_color)

    draw.line([(60, 355), (450, 355)], fill=(40, 40, 40), width=1)

    rows = [
        ("Цена входа",    f"${entry_price:,.4f}"),
        ("Последняя цена" if is_open else "Цена закрытия", f"${close_price:,.4f}"),
        ("PnL",           f"{sign}${abs(pnl):.2f}"),
        ("Маржа",         f"${margin:.2f}"),
    ]

    for i, (label, val) in enumerate(rows):
        y = 370 + i * 34
        draw.text((60,  y), label, font=f(22), fill=(130, 130, 145))
        draw.text((270, y), val,   font=f(22, bold=True), fill=(210, 210, 220))

    draw.line([(0, H - 44), (W, H - 44)], fill=(25, 25, 25), width=1)
    draw.text((60, H - 32), "FUTURES DEMO BOT", font=f(18), fill=(60, 60, 75))

    tag = "В ПОЗИЦИИ" if is_open else "ЗАКРЫТО"
    tag_color = (60, 160, 255) if is_open else ((30, 200, 80) if profit else (200, 55, 55))
    tag_w = int(draw.textlength(tag, font=f(18, bold=True)))
    draw.text((W - tag_w - 50, H - 32), tag, font=f(18, bold=True), fill=tag_color)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def generate_pnl_image(coin, direction, leverage, entry_price, close_price, pnl, pnl_pct, margin):
    return await asyncio.get_event_loop().run_in_executor(
        None, _generate_card, coin, direction, leverage, entry_price, close_price, pnl, pnl_pct, margin, False
    )

async def generate_position_pnl_image(coin, direction, leverage, entry_price, current_price, pnl, pnl_pct, margin):
    return await asyncio.get_event_loop().run_in_executor(
        None, _generate_card, coin, direction, leverage, entry_price, current_price, pnl, pnl_pct, margin, True
    ) 