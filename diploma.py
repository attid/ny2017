from functools import lru_cache
from io import BytesIO
from threading import BoundedSemaphore

from PIL import Image, ImageDraw, ImageFont

from quest import ROOT

# Limit the number of full-resolution images in memory during group downloads.
RENDER_SLOTS = BoundedSemaphore(2)
DIPLOMAS = ROOT / "diplomas"


@lru_cache(maxsize=7)
def preview_template(hero):
    with Image.open(DIPLOMAS / f"{hero}.png") as original:
        return original.resize((620, 877), Image.Resampling.LANCZOS)


def render(hero, name, fmt):
    preview = fmt == "preview"
    with RENDER_SLOTS:
        image = (
            preview_template(hero).copy()
            if preview
            else Image.open(DIPLOMAS / f"{hero}.png")
        )
        with image:
            draw = ImageDraw.Draw(image)
            scale = image.width / 2480
            size = int(184 * scale)
            while True:
                font = ImageFont.truetype(
                    ROOT / "static/fonts/FiraSans-HeavyItalic.otf", size
                )
                x0, y0, x1, y1 = draw.textbbox((0, 0), name, font=font)
                ratio = min(1450 * scale / (x1 - x0), 183 * scale / (y1 - y0))
                if ratio >= 1:
                    break
                size = max(1, int(size * ratio))
            position = (image.width / 2 - (x0 + x1) / 2, 770 * scale - (y0 + y1) / 2)
            draw.text(position, name, font=font, fill="#0a287c")
            output = BytesIO()
            if preview:
                image.save(output, "JPEG", quality=90)
            elif fmt == "pdf":
                image.save(output, "PDF", resolution=300, quality=95, subsampling=0)
            else:
                image.save(output, "PNG", dpi=(300, 300), compress_level=2)
            return output.getvalue()
