import io
from PIL import Image, ImageDraw, ImageFont

def get_font(size, bold=False):
    try:
        if bold:
            return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
    except:
        return ImageFont.load_default()

async def generate_pnl_image(coin, direction, leverage, entry_price,
                              close_price, pnl, pnl_pct, margin):
    W, H = 800, 450
    img = Image.new("RGB", (W, H), color=(13, 17, 28))
    draw = ImageDraw.Draw(img)

    is_profit = pnl >= 0
    accent = (0, 230, 118) if is_profit else (255, 68, 68)
    accent_dark = (0, 100, 60) if is_profit else (150, 30, 30)
    gray = (80, 90, 110)
    white = (255, 255, 255)
    light_gray = (160, 170, 190)
    dark_bg = (20, 26, 40)

    for i in range(H):
        ratio = i / H
        r = int(13 + ratio * 8)
        g = int(17 + ratio * 5)
        b = int(28 + ratio * 12)
        draw.line([(0, i), (W, i)], fill=(r, g, b))

    for x in range(6):
        draw.rectangle([(x, 0), (x, H)], fill=accent if x < 3 else accent_dark)

    draw.rectangle([(0, 0), (W, 100)], fill=dark_bg)
    draw.line([(0, 100), (W, 100)], fill=gray, width=1)

    font_big = get_font(42, bold=True)
    font_med = get_font(24, bold=True)
    font_small = get_font(18)
    font_tiny = get_font(15)

    draw.text((30, 28), f"{coin}/USDT", font=font_big, fill=white)

    dir_color = (0, 200, 100) if direction == "LONG" else (255, 80, 80)
    dir_text = "📈 LONG" if direction == "LONG" else "📉 SHORT"
    draw.rounded_rectangle([(W-200, 25), (W-60, 70)], radius=8, fill=dir_color)
    draw.text((W-192, 35), dir_text, font=font_small, fill=(0, 0, 0))

    draw.rounded_rectangle([(W-50, 25), (W-10, 70)], radius=8, fill=gray)
    draw.text((W-45, 35), f"x{leverage}", font=font_small, fill=white)

    center_y = 160
    pnl_sign = "+" if is_profit else ""
    pnl_main = f"{pnl_sign}${abs(pnl):.2f}"
    pnl_pct_text = f"{pnl_sign}{pnl_pct:.2f}%"

    font_pnl = get_font(72, bold=True)
    font_pct = get_font(38, bold=True)

    pnl_bbox = draw.textbbox((0, 0), pnl_main, font=font_pnl)
    pnl_w = pnl_bbox[2] - pnl_bbox[0]
    draw.text(((W - pnl_w) // 2, center_y), pnl_main, font=font_pnl, fill=accent)

    pct_bbox = draw.textbbox((0, 0), pnl_pct_text, font=font_pct)
    pct_w = pct_bbox[2] - pct_bbox[0]
    draw.text(((W - pct_w) // 2, center_y + 85), pnl_pct_text, font=font_pct, fill=accent)

    label = "ПРИБЫЛЬ" if is_profit else "УБЫТОК"
    label_font = get_font(16)
    label_bbox = draw.textbbox((0, 0), label, font=label_font)
    label_w = label_bbox[2] - label_bbox[0]
    draw.text(((W - label_w) // 2, center_y + 135), label, font=label_font, fill=light_gray)

    draw.line([(40, 310), (W-40, 310)], fill=gray, width=1)

    details_y = 330
    font_tiny = get_font(15)

    def draw_detail(x, y, label, value):
        draw.text((x, y), label, font=font_tiny, fill=gray)
        draw.text((x, y + 22), value, font=font_small, fill=light_gray)

    draw_detail(50, details_y, "ЦЕНА ВХОДА", f"${entry_price:,.4f}")
    draw_detail(270, details_y, "ЦЕНА ВЫХОДА", f"${close_price:,.4f}")
    draw_detail(490, details_y, "МАРЖА", f"${margin:.2f}")
    draw_detail(630, details_y, "РАЗМЕР", f"${margin * leverage:.2f}")

    draw.rectangle([(0, H-35), (W, H)], fill=dark_bg)
    brand_font = get_font(14)
    draw.text((30, H-24), "🚀 FUTURES DEMO BOT", font=brand_font, fill=gray)
    draw.text((W-200, H-24), "💎 Игровой режим", font=brand_font, fill=gray)

    bar_y = 292
    bar_h = 8
    draw.rounded_rectangle([(40, bar_y), (W-40, bar_y+bar_h)], radius=4, fill=(40, 50, 65))
    fill_ratio = min(abs(pnl_pct) / 200, 1.0)
    fill_w = int((W - 80) * fill_ratio)
    if fill_w > 4:
        draw.rounded_rectangle([(40, bar_y), (40+fill_w, bar_y+bar_h)], radius=4, fill=accent)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return buf.read()

async def generate_position_pnl_image(coin, direction, leverage, entry_price,
                                       current_price, pnl, pnl_pct, margin):
    return await generate_pnl_image(coin, direction, leverage, entry_price,
                                     current_price, pnl, pnl_pct, margin) 