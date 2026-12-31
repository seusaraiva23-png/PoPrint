"""Gerador de ícones vetoriais modernos (anti-aliased via supersampling 4x em PIL)."""

from __future__ import annotations

from functools import lru_cache
from typing import Dict, Tuple

from PIL import Image, ImageDraw

try:
    from PIL import ImageTk
except Exception:
    ImageTk = None

SCALE = 4


def _new(size: int) -> Tuple[Image.Image, ImageDraw.ImageDraw, int]:
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), s


def _finish(img: Image.Image, size: int) -> Image.Image:
    return img.resize((size, size), Image.Resampling.LANCZOS)


def render_icon(name: str, size: int = 26, color: str = "#E8EAED", accent: str = "#4FC3F7") -> Image.Image:
    """Desenha um ícone moderno minimalista estilo Lucide/Fluent."""
    img, d, s = _new(size)
    w = max(2, int(s * 0.075))
    p = int(s * 0.16)
    q = s - p
    mid = s // 2

    if name == "save":
        d.rounded_rectangle((p, p, q, q), radius=int(s * 0.1), outline=color, width=w)
        d.rectangle((int(s * 0.30), p, int(s * 0.70), int(s * 0.42)), outline=color, width=w)
        d.rectangle((int(s * 0.28), int(s * 0.56), int(s * 0.72), q), outline=accent, width=w)

    elif name == "copy":
        d.rounded_rectangle((int(s * 0.32), int(s * 0.30), int(s * 0.82), int(s * 0.84)), radius=int(s * 0.08), outline=color, width=w)
        d.rounded_rectangle((int(s * 0.18), int(s * 0.16), int(s * 0.68), int(s * 0.70)), radius=int(s * 0.08), fill=(31, 33, 36, 255), outline=accent, width=w)

    elif name == "paste":
        d.rounded_rectangle((int(s * 0.22), int(s * 0.24), int(s * 0.78), int(s * 0.86)), radius=int(s * 0.08), outline=color, width=w)
        d.rounded_rectangle((int(s * 0.36), int(s * 0.14), int(s * 0.64), int(s * 0.32)), radius=int(s * 0.06), fill=accent)

    elif name == "undo":
        d.arc((int(s * 0.20), int(s * 0.30), int(s * 0.82), int(s * 0.86)), start=200, end=35, fill=color, width=w)
        d.polygon([(int(s * 0.16), int(s * 0.44)), (int(s * 0.38), int(s * 0.22)), (int(s * 0.38), int(s * 0.52))], fill=accent)

    elif name == "redo":
        d.arc((int(s * 0.18), int(s * 0.30), int(s * 0.80), int(s * 0.86)), start=145, end=340, fill=color, width=w)
        d.polygon([(int(s * 0.84), int(s * 0.44)), (int(s * 0.62), int(s * 0.22)), (int(s * 0.62), int(s * 0.52))], fill=accent)

    elif name == "settings":
        r_out = int(s * 0.34)
        r_in = int(s * 0.14)
        d.ellipse((mid - r_out, mid - r_out, mid + r_out, mid + r_out), outline=color, width=w)
        d.ellipse((mid - r_in, mid - r_in, mid + r_in, mid + r_in), outline=accent, width=w)
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            x1 = mid + dx * int(s * 0.30)
            y1 = mid + dy * int(s * 0.30)
            x2 = mid + dx * int(s * 0.44)
            y2 = mid + dy * int(s * 0.44)
            d.line((x1, y1, x2, y2), fill=color, width=int(w * 1.4))

    elif name == "folder":
        d.polygon(
            [
                (p, int(s * 0.28)),
                (int(s * 0.42), int(s * 0.28)),
                (int(s * 0.52), int(s * 0.38)),
                (q, int(s * 0.38)),
                (q, int(s * 0.80)),
                (p, int(s * 0.80)),
            ],
            outline=color,
            width=w,
        )
        d.line((p, int(s * 0.46), q, int(s * 0.46)), fill=accent, width=max(2, w // 2))

    elif name == "tray":
        # Miniaturas empilhadas (Área de Cópias)
        d.rounded_rectangle((int(s * 0.16), int(s * 0.18), int(s * 0.50), int(s * 0.50)), radius=int(s * 0.06), outline=accent, width=w)
        d.rounded_rectangle((int(s * 0.54), int(s * 0.18), int(s * 0.84), int(s * 0.50)), radius=int(s * 0.06), outline=color, width=w)
        d.rounded_rectangle((int(s * 0.16), int(s * 0.54), int(s * 0.50), int(s * 0.84)), radius=int(s * 0.06), outline=color, width=w)
        d.rounded_rectangle((int(s * 0.54), int(s * 0.54), int(s * 0.84), int(s * 0.84)), radius=int(s * 0.06), fill=accent)

    elif name == "effects":
        # Varinha mágica
        d.line((int(s * 0.20), int(s * 0.80), int(s * 0.68), int(s * 0.32)), fill=color, width=int(w * 1.2))
        d.line((int(s * 0.58), int(s * 0.42), int(s * 0.68), int(s * 0.32)), fill=accent, width=int(w * 1.4))
        for cx, cy in ((0.74, 0.22), (0.34, 0.28), (0.80, 0.52)):
            px, py = int(s * cx), int(s * cy)
            r = int(s * 0.08)
            d.line((px - r, py, px + r, py), fill=accent, width=max(2, int(w * 0.8)))
            d.line((px, py - r, px, py + r), fill=accent, width=max(2, int(w * 0.8)))

    elif name == "select":
        # Cursor de seta moderno
        pts = [
            (int(s * 0.26), int(s * 0.16)),
            (int(s * 0.26), int(s * 0.80)),
            (int(s * 0.44), int(s * 0.64)),
            (int(s * 0.58), int(s * 0.86)),
            (int(s * 0.68), int(s * 0.80)),
            (int(s * 0.54), int(s * 0.58)),
            (int(s * 0.76), int(s * 0.56)),
        ]
        d.polygon(pts, fill=color, outline=color)

    elif name == "rect":
        d.rounded_rectangle((p, int(s * 0.24), q, int(s * 0.76)), radius=int(s * 0.06), outline=color, width=w)
        # Pontos nos cantos (estilo Greenshot)
        r = int(s * 0.05)
        for cx, cy in ((p, int(s * 0.24)), (q, int(s * 0.24)), (p, int(s * 0.76)), (q, int(s * 0.76))):
            d.rectangle((cx - r, cy - r, cx + r, cy + r), fill=accent)

    elif name == "ellipse":
        d.ellipse((p, int(s * 0.22), q, int(s * 0.78)), outline=color, width=w)

    elif name == "line":
        d.line((p, q, q, p), fill=color, width=int(w * 1.15))
        r = int(s * 0.06)
        d.ellipse((p - r, q - r, p + r, q + r), fill=accent)
        d.ellipse((q - r, p - r, q + r, p + r), fill=accent)

    elif name == "arrow":
        d.line((p, q, int(s * 0.78), int(s * 0.22)), fill=accent, width=int(w * 1.25))
        d.polygon(
            [
                (q, p),
                (int(s * 0.54), int(s * 0.20)),
                (int(s * 0.80), int(s * 0.46)),
            ],
            fill=accent,
        )

    elif name == "freehand":
        pts = [
            (int(s * 0.18), int(s * 0.72)),
            (int(s * 0.34), int(s * 0.42)),
            (int(s * 0.52), int(s * 0.62)),
            (int(s * 0.70), int(s * 0.26)),
            (int(s * 0.84), int(s * 0.48)),
        ]
        d.line(pts, fill=color, width=int(w * 1.15), joint="curve")

    elif name == "text":
        d.line((int(s * 0.22), int(s * 0.24), int(s * 0.78), int(s * 0.24)), fill=color, width=int(w * 1.2))
        d.line((mid, int(s * 0.24), mid, int(s * 0.80)), fill=color, width=int(w * 1.2))
        d.line((int(s * 0.36), int(s * 0.80), int(s * 0.64), int(s * 0.80)), fill=accent, width=int(w * 1.0))

    elif name == "speech_bubble":
        d.rounded_rectangle((p, int(s * 0.20), q, int(s * 0.68)), radius=int(s * 0.14), outline=color, width=w)
        d.polygon([(int(s * 0.32), int(s * 0.66)), (int(s * 0.24), int(s * 0.86)), (int(s * 0.48), int(s * 0.66))], fill=color)
        d.line((int(s * 0.30), int(s * 0.40), int(s * 0.70), int(s * 0.40)), fill=accent, width=max(2, int(w * 0.8)))

    elif name == "step_label":
        r = int(s * 0.36)
        d.ellipse((mid - r, mid - r, mid + r, mid + r), fill="#E53935", outline="#FFFFFF", width=max(2, int(w * 0.8)))
        # Número "1"
        d.line((mid, int(s * 0.30), mid, int(s * 0.70)), fill="#FFFFFF", width=int(w * 1.2))
        d.line((int(s * 0.40), int(s * 0.38), mid, int(s * 0.30)), fill="#FFFFFF", width=int(w * 1.0))
        d.line((int(s * 0.39), int(s * 0.70), int(s * 0.61), int(s * 0.70)), fill="#FFFFFF", width=int(w * 1.0))

    elif name == "highlight":
        d.rounded_rectangle((int(s * 0.18), int(s * 0.64), int(s * 0.82), int(s * 0.84)), radius=int(s * 0.05), fill="#FDD835")
        d.polygon(
            [
                (int(s * 0.30), int(s * 0.62)),
                (int(s * 0.62), int(s * 0.18)),
                (int(s * 0.80), int(s * 0.30)),
                (int(s * 0.48), int(s * 0.70)),
            ],
            outline=color,
            width=w,
        )

    elif name == "obfuscate":
        # Grade de pixels 3x3
        cell = int(s * 0.22)
        gap = int(s * 0.03)
        start = (s - (cell * 3 + gap * 2)) // 2
        palette = ["#FFFFFF", "#90A4AE", "#4FC3F7", "#78909C", "#FFFFFF", "#B0BEC5", "#4FC3F7", "#546E7A", "#CFD8DC"]
        for r in range(3):
            for c in range(3):
                x1 = start + c * (cell + gap)
                y1 = start + r * (cell + gap)
                d.rectangle((x1, y1, x1 + cell, y1 + cell), fill=palette[r * 3 + c])

    elif name == "crop":
        d.line((int(s * 0.28), int(s * 0.14), int(s * 0.28), int(s * 0.72)), fill=color, width=int(w * 1.15))
        d.line((int(s * 0.28), int(s * 0.72), int(s * 0.86), int(s * 0.72)), fill=color, width=int(w * 1.15))
        d.line((int(s * 0.14), int(s * 0.28), int(s * 0.72), int(s * 0.28)), fill=accent, width=int(w * 1.15))
        d.line((int(s * 0.72), int(s * 0.28), int(s * 0.72), int(s * 0.86)), fill=accent, width=int(w * 1.15))

    elif name == "rotate_left":
        d.arc((int(s * 0.20), int(s * 0.22), int(s * 0.80), int(s * 0.82)), start=160, end=70, fill=color, width=w)
        d.polygon([(int(s * 0.18), int(s * 0.40)), (int(s * 0.38), int(s * 0.16)), (int(s * 0.42), int(s * 0.44))], fill=accent)

    elif name == "rotate_right":
        d.arc((int(s * 0.20), int(s * 0.22), int(s * 0.80), int(s * 0.82)), start=110, end=20, fill=color, width=w)
        d.polygon([(int(s * 0.82), int(s * 0.40)), (int(s * 0.62), int(s * 0.16)), (int(s * 0.58), int(s * 0.44))], fill=accent)

    elif name == "flip_h":
        d.line((mid, int(s * 0.16), mid, int(s * 0.84)), fill=accent, width=max(2, w // 2))
        d.polygon([(int(s * 0.18), int(s * 0.72)), (int(s * 0.42), int(s * 0.26)), (int(s * 0.42), int(s * 0.72))], outline=color, width=w)
        d.polygon([(int(s * 0.82), int(s * 0.72)), (int(s * 0.58), int(s * 0.26)), (int(s * 0.58), int(s * 0.72))], fill=color)

    elif name == "flip_v":
        d.line((int(s * 0.16), mid, int(s * 0.84), mid), fill=accent, width=max(2, w // 2))
        d.polygon([(int(s * 0.28), int(s * 0.18)), (int(s * 0.74), int(s * 0.42)), (int(s * 0.28), int(s * 0.42))], outline=color, width=w)
        d.polygon([(int(s * 0.28), int(s * 0.82)), (int(s * 0.74), int(s * 0.58)), (int(s * 0.28), int(s * 0.58))], fill=color)

    elif name == "border":
        d.rectangle((p, p, q, q), outline=accent, width=int(w * 1.4))
        d.rectangle((int(s * 0.28), int(s * 0.28), int(s * 0.72), int(s * 0.72)), outline=color, width=max(2, w // 2))

    elif name == "trash":
        d.line((int(s * 0.22), int(s * 0.28), int(s * 0.78), int(s * 0.28)), fill=color, width=w)
        d.rounded_rectangle((int(s * 0.28), int(s * 0.28), int(s * 0.72), int(s * 0.82)), radius=int(s * 0.06), outline="#EF5350", width=w)
        d.line((int(s * 0.40), int(s * 0.18), int(s * 0.60), int(s * 0.18)), fill=color, width=w)

    elif name == "check_all":
        d.rounded_rectangle((p, p, q, q), radius=int(s * 0.10), outline=accent, width=w)
        d.line((int(s * 0.30), int(s * 0.52), int(s * 0.46), int(s * 0.68), int(s * 0.72), int(s * 0.34)), fill=color, width=int(w * 1.15))

    elif name == "region":
        d.rectangle((p, p, q, q), outline=accent, width=w)
        r = int(s * 0.07)
        d.ellipse((p - r, p - r, p + r, p + r), fill="#FFFFFF")
        d.ellipse((q - r, q - r, q + r, q + r), fill="#FFFFFF")

    elif name == "fullscreen":
        for x, y, dx, dy in ((p, p, 1, 1), (q, p, -1, 1), (p, q, 1, -1), (q, q, -1, -1)):
            d.line((x, y, x + dx * int(s * 0.22), y), fill=color, width=int(w * 1.2))
            d.line((x, y, x, y + dy * int(s * 0.22)), fill=color, width=int(w * 1.2))

    elif name == "window":
        d.rounded_rectangle((p, int(s * 0.20), q, int(s * 0.80)), radius=int(s * 0.08), outline=color, width=w)
        d.line((p, int(s * 0.36), q, int(s * 0.36)), fill=accent, width=w)

    elif name == "scroll":
        d.rounded_rectangle((int(s * 0.22), int(s * 0.14), int(s * 0.78), int(s * 0.86)), radius=int(s * 0.08), outline=color, width=w)
        d.line((mid, int(s * 0.28), mid, int(s * 0.68)), fill=accent, width=int(w * 1.15))
        d.polygon([(mid, int(s * 0.76)), (int(s * 0.38), int(s * 0.58)), (int(s * 0.62), int(s * 0.58))], fill=accent)

    else:
        d.ellipse((p, p, q, q), outline=color, width=w)

    return _finish(img, size)


class IconCache:
    """Cache de PhotoImages por (nome, tamanho, cor) para evitar garbage collection no Tk."""

    def __init__(self) -> None:
        self._cache: Dict[Tuple[str, int, str, str], object] = {}

    def get(self, name: str, size: int = 26, color: str = "#E8EAED", accent: str = "#4FC3F7"):
        key = (name, size, color, accent)
        if key not in self._cache:
            pil_img = render_icon(name, size=size, color=color, accent=accent)
            self._cache[key] = ImageTk.PhotoImage(pil_img)
        return self._cache[key]


def render_app_icon(size: int = 256) -> Image.Image:
    """Ícone principal do MeuPrint: tecla moderna em relevo com a letra 'P'."""
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Sombra/base inferior da tecla (efeito 3D mecânico)
    pad = int(s * 0.06)
    base_r = int(s * 0.20)
    d.rounded_rectangle(
        (pad, pad + int(s * 0.06), s - pad, s - pad),
        radius=base_r,
        fill=(13, 35, 64, 255),
    )

    # Corpo externo da tecla
    d.rounded_rectangle(
        (pad, pad, s - pad, s - pad - int(s * 0.07)),
        radius=base_r,
        fill=(25, 118, 210, 255),
        outline=(79, 195, 247, 255),
        width=max(2, int(s * 0.025)),
    )

    # Superfície superior interna da tecla (keycap)
    in_pad = int(s * 0.14)
    in_bot = int(s * 0.21)
    d.rounded_rectangle(
        (in_pad, int(s * 0.12), s - in_pad, s - in_bot),
        radius=int(s * 0.14),
        fill=(26, 35, 50, 255),
        outline=(100, 181, 246, 200),
        width=max(1, int(s * 0.015)),
    )

    # Letra "P" centralizada em alta definição
    from PIL import ImageFont

    font = None
    font_size = int(s * 0.50)
    for fname in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(fname, font_size)
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()

    cx = s / 2
    cy = (int(s * 0.12) + (s - in_bot)) / 2
    tb = d.textbbox((0, 0), "P", font=font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    d.text((cx - tw / 2 - tb[0], cy - th / 2 - tb[1]), "P", fill=(255, 255, 255, 255), font=font)
    return img


def get_app_ico_path():
    """Gera (se necessário) e retorna o ícone .ico multi-resolução da tecla 'P' em %LOCALAPPDATA%\\PoPrint."""
    from .config import get_app_data_dir

    ico_path = get_app_data_dir() / "poprint.ico"
    try:
        if not ico_path.exists():
            icon_img = render_app_icon(256)
            icon_img.save(
                ico_path,
                format="ICO",
                sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
            )
    except Exception:
        pass
    return ico_path


def apply_window_icon(window) -> None:
    """Substitui o ícone de pena padrão do Tkinter pela tecla 'P'."""
    try:
        ico = get_app_ico_path()
        if ico.exists():
            window.iconbitmap(default=str(ico))
            window.iconbitmap(str(ico))
    except Exception:
        pass
    try:
        if ImageTk is not None:
            photo = ImageTk.PhotoImage(render_app_icon(64))
            window._app_icon_ref = photo  # mantém referência viva
            window.iconphoto(False, photo)
    except Exception:
        pass


def center_window(window, width: int, height: int, parent=None) -> None:
    """Centraliza qualquer janela/diálogo na tela (ou sobre o pai)."""
    window.update_idletasks()
    if parent is not None:
        try:
            px = parent.winfo_rootx()
            py = parent.winfo_rooty()
            pw = parent.winfo_width()
            ph = parent.winfo_height()
            if pw > 100 and ph > 100:
                x = max(0, px + (pw - width) // 2)
                y = max(0, py + (ph - height) // 2)
                window.geometry(f"{width}x{height}+{x}+{y}")
                return
        except Exception:
            pass
    sw = window.winfo_screenwidth()
    sh = window.winfo_screenheight()
    x = max(0, (sw - width) // 2)
    y = max(0, (sh - height) // 2)
    window.geometry(f"{width}x{height}+{x}+{y}")
