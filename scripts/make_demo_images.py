"""Örnek veri için TEMSİLÎ görselleri üretir (gerçek fotoğraf değildir).

Üretilen PNG dosyaları depoda `scripts/demo_images/` altında hazır durur; bu betiği yalnızca
görselleri yeniden üretmek isterseniz çalıştırın. Cairo kütüphanesi gerekir:
    pip install cairocffi        (sistemde libcairo da kurulu olmalıdır)
    python -m scripts.make_demo_images

Her görselin altında "Temsilî çizim, gerçek fotoğraf değildir" yazar. Gerçek fotoğraflar
arayüzden yüklenebilir.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

import cairocffi as cairo

OUT = Path(__file__).resolve().parent / "demo_images"
W, H = 1200, 800
CAPTION_H = 64

BASALT = (0.23, 0.24, 0.26)
BASALT_LIGHT = (0.33, 0.34, 0.36)
JOINT = (0.15, 0.16, 0.17)
LIMESTONE = (0.86, 0.73, 0.50)
LIMESTONE_DARK = (0.72, 0.58, 0.36)
WHITE_STONE = (0.88, 0.86, 0.80)


def rgb(ctx, color, alpha=1.0):
    ctx.set_source_rgba(*color, alpha)


def new_canvas():
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(surface)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    return surface, ctx


def sky(ctx, top=(0.78, 0.86, 0.93), bottom=(0.95, 0.94, 0.90)):
    gradient = cairo.LinearGradient(0, 0, 0, H)
    gradient.add_color_stop_rgb(0, *top)
    gradient.add_color_stop_rgb(1, *bottom)
    ctx.set_source(gradient)
    ctx.paint()


def ground(ctx, y, color=(0.72, 0.66, 0.54)):
    rgb(ctx, color)
    ctx.rectangle(0, y, W, H - y)
    ctx.fill()


def caption(ctx, title, kind="Temsilî çizim, gerçek fotoğraf değildir"):
    rgb(ctx, (0.13, 0.15, 0.17))
    ctx.rectangle(0, H - CAPTION_H, W, CAPTION_H)
    ctx.fill()
    ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(26)
    rgb(ctx, (1, 1, 1))
    ctx.move_to(28, H - CAPTION_H + 41)
    ctx.show_text(title)
    ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(19)
    extent = ctx.text_extents(kind)
    rgb(ctx, (0.80, 0.82, 0.84))
    ctx.move_to(W - 28 - extent[4], H - CAPTION_H + 40)  # x_advance
    ctx.show_text(kind)


def masonry(ctx, x, y, w, h, base, rng, course=26, block=(46, 90), jitter=0.06, bands=None):
    """Dikdörtgen alanı sıra sıra taş bloklarla doldurur. bands: sıra numarasına göre renk."""
    ctx.save()
    ctx.rectangle(x, y, w, h)
    ctx.clip()
    row, yy = 0, y
    while yy < y + h:
        color = bands(row) if bands else base
        xx = x - rng.uniform(0, block[1])
        while xx < x + w:
            bw = rng.uniform(*block)
            shade = rng.uniform(-jitter, jitter)
            rgb(ctx, tuple(min(1, max(0, c + shade)) for c in color))
            ctx.rectangle(xx + 1.5, yy + 1.5, bw - 3, course - 3)
            ctx.fill()
            xx += bw
        yy += course
        row += 1
    ctx.restore()


def arch_path(ctx, cx, base_y, width, height, pointed=True):
    """Kemer açıklığı: dikmeler + sivri ya da yuvarlak kemer."""
    half = width / 2
    spring = base_y - height + half * (1.15 if pointed else 1.0)
    ctx.move_to(cx - half, base_y)
    ctx.line_to(cx - half, spring)
    if pointed:
        apex = base_y - height
        ctx.curve_to(cx - half, spring - half * 0.6, cx - half * 0.35, apex + 6, cx, apex)
        ctx.curve_to(cx + half * 0.35, apex + 6, cx + half, spring - half * 0.6, cx + half, spring)
    else:
        ctx.arc(cx, spring, half, math.pi, 0)
    ctx.line_to(cx + half, base_y)
    ctx.close_path()


def opening(ctx, cx, base_y, width, height, color=(0.10, 0.10, 0.11), pointed=True):
    arch_path(ctx, cx, base_y, width, height, pointed)
    rgb(ctx, color)
    ctx.fill()


def save(surface, name):
    OUT.mkdir(parents=True, exist_ok=True)
    surface.write_to_png(str(OUT / f"{name}.png"))


# ---------------------------------------------------------------- yapılar


def walls():
    rng = random.Random(1)
    surface, ctx = new_canvas()
    sky(ctx)
    ground(ctx, 610)
    wall_top = 330
    masonry(ctx, 0, wall_top, W, 280, BASALT, rng)
    for x in range(0, W, 44):  # mazgallar
        masonry(ctx, x, wall_top - 30, 26, 30, BASALT, rng, course=15, block=(26, 26))
    for cx, width, top in [(170, 150, 170), (560, 180, 150), (960, 160, 175)]:  # burçlar
        masonry(ctx, cx - width / 2, top, width, 610 - top, BASALT_LIGHT, rng)
        for x in range(int(cx - width / 2), int(cx + width / 2), 36):
            masonry(ctx, x, top - 28, 22, 28, BASALT_LIGHT, rng, course=14, block=(22, 22))
        for wy in (top + 70, top + 170):
            opening(ctx, cx, wy + 50, 18, 50, pointed=False)
    # kapı
    masonry(ctx, 330, 260, 130, 350, BASALT_LIGHT, rng)
    opening(ctx, 395, 610, 74, 170)
    rgb(ctx, (0.55, 0.50, 0.42))
    ctx.rectangle(0, 600, W, 10)
    ctx.fill()
    caption(ctx, "Diyarbakır Surları")
    save(surface, "yapi_surlar")


def mosque():
    rng = random.Random(2)
    surface, ctx = new_canvas()
    sky(ctx)
    ground(ctx, 620, (0.78, 0.74, 0.66))
    masonry(ctx, 330, 300, 780, 320, BASALT, rng)  # harim
    rgb(ctx, BASALT_LIGHT)
    ctx.move_to(310, 300); ctx.line_to(720, 240); ctx.line_to(1130, 300); ctx.close_path(); ctx.fill()
    for cx in range(400, 1100, 110):  # pencereler
        opening(ctx, cx, 450, 46, 100)
    masonry(ctx, 120, 120, 120, 500, BASALT_LIGHT, rng)  # kare minare
    for wy in (200, 320, 440):
        opening(ctx, 180, wy + 46, 22, 46)
    rgb(ctx, BASALT)
    ctx.rectangle(108, 104, 144, 22); ctx.fill()
    ctx.move_to(116, 104); ctx.line_to(180, 40); ctx.line_to(244, 104); ctx.close_path(); ctx.fill()
    for i, cx in enumerate(range(380, 1100, 100)):  # avlu revakları
        masonry(ctx, cx - 50, 480, 100, 140, WHITE_STONE if i % 2 else BASALT_LIGHT, rng, course=20)
        opening(ctx, cx, 620, 64, 120, color=(0.16, 0.16, 0.17))
    masonry(ctx, 250, 600, 90, 60, WHITE_STONE, rng, course=15, block=(30, 45))  # şadırvan
    rgb(ctx, BASALT_LIGHT)
    ctx.arc(295, 600, 45, math.pi, 0); ctx.fill()
    rgb(ctx, (0.42, 0.58, 0.68))
    ctx.rectangle(240, 660, 110, 12); ctx.fill()
    caption(ctx, "Diyarbakır Ulu Camii")
    save(surface, "yapi_ulu_camii")


def bridge():
    rng = random.Random(3)
    surface, ctx = new_canvas()
    sky(ctx, (0.80, 0.87, 0.92), (0.93, 0.92, 0.86))
    rgb(ctx, (0.62, 0.66, 0.50))  # uzak kıyı
    ctx.move_to(0, 420); ctx.curve_to(300, 380, 800, 400, W, 370); ctx.line_to(W, 520); ctx.line_to(0, 520); ctx.fill()
    deck_y, base_y = 360, 600
    masonry(ctx, 30, deck_y, W - 60, base_y - deck_y, BASALT, rng, course=22)
    spans = [72, 84, 92, 100, 108, 100, 92, 84, 76, 68]
    pier = 24
    total = sum(spans) + 11 * pier
    x = (W - total) / 2 + pier
    for span in spans:
        opening(ctx, x + span / 2, base_y, span, span * 1.75, color=(0.62, 0.74, 0.80))
        rgb(ctx, BASALT_LIGHT)  # ayak sel yaranı
        ctx.move_to(x + span + pier / 2, base_y - 70); ctx.line_to(x + span + pier + 6, base_y); ctx.line_to(x + span - 6, base_y); ctx.close_path(); ctx.fill()
        x += span + pier
    rgb(ctx, BASALT_LIGHT)
    ctx.rectangle(20, deck_y - 22, W - 40, 22); ctx.fill()
    gradient = cairo.LinearGradient(0, base_y - 40, 0, H)  # nehir
    gradient.add_color_stop_rgb(0, 0.42, 0.56, 0.62)
    gradient.add_color_stop_rgb(1, 0.30, 0.42, 0.48)
    ctx.set_source(gradient)
    ctx.rectangle(0, base_y - 20, W, H - base_y + 20); ctx.fill()
    rgb(ctx, (1, 1, 1), 0.25)
    for _ in range(40):
        yy = rng.uniform(base_y, H - CAPTION_H - 10); xx = rng.uniform(0, W)
        ctx.rectangle(xx, yy, rng.uniform(30, 90), 2); ctx.fill()
    caption(ctx, "Dicle (On Gözlü) Köprüsü")
    save(surface, "yapi_dicle_koprusu")


def han():
    rng = random.Random(4)
    surface, ctx = new_canvas()
    sky(ctx)
    ground(ctx, 630, (0.70, 0.67, 0.62))
    banded = lambda row: WHITE_STONE if row % 3 == 2 else BASALT  # alacalı taş sıraları
    masonry(ctx, 90, 200, 1020, 430, BASALT, rng, course=24, bands=banded)
    rgb(ctx, (0.15, 0.15, 0.16))
    ctx.rectangle(80, 186, 1040, 16); ctx.fill()
    for cx in range(170, 1060, 120):  # üst kat oda pencereleri
        opening(ctx, cx, 340, 40, 80)
    for cx in list(range(170, 520, 120)) + list(range(760, 1060, 120)):  # dükkân kemerleri
        opening(ctx, cx, 630, 78, 130, color=(0.20, 0.19, 0.18))
    masonry(ctx, 545, 180, 150, 450, WHITE_STONE, rng, course=24, bands=banded)  # taç kapı
    opening(ctx, 620, 630, 96, 260)
    caption(ctx, "Hasan Paşa Hanı")
    save(surface, "yapi_hasan_pasa_hani")


def medrese():
    rng = random.Random(5)
    surface, ctx = new_canvas()
    sky(ctx, (0.80, 0.86, 0.92), (0.97, 0.93, 0.84))
    rgb(ctx, (0.80, 0.72, 0.56))  # yamaç
    ctx.move_to(0, 560); ctx.curve_to(400, 520, 800, 600, W, 540); ctx.line_to(W, H); ctx.line_to(0, H); ctx.fill()
    masonry(ctx, 140, 300, 920, 300, LIMESTONE, rng, jitter=0.05)
    for cx, r in [(330, 80), (870, 80)]:  # dilimli kubbeler
        masonry(ctx, cx - r - 10, 260, 2 * r + 20, 60, LIMESTONE_DARK, rng, jitter=0.04)
        rgb(ctx, LIMESTONE_DARK)
        ctx.arc(cx, 262, r, math.pi, 0); ctx.fill()
        rgb(ctx, (0.60, 0.47, 0.28), 0.8)
        ctx.set_line_width(2.5)
        for k in range(1, 8):
            a = math.pi + k * math.pi / 8
            ctx.move_to(cx, 262 - r * 0.15)
            ctx.line_to(cx + r * math.cos(a), 262 + r * math.sin(a))
        ctx.stroke()
    masonry(ctx, 520, 170, 160, 430, LIMESTONE_DARK, rng, jitter=0.04)  # eyvan
    opening(ctx, 600, 600, 120, 360, color=(0.33, 0.25, 0.16))
    for cx in list(range(200, 480, 70)) + list(range(740, 1020, 70)):  # revak ve odalar
        opening(ctx, cx, 600, 44, 110, color=(0.40, 0.30, 0.18))
        opening(ctx, cx, 420, 26, 54, color=(0.40, 0.30, 0.18))
    rgb(ctx, (0.42, 0.62, 0.70))  # havuz
    ctx.rectangle(470, 640, 260, 46); ctx.fill()
    rgb(ctx, LIMESTONE_DARK)
    ctx.set_line_width(8); ctx.rectangle(470, 640, 260, 46); ctx.stroke()
    caption(ctx, "Mardin Kasımiye Medresesi")
    save(surface, "yapi_kasimiye_medresesi")


# ---------------------------------------------------------------- hasar türleri


def close_up(seed, color=BASALT):
    rng = random.Random(seed)
    surface, ctx = new_canvas()
    masonry(ctx, 0, 0, W, H - CAPTION_H, color, rng, course=120, block=(220, 360), jitter=0.05)
    return surface, ctx, rng


def crack():
    surface, ctx, rng = close_up(11)
    x, y = 380, 0
    points = [(x, y)]
    while y < H - CAPTION_H:
        y += rng.uniform(20, 45)
        x += rng.uniform(-30, 34)
        points.append((x, y))
    for width, color in [(9, (0.06, 0.06, 0.07)), (3, (0.02, 0.02, 0.02))]:
        ctx.set_line_width(width)
        rgb(ctx, color)
        ctx.move_to(*points[0])
        for p in points[1:]:
            ctx.line_to(*p)
        ctx.stroke()
    ctx.set_line_width(3)
    rgb(ctx, (0.04, 0.04, 0.05))
    for p in points[4:: 5]:  # kılcal kollar
        ctx.move_to(*p)
        ctx.line_to(p[0] + rng.uniform(40, 120), p[1] + rng.uniform(10, 50))
        ctx.stroke()
    caption(ctx, "Yapısal çatlak", "Temsilî hasar görseli, gerçek fotoğraf değildir")
    save(surface, "hasar_yapisal_catlak")


def moisture():
    surface, ctx, rng = close_up(12)
    gradient = cairo.LinearGradient(0, 260, 0, H - CAPTION_H)
    gradient.add_color_stop_rgba(0, 0.05, 0.07, 0.08, 0.0)
    gradient.add_color_stop_rgba(0.35, 0.05, 0.07, 0.08, 0.55)
    gradient.add_color_stop_rgba(1, 0.04, 0.06, 0.07, 0.75)
    ctx.set_source(gradient)
    ctx.move_to(0, 330)
    for x in range(0, W + 60, 60):
        ctx.line_to(x, 300 + 40 * math.sin(x / 90) + rng.uniform(-15, 15))
    ctx.line_to(W, H); ctx.line_to(0, H); ctx.close_path(); ctx.fill()
    rgb(ctx, (0.92, 0.92, 0.88), 0.8)  # tuz çiçeklenmesi
    for _ in range(700):
        x = rng.uniform(0, W); y = 300 + 40 * math.sin(x / 90) + rng.uniform(-30, 40)
        ctx.arc(x, y, rng.uniform(0.8, 2.6), 0, 2 * math.pi); ctx.fill()
    caption(ctx, "Nem ve rutubet", "Temsilî hasar görseli, gerçek fotoğraf değildir")
    save(surface, "hasar_nem_rutubet")


def biological():
    surface, ctx, rng = close_up(13, LIMESTONE)
    for _ in range(55):
        x, y, r = rng.uniform(0, W), rng.uniform(0, H - CAPTION_H), rng.uniform(15, 70)
        green = (rng.uniform(0.25, 0.40), rng.uniform(0.40, 0.55), rng.uniform(0.15, 0.25))
        rgb(ctx, green, rng.uniform(0.45, 0.8))
        ctx.save(); ctx.translate(x, y); ctx.scale(1, rng.uniform(0.4, 0.8)); ctx.arc(0, 0, r, 0, 2 * math.pi); ctx.restore(); ctx.fill()
    rgb(ctx, (0.25, 0.45, 0.18))
    ctx.set_line_width(4)
    for yy in range(120, H - CAPTION_H, 120):  # derzlerde bitki
        for _ in range(4):
            x = rng.uniform(0, W)
            for k in range(5):
                ctx.move_to(x, yy)
                ctx.curve_to(x + k * 6 - 12, yy - 20, x + k * 9 - 18, yy - 40, x + k * 14 - 28, yy - rng.uniform(45, 70))
            ctx.stroke()
    caption(ctx, "Biyolojik oluşum", "Temsilî hasar görseli, gerçek fotoğraf değildir")
    save(surface, "hasar_biyolojik_olusum")


def erosion():
    surface, ctx, rng = close_up(14, LIMESTONE)
    for _ in range(2600):  # oyuklanma
        x, y = rng.uniform(0, W), rng.uniform(0, H - CAPTION_H)
        rgb(ctx, (0.50, 0.38, 0.22), rng.uniform(0.25, 0.6))
        ctx.arc(x, y, rng.uniform(1, 6), 0, 2 * math.pi); ctx.fill()
    rgb(ctx, (0.96, 0.90, 0.76), 0.5)
    ctx.set_line_width(14)
    for yy in range(120, H - CAPTION_H, 120):  # aşınmış kenarlar
        ctx.move_to(0, yy)
        for x in range(0, W + 40, 40):
            ctx.line_to(x, yy + rng.uniform(-6, 6))
        ctx.stroke()
    caption(ctx, "Yüzey aşınması", "Temsilî hasar görseli, gerçek fotoğraf değildir")
    save(surface, "hasar_yuzey_asinmasi")


def material_loss():
    surface, ctx, rng = close_up(15)
    for cx, cy, r in [(300, 250, 95), (760, 420, 130), (1000, 180, 70), (520, 560, 60)]:
        ctx.move_to(cx + r, cy)
        for k in range(1, 14):
            a = k * 2 * math.pi / 13
            rr = r * rng.uniform(0.7, 1.1)
            ctx.line_to(cx + rr * math.cos(a), cy + rr * math.sin(a))
        ctx.close_path()
        rgb(ctx, (0.55, 0.50, 0.44))  # dökülmüş harç ve dolgu
        ctx.fill_preserve()
        rgb(ctx, (0.08, 0.08, 0.09)); ctx.set_line_width(5); ctx.stroke()
        rgb(ctx, (0.40, 0.36, 0.31))
        for _ in range(25):
            ctx.arc(cx + rng.uniform(-r, r) * 0.6, cy + rng.uniform(-r, r) * 0.6, rng.uniform(3, 9), 0, 2 * math.pi); ctx.fill()
    caption(ctx, "Malzeme kaybı", "Temsilî hasar görseli, gerçek fotoğraf değildir")
    save(surface, "hasar_malzeme_kaybi")


def discolouration():
    surface, ctx, rng = close_up(16, WHITE_STONE)
    for _ in range(26):
        x = rng.uniform(0, W); top = rng.uniform(-50, 200); width = rng.uniform(25, 90)
        gradient = cairo.LinearGradient(0, top, 0, top + rng.uniform(300, 600))
        gradient.add_color_stop_rgba(0, 0.12, 0.11, 0.10, 0.75)
        gradient.add_color_stop_rgba(1, 0.12, 0.11, 0.10, 0.0)
        ctx.set_source(gradient)
        ctx.rectangle(x, top, width, 700); ctx.fill()
    caption(ctx, "Renk değişimi (kararma)", "Temsilî hasar görseli, gerçek fotoğraf değildir")
    save(surface, "hasar_renk_degisimi")


def main() -> None:
    for draw in (walls, mosque, bridge, han, medrese, crack, moisture, biological, erosion, material_loss, discolouration):
        draw()
    print(f"{len(list(OUT.glob('*.png')))} görsel üretildi: {OUT}")


if __name__ == "__main__":
    main()
