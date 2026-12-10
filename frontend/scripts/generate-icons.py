"""Generate PWA icons for the QR Attendance app (run from the repo root)."""
from PIL import Image, ImageDraw
import os

OUT = "frontend/public/icons"
os.makedirs(OUT, exist_ok=True)
NAVY = (20, 40, 75)
GREEN = (22, 163, 74)
WHITE = (255, 255, 255)


def qr_glyph(d, x, y, size):
    """Stylised QR mark: three finder squares plus a few data modules."""
    u = size / 21.0

    def finder(cx, cy):
        d.rectangle([x + cx * u, y + cy * u, x + (cx + 7) * u, y + (cy + 7) * u], fill=WHITE)
        d.rectangle([x + (cx + 1) * u, y + (cy + 1) * u, x + (cx + 6) * u, y + (cy + 6) * u], fill=NAVY)
        d.rectangle([x + (cx + 2) * u, y + (cy + 2) * u, x + (cx + 5) * u, y + (cy + 5) * u], fill=GREEN)

    finder(0, 0)
    finder(14, 0)
    finder(0, 14)
    for (mx, my) in [(9, 1), (11, 2), (9, 4), (10, 7), (8, 9), (12, 9), (14, 10), (16, 9), (18, 11), (9, 12),
                     (11, 13), (14, 14), (16, 15), (18, 14), (12, 17), (14, 18), (17, 18), (19, 19), (9, 16), (10, 19)]:
        d.rectangle([x + mx * u, y + my * u, x + (mx + 1.6) * u, y + (my + 1.6) * u], fill=WHITE)


def make(size, maskable=False, rounded=True):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if maskable:
        d.rectangle([0, 0, size, size], fill=NAVY)  # full bleed; the OS applies its own mask
        glyph = size * 0.5  # keep the mark inside the 80% safe zone
    else:
        d.rounded_rectangle([0, 0, size - 1, size - 1], radius=int(size * 0.22) if rounded else 0, fill=NAVY)
        glyph = size * 0.62
    off = (size - glyph) / 2
    qr_glyph(d, off, off, glyph)
    # green accent bar
    bar_h = size * 0.045
    bar_w = glyph
    by = off + glyph + size * 0.05 if not maskable else off + glyph + size * 0.04
    d.rounded_rectangle([off, by, off + bar_w, by + bar_h], radius=int(bar_h / 2), fill=GREEN)
    return img


make(192).save(f"{OUT}/icon-192.png")
make(512).save(f"{OUT}/icon-512.png")
make(512, maskable=True).save(f"{OUT}/icon-maskable-512.png")
make(180, maskable=True).convert("RGB").save(f"{OUT}/apple-touch-icon.png")
make(64).save(f"{OUT}/favicon-64.png")
print("icons written")
