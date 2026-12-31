"""Efeitos e filtros de imagem (espelhando GreenshotPlugin.Effects e Drawing.Filters)."""

from __future__ import annotations

from typing import Tuple

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps


def apply_pixelize(img: Image.Image, pixel_size: int = 10) -> Image.Image:
    pixel_size = max(2, int(pixel_size))
    w, h = img.size
    if w <= 1 or h <= 1:
        return img.copy()
    small_w = max(1, w // pixel_size)
    small_h = max(1, h // pixel_size)
    return img.resize((small_w, small_h), Image.Resampling.NEAREST).resize(
        (w, h), Image.Resampling.NEAREST
    )


def apply_blur(img: Image.Image, radius: int = 8) -> Image.Image:
    radius = max(1, int(radius))
    return img.filter(ImageFilter.GaussianBlur(radius=radius))


def apply_highlight(img: Image.Image, color_hex: str = "#FFFF00", alpha: float = 0.45) -> Image.Image:
    """Realce estilo marca-texto multiplicando a cor de destaque sobre a região."""
    rgba = img.convert("RGBA")
    r, g, b = hex_to_rgb(color_hex)
    overlay = Image.new("RGBA", rgba.size, (r, g, b, 255))
    blended = ImageChops.multiply(rgba.convert("RGB"), overlay.convert("RGB")).convert("RGBA")
    return Image.blend(rgba, blended, max(0.05, min(1.0, alpha)))


def apply_grayscale(img: Image.Image) -> Image.Image:
    rgba = img.convert("RGBA")
    gray = ImageOps.grayscale(rgba.convert("RGB")).convert("RGBA")
    gray.putalpha(rgba.getchannel("A"))
    return gray


def apply_invert(img: Image.Image) -> Image.Image:
    rgba = img.convert("RGBA")
    inv = ImageOps.invert(rgba.convert("RGB")).convert("RGBA")
    inv.putalpha(rgba.getchannel("A"))
    return inv


def apply_brightness(img: Image.Image, factor: float = 1.2) -> Image.Image:
    rgba = img.convert("RGBA")
    bright = ImageEnhance.Brightness(rgba.convert("RGB")).enhance(factor).convert("RGBA")
    bright.putalpha(rgba.getchannel("A"))
    return bright


def apply_border(img: Image.Image, width: int = 4, color_hex: str = "#222222") -> Image.Image:
    rgba = img.convert("RGBA")
    w, h = rgba.size
    canvas = Image.new("RGBA", (w + width * 2, h + width * 2), (*hex_to_rgb(color_hex), 255))
    canvas.paste(rgba, (width, width), rgba)
    return canvas


def apply_drop_shadow(
    img: Image.Image,
    offset: Tuple[int, int] = (6, 6),
    shadow_radius: int = 8,
    shadow_alpha: int = 120,
    bg_color: Tuple[int, int, int, int] = (255, 255, 255, 255),
) -> Image.Image:
    rgba = img.convert("RGBA")
    ox, oy = offset
    pad = shadow_radius * 2 + max(abs(ox), abs(oy))
    nw, nh = rgba.width + pad * 2, rgba.height + pad * 2

    base = Image.new("RGBA", (nw, nh), bg_color)
    shadow_layer = Image.new("RGBA", (nw, nh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(shadow_layer)
    sx = pad + ox
    sy = pad + oy
    draw.rectangle((sx, sy, sx + rgba.width, sy + rgba.height), fill=(0, 0, 0, shadow_alpha))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(shadow_radius))

    base = Image.alpha_composite(base, shadow_layer)
    base.paste(rgba, (pad, pad), rgba)
    return base


def apply_rotate(img: Image.Image, angle: float) -> Image.Image:
    return img.rotate(angle, expand=True)


def apply_flip_horizontal(img: Image.Image) -> Image.Image:
    return ImageOps.mirror(img)


def apply_flip_vertical(img: Image.Image) -> Image.Image:
    return ImageOps.flip(img)


def hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    s = hex_color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return (229, 57, 53)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
