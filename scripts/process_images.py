import json
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP_RAW = os.path.join(ROOT, "tmp_raw")
IMG_DIR = os.path.join(ROOT, "img")
DATA_PATH = os.path.join(ROOT, "data.json")
COLLAGE_PATH = os.path.join(ROOT, "kolaz.png")

COL_VIP = (52, 58, 99)
COL_STD = (229, 0, 125)
COL_PROMO = (0, 138, 94)
COL_SUPER = (90, 124, 214)
COL_TAKEN = (158, 162, 168)

BG_DARK = (16, 19, 26)
CARD_HEADER_BG = (27, 32, 44)
CARD_BORDER = (46, 54, 72)
TEXT_WHITE = (248, 250, 252)
TEXT_MUTED = (168, 178, 196)


def find_font(bold=False):
    candidates = (
        [
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


FONT_BOLD = find_font(bold=True)
FONT_REG = find_font(bold=False)


def font(size, bold=False):
    path = FONT_BOLD if bold else FONT_REG
    return ImageFont.truetype(path, size) if path else ImageFont.load_default()


def draw_rounded_rect(draw, xy, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def draw_seat_icon(draw, x, y, size, color, filled=False):
    if filled:
        draw.rounded_rectangle((x, y, x + size, y + size), radius=5, fill=color)
    else:
        draw.rounded_rectangle((x, y, x + size, y + size), radius=5, fill=(255, 255, 255), outline=color, width=3)


def draw_pill(draw, x, y, text, bg_color, text_color=(255, 255, 255), fnt=None, pad_x=14, pad_y=6):
    fnt = fnt or font(18, bold=True)
    bbox = draw.textbbox((0, 0), text, font=fnt)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    w = tw + pad_x * 2
    h = th + pad_y * 2 + 2
    draw_rounded_rect(draw, (x, y, x + w, y + h), radius=h // 2, fill=bg_color)
    draw.text((x + pad_x, y + pad_y - bbox[1]), text, font=fnt, fill=text_color)
    return w, h


def main():
    payload = json.load(open(DATA_PATH, encoding="utf-8"))
    sessions = payload["sessions"]
    updated_pl = payload["updatedAtPl"]

    os.makedirs(IMG_DIR, exist_ok=True)
    CROP_BOX = (0, 55, 1870, 1185)

    # 1. Convert cropped screenshots to crisp WebP
    expected_webp = set()
    for s in sessions:
        raw_path = os.path.join(TMP_RAW, s["rawPng"])
        im = Image.open(raw_path).convert("RGB")
        # Scale crop box safely if raw image size differs slightly
        rw, rh = im.size
        box = (0, round(55 * rh / 1370), rw, round(1185 * rh / 1370))
        cropped = im.crop(box)
        w = 1240
        h = round(cropped.height * (w / cropped.width))
        out_path = os.path.join(ROOT, s["img"])
        cropped.resize((w, h), Image.Resampling.LANCZOS).save(out_path, "WEBP", quality=90, method=6)
        expected_webp.add(os.path.basename(out_path))

    for fname in os.listdir(IMG_DIR):
        if fname.endswith(".webp") and fname not in expected_webp:
            os.remove(os.path.join(IMG_DIR, fname))

    # 2. Build updated collage PNG
    sample_im = Image.open(os.path.join(TMP_RAW, sessions[0]["rawPng"])).convert("RGB")
    map_bg = sample_im.getpixel((10, 10))

    COLS = 3
    ROWS = (len(sessions) + COLS - 1) // COLS
    CARD_W = 1040
    HEADER_H = 132
    CROP_W = CROP_BOX[2] - CROP_BOX[0]
    CROP_H = CROP_BOX[3] - CROP_BOX[1]
    MAP_W = CARD_W - 4
    MAP_H = round(CROP_H * (MAP_W / CROP_W))
    CARD_H = HEADER_H + MAP_H + 6

    GAP = 28
    PAD_X = 40
    PAD_TOP = 240
    PAD_BOTTOM = 44

    CANVAS_W = PAD_X * 2 + COLS * CARD_W + (COLS - 1) * GAP
    CANVAS_H = PAD_TOP + ROWS * CARD_H + (ROWS - 1) * GAP + PAD_BOTTOM

    canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), BG_DARK)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, CANVAS_W, 8), fill=COL_STD)

    draw.text((PAD_X, 34), "AVENGERS: DOOMSDAY  —  Multikino Kraków", font=font(50, bold=True), fill=TEXT_WHITE)
    draw.text(
        (PAD_X, 100),
        f"Piątek 18.12.2026  •  2D NAPISY POLSKIE  •  {len(sessions)} seansów od 13:00  •  Aktualizacja: {updated_pl}",
        font=font(26),
        fill=TEXT_MUTED,
    )

    leg_y = 152
    leg_h = 64
    draw_rounded_rect(draw, (PAD_X, leg_y, CANVAS_W - PAD_X, leg_y + leg_h), radius=14, fill=(26, 31, 43), outline=CARD_BORDER, width=2)
    lx = PAD_X + 26
    cy = leg_y + leg_h // 2
    draw.text((lx, cy - 15), "LEGENDA:", font=font(22, bold=True), fill=TEXT_WHITE)
    lx += 135
    for label, col, filled in [
        ("VIP (wolne)", COL_VIP, False),
        ("Standard (wolne)", COL_STD, False),
        ("Promo (wolne)", COL_PROMO, False),
        ("Super Promo (wolne)", COL_SUPER, False),
        ("Wypełnione = ZAJĘTE", COL_TAKEN, True),
    ]:
        draw_seat_icon(draw, lx, cy - 13, 26, col, filled=filled)
        lx += 36
        draw.text((lx, cy - 15), label, font=font(22), fill=TEXT_WHITE if not filled else (210, 216, 226))
        bbox = draw.textbbox((0, 0), label, font=font(22))
        lx += (bbox[2] - bbox[0]) + 42

    tip_txt = "Pusty obrys = wolne miejsce  |  Pełny kolor = zajęte"
    tb = draw.textbbox((0, 0), tip_txt, font=font(21, bold=True))
    draw.text((CANVAS_W - PAD_X - 28 - (tb[2] - tb[0]), cy - 14), tip_txt, font=font(21, bold=True), fill=(255, 195, 113))

    f_time = font(48, bold=True)
    f_end = font(24)
    f_price = font(18)
    f_price_b = font(18, bold=True)
    f_pill = font(17, bold=True)

    for idx, s in enumerate(sessions):
        row, col = divmod(idx, COLS)
        cx = PAD_X + col * (CARD_W + GAP)
        cy = PAD_TOP + row * (CARD_H + GAP)

        card_img = Image.new("RGB", (CARD_W, CARD_H), map_bg)
        cdraw = ImageDraw.Draw(card_img)
        cdraw.rectangle((0, 0, CARD_W, HEADER_H), fill=CARD_HEADER_BG)
        cdraw.rectangle((0, HEADER_H - 3, CARD_W, HEADER_H), fill=(155, 89, 255) if s["infinity"] else COL_STD)

        cdraw.text((24, 14), s["time"], font=f_time, fill=TEXT_WHITE)
        tb = cdraw.textbbox((0, 0), s["time"], font=f_time)
        tx = 24 + (tb[2] - tb[0]) + 14

        end_str = f"– {s['end']}" if s.get("end") else ""
        cdraw.text((tx, 34), end_str, font=f_end, fill=TEXT_MUTED)
        eb = cdraw.textbbox((0, 0), end_str, font=f_end)
        tx += (eb[2] - eb[0]) + 16

        if s.get("sala"):
            sw, _ = draw_pill(cdraw, tx, 27, s["sala"].upper(), bg_color=(52, 62, 84), fnt=font(20, bold=True), pad_x=13, pad_y=6)
            tx += sw + 10

        pills = []
        avail_txt = f"{s['availableSeats']}/{s['totalSeats']} wolnych"
        avail_col = (16, 145, 100) if s["status"] == "loose" else (190, 125, 18) if s["status"] == "mid" else (186, 45, 68)
        pills.append((avail_txt, avail_col))
        if s["infinity"]:
            pills.append(("INFINITY", (130, 62, 232)))
        if s["laser"]:
            pills.append(("LASER", (34, 114, 196)))
        if s["vipSoldOut"]:
            pills.append(("BRAK VIP", (196, 45, 68)))

        px = CARD_W - 20
        for ptxt, pcol in reversed(pills):
            pb = cdraw.textbbox((0, 0), ptxt, font=f_pill)
            pw = (pb[2] - pb[0]) + 22
            px -= pw
            draw_pill(cdraw, px, 29, ptxt, bg_color=pcol, fnt=f_pill, pad_x=11, pad_y=6)
            px -= 8

        py = 88
        px = 24
        prices = s.get("prices", {})
        for label, key, zcol in [
            ("VIP", "vip", COL_VIP),
            ("Standard", "std", COL_STD),
            ("Promo", "promo", COL_PROMO),
            ("Super Promo", "sup", COL_SUPER),
        ]:
            val = prices.get(key)
            if not val:
                continue
            cdraw.rounded_rectangle((px, py + 4, px + 18, py + 22), radius=4, fill=(255, 255, 255), outline=zcol, width=3)
            px += 24
            lbl = f"{label}: "
            cdraw.text((px, py), lbl, font=f_price, fill=TEXT_MUTED)
            px += cdraw.textbbox((0, 0), lbl, font=f_price)[2]
            if key == "vip" and s["vipSoldOut"]:
                cdraw.text((px, py), "brak", font=f_price_b, fill=(248, 113, 113))
                px += cdraw.textbbox((0, 0), "brak", font=f_price_b)[2] + 18
            else:
                cdraw.text((px, py), val, font=f_price_b, fill=TEXT_WHITE)
                px += cdraw.textbbox((0, 0), val, font=f_price_b)[2] + 18

        raw_im = Image.open(os.path.join(TMP_RAW, s["rawPng"])).convert("RGB")
        rw, rh = raw_im.size
        box = (0, round(55 * rh / 1370), rw, round(1185 * rh / 1370))
        resized = raw_im.crop(box).resize((MAP_W, MAP_H), Image.Resampling.LANCZOS)
        card_img.paste(resized, (2, HEADER_H))

        canvas.paste(card_img, (cx, cy))
        draw.rectangle((cx, cy, cx + CARD_W, cy + CARD_H), outline=CARD_BORDER, width=3)

    # Bottom summary box if empty slots remain
    empty_cols = COLS - (len(sessions) % COLS)
    if 0 < empty_cols < COLS:
        info_x = PAD_X + (len(sessions) % COLS) * (CARD_W + GAP)
        info_y = PAD_TOP + (ROWS - 1) * (CARD_H + GAP)
        info_w = empty_cols * CARD_W + (empty_cols - 1) * GAP
        info_h = CARD_H
        draw_rounded_rect(draw, (info_x, info_y, info_x + info_w, info_y + info_h), radius=18, fill=(24, 29, 40), outline=CARD_BORDER, width=3)
        draw.rectangle((info_x + 3, info_y + 3, info_x + info_w - 3, info_y + 10), fill=COL_STD)

        loose_evening = [f"{s['time']} ({s['sala']}, {s['availableSeats']} woln.)" for s in sessions if s["time"] >= "18:00" and s["status"] == "loose"]
        busy_list = [f"{s['time']} ({s['sala']}, {s['availableSeats']}/{s['totalSeats']})" for s in sessions if s["status"] == "busy"]
        inf_list = [f"{s['time']} ({s['sala']}, {s['availableSeats']} woln.)" for s in sessions if s["infinity"]]

        ix = info_x + 52
        iy = info_y + 48
        draw.text((ix, iy), f"Podsumowanie (aktualizacja: {updated_pl})", font=font(36, bold=True), fill=TEXT_WHITE)
        iy += 72

        notes = [
            ("Najluźniejsze wieczorem (18:00+):", ", ".join(loose_evening) if loose_evening else "Brak luźnych sal wieczorem."),
            ("Najbardziej zajęte seanse:", ", ".join(busy_list) if busy_list else "Wszystkie sale mają jeszcze sporo wolnych miejsc."),
            ("Sale INFINITY VISION:", ", ".join(inf_list) if inf_list else "Brak."),
            ("Brak 3D z napisami:", "Jedyny piątkowy seans 3D (17:00) jest z dubbingiem — nie uwzględniono go w zestawieniu."),
            ("Automatyczna aktualizacja:", "Kolaż oraz strona odświeżają się automatycznie co 30 minut aż do piątku 18.12, godz. 22:00."),
        ]

        f_nh = font(25, bold=True)
        f_nb = font(23)
        max_w = info_w - 110

        def wrap(text):
            words, lines, cur = text.split(), [], ""
            for w in words:
                t = (cur + " " + w).strip()
                if draw.textbbox((0, 0), t, font=f_nb)[2] <= max_w - 28:
                    cur = t
                else:
                    if cur:
                        lines.append(cur)
                    cur = w
            if cur:
                lines.append(cur)
            return lines

        for h_txt, b_txt in notes:
            draw.ellipse((ix, iy + 10, ix + 14, iy + 24), fill=COL_STD)
            draw.text((ix + 28, iy), h_txt, font=f_nh, fill=(255, 195, 113))
            iy += 35
            for line in wrap(b_txt):
                draw.text((ix + 28, iy), line, font=f_nb, fill=(224, 230, 240))
                iy += 32
            iy += 16

    canvas.save(COLLAGE_PATH, "PNG", optimize=True)
    print(f"Processed {len(sessions)} WebP images and updated kolaz.png ({os.path.getsize(COLLAGE_PATH)//1024} KB)")


if __name__ == "__main__":
    main()
